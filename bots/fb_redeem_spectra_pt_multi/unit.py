"""fb_redeem_spectra_pt_multi：Spectra の満期を過ぎた PT が、Curve のプールで定価より安く残っていないかを 9 チェーンで見張る単位。清算以外。paper（見張りだけ）。

作り手：earner-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし。live/ は付けていない（下の「純益は未確認」）。
しくみ：満期を過ぎた PT は、だれでも・手数料なしで、決まった率で利回りトークン（IBT）に戻せる（previewRedeemForIBT）。
  プールは満期の後も開いたままなので、プールで PT が安ければ「IBT で PT を買う → 戻す」で IBT が増える。1 取引で済み、足りなければ取り消せる。
まねた相手（notes/earners/2026-12-24-sonic-spectra-expired-pt.md。scout-pc が受領書を読んだ）：
  sonic 0xdb731450e065ea7f6bef6d27e88dd07d6e2d1af5
    0x4ef5fd0a6f3707527f5c2a8358eeffaeed4307a5f2243df2f5d31d16b7e0ea42（満期の 97 日後。5,194.59 lstRZR → 5,220.32。売れた額 約 24.5 ドル）
    0xd4dbe5d5b1c1d697d5e4366953f46af82bee3d3d985a1ecc0c4f9358463d9cf9（満期の 34 日後。+19.02 sdUSD。ただし引き出しが 2 回失敗＝閉じ込め）
  ethereum 0xccccccf25584cafbd4d80e9464361af1e7280b44 の 0xa1a213cdefb8c5e2cad713947ca9e378fa17c92678c102a3b250f335d5621d10（満期の約 90 万ブロック後。計算で +16.35 wstUSR）
型：競争の無い古い場所（earner.md 優先順 0b）。1 本は小さいが、差は長く残る（97 日・約 25 日の例）。
期待値：1 回 5〜25 ドル（受領書の実例は 24.5 ドル）× 年に数回。計算だけの例は ethereum の USR で 85〜339 ドル（手取りは未確認）。
うまくいっている印：errors がほぼ 0、rows（満期を過ぎたプール）が 100 以上、次の満期（next_maturities）が出ている。
だめな印：rows が 0 のまま（名簿か工場の番地が変わった）、満期の後に差が出たのに open が空。
待っている出来事：PT の満期。最後に差が残ったのは 2026-12-24 11:14 JST の測定で 1 ドル未満だけ。次に大きいのは base の 0xa07f72ba…（2027-01-13、元の通貨は jEURx＝お金の表に無い）。
一度きり：いいえ（満期ごとに起きる）。
純益は未確認：出る数字は get_dy と previewRedeemForIBT の読みで、本番と同じ取引の試算ではない（契約が無い）。だから positive は数えない（model_only）。
  元の通貨がお金の表（USDC・USDT・DAI）にあり、差が MIN_USD を超えた行だけを opportunities に数える。それ以外は gaps_other に観測として出す。
  sdUSD のように IBT から元の通貨に戻せない例があるので、IBT の maxRedeem が差より小さい行は not_sellable（機会に数えず gaps_other に出す。読めない行も同じ）。
    12-27：前は答えを捨てていて、聞く相手も IBT を持たない Multicall だった。戻すときに IBT を渡してくる PT の契約（いまの持ち主）に聞く。
  この単位で 5 ドルを超える行が出たら、IBT を用意する道（借りる → 預ける → 買う → 戻す → 引き出す → 返す）を足して live/ を付ける。
トークンの名前・記号は読まない（だれでも好きな文字列を付けられ、AI への命令文を入れたものが実際にある）。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 600
ENABLED = True
NAME = "fb_redeem_spectra_pt_multi"
RELAY_BASE = "http://127.0.0.1:8545/paper/"
MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"

V = "0x786da12e9836a9ff9b7d92e8bac1c849e2ace378"
# チェーン: (名簿, [PT のプールを作った Curve の工場])。tools/scout_batch_ptgap.py と同じ番地（12-24 に公開 RPC で読めたもの）
CHAINS = {
    "sonic": ("0xcb671f588c85e1403ecb9b4f6da0dff0d1e9d3fb", ["0xec82abd7698befd9da441328fb4fd7959ef916a1", "0x2c869c812bf8519e4a8dc42dcd8793ec09f776c1"]),
    "ethereum": ("0x4973b53b300d64ab72147eff8c9d962f6b1da02e", ["0x90f584a7afa70eca0cf073082ab0ec95e5efe38a", "0x9bf01a7c253a8c3a6a599a38bf3946ec0b233778"]),
    "hyperevm": ("0xba4f8ef69d6d5cb48efb9149bf33ea43d6b66ccd", ["0x8f2ce1f5b4811b97b3ad3c8721f0a4676002c3b8"]),
    "monad": ("0x838e863044337c2083f89c2d1a0678685d7592f4", ["0x6fd134881c6842600962b778ce56e2e3c4698295"]),
    "base": (V, ["0x04ec86bf37dfd77397bcc2e386cb37f175b4e106", "0x928d0c9443f49a0e33f877f4e1f19270691c2ad2", "0x7ea3097e2af59ea705398544e0f58eddb7bd1852"]),
    "arbitrum": (V, ["0x786a2c6217080346c18242aefd12fc1ee5f33f65", "0x7ea3097e2af59ea705398544e0f58eddb7bd1852", "0x3034780de1ea0855acaad56259fd73532374da22"]),
    "avalanche": (V, ["0x7e32f4c44e22ab20df287f8a15eb6c0f54da6e30"]),
    "bsc": (V, ["0x7e32f4c44e22ab20df287f8a15eb6c0f54da6e30"]),
    "hemi": (V, ["0x7ea3097e2af59ea705398544e0f58eddb7bd1852", "0xc4dc44837caf8a53bb5fbcd4be42089ca03a37f1"]),
}
ORDER = list(CHAINS)
# 1 ドルと数えるお金（live/ai_live.py の CASH の "usd" の行と同じ番地）。表に無いチェーン・通貨は観測だけ
USD = {
    "ethereum": {"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "0xdac17f958d2ee523a2206206994597c13d831ec7", "0x6b175474e89094c44da98b954eedeac495271d0f"},
    "base": {"0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", "0x50c5725949a6f0c72e6c4a641f24049a917db0cb"},
    "arbitrum": {"0xaf88d065e77c8cc2239327c5edb3a432268e5831", "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9",
                 "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1"},
    "avalanche": {"0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7", "0xd586e7f844cea2f87f50152665bcbc2c279d8d70",
                  "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664", "0xc7198437980c041c805a1edcba50c1ce5db95118"},
    "bsc": {"0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d", "0x55d398326f99059ff775485246999027b3197955", "0x1af3f329e8be154074d8769d1ffa4ee058b1dbc3"},
}
GAS_USD = {"ethereum": 0.5}                 # 買う＋戻す＋引き出すで 約 60 万ガスの見積もり（ethereum は 0.5 gwei で 約 0.5 ドル）。ほかは 0.02 ドル
GAS_USD_DEFAULT = 0.02
SIZES = [0.0001, 0.001, 0.005, 0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.5, 3]      # プールの IBT の残高に対する、入れる量の割合
MIN_USD = 1.0                               # これ未満は端数（dust_skipped）
LIST_TTL = 24 * 3600                        # 名簿とプールの一覧を読み直す間隔
SOON_SEC = 14 * 86400                       # この先 14 日に満期が来る PT を next_maturities に出す
MAX_POOLS = 600                             # 工場 1 つあたりのプールの上限
CHUNK = 150                                 # Multicall 1 回の呼び出しの数
KEEP = 10

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S = {n: sel(n) for n in (
    "pTCount()", "getPTAt(uint256)", "maturity()", "getIBT()", "decimals()", "pool_count()", "pool_list(uint256)", "coins(uint256)",
    "balances(uint256)", "previewRedeemForIBT(uint256)", "convertToAssets(uint256)", "asset()", "maxRedeem(address)",
    "get_dy(uint256,uint256,uint256)", "get_dy(int128,int128,uint256)")}


class RpcError(RuntimeError):
    pass


def rpc(chain, method, params, timeout=25):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    url = RELAY_BASE + chain
    try:
        r = SESSION.post(url, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(url, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(json.dumps(j["error"])[:300])
    if j.get("result") is None:
        raise RpcError(f"{method} の答えが空")
    return j["result"]


def classify(e):
    if not isinstance(e, (RpcError, requests.RequestException, ValueError)):
        return "bug"
    m = str(e).lower()
    if "range" in m or "too many" in m or "too large" in m:
        return "rpc_range"
    if "not found" in m or "missing trie" in m or "beyond" in m:
        return "rpc_lag"
    return "rpc_denied"


def call(to, name, *args):
    out = S[name]
    for a in args:
        out += (bytes.fromhex(a[2:]).rjust(32, b"\0") if isinstance(a, str) else int(a).to_bytes(32, "big"))
    return to, out


def multi(chain, calls):
    """[(番地, data)] → [(成功, bytes)]。CHUNK ごとに Multicall3 の tryAggregate。"""
    out = []
    for i in range(0, len(calls), CHUNK):
        part = calls[i:i + CHUNK]
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, part])
        res = decode(["(bool,bytes)[]"], bytes.fromhex(rpc(chain, "eth_call", [{"to": MULTICALL, "data": "0x" + data.hex()}, "latest"])[2:]))[0]
        if len(res) != len(part):
            raise RpcError("Multicall の答えの数が合わない")
        out += res
    return out


def got(x):
    return bool(x[0] and len(x[1]) >= 32)


def w(x):
    return int.from_bytes(x[1][:32], "big") if got(x) else 0


def addr(x):
    return "0x" + x[1][12:32].hex() if x[0] and len(x[1]) >= 32 else None


# ---------- 名簿（1 日に 1 回） ----------

def listing(chain):
    """名簿の PT 全部と、PT が入っている Curve のプール。{pts: {pt: [満期, IBT, 桁]}, pools: [[プール, PT, IBT の番号]]}"""
    reg, facs = CHAINS[chain]
    n, *cnt = multi(chain, [call(reg, "pTCount()")] + [call(f, "pool_count()") for f in facs])
    miss = sum(not got(x) for x in (n, *cnt))                    # 12-27：読めなかった件数。0 件とは混ぜない
    n, cnt = w(n), [w(x) for x in cnt]
    pts = [a for a in map(addr, multi(chain, [call(reg, "getPTAt(uint256)", i) for i in range(n)])) if a]
    r = multi(chain, [call(p, f) for p in pts for f in ("maturity()", "getIBT()", "decimals()")])
    info = {}
    for i, p in enumerate(pts):
        mat, ibt, dec = w(r[3 * i]), addr(r[3 * i + 1]), w(r[3 * i + 2])
        if mat and ibt and 0 < dec <= 36:
            info[p] = [mat, ibt, dec]
    pools = [a for a in map(addr, multi(chain, [call(f, "pool_list(uint256)", i) for f, c in zip(facs, cnt) for i in range(min(c, MAX_POOLS))])) if a]
    r = multi(chain, [call(p, "coins(uint256)", i) for p in pools for i in (0, 1)])
    rows = []
    for i, p in enumerate(pools):
        c = (addr(r[2 * i]), addr(r[2 * i + 1]))
        for j in (0, 1):
            if c[j] in info and c[1 - j] == info[c[j]][1]:        # 相手側が IBT そのもののプールだけ（別の包みが入るプールは計算が合わない）
                rows.append([p, c[j], 1 - j])
    return {"pts": info, "pools": rows, "n_pt": n, "miss": miss}


# ---------- 差の計算 ----------

def gaps(chain, lst, now):
    """満期を過ぎた PT のプールごとに、いちばん良い量での残りを元の通貨で出す。→ (行, 読めなかったプール)"""
    info, unread = lst["pts"], set()
    rows = [r for r in lst["pools"] if info[r[1]][0] < now]
    if not rows:
        return [], unread
    q = []
    for p, pt, k in rows:
        mat, ibt, dec = info[pt]
        q += [call(p, "balances(uint256)", k), call(ibt, "decimals()"), call(pt, "previewRedeemForIBT(uint256)", 10 ** dec),
              call(ibt, "asset()"), call(ibt, "maxRedeem(address)", pt)]
    r = multi(chain, q)
    meta = []
    for i in range(len(rows)):
        b = r[5 * i:5 * i + 5]
        meta.append((w(b[0]), w(b[4]) if got(b[4]) else None, w(b[2]), addr(b[3])))
        if not (got(b[0]) and got(b[2]) and got(b[3])):
            unread.add(rows[i][0])
    q = []
    for (p, pt, k), m in zip(rows, meta):
        for f in SIZES:
            a = max(1, int(m[0] * f))
            q += [call(p, "get_dy(uint256,uint256,uint256)", k, 1 - k, a), call(p, "get_dy(int128,int128,uint256)", k, 1 - k, a)]
    r = multi(chain, q)
    best = []
    for i, ((p, pt, k), (bal, can, red, und)) in enumerate(zip(rows, meta)):
        unit = 10 ** info[pt][2]
        top, size = 0, 0
        if bal and not any(map(got, r[2 * i * len(SIZES):2 * (i + 1) * len(SIZES)])):
            unread.add(p)
        for j, f in enumerate(SIZES):
            a = max(1, int(bal * f))
            b = 2 * (i * len(SIZES) + j)
            g = max(w(r[b]), w(r[b + 1])) * red // unit - a
            if g > top:
                top, size = g, a
        best.append((top, size))
    # 残りを元の通貨に直す（IBT の convertToAssets と、元の通貨の桁）
    q = []
    for (p, pt, k), (bal, can, red, und), (top, size) in zip(rows, meta, best):
        ibt = info[pt][1]
        q += [call(ibt, "convertToAssets(uint256)", max(top, 1)), call(und or ibt, "decimals()"), call(ibt, "convertToAssets(uint256)", max(size, 1))]
    r = multi(chain, q)
    out = []
    for i, ((p, pt, k), (bal, can, red, und), (top, size)) in enumerate(zip(rows, meta, best)):
        if top <= 0:
            continue
        udec = w(r[3 * i + 1])
        if not und or not 0 < udec <= 36 or not got(r[3 * i]):
            unread.add(p)
            continue
        out.append({"pool": p, "pt": pt, "ibt": info[pt][1], "underlying": und, "maturity": info[pt][0],
                    "gap": w(r[3 * i]) / 10 ** udec, "size": w(r[3 * i + 2]) / 10 ** udec, "gap_ibt": top, "size_ibt": size, "can_redeem": can})
    return sorted(out, key=lambda x: -x["gap"]), unread


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_") or kind == "bug":
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def step(state):
    now = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "positive_verified": 0, "errors": 0, "fail_kind": {},
           "mark": "get_dy と previewRedeemForIBT の読み（本番と同じ取引の試算ではない＝positive は数えない）"}
    i = int(state.get("i", 0)) % len(ORDER)
    chain = ORDER[i]
    state["i"] = i + 1
    res["chain"] = chain
    lists = state.setdefault("lists", {})
    seen = state.setdefault("seen", {})          # チェーン → {プール: 初めて差を見た時刻}
    summary = state.setdefault("summary", {})    # チェーン → 最後に見た数字
    closed = state.setdefault("closed", [])
    try:
        lst = lists.get(chain)
        if not lst or now - lst.get("t", 0) > LIST_TTL:
            # 12-27：読めなければ前の一覧で続け（無ければ読めた分だけ）、しまわずに次の回にまた読み直す。前は、読めなかった工場を 0 件として 1 日しまっていた
            try:
                new = listing(chain)
            except Exception as e:  # noqa: BLE001
                if not lst:
                    raise
                new = None
                fail(res, classify(e), f"{chain}: 名簿の読み直し: {e}")
            if new and new["miss"]:
                fail(res, "rpc_denied", f"{chain}: 名簿か工場の件数が読めない")
                lst = lst or new
            elif new:
                new["t"] = now
                lst = lists[chain] = new
        rows, unread = gaps(chain, lst, now)
    except Exception as e:  # noqa: BLE001
        fail(res, classify(e), f"{chain}: {e}")
        res["chains"] = summary
        return res
    usd = USD.get(chain, set())
    gas = GAS_USD.get(chain, GAS_USD_DEFAULT)
    opp, other, cur = [], [], seen.get(chain, {})
    nxt = {}
    for g in rows:
        row = {"pool": g["pool"], "pt": g["pt"], "underlying": g["underlying"], "gap": round(g["gap"], 6), "size": round(g["size"], 2),
               "maturity": time.strftime("%Y-%m-%d", time.gmtime(g["maturity"]))}
        if g["underlying"] not in usd:
            if g["gap"] >= MIN_USD:              # 枚数で 1 以上だけ（値段は読まない）
                other.append(row)
            continue
        if g["gap"] < MIN_USD:
            fail(res, "dust_skipped")
            continue
        nxt[g["pool"]] = cur.get(g["pool"], now)
        if g["can_redeem"] is None or g["can_redeem"] < g["gap_ibt"]:      # 元の通貨に戻せない・戻せるか分からない差は、機会にも利益にも数えない
            row["why"] = "maxRedeem が読めない" if g["can_redeem"] is None else "maxRedeem が差より小さい"
            other.append(row)
            fail(res, "model_only" if g["can_redeem"] is None else "not_sellable")
            continue
        row["net_usd"] = round(g["gap"] - gas, 4)
        row["open_hours"] = round((now - nxt[g["pool"]]) / 3600, 1)
        opp.append(row)
        res["opportunities"] += 1
        res["est_net_usd"] += max(0.0, row["net_usd"])
        fail(res, "model_only")
    for p, t0 in cur.items():
        if p in unread:                          # 12-27：今回は読めなかっただけ。閉じたとは記録しない
            nxt.setdefault(p, t0)
        if p not in nxt:                         # 前は差があって今は無い＝取られたか、預けた人が抜けた
            closed.append({"chain": chain, "pool": p, "open_hours": round((now - t0) / 3600, 1), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600))})
    del closed[:-KEEP]
    seen[chain] = nxt
    if not opp:
        fail(res, "no_opportunity")
    soon = sorted((m, p) for p, (m, _, _) in lst["pts"].items() if now <= m < now + SOON_SEC)
    pooled = {r[1] for r in lst["pools"]}
    summary[chain] = {"at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "n_pt": lst.get("n_pt"), "pools": len(lst["pools"]),
                      "expired_pools": sum(1 for r in lst["pools"] if lst["pts"][r[1]][0] < now),
                      "opps": opp[:KEEP], "gaps_other": other[:KEEP],
                      "next_maturities": [{"pt": p, "at": time.strftime("%Y-%m-%d %H:%M", time.gmtime(m + 9 * 3600)), "pool": p in pooled} for m, p in soon[:KEEP]]}
    res["est_net_usd"] = round(res["est_net_usd"], 4)
    res["rows"] = sum(v.get("expired_pools", 0) for v in summary.values())
    res["chains"] = summary
    res["closed"] = closed
    return res
