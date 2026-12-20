"""fb_moonwell_hold_base：Base の Moonwell（Compound v2 型）で「自己資金で返済して、押収した mToken をそのまま持つ」清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、定期の bot 作り）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ。依頼も出さない）。
まねた相手（wiki status/markets.json の comp2_base_0x628ff6・comp2_base_0xedc817、12-17 の 24 時間。notes/earners/2026-12-17-sei-0xb8bca973.md。
数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  EOA 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c（送信者＝清算者。契約を使わない）。mToken の
  liquidateBorrow(address,uint256,address)（関数 0xf5e3c462）を直接呼ぶ。フラッシュ無し・スワップ無し。押収した mToken を持つ。
  1. 証拠の取引 0x7128f32781df348beded136abfd2644c7b8f13f5854274fae4125ab0042ff0fc（ブロック 71516440）：呼び先 mWETH 0x628ff693…d457、
     返済 0.2029 WETH、押収 mEURC（0xb682c840…01a2）1202783462864。純益 +28.69 ドル、清算できる状態になってから 300 秒より後。
  2. 0xb25917e016b2cf41c69463e721f7fc1f9ba02bc1855293c48ff8c8bc6f10a6ed（呼び先 mUSDC 0xedc817a2…6c22、返済 2.70 USDC、押収 mWETH、+0.25 ドル、300 秒より後）。
  3. 0x991d6928f2637a0c41df40aa2216e9aaacf4aa5c7bfa647ef716c316299a5ee4（返済 2.58 USDC、押収 mWETH、+0.25 ドル、300 秒より後）。
なぜ：fb_liq_moonwell_base は「フラッシュで借りて、担保を売って返す」形なので、売るプールが無い・売ると足りない担保（例：EURC）の清算を
  見送っている。相手は売らずに mToken を持つので取れる（24 時間で「遅くても取れた額」28.83 ドル）。その分がいくら残っているかを数え直す。
重複なし：fb_liq_moonwell_base・cx_base_*_dust はどれもフラッシュ＋換金。fb_morpho_hold_base は Morpho。Moonwell で自己資金・保持の形を試算する単位は無い。
やること（1 回 = 60 秒ごと。相手は 5 分より後に取っているので、ブロック単位の速さは要らない）：
  1. Comptroller.getAllMarkets() で市場を読む（各 mToken の comptroller() が一致するものだけ使う）。
  2. Borrow・LiquidateBorrow のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  3. getAccountLiquidity で shortfall > 0 の借り手を見つけ、借入が最大の市場・担保が最大の市場を選ぶ。
  4. 借入の mToken の liquidateBorrow(借り手, 返済額, 担保の mToken) を、仮の送り主から eth_call する。仮の送り主には state override で
     借入の資産の残高と mToken への承認だけを置く（＝ 自己資金を持っている場合と同じ取引。相手が送った取引と同じ宛先・同じ関数）。
     戻り値が 0（成功）のときだけ先へ進む。
  5. 受け取る mToken は、プロトコルが清算の中で使うのと同じ Comptroller.liquidateCalculateSeizeTokens の値から、
     担保の市場の protocolSeizeShareMantissa（プロトコルの取り分）を引いた量。これを exchangeRate とオラクル価格でドルにし、
     返済額とガス代（見積もり × gasPrice ＋ L1 の分）を引く ＝ 純益。
  6. 2 通りを試算する：元手の上限（CAPITAL_USD）までの返済と、清算できる最大。est_net_usd・sim_positive_step に数えるのは元手の上限までの分で、
     担保の市場に引き出せる現金（getCash）が足りるものだけ（引き出せない mToken は持っても戻せない）。
  7. 他人の清算（LiquidateBorrow）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：純益は「担保を Moonwell のオラクル価格で持てる」前提の値（売値ではない）。持った後の値下がりは見ていない。
  liquidateBorrow の戻り値は成否だけなので、受け取る量は 5 の計算（プロトコルと同じ関数の読み取り）で出している。
  本番にするには自己資金と、持った mToken をどうするかの決めが要る（オーナーの判断）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_moonwell_hold_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

# ---------- 市場ごとの設定 ----------
COMPTROLLER = "0xfBb21d0380beE3312B33c4353c8936a0F13EF26C"   # Moonwell（Base）。fb_liq_moonwell_base と同じ。毎回オンチェーンで確かめる
EARNER = "0xb8bca97339555fae3fdc2f71fe9101ca70111b6c"
EARNERS = (EARNER,)
EVIDENCE_TX = "0x7128f32781df348beded136abfd2644c7b8f13f5854274fae4125ab0042ff0fc"
# 相手が呼んだ・押収した mToken（mWETH・mUSDC・mEURC）。市場の一覧に入っているかを毎回出す
EVIDENCE_TARGETS = ("0x628ff693426583d9a7fb391e54366292f509d457", "0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22",
                    "0xb682c840b5f4fc58b20769e691a6fa1305a501a2")
SEED_USERS = ("0xbf65b64721cada18d23dfc68050dcdfe91fea897", "0xbaef50f94013637e1ddeb267bf8c2b37ccc3c393",
              "0xcf983ad552e8109706d9f883e294cd5511f9cdce")           # 相手が清算した借り手
WETH = "0x4200000000000000000000000000000000000006"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

CAPITAL_USD = 10.0        # 元手の上限（fb_morpho_hold_base と同じ。これを超える返済は est_net_usd に入れない）
SHARE_DEFAULT = 3 * 10 ** 16   # protocolSeizeShareMantissa が読めない市場の仮の値（3%。読めなかったことは seize_share_src に出す）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の送り主（eth_call の from に使うだけ）
BIG = 10 ** 30            # 仮に置く残高・承認
SLOTS = tuple(range(0, 13)) + (51, 52, 101, 102)            # ERC20 の残高・承認の mapping がありそうな slot
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
LOG_CHUNK = 2000
FWD_CHUNKS = 5            # 新しい側：1 回に最大 1 万ブロック
BACK_CHUNKS = 3           # 古い側：1 回に 6,000 ブロックずつさかのぼる
BACK_MAX = 1_300_000      # さかのぼる上限（約 30 日）
FWD_START = 3000
ADDR_PER_CALL = 10        # 公開ノードは eth_getLogs のアドレスを 10 個までしか受けないことがある（fb_liq_moonwell_base の初回で分かった）
MAX_BORROWERS = 4000
MC_CHUNK = 150
MAX_CANDIDATES = 8        # 1 回に試算する借り手の数
MIN_REPAY_USD = 0.5       # これ未満の返済は塵として試算しない（取り分は返済の 1 割弱。ガスで消える）
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 450_000
L1_FEE_USD = 0.02         # L1 に載せる分の見積もり（fb_liq_moonwell_base と同じ）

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


# ---------- 計算 ----------

def usd(amount, price):
    """Compound 型のオラクル価格（1e36 / 10^小数桁 の目盛り）でドルにする。"""
    return amount * price / 1e36


def kept_tokens(seize_tokens, share):
    """清算者が受け取る mToken（押収の量 − プロトコルの取り分）。MToken の seize と同じ丸め（取り分は切り捨て）。"""
    return seize_tokens - seize_tokens * share // 10 ** 18


def hold_usd(kept, rate, coll_price, repay, debt_price):
    """(持つ担保のドル, 返済のドル, 差額)。mToken → 裏付けの資産は exchangeRate（1e18 の目盛り、切り捨て）。"""
    got = usd(kept * rate // 10 ** 18, coll_price)
    paid = usd(repay, debt_price)
    return got, paid, got - paid


def net_usd(profit_usd, gas, gas_price_wei, eth_usd):
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, close_factor, incentive):
    """借り手の建玉から（借入の市場, 担保の市場, 返済の上限）を選ぶ（fb_liq_moonwell_base と同じ決め方）。
    positions：[{"m": mToken, "bal": mToken 残高, "borrow": 借入, "rate": exchangeRate, "price": オラクル価格}]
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
    """本番で送るのと同じ calldata（借入の mToken の liquidateBorrow。返済は送り主から引き取られる）。"""
    return S_LIQUIDATE + encode(["address", "uint256", "address"], [borrower, repay, m_coll])


