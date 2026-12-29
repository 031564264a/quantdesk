"""fb_liq_amply_zkcro のオフラインのテスト（通信なし）。数字は 12-23 に公開ノードで読んだ過去のブロックの値。"""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "bots" / "fb_liq_amply_zkcro" / "unit.py"
E18 = 10 ** 18


@pytest.fixture()
def u():
    s = importlib.util.spec_from_file_location("amply_unit", SRC)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


class Chain:
    """本体・オラクル・プールを番地と関数で答える偽のノード。"""

    def __init__(self, u, users, head=None, liq_ok=True):
        self.u, self.users, self.head, self.liq_ok = u, users, head or u.SEED_TO + 10, liq_ok
        self.logs, self.calls, self.dead_past, self.dead = [], [], False, False
        self.px = {u.WZKCRO: 4123900, u.VUSD: 10 ** 8, u.VETH: 1552 * 10 ** 8, u.CRO: 3351556, u.ETH: 1553 * 10 ** 8, u.USDC: 10 ** 8}
        self.res = {p: [10 ** 6 * 10 ** u.TOKENS[a][1] * 10 ** 8 // self.px[a], 10 ** 6 * 10 ** u.TOKENS[b][1] * 10 ** 8 // self.px[b]]
                    for p, (a, b) in u.PAIRS.items()}
        self.at = {t: "0x" + "%040x" % (0xa000 + i) for i, t in enumerate(u.TOKENS)}
        self.vt = {t: "0x" + "%040x" % (0xb000 + i) for i, t in enumerate(u.TOKENS)}

    def rpc(self, method, params, timeout=0):
        u = self.u
        self.calls.append((method, params))
        if self.dead:
            raise u.RpcError("rate limit")
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(1250 * 10 ** 9)
        if method == "eth_getLogs":
            f, t = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [x for x in self.logs if f <= int(x["blockNumber"], 16) <= t]
        assert method == "eth_call"
        if self.dead_past and params[1] != "latest":
            raise u.RpcError("missing trie node")
        to, s, arg = params[0]["to"], params[0]["data"][2:10], params[0]["data"][10:]
        a = "0x" + arg[24:64]
        enc = lambda *w: "0x" + "".join(u.u256(x) for x in w)  # noqa: E731
        if s == u.S_LIQ:
            if not self.liq_ok:
                raise u.RpcError("execution reverted: 45")
            assert params[2]            # 残高と許可の上書きが付いている
            return "0x"
        if s == u.S_ACCOUNT:
            x = self.users.get(a)
            return enc(int(x["c"] * 1e8), int(x["d"] * 1e8), 0, 0, 0, int(x["hf"] * 1e18)) if x else enc(0, 0, 0, 0, 0, 2 ** 256 - 1)
        if s == u.S_RDATA:
            return enc(11000 << 32, 0, 0, 0, 0, 0, 0, int(self.at[a], 16), int(self.vt[a], 16), 0, 0, 0, 0)
        if s == u.S_PRICES:
            return enc(32, 6, *[self.px[t] for t in u.TOKENS])
        if s == u.S_RESERVES:
            return enc(*self.res[to], 0)
        if s == u.S_BAL:
            for kind, m in (("coll", self.at), ("debt", self.vt)):
                for t, z in m.items():
                    if z == to:
                        return enc(self.users.get(a, {}).get(kind, {}).get(t, 0))
            return enc(10 ** 30)        # 本体の現物
        raise AssertionError(s)


def start(u, users, **k):
    c = Chain(u, users, **k)
    u.rpc = c.rpc
    st = {"acct": {x: None for x in users}, "replay": {"status": "ok", "tries": 1, "t": 0}}
    return c, st


BAD = "0x" + "11" * 20


def bad_user(u):
    return {BAD: {"c": 82.478, "d": 70.0, "hf": 0.94, "coll": {u.WZKCRO: 2000 * E18}, "debt": {u.USDC: 70 * 10 ** 6}}}


def test_seed_and_routes(u):
    s = u.seed_users()
    assert len(s) == len(set(s)) == 626 and all(re.fullmatch(r"0x[0-9a-f]{40}", x) for x in s)
    assert u.REPLAY["user"] in s and u.EARNER not in s
    assert u.routes(u.VUSD, u.VUSD) == [[]]
    assert [p[:8] for p, _ in u.routes(u.USDC, u.WZKCRO)[0]] == ["0x006022", "0xa61947"]
    assert all(len(r) <= 3 for r in u.routes(u.ETH, u.USDC)) and u.routes(u.ETH, u.USDC)


def test_topics(u):
    assert u.T_LIQ == "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
    assert (u.S_LIQ, u.S_ACCOUNT, u.S_RDATA, u.S_PRICES) == ("00a718a9", "bf92857c", "35ea6a75", "9d23d9f2")


def test_v2_formula_matches_receipt(u):
    """12-20 の 0xd15ebe82（ブロック 2709263）の売買 1 段目。売買の前の残高と受け取りは受領書の Sync・Swap から。"""
    got = u.out_v2(261864562284912025024, 401519865781421097613478, 16710429161850599512439)
    assert got == pytest.approx(10858508018893908628, rel=1e-6)
    assert u.out_v2(0, 1, 1) == u.out_v2(1, 0, 1) == 0


def test_seize_matches_event(u):
    """12-05 の 0x0fa2… と同じ形：受け取りは借金の額の 1.09 倍（上乗せ 10% のうち 1 割は本体の取り分）。"""
    px = {u.WZKCRO: 5779000, u.CRO: 5837000}
    repay, got = u.seize(4127058476768, u.WZKCRO, u.CRO, px, 10 ** 30, 11000)
    assert repay == 4127058476768
    assert got / E18 * px[u.WZKCRO] / (repay / 1e8 * px[u.CRO]) == pytest.approx(1.09, rel=1e-9)
    r2, g2 = u.seize(4127058476768, u.WZKCRO, u.CRO, px, 1000 * E18, 11000)      # 担保が足りない
    assert r2 < repay and g2 < 1000 * E18


def test_best_plan_limits(u):
    c = Chain(u, {})
    cash = {t: 10 ** 30 for t in u.TOKENS}
    args = ({u.WZKCRO: 2000 * E18}, {u.USDC: 70 * 10 ** 6}, c.px, c.res, {})
    full, half = u.best_plan(0.94, *args, cash), u.best_plan(0.97, *args, cash)
    assert full["repay"] == 70 * 10 ** 6 and half["repay"] == 35 * 10 ** 6
    assert full["usd"] == pytest.approx(70 * (1.09 * 0.997 ** 2 - 1.0005), rel=0.01)
    assert u.best_plan(0.94, *args, {**cash, u.WZKCRO: 0}) is None          # 本体に現物が無い → 取れない
    assert u.best_plan(0.94, *args, {**cash, u.USDC: 0}) is None            # 借りる現物が無い
    shallow = {p: [x // 20000 for x in r] for p, r in c.res.items()}        # 浅いと小さく返す
    small = u.best_plan(0.94, args[0], args[1], c.px, shallow, {}, cash)
    assert small is None or small["repay"] < full["repay"]


def test_positive_counted_once(u):
    c, st = start(u, bad_user(u))
    r = u.step(st)
    assert r["errors"] == 0, r
    assert (r["opportunities"], r["positive"], r["sim_positive_step"]) == (1, 1, 0)      # 12-27：売る所は計算だけなので sim_positive_step には数えない
    assert r["est_net_usd"] == pytest.approx(70 * (1.09 * 0.997 ** 2 - 1.0005) - 0.0515, rel=0.02)
    assert r["candidates"][0]["liquidation_call"] is True and r["view"] == "ok" and "intents" not in r
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["est_net_usd"] == 0


def test_revert_is_not_positive(u):
    _, st = start(u, bad_user(u), liq_ok=False)
    r = u.step(st)
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and r["fail_kind"] == {"sim_revert_protocol": 1} and not st["episodes"]


def test_bad_debt_is_not_opportunity(u):
    _, st = start(u, {BAD: {"c": 0.2, "d": 50, "hf": 0.1}})
    r = u.step(st)
    assert r["underwater"] == 1 and r["underwater_with_coll"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1}


def test_race(u):
    c, st = start(u, bad_user(u))
    u.step(st)
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731

    def liq(user, b):
        d = "0x" + u.u256(1) + u.u256(1) + pad(u.EARNER)[2:] + u.u256(0)
        return {"topics": [u.T_LIQ, pad(u.WZKCRO), pad(u.USDC), pad(user)], "data": d, "blockNumber": hex(b), "transactionHash": "0xaa"}
    seen, other = c.head, "0x" + "22" * 20
    c.logs = [liq(BAD, seen + 3), liq(other, seen + 3)]
    c.head = seen + 10
    c.users = {}
    r = u.step(st)
    assert r["race"] == {"won_race": 1, "lost_race": 1, "unknown": 0} and r["last_liqs"][0]["liquidator"] == u.EARNER
    assert u.step(st)["third_party_liqs"] == 0


def test_view_tells_blind_from_empty(u):
    c, st = start(u, {BAD: {"c": 100, "d": 50, "hf": 1.5}})
    st["acct"].update({"0x" + "%040x" % i: None for i in range(1, 60)})
    assert u.step(st)["view"] == "incomplete"             # まだ読み終えていない
    r = u.step(st)
    assert r["view"] == "ok" and r["unread"] == 0 and r["with_debt"] == 1
    c.dead = True
    r = u.step(st)
    assert r["errors"] >= 1 and r.get("view") != "ok" and r["last_error"]


def test_log_failure_does_not_skip_blocks(u):
    c, st = start(u, {})
    good = c.rpc

    def broken(m, p, timeout=0):
        if m == "eth_getLogs":
            raise u.RpcError("block range too large")
        return good(m, p)
    u.rpc = broken
    r = u.step(st)
    assert st["fwd"] == u.SEED_TO + 1 and r["fail_kind"]["rpc_range"] == 1


def test_replay_states(u):
    c, st = start(u, {})
    st["replay"] = {"status": "pending", "tries": 0, "t": 0}
    c.dead_past = True
    r = u.step(st)
    assert r["replay"]["status"] == "unavailable" and r["view"] == "incomplete" and r["errors"] == 0
    # 人・担保・健全度は 12-05 の実例と同じ、借金の量とプールは偽の値（本物のブロックでの再現は notes/fb に書いた）
    c, st = start(u, {u.REPLAY["user"]: {"c": 1104.2466, "d": 983.6536, "hf": 0.9541, "coll": {u.USDC: 1000 * 10 ** 6},
                                         "debt": {u.WZKCRO: 11000 * E18}}})
    st["replay"] = {"status": "pending", "tries": 0, "t": 0}
    r = u.step(st)["replay"]
    assert r["liquidation_call"] is True and (r["coll"], r["debt"]) == ("USDC", "wzkCRO") and r["status"] == "ok"
    st["replay"] = {"status": "pending", "tries": 0, "t": 0}
    c.users[u.REPLAY["user"]]["hf"] = 1.2
    st["acct"] = {}
    assert u.step(st)["replay"]["status"] == "mismatch"


def test_rules():
    s = SRC.read_text(encoding="utf-8")
    assert "/live/" not in s.split('"""', 2)[2] and "sendRawTransaction" not in s and not (SRC.parent / "live").exists()
    assert not re.search(r"private_?key|mnemonic|secret", s, re.I)
    assert not re.search(r"^(from|import) (bots|quantdesk)", s, re.M)
