"""中央の取引所（CEX）どうしの値段の差の影の取引（要件 5・7）。鍵なし・公開の板だけ。注文は出さない。

やること：接続テストを通った取引所（ccxt）から、決めた銘柄の板の先頭（買い・売り・数量）をほぼ同時に取り、
「取引所 B の売りで買い、取引所 A の買いで売る」差を、両方の取り手の手数料（ccxt が返す値。無ければ計算から外す）を引いて記録する。
注意（結果に必ず付ける）：同じ瞬間の板ではない（数秒の幅）。出金の手数料・時間は入っていない。実行には両方の取引所の口座と在庫が要る
（1 つの取引で取り消せる形ではない）。海外の取引所を日本の居住者が使えるかは、オーナーが決めること。
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from common import append, load, now, save

SYMBOLS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "BTC/USDC", "ETH/USDC", "BTC/JPY", "ETH/JPY", "BTC/USD", "ETH/USD"]


def open_ex(cid):
    import ccxt
    try:
        ex = getattr(ccxt, cid)({"enableRateLimit": False, "timeout": 8000})
        return cid, ex, ex.load_markets()
    except Exception:  # noqa: BLE001
        return cid, None, {}


def one_book(args):
    cid, ex, m, s = args
    try:
        ob = ex.fetch_order_book(s, limit=5)
        if ob.get("bids") and ob.get("asks"):
            return cid, {"bid": ob["bids"][0][0], "bid_qty": ob["bids"][0][1], "ask": ob["asks"][0][0], "ask_qty": ob["asks"][0][1],
                         "taker": m[s].get("taker"), "t": time.time()}
    except Exception:  # noqa: BLE001
        pass
    return cid, None


def main():
    conn = load("conn_venues.json", {})
    ids = [v["ccxt_id"] for v in conn.values() if v.get("ok") and v.get("book_ok")]
    t0 = time.time()
    with ThreadPoolExecutor(32) as ex:
        opened = [x for x in ex.map(open_ex, ids) if x[1] is not None]
    data = {cid: {} for cid, _, _ in opened}
    for s in SYMBOLS:        # 銘柄ごとに、全部の取引所の板を同時に取る（時刻のずれを小さくする）
        jobs = [(cid, e, m, s) for cid, e, m in opened if s in m and m[s].get("active", True)]
        if len(jobs) < 2:
            continue
        with ThreadPoolExecutor(len(jobs)) as ex:
            for cid, b in ex.map(one_book, jobs):
                if b:
                    data[cid][s] = b
    rows = []
    for s in SYMBOLS:
        q = [(c, b[s]) for c, b in data.items() if s in b and b[s]["bid"] and b[s]["ask"] and b[s]["ask"] > b[s]["bid"] * 0.5]
        if len(q) < 2:
            continue
        med = sorted(x[1]["bid"] for x in q)[len(q) // 2]
        q = [x for x in q if abs(x[1]["bid"] / med - 1) < 0.05]     # 桁の違う板（別の銘柄）を外す
        best = None
        for ca, a in q:          # a で売る
            for cb, b in q:      # b で買う
                if ca == cb or a["taker"] is None or b["taker"] is None:
                    continue
                gross = a["bid"] / b["ask"] - 1
                net = gross - a["taker"] - b["taker"]
                size = min(a["bid_qty"] or 0, b["ask_qty"] or 0) * b["ask"]
                r = {"at": now(), "symbol": s, "sell_on": ca, "buy_on": cb, "gross_bps": round(gross * 1e4, 2), "fees_bps": round((a["taker"] + b["taker"]) * 1e4, 2),
                     "net_bps": round(net * 1e4, 2), "top_size_quote": round(size, 2), "skew_sec": round(abs(a["t"] - b["t"]), 1),
                     "net_quote_at_top": round(net * size, 4)}
                r["counted"] = r["skew_sec"] <= 3      # 時刻のずれが 3 秒を超える組は、差が本物か分からないので数えない
                if not r["counted"]:
                    continue
                if best is None or r["net_bps"] > best["net_bps"]:
                    best = r
        if best:
            best["venues"] = len(q)
            rows.append(best)
            append("shadow_cex.jsonl", best)
    save("cex_scan.json", {"checked_at": now(), "venues_with_books": sum(1 for b in data.values() if b), "sec": round(time.time() - t0), "rows": rows})
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
