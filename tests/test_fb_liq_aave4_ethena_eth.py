"""bots/fb_liq_aave4_ethena_eth のテスト。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は anvil に Aave V4 の Spoke・貸し手・売り場のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で試算し、本当にデプロイして送った結果も見る（anvil・solc が無ければ飛ばす）。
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

UNIT = "fb_liq_aave4_ethena_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18, USD = 10 ** 18, 10 ** 6
ARGS = ["uint8", "uint256", "uint256", "address", "uint256", "(address,uint8,address,uint256)[]", "uint256"]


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


@pytest.fixture(autouse=True)
def _every_step(monkeypatch):
    """ログ読みと読み直しの間引きは別のテストで見る。ほかは毎回読む。"""
    for k in ("SCAN_SEC", "RACE_SEC", "HEAVY_SEC"):
        monkeypatch.setattr(u, k, 0)


def A(n):
    return "0x%040x" % n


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
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT and u.STEP_BUDGET_SEC < u.INTERVAL_SEC
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "exploration_only: false"):
        assert key in man
    assert all(e in man and e in src.split('"""')[1] for e in (*u.EARNERS, u.EVIDENCE_TX, u.SPOKE))
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["ethereum"]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_ethereum"]] == [a.lower() for a in (u.SPOKE, u.MORPHO, u.AAVE, u.MANAGER, u.WETH)]
    assert set(u.DEBTS) <= set(ai_live.CASH["ethereum"])          # 利益が残るのは換金できるお金だけ
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    assert ai_live.PRIVATE[UNIT] == "ethereum"                      # 先に取られてもガス代を払わない口だけに出す


def test_routes_use_the_pools_that_were_quoted():
    assert u.SELLABLE == (u.USDC, u.USDT, u.USDE) and u.DEBTS == (u.USDC, u.USDT) and u.routes_for(u.USDC, u.USDC) == [[]]
    for d in u.DEBTS:
        rts = u.routes_for(u.USDE, d)
        assert len(rts) >= 3 and all(rt[-1][2] == d and len(rt) <= 2 and all((h[1] == 1) == (h[0] == u.ZERO) and h[1] in (0, 1, 2) for h in rt) for rt in rts)
    # x の形は契約のとおり：v4 は 手数料 << 32 | 刻み << 8、Curve は 売る番号 << 8 | 受け取る番号
    assert u.routes_for(u.USDE, u.USDC)[0] == [[u.ZERO, 1, u.USDC, (25 << 32) + 256]] and u.routes_for(u.USDE, u.USDC)[2][0][3] == 1 and u.routes_for(u.USDE, u.USDT)[1][0][3] == 256
    assert u.routes_for(A(0xBAD), u.USDC) == [] and u.routes_for(u.USDC, u.USDE) == []


def test_contract_is_the_same_as_the_reviewed_shape():
    a, *others = ((ROOT / "bots" / n / "live" / "Contract.sol").read_bytes() for n in (UNIT, "fb_liq_aave4_eth", "fb_liq_aave4_op"))
    assert all(a == b for b in others)


def _borrow_log(blk, user):
    return {"topics": [u.T_BORROW, "0x" + "0" * 64, "0x" + "0" * 24 + A(0xCA)[2:], "0x" + "0" * 24 + user[2:]], "data": "0x" + "00" * 64,
            "blockNumber": hex(blk), "transactionHash": "0x55"}


def _liq_log(blk, user, liquidator, tx="0x77"):
    d = encode(["address", "bool", "uint256", "uint256", "int256", "int256", "uint256", "uint256", "uint256", "uint256"],
               [liquidator, False, 614934802, 607150624, 0, 0, 0, 3, 3, 2])
    return {"topics": [u.T_LIQ, "0x%064x" % 1, "0x%064x" % 0, "0x" + "0" * 24 + user[2:]], "data": "0x" + d.hex(),
            "blockNumber": hex(blk), "transactionHash": tx}


