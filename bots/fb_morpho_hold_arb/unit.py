"""fb_morpho_hold_arb：Arbitrum の Morpho Blue で「自己資金で返済して担保をそのまま持つ」清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、オーナー指示「fable に、稼いでる bot をまねするかたちで作らせて」）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ）。
まねた相手（notes/earners/2026-12-17-arbitrum-0xb1c7571c.md。wiki status/markets.json の morpho_arbitrum：24 時間で清算 9 件・清算者 2 人・
  遅くても取れた割合 0.71・遅くても取れた額 1.60 ドル。Morpho Blue（Arbitrum）0x6c247b1F6182318877311737BaC0844bAa518F5e）：
  1. 清算者 0xb1c7571cd7c3ae3a812b27186a7eb5bc8dfe665d（呼び出し先 0x538d7d33ddf725467a65ad8dd9694d2fa5a1352e、関数 0xc6fe8747、
     送信者 0xb7198faa765e957486e78786bc40b04b328fa194）。フラッシュ無し・スワップ無し。
     証拠の取引 0x51e25c28ad77e2a93bc6e410835fa3b248fc8ec1715a53b1ad349a654de840a8（+1.60 ドル、清算できる状態になってから 300 秒より後）。
  2. 清算者 0xb41b4f02e1d0d9680a820568d00740121c86b4fb：Morpho を直接呼ぶ（関数 0xd8eabcb8 ＝ liquidate(...)。この単位が試算するのと同じ関数）。
     24 時間で 6 件、どれも 0 ドル級（例 0xa0e444c2a150406c29839390236f015757f2ae51e82902efd4c75a6b44ab1c30、−0.0052 ドル）＝ 塵は取っても赤字という見本。
  数字はサーバーの u_liq_missed（12-17 14:00 JST の 24 時間）の測定。
やること（1 回 = 60 秒ごと）：
  1. Morpho の API から healthFactor ≤ 1.02 の借り手を取り、オンチェーンの position・market・オラクルの price() で清算できるかを確かめる。
  2. 清算できる借り手ごとに Morpho.liquidate(市場, 借り手, 取る担保, 0, "") を、仮の送り主から eth_call する。
     仮の送り主には state override で借入の資産の残高と Morpho への承認だけを置く（＝ 自己資金を持っている場合と同じ取引）。
     戻り値（取った担保, 払った返済）から、担保を Morpho のオラクル価格で数えた差額 − ガス代 ＝ 純益。
  3. 2 通りを試算する：元手の上限（CAPITAL_USD）までの返済と、清算できる最大。est_net_usd・sim_positive_step に数えるのは元手の上限までの分だけ。
  4. 他人の清算（Liquidate）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：hold_usd は「担保をオラクル価格で持ち続けられる」前提の値（売値ではない）。持った後の値下がりは見ていない。
  12-18 から est_net_usd に数えるのは、担保を今 Uniswap v3 で借入の資産まで売った見積もり − 返済 − ガス代（12-27 から売るガスも）。清算と売る見積もりは別々の eth_call で、通しの試算ではない。
  本番にするには自己資金と、持った担保をどうするかの決めが要る（オーナーの判断）。この単位は依頼（intents）を出さない。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結。
"""
import json
import re
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_morpho_hold_arb"
CHAIN = "arbitrum"
CHAIN_ID = 42161
RELAY = "http://127.0.0.1:8545/paper/arbitrum"
API = "https://api.morpho.org/graphql"

