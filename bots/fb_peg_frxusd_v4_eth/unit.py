"""fb_peg_frxusd_v4_eth：frxUSD の発行・償還（USDC と 1:1）と市場の値段の差を、軽い道（Uniswap v4）で取る単位（Ethereum）。fb_peg_frxusd_eth の軽い版。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（12-23 に公開ノードの受領書で確かめた）：
  0xdbc39c2eb68f55e00e8fbbe15a965c5169d7920b → 契約 0xb4483716448d1e0cdec57e5dee1bd4ac231e87bf（関数 0x07ed2d9c）
    0x8ade4bebe5972293071c7920f13933c23f26e197288ef728c4587e35723876d2（ブロック 26688666、発行 127.07、ガス 573,884）
    道：発行 → Fraxswap で WFRAX（受け取りを直接 v4 の PoolManager へ）→ v4 で FXS → v4 の ETH/FXS と Uniswap v2 の FXS/WETH に分けて売る → USDC
  0x1e74f65f87549960d8464b30687992885e60ed9a → 契約 0x9fc77f4251840037858a78fc29cd0a79d062d438（関数 0x88c1e895）
    0x19b7753efe5324972bcf531025c9727fe0885c0e9a50075bcdd567ee32f60d02（ブロック 26688695、償還 116.996、ガス 746,352。v4 の FXS → WFRAX を使う）
なぜ作るか：fb_peg_frxusd_eth の試算は 1 回 約 92 万〜148 万ガスで、差（0.1〜1.1 ドル）の多くがガス代で消えていた。
  この単位は全部の段を PoolManager の unlock の中で動かし、借入の契約と段ごとの受け渡しをなくす（契約は live/Contract.sol の FrxPegV4）。
試算：本番で送るのと同じ calldata を eth_call する（契約がまだ無い間は、実行後バイトコードを仮の番地に置く state override）。
  届くはずのない最低利益で頼むと NotEnough（実際の利益, 最低）で取り消しになり、実際の利益が分かる。利益は USDC の実際の額で、ガス代を引く。
差が残る長さ：プラスが続いたブロック数（closed）と、相手の取引の 1・5 ブロック前の状態での再現（replay）で測る。
割り込み（サンドイッチ・フロントラン）はしない。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_peg_frxusd_v4_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

EARNERS = ("0xb4483716448d1e0cdec57e5dee1bd4ac231e87bf", "0x9fc77f4251840037858a78fc29cd0a79d062d438")
EVIDENCE = (("0x8ade4bebe5972293071c7920f13933c23f26e197288ef728c4587e35723876d2", 26688666),
            ("0x19b7753efe5324972bcf531025c9727fe0885c0e9a50075bcdd567ee32f60d02", 26688695))
# 番地はどれも受領書に出たもの
CUSTODIAN = "0x4f95c5ba0c7c69fb2f9340e190ccee890b3bd87c"
FRXUSD = "0xcacd6fd266af91b8aed52accc382b4e165586e29"
WFRAX = "0x04acaf8d2865c0714f79da09645c13fd2888977f"
FXS = "0x3432b6a60d23ca0dfca7761b7ab56459d9c964d0"
FRAX = "0x853d955acef822db058eb8505911ed77f175b99e"
FRXETH = "0x5e8422345238f34275888049021821e8e08caa1f"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
ETH = "0x" + "0" * 40              # v4 のプールの中の ETH（包んでいない）


def v4_id(fee, spacing, n):
    """v4 のプールを表す仮の番地（契約が手数料と刻みを読み取る。フックなしのプールだけ）。n は同じ手数料・刻みの別の組を分ける番号。"""
    return "0x" + format(fee << 32 | spacing << 8 | n, "040x")


P_FR_WF = "0x0fe046a9027d8ce9a909f0c93ea2ddcfd8090f87"      # Fraxswap
P_FX_W2 = "0xecba967d84fcf0405f6b32bc45f4d36bfdbb2e81"      # Uniswap v2（factory() = 0x5c69bee7…）
P_FX_LF_A = "0x03b59bd1c8b9f6c265ba0c3421923b93f15036fa"    # Fraxswap
P_FX_LF_B = "0xe1573b9d29e2183b1af0e743dc2754979a40d237"    # v2
P_LF_U = "0xdcef968d416a41cdac0ed8702fac8128a64241a2"       # Curve FRAX/USDC
P_FX_FE = "0x49fd21c5c8813b1bae4e5507c556391d6dd9e9f1"      # Fraxswap
P_FE_W = "0x9c3b46c0ceb5b9e304fcd6d88fc50f7dd24b31bc"       # Curve WETH/frxETH
P_U_W = "0xe0554a476a092703abdb3ef35c80e0d76d32939f"        # Uniswap v3 0.01%
# PositionManager.poolKeys で中身を確かめた（12-23）：0x5e1508a3… = WFRAX/FXS・100・1、0xbac89977… = ETH/FXS・9000・90。どれもフックなし
V4_WF_FX = v4_id(100, 1, 1)
V4_E_FX = v4_id(9000, 90, 1)
V4_E_U = v4_id(500, 10, 1)
POOLS = {CUSTODIAN: (USDC, FRXUSD), P_FR_WF: (FRXUSD, WFRAX), P_FX_W2: (FXS, WETH), P_FX_LF_A: (FXS, FRAX), P_FX_LF_B: (FXS, FRAX), P_LF_U: (FRAX, USDC),
         P_FX_FE: (FXS, FRXETH), P_FE_W: (WETH, FRXETH), P_U_W: (USDC, WETH), V4_WF_FX: (WFRAX, FXS), V4_E_FX: (ETH, FXS), V4_E_U: (ETH, USDC)}
KINDS = {CUSTODIAN: {"k": "custodian"}, P_FR_WF: {"k": "v2out"}, P_FX_W2: {"k": "v2"}, P_FX_LF_A: {"k": "v2out"}, P_FX_LF_B: {"k": "v2"}, P_LF_U: {"k": "curvei", "coins": [FRAX, USDC]},
         P_FX_FE: {"k": "v2out"}, P_FE_W: {"k": "curvei", "coins": [WETH, FRXETH]}, P_U_W: {"k": "v3", "fee": 100},
         V4_WF_FX: {"k": "v4", "fee": 100, "ts": 1}, V4_E_FX: {"k": "v4", "fee": 9000, "ts": 90}, V4_E_U: {"k": "v4", "fee": 500, "ts": 10}}
# FXS → USDC の道と、1 本足すごとに増えるガスのおおよそ（12-23 にブロック 26688527 で 1 本ずつ測った値から。選ぶときだけに使い、決めた後は eth_estimateGas で測る）
EXITS = (([V4_E_FX, V4_E_U], 110_000), ([P_FX_W2, P_U_W], 240_000), ([P_FX_LF_B, P_LF_U], 300_000), ([P_FX_LF_A, P_LF_U], 400_000), ([P_FX_FE, P_FE_W, P_U_W], 470_000))
SHARED = (({2, 3}, 150_000), ({1, 4}, 90_000))      # 同じプールを 1 回にまとめられる組は、そのぶん軽い
GAS_BASE = 350_000
HEAD = [CUSTODIAN, P_FR_WF, V4_WF_FX]
LOOPS = ("mint", "redeem")
SIZES = (40, 60, 90, 130, 190, 260, 370, 500, 700, 1000, 1900)     # USDC。相手は 117〜850
SPLITS = 6
MAX_PATHS = 3
THIN4 = (V4_WF_FX, V4_E_FX)                  # 今の値段と流動性から計算する
DEEP = (V4_E_U, P_U_W, P_LF_U, P_FE_W)       # 深いので、130 ドル分の値段をそのまま使う
DEEP_AMT = {USDC: 130 * 10 ** 6, FRAX: 130 * 10 ** 18, WETH: 8 * 10 ** 16, ETH: 8 * 10 ** 16, FRXETH: 8 * 10 ** 16}
REEVAL_SEC = 120
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"          # Uniswap QuoterV2
QUOTER4 = "0x52f0e24d1c21c8a0cb1e5a5dd6198556bd9e1203"         # Uniswap V4Quoter
STATE4 = "0x7ffe42c4a5deea5b0fec41c94c136cf115597227"          # Uniswap v4 StateView
MC_CHUNK = 60
QUOTE_GAS = 25_000_000
SIM_GAS = 8_000_000
GAS_FALLBACK = 900_000
LOG_CHUNK = 100
FWD_CHUNKS = 5
STEP_BUDGET_SEC = 25
WATCH_SEC, POLL_SEC = 20, 1.0
REPLAY_BACK = (1, 5)
REPLAY_TRIES = 3
DEAL_USD = 0.01                  # 見積もりがこの額より下なら試算しない
SIM_TOP, GAS_TOP = 8, 3
USED_OF_EST = 0.9                # 実際に使うガス ÷ 見積もり（前の契約の実測 0.85〜0.87 より厳しめ。この契約ではまだ測っていない）
MIN_KEEP = 0.9                   # 契約の最低利益：試算の利益のこの割合（ガス代より下にはしない）

# 毎週木曜 00:00 UTC の fb_keeper_vlcvx_kick_eth も同じ残高を使う（12-23 の予行で 1 回 100 ドル超。5 人分で 約 0.00034 ETH）。
# その 2 日前からは、送った後の残高がこれを割る依頼を出さない（こちらは 1 回 1 ドル未満）
WEEK = 7 * 86400
KEEP_BEFORE, KEEP_WEI = 2 * 86400, 4 * 10 ** 14

OWNER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"             # 契約を呼べるただ 1 つのアドレス（公開情報）
DRY_ADDR = "0x00000000000000000000000000000000000fb1c4"          # 契約がまだ無い間の仮の置き場所
DEPLOYED = Path(__file__).resolve().parents[2] / "live" / "ai_deployed.json"
READS = ThreadPoolExecutor(max_workers=12)

SESSION = requests.Session()
SESSION.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=24))
BLOCK = ["latest"]               # 再現のときだけ前のブロックにする


def sel(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return h.digest()[:4]


S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_MAXDEP = sel("maxDeposit(address)")
S_RES, S_SLOT0, S_FEE = sel("getReserves()"), sel("slot0()"), sel("fee()")
S_DYI = sel("get_dy(int128,int128,uint256)")
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
S_QUOTE4 = sel("quoteExactInputSingle(((address,address,uint24,int24,address),bool,uint128,bytes))")
S_SLOT04, S_LIQ4 = sel("getSlot0(bytes32)"), sel("getLiquidity(bytes32)")
S_ETHBAL = sel("getEthBalance(address)")
S_NOT_ENOUGH = sel("NotEnough(uint256,uint256)")
S_TAKE = sel("take((uint8,uint8,address,address,address,uint256)[],uint256)")      # live/Contract.sol（FrxPegV4）
KIND = {"v2out": 2, "v2": 3, "v3": 4, "v4": 9}


def other(pool, tin):
    a, b = POOLS[pool]
    return b if tin == a else a


def pool_key(p):
    m, (a, b) = KINDS[p], POOLS[p]
    return (min(a, b), max(a, b), m["fee"], m["ts"], ETH)


def pool_hash(p):
    h = keccak.new(digest_bits=256)
    h.update(encode(["address", "address", "uint24", "int24", "address"], list(pool_key(p))))
    return h.digest()


def leg_kind(p, tin):
    k = KINDS[p]["k"]
    if k == "custodian":
        return 0 if tin == USDC else 1
    return 5 + KINDS[p]["coins"].index(tin) if k == "curvei" else KIND[k]


def take_data(plan, min_usdc):
    """契約に渡すデータ。USDC を渡す段は量そのもの、ほかは「いまの貸しのうち使う割合」で、最後に使う所は全部（1e18）にする＝端数を残さない。
    1 か所で作って次の段だけが使う通貨は、PoolManager を通さず直接渡す（out 1 = 契約が受け取る、2 = 次のプールが受け取る）。"""
    legs = plan["legs"]
    left, out = {}, []
    for p, tin, amt in legs:
        left[tin] = left.get(tin, 0) + amt
    for n, (p, tin, amt) in enumerate(legs):
        k, tout = leg_kind(p, tin), other(p, tin)
        if tin == USDC:
            share = amt
        else:
            share = 10 ** 18 if amt >= left[tin] else amt * 10 ** 18 // left[tin]
            left[tin] -= amt
        to = 0
        nxt = leg_kind(legs[n + 1][0], legs[n + 1][1]) if n + 1 < len(legs) else None
        alone = sum(1 for q, t, _ in legs if other(q, t) == tout) == 1 and sum(1 for _, t, _ in legs if t == tout) == 1
        if k != 9 and alone and tout != USDC and legs[n + 1][1] == tout:
            to = 2 if nxt in (2, 3) else 1 if nxt in (0, 1, 5, 6) else 0
        out.append((k, to, p, tin, tout, share))
    return "0x" + (S_TAKE + encode(["(uint8,uint8,address,address,address,uint256)[]", "uint256"], [out, min_usdc])).hex()


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    hdr = {"X-QD-Caller": NAME, "X-QD-Fresh": "1"}      # 12-23：中継の 2 秒の覚えを使わない（前のブロックの値で判断しない）
    try:
        r = SESSION.post(RELAY, json=body, headers=hdr, timeout=timeout)
    except requests.ConnectionError:      # 中継の接続切れは 1 回だけやり直す
        r = SESSION.post(RELAY, json=body, headers=hdr, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def is_revert(e):
    return isinstance(e, RpcError) and ("revert" in str(e).lower() or bool(e.err.get("data")))


def rpc_kind(e):
    m = str(e).lower()
    if "range" in m or "too many results" in m or "response size" in m:
        return "rpc_range"
    if "missing trie" in m or "archive" in m or "pruned" in m or "historical state" in m:
        return "rpc_no_archive"
    if "not found" in m or "lag" in m or "beyond" in m:
        return "rpc_lag"
    return "rpc_denied"


def word(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def multi(calls, gas=QUOTE_GAS):
    """aggregate3（失敗してもよい）。→ [(成否, 戻り値)]"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(t, True, d) for t, d in calls]])
    r = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(gas)}, BLOCK[0]])
    return decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]


