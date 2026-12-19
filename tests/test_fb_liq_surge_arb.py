"""bots/fb_liq_surge_arb のテスト。ネットワークなし（rpc を手元のにせのプール・通貨・QuoterV2 に差し替える）。
仮の呼び手に置く手組みの EVM の命令列は、このテストの中の小さな EVM（使っている命令だけ）で動かして、
approve と liquidate を正しい宛先・引数で呼ぶこと、残高 2 語を返すこと、liquidate が失敗したら理由を付けて取り消すことを確かめる。
"""
import importlib.util
import json
import sys
from pathlib import Path

import requests
from eth_abi import decode, encode

UNIT = "fb_liq_surge_arb"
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
MAXU = 2 ** 256 - 1
POOL = u.SEED_POOLS[0]
POOL2 = u.SEED_POOLS[1]
USDT = u.STABLES[0]
DAI = u.STABLES[3]
WETH = u.WETH
NOT_LIQ = bytes.fromhex(u.E_STRING[2:]) + encode(["string"], ["Pool: borrower not liquidatable"])


def A(n):
    return "0x%040x" % n


def T(a):
    return "0x" + a[2:].lower().rjust(64, "0")


def run_evm(code, calldata, on_call, self_addr=u.DRY_RECV, caller=u.SIM_FROM):
    """使っている命令だけの EVM。→ ("return", bytes) か ("revert", bytes)。on_call(to, data) → (成否, 戻り値)。"""
    stack, mem, pc, last = [], bytearray(512), 0, b""
    while True:
        op = code[pc]
        if 0x60 <= op <= 0x7f:
            n = op - 0x5f
            stack.append(int.from_bytes(code[pc + 1:pc + 1 + n], "big"))
            pc += 1 + n
            continue
        pc += 1
        if op == 0x00:
            return "return", b""
        if op == 0xf3:
            off, size = stack.pop(), stack.pop()
            return "return", bytes(mem[off:off + size])
        if op == 0xfd:
            off, size = stack.pop(), stack.pop()
            return "revert", bytes(mem[off:off + size])
        if op == 0x1b:
            shift, val = stack.pop(), stack.pop()
            stack.append((val << shift) & MAXU)
        elif op == 0x52:
            off, val = stack.pop(), stack.pop()
            mem[off:off + 32] = val.to_bytes(32, "big")
        elif op == 0x19:
            stack.append(MAXU ^ stack.pop())
        elif op == 0x35:
            off = stack.pop()
            stack.append(int.from_bytes(calldata[off:off + 32].ljust(32, b"\0"), "big"))
        elif op == 0x30:
            stack.append(int(self_addr, 16))
        elif op == 0x33:
            stack.append(int(caller, 16))
        elif op == 0x14:
            stack.append(1 if stack.pop() == stack.pop() else 0)
        elif op == 0x51:
            off = stack.pop()
            stack.append(int.from_bytes(mem[off:off + 32], "big"))
        elif op == 0x10:
            a, b = stack.pop(), stack.pop()
            stack.append(1 if a < b else 0)
        elif op == 0x5a:
            stack.append(10 ** 6)
        elif op == 0xf1:
            _gas, to, value, aoff, asz, _roff, _rsz = [stack.pop() for _ in range(7)]
            assert value == 0
            ok, last = on_call("0x%040x" % to, bytes(mem[aoff:aoff + asz]))
            stack.append(1 if ok else 0)
        elif op == 0xfa:
            _gas, to, aoff, asz, roff, rsz = [stack.pop() for _ in range(6)]
            ok, last = on_call("0x%040x" % to, bytes(mem[aoff:aoff + asz]))
            if ok:
                mem[roff:roff + rsz] = last[:rsz]
            stack.append(1 if ok else 0)
        elif op == 0x3d:
            stack.append(len(last))
        elif op == 0x3e:
            dst, off, size = stack.pop(), stack.pop(), stack.pop()
            mem[dst:dst + size] = last[off:off + size]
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


