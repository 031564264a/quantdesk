"""fb_sweep_comet：Compound v3（Comet）が引き取った担保の割引売りを、着いた時の値段で量を決めて、いくつもの売り場に分けて買って売る単位。

同じ中身の単位が 2 本ある（NAME の 1 行だけが違う。テストが確かめる）：bots/fb_sweep_comet は Base（Optimism は練習で速さを測るだけ）、bots/fb_sweep_comet_arb は Arbitrum。
  1 本にまとめないのは、送る係（live/ai_live.py）の「取り消しの後の 60 秒の休み」「1 日の損 3 ドルで止める枠」「1 回の依頼は 3 件まで」が単位ごとだから。まとめると、片方のチェーンの外れが、もう片方の買いまで止める。
  直すときは 2 本とも直す（チェーンの分担は MINE）。

まねた相手（notes/earners/2026-12-23-comet-buycollateral-crash-day.md、売り場と手取りは notes/2026-12-30-2330-comet-discount.md）：
  0xf000042d2b48921c234f15d167e7874f594f303e・0x48daab9f7ed6e3184c26d9ddaccc356d52d6237f・0x473669bc4006c84b1dccb3f99151b61af49fc02d
  元手なし（プールから先に受け取り、同じ取引で Comet に払う）で、1 つの取引の中で v3 型のいくつもの売り場に分けて売る。
bots/fb_auction_comet_multi との違い：あちらは「買う額」を送る前に決めるので、着いた時に在庫や値段が動いていると取り消しになる（12-05 の外れの多くがこれ）。
  こちらの契約（CometSweeper。試す時は、この単位の中の RUNTIME を仮の番地に置く）は、送るのは道の一覧だけで、量は着いた時の値段と在庫から契約の中で決める。だめな道だけ飛ばし、合計が最低の値打ちに届かなければ全体を取り消す。

しくみ：在庫（getCollateralReserves）を 1 往復で見る → 売り場の値段・深さ・残高を 1 往復で読み、道を 1 本ずつ選ぶ（選んだ道の分だけ値段を動かしてから次を選ぶ）
  → 道を 1・2・3…本と増やした組を、本番と同じ契約で 1 往復で試す → ガス代の後にいちばん残る組を依頼（intents）に出す。
自分では引き取り（absorb）を起こさない。割り込み（サンドイッチ・フロントラン）はしない。他人の利益は est_net_usd に数えない。自己完結（他の bot を import しない）。
Arbitrum では、公式の配信で引き取りが並んだのが見えたら、間隔を待たずにすぐ見に行く（FEED_ON）。
"""
import json
import math
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30          # 契約が無いとき（試算だけ）の間隔。契約があれば runner が続けて呼び、見る間隔は LOOK が決める
NO_COOL = True             # runner の側では間を空けない（チェーンごとの間隔は LOOK）
ENABLED = True
NAME = "fb_sweep_comet_arb"
RELAY = "http://127.0.0.1:8545/paper/"
EARNERS = ("0xf000042d2b48921c234f15d167e7874f594f303e", "0x48daab9f7ed6e3184c26d9ddaccc356d52d6237f", "0x473669bc4006c84b1dccb3f99151b61af49fc02d")

ZERO = "0x" + "0" * 40
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
UNI = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
PANCAKE = "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865"
# comets：base が換金できるお金（USDC・USDT・WETH）のものだけ。native_src：native の値段を読む (Comet, 資産)。mids：道の途中に使うトークン
# v3＝getPool(a,b,uint24)、cl＝getPool(a,b,int24)、alg＝poolByPair(a,b)。どれも集中流動性（契約が扱える形）だけ
CHAINS = {
    "arbitrum": {
        "comets": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0xa5edbdd9646f8dff606d7448e414884c7d905dca",
                   "0x6f7d514bbd4aff3bcd1140b7344b32f063dee486", "0xd98be00b5d27fc98112bde293e487f8d4ca57d07"),
        "weth": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
        "native_src": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"),
        "v3": (UNI, PANCAKE, "0x1af415a1eba07a4986a52b6f2e7de7003d82231e"), "cl": ("0x88a60ee77392577c355c0acb2a8d476d5a4ec03a",), "alg": ("0x1a3c9b1d2f0529d97f2afc5136cc23e58f1fd35b",),
        "mids": ("0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "0xaf88d065e77c8cc2239327c5edb3a432268e5831", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9",
                 "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8", "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f"),
        "min_usd": 1.0, "l1_number": True},
    "optimism": {
        "comets": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x995e394b8b2437ac8ce61ee0bc610d617962b214", "0xe36a30d249f7761327fd973001a32010b521b6fd"),
        "weth": "0x4200000000000000000000000000000000000006",
        "native_src": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x4200000000000000000000000000000000000006"),
        "v3": (UNI, "0x9c6522117e2ed1fe5bdb72bb0ed5e3f2bde7dbe0"), "cl": ("0xcc0bddb707055e04e497ab22a59c2af4391cd12f", "0xfeab42d90055db3a0616249f76b6002d72266778"), "alg": (),
        "mids": ("0x4200000000000000000000000000000000000006", "0x0b2c639c533813f4aa9d7837caf62653d097ff85", "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58",
                 "0x7f5c764cbc14f9669b88837ca1490cca17c31607", "0x68f180fcce6836688e9084f035309e29bf0a2095"),
        "min_usd": 1.0},
    "base": {
        "comets": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x46e6b214b524310239732d51387075e0e70970bf"),
        "weth": "0x4200000000000000000000000000000000000006",
        "native_src": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x4200000000000000000000000000000000000006"),
        "v3": ("0x33128a8fc17869897dce68ed026d694621f6fdfd", PANCAKE), "cl": ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", "0x9cb220581b91b0c83223012fe69688b92ad07a76"), "alg": (),
        "mids": ("0x4200000000000000000000000000000000000006", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf",
                 "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", "0x236aa50979d5f3de3bd1eeb40e81137f22ab794b"),
        "min_usd": 1.0},
}
# この単位が見るチェーン（2027-01-01 に Arbitrum を fb_sweep_comet_arb に分けた）。MOVED は、もう 1 本が見る分
MINE = {"fb_sweep_comet": ("base", "optimism"), "fb_sweep_comet_arb": ("arbitrum",)}[NAME]
MOVED = {c: CHAINS.pop(c) for c in tuple(CHAINS) if c not in MINE}
V3_FEES = (100, 500, 2500, 3000, 10000)
CL_TICKS = (1, 10, 50, 100, 200)

DRY_ADDR = "0x00000000000000000000000000000000000fc0e7"    # 試算で契約を仮に置く場所
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
MARKET_TTL, NET_TTL = 6 * 3600, 6 * 3600
WARM_SEC, WARM_PAIRS = 10, 6                    # 静かな間に、1 チェーンにつきこの秒数ごとに、この数の組の売り場を調べておく（在庫が出てから探すと最初の数秒を失う）
SIDE_POOLS, SIDE_SHARE = 2, 20                   # 片側だけに厚い売り場も残す数と、残す線（12-05 04:03 UTC の、10,498 ドルの場面の売り場は、これが無くて一覧に入っていなかった）
KEEP_POOLS, POOL_SHARE = 7, 200                 # 組ごとに残すプールの数と、いちばん深いプールの何分の 1 まで残すか
MAX_HOPS, NEAR = 3, 60                          # 道の段の数。値段を動かしながら選び直す道の数（見込みの大きい順）
COUNTS = (1, 2, 3, 4, 5, 6, 8)                  # 試す「道の本数」
SPREADS, PIECES, SPARE_WAYS = (8, 4, 2), 16, 2  # 在庫が売り場より小さい時：分けて配る道の本数、在庫を分ける数、1 本だけで試す「次に良い道」の数
WHOLE, WHOLE_HOPS = 0.99999, 0.985              # 1 本の道で買う割合の上限（値段を止める段が 1 段目の道・手前に別の段がある道）
PLAN_GAS = 45_000_000                           # まとめて試すときのガス
NO_PROFIT = 2 ** 255                            # 届かない最低の値打ち（まとめて試すとき）
GAS_ROOM, GAS_BASE = 1.05, 60_000               # 試算で契約が使ったガス → 取引全体のガス（始めの 21,000 と渡すデータの分）
KEEP_PAY, KEEP_ONE, KEEP_MORE = 60_000, 200_000, 30_000      # 契約がしめくくりのために残すガス（live/Contract.sol の PAY・ONE と同じ）と、ゆとり
GAS_GROW, GAS_LEAST = 3.0, 1.3          # ガスの枠：試算の何倍まで取るか・何倍取れれば「収まる」と言うか（払うのは使った分だけ。12-05 の同じ場面で、枠 1.2 倍 2,684 → 3 倍 4,197 ドル）
GAS_WEIGHT = 100.0                              # 警報の間、組を選ぶときのガス代 1 ドルの重さ。1 日の損の上限（成功のガス代も数える）で送れる本数が決まる日は、少しの上乗せのために道を足さず、次の機会に残す。
#                                                 12-05 の大口の 5 つの窓の再現では、重さ 1 と 100 で利益はほぼ同じ（7,187 → 7,179 ドル、見る時刻をずらした組で 7,182 → 7,171 ドル）、ガスは 5〜14% 減った。
#                                                 当たり 1 本ごとの、ガス 1 ドルあたりの利益は 0.7〜7,900 ドル（中央 30〜110 ドル）、5 つの窓の全体では 450〜530 ドル
FLOOR = 1.5                                     # 最低の値打ち＝ガス代の何倍か。見込みの割合では決めない（大きい在庫ほど、着くまでに動く）
GAS_FULL = {"arbitrum": 0.012, "optimism": 0.004, "base": 0.004}      # 送る財布のガスの残高（ETH）がこれより少なければ、利益の一部をガスに替えて足す
FILL_PART = 3                                   # 足すのは利益の 3 分の 1 まで
FILL_LOW = (0.5, 3, 50)                         # 残高が少ない間（LOW_GAS の本数分より少ない）に頼むのは、0.5 ドル・ガス代の 3 倍・利益の 50 分の 1 の、いちばん大きいものまで。着くまでに値打ちは何分の 1 にもなり、
                                                # 頼んだ額に届かないと 1 ドルも足されない（12-04 の再現：約 8 ドル受け取った当たりで補充 0 → 残高が尽きて、次の大口に送れなかった）
LOW_GAS = {"arbitrum": (20, 20)}                # (本数, 倍)：送る財布のガスが、いまのガス代でこの本数分より少ない間は、値打ちがガス代のこの倍以上の機会だけに使う（足りている時は、小さいものも今までどおり送る）
TX_WRAP = 130                                   # 署名など、データの外の分のバイト（12-05 の相手の取引 3 件の受領書で合わせた）
L1_ASK = {"arbitrum": ("0x000000000000000000000000000000000000006c", "getPricesInWei()", (), 1, 1),
          "optimism": ("0x420000000000000000000000000000000000000f", "getL1FeeUpperBound(uint256)", (1000,), 0, 1000),
          "base": ("0x420000000000000000000000000000000000000f", "getL1FeeUpperBound(uint256)", (1000,), 0, 1000)}      # データ 1 バイトの値段の窓口：(番地, 関数, 渡す値, 答えの何番目, 何バイト分か)
# 送る係（live/ai_live.py の execute・fees・fit_fee）が 1 回の費用をどう見込むか。値は live/limits.yaml の写し。上げ下げはここではしない
TX_LIMIT_USD = 5.0                              # x_per_tx_usd。これを超える見込みの取引は送られない
TX_ROOM = 0.999                                 # 送る係が上限に掛ける余り
GAS_CAP_GWEI = {"arbitrum": 5.0, "base": 2.0, "optimism": 2.0}
TX_GAS = {"arbitrum": 32_000_000, "optimism": 1 << 24, "base": 1 << 24}      # 取引 1 件のガスの枠の上限（チェーンの決まり）。超えると、見積もりが LowGas で取り消しになるか、送る係の枠が大きすぎて送れない。Arbitrum のデータ代の分は、この外
EST_OVER = 1.015                                # 見積もり（eth_estimateGas）が、要る量より多めに出る分（ノードの探し方の幅）
ASK_L1, ASK_SIZE = 1.1 * 8 / 7, (0.7, 250)      # Arbitrum の見積もりに入るデータ代：値段は 1.1 倍 ÷ 基本料金の 7/8、大きさは見込み（packed）× 0.7 ＋ 250 バイト（12-31 に 30 件で比べて、本当の大きさの 1.00〜1.16 倍）
FEE_HEADROOM = 1.15                             # 見てから送るまでに基本料金が上がる分（12-05 の Arbitrum は 1 秒で 約 7%、送るまで 0.6〜3.4 秒）
MAX_LOTS = 3                                    # 1 回に 1 チェーンで試算する在庫の数（大きい順）
SLOW_SEC = 3                                    # これより長くかかって、しかも読めなかったチェーンは、REST_SEC 休ませる
REST_SEC = 30
INTENT_REPEAT_SEC = 45                          # 同じ在庫がまだ黒字なら、この秒数ごとに依頼を出し直す（本番の回し方では REPEAT）
MAX_INTENTS = 3
RACE_BLOCKS = 5000                              # 在庫が減ったときに買い取りのログを見る幅の上限

SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"      # 送る財布の公開アドレス。ガスの残高を読むだけ（鍵は持たない）
LOOP_SEC = 3.0                                  # 本番の 1 回の長さ。依頼が出たらその場で返す
LOOK = {"arbitrum": (0.3, 2.5), "base": (0.5, 3.0), "optimism": (0.7, 3.0)}      # 在庫を見る間隔の秒数（警報の間, 静かな時）
LOOK_SLOW = (10.0, 30.0)
SHAKE, SHAKE_SEC = 0.006, 600.0                 # 自分が読んだ native・WETH の値段が、この秒数の間にこの割合以上動いたら、runner の警報を待たずに「警報の間」の間隔で見る
SEEN = {}                                       # チェーン → [(時刻, 値段)]（5 秒に 1 つ）
AGAIN_SEC = 0.15                                # 黒字の在庫がある間の、次に見るまでの秒数（送る係が 1 本出すのに 0.4 秒以上かかる）
REPEAT = ((60, 1.0), (600, 3.0), (1e18, 30.0))  # 最後に在庫が動いてからの秒数 → 依頼を出し直す間隔。送る係は 1 本ずつ、直前に同じ取引を試してから送る
DULL_FIRST, DULL_BIG, DULL_MAX = 0.5, 1.0, 30.0      # 黒字でない在庫を次に試すまで：0.5 秒から倍々に。大きい在庫（BIG_USD 以上）は警報の間 1 秒まで、ほかは 30 秒まで
BIG_USD = 5000.0
FEE_KEEP_SEC = 1.0

SESSION = requests.Session()
SESSION.mount(RELAY, requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=48))
BOOK_SEC = 3.0                                  # 在庫が動いていなければ、この秒数の間に出した依頼は、ほかの在庫の依頼と一緒にもう一度渡す
BOOK = {}                                       # 在庫の組 → (出した時刻, {在庫: その時の量}, 依頼)
NET, WALKS = {}, {}                             # 組 "チェーン|a|b" → (調べた時刻, [(プール, 種類, 手数料 ppm)])、道の一覧（組の中身が同じ間は使い回す）
JOBS, NEXT, ROWS, FEES = {}, {}, {}, {}         # 本番の回し方だけが使う：走っている仕事・次に見る時刻・最後の成績の行・ガスの値段（チェーンごと）
POOL = ThreadPoolExecutor(len(CHAINS))
CALLS = ThreadPoolExecutor(24)                  # 1 往復の中の、まとまりどうしを同時に聞く


