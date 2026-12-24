"""Starknet と Cardano（非 EVM）のアビトラの可否：同じ組が 2 つ以上の DEX にあり、それぞれで両方向の swap の試算が通るか。

読むだけ（署名・送信・注文はしない。鍵は使わない）。出力は data/coverage/sim_starknet_cardano.json。

Starknet の試算（DEX ごと・池を指定）：
  ・JediSwap v1 / 10kSwap … ルーターの get_amounts_out / getAmountsOut を starknet_call（道は 2 トークンだけ＝その組の池）
  ・Nostra … ルーターの get_amounts_out(amount, token_in, [pair])     ・SithSwap … 池の getAmountOut(amount, token_in)
  ・Ekubo … ルーターの quote_swap(池の鍵, 量) を starknet_call（池を 1 つ指定）
  ・Haiko … 市場の unsafe_quote(market_id, is_buy, amount, exact_input, ignore_strategy=false)
  ・JediSwap v2（集中流動性）… 池に見積もりの読み口が無いので、AVNU の見積もりを excludeSources で JediSwapCL だけに絞り、
    返った経路が JediSwapCL の直接 1 本のときだけ数える
Cardano の試算：DexHunter の POST /swap/estimate を blacklisted_dexes で DEX 1 つに絞る（返った splits の dex が全部その DEX のときだけ数える）。
  Minswap の aggregator/estimate は exclude_protocols で絞っても Minswap の池へ流れることがあるので、絞り込みには使わない（実行のたびに確かめて記録）。

量：その池（その DEX）の残高に比例（Starknet は 1 万分の 1、だめなら 100 分の 1。Cardano は 1000 分の 1、だめなら 100 分の 1）。
判定：can＝違う DEX 2 つ以上で両方向の試算が正の値。cannot＝試算がはっきり 0・取り消し。undetermined＝道具から結果が出ない。
使い方：python coverage/sim_starknet_cardano.py [starknet|cardano|all]
"""
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak

from common import UA, ev, load, now, save

OUTFILE = "sim_starknet_cardano.json"
H = {**UA, "Accept": "application/json", "Content-Type": "application/json"}
T0 = time.time()


def log(*a):
    print(f"[{round(time.time() - T0)}s]", *a, file=sys.stderr, flush=True)

# ---------------------------------------------------------------- Starknet
RPC = "https://starknet-rpc.publicnode.com"
SN_CHAIN = 23448594291968334                      # Ekubo の API でのチェーン番号（0x534e5f4d41494e）
JEDI1_F = "0x00dad44c139a476c7a17fc8141e6db680e9abc9f56fe249a105094c44382c2fd"
JEDI1_R = "0x041fd22b238fa21cfcf5dd45a8548974d8263b3a531a60388411c5e230f97023"
TENK_F = "0x01c0a36e26a8f822e0d81f20a5a562b16a8f8a3dfd99801367dd2aea8f1a87a2"
TENK_R = "0x07a6f98c03379b9513ca84cca1373ff452a7462a3b61598f0af5bb27ad7f76d1"
NOSTRA_F = "0x02a93ef8c7679a5f9b1fcf7286a6e1cadf2e9192be4bcb5cb2d1b39062697527"
NOSTRA_R = "0x049ff5b3a7d38e2b50198f408fa8281635b5bc81ee49ab87ac36c8324c214427"
SITH_F = "0xeaf728d8e09bfbe5f11881f848ca647ba41593502347ed2ec5881e46b57a32"
EKUBO_CORE = "0x00000005dd3d2f4429af886cd1a3b08289dbcea99a294197e9eb43b0e0325b4b"
EKUBO_R = "0x0199741822c2dc722f6f605204f35e56dbc23bceed54818168c4c49e4fb8737e"
JEDI2_F = "0x01aa950c9b974294787de8df8880ecf668840a6ab8fa8290bf2952212b375148"
HAIKO = "0x0038925b0bcf4dce081042ca26a96300d9e181b910328db54a6c89e5451503f5"
MYSWAP1 = "0x010884171baf1914edc28d7afb619b40a4051cfae78a094a55d230f19e944a28"
EVENT_CAP_S = 10 * 60          # イベントを読む時間の上限（置かざるを得ない上限。読めなかった区間は記録する）
M128 = (1 << 128) - 1


def selc(name):
    return hex(int(keccak.new(digest_bits=256, data=name.encode()).hexdigest(), 16) & ((1 << 250) - 1))


def nh(x):
    return hex(int(x, 16))


def u256(n):
    return [hex(n & M128), hex(n >> 128)]


def rpc_post(body, timeout=60, tries=5):
    last = None
    for i in range(tries):
        try:
            r = requests.post(RPC, json=body, timeout=timeout, headers=H)
            if r.status_code == 429:
                time.sleep(5 * (i + 1))
                continue
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 + 3 * i)
    raise RuntimeError(f"rpc: {type(last).__name__}")


RPC_CALLS = [0]


