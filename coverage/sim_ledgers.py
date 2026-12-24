"""台帳型（非 EVM）のチェーンのアビトラの可否：Stellar・XRPL・Algorand・MultiversX・Hedera・ICP。

読むだけ（鍵なし・署名なし・送信なし）。公開の接続先だけ使う。出力は data/coverage/sim_ledgers.json（チェーンごとに 1 節）。

やること（チェーンごと）：池を全部読む → 同じ組に 2 つの売り場があるものを候補にする → 売り場ごとに別々に、両方向の swap を試算する
→ can（2 つの売り場とも両方向に出る）／cannot（試算で出ないと分かった）／undetermined（道具が答えない）に分ける。
時間の上限で試せなかった分は unexamined に数える（流動性の大きい順に試す。最低残高などの線は置かない）。
入れる量は池の残高の 1000 分の 1（SIZE_DIV）。

試算の方法：
・Stellar ：池＝台帳が決めている式（CAP-38。x*y=k、手数料 30 bps）を、Horizon で読んだ残高に当てる。板＝Horizon の order_book の
            bids・asks を上から順に食べる。2 つの売り場＝同じ組の「流動性プール」と「台帳の板」。
・XRPL    ：池＝amm_info で読んだ残高と手数料に、XLS-30 の式（重み 50:50）を当てる。板＝book_offers の注文（資金のある分）を上から食べる。
・Algorand：Vestige の見積もり /swap/v4 を、DEX を 1 つに絞って（enabled_providers）呼ぶ。返った経路が 1 つの池だけで、
            その池のアプリ ID が一覧のものと合うときだけ数える。
・MultiversX：池の契約の見る関数（getAmountOut など）を、ノードの vm-values/query で呼ぶ（チェーン上の計算）。
・Hedera  ：ミラーノードの contracts/call（eth_call と同じ）で、SaucerSwap v1 のルーター getAmountsOut と v2 の Quoter を呼ぶ。
・ICP     ：canister への問い合わせ（query。CBOR と Candid を自前で書く）で、ICPSwap の池の quote と KongSwap の池の一覧を読む。

使い方：cd coverage && python sim_ledgers.py [stellar xrpl algorand multiversx hedera icp | all]
        環境変数 SIM_LEDGERS_MIN（既定 33）＝ 1 チェーンに使う分数。
"""
import os
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests

from common import UA, ev, load, now, save

OUT = "sim_ledgers.json"
H = {**UA, "Accept": "application/json"}
T0 = time.time()
BUDGET = float(os.environ.get("SIM_LEDGERS_MIN", "33")) * 60
SIZE_DIV = 1000                       # 入れる量＝池の残高の 1000 分の 1
_tl = threading.local()
_save_lock = threading.Lock()


def left():
    return BUDGET - (time.time() - T0)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def sess():
    if not hasattr(_tl, "s"):
        _tl.s = requests.Session()
    return _tl.s


def http(method, url, tries=5, timeout=25, **kw):
    """(HTTP の番号, JSON)。つながらないときは少し待ってやり直す。429 は長く待つ。だめなら (番号 or None, None)。"""
    code = None
    for i in range(tries):
        try:
            r = sess().request(method, url, timeout=timeout, headers=H, **kw)
            code = r.status_code
            if code == 429 or code >= 500:
                time.sleep(min(30, 3 * (i + 1)))
                continue
            try:
                return code, r.json()
            except Exception:  # noqa: BLE001
                return code, None
        except Exception:  # noqa: BLE001
            _tl.s = requests.Session()
            time.sleep(1 + i)
    return code, None


def tally(rows):
    c = Counter(r["status"] for r in rows)
    return {"can": c.get("can", 0), "cannot": c.get("cannot", 0), "undetermined": c.get("undetermined", 0)}


def put(chain, sec):
    """1 チェーンの節を書く（ほかの節は残す）。"""
    with _save_lock:
        d = load(OUT, {}) or {}
        d[chain] = sec
        d["at"] = now()
        d["size_rule"] = f"入れる量＝池の残高の {SIZE_DIV} 分の 1"
        save(OUT, d)


# ====================================================================== Stellar
ST = ["https://horizon.stellar.org", "https://horizon.stellar.lobstr.co"]
ST_FEE = 0.003                         # 台帳が決めている 30 bps（CAP-38）
STROOP = 1e-7
ST_BASE_FEE = 1e-5                     # 台帳の最低手数料：1 操作 100 stroops


def st_q(side, a):
    if a == "native":
        return {f"{side}_asset_type": "native"}
    c, i = a.split(":")
    return {f"{side}_asset_type": "credit_alphanum4" if len(c) <= 4 else "credit_alphanum12",
            f"{side}_asset_code": c, f"{side}_asset_issuer": i}


def st_pools():
    """池を全部読む。ページの印（cursor）は池の ID（16 進）なので、先頭の 1 文字で 16 に分けて並行に読む。"""
    def seg(i):
        hi = ("%x" % (i + 1)) + "0" * 63 if i < 15 else None
        cur = ("%x" % i) + "0" * 63 if i else ""
        out = []
        while True:
            code, j = http("GET", f"{ST[i % 2]}/liquidity_pools", params={"limit": 200, "order": "asc", "cursor": cur}, timeout=60)
            if j is None or "_embedded" not in j:
                code, j = http("GET", f"{ST[(i + 1) % 2]}/liquidity_pools", params={"limit": 200, "order": "asc", "cursor": cur}, timeout=60)
                if j is None or "_embedded" not in j:
                    return out, False
            rec = j["_embedded"]["records"]
            if not rec:
                return out, True
            for r in rec:
                if hi and r["id"] >= hi:
                    return out, True
                out.append(r)
            cur = rec[-1]["id"]
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(seg, range(16)))
    pools = {}
    for out, _ in res:
        for r in out:
            pools[r["id"]] = r
    return list(pools.values()), sum(1 for _, ok in res if not ok)


def cp_out(x, y, dx, fee):
    """定数積の池：dx を入れて出る量（手数料は入れる側から引く）。"""
    a = dx * (1 - fee)
    return y * a / (x + a)


def best_cycle(x, y, fee, bids, asks):
    """池と板の往復でいちばん利益の出る量を探す（板の段ごとに 1/4・1/2・全部を試す。近い値で、厳密な最大ではない）。
    bids＝[(A を売れる量, 値)]（値は A 1 つあたりの B、高い順）、asks＝[(A を買える量, 値)]（安い順）。
    返り値：(B 建ての利益, A の量, 向き)。利益が出なければ (0, 0, None)。"""
    best = (0.0, 0.0, None)
    cum, rev = 0.0, 0.0
    for cap, p in bids:                      # 向き 1：池で A を買い（B を払う）、板の買い注文に A を売る
        if p * (1 - fee) <= y / x:
            break
        for fr in (0.25, 0.5, 1.0):
            a = cum + cap * fr
            if a >= x:
                break
            prof = rev + cap * fr * p - y * a / ((x - a) * (1 - fee))
            if prof > best[0]:
                best = (prof, a, "pool_buy_book_sell")
        cum += cap
        rev += cap * p
    cum, cost = 0.0, 0.0
    for cap, p in asks:                      # 向き 2：板の売り注文から A を買い、池に A を売る
        if p >= (y / x) * (1 - fee):
            break
        for fr in (0.25, 0.5, 1.0):
            a = cum + cap * fr
            prof = cp_out(x, y, a, fee) - (cost + cap * fr * p)
            if prof > best[0]:
                best = (prof, a, "book_buy_pool_sell")
        cum += cap
        cost += cap * p
    return best


def st_walk_sell_a(bids, dx):
    """A を売る：買い注文（bids。量は B 建て、値は A 1 つあたりの B）を上から食べる。"""
    out, rem = 0.0, dx
    for b in bids:
        p = b["price_r"]["n"] / b["price_r"]["d"]
        cap_a = float(b["amount"]) / p
        t = min(rem, cap_a)
        out += t * p
        rem -= t
        if rem <= dx * 1e-12:
            break
    return out, (dx - rem) / dx


def st_walk_sell_b(asks, dy):
    """B を払って A を買う：売り注文（asks。量は A 建て）を上から食べる。"""
    out, rem = 0.0, dy
    for a in asks:
        p = a["price_r"]["n"] / a["price_r"]["d"]
        cap_b = float(a["amount"]) * p
        t = min(rem, cap_b)
        out += t / p
        rem -= t
        if rem <= dy * 1e-12:
            break
    return out, (dy - rem) / dy