# 12-31：Arbitrum では、公式の配信（中継の qd_feed。もう順番の決まった取引だけが流れてくる）で引き取り（absorb）が並んだのが見えたら、LOOK の間隔を待たずに在庫を見に行く
# （前後の数字と戻し方は notes/2026-12-31-1330-arb-fast-path.md）。配信が使えない時は、今までと同じ動きのまま
FEED_ON = frozenset({"arbitrum"})               # 空にすると、前の形（決まった間隔だけ）に戻る
FEED_WAIT_MS = 2500                             # 「並んだら知らせて」と中継に頼んで待つ長さ
WAKE_LOOKS, WAKE_SEC, WAKE_GAP = 16, 2.0, 0.01  # 起きた後、その取引のブロックの状態が読めるまで見直す回数と秒数の上限・見直す間の秒数
WAKE_MAX = 120                                  # 1 分に起きる回数の上限（番地が出てくるだけの関係の無い取引が続いても、読み取りを使い切らない）。12-05 のいちばん混んだ 1 分は、引き取りと他人の買いで 122 件
AT_TRIES, AT_GAP = 4, 0.03                      # 起きた時の試算で、まだそのブロックを持たない口に当たったら聞き直す回数・間の秒数
FEED, WAKE = {}, {}                             # 配信への問い合わせの控え・起きている間の目印（どちらもチェーンごと）
# 12-31：Base は 0.2 秒ごとのブロックで、割引が開いてから入るまで 0.4 秒なら 11,027 ドル、0.6 秒なら 2,978、0.8 秒なら 2,163、1.2 秒なら 192（12-03〜05 の再現。同じブロックで手数料の高い相手に負ける分は引いた。
# notes/2026-12-31-1900-base-validity-tx.md）。値段が動いている間と、黒字の線の近くに大きい在庫がある間は、決めた間隔ではなく、新しいブロックの知らせ（中継の qd_newHead）ごとに見る。
# 大きい在庫があれば、その売り場の値段も 1 回の読み取りで一緒に読み、もうけの見込みは手元で計算して、見込みがある時だけ試す（毎ブロック見ても、試すまでの往復は 1 回）
# 契約を置くチェーン（live/live.yaml の chains と同じ。テストが確かめる）。ほかのチェーンは、見つけて練習で測るだけで、依頼は出さない（fb_auction_comet_multi が出す）
PLACED = frozenset({"base", "arbitrum"} & set(MINE))
HEAD_ON = frozenset({"base"})                   # 空にすると、前の形（決まった間隔だけ）に戻る
HOT_USD, HOT_GAP, HOT_KEEP = 1000.0, -0.02, 5.0      # 急ぐ在庫：この額以上で、いちばん良い道の値段が割引の値段の 2% 下より上。最後にそう見えてから、この秒数の間は急ぐ
HEAD_WAIT_MS, HEAD_LOOKS, HEAD_SEC, HEAD_LATE = 1000, 3, 0.4, 3.0      # 知らせを待つ長さ、知らせのブロックの状態がまだ読めない時に見直す回数と秒数の上限、ブロックの時刻からこの秒数より遅れて届いた知らせの料金は使わない
POOL_USD, WIDE_SEC, HAVE, WIDE = 100.0, 1.5, {}, {}      # 売り場も一緒に読む在庫（この額以上）、その大きい読み取りを待つ秒数、チェーン → 前に見た時のその在庫、チェーン → (大きい読み取りが続けて失敗した回数, 休む期限)。売り場を全部足すと 1 回 61 KB を外へ送る（1 秒 5 回で 1 時間に 1.15 GB）
BAL_KEEP = 10.0                                 # 売り場が持っている額（売れる量の上限にだけ使う）を読み直す間隔
FEE_HOT = (5.0, 15.0, 1.0)                      # 急ぐ間の、チップ・残高・データの値段を裏で読み直す間隔と、使ってよい古さ、失敗した後に空ける秒数（基本料金は、知らせに付いてくる新しい値を使う）
HOT_MIN_USD, HOT_GROW, HOT_LOTS = 1.0, 1.1, 8      # 試して黒字でなかった在庫は、手元の見込みがこの額以上で、しかも前のこの倍に増えたら、休みを待たずに試し直す。先に手元で計算する在庫の数（大きい順。見込みのある物が無ければ、残りも）
HOT, GAPS, HELD, SHOT, FEE_JOB = {}, {}, {}, {}, {}      # チェーン → 急ぐ期限、在庫 → 黒字の線までの差、{売り場: (読んだ時刻, 持っている額 2 つ)}、最後に一緒に読んだ (ブロック, 売り場のいま)、費用の読み直し
FEED_POOL = ThreadPoolExecutor(max(1, len(FEED_ON | HEAD_ON)))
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


