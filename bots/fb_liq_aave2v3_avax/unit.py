"""fb_liq_aave2v3_avax：Avalanche の Aave v2（LendingPool 0x4F01AeD16D97E3aB5ab2B501154DC9bb0F1A5A2C）の清算を、Uniswap v3 のプールの flash で
借りて行う版。本番で送るのと同じ取引の eth_call で試算する paper の単位（見張りと試算は bots/fb_liq_aave3_avax の写し）。

作り手：earner（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（受領書を tools/rpc_quick.py で読んだ）：
  0x6ebfb34731d9714afe453ff447bc9441b25e88c8、取引 0xb9358d59f82703550302782f226bbe832682751964bc89dafb65aafe87352065（ブロック 102231410）
    USDC.e 3,217 を返済 → WETH.e → WAVAX → USDC → USDC.e。残り 84.55 USDC.e、ガス代 8.45 AVAX。
  0x9db94915aae31eabb97bff926384a0af8886363d、取引 0xe2722db0160fca1dac141ed5dee7c0cfdd72957d2c11fbc72e9a0f440b03f674（ブロック 102230189）
    USDC.e 2,176 を返済、同じ道。残り 69.82 USDC.e、ガス代 1.25 AVAX。
fb_liq_aave2_avax（同じ Pool）との違い：あちらは Balancer と Aave v3 からしか借りず、USDC.e はどちらも貸さない（0x08c379a0・0x90cd6f24）。
  この単位は USDC.e・USDT.e を持つ Uniswap v3 のプールから借りる。借りたプールは返すまでロックされるので、売り道には使わない。

確かめたこと（公開 RPC、過去のブロックの状態での eth_call。ガス代の前）：
  12-05 の約 10 時間で 185 件・返済 43,372 ドル。上位 50 件のうち 46 件・39,946 ドルは、相手の 1 つ前のブロックで HF が 1 を割っていた。
  上位から 10 件を 1 つ前のブロックに当てると、7 件で利益（8〜135 ドル、合計 約 396 ドル）。3 件は取れない（2 件は DAI.e の借金で貸し手が浅い）。
  同じ 3 件を fb_liq_aave2_avax に当てると、どれも「取れない」だった（この単位では 135.24・92.84・12.02 ドル）。
  **誰にも先を越されなければの額で、勝率は入っていない。**

やること（1 回 = 30 秒ごと）：資産・借り手を読む → HF 1.10 未満の人を毎回、全員は順に読む → 貸し手のある借金を選ぶ → 試算 →
  ガス後プラスなら 1 回だけ数えて依頼を出す → 他人の清算と見比べる（won_race / lost_race / unknown）。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave2v3_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x4F01AeD16D97E3aB5ab2B501154DC9bb0F1A5A2C"       # Aave v2（Avalanche）の LendingPool
EARNERS = ("0x6ebfb34731d9714afe453ff447bc9441b25e88c8", "0x9db94915aae31eabb97bff926384a0af8886363d")
EVIDENCE_TXS = ("0xb9358d59f82703550302782f226bbe832682751964bc89dafb65aafe87352065",
                "0xe2722db0160fca1dac141ed5dee7c0cfdd72957d2c11fbc72e9a0f440b03f674")
EVIDENCE_ASSETS = ("0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab", "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664")   # 相手の例の担保（WETH.e）・借入（USDC.e）
SEED_USERS = ()
UNI_FACTORY = "0x740b1c1de25031c31ff4fc9a62f554a55cdc1bad"   # Uniswap v3（Avalanche）。貸し手探し（flash のコールバックは uniswapV3FlashCallback）
LEND_FEES = (100, 500, 3000)
LEND_MIN = {"0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664": 10 ** 8, "0xc7198437980c041c805a1edcba50c1ce5db95118": 10 ** 8,
            "0xd586e7f844cea2f87f50152665bcbc2c279d8d70": 100 * 10 ** 18}   # 100 ドル分も無いプールは貸し手に数えない
LEND_PEERS = ("0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7", "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7")
WNATIVE = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"    # WAVAX（markets.json の native）
USDC = "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"       # 稼ぎ手ノート（2026-12-17-avalanche-0x2c08916e.md）の表記で USDC
USDC_E = "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664"     # Aave v2（Avalanche）の例の担保。USDC と 1 対 1 に近い比で換金されている（名前は未確認）
DAI_E = "0xd586e7f844cea2f87f50152665bcbc2c279d8d70"      # Aave v2（Avalanche）の例の借入。18 桁・ドルに近い通貨（名前は未確認）
# 相手たちが Avalanche の清算の換金に使ったプール（wiki status/markets.json の aave_avalanche・comp2_avalanche_0xbeb5d4・aave2_avalanche の証拠）。
# 取引所（工場）のアドレスは書かず、ここから factory()・token0()・token1()・fee() をオンチェーンで読む。
EVIDENCE_POOLS = ("0xff0855a9027f5f5c2bbacc4aac477afbeeefbea9", "0x2e587b9e7aa638d7eb7db5fe7447513bc4d0d28b",
                  "0xeb7e0191f4054868d97f33ca7a4176b226ccbd2f", "0xf01449c0ba930b6e2caca3def3ccbd7a3e589534",
                  "0x01c7c6066ec10b1cd4821e13b9fb063680ffa083",
                  "0x6e3b566454bcf07ccbcf6bc0b6a77f172142868e")     # 集中流動性（種類 0）
EVIDENCE_V2_POOLS = ("0x2a8a315e82f85d1f0658c5d66a452bbdd9356783", "0x63abe32d0ee76c05a11838722a63e012008416e6", "0xed8cbd9f0ce3c6986b22002f03c6475ceb7a6256")   # v2 型のペア（種類 3）
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
STABLES = (USDC, USDC_E)                                  # 基準通貨の見分け用
MIDS = (WNATIVE, USDC, USDC_E)                            # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
CL_FACTORY = "0xae6e5c62328ade73ceefd42228528b70c8157d0d"  # 12-23：相手のプール 0xf01449c0・0x65b9016c の factory()。getPool(a,b,int24) で引く（uint24 では答えない）
CL_TICKS = (1, 5, 10, 50, 100, 200)
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.2         # ネイティブ（AVAX）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Avalanche（C チェーン）は L1 に載せる分が無い
HEAVY_SEC = 20            # 古いログのさかのぼりと全員の読み直しは 20 秒に 1 回。ほかの回は割れそうな人だけを見て速く回す（12-23：サーバーで 1 回 16〜26 秒かかっていた）
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 8_000_000         # さかのぼる上限（1 ブロック 0.8 秒として約 74 日。v2 は古い借り手が多い）

DRY_ADDR = "0x00000000000000000000000000000000000fb2ad"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 75 ブロック進む（1 ブロック 0.8 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 2000
MAX_BORROWERS = 6000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 7
SIZES = ((1, 1), (1, 2), (1, 5), (1, 20))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・2 割・5 分
PROBE = (1, 5)            # 道を比べるときの大きさ
PROBE2 = (1, 20)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手（SEED_FROM〜SEED_TO の借入のログを全部読み、今も 20 ドル以上借りている人だけ。頭の 0x は省く）。空なら使わない
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = ""
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 300        # 値下がりの間は状況がすぐ変わるので短い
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
S_LIQUIDATE = sel("liquidate(address,address,address,address,uint256," + HOP + ",uint256)")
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
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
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


def rpc(method, params, timeout=20):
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
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def _mc_part(part, block):
    try:
        return list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block))[0])
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m):      # 重すぎたら半分に割る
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
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL)}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(lender, coll, debt, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["address", "address", "address", "address", "uint256", HOP, "uint256"],
                                [lender, coll, debt, user, amount, [tuple(h) for h in route], min_profit])


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd, exclude=None, exclude_debt=()):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] not in exclude_debt]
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
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 3) for p in EVIDENCE_V2_POOLS]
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
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_lenders(debt):
    """debt を貸せる Uniswap v3 のプール [[pool, 手数料（1e6 分のいくつ）, 残高]]。手数料が安い順。"""
    qs = [(f, S_V3POOL + encode(["address", "address", "uint24"], [debt, t, f])) for t in LEND_PEERS if t != debt.lower() for f in LEND_FEES]
    found = {word_addr(r[:32]): f for (f, _), (ok, r) in zip(qs, multicall([(UNI_FACTORY, d) for _, d in qs]))
             if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO}
    bal = multicall([(debt, S_BALANCE + addr_word(p)) for p in found]) if found else []
    out = [[p, f, word_int(r)] for (p, f), (ok, r) in zip(found.items(), bal) if ok and len(r) >= 32 and word_int(r) > 0]
    return sorted((x for x in out if x[2] >= LEND_MIN.get(debt.lower(), 0)), key=lambda x: (x[1], -x[2]))


def lenders_for(state, debt, now):
    c = state.setdefault("lenders", {}).get(debt.lower())
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_lenders(debt)
    state["lenders"][debt.lower()] = {"t": now, "r": r}
    return r


def pick_lender(lenders, amount, route):
    """貸せる残高があり、ルートに使わないプール（flash の間はロックされる）のうち、いちばん安いもの。"""
    used = {h[0].lower() for h in route}
    return next((p for p, _f, n in lenders if n >= amount and p.lower() not in used), None)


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
    if coll.lower() != WNATIVE and debt.lower() not in (WNATIVE, USDC):      # 相手と同じ 3 段（BTC.b → WAVAX → USDC → USDt）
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
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL,
                                "topics": [LOG_TOPICS]}], 30) or []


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
    """重い読み取り（さかのぼり・全員の読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（seed の to まで）はさかのぼらない。"""
    n = len(SEED_HEX)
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
    for _ in range(BACK_CHUNKS if heavy_due(state) else 0):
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


def unhealthy(state, res):
    """healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    全員は順に少しずつ読み、割れそうな人（hot）だけを毎回読む（借り手が多いので、全員を毎回は読めない）。"""
    known, seen = state.setdefault("borrowers", {}), state.setdefault("acct", {})
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    n = SWEEP_CHUNKS * MC_CHUNK if state.get("heavy", True) else 0
    todo = [b for b in known if b not in seen][:n]              # まだ読んでいない人が先
    if len(todo) < n and seen:
        ks, at = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[at:at + n - len(todo)]
        state["sweep_at"] = at + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v and v[0] >= HOT_MIN_USD and v[1] < HOT_HF), key=lambda b: seen[b][1])[:HOT_N]
    try:
        seen.update(read_accounts(state, list(dict.fromkeys(hot + todo))))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        seen.update(read_accounts(state, hot[:MC_CHUNK]))       # 重いときも、いちばん割れそうな人だけは読む
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())),
                "heavy": state.get("heavy", True), "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near]})
    fresh = set(hot) | set(todo)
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
    lenders = lenders_for(state, pair["debt"], now)
    if not lenders:
        reverts.append(("sim_revert_route", "no_lender"))
        return None
    cap = max(x[2] for x in lenders) * 19 // 20      # 貸し手の残高より大きい借金は、借りられる分だけ返す
    override = dry_override()

    def attempt(route, num, den):
        amount = min(pair["amount"], cap) * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        lender = pick_lender(lenders, amount, route)
        if lender is None:
            reverts.append(("sim_revert_route", "no_lender"))
            return None
        data = liq_data(lender, pair["coll"], pair["debt"], user, amount, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, block=block))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"lender": lender, "route": route, "amount": amount, "profit": profit, "data": data}

    # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（道 7 本 × 大きさ 4 通りを全部試すと時間が足りない）
    got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
    if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
        got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
    for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
        got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
    return max(got, key=lambda g: g["profit"]) if got else None


def lendable(state, positions, now):
    """借金の資産のうち、貸せるプールが無いもの（DAI.e など）。先に外して、同じ借り手のほかの借金を狙う。"""
    return tuple(p["asset"] for p in positions if p["debt"] > 0 and not lenders_for(state, p["asset"], now))


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """貸し手のある、いちばん大きい借金 × いちばん大きい担保で試し、だめなら 2 番目の担保でも試す。→ (pair, best)"""
    skip = lendable(state, positions, now)
    first = pick_pair(positions, prices, state["unit"], base_usd)
    pair = pick_pair(positions, prices, state["unit"], base_usd, exclude_debt=skip)
    if pair is None or pair["debt_usd"] < MIN_DEBT_USD:
        reverts.append(("sim_revert_route", "no_lender"))
        return first, None
    best = simulate(state, user, pair, now, deadline, reverts)
    if best is None:
        alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"], exclude_debt=skip)
        if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"]:
            b2 = simulate(state, user, alt, now, deadline, reverts)
            if b2:
                return alt, b2
        other = pick_pair(positions, prices, state["unit"], base_usd, exclude_debt=(*skip, pair["debt"]))
        if other and other["debt_usd"] >= max(MIN_DEBT_USD, 0.05 * pair["debt_usd"]):      # 2 番目の借金（いちばん大きい DAI.e は貸し手も売り場も浅い）
            b3 = simulate(state, user, other, now, deadline, reverts)
            if b3:
                return other, b3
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


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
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
    for b in [b for b in eps if b not in bad_set]:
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
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if pair["debt_usd"] < MIN_DEBT_USD:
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
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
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
        c.update({"result": "sim_ok", "lender": best["lender"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        if user not in eps:      # 同じ機会の依頼は 1 回だけ出す
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["lender"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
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
        "won_examples": state.get("won", [])[-3:],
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
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c806316f0115b146100645780637a4e4ecf146100945780638da5cb5b146100a9578063c16548d1146100bb578063e9cbafb0146100dc578063fa461e33146100ef575b5f80fd5b600154610077906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100a76100a2366004610f85565b610102565b005b5f54610077906001600160a01b031681565b6100ce6100c9366004610faf565b610147565b60405190815260200161008b565b6100a76100ea3660046110be565b610551565b6100a76100fd3660046110be565b6105ee565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b03168361066e565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610209576001600160a01b03871684846101d2600182611121565b8181106101e1576101e161113a565b90506060020160400160208101906101f9919061114e565b6001600160a01b03161415610220565b866001600160a01b0316886001600160a01b031614155b1561023e5760405163c4c321d160e01b815260040160405180910390fd5b60016002556040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610287573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102ab9190611170565b90505f89898988886040516020016102c7959493929190611195565b60405160208183030381529060405290505f896001600160a01b03168c6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa15801561031f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103439190611231565b6001600160a01b03161490508b60055f6101000a8154816001600160a01b0302191690836001600160a01b031602179055508b6001600160a01b031663490e6cbc3083610390575f610392565b8a5b8461039d578b61039f565b5f5b8c876040516020016103b2929190611299565b6040516020818303038152906040526040518563ffffffff1660e01b81526004016103e094939291906112b9565b5f604051808303815f87803b1580156103f7575f80fd5b505af1158015610409573d5f803e3d5ffd5b5050600580546001600160a01b031916905550506040516370a0823160e01b81523060048201525f906001600160a01b038c16906370a0823190602401602060405180830381865afa158015610461573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104859190611170565b9050838111610494575f61049e565b61049e8482611121565b9450858510156104d05760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f60025580156104f1575f546104f1908c906001600160a01b03168361066e565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b6005546001600160a01b03163314158061057457506005546001600160a01b0316155b806105825750600254600114155b156105a057604051630d84beff60e31b815260040160405180910390fd5b5f806105ae83850185611353565b90925090505f856105bf88856113ec565b6105c991906113ec565b90505f6105d7848385610753565b90506105e481338461066e565b5050505050505050565b6003546001600160a01b03163314158061061157506003546001600160a01b0316155b8061061f5750600254600114155b1561063d57604051630d84beff60e31b815260040160405180910390fd5b5f80851361064b578361064d565b845b600454909150610667906001600160a01b0316338361066e565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916106c991906113ff565b5f604051808303815f865af19150503d805f8114610702576040519150601f19603f3d011682016040523d82523d5f602084013e610707565b606091505b50915091508115806107355750805115801590610735575080806020019051810190610733919061141a565b155b1561066757604051631fa04fcd60e11b815260040160405180910390fd5b5f805f60608480602001905181019061076c9190611439565b600154929750929550935090915061078f9085906001600160a01b03168961098f565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b1580156107ee575f80fd5b505af1158015610800573d5f803e3d5ffd5b505060015461081c92508691506001600160a01b03165f61098f565b8051156108ef576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610869573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061088d9190611170565b90505f5b83518110156108eb576108be8482815181106108af576108af61113a565b60200260200101518484610b42565b91508381815181106108d2576108d261113a565b6020908102919091010151604001519250600101610891565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610933573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109579190611170565b9050868110156109845760405163ba0e3cc360e01b815260048101829052602481018890526044016104c7565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916109e8916113ff565b5f604051808303815f865af19150503d805f8114610a21576040519150601f19603f3d011682016040523d82523d5f602084013e610a26565b606091505b5091509150811580610a545750805115801590610a54575080806020019051810190610a52919061141a565b155b15610a7257604051631fa04fcd60e11b815260040160405180910390fd5b825f03610a80575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610ad791906113ff565b5f604051808303815f865af19150503d805f8114610b10576040519150601f19603f3d011682016040523d82523d5f602084013e610b15565b606091505b5090925090508115806107355750805115801590610735575080806020019051810190610733919061141a565b5f811580610b655750826001600160a01b031684604001516001600160a01b0316145b80610b7f575060055484516001600160a01b039081169116145b15610b9d5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610be5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c099190611170565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610d45578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb0830838781610c905773fffd8963efd1fc6a506488495d951d5263988d25610c97565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610cfe573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d22919061155f565b5050600380546001600160a01b0319908116909155600480549091169055610eee565b856020015160ff16600303610ed5575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610d95573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610db9919061159c565b50915091505f8084610dde57826001600160701b0316846001600160701b0316610df3565b836001600160701b0316836001600160701b03165b90925090505f610e05896103e56115e8565b905080610e14846103e86115e8565b610e1e91906113ec565b610e2883836115e8565b610e3291906115ff565b9750610e428a8c5f01518b61066e565b5f8087610e5057895f610e53565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610eb3575f80fd5b505af1158015610ec5573d5f803e3d5ffd5b5050505050505050505050610eee565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f5a9190611170565b610f649190611121565b9695505050505050565b6001600160a01b0381168114610f82575f80fd5b50565b5f8060408385031215610f96575f80fd5b8235610fa181610f6e565b946020939093013593505050565b5f805f805f805f8060e0898b031215610fc6575f80fd5b8835610fd181610f6e565b97506020890135610fe181610f6e565b96506040890135610ff181610f6e565b9550606089013561100181610f6e565b94506080890135935060a089013567ffffffffffffffff80821115611024575f80fd5b818b0191508b601f830112611037575f80fd5b813581811115611045575f80fd5b8c6020606083028501011115611059575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f8083601f840112611089575f80fd5b50813567ffffffffffffffff8111156110a0575f80fd5b6020830191508360208285010111156110b7575f80fd5b9250929050565b5f805f80606085870312156110d1575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110f5575f80fd5b61110187828801611079565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156111345761113461110d565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561115e575f80fd5b813561116981610f6e565b9392505050565b5f60208284031215611180575f80fd5b5051919050565b60ff81168114610f82575f80fd5b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156112205786356111e581610f6e565b86168252868501356111f681611187565b60ff16828601528684013561120a81610f6e565b86168285015295820195908201906001016111d2565b509c9b505050505050505050505050565b5f60208284031215611241575f80fd5b815161116981610f6e565b5f5b8381101561126657818101518382015260200161124e565b50505f910152565b5f815180845261128581602086016020860161124c565b601f01601f19169290920160200192915050565b828152604060208201525f6112b1604083018461126e565b949350505050565b60018060a01b0385168152836020820152826040820152608060608201525f610f64608083018461126e565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561131c5761131c6112e5565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561134b5761134b6112e5565b604052919050565b5f8060408385031215611364575f80fd5b8235915060208084013567ffffffffffffffff80821115611383575f80fd5b818601915086601f830112611396575f80fd5b8135818111156113a8576113a86112e5565b6113ba601f8201601f19168501611322565b915080825287848285010111156113cf575f80fd5b80848401858401375f848284010152508093505050509250929050565b808201808211156111345761113461110d565b5f825161141081846020870161124c565b9190910192915050565b5f6020828403121561142a575f80fd5b81518015158114611169575f80fd5b5f805f806080858703121561144c575f80fd5b845161145781610f6e565b8094505060208086015161146a81610f6e565b8094505060408087015161147d81610f6e565b8094505060608088015167ffffffffffffffff8082111561149c575f80fd5b818a0191508a601f8301126114af575f80fd5b8151818111156114c1576114c16112e5565b6114cf868260051b01611322565b8181528681019250606090910283018601908c8211156114ed575f80fd5b928601925b8184101561154e5784848e031215611508575f80fd5b6115106112f9565b845161151b81610f6e565b81528488015161152a81611187565b818901528487015161153b81610f6e565b81880152835292840192918601916114f2565b999c989b5096995050505050505050565b5f8060408385031215611570575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611597575f80fd5b919050565b5f805f606084860312156115ae575f80fd5b6115b784611581565b92506115c560208501611581565b9150604084015163ffffffff811681146115dd575f80fd5b809150509250925092565b80820281158282048414176111345761113461110d565b5f8261161957634e487b7160e01b5f52601260045260245ffd5b50049056fea264697066735822122064d2d58604c326ec99eb4fe7d207e0005130e008cf2b6aef5414fa99f7032dc964736f6c63430008180033"
