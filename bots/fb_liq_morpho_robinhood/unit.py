"""fb_liq_morpho_robinhood：Robinhood Chain（Arbitrum Orbit、chainId 4663）の Morpho Blue（0x9d53d5e3…1010）の清算を、元手なし・同じ取引の中で担保（株のトークン・WETH）を売って返す形で試算する paper の単位。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-25 11:50〜）。鍵なし・送信なし。**paper のみ（live/ は付けていない）。純益は未確認**（この形での清算の実例の取引をまだ読めていない。下の「未確認」）。
土台は bots/fb_liq_morpho_xlayer（写し。import はしない）。earner.md の 0e：型 × チェーンの表の「Morpho Blue ＠ Robinhood Chain」（借入 約 5.36 億ドル）で、試算している単位が 0（あるのは止めた fb_morpho_hold_robinhood だけ）だったのを 1 にした。

期待値：低い。月 0〜数十ドル（分からない）。借入 5.36 億ドルのうち 99.7% は USDe・syrupUSDG・mGLO・spUSDG の担保で、Uniswap v3 の工場に売り場が無い（USDe/USDG のプールの USDG は 0.003 枚）＝この単位では no_route。
  売り場がある市場（QQQ・SPY・NVDA・AAPL・GOOGL・TSLA・SPCX・WETH・wsNET）の借入は合計 約 158 万ドル。Dune の集計（notes/2026-12-24-1500-dune-liquidators.md）は 2026-09-01〜10-04 に清算 362 件・清算者 87・差 81,936 ドル（中央値 175 ドル）だが、
  差はオラクルの値段での計算（362 件中 345 件）で、売った後の残りではない。直近 14 日は 3.6 ドル。12-25 11:53 までの 20 万ブロック（約 6 時間）の Liquidate は 0 件。清算者が 87 と多く、速さの勝負になる見込み。
うまくいっている印：n_markets が 20 前後、api.seen が 1 以上、n_known が増え、nearest が出る。株や ETH が下がった日に liquidatable が 1 以上で sim_positive_step が出る。race_cum の won_race が 1 以上。
だめな印：fail_kind に api_failed・rpc_range・rpc_denied が毎回。割れた人が居るのに no_route・sim_revert_swap だけ（売り場が無い・薄い）。race_cum が lost_race だけ。
待っている出来事：株（米国の取引時間の急落・決算）か ETH の大きい値下がり。最後に見えた清算：2026-12-18 ごろ（時刻は 1 ブロック 約 0.11 秒からの逆算。下の相手 1 の取引、ブロック 140,642,689）。次は値下がりの日。一度きり：いいえ。

まねた相手：
  型（元手なし・Morpho の清算の呼び返しの中で担保を Uniswap v3 型のプールに売って返す 1 取引）は Base の本番 live/bots/liq_morpho_base（契約 MorphoLiquidator。この単位は同じソースを 1 字も変えずに試算に使う）と、
    X Layer の 0x5d3b35ac70a7019e7ea26871cc7365b740803363（証拠 0x332039a7ec61f2c6bd848b48c3c3efd1f25aa425ca26a03282f5b8cd759d0eac：14.639851 USDC を返済 → wNVDAx → USDG → USDC、残り +1.047968 USDC。株のトークンの担保を同じ取引で売る形）、
    Arc の 0xe397fe86524adafb9b170e3923e40196476a4127（証拠 0x2ee95a81683c06cb90694fca9b0bd392d97013ea9c9674994931230c547e39cf：返済 133,653.74・残り +1,638.82 USDC）。
  Robinhood の Morpho の清算者（bots/fb_morpho_hold_robinhood・notes/earners/robinhood-0x3586aa1d.md に書いてある相手。売る形かは未確認）：
    1. 0x7e7e5a5643123e8f343dc5bf7faba990769a9f67（契約 0x1977174e0f1fd81e67514019107dde0790028fa4、関数 0xd2126a98）。証拠 0x54d2358f668e1b4247804df878f0dfe3ab50517274a2909feb9b0e281388cddb（ブロック 140,642,689、+23.22 ドル。ORBIT 担保・SPCX 借入。フラッシュもスワップも無い＝自己資金の形）。
    2. 0x3586aa1db9523bb223916b8ec0405261c8a625e1（wsNET/USDG の 1 市場で 106 回。Dune の保存結果）。
この PC の公開ノードで確かめたこと（tools/rpc_quick.py、12-25 11:53、先頭 146,098,129）：
  USDG の symbol()・decimals()（6 桁）。工場 0x1f7d7550… の getPool：担保 13 種 × USDG・WETH × 手数料 4 つで 78 本。プールの USDG の残高：WETH/USDG 0.01% 112 万・0.05% 21.7 万・0.3% 11.1 万、
  SPCX 0.3% 45.7 万、NVDA 0.05% 25.3 万・0.3% 12.9 万、TSLA 0.3% 24.4 万、QQQ 0.05% 22.6 万、GOOGL 0.05% 12.6 万、AAPL 0.05% 5.3 万、SPY 0.05% 3.1 万、wsNET 1% 253 枚、USDe 0.003 枚。
  WETH/USDG 0.05% の token0 ＝ WETH、slot0 から 1 ETH = 1,562.70 USDG。ガス価格 0.02 gwei。Morpho の Liquidate のログは直近 20 万ブロックで 0 件（その前の 60 万ブロックは道具の回数の上限で読み切れなかった）。
未確認：この形（同じ取引で株のトークンを売る）の Robinhood での実例の取引と、その残り。プールの深さ（残高だけ読んだ。刻んだ試算は割れた人が出たときに初めて動く）。株のトークンが契約から自由に送れるか（許可リストの有無）。
  清算の報酬とプールの値段の差（オラクルは株の値段、プールは休みの日にずれる）。依頼 requests/rpc/builder-fable-pc-20261225-1200-morpho-robinhood.json（過去の Liquidate のログと、相手 1・2 の取引）。
live/ を付けていない理由：(1) 借入の通貨 USDG は送る係の CASH（robinhood は WETH だけ）に無い＝利益が USDG で残る取引は送られない。(2) 株のトークンの売りが本番で通るかを確かめていない。(3) 実例の残りが未確認で、1 件 0.05 ドルを超えるか分からない。
  本番にするなら、共有の実行契約（live/shared/Executor.sol）で「清算 → 担保を売る → 返す → 残りの USDG を WETH に替える」の手順に書き直す（この単位の would_send は記録だけで、送る係は読まない）。
やること（1 回 = 30 秒ごと）：Morpho の API（chainId 4663）から健全度 1.15 以下の借り手を 5 分に 1 回名簿に足す → 新しい側の Borrow・Liquidate のログで借り手と他人の清算を覚える → 全員は 5 分に 1 回、健全度 1.1 未満は毎回、
  position・market・オラクルの price() を読む → 割れた人ごとに、返済を 50 ドルから刻んで、契約の liquidate(...) を state override の eth_call で試す（ガス上限つき）→ 利益（USDG の増分）− ガス代 ＝ 純益。
  API は名簿にだけ使う（清算できるか・いくら残るかは全部オンチェーンで決める）。他人の清算と見比べて won_race / lost_race / unknown を数える。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結（他の bot を import しない）。
"""

