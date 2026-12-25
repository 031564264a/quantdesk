"""fb_redeem_fxb_eth（Frax の満期の券を池で買って額面で焼く）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、券・池・貸し手のまね（bots/fb_redeem_fxb_eth/contracts/test/Mocks.sol）を置き、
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
NAME = "fb_redeem_fxb_eth"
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
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：はい", "正直な限界"):
        assert w in src[:6000]
    for a in u.MODELS + (u.FXB, "0x738760e2f217bd8cf834aeca61ac72309a98345abbc230a87f70af9185c9df41"):
        assert a in src[:6000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["ethereum"]
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.PROFIT in {k.lower() for k in ai_live.CASH["ethereum"]}          # 利益の通貨は、送る係が換金できるお金と認めるもの
    assert u.MATURITY == 1798761600 and time.gmtime(u.MATURITY)[:6] == (2027, 1, 1, 0, 0, 0)
    assert (u.REHEARSE_AT - 1606824023) % 12 == 0 and 0 < u.REHEARSE_AT - u.MATURITY < 12      # 満期の後の最初のスロットの時刻


def test_addresses_are_lowercase_and_distinct(u):
    names = ("FXB", "FRAX", "USDC", "CURVE_FXB", "CURVE_FRAX_USDC", "V3_FRAX", "MORPHO", "V3_USDC_WETH", "MULTICALL3", "DRY_ADDR", "DRY_OWNER")
    got = [getattr(u, n) for n in names]
    assert all(len(a) == 42 and a == a.lower() and int(a, 16) > 0 for a in got) and len(set(got)) == len(got)
    assert u.PROFIT == u.USDC and set(u.SWEEP) == {u.FRAX, u.FXB}
    assert int(u.FRAX, 16) < int(u.USDC, 16)                                 # v3 の池で FRAX が token0（flash の 1 つ目の額）


def test_flash_steps(u):
    """flash の道：v3 の池から借りる（呼び返しはその池だけ）→ 中で 買う・焼く → 外で残りの FRAX を全部 USDC に。"""
    me, amt = A(0xE1), 45_000 * E18
    steps, profit, low, sweep = decode(u.RUN_TYPES, u.run_data(("flash", amt), 9, me)[4:])
    assert profit == u.USDC and low == 9 and set(sweep) == {u.FRAX, u.FXB} and len(steps) == 3
    to, cb, tok, pos, data = steps[0]
    assert to == cb == u.V3_FRAX and tok == u.ZERO and data[:4] == u.sel("flash(address,uint256,uint256,bytes)")
    rcpt, a0, a1, inner_raw = decode(["address", "uint256", "uint256", "bytes"], data[4:])
    assert rcpt == me and a0 == amt and a1 == 0
    b0, b1, inner = decode(["uint256", "uint256", u.STEP_T], inner_raw)       # 共有の契約が返す額を知るための形（README の表）
    assert (b0, b1) == (amt, 0) and len(inner) == 3
    assert inner[0] == (u.FRAX, u.ZERO, u.ZERO, 0, u.cd("approve(address,uint256)", u.CURVE_FXB, amt))
    assert inner[1] == (u.CURVE_FXB, u.ZERO, u.ZERO, 0, u.cd("exchange(int128,int128,uint256,uint256)", 0, 1, amt, amt))      # 買えた券が払った額より少なければ取り消し
    assert inner[2] == (u.FXB, u.ZERO, u.FXB, 36, u.cd("burn(address,uint256)", me, 0))                                   # 焼く枚数は実行時の残高
    assert steps[1] == (u.FRAX, u.ZERO, u.FRAX, 36, u.cd("approve(address,uint256)", u.CURVE_FRAX_USDC, 0))
    assert steps[2] == (u.CURVE_FRAX_USDC, u.ZERO, u.FRAX, 68, u.cd("exchange(int128,int128,uint256,uint256)", 0, 1, 0, 0))


def test_morpho_steps(u):
    """morpho の道：USDC を借りる（返すトークンを先頭に書く）→ 中で FRAX に・買う・焼く・全部 USDC に。外の手順は 1 つだけ。"""
    me, amt = A(0xE1), 50_000 * E18
    steps, profit, low, sweep = decode(u.RUN_TYPES, u.run_data(("morpho", amt), 7, me)[4:])
    assert profit == u.USDC and low == 7 and len(steps) == 1
    to, cb, tok, pos, data = steps[0]
    assert to == cb == u.MORPHO and tok == u.ZERO and data[:4] == u.sel("flashLoan(address,uint256,bytes)")
    token, assets, raw = decode(["address", "uint256", "bytes"], data[4:])
    assert token == u.USDC and assets == 50_000 * 10 ** 6
    back, inner = decode(["address", u.STEP_T], raw)
    assert back == u.USDC
    assert [s[0] for s in inner] == [u.USDC, u.CURVE_FRAX_USDC, u.FRAX, u.CURVE_FXB, u.FXB, u.FRAX, u.CURVE_FRAX_USDC]
    assert inner[0][4] == u.cd("approve(address,uint256)", u.CURVE_FRAX_USDC, assets) and inner[1][4] == u.cd("exchange(int128,int128,uint256,uint256)", 1, 0, assets, 0)
    assert [(s[2], s[3]) for s in inner[2:]] == [(u.FRAX, 36), (u.FRAX, 68), (u.FXB, 36), (u.FRAX, 36), (u.FRAX, 68)]      # 残りはどれも実行時の残高を差し込む
    assert decode(["address", "uint256"], inner[2][4][4:])[0] == u.CURVE_FXB and decode(["address", "uint256"], inner[5][4][4:])[0] == u.CURVE_FRAX_USDC
    for s in inner:
        assert s[1] == u.ZERO and s[3] + (32 if s[2] != u.ZERO else 0) <= len(s[4])


def test_fee_and_min_profit(u):
    assert u.flash_fee(45_000 * E18) == 45_000 * E18 * 5 // 10_000 and u.flash_fee(1) == 1 and u.flash_fee(0) == 0
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(200, 100) == 151
    assert u.min_profit_for(150, 100) is None and u.min_profit_for(0, 0) is None
    assert u.plan_view(("morpho", 50_000 * E18)) == {"kind": "morpho", "amount": 50_000}


def test_revert_names(u):
    step0 = u.E_STEP + encode(["uint256", "bytes"], [0, bytes.fromhex("1440798b")])
    assert u.classify_revert(u.RpcError({"message": "execution reverted", "data": "0x" + step0.hex()})) == ("sim_revert_protocol", "step0")
    step2 = u.E_STEP + encode(["uint256", "bytes"], [2, b""])
    assert u.classify_revert(u.RpcError({"message": "execution reverted", "data": "0x" + step2.hex()})) == ("sim_revert_route", "step2")
    assert u.classify_revert(ConnectionError("Max retries exceeded"))[0] == "rpc_denied"


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


def test_before_maturity_reads_only_the_head(u, monkeypatch):
    """満期の前で予行の時刻でもない回は、最新のブロックを 1 回読むだけ（中継に負担をかけない）。"""
    seen = []

    def fake(method, params, timeout=20):
        seen.append(method)
        assert method == "eth_getBlockByNumber"
        return {"number": hex(100), "timestamp": hex(u.MATURITY - 3600)}

    monkeypatch.setattr(u, "rpc", fake)
    st = {"rehearse_t": time.time(), "rehearsal": {"result": "sim_ok", "usdc": 179.64}}
    r = u.step(st)
    assert seen == ["eth_getBlockByNumber"] and r["opens_in_sec"] == 3600 and r["fail_kind"] == {"no_opportunity": 1}
    assert r["rehearsal"]["usdc"] == 179.64 and r["opportunities"] == 0 and r["positive"] == 0 and "intents" not in r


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


ETH_USD = 2_000
FAR = 4_000_000_000        # まねの鎖の今より先の時刻（満期の前の形）


@pytest.fixture
def env(u, chain, monkeypatch):
    """設定に書いてある番地そのものに、まねの契約を置く。券の池は FRAX 1 枚で券 1.004 枚（0.4% 安い）、FRAX と USDC は 1 対 1。
    貸し手：v3 の池に FRAX 200 万枚（手数料 0.05%）、Morpho に USDC 100 万枚。満期は「もう過ぎた」（1）にしておき、テストごとに変える。"""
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

    def maturity(at):
        t(u.FXB, "init(address,uint256)", u.FRAX, at)
        monkeypatch.setattr(u, "MATURITY", at)
        monkeypatch.setattr(u, "REHEARSE_AT", at + 11)

    def rate(n, d):
        t(u.CURVE_FXB, "set(address,address,uint256,uint256,uint256,uint256)", u.FRAX, u.FXB, n, d, d, n)

    for name, at in (("Multicall", u.MULTICALL3), ("Token", u.FRAX), ("Token", u.USDC), ("Bond", u.FXB), ("Pool", u.CURVE_FXB), ("Pool", u.CURVE_FRAX_USDC),
                     ("V3", u.V3_FRAX), ("V3", u.V3_USDC_WETH), ("Morpho", u.MORPHO)):
        put(name, at)
    for tok, who in ((u.FRAX, u.FXB), (u.FRAX, u.V3_FRAX), (u.FRAX, u.CURVE_FXB), (u.USDC, u.MORPHO), (u.FXB, u.CURVE_FXB), (u.FXB, A(0xDEAD)),
                     (u.FRAX, u.CURVE_FRAX_USDC), (u.USDC, u.CURVE_FRAX_USDC)):      # 前のテストの残りを消してから置く
        _rpc(url, "anvil_setStorageAt", [tok, "0x" + u.kec(encode(["address", "uint256"], [who, 0])).hex(), "0x" + "0" * 64])
    rate(1004, 1000)
    t(u.CURVE_FRAX_USDC, "set(address,address,uint256,uint256,uint256,uint256)", u.FRAX, u.USDC, 1, 10 ** 12, 10 ** 12, 1)
    t(u.V3_FRAX, "set(address,uint128,uint24,uint160)", u.FRAX, 1, 500, 0)
    t(u.V3_USDC_WETH, "set(address,uint128,uint24,uint160)", u.USDC, 1, 100, int((10 ** 12 / ETH_USD) ** 0.5 * 2 ** 96))
    t(u.FRAX, "mint(address,uint256)", u.V3_FRAX, 2_000_000 * E18)
    t(u.FRAX, "mint(address,uint256)", u.FXB, 5_000_000 * E18)              # 券の契約が持つ払い戻しの FRAX
    _rpc(url, "anvil_setStorageAt", [u.FXB, "0x" + (2).to_bytes(32, "big").hex(), "0x" + "0" * 64])      # 券の発行枚数（totalSupply の場所）を 0 に戻してから
    t(u.FXB, "mint(address,uint256)", A(0xDEAD), 4_000_000 * E18)           # 発行枚数 500 万 ＝ 持っている FRAX。うち 100 万枚が池にある
    t(u.FXB, "mint(address,uint256)", u.CURVE_FXB, 1_000_000 * E18)
    t(u.FRAX, "mint(address,uint256)", u.CURVE_FRAX_USDC, 10_000_000 * E18)
    t(u.USDC, "mint(address,uint256)", u.CURVE_FRAX_USDC, 10_000_000 * 10 ** 6)
    t(u.USDC, "mint(address,uint256)", u.MORPHO, 1_000_000 * 10 ** 6)
    maturity(1)
    monkeypatch.setattr(u, "RELAY", url)
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    u.RUNNER_CTX = {"executors": {"ethereum": ex}}
    return {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "maturity": maturity, "rate": rate, "toks": (u.FRAX, u.USDC, u.FXB)}


def bal_supply(url, u):
    return int(_rpc(url, "eth_call", [{"to": u.FXB, "data": "0x" + u.cd("totalSupply()").hex()}, "latest"]), 16)


def clean(env):
    """契約には何も残らず、owner に届くのは USDC だけ。"""
    u = env["u"]
    for tok in env["toks"]:
        assert env["bal"](tok, env["ex"]) == 0
        assert tok == u.USDC or env["bal"](tok, env["me"]) == 0


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_before_maturity_no_intent_and_tx_reverts(env):
    """満期の前：依頼は出ない・成績に数えない。本番と同じ取引を今送っても、burn が断って全部取り消し（どちらの借り方でも）。予行は時刻を進めて通る。"""
    u = env["u"]
    env["maturity"](FAR)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and "intents" not in r and r["positive"] == 0 and r["opportunities"] == 0, r
    assert r["opens_in_sec"] > 10 ** 9
    reh = r["rehearsal"]
    assert reh["redeemable"] is True and reh["backing_ok"] is True and reh["edge_frax"] == 400.0 and reh["lend"] == {"flash": 1_960_000, "morpho": 980_000}, reh
    assert reh["result"] == "sim_ok" and reh["usdc"] == 400.0 and reh["plan"] == {"kind": "morpho", "amount": 100_000}, reh      # 時刻だけ進めた予行（anvil が時刻の上書きを通す）
    assert u.step(st)["rehearsal"]["t"] == reh["t"]                        # 予行は 30 分に 1 回
    assert u.quote()[0]["redeemable"] is False and u.quote(FAR + 11)[0]["redeemable"] is True      # 時刻を進めない読みでは、まだ焼けない
    for kind in u.KINDS:
        before = env["bal"](u.USDC, env["me"])
        env["tx"]({"to": env["ex"], "data": "0x" + u.run_data((kind, 50_000 * E18), 1, env["ex"]).hex()}, ok=False)
        assert env["bal"](u.USDC, env["me"]) == before
    clean(env)
    assert env["bal"](u.FRAX, u.V3_FRAX) == 2_000_000 * E18 and env["bal"](u.USDC, u.MORPHO) == 1_000_000 * 10 ** 6      # 貸し手のお金も動いていない


@need_evm
def test_pre_open_intent_only_just_before_maturity(env):
    """満期の 80 秒前から opens_at つきの依頼を出す（成績には数えない）。早すぎる・共有の契約が無い時は出さない。その依頼は満期の後に通る。"""
    u = env["u"]
    now = int(_rpc(env["url"], "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
    env["maturity"](now + 2000)
    st = {"rehearse_t": time.time()}
    assert "intents" not in u.step(st)
    env["maturity"](now + 70)
    r = u.step(st)
    assert len(r["intents"]) == 1 and r["intents"][0]["opens_at"] == now + 70 and r["positive"] == 0 and r["opportunities"] == 0 and r["pre"]["usdc"] == 400.0, r
    data = r["intents"][0]["data"]
    assert data == "0x" + u.run_data(("morpho", 100_000 * E18), 200 * 10 ** 6, env["ex"]).hex()
    env["tx"]({"to": env["ex"], "data": data}, ok=False)                   # 早く入れば取り消し
    ctx, u.RUNNER_CTX = u.RUNNER_CTX, {}
    assert "intents" not in u.step(st)
    u.RUNNER_CTX = ctx
    env["maturity"](1)
    before = env["bal"](u.USDC, env["me"])
    env["tx"]({"to": env["ex"], "data": data})
    assert env["bal"](u.USDC, env["me"]) - before == 400 * 10 ** 6
    clean(env)


@need_evm
def test_after_maturity_from_step_to_receipt(env):
    """満期の後：依頼 → 本物の共有の契約で通り、見込みどおりの USDC が owner に届き、契約に何も残らない。手数料の無い Morpho の道が選ばれる。"""
    u = env["u"]
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1 and len(r["intents"]) == 1, r
    c = r["candidate"]
    assert c["result"] == "sim_ok" and c["plan"] == {"kind": "morpho", "amount": 100_000} and c["usdc_raw"] == 400 * 10 ** 6 and c["gas_guess"] == 0 and c["gas"] > 100_000
    assert 0 < c["gas_usd"] < 20 and abs(c["net_usd"] - (400 - c["gas_usd"])) < 0.01 and abs(r["est_net_usd"] - c["net_usd"]) < 0.001
    assert r["intents"][0]["data"] == "0x" + u.run_data(("morpho", 100_000 * E18), 200 * 10 ** 6, env["ex"]).hex()      # 受け取り先は本物の共有の契約・最低利益は半分
    again = u.step(st)
    assert again["sim_positive_step"] == 0 and again["sim_positive_now"] == 1 and again["opportunities"] == 0      # 同じ機会を二重に数えない
    before = env["bal"](u.USDC, env["me"])
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](u.USDC, env["me"]) - before == 400 * 10 ** 6
    clean(env)
    assert env["bal"](u.USDC, u.MORPHO) == 1_000_000 * 10 ** 6             # 借りた分は返っている
    # 差が消える（池が 1 対 1 になる）→ 先にプラスを見ていたので won。その後は 60 秒おきにしか読まない
    env["rate"](1, 1)
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["gone"]["kind"] == "won_race" and r["edge_frax"] == 0.0 and "intents" not in r, r
    assert st["idle_until"] > time.time() + 30
    assert "edge_frax" not in u.step(st)


@need_evm
def test_flash_route_when_morpho_is_short(env):
    """Morpho に USDC が足りない時は v3 の flash の道（手数料 0.05%）。その依頼も本物の契約で通り、池には元本＋手数料が戻る。"""
    u = env["u"]
    _rpc(env["url"], "anvil_setStorageAt", [u.USDC, "0x" + u.kec(encode(["address", "uint256"], [u.MORPHO, 0])).hex(), "0x" + (50_000 * 10 ** 6).to_bytes(32, "big").hex()])
    r = u.step({})
    c = r["candidate"]
    assert c["plan"] == {"kind": "flash", "amount": 100_000} and c["usdc_raw"] == 350 * 10 ** 6 and r["lend"]["morpho"] == 49_000, r      # 400 − 手数料 50
    before = env["bal"](u.USDC, env["me"])
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](u.USDC, env["me"]) - before == 350 * 10 ** 6
    clean(env)
    assert env["bal"](u.FRAX, u.V3_FRAX) == 2_000_050 * E18
    # v3 の池の範囲内の流動性が 0 なら flash は使えない（本物の 0.01% の池と同じ "L"）。Morpho で借りられる額（45,000）に落として出す
    env["t"](u.V3_FRAX, "set(address,uint128,uint24,uint160)", u.FRAX, 0, 500, 0)
    r = u.step({})
    assert r["lend"]["flash"] == 0 and r["candidate"]["plan"] == {"kind": "morpho", "amount": 45_000} and r["candidate"]["usdc_raw"] == 180 * 10 ** 6, r
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    clean(env)
    # どちらも借りられなければ依頼は出ない
    _rpc(env["url"], "anvil_setStorageAt", [u.USDC, "0x" + u.kec(encode(["address", "uint256"], [u.MORPHO, 0])).hex(), "0x" + "0" * 64])
    r = u.step({})
    assert r["lend"] == {"flash": 0, "morpho": 0} and "intents" not in r and r["positive"] == 0 and r["fail_kind"].get("sim_revert_protocol") == 1, r


@need_evm
def test_reverts_when_profit_falls_short(env):
    """依頼を出した後に差が縮む（0.4% → 0.1%）→ USDC の増分が minProfit（200）に届かず、取引は取り消し。何も動かない。差が戻れば同じ依頼が通る。"""
    u = env["u"]
    data = u.step({})["intents"][0]["data"]
    before = env["bal"](u.USDC, env["me"])
    supply = bal_supply(env["url"], u)
    env["rate"](1001, 1000)
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    assert env["bal"](u.USDC, env["me"]) == before and bal_supply(env["url"], u) == supply and env["bal"](u.USDC, u.MORPHO) == 1_000_000 * 10 ** 6
    clean(env)
    env["rate"](1004, 1000)
    env["tx"]({"to": env["ex"], "data": data})
    assert env["bal"](u.USDC, env["me"]) - before == 400 * 10 ** 6


@need_evm
def test_lost_race_and_unbacked_bond(env):
    """満期の後に差を見たが、試算が通らないまま差が消えた → lost。券の契約の FRAX が発行枚数より少ない時は何もしない。"""
    u = env["u"]
    st = {}
    env["t"](u.CURVE_FRAX_USDC, "set(address,address,uint256,uint256,uint256,uint256)", u.FRAX, u.USDC, 1, 10 ** 13, 10 ** 12, 1)      # FRAX が USDC で 1 割にしかならない → 赤字
    env["t"](u.V3_FRAX, "set(address,uint128,uint24,uint160)", u.FRAX, 0, 500, 0)
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and "intents" not in r and r["fail_kind"].get("sim_revert_protocol") == 1, r      # Morpho に返せず取り消し
    env["rate"](1, 1)
    r = u.step(st)
    assert r["gone"]["kind"] == "lost_race" and r["fail_kind"].get("race_lost") == 1, r
    env["rate"](1004, 1000)
    env["t"](u.FXB, "mint(address,uint256)", A(0xDEAD), E18)               # 発行枚数 ＞ 持っている FRAX
    r = u.step({})
    assert r["backing_ok"] is False and r["opportunities"] == 0 and "intents" not in r and r["fail_kind"] == {"no_opportunity": 1}, r
