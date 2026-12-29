"""fb_redeem_base_6b29：Base の Liquity v1 型 TroveManager 0x6b2983e7…029d の「償還の裁定」を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-18、定期の bot 作り。種類は清算ではなく「ステーブルの価格ずれ・償還」）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/event_ledger.json、12-18 07:12 JST の版の top）：
  契約 0x6b2983e7d345eea1c385468bc110df94eba4029d（Base）。Redemption(uint256,uint256,uint256,uint256)
  （Liquity v1 の TroveManager が償還のたびに出すイベント）が 24 時間で 13 件。相手の関数は TroveManager.redeemCollateral(
  uint256,address,address,address,uint256,uint256,uint256)（Liquity v1 の公開の償還。ステーブルを額面 1 ドルで担保の ETH に替える）。
  ※ 弱い根拠：台帳のこの 1 行だけ。13 件は 4 秒の間（first 1797519276・last 1797519280）に固まっていて、送り主・証拠の取引は
    台帳に無い（actors 0・sampled 0）。この作業場からはチェーンも探索ページも読めず、プロトコルの名前・ステーブル・担保は未確認。
    だから決め打ちで書かず、サーバーで TroveManager と償還者の受領書を読んで確かめる（償還者・買ったプール・手取りを earner_stats に出す）。
    証拠の取引は単位が見つけて evidence_txs に出す。前提が外れていれば shape・earner_verdict に出る。
やること（1 回 = 60 秒ごと）：
  1. TroveManager の Redemption のログを新しい側へ読み、取引を待ち行列に入れる。受領書から、焼かれたステーブル（Transfer → 0x0 が
     償還額と同じ）・償還者・同じ取引でステーブルを買ったプール・相手の手取り（受け取った ETH − 払った WETH）を覚える。
  2. TroveManager の形を読む（sortedTroves・priceFeed・ステーブル・MCR・ガス補償・最小の負債）。読めなければ shape に理由を出して終わる。
  3. ステーブルのプールを探す（相手が使ったプール ＋ Uniswap v3・Aerodrome の集中流動性・Aerodrome の旧プール・Uniswap v2 の factory）。
     ルートは WETH → ステーブル、または WETH → USDC → ステーブル。
  4. FlashRedeemArb（live/Contract.sol、未デプロイ）の実行後バイトコードを state override で仮のアドレスに置き、
     redeem(amount, route, plan, 1) で試算する。＝ WETH を借りる → ステーブルを買う → 償還して ETH を受け取る → 包む → 返す →
     利益が無ければ取り消す、の全部を 1 回で。償還のヒント（最初の Trove・一部償還の NICR）は Liquity の HintHelpers と同じ式で出す。
  5. 利益は借りた通貨（WETH）そのもので数える。オラクルの評価額では数えない（価格フィードは、プロトコル自身が使う
     ヒントの式を写すためだけに読む）。ドルにするのはガス代と比べるためだけ。
  6. ガス後プラスなら sim_positive_step に数え（同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  7. 相手が裁定の償還をしたとき、こちらが先にガス後プラスを見ていたか（won_race / lost_race / unknown）を記録する。
割り込み（サンドイッチ・フロントラン）はしない。読むのは確定した取引の受領書といまの状態だけ。未確定の取引は見ない。
自己完結（他の bot を import しない）。試算の作りは fb_arb_cycle_base_8a7c と同じ（写し。import はしない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_redeem_base_6b29"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

# ---------- 相手とチェーンの設定 ----------
TROVE_MANAGER = "0x6b2983e7d345eea1c385468bc110df94eba4029d"   # 台帳の addr（Redemption を出している契約）
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"          # Morpho Blue（Base）。flashLoan は手数料なし
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
WETH_USDC_POOL = "0xd0b53d9277642d899df5c87a3966a349a798f224"  # Uniswap v3 WETH/USDC 0.05%（リポジトリのほかの単位と同じ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# プールを探す factory（リポジトリのほかの単位と同じアドレス）：(名前, アドレス, 種類, 引数の型, 引数の値の一覧)
FACTORIES = (
    ("uniswap_v3", "0x33128a8fC17869897dcE68Ed026d694621f6FDfD", 0, "getPool(address,address,uint24)", ("uint24", (100, 500, 3000, 10000))),
    ("slipstream", "0x5e7BB104d84c7CB9B682AaC2F3d509f5F406809A", 0, "getPool(address,address,int24)", ("int24", (1, 50, 100, 200))),
    ("aerodrome_v2", "0x420DD381b31aEf6683db6B902084cB0FFECe40Da", 4, "getPool(address,address,bool)", ("bool", (True, False))),
    ("uniswap_v2", "0x8909Dc15e40173Ff4699343b6eB8132c65e18eC6", 3, "getPair(address,address)", None),
    # 12-23：Aerodrome の集中流動性の工場は 3 つある。前は 1 つ目だけ。深いプールの多くは 2 つ目、相手が USDL を買ったプールは 3 つ目
    ("slipstream2", "0x9cb220581b91b0c83223012fe69688b92ad07a76", 0, "getPool(address,address,int24)", ("int24", (1, 10, 50, 100, 200))),
    ("slipstream3", "0xade65c38cd4849adba595a4323a8c7ddfe89716a", 0, "getPool(address,address,int24)", ("int24", (1, 10, 50, 100, 200))),
)
# 相手が USDL を買ったプール（RPC の答え fb-20261218-1735-redeem-base-6b29-shape2：コードは 0x942e97a4… への最小プロキシ、
# token0 = USDL 0x78e8cf65…6414、token1 = USDC、fee() = 500、factory() = 0xade65c38…716a。相手の契約 0x0de33e0b は
# swap(address,bool,int256,uint160,bytes)（0x128acb08）で呼び、uniswapV3SwapCallback（0xfa461e33）で払っている ＝ 種類 0）。
# 上の factory の表には無い factory なので、ステーブルが USDL のときだけ最初から候補に入れる。
KNOWN_POOLS = {"0x78e8cf657742e10eac8f64007615aa741fc76414": {"0xf0d64b4fe5d2619a3adbe2734ad0584fc54bed88": [0, USDC]}}
PRICE_URL = "https://coins.llama.fi/prices/current/coingecko:ethereum"
L1_FEE_USD = 0.001        # L1 に載せる分。12-22：Base の自分の受領書 6 件の l1Fee は最大 1.04e-8 ETH（約 0.000015 ドル）。前の 0.02 は多すぎた
LOG_CHUNK = 10000            # 1 回の eth_getLogs の幅（断られたら半分にする）
FWD_START = 60_000           # 最初にさかのぼる幅（Base は 1 ブロック 2 秒 ＝ 約 33 時間。台帳の 13 件は作成時点で約 7 時間前）

DRY_ADDR = "0x00000000000000000000000000000000000fb6b2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MIN_CHUNK = 500
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 4
MAX_RECEIPTS = 4          # 1 回に読む受領書の数（新しい順）
MAX_QUEUE = 200
RECEIPT_TRIES = 5         # 受領書が空の取引を読み直す回数の上限
MAX_POOLS = 40            # 覚えておくステーブルのプールの数
MAX_ROUTES = 6            # 1 回に見積もるルートの数（相手が使ったプールを先に）
WALK = 6                  # 償還の順に読む Trove の数（担保率の低い方から）
SIZES_WEI = (2 * 10 ** 16, 15 * 10 ** 16, 10 ** 18)     # 借りる WETH：0.02・0.15・1
# 12-23 監査：上の 3 つだけだと、間の量が得な回を小さく取っていた（12-23 05:41、ブロック 73908593 は 0.02 で 0.08 ドル、0.125 なら 0.57 ドル）。
# 割安が見えたときだけ間の量も見積もり、見込みの良い FINE_KEEP 個を試す（割安でない間の読み取りは増えない）
FINE_WEI = tuple(x * 10 ** 15 for x in (35, 60, 90, 125, 200, 300, 450, 700))
FINE_KEEP, QUOTE_CHUNK = 3, 18         # 見積もりは 1 回の eth_call に 18 通りまで（今までの最大 = ルート 6 × 大きさ 3 と同じ）
SWAP_MARGIN_BPS = 5       # 買えた量のうち償還に回す割合の余裕（送るまでにプールが少し動いても SwapShort にならないように）
MAX_ITER = 10             # redeemCollateral の maxIterations
MAX_FEE = 10 ** 18        # maxFeePercentage（上限いっぱい。損は契約の「WETH が増えなければ取り消し」で止める）
POOLS_TTL = 3600          # factory を引き直す間隔
EPISODE_GAP_SEC = 600     # 同じ機会のプラスを数え直すまでの間
GAS_FALLBACK = 900_000
PRICE_TTL = 300

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


def topic(sig):
    return "0x" + kec(sig.encode()).hex()


T_REDEMPTION = topic("Redemption(uint256,uint256,uint256,uint256)")
T_TRANSFER = topic("Transfer(address,address,uint256)")
T_V3 = topic("Swap(address,address,int256,int256,uint160,uint128,int24)")                    # Uniswap v3 型・Aerodrome の集中流動性・Algebra
T_PCS3 = topic("Swap(address,address,int256,int256,uint160,uint128,int24,uint128,uint128)")  # Pancake v3
T_V2 = topic("Swap(address,uint256,uint256,uint256,uint256,address)")                        # Uniswap v2 型
T_SOLIDLY = topic("Swap(address,address,uint256,uint256,uint256,uint256)")                   # Solidly 型（Aerodrome の旧プール）
SWAP_KIND = {T_V3: 0, T_PCS3: 0, T_V2: 3, T_SOLIDLY: 4}
HOP = "(address,uint8,address)[]"
PLAN = "(address,address,uint256,address,address,address,uint256,uint256,uint256)"
REDEEM_TYPES = ["uint256", HOP, PLAN, "uint256"]
S_REDEEM = sel("redeem(uint256," + HOP + "," + PLAN + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_TOKEN0 = sel("token0()")
S_TOKEN1 = sel("token1()")
S_GETLAST = sel("getLast()")
S_GETPREV = sel("getPrev(address)")
S_ICR = sel("getCurrentICR(address,uint256)")
S_DEBTCOLL = sel("getEntireDebtAndColl(address)")
S_RATE = sel("getRedemptionRateWithDecay()")
S_FETCH = sel("fetchPrice()")
S_LASTGOOD = sel("lastGoodPrice()")
# TroveManager の形：何を読むか → 試す関数の名前（フォークで名前が違うことがあるので順に試す）
GETTERS = {
    # 12-18 18:00：0x6b2983e7 は NAME() が "VaultManager" の名前違いのフォーク（Trove → Vault、LUSD → USDL）。
    # RPC の答え fb-20261218-1648-redeem-base-6b29-shape の eth_getCode（23,205 バイト）の関数番号を手元の keccak で当てた：
    # sortedVaults() 0x7165f24f・usdlToken() 0x8fef276e・USDL_GAS_COMPENSATION() 0x44a4a3af がコードにあり、sortedTroves()・lusdToken() は無い。
    # redeemCollateral（0xbcd37526）・getCurrentICR・getEntireDebtAndColl・getRedemptionRateWithDecay・MCR・MIN_NET_DEBT・priceFeed は Liquity v1 と同じ番号。
    "sorted": ("sortedTroves()", "sortedVaults()"),
    "feed": ("priceFeed()",),
    "stable": ("lusdToken()", "usdlToken()", "debtToken()", "stableToken()", "usdToken()"),
    "mcr": ("MCR()",),
    "gas_comp": ("LUSD_GAS_COMPENSATION()", "USDL_GAS_COMPENSATION()", "DEBT_GAS_COMPENSATION()", "GAS_COMPENSATION()"),
    "min_net": ("MIN_NET_DEBT()",),
}
E_QUOTE = "0x" + sel("Quote(uint256)").hex()
E_REPAY = "0x" + sel("RepayShort(uint256,uint256)").hex()
E_STRING = "0x08c379a0"       # Error(string)：プロトコルの require の文
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    E_REPAY: ("sim_revert_swap", "RepayShort"),
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("RedeemShort(uint256,uint256)").hex(): ("sim_revert_protocol", "RedeemShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("BadCallback()").hex(): ("sim_revert_protocol", "BadCallback"),
}
NAME_KIND = {name: kind for kind, name in REVERT_KIND.values()}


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
        # 中継の接続切れ（Connection reset）は 1 回だけ新しい接続でやり直す（fb_liq_moonwell_base 12-18 05:00 と同じ）
        time.sleep(0.2)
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


def try_aggregate(calls, override=None):
    part = [(c[0], bytes(c[1])) for c in calls]
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), override=override)
    return decode(["(bool,bytes)[]"], ret)[0]


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0, signed=False):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big", signed=signed)


def enc_addr(a):
    return encode(["address"], [a])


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


def revert_name(d):
    """リバートのデータ（0x…）→ 細かい名前。プロトコルの require の文はそのまま（先頭 60 字）。"""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]][1]
    if d[:10] == E_STRING:
        try:
            return "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "req:?"
    return d[:10] if len(d) >= 10 else "revert_no_data"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", revert_name(d)
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- 試算する取引 ----------

def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・weth は slot 0・1・2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(owner), slot(1): word(MORPHO), slot(2): word(WETH)}}}


def make_plan(stable, amount=0, hints=None):
    """契約に渡す償還の中身。amount が 0 なら見積もりだけ（契約は Quote で買えた量を返して取り消す）。"""
    h = hints or {}
    return (TROVE_MANAGER, stable, amount, h.get("first", ZERO), h.get("upper", ZERO), h.get("lower", ZERO),
            h.get("nicr", 0), MAX_ITER, MAX_FEE)


def redeem_data(amount, route, plan, min_profit=1):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（WETH → … → ステーブル）。"""
    return S_REDEEM + encode(REDEEM_TYPES, [amount, [tuple(h) for h in route], tuple(plan), min_profit])


