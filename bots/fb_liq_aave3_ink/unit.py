"""fb_liq_aave3_ink：Ink（chainId 57073）の Aave v3（Pool 0x2816cf15f6d2a220e789aa011d5ee4eb6c47feba）の清算を、本番と同じ取引の eth_call で試算する。
作り手：earner（Claude Opus 5.6、2026-12-25）。送る所は bots/fb_liq_aave3_soneium（共有の実行契約）、回し方は bots/fb_liq_aave_mantle_agni の写し。新しいのは Uniswap v4 での売り。

期待値：値下がりの日に 0〜4 回。12-04〜12-06 の 72 時間で「1 つ前のブロックですでに割れていた」のは 6 人だけで、この単位の試算は 2,065・39・14.5・9.9・2.8・0.9 ドル
  （どれもガス代の後・勝率は入っていない・未実現）。6 人とも割れてから 1 ブロック（約 1 秒）で取られ始めたので、取れるのはこの一部。ふだんの日は 0。
うまくいっている印：debt_cover_pct が上がっていく。清算が出た日に sim_positive_step が 1 以上、race_cum の sim_first が 1 以上。
だめな印：race_cum が auction と lost_race だけ（値段の更新と同じブロックで取られている）。fail_kind に rpc_range・rpc_denied が毎回。sim_revert_swap だけ。
待っている出来事：WETH・kBTC の急な値下がり。最後にまとまって出たのは 2026-12-05 22:10 JST（ブロック 62,977,833。72 時間で 10 ドル以上が 58 件）。次は値段しだい。

まねた相手（受領書は 12-25 に読んだ）：0xf797c2dd29c4aa91b0c7fd038f4bd84bd79a4ffd（送り主 0x3bd76d3d2e36141c0915df14d10153a4f3ff58ff、関数 0x81c14b3c）。
  0x4c2272b4…（ブロック 62,927,360）：10,010.81 USD₮0 を返済 → 0.24659457 kBTC → Uniswap v4 の kBTC/USD₮0 のプールで売る。+561.83 USD₮0、ガス 71.5 万・約 0.01 ドル。元手なし。
  同じ形：0x7810a69f5a05b66d676ea6853686fb3a140616ba（0x30262c53… +138.22 USD₮0、0xb0303f42… +39.07 USD₮0。ガスは 1.67・2.67 ドル）。
まねない相手：0x9cbb82b9…（33.8 万ドルの 0xf0005f13…）は、担保を自分の別の番地 0x51c72848… に渡して現金をもらう形＝在庫が要る。
外から取れない分：返済の 66%（90.4 万ドル）は、値段の更新と清算を 1 つの取引にまとめる入口 0x3efbabe0… を通っていた。race の auction に分けて数える。

やること（1 回 = 30 秒ごと。読むのは 1 つのブロックに固定する）：
  1. 資産・値段・aToken／借入トークン・清算の上乗せを読む。2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側＋Pool ができたブロックまでさかのぼる）。
  3. 健全度 1.10 未満は毎回、ほかは順ぐりに読む。割れる直前の人がいれば、その人だけを 1 秒おきに読む。
  4. 1 を割った人を、本番で送るのと同じ calldata（live/shared/Executor.sol の run(...)）で試算する：
     プール自身のフラッシュローン → liquidationCall → 担保を全部売る → 返す → 残りを WETH に換える（送る係の CASH の表にある Ink の通貨は WETH だけ）。
     **v4 の売り方**：共有の契約には unlockCallback が無いので、担保を Universal Router に送り、Router の execute（SETTLE → SWAP_EXACT_IN → TAKE）を手順の 1 つとして呼ぶ。
     送る・売る・受け取るは同じ取引の中。売り切れなければ PoolManager が取り消すので、Router に置き去りにならない。
  5. 道と額は、ガス代（L1 の分も）を引いた後の額で選ぶ。ガスを見積もれない回は数えない。依頼は 60 秒に 1 人。共有の契約が Ink に置かれるまでは出ない（wait_executor）。
  6. 載った清算と見比べて won_race（うちの取引が着地）・auction・lost_race・unknown と、detected_first・sim_first を分けて数える。
**est_net_usd は、誰にも先を越されなければの額（優先手数料の見込みは引いてある）。** 実資金なし・送信なし・鍵なし。割り込みはしない。自己完結（他の bot を import しない）。
確かめていないこと：サーバーの中継での 1 回の秒数、本番で先に出せるか、借り手の網羅率（さかのぼりが終わるまで低い）。"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_ink"
CHAIN = "ink"
RELAY = "http://127.0.0.1:8545/paper/ink"
ZERO = "0x" + "0" * 40

# ---------- 市場の設定（番地はどれも 12-25 に公開ノードの eth_call で確かめた） ----------
POOL = "0x2816cf15f6d2a220e789aa011d5ee4eb6c47feba"       # Aave v3.3 以降（POOL_REVISION 11）。getReservesList() は 14 資産
WETH = "0x4200000000000000000000000000000000000006"       # 18 桁
WNATIVE = WETH
KBTC = "0x73e0c0d45e048d25fc26fa3159b0aa04bfa4db98"       # kBTC（8 桁）
USDT0 = "0x0200c29006150606b650577bbe7b6248f58470c1"      # USD₮0（6 桁）
USDC = "0x2d270e6886d130d724215a266106e6832161eaed"       # USDC（6 桁）
USDG = "0xe343167631d89b6ffc58b88d6b7fb0228795491d"       # USDG（6 桁）
GHO = "0xfc421ad3c883bf9e7c4f42de845c4e4405799e73"        # GHO（18 桁）
CASH_OUT, CASH_DEC = WETH, 18                              # 利益を受け取る通貨。送る係の CASH の表にある Ink の通貨は WETH だけなので、同じ取引の終わりに WETH へ換える
STABLES = (USDT0, USDC)
MIDS = (USDC, USDT0, WETH)                                 # 2 段の道の中継
EARNERS = ("0xf797c2dd29c4aa91b0c7fd038f4bd84bd79a4ffd", "0x7810a69f5a05b66d676ea6853686fb3a140616ba", "0x775ce205ff9f9bde0986269e752a1dc7fd343c32",
           "0x03971cb84e848910aae9379ad66aa5eada8f5359", "0x9cbb82b990ed997d440db1119d07519777c00005", "0x09f0fd282f5fd41816c9e20f86de31ef55549d04")
AUCTION = "0x3efbabe0ee916a4677d281c417e895a3e7411ac2"    # 値段の更新と清算を 1 つの取引にまとめる入口（取引の宛先）。ここを通った清算は、外から先に出しようがない
# 売り場。Uniswap v4 は、共有の実行契約に unlockCallback が無いので、Universal Router に手順の 1 つとして売らせる（呼び返しは Router が受ける）
V4_ROUTER = "0x112908dac86e20e7241b0927479ea3bf935d1fa0"  # Universal Router。poolManager() は 0x360e68fa…fb32
V4_HOOK = "0xe449e013004db4a5681e9622ca10c5ba0ea610cc"    # 勝者が使った v4 のプール 6 つに共通のフック（手数料が動く）
V4_FEE, V4_TICK = 0x800000, 1
V4_PAIRS = ((USDT0, USDC), (USDT0, WETH), (USDT0, KBTC), (USDC, WETH), (USDC, KBTC), (USDC, USDG), (WETH, KBTC))      # StateView の getLiquidity が 0 でない組
CL_FACTORIES = ("0x7660bf2adefc687c22906112ca323d60a00358cf", "0x04625b046c69577efc40e6c0bb83cdbafab5a55f")            # 集中流動性（getPool は tickSpacing で引く）
CL_TICKS = (1, 10, 50, 100)
GAS_ORACLE = "0x420000000000000000000000000000000000000f"  # OP Stack の L1 手数料（getL1Fee(bytes)）
L1_FEE_USD_MAX = 0.10                                      # L1 手数料が読めないときの値（12-05 の勝者の受領書で最大 約 0.07 ドル）
BID_SHARE = 0.07                                           # まねた相手が優先手数料に払った割合。1 ブロック前から割れていた 8 件の受領書で 0・1.2・1.9・4・4.2・6.8・6.9・21%（21% は 36 ドルの小口）。est_net_usd から引く
OUR_SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"    # うちの送信者（公開の番地）
LOG_CHUNK = 5000
BACK_FLOOR = 19_875_000                                    # Pool は 19,875,000〜20,000,000 の間にできた（eth_getCode を二分）
SEED_USERS = ("0x76e112e0e3c9f76a9368c4fe813ff8aa3d76e8dc", "0x3801e5d2ef7e6f473fbde1b1a2a8681291b3fcf0", "0x031f72deb03c509af42624ddcd1f63fce5ecb220",
              "0x7fbfe8ffc59753104f890461d3c5caf5235062e5", "0x01f3c533cd35ddcb9eb62056cfd163f242d715fb", "0x306951f02bdd4a9cb4913cf895188661dfad0001",
              "0x2035e4ce5b2ed5a4611b6c0239f3f6820676fef9", "0x8cf40af07ab2c352ff0d950f8d8b7e116289b9d4", "0xd6b9eb8ea3c45dedcf55c9910225acf45cf9c6ba",
              "0xe586b0a7abe605e466090b520ec7166429c096b4", "0x81231357a913ec6e1f3afbce8e662632c1c8eee5", "0xcc679d3d8c73a23c2bbef55b86b4fedcab601acb",
              "0xd79c0bbc87704af4f21c67697e5be76d8cc14649", "0x2e8fba7125cfad75b8bc750832b06acae9729b16", "0xf070774d3ee9fa5245e75c3935ab80826f3ea16d",
              "0xe572b22ec298cfb07e732053cc8e4df1d701f06a", "0x868dde4b1648dbd588f0f97b822471d6297028aa", "0xed2e818a742f7d34362b778825e3a574ae79b322",
              "0xd3e1d9e51407dab416019ca35f612b7c9a5b7b34", "0x2a0945f04e766bf91a0a6edfc0e253c26b77c5a5", "0x3392b0d91e422ed2164bdce4ebae9e91fa8ece56",
              "0x33badc17296e5b45fec1230ccb930fa24674affb", "0x7949410b8d5ebd53178f7cfb24bc1f7b4c51a9f1", "0x770a9bf3943be898f4fdafab72f9da252dd070ae",
              "0x5e0f3f37b89fcb4ab3959ad678ac1ab98e27edac", "0x1ddb0af7390e8ef53fdc7e4f828e303b5c5d494f", "0xddb1e626c82d66d589a6911db316d53d25044944",
              "0xef1ec136931ab5728b0783fd87d109c9d15d31f1", "0xefd28ef6a78cc4ee89f17a57a200856b29e4638e", "0x2414077b025d028ece5b3a328a45122ba045850c",
              "0xa3a5fc71b407f2cc5d8b8d8139f8a4e752915474", "0x97e41c7bad960e79ca6b455c2e8869dfd9697519", "0x4dc3c2b163af7cb28aad71d448aa2dca23dd5608",
              "0x2cc5aa40ef5608b430eac55a22a04a24c4666c83", "0xe10c0e94b2c87cebca499ae421de8b8dc8467256", "0x57d942bfab409ef6f0487640ff787f950ea909a4",
              "0x37a4c06ae69051b103d7a731b50f8f3728c346e5", "0xcd3872136929990763902d2699389a660abaf45f", "0x9547ffa1dadf27a6ab2a919ba70b44d0fc1b8ec1",
              "0x72c617710b3df439a15329da240c7ea2a5005e5c", "0xf58319b22a30f31d8d90d15a74d565a17afd9d38", "0x74c996d9e20f40241a9eb6e9ac9530d124b0297e",
              "0xd6ea1cebfdc22c5b452b12a11cdf8c840bde2a0b", "0xa7c3d6ddc9e1e5addf3b907af7c14b56befbce41", "0x766e8c3f2b9bcb603d0e6249c0f8a965fd3c0b66",
              "0x4ada3c1272bcf47ff619a1cab17dc8e4438431b0", "0x89d2dd5e58d1dc88e32d46f294bac6c68a4a2b42", "0x45d184aa8f4c211000690a03527d7234936e93a2",
              "0xfc3cb967050885bc869b8d7abc94e703a7bd6673", "0x36cedcd4af222ad126aa8f19b90bb53e763afa9e", "0x31b9d73aef72a58bc0274fb9f54229cb649ed4b4",
              "0xbd0c31d74b3282e17434d3061be1e488bf8c1ce1", "0xc9bf59e2d72263166e54ef3fa1754cd3c06b20bb", "0x2601db7e117432b16d89b43dfa8f4bbbf92ec63d",
              "0xf5f3590228abf77d01fcdc8bdeae330472bcf809", "0xf1675316a7ffb0a4a9de530449b7434981a3066b", "0x77f4c585e849f6b29c96f3ba8186b91ebb108664",
              "0x86432cfc39d2763d30307f93f78aa65f39a8ca3d", "0x63f7784c00454549b6188fcc324647b04a741a73", "0x15bd8738bc18c0a5343131c2551af96d121f0046",
              "0xd169926cf97269aecaf9c99c8b2b0d8aee497236", "0xf6503eb60b7cf9e26b0fa5ce9823189d4f58d14a", "0xbadeb1b3dcec000a1f24b7acfaeefdb8adf4c23c",
              "0x96cfb547c5fefb46e113e3f88eb987037a81dec5", "0x6a601ba8a357a7e5ca7e65393f9bbda11b111cad", "0xb871bd783da92bfd46f92f402e7a9e84ec232ffa",
              "0x1e3bb608000c2f0d664bc07d829de4e8d0022c48", "0x05ca4c1bf15f21e555753e883aaed535294c54a9", "0x7e7279695eb55dcc3891664c3a6605ba52afc578",
              "0xf98dd16b8ce983bec0b743c33a54f65640ca52ba", "0x73b87a9ce2e651e618fd23f4a1003c0d7a0ff7e1", "0xe61a4766da804b11734894d1031648b2bff7012c",
              "0x484b35497d57fe3451324bc1cb7e36c610bac494", "0x07322b23e40a11c776126c4fdd80f972d65e5a58", "0x8fcad5178d3fe07696f6a3798cf53fdc630b4fbd",
              "0xfaaa096f90bf532ce5d8ad39ca547d8d40749ff2", "0xda041d256c9819006a17baf7c7f6940fb15ad184", "0xd9a5b8c4428db19c54611504c021f11204140db9",
              "0x742a1e668a4be2352327ff9a0444778142b23175", "0x23c38d5c97d4255ad5eaddd7563483a3e6436b23", "0xc2fcf217073444f25037894e2b9fa9db3644178c",
              "0xfe5587347d44512079116a90e29b78b2a7bbce65", "0xfc84f54e3f10fe6ab683c90f93e43cbcd39799fd", "0x3d772b80f6f5d2d58afb2884deef5784bc722251",
              "0x80ee14332aa8cc54a1fff2754b6fd3490f3205e0", "0x971616d0cab0f72f698d347dbc0270bcd7fda151", "0xd0dd640c547fddc94bf5abe7b593dd4e6e80cc0b",
              "0xd9c6c5fcf6af3e3eebadf1b3df1db19810b1615e", "0xf70176657654dca0db51429e115b45903c254892", "0xf06dae6bf51523f2b77c6a182c7ca684af9e29df",
              "0x3a678e991dfd9c425678b0115a83eb28bcfd30e0", "0xd0b74bae747a7756644b1f453577449055693a6c", "0xf6444d84937f5b5f16305f84c2b2e07f678a9663",
              "0xa7a28a9a94ddda04fa94a220c2075e8477b921df", "0xffa50fb0b7ce60a9f7abb9bffcef4b877211a510", "0xe95a0dbbc509e655df20e33dfdcd82e40c97de12",
              "0x093bdd8ea868f919e5d8382e501db70c70146bcd", "0x4f2250f76b3d1fdca2b42b305ab37260c6fbe520", "0x6e2e578fb79398da14cde78b7e432853fcdd60d2",
              "0x0fded0cbe1eb597f95eebee15d0356018d85eaf1", "0xb157f44fcf8573f11070a07aa1b47ee000d60ec7", "0x7112ef5d25a95485101d61b94ce33dae60fa7fe9",
              "0x1eeed9fe9bf2ce70d14bffff591d3b73742ffe99")                                    # 12-04〜12-06 に清算された人
# ---------- ここから下は市場によらない ----------
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
SIM_GAS = 8_000_000
DRY_ADDR = "0x00000000000000000000000000000000000fb57a"    # 仮の置き場所（共有の契約がこのチェーンに未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e7"   # 仮の owner（eth_call の from に使うだけ）
BIG = 2 ** 200               # 試算の minProfit。必ず足りないので NoProfit(got, need) で取り消され、got が利益

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
MIN_CHUNK = 125
LOG_LAG = 2
FWD_CHUNKS = 3
BACK_CHUNKS = 10
FWD_START = 2000
MAX_BORROWERS = 20000
HEAVY_SEC = 20
HEAVY_BUDGET_SEC = 4
SWEEP_CHUNKS = 4
HOT_HF = 1.10
HOT_N = 450
CHUNK_UP_OK = 40
MC_CHUNK = 150
MAX_CANDIDATES = 4
MAX_ROUTES = 10
KEEP_ROUTES = 4              # 前に道を比べた組は、良かった順のこの本数だけ比べる（RANK_TTL まで）
RANK_TTL = 900
TOP_ROUTES = 2
LADDER = (300_000, 100_000, 30_000, 10_000, 3_000, 1_000, 300)      # 返せる上限のほかに試す額（ドル）
PROBE_USD = 10_000           # 道を比べる額（これ以下でいちばん大きい候補）
REFINE = (1.5, 0.7)
DUST_USD = 1000.0            # Aave v3.3：借金も担保も、残すなら 1,000 ドル以上
FULL_USD = 2000.0            # 借金か担保がこれ未満なら全額返せる。それ以外は健全度 0.95 を割るまで借金の合計の半分まで
MIN_DEBT_USD = 2.0
STEP_BUDGET_SEC = 24
SIM_MIN_SEC = 12
RPC_MIN_SEC = 0.3
MAX_PAIRS = 4
MIN_BONUS = 0.045
BOUND_SLACK = 1.5
GAS_TRIES = 3
SKIP_LONG_SEC = 6 * 3600
RETRY_FIRST_SEC, RETRY_MAX_SEC = 30, 600
LONG_WHY = ("dust_skipped", "sim_revert_route")
SIG_DEBT, SIG_HF = 0.02, 0.002
PX_SWEEP = 0.02
SWEEP_HF, SWEEP_MAX = 1.5, 1800
HEAD_BACK = 50
COVER_SEC = 3600
NEAR_HF, NEAR_USD, NEAR_N, NEAR_SEC, NEAR_GAP = 1.001, 50.0, 20, 20, 1.0      # 割れる直前の人を、回の残りの間 1 秒おきに読む（本番に置いた後は runner が毎ブロック動かすので使わない）
ASK_GAP = 60                 # 同じ人の依頼を出し直す間隔。送る係は 60 秒に 1 本しか受け取らない
AUCTION_READS = 6            # 1 回に、清算の取引の宛先を読む数

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_REPAY = "0x" + kec(b"Repay(address,address,address,uint256,bool)").hex()       # topics[2] = 借り手
USER_TOPICS = (T_BORROW, T_REPAY)                                                  # どちらも topics[2] が借り手
STEP = "(address,address,address,uint256,bytes)"      # 共有の実行契約の手順：to・cb・balToken・pos・data（live/shared/README.md）
S_RUN = sel("run(" + STEP + "[],address,uint256,address[])")
S_EXECUTE = sel("execute(bytes,bytes[])")             # Universal Router（期限なしの形）
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_PROVIDER = sel("ADDRESSES_PROVIDER()")
S_ORACLE = sel("getPriceOracle()")
S_UNIT = sel("BASE_CURRENCY_UNIT()")
S_RDATA = sel("getReserveData(address)")
S_USERCONF = sel("getUserConfiguration(address)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_PRICE = sel("getAssetPrice(address)")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_SUPPLY = sel("totalSupply()")
S_CLPOOL = sel("getPool(address,address,int24)")
S_L1FEE = sel("getL1Fee(bytes)")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
E_ERROR = sel("Error(string)")
E_DUST = sel("MustNotLeaveDust()")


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


PIN = {"block": "latest", "until": None, "lost": 0}      # 1 回の間だけ：読むブロックと、待ってよい時刻（step が始めに入れ、終わりに戻す）
# 固定したブロックの状態をまだ（もう）持っていないノードの返事。12-25 05:35 に本番で「no available upstreams」が 259 回で 7 回出て、その回が丸ごと失敗していた
NO_STATE = ("no available upstreams", "header not found", "missing trie", "state not available", "state is not available", "unknown block", "block not found",
            "historical state", "latest consensus block", "beyond current head", "greater than latest", "after last accepted", "unfinalized",
            "block does not exist", "could not find block", "block is out of range", "future block")


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=wait_left(timeout))
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=wait_left(timeout))
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def wait_left(timeout):
    """この RPC に待ってよい秒数（その回の残り時間まで）。残りが無ければ呼ばない。"""
    if PIN["until"] is None:
        return timeout
    left = PIN["until"] - time.time()
    if left < RPC_MIN_SEC:
        raise requests.exceptions.Timeout("timed out (step budget)")
    return min(timeout, left)


def rpc_at(method, params):
    """固定したブロックで読む。ノードがそのブロックをまだ持っていなければ 1 回だけ待って読み直し、だめならこの回の残りは最新で読む（pin_lost に数える）。"""
    for again in (0, 1):
        try:
            return rpc(method, [params[0], PIN["block"], *params[1:]])
        except RpcError as e:
            if PIN["block"] == "latest" or not any(x in str(e).lower() for x in NO_STATE):
                raise
            if not again:
                time.sleep(0.3)
    PIN["block"], PIN["lost"] = "latest", PIN["lost"] + 1
    return rpc(method, [params[0], "latest", *params[1:]])


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx.update({"from": frm, "gas": hex(SIM_GAS)})
    return bytes.fromhex(rpc_at("eth_call", [tx] + ([override] if override else []))[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        out += decode(["(bool,bytes)[]"], ret)[0]
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "only the latest" in m and "blocks are served" in m:
        # 12-19 judge：中継の BSC の提供元の一つは最新 250 ブロックの logs しか出さない（さかのぼりで断られ、rpc_denied 1237/2511 runs）。
        # 単位の誤りではなく提供元の窓なので errors に数えない（rpc_ で始めない）。中継は提供元を回すので次の回にまた読む。
        return "provider_window"
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "beyond current head" in m:        # 範囲が広いのではなく、提供元が遅れているだけ（hyperlend と同じ直し）
        return "rpc_lag"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def is_revert(e):
    """契約が答えた失敗（取り消し・形の違う戻り値）か。RPC の失敗なら False。"""
    if isinstance(e, requests.exceptions.RequestException):
        return False
    return not isinstance(e, RpcError) or bool(e.data) or "revert" in str(e).lower()


# ---------- 試算する取引（共有の実行契約 live/shared/Executor.sol の run に渡す手順） ----------

def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def dry_override():
    """共有の実行契約（owner だけ仮のもの）を仮の番地に置く state override。"""
    return {DRY_ADDR: {"code": RUNTIME}}


def fn(sig, *args):
    types = sig[sig.index("(") + 1:-1]
    return sel(sig) + encode(types.split(","), list(args))


def v4_sell(tok, path, me):
    """Universal Router の execute の calldata：Router が今持っている tok を全部、v4 の path の順に売り、受け取った分を me に渡す。
    SETTLE（Router の残高を全部払い込む）→ SWAP_EXACT_IN（払い込んだ分を全部）→ TAKE（受け取れる分を全部）。
    プールが浅くて全部は売れないときは、払い込みが余って PoolManager が取り消す＝Router に置き去りにならない。"""
    keys = [(cur, fee, tick, hook, b"") for cur, fee, tick, hook in path]
    params = [encode(["address", "uint256", "bool"], [tok, 2 ** 255, False]),
              encode(["(address,(address,uint24,int24,address,bytes)[],uint128,uint128)"], [(tok, keys, 0, 0)]),
              encode(["address", "address", "uint256"], [path[-1][0], me, 0])]
    return S_EXECUTE + encode(["bytes", "bytes[]"], [b"\x10", [encode(["bytes", "bytes[]"], [b"\x0b\x07\x0e", params])]])


def swap_steps(tok, route, me):
    """tok を持っている分だけ全部、route の順に売る手順。hop = [呼ぶ先, 種類, 受け取る通貨, 補足]。
    種類：0＝集中流動性のプールを直に（払うのは呼び返しの中）、7＝Uniswap v4（Router に送ってから売らせる。補足 = 通るプールの並び）。"""
    st = []
    for to, kind, out, aux in route:
        if kind == 7:
            st.append((tok, ZERO, tok, 36, fn("transfer(address,uint256)", to, 0)))
            st.append((to, ZERO, ZERO, 0, v4_sell(tok, aux, me)))
        else:
            z = int(tok, 16) < int(out, 16)
            st.append((to, to, tok, 68, fn("swap(address,bool,int256,uint160,bytes)", me, z, 0, SQRT_MIN if z else SQRT_MAX, b"")))
        tok = out
    return st


def run_data(coll, debt, user, amount, route, exit_, min_profit, me=DRY_ADDR, count_tok=None):
    """run(...) の calldata（本番で送るのと同じ形）。me = 実行契約の番地。
    清算するプール自身から借りる → 返済して担保を受け取る（liquidationCall）→ 担保を全部売る → 借りた分を返す → 残り（利益）を WETH に換える。
    count_tok を渡すと、その通貨の残りを数える（担保の売れ残りの確認）。"""
    inner = [(debt, ZERO, ZERO, 0, fn("approve(address,uint256)", POOL, amount)),
             (POOL, ZERO, ZERO, 0, fn("liquidationCall(address,address,address,uint256,bool)", coll, debt, user, amount, False)),
             (debt, ZERO, ZERO, 0, fn("approve(address,uint256)", POOL, 0))] + swap_steps(coll, route, me)
    steps = [(POOL, POOL, ZERO, 0, fn("flashLoanSimple(address,address,uint256,bytes,uint16)", me, debt, amount, encode([STEP + "[]"], [inner]), 0))]
    steps += swap_steps(debt, exit_, me)
    paid = count_tok or CASH_OUT
    sweep = [t for t in dict.fromkeys([coll, debt] + [h[2] for h in route] + [h[2] for h in exit_]) if t != paid]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [steps, paid, min_profit, sweep])


def unwrap(d):
    """取り消しの中身から、いちばん奥の理由を取り出す → (手順の番号の列, 奥のデータ)。StepFailed は入れ子になる（フラッシュの中の手順）。"""
    path = []
    while d[:4] == E_STEP and len(path) < 6:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(i)
    return path, d


def classify_revert(e):
    """試算の取り消し → (理由コード, 細かい名前)。利益が読めた時は ("profit", 額)。"""
    raw = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    path, d = unwrap(raw)
    if not path and d[:4] == E_NOPROFIT and len(d) >= 68:
        return "profit", word_int(d[4:])
    if not raw:
        return ("sim_revert_protocol", "revert_no_data") if "revert" in str(e).lower() else (rpc_kind(e), "rpc")
    name = "0x" + d[:4].hex() if d else "no_data"
    if d[:4] == E_ERROR:
        try:
            name = decode(["string"], d[4:])[0][:40]
        except Exception:  # noqa: BLE001
            pass
    name = ".".join(map(str, path)) + ":" + name
    if d[:4] == E_DUST:
        name = "MustNotLeaveDust"
    # 中の手順は 0＝承認・1＝清算・2＝承認を 0 に戻す・3 から＝売る。外の手順は 0＝借りる・1 から＝利益を換える
    if len(path) == 1 and path[0] == 0:       # フラッシュローンの返済で足りない＝担保を売った額が、返す額に届かない
        return "sim_negative", name
    swap = (len(path) >= 2 and path[1] >= 3) or (len(path) == 1 and path[0] >= 1)
    return ("sim_revert_swap" if swap else "sim_revert_protocol"), name


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（WETH の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない（12-18 P69）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def pick_pairs(positions, prices, unit, base_usd, bonus=None):
    """借り手の建玉から、有効な（担保, 借入）の組を、取れる額の上限（返済 × 清算の上乗せ）が大きい順に並べる。"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    tot = sum(val(p, "debt") for p in positions)
    out = []
    for d in positions:
        for c in positions:
            du, cu = val(d, "debt"), val(c, "coll")
            if d["debt"] <= 0 or c["coll"] <= 0 or du <= 0 or cu <= 0:
                continue
            b = (bonus or {}).get(c["asset"]) or MIN_BONUS
            out.append({"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_usd": round(du, 6), "coll_usd": round(cu, 6),
                        "total_debt_usd": round(tot, 6), "bonus": b, "max_usd": min(du, cu / (1 + b)) * b})
    return sorted(out, key=lambda x: (-x["max_usd"], -x["debt_usd"], -x["coll_usd"]))