class Chain:
    """にせのチェーン：プール 2 つ（USDT/WETH・DAI/WETH）、借り手、QuoterV2（WETH 1 個 = price の貸す通貨）。"""

    def __init__(self):
        self.head = 1_000_000
        self.pools = {POOL.lower(): {"loan": USDT, "coll": WETH}, POOL2.lower(): {"loan": DAI, "coll": WETH}}
        self.dec = {USDT: 6, DAI: 18, WETH: 18, u.USDC: 6}
        self.pos = {}            # (pool, user) → [debt, collateral, liquidatable]
        self.logs = []
        self.price = 1560.0      # 貸す通貨 / WETH
        self.gas_price = 10 ** 7
        self.calls = []
        self.sim_calls = 0
        self.fundable = {USDT, DAI}
        self.uni = {(WETH, USDT, 500): A(0x7001), (WETH, DAI, 500): A(0x7002)}     # Uniswap v3 のプール（にせ）
        self.swap_cut = 0            # 見積もりより実際の受け取りが少ない分（貸す通貨の最小単位）
        self.atomic_calls = 0

    def add(self, pool, user, debt, coll, liq, block=None, log=True):
        self.pos[(pool.lower(), user.lower())] = [debt, coll, liq]
        if log:
            self.logs.append({"address": pool.lower(), "topics": [u.T_BORROW, T(user)], "data": "0x" + encode(["uint256"], [debt]).hex(),
                              "blockNumber": hex(block or self.head - 100), "transactionHash": "0x" + "b" * 64})

    def third_party_liquidates(self, pool, user, block, caller=u.EARNERS[0]):
        d = self.pos[(pool.lower(), user.lower())]
        self.logs.append({"address": pool.lower(), "topics": [u.T_LIQUIDATE, T(user), T(caller)],
                          "data": "0x" + encode(["uint256", "uint256"], [d[0], d[1]]).hex(), "blockNumber": hex(block),
                          "transactionHash": "0x" + "c" * 64})
        d[0] = d[1] = 0

    # ---- 読み取り ----
    def view(self, to, data, bal=None):
        to, s, arg = to.lower(), data[:4], data[4:]
        if to in self.pools:
            if s == u.S_LOAN:
                return True, encode(["address"], [self.pools[to]["loan"]])
            if s == u.S_COLL:
                return True, encode(["address"], [self.pools[to]["coll"]])
            if s in (u.S_DEBT_SHARES, u.S_COLL_BAL):
                d = self.pos.get((to, u.word_addr(arg[:32])), [0, 0, False])
                return True, encode(["uint256"], [d[0] if s == u.S_DEBT_SHARES else d[1]])
            return False, b""
        if to in self.dec:
            if s == u.S_DECIMALS:
                return True, encode(["uint256"], [self.dec[to]])
            if s == u.S_BALANCE:
                return True, encode(["uint256"], [(bal or {}).get(to, 0)])
        return False, b""

    def quote(self, data):
        (tin, tout, amount, fee, _lim), = decode(["(address,address,uint256,uint24,uint160)"], data[4:])
        tin, tout = tin.lower(), tout.lower()
        if tin == WETH and tout in (USDT, DAI) and fee == 500:
            return True, encode(["uint256", "uint160", "uint32", "uint256"],
                                [int(amount * self.price * 10 ** self.dec[tout] / E18), 0, 0, 0])
        return False, b""

    # ---- 仮の呼び手（override のコードを小さな EVM で動かす） ----
    def run_receiver(self, code, calldata, bal):
        pool, user, loan, coll = [a.lower() for a in decode(["address"] * 4, calldata)]
        snap = (dict(bal), {k: list(v) for k, v in self.pos.items()})
        allow = set()

        def on_call(to, data):
            s = data[:4]
            if s == u.S_APPROVE:
                assert to == loan and u.word_addr(data[4:36]) == pool and u.word_int(data[36:68]) == MAXU
                allow.add((to, pool))
                return True, encode(["bool"], [True])
            if s == u.S_LIQUIDATE:
                assert to == pool and u.word_int(data[36:68]) == MAXU and (loan, pool) in allow
                d = self.pos.get((pool, u.word_addr(data[4:36])), [0, 0, False])
                if not d[2] or d[0] <= 0:
                    return False, NOT_LIQ
                bal[loan] = bal.get(loan, 0) - d[0]
                bal[coll] = bal.get(coll, 0) + d[1]
                d[0] = d[1] = 0
                return True, b""
            return self.view(to, data, bal)

        kind, ret = run_evm(code, calldata, on_call)
        if kind == "revert":
            bal.clear()
            bal.update(snap[0])
            self.pos = snap[1]
            return False, ret
        return True, ret

    def run_atomic(self, code):
        """元手なしの 1 取引の形：にせの Uniswap v3 のプールが貸す通貨を先に渡し、呼び戻し、担保が払われたかを確かめる。"""
        bal, saved = {}, {k: list(v) for k, v in self.pos.items()}
        unis = {v: k for k, v in self.uni.items()}

        def on_call(to, data, depth=[0]):
            s = data[:4]
            if to in unis and s == u.S_UNI_SWAP:
                coll, loan, _fee = unis[to]
                rcpt, zfo, amount, limit, blob = decode(["address", "bool", "int256", "uint160", "bytes"], data[4:])
                assert rcpt.lower() == u.DRY_RECV and blob == b"" and amount > 0 and len(data) == 0xc4
                assert zfo == (int(coll, 16) < int(loan, 16)) and limit == (u.MIN_SQRT if zfo else u.MAX_SQRT)
                out = int(amount * self.price * 10 ** self.dec[loan] / E18) - self.swap_cut
                bal[loan] = bal.get(loan, 0) + out
                before = bal.get(("uni", coll), 0)
                kind, ret = run_evm(code, b"\xfa\x46\x1e\x33" + encode(["int256", "int256", "bytes"], [amount, -out, b""]), on_call, caller=to)
                if kind == "revert":
                    return False, ret
                if bal.get(("uni", coll), 0) - before < amount:
                    return False, b""
                return True, b""
            if s == u.S_APPROVE:
                return True, encode(["bool"], [True])
            if s == u.S_LIQUIDATE and to in self.pools:
                d = self.pos.get((to, u.word_addr(data[4:36])), [0, 0, False])
                loan, coll = self.pools[to]["loan"], self.pools[to]["coll"]
                if not d[2] or d[0] <= 0:
                    return False, NOT_LIQ
                if bal.get(loan, 0) < d[0]:
                    return False, b""
                bal[loan] -= d[0]
                bal[coll] = bal.get(coll, 0) + d[1]
                d[0] = d[1] = 0
                return True, b""
            if s == u.S_TRANSFER:
                dst, amt = u.word_addr(data[4:36]), u.word_int(data[36:68])
                if bal.get(to, 0) < amt:
                    return False, b""
                bal[to] -= amt
                bal[("uni", to)] = bal.get(("uni", to), 0) + amt
                assert dst in unis
                return True, encode(["bool"], [True])
            return self.view(to, data, bal)

        kind, ret = run_evm(code, b"", on_call)
        self.pos = saved
        return kind, ret

    def eth_call(self, tx, override):
        to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
        ov = {k.lower(): v for k, v in (override or {}).items()}
        bal = {t: u.BIG for t in ov if t in self.fundable and "stateDiff" in ov[t]}
        code = bytes.fromhex(ov.get(u.DRY_RECV, {}).get("code", "0x")[2:])
        if to == u.DRY_RECV:
            assert "gas" in tx and tx["from"] == u.SIM_FROM and list(ov) == [u.DRY_RECV]     # 残高は置かない・ガス上限あり
            self.atomic_calls += 1
            kind, ret = self.run_atomic(code)
            if kind == "revert":
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + ret.hex()})
            return ret
        if to == u.V3_FACTORY:
            a, b, fee = decode(["address", "address", "uint24"], data[4:])
            assert data[:4] == u.S_GET_POOL
            return encode(["address"], [self.uni.get((a.lower(), b.lower(), fee), u.ZERO)])
        if to == u.MULTICALL3.lower():
            assert data[:4] == u.S_TRY
            _req, calls = decode(["bool", "(address,bytes)[]"], data[4:])
            saved = {k: list(v) for k, v in self.pos.items()}
            out = []
            for t, d in calls:
                if t.lower() == u.DRY_RECV and code:
                    assert "gas" in tx        # 試算にはガス上限を付ける
                    self.sim_calls += 1
                    out.append(self.run_receiver(code, d, bal))
                else:
                    out.append(self.view(t, d, bal))
            self.pos = saved                  # eth_call は状態を変えない
            return encode(["(bool,bytes)[]"], [out])
        if to == u.QUOTER_V2.lower():
            ok, ret = self.quote(data)
            if not ok:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x"})
            return ret
        ok, ret = self.view(to, data, bal)
        if not ok:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x"})
        return ret

    def rpc(self, method, params, timeout=20):
        self.calls.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_estimateGas":
            return hex(390_000 if params[0]["from"] == u.SIM_FROM else 180_000)
        if method == "eth_getLogs":
            f = params[0]
            assert isinstance(f["address"], list) and f["topics"] == [[u.T_BORROW, u.T_LIQUIDATE]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi and lg["address"] in f["address"]]
        if method == "eth_call":
            return "0x" + self.eth_call(params[0], params[2] if len(params) > 2 else None).hex()
        raise AssertionError(method)


