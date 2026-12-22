"""bots/fb_peg_frxusd_eth のテスト（ネットワークなし）。小さなにせものの Ethereum（v2・Curve・v3・発行の窓口）で、
見積もりと実際に動かした結果が合うこと、差があるときだけプラスになること、同じ差を 1 回だけ数えること、再現・競争の数え方を確かめる。"""
import copy
import importlib.util
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_peg_frxusd_eth"


def load():
    spec = importlib.util.spec_from_file_location("fb_peg_frxusd_eth_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Rev(Exception):
    pass


E18 = 10 ** 18


class Chain:
    """1 ETH = 2000 ドル。FXS・WFRAX = 0.3 ドル。kind は unit が答えから当てるもの。"""

    def __init__(self, u):
        self.u, self.head, self.block_gas = u, 1000, 10 ** 8
        self.logs, self.receipts, self.calls, self.deny_mint, self.archive = {}, {}, [], False, True
        self.kind = {p: "v2" for p in u.POOLS}
        self.kind.update({u.CUSTODIAN: "cu", u.P_LF_U: "curvei", u.P_FE_W: "curveu", u.P_U_W: "v3", u.P_FR_WF: "v2out"})
        price = {u.USDC: 1, u.FRXUSD: 1, u.WFRAX: .3, u.FXS: .3, u.FRAX: 1, u.FRXETH: 2000, u.WETH: 2000, u.SUSDAT: 1}
        self.res = {}
        for p, (a, b) in u.POOLS.items():
            usd = {u.P_LF_U: 10 ** 7, u.P_U_W: 10 ** 7}.get(p, 60000)
            self.res[p] = {t: int(usd / price[t] * 10 ** u.DEC.get(t, 18)) for t in (a, b)}

    def out(self, p, tin, amt):
        k = self.kind[p]
        rin, rout = self.res[p][tin], self.res[p][self.u.other(p, tin)]
        fee = {"curvei": 9999, "curveu": 9999, "v3": 9999}.get(k, 9970)
        x = amt * fee
        return x * rout // (rin * 10000 + x)

    def swap(self, p, tin, amt, who, bal):
        o = self.out(p, tin, amt)
        self.move(bal, tin, who, p, amt)
        self.res[p][tin] += amt
        self.res[p][self.u.other(p, tin)] -= o
        bal[(self.u.other(p, tin), who)] = bal.get((self.u.other(p, tin), who), 0) + o
        return o

    def move(self, bal, t, a, b, amt):
        if bal.get((t, a), 0) < amt:
            raise Rev("balance")
        bal[(t, a)] -= amt
        bal[(t, b)] = bal.get((t, b), 0) + amt

    def one(self, to, data, bal):
        u, s, a, me = self.u, data[:4], data[4:], self.u.MULTICALL3
        self.calls.append((to, s))
        k = self.kind.get(to)
        w = lambda i: int.from_bytes(a[32 * i:32 * i + 32], "big")  # noqa: E731
        ad = lambda i: "0x" + a[32 * i + 12:32 * i + 32].hex()  # noqa: E731
        i256 = lambda *x: encode(["uint256"] * len(x), list(x))  # noqa: E731
        if s == u.S_BAL:
            return i256(bal.get((to, ad(0)), 0))
        if s == u.S_APPROVE:
            return i256(1)
        if s == u.S_TRANSFER:
            self.move(bal, to, me, ad(0), w(1))
            self.res[ad(0)].setdefault("in", [to, 0])
            self.res[ad(0)]["in"] = [to, w(1)]
            return i256(1)
        if to == u.QUOTER and s == u.S_QUOTE:
            return i256(self.out(u.P_U_W, ad(0), w(2)), 0, 0, 0)
        if to == u.ROUTER and s == u.S_EXACT:
            return i256(self.swap(u.P_U_W, ad(0), w(4), me, bal))
        if k == "cu":
            if s == u.S_PDEP:
                return i256(w(0) * 10 ** 12)
            if s == u.S_PRED:
                return i256(w(0) // 10 ** 12)
            if s == u.S_MAXDEP:
                return i256(10 ** 13)
            if s == u.S_DEPOSIT and not self.deny_mint:
                self.move(bal, u.USDC, me, to, w(0))
                bal[(u.FRXUSD, me)] = bal.get((u.FRXUSD, me), 0) + w(0) * 10 ** 12
                return i256(w(0) * 10 ** 12)
            if s == u.S_REDEEM:
                self.move(bal, u.FRXUSD, me, to, w(0))
                bal[(u.USDC, me)] = bal.get((u.USDC, me), 0) + w(0) // 10 ** 12
                return i256(w(0) // 10 ** 12)
        if k in ("v2", "v2out"):
            t0, t1 = sorted(u.POOLS[to])
            if s == u.S_RES:
                return i256(self.res[to][t0], self.res[to][t1], 0)
            if s == u.S_OUT and k == "v2out":
                return i256(self.out(to, ad(1), w(0)))
            if s == u.S_V2SWAP:
                tin, amt = self.res[to].pop("in")
                tout, o = u.other(to, tin), w(0) or w(1)
                if o > self.out(to, tin, amt) or (w(0) > 0) != (tout == t0):
                    raise Rev("K")
                self.res[to][tin] += amt
                self.res[to][tout] -= o
                bal[(tout, me)] = bal.get((tout, me), 0) + o
                return b""
        if k == "v3":
            if s == u.S_SLOT0:
                return i256(int((10 ** 12 / 2000) ** .5 * 2 ** 96), *[0] * 6)
            if s == u.S_FEE:
                return i256(100)
            if s == u.S_FACTORY:
                return encode(["address"], [u.V3_FACTORY])
        if k in ("curvei", "curveu"):
            c = u.POOLS[to]
            if s == u.S_COINS:
                return encode(["address"], [c[w(0)]])
            if s == u.S_CBAL:
                return i256(self.res[to][c[w(0)]])
            if s == (u.S_DYI if k == "curvei" else u.S_DYU):
                return i256(self.out(to, c[w(0)], w(2)))
            if s == (u.S_EXI if k == "curvei" else u.S_EXU):
                return i256(self.swap(to, c[w(0)], w(2), me, bal))
        raise Rev("no function")

    def rpc(self, method, params, timeout=20):
        u = self.u
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.block_gas)
        if method == "eth_getBlockByNumber":
            return {"baseFeePerGas": hex(self.block_gas)}
        if method == "eth_getLogs":
            f = params[0]
            assert isinstance(f["address"], str) and "topics" not in f      # paper レーンの癖（番地 1 つずつ）
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi - lo < 100
            return [x for x in self.logs.get(f["address"], []) if lo <= int(x["blockNumber"], 16) <= hi]
        if method == "eth_getTransactionReceipt":
            return self.receipts[params[0]]
        if method == "eth_estimateGas":
            assert params[2]
            return hex(1_000_000)
        assert method == "eth_call" and params[0]["to"] == u.MULTICALL3 and int(params[0]["gas"], 16) > 0
        if params[1] != "latest" and not self.archive:
            raise u.RpcError({"message": "missing trie node"})
        bal, saved = {}, copy.deepcopy(self.res)
        if len(params) > 2:
            ((slot, v),) = params[2][u.USDC]["stateDiff"].items()
            assert len(slot) == 66 and len(v) == 66
            bal[(u.USDC, u.MULTICALL3)] = int(v, 16)
        out = []
        try:
            for to, allow, d in decode(["(address,bool,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[0]:
                try:
                    out.append((True, self.one(to, d, bal)))
                except Rev as e:
                    if not allow:
                        raise u.RpcError({"code": 3, "message": "execution reverted: %s" % e, "data": "0x"})
                    out.append((False, b""))
        finally:
            self.res = saved
        return "0x" + encode(["(bool,bytes)[]"], [out]).hex()


@pytest.fixture
def env(monkeypatch):
    u = load()
    c = Chain(u)
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u, "contract", lambda: None)
    return u, c


def tilt(c, pool, token, x):
    """pool の token を x 倍にする（安くなる）。"""
    c.res[pool][token] = int(c.res[pool][token] * x)


def test_selectors(env):
    u, _ = env
    assert (u.S_TRANSFER.hex(), u.S_DEPOSIT.hex(), u.S_REDEEM.hex()) == ("a9059cbb", "6e553f65", "ba087652")
    assert (u.S_AGG.hex(), u.S_V2SWAP.hex(), u.S_EXACT.hex(), u.S_QUOTE.hex()) == ("82ad56cb", "022c0d9f", "04e45aaf", "c6a5026a")
    assert (u.S_EXI.hex(), u.S_DYI.hex()) == ("3df02124", "5e0d443f")


def test_addresses_and_loops_close():
    u = load()
    for a in list(u.POOLS) + [u.FRXUSD, u.WFRAX, u.FXS, u.FRAX, u.FRXETH, u.SUSDAT, u.USDC, u.WETH, u.EARNER, u.QUOTER, u.ROUTER, u.MULTICALL3]:
        assert len(a) == 42 and a == a.lower()
    for stages in u.LOOPS.values():
        t = u.USDC
        for paths in stages:
            ends = set()
            for path in paths:
                x = t
                for p in path:
                    assert x in u.POOLS[p]
                    x = u.other(p, x)
                ends.add(x)
            (t,) = ends
        assert t == u.USDC


def test_detect(env):
    u, c = env
    k = {p: m["k"] for p, m in u.detect(list(u.POOLS)).items()}
    assert k[u.P_FR_WF] == "v2out" and k[u.P_WF_FX] == "v2" and k[u.P_LF_U] == "curvei"
    assert k[u.P_FE_W] == "curveu" and k[u.P_U_W] == "v3" and k[u.CUSTODIAN] == "custodian"
    c.kind[u.P_FR_WF] = "unknown"
    kinds = u.detect(list(u.POOLS))
    assert kinds[u.P_FR_WF]["k"] == "unsupported"
    assert u.usable_loops(kinds) == ["redeem_susdat", "mint_susdat"]


def test_no_gap(env):
    u, c = env
    r = u.step({})
    assert (r["errors"], r["positive"], r["opportunities"]) == (0, 0, 0), r
    assert r["fail_kind"] == {"no_opportunity": 1}
    assert r["loops"] == list(u.LOOPS) and r["eth_usd"] == pytest.approx(2000, rel=1e-3)
    assert "intents" not in r


@pytest.mark.parametrize("pool,token,x,loop", [
    ("P_FR_WF", "FRXUSD", 0.95, "mint_frax"), ("P_FR_WF", "FRXUSD", 1.06, "redeem_frax"),
    ("P_MS_FR", "SUSDAT", 0.96, "redeem_susdat"), ("P_MS_FR", "SUSDAT", 1.05, "mint_susdat")])
def test_gap_is_executed(env, pool, token, x, loop):
    u, c = env
    tilt(c, getattr(u, pool), getattr(u, token), x)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["positive"] == 1, r
    b = r["best"]
    assert b["loop"] == loop and b["profit_usd"] > 0
    assert b["gas_usd"] == pytest.approx(1_080_000 * 1e8 / 1e18 * 2000, rel=1e-2)
    assert r["est_net_usd"] == b["net_usd"] == pytest.approx(b["profit_usd"] - b["gas_usd"], abs=1e-5)
    # 実際に動かした結果と見積もりが合う。上位の大きさがリバートで落ちていない
    assert b["profit_usd"] == pytest.approx(b["est_usd"], abs=0.001) and "sim_revert" not in r["fail_kind"]
    # 同じ差が続く間は数え直さない
    c.head += 5
    st["eval_t"] = 0
    r2 = u.step(st)
    assert r2["positive"] == 0 and r2["sim_positive_now"] == 1 and r2["open_blocks"] == {loop: 5}


def test_mint_splits_exit(env):
    u, c = env
    tilt(c, u.P_FR_WF, u.FRXUSD, 0.9)
    kinds = u.detect(list(u.POOLS))
    _, reserves, _, _ = u.read_state(kinds)
    e = u.estimate(kinds, reserves, ["mint_frax"])[0]
    assert {u.P_FX_LF_A, u.P_FX_LF_B, u.P_FX_FE} <= {x[0] for x in e["legs"]}      # 相手と同じ 3 つの道
    e = u.refine(kinds, reserves, e)
    assert [x[0] for x in e["legs"]].count(u.P_LF_U) == 1 and u.simulate(kinds, e) > 0


def test_mint_denied_is_not_positive(env):
    u, c = env
    tilt(c, u.P_FR_WF, u.FRXUSD, 0.95)
    c.deny_mint = True
    r = u.step({})
    assert r["positive"] == 0 and r["fail_kind"].get("sim_revert") == 1 and r["errors"] == 0


def test_gas_makes_negative(env):
    u, c = env
    tilt(c, u.P_FR_WF, u.FRXUSD, 0.95)
    c.block_gas = 10 ** 12
    r = u.step({})
    assert r["positive"] == 0 and r["opportunities"] == 1 and r["fail_kind"]["sim_negative"] == 1


def test_same_state_not_reevaluated(env):
    u, c = env
    st = {"evidence_queued": True, "replay_q": []}
    u.step(st)
    n = len(c.calls)
    r = u.step(st)
    assert r["fail_kind"] == {"same_state": 1} and len(c.calls) - n < 30


def rival(u, c, block, way):
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    who = pad(u.EARNER)
    t = [who, pad(u.CUSTODIAN)] if way == "mint" else [pad(u.CUSTODIAN), who]
    c.logs[u.P_FR_WF] = [{"transactionHash": "0xaa", "blockNumber": hex(block)}]
    c.receipts["0xaa"] = {"to": u.EARNER, "logs": [{"address": u.USDC, "topics": ["0xddf252ad"] + t}]}


def test_race(env):
    u, c = env
    tilt(c, u.P_FR_WF, u.FRXUSD, 0.95)
    st = {}
    u.step(st)
    rival(u, c, 1003, "mint")
    c.head = 1005
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["earner_seen"] == 1
    st2 = {}
    c.res = Chain(u).res
    c.logs, c.head = {}, 1000
    u.step(st2)
    rival(u, c, 1003, "redeem")
    c.head = 1005
    assert u.step(st2)["race_cum"]["lost_race"] == 1
    assert len([q for q in st2["replay_q"] if q[0] == "0xaa"]) == 3


def test_replay(env):
    u, c = env
    tilt(c, u.P_FR_WF, u.FRXUSD, 0.95)
    st = {}
    r = u.step(st)
    assert r["replay_cum"] == {"positive_back1": 1} and r["replay_last"][0]["block"] == u.EVIDENCE[0][1]
    assert r["replay_left"] == 11 and u.BLOCK == ["latest"]
    c.archive = False
    for _ in range(40):
        r = u.step(st)
    assert r["replay_left"] == 0 and r["errors"] == 0
    assert r["replay_cum"]["rpc_no_archive_back1"] == 3 and u.BLOCK == ["latest"]


def test_rpc_retry_and_denied(monkeypatch):
    u = load()
    n = []

    class S:
        def post(self, *a, **k):
            n.append(k["headers"]["X-QD-Caller"])
            raise requests.ConnectionError("x")

    monkeypatch.setattr(u, "SESSION", S())
    r = u.step({})
    assert n == [u.NAME] * 2 and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}


def test_manifest_and_words():
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert "earner_evidence" in man and "enabled: true" in man
    for w in ("private" + "_key", "sendRaw" + "Transaction", "/live/", "import quantdesk"):
        assert w not in src
    assert "entry: take" in (UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8")      # 12-23 オーナー指示「もうデプロイしたい」


def test_intent_matches_the_contract(env):
    """契約に渡すデータ：関数が契約の take と同じ、通貨ごとに最後に使う所は全部（端数を残さない）、最低利益はガス代以上。"""
    u, c = env
    s = importlib.util.spec_from_file_location("ai_live_frx", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    src = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert m.static_check(src, "take") == [] and m.selector_of(src, "take") == "0x" + u.S_TAKE.hex()
    # 12-23 06:20 判定役（作った会話とは別）が契約を確かめて載せた。契約が変わると sha256 が合わず、デプロイの前に止まる
    assert UNITDIR.name in m.jload(ROOT / "live" / "ai_reviewed.json", {}) and not m.changed_after_review(UNITDIR.name, src)
    tilt(c, u.P_FR_WF, u.FRXUSD, 1.06)
    r = u.step({})
    it = r["intents"][0]
    legs, size, low = decode(["(uint8,address,address,address,uint256)[]", "uint256", "uint256"], bytes.fromhex(it["data"][10:]))
    assert it["data"].startswith("0x" + u.S_TAKE.hex()) and size == r["best"]["size_usd"] * 10 ** 6 and "data" not in r["best"]
    assert low >= r["best"]["gas_usd"] * 10 ** 6 and low >= r["best"]["profit_usd"] * 10 ** 6 // 2 - 1
    last = {t: share for _, _, t, _, share in legs}
    assert set(last.values()) == {10 ** 18} and all(0 < x[4] <= 10 ** 18 for x in legs)
    assert legs[-1][0] == 1 and legs[-1][1].lower() == u.CUSTODIAN