def amounts(pair, hf):
    """返す額の候補 [量]（大きい順）。先頭が返せる上限。Aave v3.3 の決まり（半分まで・1,000 ドル未満を残さない）で必ず断られる額は入れない。"""
    du, cu, b = pair["debt_usd"], pair["coll_usd"], pair["bonus"]
    full = hf < 0.95 or du < FULL_USD or cu < FULL_USD
    top = du if full else min(du, pair["total_debt_usd"] / 2)
    if top * (1 + b) > cu:                    # 担保が先に尽きる：プールが切り詰める。値段が動く分だけ多めに渡す（余りは返る）
        top = min(top, cu / (1 + b) * 1.01)
    out = []
    for usd in [top] + [x for x in LADDER if x < 0.7 * top]:
        if usd < top and (du - usd < DUST_USD or cu - usd * (1 + b) < DUST_USD):
            continue
        amt = int(pair["amount"] * min(1.0, usd / du))
        if usd >= du:                         # 全部返す：次のブロックまでの利息で 1,000 ドル未満が残ると断られるので、少し多めに
            amt = pair["amount"] + pair["amount"] // 10000 + 1
        if amt > 0 and amt not in out:
            out.append(amt)
    return out


def base_and_native(prices, unit):
    """(基準通貨のドル, ネイティブのドル)。ステーブルの価格で確かめる。分からなければ 0。"""
    base = 0.0
    for s in STABLES:
        p = prices.get(s, 0) / unit
        if p > 0:
            base = 1.0 if 0.9 < p < 1.1 else 1.0 / p
            break
    native = prices.get(WNATIVE, 0) / unit * base
    return (base if 0 < base < 100000 else 0.0), (native if 100 < native < 100000 else 0.0)


