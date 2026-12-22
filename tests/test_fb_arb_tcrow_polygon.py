"""bots/fb_arb_tcrow_polygon のテスト。前半はネットワークなし。後半は anvil に窓口・ペア・Morpho・v3 のまね（contracts/test/Mocks.sol）を置き、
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
from eth_abi import decode, encode

UNIT = "fb_arb_tcrow_polygon"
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
# 相手が取る直前（ブロック 99,464,895）の状態。12-22 に公開 RPC で読んだ
BEFORE = {"a_w": 60793501297736784930952, "a_t": 12690480087584038846776016, "b_t": 5008996930199764383909828, "b_u": 1369089848, "sqrt": 18640207200822674474505}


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
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.EARNER):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "flashloan_revert" and cfg["entry"] == "take" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_TAKE.hex()
    assert [a.lower() for a in cfg["args_polygon"]] == [u.MORPHO, u.WNATIVE]
    assert u.WNATIVE in ai_live.CASH[u.CHAIN]                      # 利益が残る通貨は換金できるお金の表にある
    assert '"' + UNIT + '"' not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 自分では載せない


def test_formula_reproduces_the_earner():
    """相手の取引 0xef22ce79…（142.1 WPOL で +1.08736）を、直前の状態と式だけで再現する。"""
    assert u.est_profit(142108547152020029440, BEFORE) / E18 == pytest.approx(1.08736, rel=2e-3)
    x, est = u.best_amount(BEFORE)
    assert 130 * E18 < x < 145 * E18 and est >= u.est_profit(142108547152020029440, BEFORE)
    for y in (x // 2, x * 9 // 10, x * 11 // 10, x * 2):                      # 選んだ量が山の頂上
        assert u.est_profit(y, BEFORE) < est
    assert u.native_usd(BEFORE) == pytest.approx(0.0553, abs=3e-4) and u.edge_bps(BEFORE) > 150
    assert u.edge_bps(dict(BEFORE, sqrt=BEFORE["sqrt"] * 103 // 100)) < 0      # POL が上がれば差は無い


def test_min_profit_covers_gas():
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000


def test_step_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_study_counts_every_taker(monkeypatch):
    """だれが取っても数える。片方のペアだけの普通の売買と、WPOL が増えていない取引は数えない。"""
    me, bot = "0x" + "aa" * 20, "0x" + "bb" * 20
    topic = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    logs = [{"blockNumber": hex(b), "transactionHash": h, "data": "0x"} for b, h in ((50, "0xa"), (250, "0xb"), (260, "0xc"), (270, "0xe"), (400, "0xd"))]

    def rpc(m, p, timeout=20):
        if m == "eth_getLogs":
            assert p[0]["address"] == u.PAIR_B and p[0]["topics"] == [u.T_SWAP]
            return logs if int(p[0]["fromBlock"], 16) == 0 else []
        pay = [{"address": u.WNATIVE, "topics": [u.T_TRANSFER, topic(u.POOL_V), topic(bot)], "data": hex(3 * E18)},
               {"address": u.WNATIVE, "topics": [u.T_TRANSFER, topic(bot), topic(u.PAIR_A)], "data": hex((3 if p[0] == "0xe" else 2) * E18)}]
        pairs = [u.PAIR_B] if p[0] == "0xc" else [u.PAIR_A, u.PAIR_B]
        return {"from": u.EARNER if p[0] == "0xa" else me, "to": bot, "gasUsed": "0x1", "effectiveGasPrice": "0x0",
                "logs": pay + [{"address": a, "topics": [u.T_SWAP], "data": "0x"} for a in pairs]}
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"first_block": 100, "episodes": [{"block": 200, "gone_block": 300, "net_usd": 0.05}]}, {"fail_kind": {}, "errors": 0}
    u.study(st, 1000, res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and st["won"][0]["their_tx"] == "0xb"
    assert st["earner_n"] == 3 and st["earner_net_native"] == 3.0 and st["earner_other"] == 2 and st["queue"] == []
    assert st["takers"] == {u.EARNER: 1, me: 2}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"PoolGapArb": solc_json(UNITDIR / "live" / "Contract.sol")["PoolGapArb"]})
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


@pytest.fixture
def market(anvil, monkeypatch):
    """相手が取る直前の Polygon と同じ数字の市場。ペア A は窓口からの交換しか受けない。"""
    e = anvil

    def token(above=None):
        while True:
            t = e.deploy("Token")
            if above is None or t > above:
                return t
    w = token()
    tk = token(w)           # 本物と同じ並び：WPOL < CROWD < USDT
    us = token(tk)
    a = e.deploy("MockPair", ["address", "address", "uint256"], [w, tk, 0])
    b = e.deploy("MockPair", ["address", "address", "uint256"], [tk, us, 30])
    g = e.deploy("MockGate", ["address"], [a])
    v = e.deploy("MockV3", ["address", "address", "uint160"], [us, w, BEFORE["sqrt"]])
    m = e.deploy("MockMorpho")
    for tok, to, amt in ((w, a, BEFORE["a_w"]), (tk, a, BEFORE["a_t"]), (tk, b, BEFORE["b_t"]), (us, b, BEFORE["b_u"]), (w, v, 10 ** 24), (w, m, 10 ** 24)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])
    for p in (a, b):
        e.tx(p, "sync()")
    e.tx(a, "setOnly(address)", ["address"], [g])
    for k, x in {"RELAY": e.url, "WNATIVE": w, "TOKEN": tk, "USDT": us, "GATE": g, "PAIR_A": a, "PAIR_B": b, "POOL_V": v, "MORPHO": m,
                 "MULTICALL3": e.deploy("Multicall")}.items():
        monkeypatch.setattr(u, k, x)
    monkeypatch.setattr(u, "STATE_CALLS", [(a, u.S_RESERVES), (b, u.S_RESERVES), (v, u.S_SLOT0)])
    real = u.rpc                     # anvil のガス価格（約 1 gwei〜）は本物と違うので、ガス価格だけ 100 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(100 * 10 ** 9) if me == "eth_gasPrice" else real(me, p, timeout))
    return {"e": e, "w": w, "tk": tk, "us": us, "a": a, "b": b, "g": g, "v": v, "m": m,
            "bot": e.deploy("PoolGapArb", ["address", "address", "address"], [e.admin, m, w])}


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["PoolGapArb"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_unit_finds_simulates_and_real_tx_pays_owner(market):
    """単位が見つけた依頼（minProfit 入り）を、デプロイした契約に本当に送る：利益は owner へ、貸し手には全額返り、契約には何も残らない。"""
    m, e = market, market["e"]
    r = u.step({})
    assert r["sim_positive_step"] == r["positive"] == 1 and r["errors"] == 0 and r["fail_kind"] == {}, r
    assert r["candidate"]["profit_native"] == pytest.approx(r["candidate"]["est_native"], abs=1e-4) and 0.02 < r["est_net_usd"] < 0.061
    before = e.bal(m["w"], e.admin)
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert round((e.bal(m["w"], e.admin) - before) / E18, 5) == r["candidate"]["profit_native"]
    assert e.bal(m["w"], m["m"]) == 10 ** 24                                            # 貸し手は元どおり
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("w", "tk", "us"))                    # 途中のトークンも残らない
    assert e.send(m["bot"], data)["status"] == "0x0"                                     # もう差が無いので取り消し
    assert u.step({})["sim_positive_step"] == 0


@need_evm
def test_same_gap_is_counted_once_and_small_gap_is_skipped(market, monkeypatch):
    st = {}
    assert [u.step(st)["positive"] for _ in range(3)] == [1, 0, 0]
    monkeypatch.setattr(u, "MIN_NET_USD", 1.0)
    r = u.step({})
    assert r["fail_kind"] == {"dust_skipped": 1} and "intents" not in r and r["positive"] == 0


@need_evm
def test_reverts(market):
    m, e = market, market["e"]

    def why(data, frm=None, to=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": to or m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data, u.classify_revert(x.value)
    x = 138 * E18
    got = int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + u.take_data(x).hex()}, "latest"]), 16)
    assert why(u.take_data(x, got + 1))[1] == ("sim_negative", "NotEnoughProfit")
    assert why(u.take_data(x), frm=e.other)[0][:10] == "0x" + u.sel("NotOwner()").hex()
    assert why(u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["w"], 1]), frm=e.other)[0][:10] == "0x" + u.sel("NotOwner()").hex()
    assert why(u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""]), to=m["m"])[0][:10] == "0x" + u.sel("BadCallback()").hex()
    assert why(u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 0, b""]))[0][:10] == "0x" + u.sel("BadCallback()").hex()
    # 窓口を通さずペアを直接呼ぶと断られる（本物と同じ。だから窓口を使う）
    direct = u.S_TAKE + encode(["uint256", u.HOP + "[]", "uint256"], [x, [(m["a"], 3, 0, m["tk"])] + u.route()[1:], 1])
    assert "caller is not verified" in decode(["string"], bytes.fromhex(why(direct)[0][10:]))[0]
    # 大きすぎる量は返せずに取り消し
    assert why(u.take_data(1000 * E18))[1] == ("sim_revert_swap", "RepayShort")
    # POL が上がって差が無い → 単位は試算もしない
    e.tx(m["v"], "setSqrt(uint160)", ["uint160"], [BEFORE["sqrt"] * 103 // 100])
    r = u.step({})
    assert r["fail_kind"] == {"no_opportunity": 1} and r["opportunities"] == 0 and r["edge_bps"] < 0
    # 窓口が閉じた（ペアが窓口も断る）→ GateFailed
    e.tx(m["v"], "setSqrt(uint160)", ["uint160"], [BEFORE["sqrt"]])
    e.tx(m["a"], "setOnly(address)", ["address"], [e.other])
    assert u.step({})["fail_kind"] == {"sim_revert_swap": 1}