# ---------- 市場ごとの設定 ----------
MORPHO = "0x6c247b1F6182318877311737BaC0844bAa518F5e"       # Morpho Blue（Arbitrum。bots/u_liq_missed の morpho_arbitrum と同じ）
EARNERS = ("0xb1c7571cd7c3ae3a812b27186a7eb5bc8dfe665d", "0xb41b4f02e1d0d9680a820568d00740121c86b4fb")
EVIDENCE_TX = "0x51e25c28ad77e2a93bc6e410835fa3b248fc8ec1715a53b1ad349a654de840a8"
WNATIVE = "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1"
USDC = "0xaf88d065e77c8cC2239327C5EDb3A432268e5831"
V3_FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"   # Uniswap v3（ETH のドル価格を WETH/USDC 0.05% のプールから読む。ガス代の換算だけに使う）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
L1_FEE_USD = 0.01
# 12-24 builder-fable-api：research レーンで測った（head 536,107,323）。幅 10000 は 3 回中 1 回「log range 9999 needs more than 40 chunks
# of 100」と中継に断られ、5000・2500・2000・1000・625・500・250・156・100・50 は各 3 回とも通った（中継が提供元の幅 100 に自分で分ける。
# 上限は 40 本 ＝ 4000 ブロック、幅 50 の提供元なら 2000）。始めの幅は、どの提供元でも通る 2000 にする。
LOG_CHUNK = 2000
LOG_CHUNK_MIN = 100       # 中継の提供元でいちばん狭い幅（logs_range_too_large の上限）
LOG_TRIES = 8             # 1 回の中で、幅を狭めて同じ所から読み直す回数の上限
LOG_BUDGET_SEC = 15       # ログ読みに使う時間の上限（1 本目は必ず読む）
LOG_REGROW_SEC = 3600     # 断られた幅は 1 時間は試し直さない（中継が断った提供元を覚えている時間と同じ）
FWD_START = 10000         # 始めに戻る幅（1 回で読み切れる LOG_CHUNK × FWD_CHUNKS。前は 20000）
FWD_MAX_GAP = 40000       # これより遅れたら FWD_START まで読み飛ばす（約 2.8 時間ぶん。飛ばした数は log_skipped）
RELAY_SPLIT = re.compile(r"more than (\d+) chunks of (\d+)")

CAPITAL_USD = 10.0        # 元手の上限（live/limits.yaml の全体の上限と同じ額。これを超える返済は est_net_usd に入れない）
WATCH_HF = 1.02
WATCH_PAGES = 2
MIN_POTENTIAL_USD = 0.02  # 清算報酬の見込み（返済できる額 ×（倍率 − 1））がこれ未満は塵として試算しない
MAX_CANDIDATES = 8
MC_CHUNK = 150
LOG_LAG = 2
FWD_CHUNKS = 5
STEP_BUDGET_SEC = 40
SKIP_FAIL_SEC = 900
# 12-19 13:55：変わりにくい理由は長く飛ばす（fb_liq_morpho_arb と同じ）。前は全部 15 分で、1 回 8 件 × 15 回 ＝ 借入の大きい順の上位 120 件
# （売り先の無い担保・にせの巨額の市場）だけを回り続け、それより小さい借り手は 1 度も試算されなかった。
SKIP_LONG_SEC = {"dust_skipped": 21600, "model_only": 21600, "not_sellable": 21600, "sell_short": 7200}
GAS_FALLBACK = 250_000
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の送り主（eth_call の from に使うだけ）
BIG = 10 ** 30            # 仮に置く残高・承認
SLOTS = tuple(range(0, 13)) + (51, 52, 101, 102)            # ERC20 の残高・承認の mapping がありそうな slot
ZERO = "0x" + "0" * 40

