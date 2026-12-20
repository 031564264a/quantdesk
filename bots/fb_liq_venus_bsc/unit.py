"""fb_liq_venus_bsc：BNB チェーンの Venus（Compound v2 型。清算は Venus の Liquidator 契約ごし）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17 20:30 JST、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の comp2_bsc_0xfd5840・0x86ac39・0x3d5e26・0xeca881。12-17 の 24 時間で 5 件・プラスの合計 約 223 ドル。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  契約 0x21b7d28b882772a1cfe633daee6f42ebb95dec4e（関数 0x4317ca01。送信者は毎回違う）。どの清算も LiquidateBorrow の liquidator は
  Venus の Liquidator 契約 0x0870793286aada55d39ce7f82fb2766e8004cf43（＝ 相手は vToken を直接でなく Liquidator 契約ごしに清算している）。
  1. 証拠の取引 0x75c6bc407cffa31a2f7bf23ab0593edfbfb312d1233a5cb98f207acf47357fe3（ブロック 139697362、送信者 0x1b08d5a5…27b7）：
     Aave v3（bsc、0x6807dc92…e0cb）のフラッシュローン → 借入 0x55d39832…7955（返済 約 1271.16）・担保の市場 0xf508fcd8…92c8（資産 0x2170ed08…33f8）
     → 集中流動性のプール 0x9f599f3d…da61 で換金。純益 +132.07 ドル・同じブロック。
  2. 0xf62f32a09c36ca34ee3e5d05236992c0f6f00cec983b70d6a7250ee68c0c7c4e（借入の市場 0x86ac3974…df5c、担保の市場 0x882c173b…847b）：+51.59 ドル・同じブロック。
  3. 0x651ae18443039153caf3b4a6b75206720e341a9221359b44f4f9ecf4e22fa3c4（借入の市場 0xfd5840cd…0255、担保の市場 0x882c173b…847b）：+35.41 ドル・同じブロック。
  4. 0x04869ae68c6a6b97c520b2a8c248ee110170c0840b160821611af19f0ec7c938（+3.21 ドル）、0x7c61c662387425bf00c561871aff18f718b7d818f18f9cdb75ffffbb37938baa（+0.64 ドル）。
  notes/earners/bsc-0x08707932.md（Liquidator 契約のノート）、notes/2026-12-17-1405-aikawa-research.md（共通の清算契約 0x4317ca01）。
重複なし：Venus を自分で試算する単位は無い（ds_scout_liq_venus_bsc は他人の清算を数える scout で 12-16 に停止。fb_liq_aavefork_bsc_cb06 は別のプロトコル）。
やること（1 回 = 60 秒ごと）：
  1. 証拠の市場（相手 1 の借入の市場 0xfd5840cd…0255）の comptroller() から Comptroller を引き、getAllMarkets()・oracle()・liquidatorContract() を読む
     （アドレスを記憶から書かない。liquidatorContract() が相手の Liquidator 契約と違えば fail_kind の market_config_bad で止まる）。
  2. 相手が換金に使ったプールの factory()・token0()・token1()・fee() を読み、同じ取引所（工場）と同じプールをルート探しに使う。
  3. Borrow・LiquidateBorrow のログで借り手を集める（相手が清算した借り手は最初から入れておく）。
  4. getAccountLiquidity で shortfall > 0 の借り手を見つけ、借入が最大の市場（ネイティブの市場は除く）・担保が最大の市場を選ぶ。
  5. VenusLiquidator（この単位の live の Contract.sol、未デプロイ）の実行後バイトコードを state override で仮のアドレスに置き、liquidate(...) を eth_call する。
     ＝ 借りる（Morpho → Aave v3）→ Liquidator.liquidateBorrow → 取り分の vToken を redeem → プール直で換金 → 返す、の全部を 1 回で試算。
     戻り値（借入の資産で数えた利益）を Venus のオラクル価格でドルにし、ガス代（見積もり × gasPrice）を引く。
  6. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。失敗は理由コード（fail_kind）で返す。
  7. 他人の清算（LiquidateBorrow）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。清算した取引の宛先を読み、相手の契約かも数える。
片側だけの見積もりは est_net_usd に入れない（入れるのは 5 の試算がガス後プラスだったものだけ）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。fb_liq_moonwell_base（Compound v2 型）と fb_liq_aavefork_bsc_cb06（プール探し）から必要な部分を写した。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_venus_bsc"
CHAIN = "bsc"
RELAY = "http://127.0.0.1:8545/paper/bsc"

# ---------- 設定（どれもサーバーの測定＝markets.json の証拠から写した。このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
EARNER = "0x21b7d28b882772a1cfe633daee6f42ebb95dec4e"             # まねた相手（清算の取引の宛先。関数 0x4317ca01）
VENUS_LIQUIDATOR = "0x0870793286aada55d39ce7f82fb2766e8004cf43"   # Venus の Liquidator 契約（相手の清算の LiquidateBorrow の liquidator）
EVIDENCE_TX = "0x75c6bc407cffa31a2f7bf23ab0593edfbfb312d1233a5cb98f207acf47357fe3"
ANCHOR_MARKET = "0xfd5840cd36d94d7229439859c0112a4185bc0255"      # 相手 1・3 の借入の市場。ここの comptroller() から Comptroller を引く
EVIDENCE_TARGETS = (ANCHOR_MARKET, "0xf508fcd89b8bd15579dc79a6827cb4686a3592c8", "0x882c173bc7ff3b7786ca16dfed3dfffb9ee7847b",
                    "0x86ac3974e2bd0d60825230fa6f355ff11409df5c", "0xeca88125a5adbe82614ffc12d0db554e2e2867c8")
MORPHO = "0x8f73b65b4caaf64fba2af91cc5d4a2a1318e5d8c"             # Morpho Blue（bsc）。同じチェーンの別の清算人の貸し手から写した。手数料なし（src 0）
AAVE_POOL = "0x6807dc923806fe8fd134338eabca509979a7e0cb"          # Aave v3（bsc）の Pool。相手 1 の証拠の貸し手。flashLoanSimple（src 1）
WNATIVE = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"            # WBNB（相手の換金の行き先）
USDT = "0x55d398326f99059ff775485246999027b3197955"               # 相手 1・3 の借入の資産
MIDS = (WNATIVE, USDT)                                            # 2 段のルートの中継に使う通貨
# 相手が換金に使った集中流動性のプール（工場・通貨・手数料をここから読む）
EVIDENCE_POOLS = ("0x9f599f3d64a9d99ea21e68127bb6ce99f893da61", "0x62fcb3c1794fb95bd8b1a97f6ad5d8a7e4943a1e",
                  "0x46cf1cf8c69595804ba91dfdd8d6b960c9b0a7c4", "0x172fcd41e0913e95784454622d1c3724f546f849",
                  "0x379044e32f5a162233e82de19da852255d0951b8", "0xa0909f81785f87f3e79309f0e73a7d82208094e4",
                  "0x882e23dba77bfe0e514cf5bcdad7a58aceb01522", "0x92b7807bf19b7dddf89b706143896d05228f3121",
                  "0x133b3d95bad5405d14d53473671200e9342896bf")
SEED_USERS = ("0xd4d01fc816cc739f237831200d19358d666bde23", "0xc34ec59bb73ffcf1c779bbedca53dfe57fa19331",
              "0x46a5b553e85f39ec4da201abd3ee7b3d4b7a9bfb", "0xa317427832637b96783cd8c202a1895e91bfbfd1",
              "0x329b370a989d4cf02004219e4976206e34cfb4f1")       # 相手が清算した借り手
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FEES = (100, 500, 2500, 3000, 10000)                           # これに相手のプールの fee() を足す
MAX_FACTORIES = 4

DRY_ADDR = "0x00000000000000000000000000000000000fb3e5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
LOG_CHUNK = 2000          # 1 回の eth_getLogs の幅（断られたら半分にする）
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 3            # 新しい側：1 回に最大 6,000 ブロック
BACK_CHUNKS = 1           # 古い側：1 回に 2,000 ブロックずつさかのぼる（市場が多く 1 幅で数回の eth_getLogs になるので控えめに）
BACK_MAX = 1_200_000      # さかのぼる上限（1 ブロック 0.75 秒として約 10 日。約 10 時間で読み終える）
FWD_START = 2000
ADDR_PER_CALL = 10        # 公開ノードは 1 回の eth_getLogs で 10 アドレスまでのものがある（fb_liq_moonwell_base の 12-16 の実測）
MAX_BORROWERS = 2400
MC_CHUNK = 60             # getAccountLiquidity は重いので 60 人ずつ
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
MAX_TX_LOOKUPS = 5        # 1 回に宛先を読む他人の清算の数
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10))   # 返済額：上限の全部・半分・2 割・1 割
MIN_REPAY_USD = 0.5       # これ未満の返済は塵として試算しない
STEP_BUDGET_SEC = 45
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 1_500_000
L1_FEE_USD = 0.0          # bsc は L1 に載せる分が無い
DEFAULT_CF = 5 * 10 ** 17      # closeFactorMantissa() が読めないときの値（0.5）
DEFAULT_INC = 11 * 10 ** 17    # liquidationIncentiveMantissa() が読めないときの値（1.1）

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
S_LIQC = sel("liquidatorContract()")
S_TREASURY_PCT = sel("treasuryPercentMantissa()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_ASSETS = sel("getAssetsIn(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_UNDERLYING = sel("underlying()")
S_COMPTROLLER = sel("comptroller()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("LiquidateFailed(uint256)").hex(): ("sim_revert_protocol", "LiquidateFailed"),
    "0x" + sel("RedeemFailed(uint256)").hex(): ("sim_revert_protocol", "RedeemFailed"),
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


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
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


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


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
    """試算のリバート → (理由コード, 細かい名前)。Liquidator 契約が断ったときは文字列のリバート（Error(string)）で、名前の無い sim_revert_protocol になる。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・aavePool・wnative・venusLiquidator は slot 0〜4）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(MORPHO), slot(2): word(AAVE_POOL),
                                                      slot(3): word(WNATIVE), slot(4): word(VENUS_LIQUIDATOR)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, m_debt, m_coll, borrower, repay, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, m_debt, m_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def net_usd(profit, debt_price, gas, gas_price_wei, native_usd):
    """(利益のドル, ガス代のドル, 純益)。"""
    p = usd(profit, debt_price)
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return p, cost, p - cost