def net_usd(profit_usd, gas, gas_price_wei, eth_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return cost, profit_usd - cost


def min_profit_for(profit, cost_usd, eth_usd):
    """本番の minProfit（WETH の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    gas_units = int(cost_usd * 1.5 / eth_usd * 10 ** 18) if eth_usd > 0 else 0
    return max(1, min(profit, max(profit // 2, gas_units)))


def eth_price(state, now):
    """ETH のドル価格（ガス代と見比べる用。5 分おきに読み直す）。読めなければ前の値、無ければ 0。"""
    c = state.get("eth_px") or {}
    if c.get("v") and now - c.get("t", 0) < PRICE_TTL:
        return c["v"]
    try:
        v = float(SESSION.get(PRICE_URL, timeout=10).json()["coins"]["coingecko:ethereum"]["price"])
        if 50 < v < 100000:
            state["eth_px"] = {"v": v, "t": now}
            return v
    except Exception:  # noqa: BLE001
        pass
    return float(c.get("v") or 0.0)


def plan_hints(tail, price, amount, cfg):
    """償還のヒント。Liquity v1 の HintHelpers.getRedemptionHints と同じ式（担保率の低い Trove から順に償還される）。
    tail は担保率の低い方から読んだ Trove の一覧 [{addr, icr, debt, coll}]。
    → {first, upper, lower, nicr, amount（実際に償還できる量）, full（全額償還される Trove の数）, partial} か None。"""
    gas_comp, min_net, mcr = int(cfg.get("gas_comp") or 0), int(cfg.get("min_net") or 0), int(cfg.get("mcr") or 0)
    i = 0
    while i < len(tail) and tail[i]["icr"] < mcr:       # 担保率が最低ラインより低い Trove は償還されない（清算の対象）
        i += 1
    if i >= len(tail) or price <= 0 or amount <= 0:
        return None
    out = {"first": tail[i]["addr"], "upper": ZERO, "lower": ZERO, "nicr": 0, "full": 0, "partial": False}
    remaining = amount
    while i < len(tail) and remaining > 0:
        t = tail[i]
        net = t["debt"] - gas_comp
        if net <= 0:
            return None
        if net > remaining:
            if net > min_net:
                lot = min(remaining, net - min_net)
                new_coll = t["coll"] - lot * 10 ** 18 // price
                new_debt = t["debt"] - lot                       # ガス補償を含む負債（HintHelpers の compositeDebt）
                if new_coll <= 0 or new_debt <= 0:
                    return None
                out["nicr"] = new_coll * 10 ** 20 // new_debt
                # 並べ直しのヒント：1 つ上（担保率が高い側）の Trove。無効でも SortedTroves が自分で探す（ガスが増えるだけ）
                out["upper"] = out["lower"] = tail[i + 1]["addr"] if i + 1 < len(tail) else ZERO
                out["partial"] = True
                remaining -= lot
            break
        remaining -= net
        out["full"] += 1
        i += 1
    out["amount"] = amount - remaining
    return out if out["amount"] > 0 else None


# ---------- 相手の取引から覚える ----------

def swap_pools(logs):
    """スワップのログを出したプールの一覧（token0・token1 を読むため）。"""
    return sorted({lg["address"].lower() for lg in logs if (lg.get("topics") or [""])[0] in SWAP_KIND})


def parse_swaps(logs, pool_tokens):
    """受領書のログ → スワップの一覧 [{pool, kind, tin, tout, ain, aout}]（読めないプールは飛ばす）。"""
    swaps = []
    for lg in sorted(logs, key=lambda x: int(x.get("logIndex", "0x0"), 16)):
        t0 = (lg.get("topics") or [""])[0]
        if t0 not in SWAP_KIND:
            continue
        pool = lg["address"].lower()
        toks = pool_tokens.get(pool)
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        kind = SWAP_KIND[t0]
        if not toks or len(d) < (64 if kind == 0 else 128):
            continue
        if kind == 0:
            n0, n1 = word_int(d, 0, True), word_int(d, 1, True)          # プールから見た入り（＋）・出（−）
        else:
            n0, n1 = word_int(d, 0) - word_int(d, 2), word_int(d, 1) - word_int(d, 3)
        if n0 > 0 > n1:
            swaps.append({"pool": pool, "kind": kind, "tin": toks[0], "tout": toks[1], "ain": n0, "aout": -n1})
        elif n1 > 0 > n0:
            swaps.append({"pool": pool, "kind": kind, "tin": toks[1], "tout": toks[0], "ain": n1, "aout": -n0})
    return swaps


def learn(receipt, pool_tokens, eth_usd):
    """償還の受領書 → {redemptions, stable, redeemer, eth_out, weth_in, usdc_in, pools, gross_usd, kind} か (None, 理由)。
    kind：arb ＝ 同じ取引でステーブルを買っている、redeem_only ＝ 償還だけ（手持ちのステーブル）。"""
    logs = receipt.get("logs") or []
    if int(receipt.get("status") or "0x1", 16) != 1:
        return None, "reverted"
    reds = []
    for lg in logs:
        t = lg.get("topics") or []
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if t and t[0] == T_REDEMPTION and lg.get("address", "").lower() == TROVE_MANAGER and len(d) >= 128:
            reds.append((word_int(d, 0), word_int(d, 1), word_int(d, 2), word_int(d, 3)))
    if not reds:
        return None, "no_redemption"
    actual = {r[1] for r in reds}
    stable = redeemer = None
    for lg in logs:
        t = lg.get("topics") or []
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        # ステーブルは償還者から焼かれる：Transfer(償還者 → 0x0, 償還額)
        if len(t) >= 3 and t[0] == T_TRANSFER and int(t[2], 16) == 0 and len(d) >= 32 and word_int(d) in actual:
            stable, redeemer = lg["address"].lower(), "0x" + t[1][-40:].lower()
            break
    out = {"redemptions": len(reds), "stable": stable, "redeemer": redeemer, "eth_out": sum(r[2] - r[3] for r in reds),
           "stable_in": sum(r[1] for r in reds), "weth_in": 0, "usdc_in": 0, "pools": {}, "gross_usd": None, "kind": "redeem_only"}
    if stable:
        for s in parse_swaps(logs, pool_tokens):
            if stable in (s["tin"], s["tout"]):
                out["pools"][s["pool"]] = [s["kind"], s["tin"] if s["tout"] == stable else s["tout"]]
            if s["tout"] == stable:
                out["kind"] = "arb"
            if s["tin"] == WETH:
                out["weth_in"] += s["ain"]
            elif s["tin"] == USDC and s["tout"] == stable:
                out["usdc_in"] += s["ain"]
    if out["kind"] == "arb" and eth_usd > 0 and (out["weth_in"] or out["usdc_in"]):
        paid = out["weth_in"] / 1e18 * eth_usd if out["weth_in"] else out["usdc_in"] / 1e6
        out["gross_usd"] = round(out["eth_out"] / 1e18 * eth_usd - paid, 6)
    return out, None


def scan(state, head, res):
    """TroveManager の Redemption のログを新しい側へ読み、取引を待ち行列（新しい順に処理する）に入れる。"""
    tip = max(0, head - LOG_LAG)
    q = state.setdefault("queue", [])
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    seen = {x[0] for x in q}
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": TROVE_MANAGER, "topics": [T_REDEMPTION]}], 30) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in seen:
                seen.add(h)
                q.append([h, int(lg["blockNumber"], 16)])
        state["fwd"] = to + 1
    q.sort(key=lambda x: -x[1])
    if len(q) > MAX_QUEUE:
        del q[MAX_QUEUE:]


def read_pool_tokens(state, pools):
    """プールの token0・token1 を読んで覚える（読めないプールは入れない）。"""
    known = state.setdefault("pool_tokens", {})
    need = [p for p in pools if p not in known]
    if need:
        ret = try_aggregate([(p, s) for p in need for s in (S_TOKEN0, S_TOKEN1)])
        for i, p in enumerate(need):
            (ok0, r0), (ok1, r1) = ret[2 * i], ret[2 * i + 1]
            if ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32:
                known[p] = [word_addr(r0[:32]), word_addr(r1[:32])]
        if len(known) > 200:
            for p in list(known)[:len(known) - 200]:
                known.pop(p)
    return known


def process_queue(state, res, eth_usd):
    """待ち行列の取引の受領書を読み、ステーブル・プール・相手の手取りを覚える。→ 相手の償還の出来事の一覧"""
    q = state.get("queue", [])
    stats = state.setdefault("stats", {"txs": 0, "redemptions": 0, "arb": 0, "redeem_only": 0})
    events = []
    todo, state["queue"] = q[:MAX_RECEIPTS], q[MAX_RECEIPTS:]
    for h, blk0, *n in todo:                          # n：受領書が空だった回数（まだ無ければ付かない）
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
            if not rc and sum(n) + 1 < RECEIPT_TRIES:      # 12-27：遅れた提供元は空を返す。捨てずに次の回にもう一度
                state["queue"].append([h, blk0, sum(n) + 1])
                continue
            if not rc:
                stats["no_receipt"] = stats.get("no_receipt", 0) + 1
                continue
            got, why = learn(rc, read_pool_tokens(state, swap_pools(rc.get("logs") or [])), eth_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "receipt:" + str(e)[:120])
            state["queue"].append([h, blk0, *n])  # 次の回にもう一度
            continue
        if got is None:
            stats[why] = stats.get(why, 0) + 1
            continue
        blk = int(rc.get("blockNumber") or "0x0", 16)
        stats["txs"] += 1
        stats["redemptions"] += got["redemptions"]
        stats[got["kind"]] += 1
        stats["eth_out"] = round(stats.get("eth_out", 0.0) + got["eth_out"] / 1e18, 6)
        gas_usd = int(rc.get("gasUsed") or "0x0", 16) * int(rc.get("effectiveGasPrice") or "0x0", 16) / 1e18 * eth_usd
        their_net = None if got["gross_usd"] is None else round(got["gross_usd"] - gas_usd, 6)
        if their_net is not None:
            stats["earner_net_usd"] = round(stats.get("earner_net_usd", 0.0) + their_net, 6)
            stats["earner_net_n"] = stats.get("earner_net_n", 0) + 1
        if got["stable"]:
            state["stable_seen"] = got["stable"]
            learned = state.setdefault("learned_pools", {})
            for p, v in got["pools"].items():
                learned.pop(p, None)
                learned[p] = v                    # 新しく見たものを後ろへ
            for p in list(learned)[:max(0, len(learned) - MAX_POOLS)]:
                learned.pop(p)
        for who, key in (((rc.get("from") or "").lower(), "senders"), (got["redeemer"] or "", "redeemers"), ((rc.get("to") or "").lower(), "called")):
            if not who:
                continue
            by = state.setdefault(key, {})
            by[who] = by.get(who, 0) + 1
            if len(by) > 60:
                state[key] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:30])
        ev = state.setdefault("evidence", [])
        ev.append({"tx": h, "block": blk, "kind": got["kind"], "net_usd": their_net})
        state["evidence"] = sorted(ev, key=lambda x: -x["block"])[:5]
        events.append({"block": blk, "tx": h, "index": int(rc.get("transactionIndex") or "0x0", 16), "kind": got["kind"], "their_net_usd": their_net})
    return events


def judge_races(state, events, res):
    """相手の裁定の償還と見比べる：その前にこちらがガス後プラスを見ていた → won_race、
    試算はしていたのにプラスを見ていなかった（相手は買って償還して手取りプラス）→ lost_race、
    償還だけ（裁定でない）・相手の手取りがプラスでない・試算より前の出来事 → unknown。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    ep = state.get("episode")
    for ev in sorted(events, key=lambda e: e["block"]):
        rival = ev["kind"] == "arb" and (ev["their_net_usd"] or 0) > 0      # 12-27：勝ちも、手取りがプラスの裁定とだけ見比べる（ほかは unknown。見ていたプラスは残す）
        if rival and ep and ep["block"] < ev["block"] <= ep.get("gone_block", ev["block"]):
            race["won_race"] += 1
            state.setdefault("won", []).append({"our_block": ep["block"], "their_block": ev["block"], "their_index": ev["index"],
                                               "their_tx": ev["tx"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            state.pop("episode", None)
            ep = None
        elif rival and 0 < state.get("sim_block", 0) < ev["block"]:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


# ---------- TroveManager の形・プール・Trove の並び ----------

def discover(state):
    """TroveManager の形を読む（1 回読めたら覚える）。→ (cfg, 足りないものの一覧)"""
    cfg = state.get("cfg")
    if not cfg or cfg.get("missing"):
        names = [(k, n) for k, ns in GETTERS.items() for n in ns]
        ret = try_aggregate([(TROVE_MANAGER, sel(n)) for _, n in names])
        cfg = {}
        for (k, n), (ok, r) in zip(names, ret):
            if k in cfg or not ok or len(r) < 32:
                continue
            v = word_addr(r[:32]) if k in ("sorted", "feed", "stable") else str(word_int(r))
            if v not in (ZERO, "0") or k in ("gas_comp", "min_net"):
                cfg[k] = v
                cfg[k + "_fn"] = n
        cfg["missing"] = [k for k in ("sorted", "feed", "mcr") if k not in cfg]
        state["cfg"] = cfg
    # ステーブル：TroveManager が名乗るもの。無ければ償還の受領書で焼かれたトークン
    stable = cfg.get("stable") or state.get("stable_seen")
    missing = list(cfg["missing"]) + ([] if stable else ["stable"])
    return dict(cfg, stable=stable), missing


def find_pools(state, stable, now):
    """ステーブルのプールを factory から探す（1 時間おき）。→ {プール: [種類, 相手の通貨]}"""
    c = state.get("factory_pools") or {}
    if c.get("stable") == stable and now - c.get("t", 0) < POOLS_TTL:
        return c["pools"]
    calls, meta = [], []
    for q in (WETH, USDC):
        for _, fac, kind, sig, extra in FACTORIES:
            for v in (extra[1] if extra else (None,)):
                args = encode(["address", "address"] + ([extra[0]] if extra else []), [stable, q] + ([v] if extra else []))
                calls.append((fac, sel(sig) + args))
                meta.append((kind, q))
    pools = {}
    for (kind, q), (ok, r) in zip(meta, try_aggregate(calls)):
        if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO:
            pools[word_addr(r[:32])] = [kind, q]
    state["factory_pools"] = {"stable": stable, "t": now, "pools": pools}
    return pools


def build_routes(stable, learned, found):
    """WETH → ステーブルのルートの一覧（相手が使ったプールを先に。新しく見たものほど先）。"""
    routes, seen = [], set()
    for pool, (kind, other) in list(reversed(list((learned or {}).items()))) + list((found or {}).items()):
        if pool in seen or pool == WETH_USDC_POOL or kind not in (0, 3, 4):
            continue
        seen.add(pool)
        if other == WETH:
            routes.append([[pool, kind, stable]])
        elif other == USDC:
            routes.append([[WETH_USDC_POOL, 0, USDC], [pool, kind, stable]])
    return routes[:MAX_ROUTES]


def read_price(cfg):
    """プロトコルが償還に使う ETH の価格（1e18）。ヒントの式を写すためだけに使う（利益は数えない）。"""
    for s in (S_FETCH, S_LASTGOOD):
        try:
            v = word_int(call(cfg["feed"], s))
            if v > 0:
                return v
        except Exception:  # noqa: BLE001
            continue
    return 0


def read_tail(cfg, price):
    """償還される順（担保率の低い方から）に Trove を WALK 個まで読む。
    12-23 監査：1 個ずつたどると 7 往復かかる。前の回の並びをまとめて 1 回で読み、つながりが今も同じならそれを使う。"""
    known = cfg.get("tail_known") or []
    if known:
        q = [(cfg["sorted"], S_GETLAST)] + [x for a in known for x in (
            (cfg["sorted"], S_GETPREV + enc_addr(a)), (TROVE_MANAGER, S_ICR + encode(["address", "uint256"], [a, price])), (TROVE_MANAGER, S_DEBTCOLL + enc_addr(a)))]
        ret = try_aggregate(q)
        if all(ok and len(r) >= 32 for ok, r in ret) and all(len(ret[3 + 3 * i][1]) >= 64 for i in range(len(known))):
            links = [word_addr(ret[0][1][:32])] + [word_addr(ret[1 + 3 * i][1][:32]) for i in range(len(known) - 1)]
            if links == known:
                return [{"addr": a, "icr": word_int(ret[2 + 3 * i][1]), "debt": word_int(ret[3 + 3 * i][1], 0), "coll": word_int(ret[3 + 3 * i][1], 1)}
                        for i, a in enumerate(known)]
    out = []
    cur = word_addr(call(cfg["sorted"], S_GETLAST)[:32])
    for _ in range(WALK):
        if cur == ZERO:
            break
        (ok0, r0), (ok1, r1), (ok2, r2) = try_aggregate([
            (cfg["sorted"], S_GETPREV + enc_addr(cur)),
            (TROVE_MANAGER, S_ICR + encode(["address", "uint256"], [cur, price])),
            (TROVE_MANAGER, S_DEBTCOLL + enc_addr(cur))])
        if not (ok0 and ok1 and ok2) or len(r0) < 32 or len(r1) < 32 or len(r2) < 64:
            break
        out.append({"addr": cur, "icr": word_int(r1), "debt": word_int(r2, 0), "coll": word_int(r2, 1)})
        cur = word_addr(r0[:32])
    return out


# ---------- 試算 ----------

def quote(routes, stable, sizes=None, first=None, answers=None):
    """見積もり：ルート × 大きさをまとめて 1 回の eth_call（owner を Multicall3 にした state override）。
    契約は WETH を借りてステーブルを買ったところで Quote(買えた量) を返して取り消す。→ {(ルートの番号, 借りる額): 買えた量}"""
    # first：同じ eth_call の先頭で一緒に読むもの（価格・手数料。往復を減らす）。答えは answers に入れる
    calls, idx = [], []
    for i, route in enumerate(routes):
        for amt in sizes or SIZES_WEI:
            calls.append((DRY_ADDR, redeem_data(amt, route, make_plan(stable))))
            idx.append((i, amt))
    out, reverts = {}, {}
    parts = [calls[i:i + QUOTE_CHUNK] for i in range(0, len(calls), QUOTE_CHUNK)]
    got = []
    for n, p in enumerate(parts):
        head = list(first or []) if n == 0 else []
        ret = try_aggregate(head + p, override=dry_override(MULTICALL3))
        if head:
            answers.extend(ret[:len(head)])
        got += ret[len(head):]
    for key, (ok, ret) in zip(idx, got):
        d = "0x" + bytes(ret).hex()
        if not ok and d[:10] == E_QUOTE and len(ret) >= 36 and word_int(ret[4:]) > 0:
            out[key] = word_int(ret[4:])
        else:
            n = revert_name(d)
            reverts[n] = reverts.get(n, 0) + 1
    return out, reverts


def simulate(cands):
    """本番で送るのと同じ形（仮の owner から直接。借りる → 買う → 償還 → 包む → 返す）で、候補を 1 つずつ eth_call する。
    まとめて 1 回にしないのは、通った候補が Trove の並びを変えて、後ろの候補のヒントを古くするから。
    → 候補ごとの {"profit": WETH の利益 か None, "gap_bps": 返すのに足りない分（bps）か None, "revert": 名前, "kind": 理由コード}"""
    out = []
    for c in cands:
        o = {"profit": None, "gap_bps": None, "revert": None, "kind": None}
        try:
            o["profit"] = decode(["uint256"], call(DRY_ADDR, redeem_data(c["amount"], c["route"], c["plan"]), frm=DRY_OWNER, override=dry_override()))[0]
        except Exception as e:  # noqa: BLE001
            o["kind"], o["revert"] = classify_revert(e)
            d = e.data if isinstance(e, RpcError) else ""
            if d[:10] == E_REPAY and len(d) >= 138:
                got, need = int(d[10:74], 16), int(d[74:138], 16)
                o["gap_bps"] = round((need - got) * 10000 / c["amount"], 2)
        out.append(o)
    return out


def estimate_gas(c):
    """いちばん得な候補のガスの見積もり。→ (ガス, 出どころ)"""
    data = redeem_data(c["amount"], c["route"], c["plan"])
    try:
        return int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def verdict(stats):
    """相手が「買って償還する裁定」かどうか（この単位の前提）を、読んだ受領書の数で言う。"""
    n, a = stats.get("txs", 0), stats.get("arb", 0)
    if n < 3:
        return "まだ分からない"
    if a == 0:
        return "償還だけ（同じ取引でステーブルを買っていない。裁定の形跡なし）"
    if stats.get("earner_net_n") and stats.get("earner_net_usd", 0) <= 0:
        return "裁定の形だが相手の手取りはマイナス"
    return "裁定あり"


# 12-20 オーナー指示「全ての bot が同じブロックに届くように」：本番の単位は新しいブロックごとに動く（runner の fast）。
# 稼ぎ手の受領書を読む・見比べる部分（scan・process_queue・judge_races）は急がないので STUDY_EVERY_SEC に 1 回だけ。
# 毎ブロックは見積もり・試算・依頼だけにして回を短くする（前は毎回 4.6 秒）
STUDY_EVERY_SEC = 30


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    eth_usd = eth_price(state, t0)
    if t0 - state.get("study_t", 0) >= STUDY_EVERY_SEC:
        state["study_t"] = t0
        scan(state, head, res)
        events = process_queue(state, res, eth_usd)
        race = judge_races(state, events, res)
        state["race_last"] = race
    else:
        events, race = [], state.get("race_last")
    stats = state.get("stats", {})
    top = lambda key: sorted((state.get(key) or {}).items(), key=lambda kv: -kv[1])[:3]  # noqa: E731
    res.update({
        "head": head, "queue": len(state.get("queue", [])), "earner_stats": stats, "earner_verdict": verdict(stats),
        "earner_seen": stats.get("txs", 0), "top_senders": top("senders"), "top_redeemers": top("redeemers"), "top_called": top("called"),
        "evidence_txs": state.get("evidence", []), "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk", LOG_CHUNK)},
        "earner_events": len(events), "race": race, "race_cum": state.get("race_cum"), "won_examples": state.get("won", [])[-3:],
        "eth_usd": round(eth_usd, 2), "sim_positive_now": 0, "best_gap_bps": None,
    })
    cfg, missing = discover(state)
    res["shape"] = {k: v for k, v in cfg.items() if k != "missing"}
    if missing:
        res["shape_verdict"] = "TroveManager の形が読めない：" + ",".join(missing)
        fail(res, "no_opportunity", res["shape_verdict"])
        return
    res["shape_verdict"] = "Liquity v1 型" + ("" if cfg.get("gas_comp") is not None and cfg.get("min_net") is not None else "（ガス補償・最小の負債が読めず 0 とみなす）")
    stable = cfg["stable"]
    found = dict(find_pools(state, stable, t0))
    for kp, kv in (KNOWN_POOLS.get((stable or "").lower()) or {}).items():
        found.setdefault(kp, list(kv))
    routes = build_routes(stable, state.get("learned_pools"), found)
    res.update({"stable": stable, "pools_found": len(found), "pools_learned": len(state.get("learned_pools") or {}), "routes": len(routes)})
    if not routes:
        fail(res, "no_opportunity", "ステーブルのプールが見つからない（WETH・USDC との組）")
        return
    # 価格・手数料は見積もりと同じ eth_call で読む（別々だと 2 往復ふえる）。読めなければ前のやり方で読み直す
    ans = []
    quotes, q_reverts = quote(routes, stable, first=[(cfg["feed"], S_FETCH), (TROVE_MANAGER, S_RATE)], answers=ans)
    price, rate = [word_int(x) if ok and len(x) >= 32 else 0 for ok, x in ans]
    price, rate = price or read_price(cfg), rate or None
    revert_detail = dict(q_reverts)
    res["revert_detail"] = revert_detail
    if not quotes:
        fail(res, "sim_revert_swap", "どのルートでもステーブルが買えない")
        return
    fine = {}
    if price and any(got * (10 ** 18 - (rate or 0)) // price > amt for (_, amt), got in quotes.items()):      # 割安が見えた：間の量も見積もる
        try:
            use = sorted({max((quotes[(i, a)], i) for i in range(len(routes)) if (i, a) in quotes)[1] for a in SIZES_WEI if any((i, a) in quotes for i in range(len(routes)))})
            fine = {(use[i], a): v for (i, a), v in quote([routes[i] for i in use], stable, FINE_WEI)[0].items()}      # もとの量でいちばん良かったルートだけ
        except Exception as e:  # noqa: BLE001  足せないだけ。もとの 3 つはそのまま試す
            res["fine_error"] = str(e)[:120]
    tail = read_tail(dict(cfg, tail_known=state.get("tail_known")), price) if price else []
    state["tail_known"] = [t["addr"] for t in tail]
    res["feed_price"] = round(price / 1e18, 2)
    res["tail"] = [{"trove": t["addr"], "icr_pct": round(t["icr"] / 1e16, 2), "debt": round(t["debt"] / 1e18, 2)} for t in tail[:3]]
    res["redeem_fee_bps"] = None if rate is None else round(rate / 1e14, 2)
    if not tail:
        fail(res, "no_opportunity", "価格か Trove の並びが読めない")
        return
    # 大きさごとに、いちばん多く買えるルートを選ぶ
    def build(quotes, amt):
        best = max(((quotes[(i, amt)], i) for i in range(len(routes)) if (i, amt) in quotes), default=None)
        if not best:
            return None
        got, i = best
        want = got * (10000 - SWAP_MARGIN_BPS) // 10000
        h = plan_hints(tail, price, want, cfg)
        if not h:
            return None
        # ステーブル 1 個の買値（ドル。プロトコルの価格で割ったもの）。1 − 買値 − 手数料 が償還の利ざや
        return {"amount": amt, "route": routes[i], "plan": make_plan(stable, h["amount"], h), "hints": h, "bought": got,
                "stable_px": round(amt * price / 1e18 / got, 6)}
    cands = [c for c in (build(quotes, a) for a in SIZES_WEI) if c]
    # 間の量：償還で戻る見込み − 借りる額 が大きい順（手数料は今の率。量で少し上がる分は試算が確かめる）
    more_c = sorted((c for c in (build(fine, a) for a in FINE_WEI) if c),
                    key=lambda c: c["amount"] - c["hints"]["amount"] * (10 ** 18 - (rate or 0)) // price)[:FINE_KEEP] if fine else []
    if cands:
        res["stable_px"] = cands[0]["stable_px"]
    if not cands:
        fail(res, "no_opportunity", "償還できる Trove が無い（担保率が最低ラインより上のものが読めた範囲に無い）")
        return
    state["sim_block"] = state.get("sim_block") or head
    n_base = len(cands)
    cands = cands + more_c
    sims = simulate(cands)
    rows, best, gaps, kinds = [], None, [], {}
    for n, (c, s) in enumerate(zip(cands, sims)):
        row = {"weth": round(c["amount"] / 1e18, 4), "hops": len(c["route"]), "pool": c["route"][-1][0], "stable_px": c["stable_px"],
               "redeem": str(c["plan"][2]), "full": c["hints"]["full"], "partial": c["hints"]["partial"],
               "cut": c["hints"]["amount"] < c["bought"] * (10000 - SWAP_MARGIN_BPS) // 10000}
        if s["profit"] is None:
            row.update({"result": s["revert"], "gap_bps": s["gap_bps"]})
        if s["profit"] is None and n < n_base:
            revert_detail[s["revert"]] = revert_detail.get(s["revert"], 0) + 1
            kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
            if s["gap_bps"] is not None:
                gaps.append(s["gap_bps"])
        elif s["profit"] is not None:
            row.update({"result": "sim_ok", "profit_raw": str(s["profit"])})
            if best is None or s["profit"] > best[0]:
                best = (s["profit"], c, row)
        rows.append(row)
    res["candidates"] = rows[:n_base]
    if more_c:
        res["fine"] = rows[n_base:]
    res["best_gap_bps"] = min(gaps) if gaps else None
    live = False
    if best is None:
        fail(res, max(kinds, key=kinds.get))
    else:
        res["opportunities"] += 1
        profit, c, row = best
        if eth_usd <= 0:
            fail(res, "price_unreliable", "ETH の価格が無い（ガス代と比べられない）")
            row["result"] = "price_unreliable"
        else:
            gas, gas_src = estimate_gas(c)
            gas_price = int(rpc("eth_gasPrice", []), 16)
            p_usd = profit / 1e18 * eth_usd
            cost, net = net_usd(p_usd, gas, gas_price, eth_usd)
            row.update({"profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
            res["gas_price_gwei"] = round(gas_price / 1e9, 6)
            if net <= 0:
                fail(res, "sim_negative")
            else:
                live = True
                res["sim_positive_now"] = 1
                # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す
                res.setdefault("intents", []).append({
                    "chain": CHAIN, "why": f"償還 {c['amount'] / 1e18:.3f} WETH 純益 {net:.4f} ドル",
                    "data": "0x" + redeem_data(c["amount"], c["route"], c["plan"], min_profit_for(profit, cost, eth_usd)).hex()})
                ep = state.get("episode")
                if ep:
                    ep.pop("gone_block", None)
                else:                   # 同じ機会は 1 回だけ数える
                    state["episode"] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
                    res["sim_positive_step"] += 1
                    res["positive"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    ep = state.get("episode")
    if ep and not live:
        ep.setdefault("gone_block", head)              # プラスでなくなったのを見たブロック
        if t0 - ep["t"] > EPISODE_GAP_SEC:
            state.pop("episode")          # 次に戻ってきたら新しい機会として数える
    res["open_episodes"] = 1 if state.get("episode") else 0
    res["sec"] = round(time.time() - t0, 2)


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


# FlashRedeemArb の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80637a4e4ecf116100575780637a4e4ecf1461010e5780638da5cb5b1461012d578063d8fbc8331461014b578063e95f3b311461016a578063fa461e3314610092575f80fd5b806323a69e75146100925780632c8958f61461009257806331f57072146100b35780633fc8cef3146100d2575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac3660046111fa565b610197565b005b3480156100be575f80fd5b506100b16100cd366004611249565b610210565b3480156100dd575f80fd5b506002546100f1906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b348015610119575f80fd5b506100b16101283660046112ac565b610620565b348015610138575f80fd5b505f546100f1906001600160a01b031681565b348015610156575f80fd5b506001546100f1906001600160a01b031681565b348015610175575f80fd5b506101896101843660046112d4565b610665565b604051908152602001610105565b6004546001600160a01b0316331415806101ba57506004546001600160a01b0316155b806101c85750600354600114155b156101e657604051630d84beff60e31b815260040160405180910390fd5b60055461020a906001600160a01b0316335f87136102045785610a68565b86610a68565b50505050565b6001546001600160a01b03163314158061022d5750600354600114155b1561024b57604051630d84beff60e31b815260040160405180910390fd5b5f808061025a848601866114af565b60025492955090935091506001600160a01b031680875f5b85518110156102cc5761029f868281518110610290576102906115ae565b60200260200101518484610b54565b91508581815181106102b3576102b36115ae565b6020908102919091010151604001519250600101610272565b5060208401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610315573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061033991906115c2565b905084604001515f03610367576040516344c8ad1360e01b8152600481018290526024015b60405180910390fd5b846040015181101561039d5780856040015160405163ba0e3cc360e01b815260040161035e929190918252602082015260400190565b84516040808701516060880151608089015160a08a015160c08b015160e08c01516101008d01519651635e69ba9360e11b815260048101969096526001600160a01b03948516602487015292841660448601529083166064850152608484015260a483015260c482019290925291169063bcd375269060e4015f604051808303815f87803b15801561042d575f80fd5b505af115801561043f573d5f803e3d5ffd5b5050505060208501516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561048b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104af91906115c2565b9050818660400151826104c291906115ed565b11156104f9576104d28183611606565b604080880151905163aa29bcb160e01b81526004810192909252602482015260440161035e565b47801561055157856001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b158015610539575f80fd5b505af115801561054b573d5f803e3d5ffd5b50505050505b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610595573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105b991906115c2565b90506105c58d8b6115ed565b8110156105f957806105d78e8c6115ed565b60405163641518db60e11b81526004810192909252602482015260440161035e565b6001546106119088906001600160a01b03168f611002565b50505050505050505050505050565b5f546001600160a01b0316331461064a576040516330cd747160e01b815260040160405180910390fd5b5f546106619083906001600160a01b031683610a68565b5050565b5f80546001600160a01b03163314610690576040516330cd747160e01b815260040160405180910390fd5b600354156106b157604051633ef3337560e01b815260040160405180910390fd5b8515806106bc575083155b806106c75750600384115b156106e55760405163c4c321d160e01b815260040160405180910390fd5b6106f56040840160208501611619565b6001600160a01b0316858561070b600182611606565b81811061071a5761071a6115ae565b90506060020160400160208101906107329190611619565b6001600160a01b031614158061076a57506002546001600160a01b031661075f6040850160208601611619565b6001600160a01b0316145b156107885760405163c4c321d160e01b815260040160405180910390fd5b60016003556002546040516370a0823160e01b81523060048201526001600160a01b03909116905f9082906370a0823190602401602060405180830381865afa1580156107d7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107fb91906115c2565b6001546040519192506001600160a01b03169063e0232b429084908b9061082c9086908d908d908d90602001611639565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161085993929190611783565b5f604051808303815f87803b158015610870575f80fd5b505af1158015610882573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa1580156108ca573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108ee91906115c2565b90508181116108fd575f610907565b6109078282611606565b935083158061091557508484105b1561093d5760405163c7cdcdad60e01b8152600481018590526024810186905260440161035e565b5f6003819055546109599084906001600160a01b031683610a68565b5f61096a6040880160208901611619565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156109ae573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d291906115c2565b905080156109fe576109fe6109ed6040890160208a01611619565b5f546001600160a01b031683610a68565b610a0b6020880188611619565b604080518c8152818a013560208201529081018790526001600160a01b0391909116907f484c40561359f3e3b8be9101897f8680aa82fbe1df9fd9038e0dbc62840326469060600160405180910390a25050505095945050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610ac391906117cb565b5f604051808303815f865af19150503d805f8114610afc576040519150601f19603f3d011682016040523d82523d5f602084013e610b01565b606091505b5091509150811580610b2f5750805115801590610b2f575080806020019051810190610b2d91906117e6565b155b15610b4d57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f811580610b775750826001600160a01b031684604001516001600160a01b0316145b15610b955760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610bdd573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c0191906115c2565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610d3d578551600480546001600160a01b039283166001600160a01b0319918216811790925560058054938916939091169290921790915563128acb0830838781610c885773fffd8963efd1fc6a506488495d951d5263988d25610c8f565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610cf6573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d1a9190611805565b5050600480546001600160a01b0319908116909155600580549091169055610f82565b856020015160ff1660031480610d5a5750856020015160ff166004145b15610f6957856020015160ff16600303610e58575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610daf573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dd3919061183d565b50915091505f8084610df857826001600160701b0316846001600160701b0316610e0d565b836001600160701b0316836001600160701b03165b90925090505f610e1f896103e5611889565b905080610e2e846103e8611889565b610e3891906115ed565b610e428383611889565b610e4c91906118a0565b97505050505050610ecd565b85516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a90604401602060405180830381865afa158015610ea6573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610eca91906115c2565b92505b610edb85875f015186610a68565b5f8082610ee957845f610eec565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610f4c575f80fd5b505af1158015610f5e573d5f803e3d5ffd5b505050505050610f82565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610fca573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fee91906115c2565b610ff89190611606565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b179052925183929187169161105b916117cb565b5f604051808303815f865af19150503d805f8114611094576040519150601f19603f3d011682016040523d82523d5f602084013e611099565b606091505b50915091508115806110c757508051158015906110c75750808060200190518101906110c591906117e6565b155b156110e557604051631fa04fcd60e11b815260040160405180910390fd5b825f036110f3575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b17905291519187169161114a91906117cb565b5f604051808303815f865af19150503d805f8114611183576040519150601f19603f3d011682016040523d82523d5f602084013e611188565b606091505b509092509050811580610b2f5750805115801590610b2f575080806020019051810190610b2d91906117e6565b5f8083601f8401126111c5575f80fd5b50813567ffffffffffffffff8111156111dc575f80fd5b6020830191508360208285010111156111f3575f80fd5b9250929050565b5f805f806060858703121561120d575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611231575f80fd5b61123d878288016111b5565b95989497509550505050565b5f805f6040848603121561125b575f80fd5b83359250602084013567ffffffffffffffff811115611278575f80fd5b611284868287016111b5565b9497909650939450505050565b80356001600160a01b03811681146112a7575f80fd5b919050565b5f80604083850312156112bd575f80fd5b6112c683611291565b946020939093013593505050565b5f805f805f8587036101808112156112ea575f80fd5b86359550602087013567ffffffffffffffff80821115611308575f80fd5b818901915089601f83011261131b575f80fd5b813581811115611329575f80fd5b8a602060608302850101111561133d575f80fd5b602092909201965090945050610120603f198201121561135b575f80fd5b50939692955090936040810193506101600135919050565b634e487b7160e01b5f52604160045260245ffd5b604051610120810167ffffffffffffffff811182821017156113ab576113ab611373565b60405290565b6040516060810167ffffffffffffffff811182821017156113ab576113ab611373565b604051601f8201601f1916810167ffffffffffffffff811182821017156113fd576113fd611373565b604052919050565b803560ff811681146112a7575f80fd5b5f6101208284031215611426575f80fd5b61142e611387565b905061143982611291565b815261144760208301611291565b60208201526040820135604082015261146260608301611291565b606082015261147360808301611291565b608082015261148460a08301611291565b60a082015260c082013560c082015260e082013560e082015261010080830135818301525092915050565b5f805f61016084860312156114c2575f80fd5b8335925060208085013567ffffffffffffffff808211156114e1575f80fd5b818701915087601f8301126114f4575f80fd5b81358181111561150657611506611373565b611514848260051b016113d4565b8181528481019250606091820284018501918a831115611532575f80fd5b938501935b8285101561158f5780858c03121561154d575f80fd5b6115556113b1565b61155e86611291565b815261156b878701611405565b87820152604061157c818801611291565b9082015284529384019392850192611537565b5080965050505050506115a58560408601611415565b90509250925092565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156115d2575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611600576116006115d9565b92915050565b81810381811115611600576116006115d9565b5f60208284031215611629575f80fd5b61163282611291565b9392505050565b84815261016060208083018290529082018490525f906101808301908690835b878110156116af576001600160a01b038061167385611291565b16855260ff611683848601611405565b1683860152604081611696828701611291565b1690860152506060938401939290920191600101611659565b509192506001600160a01b0391508190506116c985611291565b166040840152806116dc60208601611291565b16606084015260408401356080840152806116f960608601611291565b1660a08401525061170c60808401611291565b6001600160a01b031660c083015261172660a08401611291565b6001600160a01b03811660e08401525061010060c08401358184015260e0840135610120840152808401356101408401525095945050505050565b5f5b8381101561177b578181015183820152602001611763565b50505f910152565b60018060a01b0384168152826020820152606060408201525f82518060608401526117b5816080850160208701611761565b601f01601f191691909101608001949350505050565b5f82516117dc818460208701611761565b9190910192915050565b5f602082840312156117f6575f80fd5b81518015158114611632575f80fd5b5f8060408385031215611816575f80fd5b505080516020909101519092909150565b80516001600160701b03811681146112a7575f80fd5b5f805f6060848603121561184f575f80fd5b61185884611827565b925061186660208501611827565b9150604084015163ffffffff8116811461187e575f80fd5b809150509250925092565b8082028115828204841417611600576116006115d9565b5f826118ba57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220a25e1a9b3bab1aa3ad1dd94e862cc9d46dbea162f5c3c7724c45c6528d4671e064736f6c63430008180033"
