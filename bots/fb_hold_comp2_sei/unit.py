"""fb_hold_comp2_sei：Sei の Compound v2 型の貸し借り（cToken 0xd1e6a6f5…05e0 の Comptroller の市場）で「自己資金で返済して、押収した cToken を
そのまま持つ」清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、定期の bot 作り）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ。依頼も出さない）。
まねた相手（wiki status/markets.json の comp2_sei_0xd1e6a6、12-17 の 24 時間：清算 5 件・清算者 2 人・プラスの合計 9.55 ドル・
遅くても取れた割合 1.0・遅くても取れた額 9.55 ドル。notes/earners/2026-12-17-sei-0xb8bca973.md。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  EOA 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c（送信者＝清算者。契約を使わない）。cToken の
  liquidateBorrow(address,uint256,address)（関数 0xf5e3c462）を直接呼ぶ。フラッシュ無し・スワップ無し。押収した cToken を持つ。
  1. 証拠の取引 0x95b34d9f15c89cf0b8c3fac0747eb17b9ff16787d1eb085876fb9b09a811b0f5（ブロック 249099357）：呼び先 cToken 0xd1e6a6f5…05e0、
     返済 61.87（借入の資産 0xe15fc38f…2392、6 桁）、押収 cToken 0xa82a4032…be9b を 57752179。純益 +6.19 ドル、清算できる状態になってから 300 秒より後。
  2. 0xfc57f19bfb4e4df10e8f80d69c91efb20553faf518add72242d1488366c31912（ブロック 249098391、返済 33.42、押収 31195803、+3.34 ドル、300 秒より後）。
  同じ相手は Base の Moonwell でも同じ動き（fb_moonwell_hold_base がまねている）。
重複なし：Sei の単位は無い（u_liq_missed が取られた清算を数えるだけ）。fb_moonwell_hold_base は Base の Moonwell、fb_morpho_hold_* は Morpho。
やること（1 回 = 60 秒ごと。相手は 5 分より後に取っているので、ブロック単位の速さは要らない）：
  1. 相手が呼んだ cToken の comptroller() を読み、その getAllMarkets() で市場を読む（各 cToken の comptroller() が一致するものだけ使う）。
     プロトコルの名前もアドレスの一覧も私は確かめられないので、相手の証拠の cToken からオンチェーンで引く。
  2. Borrow・LiquidateBorrow のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  3. getAccountLiquidity で shortfall > 0 の借り手を見つけ、借入が最大の市場・担保が最大の市場を選ぶ。
  4. 借入の cToken の liquidateBorrow(借り手, 返済額, 担保の cToken) を、仮の送り主から eth_call する。仮の送り主には state override で
     借入の資産の残高と cToken への承認だけを置く（＝ 自己資金を持っている場合と同じ取引。相手が送った取引と同じ宛先・同じ関数）。
     戻り値が 0（成功）のときだけ先へ進む（戻り値を返さない型は、リバートしなければ成功と数え、ret: empty と出す）。
  5. 受け取る cToken は、プロトコルが清算の中で使うのと同じ Comptroller.liquidateCalculateSeizeTokens の値から、
     担保の市場の protocolSeizeShareMantissa（プロトコルの取り分）を引いた量。これを exchangeRate とオラクル価格でドルにし、
     返済額とガス代（見積もり × gasPrice）を引く ＝ 純益。
  6. 2 通りを試算する：元手の上限（CAPITAL_USD）までの返済と、清算できる最大。est_net_usd・sim_positive_step に数えるのは元手の上限までの分で、
     担保の市場に引き出せる現金（getCash）が足りるものだけ（引き出せない cToken は持っても戻せない）。
     さらに、担保の資産が借入と同じ資産（引き出せば元手に戻る）か「売れると確かめた資産」（LIQUID、今は空）のものだけ。
     それ以外は not_sellable として数えず、額だけ unsold_hold_usd_now に出す（12-17 17:45 の P59：売り先の無い担保をオラクル価格でプラスに数えない）。
  7. 他人の清算（LiquidateBorrow）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：純益は「担保をこのプロトコルのオラクル価格で持てる」前提の値（売値ではない）。持った後の値下がりは見ていない。
  liquidateBorrow の戻り値は成否だけなので、受け取る量は 5 の計算（プロトコルと同じ関数の読み取り）で出している。
  ガス代のドル換算：SEI の価格は、ラップした SEI を裏付けにする市場があればそのオラクル価格、無ければ高めの仮の値（NATIVE_USD_CAP）で多めに引く。
  相手の例は担保（0x9151434b…ecc5）と借入（0xe15fc38f…2392）が別の資産なので、同じ形の機会は not_sellable に出る（プラスには数えない）。
  先に見ていたかは unsold_seen_first_cum に数える。売り先が分かれば LIQUID に足す。
  本番にするには Sei に自己資金と、持った cToken をどうするかの決めが要る（オーナーの判断。Sei は本番のチェーンに入っていない）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_hold_comp2_sei"
CHAIN = "sei"
RELAY = "http://127.0.0.1:8545/paper/sei"

# ---------- 市場ごとの設定 ----------
EARNER = "0xb8bca97339555fae3fdc2f71fe9101ca70111b6c"
EARNERS = (EARNER,)
EVIDENCE_TX = "0x95b34d9f15c89cf0b8c3fac0747eb17b9ff16787d1eb085876fb9b09a811b0f5"
# 相手が呼んだ cToken（借入の側）と押収した cToken（担保の側）。Comptroller は 1 つ目の comptroller() から読む。市場の一覧に入っているかを毎回出す
EVIDENCE_TARGETS = ("0xd1e6a6f58a29f64ab2365947acb53efeb6cc05e0", "0xa82a40324dbf7b57e87bd07c9e1d722e9754be9b")
SEED_USERS = ("0x2811ac3d6a0316526c3d9dbf10be2e9317668e66", "0x23ab79b653bafbe447e90d6fea88f30c6ae76575")   # 相手が清算した借り手
WNATIVE = "0xe30fedd158a2e3b13e9badaeabafc5516e95e8c7"     # ラップした SEI のつもり（未確認。合う市場が無ければ下の仮の値を使うだけ）
LIQUID = ()               # 売れると確かめた資産（Sei の DEX のアドレスがリポジトリに無いので、まだ無い）。担保が借入と同じ資産のときだけ数える（P59）
NATIVE_USD_CAP = 5.0      # SEI の価格がオラクルから取れないときの仮の値（わざと高め＝ガス代を多めに引く。native_src: cap と出す）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

CAPITAL_USD = 10.0        # 元手の上限（fb_morpho_hold_base と同じ。これを超える返済は est_net_usd に入れない）
SHARE_DEFAULT = 3 * 10 ** 16   # protocolSeizeShareMantissa が読めない市場の仮の値（3%。読めなかったことは seize_share_src に出す）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の送り主（eth_call の from に使うだけ）
BIG = 10 ** 30            # 仮に置く残高・承認
SLOTS = tuple(range(0, 13)) + (51, 52, 101, 102)            # ERC20 の残高・承認の mapping がありそうな slot
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
LOG_CHUNK = 2000
MIN_CHUNK = 250           # 断られたら半分にする（ここまで）
FWD_CHUNKS = 5            # 新しい側：1 回に最大 1 万ブロック
BACK_CHUNKS = 3           # 古い側：1 回に 6,000 ブロックずつさかのぼる
BACK_MAX = 6_500_000      # さかのぼる上限（0.4 秒 1 ブロックとして約 30 日）
FWD_START = 3000
ADDR_PER_CALL = 10        # 公開ノードは eth_getLogs のアドレスを 10 個までしか受けないことがある
MAX_BORROWERS = 4000
MC_CHUNK = 150
MAX_CANDIDATES = 8        # 1 回に試算する借り手の数
MIN_REPAY_USD = 0.5       # これ未満の返済は塵として試算しない（取り分は返済の 1 割弱。相手の例は返済 33〜62 ドル）
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 450_000
L1_FEE_USD = 0.0          # Sei は L1 に載せる分が無い

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
S_LIQUIDATE = sel("liquidateBorrow(address,uint256,address)")       # 相手が呼んだ関数（0xf5e3c462）
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_ALL = sel("getAllMarkets()")
S_CF = sel("closeFactorMantissa()")
S_INC = sel("liquidationIncentiveMantissa()")
S_ORACLE = sel("oracle()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_ASSETS = sel("getAssetsIn(address)")
S_SNAP = sel("getAccountSnapshot(address)")
S_UNDERLYING = sel("underlying()")
S_COMPTROLLER = sel("comptroller()")
S_PRICE = sel("getUnderlyingPrice(address)")
S_SEIZE = sel("liquidateCalculateSeizeTokens(address,address,uint256)")
S_SHARE = sel("protocolSeizeShareMantissa()")
S_CASH = sel("getCash()")
S_BALANCE, S_ALLOWANCE = sel("balanceOf(address)"), sel("allowance(address,address)")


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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


# ---------- 計算 ----------

def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def kept_tokens(seize_tokens, share):
    """清算者が受け取る cToken（押収の量 − プロトコルの取り分）。MToken の seize と同じ丸め（取り分は切り捨て）。"""
    return seize_tokens - seize_tokens * share // 10 ** 18


def hold_usd(kept, rate, coll_price, repay, debt_price):
    """(持つ担保のドル, 返済のドル, 差額)。cToken → 裏付けの資産は exchangeRate（1e18 の目盛り、切り捨て）。"""
    got = usd(kept * rate // 10 ** 18, coll_price)
    paid = usd(repay, debt_price)
    return got, paid, got - paid


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, close_factor, incentive):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ（fb_moonwell_hold_base と同じ決め方）。
    positions：[{"m": cToken, "bal": cToken 残高, "borrow": 借入, "rate": exchangeRate, "price": オラクル価格}]
    借入はドルで最大の市場、担保はドルで最大の市場。返済は closeFactor まで、かつ取れる担保（ボーナス込み）が担保の 98% を超えない額。"""
    debts = [p for p in positions if p["borrow"] > 0 and p["price"] > 0]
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
            "coll_usd": round(coll_usd, 6), "debt_price": d["price"], "coll_price": c["price"], "rate": c["rate"]}


