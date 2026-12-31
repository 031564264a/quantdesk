"""fb_auction_comet_multi：Compound v3（Comet）が引き取った担保の割引売りを、6 チェーンで見て、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-comet-buycollateral-crash-day.md）：
  0xf000042d2b48921c234f15d167e7874f594f303e（Optimism・Arbitrum・Polygon で同じ番地。Comet.buyCollateral で買い、同じ取引で売る）
    取引 0x8b1d76797711b31942e9b3b56b62f8c1d00f2c89e7ad1f5a0f435ed46781aca7（Optimism、4,719 USDT で wstETH を買い +0.0735 WETH。引き取りから 1,351 ブロック＝約 45 分 後）
    取引 0xa5d2b2076b3b3abd6d21f5326f9011914cf27954980ae2c37a9599eb7df13139（Arbitrum、31,999 USDT、+0.624 WETH。引き取りから 1,911 ブロック 後）
前の単位 auction_paper_comet は、静かな日の 1,819 回で機会 0 として止めたもの。引き取りは値下がりの日にまとまって出る（12-05 の約 10 時間に 4 チェーンで買い取り 1,198 件）。

しくみ：割れた口座は absorb で Comet に引き取られ、担保は Comet の在庫になる。準備金が目標より少ない間、誰でも buyCollateral で割引の値段で買える。
やること（1 回）：チェーンごとに在庫を 1 回のまとめ読みで見る → 在庫があれば CometBuyer.buy(...)（live/Contract.sol：Aave v3 のフラッシュローン → 買う → 売る → 返す）を
  道 × 額でまとめて試す → 送る係が見込む費用が 1 回の上限に収まるものから、いちばん残るものを選ぶ（12-23 P174）→ ガス後プラスなら依頼（intents）を出す → 在庫が減ったら、他人の買い取りと見比べて won_race / lost_race を数える。
自分では引き取り（absorb）を起こさない（引き取りと同じ取引で買う速さ勝負には入らない）。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。

本番の回し方（12-30。契約が置いてあり、runner が RUNNER_CTX を置いている時だけ。無ければ今までどおり 6 チェーンを 1 回ずつ見て終わる）：
  1 回の中で LOOP_SEC 秒の間、チェーンごとの間隔（LOOK）で在庫を見続け、依頼が出たらほかのチェーンを待たずにすぐ返す。終わっていないチェーンの答えは次の回で受け取る。
  前の回に良かった道を覚えておき、次からは往復 1 回で全部の額を試す。黒字でない在庫は、いちばん小さい額 1 つだけで見張る（売り場の値段が戻った瞬間に気づくため）。
  額は「いまの利益 ＋ 残りを次に買う分の見込み」が最大のもの（1 回で全部買うと売り場の値段が崩れる）。ガスは送る財布の残高にも収める。
  12-31：Arbitrum では、公式の配信で引き取りが並んだのが見えたら、間隔を待たずにすぐ見に行く（FEED_ON。配信が無ければ間隔どおり）。
"""
import json
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30          # 契約が無いとき（試算だけ）の間隔。契約があれば runner が続けて呼び、見る間隔は LOOK が決める
NO_COOL = True             # runner の側では間を空けない（チェーンごとの間隔は LOOK）
ENABLED = True
NAME = "fb_auction_comet_multi"
RELAY = "http://127.0.0.1:8545/paper/"
EARNERS = ("0xf000042d2b48921c234f15d167e7874f594f303e",)