# ---------- 売り場 ----------

def pool_edges(pairs):
    """[(a, b)] → {(a, b): [hop の素]}。v4 のプールが先、次に集中流動性のプールを b の残高が多い順に 2 本。1 回の multicall でまとめて読む。"""
    qs = [(f, S_CLPOOL + encode(["address", "address", "int24"], [a, b, x])) for a, b in pairs for f in CL_FACTORIES for x in CL_TICKS]
    res, k = multicall(qs), len(CL_FACTORIES) * len(CL_TICKS)
    found = {}
    for i, ab in enumerate(pairs):
        ps = [word_addr(r[:32]) for ok, r in res[k * i:k * i + k] if ok and len(r) >= 32]
        found[ab] = [p for p in dict.fromkeys(ps) if p != ZERO]
    flat = [(ab, p) for ab in pairs for p in found[ab]]
    bal = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in multicall([(ab[1], S_BALANCE + addr_word(p)) for ab, p in flat])] if flat else []
    out = {}
    for ab in pairs:
        v4 = [[V4_ROUTER, 7, ab[1], [[ab[1], V4_FEE, V4_TICK, V4_HOOK]]]] if ab in V4_PAIRS or ab[::-1] in V4_PAIRS else []
        cl = sorted(((d, p) for (x, p), d in zip(flat, bal) if x == ab and d > 0), reverse=True)[:2]
        out[ab] = v4 + [[p, 0, ab[1], None] for _, p in cl]
    return out


