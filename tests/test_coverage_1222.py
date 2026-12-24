"""12-22 オーナー指示：見ている範囲が狭くないかを毎時測る道具。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import coverage as c  # noqa: E402

ME, CT, P1, P2 = ("0x" + x * 40 for x in "1234")
USDC, WETH = "0x" + "a" * 40, "0x" + "b" * 40
T = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731


def rc(*moves):
    return {"from": ME, "to": CT, "logs": [{"address": t, "topics": [c.TRANSFER, T(a), T(b)], "data": hex(x)} for t, a, b, x in moves]}


def test_classify_separates_inventory_from_same_currency_gain():
    assert c.classify(rc((USDC, CT, P1, 100), (WETH, P1, CT, 5)))[0] == "inventory"
    assert c.classify(rc((USDC, P2, CT, 100), (USDC, CT, P1, 100), (WETH, P1, CT, 5), (WETH, CT, P2, 5), (USDC, P2, CT, 3))) == ("roundtrip", {USDC: "3"})
    assert c.classify(rc((USDC, P1, ME, 3)))[0] == "one_sided" and c.classify(rc((USDC, ME, P1, 3)))[0] == "spend"
    assert c.classify(rc((USDC, ME, CT, 3)))[0] == "none"        # 自分の中の移動は数えない


def _setup(tmp_path):
    root, st, data = tmp_path, tmp_path / "wiki/status", tmp_path / "data"
    for n, off in (("fb_liq_x", 0), ("fb_redeem_y", 0), ("fb_liq_off", 1), ("u_tool", 0)):
        (root / "bots" / n).mkdir(parents=True)
        (root / "bots" / n / "unit.py").write_text(f'A = "{P1}"' if n == "fb_liq_x" else "")
        if off:
            (root / "bots" / n / "DISABLED").write_text("")
    (root / "live").mkdir()
    (root / "notes").mkdir()
    (root / "notes/coverage_axes.md").write_text("| 軸 | 最後に確かめた日 | x |\n|---|---|---|\n| 古い | 2026-12-01 | |\n| 未 | まだ | |\n", encoding="utf-8")
    (st / "scout_tx_hits").mkdir(parents=True)
    data.mkdir()
    hit = lambda to, i, net, frm=ME: json.dumps({"chain": "base", "tx": f"0x{to[2:6]}{i}", "from": frm, "to": to, "sel": "0xaa", "net_usd": net})  # noqa: E731
    lines = [hit(CT, i, 1.0) for i in range(9)] + [hit(P2, i, 1.0) for i in range(4)] + [hit(WETH, i, 1.0, f"0x{i}") for i in range(30)] + ["broken"]
    (st / "scout_tx_hits/2026-12-22.jsonl").write_text("\n".join(lines))
    (st / "event_ledger.json").write_text(json.dumps({"top": [{"chain": "base", "addr": P1, "sig": "aave", "kind": "liquidation", "n_7d": 30, "actors": 2},
                                                             {"chain": "base", "addr": P2, "sig": "harvest", "kind": "harvest", "n_7d": 70, "actors": 1}]}))
    return root, st, data


def test_build_finds_blind_spots_and_remembers(tmp_path):
    root, st, data = _setup(tmp_path)
    asked = []

    def rpc_for(ch):
        return lambda m, p: asked.append((m, p[0])) or {"result": {"value": "0x0"} if m == "eth_getTransactionByHash" else rc((USDC, CT, P1, 100), (USDC, P1, CT, 103))}
    o, cache = c.build(root, st, data, 1_797_900_000, rpc_for)
    assert o["active_units"] == 2 and o["unit_methods"] == {"清算": 1, "償還・価格差": 1} and o["liq_share"] == 0.5
    assert o["groups"] == 1 and len(asked) == 2 and asked[0][0] == "eth_getTransactionReceipt"     # 少ない回数・送り手の多い呼び先は入れない
    assert o["candidates"][0]["to"] == CT and o["candidates"][0]["kind"] == "roundtrip"
    assert o["events_seen_share"] == 0.3 and [b["addr"] for b in o["blind_contracts"]] == [P2]
    assert o["pick"]["見ていない軸"] == "未" and o["pick"]["盲点の契約"]["addr"] == P2 and "今回の 3 枠" in c.to_md(o)
    (data / "coverage_cache.json").write_text(json.dumps(cache))
    c.build(root, st, data, 1_797_900_000, rpc_for)
    assert len(asked) == 2                                                                          # 1 度分けた組は読み直さない


def test_empty_inputs_do_not_crash(tmp_path):
    (tmp_path / "bots").mkdir()
    (tmp_path / "live").mkdir()
    o, _ = c.build(tmp_path, tmp_path / "s", tmp_path / "d", 1_797_900_000, None)
    assert o["pick"] == {"まねできる形の相手": None, "盲点の契約": None, "見ていない軸": None} and c.to_md(o)


def test_native_payment_is_not_a_candidate():
    """native を付けて買っただけの取引（受領書では one_sided に見える）は候補に入れない。前の分け方のままの記録は読み直す。"""
    g = {"base|" + CT + "|0xaa": {"n": 9, "senders": 1, "med_usd": 1.0, "tx": "0x1"}}
    old = {k: {"kind": "one_sided", "gain": {USDC: "3"}, "at": 1000} for k in g}
    ans = {"eth_getTransactionReceipt": rc((USDC, P1, ME, 3)), "eth_getTransactionByHash": {"value": hex(5 * 10 ** 18)}}
    calls = []
    rpc_for = lambda ch: lambda m, p: calls.append(m) or {"result": ans[m]}  # noqa: E731
    cache = dict(old)
    assert c.classify_new(g, cache, rpc_for, 1000, 10) == 1 and next(iter(cache.values()))["kind"] == "native_paid"
    ans["eth_getTransactionByHash"] = {"value": "0x0"}
    cache = dict(old)
    c.classify_new(g, cache, rpc_for, 1000, 10)
    assert next(iter(cache.values())) == {"kind": "one_sided", "gain": {USDC: "3"}, "at": 1000, "tx": "0x1", "native": "0"}
    n = len(calls)
    assert c.classify_new(g, cache, rpc_for, 1000, 10) == 0 and len(calls) == n           # 確かめたものは読み直さない
    ans["eth_getTransactionByHash"] = None                                                 # 読めなければ候補にしない
    cache = dict(old)
    c.classify_new(g, cache, rpc_for, 1000, 10)
    assert next(iter(cache.values()))["kind"] == "unread"


def test_groups_use_the_lower_bound_when_weth_was_unwrapped(tmp_path):
    """12-23：ほどいた WETH を引いた下限（net_low_usd）がある当たりは、その値で数える。下限が 1 セント以下の組は並べない。"""
    rows = [{"chain": "ethereum", "to": CT, "sel": "0x00000000", "from": ME, "tx": f"0x{i}", "net_usd": 50.0, "net_low_usd": 0.002} for i in range(6)]
    rows += [{"chain": "base", "to": CT, "sel": "0xaa", "from": ME, "tx": f"0xb{i}", "net_usd": 2.0} for i in range(6)]
    f = tmp_path / "2026-12-23.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    g = c.group_hits([f])
    assert list(g) == ["base|" + CT + "|0xaa"] and g["base|" + CT + "|0xaa"]["med_usd"] == 2.0


def test_block_proposer_is_not_a_candidate():
    """12-23：送り主がそのブロックの作り手（miner）なら候補にしない。作り手でなければ形はそのまま。ブロックが読めなければ印を付けない。"""
    g = {"pls|" + CT + "|0xaa": {"n": 9, "senders": 1, "med_usd": 1.0, "tx": "0x1"}}
    ans = {"eth_getTransactionReceipt": rc((USDC, ME, P1, 5), (USDC, P1, ME, 8)),
           "eth_getTransactionByHash": {"value": "0x0", "from": ME.upper().replace("0X", "0x"), "blockNumber": "0x10"},
           "eth_getBlockByNumber": {"miner": ME}}
    calls = []
    rpc_for = lambda ch: lambda m, p: calls.append((m, p)) or {"result": ans[m]}  # noqa: E731
    cache = {}
    assert c.classify_new(g, cache, rpc_for, 1000, 10) == 1
    assert next(iter(cache.values())) == {"kind": "proposer", "gain": {USDC: "3"}, "at": 1000, "tx": "0x1", "native": "0", "proposer": True}
    assert calls[-1] == ("eth_getBlockByNumber", ["0x10", False])
    n = len(calls)
    assert c.classify_new(g, cache, rpc_for, 1000, 10) == 0 and len(calls) == n           # 読み直さない
    ans["eth_getBlockByNumber"] = {"miner": P2}
    cache = {}
    c.classify_new(g, cache, rpc_for, 1000, 10)
    assert next(iter(cache.values())) == {"kind": "roundtrip", "gain": {USDC: "3"}, "at": 1000, "tx": "0x1", "native": "0", "proposer": False}
    ans["eth_getBlockByNumber"] = None
    cache = {}
    c.classify_new(g, cache, rpc_for, 1000, 10)
    assert next(iter(cache.values())) == {"kind": "roundtrip", "gain": {USDC: "3"}, "at": 1000, "tx": "0x1", "native": "0"}
    # native を払った取引では、ブロックは読まない（呼び出しを増やさない）
    ans["eth_getTransactionByHash"] = {"value": "0x1", "from": ME, "blockNumber": "0x10"}
    calls.clear()
    cache = {}
    c.classify_new(g, cache, rpc_for, 1000, 10)
    assert next(iter(cache.values()))["kind"] == "native_paid" and all(m != "eth_getBlockByNumber" for m, _ in calls)


def test_checked_contracts_leave_the_list_but_stay_in_the_count(tmp_path):
    """前に調べて閉じた契約は一覧と 3 枠から外し、数（blind_total）には残す。残りは 21 番目より後ろも必ず回ってくる（P149）。"""
    root, st, data = _setup(tmp_path)
    addr = lambda i: f"0x{i:08x}" + "c" * 32  # noqa: E731
    top = [{"chain": "frax", "addr": addr(i), "sig": "harvest", "kind": "harvest", "n_7d": 50, "actors": 1} for i in range(30)]
    (st / "event_ledger.json").write_text(json.dumps({"top": top}))
    for d in ("ledger", "protocols", "earners"):
        (root / "notes" / d).mkdir()
    (root / "notes/ledger/frax-0x00000000.md").write_text("判定：まねない（同じ人が 0x00000001 も）", encoding="utf-8")
    (root / "notes/protocols/x.md").write_text(f"base の {addr(2)}", encoding="utf-8")          # 別のチェーンの話
    (root / "notes/ledger/batch.md").write_text(f"| 保留（受領書の答え待ち） | frax | {addr(4)} |", encoding="utf-8")   # 名前が載っただけ
    (root / "notes/earners/y.md").write_text(f"frax の {addr(3)}", encoding="utf-8")            # 自動の記録もある所は数えない
    seen = set()
    for h in range(28):
        o, _ = c.build(root, st, data, 1_797_900_000 + h * 3600, lambda ch: lambda m, p: {"error": "x"})
        seen.add(o["pick"]["盲点の契約"]["addr"])
    assert o["blind_total"] == 30 and o["blind_unchecked"] == 28 and o["events_seen_share"] == 0 and o["events_checked_share"] == round(2 / 30, 3)
    assert seen == {addr(i) for i in range(2, 30)}


def test_checked_note_may_use_the_common_chain_name(tmp_path):
    """P149：中継の名前は cro・plume-mainnet、ノートは Cronos・Plume と書く。"""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("cov_alias", Path(__file__).resolve().parents[1] / "tools" / "coverage.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    (tmp_path / "notes" / "ledger").mkdir(parents=True)
    (tmp_path / "notes" / "ledger" / "a.md").write_text("Cronos 0xafb3258b\nPlume 0x2a8d6a5f\nbase 0x11111111\nCronos 0x22222222 答え待ち\n", encoding="utf-8")
    marks = m.checked_marks(tmp_path)
    ok = lambda ch, a: m.is_checked({"chain": ch, "addr": a + "0" * 32}, marks)  # noqa: E731
    assert ok("cro", "0xafb3258b") and ok("plume-mainnet", "0x2a8d6a5f") and ok("base", "0x11111111")
    assert not ok("cro", "0x11111111") and not ok("base", "0xafb3258b") and not ok("cro", "0x22222222")


def test_liq_all_counts_keeper_that_calls_liquidation(tmp_path):
    """P217：名前が keeper でも、清算を呼んだ報酬の単位は清算の側に足す。名前だけの割合（liq_share）は前の日と比べるため変えない。"""
    root, st, data = _setup(tmp_path)
    for n, man in (("fb_keeper_trove", "type: keeper\nlabels: {type: 報酬（清算の呼び出し）, continuity: x}\n"), ("fb_keeper_fee", "labels:\n  type: 報酬\n  note: 清算ではない\n")):
        (root / "bots" / n).mkdir()
        (root / "bots" / n / "unit.py").write_text("")
        (root / "bots" / n / "manifest.yaml").write_text(man, encoding="utf-8")
    o, _ = c.build(root, st, data, 1_797_900_000, lambda ch: lambda m, p: {"result": None})
    assert o["liq_share"] == 0.25 and o["liq_all_share"] == 0.5 and o["history"][-1]["liq_all_share"] == 0.5
    assert "50%" in c.to_md(o)