ZERO = "0x" + "0" * 40
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
UNI = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
PANCAKE = "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865"
# comets：base が換金できるお金（USDC・USDT・WETH）のものだけ。native_src：native の値段を読む (Comet, 資産)
# v3＝getPool(a,b,uint24)、cl＝getPool(a,b,int24)、alg＝poolByPair(a,b)。pools：相手の受領書にあった売り場 (番地, 種類, 渡すもの, 受け取るもの)
CHAINS = {
    "optimism": {
        "comets": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x995e394b8b2437ac8ce61ee0bc610d617962b214", "0xe36a30d249f7761327fd973001a32010b521b6fd"),
        "lender": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "weth": "0x4200000000000000000000000000000000000006",
        "usdc": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
        "native_src": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x4200000000000000000000000000000000000006"),
        "v3": (UNI, "0x9c6522117e2ed1fe5bdb72bb0ed5e3f2bde7dbe0"), "cl": ("0xcc0bddb707055e04e497ab22a59c2af4391cd12f", "0xfeab42d90055db3a0616249f76b6002d72266778"), "alg": (),
        "pools": (("0xb90b9b1f91a01ea22a182cd84c1e22222e39b415", 5, "0x1f32b1c2345538c0c6f582fcb022739c4a194ebb", "0x4200000000000000000000000000000000000006"),),
        "l1_usd": 0.01, "min_usd": 5.0},
    "arbitrum": {
        "comets": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0xa5edbdd9646f8dff606d7448e414884c7d905dca",
                   "0x6f7d514bbd4aff3bcd1140b7344b32f063dee486", "0xd98be00b5d27fc98112bde293e487f8d4ca57d07"),
        "lender": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "weth": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
        "usdc": "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
        "native_src": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"),
        "v3": (UNI, PANCAKE), "cl": ("0x88a60ee77392577c355c0acb2a8d476d5a4ec03a",), "alg": ("0x1a3c9b1d2f0529d97f2afc5136cc23e58f1fd35b",),
        "pools": (("0x6eb2dc694eb516b16dc9fbc678c60052bbdd7d80", 5, "0x5979d7b546e38e414f7e9822514be443a4800529", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"),),
        "l1_usd": 0.0, "min_usd": 5.0,
        "l1_number": True},
    "base": {
        "comets": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x46e6b214b524310239732d51387075e0e70970bf"),
        "lender": "0xa238dd80c259a72e81d7e4664a9801593f98d1c5", "weth": "0x4200000000000000000000000000000000000006",
        "usdc": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
        "native_src": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x4200000000000000000000000000000000000006"),
        "v3": ("0x33128a8fc17869897dce68ed026d694621f6fdfd", PANCAKE), "cl": ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", "0x9cb220581b91b0c83223012fe69688b92ad07a76"), "alg": (),
        "pools": (("0x11c1fbd4b3de66bc0565779b35171a6cf3e71f59", 7, "0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22", "0x4200000000000000000000000000000000000006"),
                  ("0xfac15a759d0f887bc7f5ab874491258cf6ec8ace", 5, "0x236aa50979d5f3de3bd1eeb40e81137f22ab794b", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf")),
        "l1_usd": 0.01, "min_usd": 5.0},
    "polygon": {
        "comets": ("0xf25212e676d1f7f89cd72ffee66158f541246445", "0xaeb318360f27748acb200ce616e389a6c9409a07"),
        "lender": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "weth": "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619",
        "usdc": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
        "native_src": ("0xaeb318360f27748acb200ce616e389a6c9409a07", "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"),
        "v3": (UNI, "0x917933899c6a5f8e37f31e19f92cdbff7e8ff0e2", "0x91e1b99072f238352f59e58de875691e20dc19c1"), "cl": (), "alg": ("0x411b0facc3489691f28ad58c47006af5e3ab3a28",), "pools": (), "l1_usd": 0.0, "min_usd": 5.0},
    "ethereum": {
        "comets": ("0xc3d688b66703497daa19211eedff47f25384cdc3", "0xa17581a9e3356d9a858b789d68b4d866e593ae94", "0x3afdc9bca9213a35503b077a6072f3d0d5ab0840"),
        "lender": "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2", "weth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
        "usdc": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
        "native_src": ("0xc3d688b66703497daa19211eedff47f25384cdc3", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"),
        "v3": (UNI, PANCAKE), "cl": (), "alg": (), "pools": (), "l1_usd": 0.0, "min_usd": 100.0},
    # 12-23：12-05 の買い取り 3 件（0xa571bb54…・0x0b7a2547…）は全部小さい（合わせて 約 27 ドル）。相手の売り場 0x586733…・0x903753… は PancakeSwap の工場から見つかる
    "linea": {
        "comets": ("0x8d38a3d6b3c3b7d96d6536da7eef94a9d7dbc991",),
        "lender": "0xc47b8c00b0f69a36fa203ffeac0334874574a8ac", "weth": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
        "usdc": "0x176211869ca2b568f2a7d4ee941e073a821ee1ff",
        "native_src": ("0x8d38a3d6b3c3b7d96d6536da7eef94a9d7dbc991", "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"),
        "v3": ("0x31fafd4889fa1269f7a13a66ee0fb458f27d72a9", PANCAKE), "cl": ("0xae334f70a7fc44fcc2df9e6a37bc032497cf80f1",), "alg": (), "pools": (), "l1_usd": 0.0, "min_usd": 5.0},
}
# 12-31 Base（bots/fb_sweep_comet）、2027-01-01 Arbitrum（bots/fb_sweep_comet_arb）：着いた時の値段と在庫から買う量を決める新しい契約の単位に移した。同じチェーンで両方は送らない。
# 戻すときは、そのチェーンをこの行から消し、移した先を live/only_units.txt から外す（契約は置いたままなので、そのまま動く）
MOVED = {c: CHAINS.pop(c) for c in ("base", "arbitrum")}
V3_FEES = (100, 500, 2500, 3000, 10000)
CL_TICKS = (1, 10, 50, 100, 200)

DRY_ADDR = "0x00000000000000000000000000000000000fc0e7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
MARKET_TTL, ROUTES_TTL = 6 * 3600, 6 * 3600
WARM_SEC = 20                                   # 静かな間に、1 チェーンにつきこの秒数ごとに 1 組ずつ道を調べておく（在庫が出てから探すと最初の数秒を失う）
MAX_ROUTES, TOP_ROUTES = 20, 4
FRACS = ((1, 1), (4, 5), (1, 2), (1, 5), (1, 20))      # 在庫のうち買う割合
ABS_USD = (300.0, 1000.0, 3000.0, 10000.0, 15000.0, 20000.0, 25000.0, 30000.0, 40000.0, 50000.0, 70000.0, 100000.0, 150000.0, 200000.0, 300000.0, 400000.0, 500000.0)      # 割合のほかに試す額（ドル）。売り場が浅いときは小さい額だけ黒字になる
NO_PROFIT = 2 ** 255                            # 届かない最低利益（まとめて試すとき）
PROBE_BATCH, PROBE_GAS, SIM_GAS = 8, 30_000_000, 8_000_000
PROBE_AT_ONCE = 8                               # 同時に聞くまとまりの数（12-30：3 → 8。往復の回数を減らす）
GAS_FALLBACK = 1_200_000
# 送る係（live/ai_live.py の execute・fees・fit_fee）が 1 回の費用をどう見込むか。値は live/limits.yaml の写し（12-23）。上げ下げはここではしない
TX_LIMIT_USD = 5.0                              # x_per_tx_usd（12-23 オーナー許可で 2 → 5、P174）。これを超える見込みの取引は送られない
TX_ROOM = 0.999                                 # 送る係が上限に掛ける余り
# live/limits.yaml の max_gas_gwei の写し。無いチェーンは価格の上限なし。12-24：表が 12-22〜23 に上がったのに古いままだった（ethereum 0.7・arbitrum 3・base 0.85・polygon 500・optimism 0.5）
GAS_CAP_GWEI = {"ethereum": 2.0, "arbitrum": 5.0, "base": 2.0, "polygon": 3000.0, "optimism": 2.0}
FEE_HEADROOM = 1.15                             # 見てから送るまでに基本料金が上がる分（12-05 の Arbitrum は 1 秒で 約 7%、送るまで 0.6〜3.4 秒）
ONE_GAS, MAX_GAS_ASKS = 1_600_000, 16           # このガスまで払えるなら、いちばん良い 1 つだけ見積もる。払えないときに 1 度に見積もる候補の数
MAX_LOTS = 3                                    # 1 回に 1 チェーンで試算する在庫の数（大きい順）
STEP_BUDGET_SEC = 24
SLOW_SEC = 3                                    # これより長くかかって、しかも読めなかったチェーンは、REST_SEC 休ませる。読めたなら遅くても休ませない（在庫を見落とす）（12-23 14:20：Polygon の「枠が無い」の返事が約 20 秒かかり、1 回が 20.3 秒だった）
REST_SEC = 30                                   # 返事をしないチェーンは、この秒数だけ休ませる（1 つの遅いチェーンが、ほかの依頼を待たせない）
INTENT_REPEAT_SEC = 45                          # 同じ在庫がまだ黒字なら、この秒数ごとに依頼を出し直す（本番の回し方では REPEAT）
MAX_INTENTS = 3
RACE_BLOCKS = 5000                              # 在庫が減ったときに買い取りのログを見る幅の上限

# 12-30 オーナー指示「利益が最大化する方法をお願いします。これ以上インフラにお金はかけられません」：急落の日の数秒の窓に間に合わせる（前後の数字は notes/2026-12-30-2330-comet-discount.md）
SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"      # 送る財布の公開アドレス。ガスの残高を読むだけ（鍵は持たない）
LOOP_SEC = 3.0                                  # 本番の 1 回の長さ。依頼が出たらその場で返す
LOOK = {"arbitrum": (0.3, 2.5), "base": (0.5, 3.0), "optimism": (0.7, 3.0)}      # 在庫を見る間隔の秒数（警報の間, 静かな時）
SHAKE, SHAKE_SEC = 0.006, 600.0                 # 自分が読んだ native・WETH の値段が、この秒数の間にこの割合以上動いたら、runner の警報を待たずに「警報の間」の間隔で見る
SEEN = {}                                       # チェーン → [(時刻, 値段)]（5 秒に 1 つ）
LOOK_SLOW = (10.0, 30.0)                        # 上に無いチェーン（Ethereum は 1 回の上限、Linea・Polygon は額が小さく、急いでも取れる見込みが無い）
NO_SEND = {"polygon"}                           # 見るだけで依頼は出さないチェーン。Polygon の POL は清算の本番 bot（liq_flash_l2）の分で、ここの割引買いは、12-05 に読めた点では最大 +1.3 ドル
AGAIN_SEC = 0.15                                # 黒字の在庫がある間の、次に見るまでの秒数（送る係が 1 本出すのに 0.4 秒以上かかる）
REPEAT = ((60, 1.0), (600, 3.0), (1e18, 30.0))  # 最後に在庫が動いてからの秒数 → 依頼を出し直す間隔。送る係は 1 本ずつ、直前に同じ取引を試してから送る
DULL_FIRST, DULL_BIG, DULL_MAX = 0.5, 1.0, 30.0      # 黒字でない在庫を次に試すまで：0.5 秒から倍々に。大きい在庫（BIG_USD 以上）は警報の間 1 秒まで、ほかは 30 秒まで
BIG_USD = 5000.0
FULL_SEC = 10.0                                 # 良かった道を覚えていても、この秒数ごとに全部の道を見直す
KEEP_SHARE = 0.6                                # 1 回で買い切らずに残した分を、次に自分が買える見込み
# だれかが買った直後（MOVED_SEC 以内）の在庫は、届くまでの約 1 秒にさらに減る。在庫のうちこの割合以上を買う額 → 届いた時にまだ足りている見込み。
# 1 年分のログ（2025-12-30〜2026-12-30、1,000 ドル以上の在庫）の実測：Arbitrum は 1 秒後、Optimism は次のブロック。引き取りの直後は全部残るか全部消えるかなので、額では変わらない
MOVED_SEC = 3.0
STAY = {"arbitrum": ((0.9, 0.75), (0.7, 0.91), (0.45, 0.94), (0.0, 0.96)), "optimism": ((0.9, 0.58), (0.7, 0.75), (0.45, 0.87), (0.0, 0.90))}
ALL_PART = 0.985                                # 本番で「在庫の全部」とみなす割合。届くまでに担保の値段が下がると、同じ額で買える量が在庫を超えて取り消しになる
QUICK_GAS = 4_000_000                           # ガス代がこの量でも上限に収まるほど安い時は、見積もりと確認の往復を省く（送る係が直前に同じ取引を試す）
GAS_KEEP_SEC = 5.0                              # ガスの見積もりを使い回す秒数（同じ道・同じ額だけ）
FEE_KEEP_SEC = 1.0

SESSION = requests.Session()
SESSION.mount(RELAY, requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=48))
HOLD, HOLD_SEC = 0.25, 10.0                     # 黒字と分かっている在庫が動いてから HOLD_SEC の間は、その HOLD 倍より小さい在庫を試さない
BOOK_SEC = 3.0                                  # 在庫が動いていなければ、この秒数の間に出した依頼は、ほかの在庫の依頼と一緒にもう一度渡す
BOOK = {}                                       # 在庫 → (出した時刻, その時の在庫, 依頼)
JOBS, NEXT, ROWS, GASES, FEES = {}, {}, {}, {}, {}      # 本番の回し方だけが使う：走っている仕事・次に見る時刻・最後の成績の行・ガスの見積もり・ガスの値段（チェーンごと）
POOL = ThreadPoolExecutor(len(CHAINS))


# 12-31：Arbitrum では、公式の配信（中継の qd_feed。もう順番の決まった取引だけが流れてくる）で引き取り（absorb）が並んだのが見えたら、LOOK の間隔を待たずに在庫を見に行く
# （前後の数字と戻し方は notes/2026-12-31-1330-arb-fast-path.md）。配信が使えない時は、今までと同じ動きのまま
FEED_ON = frozenset({"arbitrum"})               # 空にすると、前の形（決まった間隔だけ）に戻る
FEED_WAIT_MS = 2500                             # 「並んだら知らせて」と中継に頼んで待つ長さ
WAKE_LOOKS, WAKE_SEC, WAKE_GAP = 16, 2.0, 0.01  # 起きた後、その取引のブロックの状態が読めるまで見直す回数と秒数の上限・見直す間の秒数
WAKE_MAX = 120                                  # 1 分に起きる回数の上限（番地が出てくるだけの関係の無い取引が続いても、読み取りを使い切らない）。12-05 のいちばん混んだ 1 分は、引き取りと他人の買いで 122 件
AT_TRIES, AT_GAP = 4, 0.03                      # 起きた時の試算で、まだそのブロックを持たない口に当たったら聞き直す回数・間の秒数
FEED, WAKE = {}, {}                             # 配信への問い合わせの控え・起きている間の目印（どちらもチェーンごと）
FEED_POOL = ThreadPoolExecutor(1)
FEE_READS = frozenset({"eth_gasPrice", "eth_getBlockByNumber", "eth_maxPriorityFeePerGas", "eth_getBalance"})      # 計画の中で待つ、在庫と試算のほかの読み取り


clock = time.time


def live_ctx():
    """runner が置く読み取り専用の知らせ（警報など）。契約が置いてある単位だけにある。無ければ None＝試算だけの回し方。"""
    return globals().get("RUNNER_CTX")


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


HOP = "(address,uint8,address)[]"
S_BUY = sel("buy(address,address,uint256," + HOP + ",uint256)")
S_NEP, S_SHORT = sel("NotEnoughProfit(uint256,uint256)"), sel("SwapShort(uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_BLOCK = sel("getBlockNumber()")
S_BASE, S_SCALE, S_NUM, S_INFO = sel("baseToken()"), sel("baseScale()"), sel("numAssets()"), sel("getAssetInfo(uint8)")
S_STOCK, S_QUOTE, S_PRICE = sel("getCollateralReserves(address)"), sel("quoteCollateral(address,uint256)"), sel("getPrice(address)")
S_BALANCE = sel("balanceOf(address)")
ARBSYS, S_ARBBLOCK = "0x0000000000000000000000000000000000000064", sel("arbBlockNumber()")
S_ABSORB = sel("absorb(address,address[])")
S_V3POOL, S_CLPOOL, S_ALGPOOL = sel("getPool(address,address,uint24)"), sel("getPool(address,address,int24)"), sel("poolByPair(address,address)")
T_BUY = "0x" + kec(b"BuyCollateral(address,address,uint256,uint256)").hex()
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("Unsold(address,uint256)").hex(): ("sim_revert_swap", "Unsold"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NotForSale()").hex(): ("sim_revert_protocol", "NotForSale"),
    "0x" + sel("InsufficientReserves()").hex(): ("sim_revert_protocol", "InsufficientReserves"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
}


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


HDR = {"X-QD-Caller": NAME, "X-QD-Fresh": "1"}      # 12-30：中継が 2 秒使い回す答えではなく、いつも新しい答えを読む


def rpc(chain, method, params, timeout=5):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    hdr = {**HDR, "X-QD-Fast": "1"} if chain in FEED_ON and method in FEE_READS else HDR      # 12-31：ガスの値段などの読み取りも、在庫と同じく速い口から（中継の HURRY_CHAINS）
    try:
        r = SESSION.post(RELAY + chain, json=body, headers=hdr, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY + chain, json=body, headers=hdr, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(chain, to, data, frm=None, override=None, block="latest", gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if gas:
        tx["gas"] = hex(gas)
    if frm:
        tx["from"] = frm
    # まとめて試すとき（ガスの上限つき）だけ長く待つ
    return bytes.fromhex(rpc(chain, "eth_call", [tx, block] + ([override] if override else []), timeout=12 if gas else 5)[2:])


def multicall(chain, calls, block="latest"):
    out = []
    for i in range(0, len(calls), 120):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + 120]]
        out += list(decode(["(bool,bytes)[]"], call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block))[0])
    return out


def words(*a):
    return b"".join(encode(["address" if isinstance(x, str) else "uint256"], [x]) for x in a)


def word_addr(b, i=0):
    return "0x" + bytes(b)[32 * i + 12:32 * i + 32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def good(x):
    return x[0] and len(x[1]) >= 32


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


# ---------- 市場・在庫 ----------

def load_market(state, chain, now):
    """Comet ごとの base と、売り物になりうる資産（値段の窓口つき）を読む。"""
    m = state.setdefault("market", {}).get(chain)
    if m and now - m["t"] < MARKET_TTL:
        return m
    comets, calls = CHAINS[chain]["comets"], []
    for c in comets:
        calls += [(c, S_BASE), (c, S_SCALE), (c, S_NUM)]
    head = multicall(chain, calls)
    if not all(good(x) for x in head):
        raise ValueError("market_config_bad")
    out, todo = {}, []
    for k, c in enumerate(comets):
        out[c] = {"base": word_addr(head[3 * k][1]), "scale": word_int(head[3 * k + 1][1]), "assets": {}}
        todo += [(c, i) for i in range(min(word_int(head[3 * k + 2][1]), 30))]
    for (c, _), x in zip(todo, multicall(chain, [(c, S_INFO + words(i)) for c, i in todo])):
        if x[0] and len(x[1]) >= 128:                    # (番号, 資産, 値段の窓口, 桁, …)
            out[c]["assets"][word_addr(x[1], 1)] = {"feed": word_addr(x[1], 2), "scale": word_int(x[1], 3)}
    src, tok = CHAINS[chain]["native_src"]
    if tok not in out[src]["assets"]:
        raise ValueError("market_config_bad")
    m = {"t": now, "comets": out}
    state["market"][chain] = m
    return m


def quote_unit(chain, v):
    """値段を聞くときの base の量と、そのドル（WETH 建ては None＝WETH の値段）。"""
    return (v["scale"], None) if v["base"] == CHAINS[chain]["weth"] else (v["scale"] * 1000, 1000.0)


def read_stock(chain, m, block="latest"):
    """→ (ブロック, native のドル, WETH のドル, {"comet|資産": 在庫}, {"comet|資産": 値段の答え}, {在庫が読めなかった "comet|資産"})。1 回のまとめ読み。"""
    src, tok = CHAINS[chain]["native_src"]
    keys = [(c, a) for c, v in m["comets"].items() for a in v["assets"]]
    # WETH の値段：その資産を持つ Comet のうち、ドル建て（base が WETH でない）ものから読む
    weth = CHAINS[chain]["weth"]
    wsrc = next((c for c, v in m["comets"].items() if v["base"] != weth and weth in v["assets"]), None)
    # Arbitrum は契約の中の block.number が Ethereum の番号になる（12-23 に 26,690,938 と返った）ので、Arbitrum の番号を返す窓口に聞く
    calls = [(ARBSYS, S_ARBBLOCK) if CHAINS[chain].get("l1_number") else (MULTICALL3, S_BLOCK), (src, S_PRICE + words(m["comets"][src]["assets"][tok]["feed"]))]
    calls.append((wsrc, S_PRICE + words(m["comets"][wsrc]["assets"][weth]["feed"])) if wsrc else calls[1])
    r = multicall(chain, calls + [(c, S_STOCK + words(a)) for c, a in keys]
                  + [(c, S_QUOTE + words(a, quote_unit(chain, m["comets"][c])[0])) for c, a in keys], block)
    if not all(good(x) for x in r[:3]):
        raise RpcError({"message": "stock unreadable"})
    return (word_int(r[0][1]), word_int(r[1][1]) / 1e8, word_int(r[2][1]) / 1e8,
            {f"{c}|{a}": word_int(x[1]) for (c, a), x in zip(keys, r[3:]) if good(x) and word_int(x[1]) > 0},
            {f"{c}|{a}": word_int(x[1]) for (c, a), x in zip(keys, r[3 + len(keys):]) if good(x)},
            {f"{c}|{a}" for (c, a), x in zip(keys, r[3:]) if not good(x)})


def lots_of(chain, m, stock, weth_usd, quotes):
    """在庫を base の額とドルにする（Comet が今つける割引の値段で割る）。大きい順。"""
    out, part = [], ALL_PART if live_ctx() else 0.9999
    for k, have in stock.items():
        c, a = k.split("|")
        v, q = m["comets"][c], quotes.get(k, 0)
        if q:
            unit, usd = quote_unit(chain, v)
            n = have / q
            out.append({"key": k, "comet": c, "asset": a, "base": v["base"], "scale": v["scale"], "stock": have,
                        "need": int(unit * n * part), "usd": (usd or weth_usd) * n, "base_usd": 1.0 if usd else weth_usd})
    return sorted(out, key=lambda x: -x["usd"])


# ---------- 道 ----------

def direct_pools(chain, a, b):
    """a → b の直のプール [(pool, 種類)]。b の残高が多い順。相手が使ったものは必ず入れる。"""
    cfg, qs = CHAINS[chain], []
    fixed = [(p, k) for p, k, x, y in cfg["pools"] if (x, y) == (a, b)]
    for f in cfg["v3"]:
        qs += [(f, S_V3POOL + words(a, b, x)) for x in V3_FEES]
    for f in cfg["cl"]:
        qs += [(f, S_CLPOOL + words(a, b, x)) for x in CL_TICKS]
    qs += [(f, S_ALGPOOL + words(a, b)) for f in cfg["alg"]]
    out, seen = [], {p for p, _ in fixed}
    for x in multicall(chain, qs):
        p = word_addr(x[1]) if good(x) else ZERO
        if p != ZERO and p not in seen:
            seen.add(p)
            out.append((p, 0))
    if len(out) > 1:
        bal = [word_int(x[1]) if good(x) else 0 for x in multicall(chain, [(b, S_BALANCE + words(p)) for p, _ in out])]
        out = [pk for _, pk in sorted(zip(bal, out), key=lambda x: -x[0])]
    return fixed + out


def find_routes(chain, asset, base):
    """担保 → base の道。直、中継 1 つ（WETH・USDC）、3 段（→ WETH → USDC → base）。組ごとに深い方から 2 つずつ。"""
    cfg, seen = CHAINS[chain], {}
    weth, usdc = cfg["weth"], cfg["usdc"]

    def pools(a, b):
        if (a, b) not in seen:
            seen[a, b] = direct_pools(chain, a, b)
        return seen[a, b]

    routes = [[[p, k, base]] for p, k in pools(asset, base)[:3]]
    for p, k, x, y in cfg["pools"]:           # 相手の売り場が別の担保に替えるもの（Base の tBTC → cbBTC）は、そこから先へ
        if x == asset and y not in (weth, usdc, base):
            routes += [[[p, k, y], [*q, base]] for q in pools(y, base)[:3]]
            routes += [[[p, k, y], [*q, weth], [*r, base]] for q in pools(y, weth)[:2] for r in pools(weth, base)[:1] if base != weth]
    for mid in (weth, usdc):
        if mid not in (asset, base):
            routes += [[[*x, mid], [*y, base]] for x in pools(asset, mid)[:3] for y in pools(mid, base)[:2]]
    if asset != weth and asset != usdc and base not in (weth, usdc):
        routes += [[[*x, weth], [*y, usdc], [*z, base]] for x in pools(asset, weth)[:2] for y in pools(weth, usdc)[:1] for z in pools(usdc, base)[:2]]
    return routes[:MAX_ROUTES]


def routes_for(state, chain, lot, now):
    key = f"{chain}|{lot['asset']}|{lot['base']}"
    c = state.setdefault("routes", {}).get(key)
    if c and (c["r"] or now - c["t"] < 600):    # 古くても、在庫があるときは調べ直さずに使う（調べ直しは warm が静かな間にやる）
        return c["r"]
    r = find_routes(chain, lot["asset"], lot["base"])
    state["routes"][key] = {"t": now, "r": r}
    return r


def warm(state, chain, m, now):
    """静かな間に、まだ調べていない（か、いちばん古い）組の道を 1 つ調べる。→ (調べた組, 全部の組)"""
    rs = state.setdefault("routes", {})
    keys = list(dict.fromkeys(f"{chain}|{a}|{v['base']}" for v in m["comets"].values() for a in v["assets"]))
    old = min(keys, key=lambda k: rs.get(k, {}).get("t", 0), default=None)
    t = state.setdefault("warm_t", {})
    if old and now - rs.get(old, {}).get("t", 0) >= ROUTES_TTL and now - t.get(chain, 0) >= WARM_SEC:
        t[chain] = now
        _, a, b = old.split("|")
        r = find_routes(chain, a, b)
        rs[old] = {"t": now, "r": r or rs.get(old, {}).get("r", [])}
    return sum(k in rs for k in keys), len(keys)


# ---------- 試算 ----------

def dry_override(chain, owner=None):
    """未デプロイの契約を仮のアドレスに置く state override（owner・lender・weth は slot 0〜2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    vals = (owner or DRY_OWNER, CHAINS[chain]["lender"], CHAINS[chain]["weth"])
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate(vals)}}}


def buy_data(lot, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。"""
    return S_BUY + encode(["address", "address", "uint256", HOP, "uint256"], [lot["comet"], lot["asset"], amount, [tuple(h) for h in route], min_profit])


def amounts_of(lot):
    xs = {lot["need"] * n // d for n, d in FRACS} | {int(x / lot["base_usd"] * lot["scale"]) for x in ABS_USD if x < lot["usd"]}
    return sorted((x for x in xs if x > 0), reverse=True)


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit。試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    if p_usd <= 0:
        return max(1, profit)
    return max(1, min(profit, max(profit // 2, int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1)))


def try_at(chain, head, calls, **k):
    """calls を 1 回の読み取りにまとめて試す。→ [(通ったか, 中身)…]。
    head（配信で起きて在庫を見た時のブロック）があれば、答えた口の番号も一緒に聞き、まだそのブロックを持たない口に当たったら聞き直す（在庫が無いと答えるので、取れるものを見送ってしまう）。"""
    ask = ([(ARBSYS, S_ARBBLOCK)] if head else []) + calls
    for left in range(AT_TRIES if head else 0, -1, -1):
        r = decode(["(bool,bytes)[]"], call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, ask]), **k))[0]
        if not head:
            return r
        if not good(r[0]) or word_int(r[0][1]) >= head:
            return r[1:]
        if left:
            time.sleep(AT_GAP)
    raise RpcError({"message": "state lag"})      # どの口も、まだそのブロックを持たない：黒字でないのではなく、通信の失敗として扱う（すぐ見直す）


def probe(chain, lot, jobs, reverts, block="latest", deadline=None, near=None):
    """(道, 額) をまとめて試す。届かない最低利益を渡すので、どれも取り消され（互いに影響しない）、取り消しの中身から実際の利益が分かる。
    owner の欄だけ、読み取りの中で Multicall3 に置き換える。→ [{route, amount, profit}]。near には、返せなかった道の (返せた割合, 道, 額) を足す。"""
    out, override = [], dry_override(chain, MULTICALL3)

    def part(js):
        if deadline and clock() > deadline:       # ガス切れの分割で持ち時間を使い切らない
            reverts.append(("budget_cut", "budget_cut"))
            return
        calls = [(DRY_ADDR, buy_data(lot, x, rt, NO_PROFIT)) for rt, x in js]
        try:
            res = try_at(chain, lot.get("head", 0), calls, override=override, block=block, gas=PROBE_GAS)
        except RpcError as e:
            if len(js) > 1 and ("gas" in str(e).lower() or "timeout" in str(e).lower()):       # 重すぎる → 半分に割る
                part(js[:len(js) // 2])
                part(js[len(js) // 2:])
                return
            reverts.append(classify_revert(e))
            return
        for (rt, x), (_, r) in zip(js, res):
            if bytes(r[:4]) == S_NEP and len(r) >= 68:
                out.append({"route": rt, "amount": x, "profit": word_int(r[4:])})
            else:
                if near is not None and bytes(r[:4]) == S_SHORT and len(r) >= 68 and word_int(r[4:], 1):
                    near.append((word_int(r[4:]) / word_int(r[4:], 1), rt, x))
                reverts.append(classify_revert(RpcError({"message": "execution reverted", "data": "0x" + bytes(r).hex()})))

    with ThreadPoolExecutor(PROBE_AT_ONCE) as ex:       # まとまりどうしは関係ないので同時に聞く
        list(ex.map(part, [jobs[i:i + PROBE_BATCH] for i in range(0, len(jobs), PROBE_BATCH)]))
    return out


def send_cost(gas, fee, px):
    """送る係が見込む 1 回の費用（ドル）。gas は見積もり、fee は (基本料金, チップ, ガス価格の上限か None)（wei）。live/ai_live.py と同じ式：
    ガスは 1.2 倍。1 ガスの値段は 基本料金 × 2 + チップ。上限の額に入らなければ、基本料金 × 1.125 + チップ まで下げてよい。"""
    base, tip, cap = fee[:3]
    gas, cap = int(gas * 1.2), base * 2 + tip if cap is None else cap
    top_fee, tip = min(base * 2 + tip, cap), min(tip, cap)
    if top_fee < cap:                               # 上限の表に無いチェーンは、送る係も下げない（基本料金の 2 倍のまま）
        room = int(TX_LIMIT_USD * TX_ROOM / px * 1e18 / gas)
        if room >= (top_fee - tip) * 9 // 16 + tip:
            top_fee = min(top_fee, room)
    return gas * top_fee / 1e18 * px


def fits(gas, fee, px, headroom=FEE_HEADROOM):
    """基本料金が headroom 倍に上がっても、送る係の見込みが 1 回の上限に収まるか。fee の 4 つ目（送る財布の残高、wei）があれば、残高にも収まるか。"""
    base, tip = int(fee[0] * headroom), fee[1]
    if len(fee) > 3 and fee[3] is not None and int(gas * 1.2) * (base * 9 // 8 + tip) > fee[3]:      # 送る係は 基本料金 × 1.125 ＋ チップ までしか下げない
        return False
    return send_cost(gas, (base, tip, fee[2]), px) <= TX_LIMIT_USD


def read_fee(chain):
    """→ (ガス価格, (基本料金, チップ, 上限, 送る財布の残高))。基本料金が読めなければ、ガス価格で代える。残高が読めなければ None。本番の回し方では FEE_KEEP_SEC だけ使い回す。"""
    t, v = FEES.get(chain, (0.0, None))
    if v and live_ctx() and clock() - t < FEE_KEEP_SEC:
        return v

    def ask(method, params):
        try:
            return rpc(chain, method, params)
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(3) as ex:
        blk, tip = ex.submit(ask, "eth_getBlockByNumber", ["latest", False]), ex.submit(ask, "eth_maxPriorityFeePerGas", [])
        bal = ex.submit(ask, "eth_getBalance", [SENDER, "latest"])
        price = int(rpc(chain, "eth_gasPrice", []), 16)
        blk, tip, bal = blk.result(), int(tip.result() or "0x0", 16), bal.result()
    cap = GAS_CAP_GWEI.get(chain)
    v = price, (int((blk or {}).get("baseFeePerGas") or hex(price), 16), tip, None if cap is None else int(cap * 1e9), int(bal, 16) if bal else None)
    FEES[chain] = (clock(), v)
    return v


def spread(xs, n):
    """順番を保ったまま、端から端まで n 個以内に間引く。"""
    return xs if len(xs) <= n else [xs[i * (len(xs) - 1) // (n - 1)] for i in range(n)]


def gas_known(chain, lot, g, block="latest"):
    """ガスの見積もり。同じ道・同じ額なら GAS_KEEP_SEC だけ使い回す（本番の回し方だけ。窓が開いている数秒に何度も聞かない）。"""
    k = (chain, lot["comet"], lot["asset"], g["amount"], json.dumps(g["route"]))
    t, v = GASES.get(k, (0.0, None))
    if v and clock() - t < GAS_KEEP_SEC:
        return v
    v = gas_of(chain, g["data"], block)
    if v[1] == "estimate":
        if len(GASES) > 1000:
            GASES.clear()
        GASES[k] = (clock(), v)
    return v


def choose(chain, lot, got, fee, px, block="latest", quick=False):
    """試した (道, 額) から出すものを決める。→ ({route, amount, profit, data, gas, over}, 確認の答え か None)
    送る係の見込みが 1 回の上限（と送る財布の残高）に収まるもののうち、「ガス代の後に残る額 ＋ 残した分を次に買えたときの見込み × KEEP_SHARE」がいちばん大きいもの。
    値上がりの余り（FEE_HEADROOM）まで見て無ければ、いまの基本料金で収まるもの。どれも収まらなければ、いちばん良いものに over を付ける（送る係が見送る見込み）。
    quick（本番の回し方）：確認の往復を省く（送る係が直前に同じ取引を試す）。ガス代がごく安ければ、見積もりの往復も省く。"""
    best = {}
    for g in sorted(got, key=lambda g: -g["profit"]):
        if g["profit"] > 0:
            best.setdefault((g["amount"], len(g["route"])), g)      # 段の数が違えばガスも違うので、額と段の数ごとに 1 つ
    cands = [{**g, "data": buy_data(lot, g["amount"], g["route"])} for g in best.values()]
    if not cands:
        return None, None
    one, p_usd = (fee[0] + fee[1]) / 1e18 * px, lambda g: g["profit"] / lot["scale"] * lot["base_usd"]
    table = STAY.get(chain, STAY["arbitrum"]) if lot.get("moved") else ((0.0, 1.0),)
    stay = lambda g: next(p for f, p in table if g["amount"] >= f * lot.get("need", 0) or not f)  # noqa: E731

    def later(g):      # 残した分を、次に買えたときの見込み
        rest = lot.get("need", 0) - g["amount"]
        return KEEP_SHARE * max([p_usd(h) - GAS_FALLBACK * one for h in cands if h["amount"] <= rest] + [0])
    for g in cands:
        g["later"] = later(g)
    cands.sort(key=lambda g: -stay(g) * (p_usd(g) + g["later"]))
    if quick and fits(QUICK_GAS, fee, px) and p_usd(cands[0]) > 5 * GAS_FALLBACK * one:
        cands[0].update({"gas": (GAS_FALLBACK, "skipped"), "over": False})
        return cands[0], cands[0]["profit"]
    usd = lambda g: stay(g) * (p_usd(g) + g["later"]) - g["gas"][0] * one  # noqa: E731
    with ThreadPoolExecutor(MAX_GAS_ASKS + 1) as ex:                # 本番と同じ取引の確認と、ガスの見積もりは同時に聞く（窓は数秒しか開かない）
        check = None if quick else ex.submit(confirm, chain, cands[0]["data"], block)

        def ask(xs):
            for g, gas in zip(xs, ex.map(lambda g: gas_known(chain, lot, g, block) if quick else gas_of(chain, g["data"], block), xs)):
                g["gas"] = gas

        def fit(room):
            return [g for g in cands if g.get("gas", (0, ""))[1] == "estimate" and fits(g["gas"][0], fee, px, room)]
        ask(cands[:1] if fits(ONE_GAS, fee, px) else spread(cands, MAX_GAS_ASKS))
        rest = [g for g in cands if "gas" not in g]
        if not fit(FEE_HEADROOM) and rest and cands[0]["gas"][1] == "estimate":
            ask(spread(rest, MAX_GAS_ASKS))
        ok = fit(FEE_HEADROOM) or fit(1)
        pick = max(ok, key=usd) if ok else cands[0]
        pick["over"] = not ok and pick["gas"][1] == "estimate"
        if quick:
            return pick, pick["profit"]
        return pick, check.result() if pick is cands[0] else confirm(chain, pick["data"], block)


def confirm(chain, data, block="latest"):
    """本番と同じ取引（最低利益 0）の試算。→ 利益か、読めなかった理由（RpcError）。"""
    try:
        return decode(["uint256"], call(chain, DRY_ADDR, data, frm=DRY_OWNER, override=dry_override(chain), block=block, gas=SIM_GAS))[0]
    except RpcError as e:
        return e


def firsts(amounts, usd):
    """道を比べるための額：まん中と、いちばん小さいもの。大きい在庫では、大きい方も（小さい額で良い道と、大きい額で良い道は違う）。"""
    n = len(amounts)
    return list(dict.fromkeys(([amounts[n // 4]] if usd >= 3e4 else []) + [amounts[n // 2], amounts[-1]]))


def best_routes(got, near):
    """試した中で良かった道を TOP_ROUTES 本まで。額ごとの 1 番、2 番…の順。黒字が 1 つも無ければ、いちばん惜しい道。"""
    by, out = {}, []
    for g in sorted(got, key=lambda g: -g["profit"]):
        by.setdefault(g["amount"], []).append(g["route"])
    rows = [by[x] for x in sorted(by, reverse=True)] or [[rt for _, rt, _ in sorted(near, key=lambda x: -x[0])]]
    for i in range(max(map(len, rows))):
        for r in rows:
            if i < len(r) and r[i] not in out:
                out.append(r[i])
    return out[:TOP_ROUTES]


def simulate(state, chain, lot, now, deadline, reverts, fee, px, block="latest", quick=False):
    """道を額ごとに比べ、送る係の上限に収まる中でいちばん良いものを選ぶ。fee は (ガス価格, (基本料金, チップ, 上限, 残高)) を返す関数（試している間に読み終わる）。
    前に良かった道を覚えていれば、往復 1 回で全部の額を試す。無ければ、全部の道を 2〜3 通りの額で比べてから、良い道だけ残りの額を試す。"""
    routes = routes_for(state, chain, lot, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    amounts, pair, near = amounts_of(lot), f"{chain}|{lot['asset']}|{lot['base']}", []
    old = state.setdefault("good", {}).get(pair) or {"t": 0, "r": [], "dull": True}
    good = [r for r in old["r"] if r in routes]
    full = not good or not 0 <= now - old["t"] < FULL_SEC
    if good and old["dull"] and not full:          # 前の回は黒字でなかった：いちばん小さい額だけで見張る（それが赤字なら、大きい額はもっと悪い）
        if not any(g["profit"] > 0 for g in probe(chain, lot, [(rt, amounts[-1]) for rt in good], reverts, block, deadline, near)):
            return None
    first, jobs = firsts(amounts, lot["usd"]), [] if good and old["dull"] and full else [(rt, x) for x in amounts for rt in good]
    if full:
        jobs += [(rt, x) for x in first for rt in routes if (rt, x) not in jobs]
    got = probe(chain, lot, jobs, reverts, block, deadline, near)
    if full:
        top = best_routes(got, near)
        rest = [(rt, x) for x in amounts for rt in top if (rt, x) not in jobs]
        if rest and got and clock() < deadline:       # どの道も返せなければ、残りの額は試さない
            got += probe(chain, lot, rest, reverts, block, deadline, near)
        old = {"t": now, "r": best_routes(got, near) or good}
    plus = any(g["profit"] > 0 for g in got)
    state["good"][pair] = {"t": old["t"], "r": old["r"], "dull": not plus}
    if not plus:
        return None
    pick, profit = choose(chain, lot, got, fee()[1], px, block, quick)
    if isinstance(profit, RpcError):
        reverts.append(classify_revert(profit))
        return None
    return {**pick, "profit": profit}


def gas_of(chain, data, block="latest"):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc(chain, "eth_estimateGas", [tx, block, dry_override(chain)]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


# ---------- 1 回 ----------

def judge_races(state, chain, gone, hi, res):
    """在庫が減った売り物（gone：{鍵: [数え始めるブロック, その時に開いていた機会 か None]}）を、買い取りのログと見比べる。
    先にガス後プラスの試算ができていた → won_race、できていなかった → lost_race。"""
    lo = min(x[0] for x in gone.values())
    try:
        logs = rpc(chain, "eth_getLogs", [{"address": sorted({k.split("|")[0] for k in gone}), "topics": [T_BUY],
                                           "fromBlock": hex(max(lo, hi - RACE_BLOCKS)), "toBlock": hex(hi)}]) or []
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), f"{chain}:logs:{e}")
        return
    cum, by = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0}), state.setdefault("buyers", {})
    for lg in logs:
        t = lg.get("topics") or []
        if len(t) < 3:
            continue
        who, key, blk = "0x" + t[1][-40:].lower(), f"{lg['address'].lower()}|0x{t[2][-40:].lower()}", int(lg["blockNumber"], 16)
        if key not in gone or blk < gone[key][0]:
            continue
        by[who] = by.get(who, 0) + 1
        ep = gone[key][1]
        kind = "won_race" if ep and blk > ep["block"] else "lost_race"
        cum[kind] += 1
        base = int((lg.get("data") or "0x0")[2:66] or "0", 16)
        state["races"] = (state.get("races", []) + [{"chain": chain, "key": key[:10] + "|" + key[43:53], "tx": lg.get("transactionHash"), "block": blk, "who": who,
                                                     "base": str(base), "kind": kind, "our_block": ep and ep["block"], "our_net": ep and ep["net_usd"]}])[-20:]
    state["buyers"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:30])


def rests(state, ek, lot, now):
    """黒字でなかった在庫を、まだ試し直さなくてよいか。在庫か値段が 0.2% 以上動いたら、すぐ試し直す。"""
    d = state.setdefault("dull", {}).get(ek)
    return bool(d) and now < d["next"] and abs(lot["usd"] / d["usd"] - 1) < 0.002


def note_dull(state, ek, lot, now, alert):
    """黒字でなかった在庫を次に試す時刻。0.5 秒から倍々に空ける。大きい在庫は、警報の間は 1 秒より空けない（売り場の値段が戻る窓は 1〜5 秒）。"""
    n = min((state.setdefault("dull", {}).get(ek) or {"n": -1})["n"] + 1, 10)
    top = DULL_BIG if alert and lot["usd"] >= BIG_USD else DULL_MAX
    state["dull"][ek] = {"n": n, "usd": lot["usd"], "next": round(now + min(DULL_FIRST * 2 ** n, top), 2)}


def repeat_sec(ep, now, live):
    """同じ在庫の依頼を出し直す間隔。本番の回し方では、在庫が動いている間は短く、黒字のまま動かないもの（上限・残高で送れない等）は長く。"""
    return next(x for a, x in REPEAT if now - (ep or {}).get("a", now) < a) if live else INTENT_REPEAT_SEC


def shaking(chain, now, px):
    """このチェーンで自分が読んだ値段が、SHAKE_SEC の間に SHAKE 以上動いたか。"""
    q = SEEN.setdefault(chain, [])
    if px > 0 and (not q or now - q[-1][0] >= 5):
        q.append((now, px))
        while now - q[0][0] > SHAKE_SEC:
            q.pop(0)
    ps = [p for _, p in q] + ([px] if px > 0 else [])
    return bool(ps) and max(ps) / min(ps) - 1 >= SHAKE


def awake(chain):
    """配信で起きた目印（まだ回数と時間が残っているもの）。無ければ None。"""
    w = WAKE.get(chain)
    if w and (w["left"] <= 0 or clock() >= w["until"]):
        WAKE.pop(chain, None)
        return None
    return w


def look_stock(chain, m, w, res):
    """在庫を見る。w（配信で起きた目印）があれば、その取引のブロックの状態が読めるまで、短い間隔で見直す（上限まで来たら、いま読めた分で進む）。
    1 度でも読めた後の失敗では、読めた在庫を捨てない（少し空けて見直し、だめなら前の答えで進む）。1 回目から読めない時は、前と同じく失敗。"""
    r, first = None, 0.0
    while True:
        gap = WAKE_GAP
        if w:
            w["left"] -= 1
        try:
            r = read_stock(chain, m)
        except Exception:  # noqa: BLE001
            if r is None:
                raise
            gap = 0.1
        first = first or clock()                 # はじめて読めた時刻
        if not w or r[0] >= w["n"] or w["left"] <= 0 or clock() >= w["until"]:
            break
        time.sleep(gap)
    if w:
        res["relook"] = clock() - first          # 1 度読めた後の見直しの分。休ませるかを決める SLOW_SEC には数えない（job）。配信が無い時と同じ物差しになる
        if WAKE.get(chain) is w:                 # 見ている間に次の知らせが来ていたら、それは残す
            WAKE.pop(chain, None)
        w.update(look_ms=round((clock() - w["t"]) * 1000), tries=WAKE_LOOKS - w["left"], read=r[0] >= w["n"])
    return r


def one_chain(state, chain, t0, res):
    ctx = live_ctx()
    live, alert = ctx is not None, bool((ctx or {}).get("alert") or (ctx or {}).get("crash"))
    m = load_market(state, chain, t0)
    w = awake(chain)
    head, native_usd, weth_usd, stock, quotes, miss = look_stock(chain, m, w, res)
    alert = live and (shaking(chain, t0, weth_usd) or alert)
    eps, row = state.setdefault("episodes", {}), {"head": head, "lots": 0, "stock_usd": 0.0}
    last = state.setdefault("stock", {}).get(chain) or {}
    old, at = last.get("s") or {}, last.get("at") or {}      # 12-27：在庫が読めなかった売り物（miss）は 0 とみなさず、前の値と、最後に読めたブロック（at）を残す
    gone = dict(state.setdefault("gone", {}).get(chain) or {})      # 減った在庫のうち、まだ買い取りのログを読んでいないもの
    moved = state.setdefault("moved", {})                           # 在庫 → 最後に減ったのを見た時刻
    for k, v in old.items():
        if k not in miss and int(v) > stock.get(k, 0):
            gone.setdefault(k, [at.get(k, last["b"]) + 1, eps.get(f"{chain}|{k}")])
            moved[f"{chain}|{k}"] = t0
    state["stock"][chain] = {"b": head, "s": {k: str(v) for k, v in {**{k: old[k] for k in miss if k in old}, **stock}.items()},
                             "at": {k: at.get(k, last["b"]) for k in miss if k in old}}
    lots = lots_of(chain, m, stock, weth_usd, quotes)
    row["stock_usd"] = round(sum(x["usd"] for x in lots), 2)
    if w:
        w["stock_usd"] = row["stock_usd"]
        lots = [{**x, "head": head} for x in lots]      # 試算が、このブロックより前の状態で答えないように（try_at）
    res["chains"][chain] = row
    todo = [{**x, "moved": live and t0 - moved.get(f"{chain}|{x['key']}", 0) < MOVED_SEC} for x in lots if x["usd"] >= CHAINS[chain]["min_usd"]]
    row["lots"] = len(todo)
    unread = miss | {k for k in stock if k not in quotes}      # 在庫か値段が読めなかっただけのものは、機会を消さない（次に読めたときに、もう 1 回数えてしまう）
    for d in (eps, state.setdefault("dull", {}), moved):
        for k in [k for k in d if k.startswith(chain + "|") and k.split("|", 1)[1] not in {x["key"] for x in todo} | unread]:
            d.pop(k)
    state["gone"][chain] = gone
    if todo and not (0.01 < native_usd < 100000 and 0.01 < weth_usd < 100000):
        fail(res, "price_unreliable", chain)
        return
    plus = try_lots(state, chain, t0, res, todo, native_usd, live, alert) if todo else False
    # 買い取りのログは、本番では急ぎの在庫が無い時に読む（依頼の道に往復を足さない。先に試算できていたかは gone に覚えてある）
    if gone and (not live or not plus):
        judge_races(state, chain, gone, head, res)
        gone = {}
    state["gone"][chain] = gone
    if not todo or (live and not plus and not alert):
        row["routes"] = "%d/%d" % warm(state, chain, m, t0)
    look, keys = LOOK.get(chain, LOOK_SLOW)[0 if alert else 1], [f"{chain}|{x['key']}" for x in todo]
    if live and res.get("left"):   # まだ試していない在庫がある：すぐ続ける
        row["again"] = 0.02
    elif plus:                     # 黒字の在庫がある：在庫が動いている間は続けて見る
        row["again"] = max(AGAIN_SEC, round(min(repeat_sec(eps[k], t0, live) for k in keys if k in eps) / 3, 2))
    else:                          # 試せていない在庫（通信の失敗・4 つ目以降）は 1 秒後、黒字でなかった在庫は決めた時刻に
        row["again"] = round(max(0.1, min([look] + [state["dull"][k]["next"] - clock() if k in state["dull"] else 1.0 for k in keys])), 2)


def try_lots(state, chain, t0, res, todo, native_usd, live, alert):
    """在庫を大きい順に試し、黒字なら依頼を出す。→ 黒字のものがあったか。本番の回し方では、依頼が 1 本出たらすぐ返し（残りは次に見た時に）、
    頼んだばかりの在庫（repeat_sec の間）は試し直さない。"""
    eps, asked, plus = state["episodes"], state.setdefault("asked", {}), False
    pool = ThreadPoolExecutor(1)
    price = pool.submit(read_fee, chain)      # 試算と同時に聞く
    pool.shutdown(wait=False)
    deadline = t0 + STEP_BUDGET_SEC
    def wait_turn(x):      # 頼んだばかりで、在庫も動いていない：答えは変わらないので、ほかの在庫を先に見る
        ek = f"{chain}|{x['key']}"
        ep = eps.get(ek)
        return bool(ep) and abs(x["stock"] / ep.get("s", x["stock"]) - 1) < 0.01 and t0 - asked.get(ek, 0) < repeat_sec(ep, t0, live)
    known, held, tried, broken = todo, [], 0, False
    if live:
        todo = [x for x in todo if not rests(state, f"{chain}|{x['key']}", x, t0)]
        plus, todo = any(wait_turn(x) for x in todo), [x for x in todo if not wait_turn(x)]
        ep_of = lambda x: eps.get(f"{chain}|{x['key']}")  # noqa: E731
        top = max([x["usd"] for x in known if ep_of(x) and t0 - ep_of(x).get("a", 0) < HOLD_SEC and t0 - BOOK.get(f"{chain}|{x['key']}", (0,))[0] < BOOK_SEC] + [0])
        held = [x for x in todo if x["usd"] < HOLD * top]
        todo = [x for x in todo if x["usd"] >= HOLD * top]
    for lot in todo[:MAX_LOTS]:
        tried += 1
        if clock() > deadline:
            res["budget_cut"] = 1
            break
        ek, reverts = f"{chain}|{lot['key']}", []
        res["opportunities"] += ek not in eps and ek not in state.setdefault("seen_lots", {})
        state.setdefault("seen_lots", {})[ek] = int(t0)
        best = simulate(state, chain, lot, t0, deadline, reverts, price.result, native_usd, **({"quick": True} if live else {}))
        for _, name in reverts:
            res["revert_detail"][name] = res["revert_detail"].get(name, 0) + 1
        c = {"chain": chain, "comet": lot["comet"], "asset": lot["asset"], "stock_usd": round(lot["usd"], 2), "block": state["stock"][chain]["b"]}
        res["candidates"] = (res["candidates"] + [c])[:8]
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_negative"]
            c["result"] = max(set(kinds), key=kinds.count)
            fail(res, c["result"])
            broken = broken or any(k.startswith("rpc_") for k in kinds)
            if live and lot["usd"] >= 100 and any(x == "InsufficientReserves" for _, x in reverts):      # 見てから試すまでに、ほかの人が買った：すぐ見直す
                state["dull"][ek] = {"n": -1, "usd": lot["usd"], "next": round(t0, 2)}
            elif not any(k.startswith("rpc_") or k == "budget_cut" for k in kinds):      # 12-27：通信の失敗・時間切れが混ざる回は、黒字でなくなったとは言えない
                eps.pop(ek, None)
                note_dull(state, ek, lot, t0, alert)
            continue
        gas, src = best["gas"]
        gas_price, fee = price.result()
        p_usd = best["profit"] / lot["scale"] * lot["base_usd"]
        cost = gas * gas_price / 1e18 * native_usd + CHAINS[chain]["l1_usd"]
        net = p_usd - cost
        c.update({"result": "sim_ok", "amount": str(best["amount"]), "hops": len(best["route"]), "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": src,
                  "gas_usd": round(cost, 6), "net_usd": round(net, 6), "send_usd": round(send_cost(gas, fee, native_usd), 4), "over_limit": best["over"]})
        if net <= 0:
            fail(res, "sim_negative")
            eps.pop(ek, None)
            note_dull(state, ek, lot, t0, alert)
            continue
        plus = True
        state["dull"].pop(ek, None)
        res["sim_positive_now"] += 1
        res["over_limit_now"] += best["over"]           # 1 回の上限（TX_LIMIT_USD）に収まるものが無かった在庫の数。依頼は出すが、送る係が見送る見込み
        ep, have = eps.get(ek), lot["stock"]
        if ep and abs(have / ep.get("s", have) - 1) >= 0.01:      # 在庫が動いた（自分か他人が買った・新しい引き取り）：また続けて出す
            ep = eps[ek] = {**ep, "s": have, "a": t0}
            asked.pop(ek, None)
        if t0 - asked.get(ek, 0) >= repeat_sec(ep, t0, live) and not (live and (chain in NO_SEND or best["over"])):
            res["offers"].append((net, ek, {"chain": chain, "why": f"Comet {lot['comet'][:8]} の {lot['asset'][:8]} 純益 {net:.4f} ドル",
                                            "data": "0x" + buy_data(lot, best["amount"], best["route"], min_profit_floor(best["profit"], p_usd, cost)).hex()}))
            BOOK[ek] = (t0, have, res["offers"][-1])
            if live:
                asked[ek] = clock()
        if ek not in eps:             # 同じ在庫の同じ機会は 1 回だけ数える
            eps[ek] = {"block": c["block"], "t": int(t0), "net_usd": round(net, 6), "s": have, "a": t0}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if live and res["offers"]:      # 1 本出せたらすぐ返す（残りの在庫は、すぐ次の回で試す）。上限超え・頼んだばかりの在庫なら、次の在庫を試す
            break
    if live and res["offers"]:
        new = {ek for _, ek, _ in res["offers"]}
        for x in known:                 # 少し前に出した依頼も、在庫が動いていなければ一緒に渡す。送る係は、手が空いた時に見込みの大きい順に 1 本ずつ出す
            t, s, offer = BOOK.get(f"{chain}|{x['key']}", (0, 0, None))
            if offer and offer[1] not in new and t0 - t < BOOK_SEC and abs(x["stock"] / s - 1) < 0.01 and x not in held:
                res["offers"].append(offer)
    res["left"] = 0 if broken else len(todo) - tried      # まだ試していない在庫の数（通信が失敗した回は、続けて聞かない）
    return plus


# state のうち、チェーンごとに分かれているもの（鍵が「チェーン」か「チェーン|…」）。中の値は、その場で書き換えずに置き換える（裏の仕事と保存が重ならないように）
PARTS = ("market", "stock", "episodes", "routes", "warm_t", "seen_lots", "asked", "good", "dull", "gone", "moved")


def blank():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "chains": {}, "candidates": [],
            "revert_detail": {}, "sim_positive_now": 0, "over_limit_now": 0, "offers": []}


def job(sub, chain, t0):
    """1 チェーンを 1 回見る（別のスレッド）。sub はそのチェーンの分だけの state の写し。→ (sub, 成績, 休ませるか)"""
    res, ok = blank(), False
    try:
        one_chain(sub, chain, t0, res)
        ok = True
    except ValueError as e:
        fail(res, "market_config_bad" if "market_config_bad" in str(e) else "rpc_denied", f"{chain}:{e}")
        res["errors"] += "market_config_bad" in str(e)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), f"{chain}:{type(e).__name__}:{e}")
    sec, row = clock() - t0, res["chains"].setdefault(chain, {})
    row["sec"] = round(sec, 2)
    return sub, res, sec - res.pop("relook", 0) > SLOW_SEC and not ok      # 配信で起きた後の見直し（最大 WAKE_SEC）の分で休ませない


def begin(state, chain, now):
    """そのチェーンの分の写しを渡して、裏で見始める。"""
    mine = lambda k: k == chain or k.startswith(chain + "|")  # noqa: E731
    return POOL.submit(job, {p: {k: v for k, v in (state.get(p) or {}).items() if mine(k)} for p in PARTS}, chain, now)


def absorb_job(state, res, chain, done):
    """終わった仕事の state と成績を合わせる。"""
    sub, r, slow = done
    for p in PARTS:
        d = state.setdefault(p, {})
        for k in [k for k in d if (k == chain or k.startswith(chain + "|")) and k not in sub.get(p, {})]:
            d.pop(k)
        d.update(sub.get(p, {}))
    if sub.get("race_cum"):
        cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
        for k, n in sub["race_cum"].items():
            cum[k] = cum.get(k, 0) + n
        by = state.get("buyers", {})
        for k, n in sub.get("buyers", {}).items():
            by[k] = by.get(k, 0) + n
        state["buyers"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:30])
        state["races"] = (state.get("races", []) + sub.get("races", []))[-20:]
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "sim_positive_now", "over_limit_now", "budget_cut"):
        if k in r:
            res[k] = round(res.get(k, 0) + r[k], 6)
    for k in ("fail_kind", "revert_detail"):
        for x, n in r[k].items():
            res[k][x] = res[k].get(x, 0) + n
    res["candidates"] = (res["candidates"] + r["candidates"])[-8:]
    res["offers"] += r["offers"]
    res["chains"].update(r["chains"])
    if r.get("error_detail"):
        res["error_detail"] = (res.get("error_detail", []) + r["error_detail"])[-6:]
    if slow:
        state["rest"][chain] = clock() + REST_SEC


def look_all(state, res, t0):
    """試算だけの回し方：休んでいないチェーンを 1 回ずつ、同時に見る。遅い 1 つのチェーンが、ほかを待たせない。"""
    todo = {}
    for c in CHAINS:
        if t0 < state["rest"].get(c, 0):
            res["chains"][c] = {"rest": True}
        else:
            todo[c] = begin(state, c, t0)
    for c, f in todo.items():
        absorb_job(state, res, c, f.result())


def feed_tick(now):
    """公式の配信（中継の qd_feed）に「Comet の番地が出てくる取引が並んだら知らせて」と頼んでおき、知らせが来たら、そのチェーンの在庫をすぐ見に行かせる。待たない。
    Comet あてなら absorb だけ、ほかの契約あてなら、渡すデータの中に Comet の番地があるもの（12-02〜12-06 の引き取り 128 件のうち 117 件がこの形）。見るのは、もう順番の決まった取引だけ。
    配信が無い・答えない時は、間を空けて頼み直すだけ。頼むのは、runner がそのチェーンのブロックを見ている（契約が置いてある）時だけ。"""
    for c in FEED_ON & set(CHAINS):
        f = FEED.setdefault(c, {"job": None, "n": 0, "bad": 0, "off": 0.0, "at": [], "wakes": 0, "last": []})
        if f["job"] and f["job"].done():
            job, f["job"] = f["job"], None
            try:
                r = job.result()
                f["n"], f["bad"], hits = int(r["n"]), 0, [{k: h[k] for k in ("n", "t", "ts", "how", "tx")} for h in r["hits"]]
            except Exception:  # noqa: BLE001
                hits, f["bad"] = [], f["bad"] + 1
                f["off"] = now + min(60.0, 2.0 ** min(f["bad"], 6))
            f["at"] = [t for t in f["at"] if now - t < 60]
            if hits and len(f["at"]) < WAKE_MAX:
                f["at"].append(now)
                WAKE[c] = {**max(hits, key=lambda h: h["n"]), "left": WAKE_LOOKS, "until": now + WAKE_SEC}
                f["wakes"], f["last"], NEXT[c] = f["wakes"] + 1, [*f["last"], WAKE[c]][-5:], 0
        if not f["job"] and now >= f["off"] and ((live_ctx() or {}).get("heads") or {}).get(c) is not None:
            f["job"] = FEED_POOL.submit(rpc, c, "qd_feed", [f["n"], FEED_WAIT_MS, {"addr": list(CHAINS[c]["comets"]), "sel": ["0x" + S_ABSORB.hex()]}])


def look_on(state, res, t0):
    """本番の回し方：LOOP_SEC の間、チェーンごとの間隔で見続ける。依頼が出たらすぐ返す。終わっていない仕事は JOBS に残り、次の回で受け取る。"""
    while True:
        now = clock()
        feed_tick(now)
        for c in CHAINS:
            if c not in JOBS and now >= max(NEXT.get(c, 0), state["rest"].get(c, 0)):
                JOBS[c] = begin(state, c, now)
        soon = min([max(NEXT.get(c, 0), state["rest"].get(c, 0)) for c in CHAINS if c not in JOBS] + [t0 + LOOP_SEC])
        jobs = [*JOBS.values(), *(f["job"] for f in FEED.values() if f["job"])]
        wait(jobs, timeout=max(0.02, min(soon - clock(), 0.5)), return_when=FIRST_COMPLETED) if jobs else time.sleep(max(0.02, min(soon - now, 0.5)))
        for c in [c for c, f in JOBS.items() if f.done()]:
            done = JOBS.pop(c).result()
            absorb_job(state, res, c, done)
            row = done[1]["chains"].get(c) or {}
            gap = row.get("again", LOOK.get(c, LOOK_SLOW)[0])      # 失敗した回は、警報の間の間隔で聞き直す
            if awake(c):      # 見ている間に、配信で次の引き取りが見えていた。または、起きて見に行ったのに読めなかった（少しだけ空ける）
                gap = min(gap, 0.02 if "again" in row else 0.1)
            NEXT[c] = clock() + gap
            ROWS[c] = row
        if res["offers"] or clock() - t0 >= LOOP_SEC:
            break
    res["chains"] = {**ROWS}
    if any(f["job"] or f["bad"] for f in FEED.values()):      # wakes：起きた回数、last：最後の 5 回（look_ms：配信で見えてから、そのブロックの在庫が読めるまで）、bad：続けて頼めなかった回数
        res["feed"] = {c: {"head": f["n"], "wakes": f["wakes"], "bad": f["bad"], "last": [{k: v for k, v in dict(x).items() if k not in ("left", "until")} for x in f["last"]]} for c, f in FEED.items()}


# ---------- 練習（12-31。Arbitrum・Optimism は本番の送信が 0 件なので、見えてから依頼ができるまでの時間を、送らずに測る。notes/2026-12-31-0930-arb-practice.md） ----------
# 静かな時（警報も在庫も無い時が CALM_SEC 続いた後）だけ、EVERY_SEC ごとに 1 チェーンずつ、裏で 1 回：
#   「Comet に担保の在庫がある」ことにした読み取り（担保トークンの Comet の残高だけを書き換える state override）で、いま動いているのと同じ step を通し、工程ごとの所要を成績表の practice_ms に残す。
# 覚えるもの（BOOK・FEES・state・成績など）は全部、別の写しを使う。だから、できた依頼が本物の intents に混ざることも、機会の数や次に見る時刻が変わることも無い。
# 12-31：Arbitrum では続けてもう 1 回、「配信で見えて起きた」時の道（feed_tick の後と同じ look_stock・try_at）を通し、feed_* に残す。前の項目の意味は変えていない。
# 標本（チェーンごとに直近 PRACTICE_KEEP 件の数字）は state の practice_log に置く。このファイルが読み直されても続きから数え、印 LOG_MARK が変わった時だけ空から数える。
# できた calldata は practice に置く。送る係（live/ai_live.py の practice_stock_once）が、署名の直前までを通して続きを測る。
PRACTICE = {"arbitrum": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", 51, 200 * 10 ** 18),
            "optimism": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x4200000000000000000000000000000000000006", 3, 50 * 10 ** 18)}      # (Comet, 担保, 担保の契約の中の残高の表の番号, 在庫として足す量)
CALM_SEC, EVERY_SEC, SEE_SEC, PRACTICE_KEEP = 60.0, 150.0, 6.0, 300
FIRST_SEC, ENOUGH = 50.0, 120                   # どのチェーンも標本が ENOUGH 件たまるまでは、この間隔で（票を数え直すのに要る数を、早くそろえる）
PRACTICE_MS = ("all_ms", "lag_ms", "poll_ms", "look_ms", "plan_ms", "wait_ms", "own_ms", "ref_ms", "rounds", "calls")
FEED_MS = ("feed_all_ms", "feed_lag_ms", "feed_look_ms", "feed_plan_ms", "feed_tries")
LOG_KEYS = PRACTICE_MS + FEED_MS                # 標本 1 件に残す数字の並び
PRACTICE_VER = 1                                # 測る道（中継の側も）や測り方を変えたら 1 増やす：前の標本を捨てて、0 から数え直す
LOG_MARK = kec(repr((PRACTICE_VER, PRACTICE, LOG_KEYS)).encode()).hex()[:8]
S_TIME = sel("getCurrentBlockTimestamp()")
TRY = {"since": round(clock()), "job": None, "chain": None, "stop": False, "calm": None, "at": 0.0, "turn": 0, "slot_ok": set(), "rows": {}, "fails": {}, "last": {}, "input": {}, "rest": {}}      # 練習だけの控え（since・rows・fails・last は state の practice_log の中身そのもの）
TRY_POOL = ThreadPoolExecutor(2)                # 練習の本体と、その中の 1 チェーンの見張り（本物の POOL は使わない）
OWN = ("SEEN", "BOOK", "JOBS", "NEXT", "ROWS", "GASES", "FEES", "FEED", "WAKE")      # 写しでは空から始めるもの
SEED = ("market", "routes", "good")             # 写しに渡す state（静かな間に本物が調べた市場と道）


def practice_ready(state, chain):
    """この在庫の道が、もう調べてあるか（本物の急落の時と同じ条件で測るため）。"""
    comet, token, _, _ = PRACTICE[chain]
    m = (state["market"].get(chain) or {}).get("comets") or {}
    return comet in m and f"{chain}|{token}|{m[comet]['base']}" in state["routes"]


def private_copy(chain, ask):
    """いま動いているこの単位の関数の写し（名前 → 中身）。コードは同じ。見に行く先（覚えるもの・rpc）だけを別のものに替える。"""
    mine = globals()
    g = dict(mine)
    for k, f in mine.copy().items():
        if type(f) is type(kec) and f.__globals__ is mine:
            g[k] = type(f)(f.__code__, g, k, f.__defaults__, f.__closure__)
            g[k].__kwdefaults__ = f.__kwdefaults__
    g.update({k: {} for k in OWN})
    g.update(CHAINS={chain: CHAINS[chain]}, FEED_ON=frozenset(), RUNNER_CTX={"alert": True}, MARKET_TTL=1e12, POOL=TRY_POOL, rpc=ask, practice_tick=lambda *a: None)
    return g


def see_block(ask, chain):
    """ブロックの時刻 → それが見えた時刻 の差。警報の間と同じ間隔で聞き、時刻が進んだのを初めて見た所で測る。→ (差 ms, その 1 往復 ms)
    時刻は秒までしか無い。Arbitrum は 1 秒に約 4 ブロックなので、その秒の最初のブロックができるまで（0〜0.25 秒）の分だけ大きく出る。"""
    last, end = None, clock() + SEE_SEC
    while clock() < end:
        a = clock()
        ts = int(ask(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + S_TIME.hex()}, "latest"]), 16)
        b = clock()
        if last is not None and ts > last:
            return round((b - ts) * 1000), round((b - a) * 1000)
        last = max(ts, last or 0)
        time.sleep(LOOK[chain][0])
    raise RuntimeError("ブロックの時刻が進まない")


def see_feed(ask, chain):
    """公式の配信で、時刻の秒が変わった最初のブロックを待つ。→ {"n", "t"（中継に届いた時刻）, "ts"（ブロックの時刻）…}"""
    last, end = ask(chain, "qd_feed", [0, 1500]), clock() + SEE_SEC
    while clock() < end:
        r = ask(chain, "qd_feed", [last["n"], 1500])
        if last["n"] and r["ts"] > last["ts"]:
            return r
        last = r
    raise RuntimeError("配信が進まない")


def waits_of(log, since):
    """since より後に出した読み取りの [(始め, 終わり)…] → (順番に待った往復の数, どれかを待っていた秒数)。同時に出したものは 1 往復と数える。"""
    n, busy, until = 0, 0.0, since
    for a, b in sorted(x for x in log if x[0] >= since):
        n += a >= until
        busy += max(0.0, b - max(a, until))
        until = max(until, b)
    return n, busy


def practice_run(chain, seed):
    """練習 1 回（裏のスレッド）。→ 工程ごとの ms。依頼ができれば input（送る係の練習に渡すもの）、できなければ why。
    lag_ms：ブロックの時刻 → 見えた時刻。look_ms：在庫を見る 1 回。plan_ms：在庫が見えてから依頼ができるまで（うち wait_ms は返事待ち、own_ms は自分の計算）。
    all_ms：ブロックの時刻 → 依頼（lag の 1 往復を、実際の見方の 1 回に置き換えた和）。ref_ms：決まった計算の所要（ほかのプロセスとの、CPU の速さの比べ用）。
    feed_all_ms：配信で起きた時の、ブロックの時刻 → 依頼（all_ms と同じ意味）。うち feed_lag_ms は配信で見えるまで、feed_look_ms は見えてからそのブロックの在庫が読めるまで（feed_tries 回見た）、
    feed_plan_ms は在庫が見えてから依頼ができるまで。できなければ feed_why だけ。"""
    (comet, token, slot, add), out, log, over, seen = PRACTICE[chain], {}, [], {}, []

    def ask(ch, method, params, timeout=5):
        if TRY["stop"]:                         # 警報か在庫が出た：続きは聞かない
            raise RpcError({"message": "practice stopped"})
        if over and method in ("eth_call", "eth_estimateGas"):
            params = [*params[:2], {**over, **(params[2] if len(params) > 2 else {})}]
        a = clock()
        try:
            return rpc(ch, method, params, timeout)
        finally:
            log.append((a, clock()))

    def timed_copy():      # 在庫を見終わった時刻を seen に残す写し
        g = private_copy(chain, ask)
        real = g["read_stock"]

        def look(*x, **k):
            r = real(*x, **k)
            seen.append(clock())
            return r
        g["read_stock"] = look
        return g
    try:
        a = clock()
        for i in range(300):
            kec(b"%d" % i)
        out["ref_ms"] = round((clock() - a) * 1000, 1)
        out["lag_ms"], out["poll_ms"] = see_block(ask, chain)
        key = "0x" + kec(words(comet, slot)).hex()
        have = int(ask(chain, "eth_call", [{"to": token, "data": "0x" + (S_BALANCE + words(comet)).hex()}, "latest"]), 16)
        if chain not in TRY["slot_ok"]:         # 書き換える番地が、本当に Comet の残高の場所か（1 回だけ確かめる）
            if int(ask(chain, "eth_getStorageAt", [token, key, "latest"]), 16) != have:
                raise RuntimeError("残高の番地が合わない")
            TRY["slot_ok"].add(chain)
        over[token] = {"stateDiff": {key: "0x%064x" % (have + add)}}
        g, seed2 = timed_copy(), {p: dict(d) for p, d in seed.items()}      # seed2：2 回目に渡す分（1 回目が書き足す前のもの）
        log.clear()
        a = clock()
        r = g["step"](seed)
        b = clock()
        err = (r.get("error_detail") or [None])[-1]
        if not seen:
            raise RuntimeError(f"在庫が読めない {err}")
        n, busy = waits_of(list(log), seen[0])
        out.update(look_ms=round((seen[0] - a) * 1000), plan_ms=round((b - seen[0]) * 1000), wait_ms=round(busy * 1000),
                   rounds=n, calls=sum(x >= seen[0] for x, _ in list(log)), looks=len(seen))
        out["own_ms"] = out["plan_ms"] - out["wait_ms"]
        cand, its = (r.get("candidates") or [{}])[-1], r.get("intents") or []
        out.update({k: cand[k] for k in ("stock_usd", "net_usd", "hops", "paths", "gas_src", "send_usd") if k in cand})
        if its:
            out["all_ms"] = out["lag_ms"] - out["poll_ms"] + out["look_ms"] + out["plan_ms"]
            out["input"] = {"chain": chain, "data": its[0]["data"], "stock": {"token": token, "holder": comet, "slot": slot, "add": str(add)}, "t": round(b, 1)}
            if chain in FEED_ON:
                out.update(practice_feed(chain, seed2, ask, timed_copy(), seen))
        else:
            out["why"] = ("依頼ができない " + json.dumps({"result": cand.get("result"), "over_limit": cand.get("over_limit"), "fail": r.get("fail_kind"),
                                                 "revert": r.get("revert_detail"), "error": err}, ensure_ascii=False))[:300]
    except Exception as e:  # noqa: BLE001
        out["why"] = f"{type(e).__name__}: {str(e)[:200]}"
    if TRY["stop"] and "why" in out:
        out["stopped"] = True
    return out


def practice_feed(chain, seed, ask, g, seen):
    """練習の 2 回目：配信でその秒の最初のブロックが見えた所から、同じ作り物の在庫で依頼まで。→ feed_* の ms か、できなかった理由（feed_why）。途中で止めたら空。"""
    try:
        f = see_feed(ask, chain)
        seen.clear()
        g["WAKE"][chain] = {"n": f["n"], "t": f["t"], "left": WAKE_LOOKS, "until": clock() + WAKE_SEC}
        r = g["step"](seed)
        end = clock()
        if r.get("intents") and seen:
            return {"feed_all_ms": round((end - f["ts"]) * 1000), "feed_lag_ms": round((f["t"] - f["ts"]) * 1000), "feed_look_ms": round((seen[-1] - f["t"]) * 1000),
                    "feed_plan_ms": round((end - seen[-1]) * 1000), "feed_tries": len(seen)}
        why = "依頼ができない " + json.dumps({"fail": r.get("fail_kind"), "error": (r.get("error_detail") or [None])[-1]}, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001
        why = f"{type(e).__name__}: {e}"
    return {} if TRY["stop"] else {"feed_why": why[:200]}


def unquiet(res):
    """練習を休む理由。無ければ None。"""
    ctx, rows = live_ctx() or {}, res["chains"]
    if ctx.get("alert") or ctx.get("crash"):
        return "警報"
    if res.get("intents") or any(r.get("lots") for r in rows.values()):
        return "在庫"
    if any((rows.get(c) or {}).get("again", 99) <= fast for c, (fast, _) in LOOK.items()):      # 自分が読んだ値段が動いて、「警報の間」の間隔で見ている
        return "値動き"
    return None


def pct(xs):
    x = sorted(xs)
    return {"p50": x[len(x) // 2], "p95": x[int((len(x) - 1) * 0.95)], "n": len(x)} if x else None


def practice_log(state):
    """練習の標本を state の practice_log に置く（保存は runner）。無い・印が違う・形がおかしい時は、空から。
    rows：チェーン → 標本（1 件は LOG_KEYS の順の数字。できなかった回は空の並び）の JSON の文字。runner は毎回 state を全部読み書きするので、文字 1 本で持つ（600 件で 0.2 ms。並びのままだと 2 ms）。
    fails・last：成績表に出す、できなかった回（3 件まで）と最後の 1 回。"""
    new = {"v": LOG_MARK, "since": round(clock()), "rows": {}, "fails": {}, "last": {}}
    log = state.get("practice_log")
    if not isinstance(log, dict) or log.get("v") != LOG_MARK or any(type(log.get(k)) is not type(x) for k, x in new.items()):
        log = state["practice_log"] = new
    TRY.update({k: log[k] for k in ("since", "rows", "fails", "last")})


def practice_rows(chain):
    """控えに残した標本。読めなければ空から。"""
    try:
        rows = json.loads(TRY["rows"].get(chain) or "[]")
        return rows if {type(x) for r in rows for x in r} <= {int, float, type(None)} else []
    except (TypeError, ValueError):
        return []


def practice_note(res, chain, out):
    """練習 1 回の結果を控えに足し、成績表に置く（失敗の理由も残す）。途中で止めたものは、道の故障ではないので数だけ。"""
    if out.pop("stopped", False):
        TRY["rest"]["途中で止めた"] = TRY["rest"].get("途中で止めた", 0) + 1
        return
    if "input" in out:
        TRY["input"][chain] = out.pop("input")
    last = TRY["last"][chain] = {"at": time.strftime("%m-%d %H:%M", time.gmtime(clock() + 9 * 3600)), **out}
    rows = {c: practice_rows(c) for c in {**TRY["rows"], chain: ""}}
    rows[chain] = [*rows[chain], [] if "why" in out else [out.get(k) for k in (LOG_KEYS if FEED_MS[0] in out else PRACTICE_MS)]][-PRACTICE_KEEP:]
    TRY["rows"][chain] = json.dumps(rows[chain], separators=(",", ":"))
    fails = [*TRY["fails"].get(chain, []), *([last] if "why" in out else [])]
    TRY["fails"][chain] = fails[max(0, len(fails) - min(3, sum(not r for r in rows[chain]))):]      # 直近 PRACTICE_KEEP 件の中の、最後の 3 つまで
    res["practice"] = list(TRY["input"].values())
    res["practice_ms"] = {"since": TRY["since"]}
    for c, rs in rows.items():
        ms = {k: pct([r[i] for r in rs if len(r) > i and r[i] is not None]) for i, k in enumerate(LOG_KEYS)}
        res["practice_ms"][c] = {"n": len(rs), "done": sum(map(bool, rs)), **{k: v for k, v in ms.items() if v or k in PRACTICE_MS}, "fails": TRY["fails"].get(c, []), "last": TRY["last"].get(c)}


def practice_tick(state, res):
    """本物の step の終わりに 1 回呼ぶ。静かな時だけ練習を裏で始め、終わっていれば結果を成績表に置く。待たない。"""
    practice_log(state)
    now, why, job = clock(), unquiet(res), TRY["job"]
    turns = [c for c in PRACTICE if c in CHAINS]      # 移したチェーン（MOVED）は、向こうの単位が測る
    if why:
        TRY.update(stop=True, calm=None)
        TRY["rest"][why] = TRY["rest"].get(why, 0) + 1
    elif TRY["calm"] is None:
        TRY["calm"] = now
    if job and job.done():
        TRY["job"] = None
        practice_note(res, TRY["chain"], job.result())
    elif not job and not why and now - TRY["calm"] >= CALM_SEC and now - TRY["at"] >= (EVERY_SEC if all(len(practice_rows(c)) >= ENOUGH for c in turns) else FIRST_SEC):
        chain = turns[TRY["turn"] % len(turns)]
        TRY["turn"] += 1                        # 道をまだ調べていないチェーンは飛ばす（次の回に、次のチェーン）
        if practice_ready(state, chain):
            seed = {p: {k: v for k, v in state[p].items() if k == chain or k.startswith(chain + "|")} for p in SEED}
            TRY.update(stop=False, at=now, chain=chain, job=TRY_POOL.submit(practice_run, chain, seed))
    if why:                                     # 古い入力で、送る係の練習が続かないように
        TRY["input"].clear()
        res["practice"] = []
    res["practice_rest"] = dict(TRY["rest"])


def step(state: dict) -> dict:
    t0 = clock()
    res = blank()
    state["seen_lots"] = {k: t for k, t in state.get("seen_lots", {}).items() if t0 - t < 3600}      # 1 時間見えなかった在庫は、次に出たら新しい機会
    state["asked"] = {k: t for k, t in state.get("asked", {}).items() if t0 - t < 3600}
    for k in PARTS + ("rest",):
        state.setdefault(k, {})
    (look_on if live_ctx() is not None else look_all)(state, res, t0)
    if res["offers"] and live_ctx() is not None:      # ほかのチェーンで少し前に出した依頼も、在庫が動いていなければ一緒に渡す（依頼のファイルは毎回書き直される）
        mine = {ek.split("|")[0] for _, ek, _ in res["offers"]}
        for ek, (t, s, offer) in list(BOOK.items()):
            c, k = ek.split("|", 1)
            if c not in mine and clock() - t < BOOK_SEC and abs(int(((state["stock"].get(c) or {}).get("s") or {}).get(k, 0)) / s - 1) < 0.01:
                res["offers"].append(offer)
    offers = sorted(res.pop("offers"), key=lambda x: -x[0])[:MAX_INTENTS]
    if offers:                    # 12-27：出した時刻は選んだ分だけに付ける（全部に付けると、枠に入らなかった在庫が、依頼していないのに 45 秒出ない）
        if live_ctx() is None:    # 本番の回し方では、試した時に付けてある
            state["asked"].update({ek: clock() for _, ek, _ in offers})
        res["intents"] = [x for _, _, x in offers]
    if not res["candidates"]:
        fail(res, "no_opportunity")
    by = state.get("buyers", {})
    res.update({"race_cum": state.get("race_cum"), "races_last": state.get("races", [])[-3:], "open_episodes": len(state["episodes"]),
                "top_buyers": list(by.items())[:5], "earner_seen": sum(by.get(e, 0) for e in EARNERS), "sec": round(clock() - t0, 2)})
    try:
        practice_tick(state, res)
    except Exception as e:  # noqa: BLE001  練習の失敗で、本物の見張りを止めない
        res["practice_err"] = str(e)[:160]
    return res


# CometBuyer の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースとの一致を確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80637a4e4ecf116100575780637a4e4ecf1461011e5780638da5cb5b1461013d578063afcfb72a1461015b578063bcead63e14610188578063fa461e33146100c6575f80fd5b80631b11d0ff1461009257806323a69e75146100c65780632c8958f6146100c65780633fc8cef3146100e7575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac366004611323565b6101a7565b60405190151581526020015b60405180910390f35b3480156100d1575f80fd5b506100e56100e036600461139a565b61043f565b005b3480156100f2575f80fd5b50600254610106906001600160a01b031681565b6040516001600160a01b0390911681526020016100bd565b348015610129575f80fd5b506100e56101383660046113e9565b61049e565b348015610148575f80fd5b505f54610106906001600160a01b031681565b348015610166575f80fd5b5061017a610175366004611413565b6104e3565b6040519081526020016100bd565b348015610193575f80fd5b50600154610106906001600160a01b031681565b6001545f906001600160a01b0316331415806101cc57506001600160a01b0384163014155b806101da5750600354600114155b156101f857604051630d84beff60e31b815260040160405180910390fd5b5f80806102078587018761153b565b9250925092506102188a848b610858565b60405163e4e6e77960e01b81526001600160a01b0383811660048301525f6024830152604482018b905230606483015284169063e4e6e779906084015f604051808303815f87803b15801561026b575f80fd5b505af115801561027d573d5f803e3d5ffd5b5050505061028c8a845f610858565b6040516370a0823160e01b815230600482015282905f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102d2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f69190611648565b90505f5b8351811015610354576103278482815181106103185761031861165f565b60200260200101518484610a32565b915083818151811061033b5761033b61165f565b60209081029190910101516040015192506001016102fa565b506040516370a0823160e01b81523060048201525f906001600160a01b038e16906370a0823190602401602060405180830381865afa158015610399573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103bd9190611648565b90506103c98b8d611687565b81101561040257806103db8c8e611687565b60405163ba0e3cc360e01b8152600481019290925260248201526044015b60405180910390fd5b61042c8d60015f9054906101000a90046001600160a01b03168d8f6104279190611687565b610858565b5060019c9b505050505050505050505050565b6004546001600160a01b03163314158061046257506004546001600160a01b0316155b806104705750600354600114155b1561048e57604051630d84beff60e31b815260040160405180910390fd5b61049884846111d3565b50505050565b5f546001600160a01b031633146104c8576040516330cd747160e01b815260040160405180910390fd5b5f546104df9083906001600160a01b031683611202565b5050565b5f80546001600160a01b0316331461050e576040516330cd747160e01b815260040160405180910390fd5b6003541561052f57604051633ef3337560e01b815260040160405180910390fd5b5f876001600160a01b031663c55dae636040518163ffffffff1660e01b8152600401602060405180830381865afa15801561056c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061059091906116a0565b905083158061059f5750600384115b806105bb5750806001600160a01b0316876001600160a01b0316145b8061060b57506001600160a01b03811685856105d86001826116c2565b8181106105e7576105e761165f565b90506060020160400160208101906105ff91906116d5565b6001600160a01b031614155b156106295760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610672573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106969190611648565b6001546040519192506001600160a01b0316906342b0b77c90309085908b906106c9908f908f908e908e906020016116f0565b6040516020818303038152906040525f6040518663ffffffff1660e01b81526004016106f99594939291906117a2565b5f604051808303815f87803b158015610710575f80fd5b505af1158015610722573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa15801561076a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061078e9190611648565b905081811161079d575f6107a7565b6107a782826116c2565b9350848410156107d45760405163c7cdcdad60e01b815260048101859052602481018690526044016103f9565b5f60035580156107f5575f546107f59084906001600160a01b031683611202565b886001600160a01b03168a6001600160a01b03167fbf77fd13a39d14dc0da779342c14105c38d9a5d0c60f2caa22f5fd1d5525416d8a87604051610843929190918252602082015260400190565b60405180910390a35050509695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916108b191611801565b5f604051808303815f865af19150503d805f81146108ea576040519150601f19603f3d011682016040523d82523d5f602084013e6108ef565b606091505b509150915081158061091d575080511580159061091d57508080602001905181019061091b919061181c565b155b1561093b57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610949575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b1790529151918716916109a09190611801565b5f604051808303815f865af19150503d805f81146109d9576040519150601f19603f3d011682016040523d82523d5f602084013e6109de565b606091505b509092509050811580610a0d5750805115801590610a0d575080806020019051810190610a0b919061181c565b155b15610a2b57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f811580610a555750826001600160a01b031684604001516001600160a01b0316145b15610a735760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610abb573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610adf9190611648565b6040516370a0823160e01b81523060048201529091505f9084906001600160a01b038716906370a0823190602401602060405180830381865afa158015610b28573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b4c9190611648565b610b5691906116c2565b90505f86604001516001600160a01b0316866001600160a01b0316109050866020015160ff165f03610c92578651600480546001600160a01b039283166001600160a01b0319918216811790925560058054938a16939091169290921790915563128acb0830838881610bdd5773fffd8963efd1fc6a506488495d951d5263988d25610be4565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610c4b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c6f919061183b565b5050600480546001600160a01b03199081169091556005805490911690556110a8565b866020015160ff16600303610e22575f80885f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610ce2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d069190611873565b50915091505f8084610d2b57826001600160701b0316846001600160701b0316610d40565b836001600160701b0316836001600160701b03165b90925090505f610d528a6103e56118bf565b905080610d61846103e86118bf565b610d6b9190611687565b610d7583836118bf565b610d7f91906118d6565b9850610d8f8b8d5f01518c611202565b5f8087610d9d578a5f610da0565b5f8b5b8f5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610e00575f80fd5b505af1158015610e12573d5f803e3d5ffd5b50505050505050505050506110a8565b6004876020015160ff1610158015610e4257506007876020015160ff1611155b1561108f57610e5586885f015187610858565b866020015160ff16600403610eea578651604051630f7c084960e21b81525f60048201819052600160248301526044820188905260648201526001600160a01b0390911690633df02124906084015b6020604051808303815f875af1158015610ec0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ee49190611648565b50611011565b866020015160ff16600503610f3d578651604051630f7c084960e21b8152600160048201525f602482018190526044820188905260648201526001600160a01b0390911690633df0212490608401610ea4565b866020015160ff16600603610f90578651604051630b68372160e31b81525f60048201819052600160248301526044820188905260648201526001600160a01b0390911690635b41b90890608401610ea4565b8651604051630b68372160e31b8152600160048201525f602482018190526044820188905260648201526001600160a01b0390911690635b41b908906084016020604051808303815f875af1158015610feb573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061100f9190611648565b505b61101f86885f01515f610858565b471561108a5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015611072575f80fd5b505af1158015611084573d5f803e3d5ffd5b50505050505b6110a8565b60405163c4c321d160e01b815260040160405180910390fd5b60408088015190516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa1580156110f0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111149190611648565b61111e91906116c2565b6040516370a0823160e01b81523060048201529094505f906001600160a01b038816906370a0823190602401602060405180830381865afa158015611165573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111899190611648565b9050828111156111c8578661119e84836116c2565b604051633c85dd3960e11b81526001600160a01b03909216600483015260248201526044016103f9565b505050509392505050565b5f8083136111e157816111e3565b825b6005549091506111fd906001600160a01b03163383611202565b505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f9283929087169161125d9190611801565b5f604051808303815f865af19150503d805f8114611296576040519150601f19603f3d011682016040523d82523d5f602084013e61129b565b606091505b5091509150811580610a0d5750805115801590610a0d575080806020019051810190610a0b919061181c565b6001600160a01b03811681146112db575f80fd5b50565b5f8083601f8401126112ee575f80fd5b50813567ffffffffffffffff811115611305575f80fd5b60208301915083602082850101111561131c575f80fd5b9250929050565b5f805f805f8060a08789031215611338575f80fd5b8635611343816112c7565b955060208701359450604087013593506060870135611361816112c7565b9250608087013567ffffffffffffffff81111561137c575f80fd5b61138889828a016112de565b979a9699509497509295939492505050565b5f805f80606085870312156113ad575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156113d1575f80fd5b6113dd878288016112de565b95989497509550505050565b5f80604083850312156113fa575f80fd5b8235611405816112c7565b946020939093013593505050565b5f805f805f8060a08789031215611428575f80fd5b8635611433816112c7565b95506020870135611443816112c7565b945060408701359350606087013567ffffffffffffffff80821115611466575f80fd5b818901915089601f830112611479575f80fd5b813581811115611487575f80fd5b8a602060608302850101111561149b575f80fd5b602083019550809450505050608087013590509295509295509295565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156114ef576114ef6114b8565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561151e5761151e6114b8565b604052919050565b803560ff81168114611536575f80fd5b919050565b5f805f606080858703121561154e575f80fd5b8435611559816112c7565b935060208581013561156a816112c7565b935060408681013567ffffffffffffffff80821115611587575f80fd5b818901915089601f83011261159a575f80fd5b8135818111156115ac576115ac6114b8565b6115ba858260051b016114f5565b8181528581019250606090910283018501908b8211156115d8575f80fd5b928501925b818410156116375786848d0312156115f3575f80fd5b6115fb6114cc565b8435611606816112c7565b8152611613858801611526565b8782015285850135611624816112c7565b81870152835292860192918501916115dd565b809750505050505050509250925092565b5f60208284031215611658575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b8082018082111561169a5761169a611673565b92915050565b5f602082840312156116b0575f80fd5b81516116bb816112c7565b9392505050565b8181038181111561169a5761169a611673565b5f602082840312156116e5575f80fd5b81356116bb816112c7565b5f606080830160018060a01b03808916855260208189166020870152604060606040880152838885526080880190508994505f5b89811015611770578535611737816112c7565b8516825260ff611748878601611526565b16848301528286013561175a816112c7565b8516828401529486019490860190600101611724565b509b9a5050505050505050505050565b5f5b8381101561179a578181015183820152602001611782565b50505f910152565b5f60018060a01b03808816835280871660208401525084604083015260a0606083015283518060a08401526117de8160c0850160208801611780565b61ffff93909316608083015250601f91909101601f19160160c001949350505050565b5f8251611812818460208701611780565b9190910192915050565b5f6020828403121561182c575f80fd5b815180151581146116bb575f80fd5b5f806040838503121561184c575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611536575f80fd5b5f805f60608486031215611885575f80fd5b61188e8461185d565b925061189c6020850161185d565b9150604084015163ffffffff811681146118b4575f80fd5b809150509250925092565b808202811582820484141761169a5761169a611673565b5f826118f057634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212206909c14151a49e6875ea79c862a1da48a53d1dd89a23cb612ddbd90e5597002764736f6c63430008180033"