def join(r1, r2):
    """2 つの hop をつなぐ。どちらも v4 なら 1 回の売りにまとめる（ガスが減る）。"""
    if r1[1] == r2[1] == 7:
        return [[V4_ROUTER, 7, r2[2], r1[3] + r2[3]]]
    return [r1, r2]


def find_routes(coll, debt):
    """担保の資産 → 借入の資産の道の候補。直の売り場、そのあと中継の通貨 1 つ。"""
    if coll == debt:
        return [[]]
    mids = [m for m in MIDS if m not in (coll, debt)]
    e = pool_edges(list(dict.fromkeys([(coll, debt)] + [(coll, m) for m in mids] + [(m, debt) for m in mids])))
    routes = [[h] for h in e[coll, debt]]
    for m in mids:
        one, two = e[coll, m], e[m, debt]
        routes += [join(x, y) for x in one[:2] for y in two[:2] if x[0] != y[0] or x[1] == 7]
    routes.sort(key=lambda r: (len(r[0][3]) if r[0][1] == 7 and len(r) == 1 else len(r)))      # 段の少ない道から
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll + "|" + debt
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_routes(coll, debt)
    state["routes"][key] = {"t": now, "r": r}
    return r


def exits_for(state, debt, now):
    """利益（借入の資産の残り）→ WETH の道。借入が WETH なら [[]]。"""
    return routes_for(state, debt, CASH_OUT, now)[:3]