def multicall(calls):
    parts = [calls[i:i + MC_CHUNK] for i in range(0, len(calls), MC_CHUNK)]
    return [x for r in (READS.map(multi, parts) if len(parts) > 1 else map(multi, parts)) for x in r]


def v2_out(x, rin, rout, fee):
    """fee：手元に残る割合（1 万分のいくつ）。Uniswap v2 は 9970、Fraxswap はプールごとに違う（fee() で読む）。"""
    return x * fee * rout // (rin * 10000 + x * fee) if x > 0 and rin > 0 else 0


def v4_out(x, up, sqrt_p, liq, fee):
    """Uniswap v4 の 1 つの範囲の中での受け取り（up：通貨 0 を渡す）。fee は 100 万分のいくつ。範囲をまたぐほど大きい額ではずれるが、選んだ後に本物で試す。"""
    x = x * (10 ** 6 - fee) // 10 ** 6
    if x <= 0 or liq <= 0 or sqrt_p <= 0:
        return 0
    q = 2 ** 96
    if up:
        nxt = liq * q * sqrt_p // (liq * q + x * sqrt_p)
        return liq * (sqrt_p - nxt) // q
    nxt = sqrt_p + x * q // liq
    return liq * q * (nxt - sqrt_p) // nxt // sqrt_p


