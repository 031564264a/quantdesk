"""fb_liq_tectonic_cro：Cronos（中継の名前 cro、chain id 25）の Tectonic（Compound v2 型）の清算を、本番で送るのと同じ取引の
eth_call で試算する paper の単位。

作り手：builder（Claude Opus 5.6、2026-12-22）。実資金なし・送信なし・鍵なし。
まねた相手（受領書を tools/rpc_quick.py で読んだ）：
  送り主 0xdf4eeb1d825cbeab2d8ab0c154f57a070c4740ca → 契約 0x128f15865e4040f0507ecfa7a5c4f582fe573bb8（関数 0x34341705）
    証拠の取引：0xb8e3992c1bef80ed88543bdd0cb25c49b632d7faa08f095739dfc56329400005（ブロック 113007733 の先頭、ガス価格 57,958 gwei）
    VVS v3 のプール 0xe3842941… の flash（手数料 0.01%）で 2,187.86 USDC を借りる → tUSDC.liquidateBorrow → tWBTC を redeem →
    VVS v2 のペアで WBTC → WCRO → USDC → 返す。送り主に 12.921822 USDC、ガス 53.56 CRO（約 1.73 ドル）。
  送り主 0xf44b4e1fc4b924efbd39680db5413310f873b753 → 契約 0x0b4fce53def43152b00034cdc96f8fbb8c1b56fb（関数 0x5f9288b7）
    証拠の取引：0xb917650fc65e1224368dc92da175e55e2730593a84807d6e871efa833c7d6fca（ブロック 113011193 の先頭、198,129 gwei）
    7,460.57 USDC を返済し、売りを 9 つに分けて 208.812616 USDC。ガス 344.15 CRO。

確かめたこと（過去のブロックの状態での eth_call。live/Contract.sol の実行後バイトコードを state override で置いた）：
  相手の 1 つ前のブロック 113007732 で 2,188 USDC を返済 → 利益 12.92169 USDC（相手は 12.921822）。
  113011192 で 7,460 USDC を返済 → 195.121353 USDC（この単位は売りを分けない。相手は 208.81）。
  113009949 で 400 USDC を返済 → 0.139698 USDC。ふつうのガス価格（378 gwei、92 万 gas で約 0.011 ドル）ならどれもガス後プラス。
正直な見通し（速さを競う市場）：
  見た 3 件とも、清算できる状態だったのは相手の 1 つ前のブロックの終わりだけ（2 つ前のブロックでは利息を足しても健全）。
  借り手 0xa0de7547… が tWBTC を限度いっぱいまで引き出す → 利息の分で限度を超える → 次のブロックの先頭で取られる（約 0.5 秒）。
  30 秒ごとの見張りでは、この形はほぼ取れない見込み。しかもその借り手は、2026-12-22 22:10 の時点で借入 0・担保ほぼ 0（引き上げ済み）。
  その後の清算で見えたのは別の借り手 0x272d63f6… の塵だけ（0.048 USDC、不良債権、ガス代の方が大きい）。続くかは未確認。
  この単位の目的は「いま機会があるか・いくらか・相手より先か・相手のガス価格」を測ること。

大事な違い：getAccountLiquidity は「最後に利息を足した時」の借入で数えるので、上の 3 件はどれも shortfall 0 と答える。
  そこで、同じ eth_call の中で先に全市場の accrueInterest() を呼んでから読む（accrued_liquidity）。清算の関数も中で同じことをする。
やること（1 回 = 30 秒ごと）：
  1. 証拠の市場 tUSDC の tectonicCore() から Core を引き、getAllMarkets() で市場を読む（comptroller() は無い）。
  2. Borrow・LiquidateBorrow・Redeem（どれも indexed なし・data から読む）のログで借り手を集める。
  3. 余裕の小さい借り手だけを毎回、残りは 10 分ごとに見る。shortfall > 0 なら借入が最大の市場・担保が最大の市場を選ぶ。
  4. TectonicLiquidator.liquidate(...) を eth_call で試算する（flash → 清算 → redeem → 換金 → 返す）。ガス代は CRO の実際のガス価格で引く。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ。依頼 intents も初めの 1 回だけ）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数え、相手のガス価格・ブロック内の順番・何ブロック前から取れたかを残す。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_tectonic_cro"
CHAIN = "cro"
RELAY = "http://127.0.0.1:8545/paper/cro"

EARNER = "0xdf4eeb1d825cbeab2d8ab0c154f57a070c4740ca"
EARNER_CONTRACT = "0x128f15865e4040f0507ecfa7a5c4f582fe573bb8"
EARNER2 = "0xf44b4e1fc4b924efbd39680db5413310f873b753"
EARNER2_CONTRACT = "0x0b4fce53def43152b00034cdc96f8fbb8c1b56fb"
EVIDENCE_TX = "0xb8e3992c1bef80ed88543bdd0cb25c49b632d7faa08f095739dfc56329400005"
EVIDENCE_TX2 = "0xb917650fc65e1224368dc92da175e55e2730593a84807d6e871efa833c7d6fca"
EVIDENCE_BORROWER = "0xa0de7547aec7c99cc0b6c481dc3ce2fdfe1d66a1"
EVIDENCE_MARKET = "0xb3bbf1be947b245aef26e3b6a9d777d7703f4c8e"    # tUSDC（相手が返済した市場）。Core はここから引く
TCRO = "0xeadf7c01da7e93fdb5f16b0aa9ee85f978e89e95"               # underlying() が無い（CRO そのもの）。symbol() = tCRO

WCRO = "0x5c7f8a570d578ed84e63fdfa7b1ee72deae1ae23"
USDC = "0xc21223249ca28397b4b6541dffaecc539bff0c59"
WETH = "0xe44fd7fcb2b1581822d0c862b68222998a0c299a"
FLASH_PEER = "0x3d7f2c478aafdb65542bcb44bceec05849999d2d"         # 証拠の flash のプールのもう片方のトークン（貸し手探しだけに使う）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORY = "0x40ab11c64e9ff5368f09343ac860dafa34e14c35"         # VVS v3（flash と swap のコールバックは vvsV3…）
V3_FEES = (100, 500, 3000, 10000)                                 # feeAmountTickSpacing が 0 でないもの（2500 は無い）
# Uniswap v2 型の工場と手数料（1 万分のいくつ）。手数料は受領書の Sync と Swap から逆算（VVS 0.3%・MM Finance 0.17%・CronaSwap 0.2%）
V2_FACTORIES = (("0x3b44b2a187a7b3824131f8db5a74194d0a42fc15", 30), ("0xd590cc180601aecd6eeadd9b7f2b7611519544f4", 17),
                ("0xddcf30c1a85e5a60d85310d6b0d3952a75a00db4", 20))

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
ROUTES_TTL = 3600
SWEEP_SEC = 600           # 借り手の全員を見る間隔。それ以外の回は余裕の小さい人だけ
HOT_N = 100               # 毎回見る人数（余裕の小さい順）
HOT_CHUNK = 20            # accrueInterest つきの読み取り 1 回の人数
ACTIVE_SEC = 1800         # 引き出し・借入をしたばかりの借り手を毎回見る時間
LOG_CHUNK = 2000
ADDR_PER_CALL = 10        # 公開ノードの上限（アドレスは 1 回 10 個まで）
FWD_CHUNKS = 5
BACK_CHUNKS = 4
# さかのぼる上限。12-23：5,700,000 → 40,000,000（1 ブロック 約 0.45 秒で約 208 日）。前は約 30 日で、昔に借りたままの人が見えなかった
# （市場の借金 約 168 万ドル。前に見えていた額は出していなかったので不明）
BACK_MAX = 40_000_000
BACK_BUDGET_SEC = 6       # さかのぼりに使う時間の上限（1 回）
DEBT_EVERY_SEC = 20       # 見えている借金を数える間隔（まとめ読み 1 回ずつ）
MIN_SWEEP_DEBT_USD = 0.5  # 借金がこれより小さいと分かった人は、全員の読み直しに入れない
FWD_START = 3000
MAX_BORROWERS = 8000
MC_CHUNK = 100
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 5
MAX_ROUTES = 8
TOP_ROUTES = 2            # 大きさを変えて試すルートの数
PROBE = (1, 10)           # ルートを比べるときの大きさ（上限の 1 割。相手の 1 件目は上限の約 1 割だった）
SIZES = ((1, 1), (1, 2), (3, 10), (1, 5), (1, 20), (1, 50))
SIM_GAS = 5_000_000       # 相手の実際は 92 万〜174 万 gas
GAS_FALLBACK = 1_000_000  # eth_estimateGas が使えないとき（相手の 1 件目は 924,090）
MIN_REPAY_USD = 1.0
STEP_BUDGET_SEC = 100
SKIP_DUST_SEC = 6 * 3600
SKIP_SOON_SEC = 300       # 12-27：値段が読めない・市場の現金が足りない、だけの人の休み（前は小口と同じ 6 時間で、戻っても見なかった）
SKIP_FAIL_SEC = 900
RACE_DETAIL = 2           # 1 回に詳しく見る他人の清算の数
RACE_BACK = (1, 2, 5, 20)  # 相手の何ブロック前から取れたかを見る深さ

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
T_REDEEM = "0x" + kec(b"Redeem(address,uint256,uint256)").hex()
HOP = "(address,uint8,uint16,address)[]"
LIQ_TYPES = ["address", "address", "address", "address", "uint256", HOP, "uint256"]
S_LIQUIDATE = sel("liquidate(address,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_CORE = sel("tectonicCore()")
S_ALL = sel("getAllMarkets()")
S_CF = sel("closeFactorMantissa()")
S_INC = sel("liquidationIncentiveMantissa()")
S_ORACLE = sel("oracle()")
S_ACCRUE = sel("accrueInterest()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_ASSETS = sel("getAssetsIn(address)")
S_DEBT = sel("borrowBalanceStored(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_CASH = sel("getCash()")
S_UNDERLYING = sel("underlying()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def try_aggregate(part, block="latest"):
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block)
    return list(decode(["(bool,bytes)[]"], ret)[0])


def too_heavy(e):
    m = str(e).lower()
    return "out of gas" in m or "gas required exceeds" in m


def _mc_part(part):
    try:
        return try_aggregate(part)
    except RpcError as e:
        if len(part) > 1 and too_heavy(e):       # 重すぎたら半分に割って読み直す
            h = len(part) // 2
            return _mc_part(part[:h]) + _mc_part(part[h:])
        raise


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]])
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
    """試算の取り消し → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        kind, name = REVERT_KIND[d[:10]]
        if name in ("RedeemFailed", "LiquidateFailed") and len(d) >= 74:
            name += ":" + str(int(d[10:74], 16))       # Compound 型の失敗コード（LiquidateFailed:3 ＝ 健全 など）を残す
        return kind, name
    if too_heavy(e):
        return "sim_too_heavy", "out_of_gas"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・wnative は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(WCRO)}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方（試算の利益は超えない）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def liq_data(flash, t_debt, t_coll, borrower, repay, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, feeBps, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(LIQ_TYPES, [flash, t_debt, t_coll, borrower, repay, [tuple(h) for h in route], min_profit])


def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def net_usd(profit, debt_price, gas, gas_price_wei, cro_usd):
    """(利益のドル, ガス代のドル, 純益)。Cronos に L1 の手数料は無い。"""
    p = usd(profit, debt_price)
    cost = gas * gas_price_wei / 1e18 * cro_usd
    return p, cost, p - cost


def pick_pair(positions, close_factor, incentive):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ。どちらもドルで最大の市場。
    返済は closeFactor まで、かつ取れる担保（ボーナス込み）が「担保」と「その市場の現金」の小さい方の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0]
    colls = [p for p in positions if p["bal"] > 0 and p["price"] > 0]
    if not debts or not colls:
        return None

    def takeable(p):
        return min(usd(p["bal"] * p["rate"] // 10 ** 18, p["price"]), usd(p["cash"], p["price"]))
    d = max(debts, key=lambda p: usd(p["borrow"], p["price"]))
    c = max(colls, key=takeable)
    coll_usd = takeable(c)
    repay = d["borrow"] * close_factor // 10 ** 18
    cap_usd = coll_usd * 0.98 * 1e18 / max(incentive, 10 ** 18)
    if usd(repay, d["price"]) > cap_usd:
        repay = int(cap_usd * 1e36 / d["price"])
    repay = repay * 999 // 1000
    return {"t_debt": d["m"], "t_coll": c["m"], "repay": repay, "repay_usd": round(usd(repay, d["price"]), 6),
            "coll_usd": round(coll_usd, 6), "debt_price": d["price"]}


def is_dust(positions, close_factor, incentive):
    """12-27：小口しか取れない人（担保が無い人も）か。値段が読めない市場がある人・市場の現金だけが足りない人は違う（戻ればすぐ取れるので、長く休ませない）。"""
    full = pick_pair([{**p, "cash": 1 << 255} for p in positions], close_factor, incentive)
    return all(p["price"] > 0 for p in positions) and (full is None or full["repay_usd"] < MIN_REPAY_USD)


# ---------- プール探し ----------

def direct_pools(a, b):
    """a と b の直のプール [(pool, kind, feeBps)]。b の残高が多い順。"""
    ab = encode(["address", "address"], [a, b])
    qs = [(V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f]), 0, 0) for f in V3_FEES]
    qs += [(fac, S_PAIR + ab, 3, fee) for fac, fee in V2_FACTORIES]
    found = []
    for (_, _, kind, fee), (ok, ret) in zip(qs, multicall([(q[0], q[1]) for q in qs])):
        if ok and len(ret) >= 32 and word_addr(ret[:32]) != ZERO:
            found.append((word_addr(ret[:32]), kind, fee))
    if not found:
        return []
    bals = multicall([(b, S_BALANCE + addr_word(p[0])) for p in found])
    amt = lambda r: int.from_bytes(r[1][:32], "big") if r[0] and len(r[1]) >= 32 else 0  # noqa: E731
    ranked = sorted(zip(found, (amt(r) for r in bals)), key=lambda x: -x[1])
    return [p for p, n in ranked if n > 0]


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。WCRO 経由（相手と同じ）・直・WETH 経由・USDC 経由。"""
    if coll == debt:
        return [[]]
    direct = [[[p, k, f, debt]] for p, k, f in direct_pools(coll, debt)]
    via = []
    for mid in (WCRO, WETH, USDC):
        if mid in (coll, debt):
            continue
        first = direct_pools(coll, mid)
        second = direct_pools(mid, debt) if first else []
        via.append([[[p1, k1, f1, mid], [p2, k2, f2, debt]] for p1, k1, f1 in first[:2] for p2, k2, f2 in second[:2]])
    routes = direct[:2]
    for i in range(4):                       # 経由ごとに 1 つずつ順に取る（1 つの経由で枠を埋めない）
        routes += [v[i] for v in via if i < len(v)]
    return routes[:MAX_ROUTES]


def find_flash(debt, tokens):
    """debt を貸せる VVS v3 のプール [[pool, fee（1e6 分のいくつ）, 残高]]。手数料が安い順。"""
    qs = [(f, S_V3POOL + encode(["address", "address", "uint24"], [debt, t, f])) for t in tokens if t != debt for f in V3_FEES]
    found = {}
    for (f, _), (ok, ret) in zip(qs, multicall([(V3_FACTORY, d) for _, d in qs])):
        if ok and len(ret) >= 32 and word_addr(ret[:32]) != ZERO:
            found[word_addr(ret[:32])] = f
    out = []
    for (p, f), (ok, ret) in zip(found.items(), multicall([(debt, S_BALANCE + addr_word(p)) for p in found]) if found else []):
        n = int.from_bytes(ret[:32], "big") if ok and len(ret) >= 32 else 0
        if n > 0:
            out.append([p, f, n])
    out.sort(key=lambda x: (x[1], -x[2]))
    return [x for i, x in enumerate(out) if sum(1 for y in out[:i] if y[1] == x[1]) < 3]      # 手数料ごとに残高の多い 3 つまで


def cached(state, name, key, now, make):
    c = state.setdefault(name, {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = make()
    state[name][key] = {"t": now, "r": r}
    return r


def pick_flash(lenders, repay, route):
    """貸せる残高があり、ルートに使わないプール（flash の間はロックされる）のうち、いちばん安いもの。"""
    used = {h[0] for h in route}
    for p, _f, n in lenders:
        if n >= repay and p not in used:
            return p
    return None


# ---------- 市場・借り手 ----------

def load_markets(state, now):
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    try:
        core = word_addr(call(EVIDENCE_MARKET, S_CORE)[:32])
        ms = [m.lower() for m in decode(["address[]"], call(core, S_ALL))[0]]
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        raise ValueError("market_config_bad") from None
    n = len(ms)
    res = multicall([(m, S_CORE) for m in ms] + [(m, S_UNDERLYING) for m in ms] + [(core, S_CF), (core, S_INC), (core, S_ORACLE)])
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        (okc, rc), (oku, ru) = res[i], res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == core):
            skipped += 1
        elif oku and len(ru) >= 32:
            markets[m] = word_addr(ru[:32])
        elif m == TCRO:
            markets[m] = WCRO
        else:
            skipped += 1
    tail = res[2 * n:]
    if EVIDENCE_MARKET not in markets or TCRO not in markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state.update({"markets": markets, "core": core, "markets_skipped": skipped, "cf": int.from_bytes(tail[0][1][:32], "big"),
                  "inc": int.from_bytes(tail[1][1][:32], "big"), "oracle": word_addr(tail[2][1][:32]), "markets_t": now})


def get_logs(markets, frm, to):
    ms, out = sorted(markets), []
    for i in range(0, len(ms), ADDR_PER_CALL):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + ADDR_PER_CALL],
                                    "topics": [[T_BORROW, T_LIQ, T_REDEEM]]}], 30) or []
    out.sort(key=lambda lg: (int(lg["blockNumber"], 16), int(lg.get("logIndex", "0x0"), 16)))
    return out


def parse_logs(logs):
    """→ (借り手 {addr: block}, 引き出した人 {addr: block}, 清算の一覧)"""
    borrowers, redeemers, liqs = {}, {}, []
    for lg in logs:
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        t0 = (lg.get("topics") or [""])[0]
        if t0 == T_BORROW and len(d) >= 128:
            borrowers[word_addr(d[:32])] = blk
        elif t0 == T_REDEEM and len(d) >= 96:
            redeemers[word_addr(d[:32])] = blk
        elif t0 == T_LIQ and len(d) >= 160:
            b = word_addr(d[32:64])
            borrowers[b] = blk
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[:32]), "borrower": b,
                         "t_debt": (lg.get("address") or "").lower(), "t_coll": word_addr(d[96:128]),
                         "repay": int.from_bytes(d[64:96], "big")})
    return borrowers, redeemers, liqs


def note_history(state, liqs):
    """見た清算の全部（さかのぼった分も）を、借り手・清算者・約 1 日（20 万ブロック）ごとに数える。続いているかを見るため。"""
    h = state.setdefault("hist", {"n": 0, "borrowers": {}, "liquidators": {}, "by_200k": {}, "last_block": 0})
    for lq in liqs:
        h["n"] += 1
        h["last_block"] = max(h["last_block"], lq["block"])
        for k, v in (("borrowers", lq["borrower"]), ("liquidators", lq["liquidator"]), ("by_200k", str(lq["block"] // 200_000))):
            h[k][v] = h[k].get(v, 0) + 1
            if len(h[k]) > 300:
                h[k] = dict(sorted(h[k].items(), key=lambda kv: -kv[1])[:200])


def scan(state, head, now, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    markets = list(state["markets"])
    known = state.setdefault("borrowers", {EVIDENCE_BORROWER: 0})
    active = state.setdefault("active", {})
    if "fwd" not in state:
        state["fwd"] = state["back"] = max(0, head - FWD_START)
        state["back_floor"] = max(0, head - BACK_MAX)
        state["back_max"] = BACK_MAX
    if state.get("back_max") != BACK_MAX:      # 上限を広げたら、動いている単位の記憶の下限も下げて続きから読む
        state["back_floor"] = min(state["back_floor"], max(0, head - BACK_MAX))
        state["back_max"] = BACK_MAX
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + LOG_CHUNK - 1, head)
        if frm > to:
            break
        try:
            b, rd, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            if "beyond current head" in str(e).lower():
                # 12-23 paper-judge：head を答えた提供元より遅れた提供元にログを聞いただけ。fwd は進めないので、次の回に同じ所から読む。失敗に数えない
                res["fail_kind"]["rpc_lag"] = res["fail_kind"].get("rpc_lag", 0) + 1
                break
            fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])
            break
        known.update(b)
        for a in list(b) + [a for a in rd if a in known]:
            active[a] = now
        fresh += liqs
        note_history(state, liqs)
        state["fwd"] = to + 1
    back_t = time.time()
    for _ in range(BACK_CHUNKS):
        if time.time() - back_t > BACK_BUDGET_SEC:
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - LOG_CHUNK + 1)
        if to < frm:
            break
        try:
            b, _rd, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_back:" + str(e)[:120])
            break
        for k, v in b.items():
            if k not in known:
                known[k] = v
                active[k] = now          # 新しく見つけた借り手は、次の全員の回を待たずに見る
        note_history(state, liqs)
        if b:               # 古い範囲で「空」しか返らなくなったら気づけるように、最後に借り手が見えたブロックを残す
            state["back_seen"] = frm
        state["back"] = frm
    state["active"] = {a: t for a, t in active.items() if now - t < ACTIVE_SEC}
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
        state["borrowers"].setdefault(EVIDENCE_BORROWER, 0)
    return fresh


def _liq_words(ok, ret):
    """getAccountLiquidity の答え → (余裕, 不足)。読めなければ None。"""
    if not ok or len(ret) < 96:
        return None
    err, liq, sf = decode(["uint256", "uint256", "uint256"], ret[:96])
    return (liq, sf) if err == 0 else None


def stored_liquidity(state, bs):
    """全員の余裕（最後に利息を足した時の値。軽い）。→ {addr: (余裕, 不足)}"""
    res = multicall([(state["core"], S_LIQUIDITY + addr_word(b)) for b in bs])
    return {b: v for b, v in zip(bs, (_liq_words(ok, r) for ok, r in res)) if v is not None}


def accrued_liquidity(state, bs, block="latest"):
    """同じ eth_call の中で先に全市場の利息を足してから読む。→ {addr: (余裕, 不足)}"""
    pre = [(m, S_ACCRUE) for m in state["markets"]]
    out = {}
    for i in range(0, len(bs), HOT_CHUNK):
        todo = [bs[i:i + HOT_CHUNK]]
        while todo:
            part = todo.pop()
            try:
                res = try_aggregate(pre + [(state["core"], S_LIQUIDITY + addr_word(b)) for b in part], block)[len(pre):]
            except RpcError as e:
                if not (too_heavy(e) and len(part) > 1):
                    raise
                res = [(False, b"")] * len(part)
            if len(part) > 1 and not all(ok for ok, _ in res):     # 途中でガスが尽きると後ろの人だけ失敗で返る → 半分に割る
                todo += [part[:len(part) // 2], part[len(part) // 2:]]
                continue
            for b, (ok, r) in zip(part, res):
                v = _liq_words(ok, r)
                if v is not None:
                    out[b] = v
    return out


def shortfalls(state, now, res):
    """shortfall > 0 の借り手 [(addr, 不足)]（大きい順）。余裕の小さい人だけを毎回、全員は SWEEP_SEC ごと。"""
    known = state["borrowers"]
    if now - state.get("sweep_t", 0) >= SWEEP_SEC:
        debt = state.get("debt", {})
        liq = stored_liquidity(state, [b for b in known if debt.get(b, MIN_SWEEP_DEBT_USD) >= MIN_SWEEP_DEBT_USD])
        rank = sorted((b for b, (a, s) in liq.items() if a > 0 or s > 0), key=lambda b: (-liq[b][1], liq[b][0]))
        state["hot"] = rank[:HOT_N]
        state["sweep_t"] = now
        res["swept"] = len(liq)
    hot = list(dict.fromkeys([EVIDENCE_BORROWER] + list(state["active"])[-HOT_N:] + state.get("hot", []) + list(state.get("episodes", {}))))      # 12-27：機会が開いている人は枠の外でも読む
    liq = accrued_liquidity(state, hot)
    PIN["read"] = set(liq)
    ev = liq.get(EVIDENCE_BORROWER)
    res["hot"] = len(hot)
    res["evidence_borrower_margin_usd"] = round((ev[0] - ev[1]) / 1e18, 6) if ev else None
    return sorted(((b, s) for b, (_a, s) in liq.items() if s > 0), key=lambda x: -x[1])


def note_debts(state, res, now):
    """見えている借金の合計（ドル。最後に利息を足した時の値）を少しずつ数える。市場全体の借金と比べて、知らない借り手がどれだけ居るかを見るため。
    DEBT_EVERY_SEC に 1 回、まとめ読み 1 回ぶんの人数だけ。まだ読んでいない人が先、そのあとは 1 周ずつ。試算の後に呼び、失敗しても回を止めない。"""
    debt, known, ms = state.setdefault("debt", {}), state.get("borrowers", {}), list(state["markets"])
    if now - state.get("debt_t", 0) >= DEBT_EVERY_SEC and ms:
        state["debt_t"] = now
        for b in [b for b in debt if b not in known]:
            debt.pop(b)
        n = max(1, MC_CHUNK // len(ms) - 1)
        late = state["debt_late"] = {b: t for b, t in state.get("debt_late", {}).items() if t > now and b in known}      # 12-27：読めなかった人は後で（先頭に居続けて、ほかの人の番を塞がない）
        todo = [b for b in known if b not in debt and b not in late][:n]
        if not todo and debt:
            ks, at = list(debt), state.get("debt_at", 0) % len(debt)
            todo = ks[at:at + n]
            state["debt_at"] = at + len(todo)
        try:
            got = multicall([(state["oracle"], S_PRICE + addr_word(m)) for m in ms] + [(m, S_DEBT + addr_word(b)) for b in todo for m in ms])
            px = [int.from_bytes(r[:32], "big") if ok and len(r) >= 32 else 0 for ok, r in got[:len(ms)]]
            for i, b in enumerate(todo):
                rows = got[(i + 1) * len(ms):(i + 2) * len(ms)]
                if rows and all(ok and len(r) >= 32 and (p or not any(r[:32])) for (ok, r), p in zip(rows, px)):      # 12-27：借りている市場の値段が無い人を「0 ドル」と覚えない（全員の読みから外れていた）
                    debt[b] = round(sum(usd(int.from_bytes(r[:32], "big"), p) for (_ok, r), p in zip(rows, px)), 2)
                elif b not in debt:
                    late[b] = int(now) + SWEEP_SEC
        except Exception as e:  # noqa: BLE001
            res["debt_error"] = str(e)[:120]
    res["debts_known"], res["debt_total_usd"] = len(debt), round(sum(debt.values()), 2)


def positions_of(state, borrower):
    ret = call(state["core"], S_ASSETS + addr_word(borrower))
    ms = [m.lower() for m in decode(["address[]"], ret)[0] if m.lower() in state["markets"]]
    k = len(ms)
    res = multicall([(m, S_SNAP + addr_word(borrower)) for m in ms] + [(state["oracle"], S_PRICE + addr_word(m)) for m in ms]
                    + [(m, S_CASH) for m in ms])
    out = []
    for i, m in enumerate(ms):
        (oks, rs), (okp, rp), (okc, rc) = res[i], res[k + i], res[2 * k + i]
        if not (oks and len(rs) >= 128 and okp and len(rp) >= 32 and okc and len(rc) >= 32):
            out.append({"m": m, "bal": 0, "borrow": 0, "rate": 0, "price": 0, "cash": 0})      # 12-27：読めない市場がある印（値段 0 の行は pick_pair が使わない）
            continue
        err, bal, borrow, rate = decode(["uint256"] * 4, rs[:128])
        if err == 0:
            out.append({"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": int.from_bytes(rp[:32], "big"),
                        "cash": int.from_bytes(rc[:32], "big")})
    return out


def cro_price(state):
    """CRO のドル価格（tCRO のオラクル価格）。おかしければ 0。"""
    p = int.from_bytes(call(state["oracle"], S_PRICE + addr_word(TCRO))[:32], "big") / 1e18
    return p if 0.001 < p < 10 else 0.0


def simulate(state, borrower, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。先に同じ大きさでルートを比べ、良いルートだけ大きさを変える。→ 最良（全部取り消しなら None）"""
    coll_u, debt_u = state["markets"][pair["t_coll"]], state["markets"][pair["t_debt"]]
    routes = cached(state, "routes", coll_u + "|" + debt_u, now, lambda: find_routes(coll_u, debt_u))
    tokens = list(dict.fromkeys([FLASH_PEER, WCRO, USDC] + list(state["markets"].values())))
    lenders = cached(state, "flash", debt_u, now, lambda: find_flash(debt_u, tokens))
    if not routes or not lenders:
        reverts.append(("sim_revert_route", "no_pool" if not routes else "no_flash"))
        return None
    # 12-27：貸せる残高は候補が出た時に読み直す（前は最長 1 時間前の値で、枯れたプールを選んで候補ごと落ちた）
    lenders = [[p, f, int.from_bytes(r[:32], "big") if ok and len(r) >= 32 else n]
               for (p, f, n), (ok, r) in zip(lenders, multicall([(debt_u, S_BALANCE + addr_word(p)) for p, _f, _n in lenders]))]
    override = dry_override()

    def attempt(route, num, den):
        repay = pair["repay"] * num // den
        flash = pick_flash(lenders, repay, route)
        if repay <= 0:
            return None
        if flash is None:
            reverts.append(("sim_revert_route", "no_flash"))
            return None
        data = liq_data(flash, pair["t_debt"], pair["t_coll"], borrower, repay, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override, gas=SIM_GAS))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"flash": flash, "route": route, "repay": repay, "profit": profit, "data": data}

    got = []
    for route in routes:
        if time.time() > deadline:
            break
        g = attempt(route, *PROBE)
        if g:
            got.append(g)
        elif reverts and reverts[-1][1] == "LiquidateFailed:3":
            return None                       # もう健全（ルートの問題ではない）
    top = [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]
    for route in top:
        for num, den in SIZES:
            if time.time() > deadline:
                break
            g = attempt(route, num, den)
            if g:
                got.append(g)
    return max(got, key=lambda g: g["profit"]) if got else None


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
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def race_detail(state, lq):
    """他人の清算の、ガス価格・ブロック内の順番と、何ブロック前の状態から取れたか（古い状態が読めなければ None）。"""
    d = {"tx": lq["tx"], "block": lq["block"], "liquidator": lq["liquidator"], "borrower": lq["borrower"], "repay": lq["repay"]}
    try:
        r = rpc("eth_getTransactionReceipt", [lq["tx"]])
        d.update({"index": int(r["transactionIndex"], 16), "gas_gwei": round(int(r["effectiveGasPrice"], 16) / 1e9, 1),
                  "gas_cro": round(int(r["effectiveGasPrice"], 16) * int(r["gasUsed"], 16) / 1e18, 4)})
    except Exception:  # noqa: BLE001
        d["gas_gwei"] = None
    opened = {}
    for n in RACE_BACK:
        try:
            v = accrued_liquidity(state, [lq["borrower"]], hex(lq["block"] - n)).get(lq["borrower"])
            opened[str(n)] = None if v is None else v[1] > 0
        except Exception:  # noqa: BLE001
            opened[str(n)] = None
        if not opened[str(n)]:
            break
    d["open_before"] = opened       # {"1": true, "2": false} ＝ 1 つ前のブロックの終わりで初めて取れた
    return d


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたができていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    for i, lq in enumerate(fresh):
        ep = eps.get(lq["borrower"])
        if ep and lq["block"] > ep["block"]:
            out = "won_race"
            eps.pop(lq["borrower"], None)
        elif lq["borrower"] in known_before:
            out = "lost_race"
            fail(res, "race_lost")
        else:
            out = "unknown"
        race[out] += 1
        if i >= len(fresh) - RACE_DETAIL:
            d = race_detail(state, lq)
            d["race"] = out
            if ep:
                d.update({"our_block": ep["block"], "our_net_usd": ep["net_usd"]})
            state["race_log"] = (state.get("race_log", []) + [d])[-20:]
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] += v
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
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Tectonic の Core・市場が読めない・一致しない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, t0, res)
    race = judge_races(state, fresh, known_before, res)
    short = shortfalls(state, t0, res)
    eps = state["episodes"]
    short_set = {b for b, _ in short}
    gone = PIN["read"] - short_set      # 12-27：健全と読めた人だけ。読めなかった・見なかった人の機会は閉じない（同じ機会を 2 回数え、依頼の回数も数え直していた）
    for b in [b for b in eps if b in gone]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    cro_usd = cro_price(state) if short else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b not in gone}
    state["skip"] = skip
    asked = state.get("asked", {})
    # 12-29：通信の失敗だけで決まらない人は、休ませずに列の後ろへ回す（毎回失敗する人が枠を占めて、ほかの人に順番が来なかった）
    tried = state["tried"] = {b: t for b, t in state.get("tried", {}).items() if 0 <= t0 - t < 1800}
    todo = sorted(((b, sf) for b, sf in short if b not in skip), key=lambda x: max(asked.get(x[0], [0])[0], tried.get(x[0], 0)))[:MAX_CANDIDATES]      # まだ頼んでいない人・頼んでから長い人が先
    cands, revert_detail, positive_now = [], {}, 0
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            positions = positions_of(state, borrower)
            pair = pick_pair(positions, state["cf"], state["inc"])
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["repay"] <= 0 or pair["repay_usd"] < MIN_REPAY_USD:
            fail(res, "price_unreliable" if pair is None else "dust_skipped")
            skip[borrower] = t0 + (SKIP_DUST_SEC if is_dust(positions, state["cf"], state["inc"]) else SKIP_SOON_SEC)
            continue
        if cro_usd <= 0 or gas_price <= 0:
            fail(res, "price_unreliable", "CRO の価格・ガス価格が取れない")
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, borrower, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            tried[borrower] = t0
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18, 6), "t_debt": pair["t_debt"], "t_coll": pair["t_coll"],
             "repay_max_usd": pair["repay_usd"], "block": head}
        cands.append(c)
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            c["result"] = max(set(kinds), key=kinds.count)
            fail(res, c["result"])
            if reverts and not c["result"].startswith("rpc_"):      # 12-27：通信の失敗・時間切れだけの人は休ませない（まだ試せていない）
                skip[borrower] = t0 + SKIP_FAIL_SEC
            else:
                tried[borrower] = t0
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd, cost, net = net_usd(best["profit"], pair["debt_price"], gas, gas_price, cro_usd)
        c.update({"result": "sim_ok", "flash": best["flash"], "hops": len(best["route"]), "repay_usd": round(usd(best["repay"], pair["debt_price"]), 4),
                  "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "breakeven_gwei": round(p_usd / cro_usd / gas * 1e9, 1)})     # 相手のガス価格（race_log）と比べる
        if net <= 0:
            fail(res, "sim_negative")
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        ask_again = ask_ok(state, eps, borrower, t0)      # 下で eps に入れる前に聞く
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数え、依頼も 1 回だけ出す
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if ask_again:
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{borrower[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(best["flash"], pair["t_debt"], pair["t_coll"], borrower, best["repay"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if res.get("intents"):      # 12-25：残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
            break
    if not todo:
        fail(res, "no_opportunity")
    note_debts(state, res, t0)
    h = state.get("hist", {})
    top = lambda k: sorted(h.get(k, {}).items(), key=lambda kv: -kv[1])[:5]  # noqa: E731
    res.update({
        "head": head, "core": state["core"], "markets": len(state["markets"]), "markets_skipped": state["markets_skipped"],
        "borrowers": len(state["borrowers"]), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state["fwd"], "back": state["back"], "back_floor": state["back_floor"], "back_seen": state.get("back_seen")},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state["race_cum"], "race_log": state.get("race_log", [])[-3:],
        "hist": {"n": h.get("n", 0), "last_block": h.get("last_block", 0), "n_borrowers": len(h.get("borrowers", {})),
                 "top_borrowers": top("borrowers"), "top_liquidators": top("liquidators"), "by_200k": h.get("by_200k", {})},
        "earner_seen": sum(h.get("liquidators", {}).get(a, 0) for a in (EARNER, EARNER_CONTRACT, EARNER2, EARNER2_CONTRACT)),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "candidates": cands[:5], "revert_detail": revert_detail,
        "cro_usd": round(cro_usd, 6), "gas_price_gwei": round(gas_price / 1e9, 1), "sec": round(time.time() - t0, 2),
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


# TectonicLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_tectonic_cro.py が、今コンパイルした結果と一致することを確かめる（末尾のメタデータを除く））。
RUNTIME = "0x608060405260043610610057575f3560e01c80632005a6ff146100625780632cebdeb2146100835780633758ea96146100bf5780637a4e4ecf146100ec5780638da5cb5b1461010b578063a224ef8314610129575f80fd5b3661005e57005b5f80fd5b34801561006d575f80fd5b5061008161007c3660046111be565b610148565b005b34801561008e575f80fd5b506001546100a2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100ca575f80fd5b506100de6100d9366004611224565b610683565b6040519081526020016100b6565b3480156100f7575f80fd5b506100816101063660046112ee565b610a5b565b348015610116575f80fd5b505f546100a2906001600160a01b031681565b348015610134575f80fd5b506100816101433660046111be565b610aa0565b6003546001600160a01b03163314158061016b57506003546001600160a01b0316155b806101795750600254600114155b1561019757604051630d84beff60e31b815260040160405180910390fd5b5f808080806101a8868801886113ac565b945094509450945094505f806101bd87610b19565b915091505f6101cb87610b19565b50905083515f1480156101f05750826001600160a01b0316816001600160a01b031614155b1561020e5760405163c4c321d160e01b815260040160405180910390fd5b5f82156102d457600154604051632e1a7d4d60e01b8152600481018890526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b158015610258575f80fd5b505af115801561026a573d5f803e3d5ffd5b5050604051635572051560e11b81526001600160a01b038a811660048301528b811660248301528c16925063aae40a2a915088906044015f604051808303818588803b1580156102b8575f80fd5b505af11580156102ca573d5f803e3d5ffd5b505050505061038b565b6102df848a88610bec565b604051637af1e23160e11b81526001600160a01b0388811660048301526024820188905289811660448301528a169063f5e3c462906064016020604051808303815f875af1158015610333573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035791906114e7565b9050801561038057604051631fc9a2c360e21b8152600481018290526024015b60405180910390fd5b61038b848a5f610bec565b6040516370a0823160e01b81523060048201526001600160a01b0389169063db006a759082906370a0823190602401602060405180830381865afa1580156103d5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103f991906114e7565b6040518263ffffffff1660e01b815260040161041791815260200190565b6020604051808303815f875af1158015610433573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061045791906114e7565b9050801561047b5760405163eeddaac560e01b815260048101829052602401610377565b47156104e65760015f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b1580156104ce575f80fd5b505af11580156104e0573d5f803e3d5ffd5b50505050505b8451156105b9576040516370a0823160e01b815230600482015282905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610533573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061055791906114e7565b90505f5b87518110156105b557610588888281518110610579576105796114fe565b60200260200101518484610ce1565b915087818151811061059c5761059c6114fe565b602090810291909101015160600151925060010161055b565b5050505b5f8c6105c58f89611526565b6105cf9190611526565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038716906370a0823190602401602060405180830381865afa158015610616573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061063a91906114e7565b9050818110156106675760405163ba0e3cc360e01b81526004810182905260248101839052604401610377565b61067286338461114a565b505050505050505050505050505050565b5f80546001600160a01b031633146106ae576040516330cd747160e01b815260040160405180910390fd5b600254156106cf57604051633ef3337560e01b815260040160405180910390fd5b60038311156106f15760405163c4c321d160e01b815260040160405180910390fd5b5f6106fb89610b19565b509050831580159061075257506001600160a01b038116858561071f60018261153f565b81811061072e5761072e6114fe565b90506080020160600160208101906107469190611552565b6001600160a01b031614155b156107705760405163c4c321d160e01b815260040160405180910390fd5b60016002556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156107b9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107dd91906114e7565b90505f826001600160a01b03168c6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610826573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061084a9190611574565b6001600160a01b03161490508b60035f6101000a8154816001600160a01b0302191690836001600160a01b031602179055508b6001600160a01b031663490e6cbc3083610897575f610899565b8a5b846108a4578b6108a6565b5f5b8f8f8f8f8f8f6040516020016108c19695949392919061158f565b6040516020818303038152906040526040518563ffffffff1660e01b81526004016108ef9493929190611668565b5f604051808303815f87803b158015610906575f80fd5b505af1158015610918573d5f803e3d5ffd5b5050600380546001600160a01b031916905550506040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610970573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061099491906114e7565b90508281116109a3575f6109ad565b6109ad838261153f565b9450858510156109da5760405163c7cdcdad60e01b81526004810186905260248101879052604401610377565b5f60025580156109fb575f546109fb9085906001600160a01b03168361114a565b604080516001600160a01b038e811682528d81166020830152918101879052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505098975050505050505050565b5f546001600160a01b03163314610a85576040516330cd747160e01b815260040160405180910390fd5b5f54610a9c9083906001600160a01b03168361114a565b5050565b6004546001600160a01b031633141580610ac357506004546001600160a01b0316155b80610ad15750600254600114155b15610aef57604051630d84beff60e31b815260040160405180910390fd5b600554610b13906001600160a01b0316335f8713610b0d578561114a565b8661114a565b50505050565b60408051600481526024810182526020810180516001600160e01b0316636f307dc360e01b17905290515f918291829182916001600160a01b03871691610b5f916116b7565b5f60405180830381855afa9150503d805f8114610b97576040519150601f19603f3d011682016040523d82523d5f602084013e610b9c565b606091505b5091509150818015610bb057506020815110155b15610bd45780806020019051810190610bc99190611574565b955f95509350505050565b5050600180546001600160a01b031694909350915050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610c5091906116b7565b5f604051808303815f865af19150503d805f8114610c89576040519150601f19603f3d011682016040523d82523d5f602084013e610c8e565b606091505b5091509150811580610cbc5750805115801590610cbc575080806020019051810190610cba91906116d2565b155b15610cda57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f811580610d045750826001600160a01b031684606001516001600160a01b0316145b80610d1e575060035484516001600160a01b039081169116145b15610d3c5760405163c4c321d160e01b815260040160405180910390fd5b60608401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610d84573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610da891906114e7565b90505f85606001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610ee4578551600480546001600160a01b039283166001600160a01b0319918216811790925560058054938916939091169290921790915563128acb0830838781610e2f5773fffd8963efd1fc6a506488495d951d5263988d25610e36565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610e9d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ec191906116f1565b5050600480546001600160a01b03199081169091556005805490911690556110ca565b856020015160ff166003036110b157612710866040015161ffff1610610f1d5760405163c4c321d160e01b815260040160405180910390fd5b5f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610f5e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f829190611729565b50915091505f8084610fa757826001600160701b0316846001600160701b0316610fbc565b836001600160701b0316836001600160701b03165b915091505f8a60400151612710610fd39190611775565b610fe19061ffff168a611797565b905080610ff084612710611797565b610ffa9190611526565b6110048383611797565b61100e91906117ae565b975061101e8a8c5f01518b61114a565b5f808761102c57895f61102f565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561108f575f80fd5b505af11580156110a1573d5f803e3d5ffd5b50505050505050505050506110ca565b60405163c4c321d160e01b815260040160405180910390fd5b60608601516040516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611112573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061113691906114e7565b611140919061153f565b9695505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610c17565b5f8083601f840112611189575f80fd5b50813567ffffffffffffffff8111156111a0575f80fd5b6020830191508360208285010111156111b7575f80fd5b9250929050565b5f805f80606085870312156111d1575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156111f5575f80fd5b61120187828801611179565b95989497509550505050565b6001600160a01b0381168114611221575f80fd5b50565b5f805f805f805f8060e0898b03121561123b575f80fd5b88356112468161120d565b975060208901356112568161120d565b965060408901356112668161120d565b955060608901356112768161120d565b94506080890135935060a089013567ffffffffffffffff80821115611299575f80fd5b818b0191508b601f8301126112ac575f80fd5b8135818111156112ba575f80fd5b8c60208260071b85010111156112ce575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b5f80604083850312156112ff575f80fd5b823561130a8161120d565b946020939093013593505050565b634e487b7160e01b5f52604160045260245ffd5b6040516080810167ffffffffffffffff8111828210171561134f5761134f611318565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561137e5761137e611318565b604052919050565b803560ff81168114611396575f80fd5b919050565b803561ffff81168114611396575f80fd5b5f805f805f60a086880312156113c0575f80fd5b85356113cb8161120d565b94506020868101356113dc8161120d565b945060408701356113ec8161120d565b9350606087810135935060808089013567ffffffffffffffff80821115611411575f80fd5b818b0191508b601f830112611424575f80fd5b81358181111561143657611436611318565b611444868260051b01611355565b818152868101925060079190911b83018601908d821115611463575f80fd5b928601925b818410156114d35784848f03121561147e575f80fd5b61148661132c565b84356114918161120d565b815261149e858901611386565b888201526114ae6040860161139b565b6040820152868501356114c08161120d565b8188015283529284019291860191611468565b809750505050505050509295509295909350565b5f602082840312156114f7575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b8082018082111561153957611539611512565b92915050565b8181038181111561153957611539611512565b5f60208284031215611562575f80fd5b813561156d8161120d565b9392505050565b5f60208284031215611584575f80fd5b815161156d8161120d565b5f60a0820160018060a01b03808a1684526020818a1660208601526040828a1660408701526060896060880152608060a060808901528589875260c0890190508a96505f5b8a8110156116335787356115e78161120d565b8716825260ff6115f8898801611386565b168683015261ffff61160b868a0161139b565b16858301528388013561161d8161120d565b87168285015296820196908201906001016115d4565b509e9d5050505050505050505050505050565b5f5b83811015611660578181015183820152602001611648565b50505f910152565b60018060a01b0385168152836020820152826040820152608060608201525f82518060808401526116a08160a0850160208701611646565b601f01601f19169190910160a00195945050505050565b5f82516116c8818460208701611646565b9190910192915050565b5f602082840312156116e2575f80fd5b8151801515811461156d575f80fd5b5f8060408385031215611702575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611396575f80fd5b5f805f6060848603121561173b575f80fd5b61174484611713565b925061175260208501611713565b9150604084015163ffffffff8116811461176a575f80fd5b809150509250925092565b61ffff82811682821603908082111561179057611790611512565b5092915050565b808202811582820484141761153957611539611512565b5f826117c857634e487b7160e01b5f52601260045260245ffd5b50049056fea264697066735822122039dc4566ba4db9787c974e18afab277a4f938511d716df86fb2fee0e6780e8b564736f6c63430008180033"