# ---------- 試算 ----------

def try_run(data):
    """本番と同じ calldata を eth_call → ("profit", 額) か (理由コード, 名前)。"""
    try:
        call(DRY_ADDR, data, frm=DRY_OWNER, override=dry_override())
        return "sim_revert_protocol", "no_revert"        # minProfit が BIG なので、ここには来ない
    except Exception as e:  # noqa: BLE001
        return classify_revert(e)


def simulate(state, user, pair, hf, now, deadline, reverts, econ):
    """本番と同じ取引を eth_call して、道と額を選ぶ。→ ガス代を引いた後でいちばん良い 1 つ（全部だめなら None）。
    1) 全部の道を同じ額で比べる（前に比べた組は良かった順の KEEP_ROUTES 本だけ）→ 2) 良い TOP_ROUTES 本だけ額を変える → 3) 良かった額の前後 → 4) 利益を換える道。"""
    coll, debt = pair["coll"], pair["debt"]
    routes, exits, sizes = routes_for(state, coll, debt, now), exits_for(state, debt, now), amounts(pair, hf)
    if not routes or not exits or not sizes:
        reverts.append(("sim_revert_route", "no_pool" if not routes else "no_cash_exit" if not exits else "no_size"))
        return None
    key = coll + "|" + debt
    rank = (state.get("rank") or {}).get(key)
    if rank and now - rank["t"] < RANK_TTL:
        routes = [routes[i] for i in rank["i"] if i < len(routes)][:KEEP_ROUTES] or routes
        rank = None
    else:
        rank = key
    seen = {}

    def one(route, amount, ex):
        k = json.dumps([route, amount, ex])
        if k not in seen and time.time() <= deadline:
            kind, got = try_run(run_data(coll, debt, user, amount, route, ex, BIG))
            if kind == "profit" and got == 0:
                kind, got = "sim_negative", "NoProfit"
            if kind != "profit":
                reverts.append((kind, got))
            seen[k] = {"route": route, "amount": amount, "profit": got, "exit": ex} if kind == "profit" else None
        return seen.get(k)
    usd_of = lambda a: a * pair["debt_usd"] / pair["amount"]  # noqa: E731
    i0 = next((i for i, a in enumerate(sizes) if usd_of(a) <= PROBE_USD), len(sizes) - 1)
    got = [g for g in (one(rt, sizes[i0], exits[0]) for rt in routes) if g]
    if not got and i0 != len(sizes) - 1:
        i0 = len(sizes) - 1
        got = [g for g in (one(rt, sizes[i0], exits[0]) for rt in routes) if g]
    got.sort(key=lambda g: -g["profit"])
    if got and rank:
        state.setdefault("rank", {})[key] = {"t": now, "i": [routes.index(g["route"]) for g in got]}
    for g0 in got[:TOP_ROUTES]:               # 額を上げていき、減ったら止める。1 つ上がもう悪ければ、下げる方を見る
        for way in (-1, 1):
            i, last = i0 + way, g0
            while 0 <= i < len(sizes):
                g = one(g0["route"], sizes[i], exits[0])
                if not g or g["profit"] <= last["profit"]:
                    break
                got.append(g)
                last, i = g, i + way
            if last is not g0:
                break
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    left_ok = lambda a: a <= sizes[0] and usd_of(pair["amount"] - a) >= DUST_USD and pair["coll_usd"] - usd_of(a) * (1 + pair["bonus"]) >= DUST_USD  # noqa: E731
    for f in REFINE:
        a = int(top["amount"] * f)
        got += [g for g in ((one(top["route"], a, exits[0]) if len(sizes) > 1 and left_ok(a) else None),) if g]
    top = max(got, key=lambda g: g["profit"])
    got += [g for g in (one(top["route"], top["amount"], ex) for ex in exits[1:]) if g]
    best = choose(got, econ, lambda g: run_data(coll, debt, user, g["amount"], g["route"], g["exit"], 1))
    if best and coll not in (CASH_OUT, debt) and any(h[1] == 0 for h in best["route"]):      # プールの売り切れで担保が残る取引は送らない（v4 は売り切れなければ取り消される）
        kind, left = try_run(run_data(coll, debt, user, best["amount"], best["route"], best["exit"], BIG, count_tok=coll))
        if kind != "profit" or left > 0:
            reverts.append((kind, left) if kind.startswith("rpc_") else ("sim_revert_swap", "leftover_collateral"))
            return None
    return best