def setup(monkeypatch):
    ch = Chain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "eth_price", lambda state, now: 1560.0)
    return ch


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
    for text in (src[:3000], man, note):
        for must in u.EARNERS + u.EVIDENCE_TXS + u.SEED_POOLS[:2]:
            assert must in text
    assert not (UNITDIR / "live").exists()          # 本番用の契約は無い（paper のみ）
    # イベントと関数の番号（Liquidate は実際のログ 2 本の topic0 と同じ）
    assert u.T_LIQUIDATE == "0xf3fa0eaee8f258c23b013654df25d1527f98a5c7ccd5e951dd77caca400ef972"
    assert u.T_BORROW.startswith("0xcbc04eca") and u.S_LIQUIDATE.hex() == "bcbaf487"
    assert u.S_DEBT_SHARES.hex() == "adaf958d" and u.S_COLL_BAL.hex() == "c964a2f2"
    assert u.S_LOAN.hex() == "6ebcd5e2" and u.S_COLL.hex() == "f5f1f1a7"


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
        calls.append(("session", k.get("headers")))
        raise requests.exceptions.ConnectionError("Connection reset by peer")

    def second(*a, **k):
        calls.append(("fresh", k.get("headers")))
        return Resp()
    monkeypatch.setattr(u.SESSION, "post", first)
    monkeypatch.setattr(u.requests, "post", second)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_blockNumber", []) == "0x10"
    assert [c[0] for c in calls] == ["session", "fresh"] and calls[1][1] == {"X-QD-Caller": UNIT}


