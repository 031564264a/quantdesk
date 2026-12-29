"""12-29 外部レビューで「調べないと決められない」と残った件のうち、チェーンを読んで直すと決めた 2 つ。通信なし（RPC も時計も偽物）。

1. fb_liq_aave3_scroll：L1 の費用を 0.02 ドルに固定していた。Pool の清算 1,225 件の受領書では、清算の集まった 12-04〜12-06 の 167 件のうち 166 件が 0.02 ドルより高い（中央値 約 0.2 ドル）。
2. fb_liq_aavefork_sake_soneium：50 ドル未満の人は数回に 1 回しか読まない。読まない回ごとに機会を終わりにして、同じ利益を何度も数えた。
   12-04〜12-06 に清算された 2〜50 ドルの人の標本 40 人のうち 14 人は、2 分前にはもう割れていた。
"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]


def load(name, where="bots/{}/unit.py"):
    spec = importlib.util.spec_from_file_location("rev3need_" + name, ROOT / where.format(name))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------- Scroll：L1 の費用 ----------

ORACLE = "0x5300000000000000000000000000000000000002"
scroll_t = load("test_fb_liq_aave3_scroll", "tests/{}.py")


@pytest.fixture
def scroll(monkeypatch):
    """既にある偽のチェーン（利益 2.5 ドル、L2 のガス 0.015 ドル、ETH 3,000 ドル）に、L1 の費用の窓口を足す。wei は 1 バイトあたり。None なら読めない。"""
    u, ch = scroll_t.u, scroll_t.FakeChain()
    ch.wei, ch.sizes, inner = 0, [], ch.one

    def one(to, data):
        if to.lower() != ORACLE:
            return inner(to, data)
        if ch.wei is None:
            raise u.RpcError({"code": -32000, "message": "header not found"})
        body = decode(["bytes"], data[4:])[0]
        assert data[:4] == u.sel("getL1Fee(bytes)")
        ch.sizes.append(len(body))
        return encode(["uint256"], [ch.wei * len(body)])
    ch.one = one
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "SEED_HEX", "")                             # 本物の借り手の一覧は入れない
    monkeypatch.setattr(u, "SEED_TO", 0)
    ch.go = lambda: u.step(scroll_t._state_with_route(ch))
    return u, ch


def test_scroll_l1_fee_of_a_crowded_day_is_not_two_cents(scroll):
    """混んだ日の L1 の費用（ここでは 約 3.5 ドル）が利益 2.5 ドルを超えるなら、黒字にも依頼にもしない。"""
    u, ch = scroll
    ch.wei = 5 * 10 ** 12
    r = ch.go()
    assert r["errors"] == 0 and r["sim_positive_step"] == 0 and "intents" not in r and r["fail_kind"] == {"sim_negative": 1}
    c = r["candidates"][0]
    assert c["net_usd"] < 0 and c["gas_usd"] == pytest.approx(0.015 + ch.wei * ch.sizes[0] / 1e18 * 3000, rel=1e-6)


def test_scroll_l1_fee_reaches_the_minimum_profit(scroll):
    """L1 の費用も「ガス代の 1.5 倍」の下限に入る（前は、混んだ日に負ける取引が下限を通った）。"""
    u, ch = scroll
    ch.wei = 15 * 10 ** 11
    r = ch.go()
    c = r["candidates"][0]
    least = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], bytes.fromhex(r["intents"][0]["data"][10:]))[6]
    assert c["net_usd"] > 0 and least / 1e6 == pytest.approx(min(2.5, 1.5 * c["gas_usd"]), abs=1e-4) and least > 1_250_000


def test_scroll_quiet_day_small_profit_counts(scroll):
    """静かな日の実費は 0.02 ドルより安い。利益 3 セント・L2 のガス 1.5 セントの件は、固定の 0.02 ドルなら赤字、実費なら黒字。"""
    u, ch = scroll
    ch.wei, ch.profit = 10 ** 9, 30_000
    r = ch.go()
    assert r["sim_positive_step"] == 1 and 0.0149 > r["est_net_usd"] > 0.01


@pytest.mark.parametrize("wei", [None, 0])
def test_scroll_unreadable_l1_fee_is_expensive_not_free(scroll, wei):
    u, ch = scroll
    ch.wei = wei
    r = ch.go()
    assert u.L1_FEE_USD >= 0.22 and r["errors"] == 0 and r["est_net_usd"] == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD, abs=1e-6)


def test_scroll_size_counts_zero_runs_short(scroll):
    """費用は縮めた後の長さで決まる：0 の続きは短く数え、0 でないバイトはそのまま数える。"""
    u, ch = scroll
    ch.wei = 1
    u.l1_fee_usd(b"\x05" * 100, 3000.0)
    u.l1_fee_usd(b"\x05" * 100 + b"\0" * 4000, 3000.0)
    u.l1_fee_usd(b"\x05\0\0\0" * 100, 3000.0)
    assert ch.sizes == [210, 213, 510]


# ---------- Sake：毎回は読まない小口の機会 ----------

fork_t = load("test_review3_aave4_fork_1227", "tests/{}.py")
SMALL, BIG = fork_t.WHO[0], fork_t.A(0xB7)


@pytest.fixture
def sake(monkeypatch):
    """20 ドルの人が割れている市場。読む順の枠は 1 回 1 人で、ほかに借金の無い人が 4 人＝小口を読むのは 5 回に 1 回ほど。"""
    u = fork_t.load("fb_liq_aavefork_sake_soneium")
    real = u.unhealthy
    d = fork_t.Desk(u, monkeypatch)
    monkeypatch.setattr(u, "MC_CHUNK", 1)
    monkeypatch.setattr(u, "SWEEP_CHUNKS", 1)
    monkeypatch.setattr(u, "executor", lambda: fork_t.A(0xE8))
    d.who = {SMALL: ({d.big: 30}, {u.USDC: 20})}
    d.others = [fork_t.A(0xD0 + i) for i in range(4)]
    d.reads = []

    def read(state, bs):
        d.reads.append(list(bs))
        return {b: (sum(d.who[b][1].values()), 0.99) if b in d.who else None for b in bs}
    monkeypatch.setattr(u, "unhealthy", real)                          # 読む順は本物、読む中身だけ偽物
    monkeypatch.setattr(u, "read_accounts", read)
    monkeypatch.setattr(u, "scan", lambda st, head, res: st.update(borrowers={b: 1 for b in (*d.who, *d.others)}) or [])
    return d


def run(d, st, n, sec=60):
    return [d.step(st, sec) for _ in range(n)]


def test_sake_small_opportunity_is_counted_once(sake):
    st = {}
    rs = run(sake, st, 40)
    assert sum(SMALL in b for b in sake.reads) >= 5                    # 何度も読んでいる
    assert sum(r["sim_positive_step"] for r in rs) == 1 and sum(r["positive"] for r in rs) == 1
    assert sum(r["est_net_usd"] for r in rs) == pytest.approx(max(r["est_net_usd"] for r in rs))
    assert list(st["episodes"]) == [SMALL]


def test_sake_reads_healthy_then_a_new_opportunity(sake, monkeypatch):
    """読めて健全だったら終わり。もう一度割れたら新しい機会として数える。名簿から外れた人の機会も残さない。"""
    st = {}
    run(sake, st, 10)
    keep, sake.who = sake.who, {}
    sake.others.append(SMALL)                                          # 返した（借金なし）
    run(sake, st, 10)
    assert st["episodes"] == {}
    sake.others.remove(SMALL)
    sake.who = keep
    assert sum(r["sim_positive_step"] for r in run(sake, st, 10)) == 1
    st["episodes"]["0xgone"] = {"block": 1, "t": 1, "net_usd": 1.0}
    run(sake, st, 1)
    assert "0xgone" not in st["episodes"]


def test_sake_asks_again_with_a_limit(sake):
    """依頼は、割れたままで試算がプラスの間、出し直す（送る係が 1 回捨てても次がある）。間隔と回数に上限。毎回読む大きい人も同じ。"""
    u = sake.u
    sake.who = {BIG: ({sake.big: 3000}, {u.USDC: 2000})}
    st = {}
    rs = run(sake, st, 30)
    assert sum(len(r.get("intents", [])) for r in rs) == u.ASK_MAX and sum(r["sim_positive_step"] for r in rs) == 1
    assert [len(r.get("intents", [])) for r in run(sake, {}, 8, 10)].count(1) <= 3      # 10 秒おきに回しても、間隔は 30 秒
    json.dumps(st)


def test_sake_asks_nothing_while_there_is_no_contract(sake, monkeypatch):
    """共有の契約がまだ無い間は、回数を減らさない（置かれた後に、上限まで出せる）。"""
    monkeypatch.setattr(sake.u, "executor", lambda: None)
    st = {}
    assert not any("intents" in r for r in run(sake, st, 20))
    monkeypatch.setattr(sake.u, "executor", lambda: fork_t.A(0xE8))
    assert sum(len(r.get("intents", [])) for r in run(sake, st, 10)) >= 1