def stellar():
    t = time.time()
    pools, seg_fail = st_pools()
    log("stellar 池", len(pools), "読めなかった区間", seg_fail, round(time.time() - t), "秒")
    funded = [p for p in pools if p["type"] == "constant_product" and all(float(x["amount"]) > 0 for x in p["reserves"])]
    # 大きい順に並べるための目安：XLM 建ての値（その資産のいちばん XLM の多い池の値段）。判定には使わない。
    px = {}
    for p in funded:
        a, b = p["reserves"]
        for u, v in ((a, b), (b, a)):
            if u["asset"] == "native" and float(u["amount"]) > px.get(v["asset"], (0, 0))[0]:
                px[v["asset"]] = (float(u["amount"]), float(u["amount"]) / float(v["amount"]))
    px["native"] = (float("inf"), 1.0)

    def val(p):
        vs = [px[r["asset"]][1] * float(r["amount"]) for r in p["reserves"] if r["asset"] in px]
        return 2 * min(vs) if vs else 0.0
    for p in funded:
        p["_v"] = val(p)
    funded.sort(key=lambda p: -p["_v"])
    rows, lock = [], threading.Lock()
    stats = Counter()

    def one(arg):
        k, p = arg
        if left() < 60:
            return None
        ra, rb = p["reserves"]
        x, y = float(ra["amount"]), float(rb["amount"])
        base = ST[0] if k % 4 else ST[1]              # 速いほうを多く使う
        code, ob = http("GET", base + "/order_book", params={**st_q("selling", ra["asset"]), **st_q("buying", rb["asset"]), "limit": 200}, tries=8)
        row = {"pool": p["id"], "pair": [ra["asset"], rb["asset"]], "reserves": [ra["amount"], rb["amount"]], "xlm_value": round(p["_v"], 2)}
        if ob is None or "bids" not in ob:
            row.update(status="undetermined", reason=f"板が読めなかった（HTTP {code}）", candidate=None)
            return row
        nb, na = len(ob["bids"]), len(ob["asks"])
        row["book"] = {"bids": nb, "asks": na}
        if not nb or not na:
            row.update(status="not_candidate", candidate=False, reason="板が無い" if not (nb or na) else "板が片側だけ")
            return row
        dx, dy = max(x / SIZE_DIV, STROOP), max(y / SIZE_DIV, STROOP)
        pool_ab, pool_ba = cp_out(x, y, dx, ST_FEE), cp_out(y, x, dy, ST_FEE)
        book_ab, fill_a = st_walk_sell_a(ob["bids"], dx)
        book_ba, fill_b = st_walk_sell_b(ob["asks"], dy)
        pb = ob["bids"][0]["price_r"]["n"] / ob["bids"][0]["price_r"]["d"]
        pa = ob["asks"][0]["price_r"]["n"] / ob["asks"][0]["price_r"]["d"]
        mid = y / x
        e1, e2 = pb * (1 - ST_FEE) / mid - 1, mid * (1 - ST_FEE) / pa - 1   # 池で買って板で売る／板で買って池で売る（ごく小さい量、台帳の手数料の前）
        lv = lambda o: o["price_r"]["n"] / o["price_r"]["d"]
        prof, sz, way = best_cycle(x, y, ST_FEE, [(float(o["amount"]) / lv(o), lv(o)) for o in ob["bids"]], [(float(o["amount"]), lv(o)) for o in ob["asks"]])
        nat = prof * px[rb["asset"]][1] if rb["asset"] in px else (prof / mid * px[ra["asset"]][1] if ra["asset"] in px else None)
        row.update(candidate=True, size=[dx, dy],
                   sim={"pool_a_to_b": pool_ab, "pool_b_to_a": pool_ba, "book_a_to_b": book_ab, "book_b_to_a": book_ba,
                        "book_fill": [round(fill_a, 4), round(fill_b, 4)]},
                   edge_top=round(max(e1, e2), 6), gap=prof > 0,
                   arb={"profit_b": prof, "size_a": sz, "dir": way, "profit_xlm": nat} if prof > 0 else None)
        ok = all(v >= STROOP for v in (pool_ab, pool_ba, book_ab, book_ba))
        row.update(status="can" if ok else "cannot",
                   reason="池（CAP-38 の式）と板（注文を上から）の両方で、両方向に出る量が 1 stroop 以上" if ok
                   else "どれかの試算の出る量が 1 stroop（0.0000001）に届かない")
        return row
    with ThreadPoolExecutor(20) as ex:
        for r in ex.map(one, enumerate(funded)):
            if r:
                rows.append(r)
    done = {r["pool"] for r in rows}
    cands = [r for r in rows if r.get("candidate")]
    und_read = [r for r in rows if r.get("candidate") is None]
    unex = [{"pool": p["id"], "pair": [x["asset"] for x in p["reserves"]], "xlm_value": round(p["_v"], 2)} for p in funded if p["id"] not in done]
    tl = tally(cands)
    sec = {"at": now(), "chain": "stellar",
           "venues": "同じ組の流動性プール（台帳の AMM）と台帳の板（order book）",
           "pools_read": len(pools), "pool_page_segments_failed": seg_fail, "pools_funded": len(funded),
           "book_checked": len(rows) - len(und_read), "book_two_sided": len(cands),
           "book_one_sided": sum(1 for r in rows if r.get("reason") == "板が片側だけ"),
           "book_none": sum(1 for r in rows if r.get("reason") == "板が無い"),
           "candidates": len(cands), "examined": len(cands), "can": tl["can"], "cannot": tl["cannot"],
           "undetermined": tl["undetermined"] + len(und_read), "unexamined": len(unex),
           "unexamined_note": "板をまだ読んでいない池（候補かどうかも未定）。XLM 建ての値の大きい順に読んだ残り",
           "gap_now": sum(1 for r in cands if r.get("gap")),
           "gap_over_base_fee": sum(1 for r in cands if r.get("arb") and (r["arb"]["profit_xlm"] or 0) > ST_BASE_FEE),
           "arb_profit_xlm_sum": round(sum((r["arb"]["profit_xlm"] or 0) for r in cands if r.get("arb")), 4),
           "arb_profit_xlm_sum_xlm_pairs_only": round(sum((r["arb"]["profit_xlm"] or 0) for r in cands if r.get("arb") and "native" in r["pair"]), 4),
           "gap_note": "arb＝読んだ時点の池と板の往復で出る利益（板の段を順に見た近い値。池の 30 bps 込み、台帳の手数料の前）。gap_now はそれがプラスの組の数。"
                       "gap_over_base_fee は XLM 建ての利益が台帳の最低手数料（1 操作 100 stroops＝0.00001 XLM）を超える組の数。XLM を含まない組の XLM 建ては池の値段からの換算（目安）。"
                       "edge_top はいちばん上の注文と池の値の差（量は見ない）",
           "method": {"pool": "out = y*dx*(1-0.003)/(x+dx*(1-0.003))（CAP-38。残高は Horizon /liquidity_pools）",
                      "book": "Horizon /order_book（limit=200）の bids・asks を上から食べる。order_book は板だけで、池は入らない",
                      "size": f"池の残高の {SIZE_DIV} 分の 1（A 側・B 側それぞれ）",
                      "caveat": "path payment は 1 区間ごとに池か板のよいほうを台帳が選ぶ（CAP-38）。往復は A→B→A の path payment 1 本で送れる。発行者の認可（auth_required）と凍結は見ていない"},
           "evidence": [ev("conn_test", ST[0] + "/liquidity_pools?limit=200（cursor で 16 区間に分けて全部）", {"pools": len(pools)}),
                        ev("onchain_state", ST[0] + "/order_book?selling_asset_...&buying_asset_...&limit=200", {"read": len(rows)}),
                        ev("official_spec", "https://github.com/stellar/stellar-protocol/blob/master/core/cap-0038.md（定数積・手数料 30 bps・板と池のよいほうを使う）"),
                        ev("official_spec", "https://developers.stellar.org/docs/learn/fundamentals/liquidity-on-stellar-sdex-liquidity-pools"),
                        ev("simulation", "池は CAP-38 の式、板は読んだ注文を上から食べる計算。両方向", {"examined": len(cands)})],
           "pairs": [{k: v for k, v in r.items()} for r in rows], "unexamined_pools": unex}
    return sec


# ====================================================================== XRPL
XR_SCAN = ["https://xrpl.link", "https://xrplcluster.com", "https://xrpl.ws"]          # rippled（1 回で 2048 個ずつ進む）
XR_ALL = ["https://xrplcluster.com", "https://xrpl.link", "https://s1.ripple.com:51234", "https://s2.ripple.com:51234", "https://xrpl.ws"]
XR_SCAN_THREADS = int(os.environ.get("XR_SCAN_THREADS", "8"))
XR_BUSY = {"tooBusy", "slowDown", "noNetwork", "noCurrent", "lgrNotFound", "internal"}


def xr(method, params, hosts, start=0, tries=7):
    """XRPL の JSON-RPC。(result, エラー名)。混んでいる（tooBusy など）ときは待って別の接続先へ。"""
    err = None
    for i in range(tries):
        u = hosts[(start + i) % len(hosts)]
        code, j = http("POST", u, tries=1, json={"method": method, "params": [params]})
        r = (j or {}).get("result") if isinstance(j, dict) else None
        if r is None:
            err = f"http {code}"
            time.sleep(1 + i)
            continue
        if r.get("error"):
            err = r["error"]
            if err in XR_BUSY:
                time.sleep(1.5 * (i + 1))
                continue
            return None, err
        return r, None
    return None, err


def xr_amt(a):
    """(量, 資産)。XRP は drops の文字列。"""
    if isinstance(a, dict):
        return float(a["value"]), {"currency": a["currency"], "issuer": a["issuer"]}
    return int(a) / 1e6, {"currency": "XRP"}


def xr_name(a):
    return "XRP" if a.get("currency") == "XRP" and not a.get("issuer") else f"{a['currency']}.{a['issuer']}"


def xr_scan(state):
    """台帳の全部の項目を鍵の順に歩いて AMM だけ拾う（ledger_data type=amm）。鍵の先頭 1 バイトで 256 に分けて並行。"""
    r, _ = xr("ledger", {"ledger_index": "validated"}, XR_SCAN)
    led = int(r["ledger_index"]) - 2 if r else "validated"
    state["ledger"] = led
    step = 2 ** 256 // 256

    def seg(i):
        lo, hi = i * step, (i + 1) * step
        m = "%064X" % lo if i else None
        while True:
            state["progress"][i] = 1.0 if not m and state["progress"].get(i) else (min(1.0, (int(m, 16) - lo) / step) if m else 0.0)
            if left() < state.get("keep", 0.45) * BUDGET or state.get("stop"):      # 列挙に使うのは持ち時間の 55% まで（xrpl_scan のときはほぼ全部）
                return False
            p = {"ledger_index": led, "type": "amm", "limit": 2048}
            if m:
                p["marker"] = m
            r, err = xr("ledger_data", p, XR_SCAN, start=i)
            state["calls"] += 1
            if r is None:
                state["errors"][str(err)] += 1
                return False
            for x in r.get("state", []):
                if int(x["index"], 16) < hi and x.get("LedgerEntryType") == "AMM":
                    state["amms"][x["Account"]] = {"Account": x["Account"], "Asset": x["Asset"], "Asset2": x["Asset2"], "TradingFee": x.get("TradingFee", 0)}
            m = r.get("marker")
            if not m or int(m, 16) >= hi:
                state["progress"][i] = 1.0
                return True
    with ThreadPoolExecutor(XR_SCAN_THREADS) as ex:
        res = list(ex.map(seg, range(256)))
    state["segments_done"] = sum(1 for x in res if x)
    state["finished"] = True
    log("xrpl 台帳の列挙：AMM", len(state["amms"]), "区間", state["segments_done"], "/256 呼び出し", state["calls"], dict(state["errors"]))


