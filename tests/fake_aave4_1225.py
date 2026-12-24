"""fb_liq_aave4_* の 8 本に共通の、手元だけの偽チェーン（ネットワークなし・時計も偽物）。
test_fb_liq_aave4_common_1225.py と、前の版との比べ（notes/fb/2026-12-25-aave4-feedback-b.md の数字）で使う。"""
import importlib.util
from pathlib import Path

from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18
UNITS = ["fb_liq_aave4_" + x for x in ("savax_avax", "avax", "eth", "op", "arc", "ethena_eth", "weeth_eth", "xaut_eth")]
BLOCK_SEC = 1.0


def A(n):
    return "0x%040x" % n


def load(name, path=None):
    sp = importlib.util.spec_from_file_location("common_" + name, path or ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


class Clock:
    """time モジュールの代わり。読むたびに少し、RPC 1 本ごとに rpc_sec 進む。"""
    strftime = staticmethod(lambda *a: "-")
    gmtime = staticmethod(lambda *a: None)

    def __init__(self, t=1_800_000_000.0):
        self.now = t

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


class Chain:
    """番号 0 = 担保、1 = 借入（どちらも 1 個 1 ドル。WETH なら 2,000 ドル）。users：{addr: {"debt": ドル, "hf": 健全度（または時刻 → 健全度の関数）, …}}
    使える印：sim（"ok"・"swap"・"reject"＝実行できるか確かめられない）、gain（利益の割合）、fail_reads（この関数が真を返した eth_call は断る）。"""

    def __init__(self, unit, users, rpc_sec=0.05):
        self.u, self.users, self.clock, self.rpc_sec = unit, users, Clock(), rpc_sec
        unit.time = self.clock
        self.t0, self.n, self.tags, self.fail_reads = self.clock.now, {}, {}, lambda what: False
        self.gas_ok, self.gas_price, self.price, self.logs, self.log_asked = True, 10 ** 7, 10 ** 8, [], []
        self.base = 200_000_000
        for a, b in (("rpc", self.rpc), ("MULTICALL3", unit.MULTICALL3.lower())):
            setattr(unit, a, b)
        self.fam_a = hasattr(unit, "probe")
        if self.fam_a:
            self.coll, self.debt = A(0xC011), unit.WNATIVE.lower()
        else:
            self.debt = unit.DEBTS[0].lower()
            self.coll = next(t for t in unit.SELLABLE if t.lower() != self.debt and unit.routes_for(t, self.debt)).lower()
        if hasattr(unit, "eth_usd"):
            unit.eth_usd = lambda *a, **k: 2000.0
        self.dec = 18
        self.weth = getattr(unit, "WETH", A(0xE7E7)).lower()
        self.tokens = (self.coll, self.debt, self.weth if self.weth not in (self.coll, self.debt) else A(0xE7E7))      # 3 つ目は誰も使わない

    def state(self):
        st = {"borrowers": {a: 0 for a in self.users}, "scan_t": 0}
        if self.fam_a:
            st["routes"] = {self.coll + "|" + self.debt: {"t": self.clock.now + 10 ** 9, "r": [[[A(0xF001), 0, self.debt]]]}}
            self.u.SEED_HEX = ""
        self.u.SEED_USERS = ()
        return st

    def head(self):
        return self.base + int((self.clock.now - self.t0) / BLOCK_SEC)

    def hf(self, who, block):
        h = self.users[who]["hf"]
        return h((block - self.base) * BLOCK_SEC) if callable(h) else h

    def price_of(self, i):
        return 2000 * 10 ** 8 if self.tokens[i] == self.weth else self.price if i == 0 else 10 ** 8

    def owed(self, who):
        x = self.users[who]["debt"]
        return int(x * 10 ** self.dec / (self.price_of(1) / 1e8))

    def one(self, to, data, block):
        u, s, arg = self.u, data[:4], data[4:]
        n = lambda *v: encode(["uint256"] * len(v), [int(x) for x in v])  # noqa: E731
        if s == u.S_COUNT:
            return n(3)
        if s == u.S_ORACLE:
            return encode(["address"], [A(0x0AC1E)])
        if s == u.S_RESERVE:
            i = decode(["uint256"], arg)[0]
            return encode(["address", "address"] + ["uint256"] * 5, [self.tokens[i], A(7), i, self.dec, 0, 12, 0])
        if s == u.S_PRICE:
            return n(self.price_of(decode(["uint256"], arg)[0]))
        if s == u.S_ACCOUNT:
            who = decode(["address"], arg)[0]
            d = self.users.get(who, {}).get("debt", 0)
            return n(0, 8 * E18 // 10, self.hf(who, block) * E18 if d else 2 ** 256 - 1, 0, int(d * 10 ** 6) * 10 ** 47, 1, 1)
        if s == u.S_BALANCE:             # 貸し手の残高（足りる）
            return n(10 ** 30)
        if s in (u.S_STATUS, getattr(u, "S_SUPPLIED", b""), getattr(u, "S_SUPPLY", b""), u.S_DEBT):
            i, who = decode(["uint256", "address"], arg)
            x = self.users.get(who)
            if s == u.S_STATUS:
                return n(int(i == 0), int(i == 1))
            if s == u.S_DEBT:
                return n(self.owed(who) if x and i == 1 else 0)
            return n(int(x["debt"] * 1.2 * 1e8 / self.price_of(0) * 10 ** self.dec) if x and i == 0 else 0)
        if s == getattr(u, "S_LIQ_CONFIG", b""):
            return n(int(getattr(u, "TARGET_HF", 1.24) * 10 ** 4) * 10 ** 14, 9 * E18 // 10, 9000)
        if s == getattr(u, "S_BONUS", b""):
            return n(10100)
        if s == getattr(u, "S_ALL_DEBT", b""):
            return n(sum(self.owed(w) for w in self.users) * getattr(self, "hidden", 1) if decode(["uint256"], arg)[0] == 1 else 0)
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def sim(self, data, block):
        """→ 利益（借入の通貨の量）か、取り消しの RpcError。"""
        u = self.u
        if self.fam_a:
            _c, _d, _ids, user, amount, _hops, need = decode(["address", "address", "uint256", "address", "uint256", u.HOP, "uint256"], data[4:])
        else:
            _s, _c, _d, user, amount, _hops, need = decode(["uint8", "uint256", "uint256", "address", "uint256", u.HOP, "uint256"], data[4:])
        x = self.users[user]
        x["tried"] = x.get("tried", 0) + 1
        x.setdefault("first_try", self.clock.now - self.t0)
        sig = "HealthFactorNotBelowThreshold()" if self.hf(user, block) >= 1 else "SwapShort(uint256,uint256)" if x.get("sim") == "swap" else ""
        if sig:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(sig) + (bytes(64) if "(u" in sig else b"")).hex()})
        profit = int(min(amount, self.owed(user)) * x.get("gain", 0.01))
        if profit < need:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel("NotEnoughProfit(uint256,uint256)") + encode(["uint256"] * 2, [profit, need])).hex()})
        return profit

    def rpc(self, method, params, timeout=20):
        u = self.u
        self.clock.now += self.rpc_sec
        self.n[method] = self.n.get(method, 0) + 1
        if method == "eth_blockNumber":
            return hex(self.head())
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            self.log_asked.append((lo, hi))
            return [x for x in self.logs if lo <= int(x["blockNumber"], 16) <= hi]
        tag = params[1]
        block = self.head() if tag == "latest" else int(tag, 16)
        data = bytes.fromhex(params[0]["data"][2:])
        if method == "eth_estimateGas":
            self.tags.setdefault("gas", set()).add(tag)
            if not self.gas_ok:
                raise u.RpcError({"code": -32000, "message": "no capacity for lane paper"})
            self.sim(data, block)
            return hex(1_000_000)
        assert method == "eth_call", method
        if params[0]["to"].lower() == u.DRY_ADDR:
            self.tags.setdefault("sim", set()).add(tag)
            if not self.gas_ok and int(params[0].get("gas", "0x0"), 16) in (u.GAS_FALLBACK, 2 * u.GAS_FALLBACK):
                raise u.RpcError({"code": -32000, "message": "no capacity for lane paper"})
            if self.fail_reads("sim"):
                raise u.RpcError({"code": -32005, "message": "no capacity for lane paper"})
            return "0x" + encode(["uint256"], [self.sim(data, block)]).hex()
        if params[0]["to"].lower() != u.MULTICALL3:
            return "0x" + self.one(params[0]["to"], data, block).hex()
        calls = decode(["bool", "(address,bytes)[]"], data[4:])[1]
        what = "accounts" if any(d[:4] == u.S_ACCOUNT for _, d in calls) else "sim" if calls and calls[0][0] == u.DRY_ADDR else "other"
        self.tags.setdefault(what, set()).add(tag)
        if self.fail_reads(what):
            raise u.RpcError({"code": -32005, "message": "no capacity for lane paper"})
        out = []
        for t, d in calls:
            try:
                out.append((True, encode(["uint256"], [self.sim(d, block)]) if t == u.DRY_ADDR else self.one(t, d, block)))
            except u.RpcError as e:
                out.append((False, bytes.fromhex(e.data[2:]) if e.data else b""))
        return "0x" + encode(["(bool,bytes)[]"], [out]).hex()

    def liq_log(self, block, user, who):
        d = encode(["address", "bool"] + ["uint256"] * 8, [who, False, 5, 5, 0, 0, 0, 0, 0, 0])
        pad = lambda x: "0x" + x[2:].rjust(64, "0")  # noqa: E731
        return {"topics": [self.u.T_LIQ, "0x" + "0" * 64, "0x%064x" % 1, pad(user)], "data": "0x" + d.hex(), "blockNumber": hex(block), "transactionHash": "0x77"}

    def run(self, st, seconds, every=30):
        """every 秒ごとに step を呼ぶ（runner の paper の動かし方）。→ 結果の一覧"""
        out, end = [], self.clock.now + seconds
        while self.clock.now < end:
            t = self.clock.now
            r = self.u.step(st)
            r["at"] = t - self.t0
            out.append(r)
            self.clock.now = max(self.clock.now, t + every)
        return out