def test_receiver_code_calls_approve_then_liquidate_and_returns_balances():
    code = u.receiver_code()
    user = A(0xabc)
    data = encode(["address"] * 4, [POOL, user, USDT, WETH])
    seen = []

    def on_call(to, d):
        seen.append((to, d[:4]))
        if d[:4] == u.S_APPROVE:
            assert to == USDT and u.word_addr(d[4:36]) == POOL.lower() and u.word_int(d[36:68]) == MAXU and len(d) == 0x44
            return True, encode(["bool"], [True])
        if d[:4] == u.S_LIQUIDATE:
            assert to == POOL.lower() and u.word_addr(d[4:36]) == user and u.word_int(d[36:68]) == MAXU and len(d) == 0x44
            return True, b""
        assert d[:4] == u.S_BALANCE and u.word_addr(d[4:36]) == u.DRY_RECV and len(d) == 0x24
        return True, encode(["uint256"], [111 if to == USDT else 222])

    kind, ret = run_evm(code, data, on_call)
    assert kind == "return" and decode(["uint256", "uint256"], ret) == (111, 222)
    assert [s for _, s in seen] == [u.S_APPROVE, u.S_LIQUIDATE, u.S_BALANCE, u.S_BALANCE]
    assert [t for t, _ in seen] == [USDT, POOL.lower(), USDT, WETH]


def test_receiver_code_reverts_with_pool_reason_when_liquidate_fails():
    def on_call(to, d):
        if d[:4] == u.S_LIQUIDATE:
            return False, NOT_LIQ
        return True, encode(["bool"], [True])
    kind, ret = run_evm(u.receiver_code(), encode(["address"] * 4, [POOL, A(1), USDT, WETH]), on_call)
    assert kind == "revert" and ret == NOT_LIQ
    assert u.revert_name(ret) == "req:Pool: borrower not liquidatable"


