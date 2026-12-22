"""fb_liq_moonwell_split_base：Base の Moonwell で「担保の市場に現金が無くて換金できない」借り手の清算を、
同じ取引の先頭で手数料の分配口 split() を呼んで現金を入れてから行う形で試算する paper の単位。

作り手：builder（2026-12-19 17:40）。実資金なし・送信なし・鍵なし。
12-19 22:45：本番用の契約 live/Contract.sol（CForkSplitLiquidator。fb_liq_moonwell_base の確かめ済みの契約の写しに、
  owner だけの入口 liquidateAfterSplit(分配口, …) を足したもの）と live/live.yaml を置き、依頼（intents）を出す。この単位は送らない（送るのは live/ai_live.py）。
まねた相手：Base の送り主 0x1294d0ee4a0a47b8c06e63a3aac0ce9223331376 → 契約 0xf1a0bce2e1b518a65b00371c43b90ed62061e302（関数 0x6e4ffa65）。
  notes/ledger/base-0x1294d0ee.md・notes/earners/base-0x1294d0ee.md。受領書のログ（RPC の答え scout-20261219-1340-base-0x1294-receipts）で確かめた形：
  証拠の取引 1：0x73cc1c47…（ブロック 71,761,496）＝ 分配口 0x5e868c8c の split() が金庫 0xc1256ae5 の手数料の持分を引き出して
    USDC 1.198047 を mUSDC（0xedc817a2）に準備金として足す（足す前の現金 0.010309 USDC）→ Morpho Blue の flashLoan で WETH 0.000734817 →
    借り手 0x21df358f の mWETH の借入を返す → mUSDC を換金 → プール 0xd0b53d92 で WETH に → 返す。残り WETH +0.0000488570（ガス後 +0.0000367774 ETH）。
  証拠の取引 2：0xce5a0a41…（ブロック 71,761,540）＝ 分配口 0x5994f9a4 → 金庫 0x543257ef から 1,760 sats を mcbBTC（0xf877acaf）へ。USDC +0.049898。
形の確認（RPC の答え fb-20261219-1430-moonwell-split-shape、answered_at 12-19 14:30:31 JST）：
  - 仮の送り主 0x…fb0e1 から 2 つの分配口の split() を eth_call → どちらも成功（誰でも呼べる。呼び出し元の制限なし）。
  - 証拠の取引 1 の 1 つ前のブロック（0x446fe57）で、この単位と同じ eth_call（Multicall3.tryAggregate(false,[分配口.split(),
    仮の契約.liquidate(0, mWETH, mUSDC, 0x21df358f, 0.000734817 WETH, [プール 0xd0b53d92], 0)])）→ 2 つとも成功、
    戻り値の利益 0x2c6f65f6e07c＝0.000048857… WETH（相手の受領書の残りと同じ）。
既存との違い：fb_liq_moonwell_base は担保の市場の現金までしか取らない（現金が無い市場は塵・RedeemFailed:14 で飛ばす）。
  この単位は分配口のある市場（mUSDC・mcbBTC）が担保で、split() で現金が増える分だけを扱う。今の現金だけで足りる借り手は扱わない（left_to_base）。
やること（1 回 = 60 秒ごと）：
  1. 市場と借り手は fb_liq_moonwell_base と同じ読み方（Comptroller.getAllMarkets、Borrow・LiquidateBorrow のログ）。
     shortfall の読み直しは 10 分に 1 回（SHORT_TTL）。
  2. Multicall3 の 1 回の eth_call で「getCash → split() → getCash」を測り、split() で現金が増える市場だけを対象にする（split_cash）。
  3. 対象の市場が担保の借り手に、返済額を「split() のあとの現金」までに抑えて、Multicall3.tryAggregate(false,[split(), 仮の契約.liquidate(…)])
     を eth_call する（仮の契約は fb_liq_moonwell_base と同じ CForkLiquidator の実行後バイトコード。owner は呼び出す Multicall3 に置く）。
     ＝ 現金を入れる → 借りる → liquidateBorrow → redeem → プール直で換金 → 返す、を 1 回で試算。利益は借入の資産で数える。
  4. ガス代（eth_estimateGas × gasPrice ＋ L1 の分）を引いてプラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ）。
  5. 他人の清算と見比べて won_race / lost_race / unknown を記録する。
本番（12-19 22:45）：live/Contract.sol の liquidateAfterSplit(分配口, …)（owner だけ・split() の失敗・利益不足・換金不足は取り消し）。
  12-19 22:45 JST にサーバーの関門がコンパイル・デプロイした（Base 0x1b00e4d88b725ec0ac61e244f4d95a6b87f49366）。探す試算は今までどおり CForkLiquidator＋Multicall3、
  プラスの候補は本番の契約そのものへの eth_call（live_dry）で確かめてから依頼にする。
  送る直前に送る係が本物の契約で eth_call と閉じ込めの確認をする。1 回に取れる額は分配口にたまった手数料まで（証拠は 1.2 ドルと 1,760 sats）。
割り込み（サンドイッチ・フロントラン）はしない。split() は誰でも呼べる公開の分配の関数で、決められたとおりに手数料を準備金へ足すだけ（値段や他人の取引に触らない）。
自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60    # 分配口に手数料がたまるのは遅い（証拠の 2 件は 44 ブロック差の 1 回きり）。借り手の読み直しを減らす
_OLD_INTERVAL = 900   # 12-16 07:35：Moonwell Lending の TVL が 412 万ドルまで縮小（DefiLlama、12-10）。借り手探しを 30 日分さかのぼり終えるまで間隔を空けて様子を見る
ENABLED = True
NAME = "fb_liq_moonwell_split_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

# Moonwell（Base）の Comptroller。このクラウドの作業場からはチェーンを読めなかったので、起動のたびにオンチェーンで確かめる
# （getAllMarkets が空・各 mToken の comptroller() が違う → fail_kind の market_config_bad で止まる）。
COMPTROLLER = "0xfBb21d0380beE3312B33c4353c8936a0F13EF26C"
# まねた相手と、その仲間のノート（notes/earners/base-0x7094b06e・base-0x075a5571）の呼び出し先。市場の一覧に入っているかを毎回出す。
EARNER = "0x1294d0ee4a0a47b8c06e63a3aac0ce9223331376"
EARNER_CONTRACT = "0xf1a0bce2e1b518a65b00371c43b90ed62061e302"
EVIDENCE_TARGETS = ("0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22", "0xf877acafa28c19b96727966690b2f44d35ad5976")
# 担保の市場（mToken）→ 手数料の分配口。分配口の mToken() がこの市場を返すことは RPC の答えで確かめた（12-19 14:30）
SPLITTERS = {
    "0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22": "0x5e868c8c6fd597f436fbe60f1ebd5a3a07b3c320",   # mUSDC ← 金庫 0xc1256ae5
    "0xf877acafa28c19b96727966690b2f44d35ad5976": "0x5994f9a49e9a5203a63dab2d4a7893f7fe9510ec",   # mcbBTC ← 金庫 0x543257ef
    # 12-19 18:55 足した 2 つ（RPC の答え fb-20261219-1825-moonwell-splitters-eth-eurc：金庫の feeRecipient() ＝ 分配口、分配口の mToken() ＝ 市場、
    # 仮の送り主からの split() が成功。mWETH は現金 0.000000324 ETH → split() のあと 0.013401 ETH）
    "0x628ff693426583d9a7fb391e54366292f509d457": "0x1f0221cf50b97e1b503fb4d616ec1d883e04a7d4",   # mWETH ← 金庫 0xa0e43087
    "0xb682c840b5f4fc58b20769e691a6fa1305a501a2": "0xc75cd0991778143089b69d0aa89e8d50763259ef",   # mEURC ← 金庫 0xf24608e0
}
SKIP_OTHER_SEC = 6 * 3600 # 分配口の市場に担保が無い借り手を次に見るまで
SEED_BORROWERS = ("0x21df358f33a331bd6a3db8c6588ee55e6a03acdc",   # 証拠の取引 1 で相手が清算した借り手（最初から見る）
                  # 12-22：mWETH の現金を待っている清算できる借り手（fb_liq_moonwell_base の成績 cash_wait_by、wiki 12-22 20:30。18 人のうち 5 人）。
                  # split() で mWETH に入る現金は 0.0319 WETH（約 47 ドル）あるのに、この単位の試算に mWETH の担保が 1 度も出ていなかった
                  "0x11111114505b8f81d7ac9061c4e7511e4609ae0b", "0xac40a89ecc4dbf20160b84d0807f0998521b269f",
                  "0xd388ae3be624b6d90cb9571f73e13458c975baa8", "0x896466a0b69cc66c43ac96f506a040053ad81a64",
                  "0x317756732004e5a6f9d476552cb8c9e556668a10",
                  # 大きな債務超過（担保 USDC・cbBTC・EURC。RPC の答え earner-20261222-2030-moonwell-old-borrowers）
                  "0xa68eef15515249e82e25abb5e09e78f4435fc1ef", "0x5c70b3f22595caf8314f77dabc628363aaee18ad",
                  "0xbf65b64721cada18d23dfc68050dcdfe91fea897")
SHORT_TTL = 600           # shortfall の読み直し（借り手全員）は 10 分に 1 回

MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"      # Morpho Blue（Base）。flashLoan は手数料なし（src 0）
AAVE_POOL = "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5"   # Aave v3（Base）の Pool。flashLoanSimple（src 1）
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# プールを探す工場（liq_morpho_base と同じ。種類：0=集中流動性、1=Aerodrome 旧プール、2=Aero 新プール、3=Uniswap v2）
UNI_V3_FACTORY = "0x33128a8fC17869897dcE68Ed026d694621f6FDfD"
UNI_V3_FEES = (100, 500, 3000, 10000)
CL_FACTORIES = ("0x5e7BB104d84c7CB9B682AaC2F3d509f5F406809A", "0xaDe65c38CD4849aDBA595a4323a8C7DdfE89716a",
                "0xf8f2eB4940CFE7d13603DDDD87f123820Fc061Ef", "0x9CB220581b91b0C83223012FE69688b92aD07a76")
CL_TICKS = (1, 10, 50, 100, 200, 2000)
AERO_V2_FACTORY = "0x420DD381b31aEf6683db6B902084cB0FFECe40Da"
AERO_NEW_FACTORIES = ("0x8E6a9FCd1d638CC760Ffba397605Fe3355dE76D2", "0x78589E876edcEbdce72ee3436ab3c9AD3a7cEF2D")
UNI_V2_FACTORY = "0x8909Dc15e40173Ff4699343b6eB8132c65e18eC6"

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
LOG_CHUNK = 2000
FWD_CHUNKS = 5            # 新しい側：1 回に最大 1 万ブロック
BACK_CHUNKS = 8           # 古い側：1 回に 16,000 ブロックずつ（12-19 17:55：最初の回は借り手 0 人から。60 秒おきで約 80 回＝80 分で上限まで）
BACK_MAX = 1_300_000      # さかのぼる上限（Base は 1 ブロック 0.2 秒なので約 3 日）
LOG_MIN_CHUNK = 100       # 12-19 18:10：ログの幅を断られたら半分に（ここまで）。成績表 16 回で logs の失敗 32 回・借り手 1 人のままだった
LOG_GROW_AFTER = 20       # 続けてこの回数読めたら幅を倍に戻す
SCAN_BUDGET_SEC = 15      # ログ読みがこの秒数を超えたら、古い側は次の回へ
LOG_RETRY_SEC = 3600      # 断られた幅をもう一度試すまで
LOG_LAG = 5               # 新しい側は先頭の 5 ブロック手前まで（提供元の先頭の遅れ）
FWD_START = 3000          # 初回は 3,000 ブロック前から
MAX_BORROWERS = 4000
MC_CHUNK = 150
MAX_CANDIDATES = 8        # 1 回に試算する借り手の数
MAX_ROUTES = 8
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10))
SIM_GAS = 3_000_000          # 12-18：試算 1 回のガス上限（中継の既定 1,000 万で「重すぎる」と断られていた。清算＋換金は 100 万前後）
REDEEM_BLOCK_SEC = 1800      # 12-18：担保の引き出し（redeem）が失敗した市場は 30 分外し、別の担保の市場で試す   # 返済額：上限の全部・半分・2 割・1 割（12-17 小口を足す）
MIN_REPAY_USD = 0.5       # これ未満の返済は塵として試算しない
CAND_BUDGET_SEC = 30      # 読み終わってから試算に必ず残す秒数
STEP_BUDGET_SEC = 50      # 12-19 22:45：150 → 50。成績表で 1 回 152.66 秒（間隔 60 秒・依頼の寿命 90 秒）。古い試算の依頼を出さないよう 1 回を間隔の中に収める
SKIP_DUST_SEC = 1800      # 塵の借り手を次に見るまで（分配口に手数料がたまれば取れる額が増えるので短め）
SKIP_FAIL_SEC = 1800      # 試算が全部リバート・ガス後マイナスだった借り手を次に見るまで
GAS_FALLBACK = 900_000    # eth_estimateGas が使えないときの見積もり
L1_FEE_USD = 0.001        # L1 に載せる分。12-22：0.02 → 0.001（自分の受領書 6 件の最大は約 0.000015 ドル）。送る下限は INTENT_MARGIN（L2 のガス代の 2.5 倍）が決める
# 12-19 22:45 本番の依頼（intents）。送る係（live/ai_live.py）は「ガス上限 1.2 倍 × 手数料の上限（base の 2 倍＋tip）」のガス代を
# 受け取りが超えるときだけ送る。試算の利益が「L2 のガス代（L1 の見積もりを除く）のこの倍数」に届かない小口は、依頼を出さず intent_held に数えるだけ
INTENT_MARGIN = 2.5
INTENT_REPEAT_SEC = 600   # 同じ借り手・同じ形の依頼を出し直すまで（状況が変わればすぐ出す）
# 12-19 23:45：依頼は「速い回」でだけ出す。送る係は成績表の last_ok（＝回の始まりの時刻）から 90 秒を超えた依頼を黙って捨て、成績表のファイルは 60 秒に 1 回しか
# 書かれない（runner/runner.py）。1 回 68〜79 秒かかるこの単位の依頼は、見える前に必ず 90 秒を超えていた（23:02 JST 版：last_ok から書き出しまで 97 秒）。
# 遅い回で見つけたプラスは pending に置き、次の回の頭で本番の契約に確かめ直して依頼を出し、その回はそこで終える（数秒）。
FRESH_SEC = 10            # 回の始めからこの秒数までなら、その回のうちに依頼を出してよい
FRESH_END_SEC = 20        # 依頼を出した回は、始めからこの秒数で試算を打ち切る（20 ＋ 書き出し待ち 60 ＋ 送る係の見回り 5 ＜ 90）
PENDING_MAX_SEC = 240     # 置いた依頼の候補を確かめ直すまでの上限（これより古ければ捨てて、ふつうの回で探し直す）
PENDING_MAX = 3           # 送る係が 1 回に読む依頼は 3 本まで
# 利益が残る借入の資産がこの中（換金できるお金：WETH・USDC）のときだけ依頼を出す（12-18 16:55 閉じ込めの守り）
# 12-19 22:55 本番の契約：サーバーの送る係（live/ai_live.py）が 12-19 22:45 JST に Base にデプロイした（wiki status/ai_live.json の
# units.fb_liq_moonwell_split_base.base ＝ deployed 0x1b00e4d8…）。プラスの候補は、本番で送るのと 1 バイトも違わない取引
# （from＝契約の owner、to＝この契約、data＝依頼の calldata）を eth_call で確かめてから依頼にする（live_dry）。
LIVE_CONTRACT = "0x1b00e4d88b725ec0ac61e244f4d95a6b87f49366"
LIVE_OWNER = "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"   # 契約の owner（公開のアドレス。live/ai_live.py の OWNER と同じ。鍵ではない）
LIVE_CASH = ("0x4200000000000000000000000000000000000006", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913")

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_ALL = sel("getAllMarkets()")
S_CF = sel("closeFactorMantissa()")
S_INC = sel("liquidationIncentiveMantissa()")
S_ORACLE = sel("oracle()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_ASSETS = sel("getAssetsIn(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_CASH = sel("getCash()")   # 12-18 07:20：担保の市場に残っている現金（引き出せる上限）
S_SPLIT = sel("split()")   # 0xf7654176。分配口の公開の関数
# 本番の入口（live/Contract.sol）：split() → 清算 を 1 取引で。引数は先頭に分配口、あとは liquidate と同じ
S_LAS = sel("liquidateAfterSplit(address,uint8,address,address,address,uint256," + HOP + ",uint256)")
S_UNDERLYING = sel("underlying()")
S_COMPTROLLER = sel("comptroller()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_AEROPOOL = sel("getPool(address,address,bool)")
S_NEWPOOL = sel("getPool(address,address)")
S_PAIR = sel("getPair(address,address)")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("LiquidateFailed(uint256)").hex(): ("sim_revert_protocol", "LiquidateFailed"),
    "0x" + sel("RedeemFailed(uint256)").hex(): ("sim_revert_protocol", "RedeemFailed"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("split()").hex(): ("sim_revert_protocol", "SplitFailed"),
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


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        # 12-18 05:00：中継の接続切れ（Connection reset）で借り手の読み取りが落ち、回の大半が空振りしていた（rpc_denied 153 回）。
        # 本番 bot と同じく 1 回だけ新しい接続でやり直す
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def _mc_part(part):
    """まとめ読み 1 回。12-20：中継の既定のガス上限（1,000 万）を超えると「out of gas」で回ごと落ちていた
    （成績表の last_error）。そのときは半分に割って読み直す（1 件まで割っても重いならそのまま失敗を上げる）。"""
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        return decode(["(bool,bytes)[]"], ret)[0]
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m):
            h = len(part) // 2
            return list(_mc_part(part[:h])) + list(_mc_part(part[h:]))
        raise


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        out += _mc_part(part)
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        kind, name = REVERT_KIND[d[:10]]
        if name in ("RedeemFailed", "LiquidateFailed") and len(d) >= 74:
            name += ":" + str(int(d[10:74], 16))       # 12-18：Compound 型の失敗コード（14＝金庫の現金不足 など）を残す
        return kind, name
    if "out of gas" in str(e).lower() or "gas required exceeds" in str(e).lower():
        return "sim_too_heavy", "out_of_gas"            # 12-18：試算が重すぎる（ガス上限 3M で打ち切る）
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・aavePool・wnative は slot 0〜3）。
    owner は Multicall3（試算では Multicall3 が split() のあとに liquidate を呼ぶ。本番では両方を行う自分の契約になる）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(MULTICALL3), slot(1): word(MORPHO),
                                                      slot(2): word(AAVE_POOL), slot(3): word(WETH)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def split_data(m_coll, data):
    """試算する取引：Multicall3.tryAggregate(false, [分配口.split(), 仮の契約.liquidate(…)])。"""
    return S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(SPLITTERS[m_coll], S_SPLIT), (DRY_ADDR, bytes(data))]])


def split_then(m_coll, data, override):
    """split() → liquidate を 1 回の eth_call で動かし、利益（借入の資産）を返す。どちらかが失敗なら RpcError（data に理由）。"""
    ret = call(MULTICALL3, split_data(m_coll, data), frm=DRY_OWNER, override=override, gas=SIM_GAS)
    (ok_s, _out_s), (ok_l, out) = decode(["(bool,bytes)[]"], ret)[0]
    if not ok_s:
        raise RpcError({"message": "execution reverted: split", "data": "0x" + S_SPLIT.hex()})
    if not ok_l or len(out) < 32:
        raise RpcError({"message": "execution reverted", "data": "0x" + bytes(out).hex()})
    return int.from_bytes(out[:32], "big")


def split_cash(state, res):
    """split() のあとに市場の現金がいくらになるかを 1 回の eth_call（getCash → split() → getCash）で測る。
    → 現金が増える市場の集合。state["split_cash"] = {市場: [今の現金, split() のあとの現金]}"""
    ms = [m for m in SPLITTERS if m in state["markets"]]
    part = []
    for m in ms:
        part += [(m, S_CASH), (SPLITTERS[m], S_SPLIT), (m, S_CASH)]
    state["split_cash"] = {}
    if not part:
        return set()
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), frm=DRY_OWNER, gas=SIM_GAS)
        rs = decode(["(bool,bytes)[]"], ret)[0]
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "split_cash:" + str(e)[:120])
        return set()
    out, failed = {}, []
    for i, m in enumerate(ms):
        (ok0, r0), (oks, _), (ok1, r1) = rs[3 * i:3 * i + 3]
        if not oks:
            failed.append(m[:10])
        if ok0 and ok1 and oks and len(r0) >= 32 and len(r1) >= 32:
            out[m] = [int.from_bytes(r0[:32], "big"), int.from_bytes(r1[:32], "big")]
    state["split_cash"] = out
    res["split_cash"] = {m[:10]: v for m, v in out.items()}
    if failed:
        res["split_failed"] = failed
    return {m for m, (a, b) in out.items() if b > a}


def liq_data(src, m_debt, m_coll, borrower, repay, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, m_debt, m_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def las_data(splitter, src, m_debt, m_coll, borrower, repay, route, min_profit):
    """本番で送る calldata：liquidateAfterSplit(分配口, src, mDebt, mColl, borrower, repay, route, minProfit)。
    試算（split_data）と同じ順（split() → liquidate）を、自分の契約の 1 つの入口で行う。"""
    return S_LAS + encode(["address", "uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                          [splitter, src, m_debt, m_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def live_dry(data):
    """本番で送るのと同じ取引（owner → 本番の契約の liquidateAfterSplit）を eth_call。→ (True, 利益) か (False, 理由)。"""
    try:
        ret = call(LIVE_CONTRACT, data, frm=LIVE_OWNER, gas=SIM_GAS)
    except Exception as e:  # noqa: BLE001
        return False, classify_revert(e)[1]
    if len(ret) < 32:
        return False, "empty_return"      # コードが無い番地は空を返す（契約が入れ直された・番地が違う）
    return True, int.from_bytes(ret[:32], "big")


def intent_for(state, borrower, pair, best, p_usd, cost, net, now):
    """本番の依頼を出すか。→ (依頼 or None, 出さない理由 or None)。同じ借り手・同じ形は INTENT_REPEAT_SEC の間は出し直さない。"""
    if str(state["markets"][pair["m_debt"]]).lower() not in LIVE_CASH:
        return None, "debt_not_cash"
    # 12-19 23:10：送る係の勘定は L2 のガス代だけ（estimateGas × 1.2 ×（base の 2 倍＋tip）≒ この単位の L2 の分の 2.4 倍）。
    # 前は L1 の見積もり 0.02 ドルごと 2.5 倍にしていて、ガス後プラスの候補（利益 0.039・L2 のガス 0.0135 ドル）を止めていた
    if p_usd < INTENT_MARGIN * max(0.0, cost - L1_FEE_USD):
        return None, "margin"
    key = intent_key(pair["m_debt"], pair["m_coll"], best["repay"], best["src"], len(best["route"]))
    sent = state.setdefault("intent_sent", {})
    last = sent.get(borrower)
    if last and last[0] == key and now - last[1] < INTENT_REPEAT_SEC:
        return None, "repeat"
    sent[borrower] = [key, int(now)]
    for b in [b for b, v in sent.items() if now - v[1] > 6 * 3600]:
        sent.pop(b)
    data = las_data(SPLITTERS[pair["m_coll"]], best["src"], pair["m_debt"], pair["m_coll"], borrower, best["repay"], best["route"],
                    min_profit_floor(best["profit"], p_usd, cost))
    return {"chain": CHAIN, "why": f"{borrower[:10]} 純益 {net:.4f} ドル", "data": "0x" + data.hex()}, None


def intent_key(m_debt, m_coll, repay, src, hops):
    return "%s|%s|%s|%d|%d" % (m_debt, m_coll, repay, src, hops)


def fast_intents(state, res, t0):
    """前の回（遅い回）が置いた依頼の候補を、回の頭で本番の契約に確かめ直して出す。→ 1 本でも出したら True（その回はそこで終える）。
    確かめるのは owner → 本番の契約の eth_call 1 回（送る係が送るのと同じ取引）。ガスの数は置いたときの見積もり、ガスの値段と ETH の価格は今の値。"""
    pend = [p for p in state.pop("pending", []) if t0 - p.get("t", 0) <= PENDING_MAX_SEC]
    if not pend or not state.get("markets"):
        return False
    res["fast_path"] = len(pend)
    gas_price = int(rpc("eth_gasPrice", []), 16)
    eth_usd = eth_price(state)
    ld, held, cands = res.setdefault("live_dry", {}), res.setdefault("intent_held", {}), []
    sent = state.setdefault("intent_sent", {})
    for p in pend[:PENDING_MAX]:
        why = None
        route = [tuple(h) for h in p["route"]]
        splitter = SPLITTERS.get(p["m_coll"])
        c = {"borrower": p["borrower"], "m_debt": p["m_debt"], "m_coll": p["m_coll"], "result": "fast_recheck", "found_block": p.get("block")}
        cands.append(c)
        if not splitter or str(state["markets"].get(p["m_debt"], "")).lower() not in LIVE_CASH or eth_usd <= 0:
            why = "debt_not_cash" if eth_usd > 0 else "price"
        else:
            ok, out = live_dry(las_data(splitter, p["src"], p["m_debt"], p["m_coll"], p["borrower"], p["repay"], route, 1))
            name = "ok" if ok else str(out)
            ld[name] = ld.get(name, 0) + 1
            c["live_dry"] = name
            if not ok:
                why = "live_dry"
            else:
                p_usd, cost, net = net_usd(out, p["debt_price"], p["gas"], gas_price, eth_usd)
                c.update({"live_profit_usd": round(p_usd, 6), "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
                if net <= 0 or p_usd < INTENT_MARGIN * max(0.0, cost - L1_FEE_USD):
                    why = "margin"
                elif time.time() - t0 > FRESH_SEC:
                    why = "slow_run"          # 確かめ直しが遅れた（中継が重い）。古い依頼は出さない
                else:
                    mp = min_profit_floor(out, p_usd, cost)
                    c["min_profit"] = mp
                    data = las_data(splitter, p["src"], p["m_debt"], p["m_coll"], p["borrower"], p["repay"], route, mp)
                    res.setdefault("intents", []).append(
                        {"chain": CHAIN, "why": f"{p['borrower'][:10]} 純益 {net:.4f} ドル", "data": "0x" + data.hex()})
                    c["intent"] = 1
                    sent[p["borrower"]] = [intent_key(p["m_debt"], p["m_coll"], p["repay"], p["src"], len(route)), int(t0)]
        if why:
            c["intent_held"] = why
            held[why] = held.get(why, 0) + 1
    if not held:
        res.pop("intent_held", None)
    if not res.get("intents"):
        res["fast_candidates"] = cands[:PENDING_MAX]
        return False
    res.update({"candidates": cands[:PENDING_MAX], "eth_usd": round(eth_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6),
                "sec": round(time.time() - t0, 2)})
    return True


def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def net_usd(profit, debt_price, gas, gas_price_wei, eth_usd):
    """(利益のドル, ガス代のドル, 純益)。"""
    p = usd(profit, debt_price)
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return p, cost, p - cost


def pick_pair(positions, close_factor, incentive, exclude=(), only=None):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ。
    positions：[{"m": mToken, "bal": mToken 残高, "borrow": 借入, "rate": exchangeRate, "price": オラクル価格}]
    借入はドルで最大の市場、担保はドルで最大の市場。返済は closeFactor まで、かつ取れる担保（ボーナス込み）が担保の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0]
    colls = [p for p in positions if p["bal"] > 0 and p["price"] > 0 and p["m"] not in exclude
             and (only is None or p["m"] in only)]   # 12-18：引き出せない担保の市場は外す
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    # 12-18 07:20：取れる担保は「借り手の担保」と「その市場に残っている現金」の小さい方まで。
    # 現金を超えると担保の引き出しで取り消される（RedeemFailed:14＝現金不足。Base の 4 市場で 960 回）。
    # 持ち続ける形にはしない（売れない・評価が違って損をする、を避ける）。
    def takeable(p):
        v = usd(p["bal"] * p["rate"] // 10 ** 18, p["price"])
        return min(v, usd(p["cash"], p["price"])) if "cash" in p else v
    c = max(colls, key=takeable)
    coll_usd = takeable(c)
    # 12-18 16:30 profit-fix：返済が「担保の市場の現金」で抑えられたかを返す（塵の理由が借り手の小ささか、現金不足かを分ける）
    full_usd = usd(c["bal"] * c["rate"] // 10 ** 18, c["price"])
    cash_capped = "cash" in c and coll_usd < full_usd
    repay = d["borrow"] * close_factor // 10 ** 18
    cap_usd = coll_usd * 0.98 * 1e18 / max(incentive, 10 ** 18)
    if usd(repay, d["price"]) > cap_usd:
        repay = int(cap_usd * 1e36 / d["price"])
    repay = repay * 999 // 1000
    return {"m_debt": d["m"], "m_coll": c["m"], "repay": repay, "repay_usd": round(usd(repay, d["price"]), 6),
            "coll_usd": round(coll_usd, 6), "debt_price": d["price"],
            "cash_capped": cash_capped, "cash": c.get("cash", 0), "coll_price": c["price"],
            "cash_now": c.get("cash_now", c.get("cash", 0))}


# ---------- プール探し（liq_morpho_base から写した） ----------

def pool_queries(a, b):
    out = []
    ab = encode(["address", "address"], [a, b])
    for f in UNI_V3_FEES:
        out.append((UNI_V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in CL_FACTORIES:
        for t in CL_TICKS:
            out.append((fac, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    for st in (False, True):
        out.append((AERO_V2_FACTORY, S_AEROPOOL + ab + encode(["bool"], [st]), 1))
    for fac in AERO_NEW_FACTORIES:
        out.append((fac, S_NEWPOOL + ab, 2))
    out.append((UNI_V2_FACTORY, S_PAIR + ab, 3))
    return out


def direct_pools(a, b):
    qs = pool_queries(a, b)
    res = multicall([(f, d) for f, d, _ in qs])
    seen, out = set(), []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    return out


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと WETH・USDC 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt)]
    for mid in (WETH, USDC):
        if mid.lower() in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, debt) if first else []
        for p1, k1 in first[:3]:
            for p2, k2 in second[:2]:
                routes.append([[p1, k1, mid], [p2, k2, debt]])
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_routes(coll, debt)
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def load_markets(state, now):
    """Comptroller から市場を読む。comptroller() が一致し underlying() を持つ mToken だけ使う。"""
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    raw = call(COMPTROLLER, S_ALL)
    try:
        ms = [m.lower() for m in decode(["address[]"], raw)[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(m, S_UNDERLYING) for m in ms]
                    + [(COMPTROLLER, S_CF), (COMPTROLLER, S_INC), (COMPTROLLER, S_ORACLE)])
    n = len(ms)
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        okc, rc = res[i]
        oku, ru = res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == COMPTROLLER.lower() and oku and len(ru) >= 32):
            skipped += 1
            continue
        markets[m] = word_addr(ru[:32])
    tail = res[2 * n:]
    if not markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state["markets"] = markets
    state["markets_skipped"] = skipped
    state["cf"] = int.from_bytes(tail[0][1][:32], "big")
    state["inc"] = int.from_bytes(tail[1][1][:32], "big")
    state["oracle"] = word_addr(tail[2][1][:32])
    state["markets_t"] = now


ADDR_PER_CALL = 10   # 12-16 06:59 サーバーの初回：公開ノード（allnodes）が「A maximum of 10 addresses is allowed」で断った（市場は 21）


def get_logs(markets, frm, to):
    """市場のアドレスを 10 個ずつに分けて読み、つなぐ（ブロック順）。"""
    ms, out = sorted(markets), []
    for i in range(0, len(ms), ADDR_PER_CALL):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + ADDR_PER_CALL],
                                    "topics": [[T_BORROW, T_LIQ]]}], 30) or []
    out.sort(key=lambda lg: (int(lg["blockNumber"], 16), int(lg.get("logIndex", "0x0"), 16)))
    return out


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, borrower, m_debt, m_coll, repay}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        t0 = (lg.get("topics") or [""])[0]
        if t0 == T_BORROW and len(d) >= 32:
            b = word_addr(d[:32])
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t0 == T_LIQ and len(d) >= 160:
            b = word_addr(d[32:64])
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "borrower": b,
                         "m_debt": (lg.get("address") or "").lower(), "m_coll": word_addr(d[96:128]),
                         "repay": int.from_bytes(d[64:96], "big")})
    return borrowers, liqs


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    markets = list(state["markets"])
    known = state.setdefault("borrowers", {})
    if "fwd" not in state:
        state["fwd"] = max(0, head - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, head - BACK_MAX)
    if any(b not in known for b in SEED_BORROWERS):      # 12-22：動いている単位の一覧にも足す（前は最初の 1 回だけ）
        for b in SEED_BORROWERS:
            known.setdefault(b, 0)
        state["short_t"] = 0          # 足した回にすぐ清算できるかを読む
    fresh = []

    def chunk():
        return max(LOG_MIN_CHUNK, min(LOG_CHUNK, state.get("log_chunk", LOG_CHUNK)))

    def refused(e, where):
        """幅が大きすぎる・invalid_params（Base の提供元が幅で断るときの返事）なら幅を半分にして、次の回に読み直す。"""
        k = rpc_kind(e)
        if k == "rpc_range" or "invalid_params" in str(e).lower():
            k = "rpc_range"
            state["log_refused"] = [chunk(), int(time.time())]      # 断られた幅（1 時間はこの幅に戻さない）
            state["log_chunk"] = max(LOG_MIN_CHUNK, chunk() // 2)
        state["log_ok"] = 0
        fail(res, k, where + ":" + str(e)[:120])

    def read_ok():
        state["log_ok"] = state.get("log_ok", 0) + 1
        if state["log_ok"] >= LOG_GROW_AFTER and chunk() < LOG_CHUNK:
            bad, at = state.get("log_refused") or [LOG_CHUNK + 1, 0]
            if chunk() * 2 < bad or time.time() - at > LOG_RETRY_SEC:
                state["log_chunk"] = min(LOG_CHUNK, chunk() * 2)
            state["log_ok"] = 0

    tip = max(0, head - LOG_LAG)
    t_scan = time.time()
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk() - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            refused(e, "logs_fwd")
            break
        read_ok()
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        if time.time() - t_scan > SCAN_BUDGET_SEC:
            res["back_cut"] = 1      # 12-19 18:30：1 回 110.8 秒の回があった（借り手 2 人）。さかのぼりで回を長引かせない
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk() + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            refused(e, "logs_back")
            break
        read_ok()
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        keep = sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS]
        state["borrowers"] = dict(keep)
    return fresh


def shortfalls(state):
    """getAccountLiquidity で shortfall > 0 の借り手 [(addr, shortfall)]（大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(COMPTROLLER, S_LIQUIDITY + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 96:
            err, _liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
            if err == 0 and sf > 0:
                out.append((b, sf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, borrower):
    ret = call(COMPTROLLER, S_ASSETS + addr_word(borrower))
    ms = [m.lower() for m in decode(["address[]"], ret)[0] if m.lower() in state["markets"]]
    res = multicall([(m, S_SNAP + addr_word(borrower)) for m in ms]
                    + [(state["oracle"], S_PRICE + addr_word(m)) for m in ms]
                    + [(m, S_CASH) for m in ms])
    out = []
    for i, m in enumerate(ms):
        oks, rs = res[i]
        okp, rp = res[len(ms) + i]
        if not (oks and len(rs) >= 128 and okp and len(rp) >= 32):
            continue
        err, bal, borrow, rate = decode(["uint256", "uint256", "uint256", "uint256"], rs[:128])
        if err != 0:
            continue
        okc, rc = res[2 * len(ms) + i]
        p = {"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": int.from_bytes(rp[:32], "big")}
        if okc and len(rc) >= 32:
            p["cash"] = int.from_bytes(rc[:32], "big")
        if m in state.get("split_cash", {}):
            # 分配口のある市場：取れる上限は「split() のあとの現金」。今の現金は cash_now に残す
            p["cash_now"] = p.get("cash", state["split_cash"][m][0])
            p["cash"] = max(p["cash_now"], state["split_cash"][m][1])
        out.append(p)
    return out


def shortfalls_cached(state, now):
    """shortfall の借り手は SHORT_TTL ごとに読み直す（借り手全員を毎回読まない）。"""
    if now - state.get("short_t", 0) >= SHORT_TTL or "short" not in state:
        state["short"] = [[b, sf] for b, sf in shortfalls(state)]
        state["short_t"] = now
    return [(b, sf) for b, sf in state["short"]]


def eth_price(state):
    """ETH のドル価格（WETH を裏付けにする市場のオラクル価格）。取れなければ 0。"""
    for m, u in state["markets"].items():
        if u == WETH.lower():
            p = int.from_bytes(call(state["oracle"], S_PRICE + addr_word(m))[:32], "big") / 1e18
            return p if 100 < p < 100000 else 0.0
    return 0.0


def simulate(state, borrower, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, repay, profit}（全部リバートなら None）"""
    coll_u, debt_u = state["markets"][pair["m_coll"]], state["markets"][pair["m_debt"]]
    routes = routes_for(state, coll_u, debt_u, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    best = None
    override = dry_override()
    for src in (0, 1):
        for route in routes:
            for num, den in SIZES:
                if time.time() > deadline:
                    return best
                repay = pair["repay"] * num // den
                if repay <= 0:
                    continue
                data = liq_data(src, pair["m_debt"], pair["m_coll"], borrower, repay, route)
                try:
                    profit = split_then(pair["m_coll"], data, override)
                except Exception as e:  # noqa: BLE001
                    reverts.append(classify_revert(e))
                    continue
                if best is None or profit > best["profit"]:
                    best = {"src": src, "route": route, "repay": repay, "profit": profit, "data": split_data(pair["m_coll"], data)}
        if best is not None:
            break
    return best


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": MULTICALL3, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def release_cash_wait(state, skip, res):
    """12-18 16:30 profit-fix：現金不足で塵になった借り手は、担保の市場の現金が MIN_REPAY_USD 分以上戻ったら飛ばすのをやめる。
    前は 6 時間飛ばしていたので、現金が戻った間に他者が取った（24h で 0xceb3fe7e が cbBTC 担保を +10.93 ドル、>=60s）。
    07:20 の現金の上限のあと、機会は 9 時間で 1,183→1,187、dust_skipped 2,410→2,955。"""
    cw = {b: v for b, v in state.get("cash_wait", {}).items() if b in skip}
    state["cash_wait"] = cw
    if not cw:
        return
    ms = sorted({v[0] for v in cw.values()})
    try:
        rs = multicall([(m, S_CASH) for m in ms])
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "cash_wait:" + str(e)[:120])
        return
    now_cash = {m: int.from_bytes(r[:32], "big") for m, (ok, r) in zip(ms, rs) if ok and len(r) >= 32}
    n = 0
    for b, (m, cash0, price) in list(cw.items()):
        if m in now_cash and usd(now_cash[m] - cash0, price) >= MIN_REPAY_USD:
            skip.pop(b, None)
            cw.pop(b, None)
            n += 1
    res["cash_released"] = n
    res["cash_waiting"] = len(cw)


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]

# ---------- 先に取られた清算の理由の記録（12-22。記録だけ：読む回数・試算・依頼の判断には使わない） ----------
SEEN_MAX = 600            # 判定を覚えておく借り手の数（不足のある借り手だけ。状態の大きさの上限）
LOST_KEYS_MAX = 40        # 理由の種類の上限（あふれた分は other）


def record_only(fn):
    """記録の失敗で回（試算・依頼）を止めない。"""
    def inner(state, *a):
        try:
            fn(state, *a)
        except Exception as e:  # noqa: BLE001
            state["note_error"] = (type(e).__name__ + ": " + str(e))[:120]
    return inner


@record_only
def note_verdict(state, borrower, reason, head, pair=None):
    """この借り手を今の回でどう判定したかを覚える：[理由, ブロック, こちらの返済の額（ドル）]。"""
    state.setdefault("seen", {})[borrower] = [str(reason)[:60], head, pair.get("repay_usd") if pair else None]


@record_only
def note_look(state, short_set, todo, head, looked, waiting):
    """不足を読み直した回のブロックを覚え、不足の無くなった借り手の判定を消す。順番が回らなかった借り手は waiting とする。"""
    if looked:
        state["look_block"] = head
    seen = {b: v for b, v in state.get("seen", {}).items() if b in short_set}
    skip, now = state.get("skip", {}), {b for b, _ in todo}
    for b in short_set:
        if b not in seen and b not in skip and b not in now:
            seen[b] = [waiting, head, None]
    if len(seen) > SEEN_MAX:
        seen = dict(sorted(seen.items(), key=lambda kv: -kv[1][1])[:SEEN_MAX])
    state["seen"] = seen


def lost_reason(state, lq):
    """他人が清算する前に、こちらが最後にどう判定していたか → (理由, 判定したブロック, こちらの返済の額)。"""
    v, look = state.get("seen", {}).get(lq["borrower"]), state.get("look_block")
    if v and v[1] < lq["block"]:
        return tuple(v)
    if not v and lq["borrower"] in state.get("skip", {}):
        return "skip_unrecorded", None, None      # 記録を始める前から飛ばしていた
    if look is None:
        return "not_recorded_yet", None, None
    if v or look >= lq["block"]:
        return "log_late", None, None             # 清算のログを読むのが遅れ、清算の後の姿しか残っていない
    return "no_shortfall", look, None


@record_only
def note_lost(state, lq, known):
    """理由ごとの数（lost_reasons）と直近 10 件（lost_examples）。知らなかった借り手（race の unknown）は数だけ。"""
    reason, judged, ours = lost_reason(state, lq) if known else ("unknown_borrower", None, None)
    n = state.setdefault("lost_reasons", {})
    if reason not in n and len(n) >= LOST_KEYS_MAX:
        reason = "other"
    n[reason] = n.get(reason, 0) + 1
    if known:
        state["lost_examples"] = (state.get("lost_examples", []) + [{
            "tx": lq["tx"], "block": lq["block"], "borrower": lq["borrower"], "liquidator": lq["liquidator"], "m_debt": lq["m_debt"],
            "m_coll": lq["m_coll"], "repay": lq["repay"], "reason": reason, "judged_block": judged, "our_repay_usd": ours,
            "look_block": state.get("look_block"), "skipping": lq["borrower"] in state.get("skip", {})}])[-10:]


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["borrower"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"borrower": lq["borrower"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["borrower"], None)
        elif lq["borrower"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
            note_lost(state, lq, True)
        else:
            race["unknown"] += 1
            note_lost(state, lq, False)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Comptroller の市場が読めない・一致しない")
        res["errors"] += 1
        return
    if fast_intents(state, res, t0):
        return              # 依頼を出した回は読みに行かない（回を数秒で終えて、依頼が新しいうちに送る係に見せる）
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    short = shortfalls_cached(state, t0)
    eps = state.setdefault("episodes", {})
    short_set = {b for b, _ in short}
    for b in [b for b in eps if b not in short_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd = eth_price(state) if short else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    cands, revert_detail, positive_now = [], {}, 0
    # 不良債権や塵の借り手が毎回の枠を埋めないよう、だめだった借り手はしばらく飛ばす
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in short_set}
    state["skip"] = skip
    release_cash_wait(state, skip, res)
    split_ms = split_cash(state, res)   # split() で現金が増える市場（借り手がいない回も測る：手数料のたまる速さを成績に残す）
    res["left_to_base"] = 0
    todo = [(b, sf) for b, sf in short if b not in skip][:MAX_CANDIDATES] if split_ms else []
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが長い回に、試算の前で時間切れにしない。持ち時間を 150 → 50 に縮めた分の守り）
    res["read_sec"] = round(time.time() - t0, 2)
    deadline = max(deadline, time.time() + CAND_BUDGET_SEC)
    note_look(state, short_set, todo, head, state.get("short_t") == t0, "waiting" if split_ms else "no_split_cash")
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            for b, _ in todo[todo.index((borrower, sf)):]:
                note_verdict(state, b, "waiting", head)
            break
        blocked = {m for m, u in state.setdefault("redeem_block", {}).items() if u > t0}
        try:
            positions = positions_of(state, borrower)
            pair = pick_pair(positions, state["cf"], state["inc"], exclude=blocked, only=split_ms)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            note_verdict(state, borrower, "positions:" + rpc_kind(e), head)
            continue
        if pair is None or pair["repay"] <= 0:
            fail(res, "dust_skipped")        # 分配口のある市場の担保が無い（この単位の対象でない）
            # 担保の市場の顔ぶれは変わりにくい：分配口の市場に担保が 1 つも無い借り手は 6 時間、あるが今は取れない借り手は 30 分
            has = any(p["m"] in SPLITTERS and p["bal"] > 0 for p in positions)
            note_verdict(state, borrower, "split_coll_not_takeable" if has else "no_split_coll", head)
            skip[borrower] = t0 + (SKIP_DUST_SEC if has else SKIP_OTHER_SEC)
            continue
        if usd(pair["cash_now"], pair["coll_price"]) * 0.98 * 1e18 / max(state["inc"], 10 ** 18) >= max(MIN_REPAY_USD, pair["repay_usd"]):
            res["left_to_base"] += 1         # 今の現金だけで足りる → fb_liq_moonwell_base の持ち場
            note_verdict(state, borrower, "left_to_base", head, pair)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        if pair["repay_usd"] < MIN_REPAY_USD:
            fail(res, "dust_skipped")
            note_verdict(state, borrower, "cash_short" if pair.get("cash_capped") else "dust", head, pair)
            skip[borrower] = t0 + SKIP_DUST_SEC
            if pair.get("cash_capped"):
                # 借り手は小さくない。担保の市場の現金が戻ったら（release_cash_wait）すぐ見直す
                state.setdefault("cash_wait", {})[borrower] = [pair["m_coll"], pair["cash"], pair["coll_price"]]
            continue
        if eth_usd <= 0:
            fail(res, "price_unreliable", "ETH の価格が取れない")
            note_verdict(state, borrower, "eth_price", head, pair)
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, borrower, pair, t0, deadline, reverts)
            if best is None and any(n.startswith("RedeemFailed") for _, n in reverts):
                # 担保の引き出しで取り消された → その担保の市場を 30 分外し、同じ借り手の別の担保で 1 回だけ試す
                state["redeem_block"][pair["m_coll"]] = t0 + REDEEM_BLOCK_SEC
                alt = pick_pair(positions, state["cf"], state["inc"], exclude=blocked | {pair["m_coll"]}, only=split_ms)
                if alt and alt["repay_usd"] >= MIN_REPAY_USD:
                    pair = alt
                    best = simulate(state, borrower, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            note_verdict(state, borrower, "simulate:" + rpc_kind(e), head, pair)
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
            # 12-18 05:00：担保の市場ごとの失敗の累計（どの市場で・なぜ取り消されるかを数字で見る）
            rk = pair["m_coll"][:10] + ":" + name
            rt = state.setdefault("revert_totals", {})
            rt[rk] = rt.get(rk, 0) + 1
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18, 4), "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
             "repay_usd": pair["repay_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            names = [n for _, n in reverts] or ["no_time"]
            note_verdict(state, borrower, "sim_fail:" + max(sorted(set(names)), key=names.count), head, pair)
            cands.append(c)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pair["debt_price"], gas, gas_price, eth_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            note_verdict(state, borrower, "sim_negative", head, pair)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 契約に渡す下限（ガス代の 1.5 倍以上。試算の利益は超えない）
        c["min_profit"] = min_profit_floor(best["profit"], p_usd, cost)
        # 12-19 22:45 本番の依頼。送り先は送る係（live/ai_live.py）がデプロイした契約（live/Contract.sol）に決まる
        it, held = intent_for(state, borrower, pair, best, p_usd, cost, net, t0)
        if held != "debt_not_cash":
            # 12-19 22:55：本番の契約そのもので同じ取引を確かめる（小口で依頼を出さない回も、試算との一致を成績に残す）
            ok_l, out_l = live_dry(las_data(SPLITTERS[pair["m_coll"]], best["src"], pair["m_debt"], pair["m_coll"], borrower,
                                            best["repay"], best["route"], c["min_profit"]))
            name = "ok" if ok_l else str(out_l)
            ld = res.setdefault("live_dry", {})
            ld[name] = ld.get(name, 0) + 1
            c["live_dry"] = name
            if ok_l:
                c["live_profit_usd"] = round(usd(out_l, pair["debt_price"]), 6)
            elif it:
                it, held = None, "live_dry"     # 本番の契約で通らない依頼は出さない（次の回にもう一度確かめる）
                state.get("intent_sent", {}).pop(borrower, None)
        if it and time.time() - t0 > FRESH_SEC:
            # 遅い回の依頼は送る係に届く前に古くなる → 次の回の頭で確かめ直して出す（fast_intents）
            pend = state.setdefault("pending", [])
            if len(pend) < PENDING_MAX:
                pend.append({"t": int(time.time()), "borrower": borrower, "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
                             "repay": best["repay"], "src": best["src"], "route": [list(h) for h in best["route"]],
                             "gas": gas, "debt_price": pair["debt_price"], "block": head})
            it, held = None, "next_run"
            state.get("intent_sent", {}).pop(borrower, None)
        if it:
            res.setdefault("intents", []).append(it)
            c["intent"] = 1
            deadline = min(deadline, t0 + FRESH_END_SEC)     # 依頼を出した回は早く終える
        else:
            c["intent_held"] = held
            hk = res.setdefault("intent_held", {})
            hk[held] = hk.get(held, 0) + 1
        note_verdict(state, borrower, "sim_positive:" + ("intent" if it else "held_" + str(held)), head, pair)
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "markets": len(state["markets"]), "markets_skipped": state.get("markets_skipped", 0),
        "evidence_markets_match": [t for t in EVIDENCE_TARGETS if t in state["markets"]],
        "borrowers": len(state.get("borrowers", {})), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "log_chunk": state.get("log_chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "lost_reasons": state.get("lost_reasons", {}), "lost_examples": state.get("lost_examples", []), "note_error": state.get("note_error"),
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": by.get(EARNER, 0) + by.get(EARNER_CONTRACT, 0),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "split_markets": sorted(m[:10] for m in split_ms),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "revert_totals": dict(sorted(state.get("revert_totals", {}).items(), key=lambda x: -x[1])[:15]),
        "eth_usd": round(eth_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# CForkLiquidator の実行後バイトコード（contracts/src/CForkLiquidator.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_moonwell_base.py が forge build の結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80638da5cb5b116100575780638da5cb5b1461013d578063a03e4bc31461015b578063c5f40d4d1461017a578063d8fbc833146101a7578063fa461e33146101c6575f80fd5b80631b11d0ff146100925780632cebdeb2146100c657806331f57072146100fd5780637a4e4ecf1461011e575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac366004611367565b6101e5565b60405190151581526020015b60405180910390f35b3480156100d1575f80fd5b506003546100e5906001600160a01b031681565b6040516001600160a01b0390911681526020016100bd565b348015610108575f80fd5b5061011c6101173660046113de565b610258565b005b348015610129575f80fd5b5061011c610138366004611426565b6102a4565b348015610148575f80fd5b505f546100e5906001600160a01b031681565b348015610166575f80fd5b506002546100e5906001600160a01b031681565b348015610185575f80fd5b50610199610194366004611465565b6102e9565b6040519081526020016100bd565b3480156101b2575f80fd5b506001546100e5906001600160a01b031681565b3480156101d1575f80fd5b5061011c6101e036600461152d565b6106cc565b6002545f906001600160a01b03163314158061020a57506001600160a01b0384163014155b806102185750600454600114155b1561023657604051630d84beff60e31b815260040160405180910390fd5b61024b866102448782611590565b858561074c565b5060019695505050505050565b6001546001600160a01b0316331415806102755750600454600114155b1561029357604051630d84beff60e31b815260040160405180910390fd5b61029f8384848461074c565b505050565b5f546001600160a01b031633146102ce576040516330cd747160e01b815260040160405180910390fd5b5f546102e59083906001600160a01b031683610b90565b5050565b5f80546001600160a01b03163314610314576040516330cd747160e01b815260040160405180910390fd5b6004541561033557604051633ef3337560e01b815260040160405180910390fd5b60038311156103575760405163c4c321d160e01b815260040160405180910390fd5b5f886001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610394573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103b891906115a9565b9050831580159061040e57506001600160a01b03811685856103db6001826115cb565b8181106103ea576103ea6115de565b905060600201604001602081019061040291906115f2565b6001600160a01b031614155b1561042c5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610479573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049d919061160d565b90505f828b8b8b8a8a6040516020016104bb96959493929190611624565b60405160208183030381529060405290508b60ff165f0361053c5760015460405163701195a160e11b81526001600160a01b039091169063e0232b429061050a9086908c908690600401611714565b5f604051808303815f87803b158015610521575f80fd5b505af1158015610533573d5f803e3d5ffd5b50505050610598565b8b60ff1660010361057f576002546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061050a90309087908d9087905f90600401611743565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156105dc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610600919061160d565b905082811161060f575f610619565b61061983826115cb565b94508585101561064b5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f600455801561066c575f5461066c9085906001600160a01b031683610b90565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b6005546001600160a01b0316331415806106ef57506005546001600160a01b0316155b806106fd5750600454600114155b1561071b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610729578361072b565b845b600654909150610745906001600160a01b03163383610b90565b5050505050565b5f8080808061075d868801886117f9565b9450945094509450945061077285858b610c75565b604051637af1e23160e11b81526001600160a01b038381166004830152602482018b905284811660448301525f919086169063f5e3c462906064016020604051808303815f875af11580156107c9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107ed919061160d565b9050801561081157604051631fc9a2c360e21b815260048101829052602401610642565b61081c86865f610c75565b6040516370a0823160e01b81523060048201526001600160a01b0385169063db006a759082906370a0823190602401602060405180830381865afa158015610866573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061088a919061160d565b6040518263ffffffff1660e01b81526004016108a891815260200190565b6020604051808303815f875af11580156108c4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e8919061160d565b9050801561090c5760405163eeddaac560e01b815260048101829052602401610642565b47156109775760035f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b15801561095f575f80fd5b505af1158015610971573d5f803e3d5ffd5b50505050505b5f846001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156109b4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d891906115a9565b905082515f1480156109fc5750866001600160a01b0316816001600160a01b031614155b15610a1a5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a5e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a82919061160d565b90505f5b8451811015610ae057610ab3858281518110610aa457610aa46115de565b60200260200101518484610e28565b9150848181518110610ac757610ac76115de565b6020908102919091010151604001519250600101610a86565b506040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610b25573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b49919061160d565b90508b811015610b765760405163ba0e3cc360e01b815260048101829052602481018d9052604401610642565b610b8189338e610c75565b50505050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610beb919061192b565b5f604051808303815f865af19150503d805f8114610c24576040519150601f19603f3d011682016040523d82523d5f602084013e610c29565b606091505b5091509150811580610c575750805115801590610c57575080806020019051810190610c559190611946565b155b1561074557604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610cce9161192b565b5f604051808303815f865af19150503d805f8114610d07576040519150601f19603f3d011682016040523d82523d5f602084013e610d0c565b606091505b5091509150811580610d3a5750805115801590610d3a575080806020019051810190610d389190611946565b155b15610d5857604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d66575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610dbd919061192b565b5f604051808303815f865af19150503d805f8114610df6576040519150601f19603f3d011682016040523d82523d5f602084013e610dfb565b606091505b509092509050811580610c575750805115801590610c57575080806020019051810190610c559190611946565b5f811580610e4b5750826001600160a01b031684604001516001600160a01b0316145b15610e695760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610eb1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ed5919061160d565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611011578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb0830838781610f5c5773fffd8963efd1fc6a506488495d951d5263988d25610f63565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610fca573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fee9190611965565b5050600580546001600160a01b031990811690915560068054909116905561128b565b856020015160ff1660010361109a5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa15801561106f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611093919061160d565b92506111f3565b856020015160ff166002036110e1578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401611054565b856020015160ff166003036111da575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611131573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611155919061199d565b50915091505f808461117a57826001600160701b0316846001600160701b031661118f565b836001600160701b0316836001600160701b03165b90925090505f6111a1896103e56119e9565b9050806111b0846103e86119e9565b6111ba9190611590565b6111c483836119e9565b6111ce9190611a00565b975050505050506111f3565b60405163c4c321d160e01b815260040160405180910390fd5b61120185875f015186610b90565b5f808261120f57845f611212565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015611272575f80fd5b505af1158015611284573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112f7919061160d565b61130191906115cb565b9695505050505050565b6001600160a01b038116811461131f575f80fd5b50565b5f8083601f840112611332575f80fd5b50813567ffffffffffffffff811115611349575f80fd5b602083019150836020828501011115611360575f80fd5b9250929050565b5f805f805f8060a0878903121561137c575f80fd5b86356113878161130b565b9550602087013594506040870135935060608701356113a58161130b565b9250608087013567ffffffffffffffff8111156113c0575f80fd5b6113cc89828a01611322565b979a9699509497509295939492505050565b5f805f604084860312156113f0575f80fd5b83359250602084013567ffffffffffffffff81111561140d575f80fd5b61141986828701611322565b9497909650939450505050565b5f8060408385031215611437575f80fd5b82356114428161130b565b946020939093013593505050565b803560ff81168114611460575f80fd5b919050565b5f805f805f805f8060e0898b03121561147c575f80fd5b61148589611450565b975060208901356114958161130b565b965060408901356114a58161130b565b955060608901356114b58161130b565b94506080890135935060a089013567ffffffffffffffff808211156114d8575f80fd5b818b0191508b601f8301126114eb575f80fd5b8135818111156114f9575f80fd5b8c602060608302850101111561150d575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f805f8060608587031215611540575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611564575f80fd5b61157087828801611322565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156115a3576115a361157c565b92915050565b5f602082840312156115b9575f80fd5b81516115c48161130b565b9392505050565b818103818111156115a3576115a361157c565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611602575f80fd5b81356115c48161130b565b5f6020828403121561161d575f80fd5b5051919050565b5f60a0820160018060a01b03808a1684526020818a1660208601526040828a1660408701526060838a16606088015260a060808801528488865260c0880190508995505f5b898110156116b557863561167c8161130b565b8616825260ff61168d888701611450565b16858301528387013561169f8161130b565b8616828501529582019590820190600101611669565b509d9c50505050505050505050505050565b5f5b838110156116e15781810151838201526020016116c9565b50505f910152565b5f81518084526117008160208601602086016116c7565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61173a60608301846116e9565b95945050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611775908301856116e9565b905061ffff831660808301529695505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156117c2576117c261178b565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156117f1576117f161178b565b604052919050565b5f805f805f60a0868803121561180d575f80fd5b85356118188161130b565b94506020868101356118298161130b565b945060408781013561183a8161130b565b945060608881013561184b8161130b565b9450608089013567ffffffffffffffff80821115611867575f80fd5b818b0191508b601f83011261187a575f80fd5b81358181111561188c5761188c61178b565b61189a868260051b016117c8565b8181528681019250606090910283018601908d8211156118b8575f80fd5b928601925b818410156119175784848f0312156118d3575f80fd5b6118db61179f565b84356118e68161130b565b81526118f3858901611450565b88820152868501356119048161130b565b81880152835292840192918601916118bd565b809750505050505050509295509295909350565b5f825161193c8184602087016116c7565b9190910192915050565b5f60208284031215611956575f80fd5b815180151581146115c4575f80fd5b5f8060408385031215611976575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611460575f80fd5b5f805f606084860312156119af575f80fd5b6119b884611987565b92506119c660208501611987565b9150604084015163ffffffff811681146119de575f80fd5b809150509250925092565b80820281158282048414176115a3576115a361157c565b5f82611a1a57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a75e360dc5225931adfb552bc825739d5d25b24b7ce49ae31758bf7bdd14456164736f6c63430008180033"