Q = """query($c:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { healthFactor user{address}
  market{marketId lltv loanAsset{address decimals} collateralAsset{address decimals}}
  state{borrowAssets borrowAssetsUsd collateralUsd} } } }""" % WATCH_HF

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
S_LIQUIDATE = sel("liquidate(" + MP + ",address,uint256,uint256,bytes)")     # 相手 2 が呼んだ関数（0xd8eabcb8）
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS = sel("idToMarketParams(bytes32)")
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_BALANCE, S_ALLOWANCE = sel("balanceOf(address)"), sel("allowance(address,address)")
S_V3POOL, S_SLOT0 = sel("getPool(address,address,uint24)"), sel("slot0()")
# 12-17 17:45 Opus（P59）：本番（live/bots/morpho_hold_base）と同じ「今売れるか」の確認。売り先の無い担保（オラクルだけ高い）をプラスに数えない
QUOTER_V2 = "0x61fFE014bA17989E743c5F6cB21bF9697530B21e"   # Uniswap v3 QuoterV2
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
SELL_MIN_RATIO = 0.90      # 今売っても返済額の 9 割以上になる担保だけ数える（本番と同じ）
V3_OVERHEAD_GAS = 120_000  # 12-27：v3 で売るときの承認・受け渡し・コールバックの分（Quoter の gasEstimate に足す。前は v3 の売るガスを引いていなかった）
FUNDED_RETRY_SEC = 86400   # 12-27：仮の残高を置けなかったトークンを確かめ直す間隔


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


def api(query, variables):
    r = SESSION.post(API, json={"query": query, "variables": variables}, timeout=30).json()
    if r.get("errors"):
        raise RuntimeError("api: " + json.dumps(r["errors"])[:200])
    return r.get("data") or {}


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
    """RPC・API の失敗 → 理由コード。"""
    m = str(e).lower()
    if "archive requests require" in m or "personal token" in m:
        # 12-24 earner-fable：鍵の無い提供元が、少し前のブロックのログを「Archive requests require a personal token」と断る。
        # 単位の誤りではないので errors に数えない（rpc_ で始めない）。中継が提供元を回すので、次の回に同じ所からまた読む。
        return "provider_archive"
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "beyond current head" in m or "above the latest" in m:
        # 12-24：「block range extends beyond current head block」は提供元の遅れ。前は "range" に先に当たって rpc_range に数えていた
        return "rpc_lag"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


# ---------- Morpho の計算（live/bots/liq_morpho_base から写した） ----------

def to_assets_up(shares, total_assets, total_shares):
    """Morpho の toAssetsUp（借入）と同じ丸め。"""
    return (shares * (total_assets + 1) + (total_shares + 10 ** 6) - 1) // (total_shares + 10 ** 6)


def lif_of(lltv):
    """Morpho の清算報酬の倍率：min(1.15, 1 / (0.3 × LLTV + 0.7))。"""
    return min(1.15, 1 / (0.3 * lltv / 1e18 + 0.7))


def liquidatable(borrowed, collateral, price, lltv):
    """Morpho：借入 > 担保 × 価格 / 1e36 × lltv / 1e18 なら清算できる。"""
    return borrowed > collateral * price // 10 ** 36 * lltv // 10 ** 18


def plan(borrowed, shares, collateral, price, lltv, cap_loan):
    """試算する 2 通り → {"cap": (seized, repaidShares), "full": (...)}。どちらか一方だけを 0 でなくする（Morpho の決まり）。
    full：担保で返済を賄えるなら借入の全部（shares）、足りなければ担保の全部。cap：返済が cap_loan（借入の資産の量）を超えない担保の量。"""
    lif = lif_of(lltv)
    coll_in_loan = collateral * price // 10 ** 36
    full = (0, shares) if coll_in_loan / lif >= borrowed else (collateral, 0)
    full_repay = borrowed if full[0] == 0 else int(coll_in_loan / lif)
    if cap_loan >= full_repay:
        return {"cap": full, "full": full, "full_repay": full_repay}
    seized = min(collateral, int(cap_loan * lif * 10 ** 36 / max(price, 1)))
    return {"cap": (seized, 0) if seized > 0 else None, "full": full, "full_repay": full_repay}


def hold_profit(seized, repaid, price):
    """担保を Morpho のオラクル価格で数えた差額（借入の資産の量）。"""
    return seized * price // 10 ** 36 - repaid