def choose(oks, econ, data_of):
    """通った試算 → ガス代を引いた後の額がいちばん良い 1 つ（ガスを見積もれたものだけ）。1 つも見積もれなければ gas_src が fallback のもの（呼び手はプラスに数えない）。"""
    best = blind = None
    for x in sorted(oks, key=lambda g: -g["profit"])[:GAS_TRIES]:
        p = econ["usd"](x["profit"])
        if best and p <= best["net"]:         # ガス代が 0 でも追い越せない
            break
        data = data_of(x)
        gas, src = gas_of(data)
        if src != "estimate" or gas <= 0:
            blind = blind or {**x, "p_usd": p, "gas": 0, "gas_src": "fallback"}
            continue
        cost = gas * econ["gas_price"] / 1e18 * econ["native_usd"] + l1_fee_usd(data, econ["native_usd"])
        if best is None or p - cost > best["net"]:
            best = {**x, "p_usd": p, "gas": gas, "gas_src": src, "cost": cost, "net": p - cost}
    return best or blind


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc_at("eth_estimateGas", [tx, dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return 0, "fallback"


def l1_fee_usd(data, native_usd):
    """L1 に載せる分の手数料（ドル）。読めなければ多めの決め打ち。"""
    try:
        return word_int(call(GAS_ORACLE, S_L1FEE + encode(["bytes"], [data]))) / 1e18 * native_usd
    except Exception:  # noqa: BLE001
        return L1_FEE_USD_MAX


# ---------- 市場・借り手 ----------


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークン・清算の上乗せを読む。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
        return
    try:
        assets = [a.lower() for a in decode(["address[]"], call(POOL, S_RESERVES))[0]]
        oracle = word_addr(call(word_addr(call(POOL, S_PROVIDER)[:32]), S_ORACLE)[:32])
    except Exception as e:  # noqa: BLE001
        if not is_revert(e):      # RPC が答えなかっただけ：市場の設定が悪いとは言わない
            raise
        raise ValueError("market_config_bad") from None
    res, n, reserves = multicall([(oracle, S_UNIT)] + [(POOL, S_RDATA + addr_word(a)) for a in assets] + [(a, S_DECIMALS) for a in assets]), len(assets), {}
    for i, a in enumerate(assets):
        (okr, rr), (okd, rd) = res[1 + i], res[1 + n + i]
        if not okr or not okd or len(rr) < 32 * 12 or len(rd) < 32 or word_int(rr, 8) == 0:
            continue
        reserves[a] = {"a": word_addr(rr[256:288]), "v": word_addr(rr[320:352]), "dec": word_int(rd), "id": word_int(rr, 7),
                       "bonus": max(0, ((word_int(rr) >> 32) & 0xFFFF) - 10 ** 4) / 10 ** 4}      # 設定の 32〜47 ビット：清算の上乗せ（10500 なら 0.05）
    if not reserves or oracle == ZERO or not res[0][0] or len(res[0][1]) < 32 or word_int(res[0][1]) == 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": word_int(res[0][1]), "market_t": now})


def read_prices(state):
    assets = list(state["reserves"])
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets])
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL, "topics": [[*USER_TOPICS, T_LIQ]]}], 30) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt, amount}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        if t[0] in USER_TOPICS and len(t) >= 3:
            b = "0x" + t[2][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t[0] == T_LIQ and len(t) >= 4 and len(d) >= 96:
            b = "0x" + t[3][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": b,
                         "coll": "0x" + t[1][-40:].lower(), "debt": "0x" + t[2][-40:].lower(), "amount": word_int(d)})
    return borrowers, liqs


def heavy_due(state):
    """重い読み取り（さかのぼり・順ぐりの読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす。Pool ができたブロックまで）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    if state.get("seed_n") != len(SEED_USERS):
        known.update({u: known.get(u, 0) for u in SEED_USERS})
        state["seed_n"] = len(SEED_USERS)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = state["back"] = max(0, tip - FWD_START)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"], state["chunk_ok"] = max(MIN_CHUNK, chunk // 2), 0

    def grow(n):
        if n < chunk:           # 新しい側の数ブロックだけの読みは、広い幅が通る証拠にならない
            return
        state["chunk_ok"] = state.get("chunk_ok", 0) + 1
        if state["chunk_ok"] >= CHUNK_UP_OK:
            state["chunk"], state["chunk_ok"] = min(LOG_CHUNK, chunk * 2), 0

    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_fwd")
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        state["touched"] = (state.get("touched") or []) + [k for k in b if k not in (state.get("touched") or [])]      # 借りた・返した人はこの回に読み直す
        fresh += liqs
        state["fwd"] = to + 1
        grow(to - frm + 1)
    back_t = time.time()
    for _ in range(BACK_CHUNKS if heavy_due(state) and len(state.get("unread") or []) < 2 * SWEEP_CHUNKS * MC_CHUNK else 0):
        to = state["back"] - 1
        frm = max(BACK_FLOOR, to - chunk + 1)
        if to < frm or time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        grow(to - frm + 1)
    return fresh


def read_accounts(bs):
    """getUserAccountData → {addr: (借入の合計（基準通貨）, hf（1e18 倍）) か、借入が無ければ None}。読めなかった人は入れない。"""
    out = {}
    for b, (ok, ret) in zip(bs, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            out[b] = (debt, hf) if debt > 0 else None
    return out


def unhealthy(state, res, head=0, sweep=False):
    """健全度 < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。**この回に読めた人だけ**で答える。
    まだ読んでいない人・この回に借りた／返した人・割れそうな人（HOT_HF 未満）は毎回、ほかの人は重い回に順ぐりで読む。sweep なら SWEEP_HF 未満を全部読む。
    借金が 0 か塵（MIN_DEBT_USD 未満）と読めた人は枠から外す（もう一度借りれば、前向きのログでまた入る）。借金のある人は外さない。
    res["_read"] に、この回に読めた人を入れる（読めなかった人の機会を「終わった」としないため）。"""
    known, seen, unit = state.get("borrowers", {}), state.setdefault("acct", {}), state.get("unit") or 1      # acct：借り手 → [借入, 健全度, 読んだブロック]
    n = SWEEP_CHUNKS * MC_CHUNK
    todo = ([b for b in state.get("touched", []) if b in known] + [b for b in known if b not in seen])[:n]
    if sweep:
        todo += sorted((b for b, v in seen.items() if v[1] < SWEEP_HF * 1e18), key=lambda b: seen[b][1])[:SWEEP_MAX]
    if state.get("heavy", True) and len(todo) < n and seen:
        ks, i = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[i:i + n - len(todo)]
        state["sweep_at"] = i + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v[1] < HOT_HF * 1e18), key=lambda b: seen[b][1])[:HOT_N]
    bs = list(dict.fromkeys(hot + todo))
    got = read_accounts(bs)
    state["touched"] = [b for b in state.get("touched", []) if b not in got]
    for b, v in got.items():
        if v and v[0] / unit >= MIN_DEBT_USD:
            seen[b] = [v[0], v[1], head]
        else:
            seen.pop(b, None)
            known.pop(b, None)
            state["dropped"] = state.get("dropped", 0) + 1
    if len(known) > MAX_BORROWERS:           # 多すぎるときは、まだ読んでいない古い人だけを外す（借金のある人は外さない）
        for b in sorted((b for b in known if b not in seen), key=known.get)[:len(known) - MAX_BORROWERS]:
            known.pop(b)
            state["overflow"] = state.get("overflow", 0) + 1
    state["unread"] = [b for b in known if b not in seen]
    near = sorted((v[1] / 1e18, v[0] / unit) for v in seen.values() if v[0] / unit >= 50)[:5]
    res.update({"hot": len(hot), "with_debt": len(seen), "unread": len(state["unread"]), "dropped": state.get("dropped", 0), "overflow": state.get("overflow", 0),
                "debt_total_usd": round(sum(v[0] for v in seen.values()) / unit), "heavy": state.get("heavy", True),
                "accounts_unread": len(bs) - len(got), "_read": set(got), "acct_age_blocks": max((head - v[2] for v in seen.values()), default=0),
                "nearest": [{"hf": round(h, 5), "debt_usd": round(d, 2)} for h, d in near]})
    return sorted(((b, v[0], v[1]) for b, v in got.items() if b in seen and 0 < v[1] < 10 ** 18), key=lambda x: -x[1])


def positions_of(state, user):
    rs = state["reserves"]
    idx = [(a, k) for a in rs for k in ("a", "v")]
    res = multicall([(rs[a][k], S_BALANCE + addr_word(user)) for a, k in idx] + [(POOL, S_USERCONF + addr_word(user))])
    if not all(ok and len(r) >= 32 for ok, r in res):
        raise RpcError("positions unread")
    conf, pos = word_int(res[-1][1]), {}
    for (a, k), (_ok, ret) in zip(idx, res):
        v = word_int(ret)
        if k == "a" and not conf >> (2 * rs[a]["id"] + 1) & 1:
            v = 0           # 担保として使われていない預け入れは清算できない
        pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})["coll" if k == "a" else "debt"] += v
    return [p for p in pos.values() if p["coll"] or p["debt"]]


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def tx_of(h):
    """取引の (送り主, 宛先)。読めなければ (None, None)。"""
    try:
        t = rpc("eth_getTransactionByHash", [h]) or {}
        return (t.get("from") or "").lower(), (t.get("to") or "").lower()
    except Exception:  # noqa: BLE001
        return None, None


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる。結果は 4 つのどれか 1 つ：won_race（うちの取引が着地した）・auction（値段の更新と同じ取引の中の清算。外からは先に出せない）・
    lost_race（知っていた人をほかに取られた）・unknown（知らなかった人、宛先を読めていない分はここに入れず lost_race／unknown のまま unread_tx に数える）。
    それとは別に、清算より前のブロックで detected_first（割れを見つけていた）・sim_first（試算でプラスを見ていた）かを数える。先に見つけただけでは勝ちと数えない。"""
    race = {"won_race": 0, "auction": 0, "lost_race": 0, "unknown": 0, "detected_first": 0, "sim_first": 0, "unread_tx": 0}
    eps, under, by = state.setdefault("episodes", {}), state.setdefault("under", {}), state.setdefault("liquidators", {})
    seen_tx = {}
    for lq in sorted(fresh, key=lambda q: q["user"] not in eps):      # 試算していた人の分から宛先を読む
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep, un = eps.get(lq["user"]), under.get(lq["user"])
        simmed = bool(ep and lq["block"] > ep["block"])
        race["detected_first"] += bool(un and lq["block"] > un[0])
        race["sim_first"] += simmed
        if lq["tx"] not in seen_tx:
            seen_tx[lq["tx"]] = tx_of(lq["tx"]) if len(seen_tx) < AUCTION_READS else (None, None)
        frm, to = seen_tx[lq["tx"]]
        race["unread_tx"] += to is None
        if frm == OUR_SENDER:
            out = "won_race"
        elif to == AUCTION:
            out = "auction"
        elif lq["user"] in known_before:
            out = "lost_race"
            fail(res, "race_lost")
        else:
            out = "unknown"
        race[out] += 1
        if out != "unknown":
            state["races"] = ((state.get("races") or []) + [{
                "user": lq["user"], "out": out, "their_block": lq["block"], "their_tx": lq["tx"], "liquidator": lq["liquidator"],
                "seen_block": un[0] if un else None, "sim_block": ep["block"] if ep else None, "our_net_usd": ep["net_usd"] if ep else None}])[-10:]
        eps.pop(lq["user"], None)             # 一部だけの清算でまだ割れていれば、次の試算で新しい機会として数える
        under.pop(lq["user"], None)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def held_back(state, user, sig, now):
    """前に通らなかった借り手を、今はまだ飛ばすか。sig ＝ [借入のドル, 健全度]。状態が動いていれば時間を待たずにやり直す。"""
    s = state.setdefault("skip", {}).get(user)
    if not isinstance(s, dict):      # 前の版の記録（時刻だけ）は使わない
        state["skip"].pop(user, None)
        return False
    if now >= s["t"]:
        return False
    moved = abs(sig[0] - s["sig"][0]) > SIG_DEBT * max(s["sig"][0], 1e-9)
    if s["why"] not in LONG_WHY:
        moved = moved or abs(sig[1] - s["sig"][1]) > SIG_HF
    return not moved


