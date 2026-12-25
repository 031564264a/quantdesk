"""bots/fb_redeem_musd_mezo のテスト。前半はネットワークなし。後半は anvil に MUSD の償還・プールのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを動かして、利益・プールへの払い・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_redeem_musd_mezo"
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
# 12-25 14:57 JST に公開 RPC で読んだ Mezo の状態（差は開いていない）
NOW = {"sqrt": 0xdf6d0792c2b86bda46ef45d8e4, "price": 0xa834c7d7bceea5a0000, "avail": 4434 * E18, "last": "0x" + "11" * 20}
PRICE = 48_000 * E18                       # テストの市場：BTC 48,000 ドル、MUSD はプールで 0.98 ドル
PX = PRICE * 100 // 98
LAST_DEBT, PREV_DEBT, POOL_MUSD = 2_500 * E18, 10_000 * E18, 4_400 * E18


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
    assert [a.lower() for a in cfg["args_mezo"]] == [u.BTC]
    assert '"' + UNIT + '"' not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 自分では載せない


def test_edge_from_real_numbers():
    """12-25 の本物の値：プールは BTC 1 枚 49,919 MUSD、係は 49,646 ドル → MUSD は約 0.9945 ドルで、差は開いていない。"""
    assert u.pool_px(NOW) / E18 == pytest.approx(49919.13, rel=1e-6) and u.edge_bps(NOW) == pytest.approx(-50.3, abs=0.2)
    cheap = dict(NOW, sqrt=int(NOW["sqrt"] * (0.9945 / 0.98) ** 0.5))          # MUSD が 0.98 ドルまで売られたとき
    assert 90 < u.edge_bps(cheap) < 100
    # 損益の分かれ目は 約 0.9895 ドル（プール 0.3% ＋ 償還 0.75%）
    assert u.edge_bps(dict(NOW, sqrt=int(NOW["sqrt"] * (0.9945 / 0.9896) ** 0.5))) < 0 < u.edge_bps(dict(NOW, sqrt=int(NOW["sqrt"] * (0.9945 / 0.9890) ** 0.5)))


def test_fit_respects_the_last_trove():
    t = [{"addr": "a", "icr": 2 * E18, "debt": 2001 * E18}, {"addr": "b", "icr": 2 * E18, "debt": 5000 * E18}]
    # 12-25 の本物の形：末尾の Trove は余地 約 1 MUSD。5〜1,801 MUSD は通らない（公開 RPC の試算でも Unable to redeem any amount）
    assert [u.fit(x * E18, t) for x in (5, 100, 1000, 1801)] == [0, 0, 0, 0]
    assert u.fit(1900 * E18, t) == 1900 * E18                                  # 末尾を丸ごと閉じて、残りを次の一部に
    assert u.fit(6000 * E18, t) == (1801 + 3000) * E18                         # 次の Trove も最小の負債 1,800 を残す所まで
    assert u.fit(100 * E18, [dict(t[0], icr=E18)] + t[1:]) == 100 * E18        # 最低ライン未満の Trove は飛ばす
    roomy = [dict(t[0], debt=2500 * E18)]
    assert u.fit(300 * E18, roomy) == 300 * E18 and u.fit(900 * E18, roomy) == 500 * E18 - u.EDGE and u.fit(E18, []) == 0
    s = dict(NOW, avail=4400 * E18)
    assert u.sizes(s, roomy + [t[1]])[0] == 3960 * E18 and len(u.sizes(s, roomy)) <= u.MAX_SIMS and u.sizes(s, t[:1]) == []
    assert u.max_pay_for(48_000 * E18, dict(NOW, price=PRICE)) == E18


def test_state_parse():
    w = lambda *v: b"".join((x % 2 ** 256).to_bytes(32, "big") for x in v)  # noqa: E731
    r = [w(NOW["sqrt"], 108187, 81, 150, 150, 1), w(NOW["avail"]), w(NOW["price"]), w(0x1111)]
    s = u.parse_state(r)
    assert s["sqrt"] == NOW["sqrt"] and s["avail"] == NOW["avail"] and s["last"].endswith("1111") and u.edge_bps(s) < 0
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
    assert u.LOG_CHUNK * u.FWD_CHUNKS > u.STUDY_EVERY_SEC / 3.9 * 2                                                  # ブロックの進みに追いつける


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"MezoRedeemArb": solc_json(UNITDIR / "live" / "Contract.sol")["MezoRedeemArb"]})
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
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--block-base-fee-per-gas", "0", "--gas-price", "1500000"])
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


@pytest.fixture(params=["btc_is_token0", "btc_is_token1"])
def market(anvil, request, monkeypatch):
    """MUSD がプールで 0.98 ドルの市場。プールの token0・token1 の順は両方試す（Mezo の本物は BTC が token0）。"""
    e = anvil
    btc, musd = e.deploy("Token"), e.deploy("Token")
    tm = e.deploy("MockTrove", ["address", "address", "uint256", "uint256", "uint256"], [musd, btc, PRICE, LAST_DEBT, PREV_DEBT])
    order = [btc, musd] if request.param == "btc_is_token0" else [musd, btc]
    pool = e.deploy("MockPool", ["address", "address", "address", "uint256"], order + [btc, PX])
    e.tx(musd, "mint(address,uint256)", ["address", "uint256"], [pool, POOL_MUSD])
    for k, v in {"RELAY": e.url, "TROVE_MANAGER": tm, "SORTED": tm, "FEED": tm, "HINTS": tm, "STABLE": musd, "POOL": pool, "BTC": btc,
                 "MULTICALL3": e.deploy("Multicall")}.items():
        monkeypatch.setattr(u, k, v)
    bot = e.deploy("MezoRedeemArb", ["address", "address"], [e.admin, btc])
    return {"e": e, "btc": btc, "musd": musd, "tm": tm, "pool": pool, "bot": bot, "order": request.param}


def _state():
    return u.parse_state(u.read_many(u.state_calls()))


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["MezoRedeemArb"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_unit_finds_simulates_and_real_tx_pays_owner(market):
    """単位が見つけた依頼（minProfit 入り）を、デプロイした契約に本当に送る：利益は試算と同じ額が owner へ、契約には何も残らない。"""
    m, e = market, market["e"]
    if m["order"] == "btc_is_token1":
        pytest.skip("単位の値段の読み方は BTC が token0 の形だけ（本物の Mezo と同じ）。逆の順は契約だけを下のテストで確かめる")
    s = _state()
    assert 90 < u.edge_bps(s) < 100
    r = u.step({})
    assert r["sim_positive_step"] == r["positive"] == 1 and r["fail_kind"] == {} and r["errors"] == 0, r
    amt = 3960 * E18                                                           # 末尾（2,300）を閉じ、残り 1,660 を次の一部に。プールの 9 割
    assert r["candidate"]["amount"] == 3960.0 and [c["amount"] for c in r["candidates"]][0] == 3960.0
    pay = amt * E18 // PX * 1_000_000 // 997_000 + 1
    want = amt * E18 // PRICE * 9925 // 10000 - pay                            # 償還 0.75% とプール 0.3% の後
    assert r["candidate"]["profit_btc"] == pytest.approx(want / E18, rel=1e-6) and 0 < r["est_net_usd"] < 38, r      # ガス代は anvil の値段しだい
    before, pool0 = e.bal(m["btc"], e.admin), e.bal(m["btc"], m["pool"])
    rc = e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))
    assert rc["status"] == "0x1" and e.bal(m["btc"], e.admin) - before == pytest.approx(want, rel=1e-9)
    assert e.bal(m["btc"], m["pool"]) - pool0 == pay                           # プールには払う額ちょうど
    assert e.bal(m["btc"], m["bot"]) == e.bal(m["musd"], m["bot"]) == 0 and int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    # 取った後：プールの MUSD は 440 に減り、末尾の Trove は余地が残る。単位は次の回も正しく動く（同じ機会を数え直さない）
    assert u.step({})["errors"] == 0


@need_evm
def test_same_gap_is_counted_once(market):
    if market["order"] == "btc_is_token1":
        pytest.skip("上と同じ")
    st = {}
    rs = [u.step(st) for _ in range(3)]
    assert [r["positive"] for r in rs] == [1, 0, 0] and [len(r.get("intents", [])) for r in rs] == [1, 0, 0]   # 依頼も出し直さない


@need_evm
def test_contract_profit_and_reverts(market):
    m, e = market, market["e"]
    s = dict(_state(), price=PRICE)
    amt = 300 * E18
    max_pay = u.max_pay_for(amt, s)

    def why(data, frm=None, to=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": to or m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data[:10], u.classify_revert(x.value)
    ok = u.redeem_data(amt, max_pay)
    got = int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + ok.hex()}, "latest"]), 16)
    pay = amt * E18 // PX * 1_000_000 // 997_000 + 1
    assert got == amt * E18 // PRICE * 9925 // 10000 - pay > 0                 # どちらの順のプールでも同じ額
    assert int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + u.redeem_data(amt, max_pay, got).hex()}, "latest"]), 16) == got
    assert why(u.redeem_data(amt, max_pay, got + 1))[1] == ("sim_negative", "NotEnoughProfit")
    assert why(ok, frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    assert why(u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["btc"], 1]), frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    # プールになりすまして呼び返しだけを呼ぶ
    poke = u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""])
    assert why(poke, to=m["pool"])[0] == "0x" + u.sel("BadCallback()").hex()
    # 払う上限が足りない・末尾の Trove の余地（500）を超える一部だけの償還・プールにある量より多い
    assert why(u.redeem_data(amt, pay - 1))[1] == ("sim_revert_swap", "PayTooMuch")
    assert why(u.redeem_data(600 * E18, max_pay * 2))[1] == ("sim_revert_protocol", "req:TroveManager: Unable to redeem any amount")
    assert why(u.redeem_data(POOL_MUSD + E18, max_pay * 20))[1] == ("sim_revert_route", "BadPlan")
    # 半分しか焼かれない償還 → MUSD が手元に残るので取り消し
    e.tx(m["tm"], "setHalf(bool)", ["bool"], [True])
    assert why(ok)[1] == ("sim_revert_protocol", "RedeemShort")
    e.tx(m["tm"], "setHalf(bool)", ["bool"], [False])
    # BTC が上がって差が無い → プールへの払いが償還の受け取りを超え、取り消し。単位は試算もしない
    e.tx(m["tm"], "setPrice(uint256)", ["uint256"], [52_000 * E18])
    assert why(u.redeem_data(amt, max_pay))[0] != ""
    if m["order"] == "btc_is_token0":
        r = u.step({})
        assert r["fail_kind"] == {"no_opportunity": 1} and r["opportunities"] == 0 and r["edge_bps"] < 0