def reverted(e):
    """チェーンの上で断られたか（False ＝ 通信の失敗。「できない」とは決められない）。"""
    return isinstance(e, RpcError) and bool(e.data or any(x in str(e).lower() for x in ("revert", "out of gas", "invalid opcode")))


def v3_quote(tin, tout, amount):
    """Uniswap v3 の 4 つの手数料でいちばん多く受け取れる (量, ガスの見積もり)。プールが無ければ (0, 0)。1 つも読めず通信の失敗があれば、その失敗を上げる。"""
    best, err = (0, 0), None
    for fee in (100, 500, 3000, 10000):
        try:
            ret = call(QUOTER_V2, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(tin, tout, amount, fee, 0)]))
            best = max(best, (word_int(ret), word_int(ret, 3)))
        except Exception as e:  # noqa: BLE001
            err = err if reverted(e) else e
    if not best[0] and err:
        raise err
    return best


def sell_usd(token, amount, loan, lpx, ldec, native_usd):
    """担保 amount を今 Uniswap v3 で借入の資産まで売ると → (ドル, 売るガスの見積もり)。売り先が無ければ (0, 0)。
    12-27：WETH で受ける道は、借入の資産に替え終わった量で数える（前は slot0 の値段で数え、替える手数料・値ずれを引いていなかった）。"""
    weth = WNATIVE.lower()
    if token.lower() == loan.lower():
        return amount / 10 ** ldec * lpx, 0
    got, gas = v3_quote(token, loan, amount)
    if weth not in (token.lower(), loan.lower()):
        mid, gas1 = v3_quote(token, weth, amount)
        if mid / 1e18 * native_usd > got / 10 ** ldec * lpx:      # WETH のほうが高く見えるときだけ、その先も見積もる
            out, gas2 = v3_quote(weth, loan, mid)
            if out > got:
                got, gas = out, gas1 + gas2
    return got / 10 ** ldec * lpx, gas + V3_OVERHEAD_GAS if got else 0


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


# ---------- 試算する取引 ----------

def liq_data(mp, borrower, seized, shares):
    """本番で送るのと同じ calldata（Morpho.liquidate、data は空 ＝ コールバック無し・返済は送り主から引き取られる）。"""
    return S_LIQUIDATE + encode([MP, "address", "uint256", "uint256", "bytes"], [tuple(mp), borrower, seized, shares, b""])


def funds_override(token):
    """仮の送り主に、借入の資産の残高と Morpho への承認を置く state override（mapping の slot を一通り）。"""
    diff, big = {}, "0x" + BIG.to_bytes(32, "big").hex()
    for i in SLOTS:
        inner = kec(encode(["address", "uint256"], [DRY_OWNER, i]))
        diff["0x" + inner.hex()] = big
        diff["0x" + kec(encode(["address", "bytes32"], [MORPHO, inner])).hex()] = big
    return {token: {"stateDiff": diff}}


def funded(state, token):
    """override で残高と承認が本当に置けたか（置けないトークンは試算しない）。結果は覚えておく（置けなかったものは 1 日で確かめ直す）。"""
    memo, no_at, now = state.setdefault("funded", {}), state.setdefault("funded_no_at", {}), time.time()
    if token not in memo or (not memo[token] and now - no_at.get(token, 0) > FUNDED_RETRY_SEC):
        ov = funds_override(token)
        try:
            bal = word_int(call(token, S_BALANCE + addr_word(DRY_OWNER), override=ov))
            alw = word_int(call(token, S_ALLOWANCE + addr_word(DRY_OWNER) + addr_word(MORPHO), override=ov))
            memo[token] = bool(bal >= BIG and alw >= BIG)
        except RpcError as e:
            if not reverted(e):
                raise                # 12-27：通信の失敗は「置けない」ではない（前は 1 回の失敗で、そのトークンの市場をずっと外していた）
            memo[token] = False
        if not memo[token]:
            no_at[token] = int(now)
    return memo[token]


