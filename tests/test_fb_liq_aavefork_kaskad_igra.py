"""bots/fb_liq_aavefork_kaskad_igra のテスト（Igra の Kaskad の清算。売り場 ZealousSwap から先に受け取り、呼び返しの中で清算する）。

前半はネットワークなし。後半は anvil に Aave 型のまね・ZealousSwap 型の組のまね（contracts/test/Mocks.sol）と、清算の契約そのもの（contracts/Liquidator.sol）を置き、
単位が作る calldata を流す（anvil・solc が無ければ飛ばす）。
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
NAME = "fb_liq_aavefork_kaskad_igra"
UNITDIR = ROOT / "bots" / NAME
E18, E6 = 10 ** 18, 10 ** 6


def load():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    return load()


def A(n):
    return "0x%040x" % n


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.NAME == NAME and u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/igra"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "chain: igra", "exploration_only: false", "guarantor: atomic_revert", "expectation:"):
        assert key in man
    head = src[:src.index('"""', 3)]
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "まねた相手", "本番に要る残り", u.EARNERS[0], u.EVIDENCE_TX):
        assert w in head
    assert "@@" not in src and "127.0.0.1:8545/live" not in src and "\r" not in src
    # paper のみ：live/ は付けていない。依頼も出さない
    assert not (UNITDIR / "live").exists() and u.SEND_INTENTS is False and u.deployed() is None


def test_amount_in_matches_the_earners_swap(u):
    """相手の取引 0x8c232f6c… の 1 ブロック前の残高と出入り（USDC 109.028906 を受け取り、WiKAS 4,731.552… を払った）を、手数料 0.3% の式が再現する。"""
    r_wikas, r_usdc = 0x1b918cdb1553c3619832, 0xb9d8c03d
    paid = 4731552144603948851433
    exact = r_wikas * 109028906 * 1000 // ((r_usdc - 109028906) * 997) + 1
    assert abs(exact - paid) * 10 ** 9 < paid            # 式そのものは 10 億分の 1 以内で合う
    got = u.amount_in(109028906, r_wikas, r_usdc)
    assert exact < got <= exact + exact * u.PAY_MARGIN_BPS // 10000 + 2      # 余裕は 0.01% だけ
    assert u.amount_in(r_usdc, r_wikas, r_usdc) is None and u.amount_in(0, r_wikas, r_usdc) is None      # 売り場より大きい額は作らない


def test_run_data_is_the_contract_call(u):
    d = u.run_data(u.WNATIVE, u.USDC, A(7), 123, u.EVIDENCE_PAIR, 456, 0)
    assert d[:4] == u.sel("run(address,address,address,address,address,uint256,uint256,uint256,address)")
    pool, pair, coll, debt, user, repay, pay, minp, ref = decode(["address"] * 5 + ["uint256"] * 3 + ["address"], d[4:])
    assert (pool.lower(), pair.lower(), coll.lower(), debt.lower(), user.lower()) == (u.POOL, u.EVIDENCE_PAIR, u.WNATIVE, u.USDC, A(7))
    assert (repay, pay, minp, ref.lower()) == (123, 456, 1, u.ZERO)          # 最低利益は 0 にしない


def test_min_profit_floor_covers_gas(u):
    assert u.min_profit_floor(1000, 10.0, 1.0) == 500             # 半分
    assert u.min_profit_floor(1000, 10.0, 5.0) == 751             # ガス代の 1.5 倍
    assert u.min_profit_floor(1000, 10.0, 50.0) == 1000           # 試算の利益は超えない


