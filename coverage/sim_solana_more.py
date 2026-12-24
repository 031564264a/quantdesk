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


if __name__ == "__main__":
    main()
