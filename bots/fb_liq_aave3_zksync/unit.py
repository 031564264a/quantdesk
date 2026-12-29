"""fb_liq_aave3_zksync：zkSync Era の Aave v3（Pool 0x78e30497a3c7527d953c6b1e3541b021a98ac43c）の清算を、本番で送るのと同じ取引の
eth_call で試算する paper の単位（bots/fb_liq_aave3_linea の写し。契約には PancakeSwap v3 のコールバックだけ足した）。

作り手：builder（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手：0xec06c27b382807acfbfe58652eadb74008c15169（送り主 0x907663aa4644f8a631ee94d75e20cb6c2778206f、関数 0xbff9fc49）。
  12-05 00:00〜12:00 JST の 13 件のうち 10 件を取った（notes/earners/2026-12-23-zksync-single-liquidator-0xec06c27b.md）。
証拠の取引 0xd1e36100c7730d22b4d810a6754e9bc33b4058d46d728542dd751a3b52c92e63（ブロック 73233186）：
  1,629.10 USDC を返済 → 1.27791 WETH → SyncSwap（0x80115c70）で USDC.e → PancakeSwap v3（0x3aef05a8、0.01%）で USDC に替えて返す。残り +196.94 USDC.e。
1 つ前のブロックでの再現は +196.02 USDC（ガスの前）。11 件の数字は notes/fb/2026-12-23-1745-fb_liq_aave3_zksync.md。
**誰にも先を越されなければの額。割れてから 1〜3 ブロックで取られており、勝率は入っていない。**
この市場は新しい借入がほぼ止まっていて、残りの借金は 約 57,356 ドル・386 人（12-23 17:29）。5 ドル以上の 68 人を SEED_HEX に入れた。

やること（1 回 = 30 秒ごと）：
  1. getReservesList()・オラクル・aToken／借入トークンを読む。
  2. Borrow・Repay・LiquidationCall のログで新しい借り手を足す。
  3. 借り手を getUserAccountData で読む。
  4. AaveForkLiquidator.liquidate(...) を eth_call で試算する：Pool 自身の flashLoanSimple → liquidationCall → 売る → 返す。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents は割れたままで試算がプラスの間、30 秒おきに 10 回まで）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数える。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_zksync"
CHAIN = "zksync"
RELAY = "http://127.0.0.1:8545/paper/zksync"

# ---------- 市場ごとの設定（番地は 12-23 に eth_getCode・getReservesList・getPool で確かめた） ----------
POOL = "0x78e30497a3c7527d953c6b1e3541b021a98ac43c"       # Aave v3（zkSync Era）の Pool
EARNERS = ("0xec06c27b382807acfbfe58652eadb74008c15169",)   # LiquidationCall の liquidator に出る番地（送り主 0x907663aa4644f8a631ee94d75e20cb6c2778206f）
EVIDENCE_TX = "0xd1e36100c7730d22b4d810a6754e9bc33b4058d46d728542dd751a3b52c92e63"
WNATIVE = "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91"    # WETH
USDC = "0x1d17cbcf0d6d143135ae902365d2e5e2a16538d4"       # USDC（借金のほとんど）
USDCE = "0x3355df6d4c9c3035724fd0e3914de96a5a83aaf4"      # USDC.e（借りられないが、売り場の中継に使う）
USDT = "0x493257fd37edb34451f62edf8d2a0c418852ba4c"       # USDT
EVIDENCE_ASSETS = (WNATIVE, USDC)                         # 相手の例の担保・借入
SEED_USERS = ()
AAVE = "0x0000000000000000000000000000000000000000"       # 別の Aave の Pool は使わない（清算するプール自身から借りる。src 2）
SRCS = (2,)                                               # 2 = 清算するプール自身の flashLoanSimple（手数料 0.05%。FLASHLOAN_PREMIUM_TOTAL = 5）
EVIDENCE_POOLS = ("0x3aef05a8e7d7a83f5527eded214e0b24a87d0991",)       # 相手が使う PancakeSwap v3 の USDC/USDC.e（0.01%）
EVIDENCE_V2_POOLS = ("0x80115c708e12edd42e504c1cd52aea96c547c05c",)   # SyncSwap の Classic の WETH/USDC.e（種類 4）
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # 使わない（src 0）
VAULT = ZERO                                              # 使わない（src 1）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, USDCE, USDT)                       # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xF9cda624FBC7e059355ce98a31693d299FaCd963"  # zkSync Era の Multicall3（ほかのチェーンと番地が違う）
V3_FACTORIES = ("0x8fda5a7a8dca67bbcdd10f02fa0649a937215422",    # Uniswap v3（zkSync Era）
                "0x1bb72e0cbbea93c08f535fc7856e0338d7f7a8ab")    # PancakeSwap v3（コールバックの名前だけ違う）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
CL_FACTORY = ZERO                                         # 使わない（getPool(a,b,int24) の取引所は無い）
SYNC_FACTORY = "0xf2dad89f2788a8cd54625c60b55cd3d2d0aca7cb"  # SyncSwap の Classic の工場
CL_TICKS = ()
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 10          # ネイティブ（ETH）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # zkSync は L1 の分がガスの量に入っている（受領書に別の欄が無い）
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 12_000_000        # さかのぼる上限（1 ブロック 約 1〜3 秒として 約 5 か月〜1 年）

SIM_GAS = 8_000_000          # 試算のガス上限（12-23 の再現：200 万では足りないことがあり、300 万で通った。zkSync は EVM の契約が重い）
DRY_ADDR = "0x00000000000000000000000000000000000fb2f3"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 2000
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 8
# 返済額（借入に対する割合）。12-05 の再現では全額がいちばん良い件が多い（SyncSwap の WETH/USDC.e が深い）
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80), (1, 160))
REFINE = ((3, 2), (3, 4))  # いちばん良い大きさの前後
PROBE = (1, 20)            # 道を比べるときの大きさ
PROBE2 = (1, 160)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手（12-23 17:29 に公開ノードで Borrow のログを全部読み、5 ドル以上借りている 68 人。頭の 0x は省く）。
# 読めた人の借金の合計 57,356 ドルが、借入トークンの総量 57,355 ドルと合う＝見落としは無い。この範囲はさかのぼらない
SEED_FROM, SEED_TO = 44_493_940, 73_493_939
SEED_HEX = """
2a7051d7cbbef7b6889f8e14774020b1653b94c1 c4231b946dc85081c48962286f1f7935c5e1e3dc 32bf3a08bfa95d8369a0ca058542494839212b03 59c0736d22b4a4655a1de892c0cdccacc606717f
61300de79422a18b69fd3afe4238ec5aa1df0635 8f7a5643825ef608912d9358681c5cb7649b949c 24dd77251420a5d9da635bac6983701a4edc2ca8 eb64fb4718c7828b0f3340e6b760115566f6bd77
3e23a5fa6b451cf4b61e5a158d74665d1ca945d2 43543ddfee4cc6e48bc4904be779c8e958e01ff9 d0367db73592bf40c756ba694edc931e21fcae9e 05c6d5245973ae46aca3da2735dcac51fb473ed4
65ad65f72b10b0a2cab4e499f23e23d4e6d61bf4 0a4b2413fc8f172633d8b146d0f3423049d84528 6458559c5489f3b9274de69294b8c1abdda867cc 71064558f9ef0a0fe2006851f79ea7892e42bfc4
37b8d0d1e0f44be9bad43198d5e0d9e210a4091b f4328a8c6653cf5d13589b7ca5f4e24c98fff016 5c4893f263aef47a148346ec42d1ecae148c1fb3 07beb629e0fbb1358e0fab4bde9cd9c4b1082e4a
05902daf519b17bc66d3c25bf3da6f3ee45e1b45 012f5089891d89bd69fcadd8f49ff2e240f2a692 b77cc5aed4c49a7bcf4a30607784ee92e14838f0 bee69512353f6978e317cacde4d055b4a6ecfe50
a088dad2be3f275cddd576822132293933a3a243 ad7041f68b76504c56c163340244fe9a7633b13c a7c88a2099b262f4debd286d6e436bc85b398c1a 5bbec5e89c586df6ca902803e78c766ea172276f
dfe447d24d29a6795133925637d64404202bb801 749b3c6ea0b8a351a7e04d5a10905f33b0bfe0e6 43d16cbc8d980e20f8b66bf14a0489414e2304e4 ef82e124ee63141dde3d958ae68b3f05bb1cf9e8
dfdcd460d3b3254a460376ab94e86518e2ba5e4b b38c7e2b4ba3cdc4eaea863cbb01470353c5ea16 5b30bf785ed70a52e01981696246f3a6bb94b3c2 e37885b5e1187f7f618407fb0c14a3383998348e
e01f660b304be815627628c38c2dcdf37f68245e 589ac59f95ed14b5c7d7ea63faba9e2de742ab06 ed05f1852fec92e7d980a1ed1784b4c8604bb35a e746db07d2b4babf5f2051d40987b7278414192f
9c1f9554509d869f477131c14c583f5cea3e4eb2 e2bda7f66bbf50897e719e0295c27ba8a620d194 6b7c829f2e40cdd45feefc159d197c7c7340bb78 871cce23f3d1fc492e4ec754ba8439259a6f0541
a0265ed27561b25c0e7ad3ed1fed74c2ee5f8cdf a8778bb7b7427eb1794a2cd81910b3c2e097527f d9d7c2838034ce05e2cd036c3a71362bf5f06459 23efc4f3d0e81176628e91a62741dd752627347d
35f1b04674d83f3e8b01a93685a0f851c8a571e0 2e184742dad3ab06fab11f36fe68cbbc244433e2 5803879dc2871ff5b079bb4c41601c8789ca4f8c 95474f0e5e85eb325cffb7a92577d31bdf815507
71b9565fd3bd27ac8e0e5a1bfa1ab77e62c31a8d 64644ff31967852399526e29891af78c9c64be8b daf7dde1523cd40ae31e65c35105ac8898b5f955 6e47e0327bb30caf9905162828a7c3ab0d68678c
c91fc9dd7f1bb6ec429eddb577b9ace6236b2147 11d06a5cbb08488d683734c8401c6a83ced63e5c 0fbb3674c75914fd3e3838bee4e63f8659f943ed 844afc92715fc04d0dc920b0ca2f31b9963af6aa
c1982abf2e1180f69ea4baa9fe7df1b4aa802bf7 61ef99fa681855de76cc3a4759f330298297e144 66476491016e7cc5e6a8bdf26213d8857168e197 145e305a6e8979cbefcb75993f7ae5270856c1d2
c947a5aa5b91a0a9952e9e1e492f619e80610000 233678715ab644073512c513d00a0f0b922c2074 e0d7e4f281a8b64d761dd43abfd75bc9bb8694e0 1ad797ba7fcc3db36520bc46cd69638cebb1d557
"""
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 25         # 売り場の値段が戻った瞬間に利益が出るので、次の回にはもう一度試す
GAS_FALLBACK = 3_000_000    # 見積もりが読めないときの値（上の再現から。相手は 54 万〜115 万）

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW_V3 = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_BORROW_V2 = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint16)").hex()
T_REPAY_V2 = "0x" + kec(b"Repay(address,address,address,uint256)").hex()          # topics[2] = 借り手
T_REPAY_V3 = "0x" + kec(b"Repay(address,address,address,uint256,bool)").hex()     # topics[2] = 借り手
USER_TOPICS = (T_BORROW_V3, T_BORROW_V2, T_REPAY_V2, T_REPAY_V3)                   # どれも topics[2] が借り手
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_PROVIDER_V3 = sel("ADDRESSES_PROVIDER()")
S_PROVIDER_V2 = sel("getAddressesProvider()")
S_ORACLE = sel("getPriceOracle()")
S_UNIT = sel("BASE_CURRENCY_UNIT()")
S_RDATA = sel("getReserveData(address)")
S_USERCONF = sel("getUserConfiguration(address)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_PRICE = sel("getAssetPrice(address)")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_PAIR = sel("getPair(address,address)")
S_SYNCPOOL, S_RESERVES2 = sel("getPool(address,address)"), sel("getReserves()")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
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


# ---------- 12-25：1 回の読み取りと試算を同じブロックに固定し、待ちを残り時間までにする（notes/fb/2026-12-25-mantle-agni-feedback.md の直しの写し） ----------
PIN = {"block": None, "until": None, "read": set(), "lost": 0}      # 1 回の間だけ：読むブロック・待ってよい時刻・健全度を読めた借り手
NO_STATE = ("no available upstreams", "header not found", "missing trie", "state not available", "state is not available", "unknown block", "block not found",
            "historical state", "latest consensus block", "beyond current head", "greater than latest", "after last accepted", "unfinalized",
            "block does not exist", "could not find block", "block is out of range", "future block")      # 固定したブロックをまだ（もう）持っていないノードの返事
PIN_GRACE_SEC = 24           # STEP_BUDGET_SEC を過ぎても待つのはここまで（試算の 14 秒と、重い回の読み取りの分）


def rpc(method, params, timeout=20):
    if PIN["until"] is not None:
        left = PIN["until"] - time.time()
        if left <= 0.2:
            raise requests.exceptions.ReadTimeout("timed out: この回の持ち時間が終わった")
        timeout = min(timeout, left)
    if PIN["block"] and method in ("eth_call", "eth_estimateGas") and len(params) > 1 and params[1] == "latest":
        for again in (0, 1):
            try:
                return _rpc_send(method, [params[0], PIN["block"], *params[2:]], timeout)
            except RpcError as e:
                if not any(x in str(e).lower() for x in NO_STATE):
                    raise
                if not again:
                    time.sleep(0.3)
        PIN["block"], PIN["lost"] = None, PIN["lost"] + 1      # そのブロックの状態を持つノードが無い → この回の残りは今までどおり最新で読む
    return _rpc_send(method, params, timeout)


def _rpc_send(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx.update({"from": frm, "gas": hex(SIM_GAS)})
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def _mc_part(part, block):
    try:
        return list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block))[0])
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m or ("reverted" in m and e.data in ("", "0x"))):
            # 重すぎたら半分に割る。12-23：zkSync の提供元は、ガス切れを「execution reverted・data 0x」とだけ返す（tryAggregate(false) は中の失敗では取り消しにならない）
            h = len(part) // 2
            return _mc_part(part[:h], block) + _mc_part(part[h:], block)
        raise


def multicall(calls, block="latest"):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]], block)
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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3、aave は slot 7）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT),
                                                      slot(7): word(AAVE)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, coll, debt, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, coll, debt, user, amount, [tuple(h) for h in route], min_profit])


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd, exclude=None):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] != exclude]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: val(p, "debt"))
    c = max(colls, key=lambda p: val(p, "coll"))
    return {"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"],
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)}


def base_and_native(prices, unit):
    """(基準通貨のドル, ネイティブのドル)。基準がドルかネイティブかは、ステーブルの価格で見分ける。分からなければ 0。"""
    base = 0.0
    for s in STABLES:
        p = prices.get(s.lower(), 0) / unit
        if p > 0:
            base = 1.0 if 0.9 < p < 1.1 else 1.0 / p
            break
    if base == 0.0 and unit == 10 ** 8:
        base = 1.0           # Aave v3 型の既定（ドル建て・8 桁）
    native = prices.get(WNATIVE.lower(), 0) / unit * base
    if native <= 0:
        native = NATIVE_USD_FALLBACK
    if not (NATIVE_MIN_USD < native < 100000):
        native = 0.0
    if not (0 < base < 100000):
        base = 0.0
    return base, native


# ---------- プール探し ----------

def load_venues(state, now):
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。
    → {"factories"（集中流動性）, "factories_v2"（v2 型）, "fees", "pools": {"a|b": [[pool, 種類]]}}
    読めなかったプールは飛ばす（何も読めなければルートは見つからず sim_revert_route になる）。"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 4) for p in EVIDENCE_V2_POOLS]
    calls = []
    for p, _ in known:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, facs2, fees, pools = [], [], list(V3_FEES), {}
    for i, (p, kind) in enumerate(known):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append([p, kind])
        fac = word_addr(rf[:32]) if okf and len(rf) >= 32 else ZERO
        bucket = facs if kind == 0 else facs2
        if fac != ZERO and fac not in bucket:
            bucket.append(fac)
        if kind == 0 and oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "factories_v2": facs2[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
    if pools:                 # 何も読めなかったときは覚えない（次の回に読み直す）
        state["venues"] = v
    return v


def pair_key(a, b):
    return "|".join(sorted((a.lower(), b.lower())))


def pool_queries(a, b, venues=None):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in tuple(V3_FACTORIES) + tuple((venues or {}).get("factories", ())):
        for f in (venues or {}).get("fees", V3_FEES):
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for t in CL_TICKS:
        out.append((CL_FACTORY, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    out.append((SYNC_FACTORY, S_SYNCPOOL + ab, 4))
    for fac in tuple(V2_FACTORIES) + tuple((venues or {}).get("factories_v2", ())):
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p, kind in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, kind))
    qs = pool_queries(a, b, venues)
    res = multicall([(f, d) for f, d, _ in qs]) if qs else []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    if len(out) > 1:
        # SyncSwap の通貨は共通の Vault にあるので、プールの残高でなく getReserves() で深さを見る
        bal = multicall([(p, S_RESERVES2) if k == 4 else (b, S_BALANCE + addr_word(p)) for p, k in out])
        at = [int(k == 4 and b.lower() > a.lower()) for _, k in out]
        depth = [word_int(r, i) if ok and len(r) >= 32 * (i + 1) else 0 for (ok, r), i in zip(bal, at)]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_routes(coll, debt, venues=None):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt, venues)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid, venues)
        second = direct_pools(mid, debt, venues) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
    if coll.lower() != WNATIVE and debt.lower() not in (WNATIVE, USDC):      # 相手と同じ 3 段（wstETH など → WETH → USDC → USDT）
        a1, a2, a3 = direct_pools(coll, WNATIVE, venues), direct_pools(WNATIVE, USDC, venues), direct_pools(USDC, debt, venues)
        if a1 and a2 and a3:
            routes.insert(0, [[*a1[0], WNATIVE], [*a2[0], USDC], [*a3[0], debt]])
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    same = coll.lower() == debt.lower()      # 同じ資産なら換金なし（プールを読まない）
    r = find_routes(coll, debt, None if same else load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def reserve_tokens(ret):
    """getReserveData の戻り値 → (aToken, stableDebt, variableDebt)。v3 は 8 番目の語が id（小さい数）、v2 は aToken。"""
    if len(ret) < 32 * 11:
        return None
    i = 8 if word_int(ret, 7) < 2 ** 16 else 7
    return word_addr(ret[32 * i:32 * i + 32]), word_addr(ret[32 * (i + 1):32 * (i + 2)]), word_addr(ret[32 * (i + 2):32 * (i + 3)])


def reserve_use(ret):
    """getReserveData の戻り値 → {"id": 資産の番号, "off": 担保として清算できない資産か}。
    12-23 13:00 paper-judge：v2 は清算の線（設定の 16〜31 ビット）が 0 の資産を担保に選ぶと Error 43 で必ず取り消される（Polygon の USDT）。
    v3 は eMode だけの担保があるので、線では決めず、借り手の設定だけで見る。"""
    if word_int(ret, 7) < 2 ** 16:
        return {"id": word_int(ret, 7), "off": False}
    return {"id": word_int(ret, 11) if len(ret) >= 32 * 12 else None, "off": (word_int(ret, 0) >> 16) & 0xFFFF == 0}


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    rs = state.get("reserves")      # 12-23 15:00 paper-judge：前の版が覚えた一覧（担保に使えるかの印 off が無い）は読み直す（P171）
    if rs and now - state.get("market_t", 0) < MARKET_TTL and all("off" in r for r in rs.values()):
        return
    try:
        assets = [a.lower() for a in decode(["address[]"], call(POOL, S_RESERVES))[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    head = multicall([(POOL, S_PROVIDER_V3), (POOL, S_PROVIDER_V2)])
    prov = next((word_addr(r[:32]) for ok, r in head if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO), None)
    if not assets or not prov:
        raise ValueError("market_config_bad")
    try:
        oracle = word_addr(call(prov, S_ORACLE)[:32])
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(oracle, S_UNIT)] + [(POOL, S_RDATA + addr_word(a)) for a in assets] + [(a, S_DECIMALS) for a in assets])
    unit_ok = res[0][0] and len(res[0][1]) >= 32 and word_int(res[0][1]) > 0
    unit = word_int(res[0][1]) if unit_ok else 10 ** 18
    n = len(assets)
    reserves = {}
    for i, a in enumerate(assets):
        okr, rr = res[1 + i]
        okd, rd = res[1 + n + i]
        toks = reserve_tokens(rr) if okr else None
        if not toks or not okd or len(rd) < 32 or toks[0] == ZERO:
            continue
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd), **reserve_use(rr)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "unit_src": "oracle" if unit_ok else "default", "market_t": now})


def fix_unit(state, prices):
    """オラクルに BASE_CURRENCY_UNIT() が無く（目盛りを 18 桁と仮に置いた）、ステーブルの価格が 8 桁の 1 ドル前後なら、
    目盛りを 8 桁（ドル建て）に直す。ネイティブ建て（18 桁）なら、ステーブルの価格は 1e8 よりずっと大きいので当たらない。"""
    if state.get("unit_src") != "default":
        return
    for s in STABLES:
        if 5 * 10 ** 7 < prices.get(s.lower(), 0) < 2 * 10 ** 8:
            state["unit"], state["unit_src"] = 10 ** 8, "guess_usd8"
            return


def read_prices(state, block="latest"):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra], block)
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets + extra, res)}


def get_logs(frm, to):
    """topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。"""
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL}], 30) or []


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


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（seed の to まで）はさかのぼらない。"""
    n = kec(f"{SEED_FROM}|{SEED_TO}|{SEED_HEX}".encode()).hex()[:16]      # 12-27：中身で見分ける（前は文字数で、同じ長さの入れ替えを見逃した）
    if state.get("seed_n") == n:
        return
    for u in SEED_HEX.split():
        known.setdefault("0x" + u, 0)
    if 0 < SEED_FROM <= state["back_floor"] <= SEED_TO:
        state["back_floor"] = SEED_TO
    state["seed_n"] = n


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
    apply_seed(state, known)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)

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
        fresh += liqs
        state["fwd"] = to + 1
    back_t = time.time()
    for _ in range(BACK_CHUNKS):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def read_accounts(state, bs):
    """getUserAccountData → {addr: (借金（ドル・8 桁の目盛りで割った値）, hf)}。借金が無い人は None。"""
    out = {}
    for b, (ok, ret) in zip(bs, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            out[b] = (debt / state["unit"], hf / 1e18) if debt > 0 else None
    return out


def _read(got):
    """この回に健全度を読めた借り手を覚える（読めなかった人の古い値を、今の値として使わないため）。"""
    PIN["read"].update(got)
    return got


def unhealthy(state, res):
    """healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    全員は順に少しずつ読み、割れそうな人（hot）だけを毎回読む（借り手が多いので、全員を毎回は読めない）。"""
    known, seen = state.setdefault("borrowers", {}), state.setdefault("acct", {})
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    n = SWEEP_CHUNKS * MC_CHUNK
    todo = [b for b in known if b not in seen][:n]              # まだ読んでいない人が先
    if len(todo) < n and seen:
        ks, at = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[at:at + n - len(todo)]
        state["sweep_at"] = at + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v and v[0] >= HOT_MIN_USD and v[1] < HOT_HF), key=lambda b: seen[b][1])[:HOT_N]
    try:
        seen.update(_read(read_accounts(state, list(dict.fromkeys(hot + todo)))))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        seen.update(_read(read_accounts(state, hot[:MC_CHUNK])))       # 重いときも、いちばん割れそうな人だけは読む
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near]})
    fresh = PIN["read"]             # この回に読めた人だけ（読めなかった人の古い健全度は使わない）
    return sorted(((b, v[0], int(v[1] * 1e18)) for b, v in live.items() if b in fresh and 0 < v[1] < 1), key=lambda x: -x[1])


