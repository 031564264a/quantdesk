"""fb_keeper_thusd_eth（Threshold の thUSD の清算の報酬）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、TroveManager・PriceFeed・売り場のまね（bots/fb_keeper_thusd_eth/contracts/test/Mocks.sol）を置き、
共有の実行契約そのもの（live/shared/Executor.sol）に、単位が出した依頼をそのまま流す（anvil・solc が無ければ飛ばす。飛ばしたものは確かめたことにしない）。
"""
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
sys.path.insert(0, str(ROOT))
NAME = "fb_keeper_thusd_eth"
E18 = 10 ** 18


def load():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    return load()


def A(n):
    return "0x%040x" % n


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    d = ROOT / "bots" / NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/ethereum"
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "chain: ethereum", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：いいえ", "正直な限界"):
        assert w in src[:5000]
    for a in u.MODELS + (u.TROVE_MANAGER,):
        assert a in src[:5000] or a[:10] in src[:5000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["ethereum"]
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.PROFIT in {k.lower() for k in ai_live.CASH["ethereum"]}          # 利益の通貨は、送る係が換金できるお金と認めるもの


def test_addresses_are_lowercase_and_distinct(u):
    names = ("TROVE_MANAGER", "FEED", "THUSD", "TBTC", "WBTC", "CRVUSD", "USDC", "PROFIT", "CURVE_THUSD", "CURVE_CRVUSD", "CURVE_TBTC", "V3_USDC_WETH", "V3_TBTC_WBTC", "V3_WBTC_WETH")
    got = [getattr(u, n) for n in names]
    assert all(len(a) == 42 and a == a.lower() and int(a, 16) > 0 for a in got) and len(set(got)) == len(got)


@pytest.mark.parametrize("route", ["v3", "curve"])
def test_steps_sell_everything_that_arrives(u, route):
    """手順：最初が清算。届く thUSD・tBTC と途中のトークンは全部、実行時の残高を差し込んで売る。売り残しは owner へ。"""
    me = A(0xE1)
    steps, profit, low, sweep = decode(u.RUN_TYPES, u.run_data(A(5), route, 9, me)[4:])
    assert steps[0] == (u.TROVE_MANAGER, u.ZERO, u.ZERO, 0, u.cd("liquidate(address)", A(5)))
    assert profit == u.PROFIT and low == 9 and set(sweep) == {u.THUSD, u.CRVUSD, u.USDC, u.TBTC, u.WBTC}
    sold = [s[2] for s in steps[1:] if s[0] != s[2]]                      # 承認ではない手順が売る物
    assert sold == [u.THUSD, u.CRVUSD, u.USDC, u.TBTC, u.WBTC]
    for to, cb, tok, pos, data in steps[1:]:
        assert tok != u.ZERO and pos + 32 <= len(data)                    # 額はどれも残高の差し込み
        if data[:4] == u.sel("swap(address,bool,int256,uint160,bytes)"):
            to_, zero_for_one, amt, limit, inner = decode(["address", "bool", "int256", "uint160", "bytes"], data[4:])
            assert cb == to and pos == 68 and to_ == me and zero_for_one and limit == u.MIN_SQRT and inner == b""
        elif data[:4] == u.sel("approve(address,uint256)"):
            assert to == tok and cb == u.ZERO and pos == 36
        else:
            assert data[:4] == u.sel("exchange(int128,int128,uint256,uint256)") and cb == u.ZERO and pos == 68
            assert decode(["int128", "int128", "uint256", "uint256"], data[4:])[:2] == {u.CURVE_THUSD: (0, 1), u.CURVE_CRVUSD: (1, 0), u.CURVE_TBTC: (1, 0)}[to]
    # 承認の相手は、次に呼ぶ売り場
    for a, b in zip(steps, steps[1:]):
        if a[4][:4] == u.sel("approve(address,uint256)"):
            assert decode(["address", "uint256"], a[4][4:])[0] == b[0]
    assert (u.V3_TBTC_WBTC in [s[0] for s in steps]) == (route == "v3") and (u.CURVE_TBTC in [s[0] for s in steps]) == (route == "curve")


def test_distance_and_candidates(u):
    t = {"addr": A(1), "debt": 397_115 * E18, "coll": 1871 * E18 // 100, "icr": 0}
    p = 49_732 * E18
    assert abs(u.liq_price(t) / E18 - 23_347) < 5 and abs(u.drop_pct(t, p) - 53.05) < 0.1
    assert u.drop_pct(t, 20_000 * E18) < 0
    mk = lambda pct: {"icr": pct * 10 ** 16}  # noqa: E731
    assert u.is_candidate(mk(109), 200 * 10 ** 16) and not u.is_candidate(mk(110), 200 * 10 ** 16)
    assert u.is_candidate(mk(130), 140 * 10 ** 16) and not u.is_candidate(mk(145), 140 * 10 ** 16)      # 回復の状態：全体より低ければ候補
    assert not u.is_candidate(mk(130), 150 * 10 ** 16)


def test_min_profit_covers_gas(u):
    assert u.min_profit_for(1000, 100) == 500
    assert u.min_profit_for(200, 100) == 151
    assert u.min_profit_for(150, 100) is None and u.min_profit_for(0, 0) is None


def test_const_feed_code_returns_the_price(u):
    code = u.const_feed_code(123 * E18)
    assert code.startswith("0x7f") and code.endswith("5f5260205ff3") and int(code[4:68], 16) == 123 * E18
    assert u.FEED in u.dry_override(5) and list(u.dry_override()) == [u.DRY_ADDR]


def test_revert_names(u):
    step0 = u.E_STEP + encode(["uint256", "bytes"], [0, bytes.fromhex("08c379a0") + encode(["string"], ["TroveManager: nothing to liquidate"])])
    assert u.classify_revert(u.RpcError({"message": "execution reverted", "data": "0x" + step0.hex()})) == ("sim_revert_protocol", "step0:TroveManager: nothing to liquidate")
    step4 = u.E_STEP + encode(["uint256", "bytes"], [4, b""])
    assert u.classify_revert(u.RpcError({"message": "execution reverted", "data": "0x" + step4.hex()})) == ("sim_revert_route", "step4")
    assert u.classify_revert(ConnectionError("Max retries exceeded"))[0] == "rpc_denied"


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
    arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield url, arts
    p.terminate()


BTC_USD, ETH_USD = 40_000, 2_000
BORROWERS = (A(0xB1), A(0xB2), A(0xB3))


@pytest.fixture
def env(u, chain, monkeypatch):
    """設定に書いてある番地そのものに、まねの契約を置く。Trove は 3 つ：B1（借金 30,000・担保 1 tBTC ＝ 133%）・B2（借金 10,000・担保 1 ＝ 400%）・B3（借金 5,000・担保 2）。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

    def tx(d, ok=True):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(12_000_000), **d}])
        for _ in range(200):
            r = _rpc(url, "eth_getTransactionReceipt", [h])
            if r:
                break
            time.sleep(0.05)
        assert (r["status"] == "0x1") is ok
        return r

    def t(to, sig, *args):
        return tx({"to": to, "data": "0x" + u.cd(sig, *args).hex()})

    def put(name, at):
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.cd("balanceOf(address)", who).hex()}, "latest"]), 16)

    put("Multicall", u.MULTICALL3)
    put("Troves", u.TROVE_MANAGER)
    put("Feed", u.FEED)
    toks = (u.THUSD, u.TBTC, u.WBTC, u.CRVUSD, u.USDC, u.PROFIT)
    for x in toks:
        put("Token", x)
    # 売り場：（番地, 売る物, 受け取る物, num, den, Curve の i）
    venues = ((u.CURVE_THUSD, u.THUSD, u.CRVUSD, 99, 100, 0), (u.CURVE_CRVUSD, u.CRVUSD, u.USDC, 1, 10 ** 12, 1), (u.V3_USDC_WETH, u.USDC, u.PROFIT, 10 ** 12, ETH_USD, 0),
              (u.V3_TBTC_WBTC, u.TBTC, u.WBTC, 1, 10 ** 10, 0), (u.CURVE_TBTC, u.TBTC, u.WBTC, 98, 100 * 10 ** 10, 1), (u.V3_WBTC_WETH, u.WBTC, u.PROFIT, 10 ** 10 * BTC_USD, ETH_USD, 0))
    for v in venues:
        put("Venue", v[0])
        t(v[0], "set(address,address,uint256,uint256,int128)", *v[1:])
    t(u.V3_USDC_WETH, "setSqrt(uint160)", int((10 ** 12 / ETH_USD) ** 0.5 * 2 ** 96))
    t(u.TROVE_MANAGER, "init(address,address,address)", u.FEED, u.THUSD, u.TBTC)
    for who, debt, coll in zip(BORROWERS, (30_000, 10_000, 5_000), (1, 1, 2)):
        t(u.TROVE_MANAGER, "open(address,uint256,uint256)", who, debt * E18, coll * E18)
    t(u.FEED, "set(uint256)", BTC_USD * E18)
    monkeypatch.setattr(u, "RELAY", url)
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    return {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "toks": toks}


def reward_weth(coll_tbtc):
    """まねの売り場での受け取り：200 thUSD × 0.99 ÷ ETH の値段 ＋ 担保の 0.5% × BTC の値段 ÷ ETH の値段（Uniswap v3 の道）。"""
    return 200 * 99 * E18 // 100 // ETH_USD + coll_tbtc * E18 // 200 * BTC_USD // ETH_USD


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_healthy_troves_no_intent_but_rehearsal_passes(env):
    """割れていない間：距離が出る・依頼は出ない・成績に数えない。値段だけ仮に下げた予行は通り、額は報酬の式どおり。"""
    u = env["u"]
    u.RUNNER_CTX = {"executors": {"ethereum": env["ex"]}}
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["broken_now"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and "intents" not in r, r
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and r["n_troves"] == 3
    assert r["nearest"]["trove"] == BORROWERS[0] and r["nearest"]["liq_price"] == 33_000.0 and r["nearest"]["drop_pct"] == 17.5
    reh = r["rehearsal"]
    assert reh["result"] == "sim_ok" and reh["route"] == "v3" and reh["trove"] == BORROWERS[0] and reh["at_price"] == 32_010.0
    assert reh["profit_weth"] == round(reward_weth(1) / E18, 6)
    assert u.step(st)["rehearsal"]["t"] == reh["t"]                        # 予行は 30 分に 1 回
    for tok in env["toks"]:                                               # 予行は何も動かしていない
        assert env["bal"](tok, env["ex"]) == 0 and env["bal"](tok, env["me"]) == 0


@need_evm
def test_broken_trove_from_step_to_receipt(env):
    """値段が下がって B1 だけ割れる → 依頼 → 本物の共有の契約で通り、見込みどおりの WETH が owner に届き、契約に何も残らない → 消えた Trove は won。"""
    u = env["u"]
    u.RUNNER_CTX = {"executors": {"ethereum": env["ex"]}}
    st = {}
    u.step(st)
    env["t"](u.FEED, "set(uint256)", 32_000 * E18)                         # B1：32,000 ÷ 30,000 ＝ 106.7%
    r = u.step(st)
    assert r["errors"] == 0 and r["broken_now"] == 1 and r["opportunities"] == 1 and r["sim_positive_step"] == 1 and len(r["intents"]) == 1, r
    c = r["candidates"][0]
    assert c["trove"] == BORROWERS[0] and c["result"] == "sim_ok" and c["route"] == "v3" and c["gas_guess"] == 0
    assert c["profit_raw"] == reward_weth(1) == 199 * E18 // 1000           # 200 thUSD → 0.099 WETH、担保 1 tBTC の 0.5% ＝ 0.005 tBTC → 0.1 WETH
    assert r["intents"][0]["data"] == "0x" + u.run_data(BORROWERS[0], "v3", c["profit_raw"] // 2, env["ex"]).hex()      # 受け取り先は本物の共有の契約・最低利益は半分
    assert abs(r["est_net_usd"] - c["net_usd"]) < 0.001 and c["net_usd"] > 390 and c["gas"] > 100_000
    again = u.step(st)
    assert again.get("intents") is None and again["sim_positive_step"] == 0 and again["sim_positive_now"] == 1      # 同じ機会をすぐには出し直さない・二重に数えない
    before = env["bal"](u.PROFIT, env["me"])
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](u.PROFIT, env["me"]) - before == c["profit_raw"]
    for tok in env["toks"]:
        assert env["bal"](tok, env["ex"]) == 0
        assert tok == u.PROFIT or env["bal"](tok, env["me"]) == 0
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]}, ok=False)      # 2 回目は割れた Trove が無いので取り消し
    r = u.step(st)
    assert r["broken_now"] == 0 and r["n_troves"] == 2 and r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}, r
    assert r["gone"][-1]["trove"] == BORROWERS[0] and r["gone"][-1]["kind"] == "won_race"


@need_evm
def test_reverts_when_profit_falls_short(env):
    """依頼を出した後に売り場が悪くなる（WBTC → WETH が 1/1000）→ WETH の増分が minProfit に届かず、取引は取り消し（清算も起きない）。売り場が戻れば通る。"""
    u = env["u"]
    u.RUNNER_CTX = {"executors": {"ethereum": env["ex"]}}
    env["t"](u.FEED, "set(uint256)", 32_000 * E18)
    r = u.step({})
    data = r["intents"][0]["data"]
    before = env["bal"](u.PROFIT, env["me"])
    count = lambda: int(_rpc(env["url"], "eth_call", [{"to": u.TROVE_MANAGER, "data": "0x" + u.cd("getTroveOwnersCount()").hex()}, "latest"]), 16)  # noqa: E731
    env["t"](u.V3_WBTC_WETH, "set(address,address,uint256,uint256,int128)", u.WBTC, u.PROFIT, 10 ** 7 * BTC_USD, ETH_USD, 0)      # 0.099 ＋ 0.0001 ＜ 最低利益 0.0995
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    assert env["bal"](u.PROFIT, env["me"]) == before and env["bal"](u.THUSD, env["ex"]) == 0 and env["bal"](u.TBTC, env["ex"]) == 0
    assert count() == 3                                                    # 清算も取り消された
    env["t"](u.V3_WBTC_WETH, "set(address,address,uint256,uint256,int128)", u.WBTC, u.PROFIT, 10 ** 10 * BTC_USD, ETH_USD, 0)     # 売り場が戻れば同じ依頼が通る
    env["tx"]({"to": env["ex"], "data": data})
    assert env["bal"](u.PROFIT, env["me"]) - before == reward_weth(1) and count() == 2


@need_evm
def test_better_route_is_chosen_and_lost_race_is_counted(env):
    """Uniswap v3 の tBTC の売り場が悪い時は Curve の道を使う。割れたのに試算が通らないまま他人に取られたら lost。"""
    u = env["u"]
    u.RUNNER_CTX = {"executors": {"ethereum": env["ex"]}}
    st = {}
    u.step(st)
    env["t"](u.V3_TBTC_WBTC, "set(address,address,uint256,uint256,int128)", u.TBTC, u.WBTC, 1, 2 * 10 ** 10, 0)      # v3 は半値
    env["t"](u.FEED, "set(uint256)", 32_000 * E18)
    r = u.step(st)
    c = r["candidates"][0]
    assert c["route"] == "curve" and c["profit_raw"] == 200 * 99 * E18 // 100 // ETH_USD + E18 // 200 * 98 // 100 * BTC_USD // ETH_USD
    # 売り場を空にして（Curve の thUSD が売れない）試算が通らない状態で、他人が清算する
    st2 = {}
    u.step(st2)
    env["t"](u.CURVE_THUSD, "set(address,address,uint256,uint256,int128)", u.THUSD, u.CRVUSD, 99, 100, 5)
    env["t"](u.FEED, "set(uint256)", 9_000 * E18)                          # B2 も割れる（9,000 ÷ 10,000 ＝ 90%）
    r = u.step(st2)
    assert r["broken_now"] >= 1 and r["positive"] == 0 and r["fail_kind"].get("sim_revert_route", 0) >= 1 and "intents" not in r, r
    assert r["candidates"][0]["result"].startswith("step2")
    env["t"](u.TROVE_MANAGER, "liquidate(address)", BORROWERS[1])
    r = u.step(st2)
    assert r["race_cum"]["lost_race"] == 1 and r["fail_kind"].get("race_lost") == 1, r