def quote(mk, p, tin, amt):
    """プール p に tin を amt 渡したときの受け取り。読み取りはしない（mk は read_state がまとめて読んだもの）。"""
    k = KINDS[p]["k"]
    if amt <= 0:
        return 0
    if k == "custodian":             # 1:1・手数料 0（違っていれば、この後の本物の試算で分かる）
        return amt * 10 ** 12 if tin == USDC else amt // 10 ** 12
    if k in ("v2", "v2out"):
        r0, r1, fee = mk[p]
        return v2_out(amt, r0, r1, fee) if tin < other(p, tin) else v2_out(amt, r1, r0, fee)
    if p in DEEP:                    # 深いプール：130 ドル分の値段をそのまま当てはめる
        a, o = mk[(p, tin)]
        return amt * o // a
    return v4_out(amt, tin < other(p, tin), *mk[(p, tin)])


def run_paths(mk, jobs):
    """jobs = [(道, 始めの通貨, 量)] → [(終わりの量, [(プール, 渡す通貨, 量)])]"""
    out = []
    for path, tin, amt in jobs:
        legs = []
        for p in path:
            legs.append((p, tin, amt))
            amt, tin = quote(mk, p, tin, amt), other(p, tin)
        out.append((amt, legs))
    return out


def allocate(table, parts):
    """table[道][k] = k 個分を流した出力。1 個ずつ、増え方のいちばん大きい道へ足す。→ [道ごとの個数]"""
    n = [0] * len(table)
    for _ in range(parts):
        best = max(range(len(table)), key=lambda b: table[b][n[b] + 1] - table[b][n[b]])
        n[best] += 1
    return n


def merge(legs):
    """同じプールを 2 回使う所を 1 回にまとめる。USDC を渡す段は最初の所、ほかは最後の所に置く（使う前に全部そろう）。"""
    total, where = {}, {}
    for n, (p, tin, amt) in enumerate(legs):
        total[(p, tin)] = total.get((p, tin), 0) + amt
        where[(p, tin)] = where.get((p, tin), n) if tin == USDC else n
    return [(p, tin, total[(p, tin)]) for p, tin in sorted(total, key=lambda k: where[k])]


def exit_gas(s):
    return sum(EXITS[b][1] for b in s) - sum(g for pair, g in SHARED if pair <= set(s))


def pick_splits(table, gas_unit):
    """table[道][k] = k 個分を流した出力。道の組（MAX_PATHS 本まで）ごとに、いちばん多く受け取る分け方 → [(ガスの分を引いた値, 道ごとの個数, 出力)]（良い順）。
    gas_unit：ガス 1 あたりの、出力の通貨での値。"""
    rows = []
    for r in range(1, MAX_PATHS + 1):
        for s in combinations(range(len(table)), r):
            n = allocate([table[b] for b in s], SPLITS)
            if not all(n):
                continue             # 使わない道がある組は、小さい組と同じ
            got = [0] * len(table)
            for b, k in zip(s, n):
                got[b] = k
            out = sum(table[b][k] for b, k in enumerate(got))
            if all(table[b][k] > 0 for b, k in enumerate(got) if k):
                rows.append((out - gas_unit * exit_gas(s), got, out))
    return sorted(rows, key=lambda x: -x[0])


