"""fb_peg_frxusd_eth：Ethereum の frxUSD の発行・償還（USDC と 1:1・手数料 0）と、市場の値段の差を 1 取引で取る形を試算する paper の単位。

作り手：builder（2026-12-22、RPC の依頼 builder-20261222-2140-eth-frxusd-peg）。鍵を持たず送信もしない。
12-23 オーナー指示「もうデプロイしたい」で live/（契約 FrxPeg）を付け、純益がプラスのとき依頼（intents）を出す。送るのは live/ai_live.py だけ。
まねた相手：送り主 0x0969976c1af16c44b6546b0ff00af1352849d9bc → 契約 0x67dc11dd5d0d9065ab9c1f921581d64a4040ca52（関数 0x3c42a386）。
  Morpho の手数料なしのフラッシュローンで USDC を借り、発行の窓口（custodian）0x4f95c5ba0c7c69fb2f9340e190ccee890b3bd87c で同じ数の frxUSD にし、
  WFRAX → FXS の後 3 つの道に分けて USDC に戻して返し、余りを WETH にする：
  0xcbc12c2847a67b015f4d9f9e1433a0e65a19095b7e59c41b70f6aa48c6b90263（ブロック 26667081、発行 850、余り 0.0041288 WETH）
  0xe3f31d054fdf86bc0ce330b3d4378b1be9a0947d5a4d297c5302dcba36949170（26672654、発行 260、余り 0.0002234）
  0xf0d8c4f3969156ce0933378e1666f1d3d0d3ec11b78d4a327fd439fc1a6dfb9c（26685058、発行 260、余り 0.0003763）
逆向き（買って償還）：0xda907a338accbbf46088dfda8040460e92bea9d8 → 契約 0x00000000ecee601a32d8af4653fd75f73906770c の
  0xe41a16f4d59237147e368022bbac2e4488783200301088fff27f400806a4c37c（26650288、USDC 4,773.249027 → sUSDat → frxUSD → 償還 4,808.137232、余り 0.0242254 WETH）。
★相手の利益の証拠は弱い：上の 3 件は余りの WETH を同じ取引で全部ほどき（Withdrawal 1 回）、手元の残りは 0。送り主の残高の増減はガス代ちょうどのマイナス、
  契約の ETH も 0 で、ETH の行き先は受領書では分からない（ブロックは 4 件とも Titan。作り手への支払いの可能性）。残りが見えるのは 0xe41a16f4 だけで、
  0.0238838 をほどいて 0.0003416 WETH（余りの 1.4%）、ガス 0.0000878 ETH を引くと +0.00025 ETH。
確かめたこと（12-22、公開 RPC）：発行・償還は許可も手数料も無し（mintFee・redeemFee 0、関係ない番地からの発行 850 → 償還 850 の eth_call が通る）、発行の上限は約 1.18 億 USDC。
この単位の試算を相手の直前の状態で動かすと、26685058 は 1 ブロック前で大きさ 260・粗利 0.62 ドル・ガス後 +0.27 ドル（相手の余り 0.56 ドルとほぼ同じ）、
  5 ブロック前は −0.18、50 ブロック前は差なし。26667081 と 26650288 は 1 ブロック前に差なし（同じブロックで生まれた差）、26672654 は 1 ブロック前で −0.10。
  → 差は 5 ブロック残っていない。速さと作り手への支払いの競りで、live/ は付けない。試算が続けてプラスになるかを測るだけの paper。
試算：Multicall3 に USDC を持たせた state override で、発行・交換・償還の実際の契約を順に呼ぶ 1 本の eth_call（フラッシュローンの代わり。
  相手と同じ手数料 0 の Morpho を想定）。利益は戻ってきた USDC の実際の増分で、ガス代を引く。オラクルの評価は使わない。
差が残る長さ：プラスが続いたブロック数（episodes）と、相手の取引の 1・5・50 ブロック前の状態での再現（replay）で測る。
割り込み（サンドイッチ・フロントラン）はしない。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_peg_frxusd_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

EARNER = "0x67dc11dd5d0d9065ab9c1f921581d64a4040ca52"
EVIDENCE = (("0xcbc12c2847a67b015f4d9f9e1433a0e65a19095b7e59c41b70f6aa48c6b90263", 26667081),
            ("0xe3f31d054fdf86bc0ce330b3d4378b1be9a0947d5a4d297c5302dcba36949170", 26672654),
            ("0xf0d8c4f3969156ce0933378e1666f1d3d0d3ec11b78d4a327fd439fc1a6dfb9c", 26685058),
            ("0xe41a16f4d59237147e368022bbac2e4488783200301088fff27f400806a4c37c", 26650288))
# 番地はどれも上の受領書の erc20_net に出たもの
CUSTODIAN = "0x4f95c5ba0c7c69fb2f9340e190ccee890b3bd87c"
FRXUSD = "0xcacd6fd266af91b8aed52accc382b4e165586e29"
WFRAX = "0x04acaf8d2865c0714f79da09645c13fd2888977f"
FXS = "0x3432b6a60d23ca0dfca7761b7ab56459d9c964d0"
FRAX = "0x853d955acef822db058eb8505911ed77f175b99e"
FRXETH = "0x5e8422345238f34275888049021821e8e08caa1f"
SUSDAT = "0xd166337499e176bbc38a1fbd113ab144e5bd2df7"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
P_FR_WF = "0x0fe046a9027d8ce9a909f0c93ea2ddcfd8090f87"
P_WF_FX = "0x54e4fc3bcf24610a190d68130432562df2cb6d9a"
P_FX_LF_A = "0x03b59bd1c8b9f6c265ba0c3421923b93f15036fa"
P_FX_LF_B = "0xe1573b9d29e2183b1af0e743dc2754979a40d237"
P_LF_U = "0xdcef968d416a41cdac0ed8702fac8128a64241a2"
P_FX_FE = "0x49fd21c5c8813b1bae4e5507c556391d6dd9e9f1"
P_FE_W = "0x9c3b46c0ceb5b9e304fcd6d88fc50f7dd24b31bc"
P_U_W = "0xe0554a476a092703abdb3ef35c80e0d76d32939f"
P_MS_FR = "0xcaf1969e9ba98c05113b75d8633a17196e2d02a5"
P_U_MS = "0x04710a7b238386da58efad8b65e150e5e17aa522"
POOLS = {P_FR_WF: (FRXUSD, WFRAX), P_WF_FX: (WFRAX, FXS), P_FX_LF_A: (FXS, FRAX), P_FX_LF_B: (FXS, FRAX), P_LF_U: (FRAX, USDC),
         P_FX_FE: (FXS, FRXETH), P_FE_W: (FRXETH, WETH), P_U_W: (USDC, WETH), P_MS_FR: (SUSDAT, FRXUSD), P_U_MS: (USDC, SUSDAT),
         CUSTODIAN: (USDC, FRXUSD)}
DEC = {USDC: 6}
# 輪：段の並び。段の中の道は並列（受け取る通貨は同じ）で、手元の額を分けて流す。始めと終わりは USDC
LOOPS = {
    "mint_frax": [[[CUSTODIAN, P_FR_WF, P_WF_FX]], [[P_FX_LF_A, P_LF_U], [P_FX_LF_B, P_LF_U], [P_FX_FE, P_FE_W, P_U_W]]],
    "redeem_frax": [[[P_LF_U, P_FX_LF_A], [P_LF_U, P_FX_LF_B], [P_U_W, P_FE_W, P_FX_FE]], [[P_WF_FX, P_FR_WF, CUSTODIAN]]],
    "redeem_susdat": [[[P_U_MS, P_MS_FR, CUSTODIAN]]],
    "mint_susdat": [[[CUSTODIAN, P_MS_FR, P_U_MS]]],
}
SIZES = (60, 130, 260, 850, 1900, 4800, 12000)     # USDC。相手は 260・850（逆向きは 4,773）
SPLITS = 6
THIN = (P_FR_WF, P_WF_FX, P_FX_LF_A, P_FX_LF_B, P_FX_FE, P_MS_FR, P_U_MS)   # 薄いプール。ここが動いたときだけ見積もり直す
REEVAL_SEC = 120
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"          # Uniswap QuoterV2
ROUTER = "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45"          # Uniswap SwapRouter02
USDC_BAL_SLOT = 9
MC_CHUNK = 60
SIM_GAS = 8_000_000
QUOTE_GAS = 25_000_000
GAS_FALLBACK = 1_261_021         # 相手の 3 件でいちばん多いガス
FLASH_GAS = 80_000               # 試算に入っていないフラッシュローンの分
TOP_SIMS = 3                     # 見積もりの上位だけ実際の契約で試す
LOG_CHUNK = 100
FWD_CHUNKS = 5
STEP_BUDGET_SEC = 25
REPLAY_BACK = (1, 5, 50)
REPLAY_TRIES = 3
SEND_GAS_X = 2.4                 # 送る係（live/ai_live.py）が引くガス代：ガスの量 × 1.2、値段 × 2（優先手数料を除いた下限）
DEAL_USD = 0.01                  # 見積もりがこの額より下なら試算しない

# 12-23 オーナー指示「早く動くように」：本番に契約があるときは、その契約そのもので試算する（1 本の eth_call で、手数料・時間で動く準備金も本番と同じ）
OWNER = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"             # 契約を呼べるただ 1 つのアドレス（公開情報）
DEPLOYED = Path(__file__).resolve().parents[2] / "live" / "ai_deployed.json"
LIVE_TOP = 10                    # 本番の契約で試す案の数（同時に聞く）
LIVE_GAS = 4                     # そのうちガスを聞く数
USED_OF_EST = 0.88               # 実際に使うガス ÷ 見積もり（手元のフォーク 3 件で 0.85〜0.87）
MIN_KEEP = 0.9                   # 契約の最低利益：試算の利益のこの割合（非公開の口では、届かなければブロックに入らず損 0）
READS = ThreadPoolExecutor(max_workers=12)

SESSION = requests.Session()
SESSION.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=16))
BLOCK = ["latest"]               # 再現のときだけ前のブロックにする


def sel(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return h.digest()[:4]


S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_BAL, S_APPROVE, S_TRANSFER = sel("balanceOf(address)"), sel("approve(address,uint256)"), sel("transfer(address,uint256)")
S_DEPOSIT, S_REDEEM = sel("deposit(uint256,address)"), sel("redeem(uint256,address,address)")
S_PDEP, S_PRED = sel("previewDeposit(uint256)"), sel("previewRedeem(uint256)")
S_MAXDEP = sel("maxDeposit(address)")
S_RES, S_SLOT0, S_FACTORY, S_FEE = sel("getReserves()"), sel("slot0()"), sel("factory()"), sel("fee()")
S_COINS, S_OUT = sel("coins(uint256)"), sel("getAmountOut(uint256,address)")
S_DYI, S_DYU = sel("get_dy(int128,int128,uint256)"), sel("get_dy(uint256,uint256,uint256)")
S_EXI, S_EXU = sel("exchange(int128,int128,uint256,uint256)"), sel("exchange(uint256,uint256,uint256,uint256)")
S_CBAL = sel("balances(uint256)")
S_V2SWAP = sel("swap(uint256,uint256,address,bytes)")
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
S_EXACT = sel("exactInputSingle((address,address,uint24,address,uint256,uint256,uint160))")


S_NOT_ENOUGH = sel("NotEnough(uint256,uint256)")
S_TAKE = sel("take((uint8,address,address,address,uint256)[],uint256,uint256)")      # live/Contract.sol（FrxPeg）
KIND = {"v2out": 2, "v2": 3, "v3": 4}


def take_data(kinds, plan, min_usdc):
    """本番の契約（FrxPeg.take）に渡すデータ。量ではなく「いま持っている分の割合」で渡し、最後に使う所は全部（1e18）にする＝端数を残さない。"""
    left, legs = {}, []
    for p, tin, amt, _ in plan["legs"]:
        left[tin] = left.get(tin, 0) + amt
    for p, tin, amt, _ in plan["legs"]:
        share = 10 ** 18 if amt >= left[tin] else amt * 10 ** 18 // left[tin]
        left[tin] -= amt
        k = kinds[p]["k"]
        if k == "custodian":
            n = 0 if tin == USDC else 1
        elif k in ("curvei", "curveu"):
            n = (5 if k == "curvei" else 7) + kinds[p]["coins"].index(tin)
        else:
            n = KIND[k]
        legs.append((n, p, tin, other(p, tin), share))
    return "0x" + (S_TAKE + encode(["(uint8,address,address,address,uint256)[]", "uint256", "uint256"], [legs, plan["size"], min_usdc])).hex()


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


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def multi(calls, strict=False, override=None, gas=QUOTE_GAS):
    """aggregate3。→ [(成否, 戻り値)]。strict なら 1 つでも失敗すると全部リバート。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(t, not strict, d) for t, d in calls]])
    tx = {"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(gas)}
    r = rpc("eth_call", [tx, BLOCK[0]] + ([override] if override else []))
    return decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]