def positions_of(state, user, block="latest"):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    calls.append((POOL, S_USERCONF + addr_word(user)))
    res = multicall(calls, block)
    okc, conf = res[-1] if len(res) == len(calls) else (False, b"")
    conf = word_int(conf) if okc and len(conf) >= 32 else None      # 読めなければ今までどおり（残高だけで決める）
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
        if k == "a" and (rs[a].get("off") or (conf is not None and rs[a].get("id") is not None and not conf >> (2 * rs[a]["id"] + 1) & 1)):
            v = 0           # 担保として使われていない預け入れは清算できない（Error 43）
        p["coll" if k == "a" else "debt"] += v
    return [p for p in pos.values() if p["coll"] or p["debt"]]


def simulate(state, user, pair, now, deadline, reverts, block="latest"):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = dry_override()

    def attempt(route, num, den):
        amount = pair["amount"] * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        data = liq_data(SRCS[0], pair["coll"], pair["debt"], user, amount, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, block=block))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"src": SRCS[0], "route": route, "amount": amount, "profit": profit, "data": data}

    # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（全部の組を試すと時間が足りない）
    got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
    if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
        got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
    for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
        got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    for num, den in REFINE:
        g = attempt(top["route"], num * top["amount"], den * pair["amount"]) if num * top["amount"] <= den * pair["amount"] else None
        got += [g] if g else []
    return max(got, key=lambda g: g["profit"])


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """担保がいちばん大きい資産と 2 番目の担保の両方で試し、利益の大きい方を選ぶ（12-05 の 0x67ca4970… は 2 番目の WETH の方が売り場が深かった）。→ (pair, best)"""
    pair = pick_pair(positions, prices, state["unit"], base_usd)
    best = simulate(state, user, pair, now, deadline, reverts)
    alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"])
    if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"]:
        b2 = simulate(state, user, alt, now, deadline, reverts)
        if b2 and (best is None or b2["profit"] > best["profit"]):      # 借入の通貨は同じなので、そのまま比べられる
            return alt, b2
    return pair, best


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