def batch(calls, size=40, workers=4):
    """calls: [(to, 関数名, calldata)] → [("ok", 返り値) | ("revert", 文) | ("err", 文)]（順番は同じ）"""
    out = [None] * len(calls)

    def run(idx):
        todo = list(idx)
        for attempt in range(4):
            if not todo:
                return
            body = [{"jsonrpc": "2.0", "id": i, "method": "starknet_call",
                     "params": [{"contract_address": calls[i][0], "entry_point_selector": selc(calls[i][1]), "calldata": calls[i][2]}, "latest"]}
                    for i in todo]
            RPC_CALLS[0] += len(body)
            try:
                res = rpc_post(body)
            except Exception as e:  # noqa: BLE001
                for i in todo:
                    out[i] = ("err", str(e)[:80])
                time.sleep(3)
                continue
            if isinstance(res, dict):
                res = [res]
            again = []
            got = {x.get("id"): x for x in res if isinstance(x, dict)}
            for i in todo:
                x = got.get(i)
                if x is None:
                    out[i] = ("err", "返事なし")
                    again.append(i)
                elif "result" in x:
                    out[i] = ("ok", x["result"])
                else:
                    e = x.get("error") or {}
                    if e.get("code") in (40, 21, 20):          # 契約の取り消し・関数なし・契約なし＝チェーンの答え
                        out[i] = ("revert", (str(e.get("message")) + " " + str(e.get("data"))[:160]))
                    else:
                        out[i] = ("err", str(e)[:120])
                        again.append(i)
            todo = again
            if todo:
                time.sleep(2 + attempt * 2)

    chunks = [range(i, min(i + size, len(calls))) for i in range(0, len(calls), size)]
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(run, chunks))
    return out


def ok(r):
    return r is not None and r[0] == "ok"


def crawl_events(latest, deadline):
    """Ekubo の PoolInitialized・JediSwap v2 の PoolCreated・Haiko の CreateMarket を、ブロックの区間に分けて並行に読む。"""
    sels = [selc("PoolInitialized"), selc("PoolCreated"), selc("CreateMarket")]
    want = {nh(EKUBO_CORE), nh(JEDI2_F), nh(HAIKO)}
    step = 250_000
    ranges = [(a, min(a + step - 1, latest)) for a in range(0, latest + 1, step)]
    evs, done, lock = [], [], threading.Lock()

    def one(rg):
        tok, got = None, []
        while True:
            if time.time() > deadline:
                with lock:
                    done.append({"range": rg, "complete": False, "events": len(got)})
                    evs.extend(got)
                return
            f = {"from_block": {"block_number": rg[0]}, "to_block": {"block_number": rg[1]}, "keys": [sels], "chunk_size": 1000}
            if tok:
                f["continuation_token"] = tok
            try:
                r = rpc_post({"jsonrpc": "2.0", "id": 1, "method": "starknet_getEvents", "params": [f]}, timeout=45, tries=2)
            except Exception:  # noqa: BLE001
                time.sleep(5)
                continue
            if "result" not in r:
                time.sleep(5)
                continue
            got += [e for e in r["result"]["events"] if nh(e["from_address"]) in want]
            tok = r["result"].get("continuation_token")
            if not tok:
                break
        with lock:
            done.append({"range": rg, "complete": True, "events": len(got)})
            evs.extend(got)
            log("sn events", len(done), "/", len(ranges), "ranges,", len(evs), "events")

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, ranges))
    return evs, done