def hold(state, user, why, sig, now):
    """通らなかった理由ごとに、次に試すまでの間を決める。RPC の失敗（rpc_…）は待たせない。"""
    if why.startswith("rpc_"):
        return
    s = state.setdefault("skip", {}).get(user)
    n = s["n"] + 1 if isinstance(s, dict) and s["why"] == why else 0
    wait = SKIP_LONG_SEC if why in LONG_WHY else min(RETRY_MAX_SEC, RETRY_FIRST_SEC * 2 ** min(n, 10))
    state["skip"][user] = {"t": now + wait, "why": why, "n": n, "sig": sig}


def count(state, key):
    """段ごとの数（検知 → 試算 → ガスの見積もり → プラス）。"""
    f = state.setdefault("funnel", {})
    f[key] = f.get(key, 0) + 1


def debt_cover(state, prices, base_usd, now):
    """知っている借り手の借入の合計 ÷ 市場の借入の総額（借入トークンの発行量 × 値段）。1 時間に 1 回だけ総額を読む。"""
    c = state.get("cover") or {}
    if now - c.get("t", 0) >= COVER_SEC and base_usd > 0:
        rs = [(a, r[k]) for a, r in state["reserves"].items() for k in ("v",)]
        got = multicall([(t, S_SUPPLY) for _, t in rs])
        if all(ok and len(ret) >= 32 for ok, ret in got):
            tot = sum(value_usd(word_int(ret), state["reserves"][a]["dec"], prices.get(a, 0), state["unit"], base_usd) for (a, _), (_, ret) in zip(rs, got))
            c = state["cover"] = {"t": now, "usd": round(tot, 2)}
    known = sum(v[0] for v in state.get("acct", {}).values() if v) / state["unit"] * base_usd
    return {"market_debt_usd": c.get("usd"), "debt_cover_pct": round(100 * known / c["usd"], 2) if c.get("usd") else None}


def price_moved(state, prices):
    """前に全員を読んだ時の値段（sweep_px）から、どれかが PX_SWEEP 以上動いたか。"""
    old = state.get("sweep_px") or {}
    return any(p > 0 and old.get(a, 0) > 0 and abs(p / old[a] - 1) >= PX_SWEEP for a, p in prices.items())


def pinned_head():
    """この回に読むブロック番号。runner が気づいたばかり（1 秒以内）の番号があれば聞き直さない。"""
    ctx = globals().get("RUNNER_CTX") or {}
    h, at = (ctx.get("heads") or {}).get(CHAIN), (ctx.get("head_seen") or {}).get(CHAIN)
    if isinstance(h, int) and at and 0 <= time.time() - at < 1:
        return h
    return int(rpc("eth_blockNumber", []), 16)


# ---------- 1 回 ----------


def ask_ok(state, eps, user, now):
    """この人の依頼を出すか。送る係は 60 秒に 1 本しか受け取らないので、1 回に 1 人・同じ人は ASK_GAP 秒ごと。ほかにも割れている人がいれば、依頼の少ない人から。"""
    asked = {u: v for u, v in state.get("asked", {}).items() if u in eps or u == user}
    state["asked"] = asked
    t, n = asked.get(user, (0, 0))
    if now - state.get("ask_t", 0) < ASK_GAP or now - t < ASK_GAP:
        return False
    if any(asked.get(u, (0, 0))[1] < n for u in eps if u != user):
        return False
    asked[user], state["ask_t"] = [int(now), n + 1], int(now)
    return True


def near_users(state):
    """割れる直前の人（健全度 1 以上 NEAR_HF 未満・借金 NEAR_USD 以上）。低い順。"""
    unit = state.get("unit") or 1
    return sorted((b for b, v in state.get("acct", {}).items() if 10 ** 18 <= v[1] < NEAR_HF * 1e18 and v[0] / unit >= NEAR_USD), key=lambda b: state["acct"][b][1])[:NEAR_N]


def follow_near(state, res, t0):
    """割れる直前の人がいる回だけ、NEAR_SEC の間、その人だけを読む（1 回 2 呼び出し）。割れたら同じ回の中ですぐ試算する。
    本番に置いた後（共有の契約がある）は runner が毎ブロック動かすので使わない。"""
    if executor() or res.get("intents") or not near_users(state):
        return
    while time.time() - t0 < NEAR_SEC:
        time.sleep(NEAR_GAP)
        users = near_users(state)
        if not users:
            return
        try:
            rows = read_accounts(users)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "near:" + str(e)[:120])
            return
        res["near_polls"] = res.get("near_polls", 0) + 1
        if any(v and 0 < v[1] < 10 ** 18 for v in rows.values()):
            res["near_hits"] = res.get("near_hits", 0) + 1
            _step(state, res)
            return