def funds_override(token, spender):
    """仮の送り主に、借入の資産の残高と mToken への承認を置く state override（mapping の slot を一通り）。"""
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
    """→ calldata。戻り値が 0 でない（プロトコルが断った）・リバートなら RpcError。"""
    data = liq_data(borrower, repay, m_coll)
    ret = call(m_debt, data, frm=DRY_OWNER, override=funds_override(token, m_debt))
    code = word_int(ret) if len(ret) >= 32 else -1
    if code != 0:
        raise RpcError({"code": 3, "message": "execution reverted: liquidateBorrow returned %d" % code, "data": "0x"})
    return data


def gas_of(token, m_debt, data):
    tx = {"from": DRY_OWNER, "to": m_debt, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", funds_override(token, m_debt)]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def seize_info(m_debt, m_coll, repays):
    """プロトコルと同じ関数で、返済額ごとの押収 mToken・プロトコルの取り分・担保の市場の現金を読む。
    → ([押収の量 か None, ...], 取り分, 取り分の出どころ, 現金 か None)"""
    res = multicall([(COMPTROLLER, S_SEIZE + encode(["address", "address", "uint256"], [m_debt, m_coll, r])) for r in repays]
                    + [(m_coll, S_SHARE), (m_coll, S_CASH)])
    seized = []
    for ok, ret in res[:len(repays)]:
        seized.append(word_int(ret, 1) if ok and len(ret) >= 64 and word_int(ret, 0) == 0 else None)
    ok_s, rs = res[len(repays)]
    ok_c, rc = res[len(repays) + 1]
    share, src = (word_int(rs), "onchain") if ok_s and len(rs) >= 32 and word_int(rs) < 10 ** 18 else (SHARE_DEFAULT, "default")
    return seized, share, src, (word_int(rc) if ok_c and len(rc) >= 32 else None)


# ---------- 市場・借り手（fb_liq_moonwell_base から写した） ----------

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
        to = min(frm + LOG_CHUNK - 1, head)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"] - 1
        frm = max(state["back_floor"], to - LOG_CHUNK + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(markets, frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_back:" + str(e)[:120])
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


def eth_price(state):
    """ETH のドル価格（WETH を裏付けにする市場のオラクル価格）。ガス代の換算に使う。取れなければ 0。"""
    for m, u in state["markets"].items():
        if u == WETH.lower():
            p = word_int(call(state["oracle"], S_PRICE + addr_word(m))) / 1e18
            return p if 100 < p < 100000 else 0.0
    return 0.0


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
        return simulate(token, pair["m_debt"], borrower, repay, pair["m_coll"])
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
    eth_usd = eth_price(state) if short else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if short else 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in short_set}
    state["skip"] = skip
    todo = [(b, sf) for b, sf in short if b not in skip][:MAX_CANDIDATES]
    cands, reverts, positive_now, big_usd, big_capital = [], {}, 0, 0.0, 0.0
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
        if eth_usd <= 0:
            fail(res, "price_unreliable", "ETH の価格が取れない")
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
            seized, share, share_src, cash = seize_info(pair["m_debt"], pair["m_coll"], [cap_repay, full_repay])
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
        cost, net = net_usd(diff, gas, gas_price, eth_usd)
        redeemable = cash is not None and cash >= kept * pair["rate"] // 10 ** 18
        c.update({"result": "sim_ok", "repay_usd": round(paid, 4), "kept_mtokens": str(kept), "hold_usd": round(diff, 6),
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
        "head": head, "markets": len(state["markets"]), "markets_skipped": state.get("markets_skipped", 0),
        "evidence_markets_match": [t for t in EVIDENCE_TARGETS if t in state["markets"]],
        "borrowers": len(state.get("borrowers", {})), "shortfall_accounts": len(short), "skipped_accounts": len(short) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor")},
        "capital_usd": CAPITAL_USD, "mark": "moonwell_oracle（押収した mToken をオラクル価格で持つ前提。売値ではない）",
        "full_hold_usd_now": round(big_usd, 4), "full_capital_usd_now": round(big_capital, 2),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": reverts,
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