HOPS = "(address,uint8,address)[]"
LOT = "(address,address,uint256,uint256,(" + HOPS + ",uint8,uint32,uint32,uint32)[])[]"
FILL = "(address,address,uint256,uint256,uint256)"
SWEEP_T = [LOT, "uint256", "uint256", FILL]
S_SWEEP = sel("sweep(" + ",".join(SWEEP_T) + ")")
NO_FILL = (ZERO, ZERO, 0, 0, 0)
S_NEP = sel("NotEnoughProfit(uint256,uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_BLOCK = sel("getBlockNumber()")
S_BASE, S_SCALE, S_NUM, S_INFO = sel("baseToken()"), sel("baseScale()"), sel("numAssets()"), sel("getAssetInfo(uint8)")
S_STOCK, S_QUOTE, S_PRICE = sel("getCollateralReserves(address)"), sel("quoteCollateral(address,uint256)"), sel("getPrice(address)")
S_BALANCE, S_LIQ, S_FEE = sel("balanceOf(address)"), sel("liquidity()"), sel("fee()")
S_NOW = (sel("slot0()"), sel("globalState()"))       # プールの種類 0・1 の「いまの値段」
ARBSYS, S_ARBBLOCK = "0x0000000000000000000000000000000000000064", sel("arbBlockNumber()")
S_ABSORB = sel("absorb(address,address[])")
S_V3POOL, S_CLPOOL, S_ALGPOOL = sel("getPool(address,address,uint24)"), sel("getPool(address,address,int24)"), sel("poolByPair(address,address)")
T_BUY = "0x" + kec(b"BuyCollateral(address,address,uint256,uint256)").hex()
REVERT_KIND = {
    "0x" + S_NEP.hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("LowGas()").hex(): ("sim_revert_protocol", "LowGas"),
    "0x" + sel("NotOwner()").hex(): ("sim_revert_protocol", "NotOwner"),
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
    if chain in HEAD_ON and method == "eth_call" and max(HOT.get(chain, 0), TRY["hot"]) > clock():
        hdr = {**HDR, "X-QD-Hot": "1"}          # 急ぐ間の在庫と試算は、いちばん新しい口を先に使う（中継の HOT_CHAINS）
    try:
        r = SESSION.post(RELAY + chain, json=body, headers=hdr, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY + chain, json=body, headers=hdr, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(chain, to, data, frm=None, override=None, block="latest", gas=None, sec=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if gas:
        tx["gas"] = hex(gas)
    if frm:
        tx["from"] = frm
    # まとめて試すとき（ガスの上限つき）だけ長く待つ。sec：待つ秒数を呼ぶ側が決める時
    return bytes.fromhex(rpc(chain, "eth_call", [tx, block] + ([override] if override else []), timeout=sec or (12 if gas else 5))[2:])


def multicall(chain, calls, block="latest", size=150, sec=None):
    """まとめ読み。size 本ずつに分けて同時に聞く（待つのは 1 往復分）。"""
    parts = [[(c[0], bytes(c[1])) for c in calls[i:i + size]] for i in range(0, len(calls), size)]

    def ask(p):
        return list(decode(["(bool,bytes)[]"], call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, p]), block=block, sec=sec))[0])
    return [x for r in (map(ask, parts) if len(parts) < 2 else CALLS.map(ask, parts)) for x in r]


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


def read_stock(chain, m, block="latest", pools=None):
    """→ (ブロック, native のドル, WETH のドル, {"comet|資産": 在庫}, {"comet|資産": 値段の答え}, {在庫が読めなかった "comet|資産"})。1 回のまとめ読み。
    pools（売り場の一覧）を渡すと、そのいまの値段も同じ読み取りで読み、SHOT に置く（plan が使う）。"""
    src, tok = CHAINS[chain]["native_src"]
    keys = [(c, a) for c, v in m["comets"].items() for a in v["assets"]]
    # WETH の値段：その資産を持つ Comet のうち、ドル建て（base が WETH でない）ものから読む
    weth = CHAINS[chain]["weth"]
    wsrc = next((c for c, v in m["comets"].items() if v["base"] != weth and weth in v["assets"]), None)
    # Arbitrum は契約の中の block.number が Ethereum の番号になる（12-23 に 26,690,938 と返った）ので、Arbitrum の番号を返す窓口に聞く
    calls = [(ARBSYS, S_ARBBLOCK) if CHAINS[chain].get("l1_number") else (MULTICALL3, S_BLOCK), (src, S_PRICE + words(m["comets"][src]["assets"][tok]["feed"]))]
    calls.append((wsrc, S_PRICE + words(m["comets"][wsrc]["assets"][weth]["feed"])) if wsrc else calls[1])
    more, old = pool_calls(chain, pools) if pools else ([], [])
    r = multicall(chain, calls + [(c, S_STOCK + words(a)) for c, a in keys]
                  + [(c, S_QUOTE + words(a, quote_unit(chain, m["comets"][c])[0])) for c, a in keys] + more, block, **({"size": 1000, "sec": WIDE_SEC} if more else {}))
    if not all(good(x) for x in r[:3]):
        raise RpcError({"message": "stock unreadable"})
    if more:
        r, tail = r[:-len(more)], r[-len(more):]
        SHOT[chain] = (word_int(r[0][1]), pool_rows(chain, pools, old, tail))
    return (word_int(r[0][1]), word_int(r[1][1]) / 1e8, word_int(r[2][1]) / 1e8,
            {f"{c}|{a}": word_int(x[1]) for (c, a), x in zip(keys, r[3:]) if good(x) and word_int(x[1]) > 0},
            {f"{c}|{a}": word_int(x[1]) for (c, a), x in zip(keys, r[3 + len(keys):]) if good(x)},
            {f"{c}|{a}" for (c, a), x in zip(keys, r[3:]) if not good(x)})


def lots_of(chain, m, stock, weth_usd, quotes):
    """在庫のドルと、割引の値段 cost（担保の最小単位 1 つを買うのに払う base の最小単位）。大きい順。"""
    out = []
    for k, have in stock.items():
        c, a = k.split("|")
        v, q = m["comets"][c], quotes.get(k, 0)
        if q:
            unit, usd = quote_unit(chain, v)
            out.append({"key": k, "comet": c, "asset": a, "base": v["base"], "scale": v["scale"], "stock": have, "cost": unit / q,
                        "usd": (usd or weth_usd) * have / q, "base_usd": 1.0 if usd else weth_usd})
    return sorted(out, key=lambda x: -x["usd"])


# ---------- 売り場の網と道 ----------

def pair(a, b):
    return tuple(sorted((a, b)))


def tokens_of(chain, asset, base):
    return [asset] + [t for t in CHAINS[chain]["mids"] if t not in (asset, base)] + [base]


def pairs_of(chain, asset, base):
    ts = tokens_of(chain, asset, base)
    return [pair(a, b) for i, a in enumerate(ts) for b in ts[i + 1:]]


def load_pairs(chain, pairs, block="latest"):
    """組ごとの集中流動性のプールを調べて NET に置く。大きい番地の側の残高がいちばん多いものの 1/POOL_SHARE より多いものを、多い順に KEEP_POOLS 個まで。"""
    cfg, asks = CHAINS[chain], []
    for a, b in pairs:
        qs = [(f, S_V3POOL + words(a, b, x)) for f in cfg["v3"] for x in V3_FEES] + [(f, S_CLPOOL + words(a, b, x)) for f in cfg["cl"] for x in CL_TICKS]
        asks += [((a, b), q) for q in qs + [(f, S_ALGPOOL + words(a, b)) for f in cfg["alg"]]]
    found = {p: [] for p in pairs}
    for (p, _), x in zip(asks, multicall(chain, [q for _, q in asks], block)):
        at = word_addr(x[1]) if good(x) else ZERO
        if at != ZERO and at not in found[p]:
            found[p].append(at)
    flat = [(p, at) for p, xs in found.items() for at in xs]
    r = multicall(chain, [q for p, at in flat for q in ((p[1], S_BALANCE + words(at)), (at, S_FEE), (at, S_NOW[1]), (p[0], S_BALANCE + words(at)))], block) if flat else []
    rows = {p: [] for p in pairs}
    for i, (p, at) in enumerate(flat):
        bal, fee, alg, low = r[4 * i:4 * i + 4]
        kind, ppm = (1, word_int(alg[1], 2)) if alg[0] and len(alg[1]) >= 96 else (0, word_int(fee[1]) if good(fee) else 3000)
        rows[p].append((word_int(bal[1]) if good(bal) else 0, (at, kind, ppm), word_int(low[1]) if good(low) else 0))
    for p, xs in rows.items():
        top, low = max([x for x, _, _ in xs] + [0]), max([y for _, _, y in xs] + [0])
        deep = [v for x, v, _ in sorted(xs, key=lambda z: -z[0]) if x > top / POOL_SHARE][:KEEP_POOLS]
        side = [v for x, v, y in sorted(xs, key=lambda z: -z[2]) if y > low / SIDE_SHARE and v not in deep][:SIDE_POOLS]      # 小さい番地の側だけに厚い売り場。大きい番地の側の残高だけで選ぶと落ちる
        NET[(chain, *p)] = (clock(), deep + side)


def warm(chain, m, now):
    """静かな間に、まだ調べていない（か、いちばん古い）組の売り場を調べる。→ (調べた組, 全部の組)"""
    keys = list(dict.fromkeys(p for v in m["comets"].values() for a in v["assets"] for p in pairs_of(chain, a, v["base"])))
    old = sorted((NET.get((chain, *p), (0,))[0], p) for p in keys)[:WARM_PAIRS]
    todo = [p for t, p in old if now - t >= NET_TTL]
    if todo and now - NET.get((chain, "warm"), (0,))[0] >= WARM_SEC:
        NET[chain, "warm"] = (now, None)
        load_pairs(chain, todo)
    return sum((chain, *p) in NET for p in keys), len(keys)


def pools_of(chain, lots):
    """この在庫たちの道に使うプール：{番地: (小さい番地, 大きい番地, 種類, 手数料)}。まだ調べていない組は、その場で全部調べる。"""
    pairs = list(dict.fromkeys(p for x in lots for p in pairs_of(chain, x["asset"], x["base"])))
    miss = [p for p in pairs if (chain, *p) not in NET]
    if miss:
        load_pairs(chain, miss)
    return {at: (*p, kind, ppm) for p in pairs for at, kind, ppm in NET[(chain, *p)][1]}


def known_pools(chain, m, only=None):
    """もう調べてある売り場（pools_of と同じ形）。only（"comet|資産" の集まり）があれば、その在庫の道に使う分だけ。まだの組は、ここでは調べない（plan が、その在庫の分だけ調べる）。"""
    pairs = dict.fromkeys(p for c, v in m["comets"].items() for a in v["assets"] if only is None or f"{c}|{a}" in only for p in pairs_of(chain, a, v["base"]))
    return {at: (*p, kind, ppm) for p in pairs for at, kind, ppm in NET.get((chain, *p), (0, []))[1]}


def pool_calls(chain, pools):
    """売り場のいまを読む呼び出し：値段と流動性は全部、持っている額は BAL_KEEP 秒より前に読んだものだけ。→ (呼び出し, 額を読み直す売り場)"""
    old = [at for at in pools if clock() - HELD.setdefault(chain, {}).get(at, (-1e18,))[0] > BAL_KEEP]
    return [q for at, (_, _, kind, _) in pools.items() for q in ((at, S_NOW[kind]), (at, S_LIQ))] + [(t, S_BALANCE + words(at)) for at in old for t in pools[at][:2]], old


def pool_rows(chain, pools, old, r):
    """pool_calls の答え → {番地: (√値段, 流動性, 小さい番地の側の残高, 大きい番地の側の残高, 手数料 ppm)}（read_pools と同じ形）。値段か流動性が無いものは入れない。"""
    out, n, num = {}, 2 * len(pools), lambda x: word_int(x[1]) if good(x) else 0
    for i, at in enumerate(old):
        HELD[chain][at] = (clock(), num(r[n + 2 * i]), num(r[n + 2 * i + 1]))
    for i, (at, (_, _, kind, ppm)) in enumerate(pools.items()):
        px, liq, now = num(r[2 * i]), num(r[2 * i + 1]), r[2 * i][1]
        if px and liq:
            out[at] = (px / 2 ** 96, liq, *HELD[chain][at][1:], word_int(now, 2) if kind == 1 and len(now) >= 96 else ppm)      # Algebra の手数料は動くので、いまの値を使う
    return out


def read_pools(chain, pools, block="latest"):
    """プールのいま：{番地: (√値段, 流動性, 小さい番地の側の残高, 大きい番地の側の残高, 手数料 ppm)}。1 往復。値段か流動性が無いものは入れない。"""
    ps = list(pools.items())
    r = multicall(chain, [q for at, (a, b, kind, _) in ps for q in ((at, S_NOW[kind]), (at, S_LIQ), (a, S_BALANCE + words(at)), (b, S_BALANCE + words(at)))], block)
    out = {}
    for i, (at, (_, _, kind, ppm)) in enumerate(ps):
        v, now = [word_int(x[1]) if good(x) else 0 for x in r[4 * i:4 * i + 4]], r[4 * i][1]
        if v[0] and v[1]:
            out[at] = (v[0] / 2 ** 96, v[1], v[2], v[3], word_int(now, 2) if kind == 1 and len(now) >= 96 else ppm)      # Algebra の手数料は動くので、いまの値を使う
    return out


def walks(chain, pools, asset, base):
    """asset → base の道の一覧 [[(プール, 種類, 次のトークン)…]…]（MAX_HOPS 段まで）。"""
    ts, edge = tokens_of(chain, asset, base), {}
    for at, (a, b, kind, _) in pools.items():
        if a in ts and b in ts:
            edge.setdefault((a, b), []).append((at, kind, b))
            edge.setdefault((b, a), []).append((at, kind, a))
    key, had = (chain, asset, base), WALKS.get((chain, asset, base))
    if had and had[0] == edge:
        return had[1]
    out = []

    def go(t, path):
        if path and t == base:
            out.append(path)
            return
        for b in ts:
            if b in (t, asset) or any(h[2] == b for h in path) or (len(path) == MAX_HOPS - 1 and b != base):
                continue
            for h in edge.get((t, b), []):
                go(b, path + [h])
    go(asset, [])
    WALKS[key] = (edge, out)
    return out


def best_paths(now, ways, asset, cost, stock, most, seen=None):
    """在庫を売る道の組を作る。ways：道の一覧、cost：割引の値段（担保 1 単位あたりの base）。→ [[(hops, pivot, cut, part, share)…]…]（契約に渡す形。どの組が良いかは試算で決める）
    道の値段の差 gain に対して、各段は売った量に比例して値段が悪くなる（和 total）ので、gain ÷ (2 × total) だけ売ると利益が最大になる。プールが実際に持っている額の 9 割までしか売らない。
    1 本選ぶたびに、その道で売った分だけプールの値段と残高を動かしてから、次を選ぶ（同じプールを通る道を、2 回数えない）。
    在庫が売り場より小さい（道を選びきる前に在庫が無くなる）時は、在庫を細かく分け、1 つずつ、その時いちばん高く売れる道に足した組も作る。1 本目が通らない時のために、次に良い道だけの組も作る。"""
    keep = {at: 1 - v[4] / 1e6 for at, v in now.items()}
    fresh = lambda: {at: list(v[:4]) for at, v in now.items()}  # noqa: E731

    def value(px, path, left):
        """→ (見込みの利益, 売る量, 値段の上限を掛ける段, 進める割合 ppm)"""
        rate, t, move, room = 1.0, asset, [], []
        for at, _, b in path:
            s, liq, low, high = px[at]
            up = t < b
            out = (s * s if up else 1 / (s * s)) * keep[at]                  # この段で 1 渡すと受け取れる量（手数料の後）
            move.append(rate * keep[at] / (liq / s if up else liq * s))      # 担保 1 単位あたりの値動き
            room.append((high if up else low) * 0.9 / out / rate)            # この段が持っている額で受けられる担保の量
            rate, t = rate * out, b
        gain, total = rate / cost - 1, sum(move)
        if gain <= 0:
            return gain, 0.0, 0, 0                                           # もうけは無い（0 以下の数で、黒字の線までの差を返す）
        x, cap = gain / (2 * total), min(room)
        k = room.index(cap) if cap < x else move.index(max(move))
        x = min(x, cap, left)
        return x * cost * (gain - total * x), x, k, max(1, min(1_000_000, int(1e6 * move[k] / total)))

    def sell(px, path, x):
        t = asset
        for at, _, b in path:
            v, d = px[at], x * keep[at]
            s, liq = v[0], v[1]
            if t < b:
                v[0] = 1 / (1 / s + d / liq)
                out = liq * (s - v[0])
                v[2], v[3] = v[2] + x, v[3] - out
            else:
                v[0] = s + d / liq
                out = liq * (1 / s - 1 / v[0])
                v[3], v[2] = v[3] + x, v[2] - out
            x, t = out, b

    def way(path, v, share=1.0):
        """契約に渡す形。share はその番に残っている在庫のうちの割合。契約は払う額を切り上げるので全部は買えず、値段を止める段の手前に別の段があると、その手数料の分だけ余計に要る。"""
        return [tuple(h) for h in path], v[2], round(sum(1e6 * (1 - keep[h[0]]) for h in path)), v[3], int(1e6 * min(share, WHOLE_HOPS if v[2] else WHOLE))

    def spread(paths, n):
        """在庫を PIECES に分け、その時いちばん高く売れる道に 1 つずつ足す（道は n 本まで）。→ [(道, 量)]（多い順）"""
        px, got, one = fresh(), {}, stock / PIECES
        for _ in range(PIECES):
            v, i = max((value(px, p, one)[:2], -i) for i, p in enumerate(paths) if len(got) < n or i in got)
            if v[0] <= 0:
                break
            got[-i] = got.get(-i, 0.0) + v[1]
            sell(px, paths[-i], v[1])
        return sorted(((paths[i], x) for i, x in got.items()), key=lambda r: -r[1])

    px = fresh()
    rank = sorted(((value(px, p, stock)[0], -i) for i, p in enumerate(ways)), reverse=True)
    near, left, out, gains = [ways[-i] for v, i in rank[:NEAR] if v > 0], stock, [], 0.0
    first = [way(p, value(px, p, stock)) for p in near[:SPARE_WAYS + 1]]
    while near and len(out) < most and left > stock * 1e-9:
        v, i = max((value(px, p, left), -i) for i, p in enumerate(near))
        if v[0] <= 0:
            break
        out.append(way(near[-i], v))
        sell(px, near[-i], v[1])
        left -= v[1]
        gains += v[0]
    if seen is not None:
        seen += [gains, min(rank[0][0], 0.0) if rank else -1.0]              # 手元の見込み（base の最小単位。ガス代の前）と、黒字の線までの差（0 か、マイナスの割合）
    sets = [out[:n] for n in COUNTS if n <= len(out)]
    if len(out) < most and left <= stock * 1e-9:
        sets += [[w] for w in first if [w] not in sets]
        paths = near
        for n in SPREADS:
            got, px, rest, row = spread(paths, n), fresh(), stock, []
            for i, (p, x) in enumerate(got):
                v = value(px, p, x)
                row.append(way(p, v, x / rest if i < len(got) - 1 else 1.0))      # 最後の道は、残り全部
                sell(px, p, v[1])
                rest -= x
            if len(row) > 1 and row not in sets:
                sets.append(row)
            paths = [p for p, _ in got]                                      # 少ない本数の組は、選ばれた道の中から作る（計算を軽くするため）
            if len(paths) < 2:
                break
    return sets


def plan(chain, lots, block="latest"):
    """在庫ごとに、試す道の組。→ [(在庫の行, [[道…]…])]。売り場の値段は、全部の在庫の分を 1 往復で読む。"""
    pools, out = pools_of(chain, lots), []
    shot = SHOT.get(chain) if lots[0].get("shot") else None      # 在庫と一緒に読んだ売り場のいま（同じブロック）。足りない売り場があれば、いつもどおり読む
    now = shot[1] if shot and shot[0] == lots[0]["head"] and set(pools) <= lots[0]["shot"] else read_pools(chain, pools, block)
    for x in lots:
        ways, seen = [p for p in walks(chain, pools, x["asset"], x["base"]) if all(h[0] in now for h in p)], []
        out.append((x, best_paths(now, ways, x["asset"], x["cost"], x["stock"], COUNTS[-1], seen)))
        x["est"], x["gap"] = seen[0] * x["base_usd"] / x["scale"], seen[1]
        GAPS[f"{chain}|{x['key']}"] = x["gap"]
    return out


# ---------- 試算 ----------

def dry_override(chain, owner=None):
    """契約を仮のアドレスに置く state override（owner・weth は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word("0x0"): word(owner or DRY_OWNER), word("0x1"): word(CHAINS[chain]["weth"])}}}


def sweep_data(lots, need=NO_PROFIT, min_gas=0, fill=NO_FILL):
    """本番で送るのと同じ calldata。lots：[(在庫の行, [道…])]。値打ちは 100 万分の 1 ドルで数える。
    fill の最後（補充で払う分の上限）は、契約には need を足して渡す：owner に渡る額が、補充の後も need を下回らない時だけ補充する。"""
    rows = [(x["comet"], x["asset"], x["scale"] * 10 ** 6, int(x["base_usd"] * 1e24 / x["scale"]), ps) for x, ps in lots]
    return S_SWEEP + encode(SWEEP_T, [rows, need, min_gas, (*fill[:4], need + fill[4]) if fill[2] else NO_FILL])


def packed(d):
    """圧縮した後の、データのだいたいの大きさ（バイト）。32 バイトの語ごとに、初めて出た語は 0 でない部分＋4、前に出た語は 3 と数える。
    zlib より大きめに出る（plan が作る形の 1,042 件で 1.18〜1.57 倍、中央 約 1.35 倍）＝データの費用を多めに見る側。"""
    seen, n = set(), 4
    for i in range(4, len(d), 32):
        w = d[i:i + 32]
        n += 3 if w in seen else len(w.lstrip(b"\0")) + 4
        seen.add(w)
    return n


def try_at(chain, head, calls, **k):
    """calls を 1 回の読み取りにまとめて試す。→ [(通ったか, 中身)…]。
    head（配信で起きて在庫を見た時のブロック）があれば、答えた口の番号も一緒に聞き、まだそのブロックを持たない口に当たったら聞き直す（在庫が無いと答えるので、取れるものを見送ってしまう）。"""
    ask = ([(ARBSYS, S_ARBBLOCK) if CHAINS[chain].get("l1_number") else (MULTICALL3, S_BLOCK)] if head else []) + calls
    for left in range(AT_TRIES if head else 0, -1, -1):
        r = decode(["(bool,bytes)[]"], call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, ask]), **k))[0]
        if not head:
            return r
        if not good(r[0]) or word_int(r[0][1]) >= head:
            return r[1:]
        if left:
            time.sleep(AT_GAP)
    raise RpcError({"message": "state lag"})      # どの口も、まだそのブロックを持たない：黒字でないのではなく、通信の失敗として扱う（すぐ見直す）


def probe(chain, jobs, reverts, block="latest"):
    """jobs：[[組…]…]。内側は 1 回の読み取りにまとめ、外側どうしは同時に聞く。組は [(在庫の行, [道…])…]。
    届かない最低の値打ちを渡すので、どれも取り消され（互いに影響しない）、取り消しの中身から値打ちとガスが分かる。owner の欄だけ、読み取りの中で Multicall3 に置き換える。
    → [{"lots", "value"（ドル）, "used"（契約が使ったガス）, "size"（圧縮した後のデータの大きさ、バイト）}]"""
    override = dry_override(chain, MULTICALL3)

    def ask(js):
        ds = [sweep_data(j) for j in js]
        try:
            return list(zip(js, ds, try_at(chain, max(x.get("head", 0) for j in js for x, _ in j), [(DRY_ADDR, x) for x in ds], override=override, block=block, gas=PLAN_GAS)))
        except RpcError as e:
            if len(js) > 1 and ("gas" in str(e).lower() or "timeout" in str(e).lower()):       # 重すぎる → 半分に割る
                return ask(js[:len(js) // 2]) + ask(js[len(js) // 2:])
            reverts.append(classify_revert(e))
            return []
    out = []
    for j, d, (_, r) in (z for part in (map(ask, jobs) if len(jobs) < 2 else CALLS.map(ask, jobs)) for z in part):
        if bytes(r[:4]) == S_NEP and len(r) >= 100:
            out.append({"lots": j, "value": word_int(r[4:]) / 1e6, "used": word_int(r[4:], 2), "size": packed(d) + TX_WRAP})
        else:
            reverts.append(classify_revert(RpcError({"message": "execution reverted", "data": "0x" + bytes(r).hex()})))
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


def least_price(base, tip, cap):
    """送る係が下げられる、いちばん安い 1 ガスの値段（wei）。基本料金 × 1.125 ＋ チップ。基本料金 × 2 ＋ チップ が gwei の上限に当たる時は、上限の値段のまま下げない。"""
    return cap if cap is not None and base * 2 + tip >= cap else base * 9 // 8 + tip


def fits(gas, fee, px, headroom=FEE_HEADROOM):
    """基本料金が headroom 倍に上がっても、送る係の見込みが 1 回の上限に収まるか。fee の 4 つ目（送る財布の残高、wei）があれば、残高にも収まるか。"""
    base, tip = int(fee[0] * headroom), fee[1]
    if len(fee) > 3 and fee[3] is not None and int(gas * 1.2) * least_price(base, tip, fee[2]) > fee[3]:
        return False
    return send_cost(gas, (base, tip, fee[2]), px) <= TX_LIMIT_USD


def saves(chain, g, fee, px):
    """送る財布のガスが少ない間、この組を見送って次の機会に残すか。残高が読めない時は見送らない（送る係が直前に残高を確かめる）。"""
    (sends, times), bal = LOW_GAS.get(chain, (0, 0)), fee[3]
    return bal is not None and bal / 1e18 * px < sends * g["cost"] and g["value"] < times * g["cost"]


def read_fee(chain):
    """→ (基本料金, チップ, 上限, 送る財布の残高, データ 1 バイトの値段)（wei）。基本料金が読めなければガス価格で代える。残高が読めなければ None、データの値段が読めなければ 0。本番の回し方では FEE_KEEP_SEC の間使い回す。"""
    t, v = FEES.get(chain, (0.0, None))
    if v and live_ctx() and clock() - t < FEE_KEEP_SEC:
        return v
    to, name, args, k, per = L1_ASK[chain]

    def ask(method, *params):
        try:
            return rpc(chain, method, list(params))
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(5) as ex:
        price, blk, tip, bal, l1 = (ex.submit(ask, *q) for q in (("eth_gasPrice",), ("eth_getBlockByNumber", "latest", False), ("eth_maxPriorityFeePerGas",), ("eth_getBalance", SENDER, "latest"),
                                                                 ("eth_call", {"to": to, "data": "0x" + (sel(name) + words(*args)).hex()}, "latest")))
        price, blk, tip, bal, l1 = price.result(), blk.result(), tip.result(), bal.result(), bytes.fromhex((l1.result() or "0x")[2:])
    base = (blk or {}).get("baseFeePerGas") or price
    if not base:
        raise RpcError({"message": "timed out: gas price"})
    v = int(base, 16), int(tip or "0x0", 16), int(GAS_CAP_GWEI[chain] * 1e9), int(bal, 16) if bal else None, word_int(l1, k) // per
    FEES[chain] = (clock(), v)
    return v


def fee_soon(chain, base):
    """急ぐ間の費用。基本料金は、新しいブロックの知らせに付いてきたもの（base）、ほかは少し前に裏で読んだ値。どちらかが無ければ None（いつもどおり聞く）。古くなってきたら、裏で読み直しておく。"""
    (t, v), job = FEES.get(chain, (0.0, None)), FEE_JOB.get(chain)
    if clock() - t >= FEE_HOT[0] and (not job or (job[1].done() and clock() - job[0] >= FEE_HOT[2])):
        FEE_JOB[chain] = clock(), CALLS.submit(read_fee, chain)
    return (base, *v[1:]) if v and base and clock() - t < FEE_HOT[1] else None


def top_up(chain, g, fee, px):
    """利益の一部をガスに替えて足す分（契約の Fill。最後は、払う分の上限を 100 万分の 1 ドルで数えたもの）。
    残高が GAS_FULL の半分より多いとき・利益が小さいとき・足すと最低の値打ちに届かなくなるときは何もしない。"""
    full, bal = GAS_FULL.get(chain, 0), fee[3]
    x = max((x for x, _ in g["lots"]), key=lambda x: x["usd"])
    usd, least, each = 0, 1, g["value"] / len(g["lots"])
    if bal is not None and bal / 1e18 <= full / 2:
        usd = min((full - bal / 1e18) * px, each / FILL_PART)
        if bal / 1e18 * px < LOW_GAS.get(chain, (0, 0))[0] * g["cost"]:
            least = FILL_LOW[0]
            usd = min(usd, max(least, FILL_LOW[1] * g["cost"], each / FILL_LOW[2]))
    pay = int(usd * 1.03e6) + 1
    if usd < least or g["value"] - pay / 1e6 < FLOOR * g["cost"]:
        return NO_FILL
    weth, amount = CHAINS[chain]["weth"], int(usd / px * 1e18)
    if x["base"] == weth:
        return weth, ZERO, amount, 0, pay
    ps = NET.get((chain, *pair(x["base"], weth)), (0, []))[1]
    return (x["base"], ps[0][0], amount, int(usd * 1.03 / x["base_usd"] * x["scale"]), pay) if ps else NO_FILL


def room(fee, px, headroom=FEE_HEADROOM):
    """送る係の 1 回の上限と、送る財布の残高に収まる、いちばん大きいガス（見積もりの量。送る係はその 1.2 倍を枠にする）。基本料金が headroom 倍に上がっても収まる量。"""
    base, tip, cap, bal = fee[:4]
    wei = TX_LIMIT_USD * TX_ROOM / px * 1e18
    return int(min(wei, wei if bal is None else bal) / least_price(int(base * headroom), tip, cap) / 1.2)


def weigh(chain, g, fee, px):
    """試した組 g に、費用・純益・ガスの枠（min_gas）・補充（fill）・送る係の上限とチェーンの 1 件の上限に収まるか（fit：2＝基本料金が FEE_HEADROOM 倍になっても、1＝いまの値段なら、0＝収まらない）を足す。
    着くまでに売り場の値段が動くと、売る量が増えてガスも増える（12-05 の大口は、着いた時に 2,696 ドル取れたのに、枠が 1.2 倍で足りず全部取り消しになった）。払うのは使った分だけなので、
    枠は上限と残高の許す所まで（GAS_GROW 倍まで）広く取る。売る量には上限を付けない（付けると、同じ場面で 4,197 → 3,607 ドルに減った）。"""
    base, tip, cap, bal, byte = fee
    wei, more, ask = byte * g["size"], 0, 0                      # データを Ethereum に置く分。Optimism・Base では別に引かれる
    if chain == "arbitrum":                                      # Arbitrum ではガスの量として数えられる。送る係が枠の元にする見積もりの分（ask）は、払う分（more）の 1.1〜1.8 倍
        more, ask, wei = wei // max(base, 1), int(byte * ASK_L1 * (g["size"] * ASK_SIZE[0] + ASK_SIZE[1]) / max(base, 1)), 0
    g["gas"] = int(g["used"] * GAS_ROOM) + GAS_BASE + more
    g["cost"] = (g["gas"] * (base + tip) + wei) / 1e18 * px
    g["net"] = g["value"] - g["cost"]
    have, top = (base, tip, cap, None if bal is None else bal - wei), TX_GAS[chain] / 1.2 / EST_OVER - 100_000      # top：送る係の枠（見積もりの 1.2 倍）が、1 件の上限に収まる量
    for g["fill"] in dict.fromkeys((top_up(chain, g, fee, px), NO_FILL)):      # 補充の分のガスが上限か残高に入らなければ、補充なしで
        rest = KEEP_PAY * (len(g["lots"]) + 1) + KEEP_MORE + (KEEP_ONE if g["fill"] != NO_FILL else 0)
        least = g["used"] + rest + GAS_BASE
        grow = min(GAS_GROW, (min(room(have, px) - ask, top) - GAS_BASE - rest) / g["used"])
        g["fit"] = 2 if grow >= GAS_LEAST else 1 if least <= top and fits(least + ask, have, px, 1) else 0
        if g["fit"]:
            break
    grow = max(grow, 1.0)
    g["min_gas"] = int(g["used"] * grow) + rest
    g["limit"] = g["min_gas"] + GAS_BASE + ask
    return g


def simulate(chain, lots, native_usd, fee, reverts, block="latest", weight=1.0, plans=None):
    """在庫をまとめて試す（plans：もう作ってある計画）。→ ({在庫の鍵: その在庫だけのいちばん良い組}, 全部の中でいちばん良い組 か None)。
    いちばん良い＝送る係の上限に（基本料金が FEE_HEADROOM 倍になっても）収まるものの中で、値打ち − ガス代 × weight が最大のもの。ガス代の後に残らないものは選ばない。"""
    plans = [(x, sets) for x, sets in plans or plan(chain, lots, block) if sets]
    got, best = probe(chain, [[[(x, ps)] for ps in sets] for x, sets in plans], reverts, block) if plans else [], {}
    fee = fee() if got else None
    rank = lambda g: (g["fit"] if g["net"] > 0 else -1, g["value"] - g["cost"] * weight)  # noqa: E731
    for g in got:
        k = weigh(chain, g, fee, native_usd)["lots"][0][0]["key"]
        if g["net"] > 0 and (k not in best or rank(g) > rank(best[k])):
            best[k] = g
    top = sorted(best.values(), key=rank, reverse=True)
    more = [[y for g in top[:n] for y in g["lots"]] for n in range(2, len(top) + 1)]      # いちばん良い組に、ほかの在庫のいちばん良い組を足す（1 本で済めばガスの始めの分が 1 回で済み、番も待たない）
    top += [weigh(chain, g, fee, native_usd) for g in (probe(chain, [more], reverts, block) if more else [])]
    return best, max(top, key=rank) if top else None


def real_gas(chain, data, block="latest"):
    """本番と同じ取引のガスの見積もり（Arbitrum では、データを Ethereum に置く分も入る）。→ ガスか、試算が通らなかった理由（RpcError）"""
    try:
        return int(rpc(chain, "eth_estimateGas", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}, block, dry_override(chain)]), 16)
    except RpcError as e:
        return e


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
    state["dull"][ek] = {"n": n, "usd": lot["usd"], "next": round(now + min(DULL_FIRST * 2 ** n, top), 2), **({"est": lot["est"]} if "est" in lot else {})}


def idle(state, ek, lot, sets, now):
    """知らせごとに見る時：この在庫を、いまは試さなくてよいか（売り場の値段は毎回読んであるので、手元の見込みで決める）。見込みが無い（sets が空）か、黒字でなかった後の休みの間で、見込みがあまり増えていない時。"""
    d = state.setdefault("dull", {}).get(ek)
    if not sets:
        state["episodes"].pop(ek, None)          # 機会は閉じた。次に見込みが出たら、すぐ試す
        if d:
            state["dull"][ek] = {**d, "est": 0.0}
        return True
    return bool(d) and now < d["next"] and lot["est"] < max(HOT_MIN_USD, d.get("est", 0.0) * HOT_GROW)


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


def look_stock(chain, m, w, res, pools=None):
    """在庫を見る（pools を渡すと、売り場のいまも一緒に）。w（起きた目印）があれば、そのブロックの状態が読めるまで、短い間隔で見直す（上限まで来たら、いま読めた分で進む）。
    1 度でも読めた後の失敗では、読めた在庫を捨てない（少し空けて見直し、だめなら前の答えで進む）。1 回目から読めない時は、前と同じく失敗。
    売り場も一緒の大きい読み取りが失敗したら、続きと、しばらくの間（WIDE）は、在庫だけを読む（売り場は、要る分だけを plan が読む）。"""
    r, first, lost, began = None, 0.0, 0.0, clock()
    while True:
        gap = WAKE_GAP
        if w:
            w["left"] -= 1
        try:
            r = read_stock(chain, m, **({"pools": pools} if pools else {}))
            if pools:
                WIDE.pop(chain, None)
        except Exception:  # noqa: BLE001
            if pools:
                n = WIDE.get(chain, (0, 0.0))[0] + 1
                pools, WIDE[chain] = None, (n, clock() + min(2.0 ** (n - 1), 30.0))
                res["relook"] = lost = 0.0 if first else clock() - began      # 大きい読み取りが待たせた分で、このチェーンを休ませない（job）
                if r is None and w["left"] > 0 and clock() < w["until"]:
                    continue                     # すぐ、在庫だけで読み直す
            if r is None:
                raise
            gap = 0.1
        first = first or clock()                 # はじめて読めた時刻
        if not w or r[0] >= w["n"] or w["left"] <= 0 or clock() >= w["until"]:
            break
        time.sleep(gap)
    if w:
        res["relook"] = lost + clock() - first   # 1 度読めた後の見直しの分。休ませるかを決める SLOW_SEC には数えない（job）。配信が無い時と同じ物差しになる
        if WAKE.get(chain) is w:                 # 見ている間に次の知らせが来ていたら、それは残す
            WAKE.pop(chain, None)
        w.update(look_ms=round((clock() - w["t"]) * 1000), tries=(HEAD_LOOKS if "fee" in w else WAKE_LOOKS) - w["left"], read=r[0] >= w["n"])
    return r


def one_chain(state, chain, t0, res):
    ctx = live_ctx()
    live, alert = ctx is not None, bool((ctx or {}).get("alert") or (ctx or {}).get("crash"))
    m = load_market(state, chain, t0)
    w = awake(chain)
    head_woke, big = bool(w) and "fee" in w, HAVE.get(chain)      # Base：新しいブロックの知らせで起きた。前に見た時に大きい在庫があれば、その売り場のいまも一緒に読む
    pools = known_pools(chain, m, big) if head_woke and big and clock() >= WIDE.get(chain, (0, 0.0))[1] else None
    head, native_usd, weth_usd, stock, quotes, miss = look_stock(chain, m, w, res, pools)
    shook = live and shaking(chain, t0, weth_usd)
    hot = live and (shook or bool(ctx.get("crash")))              # 急ぐのは、自分が読んだ値動きと急落だけ（runner の警報は、ほかの単位に機会が出ただけの時も 10 分続く）
    alert = live and (shook or alert or head_woke)
    eps, row = state.setdefault("episodes", {}), {"head": head, "lots": 0, "stock_usd": 0.0}
    last = state.setdefault("stock", {}).get(chain) or {}
    old, at = last.get("s") or {}, last.get("at") or {}      # 在庫が読めなかった売り物（miss）は 0 とみなさず、前の値と、最後に読めたブロック（at）を残す
    gone = dict(state.setdefault("gone", {}).get(chain) or {})      # 減った在庫のうち、まだ買い取りのログを読んでいないもの
    for k, v in old.items():
        if k not in miss and int(v) > stock.get(k, 0):
            gone.setdefault(k, [at.get(k, last["b"]) + 1, eps.get(f"{chain}|{k}")])
    state["stock"][chain] = {"b": head, "s": {k: str(v) for k, v in {**{k: old[k] for k in miss if k in old}, **stock}.items()},
                             "at": {k: at.get(k, last["b"]) for k in miss if k in old}}
    lots = lots_of(chain, m, stock, weth_usd, quotes)
    row["stock_usd"] = round(sum(x["usd"] for x in lots), 2)
    if w:
        w["stock_usd"] = row["stock_usd"]
        lots = [{**x, "head": head, **({"fee": w["fee"]} if head_woke else {}), **({"shot": set(pools)} if pools and x["key"] in big else {})} for x in lots]      # head：試算が、このブロックより前の状態で答えないように（try_at）
    HAVE[chain] = {x["key"] for x in lots if x["usd"] >= POOL_USD} if chain in HEAD_ON else None
    res["chains"][chain] = row
    todo = [x for x in lots if x["usd"] >= CHAINS[chain]["min_usd"]]
    row["lots"] = len(todo)
    unread = miss | {k for k in stock if k not in quotes}      # 在庫か値段が読めなかっただけのものは、機会を消さない（次に読めたときに、もう 1 回数えてしまう）
    for d in (eps, state.setdefault("dull", {})):
        for k in [k for k in d if k.startswith(chain + "|") and k.split("|", 1)[1] not in {x["key"] for x in todo} | unread]:
            d.pop(k)
    state["gone"][chain] = gone
    if todo and not (0.01 < native_usd < 100000 and 0.01 < weth_usd < 100000):
        fail(res, "price_unreliable", chain)
        return
    plus = try_lots(state, chain, t0, res, todo, native_usd, live, alert) if todo else False
    if gone and (not live or not plus):      # 買い取りのログは、本番では急ぎの在庫が無い時に読む（依頼の道に往復を足さない。先に試算できていたかは gone に覚えてある）
        judge_races(state, chain, gone, head, res)
        gone = {}
    state["gone"][chain] = gone
    if not todo or (live and not plus and not alert):
        row["routes"] = "%d/%d" % warm(chain, m, t0)
    look, keys = LOOK.get(chain, LOOK_SLOW)[0 if alert else 1], [f"{chain}|{x['key']}" for x in todo]
    if live and res.get("left"):   # まだ試していない在庫がある：すぐ続ける
        row["again"] = 0.02
    elif plus:                     # 黒字の在庫がある：在庫が動いている間は続けて見る
        row["again"] = max(AGAIN_SEC, round(min(repeat_sec(eps[k], t0, live) for k in keys if k in eps) / 3, 2))
    else:                          # 試せていない在庫（通信の失敗・4 つ目以降）は 1 秒後、黒字でなかった在庫は決めた時刻に
        row["again"] = round(max(0.1, min([look] + [state["dull"][k]["next"] - clock() if k in state["dull"] else 1.0 for k in keys])), 2)
    if chain in HEAD_ON and live and (ctx.get("heads") or {}).get(chain) is not None:      # 契約が置いてある時だけ（ほかの bot の読み取りを、理由なく後回しにしない）
        if hot or any(x["usd"] >= HOT_USD and GAPS.get(k, 0.0) >= HOT_GAP for k, x in zip(keys, todo)):
            HOT[chain] = clock() + HOT_KEEP
            fee_soon(chain, None)      # いつでも試せるように、費用を裏で読んでおく
        if chain in WAIT_ON and any(x["usd"] >= WAIT_USD and GAPS.get(k, 0.0) >= WAIT_FAR for k, x in zip(keys, todo)):
            WAIT.setdefault(chain, {"job": None, "next": 0.0, "until": 0.0, "n": 0, "last": None})["until"] = clock() + WAIT_KEEP
        if head_woke:                  # 次は知らせで起きる。間隔は、知らせが来ない時の控え
            row["again"] = max(row["again"], LOOK[chain][0])


def try_lots(state, chain, t0, res, todo, native_usd, live, alert):
    """在庫を大きい順に MAX_LOTS つまで、まとめて試す。黒字なら依頼を出す。→ 黒字のものがあったか。頼んだばかりの在庫（repeat_sec の間）は試し直さない。"""
    eps, asked, seen = state["episodes"], state.setdefault("asked", {}), state.setdefault("seen_lots", {})
    ek = lambda x: f"{chain}|{x['key']}"  # noqa: E731

    def waits(x):      # 頼んだばかりで、在庫も動いていない：答えは変わらない
        ep = eps.get(ek(x))
        return bool(ep) and abs(x["stock"] / ep["s"] - 1) < 0.01 and t0 - asked.get(ek(x), 0) < repeat_sec(ep, t0, live)
    known, plus = todo, False
    if live:
        todo = [x for x in todo if "shot" in x or not rests(state, ek(x), x, t0)]
        plus, todo = any(map(waits, todo)), [x for x in todo if not waits(x)]
    plans, reverts, shot, todo = None, [], [x for x in todo if "shot" in x], [x for x in todo if "shot" not in x]
    for part in (shot[:HOT_LOTS], shot[HOT_LOTS:]):      # 売り場のいまは、もう読んである：手元の見込みの大きい順に、試す値打ちのあるものだけ
        if part and not plans:
            plans = sorted(((x, sets) for x, sets in plan(chain, part) if not idle(state, ek(x), x, sets, t0)), key=lambda z: -z[0]["est"])[:MAX_LOTS]
    lots = [x for x, _ in plans] if plans else todo[:MAX_LOTS]      # 無ければ、売り場をまだ読んでいない在庫（出たばかり・小さい）を、いつもどおり
    res["left"] = len(todo) - (0 if plans else len(lots))
    if not lots:
        return plus
    soon = fee_soon(chain, lots[0]["fee"]) if "fee" in lots[0] else None
    if soon:
        price = Future()
        price.set_result(soon)
    else:
        pool = ThreadPoolExecutor(1)
        price = pool.submit(read_fee, chain)      # 試算と同時に聞く
        pool.shutdown(wait=False)
    best, pick = simulate(chain, lots, native_usd, price.result, reverts, weight=GAS_WEIGHT if alert else 1.0, **({"plans": plans} if plans else {}))
    for _, name in reverts:
        res["revert_detail"][name] = res["revert_detail"].get(name, 0) + 1
    data = None
    if pick:
        data = sweep_data(pick["lots"], min(int(pick["value"] * 1e6), int(FLOOR * pick["cost"] * 1e6) + 1), pick["min_gas"], pick["fill"])
        if not (live and alert):      # 急がない時は、本番と同じ取引でガスを見積もり直す（急ぐ時は、送る係が直前に同じことをする）
            gas = real_gas(chain, data)
            if isinstance(gas, RpcError):
                reverts, best, pick = [classify_revert(gas)], {}, None
            else:
                pick["cost"] = max(pick["cost"], (gas - pick["min_gas"] + pick["used"]) * sum(price.result()[:2]) / 1e18 * native_usd)
                pick["net"] = pick["value"] - pick["cost"]
                if pick["net"] <= 0:
                    best = {}
    broken = any(k.startswith("rpc_") for k, _ in reverts)
    # 同じ売り場を使う在庫を 1 回で送ると、別々に試した利益の足し算より小さくなる（例：619 ドルが 536 ドル）。見込みの合計には、1 回で送る時の割合を掛ける
    together = min(1.0, max(0.0, pick["net"]) / sum(best[x["key"]]["net"] for x, _ in pick["lots"])) if pick and all(x["key"] in best for x, _ in pick["lots"]) else 1.0
    for x in lots:
        k, g = ek(x), best.get(x["key"])
        res["opportunities"] += k not in eps and k not in seen
        seen[k] = int(t0)
        c = {"chain": chain, "comet": x["comet"], "asset": x["asset"], "stock_usd": round(x["usd"], 2), "block": state["stock"][chain]["b"]}
        res["candidates"] = (res["candidates"] + [c])[-8:]
        if g is None:
            kinds = [kd for kd, _ in reverts] or ["sim_negative"]
            c["result"] = max(set(kinds), key=kinds.count)
            fail(res, c["result"])
            if not broken:             # 通信の失敗が混ざる回は、黒字でなくなったとは言えない
                eps.pop(k, None)
                note_dull(state, k, x, t0, alert)
            continue
        plus = plus or not (live and saves(chain, g, price.result(), native_usd))      # 残すと決めた在庫は、黒字でない時と同じ間隔で見続ける
        state["dull"].pop(k, None)
        res["sim_positive_now"] += 1
        res["over_limit_now"] += not g["fit"]
        c.update({"result": "sim_ok", "paths": len(g["lots"][0][1]), "profit_usd": round(g["value"], 6), "gas": g["gas"], "gas_usd": round(g["cost"], 6), "net_usd": round(g["net"], 6),
                  "send_usd": round(send_cost(g["limit"], price.result(), native_usd), 4), "over_limit": not g["fit"], "low_gas": saves(chain, g, price.result(), native_usd)})
        ep = eps.get(k)
        if ep and abs(x["stock"] / ep["s"] - 1) >= 0.01:      # 在庫が動いた（自分か他人が買った・新しい引き取り）：また続けて出す
            eps[k] = {**ep, "s": x["stock"], "a": t0}
            asked.pop(k, None)
        if k not in eps:             # 同じ在庫の同じ機会は 1 回だけ数える
            eps[k] = {"block": c["block"], "t": int(t0), "net_usd": round(g["net"], 6), "s": x["stock"], "a": t0}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + g["net"] * together, 6)
    if pick and pick["net"] > 0 and any(t0 - asked.get(ek(x), 0) >= repeat_sec(eps.get(ek(x)), t0, live) for x, _ in pick["lots"]) and not (live and (not pick["fit"] or saves(chain, pick, price.result(), native_usd))):
        what = "・".join(f"{x['comet'][:8]} の {x['asset'][:8]}（道 {len(ps)} 本）" for x, ps in pick["lots"])
        offer = (pick["net"], [ek(x) for x, _ in pick["lots"]], {"chain": chain, "why": f"Comet {what} 純益 {pick['net']:.4f} ドル", "data": "0x" + data.hex()})
        res["offers"].append(offer)
        BOOK[tuple(offer[1])] = (t0, {ek(x): x["stock"] for x, _ in pick["lots"]}, offer)
        if live:
            asked.update({k: clock() for k in offer[1]})
            res["offers"] += again({ek(x): x["stock"] for x in known}, picked_keys=set(offer[1]))
    return plus


def again(stock, picked_keys, now=None):
    """少し前（BOOK_SEC 以内）に出した依頼のうち、在庫が動いていないもの。送る係は、手が空いた時に見込みの大きい順に 1 本ずつ出す（依頼のファイルは毎回書き直される）。"""
    now = clock() if now is None else now
    for k in [k for k, (t, _, _) in BOOK.items() if now - t >= BOOK_SEC]:
        BOOK.pop(k, None)
    return [o for ks, (_, s, o) in list(BOOK.items()) if not picked_keys & set(ks) and all(abs(stock.get(k, 0) / v - 1) < 0.01 for k, v in s.items())]


# state のうち、チェーンごとに分かれているもの（鍵が「チェーン」か「チェーン|…」）。中の値は、その場で書き換えずに置き換える（裏の仕事と保存が重ならないように）
PARTS = ("market", "stock", "episodes", "seen_lots", "asked", "dull", "gone")


def blank():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "chains": {}, "candidates": [],
            "revert_detail": {}, "sim_positive_now": 0, "over_limit_now": 0, "offers": [], "waits": []}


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


def head_tick(now):
    """Base：急ぐ間（値段が動いているか、黒字の線の近くに大きい在庫がある間）だけ、中継の qd_newHead に「次のブロックが来たら知らせて」と頼んでおき、来たらすぐ在庫と売り場を見に行かせる。待たない。
    知らせが無い・答えない時は、間を空けて頼み直すだけ（その間は、決まった間隔で見る）。頼むのは、runner がそのチェーンのブロックを見ている（契約が置いてある）時だけ。"""
    ctx = live_ctx() or {}
    for c in HEAD_ON & set(CHAINS):
        f = FEED.setdefault(c, {"job": None, "n": 0, "bad": 0, "off": 0.0, "at": [], "wakes": 0, "last": []})
        if f["job"] and f["job"].done():
            job, f["job"] = f["job"], None
            try:
                r = job.result()
                n, was, f["bad"] = int(r["n"]), f["n"], 0
                f["n"] = n                       # 中継が返した番号を、そのまま次の「これより後」に使う（中継の入れ直しで 0 に戻った時や、変に大きい番号の後に、待たずに聞き続けない）
            except Exception:  # noqa: BLE001
                n, was, f["bad"] = 0, 0, f["bad"] + 1
                f["off"] = now + min(60.0, 2.0 ** min(f["bad"], 6))
            if n > was or 0 < n < was - 1000:
                f["wakes"], NEXT[c] = f["wakes"] + 1, 0
                late = r.get("ts") and r["now"] - r["ts"] > HEAD_LATE      # 遅れて届いた古い知らせ：料金は使わない
                WAKE[c] = {"n": n, "t": r["t"], "ts": r.get("ts"), "fee": None if late else r.get("fee"), "left": HEAD_LOOKS, "until": now + HEAD_SEC}
                f["last"] = [*f["last"], WAKE[c]][-5:]
        if not f["job"] and now >= f["off"] and (ctx.get("heads") or {}).get(c) is not None and (ctx.get("crash") or HOT.get(c, 0) > now):
            f["job"] = FEED_POOL.submit(rpc, c, "qd_newHead", [f["n"], HEAD_WAIT_MS])


def look_on(state, res, t0):
    """本番の回し方：LOOP_SEC の間、チェーンごとの間隔で見続ける。依頼が出たらすぐ返す。終わっていない仕事は JOBS に残り、次の回で受け取る。"""
    while True:
        now = clock()
        feed_tick(now)
        head_tick(now)
        wait_tick(state, res, now)
        for c in CHAINS:
            if c not in JOBS and now >= max(NEXT.get(c, 0), state["rest"].get(c, 0)):
                JOBS[c] = begin(state, c, now)
        soon = min([max(NEXT.get(c, 0), state["rest"].get(c, 0)) for c in CHAINS if c not in JOBS] + [t0 + LOOP_SEC])
        jobs = [*JOBS.values(), *(f["job"] for f in (*FEED.values(), *WAIT.values()) if f["job"])]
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
        if res["offers"] or res["waits"] and clock() - WAIT_AFTER["at"] > WAIT_HOLD or clock() - t0 >= LOOP_SEC:      # いつもの依頼を渡した直後は、予約だけで回を終えない（依頼のファイルは回ごとに上書きされるので、読まれる前に消さない）
            break
    res["chains"] = {**ROWS}
    if any(f["last"] for f in WAIT.values()):
        res["wait"] = {c: {"n": f["n"], **(f["last"] or {})} for c, f in WAIT.items()}      # n：渡した予約の数、ほかは最後の 1 回の記録
    if any(f["job"] or f["bad"] for f in FEED.values()):      # wakes：起きた回数、last：最後の 5 回（look_ms：配信で見えてから、そのブロックの在庫が読めるまで）、bad：続けて頼めなかった回数
        res["feed"] = {c: {"head": f["n"], "wakes": f["wakes"], "bad": f["bad"], "last": [{k: v for k, v in dict(x).items() if k not in ("left", "until")} for x in f["last"]]} for c, f in FEED.items()}


# ---------- 予約（2027-01-01 オーナー許可「はい」。Base の公式の「条件つきの送信」で、割に合う値段になるのを前もって待たせる。送る所と守りは live/comet_wait.py） ----------
# 急落の間、割引で買える在庫は何分も残っていて、売り場の値段が戻った瞬間から 0.2〜0.6 秒で取られる（12-03〜05 の値打ちの 96% が、売り場の値段が動いた場面）。見てから出すと間に合わない。
# そこで、いちばん見込みの大きい在庫と売り場を 1 つ選び、「その売り場の値段が線を越えたら」入る取引の中身と条件を、裏で WAIT_EVERY 秒ごとに作り直して渡す（依頼の wait）。送るかどうかは送る係が決める。
# 線＝そこまで動いた状態を仮に作って（PUSH_CODE が売り場を実際に動かす）契約を試し、値打ちが費用の WAIT_COVER 倍を超える、いちばん近い値段。待っている他人の取引は見ない。
# 選び方＝動きの大きさごとの値打ち × exp(−線までの遠さ ÷ 動きやすさ) の和がいちばん大きいもの。動きやすさは、その売り場の値段がこの WAIT_SPAN 秒に動いた幅の 2 倍（少なくとも 0.3%）：
# 12-05 は、いちばん深い売り場のほか 6 つが 0.1% も動かない間に、よく動く 3 つが 4.6〜4.8% 動いた。数え方と前後の数字は notes/2027-01-01-0300-base-validity-wait.md。止める時は WAIT_ON を空にする
WAIT_ON = frozenset({"base"})
WAIT_USD, WAIT_FAR, WAIT_KEEP = 1000.0, -0.06, 5.0      # 待つ在庫：この額以上で、黒字の線までの差がこれより近い。最後にそう見えてから WAIT_KEEP 秒の間だけ作る
WAIT_LOTS, WAIT_TRY, WAIT_BEST, WAIT_WAYS, WAIT_EVERY = 3, 4, 2, 6, 1.0      # 見る在庫の数・1 回に試す候補の数（うち、前に試して良かったもの）・1 本に入れる道の数・作り直す間隔（秒）
WAIT_STEPS = (0.001, 0.002, 0.004, 0.008, 0.016, 0.032, 0.064, 0.128)      # 割に合う線から、さらにこれだけ動いた時の値打ちを試す
WAIT_SPAN, WAIT_WIDE = 60.0, (0.003, 2.0)       # 動きやすさを見る秒数・（いちばん小さい値, 動いた幅の何倍か）
WAIT_COVER, WAIT_NOW = 4.0, 0.004               # 線での値打ちは費用の何倍か・もうこれ以上の差で割に合う売り場は待たない（いつもの道が今すぐ送る）
PUSH_ADDR, OZ5 = "0x00000000000000000000000000000000000fc0e8", 0x52c63247e1f47db19d5ce0460030c497f067ca4cebf71ba98eeadabe20bace00      # 値段を動かす役の仮の番地・OpenZeppelin 5 の残高の表の番号
READ_CODE = "0x60005b3681101560155780355481526020016002565b366000f3"      # 渡した番号の記録をそのまま返すだけのコード（試算の中だけ、売り場のコードと置き換える）
PUSH_CODE = "0x608060405234801561000f575f80fd5b5060043610610034575f3560e01c8063534fa64e1461020457806379f0964014610229575b5f806100446044600436846103f2565b8101906100519190610419565b90925090505f338184136100855760405180604001604052806008815260200167746f6b656e31282960c01b8152506100a7565b60405180604001604052806008815260200167746f6b656e30282960c01b8152505b60408051600481526024810191829052916100c19161045b565b60408051918290039091206020830180516001600160e01b03166001600160e01b0319909216919091179052516100f8919061045b565b5f60405180830381855afa9150503d805f8114610130576040519150601f19603f3d011682016040523d82523d5f602084013e610135565b606091505b509150505f8180602001905181019061014e919061048d565b6001600160a01b0316335f86136101655784610167565b855b6040516001600160a01b039092166024830152604482015260640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b179052516101b7919061045b565b5f604051808303815f865af19150503d805f81146101f0576040519150601f19603f3d011682016040523d82523d5f602084013e6101f5565b606091505b5050905080610202575f80fd5b005b6102176102123660046104c3565b61023c565b60405190815260200160405180910390f35b610202610237366004610509565b610381565b5f80846001600160a01b03163085600160781b8660405180602001604052805f8152506040516024016102739594939291906105bb565b60408051601f198184030181529181526020820180516001600160e01b0316630251596160e31b179052516102a8919061045b565b5f604051808303815f865af19150503d805f81146102e1576040519150601f19603f3d011682016040523d82523d5f602084013e6102e6565b606091505b50509050806102f3575f80fd5b60408051600481526024810182526020810180516001600160e01b0316633850c7bd60e01b17905290515f916001600160a01b03881691610334919061045b565b5f60405180830381855afa9150503d805f811461036c576040519150601f19603f3d011682016040523d82523d5f602084013e610371565b606091505b5060200151979650505050505050565b61038c86868661023c565b505f836001600160a01b031683836040516103a8929190610617565b5f604051808303815f865af19150503d805f81146103e1576040519150601f19603f3d011682016040523d82523d5f602084013e6103e6565b606091505b50915050805160208201fd5b5f8085851115610400575f80fd5b8386111561040c575f80fd5b5050820193919092039150565b5f806040838503121561042a575f80fd5b50508035926020909101359150565b5f5b8381101561045357818101518382015260200161043b565b50505f910152565b5f825161046c818460208701610439565b9190910192915050565b6001600160a01b038116811461048a575f80fd5b50565b5f6020828403121561049d575f80fd5b81516104a881610476565b9392505050565b803580151581146104be575f80fd5b919050565b5f805f606084860312156104d5575f80fd5b83356104e081610476565b92506104ee602085016104af565b915060408401356104fe81610476565b809150509250925092565b5f805f805f8060a0878903121561051e575f80fd5b863561052981610476565b9550610537602088016104af565b9450604087013561054781610476565b9350606087013561055781610476565b9250608087013567ffffffffffffffff80821115610573575f80fd5b818901915089601f830112610586575f80fd5b813581811115610594575f80fd5b8a60208285010111156105a5575f80fd5b6020830194508093505050509295509295509295565b5f60018060a01b038088168352861515602084015285604084015280851660608401525060a0608083015282518060a08401526105ff8160c0850160208701610439565b601f01601f19169190910160c0019695505050505050565b818382375f910190815291905056"      # 源は live/Push.sol（solc 0.8.24・optimizer 200。置かない）
S_ONE, ONE_T = sel("one(address,bool,uint160,address,bytes)"), ["address", "bool", "uint160", "address", "bytes"]
WAIT, SLOTS, PRICE_AT = {}, {}, {}              # チェーン → 裏の仕事、(チェーン, トークン) → 残高の表の番号、売り場 → 値段が入っている記録の番号
WAIT_SEEN, WAIT_SCORE = {}, {}                  # チェーン → [(時刻, {売り場: √値段})…]、(在庫, 売り場) → (試した時刻, 点)
WAIT_AFTER, WAIT_HOLD = {"at": 0.0}, 1.5         # いつもの依頼を最後に渡した時刻・その後、予約だけで回を終えない長さ（送る係が依頼を拾うまで、長い時は 1 秒を超えた）
WAIT_POOL, WAIT_CALLS = ThreadPoolExecutor(1), ThreadPoolExecutor(6)      # いつもの道の CALLS を待たせないよう、別にする


def map_key(who, slot):
    return "0x" + kec(words(who, slot)).hex()


def held_slot(chain, token):
    """token の契約の中で、残高の表が何番目の記録か（仮の番地 PUSH_ADDR の残高で調べる）。番号ごとに違う印を置いてみて、balanceOf がどの印を返すかで分かる（1 回の試算）。分からない形なら None。"""
    if (chain, token) not in SLOTS:
        tries = [*range(64), OZ5]
        marks = {map_key(PUSH_ADDR, s): "0x%064x" % (10 ** 6 + i) for i, s in enumerate(tries)}
        got = word_int(call(chain, token, S_BALANCE + words(PUSH_ADDR), override={token: {"stateDiff": marks}})) - 10 ** 6
        SLOTS[chain, token] = tries[got] if 0 <= got < len(tries) else None
    return SLOTS[chain, token]


def price_slot(chain, at):
    """売り場の契約の中で、いまの値段が入っている記録の番号。slot0() の答えと同じ値の所を探す。値段がちょうど動いて合わない時・slot0() の無い売り場・口が答えない時は None（次の番にまた探す）。"""
    if at not in PRICE_AT:
        try:
            raw = call(chain, at, b"".join(words(i) for i in range(40)), override={at: {"code": READ_CODE}})
            px = word_int(call(chain, at, S_NOW[0]))
        except (RpcError, requests.RequestException):
            return None
        hit = [i for i in range(40) if px and word_int(raw, i) % 2 ** 160 == px]
        if len(hit) != 1:
            return None
        PRICE_AT[at] = hit[0]
    return PRICE_AT[at]


def wait_wide(chain, now, t):
    """売り場ごとの動きやすさ：この WAIT_SPAN 秒に見た値段と、いまの値段の、いちばん大きい差から。"""
    seen = WAIT_SEEN.setdefault(chain, [])
    seen.append((t, {at: v[0] for at, v in now.items()}))
    while t - seen[0][0] > WAIT_SPAN:
        seen.pop(0)
    return {at: max(WAIT_WIDE[0], WAIT_WIDE[1] * max(abs((v[0] / h[at]) ** 2 - 1) for _, h in seen if at in h)) for at, v in now.items()}


def wait_ways(now, x, ways, wide):
    """在庫 x の「この売り場の値段だけが動くのを待つ」候補。→ {売り場: (見込みの点, いまの差, 契約に渡す道, 動かす役が払うトークン, 値段が上がるのを待つか)}"""
    keep, out = {at: 1 - v[4] / 1e6 for at, v in now.items()}, {}
    odds = {at: [math.exp(-d / w) for d in WAIT_STEPS] for at, w in wide.items()}
    for path in ways:
        rate, t, move = 1.0, x["asset"], []
        for at, _, b in path:
            s, liq = now[at][:2]
            up = t < b
            move.append(rate * keep[at] / (liq / s if up else liq * s))      # 担保 1 単位あたりの値動き（best_paths と同じ）
            rate, t = rate * (s * s if up else 1 / (s * s)) * keep[at], b
        gain, total = rate / x["cost"] - 1, sum(move)
        far = [max(0.0, gain + d) for d in WAIT_STEPS]
        value = [min(f * f / (4 * total) * x["cost"] * x["base_usd"] / x["scale"], f * x["usd"]) for f in far]      # いまの流動性のまま、そこまで動いた時のもうけ
        for i, (at, _, b) in enumerate(path):
            est = sum(p * v for p, v in zip(odds[at], value))
            if at not in out or (est, gain) > out[at][:2]:
                way = [tuple(h) for h in path], i, round(sum(1e6 * (1 - keep[h[0]]) for h in path)), max(1, min(1_000_000, int(1e6 * move[i] / total))), int(1e6 * (WHOLE_HOPS if i else WHOLE))
                out[at] = est, gain, way, b, (path[i - 1][2] if i else x["asset"]) < b
    return out


def wait_make(chain, pick, now):
    """候補 1 つの、試すもの。→ {売り場・線の一覧・契約の呼び出し…}。記録の番号が分からない売り場・トークンなら None"""
    _, at, x, have, by = pick
    _, gain, first, pay, up = by[at]
    slots = held_slot(chain, pay), price_slot(chain, at), held_slot(chain, x["asset"])
    if None in slots:
        return None
    ways = [first]
    for v in sorted(by.values(), key=lambda v: v[:2], reverse=True):
        if v[0] > 0 and v[1] < WAIT_NOW and v[2][0] not in [w[0] for w in ways] and len(ways) < WAIT_WAYS:
            ways.append(v[2])
    far, s = max(0.0, 1 / (1 + gain) - 1), now[at][0] * 2 ** 96
    return {"at": at, "x": x, "have": have, "pay": pay, "up": up, "slots": slots, "ways": ways, "far": far, "data": sweep_data([(x, ways)]),
            "lines": [int(s * (1 + far + k) ** 0.5) if up else int(s / (1 + far + k) ** 0.5) for k in WAIT_STEPS]}


def wait_probe(chain, j):
    """候補 1 つを、売り場を実際に線まで動かした状態で試し、got に [(値打ちのドル, 使ったガス)…]（WAIT_STEPS の順）を入れて返す。口が答えなければ None（ほかの候補は続ける）"""
    over = {**dry_override(chain, PUSH_ADDR), PUSH_ADDR: {"code": PUSH_CODE}, j["pay"]: {"stateDiff": {map_key(PUSH_ADDR, j["slots"][0]): "0x%064x" % 2 ** 100}}}
    asks = [(PUSH_ADDR, S_ONE + encode(ONE_T, [j["at"], not j["up"], z, DRY_ADDR, j["data"]])) for z in j["lines"]]
    try:
        r = decode(["(bool,bytes)[]"], call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, asks]), override=over, gas=PLAN_GAS))[0]
    except (RpcError, requests.RequestException):
        return None
    j["got"] = [(word_int(b[4:]) / 1e6, word_int(b[4:], 2)) if bytes(b[:4]) == S_NEP and len(b) >= 100 else (0.0, 0) for _, b in r]
    return j


def wait_order(chain, j, fee, px):
    """試した候補から、線を決めて依頼にする。線＝値打ちが費用の WAIT_COVER 倍を超える、いちばん近い値段。無ければ None"""
    x, lots = j["x"], [(j["x"], j["ways"])]
    g = lambda v, used: weigh(chain, {"lots": lots, "value": v, "used": used, "size": packed(j["data"]) + TX_WRAP}, fee, px)  # noqa: E731
    i = next((i for i, (v, used) in enumerate(j["got"]) if v > 0 and v >= WAIT_COVER * g(v, used)["cost"]), None)
    if i is None:
        return None
    line = g(*j["got"][i])
    big = g(line["value"], max(used for _, used in j["got"][i:]))      # ガスの枠は、線よりもっと動いて着いた時の分まで取る（払うのは使った分だけ）
    big = big if big["fit"] else line
    if not big["fit"]:
        return None
    what = {"pool": j["at"], "slot": j["slots"][1], "up": j["up"], "line": str(j["lines"][i]), "pay": j["pay"], "pay_slot": str(j["slots"][0]), "comet": x["comet"], "asset": x["asset"],
            "asset_slot": str(j["slots"][2]), "least": str(j["have"] - x["stock"] // 2), "usd": round(line["value"], 4), "gas": min(int(big["limit"] * 1.2), TX_GAS[chain])}      # least：在庫が半分より多く残っている時だけ
    return {"chain": chain, "data": "0x" + sweep_data(lots, int(FLOOR * line["cost"] * 1e6) + 1, 0, line["fill"]).hex(), "wait": what,
            "why": f"予約 {x['comet'][:8]} の {x['asset'][:8]}（{x['usd']:.0f} ドル）：売り場 {j['at'][:8]} があと {(j['far'] + WAIT_STEPS[i]) * 100:.2f}% 動いたら"}


def wait_job(chain, m):
    """裏の糸で 1 回：在庫と売り場を読み、候補を選び、試して、いちばん良いものを 1 つ返す。→ (依頼 か None, 記録)"""
    a = clock()
    f_fee, (head, px, weth_usd, stock, quotes, _) = WAIT_CALLS.submit(read_fee, chain), read_stock(chain, m)
    lots = [x for x in lots_of(chain, m, stock, weth_usd, quotes) if x["usd"] >= WAIT_USD][:WAIT_LOTS]
    note = {"head": head, "lots": len(lots)}
    if not lots:
        return None, note
    pools = known_pools(chain, m, {x["key"] for x in lots})
    f_now, have = WAIT_CALLS.submit(read_pools, chain, pools), multicall(chain, [(x["asset"], S_BALANCE + words(x["comet"])) for x in lots])
    now, picks = f_now.result(), []
    b = clock()
    wide = wait_wide(chain, now, b)
    for x, h in zip(lots, have):
        by = wait_ways(now, x, [p for p in walks(chain, pools, x["asset"], x["base"]) if all(q[0] in now for q in p)], wide)
        picks += [(v[0], at, x, word_int(h[1]), by) for at, v in by.items() if v[0] > 0 and WAIT_FAR < v[1] < WAIT_NOW and good(h)]
    picks.sort(key=lambda p: p[0], reverse=True)
    had = lambda p: WAIT_SCORE.get((p[2]["key"], p[1]), (-1e18, 0.0))      # noqa: E731  前に試した時の点
    best = sorted((p for p in picks if b - had(p)[0] < WAIT_SPAN and had(p)[1] > 0), key=lambda p: had(p)[1], reverse=True)[:WAIT_BEST]
    names = {(p[2]["key"], p[1]) for p in best}
    rest = sorted((p for p in picks if (p[2]["key"], p[1]) not in names), key=lambda p: had(p)[0])      # 残りは、まだ試していないもの（見込みの大きい順）→ いちばん前に試したもの
    rest = rest[:WAIT_TRY - len(best)]
    WAIT_SCORE.update({(p[2]["key"], p[1]): (b, 0.0) for p in rest})      # 番号が分からない・口が答えないものも「いま試した」と数え、次はほかの候補に回す
    jobs = [j for j in WAIT_CALLS.map(lambda p: wait_make(chain, p, now), best + rest) if j]
    c, fee, top = clock(), f_fee.result(), None
    for j in filter(None, WAIT_CALLS.map(lambda j: wait_probe(chain, j), jobs)):
        it = wait_order(chain, j, fee, px)
        score = sum(v * math.exp(-(j["far"] + k) / wide[j["at"]]) for k, (v, _) in zip(WAIT_STEPS, j["got"])) if it else 0.0
        WAIT_SCORE[j["x"]["key"], j["at"]] = b, score
        top = (score, it) if it and (top is None or score > top[0]) else top
    note.update(picks=len(picks), tried=len(jobs), score=round(top[0], 1) if top else 0, read_ms=round((b - a) * 1000), own_ms=round((c - b) * 1000), try_ms=round((clock() - c) * 1000))
    return top[1] if top else None, note


def same_code(**new):
    """いま動いているこの単位の関数の写し（名前 → 中身）。コードも控えも同じで、new の名前だけを別のものに替える。"""
    mine = globals()
    g = dict(mine)
    for k, f in mine.copy().items():
        if type(f) is type(kec) and f.__globals__ is mine:
            g[k] = type(f)(f.__code__, g, k, f.__defaults__, f.__closure__)
            g[k].__kwdefaults__ = f.__kwdefaults__
    g.update(new)
    return g


def wait_tick(state, res, now):
    """見張りの合間に 1 回呼ぶ。終わった仕事の依頼を res["waits"] に入れ、要る間だけ次を裏で始める。待たない。"""
    for c in WAIT_ON & set(CHAINS):
        f = WAIT.setdefault(c, {"job": None, "next": 0.0, "until": 0.0, "n": 0, "last": None})
        if f["job"] and f["job"].done():
            job, f["job"] = f["job"], None
            try:
                it, f["last"] = job.result()
                f["n"] += bool(it)
                res["waits"] += [it] if it else []
            except Exception as e:  # noqa: BLE001  ここの失敗で、いつもの見張りを止めない
                f["last"] = {"why": f"{type(e).__name__}: {str(e)[:120]}"}
        if not f["job"] and f["next"] <= now < f["until"] and c in state["market"]:
            calm = same_code(HOT={}, TRY={"hot": 0.0})      # 予約の読み取りには急ぎの印を付けない（速い口の席は、いつもの道に譲る）
            f["next"], f["job"] = now + WAIT_EVERY, WAIT_POOL.submit(calm["wait_job"], c, state["market"][c])


# ---------- 練習（12-31。Arbitrum・Optimism は本番の送信が 0 件なので、見えてから依頼ができるまでの時間を、送らずに測る。notes/2026-12-31-0930-arb-practice.md） ----------
# 静かな時（警報も在庫も無い時が CALM_SEC 続いた後）だけ、EVERY_SEC ごとに 1 チェーンずつ、裏で 1 回：
#   「Comet に担保の在庫がある」ことにした読み取り（担保トークンの Comet の残高だけを書き換える state override）で、いま動いているのと同じ step を通し、工程ごとの所要を成績表の practice_ms に残す。
# 覚えるもの（BOOK・FEES・state・成績など）は全部、別の写しを使う。だから、できた依頼が本物の intents に混ざることも、機会の数や次に見る時刻が変わることも無い。
# 12-31：Arbitrum では続けてもう 1 回、「配信で見えて起きた」時の道（feed_tick の後と同じ look_stock・try_at）を通し、feed_* に残す。前の項目の意味は変えていない。
# Base の 2 回目は「新しいブロックの知らせで起きた」時の道（head_tick の後。在庫と売り場を 1 回で読む）。
# 標本（チェーンごとに直近 PRACTICE_KEEP 件の数字）は state の practice_log に置く。このファイルが読み直されても続きから数え、印 LOG_MARK が変わった時だけ空から数える。
# できた calldata は practice に置く（契約がまだ無いので、送る係の練習はまだ使わない）。
PRACTICE = {"arbitrum": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", 51, 200 * 10 ** 18),
            "optimism": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x4200000000000000000000000000000000000006", 3, 50 * 10 ** 18),
            "base": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x4200000000000000000000000000000000000006", 3, 200 * 10 ** 18)}      # (Comet, 担保, 担保の契約の中の残高の表の番号, 在庫として足す量)
CALM_SEC, EVERY_SEC, SEE_SEC, PRACTICE_KEEP = 60.0, 150.0, 6.0, 300
LINE_SEC = 400.0                                # 予約の練習（practice_line）の間隔
FIRST_SEC, ENOUGH = 50.0, 120                   # どのチェーンも標本が ENOUGH 件たまるまでは、この間隔で（票を数え直すのに要る数を、早くそろえる）
PRACTICE_MS = ("all_ms", "lag_ms", "poll_ms", "look_ms", "plan_ms", "wait_ms", "own_ms", "ref_ms", "rounds", "calls")
FEED_MS = ("feed_all_ms", "feed_lag_ms", "feed_look_ms", "feed_plan_ms", "feed_tries")
LOG_KEYS = PRACTICE_MS + FEED_MS                # 標本 1 件に残す数字の並び
PRACTICE_VER = 1                                # 測る道（中継の側も）や測り方を変えたら 1 増やす：前の標本を捨てて、0 から数え直す
LOG_MARK = kec(repr((PRACTICE_VER, PRACTICE, LOG_KEYS)).encode()).hex()[:8]
S_TIME = sel("getCurrentBlockTimestamp()")
TRY = {"since": round(clock()), "job": None, "chain": None, "stop": False, "calm": None, "at": 0.0, "turn": 0, "hot": 0.0, "slot_ok": set(), "rows": {}, "fails": {}, "last": {}, "input": {}, "rest": {}, "line": {}, "line_at": 0.0}      # 練習だけの控え（since・rows・fails・last は state の practice_log の中身そのもの）
TRY_POOL = ThreadPoolExecutor(2)                # 練習の本体と、その中の 1 チェーンの見張り（本物の POOL は使わない）
OWN = ("SEEN", "BOOK", "JOBS", "NEXT", "ROWS", "FEES", "WALKS", "FEED", "WAKE", "HOT", "GAPS", "HAVE", "WIDE", "HELD", "SHOT", "FEE_JOB", "WAIT", "WAIT_SEEN", "WAIT_SCORE")      # 写しでは空から始めるもの（道の一覧も、初めて在庫を見た時と同じく、その場で作る）
SEED = ("market",)                              # 写しに渡す state（静かな間に本物が調べた市場。売り場の網 NET は写しを渡す）


def practice_ready(state, chain):
    """この在庫の道に使う売り場が、もう調べてあるか（本物の急落の時と同じ条件で測るため）。"""
    comet, token, _, _ = PRACTICE[chain]
    m = (state["market"].get(chain) or {}).get("comets") or {}
    return comet in m and all((chain, *p) in NET for p in pairs_of(chain, token, m[comet]["base"]))


def private_copy(chain, ask):
    """いま動いているこの単位の関数の写し（名前 → 中身）。コードは同じ。見に行く先（覚えるもの・rpc）だけを別のものに替える。"""
    g = same_code()
    g.update({k: {} for k in OWN}, WAIT_AFTER={"at": 0.0}, WAIT_ON=frozenset())      # 予約の仕事（wait_job）は、写しの見張りからは始めない
    g.update(CHAINS={chain: CHAINS[chain]}, PLACED=frozenset({chain}), FEED_ON=frozenset(), HEAD_ON=frozenset(), RUNNER_CTX={"alert": True}, MARKET_TTL=1e12, POOL=TRY_POOL, rpc=ask, practice_tick=lambda *a: None, NET=dict(NET))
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
    """公式の配信（Base では、新しいブロックの知らせ）で、時刻の秒が変わった最初のブロックを待つ。→ {"n", "t"（中継に届いた時刻）, "ts"（ブロックの時刻）…}"""
    what = "qd_newHead" if chain in HEAD_ON else "qd_feed"
    last, end = ask(chain, what, [0, 1500]), clock() + SEE_SEC
    while clock() < end:
        r = ask(chain, what, [last["n"], 1500])
        if last["n"] and last["ts"] and (r["ts"] or 0) > last["ts"]:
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
            if chain in FEED_ON | HEAD_ON:
                out.update(practice_feed(chain, seed2, ask, timed_copy(), seen))
            if chain in WAIT_ON and clock() - TRY["line_at"] >= LINE_SEC:
                TRY["line_at"] = clock()
                out.update(practice_line(chain, seed["market"][chain], timed_copy()))
        else:
            out["why"] = ("依頼ができない " + json.dumps({"result": cand.get("result"), "over_limit": cand.get("over_limit"), "fail": r.get("fail_kind"),
                                                 "revert": r.get("revert_detail"), "error": err}, ensure_ascii=False))[:300]
    except Exception as e:  # noqa: BLE001
        out["why"] = f"{type(e).__name__}: {str(e)[:200]}"
    if TRY["stop"] and "why" in out:
        out["stopped"] = True
    return out


def practice_line(chain, m, g):
    """練習の 3 回目（LINE_SEC に 1 回）：同じ作り物の在庫で、予約（wait_job）を 1 つ作る。静かな時は割引の分だけ、どの売り場でも「もう黒字」になり、待つ相手が無いので、その線（WAIT_NOW・WAIT_FAR）だけ外す。
    → line_input（送る係の予約の練習に渡すもの）と line_ms・line（wait_job の記録）。できなければ line_why だけ。途中で止めたら空。"""
    g.update(WAIT_NOW=1.0, WAIT_FAR=-1.0)
    try:
        a = clock()
        it, note = g["wait_job"](chain, m)
        if it:
            comet, token, slot, add = PRACTICE[chain]
            it["wait"]["practice"] = 1          # この印があるものは、送る係の本物の道（comet_wait.arm）が受け取らない
            return {"line_ms": round((clock() - a) * 1000), "line": note, "line_input": {**it, "stock": {"token": token, "holder": comet, "slot": slot, "add": str(add)}, "t": round(clock(), 1)}}
        why = f"予約ができない {note}"
    except Exception as e:  # noqa: BLE001
        why = f"{type(e).__name__}: {e}"
    return {} if TRY["stop"] else {"line_why": why[:200]}


def practice_feed(chain, seed, ask, g, seen):
    """練習の 2 回目：配信でその秒の最初のブロックが見えた所から、同じ作り物の在庫で依頼まで。→ feed_* の ms か、できなかった理由（feed_why）。途中で止めたら空。"""
    try:
        if chain in HEAD_ON:      # 急ぐ間は、費用は裏で読んであり、読み取りに急ぎの印が付く
            TRY["hot"] = clock() + SEE_SEC + LOOP_SEC
            g["read_fee"](chain)
        f = see_feed(ask, chain)
        seen.clear()
        g["WAKE"][chain] = {"n": f["n"], "t": f["t"], "left": WAKE_LOOKS, "until": clock() + WAKE_SEC}
        if chain in HEAD_ON:      # 本番と同じ見直しの上限。在庫は前からあって、売り場の値段が戻った時の形（12-03〜05 の 37 場面のうち 33）
            g["WAKE"][chain].update(left=HEAD_LOOKS, until=clock() + HEAD_SEC, fee=f["fee"])
            g["HAVE"][chain] = {"%s|%s" % PRACTICE[chain][:2]}
        r = g["step"](seed)
        end = clock()
        if r.get("intents") and seen:
            return {"feed_all_ms": round((end - f["ts"]) * 1000), "feed_lag_ms": round((f["t"] - f["ts"]) * 1000), "feed_look_ms": round((seen[-1] - f["t"]) * 1000),
                    "feed_plan_ms": round((end - seen[-1]) * 1000), "feed_tries": len(seen)}
        why = "依頼ができない " + json.dumps({"fail": r.get("fail_kind"), "error": (r.get("error_detail") or [None])[-1]}, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001
        why = f"{type(e).__name__}: {e}"
    finally:
        TRY["hot"] = 0.0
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
    turns = [c for c in PRACTICE if c in CHAINS]
    if why:
        TRY.update(stop=True, calm=None)
        TRY["rest"][why] = TRY["rest"].get(why, 0) + 1
    elif TRY["calm"] is None:
        TRY["calm"] = now
    if job and job.done():
        TRY["job"], out = None, job.result()
        TRY["line"] = out.pop("line_input", TRY["line"])
        practice_note(res, TRY["chain"], out)
        res["practice_wait"] = TRY["line"]
    elif not job and not why and now - TRY["calm"] >= CALM_SEC and now - TRY["at"] >= (EVERY_SEC if all(len(practice_rows(c)) >= ENOUGH for c in turns) else FIRST_SEC):
        chain = turns[TRY["turn"] % len(turns)]
        TRY["turn"] += 1                        # 道をまだ調べていないチェーンは飛ばす（次の回に、次のチェーン）
        if practice_ready(state, chain):
            seed = {p: {k: v for k, v in state[p].items() if k == chain or k.startswith(chain + "|")} for p in SEED}
            TRY.update(stop=False, at=now, chain=chain, job=TRY_POOL.submit(practice_run, chain, seed))
    if why:                                     # 古い入力で、送る係の練習が続かないように
        TRY["input"].clear()
        TRY["line"] = {}
        res["practice"], res["practice_wait"] = [], {}
    res["practice_rest"] = dict(TRY["rest"])


def step(state: dict) -> dict:
    t0 = clock()
    res = blank()
    state["seen_lots"] = {k: t for k, t in state.get("seen_lots", {}).items() if t0 - t < 3600}      # 1 時間見えなかった在庫は、次に出たら新しい機会
    state["asked"] = {k: t for k, t in state.get("asked", {}).items() if t0 - t < 3600}
    for k in PARTS + ("rest",):
        state.setdefault(k, {})
    (look_on if live_ctx() is not None else look_all)(state, res, t0)
    offers = res.pop("offers")
    if offers and live_ctx() is not None:      # ほかのチェーンで少し前に出した依頼も、一緒に渡す
        have = {f"{c}|{k}": int(v) for c, s in state["stock"].items() for k, v in (s.get("s") or {}).items()}
        offers += [o for o in again(have, {k for _, ks, _ in offers for k in ks})]
    offers = sorted((o for o in offers if o[2]["chain"] in PLACED), key=lambda x: -x[0])[:MAX_INTENTS]
    if offers:
        if live_ctx() is None:    # 本番の回し方では、試した時に付けてある
            state["asked"].update({k: clock() for _, ks, _ in offers for k in ks})
        res["intents"] = [x for _, _, x in offers]
        WAIT_AFTER["at"] = clock()
    waits = [x for x in res.pop("waits") if x["chain"] in PLACED]
    if waits:                                  # 予約は、送る係の別の道（live/comet_wait.py）が受け取る。いつもの依頼の後ろに置く
        res["intents"] = res.get("intents", []) + waits[-1:]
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


# CometSweeper の実行後バイトコード（solc 0.8.24・optimizer 200。源は、置く版を出す時に live/Contract.sol として一緒に入れる）。
RUNTIME = "0x608060405260043610610071575f3560e01c80637a4e4ecf1161004c5780637a4e4ecf146100d95780638da5cb5b146100f8578063cebf408f14610116578063fa461e331461007c575f80fd5b806323a69e751461007c5780632c8958f61461007c5780633fc8cef31461009d575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5061009b610096366004611c67565b610143565b005b3480156100a8575f80fd5b506001546100bc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100e4575f80fd5b5061009b6100f3366004611cf7565b610180565b348015610103575f80fd5b505f546100bc906001600160a01b031681565b348015610121575f80fd5b50610135610130366004611d21565b61024a565b6040519081526020016100d0565b6003546001600160a01b0316331461016e57604051630d84beff60e31b815260040160405180910390fd5b61017a84848484610666565b50505050565b5f546001600160a01b031633146101aa576040516330cd747160e01b815260040160405180910390fd5b6001600160a01b038216156101d4575f546101d09083906001600160a01b031683610a19565b5050565b5f80546040516001600160a01b039091169083908381818185875af1925050503d805f811461021e576040519150601f19603f3d011682016040523d82523d5f602084013e610223565b606091505b505090508061024557604051631fa04fcd60e11b815260040160405180910390fd5b505050565b5f805a5f549091506001600160a01b0316331461027a576040516330cd747160e01b815260040160405180910390fd5b8381101561029b57604051634a48966d60e01b815260040160405180910390fd5b600254156102bc57604051633ef3337560e01b815260040160405180910390fd5b600160028190555f906102d0908890611dcf565b6102dc9061ea60611de2565b90505f8767ffffffffffffffff8111156102f8576102f8611df9565b604051908082528060200260200182016040528015610321578160200160208202803683370190505b5090505f5b888110156104695789898281811061034057610340611e0d565b90506020028101906103529190611e21565b610360906020810190611e3f565b6001600160a01b031663c55dae636040518163ffffffff1660e01b8152600401602060405180830381865afa15801561039b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103bf9190611e5a565b8282815181106103d1576103d1611e0d565b60200260200101906001600160a01b031690816001600160a01b0316815250506104558a8a8381811061040657610406611e0d565b90506020028101906104189190611e21565b83838151811061042a5761042a611e0d565b602002602001015188604001355f1461044f5761044a62030d4087611dcf565b610b0e565b85610b0e565b61045f9086611dcf565b9450600101610326565b50868410156104ad5783875a61047f9086611e75565b60405163e226708160e01b815260048101939093526024830191909152604482015260640160405180910390fd5b6040850135158015906104c4575084608001358410155b156104d3576104d38583610e84565b600380546001600160a01b03191690555f60048190556002819055805b89811015610610575f83828151811061050b5761050b611e0d565b60209081029190910101516040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610559573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061057d9190611e88565b905080156105b6576105b684838151811061059a5761059a611e0d565b60209081029190910101515f546001600160a01b031683610a19565b670de0b6b3a76400008c8c848181106105d1576105d1611e0d565b90506020028101906105e39190611e21565b6105f1906060013583611de2565b6105fb9190611eb3565b6106059084611dcf565b9250506001016104f0565b50878110156106265780885a61047f9087611e75565b6040518581527f7f221332ee403570bf4d61630b58189ea566ff1635269001e9df6a890f413dd89060200160405180910390a15050505095945050505050565b6003546001600160a01b0316331415806106835750600254600114155b806106a75750600454828260405161069c929190611ec6565b604051809103902014155b156106c557604051630d84beff60e31b815260040160405180910390fd5b60016004555f8085136106d857836106da565b845b9050604082900361072b575f806106f384860186611cf7565b91509150808311156107185760405163d887771b60e01b815260040160405180910390fd5b610723823385610a19565b50505061017a565b5f80808061073b86880188612029565b9350935093509350805f036107d5575f89136107575788610759565b875b610762906120d9565b90505f610770836001611dcf565b90505b83518110156107d3576107c984828151811061079157610791611e0d565b6020026020010151856001846107a79190611e75565b815181106107b7576107b7611e0d565b60200260200101516040015184611183565b9150600101610773565b505b815f036108b2575f84608001518560600151876107f29190611de2565b6107fc9190611eb3565b610807906002611dcf565b90508181106108295760405163d887771b60e01b815260040160405180910390fd5b61083b8560400151865f0151836112b5565b8451602086015160405163e4e6e77960e01b81526001600160a01b039182166004820152602481018990526044810184905233606482015291169063e4e6e779906084015f604051808303815f87803b158015610896575f80fd5b505af11580156108a8573d5f803e3d5ffd5b5050505050610a0e565b5f836108bf600185611e75565b815181106108cf576108cf611e0d565b602002602001015190505f81604001516001600160a01b03168460011461091d57856108fc600287611e75565b8151811061090c5761090c611e0d565b602002602001015160400151610923565b86602001515b6001600160a01b03161090505f868661093d600188611e75565b866040516020016109519493929190612130565b60408051808303601f190181529190528351600380546001600160a01b0319166001600160a01b0390921691821790558151602083012060045590915063128acb08338461099e8c6120d9565b6109a888886112e4565b866040518663ffffffff1660e01b81526004016109c99594939291906121d7565b60408051808303815f875af11580156109e4573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a089190612233565b50505050505b505050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610a7d9190612255565b5f604051808303815f865af19150503d805f8114610ab6576040519150601f19603f3d011682016040523d82523d5f602084013e610abb565b606091505b5091509150811580610ae95750805115801590610ae9575080806020019051810190610ae79190612266565b155b15610b0757604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f610b1c62030d4083611dcf565b5a1015610b2a57505f610e7d565b610b376020850185611e3f565b6001600160a01b0316639ff567f8610b556040870160208801611e3f565b6040516001600160e01b031960e084901b1681526001600160a01b039091166004820152602401602060405180830381865afa158015610b97573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bbb9190611e88565b5f03610bc857505f610e7d565b6040805160a081019091525f9080610be36020880188611e3f565b6001600160a01b03168152602001866020016020810190610c049190611e3f565b6001600160a01b03168152602001856001600160a01b03168152602001866040013581526020015f8152509050845f016020810190610c439190611e3f565b6001600160a01b0316637ac88ed1610c616040880160208901611e3f565b604080516001600160e01b031960e085901b1681526001600160a01b0390921660048301528801356024820152604401602060405180830381865afa925050508015610cca575060408051601f3d908101601f19168201909252610cc791810190611e88565b60015b610cd7575f915050610e7d565b608082018190525f03610ced575f915050610e7d565b60408082015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610d35573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d599190611e88565b90505f6020610d7e846080015160808a60400135901b610d799190611eb3565b61133b565b901b90505f5b610d916080890189612285565b9050811015610ddc57610dd48483610dac60808c018c612285565b85818110610dbc57610dbc611e0d565b9050602002810190610dce9190611e21565b89611430565b600101610d84565b5060408084015190516370a0823160e01b8152306004820152670de0b6b3a76400009160608a01359185916001600160a01b0316906370a0823190602401602060405180830381865afa158015610e35573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e599190611e88565b610e639190611e75565b610e6d9190611de2565b610e779190611eb3565b93505050505b9392505050565b6001546001600160a01b031680610e9e6020850185611e3f565b6001600160a01b03161461103357610eba600262030d40611eb3565b610ec49083611dcf565b5a1080610ef45750610ef2610edf6040850160208601611e3f565b610eec6020860186611e3f565b83611596565b155b15610efe57505050565b5f6001600160a01b038216610f166020860186611e3f565b6001600160a01b03161090505f610f306020860186611e3f565b604080516001600160a01b039092166020830152606080880135918301919091520160408051601f19818403018152918152909150610f7490860160208701611e3f565b600380546001600160a01b0319166001600160a01b0392909216919091179055805160208083019190912060045561103090610fb69060408801908801611e3f565b853085610fc660408b01356120d9565b87610fe55773fffd8963efd1fc6a506488495d951d5263988d25610fec565b6401000276a45b876040516024016110019594939291906121d7565b60408051601f198184030181529190526020810180516001600160e01b0316630251596160e31b179052611747565b50505b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015611077573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061109b9190611e88565b905083604001358111156110b0575060408301355b805f036110bd5750505050565b604051632e1a7d4d60e01b8152600481018290526001600160a01b03831690632e1a7d4d906024015f604051808303815f87803b1580156110fc575f80fd5b505af115801561110e573d5f803e3d5ffd5b50505f80546040519193506001600160a01b0316915083908381818185875af1925050503d805f811461115c576040519150601f19603f3d011682016040523d82523d5f602084013e611161565b606091505b5050905080610b0757604051631fa04fcd60e11b815260040160405180910390fd5b60408084015181516001600160a01b03858116602083018190529382018590525f93921690911090829060600160408051808303601f190181529190528651600380546001600160a01b0319166001600160a01b039092169182179055815160208301206004559091505f90819063128acb083086896112038d836112e4565b886040518663ffffffff1660e01b81526004016112249594939291906121d7565b60408051808303815f875af115801561123f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112639190612233565b9150915085846112735781611275565b825b1461129357604051637504f48160e01b815260040160405180910390fd5b8361129e57816112a0565b805b6112a9906120d9565b98975050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b390606401610a44565b5f806112f7845f015185602001516117b4565b90508261131a57605f61130b826064611de2565b6113159190611eb3565b611331565b606461132782605f611de2565b6113319190611eb3565b9150505b92915050565b5f815f0361134a57505f919050565b50600181608081901c156113635760409190911b9060801c5b604081901c156113785760209190911b9060401c5b602081901c1561138d5760109190911b9060201c5b601081901c156113a25760089190911b9060101c5b600881901c156113b75760049190911b9060081c5b600481901c156113cc5760029190911b9060041c5b600281901c156113de57600182901b91505b5f5b600781101561140b5760016113f58486611eb3565b6113ff9085611dcf565b901c92506001016113e0565b506114168284611eb3565b82111561142a576114278284611eb3565b91505b50919050565b61143d62030d4082611dcf565b5a1061017a575f805f611451878787611892565b925092509250825f1480611463575081155b156114705750505061017a565b3661147b86806122d2565b61148b6040890160208a01612317565b60ff1681811061149d5761149d611e0d565b90506060020190505f8160400160208101906114b99190611e3f565b6001600160a01b039081169084161090505f896114d689806122d2565b6114e660408c0160208d01612317565b5f6040516020016114fb959493929190612330565b60408051601f19818403018152919052905061151a6020840184611e3f565b600380546001600160a01b0319166001600160a01b0392909216919091179055805160208083019190912060045561158a9061155890850185611e3f565b8830858a876115745761156f8b600160c01b611eb3565b610fec565b8a876040516024016110019594939291906121d7565b50505050505050505050565b60408051600481526024810182526020810180516001600160e01b0316630dfe168160e01b17905290515f91829182916001600160a01b038816916115db9190612255565b5f60405180830381855afa9150503d805f8114611613576040519150601f19603f3d011682016040523d82523d5f602084013e611618565b606091505b5060408051600481526024810182526020810180516001600160e01b031663d21220a760e01b17905290519294509092505f9182916001600160a01b038a16916116629190612255565b5f60405180830381855afa9150503d805f811461169a576040519150601f19603f3d011682016040523d82523d5f602084013e61169f565b606091505b50915091508315806116af575081155b806116bb575060208351105b806116c7575060208151105b156116d8575f945050505050610e7d565b856001600160a01b0316876001600160a01b031611156116f6579495945b866001600160a01b0316838060200190518101906117149190611e88565b1480156112a95750856001600160a01b03168180602001905181019061173a9190611e88565b1498975050505050505050565b5f836001600160a01b0316835a61175e9190611e75565b8360405161176c9190612255565b5f604051808303815f8787f1925050503d805f81146117a6576040519150601f19603f3d011682016040523d82523d5f602084013e6117ab565b606091505b50505050505050565b5f805f846001600160a01b03168460ff166001146117d957633850c7bd60e01b6117e2565b6339db007960e21b5b60408051600481526024810182526020810180516001600160e01b03166001600160e01b0319909416939093179092525161181d9190612255565b5f60405180830381855afa9150503d805f8114611855576040519150601f19603f3d011682016040523d82523d5f602084013e61185a565b606091505b509150915081801561186e57506020815110155b1561188a57808060200190518101906118879190611e88565b92505b505092915050565b5f8080620f42406118a960608601604087016123d0565b63ffffffff161015806118d35750620f42406118cb60808601606087016123d0565b63ffffffff16115b156118e3575f8092509250611bc3565b602086015186516040516313feacff60e31b81526001600160a01b0380841660048301525f93921690639ff567f890602401602060405180830381865afa158015611930573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906119549190611e88565b94505f8860800151866119679190611eb3565b60608a015160808b015161197c906003611de2565b6119869190611eb3565b6119909190611dcf565b61199b906002611dcf565b90508086116119aa575f6119b4565b6119b48187611e75565b95505f5b6119c288806122d2565b9050811015611aae575f6119f56119d98a806122d2565b848181106119e9576119e9611e0d565b90506060020185611bcc565b9050805f03611a11575f80859750975097505050505050611bc3565b611a2160408a0160208b01612317565b60ff16821015611a3957968702606090811c8802901c965b611a4960408a0160208b01612317565b60ff168203611a6057929450919250839183611a71565b611a6e8160608c901b611eb3565b99505b611a7b89806122d2565b83818110611a8b57611a8b611e0d565b9050606002016040016020810190611aa39190611e3f565b9350506001016119b8565b5088604001516001600160a01b0316826001600160a01b031614611adc57505f94508493509150611bc39050565b620f4240611af060a0890160808a016123d0565b611b009063ffffffff1688611de2565b611b0a9190611eb3565b9550633b9aca00611b5c611b2460608a0160408b016123d0565b611b3190620f42406123f3565b611b4b9063ffffffff1669d3c21bcecceda1000000612417565b69ffffffffffffffffffff1661133b565b611b66908a611de2565b611b709190611eb3565b975087831115611bbf57620f4240611b8e6080890160608a016123d0565b63ffffffff16611b9e8a86611e75565b611ba89190611de2565b611bb29190611eb3565b611bbc9084611e75565b94505b5050505b93509350939050565b5f611bf3611bdd6020850185611e3f565b83611bee6060870160408801611e3f565b611596565b611bfe57505f611335565b611c23611c0e6020850185611e3f565b611c1e6040860160208701612317565b6117b4565b90508015801590611c545750611c3f6060840160408501611e3f565b6001600160a01b0316826001600160a01b0316115b1561133557610e7d81600160c01b611eb3565b5f805f8060608587031215611c7a575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115611c9f575f80fd5b818701915087601f830112611cb2575f80fd5b813581811115611cc0575f80fd5b886020828501011115611cd1575f80fd5b95989497505060200194505050565b6001600160a01b0381168114611cf4575f80fd5b50565b5f8060408385031215611d08575f80fd5b8235611d1381611ce0565b946020939093013593505050565b5f805f805f858703610100811215611d37575f80fd5b863567ffffffffffffffff80821115611d4e575f80fd5b818901915089601f830112611d61575f80fd5b813581811115611d6f575f80fd5b8a60208260051b8501011115611d83575f80fd5b6020928301985096505087013593506040870135925060a0605f1982011215611daa575f80fd5b506060860190509295509295909350565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561133557611335611dbb565b808202811582820484141761133557611335611dbb565b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f8235609e19833603018112611e35575f80fd5b9190910192915050565b5f60208284031215611e4f575f80fd5b8135610e7d81611ce0565b5f60208284031215611e6a575f80fd5b8151610e7d81611ce0565b8181038181111561133557611335611dbb565b5f60208284031215611e98575f80fd5b5051919050565b634e487b7160e01b5f52601260045260245ffd5b5f82611ec157611ec1611e9f565b500490565b818382375f9101908152919050565b6040516060810167ffffffffffffffff81118282101715611ef857611ef8611df9565b60405290565b60405160a0810167ffffffffffffffff81118282101715611ef857611ef8611df9565b604051601f8201601f1916810167ffffffffffffffff81118282101715611f4a57611f4a611df9565b604052919050565b803560ff81168114611f62575f80fd5b919050565b5f82601f830112611f76575f80fd5b8135602067ffffffffffffffff821115611f9257611f92611df9565b611fa0818360051b01611f21565b82815260609283028501820192828201919087851115611fbe575f80fd5b8387015b8581101561201c5781818a031215611fd8575f80fd5b611fe0611ed5565b8135611feb81611ce0565b8152611ff8828701611f52565b8682015260408083013561200b81611ce0565b908201528452928401928101611fc2565b5090979650505050505050565b5f805f8084860361010081121561203e575f80fd5b60a081121561204b575f80fd5b50612054611efe565b853561205f81611ce0565b8152602086013561206f81611ce0565b6020820152604086013561208281611ce0565b60408201526060868101359082015260808087013590820152935060a085013567ffffffffffffffff8111156120b6575f80fd5b6120c287828801611f67565b949794965050505060c08301359260e00135919050565b5f600160ff1b82016120ed576120ed611dbb565b505f0390565b80516001600160a01b0390811683526020808301518216908401526040808301519091169083015260608082015190830152608090810151910152565b5f61010080830161214184896120f3565b60a08401919091528551908190526101208301906020908188015f5b8281101561219e57815180516001600160a01b0390811687528582015160ff168688015260409182015116908601526060909401939083019060010161215d565b5050505060c08301949094525060e0015292915050565b5f5b838110156121cf5781810151838201526020016121b7565b50505f910152565b5f60018060a01b038088168352861515602084015285604084015280851660608401525060a0608083015282518060a084015261221b8160c08501602087016121b5565b601f01601f19169190910160c0019695505050505050565b5f8060408385031215612244575f80fd5b505080516020909101519092909150565b5f8251611e358184602087016121b5565b5f60208284031215612276575f80fd5b81518015158114610e7d575f80fd5b5f808335601e1984360301811261229a575f80fd5b83018035915067ffffffffffffffff8211156122b4575f80fd5b6020019150600581901b36038213156122cb575f80fd5b9250929050565b5f808335601e198436030181126122e7575f80fd5b83018035915067ffffffffffffffff821115612301575f80fd5b60200191506060810236038213156122cb575f80fd5b5f60208284031215612327575f80fd5b610e7d82611f52565b5f610100808301612341848a6120f3565b60a08401919091528590526101208201865f5b878110156123b257813561236781611ce0565b6001600160a01b03908116845260209060ff612384858401611f52565b1682860152604091508184013561239a81611ce0565b16908401526060928301929190910190600101612354565b505060ff94851660c08401529290931660e090910152949350505050565b5f602082840312156123e0575f80fd5b813563ffffffff81168114610e7d575f80fd5b63ffffffff82811682821603908082111561241057612410611dbb565b5092915050565b5f69ffffffffffffffffffff8084168061243357612433611e9f565b9216919091049291505056fea2646970667358221220e49f725bda7c7a4cf751270fe62c5f6f028b6e25975fed6c34aba9919aaa4bac64736f6c63430008180033"