def simulate(mp, borrower, seized, shares):
    """→ (取った担保, 払った返済, calldata)。リバートなら RpcError。"""
    data = liq_data(mp, borrower, seized, shares)
    ret = call(MORPHO, data, frm=DRY_OWNER, override=funds_override(mp[0]))
    s, r = decode(["uint256", "uint256"], ret[:64])
    return s, r, data


def gas_of(mp, data):
    tx = {"from": DRY_OWNER, "to": MORPHO, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", funds_override(mp[0])]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def native_price(state, now):
    """ETH のドル価格（Uniswap v3 の WETH/USDC 0.05% の slot0）。ガス代の換算にだけ使う。取れなければ 0。"""
    c = state.get("native")
    if c and now - c["t"] < 300:
        return c["p"]
    p = 0.0
    try:
        pool = word_addr(call(V3_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [WNATIVE, USDC, 500]))[:32])
        if pool != ZERO:
            sq = word_int(call(pool, S_SLOT0))
            raw = (sq / 2 ** 96) ** 2                     # token1 / token0（最小単位）
            p = raw * 1e12 if WNATIVE.lower() < USDC.lower() else 1e12 / raw
    except Exception:  # noqa: BLE001
        p = 0.0
    p = p if 100 < p < 100000 else 0.0
    state["native"] = {"t": now, "p": p}
    return p


# ---------- 見張り・ログ ----------

def refresh_watch(state):
    """API から healthFactor ≤ WATCH_HF の借り手。→ {user:market: {...}}"""
    items = []
    for page in range(WATCH_PAGES):
        q = Q if page == 0 else Q.replace("marketPositions(first:1000,", f"marketPositions(first:1000, skip:{page * 1000},")
        got = (api(q, {"c": [CHAIN_ID]}).get("marketPositions") or {}).get("items", [])
        items += got
        if len(got) < 1000:
            break
    w = {}
    for it in items:
        m = it.get("market") or {}
        la, ca = m.get("loanAsset") or {}, m.get("collateralAsset") or {}
        stt = it.get("state") or {}
        if not la.get("address") or not ca.get("address") or not m.get("marketId"):
            continue
        ldec = int(la.get("decimals") or 18)
        bamt = float(stt.get("borrowAssets") or 0) / 10 ** ldec
        if bamt <= 0:
            continue
        user, mid = it["user"]["address"].lower(), m["marketId"].lower()
        w[user + ":" + mid] = {"market": mid, "user": user, "ldec": ldec, "lpx": float(stt.get("borrowAssetsUsd") or 0) / bamt}
    state["watch"] = w
    return w


def parse_liqs(logs):
    out = []
    for lg in logs:
        t = lg.get("topics") or []
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if len(t) >= 4 and t[0] == T_LIQ and len(d) >= 96:
            out.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "market": t[1].lower(),
                        "liquidator": "0x" + t[2][-40:].lower(), "user": "0x" + t[3][-40:].lower(),
                        "repaid": word_int(d, 0), "seized": word_int(d, 2)})
    return out


def narrower(chunk, err):
    """断られた幅 → 次に試す幅。中継が「more than N chunks of L」と言えば N × L 以下、そうでなければ半分。"""
    nxt = chunk // 2
    m = RELAY_SPLIT.search(str(err))
    if m:
        nxt = min(nxt, int(m.group(1)) * int(m.group(2)))
    return max(LOG_CHUNK_MIN, nxt)