def capped(repay, debt_price, cap_usd):
    """返済額を元手の上限（ドル）までに切る。"""
    cap = int(cap_usd * 1e36 / debt_price) if debt_price > 0 else 0
    return min(repay, cap)


# ---------- 試算する取引 ----------

def liq_data(borrower, repay, m_coll):
    """本番で送るのと同じ calldata（借入の cToken の liquidateBorrow。返済は送り主から引き取られる）。"""
    return S_LIQUIDATE + encode(["address", "uint256", "address"], [borrower, repay, m_coll])


def funds_override(token, spender):
    """仮の送り主に、借入の資産の残高と cToken への承認を置く state override（mapping の slot を一通り）。"""
    diff, big = {}, "0x" + BIG.to_bytes(32, "big").hex()
    for i in SLOTS:
        inner = kec(encode(["address", "uint256"], [DRY_OWNER, i]))
        diff["0x" + inner.hex()] = big
        diff["0x" + kec(encode(["address", "bytes32"], [spender, inner])).hex()] = big
    return {token: {"stateDiff": diff}}


def funded(state, token, spender):
    """override で残高と承認が本当に置けたか（置けないトークンは試算しない）。結果は覚えておく。"""
    memo = state.setdefault("funded", {})
    key = token + "|" + spender
    if key not in memo:
        ov = funds_override(token, spender)
        try:
            bal = word_int(call(token, S_BALANCE + addr_word(DRY_OWNER), override=ov))
            alw = word_int(call(token, S_ALLOWANCE + addr_word(DRY_OWNER) + addr_word(spender), override=ov))
            memo[key] = bool(bal >= BIG and alw >= BIG)
        except RpcError:
            memo[key] = False
    return memo[key]


