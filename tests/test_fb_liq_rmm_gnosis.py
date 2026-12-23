"""bots/fb_liq_rmm_gnosis のテスト（ネットワークなし）。契約は anvil の中の偽の係・売り場・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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

ROOT = Path(__file__).resolve().parents[1]
UNIT = "fb_liq_rmm_gnosis"
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/gnosis" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: gnosis", u.HELPER, *u.EARNERS):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "take" and cfg["chains"] == ["gnosis"]
    assert [a.lower() for a in cfg["args_gnosis"]] == [u.VAULT, u.HELPER, u.POOL, u.YAM, u.CURVE, u.WXDAI, u.USDC, u.A_RTW]
    assert ai_live.static_check(sol, "take") == []
    assert ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert set(u.CASH) <= set(ai_live.CASH["gnosis"])            # 利益は送る係が換金できると認める通貨だけ


def test_embedded_lists():
    assert len(u.USERS) == len(set(u.USERS)) > 1000 and all(len(a) == 42 for a in u.USERS)
    assert len(u.OFFERS) == len(set(u.OFFERS)) and {251479, 251480} <= set(u.OFFERS) and max(u.OFFERS) <= u.OFFER_TOP
    assert u.T_LIQ == "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"      # 12-23 に本物のログで使った印


POOLS = {"0x%040x" % (i + 1): (100.0 + i, 10.0, 50.0, "0x%040x" % (900 + i)) for i in range(8)}      # 売値は帳簿の 20〜21%


def test_plan_math():
    # 1 つのプールで m まで売ると、売った後の売値 ÷ 帳簿 が m になる
    t, x, out, nom = u.curve_at(0.15, {"0x01": (100.0, 10.0, 50.0, "")})[0]
    k = u.V2_KEEP
    assert k * 100 * 10 / (10 + k * x) ** 2 / 50 == pytest.approx(0.15) and nom == pytest.approx(x * 50)
    assert u.pay([(100_000, 1, 10.0), (200_000, 2, 10.0)], 15.0) == (pytest.approx(2.0), [(1, 100_000, 10.0), (2, 200_000, 5.0)])
    assert u.pay([(100_000, 1, 10.0)], 15.0) is None
    have = {t: 10 ** 20 for t in POOLS}
    p = u.best_plan(POOLS, [(120_000, 7, 1e6)], 1.0, have, 1e9, 18)
    assert p["gain"] > 0 and p["m"] == pytest.approx(0.12 / 1.1, rel=0.05) and [r[0] for r in p["rows"]] == sorted(POOLS)     # 番地の昇順
    assert p["cover"] == pytest.approx(p["nominal"] / 1.1)
    # 高い売り注文では案が無い。安いほど利益が増える
    assert u.best_plan(POOLS, [(240_000, 7, 1e6)], 1.0, have) is None
    assert u.best_plan(POOLS, [(100_000, 7, 1e6)], 1.0, have)["gain"] > p["gain"]
    # 返せる額・種類の数・売り注文の量の上限を守る
    assert u.best_plan(POOLS, [(120_000, 7, 1e6)], 1.0, have, 20.0)["cover"] <= 20.0
    assert len(u.best_plan(POOLS, [(120_000, 7, 1e6)], 1.0, have, 1e9, 3)["rows"]) == 3
    assert u.best_plan(POOLS, [(120_000, 7, 30.0)], 1.0, have)["cover"] <= 30.0
    # 持ち物に余りが無いものは最後に置かない（契約が最後だけ 2% 多く書くため）
    last = sorted(POOLS)[-1]
    q = u.best_plan(POOLS, [(120_000, 7, 1e6)], 1.0, {**have, last: 2 * 10 ** 17})
    assert q["rows"][-1][0] != last


def test_caps_and_floor():
    assert u.cap_of(["0x", 1000 * E18, 0, 0.96], u.WXDAI) == pytest.approx(495) and u.cap_of(["0x", 0, 1000 * 10 ** 6, 0.94], u.USDC) == pytest.approx(990)
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 10}) == 500 and u.min_profit_for({"profit_raw": 1000, "cost_raw": 400}) == 600
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 900}) == 1000


def test_errors_are_counted_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Max retries exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


# ---------- anvil ----------

HTTP = requests.Session()      # 接続を使い回す（毎回つなぐと、全テストを同時に動かしたときに PC のポートが尽きる）


def _rpc(url, m, p):
    j = HTTP.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["RmmLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["RmmLiquidator"]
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

    def send(self, to, data, frm=None, value=0):
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(),
                                                                     "gas": hex(u.SIM_GAS), "value": hex(value)}]))

    def tx(self, to, sig, *args, value=0):
        types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
        assert self.send(to, u.sel(sig) + encode(types, list(args)), value=value)["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def why(self, to, data, frm=None):
        """取り消しの中身（最初の 4 バイト）。"""
        j = HTTP.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(u.SIM_GAS)}, "latest"]}, timeout=10).json()
        return bytes.fromhex(j["error"]["data"][2:10])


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


SELLER_IDS = (11, 12)


@pytest.fixture
def market(anvil, monkeypatch):
    """不動産トークン 6 種類（帳簿 50 ドル、売り場では約 10 ドル）。預かり証は 0.12 で売られ、プールの流動性は空。"""
    e = anvil
    wx, usdc, ax, au, artw, dx, du = (e.deploy("Token") for _ in range(7))
    vault, lending, yam, fac = e.deploy("Vault"), e.deploy("Lending"), e.deploy("Yam"), e.deploy("Factory")
    curve = e.deploy("Curve", ["address"] * 2, [wx, usdc])
    helper = e.deploy("Helper", ["address"] * 2, [lending, artw])
    mint = lambda t, to, x: e.tx(t, "mint(address,uint256)", to, x)  # noqa: E731
    mint(wx, vault, 10 ** 24)
    mint(wx, curve, 10 ** 24)
    mint(usdc, curve, 10 ** 12)
    e.tx(lending, "set(address,address,uint256)", wx, ax, 99_985_213)
    e.tx(lending, "set(address,address,uint256)", usdc, au, 99_974_168)
    e.tx(helper, "setDec(address,uint256)", wx, 18)
    e.tx(helper, "setDec(address,uint256)", usdc, 6)
    bad, good = "0x" + "b1" * 20, "0x" + "b2" * 20
    toks, pairs = [], []
    for i in range(6):
        t = e.deploy("Token")
        p = e.deploy("V2", ["address"] * 2, sorted([t, usdc]))
        mint(t, p, 10 * E18)
        mint(usdc, p, (100 + i) * 10 ** 6)
        e.tx(p, "sync()")
        e.tx(fac, "set(address,address,address)", t, usdc, p)
        e.tx(helper, "add(address,uint256)", t, 5_044_000_000 + i * 1_000_003)
        for w in (bad, good):
            e.tx(helper, "give(address,address,uint256)", w, t, 50 * E18)
        toks.append(t)
        pairs.append(p)
    for w, h in ((bad, 92 * 10 ** 16), (good, 12 * 10 ** 17)):
        e.tx(lending, "setHf(address,uint256)", w, h)
        mint(dx, w, 5000 * E18)
        mint(du, w, 5000 * 10 ** 6)
    mint(ax, yam, 10 ** 22)
    mint(au, yam, 10 ** 10)
    debts = {wx: (ax, dx, 10 ** 18), usdc: (au, du, 10 ** 6)}
    for k, x in {"RELAY": e.url, "VAULT": vault, "POOL": lending, "ORACLE": lending, "YAM": yam, "CURVE": curve, "HELPER": helper, "FACTORY": fac,
                 "WXDAI": wx, "USDC": usdc, "A_XDAI": ax, "A_USDC": au, "A_RTW": artw, "D_XDAI": dx, "D_USDC": du, "DEBTS": debts, "USERS": [bad, good],
                 "OFFERS": list(SELLER_IDS), "OFFER_TOP": 12, "MULTICALL3": e.deploy("Multicall"), "CASH": {wx: 18}}.items():
        monkeypatch.setattr(u, k, x)
    real_setup = u.setup

    def setup(state, block="latest"):      # 本物は 623 種類。偽物は 6 種類なので、数の確かめだけ外す
        raw = bytes.fromhex(u.rpc("eth_call", [{"to": helper, "data": "0x4aeff5e2"}, "latest"])[2:])
        assert [a.lower() for a in u.decode(["address[]"], raw)[0]] == toks
        with pytest.raises(RuntimeError):
            real_setup(state, block)
        state.update({"tokens": {t: [p, (5_044_000_000 + i * 1_000_003) / 1e8] for i, (t, p) in enumerate(zip(toks, pairs))}, "setup_t": time.time()})
    monkeypatch.setattr(u, "setup", setup)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(2 * 10 ** 9) if m == "eth_gasPrice" else real(m, p, timeout))
    bot = e.deploy("RmmLiquidator", ["address"] * 9, [e.admin, vault, helper, lending, yam, curve, wx, usdc, artw])
    return {"e": e, "bot": bot, "wx": wx, "usdc": usdc, "ax": ax, "au": au, "artw": artw, "toks": toks, "pairs": pairs, "yam": yam, "vault": vault,
            "lending": lending, "helper": helper, "curve": curve, "bad": bad, "good": good}


def offer(m, i, debt, price, amount, buyer="0x" + "00" * 20):
    a, unit = (m["ax"], E18) if debt == "x" else (m["au"], 10 ** 6)
    m["e"].tx(m["yam"], "set(uint256,address,address,address,uint256,uint256,uint256)", i, a, m["usdc"], buyer, price, amount * unit, unit)


def e_left(m, i):
    return u.num(u.multi([(m["yam"], u.S_SHOW + u.word(i))])[0], 5)


def clean(m, who):
    return all(m["e"].bal(t, who) == 0 for t in (m["usdc"], m["ax"], m["au"], m["artw"], *m["toks"]))


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["RmmLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("debt", ["x", "u"])
def test_unit_finds_and_real_tx_pays_owner(market, debt):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は WXDAI で owner へ、契約にも owner にも換金できないものは残らない。"""
    m, e = market, market["e"]
    offer(m, 11, debt, 120_000, 5000)
    offer(m, 12, debt, 100_000, 5000, buyer="0x" + "77" * 20)                  # 買い手の決まった安い注文は使わない
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1 and r["unhealthy"] == 1, r
    c = r["candidate"]
    assert c["user"] == m["bad"] and c["debt"] == ("WXDAI" if debt == "x" else "USDC") and c["legs"] == 6
    assert c["profit_raw"] / E18 == pytest.approx(c["plan_usd"], rel=0.02) and c["profit_raw"] > 5 * E18
    before = e.bal(m["wx"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert e.bal(m["wx"], e.admin) - before == c["profit_raw"]
    assert clean(m, m["bot"]) and clean(m, e.admin) and e.bal(m["wx"], m["bot"]) == 0
    # 取った後は、プールの値段が下がって機会が無くなる
    assert u.step({}).get("intents") is None


@need_evm
def test_two_cheap_offers_are_used_in_order(market):
    m = market
    offer(m, 11, "x", 125_000, 5000)
    offer(m, 12, "x", 110_000, 20)
    r = u.step({})
    assert len(r["intents"]) == 1 and r["cheapest"]["WXDAI"][0][1] == 12
    assert m["e"].send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1" and clean(m, m["bot"])
    assert u.offers_now([12])[m["wx"]] == [] and e_left(m, 12) == 10                                    # 安い方は使い切った


@need_evm
def test_nothing_to_do(market):
    m, e = market, market["e"]
    offer(m, 11, "x", 300_000, 5000)                                            # 預かり証が高い
    offer(m, 12, "u", 300_000, 5000)
    r = u.step({})
    assert r["fail_kind"] == {"no_opportunity": 1} and "intents" not in r and "unhealthy" not in r      # 重い読み取りをしない
    offer(m, 11, "x", 120_000, 5000)
    e.tx(m["lending"], "setHf(address,uint256)", m["bad"], 11 * 10 ** 17)      # 割れた人がいない
    r = u.step({})
    assert r["fail_kind"] == {"no_route": 1} and "intents" not in r


@need_evm
def test_same_opportunity_is_not_sent_again_until_it_changes(market):
    m = market
    offer(m, 11, "x", 120_000, 5000)
    st = {}
    a, b = u.step(st), u.step(st)
    assert len(a["intents"]) == 1 and "intents" not in b and b["sim_positive_now"] == 1 and b["positive"] == 0
    st["episodes"][-1]["block"] -= u.RESEND_BLOCKS
    c = u.step(st)
    assert len(c["intents"]) == 1 and c["positive"] == 0                        # 出し直しても、数えるのは 1 回
    offer(m, 11, "x", 100_000, 5000)                                            # 値下げで利益が増えたら出し直す
    d = u.step(st)
    assert len(d["intents"]) == 1 and d["positive"] == 1


@need_evm
def test_rest_is_sent_right_after_the_first_one_lands(market, monkeypatch):
    """1 取引に入りきらない機会は、1 件目が通ったら待たずに続きを出す。"""
    m, e = market, market["e"]
    monkeypatch.setattr(u, "MAX_LEGS", 3)
    offer(m, 11, "x", 120_000, 5000)
    st, gains = {}, []
    for _ in range(2):
        r = u.step(st)
        assert len(r["intents"]) == 1 and r["positive"] == 1 and r["candidate"]["legs"] == 3
        gains.append(r["candidate"]["net_usd"])
        assert "intents" not in u.step(st)                                       # まだ通っていない間は出し直さない
        assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1" and clean(m, m["bot"])
    assert 0 < gains[1] < 1.1 * gains[0]


@need_evm
def test_new_offer_numbers_are_found(market):
    m = market
    offer(m, 15, "u", 120_000, 5000)
    r = u.step({})
    assert r["offer_top"] == 15 and len(r["intents"]) == 1


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    offer(m, 11, "x", 120_000, 5000)
    st = {}
    r = u.step(st)
    pools, offers = u.reserves(st), u.offers_now([11])
    gain, d, user, plan = u.plans_for(st, pools, offers, {m["wx"]: 0.99985213, m["usdc"]: 0.99974168})[0]
    job = u.job_of(plan, d, user, pools, offers)
    good = u.simulate(job, 10 ** 9)["profit_raw"]
    assert good == r["candidate"]["profit_raw"]
    data = lambda j=job, mp=0: u.take_data(j, mp)  # noqa: E731
    chg = lambda i, v: tuple(v if k == i else x for k, x in enumerate(job))  # noqa: E731
    assert e.why(m["bot"], data(mp=good + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")     # 1 足りなくても取り消し
    assert e.why(m["bot"], data(), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(chg(0, m["toks"][0]))) == u.sel("BadRoute()")
    assert e.why(m["bot"], data(chg(2, m["good"]))) == u.sel("HelperFailed(bytes)")             # 割れていない借り手
    assert e.why(m["bot"], data(chg(7, job[7][::-1]))) == u.sel("HelperFailed(bytes)")          # 番地の昇順でない
    half = [(i, p, a // 2) for i, p, a in job[6]]                                                # 預かり証が半分しか買えない → 返済に届かない
    assert e.why(m["bot"], data(chg(6, half))) == u.sel("SwapShort(uint256,uint256)")
    # 預かり証の番地を書き間違えても、引き出しは返す通貨の分を全部なので、利益は同じ・余りも出ない（余りの確かめは二重の守り）
    assert u.simulate(chg(1, m["au"]), 10 ** 9)["profit_raw"] == good
    fl = u.sel("flashLoan(address,address[],uint256[],bytes)") + encode(["address", "address[]", "uint256[]", "bytes"], [m["bot"], [m["wx"]], [1], b""])
    assert e.send(m["vault"], fl)["status"] == "0x0"                                             # 他人が始めたフラッシュローン
    e.tx(m["vault"], "setFee(uint256)", 1)                                                       # 手数料が付いても、その分を返して引き合う
    assert 0 < u.simulate(job, 10 ** 9)["profit_raw"] < good
    e.tx(m["vault"], "setFee(uint256)", 0)
    e.tx(m["curve"], "setCost(uint256)", 300_000)                                                # USDC との交換が悪い値段なら取り消し
    assert e.why(m["bot"], data()) != b""
    e.tx(m["curve"], "setCost(uint256)", 0)
    offer(m, 11, "x", 130_000, 5000)                                                             # 売り手が値上げした後
    assert e.send(m["bot"], data())["status"] == "0x0" and clean(m, m["bot"])


@need_evm
def test_stranger_cannot_block_by_sending_dust(market):
    """だれかが契約に預かり証や USDC を送りつけても、止まらない（残りは全部売り切る）。"""
    m, e = market, market["e"]
    offer(m, 11, "x", 120_000, 5000)
    r = u.step({})
    for t in (m["artw"], m["usdc"], m["ax"]):
        e.tx(t, "mint(address,uint256)", m["bot"], 3)
    e.tx(m["wx"], "mint(address,uint256)", m["lending"], 3)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1" and clean(m, m["bot"])


@need_evm
def test_bought_amount_never_rounds_down(market):
    """利息の指数で丸めても、引き出せる量が買った量を下回らない（下回ると記録の上で 1 粒残り、送る係が止める）。"""
    m, e = market, market["e"]
    ray = 10 ** 27
    back = lambda a, idx: (((a * ray + idx // 2) // idx) * idx + ray // 2) // ray  # noqa: E731
    offer(m, 11, "u", 120_000, 5000)
    data = bytes.fromhex(u.step({})["intents"][0]["data"][2:])
    job = u.decode([u.JOB, "uint256"], data[4:])[0]
    asked = job[6][0][2]
    assert asked <= job[3] - 8                                                  # 増やしても、返した額（プールに戻る現金）を超えない
    down = [i for i in (ray + ray // 10 + k * 7_777_777_777_777_777_777_777 for k in range(400)) if back(asked, i) < asked][:2]
    assert len(down) == 2                                                       # 素直に買うと 1 粒減る指数
    for idx in down:
        snap = _rpc(e.url, "evm_snapshot", [])
        e.tx(m["lending"], "setIndex(address,uint256)", m["usdc"], idx)
        assert e.send(m["bot"], data)["status"] == "0x1"
        got = 5000 * 10 ** 6 - e_left(m, 11)
        assert asked < got <= asked + 8 and back(got, idx) >= got
        _rpc(e.url, "evm_revert", [snap])


def test_read_is_split_when_a_provider_refuses_the_gas(monkeypatch):
    """12-23：3,000 万ガスを断る提供元でも、半分ずつ 1,600 万で全部を順番どおりに読む。ほかの断りは今までどおり例外。"""
    seen = []

    def strict(method, params, timeout=20):
        gas = int(params[0]["gas"], 16)
        part = decode(["(address,bool,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[0]
        seen.append((len(part), gas))
        if gas > 17_000_000:
            raise u.RpcError({"code": -32000, "message": msg})
        return "0x" + encode(["(bool,bytes)[]"], [[(c[2] != b"\x00", c[2]) for c in part]]).hex()
    monkeypatch.setattr(u, "rpc", strict)
    calls = [("0x" + "11" * 20, bytes([i])) for i in range(7)]
    msg = "Block gas limit exceeded"
    assert u.multi(calls) == [b""] + [bytes([i]) for i in range(1, 7)]
    assert seen == [(7, u.READ_GAS), (4, u.READ_GAS_MIN), (3, u.READ_GAS_MIN)]
    msg = "rate limited"
    with pytest.raises(u.RpcError):
        u.multi(calls)
