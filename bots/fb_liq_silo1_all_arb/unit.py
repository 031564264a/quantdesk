"""fb_liq_silo1_all_arb：Arbitrum の Silo v1 の silo 9 個ぜんぶの清算を、元手なし・1 取引の形で試算する。paper。

作り手：稼ぎ手（earner-pc、2026-12-22）。実資金なし・送信なし・鍵なし。
しくみ：Silo v1 は、借り手が割れると flashLiquidate([借り手], data) を誰でも呼べて、担保の全部が呼んだ契約に渡る。借金を返せば、差額は全部残る。
まねた相手（12-22 に公開 RPC の受領書で確かめた。取り手は 5 件とも別の人）：
  0xa1cc0df449c068634b125a6a72f486da2e298c000908b197dd58bdec5736e7fe（ARB の silo、返済 2,020.89 USDC.e → +319.93 USDC.e、ガス 0.002367 ETH）
  0xb2d7f6c2870be655ec1818a344f1271cd02bfca145fcfc96923c5279d3488cf0（GNS の silo、返済 116.66 → +51.56 USDC.e。送り主 0xefd516e9653bc000aeee3ba1cce06ad388ff7340）
  0x3fe31fa408500b9b4bed991e19f8a33f941ebec62a79002fb3a3a63f5d736513（PENDLE の silo、返済 182.94 → +0.0373 WETH、ガス 0.000045 ETH）
  0x8289940d2ac6573ea3aa11ed86c39988920703f8a06ac2675cbeea8533c15aec（ARB の silo、返済 62.28 → +10.59 USDC.e、ガス 0.000036 ETH）
  0x48f4d8e15cea846aca16e220b5b7e115436a177cccd23478827e1f9cd5974f80（rETH の silo、返済 18.83 → +2.69 USDC.e）
前の単位 fb_liq_silo1_arb は PENDLE の silo 1 個だけを見て、機会 0 で 12-20 に止まった。同じ 30 日に、ほかの silo で 9 件の清算があった。
速さ：割れてから取られるまで（isSolvent を過去のブロックで読んだ）は、同じブロック 1 件・1〜7 ブロック 1 件・2〜10 秒 1 件・約 12 秒 1 件・50 秒以上 1 件。急がないものと急ぐものが混ざる。
やること：
  1. 毎回、借金のある借り手全員の isSolvent を 1 回の eth_call で読む。全員が健全ならそこで終わる（本番の係はブロックごとに動く）。
  2. 割れた借り手の担保と借金を読み、Uniswap v3 の道を見積もり、本番で送るのと同じ取引（SiloFlashLiquidator.liquidate、未デプロイ）を state override で eth_call する。
  3. ガス後の純益が MIN_NET_USD 以上なら positive に数え（同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  4. 借り手を増やす：新しい Borrow を読み、古い側へもさかのぼる。清算（Liquidate）を見て won_race / lost_race / unknown を記録する。
  5. 取れないと分かった口座は機会に数えず、30 分は試算もしない（12-25 earner-fable-pc。前は 3 口座が居座り、約 7.2 万回のうち 9,580 件を機会に数えてプラス 0）：
     担保が全部お金で合計が MIN_NET_USD 未満（塵）・試算の利益が MIN_NET_USD 未満・持分トークンの決まりで返せない（MinimumShareRequirement。
     Silo v1 の持分は、燃やした後の総量が 0 でも 10 万以上でもなければ取り消す。WBTC の silo の 0x4980150c… は借金の持分 103,241 ／総量 115,969 で、返すと 12,728 が残る）・
     借金が全部お金で、担保を全部売っても借金の半分に届かない（深い不良債権。Optimism の silo に 4 口座）。
利益は USDC.e・USDC・USDT・WETH のどれかで残し、ほかの通貨が 1 つでも残る取引は契約が取り消す。割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_silo1_all_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

# 借金の残っている silo（SiloRepository 0x8658047e48cc09161f4152c79155dac1d710ff0a の getSilo。12-22 に確かめた）と、清算のあった GNS の silo
SILOS = (
    "0x0696e6808ee11a5750733a3d821f9bb847e584fb",   # ARB
    "0xea9961280b48fe521ece83f6cd8a7e9b2c4ffc2e",   # PENDLE
    "0x69ec552be56e6505703f0c861c40039e5702037a",   # WBTC
    "0x170a90981843461295a6ce0e0a631ee440222e29",   # rETH
    "0xb9d098e61ec165d3c530dd67ce77b18be426ea91",   # GRAIL
    "0x7bec832ff8060cd396645ccd51e9e9b0e5d8c6e4",   # weETH
    "0xa8897b4552c075e884bdb8e7b704eb10db29bf0d",   # wstETH
    "0x4a2bd8dcc2539e19cb97df98ef5afc4d069d9e4c",   # ezETH
    "0xfc6778a6955e1cecac448051de967f9b5ff4d647",   # GNS
)
# 12-22 23:05 に借金があった借り手（ログで見つけ、借金の持分を読んで確かめた）
SEEDS = {
    "0xea9961280b48fe521ece83f6cd8a7e9b2c4ffc2e": (
        "0xa92250f9b930b55bf5989f4772c300762dc2a41e",
        "0xbe30be616a4ad559bb8b7bd12d15f4be40de4e85",
        "0xe0f715e6b011cb3aa67e78ed2d3e74f1f31049c4",
    ),
    "0x0696e6808ee11a5750733a3d821f9bb847e584fb": (
        "0x310b222776e08cc15256693200efd81d9a2ae210",
        "0x3c8999e6b8ae7eec906e0bf5de1e26ba4b03b0d8",
        "0x4832606179a3506f3e64c1b04dfbe3a13a55d0f1",
        "0x8d3d4907ec63c2d3569d20e333824ad9094e425d",
        "0x9b454ced0a2ee5e80b8a4a6326214b9b38720930",
        "0xb397c86bed35b8349b782a5cb3d0ac4722ca219b",
        "0xd1e95d1b1efd0eb23b1f1223b05d5a0130b2f032",
        "0xd5fc10af36af1b0dfe01b5be8d7f889c3c1a03e5",
        "0xe84f26d6e0d671723f4d6b8c99077cfeb1162cbd",
    ),
    "0xa8897b4552c075e884bdb8e7b704eb10db29bf0d": (
        "0x3c8999e6b8ae7eec906e0bf5de1e26ba4b03b0d8",
    ),
    "0x69ec552be56e6505703f0c861c40039e5702037a": (
        "0x3c8999e6b8ae7eec906e0bf5de1e26ba4b03b0d8",
    ),
    "0xb9d098e61ec165d3c530dd67ce77b18be426ea91": (
        "0x8c979f04509ad0451e739e76fe060f5170dfff1c",
    ),
}
SCANNED_DOWN_TO = 496_083_073      # ここから 12-22 までの Borrow は読み終わっている（公開 RPC）。単位はここから古い側へさかのぼる
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
USDCE = "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8"
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
USDT = "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"
DECIMALS = {WETH: 18, USDCE: 6, USDC: 6, USDT: 6}          # 利益を残してよい通貨（live/ai_live.py の換金できるお金と同じ）
PRICE_POOL = "0xc6962004f452be9203591991d15f6b388e09e8d0"  # Uniswap v3 WETH/USDC 0.05%（token0 = WETH。ドル換算だけ）
FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
QUOTER_V2 = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
FEES = (100, 500, 3000, 10000)
E18 = 10 ** 18
ZERO = "0x" + "0" * 40

DRY_ADDR = "0x00000000000000000000000000000000000fb51a"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
MIN_NET_USD = 0.05
BUY_PAD_BPS = 50                                           # 借金の通貨を買うときの余り（0.5%）。余りは返した後に売り戻す
SIM_GAS, QUOTE_GAS = 8_000_000, 40_000_000
GAS_FALLBACK = 2_500_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS, BACK_CHUNKS = 10_000, 100, 4, 4, 6
BACK_FLOOR = 60_000_000                                    # Silo v1 が Arbitrum に出た頃より前
SCAN_EVERY_SEC, REFRESH_EVERY_SEC, POOL_TTL = 60, 600, 6 * 3600
MC_CHUNK = 250
MAX_CANDIDATES = 4
SCAN_MAX_SEC = 300                                         # 依頼が続いても、ログの読み取りはこの秒数より長く後回しにしない
PARK_SEC = 1800                                            # 取れないと分かった口座を次に試算するまで。その間は機会に数えない
UNDERWATER = 0.5                                           # 担保を全部売っても借金のこの割合に届かない口座は、取れない口座として覚える

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,uint256)"
S_LIQ = sel("liquidate(address,address,address[]," + STEP + "[]," + STEP + "[],address[],address,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_SOLVENT, S_ASSETS, S_STORAGE = sel("isSolvent(address)"), sel("getAssets()"), sel("assetStorage(address)")
S_BAL, S_SUPPLY, S_SLOT0, S_LIQUIDITY = sel("balanceOf(address)"), sel("totalSupply()"), sel("slot0()"), sel("liquidity()")
S_GETPOOL = sel("getPool(address,address,uint24)")
S_QIN, S_QOUT = sel("quoteExactInput(bytes,uint256)"), sel("quoteExactOutput(bytes,uint256)")
T_BORROW = "0x" + kec(b"Borrow(address,address,uint256)").hex()
T_LIQUIDATE = "0x" + kec(b"Liquidate(address,address,uint256,uint256)").hex()
REVERT_KIND = {
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("Leftover(address)").hex(): ("sim_revert_route", "Leftover"),
    "0x" + sel("BadCallback()").hex(): ("sim_revert_route", "BadCallback"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
}
SILO_ERRORS = {"0x" + sel(n + "()").hex(): n for n in ("UserIsSolvent", "NotSolvent", "NotEnoughLiquidity", "InvalidRepay", "MinimumShareRequirement")}


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m or "lesser input" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if d[:10] in SILO_ERRORS:
        return "sim_revert_protocol", SILO_ERRORS[d[:10]]
    if d[:10] == "0x08c379a0":
        try:
            return "sim_revert_protocol", "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "req:?"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def multicall(calls, gas=None):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        tx = {"to": MULTICALL3, "data": "0x" + data.hex()}
        raw = rpc("eth_call", [dict(tx, gas=hex(gas)) if gas else tx, "latest"])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def addr(b, i=0):
    return "0x" + b[32 * i + 12:32 * i + 32].hex()


def silo_info(state):
    """silo ごとの資産と、担保・担保専用・借金の持分のトークン。変わらないので 1 回だけ読む。
    12-27：読めなかった silo・通貨があれば silo_left に残し、SCAN_EVERY_SEC ごとにそこだけ読み直す（前は最初の回に読めた分だけで、ずっと固定していた）。"""
    out, now = state.setdefault("silos", {}), time.time()
    left = [s for s in SILOS if s not in out or s in state.get("silo_left", SILOS)]
    if not left or (out and now - state.get("silo_t", 0) < SCAN_EVERY_SEC):
        return out
    state["silo_t"] = now
    got = multicall([(s, S_ASSETS) for s in left])
    pairs = [(s, a.lower()) for s, b in zip(left, got) if b for a in decode(["address[]"], b)[0]]
    miss = {s for s, b in zip(left, got) if not b}
    for (s, a), b in zip(pairs, multicall([(s, S_STORAGE + pad(a)) for s, a in pairs])):
        if not b or len(b) < 192:
            miss.add(s)
        elif addr(b, 2) != ZERO:
            out.setdefault(s, {})[a] = [addr(b, 0), addr(b, 1), addr(b, 2)]
            state["dirty"] = 1                              # 借り手の名簿を作り直す
    state["silo_left"] = sorted(miss)
    return out


def share(amount, total, supply, up=False):
    if not amount or not supply:
        return 0
    return -(-amount * total // supply) if up else amount * total // supply


def position(info, silo, user):
    """借り手の (担保 {通貨: 量}, 借金 {通貨: 量})。"""
    assets = list(info[silo])
    calls = []
    for a in assets:
        c, o, d = info[silo][a]
        calls += [(silo, S_STORAGE + pad(a))] + [x for t in (c, o, d) for x in ((t, S_BAL + pad(user)), (t, S_SUPPLY))]
    r, coll, debt = multicall(calls), {}, {}
    for i, a in enumerate(assets):
        s, *v = r[7 * i:7 * i + 7]
        if s is None or any(x is None for x in v):
            return None, None
        n = [word(x) for x in v]                            # assetStorage：3 担保の合計・4 担保専用の合計・5 借金の合計
        k = share(n[0], word(s, 3), n[1]) + share(n[2], word(s, 4), n[3])
        b = share(n[4], word(s, 5), n[5], up=True)
        if k:
            coll[a] = k
        if b:
            debt[a] = b
    return coll, debt


def eth_usd():
    b = multicall([(PRICE_POOL, S_SLOT0)])[0]
    return (word(b) / 2 ** 96) ** 2 * 1e12 if b else 0.0


def usd(token, amount, eth):
    return amount / 10 ** DECIMALS[token] * (eth if token == WETH else 1.0)


# ---------- 換金の道 ----------

def pools_of(state, now, pairs):
    """通貨の組ごとに、流動性のある Uniswap v3 のプール [(手数料, プール)]（大きい順に 2 つまで）。"""
    cache = state.setdefault("pools", {})
    key = lambda a, b: "-".join(sorted((a, b)))  # noqa: E731
    todo = [(a, b) for a, b in dict.fromkeys(tuple(sorted(p)) for p in pairs) if now - cache.get(key(a, b), {}).get("t", 0) > POOL_TTL]
    if todo:
        q = [(a, b, f) for a, b in todo for f in FEES]
        got = [addr(x) if x else ZERO for x in multicall([(FACTORY, S_GETPOOL + encode(["address", "address", "uint24"], [a, b, f])) for a, b, f in q])]
        real = [i for i, p in enumerate(got) if p != ZERO]
        liq = dict(zip(real, multicall([(got[i], S_LIQUIDITY) for i in real]))) if real else {}
        for a, b in todo:
            rows = [(word(liq[i]), f, got[i]) for i, (x, y, f) in enumerate(q) if (x, y) == (a, b) and liq.get(i) and word(liq[i])]
            cache[key(a, b)] = {"t": now, "v": [[f, p] for _, f, p in sorted(rows, reverse=True)[:2]]}
    return {p: cache[key(*p)]["v"] for p in pairs}


def best_path(state, now, tin, tout, amount, exact_out=False):
    """tin → tout のいちばん良い道。→ (量, [(プール, 入れる通貨)]) か (0, [])。exact_out なら量は「要る tin」（少ないほど良い）。"""
    mids = [m for m in (WETH, USDC, USDCE) if m not in (tin, tout)]
    ps = pools_of(state, now, [(tin, tout)] + [p for m in mids for p in ((tin, m), (m, tout))])
    paths = [[(tin, f, p, tout)] for f, p in ps[(tin, tout)]]
    paths += [[(tin, f1, p1, m), (m, f2, p2, tout)] for m in mids for f1, p1 in ps[(tin, m)] for f2, p2 in ps[(m, tout)]]
    if not paths:
        return 0, []

    def packed(path):
        hops = [(b, f, a) for a, f, _, b in reversed(path)] if exact_out else [(a, f, b) for a, f, _, b in path]
        return bytes.fromhex(hops[0][0][2:]) + b"".join(f.to_bytes(3, "big") + bytes.fromhex(b[2:]) for _, f, b in hops)
    r = multicall([(QUOTER_V2, (S_QOUT if exact_out else S_QIN) + encode(["bytes", "uint256"], [packed(p), amount])) for p in paths], QUOTE_GAS)
    ok = [(word(x), p) for x, p in zip(r, paths) if x and word(x)]
    if not ok:
        return 0, []
    v, p = (min if exact_out else max)(ok, key=lambda z: z[0])
    return v, [(pool, a) for a, _, pool, _ in p]


def steps(path, amount):
    """最初の 1 段だけ量を指定し、続きは「持っている全部」（0）。"""
    return [(pool, tin, amount if i == 0 else 0) for i, (pool, tin) in enumerate(path)]


def plan(state, now, coll, debt):
    """担保と借金 → 送る取引の中身。作れなければ (None, 理由)。
    いちばん大きい担保 M を売る。借金の通貨がお金（DECIMALS）なら、担保を全部そこへ替えて残りが利益。
    そうでない借金（ARB など）は、要る分（+0.5%）だけ買い、返した後に余りを売り戻す。利益はお金の通貨で残す。"""
    have = {t: coll.get(t, 0) - debt.get(t, 0) for t in {*coll, *debt}}
    short = [t for t, v in have.items() if v < 0]
    sell = [t for t, v in have.items() if v > 0]
    if not sell:
        return None, "担保が足りない"
    cash = [t for t in short if t in DECIMALS] or [t for t in sell if t in DECIMALS] or [USDCE]
    target = max(cash, key=lambda t: abs(have.get(t, 0)) / 10 ** DECIMALS[t] * (1500 if t == WETH else 1))   # 利益を残す通貨
    pre, post, touched = [], [], set(coll) | set(debt)
    for t in [t for t in short if t != target]:             # お金でない借金・小さい借金を先に買う
        need = -have[t] + -have[t] * BUY_PAD_BPS // 10000 + 1
        best = None
        for c in sell:
            q, path = best_path(state, now, c, t, need, exact_out=True)
            if path and q <= have[c] and (best is None or q * have[best[0]] < best[1] * have[c]):   # 担保に占める割合が小さい方
                best = (c, q, path)
        if not best:
            return None, "借金の通貨を買う道が無い"
        c, q, path = best
        q += q * 10 // 10000 + 1                            # 見積もりから試算までの値動きの分
        pre += steps(path, min(q, have[c]))
        have[c] -= min(q, have[c])
        touched |= {x for _, x in path}
        _, back = best_path(state, now, t, target, max(1, need * BUY_PAD_BPS // 10000))
        if not back:
            return None, "余りを売り戻す道が無い"
        post += steps(back, 0)
        touched |= {x for _, x in back}
    for c in [c for c in sell if c != target and have[c] > 0]:
        _, path = best_path(state, now, c, target, have[c])
        if not path:
            return None, "担保を売る道が無い"
        row = steps(path, 0 if not debt.get(c) else have[c])
        (pre if have.get(target, 0) < 0 else post).extend(row)
        touched |= {x for _, x in path}
    debts = sorted(debt, key=lambda t: t != target)
    return {"debts": debts, "pre": pre, "post": post, "tokens": sorted(touched - {target}), "profit": target}, ""


def liq_data(silo, user, p, min_profit=1):
    """本番で送るのと同じ calldata。"""
    return S_LIQ + encode(["address", "address", "address[]", STEP + "[]", STEP + "[]", "address[]", "address", "uint256"],
                          [silo, user, p["debts"], p["pre"], p["post"], p["tokens"], p["profit"], min_profit])


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner は slot 0）。"""
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: "0x" + pad(owner).hex()}}}


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