def estimate_mint(reserves, gas_usd, cap=None):
    sizes = [s * 10 ** 6 for s in SIZES if cap is None or s * 10 ** 6 <= cap]
    first = run_paths(reserves, [(HEAD, USDC, s) for s in sizes])
    keys = [(i, b, k) for i, (o, _) in enumerate(first) if o > 0 for b in range(len(EXITS)) for k in range(1, SPLITS + 1)]
    got = dict(zip(keys, run_paths(reserves, [(EXITS[b][0], FXS, first[i][0] * k // SPLITS) for i, b, k in keys])))
    out = []
    for i, s in enumerate(sizes):
        if first[i][0] <= 0:
            continue
        table = [[0] + [got[(i, b, k)][0] for k in range(1, SPLITS + 1)] for b in range(len(EXITS))]
        for net, n, o in pick_splits(table, gas_usd * 1e6)[:2]:
            legs = list(first[i][1])
            for b, k in enumerate(n):
                if k:
                    legs += got[(i, b, k)][1]
            out.append({"loop": "mint", "size": s, "out": o, "rough": net - s, "legs": merge(legs)})
    return out


def estimate_redeem(reserves, gas_usd):
    sizes = [s * 10 ** 6 for s in SIZES]
    back = [(list(reversed(p)), g) for p, g in EXITS]
    keys = [(i, b, k) for i in range(len(sizes)) for b in range(len(back)) for k in range(1, SPLITS + 1)]
    got = dict(zip(keys, run_paths(reserves, [(back[b][0], USDC, sizes[i] * k // SPLITS) for i, b, k in keys])))
    plans = []
    for i, s in enumerate(sizes):
        table = [[0] + [got[(i, b, k)][0] for k in range(1, SPLITS + 1)] for b in range(len(back))]
        best = max(row[SPLITS] for row in table)
        for net, n, o in pick_splits(table, gas_usd * 1e6 * best / s)[:2]:
            legs, used = [], 0
            for b, k in enumerate(n):
                if k:
                    legs += got[(i, b, k)][1]
                    used += sizes[i] * k // SPLITS
            plans.append({"loop": "redeem", "size": used, "mid": o, "rough_gas": exit_gas([b for b, k in enumerate(n) if k]), "legs": legs})
    ends = run_paths(reserves, [(list(reversed(HEAD)), FXS, x["mid"]) for x in plans])
    return [{"loop": "redeem", "size": x["size"], "out": o, "rough": o - x["size"] - x["rough_gas"] * gas_usd * 1e6, "legs": merge(x["legs"]) + legs}
            for x, (o, legs) in zip(plans, ends) if o > 0]


def estimate(reserves, gas_usd, cap=None):
    """gas_usd：ガス 1 あたりのドル。→ 見積もり（ガス代のおおよそを引いて良い順）"""
    return sorted(estimate_mint(reserves, gas_usd, cap) + estimate_redeem(reserves, gas_usd), key=lambda x: -x["rough"])


def eth_usd(sqrt_p):
    """0xe0554a47（USDC/WETH）の slot0 → ETH のドル。token0 = USDC（6 桁）、token1 = WETH（18 桁）。"""
    raw = (sqrt_p / 2 ** 96) ** 2
    return 1e12 / raw if raw > 0 else 0.0


def deep_asks():
    """深いプールに、約 130 ドル分を両方の向きで聞く。→ [(プール, 渡す通貨, 量, (宛先, データ))]"""
    out = []
    for p in DEEP:
        m = KINDS[p]
        for tin in POOLS[p]:
            amt = DEEP_AMT[tin]
            if m["k"] == "v3":
                c = (QUOTER, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(tin, other(p, tin), amt, m["fee"], 0)]))
            elif m["k"] == "v4":
                c = (QUOTER4, S_QUOTE4 + encode(["((address,address,uint24,int24,address),bool,uint128,bytes)"], [(pool_key(p), tin < other(p, tin), amt, b"")]))
            else:
                i = m["coins"].index(tin)
                c = (p, S_DYI + encode(["uint256"] * 3, [i, 1 - i, amt]))
            out.append((p, tin, amt, c))
    return out


def read_state():
    """見積もりに要るものを 1 回で全部読む。→ (指紋, 値段と準備金, eth_usd, 発行の上限)"""
    v2s = [p for p, m in KINDS.items() if m["k"] in ("v2", "v2out")]
    fees, asks = [p for p in v2s if KINDS[p]["k"] == "v2out"], deep_asks()
    calls = [(P_U_W, S_SLOT0), (CUSTODIAN, S_MAXDEP + encode(["address"], [MULTICALL3]))]
    calls += [(p, S_RES) for p in v2s] + [(p, S_FEE) for p in fees]
    calls += [(STATE4, s + pool_hash(p)) for p in THIN4 for s in (S_SLOT04, S_LIQ4)] + [a[3] for a in asks]
    res = multicall(calls)
    need = lambda n, w, what: word(res[n][1], w) if res[n][0] and len(res[n][1]) >= 32 * (w + 1) else _bad(what)      # noqa: E731
    mk, fp, n = {}, [], 2
    for p in v2s:
        mk[p] = (need(n, 0, p), need(n, 1, p), 9970)
        fp.append("%x.%x" % mk[p][:2])
        n += 1
    for p in fees:
        f = need(n, 0, p)
        mk[p] = mk[p][:2] + (f if 9000 <= f <= 10000 else _bad("手数料 " + p),)
        n += 1
    for p in THIN4:
        sq, proto, lp, liq = need(n, 0, p), need(n, 2, p), need(n, 3, p), need(n + 1, 0, p)
        fp.append("%x" % sq)
        for tin in POOLS[p]:
            f = proto & 0xfff if tin < other(p, tin) else proto >> 12      # 取引所の取り分は向きごとに違う
            mk[(p, tin)] = (sq, liq, f + lp - f * lp // 10 ** 6)
        n += 2
    for p, tin, amt, _ in asks:                  # 答えない売り場は 0（その道を使わない）
        ok, b = res[n]
        mk[(p, tin)] = (amt, word(b) if ok and len(b) >= 32 else 0)
        n += 1
    ok, b = res[1]
    return "|".join(fp), mk, eth_usd(need(0, 0, "ETH の値段")), (word(b) if ok and len(b) >= 32 else None)


def _bad(what):
    raise RpcError({"message": "読めない：" + what[:20]})


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def contract():
    """本番の契約の番地（まだ無ければ None）。"""
    try:
        return json.loads(DEPLOYED.read_text(encoding="utf-8"))[NAME][CHAIN]
    except Exception:  # noqa: BLE001
        return None


def next_base(blk):
    """次のブロックの基本料金（EIP-1559 の式）。"""
    base, used, half = int(blk["baseFeePerGas"], 16), int(blk["gasUsed"], 16), int(blk["gasLimit"], 16) // 2
    return base + max(base * (used - half) // half // 8, 1) if used > half else base - base * (half - used) // half // 8


def target():
    """→ (呼ぶ番地, state override)。契約がまだ無い間は、実行後バイトコード（owner は埋めてある）を仮の番地に置く。"""
    k = contract()
    return (k, None) if k else (DRY_ADDR, {DRY_ADDR: {"code": RUNTIME}})


def sim_profit(e):
    """届くはずのない最低利益で頼む → 「足りない（実際の利益, 最低）」で取り消しになり、実際の利益が分かる。→ (ドル か None, 理由)"""
    to, ov = target()
    try:
        rpc("eth_call", [{"from": OWNER, "to": to, "data": take_data(e, 2 ** 255), "gas": hex(SIM_GAS)}, BLOCK[0]] + ([ov] if ov else []))
    except RpcError as ex:
        d = ex.err.get("data")
        d = d if isinstance(d, str) else ""
        if d.startswith("0x" + S_NOT_ENOUGH.hex()) and len(d) >= 74:
            return int(d[10:74], 16) / 1e6, ""
        if is_revert(ex):
            return None, e["loop"] + ":" + str(ex)[:120]
        raise
    raise RpcError({"message": "契約が最低利益を守っていない"})


def sim_gas(e):
    to, ov = target()
    try:
        return int(rpc("eth_estimateGas", [{"from": OWNER, "to": to, "data": take_data(e, 1)}, BLOCK[0]] + ([ov] if ov else [])), 16)
    except Exception:  # noqa: BLE001
        return None


def evaluate(reserves, px, gas_wei, cap=None):
    """→ (良い順の試算, 見積もりの最良, 失敗の理由)"""
    unit = gas_wei / 1e18 * px
    ests = estimate(reserves, unit, cap)
    top, why, plans, seen = ests[0] if ests else None, {}, [], set()
    for e in ests:
        key = take_data(e, 0)
        if (e["out"] - e["size"]) / 1e6 >= DEAL_USD and key not in seen and len(plans) < SIM_TOP:
            seen.add(key)
            plans.append(e)
    got = []
    for e, (profit, bad) in zip(plans, READS.map(sim_profit, plans)):
        if profit is None:
            why["sim_revert"], why["last"] = why.get("sim_revert", 0) + 1, bad
        elif profit > 0:
            got.append((profit, e))
    got = sorted(got, key=lambda x: -(x[0] + (x[1]["rough"] - x[1]["out"] + x[1]["size"]) / 1e6))[:GAS_TOP]
    rows = []
    for (profit, e), est in zip(got, READS.map(lambda x: sim_gas(x[1]), got)):
        gas = int(est * USED_OF_EST) if est else GAS_FALLBACK
        cost = gas * unit
        rows.append({"loop": e["loop"], "size_usd": e["size"] / 1e6, "est_usd": round((e["out"] - e["size"]) / 1e6, 6), "profit_usd": round(profit, 6), "gas": gas,
                     "gas_src": "estimate" if est else "fallback", "gas_usd": round(cost, 6), "net_usd": round(profit - cost, 6), "legs": len(e["legs"]),
                     "data": take_data(e, max(int(cost * 1e6) + 1, int(profit * MIN_KEEP * 1e6)))})
    return sorted(rows, key=lambda c: -c["net_usd"]), top, why


# ---------- 相手の取引・再現 ----------

def scan(state, head, res):
    """frxUSD の出入り口のプール（P_FR_WF）のログを読む。→ 新しい取引 {tx: ブロック}"""
    state.setdefault("fwd", head - 50)
    if head - state["fwd"] > LOG_CHUNK * FWD_CHUNKS:
        state["log_skipped"] = state.get("log_skipped", 0) + head - LOG_CHUNK * FWD_CHUNKS - state["fwd"]
        state["fwd"] = head - LOG_CHUNK * FWD_CHUNKS
    txs = {}
    while state["fwd"] <= head:
        to = min(state["fwd"] + LOG_CHUNK - 1, head)
        try:
            for lg in rpc("eth_getLogs", [{"fromBlock": hex(state["fwd"]), "toBlock": hex(to), "address": P_FR_WF}]) or []:
                txs[lg["transactionHash"]] = int(lg["blockNumber"], 16)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            break
        state["fwd"] = to + 1
    res["pool_txs"] = len(txs)
    return txs


def uses_custodian(rcpt):
    """USDC が窓口に入った（mint）・出た（redeem）取引か。"""
    for lg in rcpt.get("logs") or []:
        t = lg.get("topics") or []
        if lg.get("address", "").lower() == USDC and len(t) == 3:
            if "0x" + t[2][-40:].lower() == CUSTODIAN:
                return "mint"
            if "0x" + t[1][-40:].lower() == CUSTODIAN:
                return "redeem"
    return None


def judge(state, txs, res, before=None):
    """窓口も使った他人の取引を、自分のプラスの試算と見比べる。プラスが先に続いていれば won_race、無ければ lost_race。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for tx, block in list(sorted(txs.items(), key=lambda kv: kv[1]))[-6:]:
        try:
            r = rpc("eth_getTransactionReceipt", [tx]) or {}
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "receipt:" + str(e)[:100])
            cum["unknown"] += 1
            continue
        way = uses_custodian(r)
        if not way:
            continue
        # 12-23：試算を先にするようになったので、この回で閉じた差（その取引が取ったもの）も「先に見つけていた」に数える
        eps = [e for n, e in (before or state.get("episodes", {})).items() if n.startswith(way)]
        eps += [e for e in state.get("closed", []) if e["loop"].startswith(way) and block <= e["block"] + e["blocks"]]
        won = any(e["block"] < block for e in eps)
        cum["won_race" if won else "lost_race" if state.get("first_eval_block", block) < block else "unknown"] += 1
        state["rivals"] = (state.get("rivals", []) + [{"tx": tx, "block": block, "to": (r.get("to") or "").lower(), "way": way, "won": won}])[-20:]
        state.setdefault("replay_q", []).extend([[tx, block, b, 0] for b in REPLAY_BACK])
    state["replay_q"] = state.get("replay_q", [])[:60]
    return cum


def replay_one(state, res):
    """相手の取引の 1・5 ブロック前の状態で、同じ試算がプラスだったか。1 回に 1 つ。"""
    if not state.get("evidence_queued"):
        state["replay_q"] = [[t, n, b, 0] for t, n in EVIDENCE for b in REPLAY_BACK] + state.get("replay_q", [])
        state["evidence_queued"] = True
    if not state["replay_q"]:
        return
    tx, block, back, tries = state["replay_q"].pop(0)
    e = {"tx": tx[:14], "block": block, "back": back}
    BLOCK[0] = hex(block - back)
    try:
        _, reserves, px, cap = read_state()
        gas_wei = next_base(rpc("eth_getBlockByNumber", [BLOCK[0], False]))
        rows, top, why = evaluate(reserves, px, gas_wei, cap)
        if rows:
            e.update({k: v for k, v in rows[0].items() if k != "data"})
            e["result"] = "positive" if rows[0]["net_usd"] > 0 else "negative"
        else:
            e["result"] = "sim_revert" if why else "no_gap"
            e["est_usd"] = round((top["out"] - top["size"]) / 1e6, 4) if top else None
    except Exception as ex:  # noqa: BLE001
        e["result"], e["detail"] = rpc_kind(ex), str(ex)[:100]
        if tries + 1 < REPLAY_TRIES:
            state["replay_q"].append([tx, block, back, tries + 1])
            return
    finally:
        BLOCK[0] = "latest"
    key = "%s_back%d" % (e["result"], back)
    cum = state.setdefault("replay_cum", {})
    cum[key] = cum.get(key, 0) + 1
    state["replay"] = (state.get("replay", []) + [e])[-24:]


def affordable(rows, bal, px, now):
    """残高を残す期間なら、払う額（いちばん多くて受け取る額）を引いても KEEP_WEI が残る依頼だけ。残高が読めなければ出さない。"""
    if WEEK - now % WEEK > KEEP_BEFORE:          # 1970-01-01 は木曜なので、WEEK で割った余り 0 が木曜 00:00 UTC
        return rows
    return [r for r in rows if bal is not None and bal - r["profit_usd"] / px * 1e18 >= KEEP_WEI]


def owner_balance():
    ok, b = multi([(MULTICALL3, S_ETHBAL + encode(["address"], [OWNER]))])[0]
    return word(b) if ok and len(b) >= 32 else None


def _step(state, res):
    t0 = time.time()
    f_blk, f_state = READS.submit(rpc, "eth_getBlockByNumber", ["latest", False]), READS.submit(read_state)
    blk = f_blk.result()
    head, gas_wei = int(blk["number"], 16), next_base(blk)
    fp, reserves, px, cap = f_state.result()
    live = bool(contract())
    eps = state.setdefault("episodes", {})
    before = dict(eps)
    last = state.get("best") or {}
    # プールが動かなくても、基本料金が下がれば黒字になる。前の案が今の値段で黒字なら待たずに試算し直す
    ripe = last.get("profit_usd", 0) - last.get("gas", 0) * gas_wei / 1e18 * px > 0
    res["eth_usd"], res["gas_gwei"] = round(px, 2), round(gas_wei / 1e9, 4)
    if px <= 0:
        fail(res, "price_unreliable")
    elif fp == state.get("fp") and not ripe and t0 - state.get("eval_t", 0) < REEVAL_SEC:
        fail(res, "same_state")
    else:
        state.setdefault("first_eval_block", head)
        rows, top, why = evaluate(reserves, px, gas_wei, cap)
        state["fp"], state["eval_t"] = fp, t0
        best = {k: v for k, v in rows[0].items() if k != "data"} if rows else None
        if top:
            state["gap"] = {"loop": top["loop"], "size_usd": top["size"] / 1e6, "est_usd": round((top["out"] - top["size"]) / 1e6, 4)}
        state["best"] = best
        if best and best["net_usd"] > 0:      # 送るかは live/ai_live.py が直前の試算・ガス代・上限・閉じ込めを確かめて決める
            plus = [b for b in rows if b["net_usd"] > 0]
            send = affordable(plus, owner_balance(), px, t0)
            res["intents"] = [{"chain": CHAIN, "why": f"{b['loop']} {b['size_usd']:.0f} USDC 純益 {b['net_usd']:.4f} ドル（v4）", "data": b["data"]} for b in send]
            if len(send) < len(plus):
                state["kept_for_kick"] = state.get("kept_for_kick", 0) + 1
        if why:
            fail(res, "sim_revert", why.get("last"))
        if best:
            res["opportunities"] += 1
        now = best["loop"] if best and best["net_usd"] > 0 else None
        for n in [n for n in eps if n != now]:
            e = eps.pop(n)
            state["closed"] = (state.get("closed", []) + [dict(e, loop=n, blocks=head - e["block"])])[-20:]
        if now:
            res["sim_positive_now"] = 1
            if now not in eps:         # 同じ差は続いている間 1 回だけ数える
                eps[now] = {"block": head, "net_usd": best["net_usd"]}
                res["positive"] += 1
                res["sim_positive_step"] += 1
                res["est_net_usd"] = round(res["est_net_usd"] + best["net_usd"], 6)
        elif best:
            fail(res, "sim_negative")
        elif not why:
            fail(res, "no_opportunity")
    race = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    res["decide_sec"] = round(time.time() - t0, 2)      # 依頼が決まるまで。競争の記録は後（依頼がある回は、すぐ返して次の回に回す）
    if not res.get("intents") or not live:
        race = judge(state, scan(state, head, res), res, before)
    if not live and time.time() - t0 < STEP_BUDGET_SEC:      # 本番に出た後は、過去の再現で次のブロックを逃さない
        replay_one(state, res)
    res.update({"head": head, "mark": "本番と同じ calldata の eth_call（契約が無い間は state override）", "deployed": live,
                "gap": state.get("gap"), "best": state.get("best"), "race_cum": race, "rivals": state.get("rivals", [])[-4:],
                "open_blocks": {n: head - e["block"] for n, e in eps.items()}, "closed": state.get("closed", [])[-5:],
                "replay_cum": state.get("replay_cum", {}), "replay_last": state.get("replay", [])[-8:], "replay_left": len(state.get("replay_q", [])),
                "kept_for_kick": state.get("kept_for_kick", 0), "log_skipped": state.get("log_skipped", 0), "sec": round(time.time() - t0, 2)})


def watch_blocks(state, res, t0):
    """契約がまだ無い間は 30 秒おきにしか呼ばれない（契約があれば新しいブロックごとに呼ばれる）。1 ブロックで消える差を見逃さないよう、この回の中で続けて見る。"""
    while not contract() and not res.get("intents"):
        head = res.get("head")
        while time.time() - t0 < WATCH_SEC and int(rpc("eth_blockNumber", []), 16) == head:
            time.sleep(POLL_SEC)
        if time.time() - t0 >= WATCH_SEC:
            return
        _step(state, res)
        res["looks"] = res.get("looks", 1) + 1


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}
    t0 = time.time()
    try:
        _step(state, res)
        watch_blocks(state, res, t0)
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        res["errors"] += 1
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol（FrxPegV4）の実行後バイトコード。immutable の owner に OWNER を埋めてある（tests/test_fb_peg_frxusd_v4_eth.py が作り直して比べる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610055575f3560e01c8063839006f2146100595780638da5cb5b1461006e57806391dd7346146100b2578063cc8323a7146100d2578063fa461e33146100e5575b5f80fd5b61006c610067366004611318565b6100f8565b005b6100957f000000000000000000000000721c2c3c94f6a5ad72673aefd150a405ce79a1d381565b6040516001600160a01b0390911681526020015b60405180910390f35b6100c56100c036600461137f565b61025d565b6040516100a9919061140b565b61006c6100e036600461141d565b6104cd565b61006c6100f3366004611491565b6105bc565b336001600160a01b037f000000000000000000000000721c2c3c94f6a5ad72673aefd150a405ce79a1d3161461014157604051633850e80d60e21b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526001600160a01b0382169063a9059cbb907f000000000000000000000000721c2c3c94f6a5ad72673aefd150a405ce79a1d39083906370a0823190602401602060405180830381865afa1580156101ad573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101d191906114e0565b6040516001600160e01b031960e085901b1681526001600160a01b03909216600483015260248201526044016020604051808303815f875af1158015610219573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061023d91906114f7565b61025a57604051633850e80d60e21b815260040160405180910390fd5b50565b6060336e04444c5dc75cb358380d2e3de08a901461028e57604051633850e80d60e21b815260040160405180910390fd5b5f8061029c84860186611599565b815191935091505f80805b8381101561038d575f8682815181106102c2576102c26116b1565b60200260200101519050806020015160ff1660021480156102ec5750846102ea8360016116d9565b145b1561030a57604051633850e80d60e21b815260040160405180910390fd5b610375818486846020015160ff165f1461036057846020015160ff1660011461035a578a6103398760016116d9565b81518110610349576103496116b1565b602002602001015160400151610672565b30610672565b6e04444c5dc75cb358380d2e3de08a90610672565b60209091015190935060ff16151591506001016102a7565b5080156103ad57604051633850e80d60e21b815260040160405180910390fd5b5f6103cb73a0b86991c6218b36c1d19d4a2e9eb0ce3606eb4861088e565b90505f8082136103db575f6103dd565b815b90508015806103eb57508581105b1561041757604051638b29af5960e01b8152600481018290526024810187905260440160405180910390fd5b604051630b0d9c0960e01b81526e04444c5dc75cb358380d2e3de08a9090630b0d9c09906104819073a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48907f000000000000000000000000721c2c3c94f6a5ad72673aefd150a405ce79a1d39086906004016116ec565b5f604051808303815f87803b158015610498575f80fd5b505af11580156104aa573d5f803e3d5ffd5b5050505060405180602001604052805f8152509750505050505050505b92915050565b336001600160a01b037f000000000000000000000000721c2c3c94f6a5ad72673aefd150a405ce79a1d3161461051657604051633850e80d60e21b815260040160405180910390fd5b6e04444c5dc75cb358380d2e3de08a906001600160a01b03166348c8949184848460405160200161054993929190611710565b6040516020818303038152906040526040518263ffffffff1660e01b8152600401610574919061140b565b5f604051808303815f875af115801561058f573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f191682016040526105b691908101906117c8565b50505050565b3373e0554a476a092703abdb3ef35c80e0d76d32939f146105f057604051633850e80d60e21b815260040160405180910390fd5b6e04444c5dc75cb358380d2e3de08a90630b0d9c0961061183850185611318565b335f881361061f5786610621565b875b6040518463ffffffff1660e01b815260040161063f939291906116ec565b5f604051808303815f87803b158015610656575f80fd5b505af1158015610668573d5f803e3d5ffd5b5050505050505050565b5f80846106df5760608601516001600160a01b031673a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48146106d557670de0b6b3a76400008660a001516106bc886060015161088e565b6106c6919061184e565b6106d09190611865565b6106e1565b8560a001516106e1565b835b865190915060ff166009036107325784806107025750602086015160ff1615155b1561072057604051633850e80d60e21b815260040160405180910390fd5b61072a868261092e565b915050610886565b856020015160ff165f036107aa576080860151604051632961046560e21b81526001600160a01b0390911660048201526e04444c5dc75cb358380d2e3de08a909063a5841194906024015f604051808303815f87803b158015610793575f80fd5b505af11580156107a5573d5f803e3d5ffd5b505050505b855f015160ff16600214806107c55750855f015160ff166003145b156107dd576107d686868386610ae7565b9150610804565b855160ff166004036107f5576107d686868386610dc5565b61080186868386610f34565b91505b856020015160ff165f03610884576e04444c5dc75cb358380d2e3de08a906001600160a01b03166311da60b46040518163ffffffff1660e01b81526004016020604051808303815f875af115801561085e573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061088291906114e0565b505b505b949350505050565b60408051306020808301919091526001600160a01b038416828401528251808303840181526060830193849052805191012063789add5560e11b90925260648101919091525f906e04444c5dc75cb358380d2e3de08a909063f135baaa90608401602060405180830381865afa15801561090a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104c791906114e0565b5f8083608001516001600160a01b031684606001516001600160a01b03161090505f846040015190505f6040518060a0016040528084610972578760800151610978565b87606001515b6001600160a01b031681526020018461099557876060015161099b565b87608001515b6001600160a01b031681526020016020846001600160a01b0316901c62ffffff1681526020016008846001600160a01b0316901c60020b81526020015f6001600160a01b031681525090505f6e04444c5dc75cb358380d2e3de08a906001600160a01b031663f3cd914c83604051806060016040528088151581526020018a610a2390611884565b815260200188610a475773fffd8963efd1fc6a506488495d951d5263988d25610a4e565b6401000276a45b6001600160a01b03168152506040518363ffffffff1660e01b8152600401610a7792919061189e565b6020604051808303815f875af1158015610a93573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ab791906114e0565b905083610ac857608081901d610aca565b805b6fffffffffffffffffffffffffffffffff16979650505050505050565b5f80856040015190505f86608001516001600160a01b031687606001516001600160a01b0316109050865f015160ff16600203610bee57604051632e0ae37560e01b81524260048201526001600160a01b03831690632e0ae375906024015f604051808303815f87803b158015610b5c575f80fd5b505af1158015610b6e573d5f803e3d5ffd5b5050505060608701516040516378a051ad60e11b8152600481018790526001600160a01b0391821660248201529083169063f140a35a90604401602060405180830381865afa158015610bc3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610be791906114e0565b9250610cb6565b5f80836001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610c2c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c509190611938565b506001600160701b031691506001600160701b0316915082610c6e57905b610c7a876103e561184e565b610c86836103e861184e565b610c9091906116d9565b81610c9d896103e561184e565b610ca7919061184e565b610cb19190611865565b945050505b85610d255760608701516040808901519051630b0d9c0960e01b81526e04444c5dc75cb358380d2e3de08a9092630b0d9c0992610cf7928a906004016116ec565b5f604051808303815f87803b158015610d0e575f80fd5b505af1158015610d20573d5f803e3d5ffd5b505050505b816001600160a01b031663022c0d9f82610d3f5784610d41565b5f5b83610d4c575f610d4e565b855b6040516001600160e01b031960e085901b168152600481019290925260248201526001600160a01b0387166044820152608060648201525f608482015260a4015f604051808303815f87803b158015610da5575f80fd5b505af1158015610db7573d5f803e3d5ffd5b505050505050949350505050565b5f8380610df3575060408501516001600160a01b031673e0554a476a092703abdb3ef35c80e0d76d32939f14155b15610e1157604051633850e80d60e21b815260040160405180910390fd5b608085015160608601516001600160a01b039182169116105f81610e495773fffd8963efd1fc6a506488495d951d5263988d25610e50565b6401000276a45b90505f8073e0554a476a092703abdb3ef35c80e0d76d32939f6001600160a01b031663128acb0887868a878e60600151604051602001610e9f91906001600160a01b0391909116815260200190565b6040516020818303038152906040526040518663ffffffff1660e01b8152600401610ece959493929190611984565b60408051808303815f875af1158015610ee9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f0d91906119c9565b9150915083610f1c5781610f1e565b805b610f2790611884565b9998505050505050505050565b60408401515f9084610fa8576060860151604051630b0d9c0960e01b81526e04444c5dc75cb358380d2e3de08a9091630b0d9c0991610f7a9190309089906004016116ec565b5f604051808303815f87803b158015610f91575f80fd5b505af1158015610fa3573d5f803e3d5ffd5b505050505b610fbb8660600151876040015186611218565b855160ff1660010361103e57604051635d043b2960e11b8152600481018590526001600160a01b03848116602483015230604483015282169063ba087652906064015b6020604051808303815f875af115801561101a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061072a91906114e0565b855160ff165f0361107e57604051636e553f6560e01b8152600481018590526001600160a01b038481166024830152821690636e553f6590604401610ffe565b855f015160ff1660051415801561109c5750855f015160ff16600614155b156110ba57604051633850e80d60e21b815260040160405180910390fd5b806001600160a01b0316633df02124875f015160ff166005146110de5760016110e0565b5f5b885f015160ff166005146110f4575f6110f7565b60015b6040516001600160e01b031960e085901b168152600f92830b6004820152910b6024820152604481018790525f60648201526084016020604051808303815f875af1158015611148573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061116c91906114e0565b91506001600160a01b03831630148015906111fa5750608086015160405163a9059cbb60e01b81526001600160a01b038581166004830152602482018590529091169063a9059cbb906044016020604051808303815f875af11580156111d4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111f891906114f7565b155b1561088457604051633850e80d60e21b815260040160405180910390fd5b604051636eb1769f60e11b81523060048201526001600160a01b03838116602483015282919085169063dd62ed3e90604401602060405180830381865afa158015611265573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061128991906114e0565b10156112ff5760405163095ea7b360e01b81526001600160a01b0383811660048301525f19602483015284169063095ea7b3906044016020604051808303815f875af11580156112db573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105b691906114f7565b505050565b6001600160a01b038116811461025a575f80fd5b5f60208284031215611328575f80fd5b813561133381611304565b9392505050565b5f8083601f84011261134a575f80fd5b50813567ffffffffffffffff811115611361575f80fd5b602083019150836020828501011115611378575f80fd5b9250929050565b5f8060208385031215611390575f80fd5b823567ffffffffffffffff8111156113a6575f80fd5b6113b28582860161133a565b90969095509350505050565b5f5b838110156113d85781810151838201526020016113c0565b50505f910152565b5f81518084526113f78160208601602086016113be565b601f01601f19169290920160200192915050565b602081525f61133360208301846113e0565b5f805f6040848603121561142f575f80fd5b833567ffffffffffffffff80821115611446575f80fd5b818601915086601f830112611459575f80fd5b813581811115611467575f80fd5b87602060c08302850101111561147b575f80fd5b6020928301989097509590910135949350505050565b5f805f80606085870312156114a4575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156114c8575f80fd5b6114d48782880161133a565b95989497509550505050565b5f602082840312156114f0575f80fd5b5051919050565b5f60208284031215611507575f80fd5b81518015158114611333575f80fd5b634e487b7160e01b5f52604160045260245ffd5b60405160c0810167ffffffffffffffff8111828210171561154d5761154d611516565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561157c5761157c611516565b604052919050565b803560ff81168114611594575f80fd5b919050565b5f8060408084860312156115ab575f80fd5b833567ffffffffffffffff808211156115c2575f80fd5b818601915086601f8301126115d5575f80fd5b81356020828211156115e9576115e9611516565b6115f7818360051b01611553565b828152818101935060c092830285018201928a841115611615575f80fd5b948201945b838610156116a25780868c031215611630575f80fd5b61163861152a565b61164187611584565b815261164e848801611584565b848201528787013561165f81611304565b8189015260608781013561167281611304565b9082015260808781013561168581611304565b9082015260a087810135908201528552948501949382019361161a565b50999701359750505050505050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b808201808211156104c7576104c76116c5565b6001600160a01b039384168152919092166020820152604081019190915260600190565b60408082528181018490525f90606080840187845b888110156117b25760ff8061173984611584565b16845260208161174a828601611584565b1690850152508185013561175d81611304565b6001600160a01b0390811684870152828501359061177a82611304565b908116848601526080908382013561179181611304565b169084015260a0828101359084015260c09283019290910190600101611725565b5050809350505050826020830152949350505050565b5f602082840312156117d8575f80fd5b815167ffffffffffffffff808211156117ef575f80fd5b818401915084601f830112611802575f80fd5b81518181111561181457611814611516565b611827601f8201601f1916602001611553565b915080825285602082850101111561183d575f80fd5b6108848160208401602086016113be565b80820281158282048414176104c7576104c76116c5565b5f8261187f57634e487b7160e01b5f52601260045260245ffd5b500490565b5f600160ff1b8201611898576118986116c5565b505f0390565b5f61012060018060a01b0380865116845280602087015116602085015262ffffff6040870151166040850152606086015160020b60608501528060808701511660808501528451151560a0850152602085015160c08501528060408601511660e085015250806101008401526119198184015f815260200190565b95945050505050565b80516001600160701b0381168114611594575f80fd5b5f805f6060848603121561194a575f80fd5b61195384611922565b925061196160208501611922565b9150604084015163ffffffff81168114611979575f80fd5b809150509250925092565b6001600160a01b0386811682528515156020830152604082018590528316606082015260a0608082018190525f906119be908301846113e0565b979650505050505050565b5f80604083850312156119da575f80fd5b50508051602090910151909290915056fea2646970667358221220ad595db4c7c23806a4beaac9c859de3da9acff1c55497dfdae21da8fe02a387b64736f6c63430008180033"
