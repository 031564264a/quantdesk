"""bots/fb_keeper_musd_mezo のテスト。前半はネットワークなし。後半は anvil に MUSD の清算・プールのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを動かして、報酬の額・MUSD の売り・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_keeper_musd_mezo"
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
# テストの市場：本物（12-25）に近い形。末尾の Trove は負債 2,001 MUSD・担保 0.04665 BTC（割れる値段 約 47,183 ドル）、次は 3,135.6 MUSD・0.22638 BTC
PRICE = 49_700 * E18
PX = 49_919 * E18                          # プール：BTC 1 枚で買える MUSD
LAST = (2001 * E18, 46_650 * 10 ** 12)
PREV = (31_356 * 10 ** 17, 226_380 * 10 ** 12)
REWARD_COLL = LAST[1] // 200               # 担保の 0.5%
REWARD_SOLD = 200 * E18 * 997_000 // 1_000_000 * E18 // PX
WANT = REWARD_COLL + REWARD_SOLD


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
    for word in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：はい"):
        assert word in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.TROVE_MANAGER, u.MODEL):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "keep" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_KEEP.hex()
    assert [a.lower() for a in cfg["args_mezo"]] == [u.BTC]
    assert '"' + UNIT + '"' not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 自分では載せない


def test_liq_price_from_real_numbers():
    """12-25 の本物の値：末尾の Trove は健全度 115.94%・係の値段 49,731.7 ドル → 割れるのは 約 47,183 ドル（−5.1%）。"""
    t = {"addr": "0x" + "a7" * 20, "icr": 11594 * 10 ** 14, "debt": 2001 * E18, "coll": 46_650 * 10 ** 12}
    price = 497_317 * 10 ** 17
    assert u.liq_price(t, price) / E18 == pytest.approx(47183, abs=5) and u.drop_pct(t, price) == pytest.approx(5.12, abs=0.02)
    v = u.view(t, price)
    assert v["icr_pct"] == 115.94 and v["debt"] == 2001.0 and v["coll_btc"] == 0.04665
    assert u.drop_pct(dict(t, icr=105 * 10 ** 16), price) < 0                                     # もう割れている
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000


def test_const_feed_code_returns_the_price():
    code = u.const_feed_code(46_000 * E18)
    assert code.startswith("0x7f") and code.endswith("5f5260205ff3") and int(code[4:68], 16) == 46_000 * E18 and len(code) == 2 + 2 * 39
    ov = u.dry_override(feed_price=E18)
    assert set(ov) == {u.DRY_ADDR, u.FEED} and set(u.dry_override()) == {u.DRY_ADDR}             # 本番の試算では係に触らない


def test_step_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_gone_troves_are_judged():
    res = {"fail_kind": {}, "errors": 0}
    st = {"watch": {"0xa": {"first_block": 1, "broken_block": 5, "positive_block": 5}, "0xb": {"first_block": 1, "broken_block": 6},
                    "0xc": {"first_block": 1}, "0xd": {"first_block": 1}}}
    u.judge_gone(st, [{"addr": "0xd"}], 9, res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and list(st["watch"]) == ["0xd"] and res["fail_kind"] == {"race_lost": 1}
    assert [g["kind"] for g in st["gone"]] == ["won_race", "lost_race", "unknown"]


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"MezoLiquidateKeeper": solc_json(UNITDIR / "live" / "Contract.sol")["MezoLiquidateKeeper"]})
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def receipt(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        code = "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()
        r = self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": code, "gas": hex(6_000_000)}]))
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
    """まだ割れていない市場（BTC 49,700 ドル）。プールの token0・token1 の順は両方試す（Mezo の本物は BTC が token0）。"""
    e = anvil
    btc, musd = e.deploy("Token"), e.deploy("Token")
    tm = e.deploy("MockTrove", ["address", "address"] + ["uint256"] * 5, [musd, btc, PRICE, *LAST, *PREV])
    order = [btc, musd] if request.param == "btc_is_token0" else [musd, btc]
    pool = e.deploy("MockPool", ["address", "address", "address", "uint256"], order + [btc, PX])
    e.tx(btc, "mint(address,uint256)", ["address", "uint256"], [pool, 577 * 10 ** 14])           # 本物のプールの BTC は 0.0577 枚
    for k, v in {"RELAY": e.url, "TROVE_MANAGER": tm, "SORTED": tm, "FEED": tm, "STABLE": musd, "POOL": pool, "BTC": btc,
                 "MULTICALL3": e.deploy("Multicall")}.items():
        monkeypatch.setattr(u, k, v)
    bot = e.deploy("MezoLiquidateKeeper", ["address", "address"], [e.admin, btc])
    return {"e": e, "btc": btc, "musd": musd, "tm": tm, "pool": pool, "bot": bot}


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["MezoLiquidateKeeper"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_unit_waits_rehearses_then_real_tx_pays_owner(market):
    """割れる前：依頼なし・予行だけ通る。割れた後：単位の依頼（minProfit 入り）をデプロイした契約に本当に送る → 報酬は試算と同じ額が owner へ、契約には何も残らない。"""
    m, e = market, market["e"]
    st = {}
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["broken_now"] == 0 and r["positive"] == 0 and "intents" not in r and r["errors"] == 0, r
    assert r["nearest"]["trove"].endswith("1111") and r["nearest"]["drop_pct"] == pytest.approx(5.06, abs=0.05) and len(r["troves"]) == 2
    assert r["nearest"]["liq_price"] == pytest.approx(47183, abs=5)
    # 予行：係の値段だけ仮に下げる（anvil でも PriceFeed の中身を置き換える。まねでは TroveManager と同じ番地なので、ここでは FEED を別の番地にできない → 値段の置き換えは下の本番の形で確かめる）
    assert r["rehearsal"]["trove"].endswith("1111") and r["rehearsal"]["at_price"] == pytest.approx(47183 * 0.97, abs=5)
    r2 = u.step(st)
    assert r2["rehearsal"] == r["rehearsal"]                                   # 予行は 30 分に 1 回
    # BTC が 46,000 ドルに下がる → 末尾の Trove が割れる
    e.tx(m["tm"], "setPrice(uint256)", ["uint256"], [46_000 * E18])
    r = u.step(st)
    assert r["broken_now"] == 1 and r["opportunities"] == 1 and r["sim_positive_step"] == r["positive"] == 1 and r["fail_kind"] == {} and r["errors"] == 0, r
    c = r["candidates"][0]
    assert c["profit_btc"] == pytest.approx(WANT / E18, rel=1e-6) and 150 < r["est_net_usd"] < 195 and len(r["intents"]) == 1
    again = u.step(st)
    assert again["positive"] == 0 and "intents" not in again and again["sim_positive_now"] == 1    # 同じ Trove は 1 回だけ数え、依頼もすぐには出し直さない
    before, pool0 = e.bal(m["btc"], e.admin), e.bal(m["musd"], m["pool"])
    rc = e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))
    assert rc["status"] == "0x1" and e.bal(m["btc"], e.admin) - before == WANT
    assert e.bal(m["musd"], m["pool"]) - pool0 == 200 * E18                    # MUSD は全部プールへ
    assert e.bal(m["btc"], m["bot"]) == e.bal(m["musd"], m["bot"]) == 0 and int(_rpc(e.url, "eth_getBalance", [m["bot"], "latest"]), 16) == 0
    # 取った後：Trove は 1 つに減り、割れていない。見ていた Trove は「先にプラスを見ていた」と数える
    r = u.step(st)
    assert r["broken_now"] == 0 and len(r["troves"]) == 1 and r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["errors"] == 0, r


@need_evm
def test_lost_when_someone_else_liquidates_first(market):
    m, e = market, market["e"]
    st = {}
    u.step(st)
    e.tx(m["tm"], "setPrice(uint256)", ["uint256"], [46_000 * E18])
    e.tx(m["tm"], "liquidate(address)", ["address"], ["0x" + "00" * 18 + "1111"])              # 単位が見る前に、ほかの人が清算した
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 1} and r["positive"] == 0  # 割れた所を見ていないので unknown
    st2 = {"watch": {"0x" + "00" * 18 + "1111": {"first_block": 1, "broken_block": 2}}}
    assert u.step(st2)["race_cum"]["lost_race"] == 1                                             # 割れた所を見たのにプラスを見ていない → lost


@need_evm
def test_contract_profit_and_reverts(market):
    m, e = market, market["e"]
    last = "0x" + "00" * 18 + "1111"

    def why(data, frm=None, to=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": to or m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data[:10], u.classify_revert(x.value)

    def call(data):
        return int(u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + data.hex()}, "latest"]), 16)
    # 割れていない間は、プロトコルが断る
    assert why(u.keep_data(last))[1] == ("sim_revert_protocol", "req:TroveManager: nothing to liquidate")
    e.tx(m["tm"], "setPrice(uint256)", ["uint256"], [46_000 * E18])
    assert call(u.keep_data(last)) == WANT and call(u.keep_data(last, WANT)) == WANT            # どちらの順のプールでも同じ額
    assert why(u.keep_data(last, WANT + 1))[1] == ("sim_negative", "NotEnoughProfit")
    assert why(u.keep_data(last), frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    assert why(u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["btc"], 1]), frm=e.other)[0] == "0x" + u.sel("NotOwner()").hex()
    # プールになりすまして呼び返しだけを呼ぶ
    assert why(u.sel("poke(address)") + encode(["address"], [m["bot"]]), to=m["pool"])[0] == "0x" + u.sel("BadCallback()").hex()
    # 健全な Trove は清算できない
    assert why(u.keep_data("0x" + "00" * 18 + "2222"))[1] == ("sim_revert_protocol", "req:TroveManager: nothing to liquidate")
    # 売るトークンに BTC を指定・プールと合わないトークン
    bad = u.S_KEEP + encode(["address"] * 4 + ["uint256"], [m["pool"], m["tm"], m["btc"], last, 1])
    assert why(bad)[1] == ("sim_revert_route", "BadPlan")
    bad = u.S_KEEP + encode(["address"] * 4 + ["uint256"], [m["pool"], m["tm"], m["tm"], last, 1])
    assert why(bad)[1] == ("sim_revert_route", "BadPlan")
    # プールが MUSD を全部は買えない → MUSD が手元に残るので取り消し
    e.tx(m["pool"], "setCap(uint256)", ["uint256"], [150 * E18])
    assert why(u.keep_data(last))[1] == ("sim_revert_swap", "SellShort")
    e.tx(m["pool"], "setCap(uint256)", ["uint256"], [2 ** 255])
    assert call(u.keep_data(last)) == WANT


@need_evm
def test_rehearsal_with_replaced_feed(market, monkeypatch):
    """予行の形そのもの：係（PriceFeed）の中身だけを「決めた値段を返す」に置き換えた eth_call で、契約が通る。
    まねの TroveManager は値段を自分で持つので、係を別の番地に分けた形にはできない。ここでは置き換えた番地が値段を返すことだけを確かめる。"""
    m, e = market, market["e"]
    feed = "0x" + "fe" * 20
    monkeypatch.setattr(u, "FEED", feed)
    ov = u.dry_override(feed_price=46_000 * E18)
    got = int(u.rpc("eth_call", [{"to": feed, "data": "0x" + u.S_FETCH.hex()}, "latest", {feed: ov[feed]}]), 16)
    assert got == 46_000 * E18
    # 仮の番地に置いた契約（state override）でも、デプロイした契約と同じ額が出る
    e.tx(m["tm"], "setPrice(uint256)", ["uint256"], [46_000 * E18])
    profit, _ = u.simulate("0x" + "00" * 18 + "1111")
    assert profit == WANT