def test_classify_revert(u):
    err = lambda data: u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + data.hex()})  # noqa: E731
    s = lambda t: u.E_STRING + encode(["string"], [t])  # noqa: E731
    assert u.classify_revert(err(s("45"))) == ("sim_revert_protocol", "aave_45")
    assert u.classify_revert(err(s("ZealousSwap: K"))) == ("sim_revert_swap", "ZealousSwap: K")
    tf = u.E_TOKEN + encode(["address"], [u.WNATIVE])
    assert u.classify_revert(err(tf), u.WNATIVE) == ("sim_negative", "coll_short")
    assert u.classify_revert(err(tf), u.WETH) == ("sim_revert_swap", "token_failed")
    assert u.classify_revert(u.RpcError({"code": 3, "message": "execution reverted"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(RuntimeError("connection reset"))[0] == "rpc_denied"


def test_multicall_reads_one_by_one(u, monkeypatch):
    """Igra には Multicall3 が無い：1 件ずつ読み、取り消しは ok ＝ False、通信の失敗は上げる。"""
    def rpc(method, params, timeout=20):
        to = params[0]["to"]
        if to == A(2):
            raise u.RpcError({"code": 3, "message": "execution reverted"})
        if to == A(3):
            raise u.RpcError({"code": -32000, "message": "rate limit"})
        return "0x" + (7).to_bytes(32, "big").hex()
    monkeypatch.setattr(u, "rpc", rpc)
    assert u.multicall([(A(1), b"\x01"), (A(2), b"\x01")]) == [(True, (7).to_bytes(32, "big")), (False, b"")]
    with pytest.raises(u.RpcError):
        u.multicall([(A(3), b"\x01")])


def test_step_without_relay_reports_error(u, monkeypatch):
    monkeypatch.setattr(u, "RELAY", "http://127.0.0.1:9/paper/igra")
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and r["positive"] == 0 and "intents" not in r


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(200):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
    arts.update(solc_json(UNITDIR / "contracts" / "Liquidator.sol"))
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


@pytest.fixture
def env(u, chain, monkeypatch):
    """担保 C（18 桁・オラクル 100 ドル）、借入 D（6 桁・1 ドル）。清算の上乗せ 10%。売り場は C 1,000 枚・D 98,000 枚（C が 2% 安い）。借り手は借金 1,000 D・担保 12 C。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]
    sel = u.sel

    def tx(d, ok=True):
        r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(8_000_000), **d}]))
        assert (r["status"] == "0x1") is ok
        return r

    def d(name, types=(), args=()):
        return tx({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(to, sig, types=(), args=()):
        return tx({"to": to, "data": "0x" + (sel(sig) + encode(list(types), list(args))).hex()})

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + (sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    c, x = d("Token", ["uint8"], [18]), d("Token", ["uint8"], [6])
    pool = d("MockPool")
    ac, vd = d("Token", ["uint8"], [18]), d("Token", ["uint8"], [6])
    mint = lambda tok, to, a: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, a])  # noqa: E731
    for asset, px, a, v in ((c, 100, ac, A(0)), (x, 1, d("Token", ["uint8"], [6]), vd)):
        t(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [asset, px * 10 ** 8, a, v])
    pair = d("MockZealousPair", ["address", "address"], [c, x])
    for tok, to, a in ((c, pool, 10 ** 6 * E18), (c, pair, 1000 * E18), (x, pair, 98_000 * E6)):
        mint(tok, to, a)
    t(pair, "sync()")
    who = A(0xB0B)
    mint(vd, who, 1000 * E6)
    mint(ac, who, 12 * E18)
    t(pool, "setUnhealthy(address,bool)", ["address", "bool"], [who, True])
    for k, v in (("RELAY", url), ("POOL", pool), ("EVIDENCE_PAIR", pair), ("WNATIVE", c), ("USDC", x), ("STABLES", (x,)), ("CASH_OK", (c,)), ("SEED_USERS", (who,)), ("EVIDENCE_ASSETS", (c, x))):
        monkeypatch.setattr(u, k, v)
    pr = {"coll": c, "debt": x, "amount": 1000 * E6, "debt_dec": 6, "debt_usd": 1000.0, "coll_usd": 1200.0}
    return {"u": u, "url": url, "d": d, "t": t, "tx": tx, "mint": mint, "bal": bal, "me": me, "c": c, "x": x, "pool": pool, "pair": pair, "who": who, "pr": pr}


def go(env):
    rv, now = [], time.time()
    return env["u"].simulate({}, env["who"], env["pr"], now, now + 60, rv), rv


@need_evm
def test_embedded_runtime_is_the_contract(u, chain):
    """埋め込んだバイトコード＝ contracts/Liquidator.sol を今コンパイルしたもの（owner の所だけ DRY_OWNER、末尾のメタデータは除く）。"""
    now, got = chain[1]["KaskadIgraLiquidator"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_simulated_profit_is_what_the_owner_really_gets(env):
    """試算の儲け（NoProfit の額）＝ 本当に置いた契約で owner の残高が増える額。契約には何も残らない。最低利益に 1 足りなければ全部取り消し。"""
    u = env["u"]
    best, rv = go(env)
    assert best and best["sendable"] and best["venue"] == env["pair"]
    assert best["amount"] == 500 * E6                      # 半分（1/2）がいちばん良い。それより小さい額は利益が小さい
    # 500 D を返すと担保 5.5 C。売り場に払うのは getAmountIn（＋余裕）。残りが利益
    pay = u.amount_in(500 * E6, 1000 * E18, 98_000 * E6)
    assert best["pay_in"] == pay and best["profit"] == 55 * E18 // 10 - pay and 3 * E18 // 10 < best["profit"] < 4 * E18 // 10
    gas, src = u.gas_of(best["data"])
    assert src == "estimate" and gas > 100_000
    liq = env["d"]("KaskadIgraLiquidator", ["address"], [env["me"]])
    args = (env["c"], env["x"], env["who"], best["amount"], best["venue"], best["pay_in"])
    with pytest.raises(RuntimeError):
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": liq, "data": "0x" + u.run_data(*args, best["profit"] + 1).hex()}, "latest"])
    before = env["bal"](env["c"], env["me"])
    env["tx"]({"to": liq, "data": "0x" + u.run_data(*args, best["profit"]).hex()})
    assert env["bal"](env["c"], env["me"]) - before == best["profit"]
    assert env["bal"](env["c"], liq) == 0 and env["bal"](env["x"], liq) == 0
    assert env["bal"](env["x"], env["pool"]) == 500 * E6       # 返済は Pool に届いた


@need_evm
def test_only_owner_and_only_the_named_pair_can_call(env):
    u = env["u"]
    liq = env["d"]("KaskadIgraLiquidator", ["address"], [A(0xABC)])          # owner は別の人
    data = u.run_data(env["c"], env["x"], env["who"], 500 * E6, env["pair"], 52 * E18 // 10, 1)
    with pytest.raises(RuntimeError) as e:
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": liq, "data": "0x" + data.hex()}, "latest"])
    assert u.sel("NotOwner()").hex() in str(e.value)
    cb = u.sel("zealousSwapCall(address,uint256,uint256,bytes)") + encode(["address", "uint256", "uint256", "bytes"], [liq, 0, 0, b""])
    with pytest.raises(RuntimeError) as e:
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": liq, "data": "0x" + cb.hex()}, "latest"])
    assert u.sel("BadCaller()").hex() in str(e.value)
    with pytest.raises(RuntimeError):                     # ETH は受け取らない
        _rpc(env["url"], "eth_call", [{"from": env["me"], "to": liq, "value": "0x1"}, "latest"])


@need_evm
def test_healthy_borrower_and_shallow_pool_are_not_counted(env):
    u = env["u"]
    env["t"](env["pool"], "setUnhealthy(address,bool)", ["address", "bool"], [env["who"], False])
    best, rv = go(env)
    assert best is None and ("sim_revert_protocol", "aave_45") in rv
    env["t"](env["pool"], "setUnhealthy(address,bool)", ["address", "bool"], [env["who"], True])
    # 売り場の C が 5% 安くなる（D を抜く）と、上乗せ 10% でも 0.3% の手数料と値幅で利益が減る。12% 安ければ赤字 → 数えない
    pair2 = env["d"]("MockZealousPair", ["address", "address"], [env["c"], env["x"]])
    env["mint"](env["c"], pair2, 1000 * E18)
    env["mint"](env["x"], pair2, 88_000 * E6)
    env["t"](pair2, "sync()")
    u.EVIDENCE_PAIR = pair2
    best, rv = go(env)
    assert best is None and rv and all(k == "sim_negative" for k, _ in rv)


@need_evm
def test_step_counts_once_and_sends_nothing(env):
    """単位の step を通しで流す：割れた借り手を 1 回だけ数え、paper のみなので依頼は出さない。"""
    u = env["u"]
    state = {}
    r = u.step(state)
    assert r["errors"] == 0, r
    assert r["reserves"] == 2 and r["unhealthy_accounts"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and r["est_net_usd"] > 30 and "intents" not in r and r["no_contract"] == 1
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["paid"] == env["c"] and c["venue"] == env["pair"] and c["gas_src"] == "estimate"
    assert abs(c["profit_usd"] - (55 * E18 // 10 - u.amount_in(500 * E6, 1000 * E18, 98_000 * E6)) / E18 * 100) < 1e-6
    r2 = u.step(state)
    assert r2["errors"] == 0 and r2["sim_positive_step"] == 0 and r2["positive"] == 0 and r2["sim_positive_now"] == 1 and "intents" not in r2