def scan(state, head, res):
    """他人の清算（Liquidate）のログを新しい側へ読む。"""
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
    # 12-19 13:45：Arbitrum の中継には eth_getLogs の幅が 100 ブロックまでの提供元がある（logs_range_too_large。RPC の答え
    # fb-20261219-1255-silo1-arb-dryrun で確認）。幅 10000 のままだと毎回断られて他人の清算を読めない（rpc_range）。
    # 12-24 builder-fable-api：前の直しは「断られたら 1/4 にして次の回に」「幅は戻さない」「幅 × 20 より遅れたら読み飛ばす」だった。
    # 幅が 100 に落ちたまま（1 回 500 ブロック。Arbitrum は 1 分に約 240 ブロック進む）で、中継の空き待ち（no capacity）が 8 回ほど続くと
    # 2000 ブロック遅れて読み飛ばしていた（log_skipped 40,209 ブロック）。直し：断られたら同じ回の中で幅を半分にして同じ所から読み直す。
    # 遅れているときは幅を倍に戻す（断られた幅は 1 時間試さない）。読み飛ばすのは FWD_MAX_GAP を超えたときだけ。
    now = time.time()
    base = chunk = max(LOG_CHUNK_MIN, min(LOG_CHUNK, int(state.get("log_chunk") or LOG_CHUNK)))
    ref = state.get("log_refused")              # [断られた幅, 時刻]
    if chunk < LOG_CHUNK and tip - state["fwd"] >= chunk:
        nxt = min(LOG_CHUNK, chunk * 2)
        if not ref or nxt < ref[0] or now - ref[1] > LOG_REGROW_SEC:
            chunk = nxt
    if tip - state["fwd"] > FWD_MAX_GAP:
        state["log_skipped"] = state.get("log_skipped", 0) + (tip - FWD_START) - state["fwd"]
        state["fwd"] = tip - FWD_START
    fresh, done, tries = [], 0, 0
    while done < FWD_CHUNKS and tries < LOG_TRIES:
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to or (done and time.time() - now > LOG_BUDGET_SEC):
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": MORPHO, "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            kind = rpc_kind(e)
            if kind == "rpc_range" and to - frm + 1 > LOG_CHUNK_MIN:
                # 幅のせいで断られた：読めなかったわけではないので errors に数えない（log_shrunk）。同じ所から狭い幅で読み直す
                state["log_refused"] = [to - frm + 1, int(now)]
                chunk = narrower(to - frm + 1, e)
                tries += 1
                fail(res, "log_shrunk")
                continue
            fail(res, kind, "logs:" + str(e)[:120])
            break
        fresh += parse_liqs(logs)
        state["fwd"] = to + 1
        done += 1
    state["log_chunk"] = chunk if (done or tries) else base     # 1 本も読めず幅のせいでもない失敗では、幅を変えない
    res["log_behind"] = max(0, tip + 1 - state["fwd"])
    return fresh