def test_healthy_borrowers_give_no_opportunity(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(POOL, A(0x11), 7 * E6, 5 * 10 ** 15, False)
    ch.add(POOL2, A(0x12), 5 * E18, 4 * 10 ** 15, False)
    r = u.step({})
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["positive"] == 0
    assert r["shape_verdict"].startswith("ok：プール 2") and r["users"] == 4 and r["debtors"] == 2 and r["liquidatable"] == 0
    assert r["not_liquidatable"] == {"req:Pool: borrower not liquidatable": 2}
    assert r["fail_kind"] == {"no_opportunity": 1}
    json.dumps(r)


def test_liquidatable_and_profitable_counts_once_with_exact_amounts(monkeypatch):
    ch = setup(monkeypatch)
    # 証拠 1 と同じ大きさ：USDT 6.985784 を返して WETH 0.004614 を受け取る。1 WETH = 1560 USDT で売ると 7.19784
    ch.add(POOL, A(0x21), 6_985_784, 4_614_000_000_000_000, True)
    ch.add(POOL, A(0x22), 3 * E6, 10 ** 15, False)
    ch.gas_price = 10 ** 7          # 0.01 gwei
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 1 and r["positive"] == 1 and r["sim_positive_step"] == 1
    c = r["candidates"][0]
    assert c["pool"] == POOL.lower() and c["user"] == A(0x21) and c["repay"] == "6985784" and c["received"] == "4614000000000000"
    assert c["path"] == "v3:500" and c["sell_out"] == "7197840" and c["profit"] == "212056"
    assert c["result"] == "atomic_ok" and c["flash_pool"] == A(0x7001) and c["gas_src"] == "estimate_atomic" and ch.atomic_calls == 1
    gas = 390_000
    cost = gas * 10 ** 7 / 1e18 * 1560.0 + u.L1_FEE_USD
    assert c["gas"] == gas and abs(c["net_usd"] - (0.212056 - cost)) < 1e-6 and abs(r["est_net_usd"] - c["net_usd"]) < 1e-6
    # 取り消しの下限はガス代の 1.5 倍以上（試算の利益の半分にしない）
    assert int(c["min_profit"]) >= int(cost * 1.5 * E6) and int(c["min_profit"]) == 212056 * 98 // 100
    # 同じ機会は 2 回数えない
    r2 = u.step(st)
    assert r2["positive"] == 0 and r2["sim_positive_step"] == 0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    # 他人が清算した → 先に見つけていた（won_race）。相手の清算者として数える
    ch.head += 50
    ch.third_party_liquidates(POOL, A(0x21), ch.head - 10)
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["liquidatable"] == 0 and r3["open_episodes"] == 0
    assert r3["top_liquidators"][0] == (u.EARNERS[0], 1) and r3["earner_seen"] == 1
    json.dumps(r3)


def test_atomic_shape_reverts_when_swap_pays_less_than_floor(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(POOL, A(0x21), 6_985_784, 4_614_000_000_000_000, True)
    ch.swap_cut = 50_000             # 実際の受け取りが見積もりより 0.05 少ない → 残りが下限（98%）未満 → 取り消し
    st = {}
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["fail_kind"] == {"sim_revert_swap": 1}
    assert r["candidates"][0]["result"] == "atomic_revert:revert_no_data" and ch.atomic_calls == 1
    # 借金に足りないほど少ない → liquidate の中で取り消し（理由なし）
    ch.swap_cut = 1_000_000
    st["skip"] = {}
    r2 = u.step(st)
    assert r2["positive"] == 0 and r2["candidates"][0]["result"].startswith("atomic_revert:")


def test_atomic_code_branches_on_caller():
    uni, user = A(0x7001), A(0x21)
    code = u.atomic_code(POOL.lower(), user, USDT, WETH, uni, 4_614_000_000_000_000, 100_000)
    seen = []

    def cb_call(to, d):
        seen.append((to, d[:4]))
        if d[:4] == u.S_TRANSFER:
            assert to == WETH and u.word_addr(d[4:36]) == uni and u.word_int(d[36:68]) == 4_614_000_000_000_000
        if d[:4] == u.S_LIQUIDATE:
            assert to == POOL.lower() and u.word_addr(d[4:36]) == user and u.word_int(d[36:68]) == MAXU
        if d[:4] == u.S_APPROVE:
            assert to == USDT and u.word_addr(d[4:36]) == POOL.lower()
        return True, encode(["bool"], [True])
    # 換金のプールからの呼び戻し：approve → liquidate → 担保を払う
    assert run_evm(code, b"\xfa\x46\x1e\x33" + b"\0" * 96, cb_call, caller=uni) == ("return", b"")
    assert [s for _, s in seen] == [u.S_APPROVE, u.S_LIQUIDATE, u.S_TRANSFER]
    # 外からの呼び出し：swap を呼び、残りが下限未満なら取り消す・足りていれば残高を返す
    for left, want in ((99_999, "revert"), (100_000, "return")):
        def top_call(to, d, left=left):
            if d[:4] == u.S_UNI_SWAP:
                assert to == uni and u.word_addr(d[4:36]) == u.DRY_RECV and u.word_int(d[36:68]) == 1      # WETH < USDT ＝ token0 を入れる
                assert u.word_int(d[68:100]) == 4_614_000_000_000_000 and u.word_int(d[100:132]) == u.MIN_SQRT
                return True, b""
            assert d[:4] == u.S_BALANCE and to == USDT
            return True, encode(["uint256"], [left])
        kind, ret = run_evm(code, b"", top_call)
        assert kind == want and (kind == "revert" or u.word_int(ret) == left)
    # 呼び戻しの中の liquidate が失敗したら理由を付けて取り消す
    kind, ret = run_evm(code, b"", lambda to, d: (False, NOT_LIQ) if d[:4] == u.S_LIQUIDATE else (True, b""), caller=uni)
    assert kind == "revert" and ret == NOT_LIQ


def test_liquidatable_but_underwater_is_negative_and_not_counted(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(POOL, A(0x31), 8 * E6, 4_614_000_000_000_000, True)      # 担保を売っても 7.19 ＜ 借金 8
    st = {}
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["result"] == "sim_negative" and r["candidates"][0]["net_usd"] < 0
    r2 = u.step(st)                                                 # しばらく読み直さない
    assert r2["opportunities"] == 0 and r2["skipped_users"] == 1


def test_two_borrowers_in_one_batch_use_balance_differences(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(POOL, A(0x41), 10 * E6, 7 * 10 ** 15, True)
    ch.add(POOL, A(0x42), 20 * E6, 14 * 10 ** 15, True)
    ch.add(POOL2, A(0x43), 2 * E18, 10 ** 15, True)                  # DAI 2 を返して 1.56 の担保 ＝ 損
    r = u.step({})
    assert r["liquidatable"] == 3 and ch.sim_calls == 3
    by = {c["user"]: c for c in r["candidates"]}
    assert by[A(0x41)]["repay"] == str(10 * E6) and by[A(0x41)]["received"] == str(7 * 10 ** 15)
    assert by[A(0x42)]["repay"] == str(20 * E6) and by[A(0x42)]["received"] == str(14 * 10 ** 15)
    assert by[A(0x43)]["repay"] == str(2 * E18) and by[A(0x43)]["result"] == "sim_negative"
    assert r["positive"] == 2


def test_dust_and_unfundable_and_lost_race(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(POOL, A(0x51), 100_000, 10 ** 14, True)                   # 借金 0.1 ドル ＝ 小口
    ch.fundable = {USDT}                                             # DAI は override で残高を置けない
    ch.add(POOL2, A(0x52), 5 * E18, 4 * 10 ** 15, True)
    ch.add(POOL, A(0x53), 9 * E6, 5 * 10 ** 15, False)
    st = {}
    r = u.step(st)
    assert r["fund_override_failed"] == 1 and r["liquidatable"] == 1 and r["fail_kind"] == {"dust_skipped": 1}
    assert r["opportunities"] == 0
    # 知っていたが試算で通っていなかった借り手が他人に清算された → lost_race
    ch.head += 50
    ch.third_party_liquidates(POOL, A(0x53), ch.head - 5, caller=u.EARNERS[1])
    r2 = u.step(st)
    assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r2["fail_kind"].get("race_lost") == 1


def test_pools_unreadable_stops_with_config_error(monkeypatch):
    ch = setup(monkeypatch)
    ch.pools = {}
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"market_config_bad": 1} and "読めない" in r["shape_verdict"]


def test_min_profit_floor():
    assert u.min_profit_for(1_000_000, 0.02, 1.0, 6) == 980_000
    assert u.min_profit_for(30_500, 0.02, 1.0, 6) == 30_000         # ガス代の 1.5 倍
    assert u.min_profit_for(10_000, 0.02, 1.0, 6) == 10_000         # 試算の利益は超えない