def xr_xrpscan():
    """XRPSCAN の AMM の一覧（XRP の残高つき。大きい順に並べるためと、列挙の突き合わせに使う）。"""
    out, off = [], 0
    while True:
        code, j = http("GET", "https://api.xrpscan.com/api/v1/amm/pools", params={"limit": 5000, "offset": off}, timeout=120)
        if not isinstance(j, list):
            return out, False
        out += j
        off += len(j)
        if len(j) < 5000:
            return out, True


def xr_asset(a):
    return {"currency": "XRP"} if a.get("currency") == "XRP" and not a.get("issuer") else {"currency": a["currency"], "issuer": a["issuer"]}


def xr_one(k, a):
    acct = a["Account"]
    A, B = xr_asset(a["Asset"]), xr_asset(a["Asset2"])
    row = {"amm": acct, "pair": [xr_name(A), xr_name(B)]}
    b1, e1 = xr("book_offers", {"taker_gets": A, "taker_pays": B, "limit": 100, "ledger_index": "validated"}, XR_ALL, start=k + 1)
    b2, e2 = xr("book_offers", {"taker_gets": B, "taker_pays": A, "limit": 100, "ledger_index": "validated"}, XR_ALL, start=k + 2)
    if b1 is None or b2 is None:
        row.update(status="undetermined", candidate=None, reason=f"book_offers が返らない（{e1 or e2}）")
        return row

    def offers(b):
        out = []
        for o in b.get("offers", []):
            g = xr_amt(o.get("taker_gets_funded", o["TakerGets"]))[0]
            p = xr_amt(o.get("taker_pays_funded", o["TakerPays"]))[0]
            if g > 0 and p > 0:
                out.append((g, p))
        return out
    asks, bids = offers(b1), offers(b2)          # asks＝A を売る注文（受け取る A・払う B）、bids＝B を売る注文（受け取る B・払う A）
    row["book"] = {"asks": len(asks), "bids": len(bids)}
    if not asks or not bids:
        row.update(status="not_candidate", candidate=False, reason="板が無い" if not (asks or bids) else "板が片側だけ")
        return row
    info, err = xr("amm_info", {"amm_account": acct, "ledger_index": "validated"}, XR_ALL, start=k)
    if info is None:
        row.update(status="undetermined", candidate=None, reason=f"amm_info が返らない（{err}）")
        return row
    amm = info["amm"]
    x, y = xr_amt(amm["amount"])[0], xr_amt(amm["amount2"])[0]
    fee = amm.get("trading_fee", 0) / 100000
    row.update(reserves=[x, y], trading_fee=fee)
    if x <= 0 or y <= 0:
        row.update(status="not_candidate", candidate=False, reason="池が空")
        return row
    dx, dy = x / SIZE_DIV, y / SIZE_DIV

    def walk(book, amt):                          # amt を払って、注文の「受け取る側」をもらう
        out, rem = 0.0, amt
        for g, p in book:
            t = min(rem, p)
            out += t * g / p
            rem -= t
            if rem <= amt * 1e-12:
                break
        return out, (amt - rem) / amt
    book_ab, fa = walk(bids, dx)                  # A を払って B
    book_ba, fb = walk(asks, dy)                  # B を払って A
    pool_ab, pool_ba = cp_out(x, y, dx, fee), cp_out(y, x, dy, fee)
    pb, pa, mid = bids[0][0] / bids[0][1], asks[0][1] / asks[0][0], y / x       # どれも「A 1 つあたりの B」
    g1, g2 = pb * (1 - fee) / mid - 1, mid * (1 - fee) / pa - 1
    mins = [1e-6 if B["currency"] == "XRP" else 0, 1e-6 if A["currency"] == "XRP" else 0]
    ok = pool_ab > mins[0] and book_ab > mins[0] and pool_ba > mins[1] and book_ba > mins[1]
    frozen = bool(amm.get("asset_frozen") or amm.get("asset2_frozen"))
    prof, sz, way = best_cycle(x, y, fee, [(p, g / p) for g, p in bids], [(g, p / g) for g, p in asks])
    nat = prof if B["currency"] == "XRP" else (prof / mid if A["currency"] == "XRP" else None)
    row.update(candidate=True, size=[dx, dy], frozen=frozen,
               sim={"pool_a_to_b": pool_ab, "pool_b_to_a": pool_ba, "book_a_to_b": book_ab, "book_b_to_a": book_ba, "book_fill": [round(fa, 4), round(fb, 4)]},
               edge_top=round(max(g1, g2), 6), gap=prof > 0 and not frozen,
               arb={"profit_b": prof, "size_a": sz, "dir": way, "profit_xrp": nat} if prof > 0 else None)
    if frozen:
        row.update(status="cannot", reason="池の資産が凍結されている（amm_info の asset_frozen）")
    elif ok:
        row.update(status="can", reason="池（XLS-30 の式）と板（注文を上から）の両方で、両方向に出る")
    else:
        row.update(status="cannot", reason="どれかの試算の出る量が最小の単位に届かない")
    return row


def xrpl():
    state = {"amms": {}, "calls": 0, "errors": Counter(), "progress": {}}
    th = threading.Thread(target=xr_scan, args=(state,), daemon=True)
    th.start()
    xs, xs_ok = xr_xrpscan()
    log("xrpl XRPSCAN の一覧", len(xs), "全部読めた" if xs_ok else "途中まで")
    order = sorted(xs, key=lambda a: -int(a.get("Balance") or 0))
    seen, rows = set(), []

    def run(lst, base):
        def one(arg):
            k, a = arg
            if left() < 45:
                return None
            return xr_one(base + k, a)
        with ThreadPoolExecutor(16) as ex:
            for r in ex.map(one, enumerate(lst)):
                if r:
                    rows.append(r)
                    seen.add(r["amm"])
    run(order, 0)
    th.join(timeout=max(1, left() - 40))
    state["stop"] = True
    in_list = {x["Account"] for x in order}
    extra = [a for acc, a in list(state["amms"].items()) if acc not in seen and acc not in in_list]
    log("xrpl 台帳にあって XRPSCAN に無い AMM", len(extra))
    run(extra, len(order))
    known = {a["Account"]: a for a in order}
    known.update({k: v for k, v in state["amms"].items() if k not in known})
    cands = [r for r in rows if r.get("candidate")]
    und_read = [r for r in rows if r.get("candidate") is None]
    unex = [{"amm": acc, "xrp_drops": int(a.get("Balance") or 0)} for acc, a in known.items() if acc not in seen]
    tl = tally(cands)
    in_both = len(set(state["amms"]) & {x["Account"] for x in xs})
    return {"at": now(), "chain": "xrpl", "venues": "同じ組の AMM（XLS-30）と台帳の板（オファー）",
            "amm_read": len(known),
            "enumeration": {"ledger_scan": {"ledger_index": state.get("ledger"), "amm_found": len(state["amms"]), "segments_done": state.get("segments_done"),
                                            "segments_total": 256, "keyspace_covered": round(sum(state["progress"].values()) / 256, 4), "finished": bool(state.get("finished")), "calls": state["calls"], "errors": dict(state["errors"]),
                                            "note": "ledger_data（type=amm、limit=2048）を鍵の先頭 1 バイトで 256 区間に分けて最後まで。marker は台帳の鍵なので途中から始められる"},
                            "xrpscan": {"amm_found": len(xs), "complete": xs_ok}, "in_both": in_both,
                            "only_ledger_scan": len(set(state["amms"]) - {x["Account"] for x in xs}), "only_xrpscan": len({x["Account"] for x in xs} - set(state["amms"]))},
            "book_checked": len(rows) - len(und_read), "book_two_sided": len(cands),
            "book_one_sided": sum(1 for r in rows if r.get("reason") == "板が片側だけ"), "book_none": sum(1 for r in rows if r.get("reason") == "板が無い"),
            "pool_empty": sum(1 for r in rows if r.get("reason") == "池が空"),
            "candidates": len(cands), "examined": len(cands), "can": tl["can"], "cannot": tl["cannot"],
            "undetermined": tl["undetermined"] + len(und_read), "unexamined": len(unex),
            "unexamined_note": "amm_info・板をまだ読んでいない AMM（候補かどうかも未定）。XRP の残高の大きい順に読んだ残り（XRP を含まない組は後ろ）",
            "gap_now": sum(1 for r in cands if r.get("gap")),
            "gap_over_base_fee": sum(1 for r in cands if r.get("gap") and r.get("arb") and (r["arb"]["profit_xrp"] or 0) > 1e-5),
            "arb_profit_xrp_sum": round(sum((r["arb"]["profit_xrp"] or 0) for r in cands if r.get("gap") and r.get("arb")), 6),
            "gap_note": "arb＝読んだ時点の池と板の往復で出る利益（板の段を順に見た近い値。池の手数料込み、台帳の手数料と発行者の送金手数料の前）。gap_now はそれがプラスの組の数。"
                        "gap_over_base_fee は XRP 建ての利益が台帳の基準の手数料（10 drops＝0.00001 XRP）を超える組の数（XRP を含む組だけ XRP 建てにできる）",
            "method": {"pool": "out = y*dx*(1-fee)/(x+dx*(1-fee))、fee = trading_fee/100000（XLS-30、重み 50:50。残高と手数料は amm_info）",
                       "book": "book_offers（limit=100）の注文を上から食べる。資金のある分（taker_gets_funded・taker_pays_funded）だけ数える。book_offers に AMM は入らない",
                       "size": f"池の残高の {SIZE_DIV} 分の 1",
                       "caveat": "XRPL の支払いエンジンは 1 回の取引の中で AMM と板のよいほうを混ぜて使う（売り場を名指しして送ることはできない）。発行者の送金手数料（TransferRate）は入れていない"},
            "evidence": [ev("onchain_state", "ledger_data type=amm（" + "・".join(XR_SCAN) + "）", {"amm": len(state["amms"]), "segments_done": state.get("segments_done")}),
                         ev("conn_test", "https://api.xrpscan.com/api/v1/amm/pools?limit=5000&offset=N", {"amm": len(xs)}),
                         ev("onchain_state", "amm_info・book_offers（" + "・".join(XR_ALL) + "）", {"read": len(rows)}),
                         ev("official_spec", "https://xrpl.org/docs/concepts/tokens/decentralized-exchange/automated-market-makers（AMM と板は同じ DEX の中で一緒に使われる）"),
                         ev("official_spec", "https://github.com/XRPLF/XRPL-Standards/tree/master/XLS-0030-automated-market-maker（swap の式・trading_fee の単位）"),
                         ev("simulation", "池は XLS-30 の式、板は読んだ注文を上から食べる計算。両方向", {"examined": len(cands)})],
            "pairs": rows, "unexamined_amms": unex}