def read_positions(state, watch, unread):
    """見張りの借り手を multicall で読む。→ [{key, user, market, mp, borrowed, shares, collateral, price, lltv, ldec, lpx}]（清算できるものだけ）。
    読めなかった借り手の key は unread に入れる（健全になったのとは分ける）。"""
    params = state.setdefault("params", {})
    need = sorted({w["market"] for w in watch.values()} - set(params))
    if need:
        for m, (ok, b) in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need])):
            if ok and len(b) >= 160:
                loan, coll, oracle, irm, lltv = decode(["address", "address", "address", "address", "uint256"], b[:160])
                params[m] = [loan.lower(), coll.lower(), oracle.lower(), irm.lower(), lltv]
    keys = [k for k, w in watch.items() if w["market"] in params]
    unread |= set(watch) - set(keys)
    mids = sorted({watch[k]["market"] for k in keys})
    oracles = sorted({params[m][2] for m in mids})
    res = multicall([(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids] + [(o, S_PRICE) for o in oracles]
                    + [(MORPHO, S_POS + bytes.fromhex(watch[k]["market"][2:]) + addr_word(watch[k]["user"])) for k in keys])
    mkt = {m: r for m, (ok, r) in zip(mids, res[:len(mids)]) if ok and len(r) >= 128}
    px = {o: word_int(r) for o, (ok, r) in zip(oracles, res[len(mids):len(mids) + len(oracles)]) if ok and len(r) >= 32}
    out = []
    for k, (ok, r) in zip(keys, res[len(mids) + len(oracles):]):
        w = watch[k]
        mp = params[w["market"]]
        if not ok or len(r) < 96 or w["market"] not in mkt or not px.get(mp[2]):
            unread.add(k)
            continue
        shares, collateral = word_int(r, 1), word_int(r, 2)
        borrowed = to_assets_up(shares, word_int(mkt[w["market"]], 2), word_int(mkt[w["market"]], 3))
        if shares > 0 and collateral > 0 and liquidatable(borrowed, collateral, px[mp[2]], mp[4]):
            out.append({"key": k, "user": w["user"], "market": w["market"], "mp": mp, "borrowed": borrowed, "shares": shares,
                        "collateral": collateral, "price": px[mp[2]], "lltv": mp[4], "ldec": w["ldec"], "lpx": w["lpx"]})
    return out


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, fresh, watched_before, res):
    """他人の清算と見比べる：先にプラスの試算ができていた → won_race、見張っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        key = lq["user"] + ":" + lq["market"]
        ep = eps.get(key)
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(key, None)
        elif key in watched_before:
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


def _try(c, mp, user, args, which, reverts):
    """1 通りを試算して c に書く。→ (取った担保, 払った返済, calldata) か None"""
    if not args:
        return None
    try:
        return simulate(mp, user, args[0], args[1])
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        name = (e.data[:10] or str(e.err.get("message", ""))[:40] or "revert")
        reverts[name] = reverts.get(name, 0) + 1
        c[which] = "revert"
        return None


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    watched_before = set(state.get("watch", {}))
    try:
        watch = refresh_watch(state)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied", str(e)[:140])
        watch = state.get("watch", {})
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, watched_before, res)
    unread = set()
    liq = read_positions(state, watch, unread) if watch else []
    eps = state.setdefault("episodes", {})
    live_keys = {p["key"] for p in liq}
    for k in [k for k in eps if k not in live_keys and k not in unread]:      # 12-27：読めなかっただけの借り手は「終わった」にしない（次の回に二重に数えていた）
        eps.pop(k)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    native_usd = native_price(state, t0) if liq else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if liq else 0
    skip = {k: u for k, u in state.get("skip", {}).items() if u > t0 and (k in live_keys or k in unread)}
    state["skip"] = skip
    liq.sort(key=lambda p: -p["borrowed"] / 10 ** p["ldec"] * p["lpx"])
    todo = [p for p in liq if p["key"] not in skip][:MAX_CANDIDATES]
    cands, reverts, positive_now, big_usd, big_capital = [], {}, 0, 0.0, 0.0
    read_sec = time.time() - t0
    # 12-19 13:50：試算の時間は、読み終わったここから数える（前は step の始めから。読みに 40 秒近くかかる回は 1 件しか試算できなかった）
    deadline = time.time() + STEP_BUDGET_SEC
    for p in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        mp, user, lpx, ldec = p["mp"], p["user"], p["lpx"], p["ldec"]
        if lpx <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価が 0 と返ったときも、費用 0 の黒字にしない
            fail(res, "price_unreliable")
            continue
        pl = plan(p["borrowed"], p["shares"], p["collateral"], p["price"], p["lltv"], int(CAPITAL_USD / lpx * 10 ** ldec))
        potential = pl["full_repay"] * (lif_of(p["lltv"]) - 1) / 10 ** ldec * lpx
        if potential < MIN_POTENTIAL_USD:
            fail(res, "dust_skipped")
            skip[p["key"]] = t0 + SKIP_LONG_SEC["dust_skipped"]
            continue
        try:
            can = funded(state, mp[0])
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "funded:" + str(e)[:120])
            continue
        if not can:
            fail(res, "model_only", "残高を仮に置けない借入の資産 " + mp[0])     # 同じ取引を試算できない → 数えない
            skip[p["key"]] = t0 + SKIP_LONG_SEC["model_only"]
            continue
        res["opportunities"] += 1
        c = {"user": user, "market": p["market"][:18], "loan": mp[0], "coll": mp[1], "block": head,
             "debt_usd": round(p["borrowed"] / 10 ** ldec * lpx, 4), "potential_usd": round(potential, 4)}
        try:
            got = _try(c, mp, user, pl["cap"], "cap", reverts)
            full = got if pl["full"] == pl["cap"] else _try(c, mp, user, pl["full"], "full", reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        if full:        # 元手に上限が無い場合の額（観測。est_net_usd には入れない）
            f_usd = hold_profit(full[0], full[1], p["price"]) / 10 ** ldec * lpx
            c["full"] = {"repay_usd": round(full[1] / 10 ** ldec * lpx, 4), "hold_usd": round(f_usd, 4)}
            big_usd += max(0.0, f_usd)
            big_capital += full[1] / 10 ** ldec * lpx
        if not got:
            fail(res, "sim_revert_protocol")
            c["result"] = "sim_revert_protocol"
            cands.append(c)
            skip[p["key"]] = t0 + SKIP_FAIL_SEC
            continue
        seized, repaid, data = got
        gas, gas_src = gas_of(mp, data)
        p_usd = hold_profit(seized, repaid, p["price"]) / 10 ** ldec * lpx
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "repay_usd": round(repaid / 10 ** ldec * lpx, 4), "hold_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "calldata": {"to": MORPHO, "selector": "0x" + data[:4].hex(), "bytes": len(data)}})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[p["key"]] = t0 + SKIP_FAIL_SEC
            continue
        try:
            sold, sell_gas = sell_usd(mp[1], seized, mp[0], lpx, ldec, native_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "quote:" + str(e)[:120])      # 12-27：見積もりが読めないだけ。「売り先なし」にして 6 時間休ませない
            c["result"] = "quote_unread"
            continue
        sell_cost = sell_gas * gas_price / 1e18 * native_usd
        c["sell_usd"], c["sell_gas_usd"] = round(sold, 6), round(sell_cost, 6)
        # 12-18 17:20 オーナー指示「1 つの取引の中で担保を全部売り、売れなければ取引ごと取り消される形に作り直して」：
        # 担保を持つ前提（オラクル価格の評価益）では数えない。同じ取引の中で全部売った額 − 返済 − ガス代 がプラスのときだけ数える
        # （sUSDX のような閉じ込めを起こさない形。売れない・足りない清算は取り消しになるので数えない）。
        # 12-27：売った額は借入の資産に替え終わった量、ガスは売る分も引く。清算の試算と売る見積もりは別々の eth_call（1 つの取引として通しては試していない）
        net_atomic = sold - repaid / 10 ** ldec * lpx - cost - sell_cost
        c["net_atomic_usd"] = round(net_atomic, 6)
        if net_atomic <= 0:
            fail(res, "not_sellable" if sold <= 0 else "sell_short")
            c["result"] = "not_sellable" if sold <= 0 else "sell_short"
            skip[p["key"]] = t0 + SKIP_LONG_SEC[c["result"]]
            continue
        net = net_atomic
        positive_now += 1
        if p["key"] not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[p["key"]] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "log_chunk": state.get("log_chunk", LOG_CHUNK), "log_skipped": state.get("log_skipped", 0),
        "watching": len(watch), "liquidatable": len(liq), "skipped_positions": len(liq) - len(todo),
        "capital_usd": CAPITAL_USD, "mark": "atomic_sell（12-18 17:20 から：同じ取引の中で担保を全部売った額 − 返済 − ガス代。持つ前提の評価益は hold_usd に観測だけ。清算の eth_call と v3 の見積もりを足した値で、通しの試算ではない）",
        "full_hold_usd_now": round(big_usd, 4), "full_capital_usd_now": round(big_capital, 2),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": reverts,
        "native_usd": round(native_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2), "read_sec": round(read_sec, 2),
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
