"""bots/fb_liq_aave4_eth のテスト。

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

UNIT = "fb_liq_aave4_eth"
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


def test_routes_end_in_the_debt_token_and_start_from_sellable():
    n = 0
    for c in u.SELLABLE:
        for d in u.DEBTS:
            rts = u.routes_for(c, d)
            assert rts
            for rt in rts:
                n += 1
                assert len(rt) <= 4 and (rt[-1][2] == d if rt else c == d)
                assert all(h[1] in (0, 1, 2, 3) and (h[1] == 1) == (h[0] == u.ZERO) for h in rt)
                hops = [c] + [h[2] for h in rt]
                assert all(a != b for a, b in zip(hops, hops[1:]))
    assert n > 20
    assert u.routes_for(A(0xBAD), u.USDC) == [] and u.routes_for(u.WETH, A(0xBAD)) == []


def test_contract_is_the_same_as_the_optimism_unit():
    a, b = (ROOT / "bots" / n / "live" / "Contract.sol" for n in (UNIT, "fb_liq_aave4_op"))
    assert a.read_bytes() == b.read_bytes()


def test_direct_route_comes_first_and_weth_route_is_kept():
    # 12-05 の再現で、WBTC → USDT は直の道と WETH を通る道の両方が別々の件でいちばん良かった
    rts = u.routes_for(u.WBTC, u.USDT)
    assert [len(x) for x in rts] == [1, 1, 2, 2, 2] and rts[0][0][0] == "0x56534741cd8b152df6d48adf7ac51f75169a83b2"
    assert [h[2] for h in u.routes_for(u.CBBTC, u.USDC)[0]] == [u.WBTC, u.USDC]


def test_amounts_never_leave_dust():
    # 借金 100,000 ドル・担保は十分：300 から 3 倍ずつ、最後の一部は 1,020 ドル残す額、いちばん最後は全部
    xs = u.amounts_for(100_000 * USD, 100_000.0, 150_000.0)
    assert xs[:3] == [300 * USD, 900 * USD, 2700 * USD] and xs == sorted(xs) and xs[-1] >= 100_000 * USD
    assert all(100_000 * USD - x >= 1000 * USD for x in xs[:-1])
    # 小さい借金（残りが必ず 1,000 ドル未満）は全部だけ
    assert len(u.amounts_for(900 * USD, 900.0, 5000.0)) == 1
    # 担保の側も 1,000 ドル未満を残せない（ブロック 160413501 の実例：担保 1,920.63・借金 8,554 → 901〜1,762 は断られ、1,800 以上は通った）
    xs = u.amounts_for(8554 * USD, 8554.0, 1920.63)
    assert all(x * u.MAX_BONUS <= (1920.63 - 1000) * USD for x in xs[:-1]) and 1800 * USD < xs[-1] < 2000 * USD


def test_money_math():
    assert u.min_profit_floor(1000, 1.0, 0.1) == 500 and u.min_profit_floor(1000, 1.0, 0.5) == 751
    assert u.min_profit_floor(1000, 1.0, 5.0) == 1000 and u.min_profit_floor(10, 0, 1) == 10
    cost, net = u.net_usd(38.7, 2_000_000, 10 ** 9, 1500.0)
    assert cost == pytest.approx(3.0 + u.L1_FEE_USD) and net == pytest.approx(38.7 - cost)


def test_classify_revert():
    def err(sig, args=b""):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(sig) + args).hex()})
    assert u.classify_revert(err("Unsold(address,uint256)")) == ("sim_revert_swap", "Unsold")
    assert u.classify_revert(err("HealthFactorNotBelowThreshold()"))[1] == "HealthFactorNotBelowThreshold"
    assert u.classify_revert(u.RpcError({"code": 3, "message": "execution reverted"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(u.RpcError({"message": "rate limit"}))[0] == "rpc_denied"


def _borrow_log(blk, user):
    return {"topics": [u.T_BORROW, "0x" + "0" * 64, "0x" + "0" * 24 + A(0xCA)[2:], "0x" + "0" * 24 + user[2:]], "data": "0x" + "00" * 64,
            "blockNumber": hex(blk), "transactionHash": "0x55"}


def _liq_log(blk, user, liquidator, tx="0x77"):
    d = encode(["address", "bool", "uint256", "uint256", "int256", "int256", "uint256", "uint256", "uint256", "uint256"],
               [liquidator, False, 614934802, 607150624, 0, 0, 0, 3, 3, 2])
    return {"topics": [u.T_LIQ, "0x%064x" % 1, "0x%064x" % 0, "0x" + "0" * 24 + user[2:]], "data": "0x" + d.hex(),
            "blockNumber": hex(blk), "transactionHash": tx}


def test_event_topics_and_parse():
    # どちらも 12-23 に公開ノードの本物のログで見た値
    assert u.T_LIQ == "0x2a1f12d996f530f89d8038aa293f9fde81cac44b6dfd6225e3358d09b78a4a37"
    assert u.T_BORROW == "0xef18174796a5d2f91d51dc5e907a4d7867bbd6e800f6225168e0453d581d0dcd"
    b, l = u.parse_logs([_borrow_log(5, A(1)), _liq_log(9, A(2), A(3)), {"topics": ["0x00"], "blockNumber": "0x1"}])
    assert b == {A(1): 5, A(2): 9}
    assert l == [{"block": 9, "tx": "0x77", "liquidator": A(3), "user": A(2), "coll": 1, "debt": 0, "amount": 614934802}]


class FakeChain:
    """番号 0 = USDC、1 = WETH、2 = 売り場の無い担保。借り手 1 人（WETH 担保・USDC 借入）。"""

    def __init__(self, sim="profit"):
        self.head, self.oracle, self.user = 200_000, A(0x0AC1E), A(0xB0B)
        self.res = [(u.USDC, 6, 10 ** 8), (u.WETH, 18, 2000 * 10 ** 8), (A(0xDEAD), 18, 10 ** 8)]
        self.coll, self.debt, self.hf = {1: 3 * E18}, {0: 4000 * USD}, 98 * E18 // 100
        self.sim, self.depth, self.logs_extra, self.calls, self.methods, self.max_range = sim, 10 ** 12, [], [], [], None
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
                d = self.debt.get(0, 0) * 10 ** 20 * 10 ** 27 if me else 0
                return n(0, 75 * E18 // 100, self.hf if me else 2 ** 256 - 1, 0, d, 1, 1)
            if s == u.S_LIQ_CONFIG:
                return n(124 * E18 // 100, 9 * E18 // 10, 9000)
            if s == u.S_BONUS:
                return n(11000)
            if s == u.S_ALL_DEBT:
                return n(self.debt.get(decode(["uint256"], arg)[0], 0))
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
            return "0x" + encode(["uint256"], [min(a[4], self.debt[0]) // 20]).hex()      # 5% の利益
        return "0x" + self.one(to, data).hex()


def test_step_finds_simulates_and_emits_once(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["reserves"] == 3 and r["borrowers"] == 1 and r["unhealthy_accounts"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1
    c = r["candidates"][0]
    assert (c["coll_id"], c["debt_id"], c["result"], c["hf"]) == (1, 0, "sim_ok", 0.98) and c["debt_usd"] == pytest.approx(4000)
    gas = 1_200_000 * 1e6 / 1e18 * 2000 + u.L1_FEE_USD
    assert r["est_net_usd"] == pytest.approx(200 - gas, abs=1e-3)      # 4,000 ドル全部 × 5%
    assert {a[0] for a in ch.calls if a[4] <= 1000 * USD} == {0} and {a[0] for a in ch.calls if a[4] > 1000 * USD} == {3}     # Morpho に足りない額は Aave v3 から
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == "ethereum" and "to" not in it[0] and it[0]["data"][:10] == "0x" + u.S_LIQUIDATE.hex()
    a = decode(ARGS, bytes.fromhex(it[0]["data"][10:]))
    assert a[1:4] == (1, 0, ch.user) and a[4] >= 4000 * USD and a[6] == 100 * USD        # minProfit は試算の半分（ガス代の 1.5 倍より大きい）
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ機会は数え直さず、依頼も出し直さない
    ch.head += 15
    r2 = u.step(st)
    assert r2["sim_positive_now"] == 1 and r2["sim_positive_step"] == 0 and "intents" not in r2 and r2["est_net_usd"] == 0
    # 他人が後のブロックで清算した → won_race
    ch.head += 15
    ch.logs_extra, ch.hf = [_liq_log(ch.head - 5, ch.user, u.EARNERS[0])], 124 * E18 // 100
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["open_episodes"] == 0
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["fail_kind"] == {"no_opportunity": 1}


def test_interest_only_borrower_gets_a_crossing_time(monkeypatch):
    """12-24 の本物の値：0xd185e7fa…（WETH どうし）。26689793 → 26696993（86,400 秒）で 1.000090989 → 1.0000748107 → 残り 約 4.62 日。"""
    same, other = A(0xD185), A(0x77)
    flags = {same: {0}, other: {0, 1}}                       # other は担保が 2 種類 ＝ 値段でも動くので出さない
    reads = []

    def mc(calls, block="latest"):
        reads.append(len(calls))
        return [(True, encode(["uint256", "uint256"], [int(i in flags[w]), int(i == 0)])) for i, w in (decode(["uint256", "address"], d[4:]) for _, d in calls)]
    monkeypatch.setattr(u, "multicall", mc)
    st = {"reserves": {"0": {"t": u.WETH, "dec": 18}, "1": {"t": u.USDC, "dec": 6}},
          "acct": {same: (40846.0, 1.000090988993901), other: (9000.0, 1.0001), A(5): (9000.0, 1.2), A(6): None}}
    res, t0 = {}, 1_798_000_000
    u.forecast(st, res, t0)
    assert res["timed"] == [] and res["timed_watch"] == 1 and reads == [2, 2]
    st["acct"] = {same: (40846.5, 1.0000748107034343), other: (9000.0, 1.00005)}
    u.forecast(st, res, t0 + 86400)
    row = res["timed"][0]
    assert len(res["timed"]) == 1 and row["user"] == same and row["token"] == u.WETH and reads == [2, 2]      # 中身は読み直さない
    assert (row["eta"] - t0 - 86400) / 86400 == pytest.approx(4.624, abs=0.01)
    # 担保を足して健全度が上がったら、測り直し（古い下がり方で時刻を出さない）
    st["acct"] = {same: (40846.5, 1.005)}
    u.forecast(st, res, t0 + 86500)
    assert res["timed"] == [] and reads == [2, 2, 2] and st["drift"][same]["t"] == t0 + 86500 and other not in st["drift"]
    json.dumps(st), json.dumps(res)


def test_only_the_allowed_borrower_gets_a_timed_intent(monkeypatch):
    now, E = 1_798_482_770, 10 ** 18
    st = {"reserves": {"0": {"t": u.WETH, "dec": 18}}, "drift": {}}
    asked = []

    def rpc(method, params, timeout=20):
        assert method == "eth_call" and params[2] == u.dry_override()
        asked.append(int(params[3]["time"], 16))
        return hex(8 * E // 10)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "read_prices", lambda s: {"0": 1528.0})
    monkeypatch.setattr(u, "lender_cash", lambda: {u.WETH: 1000 * E})
    monkeypatch.setattr(u, "positions_of", lambda s, w: {"colls": [(0, 48630.0)], "debts": [(0, 26 * E, 40846.0)]})
    for who, left, n in ((u.TIMED_USER, 60, 1), (u.TIMED_USER, 5000, 0), (A(9), 60, 0)):
        # 1 日で 1.62e-5 下がる人が、あと left 秒で割れるところ
        slope = 1.62e-5 / 86400
        st["acct"], st["drift"] = {who: (40846.0, 1 + slope * left)}, {who: {"t": now - 80000, "hf": 1 + slope * (left + 80000), "debt": 40846.0, "tok": u.WETH}}
        res = {}
        u.forecast(st, res, now)
        assert abs(res["timed"][0]["eta"] - now - left) <= 2 and len(res.get("intents", [])) == n and "timed_error" not in res, (who, res)
        if n:
            it = res["intents"][0]
            a = decode(ARGS, bytes.fromhex(it["data"][10:]))
            assert it["opens_at"] == res["timed"][0]["eta"] and a[:4] == (0, 0, 0, who) and a[4] > 26 * E and a[5] == () and a[6] == 72 * E // 100
            assert it["data"][10 + 192:10 + 256] == who[2:].rjust(64, "0")          # 送る係が借り手を確かめる場所
            assert asked[-1] > now + left + 1000
            json.dumps(res)
    # 割れる直前には、1 日たっても測り直さない（測り直すと 10 分は時刻が出ない）
    w = u.TIMED_USER
    st["acct"], st["drift"] = {w: (40846.0, 1 + 1e-9)}, {w: {"t": now - 90000, "hf": 1.0000168, "debt": 40846.0, "tok": u.WETH}}
    res = {}
    u.forecast(st, res, now)
    assert len(res["intents"]) == 1


def test_shallow_pool_shrinks_the_amount(monkeypatch):
    ch = FakeChain()
    ch.debt, ch.coll, ch.depth = {0: 90_000 * USD}, {1: 70 * E18}, 7000 * USD
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    amt = int(r["candidates"][0]["amount"])
    assert 5500 * USD <= amt <= 7000 * USD and r["sim_positive_step"] == 1 and r["revert_detail"]["SwapShort"] >= 1
    assert len(ch.calls) < 30


def test_failed_and_unsellable_are_reported(monkeypatch):
    ch = FakeChain(sim="short")
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["fail_kind"] == {"sim_revert_swap": 1} and r["sim_positive_step"] == 0 and "intents" not in r and st["skip"]
    ch.head += 15
    ch.logs_extra = [_liq_log(ch.head - 5, ch.user, A(9))]
    r = u.step(st)
    assert r["race"]["lost_race"] == 1 and r["skipped_accounts"] == 1          # 知っていたが試算できていなかった
    ch = FakeChain()
    ch.coll = {2: 9000 * E18}                                                  # 売り場の無い担保だけ
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"not_sellable": 1} and ch.calls == [] and r["opportunities"] == 0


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


# ---------- anvil：埋め込んだバイトコードそのものを試算し、デプロイして送る ----------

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

        def t(to, sig, args=(), value=0):
            types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
            r = send({"to": to, "value": hex(value), "data": "0x" + (u.sel(sig) + encode(types, list(args))).hex()})
            assert r["status"] == "0x1", sig

        usdc, weth, wst, wee = d("Token", ["uint8"], [6]), d("Token", ["uint8"], [18]), d("Token", ["uint8"], [18]), d("Token", ["uint8"], [18])
        spoke, morpho, aave, mgr = d("MockSpoke"), d("MockMorpho"), d("MockAave"), d("MockManager")
        cl, curve, velo = d("MockCL", ["address"] * 2, [weth, usdc]), d("MockCurve", ["address"], [wst]), d("MockVelo", ["address"] * 2, [wee, weth])
        for tok, dec, px in ((usdc, 6, 1), (weth, 18, 2000), (wee, 18, 2200)):
            t(spoke, "addReserve(address,uint256,uint256)", [tok, dec, px * 10 ** 8])
        big = 10 ** 30
        for tok in (usdc, weth, wst, wee):
            for to in (spoke, morpho, aave, mgr, cl, velo):
                t(tok, "mint(address,uint256)", [to, 10 ** 14 if tok == usdc else 10 ** 24])
        for who in (weth, mgr, curve):
            t(who, "deposit()", value=500 * E18) if who == weth else send({"to": who, "value": hex(500 * E18)})
        rate = lambda c, a, b, r, dep=big: t(c, "set(address,address,uint256,uint256)", [a, b, r, dep])  # noqa: E731
        rate(cl, weth, usdc, 2000 * USD)
        rate(mgr, wee, weth, 11 * E18 // 10)                  # v4：weETH → WETH
        rate(mgr, wee, u.ZERO, 11 * E18 // 10)                # v4：weETH → native
        rate(mgr, wee, wst, 9 * E18 // 10)                    # v4：weETH → wstETH
        rate(mgr, u.ZERO, usdc, 2000 * USD)                   # v4：native → USDC
        rate(curve, wst, u.ZERO, 11 * E18 // 9)               # Curve：wstETH → native
        rate(velo, wee, weth, 11 * E18 // 10)
        t(mgr, "setPool(uint24,int24)", [500, 5])
        alice, carol, bob = A(0xA11CE), A(0xCA401), A(0xB0B1)
        t(spoke, "setUser(address,uint256,uint256,uint256,uint256,uint256)", [alice, 2, 5 * E18, 0, 4000 * USD, 95 * E18 // 100])
        t(spoke, "setUser(address,uint256,uint256,uint256,uint256,uint256)", [bob, 0, 9000 * USD, 0, 4000 * USD, 95 * E18 // 100])
        t(spoke, "setUser(address,uint256,uint256,uint256,uint256,uint256)", [carol, 2, 5 * E18, 0, 4000 * USD, 105 * E18 // 100])
        yield {"url": url, "admin": admin, "send": send, "t": t, "d": d, "rate": rate, "usdc": usdc, "weth": weth, "wst": wst, "wee": wee, "spoke": spoke,
               "morpho": morpho, "aave": aave, "mgr": mgr, "cl": cl, "curve": curve, "velo": velo, "alice": alice, "carol": carol, "bob": bob, "big": big}
    finally:
        p.terminate()


@pytest.fixture
def pt(env, monkeypatch):
    for k, v in (("RELAY", "url"), ("SPOKE", "spoke"), ("MORPHO", "morpho"), ("AAVE", "aave"), ("MANAGER", "mgr"), ("WETH", "weth")):
        monkeypatch.setattr(u, k, env[v])
    x = 500 << 32 | 5 << 8      # Uniswap v4 の 1 段の x（この単位の道では使わないが、契約の動きは確かめる）
    sell = [env["cl"], 0, env["usdc"], 0]
    env["routes"] = {
        "v4": [[u.ZERO, 1, env["weth"], x], sell],
        "v4_native": [[u.ZERO, 1, env["weth"], x | 1], sell],
        "v4_native_in": [[env["velo"], 3, env["weth"], 0], [u.ZERO, 1, env["usdc"], x | 1]],
        "curve": [[u.ZERO, 1, env["wst"], x], [env["curve"], 2, env["weth"], 1 << 8], sell],
        "velo": [[env["velo"], 3, env["weth"], 0], sell]}
    return env


def _sim(user, amount, route, src=0, coll=2, minp=0, frm=None):
    return decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(src, coll, 0, user, amount, route, minp), frm=frm or u.DRY_OWNER, override=u.dry_override()))[0]


def _name(e):
    return u.classify_revert(e.value)[1]


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AaveV4Liquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("name", ["v4", "v4_native", "v4_native_in", "curve", "velo"])
def test_evm_exact_profit_on_each_venue(pt, name):
    # 返済 4,000 → weETH 4,000 × 1.1 ÷ 2,200 ＝ 2 個 → 2.2 WETH → 4,400 USDC。Morpho は手数料なし → 400
    got = _sim(pt["alice"], 4000 * USD, pt["routes"][name])
    assert abs(got - 400 * USD) <= 1
    # Aave v3 から借りると 0.05% の手数料。多めに借りた分はそのまま返る
    assert abs(_sim(pt["alice"], 4000 * USD, pt["routes"][name], src=3) - 398 * USD) <= 1
    assert abs(_sim(pt["alice"], 9000 * USD, pt["routes"][name]) - 400 * USD) <= 1


@need_evm
def test_evm_same_token_needs_no_route(pt):
    assert _sim(pt["bob"], 4000 * USD, [], coll=0) == 400 * USD


@need_evm
def test_evm_reverts(pt):
    rt = pt["routes"]["v4"]
    with pytest.raises(u.RpcError) as e:
        _sim(pt["carol"], 4000 * USD, rt)
    assert _name(e) == "HealthFactorNotBelowThreshold"
    with pytest.raises(u.RpcError) as e:
        _sim(pt["alice"], 3500 * USD, rt)
    assert _name(e) == "MustNotLeaveDust"
    with pytest.raises(u.RpcError) as e:
        _sim(pt["alice"], 4000 * USD, rt, minp=401 * USD)
    assert _name(e) == "NotEnoughProfit"
    for bad, src, want in ((rt[:1], 0, "BadRoute"), ([], 0, "BadRoute"), (rt, 1, "BadSource"), ([[pt["cl"], 9, pt["usdc"], 0]], 0, "BadRoute")):
        with pytest.raises(u.RpcError) as e:
            _sim(pt["alice"], 4000 * USD, bad, src=src)
        assert _name(e) == want
    with pytest.raises(u.RpcError) as e:          # owner 以外は呼べない
        _sim(pt["alice"], 4000 * USD, rt, frm=A(0xBAD))
    assert e.value.data[:10] == "0x" + u.sel("NotOwner()").hex()


@need_evm
def test_evm_unsold_collateral_and_bad_price_are_refused(pt):
    try:
        pt["rate"](pt["mgr"], pt["wee"], pt["weth"], 11 * E18 // 10, E18)          # v4 の売り場に 1 個分の買い手しか居ない
        with pytest.raises(u.RpcError) as e:
            _sim(pt["alice"], 4000 * USD, pt["routes"]["v4"])
        assert _name(e) == "Unsold"
        pt["rate"](pt["mgr"], pt["wee"], pt["weth"], 11 * E18 // 10, pt["big"])
        pt["rate"](pt["cl"], pt["weth"], pt["usdc"], 2000 * USD, E18)              # 2 段目で売り残す
        with pytest.raises(u.RpcError) as e:
            _sim(pt["alice"], 4000 * USD, pt["routes"]["v4"])
        assert _name(e) == "Unsold"
        pt["rate"](pt["cl"], pt["weth"], pt["usdc"], 1800 * USD, pt["big"])        # 1 割安い → 3,960 しか残らず返せない
        with pytest.raises(u.RpcError) as e:
            _sim(pt["alice"], 4000 * USD, pt["routes"]["v4"])
        assert _name(e) == "SwapShort"
    finally:
        pt["rate"](pt["mgr"], pt["wee"], pt["weth"], 11 * E18 // 10, pt["big"])
        pt["rate"](pt["cl"], pt["weth"], pt["usdc"], 2000 * USD, pt["big"])


def _bal(env, tok, who):
    return int(_rpc(env["url"], "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + encode(["address"], [who])).hex()}, "latest"]), 16)


@need_evm
def test_evm_deployed_contract_pays_owner_and_refuses_outsiders(pt):
    """state override でなく、本当に constructor でデプロイして送る。残りは全部 owner へ、契約には何も残らない。"""
    art = solc_json(UNITDIR / "live" / "Contract.sol")["AaveV4Liquidator"]["bin"]
    args = encode(["address"] * 6, [pt["admin"], pt["spoke"], pt["morpho"], pt["aave"], pt["mgr"], pt["weth"]])
    r = pt["send"]({"data": "0x" + art + args.hex()})
    c = r["contractAddress"].lower()
    assert r["status"] == "0x1" and int(r["gasUsed"], 16) < 3_000_000
    # 自分が始めていない呼び戻しは、本物の貸し手・プールからでも断る
    ab = encode(["address", "bytes"], [c, b"\x00" * 32])
    for who, data in ((pt["morpho"], u.sel("poke(address,bytes)") + ab), (pt["mgr"], u.sel("poke(address,bytes)") + ab),
                      (pt["cl"], u.sel("poke(address)") + encode(["address"], [c]))):
        assert pt["send"]({"to": who, "data": "0x" + data.hex()})["status"] == "0x0"
    # 外の人が直接呼んでも断る（owner 自身からの呼び戻しも、貸し手でないので断る）
    for sig, types, vals in (("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]),
                             ("executeOperation(address,uint256,uint256,address,bytes)", ["address", "uint256", "uint256", "address", "bytes"], [pt["usdc"], 1, 0, c, b""]),
                             ("unlockCallback(bytes)", ["bytes"], [b""]), ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""])):
        with pytest.raises(RuntimeError) as e:
            _rpc(pt["url"], "eth_call", [{"from": pt["admin"], "to": c, "data": "0x" + (u.sel(sig) + encode(types, vals)).hex()}, "latest"])
        assert u.sel("BadCallback()").hex() in str(e.value)
    with pytest.raises(RuntimeError) as e:
        _rpc(pt["url"], "eth_call", [{"from": A(0xBAD), "to": c, "data": "0x" + (u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [pt["usdc"], 0])).hex()}, "latest"])
    assert u.sel("NotOwner()").hex() in str(e.value)
    # 他人が先に担保と同じトークンを送りつけていても、今回の分だけ売り、前からの分は残る（owner が rescue で取り出せる）
    pt["t"](pt["wee"], "mint(address,uint256)", [c, 7])
    snap = _rpc(pt["url"], "evm_snapshot", [])
    b0 = _bal(pt, pt["usdc"], pt["admin"])
    r = pt["send"]({"to": c, "data": "0x" + u.liq_data(0, 2, 0, pt["alice"], 4000 * USD, pt["routes"]["curve"], 399 * USD).hex()})
    assert r["status"] == "0x1" and abs(_bal(pt, pt["usdc"], pt["admin"]) - b0 - 400 * USD) <= 1
    assert [_bal(pt, k, c) for k in (pt["usdc"], pt["weth"], pt["wst"], pt["wee"])] == [0, 0, 0, 7]
    assert int(_rpc(pt["url"], "eth_getBalance", [c, "latest"]), 16) == 0
    # もう借金が無い人への 2 回目は取り消し（失うのはガス代だけ）
    b1 = _bal(pt, pt["usdc"], pt["admin"])
    assert pt["send"]({"to": c, "data": "0x" + u.liq_data(0, 2, 0, pt["alice"], 4000 * USD, pt["routes"]["curve"], 1).hex()})["status"] == "0x0"
    assert _bal(pt, pt["usdc"], pt["admin"]) == b1
    assert pt["send"]({"to": c, "data": "0x" + (u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [pt["wee"], 7])).hex()})["status"] == "0x1"
    assert _bal(pt, pt["wee"], pt["admin"]) == 7
    _rpc(pt["url"], "evm_revert", [snap])


@need_evm
def test_evm_unit_reads_and_simulates_the_mock_market(pt, monkeypatch):
    """番号の表・口座・建玉・値段の読みから試算とガスの見積もりまで、単位の関数だけで通す。"""
    monkeypatch.setattr(u, "USDC", pt["usdc"])
    monkeypatch.setattr(u, "DEBTS", (pt["usdc"],))
    monkeypatch.setattr(u, "SELLABLE", (pt["usdc"], pt["weth"], pt["wee"]))
    monkeypatch.setattr(u, "routes_for", lambda c, d: [] if c == pt["weth"] else [[]] if c == d else [pt["routes"]["velo"], pt["routes"]["v4"]])
    monkeypatch.setattr(u, "multicall", lambda calls, block="latest": [(True, u.call(t, d)) for t, d in calls])
    st = {}
    u.load_market(st, time.time())
    st["prices"], st["cash"] = u.read_prices(st), u.lender_cash()
    acc = u.read_accounts([pt["alice"], pt["carol"], A(0x1234)])
    assert acc[pt["alice"]] == (pytest.approx(4000), 0.95) and acc[pt["carol"]][1] == 1.05 and acc[A(0x1234)] is None
    rv = []
    _, got = u.best_of(st, pt["alice"], "latest", time.time() + 60, rv)
    best = max(got, key=lambda g: g["usd"])
    pair, usd = best["pair"], best["usd"]
    assert pair[:2] == (2, 0) and best["src"] == 0 and abs(usd - 400) < 0.01
    gas, how = u.gas_of(best["data"])
    assert how == "estimate" and 200_000 < gas < 1_500_000
