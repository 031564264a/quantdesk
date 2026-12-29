"""fb_liq_impermax_base：Base の Impermax・Tarot（LP を担保にする貸し借り）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
根拠：notes/earners/2026-12-24-impermax-tarot-liquidation.md。
まねた相手（Base。どちらも元手なし。2026-12-24 04 時台 UTC より前の同じ 1 秒に 2 者が取った）：
  0x0e98e3afb054c98d5ce6a156da4f315629544966（送り主 0xb8cc1ed9…、0x833bbe3ed2117380090c42585bed469915f79a99e836b0b0d55fbc53ff2653af、ブロック 74545528、WETH 0.006234 を返済）
  0x139a46da68e88a43922d67eacffd71bc381be45a（0xa66d744a52a68cb499b6971297d40d754b918badc63a031697cd19c6e4a7f1e5、74545533、TKN 3,282 枚を返済、手残り TKN 150 枚 約 0.12 ドル）
期待値：WETH/TKN の池の 1 人（0x2278a946…、担保 約 4,450 ドル・借金 約 2,830 ドル・WETH の年利 約 2,100%）が割れた時に 1 回 約 13 ドル（計算。返済 約 0.42 WETH。全額だと値崩れで赤字）× 続けて数回。ほかの池は値下がりの日。
うまくいっている印：nearest の 1 番目の健全度が 1 を割った回に opportunities が増え、sim_positive_step が出る。rehearsal の net_usd がプラス。
だめな印：takes に他人の清算が出たのに opportunities が 0（借り手を知らない・健全度の式が違う）。seen_share が小さいまま。
待っている出来事：利息だけで 12-25 の朝（JST 7 時ごろ）に上の 1 人が割れる見込み。最後に起きた清算は 74545533（12-24）。
一度きり：いいえ（借入の年利が高い池では、値段が動かなくても利息だけで何度も割れる）
しくみ：担保は DEX の LP。必要額 =（大きい側の借金 × safetyMargin ＋ 小さい側の借金 ÷ safetyMargin）× liquidationPenalty。担保がこれを割ると、
  だれでも借金を返して、返した額の liquidationIncentive 倍の LP を受け取れる。利息は触った時にしか帳簿に載らないので、健全度は利息を足して数える。
  1 取引：Morpho から現金を借りる →（借金が現金でなければ同じ組で買う）→ 返して清算 → 担保の持ち分をほどく → LP をほどく → 残りを同じ組で現金に戻す → 返す。
やること：借金のある口座を読む → 割れていたら、値崩れを入れて儲けが最大の返済額を選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスの後プラスなら依頼。
  割れる見込みの口座は、時刻を進めた試算（rehearsal）で「割れた時にいくら残るか」を先に測る。これはプラスに数えない。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_impermax_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

LENDER = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"        # Morpho Blue（フラッシュローンの手数料 0）
ROUTER = "0xcf77a3ba9a5ca399b7c97c74d54e5b1beb874e43"        # Aerodrome・Velodrome v2 の Router
FACTORY = "0x420dd381b31aef6683db6b902084cb0ffece40da"
FEED = "0x71041dddad3595f9ced3dccfbe3d1f4b0a16bb70"          # Chainlink ETH/USD（8 桁）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
WETH = "0x4200000000000000000000000000000000000006"
CASH = {"0x4200000000000000000000000000000000000006": 18, "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": 6}
# 池：[担保, 貸し出し口 0, 貸し出し口 1, 持ち分（VaultToken）, 組（pair）, 通貨 0, 通貨 1, 桁 0, 桁 1, 安定型か, 現金の側, safetyMargin の平方根, liquidationPenalty, liquidationIncentive, 名前]
# 12-24 に工場 4〜6 個の allLendingPools から状態だけで読んだ（tools/scout_batch_impermax.py）。担保 10 ドル以上・片側が現金・組が FACTORY のものだけ
MARKETS = (
    ("0x801ee9d74d9d3caf5a7b023d1e73c71a291f7392", "0xb72b27daf51d83b238c43f7d7ce6b461a774249b", "0x51f51ccf2f17afec75f79d2a4fb0ac289dcc385b", "0x042c37762d1d126bc61eac2f5ceb7a96318f5db9", "0x6cdcb1c4a4d1c3c6d054b27ac5b77e89eafb971d", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0x940181a94a35a4569e4529a3cdfb74e38fd98631", 6, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "USDC/AERO"),
    ("0xbdd0ad2dc994d362fdea3ed54044caa1817f7f46", "0x271dbacca7b447db75d4751ecb7fc3dab4910916", "0xc7703c21f25251588bb7a6f5d8890b09c0bc469a", "0xb556ee2761f5d2887b8f35a7dda367abd20503bf", "0x2d25e0514f23c6367687de89bd5167dc754d4934", "0x4200000000000000000000000000000000000006", "0xf544251d25f3d243a36b07e7e7962a678f952691", 18, 18, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/TAROT"),
    ("0x384f3e6fdc6262ae0dadbb989cc059295885eef3", "0xe43872854ce04be138a81a383901c8d6f55c5b20", "0x91eda2dd96e6cd4af59f5a743ba75c1554f1e9ea", "0xfa7de3049ad98e7e2735897febd1a58ddd2747e1", "0xf91e0dfe1265b914182de54e08c9ca2068beddde", "0x4200000000000000000000000000000000000006", "0x93dc5cb35627a759848c7a7f0079ea7b49e435a5", 18, 18, False, 0, 1581100000000000000, 1120000000000000000, 1040000000000000000, "WETH/MET"),
    ("0xd2f5cccec564f56bfcc8a61faee9c80afae281db", "0x6b3e5a7e2774c5158d619aa28845d64d90a3926c", "0x5118d6677618973a6f2744db243fd1c7184d1868", "0xfb5d7540faf21a3a0db0da41fd2fe923f93c74ea", "0x1a9f461a371559f82976fa18c46a6a0d29f131d0", "0x4200000000000000000000000000000000000006", "0x78b3c724a2f663d11373c4a1978689271895256f", 18, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "WETH/TKN"),
    ("0x89e3dfc385f74fe941fd4ef7ac994f1bdc9e6c37", "0x686f4f27163750b07085e2e6a87e294e9e6b7218", "0x8fb8e02fce8eb1ade5213564140090df7b5ab1b5", "0x750765780c049c0ade75832cf008916c0ffcab48", "0xcdac0d6c6c59727a65f871236188350531885c43", "0x4200000000000000000000000000000000000006", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", 18, 6, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/USDC"),
    ("0x6735b34963c9a27c764e423f5e101f6725d93bec", "0x74705c3c2e01891044f8654445dccf6e28b51758", "0x8e4d1af9b964cbcf455b38f8dbbf6afd5e47f9ca", "0xc79ccab2f9693725e69f67bf357219e8a794f955", "0xe140c5930889c4064a3d11b17bb04fe7224a5cdc", "0x4200000000000000000000000000000000000006", "0xba0dda8762c24da9487f5fa026a9b64b695a07ea", 18, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "WETH/OX"),
    ("0xe526113ca0f383caa73ad4aebc29e0c0c4bd2c32", "0x0baeddf6e6ab3a4cfc557435bb1dd2cd52fd376f", "0x3c3bd349bbb59d588fac1ce00ca64878ee54ea5e", "0xc63f7699b14bb87cd3e3f7a6fe9a5fdb491d974e", "0xf8128cb2d1e3eb8598bf8c5b4935893f92d9ea28", "0x12c26138b666360ab2b7a1b149df9cf6642cdfbf", "0x4200000000000000000000000000000000000006", 18, 18, False, 1, 1581100000000000000, 1120000000000000000, 1040000000000000000, "ICL/WETH"),
    ("0xd47803f553a3b316f45ada7cf68b4060b933148f", "0x90c957dea917fedaf5a4f317fe61072785c40653", "0x94db4c0bc37e90aedbf6605a3ac8c95a159a7691", "0x8880b9933c349ac7167a1a4111a9d687b796b172", "0xb4885bc63399bf5518b994c1d0c153334ee579d0", "0x4200000000000000000000000000000000000006", "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", 18, 6, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/USDbC"),
    ("0x70fa27a37681f8b359635d30c45d876f5d326ce4", "0x4dda3ae5576b7d5b42626d671d1ae738716bc459", "0xdde57a17342bb77c730d09733f20ad4358636d08", "0x34fd2afefd64319ebaefcc0d64b8110679488608", "0x6cdcb1c4a4d1c3c6d054b27ac5b77e89eafb971d", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0x940181a94a35a4569e4529a3cdfb74e38fd98631", 6, 18, False, 0, 1581100000000000000, 1120000000000000000, 1040000000000000000, "USDC/AERO"),
    ("0x73c6cce04390534298cc9df192faf362018a6b73", "0xb4ba739ae200d2cbc65930f4589383e9513497c0", "0x4d12d8a31cabb91d5354c657531ab967b5bea835", "0x6c0ee0072ef29d32e9c38c3f8d7c8b7e888230b5", "0x7f670f78b17dec44d5ef68a48740b6f8849cc2e6", "0x4200000000000000000000000000000000000006", "0x940181a94a35a4569e4529a3cdfb74e38fd98631", 18, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "WETH/AERO"),
)
# 担保 → 同じ 2 通貨の Uniswap v3 型の池（深いもの）。組の大半を持つ借り手の LP は、ほどいた後に同じ組では売り切れない。
# Optimism の 160960324 の勝者は USDC 2,281 枚を v3 の池で売って 24 ドル残した。同じ組だけで売る再現では 0.2 ドルだった
VENUES = {
    "0x801ee9d74d9d3caf5a7b023d1e73c71a291f7392": ("0xbe00ff35af70e8415d0eb605a286d8a45466a4c1",),
    "0x89e3dfc385f74fe941fd4ef7ac994f1bdc9e6c37": ("0xd0b53d9277642d899df5c87a3966a349a798f224", "0xb2cc224c1c9fee385f8ad6a55b4d94e92359dc59",),
    "0x70fa27a37681f8b359635d30c45d876f5d326ce4": ("0xbe00ff35af70e8415d0eb605a286d8a45466a4c1",),
    "0x73c6cce04390534298cc9df192faf362018a6b73": ("0x3d5d143381916280ff91407febeb52f2b60f33cf", "0x82321f3beb69f503380d6b233857d5c43562e2d0",),
}
# 12-24 に担保の Transfer・借りた印から拾った、最初の口座。後はログで足す
SEEDS = {
    "0x384f3e6fdc6262ae0dadbb989cc059295885eef3": ("0xa3dcdaebc6ec28857fccc6c7d16d5740cd6ffe7d", "0xf3fc9208014ab619fb4b4a9fd00efe5994a6c153",),
    "0xd2f5cccec564f56bfcc8a61faee9c80afae281db": ("0x2278a9463774fc0b538b7d52087a00405ca9e1ac", "0x246d9f7dae566063990d9bf138a8b38c59089310", "0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0xbdd0ad2dc994d362fdea3ed54044caa1817f7f46": ("0x4a4037e53306f284cf214b733e9a54d6a5939818", "0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0x801ee9d74d9d3caf5a7b023d1e73c71a291f7392": ("0xc3f4ecf963e053eb7509642569c81deed2a3be1a", "0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18, MAX = 10 ** 18, 2 ** 256 - 1
MIN_NET_USD = 0.05
MIN_DEBT_USD = 1.0                                           # これより小さい借金は見ない（取り分が 0.04 ドル未満）
GAS_FALLBACK, SIM_GAS, L1_USD = 1_300_000, 8_000_000, 0.002  # 相手の受領書は 81 万〜218 万ガス
HOT, WATCH_HF, WATCH_SEC = 1.10, 1.0015, 18                  # HOT 未満は毎回読む。WATCH_HF 未満が居れば 1 回の中で新しいブロックを見続ける
FULL_EVERY_SEC, REHEARSE_EVERY_SEC, REHEARSE_AHEAD = 300, 900, 3 * 86400
RESEND_SEC, MAX_TRY = 30, 10
GONE_SLACK = 10                                              # 「消えた」と書くブロックは、読む前に聞いた番号なので少し小さいことがある（12-27）
VENUE_COST_BPS = 30
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
LOG_CHUNK, MIN_CHUNK, LOG_ADDRS, LOG_LOOPS = 2000, 100, 10, 4
CHUNK = 120
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_SWAP = sel("swapExactTokensForTokens(uint256,uint256,(address,address,bool,address)[],address,uint256)")
T_LIQ = "0x" + kec(b"Liquidate(address,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")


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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def tag(b):
    return b if isinstance(b, str) else hex(b)


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def multi(calls, block="latest"):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。"""
    out = []
    for k in range(0, len(calls), CHUNK):
        data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls[k:k + CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


M_FNS = [(0, "exchangeRate()"), (0, "getPrices()"), (0, "totalSupply()"), (1, "borrowRate()"), (1, "accrualTimestamp()"), (2, "borrowRate()"),
         (2, "accrualTimestamp()"), (3, "exchangeRate()"), (4, "getReserves()"), (4, "totalSupply()")]


def markets(idx, block="latest"):
    """池の今の値 → {番号: {...}}、(ブロックの時刻, ETH のドル)。値段が読めない池は抜ける。"""
    q = [(MULTICALL3, sel("getCurrentBlockTimestamp()")), (FEED, sel("latestAnswer()"))]
    for i in idx:
        q += [(MARKETS[i][c], sel(f)) for c, f in M_FNS]
        q.append((FACTORY, sel("getFee(address,bool)") + encode(["address", "bool"], [MARKETS[i][4], MARKETS[i][9]])))
    r = multi(q, block)
    ts, eth = num(r[0]), num(r[1]) / 1e8 if len(r[1]) >= 32 else 0
    if not ts or not 50 < eth < 100000:
        raise RuntimeError("時刻か ETH の値段が読めない")
    out, n = {}, len(M_FNS) + 1
    for j, i in enumerate(idx):
        x = r[2 + n * j:2 + n * (j + 1)]
        if any(len(b) < 32 for b in x[:7]) or len(x[1]) < 64 or len(x[8]) < 64 or len(x[9]) < 32 or not num(x[1]) or not num(x[1], 1):
            continue
        out[i] = {"xr": num(x[0]), "p": (num(x[1]), num(x[1], 1)), "cs": num(x[2]), "rate": (num(x[3]), num(x[5])), "acc": (num(x[4]), num(x[6])),
                  "vxr": num(x[7]) if len(x[7]) >= 32 else E18, "r": (num(x[8]), num(x[8], 1)), "ts": num(x[9]),
                  "fee": num(x[10]) if len(x[10]) >= 32 and num(x[10]) < 1000 else 30}
    return out, ts, eth


def accounts(rows, block="latest"):
    """[(池, 口座)] → [(担保の枚数, 借金 0, 借金 1)]（帳簿の値。利息は後で足す）。読めなければ None。"""
    q = []
    for i, a in rows:
        m, e = MARKETS[i], pad(a)
        q += [(m[0], sel("balanceOf(address)") + e), (m[1], sel("borrowBalance(address)") + e), (m[2], sel("borrowBalance(address)") + e)]
    r = multi(q, block)
    return [tuple(num(b) for b in r[3 * k:3 * k + 3]) if all(len(b) >= 32 for b in r[3 * k:3 * k + 3]) else None for k in range(len(rows))]


# ---------- 健全度（契約の _calculateLiquidity と同じ。利息を時刻 t まで足す） ----------

def debts(k, acc, t):
    return tuple(acc[1 + s] * (E18 + k["rate"][s] * max(0, t - k["acc"][s])) // E18 for s in (0, 1))


def health(i, k, acc, t):
    """担保 ÷ 必要額。1 を割ると清算できる。借金が無ければ None。"""
    d = debts(k, acc, t)
    v = [d[s] * k["p"][s] // E18 for s in (0, 1)]
    if not max(v):
        return None
    sm, pen = MARKETS[i][11], MARKETS[i][12]
    need = (max(v) * sm // E18 + min(v) * E18 // sm) * pen // E18
    return acc[0] * k["xr"] / E18 / need if need else None


def cross_at(i, k, acc, t, horizon=60 * 86400):
    """値段と利率が今のままなら、利息だけでいつ割れるか（時刻）。horizon の中で割れなければ None。"""
    if (health(i, k, acc, t) or 9) < 1:
        return t
    if (health(i, k, acc, t + horizon) or 9) >= 1:
        return None
    lo, hi = t, t + horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if health(i, k, acc, mid) < 1 else (mid, hi)
    return hi


def usd_of(i, raw, eth):
    """現金の側の通貨の額 → ドル。"""
    c = MARKETS[i][5 + MARKETS[i][10]]
    return raw / 10 ** CASH[c] * (eth if c == WETH else 1)


def debt_usd(i, k, acc, t, eth):
    d, s = debts(k, acc, t), MARKETS[i][10]
    return usd_of(i, sum(d[j] * k["p"][j] for j in (0, 1)) // k["p"][s], eth)


# ---------- 案 ----------

def swap_out(x, rin, rout, fee):
    x = x * (10000 - fee) // 10000
    return x * rout // (rin + x) if x > 0 else 0


def swap_in(y, rin, rout, fee):
    return None if y >= rout else (y * rin // (rout - y) + 1) * 10000 // (10000 - fee) + 1


def model(i, k, side, repay, venue=None):
    """返済 repay の儲けの見込み（現金の側の通貨）→ (儲け, 用意する現金)。同じ組で売る時は x*y=k（安定型の組では目安だけ）、
    v3 の池（venue）で売る時は、担保の値段から VENUE_COST_BPS 引いた額とみなす（本当の額は試算で決まる）。"""
    m, s = MARKETS[i], MARKETS[i][10]
    rc, rx, pay, spare = k["r"][s], k["r"][1 - s], repay, 0
    val = lambda q: q * k["p"][1 - s] // k["p"][s]  # noqa: E731 - 現金でない側の量 → 現金の側の量（担保の値段）
    if side != s and venue:
        pay = val(repay) * (10000 + VENUE_COST_BPS) // 10000 + 1
    elif side != s:
        need = repay * 1001 // 1000 + 2
        pay = swap_in(need, rc, rx, k["fee"])
        if pay is None:
            return None, 0
        rc, rx, spare = rc + pay * (10000 - k["fee"]) // 10000, rx - need, need - repay      # 余分に買った分は最後に売る
    lp = repay * k["p"][side] // E18 * m[13] // E18 * k["vxr"] // E18
    if lp >= k["ts"]:
        return None, 0
    c, x = rc * lp // k["ts"], rx * lp // k["ts"]
    if venue:
        return c + val(x) * (10000 - VENUE_COST_BPS) // 10000 - pay, pay * 102 // 100 if side != s else pay
    return c + swap_out(x + spare, rx - x, rc - c, k["fee"]) - pay, pay


def choices(i, k, acc, t):
    """儲けの見込みが大きい順の [(儲け, 側, 返済額, 払う額, 売り先)]。大口を全部返すと値崩れで赤字になるので、返済額を刻んで選ぶ。"""
    d, out = debts(k, acc, t), []
    col = acc[0] * k["xr"] // E18
    for side in (0, 1):
        cap = min(d[side], col * E18 // MARKETS[i][12] * E18 // k["p"][side])        # 担保は「返した額 × liquidationPenalty」減る（差は貸し手の取り分）
        for v in (None,) + tuple(VENUES.get(MARKETS[i][0], ())):
            best = None
            for n in range(1, 41):
                rep = cap * n // 40
                g, pay = model(i, k, side, rep, v) if rep else (None, 0)
                if g is not None and (best is None or g > best[0]):
                    best = (g, side, rep, pay, v)
            if best:
                out.append(best)
                # 担保の全部は、端数と値段のずれで受け取れないことがある。v3 の池は深さを式に入れていないので、半分と 4 分の 1 も試す
                for f in (90, 50, 25) if v and best[0] > 0 else (90,) if best[2] == cap else ():
                    rep = best[2] * f // 100
                    g, pay = model(i, k, side, rep, v) if rep else (None, 0)      # 12-27：借りる額・買う額も、減らした額で数え直す（前は満額のまま買い、余りをもう一度売っていた）
                    if g is not None:
                        out.append((g, side, rep, pay, v))
    return sorted(out, key=lambda x: -x[0])


def run_data(i, user, side, repay, pay, min_profit, me=DRY_ADDR, venue=None):
    """共有の実行契約の run(...) の calldata。本番で送るのと同じ形。me＝実行契約の番地。"""
    m, s = MARKETS[i], MARKETS[i][10]
    c, x, z = m[5 + s], m[6 - s], "0x" + "0" * 40
    call = lambda sig, t, v: sel(sig) + encode(t, v)  # noqa: E731
    xfer = lambda to, v=0: call("transfer(address,uint256)", ["address", "uint256"], [to, v])  # noqa: E731
    swap = lambda a, b, v, low: S_SWAP + encode(["uint256", "uint256", "(address,address,bool,address)[]", "address", "uint256"],  # noqa: E731
                                                [v, low, [(a, b, m[9], FACTORY)], me, MAX])
    one = lambda sig: call(sig, ["address"], [me])  # noqa: E731
    st = [(m[2 - side], z, z, 0, sel("accrueInterest()"))]                                     # もう片方の利息も帳簿に載せる
    v3 = lambda a, b, v, bal: (venue, venue, bal, 68 if bal != z else 0, sel("swap(address,bool,int256,uint160,bytes)") + encode(  # noqa: E731
        ["address", "bool", "int256", "uint160", "bytes"], [me, a < b, v, SQRT_MIN if a < b else SQRT_MAX, b""]))      # a を払って b を受け取る。払うのは呼び返しの中
    if side != s and venue:
        st += [v3(c, x, -repay, z)]                                                            # ちょうど repay 枚を買う
    elif side != s:
        st += [(c, z, z, 0, call("approve(address,uint256)", ["address", "uint256"], [ROUTER, pay])), (ROUTER, z, z, 0, swap(c, x, pay, repay))]
    st += [(m[5 + side], z, z, 0, xfer(m[1 + side], repay)),
           (m[1 + side], z, z, 0, call("liquidate(address,address)", ["address", "address"], [user, me])),
           (m[0], z, m[0], 36, xfer(m[0])), (m[0], z, z, 0, one("redeem(address)")),
           (m[3], z, m[3], 36, xfer(m[3])), (m[3], z, z, 0, one("redeem(address)")),
           (m[4], z, m[4], 36, xfer(m[4])), (m[4], z, z, 0, one("burn(address)"))]
    st += [v3(x, c, 0, x)] if venue else [(x, z, x, 36, call("approve(address,uint256)", ["address", "uint256"], [ROUTER, 0])), (ROUTER, z, x, 4, swap(x, c, 0, 0))]
    inner = encode(["address", STEP + "[]"], [c, st])
    outer = [(LENDER, LENDER, z, 0, sel("flashLoan(address,uint256,bytes)") + encode(["address", "uint256", "bytes"], [c, pay, inner]))]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [outer, c, min_profit, [x]])


def why_of(e):
    """試算の取り消し → (理由コード, 儲け。NoProfit なら額)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:])
    if d[:4] == E_STEP:
        return "sim_revert_protocol", None
    return ("sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)), None


def over(at=None):
    return [{DRY_ADDR: {"code": RUNTIME}}] + ([{"time": hex(at)}] if at else [])


def simulate(i, user, side, repay, pay, eth, gas_price, block="latest", at=None, venue=None):
    """案 1 つを本番と同じ形で動かす → (行, 理由)。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。at＝進めた時刻（下見）。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(i, user, side, repay, pay, 2 ** 200, venue=venue).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, tag(block)] + over(at), 30)
        return None, "sim_revert_protocol"
    except RpcError as e:
        kind, got = why_of(e)
        if kind != "profit":
            return None, kind if not e.data else kind + ":" + e.data[-136:][:80] if kind == "sim_revert_protocol" and at else kind
    row = {"pool": MARKETS[i][14], "user": user, "side": side, "repay": repay, "pay": pay, "venue": venue, "profit_raw": got, "profit_usd": round(usd_of(i, got, eth), 4)}
    gas = GAS_FALLBACK
    if got and not at:
        try:
            t2 = {**tx, "data": "0x" + run_data(i, user, side, repay, pay, 1, venue=venue).hex()}
            t2.pop("gas")
            gas = int(rpc("eth_estimateGas", [t2, tag(block)] + over(), 30), 16)
        except Exception:  # noqa: BLE001
            row["gas_guess"] = 1
    cost = gas * gas_price / E18 * eth + L1_USD
    row.update({"gas": gas, "gas_usd": round(cost, 5), "net_usd": round(row["profit_usd"] - cost, 4)})
    return row, None


def best_of(i, k, user, acc, t, eth, gas_price, block="latest", at=None):
    best, why = None, "sim_negative"
    for g, side, repay, pay, venue in choices(i, k, acc, at or t)[:MAX_TRY]:
        if g <= 0 and not MARKETS[i][9]:
            continue
        row, w = simulate(i, user, side, repay, pay, eth, gas_price, block, at, venue)
        if row and (best is None or row["net_usd"] > best["net_usd"]):
            best = row
        why = w or why
    return best, why


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(i, row, eth):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    c = MARKETS[i][5 + MARKETS[i][10]]
    gas_raw = int(row["gas_usd"] * 1.5 / (eth if c == WETH else 1) * 10 ** CASH[c]) + 1
    return max(1, min(max(row["profit_raw"] // 2, gas_raw), row["profit_raw"]))


# ---------- 借り手を足す・相手と見比べる ----------

def follow(state, res, head):
    """借りた印で口座を足し、他人の清算で「先に見えていたか」を残す。1 回に LOG_LOOPS 区切りまで。"""
    tip = head - 1
    state.setdefault("fwd", max(0, head - 20_000))
    if tip - state["fwd"] > 400_000:                     # 長く止まっていた時は、読み飛ばした数を残して先へ
        res["log_skipped"] = state["log_skipped"] = state.get("log_skipped", 0) + tip - 400_000 - state["fwd"]
        state["fwd"] = tip - 400_000
    owner = {m[1 + s]: (i, s) for i, m in enumerate(MARKETS) for s in (0, 1)}
    addrs = list(owner)
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for _ in range(LOG_LOOPS):
        frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
        if frm > to:
            break
        logs = []
        try:
            for j in range(0, len(addrs), LOG_ADDRS):
                logs += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addrs[j:j + LOG_ADDRS], "topics": [[T_LIQ, T_BORROW]]}], 20) or []
        except Exception as e:  # noqa: BLE001
            kind = rpc_kind(e)
            fail(res, kind, "logs:" + str(e)[:120])
            if kind == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
                state["log_ok"] = 0
            break
        state["fwd"], state["log_ok"] = to + 1, state.get("log_ok", 0) + 1
        if state["log_ok"] >= 5 and state.get("chunk", LOG_CHUNK) < LOG_CHUNK:      # 5 回続けて読めたら幅を戻す
            state["chunk"], state["log_ok"] = min(LOG_CHUNK, state["chunk"] * 2), 0
        for lg in logs:
            i, s = owner.get(lg["address"].lower(), (None, 0))
            user = "0x" + lg["topics"][2][-40:].lower()
            if i is None:
                continue
            add(state, i, user)
            if [i, user] not in state.setdefault("hot", []):      # 12-27：借りたばかりの人・一部だけ清算された人は、次の全員の読み直し（5 分後）を待たずに次の回から見る
                state["hot"].append([i, user])
            if lg["topics"][0] != T_LIQ:
                continue
            blk, d = int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
            seen = [e for e in state.get("episodes", []) if e["i"] == i and e["user"] == user and e["block"] < blk <= e.get("gone_block", blk) + GONE_SLACK]      # 12-27：終わった機会は、その後の別の清算の勝ちに数えない
            race = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
            row = {"block": blk, "tx": lg["transactionHash"], "pool": MARKETS[i][14], "user": user, "by": "0x" + lg["topics"][3][-40:],
                   "repay": round(num(d, 1) / 10 ** MARKETS[i][7 + s], 6), "race": race}
            cum[race] += 1
            if race == "lost_race":
                fail(res, "race_lost")
            state["takes"] = (state.get("takes") or [])[-19:] + [row]
    res["log_behind"] = max(0, tip - state["fwd"] + 1)


def add(state, i, user):
    known = state.setdefault("users", {}).setdefault(str(i), [])
    if user not in known and user != "0x" + "0" * 40:
        known.append(user)


# ---------- 1 回 ----------

def look(state, res, rows, head, full):
    """口座を読み、割れていれば試算して依頼を出す。戻り値＝いちばん低い健全度。"""
    ks, ts, eth = markets(sorted({i for i, _ in rows}))
    lost = {r for r in rows if r[0] not in ks}           # 12-27：今回読めなかった口座。返した・直ったとは限らないので、機会を終わりにせず、重点の一覧にも残す
    rows = [r for r in rows if r[0] in ks]
    accs = accounts(rows)
    lost |= {r for r, acc in zip(rows, accs) if acc is None}
    table = []
    for (i, a), acc in zip(rows, accs):
        if acc is None or not (acc[1] or acc[2]) or not acc[0]:
            continue
        usd = debt_usd(i, ks[i], acc, ts, eth)
        if usd >= MIN_DEBT_USD:
            table.append((health(i, ks[i], acc, ts), i, a, acc, usd))
    table.sort(key=lambda x: x[0])
    if full:
        state["hot"] = [[i, a] for h, i, a, _, _ in table if h < HOT] + [x for x in state.get("hot", []) if tuple(x) in lost]
        state["borrowers"], state["debt_usd"] = len(table), round(sum(x[4] for x in table))
        got = {}
        for (i, a), acc in zip(rows, accs):
            got[i] = got.get(i, 0) + (acc[0] if acc else 0)
        state["seen_share"] = {MARKETS[i][14] + ":" + MARKETS[i][0][:6]: round(got.get(i, 0) / k["cs"], 3) for i, k in ks.items() if k["cs"]}
        near = []
        for h, i, a, acc, usd in table[:8]:
            c = cross_at(i, ks[i], acc, ts)
            near.append({"pool": MARKETS[i][14], "user": a, "hf": round(h, 5), "debt_usd": round(usd, 2), "next_cross_sec": c - ts if c else None,
                         "rate_year": [round(r * 31536000 / E18, 3) for r in ks[i]["rate"]]})
        state["nearest"] = near
    gas_price = None
    if full and time.time() - state.get("reh_t", 0) > REHEARSE_EVERY_SEC:
        state["reh_t"], reh = time.time(), []
        for h, i, a, acc, usd in table[:4]:
            c = cross_at(i, ks[i], acc, ts, REHEARSE_AHEAD)
            if not c or h < 1:
                continue
            gas_price = gas_price or int(rpc("eth_gasPrice", []), 16)
            row, why = best_of(i, ks[i], a, acc, ts, eth, gas_price, at=c + 2)
            reh.append({"pool": MARKETS[i][14], "user": a, "due_at": c, "net_usd": row and row["net_usd"], "repay": row and row["repay"], "why": None if row else why})
        state["rehearsal"] = reh
    eps = state.setdefault("episodes", [])
    open_now = [x for x in table if x[0] < 1]
    now = {(i, a) for _, i, a, _, _ in open_now} | lost
    for e in eps:
        if "gone_block" not in e and (e["i"], e["user"]) not in now:
            e["gone_block"] = head
    res["open_now"] = len(open_now)
    pos = 0
    for h, i, a, acc, usd in sorted(open_now, key=lambda x: -x[4])[:6]:
        res["opportunities"] += 1
        gas_price = gas_price or int(rpc("eth_gasPrice", []), 16)
        row, why = best_of(i, ks[i], a, acc, ts, eth, gas_price)
        if row is None:
            fail(res, why)
            continue
        row["hf"] = round(h, 6)
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        pos += 1
        ep = next((e for e in eps if e["i"] == i and e["user"] == a and "gone_block" not in e), None)
        # 同じ機会は、儲けが 1 割以上増えるか RESEND_SEC たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or ts - ep["sent_ts"] >= RESEND_SEC:
            me = executor()
            if me:                             # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない
                data = run_data(i, a, row["side"], row["repay"], row["pay"], min_profit_for(i, row, eth), me, row["venue"])
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"LP 担保の清算 {MARKETS[i][14]} {a[:10]} 純益 {row['net_usd']:.2f} ドル", "data": "0x" + data.hex()})
            if ep and me:
                ep.update({"sent_net": row["net_usd"], "sent_ts": ts})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える。依頼を出せなかった間は「送った」と書かない（12-27）
            eps.append({"i": i, "user": a, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"] if me else 0.0, "sent_ts": ts if me else 0})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not open_now:
        fail(res, "no_opportunity")
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 50_000][-60:]
    res["sim_positive_now"] = pos
    return table[0][0] if table else 9


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    for i, m in enumerate(MARKETS):
        for a in SEEDS.get(m[0], ()):
            add(state, i, a)
    everyone = [(int(i), a) for i, us in state["users"].items() for a in us]
    full = t0 - state.get("full_t", 0) > FULL_EVERY_SEC
    if full:
        look(state, res, everyone, head, True)
        state["full_t"] = t0
    looks = 0
    while not res.get("intents"):
        hot = [tuple(x) for x in state.get("hot", [])]
        if not hot:
            if not full:
                fail(res, "no_opportunity")
            break
        low = look(state, res, hot, head, False)
        looks += 1
        new = head
        while not res.get("intents") and low <= WATCH_HF and new == head and time.time() - t0 <= WATCH_SEC:
            time.sleep(0.4)                    # 12-27：新しいブロックになるまで待つ（同じブロックの答えは同じ。前は 0.4 秒ごとに重い試算をやり直していた）
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        follow(state, res, head)
    res.update({"head": head, "looks": looks, "accounts": len(everyone), "hot": len(state.get("hot", []))})
    for k in ("borrowers", "debt_usd", "nearest", "rehearsal", "seen_share", "race_cum"):
        res[k] = state.get(k)
    res.update({"last_takes": (state.get("takes") or [])[-5:], "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