def xrpl_scan():
    """台帳の列挙だけを最後までやる（時間がかかるので別に回す）。XRPSCAN の一覧と突き合わせる。"""
    state = {"amms": {}, "calls": 0, "errors": Counter(), "progress": {}, "keep": 0.03}
    xr_scan(state)
    xs, xs_ok = xr_xrpscan()
    a, b = set(state["amms"]), {x["Account"] for x in xs}
    return {"at": now(), "chain": "xrpl", "what": "ledger_data（type=amm）で台帳の全部の鍵を歩いた列挙",
            "ledger_index": state.get("ledger"), "amm_found": len(a), "segments_done": state.get("segments_done"), "segments_total": 256,
            "keyspace_covered": round(sum(state["progress"].values()) / 256, 4), "calls": state["calls"], "errors": dict(state["errors"]),
            "xrpscan_amm": len(b), "xrpscan_complete": xs_ok, "in_both": len(a & b), "only_ledger_scan": sorted(a - b)[:200], "only_ledger_scan_count": len(a - b),
            "only_xrpscan_count": len(b - a), "examined": 0, "can": 0, "cannot": 0, "undetermined": 0,
            "evidence": [ev("onchain_state", "ledger_data type=amm limit=2048（" + "・".join(XR_SCAN) + "）", {"amm": len(a)})]}


# ====================================================================== Algorand
VG = "https://api.vestigelabs.org"
_vg_lock = threading.Lock()
_vg_last = [0.0]
VG_GAP = 0.56                          # 1 分 120 回の決まりの内側（約 107 回）
ALGO_CODES = {2: "T3", 3: "PT", 4: "PS", 5: "AF", 9: "H2"}       # 実測で確かめた分。残りは実行時に探す


def vg(path, params):
    with _vg_lock:
        w = VG_GAP - (time.time() - _vg_last[0])
        if w > 0:
            time.sleep(w)
        _vg_last[0] = time.time()
    return http("GET", VG + path, params=params, tries=4)


def vg_quote(a, b, amt, enabled=None, disabled=None):
    p = {"from_asa": a, "to_asa": b, "amount": int(amt), "mode": "sef"}
    if enabled:
        p["enabled_providers"] = enabled
    if disabled:
        p["disabled_providers"] = ",".join(disabled)
    code, j = vg("/swap/v4", p)
    if not isinstance(j, dict):
        return None, f"http {code}"
    s = j.get("single")
    if not s:
        return [], None
    return [{"provider": w["provider"], "app": w["application_id"], "out": w["amount_out"], "tx_in": t["asset_in"], "tx_out": t["asset_out"]}
            for t in s.get("transactions", []) for w in t.get("swaps", [])], None