def simulate(token, m_debt, borrower, repay, m_coll):
    """→ (calldata, 戻り値の形)。戻り値が 0 でない（プロトコルが断った）・リバートなら RpcError。
    戻り値を返さない型（リバートだけで断る型）は、リバートしなければ成功と数える（形は "empty"）。"""
    data = liq_data(borrower, repay, m_coll)
    ret = call(m_debt, data, frm=DRY_OWNER, override=funds_override(token, m_debt))
    if len(ret) == 0:
        return data, "empty"
    code = word_int(ret) if len(ret) >= 32 else -1
    if code != 0:
        raise RpcError({"code": 3, "message": "execution reverted: liquidateBorrow returned %d" % code, "data": "0x"})
    return data, "code0"


def gas_of(token, m_debt, data):
    tx = {"from": DRY_OWNER, "to": m_debt, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", funds_override(token, m_debt)]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def seize_info(comptroller, m_debt, m_coll, repays):
    """プロトコルと同じ関数で、返済額ごとの押収 cToken・プロトコルの取り分・担保の市場の現金を読む。
    → ([押収の量 か None, ...], 取り分, 取り分の出どころ, 現金 か None)"""
    res = multicall([(comptroller, S_SEIZE + encode(["address", "address", "uint256"], [m_debt, m_coll, r])) for r in repays]
                    + [(m_coll, S_SHARE), (m_coll, S_CASH)])
    seized = []
    for ok, ret in res[:len(repays)]:
        seized.append(word_int(ret, 1) if ok and len(ret) >= 64 and word_int(ret, 0) == 0 else None)
    ok_s, rs = res[len(repays)]
    ok_c, rc = res[len(repays) + 1]
    share, src = (word_int(rs), "onchain") if ok_s and len(rs) >= 32 and word_int(rs) < 10 ** 18 else (SHARE_DEFAULT, "default")
    return seized, share, src, (word_int(rc) if ok_c and len(rc) >= 32 else None)


# ---------- 市場・借り手（fb_moonwell_hold_base から写した。Comptroller は相手の cToken から読む） ----------

def load_markets(state, now):
    """相手が呼んだ cToken の comptroller() → その市場を読む。comptroller() が一致し underlying() を持つ cToken だけ使う。"""
    if state.get("markets") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    try:
        raw_c = call(EVIDENCE_TARGETS[0], S_COMPTROLLER)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        raise ValueError("market_config_bad") from None
    comptroller = word_addr(raw_c[:32]) if len(raw_c) >= 32 else ZERO
    if comptroller == ZERO:
        raise ValueError("market_config_bad")
    try:
        ms = [m.lower() for m in decode(["address[]"], call(comptroller, S_ALL))[0]]
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        raise ValueError("market_config_bad") from None
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(m, S_COMPTROLLER) for m in ms] + [(m, S_UNDERLYING) for m in ms]
                    + [(comptroller, S_CF), (comptroller, S_INC), (comptroller, S_ORACLE)])
    n = len(ms)
    markets, skipped = {}, 0
    for i, m in enumerate(ms):
        okc, rc = res[i]
        oku, ru = res[n + i]
        if not (okc and len(rc) >= 32 and word_addr(rc[:32]) == comptroller and oku and len(ru) >= 32):
            skipped += 1
            continue
        markets[m] = word_addr(ru[:32])
    tail = res[2 * n:]
    if not markets or not all(ok and len(r) >= 32 for ok, r in tail):
        raise ValueError("market_config_bad")
    state["markets"] = markets
    state["comptroller"] = comptroller
    state["markets_skipped"] = skipped
    state["cf"] = word_int(tail[0][1])
    state["inc"] = word_int(tail[1][1])
    state["oracle"] = word_addr(tail[2][1][:32])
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
                         "repay": word_int(d, 2)})
    return borrowers, liqs


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    markets = list(state["markets"])
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)

    known = state.setdefault("borrowers", {})
    if "fwd" not in state:
        state["fwd"] = max(0, head - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, head - BACK_MAX)
        for s in SEED_USERS:
            known.setdefault(s, 0)
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, head)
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
        keep = sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS]
        state["borrowers"] = dict(keep)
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
        out.append({"m": m, "bal": bal, "borrow": borrow, "rate": rate, "price": word_int(rp)})
    return out


