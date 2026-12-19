"""bots/fb_liq_silo1_arb のテスト。ネットワークなし（rpc を手元のにせの silo・QuoterV2 に差し替える）。
仮の呼び手に置く手組みの EVM の命令列は、このテストの中の小さな EVM（使っている命令だけ）で動かして、
approve と repayFor を正しい宛先・引数で呼ぶこと、repayFor が失敗したら取り消すことを確かめる。
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_silo1_arb"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E6, E18 = 10 ** 6, 10 ** 18
USDC = u.STABLES[0]
MAXU = 2 ** 256 - 1


def A(n):
    return "0x%040x" % n


def T(a):
    return "0x" + a[2:].lower().rjust(64, "0")


def run_evm(code, on_call):
    """使っている命令だけの EVM。→ "stop" か "revert"。on_call(to, data) → 成否（読み取りの呼び出しには bytes を返す）。"""
    stack, mem, pc = [], bytearray(512), 0
    while True:
        op = code[pc]
        if 0x60 <= op <= 0x7f:
            n = op - 0x5f
            stack.append(int.from_bytes(code[pc + 1:pc + 1 + n], "big"))
            pc += 1 + n
            continue
        pc += 1
        if op == 0x00:
            return "stop"
        if op == 0xfd:
            return "revert"
        if op == 0x1b:
            shift, val = stack.pop(), stack.pop()
            stack.append((val << shift) & MAXU)
        elif op == 0x52:
            off, val = stack.pop(), stack.pop()
            mem[off:off + 32] = val.to_bytes(32, "big")
        elif op == 0x19:
            stack.append(MAXU ^ stack.pop())
        elif op == 0x5a:
            stack.append(10 ** 6)
        elif op == 0xf1:
            _gas, to, value, aoff, asz, _roff, _rsz = [stack.pop() for _ in range(7)]
            assert value == 0
            stack.append(1 if on_call("0x%040x" % to, bytes(mem[aoff:aoff + asz])) else 0)
        elif op == 0xfa:
            _gas, to, aoff, asz, roff, rsz = [stack.pop() for _ in range(6)]
            ret = on_call("0x%040x" % to, bytes(mem[aoff:aoff + asz]))
            ok = isinstance(ret, bytes)
            if ok:
                mem[roff:roff + rsz] = ret[:rsz]
            stack.append(1 if ok else 0)
        elif op == 0x51:
            off = stack.pop()
            stack.append(int.from_bytes(mem[off:off + 32], "big"))
        elif op == 0x10:
            a, b = stack.pop(), stack.pop()
            stack.append(1 if a < b else 0)
        elif op == 0x50:
            stack.pop()
        elif op == 0x15:
            stack.append(1 if stack.pop() == 0 else 0)
        elif op == 0x57:
            dest, cond = stack.pop(), stack.pop()
            if cond:
                assert code[dest] == 0x5b
                pc = dest
        elif op == 0x5b:
            pass
        else:
            raise AssertionError("知らない命令 0x%02x" % op)


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false"):
        assert key in man
    note = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "notes" / "fb").glob("*" + UNIT + ".md"))
    for text in (src[:2200], man, note):
        for must in (u.EARNER, u.SILO, u.EVIDENCE_TX, "0x93a94ca3"):
            assert must in text
    assert not (UNITDIR / "live").exists()          # 本番用の契約は無い（paper のみ）
    assert u.S_FLASH.hex() == "93a94ca3" and u.S_REPAY_FOR.hex() == "976ce495" and u.S_SOLVENT.hex() == "38b51ce1"
    assert u.S_ASSETS.hex() == "67e4ac2c"
    assert u.T_LIQUIDATE.startswith("0xf3fa0eae") and u.T_BORROW.startswith("0x312a5e5e")


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(*a, **k):
        raise requests.exceptions.ConnectionError("Connection refused")
    monkeypatch.setattr(u.SESSION, "post", boom)
    monkeypatch.setattr(u.requests, "post", boom)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r
    json.dumps(r)


def test_rpc_retries_once_on_connection_reset(monkeypatch):
    class Resp:
        def json(self):
            return {"result": "0x10"}
    calls = []

    def first(*a, **k):
        calls.append("session")
        raise requests.exceptions.ConnectionError("Connection reset by peer")

    def second(url, **k):
        calls.append("fresh")
        assert url == u.RELAY and k["headers"] == {"X-QD-Caller": UNIT}
        return Resp()
    monkeypatch.setattr(u.SESSION, "post", first)
    monkeypatch.setattr(u.requests, "post", second)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_blockNumber", []) == "0x10" and calls == ["session", "fresh"]


def test_receiver_code_calls_approve_then_repay_for():
    user = A(0x71)
    for tokens in ([USDC], [USDC, u.WETH]):
        code = u.receiver_code(u.SILO, user, tokens)
        calls = []
        assert run_evm(code, lambda to, d: calls.append((to, d)) or True) == "stop"
        want = []
        for t in tokens:
            want.append((t, u.S_APPROVE + encode(["address", "uint256"], [u.SILO, MAXU])))
            want.append((u.SILO, u.S_REPAY_FOR + encode(["address", "address", "uint256"], [t, user, MAXU])))
        assert calls == want
        # repayFor が失敗したら取り消す（approve の失敗は無視する）
        assert run_evm(code, lambda to, d: to != u.SILO) == "revert"
        assert run_evm(code, lambda to, d: to == u.SILO) == "stop"
    # 元手なしの形：担保.approve(ROUTER) → ROUTER.exactInputSingle → 借金の通貨.approve(silo) → repayFor → 残高 < 下限なら取り消す
    code = u.receiver_code(u.SILO, user, [USDC], [(u.WETH, USDC, 500, 7 * E18)], 100 * E6)
    for bal, want_end in ((100 * E6, "stop"), (100 * E6 - 1, "revert")):
        calls = []

        def on_call(to, d):
            calls.append((to, d))
            return encode(["uint256"], [bal]) if d[:4] == u.S_BALANCE else True
        assert run_evm(code, on_call) == want_end
        assert calls == [
            (u.WETH, u.S_APPROVE + encode(["address", "uint256"], [u.ROUTER, MAXU])),
            (u.ROUTER, u.S_SWAP + encode(["(address,address,uint24,address,uint256,uint256,uint160)"],
                                         [(u.WETH, USDC, 500, u.DRY_RECV, 7 * E18, 0, 0)])),
            (USDC, u.S_APPROVE + encode(["address", "uint256"], [u.SILO, MAXU])),
            (u.SILO, u.S_REPAY_FOR + encode(["address", "address", "uint256"], [USDC, user, MAXU])),
            (USDC, u.S_BALANCE + encode(["address"], [u.DRY_RECV]))]
    assert run_evm(code, lambda to, d: to != u.ROUTER) == "revert"          # 換金が失敗したら取り消す
    assert u.S_SWAP.hex() == "04e45aaf"


def test_money_math():
    assert u.token_usd(USDC, 3000) == 1.0 and u.token_usd(u.WETH, 3000) == 3000.0 and u.token_usd(A(0x99), 3000) == 0.0
    # 相手の証拠の取引と同じ数字：USDC +158.260303、ガス 150 万 × 0.01 gwei × 3000 ドル ＋ L1 0.01 ドル
    p, cost, net = u.net_usd(158_260_303, 6, 1.0, 1_500_000, 10 ** 7, 3000.0)
    assert p == pytest.approx(158.260303) and cost == pytest.approx(0.055) and net == pytest.approx(158.205303)
    # 返す額：持分 → 額（切り上げ）＋ 0.05% ＋ 1
    assert u.repay_amount(10, 3001, 10) == 3001 + 1 + 1 and u.repay_amount(0, 5, 5) == 0 and u.repay_amount(5, 5, 0) == 0
    assert u.repay_amount(1, 10, 3) == 4 + 0 + 1
    # 残高の override：仮の呼び手の mapping の slot を一通り
    ov = u.funds_override([USDC])
    assert set(ov) == {USDC} and len(ov[USDC]["stateDiff"]) == len(u.SLOTS)
    # 取り消しの下限：試算の利益の 98% とガス代の 1.5 倍の大きい方。試算の利益は超えない。0 にはしない
    assert u.min_profit_for(1_000_000, 0.028, 1.0, 6) == 980_000 and u.min_profit_for(42_500, 0.028, 1.0, 6) == 42_000
    assert u.min_profit_for(30_000, 0.028, 1.0, 6) == 30_000 and u.min_profit_for(0, 0.028, 1.0, 6) == 1
    ao = u.atomic_override(A(0x71), USDC, [(u.WETH, USDC, 500, 5)], 9)
    assert set(ao) == {u.DRY_RECV} and ao[u.DRY_RECV]["code"] == "0x" + u.receiver_code(u.SILO, A(0x71), [USDC], [(u.WETH, USDC, 500, 5)], 9).hex()
    so = u.sim_override(A(0x71), [USDC])
    assert so[u.DRY_RECV]["code"] == "0x" + u.receiver_code(u.SILO, A(0x71), [USDC]).hex() and USDC in so


def log(topics, data, blk=10, tx="0xaa", addr=None):
    return {"address": addr or u.SILO, "topics": topics, "data": "0x" + data.hex(), "blockNumber": hex(blk), "transactionHash": tx}


def test_parse_logs():
    logs = [
        log([u.T_BORROW, T(USDC), T(A(0x71))], encode(["uint256"], [5]), 10),
        log([u.T_BORROW, T(USDC), T(A(0x72))], encode(["uint256"], [5]), 11, addr=A(0xBAD)),      # 別の契約は読まない
        log([u.T_LIQUIDATE, T(u.WETH), T(A(0x73))], encode(["uint256", "uint256"], [0, 7]), 12, "0xbb"),
        log([u.T_LIQUIDATE, T(USDC), T(A(0x73))], encode(["uint256", "uint256"], [9, 0]), 12, "0xbb"),
        log([u.T_LIQUIDATE, T(USDC)], b"", 13),                                                       # 形が違う
    ]
    users, liqs = u.parse_logs(logs)
    assert users == [(A(0x71), 10)]
    assert [(lq["asset"], lq["user"], lq["shares"], lq["seized"], lq["tx"]) for lq in liqs] == [
        (u.WETH, A(0x73), 0, 7, "0xbb"), (USDC, A(0x73), 9, 0, "0xbb")]


class Chain:
    """にせの Arbitrum：silo（資産 WETH・USDC）、QuoterV2、Multicall3。"""

    def __init__(self):
        self.head = 1_000_000
        self.logs = []
        self.insolvent = set()
        self.debt = {}             # user → (資産, 持分)
        self.coll = {}             # user → WETH の量
        self.weth_px = 3000        # 1 WETH = 3000 USDC（QuoterV2 の 0.05% だけにプールがある）
        self.sims = []
        self.atomic_ok = 0
        self.router_down = False
        self.debt_tokens = {u.WETH: A(0xD1), USDC: A(0xD2)}
        self.total_borrow = {u.WETH: 0, USDC: 5000 * E6}
        self.supply = {u.WETH: 0, USDC: 5000 * E6}

    def storage(self, asset):
        return encode(["address", "address", "address", "uint256", "uint256", "uint256"],
                      [A(0xC0), A(0xCC), self.debt_tokens[asset], 0, 0, self.total_borrow[asset]])

    def view(self, to, data, override=None, frm=None):
        to, s, arg = to.lower(), data[:4], data[4:]
        if to == u.MULTICALL3.lower():
            _, calls = decode(["bool", "(address,bytes)[]"], arg)
            out = []
            for t, d in calls:
                try:
                    out.append((True, self.view(t, d)))
                except u.RpcError:
                    out.append((False, b""))
            return encode(["(bool,bytes)[]"], [out])
        if to == u.SILO:
            if s == u.S_ASSETS:
                return encode(["address[]"], [[u.WETH, USDC]])
            if s == u.S_STORAGE:
                return self.storage("0x" + arg[12:32].hex())
            if s == u.S_SOLVENT:
                return encode(["bool"], ["0x" + arg[12:32].hex() not in self.insolvent])
            if s == u.S_FLASH:
                return self.flash(arg, override, frm)
        if to in (u.WETH, USDC) and s == u.S_DECIMALS:
            return encode(["uint256"], [18 if to == u.WETH else 6])
        if to in (u.WETH, USDC) and s == u.S_BALANCE:
            return encode(["uint256"], [u.BIG if override and to in override else 0])
        for asset, dt in self.debt_tokens.items():
            if to == dt and s == u.S_SUPPLY:
                return encode(["uint256"], [self.supply[asset]])
            if to == dt and s == u.S_BALANCE:
                d = self.debt.get("0x" + arg[12:32].hex())
                return encode(["uint256"], [d[1] if d and d[0] == asset else 0])
        if to == u.QUOTER_V2.lower() and s == u.S_QUOTE:
            (tin, tout, amt, fee, _lim), = decode(["(address,address,uint256,uint24,uint160)"], arg)
            if fee != 500 or {tin, tout} != {u.WETH, USDC}:
                raise u.RpcError({"message": "execution reverted"})
            out = amt * self.weth_px * E6 // E18 if tin == u.WETH else amt * E18 // (self.weth_px * E6)
            return encode(["uint256", "uint160", "uint32", "uint256"], [out * 9995 // 10000, 0, 1, 100000])
        raise u.RpcError({"message": "execution reverted", "data": "0x"})

    def flash(self, arg, override, frm):
        users, _data = decode(["address[]", "bytes"], arg)
        user = users[0]
        self.sims.append(user)
        if user not in self.insolvent:
            raise u.RpcError({"message": "execution reverted", "data": "0x" + u.sel("UserIsSolvent()").hex()})
        assert frm == u.DRY_RECV
        code = bytes.fromhex(override[u.DRY_RECV]["code"][2:])
        asset = self.debt[user][0]
        owed = self.debt[user][1] * self.total_borrow[asset] // self.supply[asset]
        funded = asset in override                       # 残高を override で置いた形（見積もり用）か、元手なしの形か
        bal = {u.WETH: 0, USDC: 0}
        bal[u.WETH] += self.coll[user]                   # silo は担保を先に渡す
        if funded:
            bal[asset] += u.BIG
        state = {"approved": set(), "repaid": False}

        def on_call(to, d):
            if d[:4] == u.S_APPROVE:
                spender, amt = decode(["address", "uint256"], d[4:])
                if amt == MAXU:
                    state["approved"].add((to, spender))
                return True
            if d[:4] == u.S_BALANCE:
                return encode(["uint256"], [bal[to]])
            if to == u.ROUTER and d[:4] == u.S_SWAP:
                (tin, tout, fee, rcpt, amt, _mn, _lim), = decode(["(address,address,uint24,address,uint256,uint256,uint160)"], d[4:])
                if (tin, u.ROUTER) not in state["approved"] or rcpt != u.DRY_RECV or fee != 500 or bal[tin] < amt or self.router_down:
                    return False
                bal[tin] -= amt
                bal[tout] += amt * self.weth_px * E6 // E18 * 9995 // 10000
                return True
            if to == u.SILO and d[:4] == u.S_REPAY_FOR and (asset, u.SILO) in state["approved"]:
                if decode(["address", "address", "uint256"], d[4:]) != (asset, user, MAXU) or bal[asset] < owed:
                    return False
                bal[asset] -= owed
                state["repaid"] = True
                return True
            return False
        if run_evm(code, on_call) != "stop" or not state["repaid"]:
            raise u.RpcError({"message": "execution reverted", "data": "0x" + u.sel("NotSolvent()").hex()})
        self.atomic_ok += 0 if funded else 1
        return encode(["address[]", "uint256[][]", "uint256[][]"], [[u.WETH, USDC], [[self.coll[user], 0]], [[0, self.debt[user][1]]]])

    def rpc(self, method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)
        if method == "eth_estimateGas":
            return hex(900_000)
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.SILO and f["topics"] == [[u.T_BORROW, u.T_LIQUIDATE]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_call":
            tx = params[0]
            if tx["to"].lower() in (u.SILO, u.QUOTER_V2.lower()) and bytes.fromhex(tx["data"][2:10]) in (u.S_FLASH, u.S_QUOTE):
                assert tx.get("gas") == hex(u.SIM_GAS)          # 試算にはガス上限を付ける
            ret = self.view(tx["to"], bytes.fromhex(tx["data"][2:]), params[2] if len(params) > 2 else None, tx.get("from"))
            return "0x" + ret.hex()
        raise AssertionError(method)


@pytest.fixture
def chain(monkeypatch):
    c = Chain()
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u, "eth_price", lambda state, now: 3000.0)
    return c


def test_step_counts_a_liquidatable_borrower_once_and_judges_the_race(chain):
    user, healthy = A(0x71), A(0x72)
    chain.logs = [log([u.T_BORROW, T(USDC), T(user)], encode(["uint256"], [1]), chain.head - 100),
                  log([u.T_BORROW, T(USDC), T(healthy)], encode(["uint256"], [1]), chain.head - 90)]
    chain.debt = {user: (USDC, 3000 * E6), healthy: (USDC, 10 * E6)}
    chain.coll = {user: 105 * E18 // 100}          # WETH 1.05 ＝ 3,150 USDC 相当
    state = {}
    r = u.step(state)
    assert r["errors"] == 0 and r["shape_verdict"].startswith("ok") and r["users"] == 3 and r["insolvent_users"] == 0
    assert r["fail_kind"] == {"no_opportunity": 1} and chain.sims == []
    # 清算できる状態になる
    chain.insolvent.add(user)
    r = u.step(state)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1 and "intents" not in r
    c = r["candidates"][0]
    repay = 3000 * E6 + 3000 * E6 * 5 // 10000 + 1
    sell = 3150 * E6 * 9995 // 10000
    assert c["result"] == "atomic_ok" and chain.atomic_ok >= 1 and c["min_profit"] == str((sell - repay) * 98 // 100)
    assert c["repay"] == str(repay) and c["sell_out"] == str(sell) and c["paths"] == ["v3:500"]
    assert c["profit"] == str(sell - repay) and c["gas"] == 900_000 and c["gas_src"] == "estimate"
    assert r["est_net_usd"] == pytest.approx((sell - repay) / E6 - (900_000 * 10 ** 7 / 1e18 * 3000 + 0.01), abs=1e-5)
    # 同じ機会は 2 回数えない
    r = u.step(state)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["sim_positive_now"] == 1
    # 他人が清算した（同じ取引の Liquidate 2 本は 1 回）→ 先に試算できていたので won_race
    chain.head += 50
    chain.insolvent.discard(user)
    chain.logs += [log([u.T_LIQUIDATE, T(u.WETH), T(user)], encode(["uint256", "uint256"], [0, 105 * E18 // 100]), chain.head - 10, "0xcc"),
                   log([u.T_LIQUIDATE, T(USDC), T(user)], encode(["uint256", "uint256"], [3000 * E6, 0]), chain.head - 10, "0xcc")]
    r = u.step(state)
    assert r["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["third_party_liqs"] == 1 and r["open_episodes"] == 0
    # 知っていた借り手を、試算できないまま取られた → lost_race。知らない借り手 → unknown
    chain.head += 50
    chain.logs += [log([u.T_LIQUIDATE, T(USDC), T(healthy)], encode(["uint256", "uint256"], [1, 0]), chain.head - 10, "0xdd"),
                   log([u.T_LIQUIDATE, T(USDC), T(A(0x99))], encode(["uint256", "uint256"], [1, 0]), chain.head - 9, "0xee")]
    r = u.step(state)
    assert r["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r["fail_kind"].get("race_lost") == 1
    assert r["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1}
    json.dumps(r)
    json.dumps(state)


def test_step_does_not_count_negative_dust_or_unpriced(chain):
    neg, dust, odd = A(0x81), A(0x82), A(0x83)
    chain.logs = [log([u.T_BORROW, T(USDC), T(x)], encode(["uint256"], [1]), chain.head - 100) for x in (neg, dust)]
    chain.logs.append(log([u.T_BORROW, T(u.WETH), T(odd)], encode(["uint256"], [1]), chain.head - 100))
    chain.debt = {neg: (USDC, 3000 * E6), dust: (USDC, E6 // 10), odd: (u.WETH, E18)}
    chain.total_borrow[u.WETH] = chain.supply[u.WETH] = 10 * E18
    chain.coll = {neg: 9 * E18 // 10, dust: E18, odd: 0}       # 担保 2,700 USDC 相当 < 借金 3,000
    chain.insolvent |= {neg, dust, odd}
    state = {}
    r = u.step(state)
    assert r["sim_positive_step"] == 0 and r["positive"] == 0 and r["est_net_usd"] == 0.0
    assert r["fail_kind"].get("sim_negative") == 2 and r["fail_kind"].get("dust_skipped") == 1
    by = {c["user"]: c for c in r["candidates"]}
    assert by[neg]["result"] == "sim_ok" and by[neg]["net_usd"] < 0 and by[dust]["result"] == "dust"
    # 担保を受け取れない借り手（WETH の借金、担保 0）：売値 0 − 返す額 ＜ 0 で数えない
    assert by[odd]["net_usd"] < 0
    # 断られた借り手は、しばらく試算し直さない
    n = len(chain.sims)
    r = u.step(state)
    assert len(chain.sims) == n and r["skipped_users"] == 3


def test_step_stops_when_silo_shape_is_wrong(chain, monkeypatch):
    monkeypatch.setattr(chain, "storage", lambda asset: b"\x00" * 192)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"market_config_bad": 1} and r["opportunities"] == 0


def test_step_does_not_count_when_the_one_call_form_reverts(chain):
    user = A(0x71)
    chain.logs = [log([u.T_BORROW, T(USDC), T(user)], encode(["uint256"], [1]), chain.head - 100)]
    chain.debt = {user: (USDC, 3000 * E6)}
    chain.coll = {user: 105 * E18 // 100}
    chain.insolvent.add(user)
    chain.router_down = True          # 見積もりはプラスだが、元手なしの 1 取引の形では換金が通らない
    r = u.step({})
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["positive"] == 0 and r["est_net_usd"] == 0.0
    assert r["fail_kind"].get("sim_revert_swap") == 1 and r["candidates"][0]["result"] == "atomic_revert:NotSolvent"
    assert r["revert_detail"] == {"atomic:NotSolvent": 1} and chain.atomic_ok == 0


def test_log_chunk_shrinks_on_range_error_and_grows_back(chain, monkeypatch):
    state, real, n = {}, chain.rpc, {"logs": 0}

    def narrow(method, params, timeout=20):
        if method == "eth_getLogs":
            n["logs"] += 1
            raise u.RpcError({"code": -32602, "message": "logs_range_too_large"})
        return real(method, params, timeout)
    monkeypatch.setattr(u, "rpc", narrow)
    r = u.step(state)
    assert r["fail_kind"].get("rpc_range") == 2 and state["chunk"] == u.LOG_CHUNK // 2 and r["scan"]["chunk"] == u.LOG_CHUNK // 2
    # 断られなかった回は倍に戻す（上限は LOG_CHUNK）
    monkeypatch.setattr(u, "rpc", real)
    back = state["back"]
    r = u.step(state)
    assert "rpc_range" not in r["fail_kind"] and state["chunk"] == u.LOG_CHUNK and state["back"] < back
    u.step(state)
    assert state["chunk"] == u.LOG_CHUNK


def test_min_chunk_reaches_the_narrowest_provider():
    # 中継の Arbitrum には幅 100 までの提供元がある（12-19：500 でも logs_range_too_large）
    assert u.MIN_CHUNK <= 100


def test_not_enough_liquidity_is_counted_as_illiquid_not_positive(chain, monkeypatch):
    user = A(0x71)
    chain.logs = [log([u.T_BORROW, T(USDC), T(user)], encode(["uint256"], [1]), chain.head - 100)]
    chain.debt = {user: (USDC, 3000 * E6)}
    chain.coll = {user: 105 * E18 // 100}
    chain.insolvent.add(user)

    def dry(arg, override, frm):        # 証拠の取引の 1 つ前のブロックの本物の silo と同じ断り方
        raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x4323a555"})
    monkeypatch.setattr(chain, "flash", dry)
    r = u.step({})
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 0
    assert r["fail_kind"] == {"collateral_illiquid": 1} and r["revert_detail"] == {"NotEnoughLiquidity": 1}
    assert r["candidates"][0]["result"] == "NotEnoughLiquidity"


def test_two_hop_sale_pendle_weth_usdce(monkeypatch):
    """12-19：この silo の担保は PENDLE、借金は USDC.e。直のプールが無ければ WETH 経由の 2 段で売り、1 取引の形でも 2 回換金してから返す。"""
    pendle = "0x0c880f6761f1af8d9aa9c466984b80dab9a8c9e8"
    assert USDC == "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8" and u.WETH == "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
    assert u.CHAIN == "arbitrum" and 51 in u.SLOTS and 9 in u.SLOTS
    quotes = {(pendle, u.WETH): (174 * 10 ** 15, 3000), (u.WETH, USDC): (232 * E6, 500)}
    monkeypatch.setattr(u, "quote_single", lambda a, b, amt: quotes.get((a, b), (0, 0)))
    out, path, swaps = u.sell_quote(pendle, USDC, 286 * E18)
    assert out == 232 * E6 and path == "v3:3000>weth>v3:500"
    assert swaps == [(pendle, u.WETH, 3000, 286 * E18), (u.WETH, USDC, 500, 174 * 10 ** 15)]
    user = A(0x7be4)
    code = u.receiver_code(u.SILO, user, [USDC], swaps, 40 * E6)
    calls = []

    def on_call(to, d):
        calls.append((to, d))
        return encode(["uint256"], [49 * E6]) if d[:4] == u.S_BALANCE else True
    assert run_evm(code, on_call) == "stop"
    swap_t = "(address,address,uint24,address,uint256,uint256,uint160)"
    assert calls == [
        (pendle, u.S_APPROVE + encode(["address", "uint256"], [u.ROUTER, MAXU])),
        (u.ROUTER, u.S_SWAP + encode([swap_t], [(pendle, u.WETH, 3000, u.DRY_RECV, 286 * E18, 0, 0)])),
        (u.WETH, u.S_APPROVE + encode(["address", "uint256"], [u.ROUTER, MAXU])),
        (u.ROUTER, u.S_SWAP + encode([swap_t], [(u.WETH, USDC, 500, u.DRY_RECV, 174 * 10 ** 15, 0, 0)])),
        (USDC, u.S_APPROVE + encode(["address", "uint256"], [u.SILO, MAXU])),
        (u.SILO, u.S_REPAY_FOR + encode(["address", "address", "uint256"], [USDC, user, MAXU])),
        (USDC, u.S_BALANCE + encode(["address"], [u.DRY_RECV]))]
    # 残りが下限に届かなければ取り消す
    assert run_evm(u.receiver_code(u.SILO, user, [USDC], swaps, 50 * E6), on_call) == "revert"
    # 相手の清算の Liquidate のログ（RPC の答え fb-20261218-1705-silo1-arb-ea99 の実物）が読める
    logs = [{"address": u.SILO, "topics": ["0xf3fa0eaee8f258c23b013654df25d1527f98a5c7ccd5e951dd77caca400ef972", T(pendle), T(u.SEED_USERS[0])],
             "data": "0x" + "0" * 64 + "00000000000000000000000000000000000000000000000f83f3b63cdfbd7d57",
             "blockNumber": "0x1fd23e7b", "transactionHash": u.EVIDENCE_TX}]
    users, liqs = u.parse_logs(logs)
    assert users == [] and liqs == [{"block": 533872251, "tx": u.EVIDENCE_TX, "asset": pendle, "user": u.SEED_USERS[0],
                                     "shares": 0, "seized": 286209304716520553815}]


def test_state_window_is_provider_window_not_error():
    # 12-19 17:50 judge：中継の Arbitrum の提供元の state_window（-32011）は errors に数えない
    win = u.RpcError({"code": -32011, "message": "state_window; see provider docs", "data": {}})
    assert u.rpc_kind(win) == "provider_window"
    res = {"fail_kind": {}, "errors": 0}
    u.fail(res, u.rpc_kind(win), "logs_back:x")
    assert res["errors"] == 0 and res["fail_kind"] == {"provider_window": 1}
    assert u.rpc_kind(u.RpcError({"message": "query exceeds max block range 100"})) == "rpc_range"