import json
import math
import re
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_robinhood"
CHAIN = "robinhood"
CHAIN_ID = 4663
RELAY = "http://127.0.0.1:8545/paper/robinhood"
API = "https://api.morpho.org/graphql"                     # Morpho の公開の API（読むだけ。bots/fb_morpho_hold_robinhood と同じ引き方）。借り手の名簿に使う

MORPHO = "0x9d53d5e3bd5e8d4cbfa6db1ca238aea02e651010"
USDG = "0x5fc5360d0400a0fd4f2af552add042d716f1d168"        # 6 桁（12-25 に公開ノードで symbol()・decimals() を読んだ）
WETH = "0x0bd7d308f8e1639fab988df18a8011f41eacad73"        # ラップしたガスの通貨（18 桁。QuoterV2 の WETH9() と同じ番地）
MIDS = (WETH,)                                             # 2 段で売るときに挟む通貨
DECIMALS = {USDG: 6}                                       # 利益（借入の通貨）を残してよい通貨。借入が USDG でない市場（SPY・SPCX 建て、合計 約 1.3 万ドル）は見ない
FACTORY = "0x1f7d7550b1b028f7571e69a784071f0205fd2efa"     # Uniswap v3 の工場（sdk-core の ROBINHOOD。12-25 に getPool で 78 本のプールが返った）
FEES = (100, 500, 3000, 10000)
PRICE_POOL = "0x69bfaf19c9f377bb306a89aed9f6b07e2c1a8d9a"  # WETH/USDG 0.05%（ガス代のドル換算に使う。12-25 11:53 の slot0 で 1 ETH = 1,562.70 USDG）
GAS_USD_FALLBACK = 10_000.0                                # 値段が読めないときの ETH 1 枚のドル（高めに置く＝純益を大きく見せない）
L1_FEE_USD = 0.01                                          # Orbit の L1 に載せる分の置き値（bots/fb_morpho_hold_robinhood と同じ。ガス価格は 0.02 gwei）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 12-25 11:55 に Morpho の API（chainId 4663、借入の多い順 100 市場）で読んだ、借入が USDG で 1,000 ドル以上の市場。借り手は前もって入れていない：
# 名簿は毎回 API（健全度 WATCH_HF 以下）と、新しい側の Borrow のログで覚える。一覧に無い市場も、API が返せば自動で足される
SEEDS = {
    "0xc845da65a020ddca5f132efa8fea79676d8edfdea504226a4c01e7a9e34cddd6": (),   # USDe・lltv 0.915・借入 約 324,437,057 ドル
    "0x919a9b6b94dae7c86620eaf7a08e597aae8a4c3a9e9c7671771fbaf62b6b61c7": (),   # syrupUSDG・lltv 0.915・借入 約 129,226,024 ドル
    "0x93ed7865910b09f5a2e0dbfd4670c2d3bc1da9647f7c68e7975f37f497898cdb": (),   # mGLO・lltv 0.915・借入 約 56,410,661 ドル
    "0x1efd13a2d1dc66a2466e7c25820537028e604791f00454d9c686fdfbf70f404d": (),   # mGLO・lltv 0.915・借入 約 19,364,360 ドル
    "0x0309c02dabf0be02682af1a2bde9a457f4df0f0b6bc889cde3f948e5315e4114": (),   # spUSDG・lltv 0.915・借入 約 4,613,365 ドル
    "0xaa586d26a6fe62d9c0f0948fede6e2130500ac7a655587447e2d4a37e6330589": (),   # wsNET・lltv 0.625・借入 約 517,546 ドル
    "0x7508bd22c3b5623163666c34ef911c0bc36e36b4fce1a9093b7f22237e9016b0": (),   # QQQ・lltv 0.77・借入 約 252,369 ドル
    "0x127353ba63e08f74d8e9ce8a1c2b41b5f89c7167135b1c09fbed34a71b4cb06b": (),   # WETH・lltv 0.86・借入 約 182,193 ドル
    "0xeb1739b2a69dd22a4285d366a06698a01018b37c24d2994fefe19cc72f313613": (),   # SPY・lltv 0.77・借入 約 138,463 ドル
    "0x8b16891f032a93b771347c9cb470a780e6699dd701553d3402aa3cdba6189c3e": (),   # NVDA・lltv 0.625・借入 約 135,515 ドル
    "0xdeb4782d012d5fd3b24962538c2f6559049d70bda4dabd2e4212dacb96c28d45": (),   # AAPL・lltv 0.625・借入 約 125,738 ドル
    "0xf5ff7d546af5e72f3912d2aa723088fd0bf66fddc158714995637714d9db6e4c": (),   # NVDA・lltv 0.625・借入 約 88,329 ドル
    "0x7fa81b10e5d21b2e4c571f862442bc11aff2ed14f02335868d0ff933fd40d0ba": (),   # GOOGL・lltv 0.625・借入 約 71,318 ドル
    "0x9b4b47cdf7e295341c6c6cdfd3efb9805c4a5b3d580dba0c0c39d3a4232b297b": (),   # SPCX・lltv 0.625・借入 約 28,691 ドル
    "0x7408b08b03e05ffd2d21c797489a0e77a28e4bb36acb4e827c69e805d06272b4": (),   # GOOGL・lltv 0.77・借入 約 27,631 ドル
    "0x9eb061674020355c26a343c01eacf31b39a1dbb79f35a0596412bb7f14e33cee": (),   # STEERUV417・lltv 0.385・借入 約 5,228 ドル
    "0x1a31d1c8c05a98b94777663912e4166bf50f3fcdc9c3c3d29deb55634ac58239": (),   # PONS・lltv 0.625・借入 約 3,065 ドル
    "0x10151e2ac82a820153520d9d77d56de1c84775e23b79bdc11e2e34282d9afa10": (),   # SPCX・lltv 0.625・借入 約 3,010 ドル
    "0x7c820d6a09502d63be80bb8025ec479d29d7c06e70f8df65a92aaeed23a366e2": (),   # WETH・lltv 0.77・借入 約 2,649 ドル
    "0x95312f02c1dae8407b2c80468a5657a9bd19c45ac277f1a61aa52c11444c5314": (),   # NVDA・lltv 0.625・借入 約 2,392 ドル
    "0xe29c7d3790037800101ecbad9c45de2067698d206cbcab7c25069a9f43c9eb98": (),   # TSLA・lltv 0.625・借入 約 2,002 ドル
    "0xaba3ac501ce4c6b80c08ed0dba19e1ac0de495f17af3ed692a38e92d176a6c9e": (),   # PONS・lltv 0.385・借入 約 1,713 ドル
    "0x50bc39b5722fb5634c436d74c6787f3c125b879e7b73cf9e9ecc01bbb57b8e55": (),   # SPY・lltv 0.625・借入 約 1,604 ドル
}
SEEDED_TO = 146_098_000        # 12-25 11:53 の先頭（146,098,129）の少し手前。ここから先を新しい側として読む。ここより前は scan_back が読む
WATCH_HF, WATCH_PAGES, API_EVERY_SEC = 1.15, 3, 300        # API から名簿に足す人の健全度の上限・ページ数（1 ページ 1,000 人）・引く間隔

DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0             # これより小さい借金は見張らない（塵）
NEAR_HF = 1.003                # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 0.3        # 1 ブロック 約 0.11 秒
HOT_HF, FULL_EVERY_SEC = 1.1, 300      # 健全度がこれ未満の人だけ毎回読む。全員は 5 分に 1 回
SIM_GAS, GAS_FALLBACK = 6_000_000, 700_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 20_000, 250, 3, 8      # 中継は Morpho と同じチェーンの Pool の番地つきで 20,000 ブロックを受けた（notes/fb/2026-12-25-0215-fb_liq_layerbank_robinhood.md）
FWD_MAX_LAG = 400_000          # 新しい側がこれより遅れたら先頭の近くへ飛ばす（約 12 時間。止まっていた間の借り手は API が埋める）
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
BACK_CHUNK, BACK_MIN, BACK_FLOOR = 20_000, 250, SEEDED_TO - 4_000_000     # 古い側のさかのぼりは約 5 日ぶんだけ（1 ブロック 約 0.11 秒で、全部は読み切れない）。それより前からの借り手は API の名簿で埋める
MC_CHUNK = 200
LADDER_USD = (50, 250, 1000, 5000, 20_000, 60_000)   # 1 回の返済の大きさ。小さい方から試し、利益が増えなくなったら止める
MAX_CANDIDATES = 4
RESEND_SEC = 300               # 同じ借り手・同じ状況の依頼は、この秒数は出し直さない

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
HOP = "(address,uint8,address)"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_POOL, S_BAL = sel("getPool(address,address,uint24)"), sel("balanceOf(address)")
# Borrow(id, caller, onBehalf, receiver, …) は id・onBehalf・receiver が indexed、Liquidate(id, caller, borrower, …) は id・caller・borrower が indexed（12-23 に公開ノードのログで確かめた）
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("BadRoute()", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"))}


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
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "does not exist" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


# ---------- Morpho の計算 ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest・wTaylorCompounded と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * E18)
    return total + total * (a + b + b * a // (3 * E18)) // E18


def debt_of(shares, total, total_shares):
    """Morpho の toAssetsUp。"""
    return (shares * (total + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def limit_of(coll, price, lltv):
    """借りてよい上限（借入の通貨）。借金がこれを超えると清算できる。"""
    return coll * price // E36 * lltv // E18


# 担保が ERC-4626 の金庫の株（値段が利息で伸びる）の市場。割れる時刻の見込みに担保の伸びを入れるのはここだけ（ほかの担保は値段が上下するので、伸びを先へ延ばさない）。
# spUSDG（0xde770c84…。12-25 に公開ノードで asset() ＝ USDG を読んだ）。syrupUSDG（0x40858070…）は asset() が空だったので入れていない
GROW_MARKETS = ("0x0309c02dabf0be02682af1a2bde9a457f4df0f0b6bc889cde3f948e5315e4114",)
GROW_MIN_SEC, GROW_MAX_SEC = 6 * 3600, 7 * 86400


def price_growth(state, m, ts, price):
    """担保（金庫の株）の値段の伸び（1 秒あたりの割合）。6 時間ぶんの記録がたまるまでは None。
    bots/fb_liq_morpho_xlayer と同じ式の写し（import はしない）。X Layer では、値段固定の見込みが「約 21 日で割れる」と出た人が、株の伸びを入れると割れなかった（notes/proposals/2026-12-24-xlayer-sp-timed）。"""
    a = state.setdefault("px_anchor", {}).setdefault(m, {"t0": ts, "p0": price})
    if ts - a["t0"] >= GROW_MAX_SEC // 2 and "t1" not in a:
        a["t1"], a["p1"] = ts, price                         # 古い方を捨てるときの次の起点
    if ts - a["t0"] >= GROW_MAX_SEC and "t1" in a:
        a["t0"], a["p0"] = a.pop("t1"), a.pop("p1")
    if ts - a["t0"] < GROW_MIN_SEC or not a["p0"]:
        return None
    return max(0.0, (price / a["p0"] - 1) / (ts - a["t0"]))  # 株の値段が下がって見えたときは、伸び 0（値段固定と同じ）に置く


def cross_in(p, ts, horizon=90 * 86400):
    """あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。
    担保の値段の伸び p["grow"]（1 秒あたり。金庫の株の市場だけ）があれば上限も同じ速さで伸ばす。無ければ値段は動かないと置く（割れる時刻は早めに出る）。"""
    g = p.get("grow") or 0.0

    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"] * math.exp(g * t)   # 借金は複利で増えるので、担保も複利で伸ばす
    if over(0):
        return 0
    if not over(horizon):
        return None
    lo, hi = 0, horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if over(mid) else (mid, hi)
    return hi


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


def ladder(p):
    """試す大きさ（seizedAssets, repaidShares）を小さい順に。刻み（LADDER_USD）→ 借金を全部 → 担保を全部（担保が足りない人）。"""
    unit = 10 ** DECIMALS[p["mp"][0]]
    out = [(0, p["shares"] * t * unit // p["debt"]) for t in LADDER_USD if t * unit * 10 < p["debt"] * 9]
    return [s for s in out if s[1]] + [(0, p["shares"]), (p["coll"], 0)]


# ---------- 読む ----------

def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(json.dumps({m: sorted(xs) for m, xs in sorted(SEEDS.items())}).encode()).hex()[:16]


def known(state):
    n = seed_id()
    if state.get("seed_n") != n:                            # 種を足した版が動き始めたら、前から覚えている人に足す
        us = state.setdefault("users", {})
        for m, xs in SEEDS.items():
            us[m] = sorted(set(us.get(m, ())) | set(xs))
        state["seed_n"] = n
    return state["users"]


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    return ps


def usd(token, amount):
    return amount / 10 ** DECIMALS[token]


def pairs_of(state, ps, hot_only):
    """読む相手。hot_only なら、前に読んだ健全度が HOT_HF 未満の人と、まだ読んだことの無い人だけ。"""
    hf = state.setdefault("hf", {})
    return [(m, x) for m in known(state) if m in ps and ps[m][0] in DECIMALS for x in known(state)[m] if not hot_only or hf.get(x + m, 0) < HOT_HF]


def read(state, ps, pairs):
    """pairs の借り手を読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    ms = sorted({m for m, _ in pairs})
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    kept = state.setdefault("rate", {})                      # 12-27：金利が読めない回は 0 でなく前に読めた値を使う（0 だと、利息で割れた人を見落とす）
    kept.update(rate)
    grow = {m: price_growth(state, m, ts, px[m]) for m in ms if m in GROW_MARKETS and px.get(m)}
    out, hf = [], state.setdefault("hf", {})
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            hf[x + m] = 99.0                                  # 借金なし（次に全員を読むときまで外す）
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": kept.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4]), "grow": grow.get(m)}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        hf[p["key"]] = round(min(p["hf"], 99.0), 4)
        out.append(p)
    return ts, out


def routes(state, now, coll, loan):
    """担保 → 借入の通貨の道（最大 2 段）。工場が返すプールだけ、区間ごとに受け取る側の残高がいちばん多いプール。直の道と、MIDS（WETH）を挟む道。"""
    memo = state.setdefault("routes", {})
    c = memo.get(coll + loan)
    if c and now - c["t"] < POOL_TTL:
        return c["r"]
    paths = [[coll, loan]] + [[coll, x, loan] for x in MIDS]
    paths = [p for i, p in enumerate(paths) if len(set(p)) == len(p) and p not in paths[:i]]
    legs = sorted({(a, b) for p in paths for a, b in zip(p, p[1:])})
    q = [(a, b, f) for a, b in legs for f in FEES]
    raw = multicall([(FACTORY, S_POOL + encode(["address", "address", "uint24"], [a, b, f])) for a, b, f in q])
    got = [("0x" + x[12:32].hex()) if x else ZERO for x in raw]
    real = [(a, b, p) for (a, b, _), p in zip(q, got) if p != ZERO]
    bals = multicall([(b, S_BAL + pad(p)) for _, b, p in real]) if real else []
    bal = [word(b) if b else 0 for b in bals]
    best = {leg: [p for _, p in sorted(((v, p) for (a, b, p), v in zip(real, bal) if (a, b) == leg and v), reverse=True)] for leg in legs}
    rs = [[[best[leg][0], 0, leg[1]] for leg in zip(p, p[1:])] for p in paths if all(best[leg] for leg in zip(p, p[1:]))]
    rs += [[[x, 0, loan]] for x in best[(coll, loan)][1:2]]     # 直の道だけ 2 番目のプールも
    short = None in raw or None in bals                     # 12-27：読めなかったプールがある回の道は不完全。前の道があればそれを使い、6 時間でなく 1 分だけ覚える
    if short and c and c["r"]:
        rs = c["r"]
    memo[coll + loan] = {"t": now - POOL_TTL + 60 if short else now, "r": rs}
    return rs


def eth_usd(state, now):
    """ETH 1 枚のドル（WETH/USDG のプールの slot0）。10 分に 1 回読む。読めない・おかしい値なら高めの値。"""
    c = state.get("eth")
    if c and now - c["t"] < 600:
        return c["v"]
    try:
        x = int(rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, "latest"])[2:66], 16)
        raw = (x / 2 ** 96) ** 2                            # token1 / token0（最小単位）
        v = raw ** (-1 if USDG < WETH else 1) * 10 ** 12   # WETH の番地の方が小さい＝token0。raw は USDG の最小単位 / WETH の最小単位
        if not 100 < v < 100_000:
            raise ValueError(v)
    except Exception:  # noqa: BLE001
        return GAS_USD_FALLBACK
    state["eth"] = {"t": now, "v": v}
    return v


# ---------- 借り手の名簿（Morpho の API） ----------

Q_WATCH = """query($c:[Int!]){ marketPositions(first:1000, skip:%d, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { user{address} market{marketId loanAsset{address}} state{borrowAssets} } } }"""


def api_post(query, variables):
    r = SESSION.post(API, json={"query": query, "variables": variables}, timeout=20).json()
    if r.get("errors"):
        raise RuntimeError("api: " + json.dumps(r["errors"])[:200])
    return r.get("data") or {}


def refresh_roster(state, res, now):
    """API から健全度 WATCH_HF 以下の借り手（借入が USDG の市場）を名簿に足す。API_EVERY_SEC に 1 回。
    API は名簿にだけ使う：清算できるか・いくら残るかは、毎回オンチェーンの position・price() と eth_call で決める。API が落ちても、覚えた名簿とログで続ける（fail_kind の api_failed に数える）。"""
    if now - state.get("api_t", 0) < API_EVERY_SEC:
        return
    state["api_t"] = now
    users, n, added = known(state), 0, 0
    try:
        for page in range(WATCH_PAGES):
            items = (api_post(Q_WATCH % (page * 1000, WATCH_HF), {"c": [CHAIN_ID]}).get("marketPositions") or {}).get("items")
            if not isinstance(items, list):                 # 12-27：一覧の無い応答は「借り手 0 人」ではなく失敗
                raise RuntimeError("no items")
            for it in items:
                m, la = it.get("market") or {}, (it.get("market") or {}).get("loanAsset") or {}
                who, mid = ((it.get("user") or {}).get("address") or "").lower(), (m.get("marketId") or "").lower()
                if len(who) != 42 or len(mid) != 66 or (la.get("address") or "").lower() not in DECIMALS or not float((it.get("state") or {}).get("borrowAssets") or 0):
                    continue
                n += 1
                if who not in users.setdefault(mid, []):
                    users[mid].append(who)
                    added += 1
            if len(items) < 1000:
                break
    except Exception as e:  # noqa: BLE001
        fail(res, "api_failed", "api:" + str(e)[:110])
        state["api_t"] = now - API_EVERY_SEC + 60              # 12-27：失敗した回は 5 分でなく 1 分後に引き直す
    state["api_last"] = {"t": int(now), "seen": n, "added": added}


# ---------- 試算 ----------

def liq_data(p, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（contracts/MorphoLiquidator.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, [tuple(h) for h in route], min_profit])


def dry_override():
    """仮のアドレスに清算の契約（Base の本番と同じソース）のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(DRY_OWNER).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares, route):
    """→ 利益（借入の通貨）。取り消しは RpcError。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, route, 1).hex(), "gas": hex(SIM_GAS)}
    return int(rpc("eth_call", [tx, "latest", dry_override()]), 16)


def try_sim(p, seized, shares, route, kinds):
    """→ 利益。契約の取り消しは None（理由を kinds に数える）。中継の失敗はそのまま上げる。"""
    try:
        return simulate(p, seized, shares, route)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        k = REVERTS.get(e.data[:10], "sim_revert_protocol")
        kinds[k] = kinds.get(k, 0) + 1
        return None


def best_size(p, rs, kinds):
    """返済を小さい方から刻んで試す。→ (利益, seized, shares, 道, 試した回数) か None。
    いちばん小さい大きさで道を選び、その道で大きくしていく。利益が増えなくなるか取り消されたら止める（プールの深さで頭打ちになる）。最後にほかの道も同じ大きさで比べる。
    12-27：最小の大きさから増えなければ 2 番目の道で、比べて別の道が勝てばその道で、続きを大きくする（前は、浅い道が最小の大きさで首位だと、深い道を大きくせずに終わった）。"""
    sizes, best, n, first = ladder(p), None, 0, []
    seized, shares = sizes[0]
    for r in rs:
        n += 1
        profit = try_sim(p, seized, shares, r, kinds)
        first.append((profit, r))
        if profit is not None and (best is None or profit > best[0]):
            best = (profit, seized, shares, r)
    if best is None:
        # 刻みで売れないとき：担保が足りない人（借金を返す形は Morpho が断る）だけ、担保を全部取る形を試す
        for r in rs[:2]:
            n += 1
            profit = try_sim(p, p["coll"], 0, r, kinds)
            if profit is not None and (best is None or profit > best[0]):
                best = (profit, p["coll"], 0, r)
        return best + (n,) if best else None
    route = best[3]

    def grow(r, last, rest):
        nonlocal best, n
        for seized, shares in rest:
            n += 1
            profit = try_sim(p, seized, shares, r, kinds)
            if profit is None or profit <= last:
                break
            last = profit
            if profit > best[0]:
                best = (profit, seized, shares, r)
    grow(route, best[0], sizes[1:-1])
    if (best[1], best[2]) == sizes[0]:
        for profit, r in sorted((x for x in first if x[0] is not None and x[1] is not route), key=lambda x: -x[0])[:1]:
            grow(r, profit, sizes[1:-1])
        return best + (n,)
    for r in rs:
        if r is not route:
            n += 1
            profit = try_sim(p, best[1], best[2], r, kinds)
            if profit is not None and profit > best[0]:
                best = (profit, best[1], best[2], r)
    if best[3] is not route:
        grow(best[3], best[0], sizes[sizes.index((best[1], best[2])) + 1:-1])
    return best + (n,)


def evaluate(state, res, p, head, now):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"]), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    rs = routes(state, now, coll, loan)
    if not rs:
        row["result"] = "no_route"
        return fail(res, "no_route")
    kinds = {}
    best = best_size(p, rs, kinds)
    if not best:
        k = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
        row["result"] = k
        return fail(res, k)
    profit, seized, shares, r, row["sims"] = best
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * int(rpc("eth_gasPrice", []), 16) / E18 * eth_usd(state, now) + L1_FEE_USD
    net = usd(loan, profit) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": loan[:8], "hops": len(r), "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5),
                "part": round(shares / p["shares"], 3) if shares else 0})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    # 同じ借り手・同じ状況（持分・担保・利益がほぼ同じ）の依頼は RESEND_SEC の間は出し直さない
    sent, last = state.setdefault("sent", {}), state.setdefault("sent", {}).get(p["key"])
    same = last and last["shares"] == p["shares"] and last["coll"] == p["coll"] and abs(profit - last["profit"]) * 5 <= last["profit"] and now - last["t"] < RESEND_SEC
    if not same:
        units = int(cost * 10 ** DECIMALS[loan])
        sent[p["key"]] = {"shares": p["shares"], "coll": p["coll"], "profit": profit, "t": now}
        res.setdefault("would_send", []).append({"chain": CHAIN, "why": f"Robinhood の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + liq_data(p, seized, shares, r, min_profit_for(profit, units)).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


# ---------- 他人の清算と新しい借り手 ----------

def scan(state, head, res):
    """新しい側の Borrow・Liquidate を読む。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手 + 市場)]"""
    users, tip, liqs = known(state), head - LOG_LAG, []
    state.setdefault("fwd", SEEDED_TO)
    if tip - state["fwd"] > FWD_MAX_LAG:
        # 12-27：飛ばした区間を成績に出す（前は記録なし）。この間は止まっていて見張っていないので、清算を後から読んでも勝ち負けは決まらない（読み直しはしない）
        old, new, sk = state["fwd"], tip - FWD_MAX_LAG, state.get("skipped") or {"times": 0, "blocks": 0}
        state["skipped"] = {"times": sk["times"] + 1, "blocks": sk["blocks"] + new - old, "last": [old, new - 1]}
        state["fwd"] = new
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}]) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
        for lg in logs:
            t, m = lg["topics"], lg["topics"][1].lower()
            who = "0x" + (t[2] if t[0] == T_BORROW else t[3])[-40:].lower()
            if who not in users.setdefault(m, []):
                users[m].append(who)
            if t[0] == T_LIQ:
                liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[2][-40:].lower(), who + m))
        state["fwd"] = to + 1
    return liqs


BACK_LIMIT_RE = re.compile(r"more than (\d+) chunks of (\d+)")
BACK_NO_ARCHIVE = ("Archive requests", "missing trie node", "pruned")
BACK_PAUSE_SEC = 1800
BACK_STEPS, BACK_SEC = 12, 8     # 1 回のログ読みで続けてさかのぼる区間の数と、その上限の秒


def scan_back(state, res):
    """古い側の Borrow を 1 区間だけさかのぼって、借り手を覚える（SEEDS は市場だけで、借り手は入っていない。主な名簿は API）。断られたら幅を 4 分の 1 にして次の回に。"""
    top = state.setdefault("back", SEEDED_TO - 1)
    if top < BACK_FLOOR:
        return
    if time.time() < state.get("back_pause_until", 0):       # 提供元に古いログが無い間は、さかのぼりだけ休む（エラーに数えない）
        return
    cap = min(BACK_CHUNK, state.get("back_cap") or BACK_CHUNK)   # 中継が教えた 1 回の幅の上限（12-23：Katana は 100×40、Unichain は 1000×40）
    chunk = max(BACK_MIN, min(cap, state.get("back_chunk", cap)))
    frm = max(BACK_FLOOR, top - chunk + 1)
    try:
        logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(top), "topics": [T_BORROW]}], 40) or []
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        lim = BACK_LIMIT_RE.search(msg)
        if lim:                                              # 「needs more than 40 chunks of 100」＝上限は 40×100。次からその幅で読む（広げて断られるのを繰り返さない）
            state["back_cap"] = state["back_chunk"] = max(BACK_MIN, int(lim.group(1)) * int(lim.group(2)))
            res["back_cap"] = state["back_cap"]
            return
        if any(k in msg for k in BACK_NO_ARCHIVE):           # 古いログを持たない提供元。30 分休む
            state["back_pause_until"] = time.time() + BACK_PAUSE_SEC
            res["back_paused"] = msg[:80]
            return
        kind = rpc_kind(e)
        fail(res, kind, "back:" + msg[:110])
        if kind == "rpc_range" and chunk > BACK_MIN:         # 数字の無い「広すぎる」：断られた幅の半分を上限として覚える（12-23：Arc は倍に広げては断られ、成功 2 回に 1 回が無駄だった）
            state["back_cap"] = res["back_cap"] = max(BACK_MIN, chunk // 2)
        state["back_chunk"] = max(BACK_MIN, chunk // 4)
        return
    users = known(state)
    for lg in logs:
        m, who = lg["topics"][1].lower(), "0x" + lg["topics"][2][-40:].lower()
        if who not in users.setdefault(m, []):
            users[m].append(who)
    state["back"], state["back_chunk"] = frm - 1, min(cap, chunk * 2)


def judge(state, liqs, res):
    """先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、見張りの外 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, by, key in liqs:
        e = eps.get(key)
        if e and e["block"] < b:
            r = "won_race"
        elif key in state.get("watched", []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        eps.pop(key, None)
        state.get("sent", {}).pop(key, None)                # 状況が変わった：次に黒字なら依頼を出し直してよい
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def worth_usd(p):
    """清算で動かせる額（ドル）＝借金と担保の値段の小さい方。担保の値段は、借りてよい上限（limit）を lltv で割り戻す。
    担保がほぼ 0 の貸し倒れは、借金が大きくても取るものが無い（12-23 paper-judge。Katana で 4 人が試算の枠を毎回ふさぎ、割れる寸前の 1 秒ごとの読み直しも止めていた）。"""
    return usd(p["mp"][0], min(p["debt"], p["limit"] * E18 // max(p["mp"][4], 1)))


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
        for _ in range(BACK_STEPS):
            at = state.get("back")
            scan_back(state, res)
            if state.get("back") == at or time.time() - now > BACK_SEC:      # 進まなかった（断られた・休み・終わり）か、時間切れ
                break
    if not any(known(state).values()):                       # 借り手を 1 人も知らない初回だけ、先に API を引く
        refresh_roster(state, res, now)
    ps = load_markets(state, now)
    full = now - state.get("full_t", 0) >= FULL_EVERY_SEC
    looks, n_read = 0, 0
    while True:
        pairs = pairs_of(state, ps, not full or looks > 0)
        ts, rows = read(state, ps, pairs) if pairs else (int(now), [])
        looks += 1
        n_read = n_read or len(pairs)
        rows = [p for p in rows if worth_usd(p) >= MIN_DEBT_USD]
        if full and looks == 1:
            state["full_t"], state["watched"] = now, [p["key"] for p in rows]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -worth_usd(p))
        near = min((p["hf"] for p in rows), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに 1 秒ごとに読み直す
        if bad or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1 or bad:                                     # 12-27：割れた人が居る回は試算の直前に読む（ログを読む間に進んだ分だけ、黒字を見つけた高さが早く記録されていた）
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    for p in bad[:MAX_CANDIDATES]:
        try:
            evaluate(state, res, p, head, now)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
    if not bad:
        fail(res, "no_opportunity")
    eps, keys = state.setdefault("episodes", {}), {p["key"] for p in bad}
    for k in list(eps):
        if k in keys:
            eps[k].pop("gone_block", None)
        elif "gone_block" not in eps[k]:
            eps[k]["gone_block"] = head                     # 健全に戻った・取られた（取られた分は次のログ読みで数える）
        elif head - eps[k]["gone_block"] > 5000:
            del eps[k]
    for k in [k for k, v in state.get("sent", {}).items() if now - v["t"] > 6 * RESEND_SEC]:
        del state["sent"][k]
    refresh_roster(state, res, now)                          # 12-27：API（1 ページ 20 秒まで待つ）は試算の後に引く。前は先に引いていて、遅い回は割れた人の試算もその分遅れた
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(state.get("watched", [])), "read": n_read, "full": int(full), "liquidatable": len(bad), "looks": looks,
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]),
                "n_known": sum(len(x) for x in known(state).values()), "n_markets": len([m for m in known(state) if m in ps and ps[m][0] in DECIMALS]),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"]), 2),
                             "next_cross_sec": cross_in(p, ts), "cross_basis": "price_fixed" if p.get("grow") is None else "price_growth",
                             "coll_growth_apr": None if p.get("grow") is None else round(p["grow"] * 365 * 86400, 5)} for p in close],
                "api": state.get("api_last"), "scan": {"fwd": state.get("fwd"), "skipped": state.get("skipped"), "chunk": state.get("chunk"), "back": state.get("back"), "back_chunk": state.get("back_chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:160])[:200]
    return res


# contracts/MorphoLiquidator.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063b8dde51b146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b610077610072366004610eda565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b6366004610f04565b610147565b60405190815260200161009f565b6100776100d7366004611000565b6104f8565b60015461008b906001600160a01b031681565b6100776100fd366004611048565b6106c8565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b031683610748565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610215576101c86020890189611097565b6001600160a01b031684846101de6001826110cd565b8181106101ed576101ed6110e6565b90506060020160400160208101906102059190611097565b6001600160a01b03161415610247565b6102226020890189611097565b6001600160a01b031661023b60408a0160208b01611097565b6001600160a01b031614155b156102655760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61027860208a018a611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e091906110fa565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103086040850160208601611097565b8b8b60405160200161031c93929190611126565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161034b9594939291906111f7565b60408051808303815f875af1158015610366573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038a919061129a565b505f905061039b60208b018b611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156103df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061040391906110fa565b9050818111610412575f61041c565b61041c82826110cd565b92508383101561044e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104795761047961046860208c018c611097565b5f546001600160a01b031683610748565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104b160208d018d611097565b6104c160408e0160208f01611097565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105155750600254600114155b1561053357604051630d84beff60e31b815260040160405180910390fd5b5f806105418385018561132a565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae91906110fa565b9050825f5b8351811015610610576105e08482815181106105d1576105d16110e6565b6020026020010151868561082d565b92508381815181106105f4576105f46110e6565b60209081029190910101516040015194508491506001016105b3565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610655573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067991906110fa565b9050878110156106a65760405163ba0e3cc360e01b81526004810182905260248101899052604401610445565b6001546106be9083906001600160a01b03168a610d10565b5050505050505050565b6003546001600160a01b0316331415806106eb57506003546001600160a01b0316155b806106f95750600254600114155b1561071757604051630d84beff60e31b815260040160405180910390fd5b5f8085136107255783610727565b845b600454909150610741906001600160a01b03163383610748565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107a39190611425565b5f604051808303815f865af19150503d805f81146107dc576040519150601f19603f3d011682016040523d82523d5f602084013e6107e1565b606091505b509150915081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b155b1561074157604051631fa04fcd60e11b815260040160405180910390fd5b5f8115806108505750826001600160a01b031684604001516001600160a01b0316145b1561086e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108da91906110fa565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a16578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb08308387816109615773fffd8963efd1fc6a506488495d951d5263988d25610968565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f3919061129a565b5050600380546001600160a01b0319908116909155600480549091169055610c90565b856020015160ff16600103610a9f5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a74573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9891906110fa565b9250610bf8565b856020015160ff16600203610ae6578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a59565b856020015160ff16600303610bdf575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b5a9190611475565b50915091505f8084610b7f57826001600160701b0316846001600160701b0316610b94565b836001600160701b0316836001600160701b03165b90925090505f610ba6896103e56114c1565b905080610bb5846103e86114c1565b610bbf91906114d8565b610bc983836114c1565b610bd391906114eb565b97505050505050610bf8565b60405163c4c321d160e01b815260040160405180910390fd5b610c0685875f015186610748565b5f8082610c1457845f610c17565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c77575f80fd5b505af1158015610c89573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cd8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfc91906110fa565b610d0691906110cd565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d6991611425565b5f604051808303815f865af19150503d805f8114610da2576040519150601f19603f3d011682016040523d82523d5f602084013e610da7565b606091505b5091509150811580610dd55750805115801590610dd5575080806020019051810190610dd39190611440565b155b15610df357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e01575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e589190611425565b5f604051808303815f865af19150503d805f8114610e91576040519150601f19603f3d011682016040523d82523d5f602084013e610e96565b606091505b50909250905081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b6001600160a01b0381168114610ed7575f80fd5b50565b5f8060408385031215610eeb575f80fd5b8235610ef681610ec3565b946020939093013593505050565b5f805f805f805f878903610140811215610f1c575f80fd5b60a0811215610f29575f80fd5b5087965060a0880135610f3b81610ec3565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115610f66575f80fd5b818a0191508a601f830112610f79575f80fd5b813581811115610f87575f80fd5b8b6020606083028501011115610f9b575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f8083601f840112610fcb575f80fd5b50813567ffffffffffffffff811115610fe2575f80fd5b602083019150836020828501011115610ff9575f80fd5b9250929050565b5f805f60408486031215611012575f80fd5b83359250602084013567ffffffffffffffff81111561102f575f80fd5b61103b86828701610fbb565b9497909650939450505050565b5f805f806060858703121561105b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561107f575f80fd5b61108b87828801610fbb565b95989497509550505050565b5f602082840312156110a7575f80fd5b81356110b281610ec3565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110e0576110e06110b9565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561110a575f80fd5b5051919050565b803560ff81168114611121575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b8981101561119a57813561116181610ec3565b8516835260ff611172838601611111565b16848401528682013561118481610ec3565b851683880152918501919085019060010161114e565b50909a9950505050505050505050565b5f5b838110156111c45781810151838201526020016111ac565b50505f910152565b5f81518084526111e38160208601602086016111aa565b601f01601f19169290920160200192915050565b5f610120873561120681610ec3565b6001600160a01b03908116845260208901359061122282610ec3565b908116602085015260408901359061123982610ec3565b908116604085015260608901359061125082610ec3565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e08401528061010084015261128e818401856111cc565b98975050505050505050565b5f80604083850312156112ab575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156112f3576112f36112bc565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611322576113226112bc565b604052919050565b5f80604080848603121561133c575f80fd5b833561134781610ec3565b925060208481013567ffffffffffffffff80821115611364575f80fd5b818701915087601f830112611377575f80fd5b813581811115611389576113896112bc565b611397848260051b016112f9565b8181528481019250606091820284018501918a8311156113b5575f80fd5b938501935b828510156114145780858c0312156113d0575f80fd5b6113d86112d0565b85356113e381610ec3565b81526113f0868801611111565b878201528786013561140181610ec3565b81890152845293840193928501926113ba565b508096505050505050509250929050565b5f82516114368184602087016111aa565b9190910192915050565b5f60208284031215611450575f80fd5b815180151581146110b2575f80fd5b80516001600160701b0381168114611121575f80fd5b5f805f60608486031215611487575f80fd5b6114908461145f565b925061149e6020850161145f565b9150604084015163ffffffff811681146114b6575f80fd5b809150509250925092565b80820281158282048414176110e0576110e06110b9565b808201808211156110e0576110e06110b9565b5f8261150557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220900aea9ad1a7b686b2de1b7bf6e9dcf2c67f5b38680bb0adda9f65a1a2b0b9ac64736f6c63430008180033"
