"""取引所（CEX・板のある取引の場）の読み口を広げる。読むだけ。鍵なし・注文なし・口座なし。公開の相場データだけ。

やること:
  1) ccxt で fetch_tickers が読めなかった 14 取引所を、別の読み方（銘柄ごとの fetch_ticker / fetch_order_book、必要な引数）で読む。
     接続テストで落ちた 16 取引所は、理由を書き、公開の読み口だけもう一度ためす。
  2) ccxt に無い取引の場：その場自身の公開 REST（よくある道：Binance 型・CoinGecko 規格の /tickers・CoinMarketCap 規格の /summary）をためす。
     だめなら CoinGecko の /exchanges/{id}/tickers（まとめサイト経由＝「registry 級」。直接の接続ではない、と札を付ける）。
  3) 銘柄の名前をそろえ（BASE/QUOTE、無期限は :PERP を付けて別に数える）、2 つ以上の場で買い・売りの両方の気配がある銘柄を数える。
     取引所には注文の試算が無いので、この段は「気配を確かめた（quote_confirmed）」であり「試算した（simulated）」ではない。

使い方（coverage/ から）:  python cex_more.py            … 全部（35 分以内）
                           python cex_more.py probe <url>  … 1 つの場の直接の読み口だけためす
"""
import ipaddress
import re
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

from common import ev, load, now, save

T0 = time.time()
BUDGET = 33 * 60                 # 全体の持ち時間（秒）。超えたら残りは unexamined として残す
UA = {"User-Agent": "coverage-audit/1.0", "Accept": "application/json"}
MAX_BODY = 8_000_000

FAILED14 = ["bit2c", "bitbank", "bitflyer", "bitso", "btcmarkets", "coincheck", "dydx", "grvt", "hibachi",
            "independentreserve", "paymium", "zaif", "coinbaseinternational", "deribit"]
PER_SYMBOL_CAP = 400             # 1 取引所で銘柄ごとに読む数の上限（超えた分は unexamined に数える）
PREDICTION = ("kalshi", "polymarket", "predict", "limitless", "myriad", "opinion")   # 予測市場は対象外

QUOTES = ["USDT", "USDC", "FDUSD", "TUSD", "BUSD", "USDE", "USD1", "DAI", "USDD", "PYUSD", "EURC", "EURT", "USD", "EUR", "GBP", "JPY", "KRW",
          "TRY", "BRL", "AUD", "CAD", "CHF", "INR", "IDR", "THB", "VND", "RUB", "UAH", "NGN", "ZAR", "MXN", "ARS", "PLN", "SGD", "HKD", "PHP",
          "AED", "KZT", "BTC", "ETH", "BNB", "SOL", "TRX", "XRP"]
BID_KEYS = ["bid", "bidprice", "bid_price", "highest_bid", "highestbid", "best_bid", "bestbid", "bid1", "bidpx", "bestbidprice", "best_bid_price", "buy", "buyprice", "buy_price", "buy_one"]
ASK_KEYS = ["ask", "askprice", "ask_price", "lowest_ask", "lowestask", "best_ask", "bestask", "ask1", "askpx", "bestaskprice", "best_ask_price", "sell", "sellprice", "sell_price", "sell_one"]
BASE_KEYS = ["base_currency", "base", "basecurrency", "base_asset", "baseasset", "base_symbol", "base_coin", "basecoin", "base_currency_symbol"]
QUOTE_KEYS = ["target_currency", "quote_currency", "quote", "target", "quoteasset", "quote_asset", "quotecurrency", "quote_symbol", "quote_coin", "quotecoin", "target_currency_symbol"]
SYM_KEYS = ["ticker_id", "symbol", "trading_pairs", "trading_pair", "pair", "market", "instrument", "instrument_name", "instrument_id", "market_id", "name", "id", "s", "currency_pair", "product_id"]