class FakeChain:
    """番号 0 = USDe、1 = USDC。借り手 1 人（USDe 担保・USDC 借入 4,000 ドル）。"""

    def __init__(self, sim="profit"):
        self.head, self.oracle, self.user = 200_000, A(0x0AC1E), A(0xB0B)
        self.res = [(u.USDE, 18, 10 ** 8), (u.USDC, 6, 10 ** 8)]
        self.coll, self.debt, self.hf = {0: 4100 * E18}, {1: 4000 * USD}, 999 * E18 // 1000
        self.sim, self.depth, self.logs_extra, self.calls, self.methods, self.max_range = sim, 10 ** 30, [], [], [], None
        self.bad_market = False

    def one(self, to, data):
        to, s, arg = to.lower(), data[:4], data[4:]
        n = lambda *v: encode(["uint256"] * len(v), list(v))  # noqa: E731
        if to == u.SPOKE and not self.bad_market:
            if s == u.S_COUNT:
                return n(len(self.res))
            if s == u.S_ORACLE:
                return encode(["address"], [self.oracle])
            if s == u.S_RESERVE:
                i = decode(["uint256"], arg)[0]
                return encode(["address", "address"] + ["uint256"] * 5, [self.res[i][0], A(7), i, self.res[i][1], 0, 12, 0])
            if s == u.S_ACCOUNT:
                me = decode(["address"], arg)[0] == self.user
                d = self.debt.get(1, 0) * 10 ** 47 if me else 0
                return n(0, 75 * E18 // 100, self.hf if me else 2 ** 256 - 1, 0, d, 1, 1)
            i, who = decode(["uint256", "address"], arg)
            me = who == self.user
            if s == u.S_STATUS:
                return n(int(me and i in self.coll), int(me and i in self.debt))
            if s == u.S_SUPPLY:
                return n(self.coll.get(i, 0) if me else 0)
            if s == u.S_DEBT:
                return n(self.debt.get(i, 0) if me else 0)
        if to == self.oracle and s == u.S_PRICE:
            return n(self.res[decode(["uint256"], arg)[0]][2])
        if to == u.UW5 and s == u.S_SLOT0:
            return n(int((1e12 / 2000) ** 0.5 * 2 ** 96), 0, 0, 0, 0, 0, 1)
        if s == u.S_BALANCE:
            assert decode(["address"], arg)[0] == u.MORPHO.lower()
            return n(1000 * USD if to == u.USDC else 0)
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 6)
        if method == "eth_estimateGas":
            assert params[2] == u.dry_override()
            return hex(1_200_000)
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.SPOKE and f["topics"] == [u.LOG_TOPICS]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            if self.max_range and hi - lo >= self.max_range:
                raise u.RpcError({"code": -32602, "message": "query exceeds max block range"})
            return [x for x in [_borrow_log(self.head - 500, self.user)] + self.logs_extra if lo <= int(x["blockNumber"], 16) <= hi]
        assert method == "eth_call", method
        tx, data = params[0], bytes.fromhex(params[0]["data"][2:])
        to = tx["to"].lower()
        if to == u.MULTICALL3.lower():
            out = []
            for t, d in decode(["bool", "(address,bytes)[]"], data[4:])[1]:
                try:
                    out.append((True, self.one(t, d)))
                except u.RpcError:
                    out.append((False, b""))
            return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
        if to == u.DRY_ADDR:
            ov = params[2][u.DRY_ADDR]
            assert tx["from"] == u.DRY_OWNER and ov["code"] == u.RUNTIME and len(ov["stateDiff"]) == 6 and int(tx["gas"], 16) == u.SIM_GAS
            a = decode(ARGS, data[4:])
            self.calls.append(a)
            if self.sim == "short" or a[4] > self.depth:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel("SwapShort(uint256,uint256)") + bytes(64)).hex()})
            return "0x" + encode(["uint256"], [min(a[4], self.debt[1]) // 50]).hex()      # 2% の利益
        return "0x" + self.one(to, data).hex()


def test_step_finds_simulates_and_emits_once(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["reserves"] == 2 and r["borrowers"] == 1 and r["unhealthy_accounts"] == 1 and r["opportunities"] == 1 and r["positive"] == 1
    c = r["candidates"][0]
    assert (c["coll_id"], c["debt_id"], c["result"], c["hf"]) == (0, 1, "sim_ok", 0.999) and c["debt_usd"] == pytest.approx(4000)
    gas = 1_200_000 * 1e6 / 1e18 * 2000
    assert r["est_net_usd"] == pytest.approx(80 - gas, abs=1e-3)       # 4,000 ドル × 2%
    assert {a[0] for a in ch.calls if a[4] <= 1000 * USD} == {0} and {a[0] for a in ch.calls if a[4] > 1000 * USD} == {3}     # Morpho に足りない額は Aave v3 から
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == "ethereum" and "to" not in it[0] and it[0]["data"][:10] == "0x" + u.S_LIQUIDATE.hex()
    a = decode(ARGS, bytes.fromhex(it[0]["data"][10:]))
    assert a[1:4] == (0, 1, ch.user) and a[4] >= 4000 * USD and a[6] == 4000 * USD // 50 // 2 and a[5][-1][2] == u.USDC
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    ch.head += 15                                                      # 同じ機会は数え直さず、依頼も出し直さない
    r2 = u.step(st)
    assert r2["sim_positive_now"] == 1 and r2["sim_positive_step"] == 0 and "intents" not in r2 and r2["est_net_usd"] == 0
    ch.head += 15                                                      # 他人が後のブロックで清算した → won_race
    ch.logs_extra, ch.hf = [_liq_log(ch.head - 5, ch.user, u.EARNERS[0])], 1019 * E18 // 1000
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["open_episodes"] == 0


def test_a_whale_is_cut_to_what_the_pools_can_take(monkeypatch):
    ch = FakeChain()
    ch.debt, ch.coll, ch.depth = {1: 9_000_000 * USD}, {0: 9_300_000 * E18}, 600_000 * USD
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    amt = int(r["candidates"][0]["amount"])
    assert 400_000 * USD <= amt <= 600_000 * USD and r["sim_positive_step"] == 1 and len(ch.calls) < 40


def test_crossing_time_needs_a_full_day_and_survives_small_price_moves():
    who, t0, st = A(1), 1_798_000_000, {}
    hf = lambda day: 1.004 - 0.001 * day + (0.0002 if day % 1 < 0.5 else 0)  # noqa: E731  1 日に 0.001 ずつ下がり、日に 1 回だけ少し戻る
    for h in range(0, 49, 6):
        st["acct"], res = {who: (5_000_000.0, hf(h / 24)), A(2): (9e6, 1.05), A(3): (9.0, 1.001)}, {}
        u.forecast(st, res, t0 + h * 3600)
        assert res["timed_watch"] == 1 and (len(res["timed"]) == 1) == (h >= 24), h
    row = res["timed"][0]
    assert row["user"] == who and row["per_day"] == pytest.approx(0.001) and (row["eta"] - t0) / 86400 == pytest.approx(4.2, abs=0.01) and "intents" not in res
    st["acct"] = {who: (5_000_000.0, 1.015)}                            # 担保を足した：測り直し
    u.forecast(st, res, t0 + 50 * 3600)
    assert res["timed"] == [] and st["drift"][who]["t"] == t0 + 50 * 3600
    json.dumps(st), json.dumps(res)


def test_required_keys_when_rpc_is_down_and_bad_market(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.exceptions.ConnectionError("connection refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["est_net_usd"] == 0
    ch = FakeChain()
    ch.bad_market = True
    monkeypatch.setattr(u, "rpc", ch.rpc)
    assert u.step({})["fail_kind"] == {"market_config_bad": 1}


def test_log_range_is_halved_and_old_logs_are_read_back(monkeypatch):
    ch = FakeChain()
    ch.hf, ch.max_range = 2 * E18, 1000
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["fail_kind"]["rpc_range"] >= 1 and st["chunk"] == u.LOG_CHUNK // 2
    ch = FakeChain()
    ch.hf = 2 * E18
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "BACK_CHUNKS", 2)
    st = {}
    for k in (1, 2):
        u.step(st)
        assert st["back"] == 200_000 - u.LOG_LAG - u.FWD_START - 2 * k * u.LOG_CHUNK
    monkeypatch.setattr(u, "HEAVY_SEC", 60)                 # 間引いている回は、さかのぼりも全員の読み直しもしない
    back = st["back"]
    assert u.step(st)["heavy"] is False and st["back"] == back


# ---------- anvil ----------

def _rpc(url, m, p):
    for k in range(5):
        try:
            j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
            break
        except requests.exceptions.ConnectionError:
            if k == 4:
                raise
            time.sleep(0.5)
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(100):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def env():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    try:
        admin = _rpc(url, "eth_accounts", [])[0]

        def send(tx):
            return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "gas": hex(8_000_000), **tx}]))

        def d(name, types=(), args=()):
            r = send({"data": "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()})
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, args=()):
            r = send({"to": to, "data": "0x" + (u.sel(sig) + encode(sig[sig.index("(") + 1:-1].split(","), list(args))).hex()})
            assert r["status"] == "0x1", sig
        weth, wee = d("Token", ["uint8"], [6]), d("Token", ["uint8"], [18])      # weth の名前のまま、借金の通貨（USDC、6 桁）
        spoke, morpho, aave, mgr, pool = d("MockSpoke"), d("MockMorpho"), d("MockAave"), d("MockManager"), d("MockCL", ["address"] * 2, [wee, weth])
        t(spoke, "addReserve(address,uint256,uint256)", [wee, 18, 10 ** 8])
        t(spoke, "addReserve(address,uint256,uint256)", [weth, 6, 10 ** 8])
        for tok in (weth, wee):
            for to in (spoke, morpho, aave, pool):
                t(tok, "mint(address,uint256)", [to, 10 ** 24])
        rate = lambda r, dep=10 ** 30: t(pool, "set(address,address,uint256,uint256)", [wee, weth, r, dep])  # noqa: E731
        rate(USD)
        user, safe = A(0xA11CE), A(0xCA401)
        for who, hf in ((user, 999), (safe, 1001)):
            t(spoke, "setUser(address,uint256,uint256,uint256,uint256,uint256)", [who, 0, 100_000 * E18, 1, 90_000 * USD, hf * E18 // 1000])
        yield {"url": url, "admin": admin, "send": send, "rate": rate, "weth": weth, "wee": wee, "spoke": spoke, "morpho": morpho, "aave": aave, "mgr": mgr, "pool": pool, "user": user, "safe": safe}
    finally:
        p.terminate()


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AaveV4Liquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_usde_is_sold_and_only_usdc_reaches_the_owner(env, monkeypatch):
    """試算（state override）と、本当にデプロイして送った結果が同じ額になる。USDe も USDC も契約に残らない。割れていない人・売り残し・高すぎる下限は取り消し。"""
    for k, v in (("RELAY", "url"), ("SPOKE", "spoke"), ("MORPHO", "morpho"), ("AAVE", "aave"), ("MANAGER", "mgr"), ("WETH", "weth")):
        monkeypatch.setattr(u, k, env[v])
    rt = [[env["pool"], 0, env["weth"], 0]]

    def sim(user, minp=0, src=0):
        return decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(src, 0, 1, user, 90_000 * USD, rt, minp), frm=u.DRY_OWNER, override=u.dry_override()))[0]
    got = sim(env["user"])
    assert got == pytest.approx(9_000 * USD, rel=1e-9) and sim(env["user"], src=3) == pytest.approx(8_955 * USD, rel=1e-9)      # まねの Spoke は 1 割の取り分。Aave v3 は手数料 0.05%

    def bad(user, minp=0):
        with pytest.raises(u.RpcError) as e:
            sim(user, minp)
        return u.classify_revert(e.value)[1]
    assert bad(env["safe"]) == "HealthFactorNotBelowThreshold" and bad(env["user"], got + 1) == "NotEnoughProfit"
    env["rate"](USD, E18)
    assert bad(env["user"]) == "Unsold"
    env["rate"](9 * USD // 10)
    assert bad(env["user"]) == "SwapShort"
    env["rate"](USD)
    art = solc_json(UNITDIR / "live" / "Contract.sol")["AaveV4Liquidator"]["bin"]
    c = env["send"]({"data": "0x" + art + encode(["address"] * 6, [env[k] for k in ("admin", "spoke", "morpho", "aave", "mgr", "weth")]).hex()})["contractAddress"].lower()
    bal = lambda tok, who: int(_rpc(env["url"], "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + encode(["address"], [who])).hex()}, "latest"]), 16)  # noqa: E731
    r = env["send"]({"to": c, "data": "0x" + u.liq_data(0, 0, 1, env["user"], 90_000 * USD, rt, got).hex()})
    assert r["status"] == "0x1" and bal(env["weth"], env["admin"]) == got and [bal(env[k], c) for k in ("weth", "wee")] == [0, 0]