def starknet():
    notes, evid = [], []
    latest = rpc_post({"jsonrpc": "2.0", "id": 1, "method": "starknet_blockNumber", "params": []})["result"]
    # イベントは時間がかかるので、裏で読み始める
    box = {}
    th = threading.Thread(target=lambda: box.update(zip(("evs", "ranges"), crawl_events(latest, time.time() + EVENT_CAP_S))))
    th.start()

    venues = {}                 # (tokA, tokB) → [venue]

    def add(dex, vid, t0, t1, r0=None, r1=None, **kw):
        t0, t1 = nh(t0), nh(t1)
        k = tuple(sorted((t0, t1), key=lambda x: int(x, 16)))
        venues.setdefault(k, []).append({"dex": dex, "id": vid, "t0": t0, "t1": t1, "res": {t0: r0, t1: r1}, **kw})

    read = {}

    # --- JediSwap v1：工場の get_all_pairs
    r = batch([(JEDI1_F, "get_all_pairs", [])])[0]
    jp = r[1][1:] if ok(r) else []
    c = []
    for p in jp:
        c += [(p, "token0", []), (p, "token1", []), (p, "get_reserves", [])]
    res = batch(c)
    n_liq = 0
    for i, p in enumerate(jp):
        a, b, rv = res[3 * i:3 * i + 3]
        if ok(a) and ok(b) and ok(rv) and len(rv[1]) >= 4:
            r0, r1 = int(rv[1][0], 16) + (int(rv[1][1], 16) << 128), int(rv[1][2], 16) + (int(rv[1][3], 16) << 128)
            if r0 > 0 and r1 > 0:
                n_liq += 1
                add("jediswap_v1", nh(p), a[1][0], b[1][0], r0, r1)
    log("sn read", "jediswap_v1")
    read["jediswap_v1"] = {"pairs_read": len(jp), "with_liquidity": n_liq, "how": "工場 get_all_pairs → 池の token0/token1/get_reserves"}

    # --- 10kSwap：allPairsLength / allPairs(i)
    r = batch([(TENK_F, "allPairsLength", [])])[0]
    n = int(r[1][0], 16) if ok(r) else 0
    ps = [x[1][0] for x in batch([(TENK_F, "allPairs", [hex(i)]) for i in range(n)]) if ok(x)]
    c = []
    for p in ps:
        c += [(p, "token0", []), (p, "token1", []), (p, "getReserves", [])]
    res = batch(c)
    n_liq = 0
    for i, p in enumerate(ps):
        a, b, rv = res[3 * i:3 * i + 3]
        if ok(a) and ok(b) and ok(rv):
            v = [int(x, 16) for x in rv[1]]
            r0, r1 = (v[0] + (v[1] << 128), v[2] + (v[3] << 128)) if len(v) >= 5 else (v[0], v[1])
            if r0 > 0 and r1 > 0:
                n_liq += 1
                add("10kswap", nh(p), a[1][0], b[1][0], r0, r1)
    log("sn read", "10kswap")
    read["10kswap"] = {"pairs_read": len(ps), "with_liquidity": n_liq, "how": "工場 allPairsLength/allPairs(i) → 池の token0/token1/getReserves"}

    # --- Nostra の池：all_pairs
    r = batch([(NOSTRA_F, "all_pairs", [])])[0]
    ps = r[1][1:] if ok(r) else []
    c = []
    for p in ps:
        c += [(p, "token_0", []), (p, "token_1", []), (p, "get_reserves", [])]
    res = batch(c)
    n_liq = 0
    for i, p in enumerate(ps):
        a, b, rv = res[3 * i:3 * i + 3]
        if ok(a) and ok(b) and ok(rv) and len(rv[1]) >= 4:
            r0, r1 = int(rv[1][0], 16) + (int(rv[1][1], 16) << 128), int(rv[1][2], 16) + (int(rv[1][3], 16) << 128)
            if r0 > 0 and r1 > 0:
                n_liq += 1
                add("nostra", nh(p), a[1][0], b[1][0], r0, r1)
    log("sn read", "nostra")
    read["nostra"] = {"pairs_read": len(ps), "with_liquidity": n_liq, "how": "工場 all_pairs → 池の token_0/token_1/get_reserves"}

    # --- SithSwap：allPairsLength / allPairs(1..n)
    r = batch([(SITH_F, "allPairsLength", [])])[0]
    n = int(r[1][0], 16) if ok(r) else 0
    ps = [x[1][0] for x in batch([(SITH_F, "allPairs", [hex(i)]) for i in range(1, n + 1)]) if ok(x) and int(x[1][0], 16)]
    c = []
    for p in ps:
        c += [(p, "getToken0", []), (p, "getToken1", []), (p, "getReserves", [])]
    res = batch(c)
    n_liq = 0
    for i, p in enumerate(ps):
        a, b, rv = res[3 * i:3 * i + 3]
        if ok(a) and ok(b) and ok(rv) and len(rv[1]) >= 4:
            r0, r1 = int(rv[1][0], 16) + (int(rv[1][1], 16) << 128), int(rv[1][2], 16) + (int(rv[1][3], 16) << 128)
            if r0 > 0 and r1 > 0:
                n_liq += 1
                add("sithswap", nh(p), a[1][0], b[1][0], r0, r1)
    log("sn read", "sithswap")
    read["sithswap"] = {"pairs_read": len(ps), "with_liquidity": n_liq, "how": "工場 allPairsLength/allPairs(pid) → 池の getToken0/getToken1/getReserves"}

    # --- MySwap v1：契約に swap の入口がもう無い（クラスの ABI を読む）
    try:
        cls = rpc_post({"jsonrpc": "2.0", "id": 1, "method": "starknet_getClassAt", "params": ["latest", MYSWAP1]})
        abi = cls.get("result", {}).get("abi")
        s = abi if isinstance(abi, str) else str(abi)
        read["myswap_v1"] = {"pairs_read": 0, "with_liquidity": 0,
                             "how": "契約のクラスの ABI を読んだ", "swap_entry_in_abi": ('"swap"' in s or "'swap'" in s),
                             "note": "ABI に swap・池の読み口が無ければ、もう取引できない（閉じた）"}
    except Exception as e:  # noqa: BLE001
        read["myswap_v1"] = {"pairs_read": 0, "error": str(e)[:80]}

    # --- Ekubo：API の組の一覧（minTvlUsd=0）と、組ごとの池
    ek_keys = {}                # (t0, t1, fee, tick, ext) → 出どころ
    try:
        tp = requests.get("https://prod-api.ekubo.org/overview/pairs?minTvlUsd=0", timeout=90, headers=H).json()["topPairs"]
        sp = [p for p in tp if int(p["chain_id"], 16) == SN_CHAIN]

        def pools_of(p):
            for i in range(3):
                try:
                    rr = requests.get(f"https://prod-api.ekubo.org/pair/{SN_CHAIN}/{p['token0']}/{p['token1']}/pools", timeout=40, headers=H)
                    if rr.status_code == 429:
                        time.sleep(5)
                        continue
                    return [(nh(p["token0"]), nh(p["token1"]), int(x["fee"]), int(x["tick_spacing"]), hex(int(x["extension"]))) for x in rr.json().get("topPools", [])]
                except Exception:  # noqa: BLE001
                    time.sleep(2)
            return None
        with ThreadPoolExecutor(4) as ex:
            got = list(ex.map(pools_of, sp))
        for g in got:
            for k in g or []:
                ek_keys[k] = "api"
        log("sn read", "ekubo_api")
        read["ekubo_api"] = {"pairs_read": len(sp), "pairs_pool_list_failed": sum(1 for g in got if g is None), "pools_read": len(ek_keys),
                             "how": "prod-api.ekubo.org/overview/pairs?minTvlUsd=0 と /pair/{chain}/{t0}/{t1}/pools"}
    except Exception as e:  # noqa: BLE001
        read["ekubo_api"] = {"error": str(e)[:100]}

    # --- イベント（Ekubo の池・JediSwap v2 の池・Haiko の市場）
    th.join()
    evs, ranges = box.get("evs", []), box.get("ranges", [])
    incomplete = [x for x in ranges if not x["complete"]]
    j2, hk, n_ek_ev = {}, {}, 0
    for e in evs:
        fa, d, ks = nh(e["from_address"]), e["data"], e["keys"]
        if fa == nh(EKUBO_CORE) and len(d) >= 5 and ks[0] == selc("PoolInitialized"):
            k = (nh(d[0]), nh(d[1]), int(d[2], 16), int(d[3], 16), nh(d[4]))
            n_ek_ev += 1
            ek_keys.setdefault(k, "event")
        elif fa == nh(JEDI2_F) and len(d) >= 5 and ks[0] == selc("PoolCreated"):
            j2[nh(d[4])] = (nh(d[0]), nh(d[1]), int(d[2], 16))
        elif fa == nh(HAIKO) and len(ks) >= 4 and ks[0] == selc("CreateMarket"):
            hk[nh(ks[1])] = (nh(ks[2]), nh(ks[3]))
    ev_note = {"blocks": [0, latest], "ranges": len(ranges), "ranges_incomplete": len(incomplete),
               "blocks_unread": [x["range"] for x in incomplete][:40], "cap_seconds": EVENT_CAP_S}

    eks = list(ek_keys)
    res = batch([(EKUBO_CORE, "get_pool_liquidity", [k[0], k[1], hex(k[2]), hex(k[3]), k[4]]) for k in eks])
    live = [(k, int(r[1][0], 16)) for k, r in zip(eks, res) if ok(r) and int(r[1][0], 16) > 0]
    res2 = batch([(EKUBO_CORE, "get_pool_price", [k[0], k[1], hex(k[2]), hex(k[3]), k[4]]) for k, _ in live])
    n_liq = 0
    for (k, L), r in zip(live, res2):
        r0 = r1 = None
        if ok(r):
            sq = int(r[1][0], 16) + (int(r[1][1], 16) << 128)
            if sq > 0:                                  # 今の価格の周りの流動性を、v2 の残高に直した量（L/√P と L×√P）
                r0, r1 = (L << 128) // sq, (L * sq) >> 128
        n_liq += 1
        add("ekubo", f"fee={k[2]},tick={k[3]},ext={k[4]}", k[0], k[1], r0, r1, key=k)
    log("sn read", "ekubo")
    read["ekubo"] = {"pools_read": len(eks), "from_events": n_ek_ev, "liquidity_read_failed": sum(1 for r in res if not ok(r)),
                     "with_liquidity": n_liq, "how": "core の PoolInitialized（starknet_getEvents）＋ API の池 → core.get_pool_liquidity / get_pool_price",
                     "events": ev_note}

    j2p = list(j2)
    res = batch([(p, "get_liquidity", []) for p in j2p])
    livej = [p for p, r in zip(j2p, res) if ok(r) and int(r[1][0], 16) > 0]
    c = []
    for p in livej:
        c += [(j2[p][0], "balanceOf", [p]), (j2[p][1], "balanceOf", [p])]
    res = batch(c)
    for i, p in enumerate(livej):
        b0, b1 = res[2 * i], res[2 * i + 1]
        r0 = int(b0[1][0], 16) + (int(b0[1][1], 16) << 128 if len(b0[1]) > 1 else 0) if ok(b0) else None
        r1 = int(b1[1][0], 16) + (int(b1[1][1], 16) << 128 if len(b1[1]) > 1 else 0) if ok(b1) else None
        add("jediswap_v2", p, j2[p][0], j2[p][1], r0, r1, fee=j2[p][2])
    log("sn read", "jediswap_v2")
    read["jediswap_v2"] = {"pools_read": len(j2p), "with_liquidity": len(livej),
                           "how": "工場の PoolCreated（starknet_getEvents）→ 池の get_liquidity・トークンの balanceOf(池)", "events": ev_note}

    hks = list(hk)
    res = batch([(HAIKO, "liquidity", [m]) for m in hks])
    n_liq = 0
    for m, r in zip(hks, res):
        if ok(r) and int(r[1][0], 16) > 0:
            n_liq += 1
            add("haiko", m, hk[m][0], hk[m][1], None, None, base=hk[m][0], quote=hk[m][1])
    log("sn read", "haiko")
    read["haiko"] = {"markets_read": len(hks), "with_liquidity": n_liq,
                     "how": "MarketManager の CreateMarket（starknet_getEvents）→ liquidity(market_id)", "events": ev_note}

    # --- AVNU の出どころの一覧（JediSwap v2 の絞り込みに使う。列挙していない DEX も記録）
    try:
        srcs = [s["name"] for s in requests.get("https://starknet.api.avnu.fi/swap/v2/sources", timeout=30, headers=H).json()]
    except Exception:  # noqa: BLE001
        srcs = []
    covered = {"10kSwap", "Ekubo", "JediSwap", "JediSwapCL", "Nostra"}
    read["avnu_sources"] = {"names": srcs, "not_enumerated_here": [s for s in srcs if s not in covered and not s.startswith("Ekubo(")],
                            "note": "AVNU は excludeSources= を繰り返すと出どころを絞れる（1 つだけ残せる）。ここで列挙していない出どころの池は数えていない"}

    # --- 候補：流動性のある場所（池）が 2 つ以上ある組
    cands = {k: v for k, v in venues.items() if len(v) >= 2}
    log("sn candidates", len(cands), "venues", sum(len(v) for v in cands.values()))

    def amounts(v, tok, peers, div):
        r = v["res"].get(tok)
        if r:
            return max(1, r // div), "own_reserve"
        best = max([p["res"].get(tok) or 0 for p in peers] + [0])
        if best:
            return max(1, best // div), "peer_reserve"
        return (10 ** 12 if div == 10000 else 10 ** 6), "fixed_ladder"     # 残高の分からない場所だけ（比例にできない。記録する）

    def build(v, tin, amt):
        tout = v["t1"] if tin == v["t0"] else v["t0"]
        d = v["dex"]
        if d == "jediswap_v1":
            return (JEDI1_R, "get_amounts_out", [*u256(amt), "0x2", tin, tout])
        if d == "10kswap":
            return (TENK_R, "getAmountsOut", [*u256(amt), "0x2", tin, tout])
        if d == "nostra":
            return (NOSTRA_R, "get_amounts_out", [*u256(amt), tin, "0x1", v["id"]])
        if d == "sithswap":
            return (v["id"], "getAmountOut", [*u256(amt), tin])
        if d == "ekubo":
            k = v["key"]
            return (EKUBO_R, "quote_swap", [k[0], k[1], hex(k[2]), hex(k[3]), k[4], "0x0", "0x0", "0x0", tin, hex(min(amt, M128)), "0x0"])
        if d == "haiko":
            return (HAIKO, "unsafe_quote", [v["id"], "0x1" if tin == v["quote"] else "0x0", *u256(amt), "0x1", "0x0"])
        return None

    def parse(v, tin, r):
        x = [int(y, 16) for y in r]
        d = v["dex"]
        if d in ("jediswap_v1", "10kswap", "nostra"):
            return x[3] + (x[4] << 128)
        if d in ("sithswap", "haiko"):
            return x[0] + (x[1] << 128)
        if d == "ekubo":                    # Delta{amount0, amount1}：出ていく側が負（sign=1）
            return (x[2] if x[3] == 1 else 0) if tin == v["t0"] else (x[0] if x[1] == 1 else 0)
        return 0

    for div in (10000, 100):
        jobs = []
        for k, vs in cands.items():
            for v in vs:
                if v["dex"] == "jediswap_v2" or v.get("status") == "ok":
                    continue
                for tin in k:
                    amt, basis = amounts(v, tin, vs, div)
                    jobs.append((v, tin, amt, basis))
        log("sn sim round", div, "calls", len(jobs))
        res = batch([build(v, tin, amt) for v, tin, amt, _ in jobs])
        tmp = {}
        for (v, tin, amt, basis), r in zip(jobs, res):
            o = {"in": str(amt), "size_basis": basis, "div": div}
            if ok(r):
                try:
                    o["out"] = str(parse(v, tin, r[1]))
                except Exception:  # noqa: BLE001
                    o["out"], o["err"] = "0", "返り値の形が違う"
            else:
                o["out"], o[r[0] if r else "err"] = "0", (r[1] if r else "返事なし")
            tmp.setdefault(id(v), (v, {}))[1][tin] = o
        for v, q in tmp.values():
            v["quotes"] = q
            if all(int(x["out"]) > 0 for x in q.values()):
                v["status"] = "ok"
            elif any("err" in x for x in q.values()):
                v["status"] = "unknown"         # 接続の失敗など
            else:
                v["status"] = "fail"            # 契約が 0 を返した・取り消した

    # --- JediSwap v2：AVNU を JediSwapCL だけに絞って、組ごとに両方向
    def avnu(tin, tout, amt):
        ex = "".join("&excludeSources=" + requests.utils.quote(s) for s in srcs if s != "JediSwapCL")
        url = f"https://starknet.api.avnu.fi/swap/v2/quotes?sellTokenAddress={tin}&buyTokenAddress={tout}&sellAmount={hex(amt)}{ex}"
        for i in range(4):
            try:
                r = requests.get(url, timeout=30, headers=H)
                if r.status_code == 429:
                    time.sleep(6 * (i + 1))
                    continue
                j = r.json()
                if not isinstance(j, list):
                    return 0, "AVNU: " + str(j)[:80]
                if not j:
                    return 0, "AVNU が見積もりを返さない（空）"
                rts = j[0].get("routes") or []
                if any(x.get("name") != "JediSwapCL" or x.get("routes") for x in rts) or not rts:
                    return 0, "AVNU の経路が JediSwapCL の直接 1 本ではない"
                return int(j[0]["buyAmount"], 16), None
            except Exception as e:  # noqa: BLE001
                err = type(e).__name__
                time.sleep(2)
        return 0, "AVNU 接続の失敗"

    n_avnu = 0
    log("sn avnu pairs", sum(1 for vs in cands.values() if any(v["dex"] == "jediswap_v2" for v in vs)))
    for k, vs in cands.items():
        jv = [v for v in vs if v["dex"] == "jediswap_v2"]
        if not jv or not srcs:
            for v in jv:
                v["status"], v["reason"] = "unknown", "AVNU の出どころの一覧が読めない"
            continue
        big = max(jv, key=lambda v: (v["res"].get(k[0]) or 0))
        q, good = {}, True
        for tin, tout in ((k[0], k[1]), (k[1], k[0])):
            amt, basis = amounts(big, tin, vs, 10000)
            out, err = avnu(tin, tout, amt)
            if not out and not (err or "").startswith("AVNU 接続"):
                amt, basis = amounts(big, tin, vs, 100)
                out, err = avnu(tin, tout, amt)
                n_avnu += 1
            n_avnu += 1
            q[tin] = {"in": str(amt), "out": str(out), "size_basis": basis, **({"err": err} if err else {})}
            good = good and out > 0
            time.sleep(0.25)
        for v in jv:
            v["quotes"] = q if v is big else {"note": "同じ組の JediSwap v2 は AVNU の 1 回の見積もりでまとめて見た"}
            v["status"] = "ok" if good else "unknown"      # AVNU から結果が出ないのは「できない」ではなく「分からない」

    # --- 判定
    try:
        sym = {nh(t["address"]): t["symbol"] for t in requests.get(f"https://prod-api.ekubo.org/tokens?chainId={SN_CHAIN}", timeout=40, headers=H).json()}
    except Exception:  # noqa: BLE001
        sym = {}
    cross, same = [], []
    for k, vs in cands.items():
        dexes = sorted({v["dex"] for v in vs})
        okd = sorted({v["dex"] for v in vs if v.get("status") == "ok"})
        maybe = {v["dex"] for v in vs if v.get("status") in ("ok", "unknown", None)}
        okv = [v for v in vs if v.get("status") == "ok"]
        row = {"pair": list(k), "symbols": [sym.get(k[0]), sym.get(k[1])], "dexes": dexes, "ok_dexes": okd,
               "venues": [{"dex": v["dex"], "id": v["id"], "status": v.get("status", "unknown"), "quotes": v.get("quotes"),
                           **({"reason": v["reason"]} if v.get("reason") else {})} for v in vs]}
        if len(dexes) >= 2:
            if len(okd) >= 2:
                row["status"], row["reason"] = "can", "違う DEX 2 つ以上で、両方向の試算が正の値"
            elif len(maybe) >= 2:
                row["status"], row["reason"] = "undetermined", "試算の結果が出ない場所があり、2 つ目の DEX を確かめられない"
            else:
                row["status"], row["reason"] = "cannot", "両方向の試算が通る DEX が 2 つ無い（契約が 0 を返した・取り消した）"
            cross.append(row)
        else:
            mv = [v for v in vs if v.get("status") in ("ok", "unknown", None)]
            if len(okv) >= 2:
                row["status"], row["reason"] = "can", "同じ DEX の別の池 2 つで、両方向の試算が正の値"
            elif len(mv) >= 2:
                row["status"], row["reason"] = "undetermined", "試算の結果が出ない池がある"
            else:
                row["status"], row["reason"] = "cannot", "両方向の試算が通る池が 2 つ無い"
            same.append(row)

    def cnt(rows, s):
        return sum(1 for r in rows if r["status"] == s)

    evid += [ev("conn_test", RPC, {"block": latest, "starknet_call_count": RPC_CALLS[0], "avnu_quotes": n_avnu}),
             ev("onchain_state", "各 DEX の工場・池・core を starknet_call／starknet_getEvents で読んだ", read),
             ev("simulation", "starknet_call：JediSwap v1 router.get_amounts_out／10kSwap router.getAmountsOut／Nostra router.get_amounts_out(pairs=[池])／"
                              "SithSwap pair.getAmountOut／Ekubo router.quote_swap(池の鍵)／Haiko unsafe_quote(market_id)。"
                              "JediSwap v2 は AVNU swap/v2/quotes を excludeSources で JediSwapCL だけに絞り、直接 1 本の経路だけ数えた"),
             ev("official_spec", "https://starknet.api.avnu.fi/swap/v2/sources", {"sources": srcs})]
    if incomplete:
        notes.append(f"イベントの読みが時間の上限（{EVENT_CAP_S} 秒）で終わらず、{len(incomplete)} 区間が未読。Ekubo・JediSwap v2・Haiko の池はその分だけ足りない（API の Ekubo の池は入っている）")
    notes.append("AVNU にあって、ここで池を列挙していない出どころ：" + ", ".join(read["avnu_sources"]["not_enumerated_here"]))
    return {"at": now(), "block": latest, "read_per_dex": read,
            "pairs_with_liquidity": len(venues), "venues_with_liquidity": sum(len(v) for v in venues.values()),
            "candidates": len(cross), "examined": len(cross), "can": cnt(cross, "can"), "cannot": cnt(cross, "cannot"),
            "undetermined": cnt(cross, "undetermined"), "unexamined": 0,
            "unexamined_note": "未読のイベント区間にある池・列挙していない出どころの池は数に入っていない（数は分からない）",
            "same_dex_two_pools": {"candidates": len(same), "examined": len(same), "can": cnt(same, "can"), "cannot": cnt(same, "cannot"),
                                   "undetermined": cnt(same, "undetermined"), "note": "1 つの DEX の中に池が 2 つ以上ある組（Ekubo の手数料違いなど）"},
            "notes": notes, "evidence": evid, "pairs": cross, "pairs_same_dex": same,
            "seconds": round(time.time() - T0)}


# ---------------------------------------------------------------- Cardano
DH = "https://api-us.dexhunterv3.app"
MINAGG = "https://agg-api.minswap.org/aggregator/estimate"
MIN_PROTOCOLS = ["MinswapV2", "Minswap", "MinswapStable", "MuesliSwap", "Splash", "SplashStable", "SundaeSwapV3", "SundaeSwap",
                 "VyFinance", "CswapV1", "WingRidersV2", "WingRiders", "WingRidersStableV2", "Spectrum"]
CARDANO_STATS_CAP_S = 9 * 60
CARDANO_SIM_CAP_S = 16 * 60


def http(method, url, body=None, timeout=30):
    """(status, json or None)。429 は待ってやり直す。"""
    last = (0, None)
    for i in range(4):
        try:
            r = requests.request(method, url, json=body, timeout=timeout, headers=H)
            if r.status_code == 429:
                time.sleep(8 * (i + 1))
                last = (429, None)
                continue
            try:
                return r.status_code, r.json()
            except Exception:  # noqa: BLE001
                return r.status_code, None
        except Exception:  # noqa: BLE001
            time.sleep(2 + i)
    return last


def cardano():
    notes, evid = [], []
    st, toks = http("GET", f"{DH}/swap/tokens", timeout=90)
    toks = toks if isinstance(toks, list) else []
    dec = {t["token_id"]: t.get("token_decimals") or 0 for t in toks}
    tick = {t["token_id"]: t.get("ticker") for t in toks}

    # Minswap の資産の一覧（数だけ。DexHunter の一覧に無いトークン＝まだ見ていない分を数えるため）
    mbox = {"n": 0, "end": False, "ids": set()}

    def minswap_assets():
        sa, t0 = None, time.time()
        while time.time() - t0 < 240:
            s, j = http("GET", "https://api-mainnet-prod.minswap.org/v1/assets?limit=100" + (f"&search_after={sa}" if sa else ""))
            if s != 200 or not j or not j.get("assets"):
                mbox["end"] = s == 200
                return
            for a in j["assets"]:
                mbox["ids"].add((a.get("currency_symbol") or "") + (a.get("token_name") or ""))
            mbox["n"] = len(mbox["ids"])
            if not j.get("search_after"):
                mbox["end"] = True
                return
            sa = j["search_after"][0]
    mth = threading.Thread(target=minswap_assets)
    mth.start()

    # 組ごとの池（DEX ごとの残高）
    t_stats = time.time()
    pools, skipped = {}, []

    def stats(tid):
        if time.time() - t_stats > CARDANO_STATS_CAP_S:
            return tid, "cap"
        s, j = http("GET", f"{DH}/stats/pools/ADA/{tid}")
        return tid, (j if s == 200 and isinstance(j, list) else ("err", s))
    with ThreadPoolExecutor(4) as ex:
        for tid, j in ex.map(stats, [t["token_id"] for t in toks]):
            if isinstance(j, list):
                pools[tid] = [p for p in j if (p.get("token_1_amount") or 0) > 0 and (p.get("token_2_amount") or 0) > 0]
            else:
                skipped.append(tid)
    log("ada pools read", len(pools), "skipped", len(skipped))
    all_dex = sorted({p["dex_name"] for ps in pools.values() for p in ps})
    per_dex = {d: sum(1 for ps in pools.values() if any(p["dex_name"] == d for p in ps)) for d in all_dex}
    known = set(all_dex) | {"MINSWAP", "MINSWAPV2", "SUNDAESWAP", "SUNDAESWAPV3", "WINGRIDER", "WINGRIDERV2", "VYFI", "CSWAP", "SPLASH",
                            "MUESLISWAP", "SPECTRUM", "TEDDYSWAP", "GENIUS", "SNEKFUN", "AXO", "CERRA", "CHADSWAP"}
    klock = threading.Lock()

    def est(tin, tout, amt, only):
        """DexHunter の見積もりを DEX 1 つに絞る。(出る量, 理由)。別の DEX が混ざったら、その名前を足してやり直す。"""
        for _ in range(3):
            with klock:
                bl = sorted(known - {only})
            s, j = http("POST", f"{DH}/swap/estimate", {"token_in": tin, "token_out": tout, "amount_in": amt, "slippage": 1, "blacklisted_dexes": bl})
            if s != 200 or not isinstance(j, dict):
                return None, f"見積もりが返らない（HTTP {s}）" + (": " + str(j)[:60] if j else "")
            sp = j.get("splits") or []
            if not sp:
                return None, "見積もりに経路が無い"
            other = {x.get("dex") for x in sp} - {only}
            if other:
                with klock:
                    known.update(o for o in other if o)
                continue
            return float(j.get("total_output_without_slippage") or 0), None
        return None, "DEX を 1 つに絞れなかった"

    cand = {tid: ps for tid, ps in pools.items() if len({p["dex_name"] for p in ps}) >= 2}
    t_sim = time.time()
    log("ada candidates", len(cand))
    prog = [0]
    n_est = [0]

    def one(item):
        tid, ps = item
        if time.time() - t_sim > CARDANO_SIM_CAP_S:
            return None
        d = dec.get(tid, 0)
        rows = []
        for dex in sorted({p["dex_name"] for p in ps}):
            big = max((p for p in ps if p["dex_name"] == dex), key=lambda p: p["token_1_amount"])
            q, good, unknown = {}, True, False
            for name, tin, tout, res in (("ada_in", "", tid, big["token_1_amount"]), ("token_in", tid, "", big["token_2_amount"])):
                dd = 6 if tin == "" else d
                out = why = amt = None
                for div in (1000, 100):
                    amt = round(res / div, dd) if dd else max(1, int(res // div))
                    if amt <= 0:
                        amt = 10 ** -dd if dd else 1
                    out, why = est(tin, tout, amt, dex)
                    n_est[0] += 1
                    if out:
                        break
                q[name] = {"in": amt, "out": out, **({"why": why} if why else {})}
                if out is None:
                    unknown = True
                good = good and bool(out)
            rows.append({"dex": dex, "pool_id": big["pool_id"], "ada": big["token_1_amount"], "token": big["token_2_amount"],
                         "status": "ok" if good else ("unknown" if unknown else "fail"), "quotes": q})
        prog[0] += 1
        if prog[0] % 25 == 0:
            log("ada sim", prog[0], "estimates", n_est[0])
        okd = [r["dex"] for r in rows if r["status"] == "ok"]
        maybe = [r for r in rows if r["status"] in ("ok", "unknown")]
        if len(okd) >= 2:
            s, why = "can", "違う DEX 2 つ以上で、DEX を 1 つに絞った見積もりが両方向とも正の値"
        elif len(maybe) >= 2:
            s, why = "undetermined", "見積もりの道具から結果が出ない DEX があり、2 つ目を確かめられない"
        else:
            s, why = "cannot", "見積もりが 0 を返した DEX しか残らない"
        return {"pair": ["lovelace", tid], "ticker": tick.get(tid), "dexes": [r["dex"] for r in rows], "ok_dexes": okd, "status": s, "reason": why, "venues": rows}

    items = sorted(cand.items(), key=lambda kv: -max(p["token_1_amount"] for p in kv[1]))
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(one, items))
    res = [r for r in got if r]
    unex = [{"pair": ["lovelace", tid], "ticker": tick.get(tid), "status": "unexamined", "reason": "時間の上限で試算していない"}
            for (tid, _), r in zip(items, got) if r is None]

    # Minswap の見積もりは絞れるか（毎回確かめて記録）：SundaeSwapV3 だけ残して、返った経路の protocol を見る
    probe = None
    snek = "279c909f348e533da5808898f87f9a14bb2c3dfbbacccd631d927a3f534e454b"
    s, j = http("POST", MINAGG, {"token_in": "lovelace", "token_out": snek, "amount": "100000000", "slippage": 0.5, "allow_multi_hops": False,
                                 "exclude_protocols": [x for x in MIN_PROTOCOLS if x != "SundaeSwapV3"]})
    if s == 200 and isinstance(j, dict):
        probe = {"asked_only": "SundaeSwapV3", "returned_protocols": sorted({h.get("protocol") for p in j.get("paths", []) for h in p}), "amount_out": j.get("amount_out")}
    mth.join()
    dh_ids = set(dec)
    not_in_dh = len(mbox["ids"] - dh_ids - {""})

    def cnt(s):
        return sum(1 for r in res if r["status"] == s)

    evid += [ev("conn_test", f"{DH}/swap/tokens", {"tokens": len(toks), "http": st}),
             ev("conn_test", f"{DH}/stats/pools/ADA/{{token}}", {"tokens_read": len(pools), "tokens_failed_or_capped": len(skipped)}),
             ev("simulation", f"POST {DH}/swap/estimate を blacklisted_dexes で DEX 1 つに絞る（splits の dex が全部その DEX のときだけ数える）。両方向",
                {"estimates": n_est[0], "dex_names_blacklist": sorted(known)}),
             ev("conn_test", MINAGG, {"probe": probe, "note": "exclude_protocols で 1 つだけ残しても別の protocol が返ることがある＝絞り込みに使えない。全体の経路の見積もりとしては動く"}),
             ev("conn_test", "https://api-mainnet-prod.minswap.org/v1/assets", {"assets_listed": mbox["n"], "reached_end": mbox["end"]})]
    notes.append("対象は ADA とトークンの組だけ（トークン同士の組は列挙していない）。トークンの一覧は DexHunter の /swap/tokens（確認済みのトークン）")
    notes.append(f"Minswap の資産の一覧で DexHunter の一覧に無いもの：{not_in_dh} 件（一覧の終わりまで読めたか：{mbox['end']}）＝池を調べていない")
    notes.append("SundaeSwap の GraphQL（api.sundae.fi/graphql）は pools・assets の問い合わせがあるが、池を指定した swap の見積もりは無いので使っていない")
    return {"at": now(), "tokens_listed": len(toks), "tokens_pools_read": len(pools), "tokens_pools_not_read": len(skipped),
            "pairs_with_pool": sum(1 for ps in pools.values() if ps), "pairs_read_per_dex": per_dex,
            "pools_read": sum(len(ps) for ps in pools.values()),
            "candidates": len(cand), "examined": len(res), "can": cnt("can"), "cannot": cnt("cannot"), "undetermined": cnt("undetermined"),
            "unexamined": len(unex), "tokens_outside_list_unexamined": not_in_dh, "tokens_outside_list_complete": mbox["end"],
            "notes": notes, "evidence": evid, "pairs": res + unex, "seconds": round(time.time() - T0)}


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    out = load(OUTFILE, {}) or {}
    box = {}

    def run(name, fn):
        try:
            box[name] = fn()
        except Exception as e:  # noqa: BLE001
            box[name] = {"at": now(), "error": f"{type(e).__name__}: {str(e)[:300]}"}
    ths = [threading.Thread(target=run, args=(n, f)) for n, f in (("starknet", starknet), ("cardano", cardano)) if which in (n, "all")]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    out.update(box)
    out["at"] = now()
    out["note"] = "読むだけ。can は DEX（池）を指定した試算が両方向に通ったものだけ。期間・最低残高の線は置いていない。時間の上限で読めなかった分は unexamined・notes に残した"
    save(OUTFILE, out)
    for n, v in box.items():
        print(n, {k: v.get(k) for k in ("error", "candidates", "examined", "can", "cannot", "undetermined", "unexamined", "seconds")})
        if n == "starknet" and "same_dex_two_pools" in v:
            print("  same_dex", v["same_dex_two_pools"])


if __name__ == "__main__":
    main()