# 現物の道（先に来るものほど型がはっきりしている）
SPOT_PATHS = [
    "/api/v3/ticker/bookTicker", "/api/coingecko/tickers", "/api/v1/cmc/summary", "/api/v1/tickers", "/api/v1/ticker/bookTicker", "/openapi/quote/v1/ticker/bookTicker",
    "/quote/v1/ticker/bookTicker", "/api/v1/market/bookTickers", "/api/v3/ticker/24hr", "/api/v1/ticker/24hr", "/api/v1/coingecko/tickers", "/api/v2/coingecko/tickers", "/coingecko/tickers", "/cg/tickers", "/api/cg/tickers",
    "/api/v1/cg/tickers", "/public/coingecko/tickers", "/api/v1/public/coingecko/tickers", "/api/public/coingecko/tickers", "/v1/coingecko/tickers",
    "/api/cmc/summary", "/cmc/summary", "/spot/v1/cmc/summary", "/api/v1/summary", "/api/summary", "/public/summary",
    "/api/v1/public/summary", "/v1/cmc/summary", "/api/cmc/ticker",
    "/api/v2/tickers", "/api/v2/market/tickers", "/api/v1/market/tickers", "/api/tickers", "/tickers", "/api/v1/public/tickers",
    "/api/v2/public/tickers", "/public/tickers", "/api/v4/public/ticker", "/api/v1/ticker", "/api/ticker", "/v1/tickers", "/v2/tickers",
    "/open/api/get_allticker", "/api/v1/market/ticker", "/markets/tickers", "/api/v2/public/ticker", "/api/v1/public/ticker",
]
# 先物・無期限の道
PERP_PATHS = [
    "/fapi/v1/ticker/bookTicker", "/api/coingecko/contracts", "/quote/v1/contract/ticker/bookTicker", "/fapi/v1/ticker/24hr", "/api/v1/coingecko/contracts", "/api/v2/coingecko/contracts",
    "/coingecko/contracts", "/cg/contracts", "/api/cg/contracts", "/api/v1/cg/contracts", "/futures/api/coingecko/contracts", "/api/v1/contracts",
    "/contracts", "/api/v1/futures/coingecko/contracts", "/api/v1/futures/tickers", "/api/v1/contract/tickers", "/api/v1/public/contracts",
    "/openapi/quote/v1/contract/ticker/bookTicker", "/api/v1/derivatives/tickers", "/api/v1/perpetual/tickers", "/fapi/v1/contracts",
    "/api/cmc/contracts", "/api/v1/cmc/contracts", "/api/v3/ticker/bookTicker", "/api/v1/tickers", "/api/v1/ticker/24hr",
]


def left():
    return BUDGET - (time.time() - T0)


def fnum(x):
    try:
        v = float(x)
        return v if v == v else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def split_symbol(s):
    """'BTC_USDT'・'BTC-USDT'・'BTC/USDT'・'BTCUSDT' を (BASE, QUOTE, 無期限か) に分ける。分けられなければ None。"""
    s = str(s).upper().strip()
    perp = False
    for tag in ("-PERPETUAL", "_PERPETUAL", "-PERP", "_PERP", "PERP", "-SWAP-", "_SWAP_", "-SWAP", "_SWAP", "_UMCBL", "_DMCBL"):
        if tag in s:
            perp = True
            s = s.replace(tag, "-" if tag in ("-SWAP-", "_SWAP_") else "")
    parts = [p for p in re.split(r"[-_/:| ]+", s) if p]
    if len(parts) >= 2:
        return parts[0], parts[1], perp
    if len(parts) == 1:
        for q in QUOTES:
            if parts[0].endswith(q) and len(parts[0]) > len(q):
                return parts[0][:-len(q)], q, perp
    return None


OKSYM = re.compile(r"^[A-Z0-9.$@+]{1,24}$")


def row_quote(row, key=None, force_perp=False):
    """1 行から (そろえた銘柄名 or None, bid, ask) を取る。"""
    low = {str(k).lower(): v for k, v in row.items()}
    bid = next((fnum(low[k]) for k in BID_KEYS if k in low and not isinstance(low[k], (dict, list))), 0.0)
    ask = next((fnum(low[k]) for k in ASK_KEYS if k in low and not isinstance(low[k], (dict, list))), 0.0)
    b = next((low[k] for k in BASE_KEYS if isinstance(low.get(k), str) and low[k]), None)
    q = next((low[k] for k in QUOTE_KEYS if isinstance(low.get(k), str) and low[k]), None)
    raw = next((low[k] for k in SYM_KEYS if isinstance(low.get(k), str) and low[k]), None) or key
    perp = force_perp
    ptype = " ".join(str(low.get(k, "")) for k in ("product_type", "contract_type", "type")).lower()
    if "perp" in ptype or "swap" in ptype:
        perp = True
    if b and q:
        b, q = b.upper(), q.upper()
        if raw and any(t in str(raw).upper() for t in ("PERP", "SWAP")):
            perp = True
    elif raw:
        sp = split_symbol(raw)
        if not sp:
            return None, raw, bid, ask
        b, q, p2 = sp
        perp = perp or p2
    else:
        return None, None, bid, ask
    if not (OKSYM.match(b) and OKSYM.match(q)):
        return None, raw, bid, ask
    return f"{b}/{q}" + (":PERP" if perp else ""), raw, bid, ask