def algorand():
    pools, off = [], 0
    while True:
        code, j = vg("/pools", {"network_id": 0, "limit": 250, "offset": off, "order_by": "id", "order_dir": "asc"})
        if not isinstance(j, dict) or "results" not in j:
            log("algorand 池の一覧が途中で止まった", code, off)
            break
        if not j["results"]:
            break
        pools += j["results"]
        off += len(j["results"])
    total = (j or {}).get("count") if isinstance(j, dict) else None
    log("algorand 池", len(pools))
    _, protos = vg("/protocols", {"network_id": 0})
    pname = {p["id"]: f"{p['name']} {p['version']}" + ("" if p.get("active") else "（Vestige の表示では停止中）") for p in (protos or [])}
    cnt = {}
    for nm, u in (("tinyman", "https://mainnet.analytics.tinyman.org/api/v1/pools/?limit=1"), ("pact", "https://api.pact.fi/api/pools?limit=1")):
        c, jj = http("GET", u)
        cnt[nm] = (jj or {}).get("count") if isinstance(jj, dict) else None
    funded = [p for p in pools if (p.get("asset_1_supply") or 0) > 0 and (p.get("asset_2_supply") or 0) > 0]
    px = {0: (float("inf"), 1.0)}          # ALGO 建ての値段（並べる目安だけ）
    for p in funded:
        for a, ra, b, rb in ((p["asset_1_id"], p["asset_1_supply"], p["asset_2_id"], p["asset_2_supply"]), (p["asset_2_id"], p["asset_2_supply"], p["asset_1_id"], p["asset_1_supply"])):
            if a == 0 and ra > px.get(b, (0, 0))[0]:
                px[b] = (ra, ra / rb)
    for p in funded:
        vs = [px[a][1] * r for a, r in ((p["asset_1_id"], p["asset_1_supply"]), (p["asset_2_id"], p["asset_2_supply"])) if a in px]
        p["_v"] = 2 * min(vs) / 1e6 if vs else 0.0
    g = defaultdict(list)
    for p in funded:
        g[tuple(sorted((p["asset_1_id"], p["asset_2_id"])))].append(p)
    cands = [(k, sorted(v, key=lambda p: -p["_v"])) for k, v in g.items() if len(v) >= 2]
    cands.sort(key=lambda kv: -kv[1][1]["_v"])          # 2 番めに大きい池の大きさの順
    log("algorand 候補", len(cands))

    # DEX の記号（enabled_providers に渡す名前）を探す：その DEX のいちばん大きい池の組で、出てきた DEX を 1 つずつ外して見積もりを取り、アプリ ID で突き合わせる
    codes = dict(ALGO_CODES)
    by_proto = defaultdict(list)
    for p in funded:
        by_proto[p["protocol_id"]].append(p)
    code_log = {}
    for pid, lst in by_proto.items():
        if pid in codes:
            continue
        for p in sorted(lst, key=lambda p: -p["_v"])[:1]:
            dis = []
            for _ in range(4):
                sw, err = vg_quote(p["asset_1_id"], p["asset_2_id"], max(1, p["asset_1_supply"] // SIZE_DIV), disabled=dis)
                if not sw:
                    break
                for w in sw:
                    owner = [q["protocol_id"] for q in pools if q["application_id"] == w["app"]]
                    if owner and len(set(owner)) == 1 and owner[0] not in codes and w["provider"] not in codes.values():
                        codes[owner[0]] = w["provider"]
                new = [w["provider"] for w in sw if w["provider"] not in dis]
                if not new or pid in codes:
                    break
                dis += new
            if pid in codes:
                break
        code_log[pid] = codes.get(pid)
    log("algorand DEX の記号", codes)

    def one(kv):
        (a, b), pl = kv
        if left() < 30:
            return None
        ref = pl[1]
        res = {a: 0, b: 0}
        res[ref["asset_1_id"]], res[ref["asset_2_id"]] = ref["asset_1_supply"], ref["asset_2_supply"]
        amt_a, amt_b = max(1, res[a] // SIZE_DIV), max(1, res[b] // SIZE_DIV)
        protos_here = []
        for p in pl:
            if p["protocol_id"] not in protos_here:
                protos_here.append(p["protocol_id"])
        row = {"pair": [a, b], "pools": [{"address": p["address"], "protocol": pname.get(p["protocol_id"], p["protocol_id"]), "app": p["application_id"],
                                          "reserves": [p["asset_1_supply"], p["asset_2_supply"]], "algo_value": round(p["_v"], 2)} for p in pl[:8]],
               "pool_count": len(pl), "size": [amt_a, amt_b], "venues": []}
        ok = []
        for pid in protos_here:
            if len(ok) >= 2 or sum(1 for v in row["venues"] if v.get("provider")) >= 3:
                break                                   # 2 つ通れば足りる。名指しできる DEX は 3 つまで試す
            code = codes.get(pid)
            v = {"protocol": pname.get(pid, pid), "provider": code}
            if not code:
                v["note"] = "この DEX を名指しする記号が見積もりの道具に無い"
                row["venues"].append(v)
                continue
            apps = {p["application_id"] for p in pl if p["protocol_id"] == pid}
            outs = []
            for src, dst, amt in ((a, b, amt_a), (b, a, amt_b)):
                sw, err = vg_quote(src, dst, amt, enabled=code)
                if sw is None:
                    outs.append({"error": err})
                elif len(sw) == 1 and sw[0]["provider"] == code and sw[0]["app"] in apps and sw[0]["tx_in"] == src and sw[0]["tx_out"] == dst:
                    outs.append({"out": sw[0]["out"], "app": sw[0]["app"]})
                elif not sw:
                    outs.append({"out": None, "note": "見積もりが返らない"})
                else:
                    outs.append({"out": None, "note": "1 つの池だけの経路ではない", "route": [(w["provider"], w["app"]) for w in sw][:4]})
            v["a_to_b"], v["b_to_a"] = outs
            if all((o.get("out") or 0) > 0 for o in outs):
                ok.append((code, outs[0]["out"] / amt_a, outs[1]["out"] / amt_b))
            row["venues"].append(v)
        if len(ok) >= 2:
            rt = max(x[1] * y[2] for x in ok for y in ok if x[0] != y[0])       # X で A→B、Y で B→A（手数料込みの値の掛け算。往復の目安）
            row.update(status="can", reason="DEX を 1 つに絞った見積もりが、2 つ以上の DEX で両方向に出た（どれも 1 つの池だけの経路）",
                       ok_providers=[x[0] for x in ok], round_trip=round(rt, 6), gap=rt > 1)
        elif len(protos_here) < 2:
            row.update(status="undetermined", reason="同じ DEX の中の 2 つの池（見積もりの道具は DEX までしか絞れず、池を名指しできない）")
        else:
            row.update(status="undetermined", reason="見積もりの道具が 2 つめの売り場の答えを返さない（小さい池・止まっている DEX・記号なし）", ok_providers=[x[0] for x in ok])
        return row
    with ThreadPoolExecutor(3) as ex:
        rows = [r for r in ex.map(one, cands) if r]
    done = {tuple(r["pair"]) for r in rows}
    unex = [{"pair": list(k), "pools": len(v), "second_pool_algo_value": round(v[1]["_v"], 2)} for k, v in cands if k not in done]
    tl = tally(rows)
    return {"at": now(), "chain": "algorand", "venues": "同じ組の池が 2 つ以上（Tinyman・Pact・Humble・Algofi ほか。Vestige の一覧）",
            "pools_read": len(pools), "pools_listed_by_source": total, "pools_funded": len(funded),
            "pools_by_protocol": {pname.get(k, str(k)): v for k, v in Counter(p["protocol_id"] for p in pools).items()},
            "cross_check_counts": cnt, "pairs_funded": len(g),
            "candidates": len(cands), "candidates_two_protocols": sum(1 for _, v in cands if len({p["protocol_id"] for p in v}) >= 2),
            "examined": len(rows), "can": tl["can"], "cannot": tl["cannot"], "undetermined": tl["undetermined"], "unexamined": len(unex),
            "unexamined_note": "見積もりの回数の決まり（1 分 120 回）と時間で試せなかった組。2 番めに大きい池の大きさ（ALGO 建て）の順に試した残り",
            "gap_now": sum(1 for r in rows if r.get("gap")),
            "gap_note": "round_trip＝X の DEX で A→B の値 × Y の DEX で B→A の値（手数料込み、入れる量は別々）。1 を超えると往復でプラスの目安。チェーンの手数料は入れていない",
            "provider_codes": {pname.get(k, str(k)): v for k, v in codes.items()}, "provider_codes_not_found": [pname.get(k, str(k)) for k, v in code_log.items() if not v],
            "method": {"quote": VG + "/swap/v4?from_asa&to_asa&amount&mode=sef&enabled_providers=<DEX の記号>。返った single の経路が 1 取引・1 swap で、provider とアプリ ID がその組の池と合うものだけ数える",
                       "size": f"2 番めに大きい池の残高の {SIZE_DIV} 分の 1", "limit": "同じ DEX に同じ組の池が複数あるとき、道具がどの池を選んだかはアプリ ID でしか分からない（Tinyman v2 は全部の池が同じアプリ）"},
            "evidence": [ev("conn_test", VG + "/pools?network_id=0&limit=250&offset=N", {"pools": len(pools)}),
                         ev("conn_test", "https://mainnet.analytics.tinyman.org/api/v1/pools/ ・ https://api.pact.fi/api/pools", cnt),
                         ev("simulation", VG + "/swap/v4（enabled_providers で DEX を 1 つに絞る）を DEX ごとに両方向", {"examined": len(rows)}),
                         ev("official_spec", VG + "/openapi.json（/swap/v4 の enabled_providers・disabled_providers）")],
            "pairs": rows, "unexamined_pairs": unex}


# ====================================================================== MultiversX
MX_GW = ["https://gateway.multiversx.com", "https://api.multiversx.com"]
MX_VIEWS = [("getAmountOut", "in_amt"), ("getAmountOut", "in_out_amt"), ("estimateAmountOut", "in_out_amt"), ("estimateAmountOut", "in_amt"),
            ("getAmountOutView", "in_out_amt")]


def hx(n):
    s = "%x" % n
    return s if len(s) % 2 == 0 else "0" + s


def mx_query(addr, fn, args):
    import base64
    code, j = http("POST", MX_GW[0] + "/vm-values/query", json={"scAddress": addr, "funcName": fn, "args": args}, tries=3)
    d = ((j or {}).get("data") or {}).get("data") if isinstance(j, dict) else None
    if not d:
        return None, (j or {}).get("error") if isinstance(j, dict) else f"http {code}"
    if d.get("returnCode") != "ok":
        return None, (d.get("returnMessage") or d.get("returnCode"))
    return [base64.b64decode(x) if x else b"" for x in (d.get("returnData") or [])], None


def mx_int(b):
    if len(b) <= 32:
        return int.from_bytes(b, "big")
    n = int.from_bytes(b[:4], "big")              # 構造体：先頭の「長さ 4 バイト＋大きな整数」を読む
    return int.from_bytes(b[4:4 + n], "big") if 0 < n <= 32 else 0


def mx_sim(pool, tin, tout, amt):
    """池の契約の見る関数を順に試す。(出る量, 使った関数) か (None, 理由)。"""
    last = None
    for fn, shape in MX_VIEWS:
        args = [tin.encode().hex(), hx(amt)] if shape == "in_amt" else [tin.encode().hex(), tout.encode().hex(), hx(amt)]
        rd, err = mx_query(pool["address"], fn, args)
        if rd is None:
            last = str(err)[:80]
            continue
        if rd and mx_int(rd[0]) > 0:
            return mx_int(rd[0]), f"{fn}({shape})"
        last = "0 が返った"
    return None, last


def multiversx():
    code, mex = http("GET", "https://api.multiversx.com/mex/pairs", params={"size": 1000}, timeout=90)
    code2, ash = http("GET", "https://aggregator.ashswap.io/pools", timeout=90)
    mex = mex if isinstance(mex, list) else []
    ash = ash if isinstance(ash, list) else []
    pools = {}
    for x in ash:
        if len(x.get("tokensList", [])) == 2:
            pools[(x["address"], tuple(sorted(x["tokensList"])))] = {"address": x["address"], "dex": x.get("protocolName"), "type": x.get("poolType"),
                                                                    "tokens": x["tokensList"], "bal": {t["id"]: int(t["balance"]) * 10 ** t["decimals"] // 10 ** 18 for t in x["tokens"]}}
    ash_addr = {k[0] for k in pools}
    for p in mex:
        if p["address"] not in ash_addr:
            pools[(p["address"], tuple(sorted((p["baseId"], p["quoteId"]))))] = {"address": p["address"], "dex": p.get("exchange", "xexchange"), "type": "ProductConstant",
                                                                             "tokens": [p["baseId"], p["quoteId"]], "bal": None, "tvl_usd": p.get("totalValue")}
    g = defaultdict(list)
    for (addr, pair), p in pools.items():
        g[pair].append(p)
    cands = [(k, v) for k, v in g.items() if len(v) >= 2]
    log("multiversx 池", len(pools), "候補", len(cands))
    rows = []
    for (a, b), pl in cands:
        if left() < 20:
            break
        # 入れる量：残高が分かる池のうち小さいほうの 1000 分の 1。aggregator の balance は 18 桁にそろえた値なので、桁を戻してある
        known = [p for p in pl if p["bal"] and p["bal"].get(a) and p["bal"].get(b)]
        if not known:
            for p in pl:                              # xExchange の池：残高を契約から読む
                r1, _ = mx_query(p["address"], "getFirstTokenId", [])
                r2, _ = mx_query(p["address"], "getReservesAndTotalSupply", [])
                if r1 and r2 and len(r2) >= 2:
                    first = r1[0].decode()
                    second = b if first == a else a
                    p["bal"] = {first: int.from_bytes(r2[0], "big"), second: int.from_bytes(r2[1], "big")}
            known = [p for p in pl if p["bal"] and p["bal"].get(a) and p["bal"].get(b)]
        row = {"pair": [a, b], "venues": []}
        if not known:
            row.update(status="undetermined", reason="どの池の残高も読めず、入れる量を決められない")
            rows.append(row)
            continue
        amt_a, amt_b = max(1, min(p["bal"][a] for p in known) // SIZE_DIV), max(1, min(p["bal"][b] for p in known) // SIZE_DIV)
        row["size"] = [str(amt_a), str(amt_b)]
        ok = []
        for p in pl:
            o1, f1 = mx_sim(p, a, b, amt_a)
            o2, f2 = mx_sim(p, b, a, amt_b)
            v = {"address": p["address"], "dex": p["dex"], "type": p["type"], "a_to_b": str(o1) if o1 else None, "b_to_a": str(o2) if o2 else None, "view": f1 if o1 else None, "error": None if (o1 and o2) else (f1 if not o1 else f2)}
            row["venues"].append(v)
            if o1 and o2:
                ok.append((p["address"], o1 / amt_a, o2 / amt_b))
        if len(ok) >= 2:
            rt = max(x[1] * y[2] for x in ok for y in ok if x[0] != y[0])
            row.update(status="can", reason="池の契約の見る関数が、2 つ以上の池で両方向に出る量を返した", round_trip=round(rt, 6), gap=rt > 1)
        else:
            row.update(status="undetermined", reason="見る関数が答えた池が 2 つに届かない（関数の名前が分からない DEX か、池が止まっている）")
        rows.append(row)
    done = {tuple(r["pair"]) for r in rows}
    unex = [{"pair": list(k), "pools": len(v)} for k, v in cands if k not in done]
    tl = tally(rows)
    return {"at": now(), "chain": "multiversx", "venues": "同じ組の池が 2 つ以上（xExchange・OneDex・JEXchange・AshSwap v1/v2）",
            "pools_read": len(pools), "pools_by_source": {"api.multiversx.com/mex/pairs": len(mex), "aggregator.ashswap.io/pools": len(ash)},
            "pools_by_dex": dict(Counter(str(p["dex"]) for p in pools.values())), "pairs_count": len(g),
            "candidates": len(cands), "examined": len(rows), "can": tl["can"], "cannot": tl["cannot"], "undetermined": tl["undetermined"], "unexamined": len(unex),
            "gap_now": sum(1 for r in rows if r.get("gap")),
            "gap_note": "round_trip＝X の池で A→B の値 × Y の池で B→A の値（手数料込み）。1 を超えると往復でプラスの目安",
            "method": {"quote": "POST " + MX_GW[0] + "/vm-values/query で池の契約の見る関数を呼ぶ。試す順：" + "・".join(f"{f}({s})" for f, s in MX_VIEWS),
                       "size": f"残高の分かる池の小さいほうの {SIZE_DIV} 分の 1",
                       "limit": "列挙は xExchange の一覧と AshSwap の集約の一覧だけ（集約が載せていない池・DEX は入っていない）"},
            "evidence": [ev("conn_test", "https://api.multiversx.com/mex/pairs?size=1000", {"pairs": len(mex)}),
                         ev("conn_test", "https://aggregator.ashswap.io/pools", {"pools": len(ash)}),
                         ev("simulation", MX_GW[0] + "/vm-values/query（池ごとに両方向）", {"examined": len(rows)})],
            "pairs": rows, "unexamined_pairs": unex}


# ====================================================================== Hedera
HM = "https://mainnet.mirrornode.hedera.com"
HASHIO = "https://mainnet.hashio.io/api"
HD = {"v1_factory": 1062784, "v1_routers": [3045981, 1062787], "v2_quoter": 3949424,
      "heli_factory": 1262116}


def h_addr(num):
    return "0x" + ("%x" % int(num)).rjust(40, "0")


def h_id(s):
    s = str(s)
    return int(s, 16) if s.startswith("0x") else int(s.split(".")[-1])


def h_show(num):
    """0.0.N の形。CREATE2 で作られた契約（長い EVM アドレス）は 0x のまま。"""
    return f"0.0.{num}" if num < 2 ** 64 else h_addr(num)


def h_pad(n):
    return ("%x" % n).rjust(64, "0")


def h_call(to, data):
    """(返り値の 16 進, エラー)。ミラーノードの contracts/call、だめなら Hashio の eth_call。"""
    code, j = http("POST", HM + "/api/v1/contracts/call", json={"to": to, "data": data, "estimate": False, "block": "latest"}, tries=3)
    if isinstance(j, dict) and j.get("result"):
        return j["result"], None
    err = None
    if isinstance(j, dict) and j.get("_status"):
        m = j["_status"].get("messages") or [{}]
        err = (m[0].get("detail") or m[0].get("message") or "revert")[:80]
        if code == 400:
            return None, err
    code, j = http("POST", HASHIO, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": to, "data": data}, "latest"]}, tries=2)
    if isinstance(j, dict) and j.get("result") and j["result"] != "0x":
        return j["result"], None
    return None, err or (str((j or {}).get("error"))[:80] if isinstance(j, dict) else f"http {code}")


def h_word(hexs, i):
    h = hexs[2:]
    w = h[64 * i:64 * i + 64]
    return int(w, 16) if len(w) == 64 else None


def hedera():
    code, v1 = http("GET", "https://api.saucerswap.finance/pools", timeout=120)
    code2, v2 = http("GET", "https://api.saucerswap.finance/v2/pools", timeout=120)
    v1 = v1 if isinstance(v1, list) else []
    v2 = v2 if isinstance(v2, list) else []
    log("hedera v1", len(v1), "v2", len(v2))
    # 契約の確かめ（どれもチェーンを呼んだ結果）
    checks = {}
    r, e = h_call(h_addr(HD["v1_factory"]), "0x574f2ba3")
    checks["saucerswap_v1_factory_allPairsLength"] = h_word(r, 0) if r else e
    router = None
    for num in HD["v1_routers"]:
        r, e = h_call(h_addr(num), "0xc45a0155")            # factory()
        okf = bool(r) and h_word(r, 0) == HD["v1_factory"]
        checks[f"router_0.0.{num}_factory_matches"] = okf if r else e
        if okf and router is None:
            router = num
    # SaucerSwap v2 の Quoter：公開の接続先では呼べない（実測）。記録だけする
    path = h_addr(731861)[2:] + "000bb8" + h_addr(1456986)[2:]
    qd = "0xcdca1753" + h_pad(64) + h_pad(10 ** 6) + h_pad(43) + path.ljust(128, "0")
    qc, qj = http("POST", HM + "/api/v1/contracts/call", json={"to": h_addr(HD["v2_quoter"]), "data": qd, "estimate": False, "block": "latest"}, tries=1)
    hc, hj = http("POST", HASHIO, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": h_addr(HD["v2_quoter"]), "data": qd}, "latest"]}, tries=2)
    quoter_ok = isinstance(qj, dict) and bool(qj.get("result"))
    checks["v2_quoter_call"] = {"mirror_http": qc, "mirror": str(qj)[:160], "hashio": str((hj or {}).get("error") or (hj or {}).get("result"))[:200] if isinstance(hj, dict) else hc}
    # もう 1 つの v2 型の工場（HeliSwap と思われる ID）：組を全部読み、名前とルーターをチェーンで確かめる
    heli, heli_router, heli_name, heli_n = [], None, None, 0
    hf = HD["heli_factory"]
    r, e = h_call(h_addr(hf), "0x574f2ba3")
    heli_n = h_word(r, 0) if r else 0
    checks[f"factory_0.0.{hf}_allPairsLength"] = heli_n if r else e
    if heli_n:
        def hp(i):
            r, _ = h_call(h_addr(hf), "0x1e3dd18b" + h_pad(i))          # allPairs(i)
            if not r:
                return None
            pair = h_word(r, 0)
            t0, _ = h_call(h_addr(pair), "0x0dfe1681")
            t1, _ = h_call(h_addr(pair), "0xd21220a7")
            rs, _ = h_call(h_addr(pair), "0x0902f1ac")
            if not (t0 and t1 and rs):
                return None
            return {"dex": "factory_" + str(hf), "id": h_show(pair), "a": h_show(h_word(t0, 0)), "b": h_show(h_word(t1, 0)), "ra": h_word(rs, 0), "rb": h_word(rs, 1), "fee": 3000, "usd": 0.0}
        with ThreadPoolExecutor(4) as ex:
            heli = [x for x in ex.map(hp, range(heli_n)) if x]
        if heli:
            r, _ = h_call(h_addr(h_id(heli[0]["id"])), "0x06fdde03")     # name()
            try:
                heli_name = bytes.fromhex(r[2:])[64:64 + h_word(r, 1)].decode("utf-8", "replace") if r else None
            except Exception:  # noqa: BLE001
                heli_name = None
        for num in range(hf + 1, hf + 40):                               # 工場のすぐ後ろの ID から、factory() がこの工場を指すルーターを探す
            r, _ = h_call(h_addr(num), "0xc45a0155")
            if r and h_word(r, 0) == hf:
                heli_router = num
                break
        checks[f"factory_0.0.{hf}"] = {"pairs_read": len(heli), "pair_name": heli_name, "router_found": f"0.0.{heli_router}" if heli_router else None}
    heli_label = ("heliswap" if heli_name and "heli" in heli_name.lower() else "factory_" + str(hf))
    for p in heli:
        p["dex"] = heli_label
    pools = list(heli)
    usd_px = {}
    for p in v1:
        ra, rb = int(p.get("tokenReserveA") or 0), int(p.get("tokenReserveB") or 0)
        for t in (p["tokenA"], p["tokenB"]):
            usd_px[t["id"]] = ((t.get("priceUsd") or 0), t["decimals"])
        pools.append({"dex": "saucerswap_v1", "id": p["contractId"], "a": p["tokenA"]["id"], "b": p["tokenB"]["id"], "ra": ra, "rb": rb, "fee": 3000,
                      "usd": (ra / 10 ** p["tokenA"]["decimals"]) * (p["tokenA"].get("priceUsd") or 0) * 2})
    for p in v2:
        ra, rb = abs(int(p.get("amountA") or 0)), abs(int(p.get("amountB") or 0))
        pools.append({"dex": "saucerswap_v2", "id": p["contractId"], "a": p["tokenA"]["id"], "b": p["tokenB"]["id"], "ra": ra, "rb": rb, "fee": int(p.get("fee") or 0),
                      "liq": int(p.get("liquidity") or 0),
                      "usd": (ra / 10 ** p["tokenA"]["decimals"]) * (p["tokenA"].get("priceUsd") or 0) + (rb / 10 ** p["tokenB"]["decimals"]) * (p["tokenB"].get("priceUsd") or 0)})
    for p in heli:                                                       # 並べる目安の USD（SaucerSwap の API の値段。判定には使わない）
        if p["a"] in usd_px:
            p["usd"] = 2 * p["ra"] / 10 ** usd_px[p["a"]][1] * usd_px[p["a"]][0]
        elif p["b"] in usd_px:
            p["usd"] = 2 * p["rb"] / 10 ** usd_px[p["b"]][1] * usd_px[p["b"]][0]
    live = [p for p in pools if (p["ra"] > 0 and p["rb"] > 0) or p.get("liq", 0) > 0]
    g = defaultdict(list)
    for p in live:
        g[tuple(sorted((p["a"], p["b"]), key=h_id))].append(p)
    cands = [(k, sorted(v, key=lambda p: -p["usd"])) for k, v in g.items() if len(v) >= 2]
    cands.sort(key=lambda kv: -kv[1][1]["usd"])
    log("hedera 候補", len(cands), checks)

    def v2_state(p):
        num = h_id(p["id"])
        s0, _ = h_call(h_addr(num), "0x3850c7bd")
        lq, _ = h_call(h_addr(num), "0x1a686502")
        sp, _ = h_call(h_addr(num), "0xd0c93a7c")
        t0, _ = h_call(h_addr(num), "0x0dfe1681")
        if not (s0 and lq and sp and t0):
            return None
        tick = h_word(s0, 1)
        tick = tick - 2 ** 256 if tick >= 2 ** 255 else tick
        return {"sqrt": h_word(s0, 0), "tick": tick, "L": h_word(lq, 0), "spacing": h_word(sp, 0), "t0": h_word(t0, 0)}

    def v2_est(st, fee, tin, amt):
        """今の刻みの帯（tickSpacing の 1 区切り）の中だけで swap したときの出る量（Uniswap v3 の式）。(出る量, 帯の中で使えた割合)"""
        if not st or not st["L"]:
            return 0.0, 0.0
        q, L, sq, s = 2.0 ** 96, float(st["L"]), float(st["sqrt"]), st["spacing"]
        lower = (st["tick"] // s) * s
        sa, sb = 1.0001 ** (lower / 2) * q, 1.0001 ** ((lower + s) / 2) * q
        ain = amt * (1 - fee / 1e6)
        if h_id(tin) == st["t0"]:
            used = min(ain, max(0.0, L * q * (sq - sa) / (sq * sa)))
            new = L * q * sq / (L * q + used * sq)
            return L * (sq - new) / q, used / ain
        used = min(ain, max(0.0, L * (sb - sq) / q))
        new = sq + used * q / L
        return L * q * (new - sq) / (new * sq), used / ain

    def quote(p, tin, tout, amt):
        rt = router if p["dex"] == "saucerswap_v1" else heli_router
        if not rt:
            return None, "ルーターを確かめられなかった"
        r, e = h_call(h_addr(rt), "0xd06ca61f" + h_pad(amt) + h_pad(64) + h_pad(2) + h_pad(h_id(tin)) + h_pad(h_id(tout)))
        return (h_word(r, 3), None) if r else (None, e or "返らない")

    def one(kv):
        (a, b), pl = kv
        if left() < 30:
            return None
        ref = next((p for p in pl if p["dex"] != "saucerswap_v2" and p["ra"] > 0), None) or pl[-1]
        res = {ref["a"]: ref["ra"], ref["b"]: ref["rb"]}
        amt_a, amt_b = max(1, res[a] // SIZE_DIV), max(1, res[b] // SIZE_DIV)
        row = {"pair": [a, b], "size": [str(amt_a), str(amt_b)], "venues": []}
        ok, est_ok, conn_err = [], 0, False
        for p in pl[:6]:
            if p["dex"] == "saucerswap_v2":
                st = v2_state(p)
                o1, f1 = v2_est(st, p["fee"], a, amt_a)
                o2, f2 = v2_est(st, p["fee"], b, amt_b)
                row["venues"].append({"dex": p["dex"], "pool": p["id"], "fee": p["fee"], "usd": round(p["usd"], 2), "method": "formula_in_tick_band（Quoter は呼べない）",
                                      "a_to_b_est": o1, "b_to_a_est": o2, "in_band_fraction": [round(f1, 4), round(f2, 4)], "state": st})
                if o1 >= 1 and o2 >= 1:
                    est_ok += 1
                continue
            o1, e1 = quote(p, a, b, amt_a)
            o2, e2 = quote(p, b, a, amt_b)
            row["venues"].append({"dex": p["dex"], "pool": p["id"], "fee": p["fee"], "usd": round(p["usd"], 2), "method": "router.getAmountsOut",
                                  "a_to_b": str(o1) if o1 is not None else None, "b_to_a": str(o2) if o2 is not None else None, "error": e1 or e2})
            if o1 and o2:
                ok.append((p["id"], o1 / amt_a, o2 / amt_b))
            elif (e1 or e2) and "REVERT" not in str(e1 or e2).upper():
                conn_err = True
        row["v2_formula_positive"] = est_ok
        if len(ok) >= 2:
            rt = max(x[1] * y[2] for x in ok for y in ok if x[0] != y[0])
            row.update(status="can", reason="ルーターの getAmountsOut が、2 つの DEX の池で両方向に出る量を返した", round_trip=round(rt, 6), gap=rt > 1)
        elif len(ok) + est_ok >= 2:
            row.update(status="undetermined", reason="2 つめの売り場が SaucerSwap v2 で、その Quoter が公開の接続先で呼べない（ミラーノードは 429、Hashio は blacklisted）。"
                                                     "池の状態（slot0・liquidity）と v3 の式では両方向に出る")
        elif conn_err:
            row.update(status="undetermined", reason="呼び出しが返らない池がある（接続か道具の都合）")
        else:
            row.update(status="cannot", reason="2 つめの池で出る量が無い（呼び出しの取り消し、または v2 の池の今の帯に流動性が無い）")
        return row
    with ThreadPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, cands) if r]
    done = {tuple(r["pair"]) for r in rows}
    unex = [{"pair": list(k), "pools": len(v)} for k, v in cands if k not in done]
    tl = tally(rows)
    return {"at": now(), "chain": "hedera", "venues": f"同じ組の池が 2 つ以上（SaucerSwap v1・SaucerSwap v2 の手数料の段・{heli_label}）",
            "pools_read": len(pools), "pools_by_dex": dict(Counter(p["dex"] for p in pools)), "pools_live": len(live),
            "candidates": len(cands), "examined": len(rows), "can": tl["can"], "cannot": tl["cannot"], "undetermined": tl["undetermined"], "unexamined": len(unex),
            "undetermined_but_v2_formula_positive": sum(1 for r in rows if r["status"] == "undetermined" and "式では両方向" in r["reason"]),
            "gap_now": sum(1 for r in rows if r.get("gap")),
            "gap_note": "round_trip＝X の池で A→B の値 × Y の池で B→A の値（手数料込み）。1 を超えると往復でプラスの目安",
            "contract_checks": checks, "v1_router_used": f"0.0.{router}" if router else None, "v2_quoter_callable": quoter_ok,
            "not_covered": "Pangolin（Hedera）は列挙していない（工場の ID を確かめられなかった）。SaucerSwap v1 の API に無い池（工場の allPairsLength との差）も入っていない",
            "method": {"v1": "ルーター getAmountsOut(amount,[a,b])（経路を 2 資産にするとその組の池 1 つ）",
                       "v2": f"QuoterV2 0.0.{HD['v2_quoter']} は公開の接続先で呼べないので、池の slot0・liquidity・tickSpacing を読み、今の帯の中だけの v3 の式で出る量を出した（can には数えない）",
                       "call": "POST " + HM + "/api/v1/contracts/call（鍵なしの eth_call）。だめなら " + HASHIO, "size": f"v2 型の池（無ければ小さいほうの池）の残高の {SIZE_DIV} 分の 1"},
            "evidence": [ev("conn_test", "https://api.saucerswap.finance/pools ・ /v2/pools", {"v1": len(v1), "v2": len(v2)}),
                         ev("onchain_state", HM + "/api/v1/contracts/call（factory.allPairsLength・allPairs・router.factory・pair.getReserves・pool.slot0）", checks),
                         ev("simulation", "ルーター getAmountsOut を池ごとに両方向（v2 は式）", {"examined": len(rows)}),
                         ev("official_spec", "https://docs.saucerswap.finance/developer/contract-deployments（契約の ID の出典。実行時に factory() で突き合わせ）")],
            "pairs": rows, "unexamined_pairs": unex}


# ====================================================================== ICP
# IC の canister への問い合わせ（query）。署名は要らない（匿名の送り主 0x04）。CBOR と Candid は要る分だけ自前で書く（外の道具を入れない）。
IC_API = "https://icp-api.io"
KONG = "2ipq2-uqaaa-aaaar-qailq-cai"


def ic_principal(t):
    import base64
    b = t.replace("-", "").upper()
    return base64.b32decode(b + "=" * ((8 - len(b) % 8) % 8))[4:]


def ic_ptext(b):
    import base64
    import struct
    import zlib
    t = base64.b32encode(struct.pack(">I", zlib.crc32(b)) + b).decode().lower().rstrip("=")
    return "-".join(t[i:i + 5] for i in range(0, len(t), 5))


def cb_head(major, n):
    if n < 24:
        return bytes([major << 5 | n])
    for sz, code in ((1, 24), (2, 25), (4, 26), (8, 27)):
        if n < 1 << (8 * sz):
            return bytes([major << 5 | code]) + n.to_bytes(sz, "big")
    raise ValueError(n)


def cb_enc(o):
    if isinstance(o, int):
        return cb_head(0, o)
    if isinstance(o, bytes):
        return cb_head(2, len(o)) + o
    if isinstance(o, str):
        e = o.encode()
        return cb_head(3, len(e)) + e
    if isinstance(o, dict):
        return cb_head(5, len(o)) + b"".join(cb_enc(k) + cb_enc(v) for k, v in o.items())
    raise ValueError(type(o))


def cb_dec(b, i=0):
    m, ai = b[i] >> 5, b[i] & 31
    i += 1
    n = None
    if ai < 24:
        n = ai
    elif ai < 28:
        sz = 1 << (ai - 24)
        n = int.from_bytes(b[i:i + sz], "big")
        i += sz
    if m == 0:
        return n, i
    if m == 1:
        return -1 - n, i
    if m == 2:
        return b[i:i + n], i + n
    if m == 3:
        return b[i:i + n].decode(), i + n
    if m == 4:
        out = []
        while (n is None and b[i] != 0xff) or (n is not None and len(out) < n):
            v, i = cb_dec(b, i)
            out.append(v)
        return out, i + (1 if n is None else 0)
    if m == 5:
        out = {}
        while (n is None and b[i] != 0xff) or (n is not None and len(out) < n):
            k, i = cb_dec(b, i)
            v, i = cb_dec(b, i)
            out[k] = v
        return out, i + (1 if n is None else 0)
    if m == 6:
        return cb_dec(b, i)
    return {20: False, 21: True, 22: None}.get(ai, n), i


def leb(n):
    out = b""
    while True:
        x = n & 0x7f
        n >>= 7
        out += bytes([x | (0x80 if n else 0)])
        if not n:
            return out


def rleb(b, i):
    n = s = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7f) << s
        s += 7
        if not x & 0x80:
            return n, i


def rsleb(b, i):
    n = s = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7f) << s
        s += 7
        if not x & 0x80:
            return (n - (1 << s) if x & 0x40 else n), i


def cd_hash(name):
    h = 0
    for c in name.encode():
        h = (h * 223 + c) % 2 ** 32
    return h


def cd_decode(b):
    """Candid の返り値を読む（項目の名前はハッシュの数のまま。variant は {"_v": ハッシュ, "_": 値}）。"""
    import struct
    if b[:4] != b"DIDL":
        raise ValueError("DIDL でない")
    i = 4
    n, i = rleb(b, i)
    tt = []
    for _ in range(n):
        t, i = rsleb(b, i)
        if t in (-18, -19):
            x, i = rsleb(b, i)
            tt.append((t, x))
        elif t in (-20, -21):
            k, i = rleb(b, i)
            fs = []
            for _ in range(k):
                h, i = rleb(b, i)
                ft, i = rsleb(b, i)
                fs.append((h, ft))
            tt.append((t, fs))
        else:
            raise ValueError(f"読めない型 {t}")
    n, i = rleb(b, i)
    ts = []
    for _ in range(n):
        t, i = rsleb(b, i)
        ts.append(t)

    def val(t, i):
        if t >= 0:
            k, x = tt[t]
            if k == -18:
                f = b[i]
                i += 1
                return val(x, i) if f else (None, i)
            if k == -19:
                c, i = rleb(b, i)
                out = []
                for _ in range(c):
                    v, i = val(x, i)
                    out.append(v)
                return out, i
            if k == -20:
                out = {}
                for h, ft in x:
                    v, i = val(ft, i)
                    out[h] = v
                return out, i
            idx, i = rleb(b, i)
            h, ft = x[idx]
            v, i = val(ft, i)
            return {"_v": h, "_": v}, i
        if t in (-1, -16):
            return None, i
        if t == -2:
            return bool(b[i]), i + 1
        if t == -3:
            return rleb(b, i)
        if t == -4:
            return rsleb(b, i)
        if t in (-5, -6, -7, -8):
            sz = 1 << (-5 - t)
            return int.from_bytes(b[i:i + sz], "little"), i + sz
        if t in (-9, -10, -11, -12):
            sz = 1 << (-9 - t)
            return int.from_bytes(b[i:i + sz], "little", signed=True), i + sz
        if t == -13:
            return struct.unpack("<f", b[i:i + 4])[0], i + 4
        if t == -14:
            return struct.unpack("<d", b[i:i + 8])[0], i + 8
        if t == -15:
            ln, i = rleb(b, i)
            return b[i:i + ln].decode("utf-8", "replace"), i + ln
        if t == -24:
            i += 1
            ln, i = rleb(b, i)
            return ic_ptext(b[i:i + ln]), i + ln
        raise ValueError(f"読めない型 {t}")
    out = []
    for t in ts:
        v, i = val(t, i)
        out.append(v)
    return out


def ic_query(cid, method, arg):
    """(Candid を読んだ値, エラー)。"""
    body = cb_enc({"content": {"request_type": "query", "canister_id": ic_principal(cid), "method_name": method, "arg": arg,
                               "sender": b"\x04", "ingress_expiry": int((time.time() + 240) * 1e9)}})
    err = None
    for k in range(4):
        try:
            r = sess().post(f"{IC_API}/api/v2/canister/{cid}/query", data=body, headers={**UA, "Content-Type": "application/cbor"}, timeout=30)
            if r.status_code != 200:
                err = f"http {r.status_code}"
                time.sleep(1 + k)
                continue
            j, _ = cb_dec(r.content)
            if j.get("status") == "replied":
                return cd_decode(j["reply"]["arg"]), None
            return None, f"{j.get('status')}: {str(j.get('reject_message'))[:100]}"
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {str(e)[:80]}"
            _tl.s = requests.Session()
            time.sleep(1 + k)
    return None, err


def icpswap_quote(pool, amount, zero_for_one):
    """ICPSwap の池の quote（record { amountIn: text; zeroForOne: bool; amountOutMinimum: text }）→ (出る量, エラー)。"""
    fs = sorted([(cd_hash("amountIn"), 0x71, leb(len(str(amount))) + str(amount).encode()), (cd_hash("zeroForOne"), 0x7e, bytes([1 if zero_for_one else 0])),
                 (cd_hash("amountOutMinimum"), 0x71, leb(1) + b"0")])
    arg = b"DIDL" + leb(1) + bytes([0x6c]) + leb(3) + b"".join(leb(h) + bytes([t]) for h, t, _ in fs) + leb(1) + leb(0) + b"".join(v for _, _, v in fs)
    v, err = ic_query(pool, "quote", arg)
    if v is None:
        return None, err
    r = v[0]
    if r["_v"] == cd_hash("ok"):
        return int(r["_"]), None
    inner = r["_"]
    return None, str(inner.get("_") if isinstance(inner, dict) else inner)[:80]


def icp():
    code, j = http("GET", "https://api.icpswap.com/info/pool/all", timeout=120)
    pl = (j or {}).get("data") if isinstance(j, dict) else None
    pl = pl or []
    g = defaultdict(list)
    for p in pl:
        g[tuple(sorted((p["token0LedgerId"], p["token1LedgerId"])))].append(p)
    same = [(k, v) for k, v in g.items() if len(v) >= 2]
    # もう 1 つの DEX：KongSwap の canister に池の一覧を聞く（pools : (opt text)）
    kong_code, _ = http("GET", "https://api.kongswap.io/api/pools", tries=1)
    kv, kerr = ic_query(KONG, "pools", b"DIDL" + leb(1) + bytes([0x6e, 0x71]) + leb(1) + leb(0) + b"\x00")
    kong_pools = None
    if kv is not None:
        inner = kv[0].get("_") if isinstance(kv[0], dict) else None
        kong_pools = len(inner) if isinstance(inner, list) else (len(inner.get(cd_hash("pools"), [])) if isinstance(inner, dict) else None)
    log("icp ICPSwap", len(pl), "同じ組に 2 つ以上", len(same), "KongSwap の池", kong_pools, kerr)

    # ICPSwap の池が動いているかの確かめ（売り場 1 つだけの試算。アビトラの判定ではない）。量は最小単位で 100 万（桁の情報が一覧に無いため）
    def one(p):
        if left() < 20:
            return None
        o1, e1 = icpswap_quote(p["poolId"], 10 ** 6, True)
        o2, e2 = icpswap_quote(p["poolId"], 10 ** 6, False)
        st = "quote_both" if (o1 and o2) else ("quote_one_side" if (o1 or o2) else "no_quote")
        return {"pool": p["poolId"], "pair": [p["token0LedgerId"], p["token1LedgerId"]], "symbols": [p.get("token0Symbol"), p.get("token1Symbol")], "fee": p.get("poolFee"),
                "tvl_usd_reported": p.get("tvlUSD"), "quote_0_to_1": str(o1) if o1 is not None else None, "quote_1_to_0": str(o2) if o2 is not None else None,
                "probe": st, "error": e1 or e2, "status": "not_candidate", "reason": "同じ組の 2 つめの売り場が見つからない"}
    order = sorted(pl, key=lambda p: -float(p.get("tvlUSD") or 0))
    with ThreadPoolExecutor(8) as ex:
        probes = [r for r in ex.map(one, order) if r]
    pc = Counter(r["probe"] for r in probes)
    errs = Counter(str(r["error"]) for r in probes if r["error"])
    rows = [{"pair": list(k), "pools": [p["poolId"] for p in v], "status": "undetermined", "reason": "ICPSwap の同じ組の 2 つの池（未試算）"} for k, v in same]
    return {"at": now(), "chain": "icp", "venues": "ICPSwap の池。2 つめの売り場（KongSwap）は canister が池を 0 個と答えた",
            "pools_read": len(pl), "pairs_count": len(g), "candidates": len(same), "examined": 0, "can": 0, "cannot": 0, "undetermined": len(same), "unexamined": 0,
            "kongswap": {"api_http": kong_code, "canister": KONG, "pools_query_result": kong_pools, "pools_query_error": kerr},
            "icpswap_liveness": {"probed": len(probes), "not_probed": len(pl) - len(probes), "quote_both_directions": pc.get("quote_both", 0), "quote_one_direction": pc.get("quote_one_side", 0),
                                 "no_quote": pc.get("no_quote", 0), "errors": dict(errs.most_common(8)),
                                 "note": "池の canister の quote を両方向に呼んだ結果（量は最小単位で 100 万）。アビトラの判定ではなく、池が swap を受けるかの確かめ"},
            "not_reached": "ICP は「同じ組に 2 つの売り場」を作れなかった：ICPSwap は 1 組 1 池、KongSwap の canister は池 0 個、API（api.kongswap.io）は DNS が無い。"
                           "Sonic・ICDex・ICPEx・Neutrinite は一覧の読み口をまだ確かめていない（canister の Candid を調べる必要がある）",
            "method": {"query": f"POST {IC_API}/api/v2/canister/<id>/query（CBOR。匿名・署名なし）。引数と返り値は Candid", "icpswap": "池の canister の quote(record {amountIn; zeroForOne; amountOutMinimum})"},
            "evidence": [ev("conn_test", "https://api.icpswap.com/info/pool/all", {"pools": len(pl)}),
                         ev("onchain_state", f"{IC_API}/api/v2/canister/{KONG}/query pools", {"pools": kong_pools, "error": kerr}),
                         ev("simulation", "ICPSwap の池の canister の quote（両方向）", dict(pc)),
                         ev("conn_test", "https://api.kongswap.io/api/pools", {"http": kong_code})],
            "pairs": rows, "pools_probe": probes}


CHAINS = {"xrpl_scan": xrpl_scan, "stellar": stellar, "xrpl": xrpl, "algorand": algorand, "multiversx": multiversx, "hedera": hedera, "icp": icp}


def main():
    want = [a for a in sys.argv[1:] if a in CHAINS] or [c for c in CHAINS if c != "xrpl_scan"]

    def run(name):
        try:
            sec = CHAINS[name]()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            sec = {"at": now(), "chain": name, "error": f"{type(e).__name__}: {str(e)[:200]}", "examined": 0, "can": 0, "cannot": 0, "undetermined": 0}
        put(name, sec)
        log(name, "終わり", {k: sec.get(k) for k in ("pools_read", "amm_read", "candidates", "examined", "can", "cannot", "undetermined", "unexamined", "gap_now", "error")})
    with ThreadPoolExecutor(len(want)) as ex:
        list(ex.map(run, want))
    log("全部終わり", round(time.time() - T0), "秒")


if __name__ == "__main__":
    main()
