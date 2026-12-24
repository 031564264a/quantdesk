"""bots/fb_redeem_lai_bsc のテスト。前半はネットワークなし。後半は anvil に Liquity v1・ペア・貸し手のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを動かして、利益・返済・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import encode

UNIT = "fb_redeem_lai_bsc"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
# 12-22 に公開 RPC で読んだ、相手が取る直前（ブロック 139,973,698）の状態
BEFORE = {"r_native": 575905046597233200, "r_stable": 295252667537134870000, "price": 439219999130000000000, "rate": 5 * 10 ** 15,
          "debt": 1684871957267065940091, "mcr": 11 * 10 ** 17, "gas_comp": 20 * E18, "min_net": 180 * E18, "last": "0x" + "11" * 20}


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.TROVE_MANAGER, *u.EARNERS):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "redeem" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_REDEEM.hex()
    assert [a.lower() for a in cfg["args_bsc"]] == [u.WNATIVE]
    assert u.WNATIVE in ai_live.CASH[u.CHAIN]                      # 利益が残る通貨は換金できるお金の表にある
    assert '"' + UNIT + '"' in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 12-24 14:00 paper-judge が契約を確かめて載せた


def test_formula_reproduces_the_earner():
    """相手の取引 0x24764f15…（20 LAI・手元に 0.0030869 BNB）を、直前の残高と式だけで再現する。"""
    pay = u.pay_for(BEFORE["r_stable"], BEFORE["r_native"], 20 * E18)
    assert pay == pytest.approx(41950432147106834, rel=1e-6)                  # 相手がペアに払った WBNB
    assert u.redeem_out(20 * E18, BEFORE["price"], BEFORE["rate"], BEFORE["debt"]) == pytest.approx(45037331307599921, rel=1e-3)
    amt, est = u.best_amount(BEFORE, 10 ** 24)
    assert 19 * E18 < amt < 20 * E18 and est / E18 == pytest.approx(0.0030866, rel=1e-3)
    for x in (amt // 2, amt * 9 // 10, amt * 11 // 10, amt * 2):              # 選んだ量が山の頂上
        assert u.est_profit(x, BEFORE) < est
    assert u.edge_bps(BEFORE) > 1000
    dear = dict(BEFORE, price=600 * E18)                                      # BNB が高い → LAI が額面より高い → 差は無い
    assert u.edge_bps(dear) < 0


def test_plan_hints():
    t = [{"addr": "0x" + "%040x" % i, "icr": 2 * E18, "debt": 300 * E18, "coll": 2 * E18} for i in (1, 2)]
    p = 400 * E18
    h = u.plan_hints(t, p, 50 * E18, BEFORE)
    assert h["amount"] == 50 * E18 and h["first"] == t[0]["addr"] and h["upper"] == t[1]["addr"]
    assert h["nicr"] == (2 * E18 - 50 * E18 * E18 // p) * 10 ** 20 // (250 * E18)
    assert u.plan_hints(t, p, 200 * E18, BEFORE)["amount"] == 100 * E18       # 最小の負債 180 を割らない所で止まる
    h = u.plan_hints(t, p, 330 * E18, BEFORE)                                 # 1 つ目を閉じて 2 つ目の一部
    assert h["amount"] == 330 * E18 and h["upper"] == u.ZERO
    assert u.plan_hints([dict(t[0], icr=E18)], p, E18, BEFORE) is None        # 担保率が最低ライン未満は償還の対象でない
    assert u.cap_of(t, BEFORE) == 380 * E18 and u.cap_of([], BEFORE) == 0


def test_min_profit_covers_gas():
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000


def test_step_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_races_and_log_chunk(monkeypatch):
    res = {"fail_kind": {}, "errors": 0}
    st = {"first_block": 100, "episodes": [{"block": 200, "gone_block": 300, "net_usd": 1.0}]}
    u.judge_races(st, [(50, "0xa"), (150, "0xb"), (250, "0xc"), (400, "0xd")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 2, "unknown": 1} and st["won"][0]["their_tx"] == "0xc"
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(u.RpcError({"message": "block range too large"})))
    assert u.scan(st, 10 ** 6, res) == [] and st["chunk"] == u.LOG_CHUNK // 2
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ReadTimeout("Read timed out.")))
    assert u.scan(st, 10 ** 6, res) == [] and st["chunk"] == u.LOG_CHUNK // 4 and res["fail_kind"]["rpc_denied"] == 1   # 時間切れでも縮める
    assert u.LOG_CHUNK * u.FWD_CHUNKS > u.STUDY_EVERY_SEC / 0.45                                                        # ブロックの進みに追いつける


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"PairRedeemArb": solc_json(UNITDIR / "live" / "Contract.sol")["PairRedeemArb"]})
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def receipt(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def deploy(self, name, types=(), args=(), value=0):
        code = "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()
        r = self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": code, "gas": hex(6_000_000), "value": hex(value)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None):
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}]))

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)


@pytest.fixture(scope="module")
def anvil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        yield Env(url)
    finally:
        p.terminate()


@pytest.fixture(params=["wbnb_is_token0", "stable_is_token0"])
def market(anvil, request, monkeypatch):
    """相手が取る直前の BSC と同じ数字の市場。ペアの token0・token1 の順は両方試す。"""
    e = anvil
    w = e.deploy("Token")
    while True:
        lai = e.deploy("Token")
        if (w < lai) == (request.param == "wbnb_is_token0"):
            break
    tm = e.deploy("MockTrove", ["address", "uint256", "uint256", "uint256"], [lai, BEFORE["price"], 6_410_754_700_000_000_000, BEFORE["debt"]], value=7 * E18)
    pair = e.deploy("MockPair", ["address", "address"], [w, lai])
    lender = e.deploy("MockLender", ["address", "address"], [lai, w] if request.param == "wbnb_is_token0" else [w, lai])
    for tok, to, amt in ((w, pair, BEFORE["r_native"]), (lai, pair, BEFORE["r_stable"]), (w, lender, 600 * E18)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])
    e.tx(pair, "sync()")
    for k, v in {"RELAY": e.url, "TROVE_MANAGER": tm, "SORTED": tm, "FEED": tm, "STABLE": lai, "PAIR": pair, "WNATIVE": w, "LENDER": lender,
                 "MULTICALL3": e.deploy("Multicall")}.items():
        monkeypatch.setattr(u, k, v)
    monkeypatch.setattr(u, "STATE_CALLS", [(pair, u.S_RESERVES), (tm, u.S_FETCH), (tm, u.S_RATE), (tm, u.S_DEBT), (tm, u.S_MCR), (tm, u.S_GAS_COMP),
                                           (tm, u.S_MIN_NET), (tm, u.S_GETLAST)])
    bot = e.deploy("PairRedeemArb", ["address", "address"], [e.admin, w])
    return {"e": e, "w": w, "lai": lai, "tm": tm, "pair": pair, "lender": lender, "bot": bot}


def _plan():
    s = u.parse_state(u.read_many(u.STATE_CALLS))
    tail = u.read_tail(s)
    amt, est = u.best_amount(s, u.cap_of(tail, s))
    return u.plan_hints(tail, s["price"], amt, s), est


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["PairRedeemArb"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_unit_finds_simulates_and_real_tx_pays_owner(market):
    """単位が見つけた依頼（minProfit 入り）を、デプロイした契約に本当に送る：利益は式と 1 wei も違わず owner へ、契約には何も残らない。"""
    m, e = market, market["e"]
    hints, est = _plan()
    r = u.step({})
    assert r["sim_positive_step"] == r["positive"] == 1 and r["fail_kind"] == {} and r["errors"] == 0, r
    assert r["candidate"]["profit_bnb"] == round(est / E18, 8) and 1.2 < r["est_net_usd"] < 1.36
    before, lender0 = e.bal(m["w"], e.admin), e.bal(m["w"], m["lender"])
    rc = e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))
    assert rc["status"] == "0x1" and e.bal(m["w"], e.admin) - before == est
    pay = u.pay_for(BEFORE["r_stable"], BEFORE["r_native"], hints["amount"])
    assert e.bal(m["w"], m["lender"]) - lender0 == u.flash_fee(pay)            # 借りた分は手数料つきで返っている
    assert e.bal(m["w"], m["bot"]) == e.bal(m["lai"], m["bot"]) == 0 and int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    # 同じ依頼をもう一度送っても取り消し（差はもう無い）。単位も次の回はプラスを出さない
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x0"
    assert u.step({})["sim_positive_step"] == 0


@need_evm
def test_same_gap_is_counted_once(market):
    st = {}
    assert [u.step(st)["positive"] for _ in range(3)] == [1, 0, 0]


@need_evm
def test_reverts(market):
    m, e = market, market["e"]
    hints, est = _plan()

    def why(data, frm=None, to=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": to or m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data[:10], u.classify_revert(x.value)
    ok = u.redeem_data(hints, est)
    assert int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + ok.hex()}, "latest"]), 16) == est
    assert why(u.redeem_data(hints, est + 1))[1] == ("sim_negative", "NotEnoughProfit")
    assert why(ok, frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    assert why(u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["w"], 1]), frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    # 貸し手になりすましてコールバックだけを呼ぶ
    poke = u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""])
    assert why(poke, to=m["lender"])[0] == "0x" + u.sel("BadCallback()").hex()
    # ヒントが古い（値段が動いた）→ 償還できずに取り消し
    assert why(u.redeem_data(dict(hints, nicr=hints["nicr"] + 1)))[1] == ("sim_revert_protocol", "req:TroveManager: Unable to redeem any amount")
    # 半分しか焼かれない償還 → LAI が手元に残るので取り消し
    e.tx(m["tm"], "setHalf(bool)", ["bool"], [True])
    assert why(ok)[1] == ("sim_revert_protocol", "RedeemShort")
    e.tx(m["tm"], "setHalf(bool)", ["bool"], [False])
    # BNB が上がって差が無い → 返せずに取り消し。単位は試算もしない
    e.tx(m["tm"], "setPrice(uint256)", ["uint256"], [600 * E18])
    s = u.parse_state(u.read_many(u.STATE_CALLS))
    h = u.plan_hints(u.read_tail(s), s["price"], 5 * E18, s)
    assert why(u.redeem_data(h))[1] == ("sim_revert_swap", "RepayShort")
    r = u.step({})
    assert r["fail_kind"] == {"no_opportunity": 1} and r["opportunities"] == 0 and r["edge_bps"] < 0 and r["opens_below_usd"] < 600