def collections_in(obj, depth=0):
    """応答の中の「行の集まり」（辞書のリスト、または銘柄名→辞書）を全部出す。"""
    if depth > 3:
        return
    if isinstance(obj, list):
        if obj and sum(isinstance(x, dict) for x in obj[:20]) >= max(1, len(obj[:20]) // 2):
            yield [(None, x) for x in obj if isinstance(x, dict)]
    elif isinstance(obj, dict):
        vals = list(obj.values())
        if len(vals) >= 1 and sum(isinstance(x, dict) for x in vals[:20]) >= max(1, len(vals[:20]) * 2 // 3):
            yield [(k, x) for k, x in obj.items() if isinstance(x, dict)]
        for v in vals[:40]:
            if isinstance(v, (list, dict)):
                yield from collections_in(v, depth + 1)


def parse_quotes(obj, force_perp=False):
    """応答から気配を読む。いちばん多く両側の気配が読めた集まりを採る。"""
    best = None
    for rows in collections_in(obj):
        rows = rows[:20000]
        syms, two, crossed, named = set(), 0, 0, 0
        for key, row in rows:
            sym, raw, bid, ask = row_quote(row, key, force_perp)
            if raw is None and sym is None:
                continue
            named += 1
            if bid > 0 and ask > 0:
                if bid <= ask * 1.02:
                    two += 1
                    if sym:
                        syms.add(sym)
                else:
                    crossed += 1
        r = {"markets_read": named, "two_sided": two, "crossed": crossed, "symbols": sorted(syms)}
        if two and (best is None or two > best["two_sided"]):
            best = r
    return best


def reg_domain(host):
    p = host.split(".")
    if len(p) >= 3 and len(p[-1]) == 2 and p[-2] in ("co", "com", "net", "org", "ac", "gov"):
        return ".".join(p[-3:])
    return ".".join(p[-2:])


def resolves(host):
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        for i in infos:
            ip = ipaddress.ip_address(i[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False               # 内側のアドレスへは行かない
        return bool(infos)
    except Exception:  # noqa: BLE001
        return False


def get(url):
    """(状態の札, JSON or None)。本文は MAX_BODY まで。"""
    try:
        with requests.get(url, headers=UA, timeout=(4, 9), stream=True, allow_redirects=True) as r:
            ct = (r.headers.get("content-type") or "").lower()
            if r.status_code in (403, 503) and (r.headers.get("cf-mitigated") or "cloudflare" in (r.headers.get("server") or "").lower() and "html" in ct):
                return "bot_protection", None
            if r.status_code == 451:
                return "geo_block", None
            if r.status_code == 401:
                return "needs_key", None
            if r.status_code == 429:
                return "rate_limited", None
            if r.status_code == 403:
                return "forbidden", None
            if r.status_code != 200:
                return f"http_{r.status_code}", None
            if "html" in ct or "javascript" in ct or "image" in ct:
                return "not_json", None
            body = b""
            for chunk in r.iter_content(65536):
                body += chunk
                if len(body) > MAX_BODY:
                    return "too_big", None
            s = body.lstrip()[:1]
            if s not in (b"{", b"["):
                return "not_json", None
            import json
            return "json", json.loads(body)
    except requests.exceptions.Timeout:
        return "timeout", None
    except requests.exceptions.ConnectionError:
        return "conn_error", None
    except Exception as e:  # noqa: BLE001
        return f"error_{type(e).__name__}", None


def probe_direct(url, kind, cap_s=80):
    """その場自身の公開 REST をためす。見つかれば読み口の URL と気配。"""
    t0 = time.time()
    o = {"direct_ok": False, "tried": 0, "hosts": [], "statuses": {}}
    try:
        host = (urlparse(url if "//" in url else "https://" + url).hostname or "").lower()
    except Exception:  # noqa: BLE001
        host = ""
    if not host:
        o["reason"] = "no_url"
        return o
    rd = reg_domain(host)
    cands = ["api." + rd, host, rd, "openapi." + rd] + (["fapi." + rd] if kind == "derivatives" else [])
    hosts = []
    for h in cands:
        if h not in hosts and resolves(h):
            hosts.append(h)
    o["hosts"] = hosts
    if not hosts:
        o["reason"] = "host_unreachable"
        return o
    paths = PERP_PATHS if kind == "derivatives" else SPOT_PATHS
    force_perp = kind == "derivatives"
    for i, h in enumerate(hosts):
        bad = 0
        for p in paths:
            if left() < 60:
                o["reason"] = "time_cap"
                return finish(o)
            if time.time() - t0 > cap_s * (i + 1) / len(hosts):     # 持ち時間は接続先ごとに等分（遅い 1 つで使い切らない）
                o["paths_skipped"] = o.get("paths_skipped", 0) + 1
                continue
            time.sleep(0.15)
            u = f"https://{h}{p}"
            st, js = get(u)
            o["tried"] += 1
            o["statuses"][st] = o["statuses"].get(st, 0) + 1
            if st == "json":
                bad = 0
                q = parse_quotes(js, force_perp)
                if q and q["two_sided"] >= 1:
                    o.update(direct_ok=True, method=u, **q)
                    return o
            elif st in ("bot_protection", "geo_block", "rate_limited", "conn_error", "timeout", "forbidden", "needs_key"):
                bad += 1
                if bad >= 3 or st == "rate_limited":          # 同じ断りが 3 回続いたら、その接続先はやめる（押し通らない）
                    break
            else:
                bad = 0
    return finish(o)


def finish(o):
    s = o["statuses"]
    if o.get("reason"):
        return o
    for k in ("bot_protection", "geo_block", "needs_key", "rate_limited", "forbidden"):
        if s.get(k):
            o["reason"] = k
            return o
    if s and all(k in ("conn_error", "timeout") for k in s):
        o["reason"] = "host_unreachable"
    else:
        o["reason"] = "no_public_api_found"      # ためした道には無かった（別の道にある可能性は残る）
    return o


# ---------- ccxt ----------

def norm_ccxt(m):
    if m.get("spot"):
        return f"{m['base']}/{m['quote']}"
    if m.get("swap"):
        return f"{m['base']}/{m['quote']}:PERP"
    return m["symbol"]                 # 期日のある先物・オプションは ccxt の名前のまま（場をまたいでそろえない）


def two_sided(t):
    return bool(t) and fnum(t.get("bid")) > 0 and fnum(t.get("ask")) > 0


def ccxt_tickers(cid):
    """fetch_tickers で読む（run_cex と同じ読み方。場ごとの銘柄の一覧を残すために読み直す）。"""
    import ccxt
    o = {"ccxt_id": cid, "method": "ccxt.fetch_tickers", "checked_at": now()}
    try:
        ex = getattr(ccxt, cid)({"enableRateLimit": True, "timeout": 25000})
        mk = ex.load_markets()
        o["markets"] = len(mk)
        o["liquidation_methods"] = sorted(k for k in ex.has if "iquidat" in k)
        tk = ex.fetch_tickers()
        o["markets_read"] = len(tk)
        o["symbols"] = sorted({norm_ccxt(mk[s]) for s, t in tk.items() if s in mk and two_sided(t)})
        o["state"] = "tickers_read"
    except Exception as e:  # noqa: BLE001
        o["state"], o["error"] = "failed", f"{type(e).__name__}: {str(e)[:160]}"
    return o


def ccxt_per_symbol(cid, only_types=None):
    """全銘柄の API が無い取引所：銘柄ごとに fetch_ticker、気配が無ければ fetch_order_book。回数制限は ccxt の enableRateLimit に任せる。"""
    import ccxt
    o = {"ccxt_id": cid, "checked_at": now(), "symbols": [], "markets_read": 0, "errors": 0}
    try:
        ex = getattr(ccxt, cid)({"enableRateLimit": True, "timeout": 20000})
        mk = ex.load_markets()
        o["markets"] = len(mk)
        o["liquidation_methods"] = sorted(k for k in ex.has if "iquidat" in k)
        if cid == "deribit":
            o["method"] = "ccxt.fetch_tickers(params={'code': 通貨})"
            syms, read, codes = set(), 0, {}
            for code in sorted({m.get("settle") or m.get("quote") for m in mk.values()} | {"BTC", "ETH", "USDC", "USDT", "EURR"}):
                if not code:
                    continue
                try:
                    tk = ex.fetch_tickers(params={"code": code})
                    read += len(tk)
                    codes[code] = len(tk)
                    syms |= {norm_ccxt(mk[s]) for s, t in tk.items() if s in mk and two_sided(t)}
                except Exception as e:  # noqa: BLE001
                    codes[code] = f"{type(e).__name__}: {str(e)[:80]}"
            o.update(markets_read=read, symbols=sorted(syms), per_code=codes, state="read" if read else "failed")
            return o
        if cid == "coinbaseinternational":
            o["method"] = "ccxt.fetch_tickers(symbols=全銘柄)"
            tk = ex.fetch_tickers(list(mk))
            o.update(markets_read=len(tk), symbols=sorted({norm_ccxt(mk[s]) for s, t in tk.items() if s in mk and two_sided(t)}), state="read")
            return o
        todo = [s for s, m in mk.items() if m.get("active") is not False and (not only_types or m.get("type") in only_types)]
        o["skipped_by_type"] = len(mk) - len([s for s, m in mk.items() if not only_types or m.get("type") in only_types])
        o["method"] = "ccxt.fetch_ticker / fetch_order_book（銘柄ごと）"
        o["candidates"] = len(todo)
        todo = todo[:PER_SYMBOL_CAP]
        syms, used, last_err = set(), {"ticker": 0, "order_book": 0}, None
        done = 0
        for s in todo:
            if left() < 90:
                break
            done += 1
            ok = False
            try:
                if ex.has.get("fetchTicker"):
                    t = ex.fetch_ticker(s)
                    o["markets_read"] += 1
                    ok = two_sided(t)
                    used["ticker"] += 1
                if not ok and ex.has.get("fetchOrderBook"):
                    ob = ex.fetch_order_book(s)
                    if not ex.has.get("fetchTicker"):
                        o["markets_read"] += 1
                    used["order_book"] += 1
                    ok = bool(ob.get("bids")) and bool(ob.get("asks")) and fnum(ob["bids"][0][0]) > 0 and fnum(ob["asks"][0][0]) > 0
            except Exception as e:  # noqa: BLE001
                o["errors"] += 1
                last_err = f"{type(e).__name__}: {str(e)[:120]}"
                if o["errors"] >= 15 and not syms:
                    break
            if ok:
                syms.add(norm_ccxt(mk[s]))
        o.update(symbols=sorted(syms), examined=done, unexamined=o["candidates"] - done, calls=used, state="read" if o["markets_read"] else "failed")
        if last_err:
            o["last_error"] = last_err
    except Exception as e:  # noqa: BLE001
        o["state"], o["error"] = "failed", f"{type(e).__name__}: {str(e)[:160]}"
    return o


def why(err):
    e = (err or "").lower()
    if "requires \"apikey\"" in e or "requires \"secret\"" in e or "authentication" in e or "oauth" in e:
        return "needs_key"
    if "403" in e and ("<!doctype" in e or "<html" in e or "just a moment" in e):
        return "bot_protection_or_geo_block（403 と HTML の画面。通ろうとしない）"
    if "451" in e or "restricted location" in e or "unavailable in your" in e:
        return "geo_block"
    if "404" in e:
        return "endpoint_gone（ccxt の道が 404）"
    if "maintenance" in e or "onmaintenance" in e:
        return "maintenance"
    if "limit argument" in e or "invalid_depth" in e or "len: invalid" in e or "not supported" in e:
        return "test_artifact（板の深さの引数。市場の読み込みはできていた）"
    return "other"


def retry_failed16(row):
    """接続テストで落ちた取引所：理由を書き、公開の読み口（fetch_tickers）だけもう一度ためす。鍵は使わない。"""
    cid = row["ccxt_id"]
    o = {"ccxt_id": cid, "venue_key": row["key"], "conn_test_error": row.get("error"), "why": why(row.get("error"))}
    r = ccxt_tickers(cid)
    if r.get("state") != "tickers_read" and cid == "derive":
        r = ccxt_per_symbol(cid, only_types=("spot", "swap"))      # オプション 6,000 件は読まない（unexamined に数える）
    o.update({k: v for k, v in r.items() if k != "ccxt_id"})
    if r.get("state") not in ("tickers_read", "read"):
        o["retry_why"] = why(r.get("error"))
    return o


# ---------- CoinGecko（registry 級） ----------

def registry_loop(queue, results, direct_done, stop_at):
    """CoinGecko の公開 API（鍵なし）。まとめサイト経由なので「registry 級」。1 回ごとに間をあけ、429 は待つ。"""
    gap = 7.0
    for v in queue:
        if time.time() > stop_at:
            break
        key = v["key"]
        d = direct_done.get(key)
        if d is None:                          # 直接の読み口の結果を少し待つ
            t = time.time()
            while direct_done.get(key) is None and time.time() - t < 20:
                time.sleep(1)
            d = direct_done.get(key)
        if d and d.get("direct_ok"):
            continue
        src, cgid = key.split(":", 1)
        if src == "deriv":
            url = f"https://api.coingecko.com/api/v3/derivatives/exchanges/{cgid}?include_tickers=unexpired"
        else:
            url = f"https://api.coingecko.com/api/v3/exchanges/{cgid}/tickers?page=1"
        o = {"method": url, "grade": "registry", "checked_at": now()}
        for attempt in range(3):
            try:
                r = requests.get(url, headers=UA, timeout=40)
            except Exception as e:  # noqa: BLE001
                o["error"] = f"{type(e).__name__}"
                break
            if r.status_code == 429:
                wait = min(90, int(r.headers.get("retry-after") or 60))
                gap = min(15.0, gap + 2)
                if time.time() + wait > stop_at:
                    o["error"] = "rate_limited"
                    break
                time.sleep(wait)
                continue
            if r.status_code != 200:
                o["error"] = f"http_{r.status_code}"
                break
            tk = (r.json() or {}).get("tickers") or []
            syms, two = set(), 0
            for t in tk:
                b, q = str(t.get("base") or "").upper(), str(t.get("target") or "").upper()
                if src == "deriv":
                    ok = t.get("bid_ask_spread") is not None
                    if (t.get("contract_type") or "") != "perpetual":
                        continue
                    name = f"{b}/{q}:PERP"
                else:
                    ok = t.get("bid_ask_spread_percentage") is not None and not t.get("is_stale") and not t.get("is_anomaly")
                    name = f"{b}/{q}"
                if ok:
                    two += 1
                    if OKSYM.match(b) and OKSYM.match(q):
                        syms.add(name)
            total = int(r.headers.get("total") or len(tk))
            o.update(markets_read=len(tk), markets_total=total, markets_unexamined=max(0, total - len(tk)), two_sided=two, symbols=sorted(syms))
            o.pop("error", None)
            break
        results[key] = o
        time.sleep(gap)


# ---------- 全体 ----------

def vol(v):
    return fnum(v.get("volume_24h_btc"))


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "probe":
        r = probe_direct(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "spot")
        r["symbols"] = (r.get("symbols") or [])[:8]
        print(r)
        return
    import ccxt
    venues = load("venues.json", [])
    conn = load("conn_venues.json", {})
    prev = load("cex_enum.json", {})
    ok_ids = sorted({v["ccxt_id"] for v in conn.values() if v.get("ok") and v.get("ccxt_id")})
    read75 = [c for c in ok_ids if c not in FAILED14]
    failed16 = [v for v in conn.values() if not v.get("ok")]

    non_ccxt = [v for v in venues if not v.get("ccxt_id")]
    excluded = [v for v in non_ccxt if any(p in (v["key"] + " " + v["name"]).lower() for p in PREDICTION)]
    exk = {v["key"] for v in excluded}
    dex = [v for v in non_ccxt if v["kind"] == "dex" and v["key"] not in exk]
    no_url = [v for v in non_ccxt if v["kind"] != "dex" and v["key"] not in exk and (not v.get("url") or "coinmarketcap.com" in v["url"])]
    nk = {v["key"] for v in no_url}
    targets = sorted([v for v in non_ccxt if v["kind"] != "dex" and v["key"] not in exk and v["key"] not in nk], key=lambda v: (-vol(v), -(v.get("trust_score") or 0)))
    print(f"ccxt 読み直し {len(read75)}・別の読み方 {len(FAILED14)}・接続失敗 {len(failed16)}・ccxt に無い場 {len(non_ccxt)}（直接をためす {len(targets)}・DEX {len(dex)}・URL 無し {len(no_url)}・対象外 {len(excluded)}）", flush=True)

    direct, registry = {}, {}

    def do_direct(v):
        if left() < 120:
            return
        direct[v["key"]] = probe_direct(v["url"], v["kind"])

    pool_c = ThreadPoolExecutor(16)
    pool_p = ThreadPoolExecutor(16)
    pool_d = ThreadPoolExecutor(72)
    f75 = [pool_c.submit(ccxt_tickers, c) for c in read75]
    f14 = [pool_p.submit(ccxt_per_symbol, c) for c in FAILED14]
    f16 = [pool_c.submit(retry_failed16, r) for r in failed16]
    fd = [pool_d.submit(do_direct, v) for v in targets]
    reg_stop = T0 + BUDGET - 100
    rt = threading.Thread(target=registry_loop, args=(targets, registry, direct, reg_stop), daemon=True)
    rt.start()
    while any(not f.done() for f in fd) and left() > 110:
        time.sleep(30)
        print(f"  {int(time.time() - T0)} 秒：直接 {len(direct)}/{len(targets)}（読めた {sum(1 for d in direct.values() if d.get('direct_ok'))}）・registry {len(registry)}", flush=True)
    rt.join(max(1, reg_stop - time.time() + 5))
    r75 = [f.result() for f in f75]
    r16 = [f.result() for f in f16]
    r14 = [f.result() for f in f14]
    for p in (pool_c, pool_p, pool_d):
        p.shutdown(wait=False, cancel_futures=True)

    # --- まとめ ---
    by_sym_direct, by_sym_all = {}, {}

    def add(venue, syms, grade):
        for s in syms or []:
            by_sym_all.setdefault(s, set()).add(venue)
            if grade == "direct":
                by_sym_direct.setdefault(s, set()).add(venue)

    for r in r75 + r14 + r16:
        add("ccxt:" + r["ccxt_id"], r.get("symbols"), "direct")
    vmap = {v["key"]: v for v in venues}
    rows = []
    for v in targets:
        d, g = direct.get(v["key"]), registry.get(v["key"])
        row = {"key": v["key"], "name": v["name"], "kind": v["kind"], "url": v.get("url"), "volume_24h_btc": vol(v)}
        if d and d.get("direct_ok"):
            row.update(status="quote_confirmed_direct", grade="direct", method=d["method"], markets_read=d["markets_read"], two_sided=d["two_sided"],
                       symbols_normalised=len(d["symbols"]), crossed=d["crossed"], reason="その場自身の公開 REST で買い・売りの両方の気配を読んだ")
            add(v["key"], d["symbols"], "direct")
        elif g and "error" not in g and g.get("markets_read"):
            row.update(status="registry_read", grade="registry", method=g["method"], markets_read=g["markets_read"], markets_total=g.get("markets_total"),
                       markets_unexamined=g.get("markets_unexamined"), two_sided=g["two_sided"], symbols_normalised=len(g["symbols"]),
                       direct_tried=(d or {}).get("tried", 0), direct_reason=(d or {}).get("reason", "not_tried"),
                       reason="直接の読み口は見つからず。CoinGecko 経由（気配の幅が載っている銘柄）＝registry 級で、直接の接続ではない")
            add(v["key"], g["symbols"], "registry")
        elif d:
            row.update(status="unread", grade=None, direct_tried=d.get("tried", 0), direct_hosts=d.get("hosts"), statuses=d.get("statuses"),
                       reason=d.get("reason"), registry=(g or {}).get("error", "not_reached（時間・回数制限）"))
        else:
            row.update(status="unexamined", grade=None, reason="time_budget")
        rows.append(row)
    for v in dex:
        rows.append({"key": v["key"], "name": v["name"], "kind": "dex", "status": "unexamined", "reason": "DEX は取引所の API ではなくオンチェーンの列挙（enum_scan・factory_scan）の対象。ここでは読まない"})
    for v in no_url:
        rows.append({"key": v["key"], "name": v["name"], "kind": v["kind"], "status": "unread", "reason": "no_venue_url（一覧に CoinMarketCap のページしか無い。CoinMarketCap の API は鍵が要る）"})
    for v in excluded:
        rows.append({"key": v["key"], "name": v["name"], "kind": v["kind"], "status": "excluded", "reason": "予測市場は対象外"})

    def split(d):
        two = {s: sorted(v) for s, v in d.items() if len(v) >= 2}
        dated = sum(1 for s in two if ":" in s and not s.endswith(":PERP"))
        perp = sum(1 for s in two if s.endswith(":PERP"))
        return {"symbols_quoted": len(d), "on_2plus": len(two), "spot_on_2plus": len(two) - perp - dated, "perp_on_2plus": perp, "dated_on_2plus": dated}, two

    s_direct, two_direct = split(by_sym_direct)
    s_all, two_all = split(by_sym_all)
    st = {}
    for r in rows:
        st[r["status"]] = st.get(r["status"], 0) + 1
    reasons = {}
    for r in rows:
        if r["status"] in ("unread", "unexamined"):
            k = str(r["reason"]).split("（")[0]
            reasons[k] = reasons.get(k, 0) + 1
    d_ok = [r for r in rows if r["status"] == "quote_confirmed_direct"]
    g_ok = [r for r in rows if r["status"] == "registry_read"]
    ccxt_read = [r for r in r75 + r14 + r16 if r.get("state") in ("tickers_read", "read") and r.get("markets_read")]
    liq_methods = sorted(m for m in dir(ccxt.Exchange) if "iquidat" in m.lower() and not m.startswith("_"))
    out = {
        "at": now(), "seconds": int(time.time() - T0),
        "tier_note": "取引所には注文の試算が無い。この段は quote_confirmed（気配を確かめた）であり simulated（試算した）ではない。can は試算が要るので 0。",
        "symbol_note": "銘柄は名前（BASE/QUOTE）でそろえた。別の場で同じ名前の別のトークンである可能性は確かめていない。無期限は :PERP を付けて現物と別に数えた（建ての通貨の違いは区別していない）。",
        "venues_total": len(venues), "venues_non_ccxt": len(non_ccxt),
        "read": len(ccxt_read) + len(d_ok) + len(g_ok), "candidates": len(read75) + len(FAILED14) + len(failed16) + len(non_ccxt),
        "examined": len(r75) + len(r14) + len(r16) + sum(1 for r in rows if r["status"] in ("quote_confirmed_direct", "registry_read", "unread") and r.get("reason") != "time_budget" and r["key"] not in nk),
        "can": 0, "cannot": 0,
        "quote_confirmed_direct_venues": len(ccxt_read) + len(d_ok),
        "undetermined": len(g_ok), "undetermined_note": "registry 級の読み（直接の接続ではない）",
        "unexamined": sum(1 for r in rows if r["status"] == "unexamined"), "unread": sum(1 for r in rows if r["status"] == "unread"),
        "part1_failed14": {"exchanges": len(r14), "read": sum(1 for r in r14 if r.get("state") == "read"), "markets_read": sum(r.get("markets_read", 0) for r in r14),
                           "symbols_two_sided": sum(len(r.get("symbols") or []) for r in r14),
                           "per_exchange": [{k: (len(v) if k == "symbols" else v) for k, v in r.items()} for r in r14]},
        "part1_conn_failed16": {"exchanges": len(r16), "read_on_retry": sum(1 for r in r16 if r.get("state") in ("tickers_read", "read")),
                                "per_exchange": [{k: (len(v) if k == "symbols" else v) for k, v in r.items()} for r in r16]},
        "ccxt_reread": {"exchanges": len(r75), "read": sum(1 for r in r75 if r.get("state") == "tickers_read"), "markets_read": sum(r.get("markets_read", 0) for r in r75),
                        "failed": {r["ccxt_id"]: r.get("error") for r in r75 if r.get("state") != "tickers_read"},
                        "previous_symbols_2plus": len(prev.get("symbols_2plus", {})),
                        "per_exchange": [{k: (len(v) if k == "symbols" else v) for k, v in r.items()} for r in r75]},
        "part2_non_ccxt": {"targets_with_own_url": len(targets), "direct_attempted": len(direct), "direct_ok": len(d_ok), "registry_attempted": len(registry), "registry_read": len(g_ok),
                           "by_status": st, "unread_reasons": reasons,
                           "markets_read_direct": sum(r["markets_read"] for r in d_ok), "markets_read_registry": sum(r["markets_read"] for r in g_ok),
                           "two_sided_direct": sum(r["two_sided"] for r in d_ok), "two_sided_registry": sum(r["two_sided"] for r in g_ok),
                           "direct_examples": [{"key": r["key"], "method": r["method"], "markets_read": r["markets_read"], "two_sided": r["two_sided"]} for r in sorted(d_ok, key=lambda r: -r["two_sided"])[:25]]},
        "markets_read_total": sum(r.get("markets_read", 0) for r in r75 + r14 + r16) + sum(r["markets_read"] for r in d_ok + g_ok),
        "part3_direct_only": s_direct, "part3_including_registry": s_all,
        "liquidation": {
            "ccxt": {"status": "cannot", "reason": "ccxt の統一 API に、他人の建玉を清算するメソッドは無い。あるのは清算の履歴を読むものだけ（清算は取引所自身が行う）",
                     "unified_methods_with_liquidat_in_name": liq_methods, "exchanges_checked": len(ccxt_read),
                     "has_keys_seen": sorted({m for r in r75 + r14 + r16 for m in r.get("liquidation_methods", [])})},
            "non_ccxt": {"status": "undetermined", "reason": "ccxt に無い場の API は清算の入口の有無を調べていない（気配の読み口だけ見た）。言い切らない"},
        },
        "evidence": [ev("conn_test", "ccxt 4.x fetch_tickers / fetch_ticker / fetch_order_book（買い気配・売り気配が両方 0 より大きい）"),
                     ev("conn_test", "各取引所の公開 REST（Binance 型 bookTicker・CoinGecko 規格 /tickers・CoinMarketCap 規格 /summary など。読めた URL は markets の method）"),
                     ev("registry", "https://api.coingecko.com/api/v3/exchanges/{id}/tickers と /derivatives/exchanges/{id}?include_tickers=unexpired（まとめサイト経由。verified の根拠にしない）"),
                     ev("official_spec", "https://github.com/ccxt/ccxt/wiki/Manual（統一 API のメソッド一覧。fetchLiquidations・fetchMyLiquidations は読むだけ）")],
        "markets": rows,
        "symbols_2plus_direct": two_direct,
        "symbols_2plus_registry_added": {s: v for s, v in two_all.items() if s not in two_direct},
    }
    save("cex_more.json", out)
    print({k: v for k, v in out.items() if k not in ("markets", "symbols_2plus_direct", "symbols_2plus_registry_added", "evidence", "part1_failed14", "part1_conn_failed16", "ccxt_reread", "liquidation")}, flush=True)


if __name__ == "__main__":
    main()
