"""bots/fb_liq_sumer_base のテスト。ネットワークなし（rpc を手元のにせの市場・WETH・Morpho に差し替える）。
仮の呼び手に置く手組みの EVM の命令列は、このテストの中の小さな EVM（使っている命令だけ）で動かして、
liquidateBorrow を正しい宛先・引数・value で呼ぶこと、redeem すること、ETH の受け取り（データが空）では何もしないこと、
失敗したら理由を付けて取り消すこと、1 取引の形が「借りる → 戻す → 清算 → redeem → 包む → approve → 下限の確認」の順であることを確かめる。
"""
import importlib.util
import json
import sys
from pathlib import Path

import requests
from eth_abi import decode, encode

UNIT = "fb_liq_sumer_base"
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
E18 = 10 ** 18
MAXU = 2 ** 256 - 1
NOT_LIQ = bytes.fromhex(u.E_STRING[2:]) + encode(["string"], ["liquidateBorrow failed"])


def A(n):
    return "0x%040x" % n


def run_evm(code, calldata, on_call, eth, self_addr=u.DRY_RECV, caller=u.SIM_FROM):
    """使っている命令だけの EVM。→ ("return", bytes) か ("revert", bytes)。on_call(to, data, value) → (成否, 戻り値)。
    eth は {アドレス: ETH の残高}（value 付きの CALL で動かすのは on_call の側）。"""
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
        elif op == 0x35:
            off = stack.pop()
            stack.append(int.from_bytes(calldata[off:off + 32].ljust(32, b"\0"), "big"))
        elif op == 0x36:
            stack.append(len(calldata))
        elif op == 0x30:
            stack.append(int(self_addr, 16))
        elif op == 0x33:
            stack.append(int(caller, 16))
        elif op == 0x47:
            stack.append(eth.get(self_addr, 0))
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
            if value > eth.get(self_addr, 0):
                ok, last = False, b""
            else:
                ok, last = on_call("0x%040x" % to, bytes(mem[aoff:aoff + asz]), value)
            stack.append(1 if ok else 0)
        elif op == 0xfa:
            _gas, to, aoff, asz, roff, rsz = [stack.pop() for _ in range(6)]
            ok, last = on_call("0x%040x" % to, bytes(mem[aoff:aoff + asz]), 0)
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
    """にせのチェーン：市場 sdrETH（sdrETH 1 個 = rate ETH、清算の上乗せ bonus）、WETH、Morpho の flashLoan。"""

    def __init__(self):
        self.head = 72_000_000
        self.pos = {}                # 借り手 → [借金（wei）, 担保（sdrETH）, 清算できるか]
        self.logs = []
        self.rate = 1.396            # ETH / sdrETH（証拠：0.377532 / 0.270389）
        self.bonus = 1.0175          # 返した額に対して受け取る担保の値（証拠：0.377532 / 0.371037）
        self.redeem_cut = 0          # redeem で戻る ETH を減らす（wei）
        self.gas_price = 10 ** 7
        self.calls = []
        self.sim_calls = 0
        self.atomic_calls = 0
        self.comptroller = u.COMPTROLLER
        self.order = []

    def add(self, user, debt, coll, liq, block=None, log=True):
        self.pos[user.lower()] = [debt, coll, liq]
        if log:
            self.logs.append({"address": u.MARKET, "topics": [u.T_BORROW], "blockNumber": hex(block or self.head - 100),
                              "data": "0x" + encode(["address", "uint256", "uint256", "uint256"], [user, debt, debt, debt]).hex(),
                              "transactionHash": "0x" + "b" * 64})

    def third_party_liquidates(self, user, block, liquidator=u.EARNER_CONTRACT):
        d = self.pos[user.lower()]
        self.logs.append({"address": u.MARKET, "topics": [u.T_LIQUIDATE], "blockNumber": hex(block), "transactionHash": "0x" + "c" * 64,
                          "data": "0x" + encode(["address", "address", "uint256", "address", "uint256"],
                                                [liquidator, user, d[0] // 2, u.MARKET, 1]).hex()})
        d[0] -= d[0] // 2
        d[2] = False

    def view(self, to, data, tok=None):
        to, s, arg = to.lower(), data[:4], data[4:]
        if to == u.MARKET:
            if s == u.S_COMPTROLLER:
                return True, encode(["address"], [self.comptroller])
            if s == u.S_BORROW_BAL:
                return True, encode(["uint256"], [self.pos.get(u.word_addr(arg[:32]), [0, 0, False])[0]])
            if s == u.S_BALANCE:
                who = u.word_addr(arg[:32])
                if who == u.DRY_RECV:
                    return True, encode(["uint256"], [(tok or {}).get("sdr", 0)])
                return True, encode(["uint256"], [self.pos.get(who, [0, 0, False])[1]])
        if to == u.WETH and s == u.S_BALANCE:
            return True, encode(["uint256"], [(tok or {}).get("weth", 0)])
        return False, b""

    def market_call(self, data, value, eth, tok):
        """市場への呼び出し（仮の呼び手から）。liquidateBorrow（value 付き）と redeem。"""
        s = data[:4]
        if s == u.S_LIQUIDATE:
            user, coll = u.word_addr(data[4:36]), u.word_addr(data[36:68])
            d = self.pos.get(user, [0, 0, False])
            assert coll == u.MARKET and len(data) == 0x44
            if not d[2] or value <= 0 or value > d[0] // 2 + 1:
                return False, NOT_LIQ
            seized = min(d[1], int(value * self.bonus / self.rate))
            d[0] -= value
            d[1] -= seized
            eth[u.DRY_RECV] -= value
            tok["sdr"] = tok.get("sdr", 0) + seized
            self.order.append("liquidate")
            return True, b""
        if s == u.S_REDEEM:
            n = u.word_int(data[4:36])
            assert value == 0 and n == tok.get("sdr", 0)
            tok["sdr"] = 0
            eth[u.DRY_RECV] += max(0, int(n * self.rate) - self.redeem_cut)
            self.order.append("redeem")
            return True, encode(["uint256"], [0])
        return self.view(u.MARKET, data, tok)

    # ---- 仮の呼び手（override のコードを小さな EVM で動かす） ----
    def run_receiver(self, code, calldata, eth, tok):
        snap = (dict(eth), dict(tok), {k: list(v) for k, v in self.pos.items()})

        def on_call(to, data, value):
            if to == u.MARKET:
                return self.market_call(data, value, eth, tok)
            return self.view(to, data, tok)

        kind, ret = run_evm(code, calldata, on_call, eth)
        if kind == "revert":
            eth.clear()
            eth.update(snap[0])
            tok.clear()
            tok.update(snap[1])
            self.pos = snap[2]
            return False, ret
        return True, ret

    def run_atomic(self, code):
        """元手なしの 1 取引の形：にせの Morpho が WETH を先に渡し、呼び戻し、approve された分を引き取る。"""
        eth, tok, saved = {u.DRY_RECV: 0}, {}, {k: list(v) for k, v in self.pos.items()}
        allow = {}
        self.order = []

        def on_call(to, data, value):
            s = data[:4]
            if to == u.MORPHO and s == u.S_FLASH:
                token, amount, blob = decode(["address", "uint256", "bytes"], data[4:])
                assert token.lower() == u.WETH and blob == b"" and len(data) == 0x84 and value == 0
                tok["weth"] = tok.get("weth", 0) + amount
                self.order.append("flash")
                kind, ret = run_evm(code, bytes.fromhex("31f57072") + encode(["uint256", "bytes"], [amount, b""]), on_call, eth, caller=u.MORPHO)
                if kind == "revert":
                    return False, ret
                if allow.get("weth", 0) < amount or tok.get("weth", 0) < amount:
                    return False, b""
                tok["weth"] -= amount
                self.order.append("repaid")
                return True, b""
            if to == u.WETH and s == u.S_WITHDRAW:
                n = u.word_int(data[4:36])
                if tok.get("weth", 0) < n:
                    return False, b""
                tok["weth"] -= n
                eth[u.DRY_RECV] += n
                assert run_evm(code, b"", on_call, eth, caller=u.WETH) == ("return", b"")     # ETH の受け取り（データが空）では何もしない
                self.order.append("withdraw")
                return True, b""
            if to == u.WETH and s == u.S_DEPOSIT:
                assert len(data) == 4
                eth[u.DRY_RECV] -= value
                tok["weth"] = tok.get("weth", 0) + value
                self.order.append("deposit")
                return True, b""
            if to == u.WETH and s == u.S_APPROVE:
                assert u.word_addr(data[4:36]) == u.MORPHO
                allow["weth"] = u.word_int(data[36:68])
                self.order.append("approve")
                return True, encode(["bool"], [True])
            if to == u.MARKET:
                return self.market_call(data, value, eth, tok)
            return self.view(to, data, tok)

        kind, ret = run_evm(code, b"\x01", on_call, eth)
        self.pos = saved
        return kind, ret

    def eth_call(self, tx, override):
        to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
        ov = {k.lower(): v for k, v in (override or {}).items()}
        code = bytes.fromhex(ov.get(u.DRY_RECV, {}).get("code", "0x")[2:])
        if to == u.DRY_RECV:
            assert "gas" in tx and tx["from"] == u.SIM_FROM and list(ov) == [u.DRY_RECV] and "balance" not in ov[u.DRY_RECV]   # 残高は置かない
            self.atomic_calls += 1
            kind, ret = self.run_atomic(code)
            if kind == "revert":
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + ret.hex()})
            return ret
        if to == u.MULTICALL3.lower():
            assert data[:4] == u.S_TRY
            _req, calls = decode(["bool", "(address,bytes)[]"], data[4:])
            saved = {k: list(v) for k, v in self.pos.items()}
            eth, tok, out = {u.DRY_RECV: int(ov.get(u.DRY_RECV, {}).get("balance", "0x0"), 16)}, {}, []
            for t, d in calls:
                if t.lower() == u.DRY_RECV and code:
                    assert "gas" in tx        # 試算にはガス上限を付ける
                    self.sim_calls += 1
                    out.append(self.run_receiver(code, d, eth, tok))
                else:
                    out.append(self.view(t, d))
            self.pos = saved                  # eth_call は状態を変えない
            return encode(["(bool,bytes)[]"], [out])
        ok, ret = self.view(to, data)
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
            return hex(690_000)
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.MARKET and f["topics"] == [[u.T_BORROW, u.T_LIQUIDATE]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi]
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
        for must in (u.EARNER, u.EARNER_CONTRACT, u.EVIDENCE_TX, u.MARKET):
            assert must in text
    assert not (UNITDIR / "live").exists()          # 本番用の契約は無い（paper のみ）
    # イベントと関数の番号（LiquidateBorrow は実際の受領書のログの topic0 と同じ）
    assert u.T_LIQUIDATE == "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"
    assert u.T_BORROW.startswith("0x13ed6866") and u.S_LIQUIDATE.hex() == "aae40a2a"
    assert u.S_REDEEM.hex() == "db006a75" and u.S_BORROW_BAL.hex() == "95dd9193" and u.S_FLASH.hex() == "e0232b42"
    assert u.S_WITHDRAW.hex() == "2e1a7d4d" and u.S_DEPOSIT.hex() == "d0e30db0"
    for a in (u.MARKET, u.COMPTROLLER, u.WETH, u.MORPHO, u.DRY_RECV, u.SIM_FROM) + u.SEED_USERS:
        assert a == a.lower() and len(a) == 42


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


def test_receiver_code_liquidates_with_value_then_redeems_and_returns_two_words():
    user, seen, eth = A(0xabc), [], {u.DRY_RECV: 10 * E18}

    def on_call(to, d, value):
        seen.append((to, d[:4], value))
        if d[:4] == u.S_LIQUIDATE:
            assert to == u.MARKET and u.word_addr(d[4:36]) == user and u.word_addr(d[36:68]) == u.MARKET and len(d) == 0x44
            eth[u.DRY_RECV] -= value
            return True, b""
        if d[:4] == u.S_BALANCE:
            assert to == u.MARKET and u.word_addr(d[4:36]) == u.DRY_RECV
            return True, encode(["uint256"], [777])
        if d[:4] == u.S_REDEEM:
            assert to == u.MARKET and u.word_int(d[4:36]) == 777 and value == 0
            eth[u.DRY_RECV] += 3 * E18 + 5
            return True, encode(["uint256"], [0])
        raise AssertionError(d[:4].hex())
    kind, ret = run_evm(u.receiver_code(), encode(["address", "uint256"], [user, 3 * E18]), on_call, eth)
    assert kind == "return" and decode(["uint256", "uint256"], ret) == (777, 10 * E18 + 5)
    assert [(s, v) for _, s, v in seen] == [(u.S_LIQUIDATE, 3 * E18), (u.S_BALANCE, 0), (u.S_REDEEM, 0)]
    # ETH の受け取り（データが空）では何も呼ばない
    assert run_evm(u.receiver_code(), b"", lambda *a: (_ for _ in ()).throw(AssertionError("呼んではいけない")), eth) == ("return", b"")


def test_receiver_code_reverts_with_market_reason_when_liquidate_fails():
    kind, ret = run_evm(u.receiver_code(), encode(["address", "uint256"], [A(1), 5]), lambda to, d, v: (False, NOT_LIQ), {u.DRY_RECV: 10})
    assert kind == "revert" and ret == NOT_LIQ and u.revert_name(ret) == "req:liquidateBorrow failed"


def test_healthy_borrowers_give_no_opportunity(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(A(0x11), 2 * E18, 3 * E18, False)
    r = u.step({})
    assert r["shape_verdict"].startswith("ok") and r["errors"] == 0
    assert r["users"] == 2 and r["debtors"] == 1 and r["simulated"] == 1 and r["liquidatable"] == 0      # SEED の 1 人は借金なし
    assert r["not_liquidatable"] == {"req:liquidateBorrow failed": 1} and r["opportunities"] == 0
    assert r["fail_kind"] == {"no_opportunity": 1} and ch.atomic_calls == 0 and "intents" not in r


def test_liquidatable_and_profitable_counts_once_with_exact_amounts(monkeypatch):
    ch = setup(monkeypatch)
    user = A(0x22)
    ch.add(user, 742074 * 10 ** 12, E18, True)          # 借金 0.742074 ETH（証拠と同じ大きさ）
    st = {}
    r = u.step(st)
    repay = 742074 * 10 ** 12 // 2
    seized = int(repay * ch.bonus / ch.rate)
    back = int(seized * ch.rate)
    assert r["liquidatable"] == 1 and r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    c = r["candidates"][0]
    assert c["user"] == user and c["repay_wei"] == str(repay) and c["seized"] == str(seized)
    assert c["funded_profit_wei"] == str(back - repay) and c["profit_wei"] == str(back - repay) and c["result"] == "atomic_ok"
    cost = 690_000 * ch.gas_price + int(0.01 / 1560.0 * 1e18)
    assert c["gas"] == 690_000 and c["gas_src"] == "estimate_atomic"
    assert c["min_profit_wei"] == str(u.min_profit_for(back - repay, cost))
    assert abs(r["est_net_usd"] - (back - repay - cost) / 1e18 * 1560.0) < 1e-5 and r["est_net_usd"] > 5     # 約 +10 ドル − ガス
    assert ch.order == ["flash", "withdraw", "liquidate", "redeem", "deposit", "approve", "repaid"]
    # 2 回目：同じ機会は数え直さない
    r2 = u.step(st)
    assert r2["liquidatable"] == 1 and r2["sim_positive_step"] == 0 and r2["sim_positive_now"] == 1 and r2["est_net_usd"] == 0.0
    # 他人が清算した → 先に見つけていたので won_race
    ch.head += 400
    ch.third_party_liquidates(user, ch.head - 100)
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["liquidatable"] == 0


def test_atomic_shape_reverts_when_redeem_returns_less_than_floor(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(A(0x33), 2 * E18, 3 * E18, True)
    real = ch.run_atomic

    def cut(code):
        ch.redeem_cut = 10 ** 16          # 1 取引の形のときだけ、戻る ETH が 0.01 少ない（値段が動いた）
        try:
            return real(code)
        finally:
            ch.redeem_cut = 0
    ch.run_atomic = cut
    r = u.step({})
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0
    assert r["candidates"][0]["result"] == "atomic_revert:revert_no_data" and r["fail_kind"] == {"sim_revert_protocol": 1}


def test_atomic_code_reverts_when_flash_cannot_be_repaid():
    ch = Chain()
    ch.add(A(0x44), 2 * E18, 3 * E18, True, log=False)
    ch.bonus = 0.99                        # 戻る ETH が返す額より少ない → Morpho が引き取れない → 全部取り消し
    kind, _ret = ch.run_atomic(u.atomic_code(A(0x44), E18, 1))
    assert kind == "revert" and "repaid" not in ch.order
    ch.bonus = 1.0175
    kind, ret = ch.run_atomic(u.atomic_code(A(0x44), E18, 1))
    assert kind == "return" and u.word_int(ret) == int(int(E18 * ch.bonus / ch.rate) * ch.rate) - E18
    kind, ret = ch.run_atomic(u.atomic_code(A(0x44), E18, u.word_int(ret) + 1))     # 下限に 1 wei 足りない
    assert kind == "revert" and ret == b""


def test_liquidatable_but_no_bonus_is_negative_and_not_counted(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(A(0x55), 2 * E18, 3 * E18, True)
    ch.bonus = 0.999
    r = u.step({})
    assert r["liquidatable"] == 1 and r["opportunities"] == 1 and r["sim_positive_step"] == 0
    assert r["candidates"][0]["result"] == "sim_negative" and r["fail_kind"] == {"sim_negative": 1} and ch.atomic_calls == 0


def test_small_profit_below_gas_is_not_counted(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(A(0x66), 10 ** 15, E18, True)       # 借金 0.001 ETH → 利益 約 0.00000875 ETH ＜ ガス代
    ch.gas_price = 10 ** 9
    r = u.step({})
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["candidates"][0]["result"] == "sim_negative"
    assert r["candidates"][0]["net_usd"] < 0 and ch.atomic_calls == 0


def test_two_borrowers_in_one_batch_use_balance_differences(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(A(0x71), 2 * E18, 3 * E18, True)
    ch.add(A(0x72), 4 * E18, 5 * E18, True)
    r = u.step({})
    assert r["liquidatable"] == 2 and ch.sim_calls == 2 and r["sim_positive_step"] == 2      # SEED の借り手は借金が無いので試さない
    got = {c["user"]: int(c["funded_profit_wei"]) for c in r["candidates"]}
    for user, repay in ((A(0x71), E18), (A(0x72), 2 * E18)):
        assert got[user] == int(int(repay * ch.bonus / ch.rate) * ch.rate) - repay


def test_dust_debt_and_lost_race(monkeypatch):
    ch = setup(monkeypatch)
    ch.add(A(0x81), u.MIN_DEBT_WEI - 1, E18, True)       # 塵：見ない
    ch.add(A(0x82), 2 * E18, 3 * E18, False)
    st = {}
    r = u.step(st)
    assert r["debtors"] == 1 and r["liquidatable"] == 0
    ch.head += 400
    ch.third_party_liquidates(A(0x82), ch.head - 100, liquidator=A(0x999))
    ch.add(A(0x83), E18, E18, False, block=ch.head - 90)
    ch.third_party_liquidates(A(0x83), ch.head - 80)
    r2 = u.step(st)
    assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r2["fail_kind"].get("race_lost") == 1
    assert dict(r2["top_liquidators"]) == {A(0x999): 1, u.EARNER_CONTRACT: 1} and r2["third_party_liqs"] == 2


def test_wrong_comptroller_stops_with_config_error(monkeypatch):
    ch = setup(monkeypatch)
    ch.comptroller = A(0xdead)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"market_config_bad": 1} and "comptroller" in r["shape_verdict"]
    assert "eth_getLogs" not in ch.calls


def test_min_profit_floor_and_repay():
    assert u.min_profit_for(1000, 100) == 980            # 利益の 98%
    assert u.min_profit_for(1000, 800) == 1000           # ガス代の 1.5 倍（1200）は試算の利益を超えない
    assert u.min_profit_for(1000, 660) == 990            # ガス代の 1.5 倍
    assert u.min_profit_for(0, 0) == 1
    assert u.repay_for(742074 * 10 ** 12) == 371037 * 10 ** 12      # 借金の半分（証拠：返した額 0.371037・残った借金 0.371037）
    assert u.gas_cost_wei(690_000, 10 ** 7, 1560.0) == 690_000 * 10 ** 7 + int(0.01 / 1560.0 * 1e18)
