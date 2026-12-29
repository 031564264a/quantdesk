"""fb_liq_aave2_eth：Ethereum の Aave v2（LendingPool 0x7d2768dE…c7A9）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の aave2_ethereum。12-17 の 24 時間で清算 7 件・清算者 4 人・プラスの合計 176.13 ドル・最大 143.27 ドル。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  1. 契約 0x4a29b28325dd152b4712bb817e960239644886c8（関数 0x0c89e77a、送信者 0xbaf9fb7f16420b4d8047351ec3771cb8e836d193）。
     Morpho（0xbbbbbbbb…ffcb）のフラッシュローン → liquidationCall（担保 LINK 0x51491077…86ca・借入 USDC と DAI の 2 件を 1 取引で）→
     Uniswap v3（0xfad57d20…1559・0x5d4f3c6f…8c83・0x11b815ef…97f6・0xe0554a47…939f）・v4・curve で換金。純益 143.2677 ＋ 32.6036 ドル・同じブロック。
     証拠の取引 0x9f20ab4350a643105bbd34a1acb33cd534b139b0e2d077b102fb47536ee9026f（ブロック 26643829）。
     小口：0x394e7d05096af589bae2c9fada16642ee2dbedaa57c87f1e9a33d7007ef09c32（USDC 約 6.26 を返済、フラッシュ無し、
     v2 0xf15fd4dc…f737 → v3 0xe0554a47…939f、+0.1899 ドル）。notes/earners/2026-12-17-ethereum-aave2-0x4a29b283.md。
  2. 契約 0x4a00d2e63732932d00f3005c006141fe85000000（関数 0x7ff30000）。フラッシュ無し・v2 のプール 1 つで換金。+0.0653 ドル。
     証拠 0xefa0cc2aeadd0b1aac8f1df141c17898b1ee1831e4a654b38ce1921f9855eb0f。
  3. 契約 0xe08d97e151473a848c3d9ca3f323cb720472d015（関数 0x1d23a9c4）。Balancer の Vault（0xba122222…f2c8）のフラッシュローン。
     −0.6246 ドル（＝ Ethereum の小口はガス代で赤字、という見本）。証拠 0x916974543850e98e7a18b68d61100c4df7ea56bf624dbc46c56206083ef9817a。
重複なし：本番の liq_flash_l2 の ethereum は Aave v3 と Spark だけ。v2 のこのプールを「本番と同じ取引」で試算する単位は無い
  （u_liq_missed は取られた清算を数えるだけ。fb_liq_aave2_polygon は Polygon の別のプール）。
本番について：Ethereum は本番の損失上限の表でガスの上限が 0 なので、オーナーが変えるまでデプロイも送信も起きない（この単位は測るだけ）。
やること（1 回 = 30 秒ごと。相手は同じブロックで取るので、遅い分は lost_race として数字に出す）：
  1. プールの getReservesList()・オラクル（v2 は ETH 建て・18 桁）・各資産の aToken／借入トークンを読む（読めなければ market_config_bad）。
  2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
     v2 は新しい借入が少ないので、Repay（返済した人＝借りている人）も読む。
  3. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
  4. AaveForkLiquidator（live/Contract.sol、未デプロイ。fb_liq_aavefork_arb と同じ中身）の実行後バイトコードを state override で仮のアドレスに置き、
     liquidate(...) を eth_call する。＝ 借りる（Morpho → Balancer の順。v2 のプールに flashLoanSimple は無い）→ liquidationCall →
     プール直で換金（Uniswap v3・Uniswap v2）→ 返す、の全部を 1 回で試算。
     戻り値（借入の資産で数えた利益）をオラクル価格でドルにし、ガス代（見積もり × gasPrice）を引く。
  5. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。失敗は理由コード（fail_kind）で返す。
  6. 他人の清算（LiquidationCall）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
片側だけの見積もりは est_net_usd に入れない（入れるのは 4 の試算がガス後プラスだったものだけ）。
正直な限界：相手 1 は v4 と curve も通る。この契約は v3・v2 型のプールだけなので、同じ担保でも換金が足りず sim_revert_swap になる回がありうる。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave2_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x7d2768dE32b0b80b7a3454c06BdAc94A69DDc7A9"       # Aave v2 の LendingPool（markets.json の addr）
EARNER = "0x4a29b28325dd152b4712bb817e960239644886c8"
EARNER2 = "0x4a00d2e63732932d00f3005c006141fe85000000"
EARNER3 = "0xe08d97e151473a848c3d9ca3f323cb720472d015"
EARNERS = (EARNER, EARNER2, EARNER3)
EVIDENCE_TX = "0x9f20ab4350a643105bbd34a1acb33cd534b139b0e2d077b102fb47536ee9026f"
# 相手 1 が換金に使った v3・v2 のプール（ルート探しで同じプールに届くかを出す。v4・curve はこの契約が通れないので入れない）
EVIDENCE_POOLS = ("0xfad57d2039c21811c8f2b5d5b65308aa99d31559", "0xe0554a476a092703abdb3ef35c80e0d76d32939f",
                  "0x11b815efb8f581194ae79006d24e0d814b7697f6", "0x5d4f3c6fa16908609bac31ff148bd002aa6b8c83",
                  "0xf15fd4dc6a1d3c0aa8bbab46db6400f53a49f737")
SEED_USERS = ("0xd781f5509c373ee486c11c35d62873486006daf6", "0x280644ba9d81c2bfe6b6419d22476cb17d49746b",
              "0x56618ca46b82a1309f15aa3ec5dfc894756dc069")           # 相手 1 が清算した借り手
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"     # Morpho Blue（Ethereum）。flashLoan は手数料なし（src 0）。相手 1 の証拠の貸し手
VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"      # Balancer v2 の Vault（src 1）。相手 3 の証拠の貸し手
SRCS = (0, 1)                                             # 試す順（v2 のプールに flashLoanSimple は無いので src 2 は使わない）
WNATIVE = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"    # WETH（markets.json の native）
STABLES = ("0xdac17f958d2ee523a2206206994597c13d831ec7", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
           "0x6b175474e89094c44da98b954eedeac495271d0f")   # USDT・USDC・DAI（どれも相手の証拠の借入の資産）
MIDS = (WNATIVE, STABLES[1], STABLES[0], STABLES[2])
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0x1F98431c8aD98523631AE4a59f267346ea31F984",)        # Uniswap v3（種類 0。bots/cx_eth_liquidator_unwind と同じ）
V3_FEES = (100, 500, 3000, 10000)
V2_FACTORIES = ("0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f",)        # Uniswap v2（種類 3、0.3%）。12-22：前の …3EDF4B1652C8cc6d9C6f は写し間違いで、コードが無かった（eth_getCode が 0x）
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 50.0        # ネイティブ（ETH）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Ethereum は L1 そのもの（別に載せる分は無い）
LOG_CHUNK = 5000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_FLOOR = 11_362_000      # さかのぼる下限＝プールができた頃。12-24：前は約 230 日ぶんだけで、それより古い借り手を知らなかった
#   （1,140 万〜2,230 万ブロックを 2,000 ブロックずつ 29 か所読むと、いまも 5 ドル以上借りている人が 21 人・計 13,106 ドル。うち 4 人は健全度 1.1 未満）

DRY_ADDR = "0x00000000000000000000000000000000000fb2e7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
MIN_CHUNK = 500
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 4
BACK_CHUNKS = 6
BACK_BUDGET_SEC = 8       # さかのぼりは試算が終わった後に、この秒数まで
BACK_TIMEOUT = 8          # さかのぼりの 1 回の待ち（12-24 16:57：30 秒の時間切れで、割れた人を見ない時間ができていた）
UNREAD_MAX = 1500         # まだ口座を読んでいない人がこれより多い間は、さかのぼりを待つ
FRESH_PER_RUN = 600       # まだ読んでいない人を 1 回に読む数
REST_PER_RUN = 300        # 健全度が 1.1 より上の人は、1 回にこの人数ずつ順番に読む
NEAR_HF = 11 * 10 ** 17   # 健全度がこれ以下の人は毎回読む
HF_CAP = 10 ** 20
FWD_START = 7200          # 約 1 日
MAX_BORROWERS = 12000     # 借金の残る人だけを持つので、届かない見込み（前は返し終わった人も入れて 4,000 人で切っていた）
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限＝半分を超えた分はプールが切り詰める）・半分・1 割
MIN_DEBT_USD = 5.0        # これ未満の借入は塵として試算しない（相手 3 は小口で赤字。Ethereum はガス代が高い）
STEP_BUDGET_SEC = 22
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 1_200_000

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
LOG_TOPICS = list(USER_TOPICS) + [T_LIQ]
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
S_PAIR = sel("getPair(address,address)")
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


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _multicall_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]])
    return out


def _multicall_part(part):
    """まとめ読み 1 回。12-22 paper-judge：提供元のガス上限を超えると「out of gas」で回ごと落ちていた（errors 113 → 159）。
    そのときだけ半分に割ってやり直す。1 件でも足りなければ失敗として返す（fb_liq_aave2_poly_3f4a と同じ）。"""
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
    except RpcError as e:
        m = str(e).lower()
        if "out of gas" not in m and "gas required exceeds" not in m:
            raise
        if len(part) == 1:
            return [(False, b"")]
        mid = len(part) // 2
        return _multicall_part(part[:mid]) + _multicall_part(part[mid:])
    return list(decode(["(bool,bytes)[]"], ret)[0])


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
    if d[:10] == "0x08c379a0":      # Error(string)：プールの理由の番号・文を名前に残す（12-22 paper-judge。fb_liq_aavefork_arb と同じ）
        try:
            msg = decode(["string"], bytes.fromhex(d[10:]))[0]
        except Exception:  # noqa: BLE001
            msg = "?"
        return "sim_revert_protocol", "Error:" + str(msg)[:40]
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT)}}}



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


def pick_pair(positions, prices, unit, base_usd):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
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

def pool_queries(a, b):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in V3_FACTORIES:
        for f in V3_FEES:
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in V2_FACTORIES:
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b):
    """a と b の直のプール [(pool, kind)]。a の残高が多い順（深いプールから試す）。"""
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
    if len(out) > 1:
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, debt) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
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
    unit = word_int(res[0][1]) if res[0][0] and len(res[0][1]) >= 32 else 10 ** 18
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
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "market_t": now})


def read_prices(state):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra])
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets + extra, res)}


def get_logs(frm, to, topics=None, timeout=30):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL,
                                "topics": [topics or LOG_TOPICS]}], timeout) or []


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


def shrink(state, res, e, where):
    k = rpc_kind(e)
    fail(res, k, where + ":" + str(e)[:120])
    if k == "rpc_range":
        state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)


def scan(state, head, res):
    """新しい側のログを読む（借り手と、見比べに使う清算）。→ 清算の一覧"""
    known = state.setdefault("borrowers", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
    state["back_floor"] = min(BACK_FLOOR, state["back"])      # 動いている単位の記憶も、続きから下限まで読む
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(state, res, e, "logs_fwd")
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
    return fresh


def unread(state):
    hfm = state.get("hf", {})
    return [b for b in state.get("borrowers", {}) if b not in hfm]


def scan_back(state, res):
    """古い側の Borrow のログから借り手を足す。清算の判断が終わった後に、余った時間だけ読む。"""
    known, t0 = state["borrowers"], time.time()
    for _ in range(BACK_CHUNKS):
        to = state["back"] - 1
        chunk = max(MIN_CHUNK, min(state.get("chunk", LOG_CHUNK), state.get("back_chunk", LOG_CHUNK)))
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm or time.time() - t0 > BACK_BUDGET_SEC:
            break
        if len(unread(state)) > UNREAD_MAX:
            res["back_wait"] = 1
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to, [T_BORROW_V2, T_BORROW_V3], BACK_TIMEOUT))      # 返しただけの人は、その前に必ず借りている
        except Exception as e:  # noqa: BLE001
            shrink(state, res, e, "logs_back")
            state["back_chunk"] = max(MIN_CHUNK, chunk // 2)      # 読めなかった所は飛ばさず、狭い幅で次の回に
            break
        state["back_chunk"] = min(LOG_CHUNK, chunk * 5 // 4)
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])


def unhealthy(state):
    """getUserAccountData で healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    12-24：前は 4,000 人を毎回全員読んでいた。いまは、健全度 1.1 以下は毎回・まだ読んでいない人は先に・残りは順番に読み、
    借金の無い人と塵（MIN_DEBT_USD の半分未満）は一覧から外す（また借りれば新しい側のログで戻る）。"""
    known, hfm = state.setdefault("borrowers", {}), state.setdefault("hf", {})      # hf：借り手 → [借入の合計, 健全度]
    now, skip, bu, unit = time.time(), state.get("skip", {}), state.get("base_usd") or 0.0, state.get("unit") or 1
    least = max(1, int(unit * MIN_DEBT_USD * 0.5 / bu)) if bu > 0 else 1
    near = [b for b, v in hfm.items() if v[1] <= NEAR_HF and skip.get(b, 0) <= now]
    near_set = set(near)
    rest = [b for b in hfm if b not in near_set and skip.get(b, 0) <= now]
    cur = state.get("rest_cur", 0)
    if cur >= len(rest):
        cur = 0
    part, fresh = rest[cur:cur + REST_PER_RUN], unread(state)[:FRESH_PER_RUN]
    state["rest_cur"] = cur + len(part)
    seeds = {u.lower() for u in SEED_USERS}
    read, lost = near + fresh + part, []
    for b, (ok, ret) in zip(read, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in read])):
        if not (ok and len(ret) >= 192):
            known[b] = known.pop(b, 0)      # 読めなかった人は列の後ろへ（同じ人で列を詰まらせない）
            lost.append(b)
            continue
        debt, hf = word_int(ret, 1), min(word_int(ret, 5), HF_CAP)
        hfm[b] = [debt, hf]
        if debt < least and b not in seeds:
            hfm.pop(b)
            known.pop(b, None)
    for b in [b for b in hfm if b not in known]:
        hfm.pop(b)
    good = sum(v[0] for v in hfm.values() if v[1] >= 10 ** 18)
    state["read_stats"] = {"near": len(near), "fresh": len(fresh), "rest": len(part), "known": len(hfm), "unread": len(unread(state)),
                           "debt_total_usd": round(sum(v[0] for v in hfm.values()) / unit * bu, 2), "debt_healthy_usd": round(good / unit * bu, 2)}
    state["unread"] = lost      # 12-27：この回に読めなかった人。前の健全度のまま試さない（下）・直ったとも決めない（_step）
    out = [(b, v[0], v[1]) for b, v in hfm.items() if v[0] > 0 and 0 < v[1] < 10 ** 18 and b not in lost]
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, user):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    calls.append((POOL, S_USERCONF + addr_word(user)))
    res = multicall(calls)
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


ECON = {}      # この回の値段（step が入れる）：試算の利益とガス代を同じドルで比べるため


def by_net(oks, pair):
    """通った試算の中から、ガス代の後の額がいちばん大きいものを選ぶ。1 位との差がガス代の見込みより小さい相手だけ、ガスを見積もって比べる。"""
    oks = sorted(oks, key=lambda x: -x["profit"])
    if len(oks) < 2 or not (ECON.get("prices") or {}).get(pair["debt"]):      # 借入の値段が無ければ、ガス代と比べられない
        return oks[0] if oks else None

    def usd(x):
        return value_usd(x["profit"], pair["debt_dec"], ECON["prices"].get(pair["debt"], 0), ECON["unit"], ECON["base"])
    room = GAS_FALLBACK * ECON["gas"] / 1e18 * ECON["native"]
    near = [x for x in oks if usd(oks[0]) - usd(x) < room][:3]
    if len(near) < 2:
        return oks[0]
    return max(near, key=lambda x: net_usd(usd(x), gas_of(x["data"])[0], ECON["gas"], ECON["native"])[1])


def simulate(state, user, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ ガス代の後でいちばん良い {src, route, amount, profit, data}（全部リバートなら None）。
    最初に通った貸し手で打ち切らず、良い 2 本の道をほかの貸し手でも試す（手数料と借りられる額が貸し手で違う）。"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    oks, override = [], dry_override()
    for src in SRCS:
        top = sorted(oks, key=lambda x: -x["profit"])
        plan = [(r, pair["amount"] * num // den) for r in routes for num, den in SIZES]
        if top:
            other = next((x for x in top if x["route"] != top[0]["route"]), None)
            plan = [(x["route"], x["amount"]) for x in (top[0], other) if x]
        for route, amount in plan:
            if time.time() > deadline:
                return by_net(oks, pair)
            if amount <= 0:
                continue
            data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
            try:
                profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
            except Exception as e:  # noqa: BLE001
                reverts.append(classify_revert(e))
                continue
            oks.append({"src": src, "route": route, "amount": amount, "profit": profit, "data": data})
    return by_net(oks, pair)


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
    eps, ended = state.setdefault("episodes", {}), state.setdefault("ended", {})      # ended：閉じた機会。清算のログは遅れて届く（12-27）
    by = state.setdefault("liquidators", {})
    others = state.setdefault("others", [])      # うちの取引ではないと確かめた清算の契約（同じ相手は 1 回だけ調べる）
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = next((e for e in (eps.get(lq["user"]), ended.get(lq["user"])) if e and lq["block"] > e["block"]), None)
        simmed = bool(ep)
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
            if ended.pop(lq["user"], None) is not ep:
                eps.pop(lq["user"], None)
    state["ended"] = dict([x for x in ended.items() if x[1]["gone"] >= state.get("fwd", 0)][-50:])      # 閉じた時のブロックまでログを読み終わったら捨てる
    del others[:-200]
    state.pop("won", None)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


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
    bad = unhealthy(state)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad} | set(state.get("unread", []))      # 読めなかった人の機会の記録と休みは残す（12-27）
    for b in [b for b in eps if b not in bad_set]:
        state.setdefault("ended", {})[b] = {**eps.pop(b), "gone": head}      # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad or not state.get("base_usd"):
        prices = read_prices(state)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        if base_usd > 0:
            state["base_usd"] = base_usd       # 次の回の「塵」の線引きと、見ている借金のドルに使う
        gas_price = int(rpc("eth_gasPrice", []), 16)
        ECON.update(prices=prices, unit=state["unit"], base=base_usd, native=native_usd, gas=gas_price)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        # 12-22 paper-judge：清算で受け取れるのは担保まで。担保がほぼ 0 の不良債権（借入 15 万ドル・担保 0 ドルなど）を
        # 借入の大きさだけで選び、必ず失敗する試算を 30 分ごとに繰り返していた。担保の大きい資産が塵なら試算しない
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
        if best is None:
            # 12-22 paper-judge：96 回の試算が全部 sim_revert_protocol なのに理由が残っていなかった。理由の累計と直近の 5 件を残す
            names = sorted({n for _, n in reverts}) or ["no_try"]
            rt = state.setdefault("revert_totals", {})
            for n in names:              # 借り手 1 人の 1 回につき、同じ理由は 1 と数える
                rt[n] = rt.get(n, 0) + 1
            state["revert_last"] = (state.get("revert_last", []) + [{
                "user": user, "hf": c["hf"], "coll": pair["coll"], "debt": pair["debt"], "debt_usd": pair["debt_usd"],
                "coll_usd": pair["coll_usd"], "block": head, "names": names[:4]}])[-5:]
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
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                    min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    decided = round(time.time() - t0, 2)
    scan_back(state, res)
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_pools_found": [p for p in EVIDENCE_POOLS if p in found],
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "revert_totals": dict(sorted(state.get("revert_totals", {}).items(), key=lambda x: -x[1])[:15]),
        "revert_last": state.get("revert_last", []),
        "read": state.get("read_stats"), "debt_total_usd": (state.get("read_stats") or {}).get("debt_total_usd"), "decide_sec": decided,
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
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061009b575f3560e01c8063c5f40d4d11610063578063c5f40d4d1461012c578063d8fbc8331461014d578063f04f270714610160578063fa461e3314610173578063fbfa77cf14610186575f80fd5b806316f0115b1461009f5780631b11d0ff146100cf57806331f57072146100f25780637a4e4ecf146101075780638da5cb5b1461011a575b5f80fd5b6001546100b2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100e26100dd366004611345565b610199565b60405190151581526020016100c6565b6101056101003660046113bc565b610297565b005b610105610115366004611404565b610334565b5f546100b2906001600160a01b031681565b61013f61013a36600461143c565b610379565b6040519081526020016100c6565b6002546100b2906001600160a01b031681565b61010561016e36600461166f565b610868565b610105610181366004611771565b610983565b6003546100b2906001600160a01b031681565b6001545f906001600160a01b0316331415806101be57506001600160a01b0384163014155b806101cc5750600454600114155b156101ea57604051630d84beff60e31b815260040160405180910390fd5b5f610234876101f988826117d4565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0392505050565b9050876001600160a01b0316816001600160a01b03161461026857604051630d84beff60e31b815260040160405180910390fd5b6001546102899089906001600160a01b0316610284898b6117d4565b610c3f565b506001979650505050505050565b6002546001600160a01b0316331415806102b45750600454600114155b156102d257604051630d84beff60e31b815260040160405180910390fd5b5f610313848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a0392505050565b60025490915061032e9082906001600160a01b031686610c3f565b50505050565b5f546001600160a01b0316331461035e576040516330cd747160e01b815260040160405180910390fd5b5f546103759083906001600160a01b031683610e12565b5050565b5f80546001600160a01b031633146103a4576040516330cd747160e01b815260040160405180910390fd5b600454156103c557604051633ef3337560e01b815260040160405180910390fd5b60038311156103e75760405163c4c321d160e01b815260040160405180910390fd5b821561043b576001600160a01b03871684846104046001826117ed565b81811061041357610413611800565b905060600201604001602081019061042b9190611814565b6001600160a01b03161415610452565b866001600160a01b0316886001600160a01b031614155b156104705760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104e19190611836565b90505f89898988886040516020016104fd95949392919061184d565b60405160208183030381529060405290508a60ff165f036105a7576002546001600160a01b031661054157604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610575908c908b908690600401611936565b5f604051808303815f87803b15801561058c575f80fd5b505af115801561059e573d5f803e3d5ffd5b50505050610735565b8a60ff166001036106d9576003546001600160a01b03166105db57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061063157610631611800565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061066457610664611800565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106a5903090869086908990600401611965565b5f604051808303815f87803b1580156106bc575f80fd5b505af11580156106ce573d5f803e3d5ffd5b505050505050610735565b8a60ff1660020361071c576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906105759030908d908c9087905f90600401611a0a565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610779573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061079d9190611836565b90508281116107ac575f6107b6565b6107b683826117ed565b9350848410156107e85760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6004558015610809575f54610809908b906001600160a01b031683610e12565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806108855750600454600114155b8061089257508351600114155b156108b057604051630d84beff60e31b815260040160405180910390fd5b5f825f815181106108c3576108c3611800565b6020026020010151845f815181106108dd576108dd611800565b60200260200101516108ef91906117d4565b90505f610916855f8151811061090757610907611800565b60200260200101518385610a03565b9050855f8151811061092a5761092a611800565b60200260200101516001600160a01b0316816001600160a01b03161461096357604051630d84beff60e31b815260040160405180910390fd5b60035461097b9082906001600160a01b031684610e12565b505050505050565b6005546001600160a01b0316331415806109a657506005546001600160a01b0316155b806109b45750600454600114155b156109d257604051630d84beff60e31b815260040160405180910390fd5b5f8085136109e057836109e2565b845b6006549091506109fc906001600160a01b03163383610e12565b5050505050565b5f805f606084806020019051810190610a1c9190611a52565b6001549297509295509350909150610a3f9085906001600160a01b031689610c3f565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610a9e575f80fd5b505af1158015610ab0573d5f803e3d5ffd5b5050600154610acc92508691506001600160a01b03165f610c3f565b805115610b9f576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b19573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b3d9190611836565b90505f5b8351811015610b9b57610b6e848281518110610b5f57610b5f611800565b60200260200101518484610ed7565b9150838181518110610b8257610b82611800565b6020908102919091010151604001519250600101610b41565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610be3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c079190611836565b905086811015610c345760405163ba0e3cc360e01b815260048101829052602481018890526044016107df565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610c9891611b61565b5f604051808303815f865af19150503d805f8114610cd1576040519150601f19603f3d011682016040523d82523d5f602084013e610cd6565b606091505b5091509150811580610d045750805115801590610d04575080806020019051810190610d029190611b7c565b155b15610d2257604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d30575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610d879190611b61565b5f604051808303815f865af19150503d805f8114610dc0576040519150601f19603f3d011682016040523d82523d5f602084013e610dc5565b606091505b509092509050811580610df45750805115801590610df4575080806020019051810190610df29190611b7c565b155b156109fc57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610e6d9190611b61565b5f604051808303815f865af19150503d805f8114610ea6576040519150601f19603f3d011682016040523d82523d5f602084013e610eab565b606091505b5091509150811580610df45750805115801590610df4575080806020019051810190610df29190611b7c565b5f811580610efa5750826001600160a01b031684604001516001600160a01b0316145b15610f185760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f60573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f849190611836565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036110c0578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161100b5773fffd8963efd1fc6a506488495d951d5263988d25611012565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611079573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061109d9190611b9b565b5050600580546001600160a01b0319908116909155600680549091169055611269565b856020015160ff16600303611250575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611110573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111349190611bd8565b50915091505f808461115957826001600160701b0316846001600160701b031661116e565b836001600160701b0316836001600160701b03165b90925090505f611180896103e5611c24565b90508061118f846103e8611c24565b61119991906117d4565b6111a38383611c24565b6111ad9190611c3b565b97506111bd8a8c5f01518b610e12565b5f80876111cb57895f6111ce565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561122e575f80fd5b505af1158015611240573d5f803e3d5ffd5b5050505050505050505050611269565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112b1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112d59190611836565b6112df91906117ed565b9695505050505050565b6001600160a01b03811681146112fd575f80fd5b50565b5f8083601f840112611310575f80fd5b50813567ffffffffffffffff811115611327575f80fd5b60208301915083602082850101111561133e575f80fd5b9250929050565b5f805f805f8060a0878903121561135a575f80fd5b8635611365816112e9565b955060208701359450604087013593506060870135611383816112e9565b9250608087013567ffffffffffffffff81111561139e575f80fd5b6113aa89828a01611300565b979a9699509497509295939492505050565b5f805f604084860312156113ce575f80fd5b83359250602084013567ffffffffffffffff8111156113eb575f80fd5b6113f786828701611300565b9497909650939450505050565b5f8060408385031215611415575f80fd5b8235611420816112e9565b946020939093013593505050565b60ff811681146112fd575f80fd5b5f805f805f805f8060e0898b031215611453575f80fd5b883561145e8161142e565b9750602089013561146e816112e9565b9650604089013561147e816112e9565b9550606089013561148e816112e9565b94506080890135935060a089013567ffffffffffffffff808211156114b1575f80fd5b818b0191508b601f8301126114c4575f80fd5b8135818111156114d2575f80fd5b8c60206060830285010111156114e6575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561153d5761153d611506565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561156c5761156c611506565b604052919050565b5f67ffffffffffffffff82111561158d5761158d611506565b5060051b60200190565b5f82601f8301126115a6575f80fd5b813560206115bb6115b683611574565b611543565b8083825260208201915060208460051b8701019350868411156115dc575f80fd5b602086015b848110156115f857803583529183019183016115e1565b509695505050505050565b5f82601f830112611612575f80fd5b813567ffffffffffffffff81111561162c5761162c611506565b61163f601f8201601f1916602001611543565b818152846020838601011115611653575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611682575f80fd5b843567ffffffffffffffff80821115611699575f80fd5b818701915087601f8301126116ac575f80fd5b813560206116bc6115b683611574565b82815260059290921b8401810191818101908b8411156116da575f80fd5b948201945b838610156117015785356116f2816112e9565b825294820194908201906116df565b98505088013592505080821115611716575f80fd5b61172288838901611597565b94506040870135915080821115611737575f80fd5b61174388838901611597565b93506060870135915080821115611758575f80fd5b5061176587828801611603565b91505092959194509250565b5f805f8060608587031215611784575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156117a8575f80fd5b6117b487828801611300565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156117e7576117e76117c0565b92915050565b818103818111156117e7576117e76117c0565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611824575f80fd5b813561182f816112e9565b9392505050565b5f60208284031215611846575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156118d857863561189d816112e9565b86168252868501356118ae8161142e565b60ff1682860152868401356118c2816112e9565b861682850152958201959082019060010161188a565b509c9b505050505050505050505050565b5f5b838110156119035781810151838201526020016118eb565b50505f910152565b5f81518084526119228160208601602086016118e9565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61195c606083018461190b565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156119b2578551851683529483019491830191600101611994565b505085810360408701528751808252908201935091508087015f5b838110156119e9578151855293820193908201906001016119cd565b5050505082810360608401526119ff818561190b565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611a3c9083018561190b565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611a65575f80fd5b8451611a70816112e9565b80945050602080860151611a83816112e9565b80945050604080870151611a96816112e9565b8094505060608088015167ffffffffffffffff811115611ab4575f80fd5b8801601f81018a13611ac4575f80fd5b8051611ad26115b682611574565b81815260609091028201850190858101908c831115611aef575f80fd5b928601925b82841015611b505784848e031215611b0a575f80fd5b611b1261151a565b8451611b1d816112e9565b815284880151611b2c8161142e565b8189015284870151611b3d816112e9565b8188015282529284019290860190611af4565b999c989b5096995050505050505050565b5f8251611b728184602087016118e9565b9190910192915050565b5f60208284031215611b8c575f80fd5b8151801515811461182f575f80fd5b5f8060408385031215611bac575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611bd3575f80fd5b919050565b5f805f60608486031215611bea575f80fd5b611bf384611bbd565b9250611c0160208501611bbd565b9150604084015163ffffffff81168114611c19575f80fd5b809150509250925092565b80820281158282048414176117e7576117e76117c0565b5f82611c5557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a4c0522d5521dc1f6d77aa43300e96be7cba43b8977a40a54eedd30637d0b77264736f6c63430008180033"