OUR_SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"    # うちの送信者（公開の番地）。清算の取引の from がこれなら、本当に着地して勝った


def ours(tx):
    """その清算はうちの取引か（from がうちの送信者）。読めなければ None（12-27：前は False で、ほかの人に負けたと数えていた）。"""
    try:
        return rpc("eth_getTransactionByHash", [tx])["from"].lower() == OUR_SENDER
    except Exception:  # noqa: BLE001
        return None


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人・送信者を読めなかった清算）。
    sim_first は、清算より前のブロックで試算がプラスだった数。先に試算できただけでは勝ちと数えない（12-25 まではこれを won_race と数えていた）。
    12-27：試算の記録が無くても、知っていた人なら送信者を調べる（自分の着地も、ログが届く前に「直った」と読めて記録が閉じている）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0, "sim_first": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    others = state.setdefault("others", [])      # うちの取引ではないと確かめた清算の契約（同じ相手は 1 回だけ調べる）
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        simmed = bool(ep and lq["block"] > ep["block"])
        race["sim_first"] += simmed
        out = "unknown"
        if simmed or lq["user"] in known_before:
            mine = lq["liquidator"] not in others and ours(lq["tx"])
            if mine is False and lq["liquidator"] not in others:
                others.append(lq["liquidator"])
            out = {True: "won_race", False: "lost_race"}.get(mine, "unknown")
        if out == "lost_race":
            fail(res, "race_lost")
        race[out] += 1
        if simmed:
            state["races"] = ((state.get("races") or []) + [{"user": lq["user"], "out": out, "our_block": ep["block"], "their_block": lq["block"],
                                                            "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]}])[-10:]
            eps.pop(lq["user"], None)
    del others[:-200]
    state.pop("won", None)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。12-25：前は同じ機会に 1 回だけだった。送る係は 1 本送ると、同じチェーンの結果待ちと 60 秒の間隔で
    残りの依頼を捨てるので、同時に割れた 2 人目からは二度と送られなかった（一時的な読み取りの失敗で捨てられた依頼も同じ）。
    割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで出し直す。送る直前の試算・閉じ込めの確認・間隔・金額の上限は送る係が今までどおり守る。"""
    asked = state.setdefault("asked", {})
    for u in [u for u in asked if u not in eps]:      # 終わった機会（と、初めて見る機会）は数え直す
        asked.pop(u)
    t, n = asked.get(user, (0, 0))
    if n >= ASK_MAX or now - t < ASK_GAP:
        return False
    asked[user] = [int(now), n + 1]
    return True


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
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
    bad = unhealthy(state, res)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad}
    gone = PIN["read"] | (set(eps) - set(state.get("borrowers", {})))      # 読めて健全だった人だけ「終わった機会」とする（読めなかっただけの人を消すと、同じ利益を 2 回数える）
    for b in [b for b in eps if b not in bad_set and b in gone]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad:
        prices = read_prices(state)
        fix_unit(state, prices)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    asked = state.get("asked", {})
    tried = state["tried"] = {b: t for b, t in state.get("tried", {}).items() if b in bad_set}      # 12-27：最後に試算した時刻（割れていない人は忘れる）
    # まだ頼んでも試してもいない人・それから長い人が先（同じなら借入の大きい順のまま）。12-27：前は頼んだ時刻だけで並べ、試算が通らない上位 4 人が毎回枠を埋めた。
    # 借入 × 健全度（担保のおよその額）が HOT_MIN_USD に足りない小口と不良債権は後ろ
    todo = sorted((x for x in bad if x[0] not in skip), key=lambda x: (x[1] * x[2] / 1e18 < HOT_MIN_USD, max(asked.get(x[0], [0])[0], tried.get(x[0], 0))))[:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価 0 は読み違い（費用 0 と数えない）
            fail(res, "price_unreliable", "基準通貨・ネイティブの価格かガス単価が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user], tried[user] = t0 + SKIP_FAIL_SEC, int(t0)      # 12-27：割れているのに組が無い＝値段か残高の欠測。順番だけ後ろへ（前は 6 時間休んでいた）
            continue
        if pair["debt_usd"] < MIN_DEBT_USD:
            if any(prices.get(p["asset"], 0) <= 0 for p in positions):      # 12-27：値段の読めない建玉があるうちは、塵と決めない
                fail(res, "price_unreliable")
                skip[user], tried[user] = t0 + SKIP_FAIL_SEC, int(t0)
                continue
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            pair, best = best_of(state, user, positions, prices, base_usd, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        if best or any(not k.startswith("rpc_") for k, _ in reverts):      # 12-27：通信の失敗・時間切れだけなら「試した」に数えない
            tried[user] = int(t0)
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
        if best is None and not reverts:      # 12-27：1 つも試せないまま時間切れ → 取り消しと数えず、休ませない（次の回が先に見る）
            res["budget_cut"] = 1
            c["result"] = "budget_cut"
            cands.append(c)
            continue
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        if ask_ok(state, eps, user, t0):
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if res.get("intents"):      # 12-25：残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
            break
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    PIN.update(block=None, until=time.time() + STEP_BUDGET_SEC + PIN_GRACE_SEC, read=set(), lost=0)
    try:
        res = _step_run(state)
        if PIN["lost"]:
            res["pin_lost"] = PIN["lost"]
        return res
    finally:
        PIN.update(block=None, until=None, read=set())


def _step_run(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# AaveForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100b1575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610156578063c5f40d4d14610168578063d8fbc83314610189578063f04f27071461019c578063fa461e3314610108578063fbfa77cf146101af575f80fd5b806316f0115b146100b55780631b11d0ff146100e557806323a69e751461010857806331f570721461011d5780637a4e4ecf14610130578063819faf7b14610143575b5f80fd5b6001546100c8906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100f86100f336600461156c565b6101c2565b60405190151581526020016100dc565b61011b6101163660046115e3565b6102ca565b005b61011b61012b366004611632565b61034a565b61011b61013e36600461167a565b6103e7565b6007546100c8906001600160a01b031681565b5f546100c8906001600160a01b031681565b61017b6101763660046116b2565b61042c565b6040519081526020016100dc565b6002546100c8906001600160a01b031681565b61011b6101aa3660046118e5565b610987565b6003546100c8906001600160a01b031681565b6001545f906001600160a01b031633148015906101ea57506007546001600160a01b03163314155b806101fe57506001600160a01b0384163014155b8061020c5750600454600114155b1561022a57604051630d84beff60e31b815260040160405180910390fd5b5f6102748761023988826119fb565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610aa292505050565b9050876001600160a01b0316816001600160a01b0316146102a857604051630d84beff60e31b815260040160405180910390fd5b6102bc88336102b7898b6119fb565b610cde565b506001979650505050505050565b6005546001600160a01b0316331415806102ed57506005546001600160a01b0316155b806102fb5750600454600114155b1561031957604051630d84beff60e31b815260040160405180910390fd5b5f8085136103275783610329565b845b600654909150610343906001600160a01b03163383610eb1565b5050505050565b6002546001600160a01b0316331415806103675750600454600114155b1561038557604051630d84beff60e31b815260040160405180910390fd5b5f6103c6848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610aa292505050565b6002549091506103e19082906001600160a01b031686610cde565b50505050565b5f546001600160a01b03163314610411576040516330cd747160e01b815260040160405180910390fd5b5f546104289083906001600160a01b031683610eb1565b5050565b5f80546001600160a01b03163314610457576040516330cd747160e01b815260040160405180910390fd5b6004541561047857604051633ef3337560e01b815260040160405180910390fd5b600383111561049a5760405163c4c321d160e01b815260040160405180910390fd5b82156104ee576001600160a01b03871684846104b7600182611a14565b8181106104c6576104c6611a27565b90506060020160400160208101906104de9190611a3b565b6001600160a01b03161415610505565b866001600160a01b0316886001600160a01b031614155b156105235760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610570573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105949190611a5d565b90505f89898988886040516020016105b0959493929190611a74565b60405160208183030381529060405290508a60ff165f0361065a576002546001600160a01b03166105f457604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610628908c908b908690600401611b5d565b5f604051808303815f87803b15801561063f575f80fd5b505af1158015610651573d5f803e3d5ffd5b50505050610854565b8a60ff1660010361078c576003546001600160a01b031661068e57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f815181106106e4576106e4611a27565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061071757610717611a27565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e90610758903090869086908990600401611b8c565b5f604051808303815f87803b15801561076f575f80fd5b505af1158015610781573d5f803e3d5ffd5b505050505050610854565b8a60ff166002036107cf576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906106289030908d908c9087905f90600401611c31565b8a60ff1660030361083b576007546001600160a01b031661080357604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906106289030908d908c9087905f90600401611c31565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610898573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108bc9190611a5d565b90508281116108cb575f6108d5565b6108d58382611a14565b9350848410156109075760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6004558015610928575f54610928908b906001600160a01b031683610eb1565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109a45750600454600114155b806109b157508351600114155b156109cf57604051630d84beff60e31b815260040160405180910390fd5b5f825f815181106109e2576109e2611a27565b6020026020010151845f815181106109fc576109fc611a27565b6020026020010151610a0e91906119fb565b90505f610a35855f81518110610a2657610a26611a27565b60200260200101518385610aa2565b9050855f81518110610a4957610a49611a27565b60200260200101516001600160a01b0316816001600160a01b031614610a8257604051630d84beff60e31b815260040160405180910390fd5b600354610a9a9082906001600160a01b031684610eb1565b505050505050565b5f805f606084806020019051810190610abb9190611c79565b6001549297509295509350909150610ade9085906001600160a01b031689610cde565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610b3d575f80fd5b505af1158015610b4f573d5f803e3d5ffd5b5050600154610b6b92508691506001600160a01b03165f610cde565b805115610c3e576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610bb8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bdc9190611a5d565b90505f5b8351811015610c3a57610c0d848281518110610bfe57610bfe611a27565b60200260200101518484610f76565b9150838181518110610c2157610c21611a27565b6020908102919091010151604001519250600101610be0565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c82573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ca69190611a5d565b905086811015610cd35760405163ba0e3cc360e01b815260048101829052602481018890526044016108fe565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d3791611d88565b5f604051808303815f865af19150503d805f8114610d70576040519150601f19603f3d011682016040523d82523d5f602084013e610d75565b606091505b5091509150811580610da35750805115801590610da3575080806020019051810190610da19190611da3565b155b15610dc157604051631fa04fcd60e11b815260040160405180910390fd5b825f03610dcf575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e269190611d88565b5f604051808303815f865af19150503d805f8114610e5f576040519150601f19603f3d011682016040523d82523d5f602084013e610e64565b606091505b509092509050811580610e935750805115801590610e93575080806020019051810190610e919190611da3565b155b1561034357604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610f0c9190611d88565b5f604051808303815f865af19150503d805f8114610f45576040519150601f19603f3d011682016040523d82523d5f602084013e610f4a565b606091505b5091509150811580610e935750805115801590610e93575080806020019051810190610e919190611da3565b5f811580610f995750826001600160a01b031684604001516001600160a01b0316145b15610fb75760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610fff573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110239190611a5d565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f0361115f578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb08308387816110aa5773fffd8963efd1fc6a506488495d951d5263988d256110b1565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611118573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061113c9190611dc2565b5050600580546001600160a01b0319908116909155600680549091169055611490565b856020015160ff166003036112ef575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156111af573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111d39190611dff565b50915091505f80846111f857826001600160701b0316846001600160701b031661120d565b836001600160701b0316836001600160701b03165b90925090505f61121f896103e5611e4b565b90508061122e846103e8611e4b565b61123891906119fb565b6112428383611e4b565b61124c9190611e62565b975061125c8a8c5f01518b610eb1565b5f808761126a57895f61126d565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b1580156112cd575f80fd5b505af11580156112df573d5f803e3d5ffd5b5050505050505050505050611490565b856020015160ff16600403611477575f865f01516001600160a01b031663fbfa77cf6040518163ffffffff1660e01b8152600401602060405180830381865afa15801561133e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113629190611e81565b905061136f868287610eb1565b8651604051631f2c13e160e31b81526001600160a01b03888116600483015291821660248201529082169063f9609f08906044016020604051808303815f875af11580156113bf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113e39190611a5d565b508651604080516001600160a01b038981166020830152309282019290925260026060820152911690637132bb7f90608001604051602081830303815290604052305f6040518463ffffffff1660e01b815260040161144493929190611e9c565b5f604051808303815f87803b15801561145b575f80fd5b505af115801561146d573d5f803e3d5ffd5b5050505050611490565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156114d8573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114fc9190611a5d565b6115069190611a14565b9695505050505050565b6001600160a01b0381168114611524575f80fd5b50565b5f8083601f840112611537575f80fd5b50813567ffffffffffffffff81111561154e575f80fd5b602083019150836020828501011115611565575f80fd5b9250929050565b5f805f805f8060a08789031215611581575f80fd5b863561158c81611510565b9550602087013594506040870135935060608701356115aa81611510565b9250608087013567ffffffffffffffff8111156115c5575f80fd5b6115d189828a01611527565b979a9699509497509295939492505050565b5f805f80606085870312156115f6575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561161a575f80fd5b61162687828801611527565b95989497509550505050565b5f805f60408486031215611644575f80fd5b83359250602084013567ffffffffffffffff811115611661575f80fd5b61166d86828701611527565b9497909650939450505050565b5f806040838503121561168b575f80fd5b823561169681611510565b946020939093013593505050565b60ff81168114611524575f80fd5b5f805f805f805f8060e0898b0312156116c9575f80fd5b88356116d4816116a4565b975060208901356116e481611510565b965060408901356116f481611510565b9550606089013561170481611510565b94506080890135935060a089013567ffffffffffffffff80821115611727575f80fd5b818b0191508b601f83011261173a575f80fd5b813581811115611748575f80fd5b8c602060608302850101111561175c575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156117b3576117b361177c565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156117e2576117e261177c565b604052919050565b5f67ffffffffffffffff8211156118035761180361177c565b5060051b60200190565b5f82601f83011261181c575f80fd5b8135602061183161182c836117ea565b6117b9565b8083825260208201915060208460051b870101935086841115611852575f80fd5b602086015b8481101561186e5780358352918301918301611857565b509695505050505050565b5f82601f830112611888575f80fd5b813567ffffffffffffffff8111156118a2576118a261177c565b6118b5601f8201601f19166020016117b9565b8181528460208386010111156118c9575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f80608085870312156118f8575f80fd5b843567ffffffffffffffff8082111561190f575f80fd5b818701915087601f830112611922575f80fd5b8135602061193261182c836117ea565b82815260059290921b8401810191818101908b841115611950575f80fd5b948201945b8386101561197757853561196881611510565b82529482019490820190611955565b9850508801359250508082111561198c575f80fd5b6119988883890161180d565b945060408701359150808211156119ad575f80fd5b6119b98883890161180d565b935060608701359150808211156119ce575f80fd5b506119db87828801611879565b91505092959194509250565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611a0e57611a0e6119e7565b92915050565b81810381811115611a0e57611a0e6119e7565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611a4b575f80fd5b8135611a5681611510565b9392505050565b5f60208284031215611a6d575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b89811015611aff578635611ac481611510565b8616825286850135611ad5816116a4565b60ff168286015286840135611ae981611510565b8616828501529582019590820190600101611ab1565b509c9b505050505050505050505050565b5f5b83811015611b2a578181015183820152602001611b12565b50505f910152565b5f8151808452611b49816020860160208601611b10565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f611b836060830184611b32565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611bd9578551851683529483019491830191600101611bbb565b505085810360408701528751808252908201935091508087015f5b83811015611c1057815185529382019390820190600101611bf4565b505050508281036060840152611c268185611b32565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611c6390830185611b32565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611c8c575f80fd5b8451611c9781611510565b80945050602080860151611caa81611510565b80945050604080870151611cbd81611510565b8094505060608088015167ffffffffffffffff811115611cdb575f80fd5b8801601f81018a13611ceb575f80fd5b8051611cf961182c826117ea565b81815260609091028201850190858101908c831115611d16575f80fd5b928601925b82841015611d775784848e031215611d31575f80fd5b611d39611790565b8451611d4481611510565b815284880151611d53816116a4565b8189015284870151611d6481611510565b8188015282529284019290860190611d1b565b999c989b5096995050505050505050565b5f8251611d99818460208701611b10565b9190910192915050565b5f60208284031215611db3575f80fd5b81518015158114611a56575f80fd5b5f8060408385031215611dd3575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611dfa575f80fd5b919050565b5f805f60608486031215611e11575f80fd5b611e1a84611de4565b9250611e2860208501611de4565b9150604084015163ffffffff81168114611e40575f80fd5b809150509250925092565b8082028115828204841417611a0e57611a0e6119e7565b5f82611e7c57634e487b7160e01b5f52601260045260245ffd5b500490565b5f60208284031215611e91575f80fd5b8151611a5681611510565b608081525f611eae6080830186611b32565b6001600160a01b03948516602084810191909152939094166040830152508083036060909101525f82520191905056fea2646970667358221220e3c1abd27ba9d06fcba390291e09c043b8af17343fd5e0bf73c9ab100abd39e064736f6c63430008180033"
