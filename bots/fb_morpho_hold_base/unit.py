"""fb_morpho_hold_base：Base の Morpho Blue で「自己資金で返済して担保をそのまま持つ」清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、オーナー指示「fable に、稼いでる bot をまねするかたちで作らせて」）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ）。
まねた相手（notes/earners/2026-12-17-base-morpho-ownfunds.md。Morpho Blue 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb を直接呼ぶ。関数 0xd8eabcb8 ＝
  liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes)。フラッシュ無し・スワップ無し）：
  1. EOA 0xb0a7dec8513a8025a16bb7fd529c6208b07a01f9：証拠の取引 0x6ea275f0c8eaa6d210f693b18e13ea274b3b7ec2207010c7ffe3706495495464（+68.47 ドル）・
     0x6acfe4aa8dc8e5d2b40643dc1a3cc1eacfb8df24e872a8e7b3dc208680296376（+84.98 ドル）。
  2. EOA 0xbfd2b1f2c0d46f1057b0089fafd37a1f40e9fa34：証拠の取引 0x42ced998ad6ef313b6a9614aaf9a35511db8afcfc2dd64a0c2115375cbabf55c
     （+0.056 ドル、清算できる状態になってから 300 秒より後）。
  数字はサーバーの u_liq_missed（wiki status/markets.json、12-17 14:00 JST の 24 時間）の測定。
なぜ：本番の liq_morpho_base は「担保を売って返す」形なので、売ると足りない清算（SwapShort）を見送っている。相手は売らずに担保を持つので取れる。
  その分がいくら残っているかを、同じ取引の試算で数え直す。
やること（1 回 = 60 秒ごと）：
  1. Morpho の API から healthFactor ≤ 1.02 の借り手を取り、オンチェーンの position・market・オラクルの price() で清算できるかを確かめる。
  2. 清算できる借り手ごとに Morpho.liquidate(市場, 借り手, 取る担保, 0, "") を、仮の送り主から eth_call する。
     仮の送り主には state override で借入の資産の残高と Morpho への承認だけを置く（＝ 自己資金を持っている場合と同じ取引）。
     戻り値（取った担保, 払った返済）から、担保を Morpho のオラクル価格で数えた差額 − ガス代 ＝ 純益。
  3. 2 通りを試算する：元手の上限（CAPITAL_USD）までの返済と、清算できる最大。est_net_usd・sim_positive_step に数えるのは元手の上限までの分だけ。
  4. 他人の清算（Liquidate）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：hold_usd は「担保をオラクル価格で持ち続けられる」前提の値（売値ではない）。売ると足りない担保ほどここに残るので、持った後の値下がりは見ていない。
  12-18 から est_net_usd に数えるのは、担保を今 Uniswap v3 で借入の資産まで売った見積もり − 返済 − ガス代（12-27 から売るガスも）。清算と売る見積もりは別々の eth_call で、通しの試算ではない。
  本番にするには自己資金と、持った担保をどうするかの決めが要る（オーナーの判断）。この単位は依頼（intents）を出さない。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_morpho_hold_base"
CHAIN = "base"
CHAIN_ID = 8453
RELAY = "http://127.0.0.1:8545/paper/base"
API = "https://api.morpho.org/graphql"

# ---------- 市場ごとの設定 ----------
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue（Base。live/bots/liq_morpho_base と同じ）
EARNERS = ("0xb0a7dec8513a8025a16bb7fd529c6208b07a01f9", "0xbfd2b1f2c0d46f1057b0089fafd37a1f40e9fa34",
           "0xba277aa7f19b157eb1c21229ea27191cd0e9c9a5", "0x4e40123f2a877b40b626236b3a8fcdf0cf049e79")
EVIDENCE_TX = "0x6ea275f0c8eaa6d210f693b18e13ea274b3b7ec2207010c7ffe3706495495464"
WNATIVE = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
V3_FACTORY = "0x33128a8fC17869897dcE68Ed026d694621f6FDfD"   # Uniswap v3（ETH のドル価格を WETH/USDC 0.05% のプールから読む。ガス代の換算だけに使う）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
L1_FEE_USD = 0.02
LOG_CHUNK = 2000
FWD_START = 3000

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
S_LIQUIDATE = sel("liquidate(" + MP + ",address,uint256,uint256,bytes)")     # 相手が呼んだ関数（0xd8eabcb8）
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS = sel("idToMarketParams(bytes32)")
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_BALANCE, S_ALLOWANCE = sel("balanceOf(address)"), sel("allowance(address,address)")
S_V3POOL, S_SLOT0 = sel("getPool(address,address,uint24)"), sel("slot0()")
# 12-17 17:45 Opus（P59）：本番（live/bots/morpho_hold_base）と同じ「今売れるか」の確認。売り先の無い担保（オラクルだけ高い）をプラスに数えない
QUOTER_V2 = "0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a"   # Uniswap v3 QuoterV2
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
SELL_MIN_RATIO = 0.90      # 今売っても返済額の 9 割以上になる担保だけ数える（本番と同じ）
V3_OVERHEAD_GAS = 120_000  # 12-27：v3 で売るときの承認・受け渡し・コールバックの分（Quoter の gasEstimate に足す。前は v3 の売るガスを引いていなかった）
FUNDED_RETRY_SEC = 86400   # 12-27：仮の残高を置けなかったトークンを確かめ直す間隔
# 12-19 19:35 作り手（観測だけ。est_net_usd・positive には入れない）：v3 で売れない・足りない担保を Uniswap v4 の標準のプールで売るといくらか。
# 根拠：Morpho の清算者は v4 で売っている（Ethereum の 0x00acd5005200e7009beb000000e35e1e002b5565：tx 0x6f2b53edd548036990104baae089bb71d7a07142fdc3977756af7954a52bb3a7、
#   0x9fc77f4251840037858a78fc29cd0a79d062d438：tx 0x1b0a90b8f8434a71e7f754aaa374c88a9d5813e490ad7676c4dbf8a7dc81366d。wiki status/markets.json の morpho_ethereum の routes）。
# Base の V4Quoter の呼び方は RPC の答え fb-20261219-1845-v4-quoter-shape・fb-20261219-1905-v4-kta-depth で確かめた（KTA 2,000 個 → 0.045486 ETH）。
V4_QUOTER = "0x0d5e0f971ed27fbff6c2837bf31316121532048d"      # Base の V4Quoter（poolManager() ＝ 0x498581ff…2b2b）
V4_TIERS = ((100, 1), (500, 10), (3000, 60), (10000, 200))     # (fee, tickSpacing)。hooks 無しの標準のプールだけ
V4_PARAMS = "((address,address,uint24,int24,address),bool,uint128,bytes)"
S_V4QUOTE = sel("quoteExactInputSingle(" + V4_PARAMS + ")")   # 0xaa9d21cb
QUOTE_GAS = 30_000_000     # 見積もりのまとめ読みの eth_call に付けるガス上限（無いと中継に断られる）
V4_OVERHEAD_GAS = 120_000  # unlock・コールバックの分（Quoter の gasEstimate に足す）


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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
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


def v4_key(a, b, fee, spacing):
    """v4 の PoolKey（通貨はアドレスの小さい順。ETH は 0x0 なので必ず currency0）。"""
    c0, c1 = sorted((a.lower(), b.lower()), key=lambda x: int(x, 16))
    return (c0, c1, fee, spacing, ZERO)


def v4_quote_data(tin, tout, amount, fee, spacing):
    key = v4_key(tin, tout, fee, spacing)
    return S_V4QUOTE + encode([V4_PARAMS], [(key, tin.lower() == key[0], amount, b"")])


def v4_quotes(pairs):
    """pairs ＝ [(入れる通貨, 受け取る通貨, 量)] → 組ごとに、標準の 4 段でいちばん多く受け取れる (量, ガスの見積もり, fee)。無ければ (0, 0, 0)。"""
    calls = [(V4_QUOTER, v4_quote_data(tin, tout, amt, fee, sp)) for tin, tout, amt in pairs for fee, sp in V4_TIERS]
    tx = {"to": MULTICALL3, "data": "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])).hex(), "gas": hex(QUOTE_GAS)}
    ret = decode(["(bool,bytes)[]"], bytes.fromhex(rpc("eth_call", [tx, "latest"])[2:]))[0]
    out = []
    for i in range(len(pairs)):
        best = (0, 0, 0)
        for j, (fee, _sp) in enumerate(V4_TIERS):
            ok, b = ret[i * len(V4_TIERS) + j]
            if ok and len(b) >= 64 and word_int(b) > best[0]:
                best = (word_int(b), word_int(b, 1), fee)
        out.append(best)
    return out


def sell_v4(token, amount, loan):
    """担保 amount を今 Uniswap v4 で借入の資産に売ると → (受け取る借入の資産の量, ガスの見積もり, 道)。売り先が無ければ (0, 0, "")。
    道は「担保→借入の資産」か「担保→ETH・WETH→借入の資産」。受け取りは借入の資産の量そのもの（オラクルの評価ではない）。"""
    token, loan = token.lower(), loan.lower()
    if token == loan:
        return amount, 0, "same"
    if not 0 < amount < 2 ** 127:
        return 0, 0, ""
    mids = [m for m in (ZERO, WNATIVE.lower()) if m not in (token, loan)]
    first = v4_quotes([(token, loan, amount)] + [(token, m, amount) for m in mids])
    best = (first[0][0], first[0][1], "v4 %d" % first[0][2]) if first[0][0] else (0, 0, "")
    swap_legs = []
    for m, q in zip(mids, first[1:]):
        if not q[0]:
            continue
        if loan == WNATIVE.lower() and m == ZERO:       # ETH で受けて包むだけ（1:1）
            if q[0] > best[0]:
                best = (q[0], q[1] + 30_000, "v4 %d > wrap" % q[2])
        else:
            swap_legs.append((m, q))
    if swap_legs:
        second = v4_quotes([(m, loan, q[0]) for m, q in swap_legs])
        for (m, q), q2 in zip(swap_legs, second):
            if q2[0] > best[0]:
                best = (q2[0], q[1] + q2[1], "v4 %d > %s %d" % (q[2], "eth" if m == ZERO else "weth", q2[2]))
    return best


def v4_observe(c, token, seized, loan, repaid, ldec, lpx, cost, gas_price, native_usd):
    """v3 で売れなかった候補 c に、v4 で売った場合の額を書き足す（観測）。→ v4 なら同じ取引でプラスになる額（ドル。ならなければ 0）。"""
    try:
        got, qgas, route = sell_v4(token, seized, loan)
    except Exception as e:  # noqa: BLE001
        c["v4"] = {"error": str(e)[:80]}
        return 0.0
    extra = (qgas + V4_OVERHEAD_GAS) * gas_price / 1e18 * native_usd if got else 0.0
    net = (got - repaid) / 10 ** ldec * lpx - cost - extra
    c["v4"] = {"sell_usd": round(got / 10 ** ldec * lpx, 6), "route": route, "net_atomic_usd": round(net, 6)}
    return max(0.0, net) if got else 0.0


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


def scan(state, head, res):
    """他人の清算（Liquidate）のログを新しい側へ読む。"""
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + LOG_CHUNK - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": MORPHO, "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            break
        fresh += parse_liqs(logs)
        state["fwd"] = to + 1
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
    for d in (eps, state.setdefault("v4_eps", {})):      # 12-27：v4 の観測も同じに終わらせる（前は一度見た借り手を、別の機会でも二度と数えなかった）
        for k in [k for k in d if k not in live_keys and k not in unread]:      # 読めなかっただけの借り手は「終わった」にしない（次の回に二重に数えていた）
            d.pop(k)        # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    native_usd = native_price(state, t0) if liq else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if liq else 0
    skip = {k: u for k, u in state.get("skip", {}).items() if u > t0 and (k in live_keys or k in unread)}
    state["skip"] = skip
    liq.sort(key=lambda p: -p["borrowed"] / 10 ** p["ldec"] * p["lpx"])
    todo = [p for p in liq if p["key"] not in skip][:MAX_CANDIDATES]
    cands, reverts, positive_now, big_usd, big_capital, v4_now = [], {}, 0, 0.0, 0.0, 0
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
            v4_net = v4_observe(c, mp[1], seized, mp[0], repaid, ldec, lpx, cost, gas_price, native_usd)
            if v4_net > 0:      # 観測だけ：v4 を売り場に足せば取れた額（同じ借り手は 1 回だけ数える）
                v4_now += 1
                seen = state.setdefault("v4_eps", {})
                if p["key"] not in seen:
                    seen[p["key"]] = {"block": head, "net_usd": round(v4_net, 6), "coll": mp[1]}
                    for k in sorted(seen, key=lambda k: seen[k]["block"])[:-200]:
                        del seen[k]
                    tot = state.setdefault("v4_cum", {"n": 0, "usd": 0.0})
                    tot["n"] += 1
                    tot["usd"] = round(tot["usd"] + v4_net, 6)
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
        "head": head, "watching": len(watch), "liquidatable": len(liq), "skipped_positions": len(liq) - len(todo),
        "capital_usd": CAPITAL_USD, "mark": "atomic_sell（12-18 17:20 から：同じ取引の中で担保を全部売った額 − 返済 − ガス代。持つ前提の評価益は hold_usd に観測だけ。清算の eth_call と v3 の見積もりを足した値で、通しの試算ではない）",
        "full_hold_usd_now": round(big_usd, 4), "full_capital_usd_now": round(big_capital, 2),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "v4_sellable_now": v4_now, "v4_cum": state.get("v4_cum", {"n": 0, "usd": 0.0}),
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
