import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    s = importlib.util.spec_from_file_location(name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_visible_bucket():
    m = load("u_liq_missed")
    assert m.visible_bucket(lambda b: False, 1000, 2.0) == ("same_block", None)
    assert m.visible_bucket(lambda b: True, 1000, 2.0) == (">300s", 300)
    assert m.visible_bucket(lambda b: b >= 990, 1000, 2.0) == ("12s+", 12)


def test_topics():
    m = load("u_liq_missed")
    assert m.T_AAVE == "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"


def test_summary_counts_slow_catchable():
    m = load("u_liq_missed")
    ev = [{"src": "morpho_base", "t": 100, "bonus_usd": 5, "net_usd": 4, "bucket": "60s+", "slow": True, "liquidator": "a"},
          {"src": "morpho_base", "t": 100, "bonus_usd": 9, "net_usd": 8, "bucket": "same_block", "slow": False, "liquidator": "b"}]
    s = m.summarize(ev, 200)["morpho_base"]
    assert s["count"] == 2 and s["slow_catchable"] == 1 and s["slow_catchable_net_usd"] == 4


def test_earner_notes_are_read():
    m = load("u_earner_verify")
    rows = m.read_notes()
    assert rows and rows == sorted(rows, key=lambda x: -x["claim_24h"])


def test_tx_scout_imports():
    m = load("u_scout_tx_earners")
    assert m.MIN_PROFIT_USD > 0 and "base" in m.CHAINS


def test_tx_scout_reads_chains_in_parallel(monkeypatch, tmp_path):
    """12-18 15:25：前は 1 回 50 秒で 1〜2 チェーンしか読めなかった。各呼び出しが 0.2 秒かかっても、1 回で全チェーンを読む"""
    import time as _t
    m = load("u_scout_tx_earners")
    monkeypatch.setattr(m, "STEP_BUDGET_SEC", 30)
    monkeypatch.setattr(m, "HITS_DIR", tmp_path / "hits")

    def rpc(chain, method, params, timeout=30):
        _t.sleep(0.2)
        return hex(1000)
    monkeypatch.setattr(m, "rpc", rpc)

    def tx_profits(chain, b, *a):
        _t.sleep(0.2)
        return [{"tx": f"{chain}-{b}", "from": "0xa", "to": "0xb", "sel": "0x1234", "net_usd": 1.0, "gas_usd": 0.01}] if chain == "base" else []
    monkeypatch.setattr(m, "tx_profits", tx_profits)
    st = {}
    t0 = _t.time()
    r = m.step(st)
    took = _t.time() - t0
    n = len(m.CHAINS)
    assert r["errors"] == 0 and r["blocks_scanned"] == sum(v[2] + m.BACK_BLOCKS for v in m.CHAINS.values())
    per_chain = 0.2 * (1 + m.CHAINS["base"][2] + m.BACK_BLOCKS)
    assert took < per_chain * (n / m.PARALLEL + 1) + 3     # 順に読めば n×per_chain 秒（約 250 秒）
    nb = m.CHAINS["base"][2]
    assert r["profitable_txs_found"] == nb + m.BACK_BLOCKS and r["earners"][0]["chain"] == "base"
    assert st["seen"]["base"] == 998
    # 過去分：新しいほうから古いほうへ、回をまたいで続けてさかのぼる
    assert st["back"]["base"] == 998 - nb - m.BACK_BLOCKS
    m.step(st)
    assert st["back"]["base"] == 998 - nb - 2 * m.BACK_BLOCKS
    assert r["past_hits_24h"] == m.BACK_BLOCKS
    # 12-18 15:45「すべて記録して」：当たりは 1 件残らず日付のファイルに、読んだ範囲は scan- のファイルに足していく
    import json as _j
    day = m._jst_date(_t.time())
    rows = [_j.loads(x) for x in (tmp_path / "hits" / f"{day}.jsonl").read_text(encoding="utf-8").splitlines()]
    # 2 回目は最新の 1 ブロック（読み済み）を飛ばす
    assert len(rows) == 2 * (nb + m.BACK_BLOCKS) - 1 and all(x["chain"] == "base" and "block" in x for x in rows)
    scans = (tmp_path / "hits" / f"scan-{day}.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(scans) == 2 * n


def test_fast_morpho_local_health(monkeypatch, tmp_path):
    import importlib.util
    from eth_abi import encode
    s = importlib.util.spec_from_file_location("fmb", ROOT / "bots" / "fast_morpho_base" / "bot.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    monkeypatch.setattr(m, "HERE", tmp_path)
    b = m.Bot()
    mid = "0x" + "11" * 32
    b.watch = [(mid, "0x" + "22" * 20, 0.86, 100.0, 110.0)]
    b.params = {mid: "0x" + "33" * 20}
    b.mkt = {mid: (1000, 1000 * 10 ** 6)}
    b.snap = {f"{'0x' + '22' * 20}:{mid}": (100 * 10 ** 6, 100)}    # 借入 ≈100、担保 100
    price_ok = 2 * 10 ** 36      # 担保 1 = 借入 2 → 健全
    price_bad = 1 * 10 ** 36     # 担保 1 = 借入 1 → 100×0.86 < 100 → 清算できる
    for price, want in ((price_ok, 0), (price_bad, 1)):
        monkeypatch.setattr(m, "multicall", lambda calls, p=price: [(True, encode(["uint256"], [1700000000]))] +
                            [(True, encode(["uint256"], [p]))])
        b.evaluate_fast(123, 0.0)
        assert b.stats["shots"] == want


def test_earner_follow_targets_and_summary():
    m = load("u_earner_follow")
    tg = m.targets()
    assert all(t["verdict"] not in ("no_profit", "overstated") for t in tg)
    s = m.summarize([{"net_usd": 1.0, "status": 1, "unpriced": 0, "gas_usd": 0.01, "tokens": ["a"], "peers": ["p"], "sel": "0x1", "t": 0},
                     {"net_usd": -0.5, "status": 1, "unpriced": 0, "gas_usd": 0.01, "tokens": ["a"], "peers": ["p"], "sel": "0x1", "t": 0}])
    assert s["txs"] == 2 and s["positive_share"] == 0.5 and s["top_tokens"] == ["a"]


def test_earner_verify_reads_earners_in_parallel(monkeypatch):
    """12-18 18:00 meta：前は直列で 1 回 6〜7 人（残り 54→150）。1 取引 0.3 秒でも 2 秒の予算で 6 人より多く確かめる"""
    import time as _t
    m = load("u_earner_verify")
    monkeypatch.setattr(m, "STEP_BUDGET_SEC", 2)
    rows = [{"note": f"base-{i:08x}.md", "chain": "base", "addr": "0x" + "a" * 40, "claim_24h": 1.0, "count_24h": 1,
             "txs": ["0x" + "1" * 64, "0x" + "2" * 64]} for i in range(40)]
    monkeypatch.setattr(m, "read_notes", lambda done=None, n=-1: [r for r in rows if r["note"] not in (done or {})])
    monkeypatch.setattr(m, "own_funds", lambda name: False)

    def tx_net(chain, tx, addr, pcache):
        _t.sleep(0.3)
        return {"tx": tx, "net_usd": 1.0, "one_sided": False, "events": ["liquidation"]}
    monkeypatch.setattr(m, "tx_net", tx_net)
    state = {}
    out = m.step(state)
    assert out["checked"] > 7 and out["plausible"] == out["checked"]
    assert out["remaining"] == 40 - out["checked"]