def multicall(calls):
    parts = [calls[i:i + MC_CHUNK] for i in range(0, len(calls), MC_CHUNK)]
    return [x for r in (READS.map(multi, parts) if len(parts) > 1 else map(multi, parts)) for x in r]


# ---------- プールの型（決め打ちせず、契約の答えで決める） ----------

def detect(pools):
    """→ {プール: {"k": v2|v2out|v3|curvei|curveu|custodian|unsupported, ...}}"""
    calls, names = [], [p for p in pools if p != CUSTODIAN]
    for p in names:
        a, b = POOLS[p]
        amt = 10 ** DEC.get(a, 18)
        calls += [(p, S_RES), (p, S_OUT + encode(["uint256", "address"], [10 ** DEC.get(a, 18), a])), (p, S_SLOT0), (p, S_FACTORY), (p, S_FEE),
                  (p, S_COINS + encode(["uint256"], [0])), (p, S_COINS + encode(["uint256"], [1]))]
        # 向きが逆でも型は分かるように、両方の向きを小さい額で試す
        calls += [(p, s + encode(["uint256"] * 3, [i, 1 - i, amt // 1000])) for s in (S_DYI, S_DYU) for i in (0, 1)]
    res, out = multicall(calls), {CUSTODIAN: {"k": "custodian"}}
    for n, p in enumerate(names):
        r = res[11 * n:11 * n + 11]
        good = [ok and len(b) >= 32 for ok, b in r]
        m = {"k": "unsupported"}
        coins = [word_addr(r[5][1]), word_addr(r[6][1])] if good[5] and good[6] else []
        if good[0] and len(r[0][1]) >= 64:
            m = {"k": "v2out" if good[1] else "v2"}
        elif good[2] and good[4]:
            if good[3] and word_addr(r[3][1]) == V3_FACTORY:
                m = {"k": "v3", "fee": word(r[4][1])}
            else:
                m["why"] = "v3 の工場が Uniswap でない"
        elif set(coins) == set(POOLS[p]):
            if good[7] or good[8]:
                m = {"k": "curvei", "coins": coins}
            elif good[9] or good[10]:
                m = {"k": "curveu", "coins": coins}
        out[p] = m
    return out


def other(pool, tin):
    a, b = POOLS[pool]
    return b if tin == a else a


def v2_out(x, rin, rout):
    return x * 997 * rout // (rin * 1000 + x * 997) if x > 0 and rin > 0 else 0


def quote_many(kinds, reserves, asks):
    """asks = [(プール, 渡す通貨, 量)] → 受け取る量の並び（0 = 通らない）。"""
    calls, slots, out = [], [], [0] * len(asks)
    for n, (p, tin, amt) in enumerate(asks):
        if amt <= 0:
            continue
        k = kinds[p]["k"]
        if k == "v2":
            r0, r1 = reserves[p]
            tout = other(p, tin)
            out[n] = v2_out(amt, r0, r1) if tin < tout else v2_out(amt, r1, r0)
            continue
        if k == "custodian":
            c = (p, (S_PDEP if tin == USDC else S_PRED) + encode(["uint256"], [amt]))
        elif k == "v2out":
            c = (p, S_OUT + encode(["uint256", "address"], [amt, tin]))
        elif k == "v3":
            c = (QUOTER, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(tin, other(p, tin), amt, kinds[p]["fee"], 0)]))
        elif k in ("curvei", "curveu"):
            i = kinds[p]["coins"].index(tin)
            c = (p, (S_DYI if k == "curvei" else S_DYU) + encode(["uint256"] * 3, [i, 1 - i, amt]))
        else:
            continue
        calls.append(c)
        slots.append(n)
    for n, (ok, b) in zip(slots, multicall(calls) if calls else []):
        out[n] = word(b) if ok and len(b) >= 32 else 0
    return out


def trim(x):
    """見積もりと実際の端数のずれで残高が足りなくならないよう、ほんの少し減らす。"""
    return max(0, x - x // 10 ** 8 - 1)


def run_paths(kinds, reserves, jobs):
    """jobs = [(道, 始めの通貨, 量)] → [(終わりの量, [(プール, 渡す通貨, 量, 受け取る量)])]。段ごとにまとめて読む。"""
    cur = [(tin, amt, []) for _, tin, amt in jobs]
    for d in range(max(len(j[0]) for j in jobs)):
        idx = [n for n, j in enumerate(jobs) if d < len(j[0])]
        outs = quote_many(kinds, reserves, [(jobs[n][0][d], cur[n][0], cur[n][1]) for n in idx])
        for n, o in zip(idx, outs):
            tin, amt, legs = cur[n]
            p = jobs[n][0][d]
            cur[n] = (other(p, tin), trim(o), legs + [(p, tin, amt, o)])
    return [(c[1], c[2]) for c in cur]


def allocate(table, parts):
    """table[道][k] = k 個分を流した出力。1 個ずつ、増え方のいちばん大きい道へ足す。→ [道ごとの個数]"""
    n = [0] * len(table)
    for _ in range(parts):
        best = max(range(len(table)), key=lambda b: table[b][n[b] + 1] - table[b][n[b]])
        n[best] += 1
    return n


def estimate(kinds, reserves, loops, sizes=SIZES, lean=(False,)):
    """輪 × 大きさごとの見積もり → [{"loop", "size", "out", "legs"}]（利益の多い順）"""
    live = [{"loop": n, "size": s * 10 ** 6, "amt": s * 10 ** 6, "tin": USDC, "legs": [], "lean": z}
            for n in loops for s in sizes for z in lean if not z or max(len(ps) for ps in LOOPS[n]) > 1]
    for d in range(max((len(LOOPS[n]) for n in loops), default=0)):
        cur = [x for x in live if d < len(LOOPS[x["loop"]]) and x["amt"] > 0]
        jobs, where = [], []
        for x in cur:
            paths = LOOPS[x["loop"]][d]
            for b, path in enumerate(paths):
                for k in (range(1, SPLITS + 1) if len(paths) > 1 else (SPLITS,)):
                    jobs.append((path, x["tin"], x["amt"] * k // SPLITS))
                    where.append((id(x), b, k))
        got = dict(zip(where, run_paths(kinds, reserves, jobs))) if jobs else {}
        for x in cur:
            paths = LOOPS[x["loop"]][d]
            if len(paths) == 1:
                x["amt"], legs = got[(id(x), 0, SPLITS)]
                x["legs"] = x["legs"] + legs
            else:
                table = [[0] + [got[(id(x), b, k)][0] for k in range(1, SPLITS + 1)] for b in range(len(paths))]
                if x["lean"]:              # 分けずに 1 本の道だけ：受け取りは減るが、ガスが約 3 割少ない
                    b = max(range(len(table)), key=lambda b: table[b][SPLITS])
                    n = [SPLITS if i == b else 0 for i in range(len(table))]
                else:
                    n = allocate(table, SPLITS)
                x["amt"] = sum(table[b][k] for b, k in enumerate(n))
                for b, k in enumerate(n):
                    if k:
                        x["legs"] = x["legs"] + got[(id(x), b, k)][1]
            t = x["tin"]
            for p in paths[0]:
                t = other(p, t)
            x["tin"] = t
    out = [{"loop": x["loop"], "size": x["size"], "out": x["amt"], "legs": x["legs"]} for x in live if x["amt"] > 0 and x["tin"] == USDC]
    return sorted(out, key=lambda x: x["size"] - x["out"])


# ---------- 実際の契約での試算 ----------

def leg_calls(kinds, leg):
    p, tin, amt, out = leg
    k, tout = kinds[p]["k"], other(p, tin)
    ap = lambda who: (tin, S_APPROVE + encode(["address", "uint256"], [who, amt]))  # noqa: E731
    if k == "custodian":
        if tin == USDC:
            return [ap(p), (p, S_DEPOSIT + encode(["uint256", "address"], [amt, MULTICALL3]))]
        return [ap(p), (p, S_REDEEM + encode(["uint256", "address", "address"], [amt, MULTICALL3, MULTICALL3]))]
    if k in ("v2", "v2out"):
        o = (0, out) if tin < tout else (out, 0)
        return [(tin, S_TRANSFER + encode(["address", "uint256"], [p, amt])),
                (p, S_V2SWAP + encode(["uint256", "uint256", "address", "bytes"], [o[0], o[1], MULTICALL3, b""]))]
    if k == "v3":
        return [ap(ROUTER), (ROUTER, S_EXACT + encode(["(address,address,uint24,address,uint256,uint256,uint160)"],
                                                      [(tin, tout, kinds[p]["fee"], MULTICALL3, amt, 0, 0)]))]
    i = kinds[p]["coins"].index(tin)
    return [ap(p), (p, (S_EXI if k == "curvei" else S_EXU) + encode(["uint256"] * 4, [i, 1 - i, amt, 0]))]


def merged(e):
    """refine と同じ順番に並べて、同じプールを 1 回にまとめるだけ（見積もり直さない）。本番の契約には割合で渡すので、量の読み直しは要らない。"""
    total, where = {}, {}
    for n, (p, tin, amt, _) in enumerate(e["legs"]):
        total[(p, tin)] = total.get((p, tin), 0) + amt
        where[(p, tin)] = where.get((p, tin), n) if tin == USDC else n
    return dict(e, legs=[(p, tin, total[(p, tin)], 0) for p, tin in sorted(total, key=lambda k: where[k])])


def refine(kinds, reserves, e):
    """同じプールを 2 回使う道（FRAX/USDC）を 1 回にまとめ、順に見積もり直す（別々の見積もりのままだと、2 回目の受け取りが足りずリバートする）。
    USDC → FRAX は最初の所、FRAX → USDC は最後の所にまとめるので、どの通貨も使う前に全部そろう。"""
    total, where = {}, {}
    for n, (p, tin, amt, _) in enumerate(e["legs"]):
        total[(p, tin)] = total.get((p, tin), 0) + amt
        where[(p, tin)] = where.get((p, tin), n) if tin == USDC else n
    order = sorted(total, key=lambda k: where[k])
    need = {}
    for (_, tin), amt in total.items():
        need[tin] = need.get(tin, 0) + amt
    have, legs = {USDC: e["size"]}, []
    for p, tin in order:
        amt = have.get(tin, 0) * total[(p, tin)] // need[tin] if tin != USDC else total[(p, tin)]
        out = quote_many(kinds, reserves, [(p, tin, amt)])[0]
        legs.append((p, tin, amt, out))
        have[other(p, tin)] = have.get(other(p, tin), 0) + trim(out)
    return dict(e, legs=legs, out=have[USDC] - sum(a for (_, t), a in total.items() if t == USDC))


def sim_calls(kinds, plan):
    calls = [c for leg in plan["legs"] for c in leg_calls(kinds, leg)]
    return calls + [(USDC, S_BAL + encode(["address"], [MULTICALL3]))]


def usdc_override(size):
    h = keccak.new(digest_bits=256)
    h.update(encode(["address", "uint256"], [MULTICALL3, USDC_BAL_SLOT]))
    return {USDC: {"stateDiff": {"0x" + h.hexdigest(): "0x" + size.to_bytes(32, "big").hex()}}}


def simulate(kinds, plan):
    """発行・交換・償還を実際の契約で順に動かす。→ USDC の増分（最小単位）。どこかで失敗すればリバート。"""
    r = multi(sim_calls(kinds, plan), strict=True, override=usdc_override(plan["size"]), gas=SIM_GAS)
    return word(r[-1][1]) - plan["size"]


def gas_of(kinds, plan):
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(t, False, d) for t, d in sim_calls(kinds, plan)]])
    try:
        g = int(rpc("eth_estimateGas", [{"to": MULTICALL3, "data": "0x" + data.hex()}, BLOCK[0], usdc_override(plan["size"])]), 16)
        return g + FLASH_GAS, "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def eth_usd(sqrt_p):
    """0xe0554a47（USDC/WETH）の slot0 → ETH のドル。token0 = USDC（6 桁）、token1 = WETH（18 桁）。"""
    raw = (sqrt_p / 2 ** 96) ** 2
    return 1e12 / raw if raw > 0 else 0.0


def read_state(kinds):
    """薄いプールの状態と、v2 の準備金・ETH の値段・窓口の上限。→ (指紋, reserves, eth_usd, max_deposit)"""
    calls, keys = [], []
    for p, m in kinds.items():
        k = m["k"]
        if k in ("v2", "v2out"):
            calls.append((p, S_RES))
            keys.append((p, "res"))
        elif k == "v3":
            calls.append((p, S_SLOT0))
            keys.append((p, "slot0"))
        elif k in ("curvei", "curveu"):
            for i in (0, 1):
                calls.append((p, S_CBAL + encode(["uint256"], [i])))
                keys.append((p, "bal%d" % i))
    calls.append((CUSTODIAN, S_MAXDEP + encode(["address"], [MULTICALL3])))
    res = multicall(calls)
    reserves, fp, px = {}, [], 0.0
    for (p, what), (ok, b) in zip(keys, res):
        if not ok:
            continue
        if what == "res":
            reserves[p] = (word(b, 0), word(b, 1))
        if p == P_U_W and what == "slot0":
            px = eth_usd(word(b))
        if p in THIN:
            fp.append(p[:8] + what + bytes(b)[:64].hex())
    ok, b = res[-1]
    return "|".join(fp), reserves, px, (word(b) if ok and len(b) >= 32 else None)


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def usable_loops(kinds):
    return [n for n, st in LOOPS.items() if all(kinds.get(p, {}).get("k", "unsupported") != "unsupported" for s in st for path in s for p in path)]


def evaluate(kinds, reserves, px, gas_wei, max_dep=None, only=None):
    """→ (いちばん良い試算 {"loop","size_usd","profit_usd","gas","gas_usd","net_usd"} か None, 見積もりの最良, 失敗の理由)"""
    ests = estimate(kinds, reserves, only or usable_loops(kinds))
    if max_dep is not None:
        ests = [e for e in ests if not (e["loop"].startswith("mint") and e["size"] > max_dep)]
    top = ests[0] if ests else None
    best, why = None, {}
    for e in [x for x in ests if (x["out"] - x["size"]) / 1e6 >= DEAL_USD][:TOP_SIMS]:
        e = refine(kinds, reserves, e)
        try:
            profit = simulate(kinds, e) / 1e6
        except RpcError as ex:
            if not is_revert(ex):
                raise
            why["sim_revert"] = why.get("sim_revert", 0) + 1
            why["last"] = e["loop"] + ":" + str(ex)[:120]
            continue
        gas, src = gas_of(kinds, e)
        cost = gas * gas_wei / 1e18 * px
        c = {"loop": e["loop"], "size_usd": e["size"] / 1e6, "est_usd": round((e["out"] - e["size"]) / 1e6, 6), "profit_usd": round(profit, 6), "gas": gas, "gas_src": src,
             "gas_usd": round(cost, 6), "net_usd": round(profit - cost, 6),
             "send_net_usd": round(profit - cost * SEND_GAS_X, 6),
             # 契約の最低利益：実際のガス代と、試算の利益の半分の大きい方（届かなければ取引ごと取り消し）
             "data": take_data(kinds, e, max(int(cost * 1e6) + 1, int(profit * 1e6) // 2))}
        if best is None or c["net_usd"] > best["net_usd"]:
            best = c
    return best, top, why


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


def live_profit(kinds, k, e):
    """本番の契約に、届くはずのない最低利益で頼む → 「足りない（実際の利益, 最低）」で取り消しになり、実際の利益が分かる。"""
    try:
        rpc("eth_call", [{"from": OWNER, "to": k, "data": take_data(kinds, e, 2 ** 255)}, BLOCK[0]])
    except RpcError as ex:
        d = str(ex.err.get("data") or "")
        if d.startswith("0x" + S_NOT_ENOUGH.hex()) and len(d) >= 74:
            return int(d[10:74], 16) / 1e6, ""
        if is_revert(ex):
            return None, e["loop"] + ":" + str(ex)[:120]
        raise
    raise RpcError({"message": "契約が最低利益を守っていない"})


def live_gas(kinds, k, e):
    try:
        return int(rpc("eth_estimateGas", [{"from": OWNER, "to": k, "data": take_data(kinds, e, 1)}]), 16)
    except Exception:  # noqa: BLE001
        return None


def evaluate_live(kinds, k, reserves, px, gas_wei, max_dep=None):
    """evaluate の本番の契約版。→ (良い順の試算, 見積もりの最良, 失敗の理由)。見積もりの後は 2 往復だけ。"""
    ests = [e for e in estimate(kinds, reserves, usable_loops(kinds), lean=(False, True))
            if max_dep is None or not (e["loop"].startswith("mint") and e["size"] > max_dep)]
    top, plans, seen, why = ests[0] if ests else None, [], set(), {}
    for e in ests:
        m = merged(e)
        key = take_data(kinds, m, 0)
        if (e["out"] - e["size"]) / 1e6 >= DEAL_USD and key not in seen and len(plans) < LIVE_TOP:
            seen.add(key)
            plans.append(m)
    got = []
    for e, (profit, bad) in zip(plans, READS.map(lambda e: live_profit(kinds, k, e), plans)):
        if profit is None:
            why["sim_revert"], why["last"] = why.get("sim_revert", 0) + 1, bad
        elif profit > 0:
            got.append((profit, e))
    rough = lambda x: x[0] - 1.1e5 * (len(x[1]["legs"]) + 1) * gas_wei / 1e18 * px      # noqa: E731  ガスを聞く前の並べ方だけに使う
    got = sorted(got, key=rough, reverse=True)[:LIVE_GAS]
    rows = []
    for (profit, e), est in zip(got, READS.map(lambda x: live_gas(kinds, k, x[1]), got)):
        gas = int(est * USED_OF_EST) if est else GAS_FALLBACK
        cost = gas * gas_wei / 1e18 * px
        rows.append({"loop": e["loop"], "size_usd": e["size"] / 1e6, "est_usd": round((e["out"] - e["size"]) / 1e6, 6), "profit_usd": round(profit, 6), "gas": gas,
                     "gas_src": "live" if est else "fallback", "gas_usd": round(cost, 6), "net_usd": round(profit - cost, 6),
                     "send_net_usd": round(profit * MIN_KEEP - cost, 6), "legs": len(e["legs"]),
                     "data": take_data(kinds, e, max(int(cost * 1e6) + 1, int(profit * MIN_KEEP * 1e6)))})
    return sorted(rows, key=lambda c: -c["net_usd"]), top, why


# ---------- 相手の取引・再現 ----------

def scan(state, head, res):
    """薄い 2 つのプール（frxUSD の出入り口）のログを番地 1 つずつ読む。→ 新しい取引 {tx: ブロック}"""
    state.setdefault("fwd", head - 50)
    if head - state["fwd"] > LOG_CHUNK * FWD_CHUNKS:
        state["log_skipped"] = state.get("log_skipped", 0) + head - LOG_CHUNK * FWD_CHUNKS - state["fwd"]
        state["fwd"] = head - LOG_CHUNK * FWD_CHUNKS
    txs = {}
    while state["fwd"] <= head:
        to = min(state["fwd"] + LOG_CHUNK - 1, head)
        part = {}
        try:
            for p in (P_FR_WF, P_MS_FR):
                for lg in rpc("eth_getLogs", [{"fromBlock": hex(state["fwd"]), "toBlock": hex(to), "address": p}]) or []:
                    part[lg["transactionHash"]] = int(lg["blockNumber"], 16)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            break
        txs.update(part)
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


def replay_one(state, kinds, res):
    """相手の取引の 1・5・50 ブロック前の状態で、同じ試算がプラスだったか（差が残っていた長さ）。1 回に 1 つ。"""
    if "replay_q" not in state or not state.get("evidence_queued"):
        state["replay_q"] = [[t, n, b, 0] for t, n in EVIDENCE for b in REPLAY_BACK] + state.get("replay_q", [])
        state["evidence_queued"] = True
    if not state["replay_q"]:
        return
    tx, block, back, tries = state["replay_q"].pop(0)
    e = {"tx": tx[:14], "block": block, "back": back}
    BLOCK[0] = hex(block - back)
    try:
        _, reserves, px, cap = read_state(kinds)
        gas_wei = int(rpc("eth_getBlockByNumber", [BLOCK[0], False])["baseFeePerGas"], 16)
        best, top, why = evaluate(kinds, reserves, px, gas_wei, cap)
        if best:
            e.update({k: v for k, v in best.items() if k != "data"})
            e["result"] = "positive" if best["net_usd"] > 0 else "negative"
        else:
            e["result"] = "sim_revert" if why else "no_gap"
            e["est_usd"] = round((top["out"] - top["size"]) / 1e6, 4) if top else None
    except Exception as ex:  # noqa: BLE001
        e["result"] = rpc_kind(ex)
        e["detail"] = str(ex)[:100]
        if tries + 1 < REPLAY_TRIES:
            state["replay_q"].append([tx, block, back, tries + 1])
            return
    finally:
        BLOCK[0] = "latest"
    key = "%s_back%d" % (e["result"], back)
    cum = state.setdefault("replay_cum", {})
    cum[key] = cum.get(key, 0) + 1
    state["replay"] = (state.get("replay", []) + [e])[-24:]


def _step(state, res):
    t0 = time.time()
    k = contract()
    if k:                                  # 本番：番号・次の基本料金・プールの状態を同時に読む
        f_blk = READS.submit(rpc, "eth_getBlockByNumber", ["latest", False])
        f_state = READS.submit(read_state, state["kinds"]) if state.get("kinds") else None
        blk = f_blk.result()
        head, gas_wei = int(blk["number"], 16), next_base(blk)
    else:
        head, gas_wei, f_state = int(rpc("eth_blockNumber", []), 16), None, None
    kinds = state.get("kinds")
    if not kinds:
        kinds = detect(list(POOLS))
        state["kinds"] = kinds
    loops = usable_loops(kinds)
    res["pool_kinds"] = {p[:10]: m["k"] for p, m in kinds.items()}
    res["loops"] = loops
    eps = state.setdefault("episodes", {})
    before = dict(eps)
    if not loops:
        fail(res, "unsupported_pool")
        state["kinds"] = None              # 中継の失敗でそう見えたかもしれないので、次の回に見直す
    else:
        fp, reserves, px, cap = f_state.result() if f_state else read_state(kinds)
        last = state.get("best") or {}
        # 12-23：プールが動かなくても、基本料金が下がれば黒字になる。前の案が今の値段で黒字なら待たずに試算し直す（前は最長 120 秒待った）
        ripe = bool(k) and last.get("profit_usd", 0) - last.get("gas", 0) * (gas_wei or 0) / 1e18 * px > 0
        res["eth_usd"] = round(px, 2)
        res["max_deposit_usdc"] = cap / 1e6 if cap is not None else None
        if px <= 0:
            fail(res, "price_unreliable")
        elif fp == state.get("fp") and not ripe and t0 - state.get("eval_t", 0) < REEVAL_SEC:
            fail(res, "same_state")
        else:
            state.setdefault("first_eval_block", head)
            if k:
                rows, top, why = evaluate_live(kinds, k, reserves, px, gas_wei, cap)
                best = dict(rows[0]) if rows else None
            else:
                gas_wei = int(rpc("eth_gasPrice", []), 16)
                best, top, why = evaluate(kinds, reserves, px, gas_wei, cap)
                rows = [dict(best)] if best else []
            state["fp"], state["eval_t"], state["last_eval_block"] = fp, t0, head
            res["gas_gwei"] = round(gas_wei / 1e9, 4)
            if top:
                state["gap"] = {"loop": top["loop"], "size_usd": top["size"] / 1e6, "est_usd": round((top["out"] - top["size"]) / 1e6, 4)}
            if best:
                best.pop("data")
            state["best"] = best
            if best and best["net_usd"] > 0:      # 送るかは live/ai_live.py が直前の試算・ガス代・上限・閉じ込めを確かめて決める
                res["intents"] = [{"chain": CHAIN, "why": f"{b['loop']} {b['size_usd']:.0f} USDC 純益 {b['net_usd']:.4f} ドル", "data": b["data"]}
                                  for b in rows[:3] if b["net_usd"] > 0]      # 残高が足りないときのため、ガスの少ない次の案も渡す
            if best:                       # 12-22 paper-judge：送る係の見積もりでも黒字だった回数と、いちばん良い値（live/ を付けるかの目安）
                state["sendable"] = state.get("sendable", 0) + (best["send_net_usd"] > 0)
                state["best_send_net_usd"] = max(state.get("best_send_net_usd", best["send_net_usd"]), best["send_net_usd"])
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
                    res["est_net_usd"] = best["net_usd"]
            elif best:
                fail(res, "sim_negative")
            elif not why:
                fail(res, "no_opportunity")
    race = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    res["decide_sec"] = round(time.time() - t0, 2)      # 依頼が決まるまで。競争の記録は後（依頼がある回は、すぐ返して次の回に回す）
    if not res.get("intents") or not k:
        race = judge(state, scan(state, head, res), res, before)
    if loops and not k and time.time() - t0 < STEP_BUDGET_SEC:      # 本番に出た後は、過去の再現（1 回 5〜30 秒）で次のブロックを逃さない
        replay_one(state, kinds, res)
    res.update({"head": head, "mark": "発行・交換・償還の実際の契約を順に動かす eth_call（state override で USDC を持たせる）",
                "gap": state.get("gap"), "best": state.get("best"), "race_cum": race, "rivals": state.get("rivals", [])[-4:],
                "earner_seen": sum(1 for r in state.get("rivals", []) if r["to"] == EARNER),
                "open_blocks": {n: head - e["block"] for n, e in eps.items()}, "closed": state.get("closed", [])[-5:],
                "replay_cum": state.get("replay_cum", {}), "replay_last": state.get("replay", [])[-12:], "replay_left": len(state.get("replay_q", [])),
                "sendable": state.get("sendable", 0), "best_send_net_usd": state.get("best_send_net_usd"),
                "log_skipped": state.get("log_skipped", 0), "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        res["errors"] += 1
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