# ---------- 借り手と相手 ----------

def known(state):
    if "users" not in state:
        state["users"] = {s: {u: 0 for u in SEEDS.get(s, ())} for s in SILOS}
    return state["users"]


def read_logs(frm, to):
    return rpc("eth_getLogs", [{"address": list(SILOS), "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQUIDATE]]}], 20) or []


def scan(state, head, res):
    """新しい側（借り手と、他人の清算）と、古い側（借り手だけ）を読む。→ 他人の清算 [(ブロック, 取引, silo, 借り手)]"""
    users, tip, liqs = known(state), head - LOG_LAG, []
    state.setdefault("fwd", max(0, tip - 20_000))
    state.setdefault("back", SCANNED_DOWN_TO)

    def take(logs):
        for lg in logs:
            s, u, b = lg["address"].lower(), "0x" + lg["topics"][2][-40:].lower(), int(lg["blockNumber"], 16)
            if s not in users:
                continue
            if lg["topics"][0] == T_LIQUIDATE:
                liqs.append((b, lg["transactionHash"], s, u))
            elif u not in users[s]:
                users[s][u] = b
                state["dirty"] = 1
    for side, n in (("fwd", FWD_CHUNKS), ("back", BACK_CHUNKS)):
        for _ in range(n):
            chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
            frm, to = (state["fwd"], min(state["fwd"] + chunk - 1, tip)) if side == "fwd" else (max(BACK_FLOOR, state["back"] - chunk), state["back"] - 1)
            if frm > to:
                break
            try:
                logs = read_logs(frm, to)
            except Exception as e:  # noqa: BLE001
                fail(res, rpc_kind(e), side + ":" + str(e)[:110])
                state["chunk"] = max(MIN_CHUNK, chunk // 4)
                break
            state["chunk"] = min(LOG_CHUNK, chunk * 2)
            keep = len(liqs)
            take(logs)
            if side == "back":
                del liqs[keep:]                             # 古い清算は見比べない
                state["back"] = frm
            else:
                state["fwd"] = to + 1
    return liqs


def refresh(state, info, res):
    """借金の残っている借り手だけを active に残す（毎回読むのはこの人たちだけ）。"""
    q = [(s, u, a) for s, m in known(state).items() if s in info for u in m for a in info[s]]
    act = {}
    for (s, u, a), b in zip(q, multicall([(info[s][a][2], S_BAL + pad(u)) for s, u, a in q])):
        if b is None or word(b):                            # 読めないときは残す
            act.setdefault(s, {})[u] = 1
    state["active"] = {s: sorted(m) for s, m in act.items()}
    state.pop("dirty", None)
    res["n_known"] = sum(len(m) for m in known(state).values())


def judge(state, liqs, res):
    """他人の清算：先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、知らない借り手 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, s, u in dict.fromkeys(liqs):
        k = s + u
        e = eps.get(k)
        if e and e["block"] < b:
            r = "won_race"
        elif u in (state.get("active") or {}).get(s, []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        eps.pop(k, None)
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "silo": s[:10], "user": u, "race": r, "ours": e}]


# ---------- 1 回 ----------

def park(state, res, row, key, why, now):
    """取れないと分かった口座。PARK_SEC の間は機会に数えず、試算もしない（健全に戻れば消える）。"""
    state.setdefault("parked", {})[key] = {"t": int(now), "why": why}
    row["parked"] = why
    res["opportunities"] -= 1


def underwater(state, now, coll, debt, eth):
    """借金が全部お金のとき、担保を全部売った額（ドル）が借金の UNDERWATER 倍に届かなければ、その理由。届く・分からないときは ""。"""
    if not eth or not all(t in DECIMALS for t in debt):
        return ""
    owe = sum(usd(t, v, eth) for t, v in debt.items())
    got = sum(usd(t, v, eth) if t in DECIMALS else usd(USDC, best_path(state, now, t, USDC, v)[0], eth) for t, v in coll.items())
    return f"不良債権：担保 {got:.2f} ドル・借金 {owe:.2f} ドル" if got < owe * UNDERWATER else ""


def evaluate(state, res, info, silo, user, head, now, eth):
    """割れた借り手 1 人を、本番と同じ取引で試算する。"""
    row = {"silo": silo[:10], "user": user}
    res["candidates"].append(row)
    res["opportunities"] += 1
    coll, debt = position(info, silo, user)
    if coll is None or not debt:
        row["result"] = "借金か担保が読めない"
        return fail(res, "no_opportunity")
    if eth and all(t in DECIMALS for t in coll):            # 担保が全部お金なら、利益は担保の合計を超えない
        cap = sum(usd(t, v, eth) for t, v in coll.items())
        if cap < MIN_NET_USD:
            row.update({"result": "塵", "coll_usd": round(cap, 5)})
            park(state, res, row, silo + user, f"塵：担保 {cap:.4f} ドル", now)
            return fail(res, "dust_skipped")
    p, why = plan(state, now, coll, debt)
    row.update({"coll": {t[:8]: v for t, v in coll.items()}, "debt": {t[:8]: v for t, v in debt.items()}})
    if not p:
        row["result"] = why
        deep = underwater(state, now, coll, debt, eth)
        if deep:
            park(state, res, row, silo + user, deep, now)
        return fail(res, "no_route")
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(silo, user, p).hex()}
    try:
        profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row["result"] = name
        if name == "MinimumShareRequirement":               # 返すと持分の総量が決まりより小さく残る。ほかの借り手が増えるまで誰にも取れない
            park(state, res, row, silo + user, name, now)
        elif kind == "sim_revert_protocol":                 # 返しきれずに取り消し：値段が倍にならないと取れない口座は覚える
            deep = underwater(state, now, coll, debt, eth)
            if deep:
                park(state, res, row, silo + user, deep, now)
        return fail(res, kind, name)
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gas_price = int(rpc("eth_gasPrice", []), 16)
    if not gas_price:                                       # 12-27：ガス価格が分からないのに、ガス代 0 で黒字にしない
        row["result"] = "ガス価格が読めない"
        return fail(res, "price_unreliable")
    cost = gas * gas_price / E18 * eth
    gain = usd(p["profit"], profit, eth)
    net = gain - cost
    row.update({"result": "sim_ok", "profit": profit, "in": p["profit"][:8], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5)})
    if net < MIN_NET_USD:
        if gain < MIN_NET_USD:                              # ガス代が 0 でも届かない
            park(state, res, row, silo + user, f"塵：売って {gain:.4f} ドル", now)
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    units = int(cost / usd(p["profit"], 10 ** DECIMALS[p["profit"]], eth) * 10 ** DECIMALS[p["profit"]]) if eth else 0
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。先に取られていれば silo が取り消す
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Silo v1 の清算 {user[:10]} 純益 {net:.3f} ドル",
                                          "data": "0x" + liq_data(silo, user, p, min_profit_for(profit, units)).hex()})
    eps = state.setdefault("episodes", {})
    if silo + user not in eps:                              # 同じ機会は 1 回だけ数える
        eps[silo + user] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    info = silo_info(state)
    if not info:
        return fail(res, "no_opportunity", "silo が読めない")
    if "active" not in state or state.get("dirty") or now - state.get("refresh_t", 0) >= REFRESH_EVERY_SEC:
        refresh(state, info, res)
        state["refresh_t"] = now
    who = [(s, u) for s, m in state["active"].items() for u in m]
    flags = multicall([(s, S_SOLVENT + pad(u)) for s, u in who])
    bad = [k for k, b in zip(who, flags) if b and word(b) == 0]
    hold = {k for k, b in zip(who, flags) if b is None} | set(bad)     # 12-27：読めなかった人を「健全に戻った」と扱わない（休みの解除・終わりの印を付けない）
    res.update({"watching": len(who), "unread": sum(b is None for b in flags), "insolvent": len(bad)})
    parked = state.setdefault("parked", {})
    for k in [k for k, v in parked.items() if now - v["t"] >= PARK_SEC or (k[:42], k[42:]) not in hold]:
        del parked[k]                                       # 時間が来た・健全に戻った
    todo = [k for k in bad if k[0] + k[1] not in parked]    # 取れない口座が試算の枠（MAX_CANDIDATES）を埋めないように先に外す
    # 12-27：試算が落ちた口座は後ろに回す（落ち続ける口座が枠を埋めると、5 番目からは順番が来なかった）
    tried = state["tried"] = {k: t for k, t in (state.get("tried") or {}).items() if (k[:42], k[42:]) in hold}
    todo.sort(key=lambda k: tried.get(k[0] + k[1], 0))
    if todo:
        eth = eth_usd()
        if not eth:                                         # 12-27：ETH の値段が無いとガス代が 0 ドルに見え、USDC などの利益がそのまま黒字になっていた
            fail(res, "price_unreliable")
        for s, u in todo[:MAX_CANDIDATES] if eth else []:
            n, errs = len(res.get("intents", [])), res["errors"]
            evaluate(state, res, info, s, u, head, now, eth)
            if len(res.get("intents", [])) > n:
                tried.pop(s + u, None)
            elif res["errors"] == errs:                     # 通信の失敗は、試したことにしない
                tried[s + u] = now
    else:
        fail(res, "no_opportunity")
    res["parked"] = {k[42:52]: v["why"] for k, v in parked.items()}
    eps = state.setdefault("episodes", {})
    for k in [k for k in eps if (k[:42], k[42:]) not in hold and "gone_block" not in eps[k]]:
        eps[k]["gone_block"] = head                         # 健全に戻った（値段が戻った・返した・取られた）
    late = now - state.setdefault("scan_t", now - SCAN_EVERY_SEC)
    if late >= SCAN_EVERY_SEC and (not res.get("intents") or late >= SCAN_MAX_SEC):      # 依頼が出た回はすぐ渡す（ログは次の回）。12-27：ただし SCAN_MAX_SEC まで
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
    for k in [k for k, e in eps.items() if head - e.get("gone_block", head) > 5000]:
        del eps[k]
    res.update({"race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]),
                "n_known": sum(len(m) for m in known(state).values()),
                "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "chunk": state.get("chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# SiloFlashLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610055575f3560e01c80630ed9b43d146100595780637a4e4ecf1461007f5780638da5cb5b14610094578063e7b43da5146100be578063fa461e33146100d1575b5f80fd5b61006c610067366004610bf9565b6100e4565b6040519081526020015b60405180910390f35b61009261008d366004610d03565b610540565b005b5f546100a6906001600160a01b031681565b6040516001600160a01b039091168152602001610076565b6100926100cc366004610d6a565b610598565b6100926100df366004610e38565b61076b565b5f80546001600160a01b0316331461010f576040516330cd747160e01b815260040160405180910390fd5b6001546001600160a01b03161561013957604051633ef3337560e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa15801561017d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101a19190610e86565b6040805160018082528183019092529192505f9190602080830190803683370190505090508d815f815181106101d9576101d9610eb1565b60200260200101906001600160a01b031690816001600160a01b0316815250508e60015f6101000a8154816001600160a01b0302191690836001600160a01b031602179055508e6001600160a01b03166393a94ca3828f8f8f8f6040516020016102469493929190610ec5565b6040516020818303038152906040526040518363ffffffff1660e01b8152600401610272929190610f9e565b5f604051808303815f87803b158015610289575f80fd5b505af115801561029b573d5f803e3d5ffd5b5050600180546001600160a01b0319169055505f90505b888110156102f2576102ea8a8a838181106102cf576102cf610eb1565b9050606002018036038101906102e591906110a7565b6107f2565b6001016102b2565b506040516370a0823160e01b815230600482015282906001600160a01b038716906370a0823190602401602060405180830381865afa158015610337573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035b9190610e86565b61036591906110c8565b925082158061037357508383105b156103a05760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f5b868110156104d857856001600160a01b03168888838181106103c6576103c6610eb1565b90506020020160208101906103db91906110ed565b6001600160a01b03161415801561047f57508787828181106103ff576103ff610eb1565b905060200201602081019061041491906110ed565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610458573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061047c9190610e86565b15155b156104d05787878281811061049657610496610eb1565b90506020020160208101906104ab91906110ed565b604051633c81d42560e11b81526001600160a01b039091166004820152602401610397565b6001016103a2565b505f546040516001600160a01b0390911660248201526044810184905261052e9086906064015b60408051601f198184030181529190526020810180516001600160e01b031663a9059cbb60e01b179052610aa7565b50509c9b505050505050505050505050565b5f546001600160a01b0316331461056a576040516330cd747160e01b815260040160405180910390fd5b5f546040516001600160a01b039091166024820152604481018290526105949083906064016104ff565b5050565b6001546001600160a01b0316331415806105bb57506001546001600160a01b0316155b156105d957604051630d84beff60e31b815260040160405180910390fd5b5f806105e7838501856111a2565b915091505f5b81518110156106205761061882828151811061060b5761060b610eb1565b60200260200101516107f2565b6001016105ed565b505f5b825181101561075d5761068f83828151811061064157610641610eb1565b60209081029190910101516040513360248201525f1960448201526064015b60408051601f198184030181529190526020810180516001600160e01b031663095ea7b360e01b179052610aa7565b336001600160a01b031663976ce4958483815181106106b0576106b0610eb1565b60209081029190910101516040516001600160e01b031960e084901b1681526001600160a01b039182166004820152908f1660248201525f1960448201526064015f604051808303815f87803b158015610708575f80fd5b505af115801561071a573d5f803e3d5ffd5b5050505061075583828151811061073357610733610eb1565b60209081029190910101516040513360248201525f6044820152606401610660565b600101610623565b505050505050505050505050565b6002546001600160a01b03163314158061078e57506002546001600160a01b0316155b156107ac57604051630d84beff60e31b815260040160405180910390fd5b6003546107ec906001600160a01b0316335f87136107ca57856107cc565b865b6040516001600160a01b03909216602483015260448201526064016104ff565b50505050565b5f81604001515f14610808578160400151610874565b60208201516040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610850573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108749190610e86565b9050805f03610881575050565b5f82602001516001600160a01b0316835f01516001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa1580156108cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f3919061125d565b6001600160a01b0316149050801581610984575082602001516001600160a01b0316835f01516001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610954573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610978919061125d565b6001600160a01b031614155b156109a257604051630d84beff60e31b815260040160405180910390fd5b82516020840151600380546001600160a01b039283166001600160a01b03199182161790915560028054929093169116811790915563128acb08308385816109fe5773fffd8963efd1fc6a506488495d951d5263988d25610a05565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610a6c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a909190611278565b5050600280546001600160a01b0319169055505050565b5f80836001600160a01b031683604051610ac1919061129a565b5f604051808303815f865af19150503d805f8114610afa576040519150601f19603f3d011682016040523d82523d5f602084013e610aff565b606091505b5091509150811580610b2d5750805115801590610b2d575080806020019051810190610b2b91906112b5565b155b156107ec57604051631fa04fcd60e11b815260040160405180910390fd5b6001600160a01b0381168114610b5f575f80fd5b50565b8035610b6d81610b4b565b919050565b5f8083601f840112610b82575f80fd5b5081356001600160401b03811115610b98575f80fd5b6020830191508360208260051b8501011115610bb2575f80fd5b9250929050565b5f8083601f840112610bc9575f80fd5b5081356001600160401b03811115610bdf575f80fd5b602083019150836020606083028501011115610bb2575f80fd5b5f805f805f805f805f805f806101008d8f031215610c15575f80fd5b610c1e8d610b62565b9b50610c2c60208e01610b62565b9a506001600160401b0360408e01351115610c45575f80fd5b610c558e60408f01358f01610b72565b909a5098506001600160401b0360608e01351115610c71575f80fd5b610c818e60608f01358f01610bb9565b90985096506001600160401b0360808e01351115610c9d575f80fd5b610cad8e60808f01358f01610bb9565b90965094506001600160401b0360a08e01351115610cc9575f80fd5b610cd98e60a08f01358f01610b72565b9094509250610cea60c08e01610b62565b915060e08d013590509295989b509295989b509295989b565b5f8060408385031215610d14575f80fd5b8235610d1f81610b4b565b946020939093013593505050565b5f8083601f840112610d3d575f80fd5b5081356001600160401b03811115610d53575f80fd5b602083019150836020828501011115610bb2575f80fd5b5f805f805f805f805f60a08a8c031215610d82575f80fd5b8935610d8d81610b4b565b985060208a01356001600160401b0380821115610da8575f80fd5b610db48d838e01610b72565b909a50985060408c0135915080821115610dcc575f80fd5b610dd88d838e01610b72565b909850965060608c0135915080821115610df0575f80fd5b610dfc8d838e01610b72565b909650945060808c0135915080821115610e14575f80fd5b50610e218c828d01610d2d565b915080935050809150509295985092959850929598565b5f805f8060608587031215610e4b575f80fd5b843593506020850135925060408501356001600160401b03811115610e6e575f80fd5b610e7a87828801610d2d565b95989497509550505050565b5f60208284031215610e96575f80fd5b5051919050565b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b60408082528181018590525f90606080840188845b89811015610f0b578135610eed81610b4b565b6001600160a01b031683526020928301929190910190600101610eda565b5050848103602086810191909152868252879181015f5b88811015610f6d578335610f3581610b4b565b6001600160a01b0390811683528484013590610f5082610b4b565b168284015283860135868301529284019290840190600101610f22565b509a9950505050505050505050565b5f5b83811015610f96578181015183820152602001610f7e565b50505f910152565b604080825283519082018190525f906020906060840190828701845b82811015610fdf5781516001600160a01b031684529284019290840190600101610fba565b505050838103828501528451808252610ffd81848401858901610f7c565b601f01601f19160101949350505050565b604051601f8201601f191681016001600160401b038111828210171561103657611036610e9d565b604052919050565b5f6060828403121561104e575f80fd5b604051606081018181106001600160401b038211171561107057611070610e9d565b604052905080823561108181610b4b565b8152602083013561109181610b4b565b6020820152604092830135920191909152919050565b5f606082840312156110b7575f80fd5b6110c1838361103e565b9392505050565b818103818111156110e757634e487b7160e01b5f52601160045260245ffd5b92915050565b5f602082840312156110fd575f80fd5b81356110c181610b4b565b5f6001600160401b0382111561112057611120610e9d565b5060051b60200190565b5f82601f830112611139575f80fd5b8135602061114e61114983611108565b61100e565b808382526020820191506060602060608602880101945087851115611171575f80fd5b602087015b8581101561119557611188898261103e565b8452928401928101611176565b5090979650505050505050565b5f80604083850312156111b3575f80fd5b82356001600160401b03808211156111c9575f80fd5b818501915085601f8301126111dc575f80fd5b813560206111ec61114983611108565b82815260059290921b8401810191818101908984111561120a575f80fd5b948201945b8386101561123157853561122281610b4b565b8252948201949082019061120f565b96505086013592505080821115611246575f80fd5b506112538582860161112a565b9150509250929050565b5f6020828403121561126d575f80fd5b81516110c181610b4b565b5f8060408385031215611289575f80fd5b505080516020909101519092909150565b5f82516112ab818460208701610f7c565b9190910192915050565b5f602082840312156112c5575f80fd5b815180151581146110c1575f80fdfea26469706673582212202f882923cb0733f0c8adad62f472b75e23790acb2a1e12db08d4048dc59989f564736f6c63430008180033"
