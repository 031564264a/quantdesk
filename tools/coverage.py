"""見ている範囲が狭くないかを毎時測る（12-22 オーナー指示「1 回きりの改善ではなく、常に自分の確認している範囲が狭い可能性を探すようにして」）。

出すもの（wiki の status/coverage.json・coverage.md）：
  1. 手法の偏り：動いている単位の手法の内訳と、台帳のイベントのうち見ている契約の割合。
  2. まねできる形の相手：流し見の当たりを（チェーン・呼び先・関数）でまとめ、受領書 1 件で形を分ける（inventory は、枠が余れば別の取引でもう 1 件）。
     roundtrip＝同じ取引で同じ通貨が出て、増えて戻る（元手の要らない形の候補）／one_sided＝受け取りだけ（報酬か、ただの受け取りか要確認）／
     inventory＝渡した通貨と受け取った通貨が違う（在庫の売買。利益は評価額の差。まねしない）／spend・none。
     native_paid＝取引に native を付けて払っている（受領書には出ない。12-22：roundtrip・one_sided の上位 9 件のうち、読めた 7 件が全部これ＝普通の買い物）。
     proposer＝送り主がそのブロックの作り手（miner）。自分のブロックの先頭で取るので、まねできない（12-23）。
  3. 盲点の契約：この 7 日に清算・harvest・償還が 20 回以上あるのに、どの単位にもアドレスが無いもの。notes/ledger・notes/protocols に出てくれば「調べた」とみなし、一覧と 3 枠から外す（数は blind_total に残す）。
  4. 観測そのものの薄い所：流し見の割合が低いチェーン、1 件も拾えていない署名、notes/coverage_axes.md の「最後に確かめた日」が古い軸。
  5. 今回の 3 枠：2・3・4 から 1 つずつ。時刻で順番に回す（同じ上位だけを見続けない）。
守り：読むだけ。RPC は中継の research の列だけ・1 回 CLASSIFY_PER_RUN 件まで。1 度分けた組は覚えて読み直さない。鍵に触れない。
"""
import collections
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_requests import TRANSFER, Budget, make_rpc  # noqa: E402

CLASSIFY_PER_RUN = int(os.environ.get("COVERAGE_CLASSIFY", "200"))
DEADLINE_SEC = 240
MIN_N, MAX_SENDERS = 5, 8
PENDING = re.compile(r"保留|答え待ち|値段待ち")
# 中継のチェーン名と、ノートで使う名前が違うもの（12-23 05:00 meta、P149：Cronos の 4 件を閉じたのに 2 件が一覧に残った）
CHAIN_ALIAS = {"cro": ["cronos"], "frax": ["fraxtal"], "fraxtal": ["frax"], "flr": ["flare"], "hyperliquid": ["hyperevm"], "etlk": ["etherlink"], "cfx": ["conflux"]}
GAIN_KINDS = ("roundtrip", "one_sided")     # まねできる形の候補
METHODS = (("清算", r"liq|hold|absorb|dust"), ("償還・価格差", r"redeem|peg|bridged"), ("循環裁定", r"arb|cycle|backrun|xvenue|venue_split"),
           ("報酬（harvest・keeper）", r"keeper|harvest|beefy|aura|convex"), ("競売", r"auction|ajna|clip|comet"))


def jload(p, d):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def method_of(unit):
    for name, pat in METHODS:
        if re.search(pat, unit):
            return name
    return "その他"


def liq_all(root, units):
    """清算に関わる単位（計測も含む）の数。名前が清算のものに、manifest の labels の type に「清算」とあるもの（清算を呼んだ人への報酬など）を足す。
    12-25 meta（P217）：fb_keeper_* の Liquity 型は「報酬」と数えられ、清算への偏りが小さく見えていた。"""
    n = 0
    for u in units:
        try:
            m = re.search(r"^labels:\s*\{?\s*type:\s*([^,}\n]+)", (root / "bots" / u / "manifest.yaml").read_text(encoding="utf-8", errors="replace"), re.M)
        except OSError:
            m = None
        n += method_of(u) == "清算" or bool(m and "清算" in m.group(1))
    return n


