"""Solana のアビトラの可否（広げた版）：Jupiter の索引に頼らず、池の口座をチェーンから読んで swap を計算する。

やること
 1. 池の一覧を全部読む：Raydium（全ページ）・Orca（全ページ）・Meteora DLMM・Meteora DAMM v2・Meteora DAMM v1・Saros・Phoenix。
 2. 同じ組（2 つのトークン）に池が 2 つ以上あるものを候補にする（ハブの組に限らない。DEX も 2 つに限らない）。
 3. 池ごとに両方向の swap を試算する。量は池そのものの状態から決める（値段が約 0.01% 動く量、定積の池は残高の 1 万分の 1）。
    ・Orca Whirlpool／Raydium CLMM／Meteora DAMM v2：口座の sqrtPrice・liquidity から、今の刻み（区間）の中だけで計算（公式の式）。
    ・Raydium CPMM／Raydium AMM v4：金庫の残高（手数料の取り置きを引く）から定積の式 x*y=k で計算。
    ・Meteora DLMM／DAMM v1／Saros：口座だけでは計算できない（ビンの配列・貸し出し金庫が要る）ので、Jupiter の見積もり（DEX を 1 つに絞る・直接の経路だけ）。
 4. 判定：can＝両方向の試算が通った池が 2 つ以上。cannot＝全部の池を調べ、通りうる池が 2 つに満たないと確かめた。
    undetermined＝試算の道具が答えを出せない。unexamined＝時間切れで調べていない。
読むだけ（署名・送信なし、鍵なし）。出力は data/coverage/sim_solana_more.json。

使い方：python coverage/sim_solana_more.py [quick]
"""
import base64
import json
import struct
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import requests

from common import OUT, UA, ev, load, now

H = {**UA, "Accept": "application/json"}
T0 = time.time()
QUICK = len(sys.argv) > 1 and sys.argv[1] == "quick"
LIST_SEC = 60 if QUICK else 660          # 一覧を読む時間の上限（秒）
CHAIN_END = 150 if QUICK else 1560       # チェーンの読みを終える時刻（開始からの秒）
JUP_END = 240 if QUICK else 2200         # Jupiter の見積もりを終える時刻（開始からの秒）
TOPK = 3                                 # 1 つの組で試算する池の数（残高の多い順）
RPCS = [["https://api.mainnet-beta.solana.com", 0.27]]   # 1 つの方法につき 10 秒 40 回まで。solana-rpc.publicnode.com は 1 回 10 口座までなので使わない
Q64 = 1 << 64
AL = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ONCHAIN = {"orca", "ray_clmm", "ray_cpmm", "ray_amm", "damm2"}
JUP_LABEL = {"dlmm": "Meteora DLMM", "damm1": "Meteora", "saros": "Saros,Saros DLMM", "ray_stable": "Raydium"}
SLICE = {"orca": 245, "ray_clmm": 390, "ray_cpmm": 413, "ray_amm": 464, "damm2": 490, "token": 72}
SPEC = {
    "orca": "https://github.com/orca-so/whirlpools/blob/main/programs/whirlpool/src/math/swap_math.rs",
    "ray_clmm": "https://github.com/raydium-io/raydium-clmm/blob/master/programs/amm/src/libraries/swap_math.rs",
    "ray_cpmm": "https://github.com/raydium-io/raydium-cp-swap/blob/master/programs/cp-swap/src/curve/constant_product.rs",
    "ray_amm": "https://github.com/raydium-io/raydium-amm/blob/master/program/src/math.rs",
    "damm2": "https://github.com/MeteoraAg/damm-v2/blob/main/programs/cp-amm/src/curve.rs",
}


def b58e(b):
    n, s = int.from_bytes(b, "big"), ""
    while n:
        n, r = divmod(n, 58)
        s = AL[r] + s
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + s


def get(url, timeout=60, tries=4):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, timeout=timeout, headers=H)
            if r.status_code == 429:
                time.sleep(5 * (i + 1))
                continue
            if r.status_code != 200:
                last = f"HTTP {r.status_code}"
                time.sleep(1 + i)
                continue
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
            time.sleep(1 + i)
    raise RuntimeError(f"{url[:90]}: {last}")


# ---------- 1. 池の一覧 ----------
POOLS = {}            # 組 → [(場所, 池, 残高 USD, 手数料)]
PL = threading.Lock()
LISTS = {}


def add(venue, pid, a, b, tvl, fee=None):
    if not a or not b or a == b:
        return
    k = (a, b) if a < b else (b, a)
    with PL:
        POOLS.setdefault(k, []).append((venue, pid, float(tvl or 0), fee))


def list_raydium():
    n, pages, done, stop, failed = 0, 0, False, None, []

    def page(i):
        if time.time() - T0 > LIST_SEC:
            return i, None
        try:
            d = get(f"https://api-v3.raydium.io/pools/info/list?poolType=all&poolSortField=liquidity&sortType=desc&pageSize=1000&page={i}", tries=6)["data"]
            return i, d["data"]
        except Exception:  # noqa: BLE001
            return i, None
    i = 1
    with ThreadPoolExecutor(6) as ex:
        while not done:
            if time.time() - T0 > LIST_SEC:
                stop = "時間切れ"
                break
            wave = list(range(i, i + 24))
            i += 24
            for pg, rows in ex.map(page, wave):
                if rows is None:
                    failed.append(pg)
                    continue
                if not rows:
                    done = True
                    continue
                pages += 1
                for p in rows:
                    pg_ = p.get("programId", "")
                    v = "ray_clmm" if pg_.startswith("CAMM") else "ray_cpmm" if pg_.startswith("CPMM") else "ray_amm" if pg_.startswith("675k") else "ray_stable"
                    add(v, p["id"], p["mintA"]["address"], p["mintB"]["address"], p.get("tvl"), p.get("feeRate"))
                    n += 1
    LISTS["raydium"] = {"url": "https://api-v3.raydium.io/pools/info/list?poolType=all&poolSortField=liquidity&sortType=desc&pageSize=1000&page=N",
                        "pools": n, "pages": pages, "pages_failed": len(failed), "complete": done and not failed, "stopped": stop,
                        "note": "残高の多い順。1 ページ 1000 件。全部で約 1,149 ページ（別に確かめた）"}


def list_orca():
    n, cur, pages, stop, done = 0, None, 0, None, False
    while True:
        if time.time() - T0 > LIST_SEC:
            stop = "時間切れ"
            break
        try:
            j = get("https://api.orca.so/v2/solana/pools?size=1000" + (f"&next={quote(cur)}" if cur else ""))
        except Exception as e:  # noqa: BLE001
            stop = str(e)
            break
        pages += 1
        for p in j["data"]:
            add("orca", p["address"], p["tokenMintA"], p["tokenMintB"], p.get("tvlUsdc"), (p.get("feeRate") or 0) / 1e6)
            n += 1
        cur = ((j.get("meta") or {}).get("cursor") or {}).get("next")
        if not cur:
            done = True
            break
    LISTS["orca"] = {"url": "https://api.orca.so/v2/solana/pools?size=1000&next=<cursor>", "pools": n, "pages": pages, "complete": done, "stopped": stop}


def list_meteora(name, venue, base):
    n, stop, total, got = 0, None, None, 0
    try:
        j = get(f"{base}?page=1&page_size=1000")
        total, npages = j.get("total"), j.get("pages") or 1
    except Exception as e:  # noqa: BLE001
        LISTS[name] = {"url": base, "pools": 0, "complete": False, "stopped": str(e)}
        return

    def page(i):
        if time.time() - T0 > LIST_SEC:
            return None
        try:
            return get(f"{base}?page={i}&page_size=1000")["data"]
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(3) as ex:
        for rows in ex.map(page, range(1, npages + 1)):
            if rows is None:
                stop = "時間切れか読めないページ"
                continue
            got += 1
            for p in rows:
                fee = ((p.get("pool_config") or {}).get("base_fee_pct") or 0) / 100
                add(venue, p["address"], p["token_x"]["address"], p["token_y"]["address"], p.get("tvl"), fee)
                n += 1
    LISTS[name] = {"url": f"{base}?page=N&page_size=1000", "pools": n, "total_reported": total, "pages": got, "complete": stop is None, "stopped": stop}


