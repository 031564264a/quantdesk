"""bots/fb_redeem_zkusd_linea のテスト。前半はネットワークなし。後半は anvil に Liquity v1・iZiSwap・貸し手のまね（contracts/test/Mocks.sol）を置き、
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

UNIT = "fb_redeem_zkusd_linea"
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
# 12-22 に公開 RPC で読んだ、相手が取る直前（ブロック 32,941,384）の状態
BEFORE = {"point": -75927, "liq": 31284775935278655, "price": 1557469456740000000000, "rate": 5001968130480771, "debt": 1777766000000000000000,
          "avail": 9_122_724_700_821_838_248 - 10 ** 12, "last": "0x" + "11" * 20}
TAIL = [{"addr": "0x" + "%040x" % i, "icr": 16 * 10 ** 17, "debt": d} for i, d in ((1, 4429412240285109506), (2, 103429 * 10 ** 14), (3, 9109695 * 10 ** 14))]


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
    assert [a.lower() for a in cfg["args_linea"]] == [u.WNATIVE]
    assert '"' + UNIT + '"' not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 自分では載せない


def test_formula_reproduces_the_earner():
    """相手の取引 0xcccb32b6…（9.1227 ZKUSD・手元に 0.0012086 WETH）を、直前の状態と式だけで再現する。"""
    x = 9122724700821838242
    assert u.pay_for(x, BEFORE) == pytest.approx(4604454259276897, rel=1e-4)            # 相手がプールに払った WETH
    assert u.redeem_out(x, BEFORE) == pytest.approx(5813073897464270, rel=1e-4)         # 相手が受け取った ETH
    amt, est = u.best_amount(BEFORE, TAIL)
    assert amt == BEFORE["avail"] and est / E18 == pytest.approx(0.0012063, rel=1e-3)   # 相手との差は、借りる手数料 0.05% だけ
    assert u.edge_bps(BEFORE) > 1500 and u.edge_bps(dict(BEFORE, price=2100 * E18)) < 0


def test_fit_and_best_amount():
    t = [{"addr": "0x1", "icr": 2 * E18, "debt": d * E18} for d in (6, 10)]
    e = 10 ** 12
    assert u.fit(E18 // 2, t) == E18 // 2 and u.fit(3 * E18, t) == E18 - e              # 一部だけは負債 5 を残す所まで
    assert u.fit(8 * E18, t) == 8 * E18 and u.fit(15 * E18, t) == 11 * E18 - e          # 1 つ目を閉じて 2 つ目の一部
    assert u.fit(100 * E18, t) == 11 * E18 - e and u.fit(E18, []) == 0
    assert u.fit(3 * E18, [dict(t[0], debt=5 * E18)]) == 0                              # 負債がちょうど 5：一部だけは通らない
    assert u.fit(8 * E18, [dict(t[0], icr=E18)] + t[1:]) == 5 * E18 - e                 # 最低ライン未満の Trove は飛ばす
    # 相手が 0.87 だけ取った後の 33,000 ブロック：売り物 4.12 は先頭の 4.43 に届かず、償還できない（差があっても取れない）
    assert u.best_amount(dict(BEFORE, avail=4123 * 10 ** 15), TAIL)[0] == 0
    # 売り物が多いと、手数料（量に比例）と釣り合う所で止まる
    big = dict(BEFORE, avail=2000 * E18, debt=1000 * E18)
    amt, est = u.best_amount(big, [dict(TAIL[0], debt=10 ** 5 * E18)])
    assert 100 * E18 < amt < 1000 * E18 and est > u.est_profit(amt // 2, big) and est > u.est_profit(amt * 2, big)


def test_state_of_a_sold_out_pool():
    w = lambda *v: b"".join((x % 2 ** 256).to_bytes(32, "big") for x in v)  # noqa: E731
    r = [w(1, -72304, 0, 1, 1, 0, 0, 0), w(2415926838378727531), w(1465 * E18), w(5 * 10 ** 15), w(1768 * E18), w(5)]
    s = u.parse_state(r)
    assert s["point"] == -72304 and s["avail"] == 0 and u.best_amount(s, TAIL) == (0, None) and u.edge_bps(s) < 0
    assert u.parse_state([None] + r[1:]) is None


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
    assert u.LOG_CHUNK * u.FWD_CHUNKS > u.STUDY_EVERY_SEC / 2                                                        # ブロックの進みに追いつける


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"IziRedeemArb": solc_json(UNITDIR / "live" / "Contract.sol")["IziRedeemArb"]})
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


@pytest.fixture(params=["weth_is_token0", "weth_is_token1"])
def market(anvil, request, monkeypatch):
    """相手が取る直前の Linea と同じ数字の市場。貸し手の token0・token1 の順は両方試す。"""
    e = anvil
    w, zk = e.deploy("Token"), e.deploy("Token")
    tm = e.deploy("MockTrove", ["address", "uint256", "uint256"], [zk, BEFORE["price"], BEFORE["debt"]], value=2 * E18)
    izi = e.deploy("MockIzi", ["address", "address", "int24", "uint256"], [zk, w, BEFORE["point"], int(1.0001 ** BEFORE["point"] * E18)])
    lender = e.deploy("MockLender", ["address", "address"], [w, zk] if request.param == "weth_is_token0" else [zk, w])
    for tok, to, amt in ((zk, izi, 9_122_724_700_821_838_248 + u.STUCK), (w, lender, E18 // 5)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])
    for k, v in {"RELAY": e.url, "TROVE_MANAGER": tm, "SORTED": tm, "FEED": tm, "STABLE": zk, "POOL": izi, "ROUTER": izi, "WNATIVE": w, "LENDER": lender,
                 "MULTICALL3": e.deploy("Multicall")}.items():
        monkeypatch.setattr(u, k, v)
    bot = e.deploy("IziRedeemArb", ["address", "address"], [e.admin, w])
    return {"e": e, "w": w, "zk": zk, "tm": tm, "izi": izi, "lender": lender, "bot": bot}


def _best():
    s = u.parse_state(u.read_many(u.state_calls()))
    amt, est = u.best_amount(s, u.read_tail(s))
    return amt, u.pay_for(amt, s) * 1005 // 1000, est


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["IziRedeemArb"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_unit_finds_simulates_and_real_tx_pays_owner(market):
    """単位が見つけた依頼（minProfit 入り）を、デプロイした契約に本当に送る：利益は試算と同じ額が owner へ、契約には何も残らない。"""
    m, e = market, market["e"]
    amt, max_pay, est = _best()
    r = u.step({})
    assert r["sim_positive_step"] == r["positive"] == 1 and r["fail_kind"] == {} and r["errors"] == 0, r
    assert r["candidate"]["profit_eth"] == pytest.approx(est / E18, rel=2e-3) and 1.0 < r["est_net_usd"] < 1.9      # ガス代は anvil の値段しだい
    data = u.redeem_data(amt, max_pay)
    want = int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + data.hex()}, "latest"]), 16)
    before, lender0 = e.bal(m["w"], e.admin), e.bal(m["w"], m["lender"])
    rc = e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))
    assert rc["status"] == "0x1" and e.bal(m["w"], e.admin) - before == want
    assert e.bal(m["w"], m["lender"]) - lender0 == (max_pay * 500 + 999_999) // 1_000_000      # 借りた分は手数料つきで返っている
    assert e.bal(m["w"], m["bot"]) == e.bal(m["zk"], m["bot"]) == 0 and int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    allowed = u.sel("allowance(address,address)") + encode(["address", "address"], [m["bot"], m["izi"]])
    assert int(u.rpc("eth_call", [{"to": m["w"], "data": "0x" + allowed.hex()}, "latest"]), 16) == 0
    # 同じ依頼をもう一度送っても取り消し（売り物はもう無い）。単位も次の回はプラスを出さない
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x0"
    assert u.step({})["sim_positive_step"] == 0


@need_evm
def test_same_gap_is_counted_once(market):
    st = {}
    rs = [u.step(st) for _ in range(3)]
    assert [r["positive"] for r in rs] == [1, 0, 0] and [len(r.get("intents", [])) for r in rs] == [1, 0, 0]   # 依頼も出し直さない


@need_evm
def test_reverts(market):
    m, e = market, market["e"]
    amt, max_pay, est = _best()

    def why(data, frm=None, to=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": to or m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data[:10], u.classify_revert(x.value)
    ok = u.redeem_data(amt, max_pay)
    got = int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + ok.hex()}, "latest"]), 16)
    assert int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + u.redeem_data(amt, max_pay, got).hex()}, "latest"]), 16) == got
    assert why(u.redeem_data(amt, max_pay, got + 1))[1] == ("sim_negative", "NotEnoughProfit")
    assert why(ok, frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    assert why(u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["w"], 1]), frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    # 貸し手になりすましてコールバックだけを呼ぶ
    poke = u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""])
    assert why(poke, to=m["lender"])[0] == "0x" + u.sel("BadCallback()").hex()
    # 先頭の Trove（4.43）を閉じきれない量・払う上限が足りない
    assert why(u.redeem_data(4 * E18, max_pay))[1] == ("sim_revert_protocol", "BadSize")
    assert why(u.redeem_data(amt, max_pay * 9 // 10))[1] == ("sim_revert_protocol", "req:Too much requested in swapDesire")
    # 半分しか焼かれない償還 → ZKUSD が手元に残るので取り消し
    e.tx(m["tm"], "setHalf(bool)", ["bool"], [True])
    assert why(ok)[1] == ("sim_revert_protocol", "RedeemShort")
    e.tx(m["tm"], "setHalf(bool)", ["bool"], [False])
    # ETH が上がって差が無い → 返せずに取り消し。単位は試算もしない
    e.tx(m["tm"], "setPrice(uint256)", ["uint256"], [2100 * E18])
    assert why(ok)[1] == ("sim_revert_swap", "RepayShort")
    r = u.step({})
    assert r["fail_kind"] == {"no_opportunity": 1} and r["opportunities"] == 0 and r["edge_bps"] < 0 and r["opens_below_usd"] < 2100