def _step(state, res):
    t0 = time.time()
    PIN["block"] = "latest"
    hard = t0 + STEP_BUDGET_SEC
    PIN["until"] = hard - SIM_MIN_SEC          # 読み取りはここまで。残りは試算の分
    head, last = pinned_head(), state.get("head", 0)
    if 0 < last - head <= HEAD_BACK:           # 遅れた提供元の先頭：古い状態で新しい状態を上書きしない
        fail(res, "rpc_lag", f"head {head} < {last}")
        return
    state["head"] = head
    PIN["block"] = hex(head)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "プールの資産・オラクルが読めない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    prices = read_prices(state)
    base_usd, native_usd = base_and_native(prices, state["unit"])
    sweep = price_moved(state, prices)
    bad = unhealthy(state, res, head, sweep)
    read = res.pop("_read")
    if sweep or not state.get("sweep_px"):      # 読めた後に控える（途中で失敗したら、次の回にもう一度読む）
        state["sweep_px"] = prices
    eps, under, skips = state.setdefault("episodes", {}), state.setdefault("under", {}), state.setdefault("skip", {})
    bad_set = {b for b, _, _ in bad}
    for d in (eps, under, skips):
        for b in [b for b in d if b in read and b not in bad_set]:
            d.pop(b)        # この回に読めて、清算できる状態でなくなった人だけを終わりにする（読めなかった人は未確認のまま残す）
    usd_of = lambda base: base / state["unit"] * base_usd  # noqa: E731
    for b, d, _hf in bad:
        if b not in under and usd_of(d) >= MIN_DEBT_USD:
            under[b] = [head, int(t0)]
            count(state, "detected")
    tried = {b: t for b, t in state.get("tried", {}).items() if b in bad_set}
    state["tried"] = tried
    sigs = {b: [round(usd_of(d), 6), round(hf / 1e18, 6)] for b, d, hf in bad}
    free = [x for x in bad if not held_back(state, x[0], sigs[x[0]], t0)]
    # 前に試したのが古い人から：大きい 4 人がずっと枠を占めない。12-29：いちばん大きい人（借入 × 健全度）は毎回試し、残りの枠は 20 ドル以上の人を先にする（小口が毎回前に出て大きい人が後回しになっていた）
    free.sort(key=lambda x: -x[1] * x[2])
    first = 0 if state.pop("cut_last", 0) else 1       # 前の回が時間切れなら特別扱いしない（1 人の試算が長いと、ほかの大きい人がずっと試されない）
    todo = free[:first] + sorted(free[first:], key=lambda x: (usd_of(x[1]) * x[2] / 1e18 < 20, tried.get(x[0], 0)))[:MAX_CANDIDATES - first]
    if todo:
        state["gas_price"] = int(rpc("eth_gasPrice", []), 16)
    gas_price = state.get("gas_price", 0)
    cands, revert_detail, positive_now = [], {}, 0
    deadline = min(hard, max(hard - SIM_MIN_SEC, time.time() + SIM_MIN_SEC))
    PIN["until"] = hard
    bonus = {a: r.get("bonus") for a, r in state["reserves"].items()}
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = state["cut_last"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価 0 は「読めていない」。ただとは数えない
            fail(res, "price_unreliable", "基準通貨・ネイティブの価格かガス単価が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pairs = pick_pairs(positions, prices, state["unit"], base_usd, bonus)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        tried[user] = t0
        if not pairs:            # 割れているのに組が無い＝値段か残高が欠けた。12-27：塵と同じ 6 時間は休ませない
            fail(res, "price_unreliable")
            hold(state, user, "price_unreliable", sigs[user], t0)
            continue
        pairs = [p for p in pairs if min(p["debt_usd"], p["coll_usd"]) >= MIN_DEBT_USD]
        if not pairs:
            why = "price_unreliable" if any(prices.get(p["asset"], 0) <= 0 for p in positions) else "dust_skipped"      # 値段の無い資産がある → 小さく見えるだけかもしれない
            fail(res, why)
            hold(state, user, why, sigs[user], t0)
            continue
        res["opportunities"] += 1
        count(state, "sim_tried")
        reverts, best, blind, cut, n_pairs = [], None, None, False, 0
        for pair in pairs[:MAX_PAIRS]:
            if best and pair["max_usd"] * BOUND_SLACK <= best["net"]:      # 上限でも今の最良に届かない組は見ない
                break
            if time.time() > deadline:
                cut = True
                break
            n_pairs += 1
            econ = {"usd": lambda v: v / 10 ** CASH_DEC * native_usd, "gas_price": gas_price, "native_usd": native_usd}      # 利益はいつも WETH
            try:
                got = simulate(state, user, pair, hf / 1e18, t0, deadline, reverts, econ)
            except Exception as e:  # noqa: BLE001
                reverts.append((rpc_kind(e), "rpc"))
                fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
                continue
            if got and got["gas_src"] != "estimate":
                blind = blind or {**got, "pair": pair}
            elif got and (best is None or got["net"] > best["net"]):
                best = {**got, "pair": pair}
        cut = cut or time.time() > deadline
        res["budget_cut"] = max(res.get("budget_cut", 0), int(cut))
        if res["budget_cut"]:
            state["cut_last"] = 1
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        x = best or blind
        pair = x["pair"] if x else pairs[0]
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"], "debt_usd": pair["debt_usd"],
             "coll_usd": pair["coll_usd"], "block": head, "pairs": len(pairs), "pairs_tried": n_pairs}
        cands.append(c)
        if x is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            rpcs = [k for k in kinds if k.startswith("rpc_") or k == "provider_window"]
            if rpcs or cut:      # 読めなかった・時間が足りなかった：「取れない」とは決めない。次の回にやり直す
                c["result"] = "unverified"
                if rpcs:
                    fail(res, rpcs[0])
                continue
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            state["misses"] = ((state.get("misses") or []) + [{**c, "reverts": sorted({n for _, n in reverts})[:6]}])[-8:]
            hold(state, user, top, sigs[user], t0)
            continue
        count(state, "sim_ok")
        c.update({"amount": str(x["amount"]), "route": [[h[1], h[2][:8], len(h[3] or [0])] for h in x["route"]], "profit_usd": round(x["p_usd"], 6)})
        if best is None:
            # 試算は通ったがガスが見積もれない：実行できるかは未確認。プラスに数えず、依頼も出さない
            c["result"] = "gas_unknown"
            fail(res, "price_unreliable", "ガスが見積もれない")
            hold(state, user, "gas_unknown", sigs[user], t0)
            continue
        count(state, "gas_ok")
        p_usd, cost, net = best["p_usd"], best["cost"], best["net"]
        bid_net = net - p_usd * BID_SHARE
        c.update({"result": "sim_ok", "gas": best["gas"], "gas_src": best["gas_src"], "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "net_after_bid_usd": round(bid_net, 6)})
        if net <= 0:
            fail(res, "sim_negative")
            hold(state, user, "sim_negative", sigs[user], t0)
            continue
        skips.pop(user, None)
        positive_now += 1
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            count(state, "net_positive")
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + bid_net, 6)
        # 本番の依頼。手順の中に実行契約の番地が要るので、共有の契約がこのチェーンに置かれるまでは出さない（wait_executor に数える）。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す）
        me = executor()
        if me is None:
            res["wait_executor"] = res.get("wait_executor", 0) + 1
        elif ask_ok(state, eps, user, t0):
            data = run_data(pair["coll"], pair["debt"], user, best["amount"], best["route"], best["exit"], min_profit_floor(best["profit"], p_usd, cost), me)
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル", "data": "0x" + data.hex()})
            break                # 残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    try:
        res.update(debt_cover(state, prices, base_usd, t0))
    except Exception as e:  # noqa: BLE001
        res["cover_error"] = str(e)[:120]
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(free), "swept": sweep,
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": BACK_FLOOR,
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:], "funnel": state.get("funnel", {}),
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "routes_known": len(state.get("routes", {})), "executor": executor(),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail, "misses": state.get("misses", []),
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        t0 = time.time()
        _step(state, res)
        PIN.update({"block": "latest", "until": None})
        follow_near(state, res, t0)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    finally:
        if PIN["lost"]:
            res["pin_lost"] = PIN["lost"]
        PIN.update({"block": "latest", "until": None, "lost": 0})
    res.pop("_read", None)
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e781565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e71614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e7906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e716146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e783610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e783610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