def native_price(state):
    """(SEI のドル価格, 出どころ)。ラップした SEI を裏付けにする市場のオラクル価格。無い・おかしい値なら高めの仮の値（ガス代を多めに引く側）。"""
    for m, und in state["markets"].items():
        if und == WNATIVE.lower():
            try:
                p = word_int(call(state["oracle"], S_PRICE + addr_word(m))) / 1e18
            except RpcError as e:
                if not (e.data or "revert" in str(e).lower()):
                    raise
                break
            if 0.001 < p < NATIVE_USD_CAP:
                return p, "oracle"
            break
    return NATIVE_USD_CAP, "cap"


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
            seen = state.get("unsold_eps", {}).pop(lq["borrower"], None)
            if seen and lq["block"] > seen:      # 売り先が無くて数えなかったが、清算できることは先に見ていた
                state["unsold_seen_first_cum"] = state.get("unsold_seen_first_cum", 0) + 1
        else:
            race["unknown"] += 1
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def _try(c, token, pair, borrower, repay, which, reverts):
    """1 通りを試算して c に書く。→ calldata か None"""
    if repay <= 0:
        return None
    try:
        data, shape = simulate(token, pair["m_debt"], borrower, repay, pair["m_coll"])
        if shape != "code0":
            c["ret"] = shape
        return data
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        d = e.data[:10] if len(e.data) >= 10 else ""
        name = d or str(e.err.get("message", ""))[-40:] or "revert"
        reverts[name] = reverts.get(name, 0) + 1
        c[which] = "revert"
        return None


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
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    short = shortfalls(state)
    eps = state.setdefault("episodes", {})
    short_set = {b for b, _ in short}
    for b in [b for b in eps if b not in short_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    native_usd, native_src = native_price(state) if short else (0.0, "none")
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in short_set}
    state["skip"] = skip
    todo = [(b, sf) for b, sf in short if b not in skip][:MAX_CANDIDATES]
    cands, reverts, positive_now, big_usd, big_capital, unsold_usd = [], {}, 0, 0.0, 0.0, 0.0
    unsold_eps = state.setdefault("unsold_eps", {})
    for b in [b for b in unsold_eps if b not in short_set]:
        unsold_eps.pop(b)
    for borrower, sf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            pair = pick_pair(positions_of(state, borrower), state["cf"], state["inc"])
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
        if native_usd <= 0:
            fail(res, "price_unreliable", "SEI の価格が取れない")
            continue
        token = state["markets"][pair["m_debt"]]
        if not funded(state, token, pair["m_debt"]):
            fail(res, "model_only", "残高を仮に置けない借入の資産 " + token)     # 同じ取引を試算できない → 数えない
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        res["opportunities"] += 1
        full_repay = pair["repay"]
        cap_repay = capped(full_repay, pair["debt_price"], CAPITAL_USD)
        c = {"borrower": borrower, "shortfall_usd": round(sf / 1e18, 4), "m_debt": pair["m_debt"], "m_coll": pair["m_coll"],
             "coll_asset": state["markets"][pair["m_coll"]], "block": head}
        try:
            data = _try(c, token, pair, borrower, cap_repay, "cap", reverts)
            full_ok = data if cap_repay == full_repay else _try(c, token, pair, borrower, full_repay, "full", reverts)
            seized, share, share_src, cash = seize_info(state["comptroller"], pair["m_debt"], pair["m_coll"], [cap_repay, full_repay])
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        c["seize_share"] = round(share / 1e18, 4)
        c["seize_share_src"] = share_src
        if full_ok and seized[1] is not None:        # 元手に上限が無い場合の額（観測。est_net_usd には入れない）
            _g, f_paid, f_diff = hold_usd(kept_tokens(seized[1], share), pair["rate"], pair["coll_price"], full_repay, pair["debt_price"])
            c["full"] = {"repay_usd": round(f_paid, 4), "hold_usd": round(f_diff, 4)}
            big_usd += max(0.0, f_diff)
            big_capital += f_paid
        if not data or seized[0] is None:
            fail(res, "sim_revert_protocol")
            c["result"] = "sim_revert_protocol"
            cands.append(c)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        kept = kept_tokens(seized[0], share)
        got, paid, diff = hold_usd(kept, pair["rate"], pair["coll_price"], cap_repay, pair["debt_price"])
        gas, gas_src = gas_of(token, pair["m_debt"], data)
        cost, net = net_usd(diff, gas, gas_price, native_usd)
        redeemable = cash is not None and cash >= kept * pair["rate"] // 10 ** 18
        c.update({"result": "sim_ok", "repay_usd": round(paid, 4), "kept_ctokens": str(kept), "hold_usd": round(diff, 6),
                  "redeemable": redeemable, "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "calldata": {"to": pair["m_debt"], "selector": "0x" + data[:4].hex(), "bytes": len(data)}})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        if not redeemable:
            fail(res, "model_only", "担保の市場に引き出せる現金が足りない " + pair["m_coll"])     # 持っても戻せない → 数えない
            c["result"] = "not_redeemable"
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        coll_asset = state["markets"][pair["m_coll"]]
        if coll_asset not in LIQUID and coll_asset != token:
            fail(res, "not_sellable", "売り先を確かめていない担保 " + coll_asset)     # オラクル価格だけのプラスは数えない（P59）
            c["result"] = "not_sellable"
            unsold_usd += net
            unsold_eps.setdefault(borrower, head)
            skip[borrower] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        if borrower not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[borrower] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "comptroller": state["comptroller"], "markets": len(state["markets"]),
        "markets_skipped": state.get("markets_skipped", 0),
        "evidence_markets_match": [t for t in EVIDENCE_TARGETS if t in state["markets"]],
        "borrowers": len(state.get("borrowers", {})), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "capital_usd": CAPITAL_USD, "mark": "comp2_oracle（押収した cToken をオラクル価格で持つ前提。売値ではない）",
        "full_hold_usd_now": round(big_usd, 4), "full_capital_usd_now": round(big_capital, 2),
        "unsold_hold_usd_now": round(unsold_usd, 4), "unsold_seen_first_cum": state.get("unsold_seen_first_cum", 0),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": reverts,
        "native_usd": round(native_usd, 4), "native_src": native_src, "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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