def active_units(root):
    """動いている単位（調査・道具の u_ と scout を除く）と、そのコードにあるアドレス。"""
    units, addrs = [], set()
    for p in sorted((root / "bots").glob("*/unit.py")):
        if (p.parent / "DISABLED").exists() or p.parent.name.startswith("u_") or "scout" in p.parent.name:
            continue
        units.append(p.parent.name)
        addrs |= set(re.findall(r"0x[0-9a-f]{40}(?![0-9a-f])", p.read_text(encoding="utf-8", errors="replace").lower()))
    for p in (root / "live").rglob("*"):
        if p.suffix in (".json", ".py", ".yaml") and p.is_file():
            addrs |= set(re.findall(r"0x[0-9a-f]{40}(?![0-9a-f])", p.read_text(encoding="utf-8", errors="replace").lower()))
    return units, addrs


def group_hits(files):
    """流し見の当たりを (チェーン, 呼び先, 関数) でまとめる。1 行ずつ読み、送り手と見本は決まった数だけ持つ（メモリを増やさない）。"""
    g = {}
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    h = json.loads(line)
                    k = f'{h["chain"]}|{(h.get("to") or "").lower()}|{h.get("sel")}'
                    # 12-23：ほどいた WETH（ブロックの作り手への支払いか、利益の引き出し）を引いた下限があればそれで数える（流し見の P130 と同じ）。
                    # Ethereum の 0xfb2a0400 は net_usd の中央値 4.37 ドルで並んでいたが、増えた WETH の 99.5% を作り手に払っていた
                    net = float(h.get("net_low_usd", h["net_usd"]))
                except (ValueError, KeyError, TypeError):
                    continue
                x = g.setdefault(k, {"n": 0, "from": set(), "s": []})
                x["n"] += 1
                if len(x["from"]) <= MAX_SENDERS:
                    x["from"].add(h.get("from"))
                if len(x["s"]) < 21:
                    x["s"].append((net, h["tx"]))
                elif x["n"] % 50 == 0:
                    x["s"][(x["n"] // 50) % 21] = (net, h["tx"])
    out = {}
    for k, x in g.items():
        if x["n"] < MIN_N or len(x["from"]) > MAX_SENDERS:
            continue
        s = sorted(x["s"])
        med, tx = s[len(s) // 2]
        if med > 0.01:
            out[k] = {"n": x["n"], "senders": len(x["from"]), "med_usd": round(med, 4), "tx": tx, "tx2": s[len(s) // 4][1]}   # tx2＝2 回目の確かめ用
    return out


def classify(receipt):
    """受領書から、送り主と呼び先の側の ERC20 の出入りだけで形を分ける。"""
    me = {(receipt.get("from") or "").lower(), (receipt.get("to") or "").lower()} - {""}
    got, paid = collections.Counter(), collections.Counter()
    for lg in receipt.get("logs") or []:
        t = lg.get("topics") or []
        if len(t) != 3 or t[0].lower() != TRANSFER or len(lg.get("data") or "") <= 2:
            continue
        a, b, x, tok = "0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower(), int(lg["data"], 16), lg["address"].lower()
        if a in me and b not in me:
            paid[tok] += x
        elif b in me and a not in me:
            got[tok] += x
    net = {t: got[t] - paid[t] for t in {*got, *paid}}
    pos, neg = [t for t in net if net[t] > 0], [t for t in net if net[t] < 0]
    if pos and neg:
        kind = "inventory"
    elif neg:
        kind = "spend"
    elif pos:
        kind = "roundtrip" if any(paid[t] for t in pos) else "one_sided"
    else:
        kind = "none"
    return kind, {t: str(net[t]) for t in pos[:3]}


def read_shape(rpc, tx, now):
    """取引 1 件の形を受領書（増えた形なら取引の value とブロックの作り手も）から決める。予算切れなら None。"""
    r = rpc("eth_getTransactionReceipt", [tx])
    if r.get("error") == "budget_exhausted":
        return None
    kind, tok = classify(r["result"]) if isinstance(r.get("result"), dict) else ("unread", {})
    row = {"kind": kind, "gain": tok, "at": int(now), "tx": tx}
    if kind not in GAIN_KINDS:
        return row
    t = rpc("eth_getTransactionByHash", [tx])       # 受領書だけでは払った native が見えない：取引の value を確かめる
    if t.get("error") == "budget_exhausted":
        return None
    paid = int((t.get("result") or {}).get("value") or "0x0", 16) if isinstance(t.get("result"), dict) else None
    if paid is None:
        return {"kind": "unread", "gain": {}, "at": int(now), "tx": tx}
    row["native"] = str(paid)
    if paid > 0:
        row["kind"] = "native_paid"
        return row
    # 12-23：送り主がそのブロックの作り手なら、自分のブロックの先頭に入れて取っている＝まねできない
    # （PulseChain の 0xa56ae371：上乗せ 0・位置 1 で 1 件 +455 ドル。notes/ledger/batch-20261223-2218-pls-redeem-all-receipts）
    x = t["result"]
    if x.get("from") and x.get("blockNumber"):
        b = rpc("eth_getBlockByNumber", [x["blockNumber"], False])
        if b.get("error") == "budget_exhausted":
            return None
        miner = (b.get("result") or {}).get("miner") if isinstance(b.get("result"), dict) else None
        if miner:
            row["proposer"] = miner.lower() == x["from"].lower()
            if row["proposer"]:
                row["kind"] = "proposer"
    return row


def classify_new(groups, cache, rpc_for, now, limit):
    """まだ分けていない組を、チェーンを順に回しながら上から分ける（1 つのチェーンに偏らせない）。
    枠が余れば、1 件だけ読んで inventory とした組を別の取引でもう 1 回だけ確かめる（12-24 meta：1,305 組の 91% が 1 件の見本で外れ、候補が 0 だった）。"""
    first, again = collections.defaultdict(list), collections.defaultdict(list)
    for k, v in sorted(groups.items(), key=lambda kv: -kv[1]["n"] * min(kv[1]["med_usd"], 100)):
        c = cache.get(k)
        # 12-22：native の払いを見る前に roundtrip・one_sided と分けたもの（native の印が無い）は読み直す
        if c is None or (c["kind"] == "unread" and now - c["at"] > 6 * 3600) or (c["kind"] in GAIN_KINDS and "native" not in c):
            first[k.split("|")[0]].append(k)
        elif c["kind"] == "inventory" and "second" not in c and v.get("tx2") and v["tx2"] not in (v["tx"], c.get("tx")):
            again[k.split("|")[0]].append(k)
    done = 0
    for q, second in ((first, False), (again, True)):
        while q and done < limit:
            for ch in sorted(q):
                if done >= limit:
                    break
                k = q[ch].pop(0)
                if not q[ch]:
                    del q[ch]
                row = read_shape(rpc_for(ch), groups[k]["tx2" if second else "tx"], now)
                if row is None:
                    return done
                done += 1
                if not second:
                    cache[k] = row
                elif row["kind"] in GAIN_KINDS:          # 見本によって形が違う：増える方の取引を証拠にして候補に出す
                    cache[k] = {**row, "second": "inventory"}
                elif row["kind"] != "unread":            # 読めなかった時は印を付けず、次の回にもう 1 回
                    cache[k]["second"] = row["kind"]
    return done


def read_axes(path):
    """notes/coverage_axes.md の表「| 軸 | 最後に確かめた日 | …」→ [(日付, 軸)]。古い順。まだなら 0000-00-00。"""
    rows = []
    for line in (path.read_text(encoding="utf-8").splitlines() if path.exists() else []):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) >= 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}|まだ", c[1]):
            rows.append(("0000-00-00" if c[1] == "まだ" else c[1], c[0]))
    return sorted(rows)


def checked_marks(root):
    """notes/ledger・notes/protocols に出てくるアドレスの先頭 8 桁 → その行とファイル名（小文字）。前に調べた契約を見分けるため（12-23 meta、P149）。
    「保留」「答え待ち」「値段待ち」の行は、名前が載っただけなので数えない。"""
    marks = collections.defaultdict(list)
    for d in ("ledger", "protocols"):
        for p in sorted((root / "notes" / d).glob("*.md")):
            for line in [p.stem, *p.read_text(encoding="utf-8", errors="replace").splitlines()]:
                if not PENDING.search(line):
                    for a in set(re.findall(r"0x[0-9a-f]{8}", line.lower())):
                        marks[a].append(p.stem.lower() + " " + line.lower())
    return marks


def is_checked(x, marks):
    """チェーンの名前が同じ行かファイル名にあるノートに、その契約が出てくるか。「調べた」印で、見ている（単位がある）こととは別。"""
    ch = x["chain"].lower()
    names = {ch, ch.removesuffix("-mainnet"), *CHAIN_ALIAS.get(ch, [])}
    name = re.compile(rf"(?<![a-z0-9])(?:{'|'.join(map(re.escape, sorted(names)))})(?![a-z0-9])")
    return any(name.search(t) for t in marks.get(x["addr"].lower()[:10], []))


def build(root, status, data, now, rpc_for, limit=CLASSIFY_PER_RUN):
    units, addrs = active_units(root)
    mix = collections.Counter(method_of(u) for u in units)
    files = sorted((status / "scout_tx_hits").glob("20*.jsonl"))[-2:]
    groups = group_hits(files)
    cache = {k: v for k, v in jload(data / "coverage_cache.json", {}).items() if now - v["at"] < 14 * 86400}
    new = classify_new(groups, cache, rpc_for, now, limit)
    kinds = collections.Counter(cache[k]["kind"] if k in cache else "まだ" for k in groups)
    sel_chains = collections.defaultdict(set)
    for k in groups:
        ch, _to, s = k.split("|")
        sel_chains[s].add(ch)
    cand = []
    for k, v in groups.items():
        ch, to, s = k.split("|")
        kd = cache.get(k, {}).get("kind")
        if kd in GAIN_KINDS and to not in addrs:
            cand.append({"chain": ch, "to": to, "sel": s, "kind": kd, **{a: b for a, b in v.items() if a != "tx2"}, "tx": cache[k].get("tx") or v["tx"], "gain": cache[k]["gain"], "same_sel_chains": len(sel_chains[s])})
    cand.sort(key=lambda c: (c["kind"] != "roundtrip", -c["n"] * min(c["med_usd"], 100)))
    led = jload(status / "event_ledger.json", {})
    top = led.get("top", [])
    by_sig = {}
    for x in top:
        b = by_sig.setdefault(x["sig"], {"contracts": 0, "n_7d": 0, "seen_contracts": 0, "seen_n_7d": 0})
        hit = x["addr"].lower() in addrs
        b["contracts"] += 1
        b["n_7d"] += x["n_7d"]
        b["seen_contracts"] += hit
        b["seen_n_7d"] += x["n_7d"] if hit else 0
    blind = sorted(({k: x.get(k) for k in ("chain", "sig", "kind", "addr", "n_7d", "actors", "top_share")} for x in top
                    if x["n_7d"] >= 20 and x["addr"].lower() not in addrs), key=lambda x: (x["actors"] or 99, -x["n_7d"]))
    # 12-23 meta（P149）：前に調べて閉じた契約が何度も「今回の 3 枠」に出て、21 番目より後ろは一度も出なかった。まだ調べていないものだけを全部順に回す
    marks = checked_marks(root)
    unchecked = [b for b in blind if not is_checked(b, marks)]
    known = sum(x["n_7d"] for x in top if x["addr"].lower() in addrs or is_checked(x, marks))
    skim = jload(status / "tx_skim.json", {})
    thin = sorted(({"chain": c["chain"], "coverage": c["coverage"], "txs_24h": c["txs_24h"]} for c in skim.get("by_chain", [])
                   if (c.get("coverage") or 0) < 0.25), key=lambda c: -c["txs_24h"])
    axes = read_axes(root / "notes" / "coverage_axes.md")
    turn = int(now // 3600)
    pick = {"まねできる形の相手": cand[turn % min(len(cand), 10)] if cand else None,
            "盲点の契約": unchecked[turn % len(unchecked)] if unchecked else None,
            "見ていない軸": axes[0][1] if axes else None}
    n7, s7 = sum(b["n_7d"] for b in by_sig.values()), sum(b["seen_n_7d"] for b in by_sig.values())
    out = {"updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)), "active_units": len(units), "unit_methods": dict(mix.most_common()),
           "liq_share": round(mix["清算"] / max(1, len(units)), 3), "liq_all_share": round(liq_all(root, units) / max(1, len(units)), 3), "groups": len(groups), "groups_by_kind": dict(kinds.most_common()), "classified_now": new,
           "inventory_second": dict(collections.Counter(cache[k]["second"] for k in groups if k in cache and "second" in cache[k])),
           "flipped_by_second": sum(1 for k in groups if k in cache and "second" in cache[k] and cache[k]["kind"] in GAIN_KINDS),
           "events_7d": n7, "events_seen_share": round(s7 / max(1, n7), 3), "events_checked_share": round(known / max(1, n7), 3),
           # 12-24 meta：調べて閉じた契約（全体の 約 85%）を除いた割合。閉じた相手の件数が増えただけで下がらない
           "events_open_seen_share": round(s7 / max(1, s7 + n7 - known), 3), "by_sig": by_sig, "candidates": cand[:60], "blind_contracts": unchecked[:60],
           "blind_total": len(blind), "blind_unchecked": len(unchecked), "skim_coverage": skim.get("coverage"), "thin_chains": thin[:20],
           "axes_oldest": [{"last": d, "axis": a} for d, a in axes[:10]], "pick": pick}
    hist = [h for h in jload(data / "coverage_history.json", []) if h["day"] != out["updated"][:10]]
    hist.append({"day": out["updated"][:10], **{k: out[k] for k in ("active_units", "liq_share", "liq_all_share", "events_seen_share", "events_checked_share", "events_open_seen_share", "blind_total", "blind_unchecked", "skim_coverage")},
                 "methods": len(mix), "roundtrip": kinds["roundtrip"], "unclassified": kinds["まだ"]})
    out["history"] = hist[-30:]
    return out, cache


def to_md(o):
    L = [f"# 見ている範囲（{o['updated']}）", "", f"- 動いている単位 {o['active_units']} 本の手法：" + "、".join(f"{k} {v}" for k, v in o["unit_methods"].items()) + f"。清算を呼ぶ報酬なども足すと、清算に関わる単位（計測も含む）は {o['liq_all_share']:.0%}",
         f"- 台帳の上位の契約で 7 日に起きた {o['events_7d']} 件のうち、見ている契約の分は {o['events_seen_share']:.0%}。調べて閉じた契約も足すと {o['events_checked_share']:.0%}。閉じた契約を除くと、見ている分は {o['events_open_seen_share']:.0%}。20 回以上あるのに見ていない契約 {o['blind_total']}（うち、まだ調べていない {o['blind_unchecked']}）",
         "- 繰り返しの相手の形：" + "、".join(f"{k} {v}" for k, v in o["groups_by_kind"].items()), "", "## 今回の 3 枠",
         *(f"- {k}：{json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v}" for k, v in o["pick"].items()), "", "## 取引の中で増えている相手",
         "| チェーン | 呼び先 | 関数 | 形 | 回数 | 送り手 | 1 件の中央値（評価額） | 同じ関数のチェーン | 証拠 |", "|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {c['chain']} | {c['to']} | {c['sel']} | {c['kind']} | {c['n']} | {c['senders']} | {c['med_usd']} | {c['same_sel_chains']} | {c['tx']} |" for c in o["candidates"][:25]]
    L += ["", "## 見ていない契約のうち、まだ調べていないもの（取り手の少ない順。notes/ledger か notes/protocols に、チェーン名と契約のアドレスを書くと外れる）", "| チェーン | 種類 | 契約 | 7 日 | 取り手 |", "|---|---|---|---|---|"]
    L += [f"| {b['chain']} | {b['sig']} | {b['addr']} | {b['n_7d']} | {b['actors']} |" for b in o["blind_contracts"][:25]]
    return "\n".join(L) + "\n"


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    status, data = root / "wiki" / "status", root / "data"
    budget, made = Budget(CLASSIFY_PER_RUN * 2 + 20, DEADLINE_SEC), {}
    out, cache = build(root, status, data, time.time(), lambda ch: made.setdefault(ch, make_rpc(ch, budget)))
    data.mkdir(exist_ok=True)
    for p, v in ((data / "coverage_cache.json", cache), (data / "coverage_history.json", out["history"]), (data / "coverage.json", out)):
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    (data / "coverage.md").write_text(to_md(out), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("updated", "groups_by_kind", "classified_now", "inventory_second", "flipped_by_second", "liq_share", "events_seen_share", "blind_total")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