def pick_pair(positions, close_factor, incentive, no_debt=()):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ。
    positions：[{"m": vToken, "bal": vToken 残高, "borrow": 借入, "rate": exchangeRate, "price": オラクル価格}]
    借入はドルで最大の市場（no_debt＝ネイティブの市場は、契約が借りて返せないので除く）、担保はドルで最大の市場。
    返済は closeFactor まで、かつ取れる担保（ボーナス込み）が担保の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0 and p["m"] not in no_debt]
    colls = [p for p in positions if p["bal"] > 0 and p["price"] > 0]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    c = max(colls, key=lambda p: usd(p["bal"] * p["rate"] // 10 ** 18, p["price"]))
    coll_usd = usd(c["bal"] * c["rate"] // 10 ** 18, c["price"])
    repay = d["borrow"] * close_factor // 10 ** 18
    cap_usd = coll_usd * 0.98 * 1e18 / max(incentive, 10 ** 18)
    if usd(repay, d["price"]) > cap_usd:
        repay = int(cap_usd * 1e36 / d["price"])
    repay = repay * 999 // 1000
    return {"m_debt": d["m"], "m_coll": c["m"], "repay": repay, "repay_usd": round(usd(repay, d["price"]), 6),
            "coll_usd": round(coll_usd, 6), "debt_price": d["price"]}


# ---------- プール探し（fb_liq_aavefork_bsc_cb06 から写した：取引所は相手のプールからオンチェーンで引く） ----------

def pair_key(a, b):
    return "|".join(sorted((a.lower(), b.lower())))


def load_venues(state, now):
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。→ {"factories", "fees", "pools": {"a|b": [pool]}}"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    calls = []
    for p in EVIDENCE_POOLS:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, fees, pools = [], list(V3_FEES), {}
    for i, p in enumerate(EVIDENCE_POOLS):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append(p)
        if okf and len(rf) >= 32 and word_addr(rf[:32]) != ZERO and word_addr(rf[:32]) not in facs:
            facs.append(word_addr(rf[:32]))
        if oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
    if pools:                 # 何も読めなかったときは覚えない（次の回に読み直す）
        state["venues"] = v
    return v


def pool_queries(a, b, venues=None):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in (venues or {}).get("factories", ()):
        for f in (venues or {}).get("fees", V3_FEES):
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, 0))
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
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_routes(coll, debt, load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def load_markets(state, now):
    """証拠の市場の comptroller() から Comptroller を引き、市場を読む。comptroller() が一致する vToken だけ使う。
    underlying() が無い市場はネイティブの市場（担保にだけ使う。資産は WNATIVE とみなす）。
    Comptroller の liquidatorContract() が相手の Liquidator 契約と違えば market_config_bad。"""
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    try:
        raw = call(ANCHOR_MARKET, S_COMPTROLLER)
        if len(raw) < 32:
            raise ValueError("market_config_bad")
        comp = word_addr(raw[:32])
        ms = [m.lower() for m in decode(["address[]"], call(comp, S_ALL))[0]]
    except RpcError as e:
        if classify_revert(e)[0].startswith("rpc_"):
            raise
        raise ValueError("market_config_bad") from None
    except Exception as e:  # noqa: BLE001
        if isinstance(e, (requests.RequestException, OSError)):
            raise
        raise ValueError("market_config_bad") from None
    if comp == ZERO or not ms:
        raise ValueError("market_config_bad")
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(m, S_UNDERLYING) for m in ms]
                    + [(comp, S_ORACLE), (comp, S_LIQC), (comp, S_CF), (comp, S_INC), (VENUS_LIQUIDATOR, S_TREASURY_PCT)])
    n = len(ms)
    markets, natives, skipped = {}, [], 0
    for i, m in enumerate(ms):
        okc, rc = res[i]
        oku, ru = res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == comp):
            skipped += 1
            continue
        if oku and len(ru) >= 32 and word_addr(ru[:32]) != ZERO:
            markets[m] = word_addr(ru[:32])
        else:
            markets[m] = WNATIVE.lower()
            natives.append(m)
    (oko, ro), (okl, rl), (okf, rf), (oki, ri), (okt, rt) = res[2 * n:]
    if not markets or not (oko and len(ro) >= 32) or len(natives) > 1:
        raise ValueError("market_config_bad")
    if okl and len(rl) >= 32:
        if word_addr(rl[:32]) != VENUS_LIQUIDATOR.lower():
            raise ValueError("market_config_bad")
        state["liquidator_check"] = "match"
    else:
        state["liquidator_check"] = "unreadable"     # 読めないだけなら続ける（違っていれば試算が全部 sim_revert_protocol になる）
    cf = word_int(rf) if okf and len(rf) >= 32 else 0
    inc = word_int(ri) if oki and len(ri) >= 32 else 0
    state["comptroller"] = comp
    state["markets"] = markets
    state["natives"] = natives
    state["markets_skipped"] = skipped
    state["cf"] = cf if 0 < cf <= 10 ** 18 else DEFAULT_CF
    state["inc"] = inc if 10 ** 18 <= inc <= 2 * 10 ** 18 else DEFAULT_INC
    state["params_src"] = {"cf": "chain" if state["cf"] == cf else "default", "inc": "chain" if state["inc"] == inc else "default"}
    state["treasury_pct"] = round(word_int(rt) / 1e18, 6) if okt and len(rt) >= 32 and word_int(rt) < 10 ** 18 else None
    state["oracle"] = word_addr(ro[:32])
    state["markets_t"] = now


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
    for s in SEED_USERS:
        known.setdefault(s.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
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
            b, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_fwd")
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def shortfalls(state):
    """getAccountLiquidity で shortfall > 0 の借り手 [(addr, shortfall)]（大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(state["comptroller"], S_LIQUIDITY + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 96:
            err, _liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
            if err == 0 and sf > 0:
                out.append((b, sf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, borrower):
    ret = call(state["comptroller"], S_ASSETS + addr_word(borrower))
    ms = [m.lower() for m in decode(["address[]"], ret)[0] if m.lower() in state["markets"]]
    res = multicall([(m, S_SNAP + addr_word(borrower)) for m in ms]
                    + [(state["oracle"], S_PRICE + addr_word(m)) for m in ms])
    out = []
    for i, m in enumerate(ms):
        oks, rs = res[i]
        okp, rp = res[len(ms) + i]
        if not (oks and len(rs) >= 128 and okp and len(rp) >= 32):
            continue
        err, bal, borrow, rate = decode(["uint256", "uint256", "uint256", "uint256"], rs[:128])
        if err != 0:
            continue
        out.append({"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": int.from_bytes(rp[:32], "big")})
    return out


def native_price(state):
    """BNB のドル価格（ネイティブの市場、無ければ WNATIVE を裏付けにする市場のオラクル価格）。取れなければ 0。"""
    ms = list(state.get("natives", [])) + [m for m, u in state["markets"].items() if u == WNATIVE.lower()]
    for m in ms[:2]:
        try:
            p = int.from_bytes(call(state["oracle"], S_PRICE + addr_word(m))[:32], "big") / 1e18
        except RpcError:
            continue
        if 10 < p < 100000:
            return p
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
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
                except Exception as e:  # noqa: BLE001
                    reverts.append(classify_revert(e))
                    continue
                if best is None or profit > best["profit"]:
                    best = {"src": src, "route": route, "repay": repay, "profit": profit, "data": data}
        if best is not None:
            break
    return best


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


def note_callers(state, fresh):
    """他人の清算の取引の宛先を読む（LiquidateBorrow の liquidator は Liquidator 契約なので、相手の契約かどうかは宛先で見る）。"""
    callers = state.setdefault("callers", {})
    for lq in fresh[:MAX_TX_LOOKUPS]:
        try:
            tx = rpc("eth_getTransactionByHash", [lq["tx"]]) or {}
        except Exception:  # noqa: BLE001
            continue
        to = (tx.get("to") or "").lower()
        if to:
            callers[to] = callers.get(to, 0) + 1
    if len(callers) > 100:
        state["callers"] = dict(sorted(callers.items(), key=lambda kv: -kv[1])[:50])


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
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Comptroller・市場・Liquidator 契約が読めない・一致しない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    note_callers(state, fresh)
    short = shortfalls(state)
    eps = state.setdefault("episodes", {})
    short_set = {b for b, _ in short}
    for b in [b for b in eps if b not in short_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    bnb_usd = native_price(state) if short else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    cands, revert_detail, positive_now = [], {}, 0
    # 不良債権や塵の借り手が毎回の枠を埋めないよう、だめだった借り手はしばらく飛ばす
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in short_set}
    state["skip"] = skip
    todo = [(b, sf) for b, sf in short if b not in skip][:MAX_CANDIDATES]
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            pair = pick_pair(positions_of(state, borrower), state["cf"], state["inc"], state.get("natives", ()))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["repay"] <= 0:
            fail(res, "price_unreliable")
            skip[borrower] = t0 + SKIP_DUST_SEC
            continue
        if pair["repay_usd"] < MIN_REPAY_USD:
            fail(res, "dust_skipped")
            skip[borrower] = t0 + SKIP_DUST_SEC
            continue
        if bnb_usd <= 0:
            fail(res, "price_unreliable", "BNB の価格が取れない")
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, borrower, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18, 4), "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
             "repay_usd": pair["repay_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pair["debt_price"], gas, gas_price, bnb_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼（fb_liq_moonwell_base と同じ形）。送り先は送る係（live/ai_live.py）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{borrower[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["m_debt"], pair["m_coll"], borrower, best["repay"], best["route"],
                                    min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    callers = state.get("callers", {})
    venues = state.get("venues") or {}
    res.update({
        "head": head, "comptroller": state.get("comptroller"), "liquidator_check": state.get("liquidator_check"),
        "markets": len(state["markets"]), "markets_skipped": state.get("markets_skipped", 0), "native_markets": len(state.get("natives", [])),
        "evidence_markets_match": [t for t in EVIDENCE_TARGETS if t in state["markets"]],
        "params": {"cf": state["cf"] / 1e18, "inc": state["inc"] / 1e18, "treasury_pct": state.get("treasury_pct"), "src": state.get("params_src")},
        "venue_factories": venues.get("factories", []), "evidence_pools_found": sum(len(v) for v in venues.get("pools", {}).values()),
        "borrowers": len(state.get("borrowers", {})), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"), "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "top_callers": sorted(callers.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": callers.get(EARNER, 0),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(bnb_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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


# VenusLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_venus_bsc.py が、今コンパイルした結果と一致することを確かめる）。
RUNTIME = "0x60806040526004361061009d575f3560e01c80638da5cb5b116100625780638da5cb5b14610172578063a03e4bc314610190578063c08c0e40146101af578063c5f40d4d146101ce578063d8fbc833146101fb578063fa461e33146100dc575f80fd5b80631b11d0ff146100a857806323a69e75146100dc5780632cebdeb2146100fd57806331f57072146101345780637a4e4ecf14610153575f80fd5b366100a457005b5f80fd5b3480156100b3575f80fd5b506100c76100c2366004611424565b61021a565b60405190151581526020015b60405180910390f35b3480156100e7575f80fd5b506100fb6100f636600461149b565b61028d565b005b348015610108575f80fd5b5060035461011c906001600160a01b031681565b6040516001600160a01b0390911681526020016100d3565b34801561013f575f80fd5b506100fb61014e3660046114ea565b61030d565b34801561015e575f80fd5b506100fb61016d366004611532565b610359565b34801561017d575f80fd5b505f5461011c906001600160a01b031681565b34801561019b575f80fd5b5060025461011c906001600160a01b031681565b3480156101ba575f80fd5b5060045461011c906001600160a01b031681565b3480156101d9575f80fd5b506101ed6101e8366004611571565b61039e565b6040519081526020016100d3565b348015610206575f80fd5b5060015461011c906001600160a01b031681565b6002545f906001600160a01b03163314158061023f57506001600160a01b0384163014155b8061024d5750600554600114155b1561026b57604051630d84beff60e31b815260040160405180910390fd5b61028086610279878261164d565b858561077d565b5060019695505050505050565b6006546001600160a01b0316331415806102b057506006546001600160a01b0316155b806102be5750600554600114155b156102dc57604051630d84beff60e31b815260040160405180910390fd5b5f8085136102ea57836102ec565b845b600754909150610306906001600160a01b03163383610b86565b5050505050565b6001546001600160a01b03163314158061032a5750600554600114155b1561034857604051630d84beff60e31b815260040160405180910390fd5b6103548384848461077d565b505050565b5f546001600160a01b03163314610383576040516330cd747160e01b815260040160405180910390fd5b5f5461039a9083906001600160a01b031683610b86565b5050565b5f80546001600160a01b031633146103c9576040516330cd747160e01b815260040160405180910390fd5b600554156103ea57604051633ef3337560e01b815260040160405180910390fd5b600383111561040c5760405163c4c321d160e01b815260040160405180910390fd5b5f886001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610449573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061046d9190611666565b905083158015906104c357506001600160a01b0381168585610490600182611688565b81811061049f5761049f61169b565b90506060020160400160208101906104b791906116af565b6001600160a01b031614155b156104e15760405163c4c321d160e01b815260040160405180910390fd5b60016005556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561052a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061054e91906116ca565b90505f828b8b8b8a8a60405160200161056c969594939291906116e1565b60405160208183030381529060405290508b60ff165f036105ed5760015460405163701195a160e11b81526001600160a01b039091169063e0232b42906105bb9086908c9086906004016117d1565b5f604051808303815f87803b1580156105d2575f80fd5b505af11580156105e4573d5f803e3d5ffd5b50505050610649565b8b60ff16600103610630576002546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906105bb90309087908d9087905f90600401611800565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa15801561068d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106b191906116ca565b90508281116106c0575f6106ca565b6106ca8382611688565b9450858510156106fc5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b5f600555801561071d575f5461071d9085906001600160a01b031683610b86565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b5f8080808061078e868801886118b6565b600454949950929750909550935091506107b39086906001600160a01b03168b610c6b565b60048054604051630c9fae0f60e31b81526001600160a01b03878116938201939093528483166024820152604481018c905285831660648201529116906364fd7078906084015f604051808303815f87803b158015610810575f80fd5b505af1158015610822573d5f803e3d5ffd5b505060045461083e92508791506001600160a01b03165f610c6b565b6040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610882573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108a691906116ca565b9050805f036108ca57604051631fc9a2c360e21b81525f60048201526024016106f3565b60405163db006a7560e01b8152600481018290525f906001600160a01b0386169063db006a75906024016020604051808303815f875af1158015610910573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061093491906116ca565b905080156109585760405163eeddaac560e01b8152600481018290526024016106f3565b47156109c35760035f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b1580156109ab575f80fd5b505af11580156109bd573d5f803e3d5ffd5b50505050505b5f6109cd86610e1e565b905083515f1480156109f15750876001600160a01b0316816001600160a01b031614155b15610a0f5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a53573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a7791906116ca565b90505f5b8551811015610ad557610aa8868281518110610a9957610a9961169b565b60200260200101518484610ee5565b9150858181518110610abc57610abc61169b565b6020908102919091010151604001519250600101610a7b565b506040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610b1a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b3e91906116ca565b90508c811015610b6b5760405163ba0e3cc360e01b815260048101829052602481018e90526044016106f3565b610b768a338f610c6b565b5050505050505050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610be191906119e8565b5f604051808303815f865af19150503d805f8114610c1a576040519150601f19603f3d011682016040523d82523d5f602084013e610c1f565b606091505b5091509150811580610c4d5750805115801590610c4d575080806020019051810190610c4b9190611a03565b155b1561030657604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610cc4916119e8565b5f604051808303815f865af19150503d805f8114610cfd576040519150601f19603f3d011682016040523d82523d5f602084013e610d02565b606091505b5091509150811580610d305750805115801590610d30575080806020019051810190610d2e9190611a03565b155b15610d4e57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d5c575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610db391906119e8565b5f604051808303815f865af19150503d805f8114610dec576040519150601f19603f3d011682016040523d82523d5f602084013e610df1565b606091505b509092509050811580610c4d5750805115801590610c4d575080806020019051810190610c4b9190611a03565b60408051600481526024810182526020810180516001600160e01b0316636f307dc360e01b17905290515f91829182916001600160a01b03861691610e6391906119e8565b5f60405180830381855afa9150503d805f8114610e9b576040519150601f19603f3d011682016040523d82523d5f602084013e610ea0565b606091505b5091509150818015610eb457506020815110155b610ec9576003546001600160a01b0316610edd565b80806020019051810190610edd9190611666565b949350505050565b5f811580610f085750826001600160a01b031684604001516001600160a01b0316145b15610f265760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f6e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f9291906116ca565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036110ce578551600680546001600160a01b039283166001600160a01b0319918216811790925560078054938916939091169290921790915563128acb08308387816110195773fffd8963efd1fc6a506488495d951d5263988d25611020565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611087573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110ab9190611a22565b5050600680546001600160a01b0319908116909155600780549091169055611348565b856020015160ff166001036111575785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa15801561112c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061115091906116ca565b92506112b0565b856020015160ff1660020361119e578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401611111565b856020015160ff16600303611297575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156111ee573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112129190611a5a565b50915091505f808461123757826001600160701b0316846001600160701b031661124c565b836001600160701b0316836001600160701b03165b90925090505f61125e896103e5611aa6565b90508061126d846103e8611aa6565b611277919061164d565b6112818383611aa6565b61128b9190611abd565b975050505050506112b0565b60405163c4c321d160e01b815260040160405180910390fd5b6112be85875f015186610b86565b5f80826112cc57845f6112cf565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561132f575f80fd5b505af1158015611341573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611390573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113b491906116ca565b6113be9190611688565b9695505050505050565b6001600160a01b03811681146113dc575f80fd5b50565b5f8083601f8401126113ef575f80fd5b50813567ffffffffffffffff811115611406575f80fd5b60208301915083602082850101111561141d575f80fd5b9250929050565b5f805f805f8060a08789031215611439575f80fd5b8635611444816113c8565b955060208701359450604087013593506060870135611462816113c8565b9250608087013567ffffffffffffffff81111561147d575f80fd5b61148989828a016113df565b979a9699509497509295939492505050565b5f805f80606085870312156114ae575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156114d2575f80fd5b6114de878288016113df565b95989497509550505050565b5f805f604084860312156114fc575f80fd5b83359250602084013567ffffffffffffffff811115611519575f80fd5b611525868287016113df565b9497909650939450505050565b5f8060408385031215611543575f80fd5b823561154e816113c8565b946020939093013593505050565b803560ff8116811461156c575f80fd5b919050565b5f805f805f805f8060e0898b031215611588575f80fd5b6115918961155c565b975060208901356115a1816113c8565b965060408901356115b1816113c8565b955060608901356115c1816113c8565b94506080890135935060a089013567ffffffffffffffff808211156115e4575f80fd5b818b0191508b601f8301126115f7575f80fd5b813581811115611605575f80fd5b8c6020606083028501011115611619575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561166057611660611639565b92915050565b5f60208284031215611676575f80fd5b8151611681816113c8565b9392505050565b8181038181111561166057611660611639565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156116bf575f80fd5b8135611681816113c8565b5f602082840312156116da575f80fd5b5051919050565b5f60a0820160018060a01b03808a1684526020818a1660208601526040828a1660408701526060838a16606088015260a060808801528488865260c0880190508995505f5b89811015611772578635611739816113c8565b8616825260ff61174a88870161155c565b16858301528387013561175c816113c8565b8616828501529582019590820190600101611726565b509d9c50505050505050505050505050565b5f5b8381101561179e578181015183820152602001611786565b50505f910152565b5f81518084526117bd816020860160208601611784565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6117f760608301846117a6565b95945050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611832908301856117a6565b905061ffff831660808301529695505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561187f5761187f611848565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156118ae576118ae611848565b604052919050565b5f805f805f60a086880312156118ca575f80fd5b85356118d5816113c8565b94506020868101356118e6816113c8565b94506040878101356118f7816113c8565b9450606088810135611908816113c8565b9450608089013567ffffffffffffffff80821115611924575f80fd5b818b0191508b601f830112611937575f80fd5b81358181111561194957611949611848565b611957868260051b01611885565b8181528681019250606090910283018601908d821115611975575f80fd5b928601925b818410156119d45784848f031215611990575f80fd5b61199861185c565b84356119a3816113c8565b81526119b085890161155c565b88820152868501356119c1816113c8565b818801528352928401929186019161197a565b809750505050505050509295509295909350565b5f82516119f9818460208701611784565b9190910192915050565b5f60208284031215611a13575f80fd5b81518015158114611681575f80fd5b5f8060408385031215611a33575f80fd5b505080516020909101519092909150565b80516001600160701b038116811461156c575f80fd5b5f805f60608486031215611a6c575f80fd5b611a7584611a44565b9250611a8360208501611a44565b9150604084015163ffffffff81168114611a9b575f80fd5b809150509250925092565b808202811582820484141761166057611660611639565b5f82611ad757634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212207b1937dc1e1d33c71152c625b8ec6637680be36c1c99f562b70e4a81447843ab64736f6c63430008180033"