def list_damm1():
    base = "https://damm-api.meteora.ag/pools/search"
    n, stop, total, got = 0, None, None, 0
    try:
        total = get(f"{base}?page=0&size=1").get("total_count") or 0
    except Exception as e:  # noqa: BLE001
        LISTS["meteora_damm_v1"] = {"url": base, "pools": 0, "complete": False, "stopped": str(e)}
        return

    def page(i):
        if time.time() - T0 > LIST_SEC:
            return None
        try:
            return get(f"{base}?page={i}&size=300").get("data") or []
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(4) as ex:
        for rows in ex.map(page, range(0, (total + 299) // 300)):
            if rows is None:
                stop = "時間切れか読めないページ"
                continue
            got += 1
            for p in rows:
                m = p.get("pool_token_mints") or []
                if len(m) == 2:
                    add("damm1", p["pool_address"], m[0], m[1], p.get("pool_tvl"))
                    n += 1
    LISTS["meteora_damm_v1"] = {"url": f"{base}?page=N&size=300", "pools": n, "total_reported": total, "pages": got, "complete": stop is None, "stopped": stop}


def list_small():
    try:
        n, page, total = 0, 1, None
        while True:
            d = get(f"https://api.saros.xyz/api/dex-v3/pool?size=100&page={page}")["data"]
            total = d.get("total")
            rows = d.get("data") or []
            for g in rows:
                for p in g.get("pairs") or []:
                    add("saros", p["pair"], p["tokenX"]["mintAddress"], p["tokenY"]["mintAddress"], g.get("totalLiquidity"))
                    n += 1
            if not rows or page * 100 >= (total or 0):
                break
            page += 1
        LISTS["saros_dlmm"] = {"url": "https://api.saros.xyz/api/dex-v3/pool?size=100&page=N", "pools": n, "groups_reported": total, "complete": True}
    except Exception as e:  # noqa: BLE001
        LISTS["saros_dlmm"] = {"pools": 0, "complete": False, "stopped": str(e)}
    try:
        j = get("https://raw.githubusercontent.com/Ellipsis-Labs/phoenix-sdk/master/master_config.json")
        n = 0
        for m in (j.get("mainnet-beta") or {}).get("markets") or []:
            add("phoenix", m["market"], m["baseMint"], m["quoteMint"], 0)
            n += 1
        LISTS["phoenix"] = {"url": "https://raw.githubusercontent.com/Ellipsis-Labs/phoenix-sdk/master/master_config.json", "pools": n, "complete": True,
                            "note": "板（オーダーブック）。池ごとの試算の道具は見つけていない"}
    except Exception as e:  # noqa: BLE001
        LISTS["phoenix"] = {"pools": 0, "complete": False, "stopped": str(e)}


# ---------- 2. チェーンの読み（getMultipleAccounts） ----------
RPC_STAT = {u: {"calls": 0, "errors": 0} for u, _ in RPCS}


def rpc_batches(jobs):
    """jobs: [(ids, slice_len)] → 結果を同じ順で返す（読めなかった束は None）。接続先ごとに 1 本の糸で、間隔を守って呼ぶ。"""
    out = [None] * len(jobs)
    idx = {"i": 0}
    lock = threading.Lock()

    def worker(url, gap):
        s = requests.Session()
        fails = 0
        while True:
            if time.time() - T0 > CHAIN_END:
                return
            with lock:
                i = idx["i"]
                if i >= len(jobs):
                    return
                idx["i"] += 1
            ids, sl = jobs[i]
            for attempt in range(4):
                t = time.time()
                try:
                    RPC_STAT[url]["calls"] += 1
                    r = s.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "getMultipleAccounts",
                                          "params": [ids, {"encoding": "base64", "dataSlice": {"offset": 0, "length": sl}}]}, timeout=30, headers=H)
                    if r.status_code == 429:
                        raise RuntimeError("429")
                    v = r.json()["result"]["value"]
                    out[i] = [(base64.b64decode(x["data"][0]), x["owner"]) if x else False for x in v]
                    fails = 0
                    break
                except Exception:  # noqa: BLE001
                    RPC_STAT[url]["errors"] += 1
                    fails += 1
                    time.sleep(min(20, 2 * (attempt + 1) * (1 + fails // 5)))
                finally:
                    d = gap - (time.time() - t)
                    if d > 0:
                        time.sleep(d)
            if fails >= 30:            # この接続先はあきらめる（残りはもう片方が読む）
                return
    th = [threading.Thread(target=worker, args=(u, g)) for u, g in RPCS]
    for t in th:
        t.start()
    for t in th:
        t.join()
    return out


def read_accounts(items):
    """items: [(口座, 種類)] → {口座: (データ, 持ち主) / False（口座なし） / None（読めず）}"""
    by = {}
    for a, k in items:
        by.setdefault(k, []).append(a)
    jobs = []
    for k, ids in by.items():
        ids = list(dict.fromkeys(ids))
        for i in range(0, len(ids), 100):
            jobs.append((ids[i:i + 100], SLICE[k]))
    res = rpc_batches(jobs)
    out = {}
    for (ids, _), r in zip(jobs, res):
        for j, a in enumerate(ids):
            out[a] = None if r is None else r[j]
    return out


# ---------- 3. 計算（公式の式） ----------
def u128(d, o):
    return int.from_bytes(d[o:o + 16], "little")


def clmm_quote(sp, liq, lo, hi, fee):
    """今の区間 [lo, hi]（sqrt の値、Q64）の中だけで、両方向の swap を計算する。liq は Q0 の流動性。
    返り値 (結果 or None, 理由)。量は値段が約 0.01% 動く量と、区間の端までの半分の、小さいほう。"""
    if liq <= 0:
        return None, "今の刻みの流動性が 0（隣の刻みを読まないと計算できない）"
    if not (lo < sp < hi):
        return None, "値段が区間の端にある（隣の刻みを読まないと計算できない）"
    f = min(max(fee or 0, 0), 0.5)
    # A を入れる（値段が下がる）
    lo_t = max(lo, sp - max(1, sp // 20000), sp - (sp - lo) // 2)
    dx = liq * Q64 * (sp - lo_t) // (sp * lo_t)
    dy_out = int(liq * (sp - lo_t) // Q64 * (1 - f))
    # B を入れる（値段が上がる）
    hi_t = min(hi, sp + max(1, sp // 20000), sp + (hi - sp) // 2)
    dy = liq * (hi_t - sp) // Q64
    dx_out = int(liq * Q64 * (hi_t - sp) // (sp * hi_t) * (1 - f))
    if dx <= 0 or dy <= 0 or dy_out <= 0 or dx_out <= 0:
        return None, "計算した量が最小単位に満たない（流動性が小さすぎる）"
    return {"a_in": dx, "b_out": dy_out, "b_in": dy, "a_out": dx_out}, None


def cp_quote(ra, rb, fee):
    if ra <= 0 or rb <= 0:
        return False, "金庫の残高が 0"
    f = min(max(fee or 0, 0), 0.5)
    a_in, b_in = max(1, ra // 10000), max(1, rb // 10000)
    ai, bi = int(a_in * (1 - f)), int(b_in * (1 - f))
    b_out, a_out = ai * rb // (ra + ai), bi * ra // (rb + bi)
    if b_out <= 0 or a_out <= 0:
        return None, "計算した量が最小単位に満たない（残高が小さすぎる）"
    return {"a_in": a_in, "b_out": b_out, "b_in": b_in, "a_out": a_out}, None


def tick_sqrt(t):
    return int((1.0001 ** (t / 2)) * Q64)


def decode(venue, d, fee, nowts):
    """池の口座 → ("clmm", 結果, 理由) か ("cp", 金庫などの情報, 理由)。結果 False は「通らないと確かめた」、None は「分からない」。"""
    if venue == "orca":
        if len(d) < 245:
            return "x", None, "口座の長さが違う"
        sp_, liq, tick, spacing = u128(d, 65), u128(d, 49), struct.unpack_from("<i", d, 81)[0], struct.unpack_from("<H", d, 41)[0]
        lo = (tick // spacing) * spacing
        q, why = clmm_quote(sp_, liq, tick_sqrt(lo), tick_sqrt(lo + spacing), struct.unpack_from("<H", d, 45)[0] / 1e6)
        return "clmm", q, why
    if venue == "ray_clmm":
        if len(d) < 390:
            return "x", None, "口座の長さが違う"
        if d[389] & 16:
            return "clmm", False, "池の状態で swap が止められている（status の 5 番目のビット）"
        sp_, liq, tick, spacing = u128(d, 253), u128(d, 237), struct.unpack_from("<i", d, 269)[0], struct.unpack_from("<H", d, 235)[0]
        if not spacing:
            return "x", None, "刻みの幅が 0"
        lo = (tick // spacing) * spacing
        q, why = clmm_quote(sp_, liq, tick_sqrt(lo), tick_sqrt(lo + spacing), fee)
        return "clmm", q, why
    if venue == "damm2":
        if len(d) < 482:
            return "x", None, "口座の長さが違う"
        if d[481] != 0:
            return "clmm", False, "池の状態が無効（pool_status が 0 でない）"
        liq, lo, hi, sp_ = u128(d, 360) >> 64, u128(d, 424), u128(d, 440), u128(d, 456)
        q, why = clmm_quote(sp_, liq, max(lo, 1), hi, fee)
        return "clmm", q, why
    if venue == "ray_cpmm":
        if len(d) < 413:
            return "x", None, "口座の長さが違う"
        if d[329] & 4:
            return "cp", False, "池の状態で swap が止められている（status の 3 番目のビット）"
        if struct.unpack_from("<Q", d, 373)[0] > nowts:
            return "cp", False, "まだ開いていない（open_time が先）"
        f = struct.unpack_from("<4Q", d, 341)
        c = struct.unpack_from("<2Q", d, 397)
        return "cp", {"va": b58e(d[72:104]), "vb": b58e(d[104:136]), "ma": d[168:200], "mb": d[200:232],
                      "suba": f[0] + f[2] + c[0], "subb": f[1] + f[3] + c[1], "fee": fee}, None
    if venue == "ray_amm":
        if len(d) < 464:
            return "x", None, "口座の長さが違う"
        u = struct.unpack_from("<32Q", d, 0)
        if u[0] not in (1, 6, 7):
            return "cp", False, f"池の状態が swap できない値（status={u[0]}）"
        if u[28] > nowts:
            return "cp", False, "まだ開いていない（poolOpenTime が先）"
        return "cp", {"va": b58e(d[336:368]), "vb": b58e(d[368:400]), "ma": d[400:432], "mb": d[432:464],
                      "suba": u[24], "subb": u[25], "fee": (u[22] / u[23]) if u[23] else fee}, None
    return "x", None, "計算の道具が無い"


# ---------- 4. Jupiter の見積もり（DEX を 1 つに絞る） ----------
JSTAT = {"calls": 0, "r429": 0}
OSTAT = {"calls": 0, "r429": 0, "errors": 0}
ORCA_Q = "https://pools-api.mainnet.orca.so/swap-quote"


def orca_quote(inp, out, amt):
    """Orca 自身の見積もり API。分けない（maxSplits=1）で、池 1 つだけを通る経路が返ったときだけ、その池と出る量を返す。"""
    for i in range(3):
        if time.time() - T0 > JUP_END:
            return None, 0, "時間切れ"
        try:
            OSTAT["calls"] += 1
            r = requests.get(ORCA_Q, params={"from": inp, "to": out, "amount": amt, "isLegacy": "false", "amountIsInput": "true", "includeData": "false",
                             "includeComputeBudget": "false", "maxTxSize": 1200, "maxSplits": 1}, timeout=20, headers=H)
            time.sleep(0.6)
            if r.status_code == 429:
                OSTAT["r429"] += 1
                time.sleep(8 * (i + 1))
                continue
            j = r.json()
            sp = ((j.get("data") or {}).get("swap") or {}).get("split") or []
            if len(sp) == 1 and len(sp[0]) == 1:
                return sp[0][0]["pool"], int(sp[0][0]["output"]["amount"]), None
            return None, 0, ("経路が複数の池にまたがる" if sp else str(j.get("error") or j.get("message") or r.status_code)[:60])
        except Exception:  # noqa: BLE001
            OSTAT["errors"] += 1
            time.sleep(2)
    return None, 0, "回数制限か接続の失敗"


def jup(inp, out, amt, dexes):
    for i in range(3):
        if time.time() - T0 > JUP_END:
            return 0, "時間切れ"
        try:
            JSTAT["calls"] += 1
            r = requests.get("https://lite-api.jup.ag/swap/v1/quote", params={"inputMint": inp, "outputMint": out, "amount": amt,
                             "onlyDirectRoutes": "true", "dexes": dexes}, timeout=20, headers=H)
            time.sleep(1.1)
            if r.status_code == 429:
                JSTAT["r429"] += 1
                time.sleep(6 * (i + 1))
                continue
            j = r.json()
            return int(j.get("outAmount") or 0), (None if j.get("outAmount") else str(j.get("error") or j.get("errorCode") or r.status_code)[:60])
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
    return 0, "回数制限か接続の失敗"


def main():
    # 前の結果（Raydium と Orca の両方にある 634 組）を先に調べる
    prev = None
    for _ in range(3):
        prev = load("nonevm_sim.json")
        if prev:
            break
        time.sleep(2)
    prev_pairs = {tuple(sorted(p["pair"])): p for p in ((prev or {}).get("solana") or {}).get("pairs") or []}

    th = [threading.Thread(target=f, args=a) for f, a in (
        (list_raydium, ()), (list_orca, ()), (list_damm1, ()), (list_small, ()),
        (list_meteora, ("meteora_dlmm", "dlmm", "https://dlmm.datapi.meteora.ag/pools")),
        (list_meteora, ("meteora_damm_v2", "damm2", "https://damm-v2.datapi.meteora.ag/pools")))]
    for t in th:
        t.start()
    for t in th:
        t.join()
    print("一覧", json.dumps({k: v.get("pools") for k, v in LISTS.items()}), round(time.time() - T0), "秒", flush=True)

    cands = {k: sorted(v, key=lambda p: -p[2]) for k, v in POOLS.items() if len(v) >= 2}
    multi_venue = sum(1 for v in cands.values() if len({p[0].split("_")[0] if p[0].startswith("ray") else p[0] for p in v}) >= 2)

    def prio(k):
        v = cands[k]
        return (0 if k in prev_pairs else 1, -v[1][2], -v[0][2])
    order = sorted(cands, key=prio)
    pick = {k: cands[k][:TOPK] for k in order}

    # --- チェーンの読み：組を順に束にして、池の口座 → 金庫の口座 ---
    state = {}        # 池 → {"ok": True/False/None, "why":, "method":, "q":}
    reached = 0
    CHUNK = 3000 if QUICK else 12000
    while reached < len(order) and time.time() - T0 < CHAIN_END - 20:
        part = order[reached:reached + CHUNK]
        items = [(p[1], p[0]) for k in part for p in pick[k] if p[0] in ONCHAIN and p[1] not in state]
        acc = read_accounts(items)
        nowts = int(time.time())
        vaults, cp = [], {}
        for k in part:
            for venue, pid, tvl, fee in pick[k]:
                if venue not in ONCHAIN or pid in state:
                    continue
                r = acc.get(pid)
                if r is None:
                    state[pid] = {"ok": None, "why": "口座を読めなかった（接続先の制限か時間切れ）"}
                    continue
                if r is False:
                    state[pid] = {"ok": False, "why": "池の口座がチェーンに無い（閉じられた）"}
                    continue
                kind, q, why = decode(venue, r[0], fee, nowts)
                if kind == "cp" and isinstance(q, dict):
                    # 一覧の順（mintA・mintB）とチェーンの順は同じとは限らないので、試算は金庫の順（a＝1 つ目の金庫）で行う
                    cp[pid] = q
                    vaults += [(q["va"], "token"), (q["vb"], "token")]
                else:
                    state[pid] = {"ok": bool(q) if q is not None else None, "why": why, "q": q if q else None}
        if vaults:
            va = read_accounts(vaults)
            for pid, c in cp.items():
                a, b = va.get(c["va"]), va.get(c["vb"])
                if a is None or b is None:
                    state[pid] = {"ok": None, "why": "金庫の口座を読めなかった"}
                    continue
                if a is False or b is False:
                    state[pid] = {"ok": False, "why": "金庫の口座がチェーンに無い"}
                    continue
                ra = struct.unpack_from("<Q", a[0], 64)[0] - c["suba"]
                rb = struct.unpack_from("<Q", b[0], 64)[0] - c["subb"]
                q, why = cp_quote(ra, rb, c["fee"])
                state[pid] = {"ok": bool(q) if q is not None else None, "why": why, "q": q if q else None}
        if time.time() - T0 > CHAIN_END:      # 途中で時間切れになった束は「調べていない」に残す
            break
        reached += len(part)
        print("チェーン", reached, "/", len(order), "組", round(time.time() - T0), "秒", json.dumps(RPC_STAT), flush=True)
    chain_reached = reached

    # --- まとめ（1 回目）と Jupiter に回す組 ---
    def judge(k):
        ps, allp = pick[k], cands[k]
        ok = [p for p in ps if (state.get(p[1]) or {}).get("ok") is True]
        if len(ok) >= 2:
            return "can", None
        unknown = [p for p in ps if (state.get(p[1]) or {}).get("ok") is not False]
        if len(allp) <= TOPK and len(unknown) < 2:
            return "cannot", "全部の池を調べ、swap が通りうる池が 2 つに満たない"
        return "undetermined", None

    # 照合：チェーンから計算した値と、Jupiter の見積もり（その DEX だけ・直接の経路）を同じ量で比べる
    checks = []
    lab = {"orca": "Whirlpool", "ray_clmm": "Raydium CLMM", "ray_cpmm": "Raydium CP", "ray_amm": "Raydium", "damm2": "Meteora DAMM v2"}
    seen_v = {}
    for k in order[:chain_reached]:
        if len(checks) >= (6 if QUICK else 25) or time.time() - T0 > JUP_END - 60:
            break
        for venue, pid, tvl, fee in pick[k][:1]:
            st = state.get(pid) or {}
            if st.get("ok") is True and seen_v.get(venue, 0) < 5 and sum(1 for p in cands[k] if p[0] == venue) == 1:
                seen_v[venue] = seen_v.get(venue, 0) + 1
                q = st["q"]
                # 口座の中の A・B の順は一覧の順と同じとは限らないので、両方の向きを聞いて近いほうを採る
                best = None
                for a, b in (k, k[::-1]):
                    o, e = jup(a, b, q["a_in"], lab[venue])
                    if o:
                        r = o / q["b_out"]
                        if best is None or abs(r - 1) < abs(best - 1):
                            best = r
                checks.append({"venue": venue, "pool": pid, "pair": list(k), "a_in": q["a_in"], "onchain_b_out": q["b_out"],
                               "jupiter_over_onchain": None if best is None else round(best, 5)})
    print("照合", len(checks), "件", round(time.time() - T0), "秒", flush=True)

    jres = {}       # (組, 場所) → {"ok":, "why":}
    jq = []
    for k in order[:chain_reached]:
        if judge(k)[0] != "undetermined":
            continue
        n_ok = sum(1 for p in pick[k] if (state.get(p[1]) or {}).get("ok") is True)
        vs = list(dict.fromkeys(p[0] for p in pick[k] if p[0] in JUP_LABEL))
        if vs and n_ok + len(vs) >= 2:
            jq.append((k, vs))
    # Orca の池で、口座からは計算できなかったもの（今の刻みの流動性が 0 など）は、Orca 自身の見積もり API に聞く（別の糸で並行）
    ores, oq = {}, []
    for k in order[:chain_reached]:
        if judge(k)[0] != "undetermined":
            continue
        if any(p[0] == "orca" and (state.get(p[1]) or {}).get("ok") is None for p in pick[k]):
            oq.append(k)
    odone = {"n": 0}

    def orca_loop():
        for k in oq:
            if time.time() - T0 > JUP_END:
                return
            got = {"ok": None, "why": None}
            for a, b in (k, k[::-1]):
                for amt in (1_000_000, 1000):
                    pid, o1, e1 = orca_quote(a, b, amt)
                    if pid:
                        break
                if not pid:
                    got = {"ok": None, "why": f"Orca の見積もり API が池 1 つの経路を返さない：{e1}"}
                    continue
                pid2, o2, e2 = orca_quote(b, a, o1)
                if pid2 == pid and o2 > 0:
                    got = {"ok": True, "pool": pid}
                    break
                got = {"ok": None, "why": f"戻りの向きで同じ池の経路が返らない：{e2}"}
            ores[k] = got
            odone["n"] += 1
    oth = threading.Thread(target=orca_loop)
    oth.start()

    jq_done = 0
    for k, vs in jq:
        if time.time() - T0 > JUP_END:
            break
        # 量：その組でチェーンから計算できた池があればその量、無ければ 1 トークン分の最小単位の 10^6
        ref = next(((state[p[1]]["q"]) for p in pick[k] if (state.get(p[1]) or {}).get("ok") is True), None)
        for v in vs:
            got = None
            tries = [(k[0], k[1], ref["a_in"]), (k[1], k[0], ref["a_in"])] if ref else [(k[0], k[1], 1_000_000), (k[1], k[0], 1_000_000)]
            for a, b, amt in tries:
                o1, e1 = jup(a, b, amt, JUP_LABEL[v])
                if not o1:
                    got = {"ok": None, "why": f"Jupiter が答えない：{e1}"}
                    continue
                o2, e2 = jup(b, a, o1, JUP_LABEL[v])
                got = {"ok": True, "why": None} if o2 else {"ok": None, "why": f"戻りの向きで Jupiter が答えない：{e2}"}
                if o2:
                    break
            jres[(k, v)] = got
        jq_done += 1
    oth.join()
    print("Orca API", odone["n"], "/", len(oq), "組", json.dumps(OSTAT), flush=True)
    print("Jupiter", jq_done, "/", len(jq), "組", json.dumps(JSTAT), round(time.time() - T0), "秒", flush=True)

    # --- 結果 ---
    rows, cnt = [], {"can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0}
    prev_res = {"can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0}
    prev_before = {}
    for n, k in enumerate(order):
        allp = cands[k]
        if n >= chain_reached:
            st, why = "unexamined", "時間切れで調べていない"
            row = {"pair": list(k), "status": st, "reason": why, "n_pools": len(allp)}
        else:
            ok_n, plist = 0, []
            for venue, pid, tvl, fee in pick[k]:
                if venue in ONCHAIN:
                    s = state.get(pid) or {"ok": None, "why": "読んでいない"}
                    e = {"venue": venue, "pool": pid, "tvl_usd": round(tvl, 2), "ok": s["ok"], "method": "onchain_formula"}
                    if s.get("why"):
                        e["why"] = s["why"]
                    if s.get("q"):
                        e["q"] = s["q"]
                elif (k, venue) in jres:
                    s = jres[(k, venue)]
                    e = {"venue": venue, "pool": pid, "tvl_usd": round(tvl, 2), "ok": s["ok"], "method": "jupiter_single_dex"}
                    if s.get("why"):
                        e["why"] = s["why"]
                else:
                    e = {"venue": venue, "pool": pid, "tvl_usd": round(tvl, 2), "ok": None, "method": None,
                         "why": "この場所は口座だけでは計算できず、Jupiter の見積もりも時間内に回っていない" if venue in JUP_LABEL else "池ごとの試算の道具が無い"}
                plist.append(e)
            og = ores.get(k)
            if og:
                hit = next((e for e in plist if og.get("pool") and e["pool"] == og["pool"]), None)
                if og["ok"] is True and hit is None:
                    plist.append({"venue": "orca", "pool": og["pool"], "tvl_usd": None, "ok": True, "method": "orca_quote_api"})
                elif og["ok"] is True and hit["ok"] is not True:
                    hit.update({"ok": True, "method": "orca_quote_api"})
                    hit.pop("why", None)
                elif og["ok"] is None:
                    for e in plist:
                        if e["venue"] == "orca" and e["ok"] is None:
                            e["why2"] = og["why"]
            # Jupiter の ok は場所ごとに 1 つと数える
            seenj = set()
            for e in plist:
                if e["ok"] is True:
                    if e["method"] == "jupiter_single_dex":
                        if e["venue"] in seenj:
                            continue
                        seenj.add(e["venue"])
                    ok_n += 1
            if ok_n >= 2:
                st, why = "can", "両方向の試算が通った池が 2 つ以上"
            else:
                maybe = sum(1 for e in plist if e["ok"] is not False)
                if len(allp) <= TOPK and maybe < 2:
                    st, why = "cannot", "全部の池を調べ、swap が通りうる池が 2 つに満たない"
                else:
                    st, why = "undetermined", next((e.get("why") for e in plist if e["ok"] is None and e.get("why")), "試算の結果が出ない池がある")
            row = {"pair": list(k), "status": st, "reason": why, "n_pools": len(allp), "pools": plist}
        cnt[st] += 1
        if k in prev_pairs:
            p = prev_pairs[k]
            was = "can" if p.get("status") == "can" else "undetermined" if any("No routes" in str((d or {}).get("error")) or "COULD_NOT_FIND" in str((d or {}).get("error")) for d in (p.get("dex") or {}).values()) else "failed"
            prev_before.setdefault(was, {"can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0})[st] += 1
            prev_res[st] += 1
            row["earlier"] = was
        rows.append(row)
    examined = cnt["can"] + cnt["cannot"] + cnt["undetermined"]
    by_method = {}
    for s in state.values():
        key = "ok" if s["ok"] is True else "no" if s["ok"] is False else "unknown"
        by_method[key] = by_method.get(key, 0) + 1
    out = {
        "at": now(), "seconds": round(time.time() - T0),
        "lists": LISTS, "pools_read": sum(v.get("pools") or 0 for v in LISTS.values()), "pairs_read": len(POOLS),
        "lists_not_found": {
            "pumpswap": "鍵なしの池の一覧 API は見つからない（https://swap-api.pump.fun/v1/pools は 404）。Jupiter の名札は Pump.fun Amm",
            "lifinity": "公開の一覧 API は見つからない（https://lifinity.io/api/poolinfo は 404）",
            "openbook_v2": "公開の一覧 API は見つからない（https://prod.arcana.markets/api/openbookv2/markets は 522）。チェーンの getProgramAccounts は公開の接続先では重い",
            "others": "Jupiter の名札は 100 個（https://lite-api.jup.ag/swap/v1/program-id-to-label）。上の 7 つ以外は一覧を読んでいない"},
        "candidates": len(cands), "candidates_on_2_or_more_venues": multi_venue,
        "examined": examined, "can": cnt["can"], "cannot": cnt["cannot"], "undetermined": cnt["undetermined"], "unexamined": cnt["unexamined"],
        "pool_results_onchain": by_method, "pools_per_pair_examined": TOPK,
        "jupiter": {**JSTAT, "pairs_queued": len(jq), "pairs_done": jq_done},
        "orca_quote_api": {**OSTAT, "pairs_queued": len(oq), "pairs_done": odone["n"]},
        "rpc": RPC_STAT,
        "earlier_634_pairs": {"found_in_earlier_file": len(prev_pairs), "now": prev_res, "by_earlier_state": prev_before,
                              "note": "earlier＝nonevm_sim.json の solana（Jupiter だけの試算）。undetermined＝Jupiter が経路なしと答えた組"},
        "cross_check": {"note": "チェーンから計算した値と、Jupiter の見積もり（同じ DEX だけ・直接の経路・同じ量）の比。1 に近ければ口座の読み方と式が合っている",
                        "rows": checks},
        "method": {
            "onchain_formula": "getMultipleAccounts で池の口座を読み、公式の式で両方向を計算。集中流動性は今の刻みの中だけ（刻みをまたぐ量は入れない）。定積は金庫の残高から",
            "orca_quote_api": "Orca 自身の見積もり API（https://pools-api.mainnet.orca.so/swap-quote、maxSplits=1）。池 1 つだけを通る経路が両方向で同じ池のときだけ数える",
            "jupiter_single_dex": "Jupiter の見積もり（dexes で 1 つに絞る・onlyDirectRoutes）。DEX は絞れるが池は選べない",
            "limits": ["チェーンの状態からの計算で、取引そのものの実行（simulateTransaction）ではない。Token-2022 の送金手数料・フック・凍結は見ていない",
                       "Raydium AMM v4 は板に出ている分（open orders）を数えていない。Meteora DAMM v2 は手数料の時間割（fee scheduler）を見ず、一覧の base_fee を使った",
                       "1 つの組で調べる池は残高の多い順に 3 つまで。4 つ以上ある組で 2 つ通らなければ undetermined",
                       "Raydium の compute/swap-base-in（https://transaction-v1.raydium.io/compute/swap-base-in）は動くが、経路が複数の池にまたがり池を選べないので使っていない"]},
        "evidence": [ev("conn_test", "Raydium・Orca・Meteora（DLMM・DAMM v2・DAMM v1）・Saros・Phoenix の池の一覧 API", LISTS),
                     ev("onchain_state", "Solana の公開 RPC の getMultipleAccounts（api.mainnet-beta.solana.com）", RPC_STAT),
                     ev("official_spec", "式と口座の並びの出典", SPEC),
                     ev("simulation", "Jupiter の見積もり https://lite-api.jup.ag/swap/v1/quote（dexes・onlyDirectRoutes）", JSTAT)],
        "pairs": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "sim_solana_more.json"          # quick のときは COVERAGE_OUT を別の場所にして動かす
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)
    print(json.dumps({k: v for k, v in out.items() if k not in ("pairs", "evidence", "method", "lists_not_found")}, ensure_ascii=False, indent=1)[:6000])


# =====================================================================================================================
# 2 回目（resolve）：1 回目で undetermined だった組の池を、チェーンの口座だけで判定する（Jupiter の回数制限に頼らない）。
#   ・Meteora DAMM v2：流動性は 2^128 の物差し（Δb = L·Δ√P >> 128。出典 SPEC2["damm2"]）。1 回目は 2^64 で割って切り捨てていたので、割らずに計算する。
#   ・Orca Whirlpool／Raydium CLMM：今の刻みの流動性が 0 でも、刻みの配列（tick array）を読み、次の刻みをまたいだ先で計算する。
#   ・Meteora DLMM：ビンの配列（bin array）を読み、今のビンとその先のビンの残高から計算する（ビンの中は定和：out = in × 値段）。
#   ・Meteora DAMM v1：池の持ち分（金庫の LP）× 金庫の残高 ÷ LP の総数 で池の残高を出し、定積の式で計算する（安定型の曲線は未対応）。
#   ・定積の池のほこり：量を大きくしても 0 になるか（＝出る側の残高が 1 以下か）まで確かめる。
# 使うのは getMultipleAccounts だけ。組は 1 回目の順（残高の多い順）に進め、途中で JSON に書き戻す（再開できる）。
# 読めなかった池は元のまま残す（前に決まった判定を、読みの失敗で上書きしない）。
# 使い方：python coverage/sim_solana_more.py resolve [調べる組の上限]
# =====================================================================================================================
import hashlib

SPEC2 = {
    "damm2": "https://github.com/MeteoraAg/damm-v2/blob/main/programs/cp-amm/src/liquidity_handler/concentrated_liquidity.rs（get_delta_amount_b_unsigned_unchecked：prod.overflowing_shr(128)）・state/pool.rs",
    "orca_tick_array": "https://github.com/orca-so/whirlpools/blob/main/programs/whirlpool/src/state/tick_array.rs・fixed_tick_array.rs・dynamic_tick_array.rs（PDA の種：\"tick_array\"・池・開始の刻みの文字列。1 配列 88 刻み）",
    "orca_swap": "https://github.com/orca-so/whirlpools/blob/main/programs/whirlpool/src/manager/swap_manager.rs",
    "ray_clmm_tick_array": "https://github.com/raydium-io/raydium-clmm/blob/master/programs/amm/src/states/tick_array.rs（PDA の種：\"tick_array\"・池・開始の刻み（i32 big-endian）。1 配列 60 刻み）・states/pool.rs（tick_array_bitmap）・states/tickarray_bitmap_extension.rs",
    "dlmm": "https://github.com/MeteoraAg/dlmm-sdk/blob/main/programs/lb_clmm/src/state/bin.rs（Bin::swap・get_amount_out：out = in × price >> 64）・state/bin_array.rs（PDA の種：\"bin_array\"・池・番号（i64 little-endian）。1 配列 70 ビン）・state/lb_pair.rs",
    "damm1": "https://github.com/MeteoraAg/damm-v1-sdk/tree/main/programs/dynamic-amm（Pool：a_vault・b_vault・a_vault_lp・b_vault_lp・fees・curve_type）",
    "damm1_vault": "https://github.com/MeteoraAg/vault-sdk/blob/main/programs/vault/src/state.rs（Vault：total_amount・lp_mint・locked_profit_tracker。get_amount_by_share = share × unlocked ÷ lp_supply）",
}
WH_PROG, CL_PROG, LB_PROG = "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc", "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo"
MIN_TICK, MAX_TICK = -443636, 443636
_P = 2 ** 255 - 19
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
RSTAT = {"calls": 0, "errors": 0, "r429": 0, "accounts": 0, "bytes": 0}


def b58d(s):
    n = 0
    for c in s:
        n = n * 58 + AL.index(c)
    return n.to_bytes(32, "big")


def on_curve(b):
    """ed25519 の曲線上の点か（PDA は曲線の外でなければならない）。"""
    y = int.from_bytes(b, "little") & ((1 << 255) - 1)
    if y >= _P:
        return False
    u, v = (y * y - 1) % _P, (_D * y * y + 1) % _P
    x2 = u * pow(v, _P - 2, _P) % _P
    return x2 == 0 or pow(x2, (_P - 1) // 2, _P) == 1


def pda(seeds, prog):
    """プログラムの派生アドレス（Solana の find_program_address と同じ）。"""
    pb = b58d(prog)
    for bump in range(255, -1, -1):
        h = hashlib.sha256(b"".join(seeds) + bytes([bump]) + pb + b"ProgramDerivedAddress").digest()
        if not on_curve(h):
            return b58e(h)
    return None


_RS = requests.Session()
_RLAST = [0.0]


def rpc_get(ids, sl=None):
    """getMultipleAccounts（100 件まで）。返り値：[データ / False（口座なし）]、読めなければ None。大きい読みは間隔を空ける（30 秒 100MB の制限）。"""
    url = RPCS[0][0]
    cfg = {"encoding": "base64"}
    if sl:
        cfg["dataSlice"] = {"offset": 0, "length": sl}
    gap = 0.27 if sl and sl <= 2000 else 0.7
    for attempt in range(6):
        d = gap - (time.time() - _RLAST[0])
        if d > 0:
            time.sleep(d)
        _RLAST[0] = time.time()
        try:
            RSTAT["calls"] += 1
            r = _RS.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "getMultipleAccounts", "params": [ids, cfg]}, timeout=60, headers=H)
            if r.status_code == 429:
                RSTAT["r429"] += 1
                time.sleep(min(30, 4 * (attempt + 1)))
                continue
            v = r.json()["result"]["value"]
            out = [base64.b64decode(x["data"][0]) if x else False for x in v]
            RSTAT["accounts"] += len(ids)
            RSTAT["bytes"] += len(r.content)
            return out
        except Exception:  # noqa: BLE001
            RSTAT["errors"] += 1
            time.sleep(min(30, 3 * (attempt + 1)))
    return None


def read_many(items):
    """items: [(口座, 切り出す長さ or None)] → {口座: データ / False / None（読めず）}"""
    by = {}
    for a, sl in items:
        if a:
            by.setdefault(sl, {})[a] = 1
    out = {}
    for sl, ids in by.items():
        ids = list(ids)
        for i in range(0, len(ids), 100):
            part = ids[i:i + 100]
            r = rpc_get(part, sl)
            for j, a in enumerate(part):
                out[a] = None if r is None else r[j]
    return out


def i128(d, o):
    return int.from_bytes(d[o:o + 16], "little", signed=True)


def cl_walk(sp, liq, tick_cur, ticks, lo_known, hi_known, none_below, none_above, fee):
    """集中流動性の池：刻みをまたいで両方向の swap を計算する。ticks＝{刻み: liquidity_net}（読めた配列の中の、使われている刻み）。
    lo_known・hi_known＝刻みの情報が全部そろっている範囲。none_below・none_above＝その外に使われている刻みが無いと確かめたか。
    返り値 (下向きの結果, 上向きの結果)。結果は dict（通った）／False（どの量でも出ない）／None（分からない）。"""
    f = min(max(fee or 0, 0), 0.99)

    def down():
        s, l, acc_in = sp, liq, 0
        below = sorted((t for t in ticks if t <= tick_cur), reverse=True)
        for t in below + [None]:
            if t is None:
                sb = tick_sqrt(max(lo_known, MIN_TICK))
            else:
                sb = tick_sqrt(t)
            if sb < s and l > 0:
                for st in (max(sb, s - max(1, s // 20000)), sb):
                    o = int((l * (s - st) >> 64) * (1 - f))
                    if o >= 1:
                        return {"a_in": int((acc_in + l * Q64 * (s - st) // (s * st) + 1) / (1 - f)) + 1, "b_out": o}
                acc_in += l * Q64 * (s - sb) // (s * sb) + 1
            if t is None:
                break
            if sb < s:
                s = sb
            l = max(0, l - ticks[t])
        return False if none_below else None

    def up():
        s, l, acc_in = sp, liq, 0
        above = sorted(t for t in ticks if t > tick_cur)
        for t in above + [None]:
            if t is None:
                sb = tick_sqrt(min(hi_known, MAX_TICK))
            else:
                sb = tick_sqrt(t)
            if sb > s and l > 0:
                for st in (min(sb, s + max(1, s // 20000)), sb):
                    o = int((l * Q64 * (st - s) // (s * st)) * (1 - f))
                    if o >= 1:
                        return {"b_in": int((acc_in + (l * (st - s) >> 64) + 1) / (1 - f)) + 1, "a_out": o}
                acc_in += (l * (sb - s) >> 64) + 1
            if t is None:
                break
            if sb > s:
                s = sb
            l = max(0, l + ticks[t])
        return False if none_above else None
    return down(), up()


def merge_dirs(dn, upq, extra=None):
    """両方向の結果 → (ok, 理由, q)"""
    if dn is False or upq is False:
        return False, "刻みの配列を読んだが、片方の向きに流動性が無い（どの量でも出る量が 0）", None
    if dn is None or upq is None:
        return None, "読んだ刻みの配列の範囲に流動性が無い（もっと遠い配列を読まないと分からない）", None
    q = {**dn, **upq}
    if extra:
        q.update(extra)
    return True, None, q


def cp_any(ra, rb, fee):
    """定積の池：量を変えて両方向を計算。どの量でも 0 なら False。"""
    if ra <= 1 or rb <= 1:
        return False, "出る側の残高が 1 以下（どの量を入れても出る量が 0）", None
    f = min(max(fee or 0, 0), 0.99)
    res = {}
    for key_in, key_out, rin, rout in (("a_in", "b_out", ra, rb), ("b_in", "a_out", rb, ra)):
        got = None
        for amt in (rin // 10000, rin // 100, rin, rin * 100, rin * 10 ** 6, 1 << 62):
            amt = min(max(1, amt), 1 << 62)
            ai = int(amt * (1 - f))
            o = ai * rout // (rin + ai) if ai > 0 else 0
            if o >= 1:
                got = (amt, o)
                break
        if not got:
            return False, "どの量を入れても出る量が 0（残高が小さすぎる）", None
        res[key_in], res[key_out] = got
    return True, None, res


def parse_whirl_array(d, pool_b):
    """Whirlpool の刻みの配列（固定長・可変長）→ (開始の刻み, {番号: liquidity_net}) / None"""
    if len(d) == 9988:
        if d[9956:9988] != pool_b:
            return None
        start = struct.unpack_from("<i", d, 8)[0]
        return start, {i: i128(d, 12 + 113 * i + 1) for i in range(88) if d[12 + 113 * i]}
    if len(d) >= 148 and d[12:44] == pool_b:
        start = struct.unpack_from("<i", d, 8)[0]
        out, o = {}, 60
        for i in range(88):
            if o >= len(d):
                return None
            if d[o]:
                out[i] = i128(d, o + 1)
                o += 113
            else:
                o += 1
        return start, out
    return None


def bits_of(words):
    return [i for i in range(len(words) * 64) if words[i // 64] >> (i % 64) & 1]


def resolve_chunk(entries, nowts):
    """entries: [池の記録（dict）]。口座を読み、決まったものだけ記録を書き換える。"""
    SL = {"orca": 245, "ray_clmm": 1032, "ray_cpmm": 413, "ray_amm": 464, "damm2": 490, "dlmm": 712, "damm1": 880}
    acc = read_many([(e["pool"], SL[e["venue"]]) for e in entries])
    ctx, need2 = {}, []

    def done(e, ok, why, q=None, method="onchain_formula_r2"):
        e["ok"] = ok
        e["method"] = method
        e["r2"] = 1
        e.pop("why", None)
        e.pop("why2", None)
        e.pop("q", None)
        if why:
            e["why"] = why
        if q:
            e["q"] = q

    for e in entries:
        d = acc.get(e["pool"])
        v, pid = e["venue"], e["pool"]
        if d is None:
            continue                      # 読めなかった：元のまま
        if d is False:
            done(e, False, "池の口座がチェーンに無い（閉じられた）")
            continue
        try:
            pb = b58d(pid)
            if v == "orca":
                if len(d) < 245:
                    continue
                sp_, liq, tick, spacing = u128(d, 65), u128(d, 49), struct.unpack_from("<i", d, 81)[0], struct.unpack_from("<H", d, 41)[0]
                span = spacing * 88
                st = (tick // span) * span
                arrs = [(k, pda([b"tick_array", pb, str(st + k * span).encode()], WH_PROG)) for k in (-2, -1, 0, 1, 2)
                        if MIN_TICK - span < st + k * span <= MAX_TICK]
                ctx[pid] = {"sp": sp_, "liq": liq, "tick": tick, "spacing": spacing, "st": st, "span": span, "arrs": arrs, "pb": pb,
                            "fee": struct.unpack_from("<H", d, 45)[0] / 1e6, "va": b58e(d[133:165]), "vb": b58e(d[213:245]),
                            "ma": b58e(d[101:133]), "mb": b58e(d[181:213])}
                need2 += [(a, None) for _, a in arrs] + [(ctx[pid]["va"], 72), (ctx[pid]["vb"], 72)]
            elif v == "ray_clmm":
                if len(d) < 1032:
                    continue
                if d[389] & 16:
                    done(e, False, "池の状態で swap が止められている（status の 5 番目のビット）")
                    continue
                sp_, liq, tick, spacing = u128(d, 253), u128(d, 237), struct.unpack_from("<i", d, 269)[0], struct.unpack_from("<H", d, 235)[0]
                if not spacing:
                    continue
                span = spacing * 60
                cur = tick // span + 512
                bits = bits_of(struct.unpack_from("<16Q", d, 904))
                below, above = [b for b in bits if b < cur], [b for b in bits if b > cur]
                pick_ = ([below[-1]] if below else []) + ([cur] if cur in bits else []) + ([above[0]] if above else [])
                arrs = [(b, pda([b"tick_array", pb, struct.pack(">i", (b - 512) * span)], CL_PROG)) for b in pick_]
                # ビットの表（±512 配列）の外に刻みがありうるのは、刻みの幅が小さいときだけ。そのときは拡張の表を読む
                ext = pda([b"pool_tick_array_bitmap_extension", pb], CL_PROG) if 512 * span < MAX_TICK else None
                cfg = b58e(d[9:41])
                ctx[pid] = {"sp": sp_, "liq": liq, "tick": tick, "spacing": spacing, "span": span, "cur": cur, "arrs": arrs, "ext": ext, "cfg": cfg,
                            "more_below": len(below) > 1, "more_above": len(above) > 1, "pb": pb, "ma": b58e(d[73:105]), "mb": b58e(d[105:137])}
                need2 += [(a, None) for _, a in arrs] + [(cfg, 60)] + ([(ext, None)] if ext else [])
            elif v == "damm2":
                if len(d) < 482:
                    continue
                if d[481] != 0:
                    done(e, False, "池の状態が無効（pool_status が 0 でない）")
                    continue
                L, lo, hi, sp_ = u128(d, 360), max(1, u128(d, 424)), u128(d, 440), u128(d, 456)
                cliff = struct.unpack_from("<Q", d, 8)[0]
                f = cliff / 1e9 if 0 < cliff < 10 ** 9 else 0.0
                if L == 0:
                    done(e, False, "池の流動性が 0（liquidity が 0。どの量でも出る量が 0）")
                    continue
                if not (lo <= sp_ <= hi):
                    done(e, None, "値段が範囲の外にある（口座の値が想定と違う）")
                    continue
                full_b, full_a = L * (sp_ - lo) >> 128, (L * (hi - sp_) // (sp_ * hi)) if hi > sp_ else 0
                if int(full_b * (1 - f)) < 1 or int(full_a * (1 - f)) < 1:
                    done(e, False, "値段の端まで動かしても出る量が 0（流動性が小さすぎる。どの量でも 0）")
                    continue
                q = {}
                for st in (max(lo, sp_ - max(1, sp_ // 20000)), lo):
                    o = int((L * (sp_ - st) >> 128) * (1 - f))
                    if o >= 1:
                        q["a_in"], q["b_out"] = int((L * (sp_ - st) // (sp_ * st) + 1) / (1 - f)) + 1, o
                        break
                for st in (min(hi, sp_ + max(1, sp_ // 20000)), hi):
                    o = int((L * (st - sp_) // (sp_ * st)) * (1 - f))
                    if o >= 1:
                        q["b_in"], q["a_out"] = int(((L * (st - sp_) >> 128) + 1) / (1 - f)) + 1, o
                        break
                if len(q) == 4:
                    q.update({"mint_a": b58e(d[168:200]), "mint_b": b58e(d[200:232]), "fee": f})
                    done(e, True, None, q)
            elif v == "ray_cpmm":
                if len(d) < 413:
                    continue
                if d[329] & 4:
                    done(e, False, "池の状態で swap が止められている（status の 3 番目のビット）")
                    continue
                if struct.unpack_from("<Q", d, 373)[0] > nowts:
                    done(e, False, "まだ開いていない（open_time が先）")
                    continue
                f_, c_ = struct.unpack_from("<4Q", d, 341), struct.unpack_from("<2Q", d, 397)
                ctx[pid] = {"va": b58e(d[72:104]), "vb": b58e(d[104:136]), "suba": f_[0] + f_[2] + c_[0], "subb": f_[1] + f_[3] + c_[1], "fee": 0.0025,
                            "ma": b58e(d[168:200]), "mb": b58e(d[200:232])}
                need2 += [(ctx[pid]["va"], 72), (ctx[pid]["vb"], 72)]
            elif v == "ray_amm":
                if len(d) < 464:
                    continue
                u = struct.unpack_from("<32Q", d, 0)
                if u[0] not in (1, 6, 7):
                    done(e, False, f"池の状態が swap できない値（status={u[0]}）")
                    continue
                if u[28] > nowts:
                    done(e, False, "まだ開いていない（poolOpenTime が先）")
                    continue
                ctx[pid] = {"va": b58e(d[336:368]), "vb": b58e(d[368:400]), "suba": u[24], "subb": u[25], "fee": (u[22] / u[23]) if u[23] else 0.0025,
                            "ma": b58e(d[400:432]), "mb": b58e(d[432:464])}
                need2 += [(ctx[pid]["va"], 72), (ctx[pid]["vb"], 72)]
            elif v == "dlmm":
                if len(d) < 712:
                    continue
                if d[82] != 0:
                    done(e, False, "池の状態が無効（status が 0 でない）")
                    continue
                act, step = struct.unpack_from("<i", d, 76)[0], struct.unpack_from("<H", d, 80)[0]
                idx = act // 70
                bits = [b - 512 for b in bits_of(struct.unpack_from("<16Q", d, 584))]
                below, above = [b for b in bits if b < idx], [b for b in bits if b > idx]
                f = min(0.5, struct.unpack_from("<H", d, 8)[0] * step * 10 * (10 ** d[38] if d[38] < 6 else 1) / 1e9)
                ctx[pid] = {"act": act, "idx": idx, "below": below[-2:], "above": above[:2], "more_below": len(below) > 2, "more_above": len(above) > 2,
                            "edge": abs(idx) >= 510, "pb": pb, "fee": f, "rx": b58e(d[152:184]), "ry": b58e(d[184:216]),
                            "pfx": struct.unpack_from("<Q", d, 216)[0], "pfy": struct.unpack_from("<Q", d, 224)[0],
                            "ma": b58e(d[88:120]), "mb": b58e(d[120:152]), "cur_arr": pda([b"bin_array", pb, struct.pack("<q", idx)], LB_PROG),
                            "ext": pda([b"bitmap", pb], LB_PROG)}
                need2 += [(ctx[pid]["cur_arr"], None), (ctx[pid]["rx"], 72), (ctx[pid]["ry"], 72), (ctx[pid]["ext"], 8)]
            elif v == "damm1":
                if len(d) < 880:
                    continue
                if d[233] == 0:
                    done(e, False, "池が無効（enabled が 0）")
                    continue
                if d[874] != 0:
                    done(e, None, "安定型の曲線（stable）の池。口座からの計算は未対応")
                    continue
                fn, fd = struct.unpack_from("<2Q", d, 330)
                ctx[pid] = {"vault_a": b58e(d[104:136]), "vault_b": b58e(d[136:168]), "lp_a": b58e(d[168:200]), "lp_b": b58e(d[200:232]),
                            "fee": (fn / fd) if fd else 0.0, "ma": b58e(d[40:72]), "mb": b58e(d[72:104])}
                need2 += [(ctx[pid]["vault_a"], 1227), (ctx[pid]["vault_b"], 1227), (ctx[pid]["lp_a"], 72), (ctx[pid]["lp_b"], 72)]
        except Exception as ex:  # noqa: BLE001
            e["r2_error"] = f"{type(ex).__name__}: {str(ex)[:80]}"
    a2 = read_many(need2)

    # 3 回目の読み：DLMM の隣の配列、DAMM v1 の LP の総数
    need3 = []
    for e in entries:
        c = ctx.get(e["pool"])
        if not c:
            continue
        if e["venue"] == "dlmm":
            c["nb"] = [(b, pda([b"bin_array", c["pb"], struct.pack("<q", b)], LB_PROG)) for b in c["below"] + c["above"]]
            cur = a2.get(c["cur_arr"])
            if cur is None:
                continue
            bins = dlmm_bins(cur, c["pb"]) if cur else {}
            has_y = any(y > 0 for i, (x, y, p) in bins.items() if i <= c["act"])
            has_x = any(x > 0 for i, (x, y, p) in bins.items() if i >= c["act"])
            c["bins"] = bins
            if not (has_x and has_y):
                c["want"] = [a for b, a in c["nb"] if (b < c["idx"] and not has_y) or (b > c["idx"] and not has_x)]
                need3 += [(a, None) for a in c["want"]]
        elif e["venue"] == "damm1":
            for k in ("vault_a", "vault_b"):
                vd = a2.get(c[k])
                if vd:
                    c[k + "_lpmint"] = b58e(vd[115:147])
                    need3.append((c[k + "_lpmint"], 82))
    a3 = read_many(need3)

    for e in entries:
        c = ctx.get(e["pool"])
        if not c:
            continue
        v = e["venue"]
        try:
            if v in ("ray_cpmm", "ray_amm"):
                a, b = a2.get(c["va"]), a2.get(c["vb"])
                if a is None or b is None:
                    continue
                if a is False or b is False:
                    done(e, False, "金庫の口座がチェーンに無い")
                    continue
                ra, rb = struct.unpack_from("<Q", a, 64)[0] - c["suba"], struct.unpack_from("<Q", b, 64)[0] - c["subb"]
                ok, why, q = cp_any(ra, rb, c["fee"])
                if q:
                    q.update({"mint_a": c["ma"], "mint_b": c["mb"]})
                done(e, ok, why, q)
            elif v == "orca":
                datas = [(k, a2.get(a)) for k, a in c["arrs"]]
                if any(x is None for _, x in datas):
                    continue
                ticks = {}
                bad = False
                for k, x in datas:
                    if x is False:
                        continue                # 配列の口座が無い＝その範囲に使われている刻みは無い
                    pr = parse_whirl_array(x, c["pb"])
                    if pr is None:
                        bad = True
                        break
                    for i, net in pr[1].items():
                        ticks[pr[0] + i * c["spacing"]] = net
                if bad:
                    e["r2_error"] = "刻みの配列の形が読めない"
                    continue
                ks = [k for k, _ in c["arrs"]]
                lo_known, hi_known = c["st"] + min(ks) * c["span"], c["st"] + (max(ks) + 1) * c["span"]
                va, vb = a2.get(c["va"]), a2.get(c["vb"])
                bal_a = struct.unpack_from("<Q", va, 64)[0] if va else None
                bal_b = struct.unpack_from("<Q", vb, 64)[0] if vb else None
                # 下向き（A を入れて B が出る）は、今より下の流動性＝金庫 B の残高が要る。残高が 0 なら、遠くにも流動性は無い
                dn, upq = cl_walk(c["sp"], c["liq"], c["tick"], ticks, lo_known, hi_known,
                                  lo_known <= MIN_TICK or bal_b == 0, hi_known >= MAX_TICK or bal_a == 0, c["fee"])
                ok, why, q = merge_dirs(dn, upq, {"mint_a": c["ma"], "mint_b": c["mb"], "fee": c["fee"]})
                done(e, ok, why, q)
            elif v == "ray_clmm":
                datas = [(b, a2.get(a)) for b, a in c["arrs"]]
                cfg = a2.get(c["cfg"])
                ext = a2.get(c["ext"]) if c["ext"] else False
                if any(x is None for _, x in datas) or cfg is None or ext is None:
                    continue
                fee = struct.unpack_from("<I", cfg, 47)[0] / 1e6 if cfg and len(cfg) >= 51 else 0.0025
                ticks = {}
                for b, x in datas:
                    if not x or len(x) < 44 + 168 * 60 or x[8:40] != c["pb"]:
                        continue
                    for i in range(60):
                        o = 44 + 168 * i
                        if u128(x, o + 20):
                            ticks[struct.unpack_from("<i", x, o)[0]] = i128(x, o + 4)
                bs = [b for b, _ in c["arrs"]]
                lo_b, hi_b = min(bs + [c["cur"]]), max(bs + [c["cur"]])
                ext_pos = bool(ext) and len(ext) >= 1832 and any(ext[40:936])
                ext_neg = bool(ext) and len(ext) >= 1832 and any(ext[936:1832])
                # ビットの表で、読んだ配列より外に立っているビットが無く、拡張の表も空なら、その外に刻みは無い
                none_below = (not c["more_below"]) and not ext_neg
                none_above = (not c["more_above"]) and not ext_pos
                lo_known = MIN_TICK if none_below else (lo_b - 512) * c["span"]
                hi_known = MAX_TICK if none_above else (hi_b - 512 + 1) * c["span"]
                dn, upq = cl_walk(c["sp"], c["liq"], c["tick"], ticks, lo_known, hi_known, none_below, none_above, fee)
                ok, why, q = merge_dirs(dn, upq, {"mint_a": c["ma"], "mint_b": c["mb"], "fee": fee})
                done(e, ok, why, q)
            elif v == "dlmm":
                if "bins" not in c:
                    continue
                bins = dict(c["bins"])
                miss = False
                for a in c.get("want", []):
                    x = a3.get(a)
                    if x is None:
                        miss = True
                    elif x:
                        bins.update(dlmm_bins(x, c["pb"]))
                if miss:
                    continue
                rx, ry = a2.get(c["rx"]), a2.get(c["ry"])
                ysrc = sorted((i for i, (x, y, p) in bins.items() if i <= c["act"] and y > 0 and p > 0), reverse=True)
                xsrc = sorted(i for i, (x, y, p) in bins.items() if i >= c["act"] and x > 0 and p > 0)
                f = c["fee"]
                q = {}
                if ysrc:
                    x_, y_, p_ = bins[ysrc[0]]
                    o = min(y_, max(y_ // 10000, 1000, 1000 * p_ >> 64))      # 入れる量が 1000 単位より小さくならないようにする（丸めの影響を避ける）
                    q["a_in"], q["b_out"] = int(((o << 64) // p_ + 1) / (1 - f)) + 1, o
                if xsrc:
                    x_, y_, p_ = bins[xsrc[0]]
                    o = min(x_, max(x_ // 10000, 1000, (1000 << 64) // p_))
                    q["b_in"], q["a_out"] = int(((o * p_ >> 64) + 1) / (1 - f)) + 1, o
                if len(q) == 4:
                    q.update({"mint_a": c["ma"], "mint_b": c["mb"], "fee": f, "bins": [ysrc[0], xsrc[0]], "active": c["act"]})
                    done(e, True, None, q)
                    continue
                # 片方が見つからない：金庫（reserve）の残高が手数料の取り置き以下なら、その側の流動性はどこにも無い
                no_y = bool(ry) and struct.unpack_from("<Q", ry, 64)[0] <= c["pfy"]
                no_x = bool(rx) and struct.unpack_from("<Q", rx, 64)[0] <= c["pfx"]
                ext = a2.get(c["ext"])                 # ビットの表の拡張（±512 配列の外）。口座が無ければ、外に配列は無い
                far_y = c["more_below"] or ext is not False
                far_x = c["more_above"] or ext is not False
                if (not ysrc and (no_y or not far_y)) or (not xsrc and (no_x or not far_x)):
                    done(e, False, "ビンの配列を読んだが、片方の向きに残高が無い（どの量でも出る量が 0）")
                else:
                    done(e, None, "読んだビンの配列（今の配列と前後 2 つずつ）に残高が無い（もっと遠い配列を読まないと分からない）")
            elif v == "damm1":
                res = []
                for k, lpk in (("vault_a", "lp_a"), ("vault_b", "lp_b")):
                    vd, la = a2.get(c[k]), a2.get(c[lpk])
                    mint = a3.get(c.get(k + "_lpmint")) if c.get(k + "_lpmint") else None
                    if vd is None or la is None or mint is None:
                        res = None
                        break
                    if not vd or not la or not mint:
                        res.append(0)
                        continue
                    total = struct.unpack_from("<Q", vd, 11)[0]
                    lp_locked, last_report, degr = struct.unpack_from("<QqQ", vd, 1203)
                    dur = max(0, nowts - last_report)
                    ratio = max(0, 10 ** 12 - dur * degr)
                    unlocked = total - lp_locked * ratio // 10 ** 12
                    sup = struct.unpack_from("<Q", mint, 36)[0]
                    res.append(struct.unpack_from("<Q", la, 64)[0] * unlocked // sup if sup else 0)
                if res is None:
                    continue
                ok, why, q = cp_any(res[0], res[1], c["fee"])
                if q:
                    q.update({"mint_a": c["ma"], "mint_b": c["mb"], "fee": c["fee"]})
                done(e, ok, why, q)
        except Exception as ex:  # noqa: BLE001
            e["r2_error"] = f"{type(ex).__name__}: {str(ex)[:80]}"


def dlmm_bins(d, pool_b):
    """DLMM のビンの配列 → {ビンの番号: (X の残高, Y の残高, 値段 Q64)}"""
    if not d or len(d) < 56 + 144 * 70 or d[24:56] != pool_b:
        return {}
    idx = struct.unpack_from("<q", d, 8)[0]
    out = {}
    for j in range(70):
        o = 56 + 144 * j
        x, y = struct.unpack_from("<2Q", d, o)
        if x or y:
            out[idx * 70 + j] = (x, y, u128(d, o + 16))
    return out


def rejudge(row):
    plist = row.get("pools") or []
    seenj, ok_n = set(), 0
    for e in plist:
        if e["ok"] is True:
            if e.get("method") == "jupiter_single_dex":
                if e["venue"] in seenj:
                    continue
                seenj.add(e["venue"])
            ok_n += 1
    if ok_n >= 2:
        return "can", "両方向の試算が通った池が 2 つ以上"
    maybe = sum(1 for e in plist if e["ok"] is not False)
    if row.get("n_pools", len(plist)) <= len(plist) and maybe < 2:
        return "cannot", "全部の池を調べ、swap が通りうる池が 2 つに満たない"
    if maybe < 2:
        return "undetermined", "調べた池では足りない（この組には、まだ調べていない池が残っている）"
    return "undetermined", next((e.get("why") for e in plist if e["ok"] is None and e.get("why")), "試算の結果が出ない池がある")


def write_out(d):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "sim_solana_more.json"
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)


def recount(d):
    cnt = {"can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0}
    for r in d["pairs"]:
        cnt[r["status"]] += 1
    d.update({"examined": cnt["can"] + cnt["cannot"] + cnt["undetermined"], "can": cnt["can"], "cannot": cnt["cannot"],
              "undetermined": cnt["undetermined"], "unexamined": cnt["unexamined"]})
    return cnt


def ray_quote(inp, out, amt, pool):
    try:
        r = requests.get("https://transaction-v1.raydium.io/compute/swap-base-in", params={"inputMint": inp, "outputMint": out, "amount": amt,
                         "slippageBps": 50, "txVersion": "V0"}, timeout=20, headers=H)
        time.sleep(0.6)
        j = r.json()
        dd = j.get("data") or {}
        rp = dd.get("routePlan") or []
        if len(rp) == 1 and rp[0].get("poolId") == pool:
            return int(dd.get("outputAmount") or 0), None
        return 0, ("経路がこの池 1 つではない" if rp else str(j.get("msg") or r.status_code)[:60])
    except Exception as ex:  # noqa: BLE001
        return 0, type(ex).__name__


def cross_check2(d, per_venue=12):
    """2 回目に通った池を、場所ごとに Jupiter の見積もり（その DEX だけ・直接の経路・同じ量）と比べる。"""
    lab = {"orca": "Whirlpool", "ray_clmm": "Raydium CLMM", "ray_cpmm": "Raydium CP", "ray_amm": "Raydium", "damm2": "Meteora DAMM v2",
           "dlmm": "Meteora DLMM", "damm1": "Meteora"}
    global JUP_END
    JUP_END = time.time() - T0 + 1500
    rows, seen = [], {}
    for r in d["pairs"]:
        ps = r.get("pools") or []
        if r.get("n_pools") != len(ps):
            continue
        for e in ps:
            v = e["venue"]
            if e.get("method") != "onchain_formula_r2" or e["ok"] is not True or v not in lab or seen.get(v, 0) >= per_venue:
                continue
            if sum(1 for x in ps if x["venue"] == v) != 1 or (e.get("tvl_usd") or 0) < 50:
                continue
            q = e["q"]
            seen[v] = seen.get(v, 0) + 1
            o1, e1 = jup(q["mint_a"], q["mint_b"], q["a_in"], lab[v])
            o2, e2 = jup(q["mint_b"], q["mint_a"], q["b_in"], lab[v])
            src = "jupiter"
            if not o1 and not o2 and v == "orca":          # Jupiter が扱わない池は、Orca 自身の見積もり API（池 1 つの経路）と比べる
                p1, x1, e1 = orca_quote(q["mint_a"], q["mint_b"], q["a_in"])
                p2, x2, e2 = orca_quote(q["mint_b"], q["mint_a"], q["b_in"])
                o1, o2, src = (x1 if p1 == e["pool"] else 0), (x2 if p2 == e["pool"] else 0), "orca_quote_api"
            if not o1 and not o2 and v.startswith("ray_"):  # Raydium 自身の compute API（経路がこの池 1 つのときだけ）
                o1, e1 = ray_quote(q["mint_a"], q["mint_b"], q["a_in"], e["pool"])
                o2, e2 = ray_quote(q["mint_b"], q["mint_a"], q["b_in"], e["pool"])
                src = "raydium_compute_api"
            rows.append({"venue": v, "pool": e["pool"], "a_in": q["a_in"], "onchain_b_out": q["b_out"], "jupiter_b_out": o1 or None,
                         "ratio_ab": round(o1 / q["b_out"], 4) if o1 else None, "b_in": q["b_in"], "onchain_a_out": q["a_out"],
                         "jupiter_a_out": o2 or None, "ratio_ba": round(o2 / q["a_out"], 4) if o2 else None, "quote_source": src, "jupiter_error": e1 or e2})
        if len(seen) == len(lab) and all(n >= per_venue for n in seen.values()):
            break
    by = {}
    for x in rows:
        b = by.setdefault(x["venue"], {"sampled": 0, "directions_answered": 0, "within_2pct": 0})
        b["sampled"] += 1
        for k in ("ratio_ab", "ratio_ba"):
            if x[k] is not None:
                b["directions_answered"] += 1
                b["within_2pct"] += 1 if abs(x[k] - 1) <= 0.02 else 0
    return {"note": "2 回目に通った池の、チェーンからの計算と見積もり（Jupiter：同じ DEX だけ・直接の経路・同じ量。Jupiter が答えないときは Orca・Raydium 自身の API）の比。池が 1 つだけの場所・残高 50 ドル以上から、残高の多い順に取った",
            "by_venue": by, "rows": rows}


def resolve(limit=None):
    d = None
    for _ in range(3):
        d = load("sim_solana_more.json")
        if d:
            break
        time.sleep(3)
    if not d:
        raise SystemExit("sim_solana_more.json が読めない")
    before = d.get("round2", {}).get("before") or {k: d.get(k) for k in ("examined", "can", "cannot", "undetermined", "unexamined")}
    SUP = {"orca", "ray_clmm", "ray_cpmm", "ray_amm", "damm2", "dlmm", "damm1"}
    todo = [r for r in d["pairs"] if r["status"] == "undetermined" and any(e["ok"] is None and not e.get("r2") and e["venue"] in SUP for e in r.get("pools") or [])]
    if limit:
        todo = todo[:limit]
    print("2 回目：調べる組", len(todo), flush=True)
    CH, done_pairs, last_save = 1500, 0, time.time()
    stat = {"pools_tried": 0, "pools_true": 0, "pools_false": 0, "pools_unknown": 0, "pools_unread": 0}
    for i in range(0, len(todo), CH):
        part = todo[i:i + CH]
        ents = [e for r in part for e in r["pools"] if e["ok"] is None and not e.get("r2") and e["venue"] in SUP]
        resolve_chunk(ents, int(time.time()))
        for e in ents:
            stat["pools_tried"] += 1
            if not e.get("r2"):
                stat["pools_unread"] += 1
            else:
                stat["pools_true" if e["ok"] is True else "pools_false" if e["ok"] is False else "pools_unknown"] += 1
        for r in part:
            st, why = rejudge(r)
            if r["status"] == "undetermined":           # 決まっていた判定（can・cannot）は変えない
                r["status"], r["reason"] = st, why
        done_pairs += len(part)
        cnt = recount(d)
        print("2 回目", done_pairs, "/", len(todo), "組", round(time.time() - T0), "秒", json.dumps(cnt), json.dumps(stat), json.dumps(RSTAT), flush=True)
        if time.time() - last_save > 600 or i + CH >= len(todo):
            d["round2"] = {**{k: v for k, v in (d.get("round2") or {}).items() if k in ("extend", "orca_far", "runs")},
                           "at": now(), "before": before, "after": cnt, "pools": dict(stat), "rpc": dict(RSTAT), "finished": i + CH >= len(todo)}
            write_out(d)
            last_save = time.time()
    cnt = recount(d)
    cc = cross_check2(d)
    by_reason = {}
    for r in d["pairs"]:
        if r["status"] == "undetermined":
            by_reason[r["reason"]] = by_reason.get(r["reason"], 0) + 1
    keep = {k: v for k, v in (d.get("round2") or {}).items() if k in ("extend", "orca_far", "runs")}
    keep["runs"] = (keep.get("runs") or []) + [{"at": now(), "seconds": round(time.time() - T0), "pairs": len(todo), "pools": dict(stat), "rpc": dict(RSTAT)}]
    d["round2"] = {**keep, "at": now(), "seconds": round(time.time() - T0), "before": before, "after": cnt, "pools": {**d.get("round2", {}).get("pools_total", {}), **stat},
                   "rpc": dict(RSTAT), "finished": True, "cross_check": cc, "jupiter": dict(JSTAT),
                   "undetermined_by_reason": dict(sorted(by_reason.items(), key=lambda kv: -kv[1])),
                   "method": {
                       "onchain_formula_r2": "getMultipleAccounts だけで、池・金庫・刻みの配列・ビンの配列を読み、公式の式で両方向を計算（刻み・ビンをまたぐ）",
                       "damm2_scaling": "DAMM v2 の liquidity は 2^128 の物差し（Δb = L·Δ√P >> 128、Δa = L·Δ√P ÷ (√Pa·√Pb)）。1 回目の『2^64 で割る』は物差しとしては合っていたが、切り捨てで小さい池が 0 になっていた。2 回目は割らずに計算",
                       "limits": ["Orca は今の配列と前後 2 つずつ（公式の swap が 1 回で渡せる範囲）だけ読む。その外は、金庫の残高が 0 のときだけ『無い』と決める",
                                  "Raydium CLMM は池のビットの表（±512 配列）と拡張の表で、使われている配列を選んで読む",
                                  "DLMM は今の配列と、ビットの表で立っている前後 2 つずつまで。手数料は基本の分だけ（変動の分は入れていない）",
                                  "DAMM v1 は定積の池だけ。安定型（stable）は未対応。金庫が貸し出し中で引き出せない場合は見ていない",
                                  "Token-2022 の送金手数料・フック・凍結は見ていない。取引の実行（simulateTransaction）ではない"]},
                   "spec": SPEC2}
    d["at"] = now()
    d["evidence"] = [x for x in d.get("evidence", []) if x.get("source") != "2 回目：式と口座の並びの出典"] + [
        ev("official_spec", "2 回目：式と口座の並びの出典", SPEC2)]
    write_out(d)
    print(json.dumps({"before": before, "after": cnt, "pools": stat, "cross_check": cc["by_venue"], "undetermined_by_reason": d["round2"]["undetermined_by_reason"]},
                     ensure_ascii=False, indent=1)[:5000])


def rejudge_all():
    """池を全部調べ終えたのに、前の回の理由のまま undetermined で残っている組を、今の池の結果で判定し直す（通信なし）。"""
    d = load("sim_solana_more.json")
    for r in d["pairs"]:
        if r["status"] == "undetermined":
            r["status"], r["reason"] = rejudge(r)
    cnt = recount(d)
    d.setdefault("round2", {})["after"] = cnt
    d["at"] = now()
    write_out(d)
    print(json.dumps(cnt), flush=True)


def extend(cap=30):
    """まだ undetermined の組に、1 回目で調べなかった池（残高の順で 4 つ目から）を足す。一覧を読み直す。足した池は resolve が調べる。"""
    d = load("sim_solana_more.json")
    if not d:
        raise SystemExit("sim_solana_more.json が読めない")
    th = [threading.Thread(target=f, args=a) for f, a in (
        (list_raydium, ()), (list_orca, ()), (list_damm1, ()), (list_small, ()),
        (list_meteora, ("meteora_dlmm", "dlmm", "https://dlmm.datapi.meteora.ag/pools")),
        (list_meteora, ("meteora_damm_v2", "damm2", "https://damm-v2.datapi.meteora.ag/pools")))]
    for t in th:
        t.start()
    for t in th:
        t.join()
    print("一覧", json.dumps({k: (v.get("pools"), v.get("complete")) for k, v in LISTS.items()}), round(time.time() - T0), "秒", flush=True)
    bad = [k for k in ("raydium", "orca", "meteora_dlmm", "meteora_damm_v2", "meteora_damm_v1") if not (LISTS.get(k) or {}).get("complete")]
    if bad:
        raise SystemExit(f"一覧が全部は読めなかったので、何も変えない：{bad}")
    added, rows_changed, capped = 0, 0, 0
    for r in d["pairs"]:
        if r["status"] != "undetermined":
            continue
        k = tuple(sorted(r["pair"]))
        fresh = sorted(POOLS.get(k) or [], key=lambda p: -p[2])
        have = {e["pool"] for e in r.get("pools") or []}
        new = [p for p in fresh if p[1] not in have]
        room = max(0, cap - len(have))
        if len(new) > room:
            capped += 1
        for venue, pid, tvl, fee in new[:room]:
            r.setdefault("pools", []).append({"venue": venue, "pool": pid, "tvl_usd": round(tvl, 2), "ok": None, "method": None,
                                              "why": "2 回目で足した池（まだ調べていない）"})
            added += 1
        if new:
            rows_changed += 1
        r["n_pools"] = len(have) + len(new)
    d.setdefault("round2", {})["extend"] = {"at": now(), "pools_added": added, "pairs_with_new_pools": rows_changed, "pairs_over_cap": capped, "cap_pools_per_pair": cap,
                                            "lists": {k: v.get("pools") for k, v in LISTS.items()}}
    d["pools_per_pair_examined"] = f"1 回目は 3、2 回目は {cap} まで"
    write_out(d)
    print(json.dumps(d["round2"]["extend"], ensure_ascii=False), flush=True)


def orca_far(min_spacing=64, limit=None):
    """Orca の池で、前後 2 配列に流動性が見つからなかったもの：全部の刻みの配列の有無を確かめ（1 バイトだけ読む）、ある配列を読んで計算し直す。
    刻みの幅が小さい池は配列の数が多すぎる（幅 1 で 1 万個）ので、min_spacing 以上の池だけ。"""
    d = load("sim_solana_more.json")
    if not d:
        raise SystemExit("sim_solana_more.json が読めない")
    tgt = [(r, e) for r in d["pairs"] if r["status"] == "undetermined" for e in r.get("pools") or []
           if e["venue"] == "orca" and e["ok"] is None and e.get("r2") == 1 and (e.get("why") or "").startswith("読んだ刻みの配列の範囲")]
    if limit:
        tgt = tgt[:limit]
    print("Orca の遠い配列：池", len(tgt), flush=True)
    stat = {"pools": 0, "true": 0, "false": 0, "unknown": 0, "skipped_small_spacing": 0, "unread": 0}
    last_save = time.time()
    for i in range(0, len(tgt), 200):
        part = tgt[i:i + 200]
        acc = read_many([(e["pool"], 245) for _, e in part])
        plan, need = {}, []
        for r, e in part:
            dd = acc.get(e["pool"])
            if not dd or len(dd) < 245:
                stat["unread"] += 1
                continue
            spacing = struct.unpack_from("<H", dd, 41)[0]
            if spacing < min_spacing:
                stat["skipped_small_spacing"] += 1
                continue
            pb, span = b58d(e["pool"]), spacing * 88
            starts = list(range((MIN_TICK // span) * span, MAX_TICK + 1, span))
            arrs = [(st, pda([b"tick_array", pb, str(st).encode()], WH_PROG)) for st in starts]
            plan[e["pool"]] = {"d": dd, "spacing": spacing, "arrs": arrs, "pb": pb}
            need += [(a, 1) for _, a in arrs]
        ex = read_many(need)
        need2 = [(a, None) for c in plan.values() for _, a in c["arrs"] if ex.get(a)]
        full = read_many(need2)
        for r, e in part:
            c = plan.get(e["pool"])
            if not c:
                continue
            stat["pools"] += 1
            if any(ex.get(a) is None for _, a in c["arrs"]) or any(full.get(a) is None for _, a in c["arrs"] if ex.get(a)):
                stat["unread"] += 1
                continue
            ticks, bad = {}, False
            for st, a in c["arrs"]:
                if ex.get(a):
                    pr = parse_whirl_array(full[a], c["pb"])
                    if pr is None:
                        bad = True
                        break
                    for j, net in pr[1].items():
                        ticks[pr[0] + j * c["spacing"]] = net
            if bad:
                stat["unread"] += 1
                continue
            dd = c["d"]
            fee = struct.unpack_from("<H", dd, 45)[0] / 1e6
            dn, upq = cl_walk(u128(dd, 65), u128(dd, 49), struct.unpack_from("<i", dd, 81)[0], ticks, MIN_TICK, MAX_TICK, True, True, fee)
            ok, why, q = merge_dirs(dn, upq, {"mint_a": b58e(dd[101:133]), "mint_b": b58e(dd[181:213]), "fee": fee})
            if ok is None:
                stat["unknown"] += 1
                continue
            e["ok"], e["method"], e["r2"] = ok, "onchain_formula_r2", 2
            e.pop("why", None)
            e.pop("q", None)
            if why:
                e["why"] = "全部の刻みの配列を確かめたが、片方の向きに流動性が無い（どの量でも出る量が 0）"
            if q:
                e["q"] = q
            stat["true" if ok else "false"] += 1
            st_, why_ = rejudge(r)
            if r["status"] == "undetermined":
                r["status"], r["reason"] = st_, why_
        print("Orca 遠い配列", i + len(part), "/", len(tgt), round(time.time() - T0), "秒", json.dumps(stat), json.dumps(RSTAT), flush=True)
        if time.time() - last_save > 600 or i + 200 >= len(tgt):
            cnt = recount(d)
            d.setdefault("round2", {})["orca_far"] = {"at": now(), "min_spacing": min_spacing, **stat}
            d["round2"]["after"] = cnt
            write_out(d)
            last_save = time.time()
    print(json.dumps({"after": recount(d), "orca_far": stat}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "resolve":
        resolve(int(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif mode == "rejudge":
        rejudge_all()
    elif mode == "extend":
        extend()
    elif mode == "orca_far":
        orca_far(int(sys.argv[2]) if len(sys.argv) > 2 else 64, int(sys.argv[3]) if len(sys.argv) > 3 else None)
    else:
        main()
