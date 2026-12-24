"""bots/fb_keeper_curve_fees_eth のテスト。前半はネットワークなし。後半は anvil に FeeCollector・プール・トークンのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを動かして、報酬・下限・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
import calendar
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

UNIT = "fb_keeper_curve_fees_eth"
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
def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def state(**kw):
    s = {"epoch": 2, "fee": E18 // 100, "eth_usd": 1500.0, "held": {c: 0 for c in u.COINS}, "unread": 0, "pools": {p: {c: 0 for c in m} for p, m in u.POOLS}}
    return dict(s, **kw)


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.COLLECTOR):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "collect" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_COLLECT.hex()
    assert [a.lower() for a in cfg["args_ethereum"]] == [u.COLLECTOR]
    assert set(u.COINS) <= set(ai_live.CASH[u.CHAIN])                          # 受け取るのは換金できるお金だけ
    assert list(u.COINS) == sorted(u.COINS) and u.OLD_PROXY not in dict(u.POOLS)
    assert '"' + UNIT + '"' in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 12-24 17:00 に判定役が載せた（作った役は載せない）


def test_next_open_is_monday_utc():
    t = lambda *a: calendar.timegm((*a, 0, 0, 0))  # noqa: E731
    assert u.next_open(t(2026, 12, 22, 13)) == t(2026, 12, 28, 0)              # 火曜 → 次の月曜
    assert u.next_open(t(2026, 12, 21, 4)) == t(2026, 12, 21, 0)               # 月曜の間は今の回
    assert u.next_open(t(2026, 12, 21, 0)) == t(2026, 12, 21, 0) and u.next_open(t(2026, 12, 20, 23)) == t(2026, 12, 21, 0)


def test_choose_takes_only_what_pays_for_its_gas():
    big, small = u.POOLS[0][0], u.POOLS[1][0]
    gas = 3e-7                                                                 # 0.2 gwei × 1500 ドル
    s = state()
    s["pools"][big][u.USDC], s["pools"][small][u.USDC] = 60 * 10 ** 6, 10 ** 6   # 報酬 0.60 と 0.01 ドル
    pools, coins, est = u.choose(s, gas)
    assert pools == [big] and coins == [u.USDC]
    assert est == pytest.approx(0.6 - (u.GAS_BASE + u.GAS_POOL + u.GAS_COIN) * gas)
    s = state(held={u.DAI: 0, u.USDC: 0, u.WETH: E18 // 50, u.USDT: 0})        # もう移してある分だけでも取る（0.02 WETH の 1%）
    assert u.choose(s, gas)[:2] == ([], [u.WETH])
    assert u.choose(state(), gas)[1] == [] and u.choose(state(), gas)[2] < 0
    s["fee"] = 0
    assert u.choose(s, gas)[1] == []


def test_mins_cover_gas():
    assert u.mins_for([1000, 10], 1.0, 0.1) == [500, 5] and u.mins_for([1000], 1.0, 0.5) == [750]
    assert u.mins_for([1000], 1.0, 5.0) == [1000] and u.mins_for([1], 1.0, 0.1) == [1]


def test_step_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED) and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_study_race(monkeypatch):
    def log(b, tx, to, amt, coin=u.USDC):
        return {"blockNumber": hex(b), "transactionIndex": "0x1", "transactionHash": tx, "address": coin, "data": hex(amt),
                "topics": [u.T_TRANSFER, "0x" + u.pad(u.COLLECTOR).hex(), "0x" + u.pad(to).hex()]}
    who = "0x" + "11" * 20
    logs = [x for b, tx, a in ((50, "0xa", 500000), (250, "0xb", 500000), (400, "0xc", 500000), (410, "0xd", 20000))
            for x in (log(b, tx, who, a), log(b, tx, u.BURNER, a * 50))]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: [x for x in logs if int(p[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(p[0]["toBlock"], 16)])
    st = {"first_block": 100, "episodes": [{"block": 249, "gone_block": 250, "net_usd": 0.4, "coins": [u.USDC]}]}
    res = {"fail_kind": {}, "errors": 0}
    u.study(st, 1000, res, 1500.0)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1}
    assert st["taker_stats"] == {"n": 4, "reward_usd": 1.52, "small": 1}        # burner へ行く分は報酬に数えない
    assert [t["tx"] for t in st["takes"]] == ["0xa", "0xb", "0xc"] and st["takes"][1]["our_block"] == 249


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts.update({"CurveFeeKeeper": solc_json(UNITDIR / "live" / "Contract.sol")["CurveFeeKeeper"]})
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
    e = anvil
    coins = sorted((e.deploy("Token", ["uint256"], [d]), d) for d in (18, 6, 18, 6))
    six, eig = [c for c, d in coins if d == 6], [c for c, d in coins if d == 18]
    usdc, usdt, dai, weth = six[0], six[1], eig[0], eig[1]
    burner = "0x" + "bb" * 20
    fc = e.deploy("MockCollector", ["address"], [burner])
    other = e.deploy("Token", ["uint256"], [18])                                # 換金できないコイン（プールのもう片方）
    p1, p2 = (e.deploy("MockPool", ["address", "address", "address"], [other, c, fc]) for c in (usdc, usdt))
    for tok, to, amt in ((usdc, p1, 10 ** 12), (usdt, p2, 10 ** 12), (other, p1, 10 ** 24), (other, p2, 10 ** 24)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])
    e.tx(p1, "set(uint256,uint256)", ["uint256", "uint256"], [5 * E18, 63 * 10 ** 6])
    e.tx(p2, "set(uint256,uint256)", ["uint256", "uint256"], [0, 2 * 10 ** 5])
    e.tx(fc, "set(uint256,uint256)", ["uint256", "uint256"], [2, 12 * E18 // 1000])
    price = e.deploy("MockPrice", ["uint160"], [int((1e12 / 1500) ** 0.5 * 2 ** 96)])
    for k, x in {"RELAY": e.url, "COLLECTOR": fc, "BURNER": burner, "DAI": dai, "USDC": usdc, "WETH": weth, "USDT": usdt, "PRICE_POOL": price,
                 "MULTICALL3": e.deploy("Multicall"), "COINS": tuple(c for c, _ in coins), "DECIMALS": dict(coins),
                 "POOLS": ((p1, {usdc: 1}), (p2, {usdt: 1}))}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので、0.2 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(2 * 10 ** 8) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "fc": fc, "usdc": usdc, "usdt": usdt, "weth": weth, "other": other, "p1": p1, "p2": p2, "burner": burner,
            "bot": e.deploy("CurveFeeKeeper", ["address", "address"], [e.admin, fc])}


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["CurveFeeKeeper"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_unit_finds_simulates_and_real_tx_pays_owner(market):
    """単位が出した依頼を、デプロイした契約に本当に送る：報酬は owner へ、残りは本来の行き先へ、契約には何も残らない。"""
    m, e = market, market["e"]
    r = u.step({})
    assert r["sim_positive_step"] == r["positive"] == 1 and r["errors"] == 0 and r["fail_kind"] == {}, r
    assert r["candidate"]["pools"] == [m["p1"][:10]] and r["candidate"]["reward_usd"] == pytest.approx(0.756)    # 63 USDC の 1.2%。小さいプールは選ばない
    assert 0 < r["candidate"]["gas_usd"] < 0.1 and "gas_guess" not in r["candidate"]
    before = {c: e.bal(c, e.admin) for c in u.COINS}
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert {c: e.bal(c, e.admin) - before[c] for c in u.COINS} == {c: 756000 if c == m["usdc"] else 0 for c in u.COINS}
    assert e.bal(m["usdc"], m["burner"]) == 63 * 10 ** 6 - 756000 and e.bal(m["other"], m["fc"]) == 5 * E18      # 残りは決まった行き先
    assert e.bal(m["other"], e.admin) == 0 and all(e.bal(t, m["bot"]) == 0 for t in (*u.COINS, m["other"]))
    assert e.send(m["bot"], data)["status"] == "0x0"                                                           # もう無いので取り消し
    assert u.step({})["sim_positive_step"] == 0


@need_evm
def test_already_moved_fees_are_collected_and_counted_once(market):
    m, e = market, market["e"]
    e.tx(m["p1"], "withdraw_admin_fees()")                                                                      # だれかが先に移しただけの状態
    st = {}
    r = [u.step(st) for _ in range(3)]
    assert [x["positive"] for x in r] == [1, 0, 0] and r[0]["candidate"]["pools"] == [] and all(x["intents"] for x in r)
    assert e.send(m["bot"], bytes.fromhex(r[2]["intents"][0]["data"][2:]))["status"] == "0x1"
    assert "gone_block" not in st["episodes"][0]
    u.step(st)
    assert "gone_block" in st["episodes"][0]


@need_evm
def test_reverts(market):
    m, e = market, market["e"]

    def why(data, frm=None):
        with pytest.raises(u.RpcError) as x:
            u.rpc("eth_call", [{"from": frm or e.admin, "to": m["bot"], "data": "0x" + data.hex()}, "latest"])
        return x.value.data, u.classify_revert(x.value)
    ok = ([m["p1"]], [m["usdc"]])
    assert why(u.collect_data(*ok, [756001]))[1] == ("sim_negative", "RewardShort")
    assert decode(["uint256", "uint256", "uint256"], bytes.fromhex(why(u.collect_data(*ok, [756001]))[0][10:])) == (0, 756000, 756001)
    assert why(u.collect_data(*ok), frm=e.other)[1] == ("sim_revert_route", "NotOwner")
    raw = lambda *a: u.S_COLLECT + encode(["address[]", "address[]", "uint256[]"], list(a))  # noqa: E731
    assert why(raw([], [], []))[1] == why(raw(*ok, [0]))[1] == why(raw(*ok, [1, 1]))[1] == ("sim_revert_route", "BadArgs")
    assert why(raw([], [m["weth"]], [1]))[1] == ("sim_negative", "RewardShort")                                 # 何も無いコイン
    pair = sorted((m["usdc"], m["usdt"]), reverse=True)
    assert "sorted" in why(raw([m["p1"], m["p2"]], pair, [1, 1]))[1][1]
    # プールが断る → 取り消し（単位は理由を残して依頼を出さない）
    e.tx(m["p1"], "close(bool)", ["bool"], [True])
    r = u.step({})
    assert r["fail_kind"] == {"sim_revert_protocol": 1} and "intents" not in r and r["candidate"]["result"] == "req:closed"
    e.tx(m["p1"], "close(bool)", ["bool"], [False])
    # 時期の外：単位は試算もしない。送っても取り消し
    e.tx(m["fc"], "set(uint256,uint256)", ["uint256", "uint256"], [4, E18 // 100])
    r = u.step({})
    assert r["fail_kind"] == {"no_opportunity": 1} and r["opportunities"] == 0 and r["waiting_usd"] == pytest.approx(63.2)
    assert "Wrong Epoch" in why(u.collect_data(*ok))[1][1]
