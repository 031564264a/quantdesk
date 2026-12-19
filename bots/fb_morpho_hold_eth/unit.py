"""fb_morpho_hold_eth：Ethereum の Morpho Blue の清算を、本番で送るのと同じ取引（Morpho.liquidate）の eth_call で試算する paper の単位。

作り手：Fable（2026-12-19 13:10 JST、builder-pc）。fb_morpho_hold_base の写し（単位どうしは import しない）。実資金なし・送信なし・鍵なし。
本番用の契約は無い（paper のみ。依頼 intents も出さない）。Ethereum の本番は live/limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。
まねた相手（数字はサーバーの u_liq_missed ＝ 中継 RPC の測定。wiki status/markets.json 12-19 13:00 JST 版の morpho_ethereum：
  24 時間で清算 34 件・清算者 3 人・プラス合計 296.37 ドル・最大 181.48 ドル・遅くても取れた割合 0.5・遅くても取れた額 296.02 ドル。
  Morpho Blue（Ethereum）0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb）：
  1. 清算者 0x6b66d9a424268eaf3219d2873159bf55e94bc62a（送信者 0xb3983cddba4b127960a4cdd531ab989264509e23、呼び出しの関数 0x6a761202）。
     フラッシュ無し・スワップ無しで返済を自分で払い、担保 0x657d9aba1dbb59e53f9f3ecaa878447dcfc96dcb を持つ。
     証拠の取引 0xe7ab246d29956fe87b3deec8e712a97097189301ff34ed7e8404e5dfcf41351f（block 26659561、同じ取引で 2 人を清算：+181.48 ドル・+114.54 ドル、
     どちらも清算できる状態になってから 300 秒より後）。額は担保をオラクル価格で数えた値（売値ではない）。
  2. 清算者 0x00acd5005200e7009beb000000e35e1e002b5565（送信者 0x00cf7439ff00f30000540000ac00a4055000c5ab、関数 0x0102c02a）：同じ取引の中で担保を売る形。
     証拠の取引 0xe2f815ee768de69a6e5a871eb3e58084dbda9b528218a4d2187aa1d423475cf1（block 26657091、+0.35 ドル、担保 0x97ad7506… を Uniswap v3 の
     プール 0x6dcba3657ee750a51a13a235b4ed081317da3066 で WETH に売って 0.000835 WETH を残す。清算できる状態と同じブロック）。
  3. 清算者 0x9fc77f4251840037858a78fc29cd0a79d062d438（関数 0x88c1e895、Morpho のフラッシュローン）：
     0x1b0a90b8f8434a71e7f754aaa374c88a9d5813e490ad7676c4dbf8a7dc81366d は −0.28 ドル ＝ 小さい清算はガス代で赤字という見本。
なぜ：Ethereum の Morpho は 24 時間 34 件で清算者が 3 人だけ、半分は 300 秒より後に取られている。遅い分のうち「同じ取引の中で売り切れる」ものが
  いくらあるかを、同じ取引の試算で数える（相手 1 の「持つ」形は、売れない担保が手元に残るので本番では送らない。12-18 16:55 オーナー指示）。
やること（1 回 = 60 秒ごと）：
  1. Morpho の API から healthFactor ≤ 1.02 の借り手を取り、オンチェーンの position・market・オラクルの price() で清算できるかを確かめる。
  2. 清算できる借り手ごとに Morpho.liquidate(市場, 借り手, 取る担保, 0, "")（関数 0xd8eabcb8）を、仮の送り主から eth_call する（ガス上限 SIM_GAS 付き）。
     仮の送り主には state override で借入の資産の残高と Morpho への承認だけを置く（＝ 自己資金を持っている場合と同じ取引）。
  3. 数え方：取った担保を今 Uniswap v3 で売った見積もり − 払った返済 − ガス代（eth_estimateGas × gasPrice）がプラスのときだけ est_net_usd に数える。
     数えるのは元手の上限（CAPITAL_USD）までの返済の分だけ。清算できる最大の分は full_atomic_usd_now に出す（観測。元手が要らないコールバックの形なら取れる額）。
  4. 他人の清算（Liquidate）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：売値は Uniswap v3 の 1 プールの見積もり（相手 2 は v4 も使う）。Ethereum のガス代は 1 件 0.1〜数ドルなので、元手 10 ドルの分は
  ほとんど sim_negative になるはず（それ自体が測りたい数字）。イベントの形・Morpho の関数は fb_morpho_hold_base（Base で 9 件のプラスの試算）と同じもの。
  RPC の答え fb-20261219-1310-morpho-eth-config（サーバーが中継で 12-19 13:15 JST に読んだ）で確かめた：WETH・USDC の symbol()、工場の getPool(WETH,USDC,500) =
  0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640、QuoterV2 の WETH9() = WETH、Multicall3 のコード。相手 0x6b66d9a4 は Safe（関数 0x6a761202）から ynETHx 112.60 個を受け取って持ったまま。
  相手 0x00acd500（tx 0xe2f815ee…5cf1）は同じ取引で売り、残った WETH 0.000835380 に対してガス代 0.000834153 ETH（利益の 99.85% を手数料に入札。手取り 約 0.002 ドル）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_morpho_hold_eth"
CHAIN = "ethereum"
CHAIN_ID = 1
RELAY = "http://127.0.0.1:8545/paper/ethereum"
API = "https://api.morpho.org/graphql"

# ---------- 市場ごとの設定 ----------
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue（Ethereum。wiki status/markets.json の morpho_ethereum と同じ）
EARNERS = ("0x6b66d9a424268eaf3219d2873159bf55e94bc62a", "0x00acd5005200e7009beb000000e35e1e002b5565",
           "0x9fc77f4251840037858a78fc29cd0a79d062d438")
EVIDENCE_TX = "0xe7ab246d29956fe87b3deec8e712a97097189301ff34ed7e8404e5dfcf41351f"
WNATIVE = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
USDC = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
V3_FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"   # Uniswap v3（ETH のドル価格を WETH/USDC 0.05% のプールから読む。ガス代の換算だけに使う）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
L1_FEE_USD = 0.0          # Ethereum は L1 そのもの（別建ての L1 の費用は無い）
LOG_CHUNK = 2000
FWD_START = 300           # 起動時にさかのぼる幅（12 秒 × 300 ＝ 1 時間）

CAPITAL_USD = 10.0        # 元手の上限（live/limits.yaml の全体の上限と同じ額。これを超える返済は est_net_usd に入れない）
WATCH_HF = 1.02
WATCH_PAGES = 6           # 12-19 13:55：前は 2 ページ（2000 件）で、Ethereum は上限に当たっていた（watching 2000）。API の並びは BorrowShares の大きい順で、
                          # 持分は 18 桁の通貨のほうが桁が大きいので、6 桁の通貨（USDC・USDT）を借りた借り手が後ろに回って切られる。6 ページまで読む
WATCH_TTL_SEC = 180       # API の名簿を読み直す間隔（6 ページを毎回は読まない。清算できるかはオンチェーンで毎回読む）
MIN_POTENTIAL_USD = 0.02  # 清算報酬の見込み（返済できる額 ×（倍率 − 1））がこれ未満は塵として試算しない
MAX_CANDIDATES = 8
MC_CHUNK = 150
LOG_LAG = 2
FWD_CHUNKS = 5
STEP_BUDGET_SEC = 40      # 試算に使う時間の上限（12-19 13:40 から：読み終わってから数える。前は step の始めから数えていて、
                          # Ethereum の中継は 1 呼び出し約 5 秒・見張り 2000 件の読みで 59 秒かかり、12 回とも 1 件も試算できなかった）
WATCH_MIN_USD = 1.0       # 借入がこれ未満（清算報酬は最大でも 15% ＝ 0.15 ドル）の借り手は見張りに入れない（読む量を減らす）
SKIP_FAIL_SEC = 900
# 12-19 13:55：変わりにくい理由は長く飛ばす（fb_liq_morpho_arb と同じ）。前は全部 15 分で、1 回 8 件 × 15 回 ＝ 借入の大きい順の上位 120 件
# （売り先の無い担保・にせの巨額の市場）だけを回り続け、それより小さい借り手は 1 度も試算されなかった。
SKIP_LONG_SEC = {"dust_skipped": 21600, "model_only": 21600, "not_sellable": 21600, "sell_short": 7200}
GAS_FALLBACK = 250_000
SIM_GAS = 3_000_000      # 試算 1 回のガス上限（無いと中継に断られて revert_no_data に化ける）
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
# fb_morpho_hold_base と同じ「今売れるか」の確認。売り先の無い担保（オラクルだけ高い）をプラスに数えない
QUOTER_V2 = "0x61fFE014bA17989E743c5F6cB21bF9697530B21e"   # Uniswap v3 QuoterV2
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
SELL_MIN_RATIO = 0.90      # 今売っても返済額の 9 割以上になる担保だけ数える（本番と同じ）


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
    except requests.ConnectionError:      # 中継の接続切れは 1 回だけやり直す
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def api(query, variables):
    r = SESSION.post(API, json={"query": query, "variables": variables}, timeout=30).json()
    if r.get("errors"):
        raise RuntimeError("api: " + json.dumps(r["errors"])[:200])
    return r.get("data") or {}


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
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


def sell_usd(token, amount, loan, lpx, ldec, native_usd):
    """担保 amount を今 Uniswap v3 で借入の資産か WETH に売るといくら（ドル）か。売り先が無ければ 0。"""
    best = 0.0
    for out, px, dec in ((loan, lpx, ldec), (WNATIVE, native_usd, 18)):
        if out.lower() == token.lower():
            return amount / 10 ** dec * px
        for fee in (100, 500, 3000, 10000):
            try:
                ret = call(QUOTER_V2, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(token, out, amount, fee, 0)]))
                best = max(best, word_int(ret) / 10 ** dec * px)
            except Exception:  # noqa: BLE001
                continue
    return best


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
    """override で残高と承認が本当に置けたか（置けないトークンは試算しない）。結果は覚えておく。"""
    memo = state.setdefault("funded", {})
    if token not in memo:
        ov = funds_override(token)
        try:
            bal = word_int(call(token, S_BALANCE + addr_word(DRY_OWNER), override=ov))
            alw = word_int(call(token, S_ALLOWANCE + addr_word(DRY_OWNER) + addr_word(MORPHO), override=ov))
            memo[token] = bool(bal >= BIG and alw >= BIG)
        except RpcError:
            memo[token] = False
    return memo[token]


def simulate(mp, borrower, seized, shares):
    """→ (取った担保, 払った返済, calldata)。リバートなら RpcError。"""
    data = liq_data(mp, borrower, seized, shares)
    ret = call(MORPHO, data, frm=DRY_OWNER, override=funds_override(mp[0]), gas=SIM_GAS)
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
    now = time.time()
    if state.get("watch") is not None and now - state.get("watch_t", 0) < WATCH_TTL_SEC:
        return state["watch"]
    items, got = [], []
    for page in range(WATCH_PAGES):
        q = Q if page == 0 else Q.replace("marketPositions(first:1000,", f"marketPositions(first:1000, skip:{page * 1000},")
        got = (api(q, {"c": [CHAIN_ID]}).get("marketPositions") or {}).get("items", [])
        items += got
        if len(got) < 1000:
            break
    w, dropped = {}, 0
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
        if float(stt.get("borrowAssetsUsd") or 0) < WATCH_MIN_USD:
            dropped += 1
            continue
        user, mid = it["user"]["address"].lower(), m["marketId"].lower()
        w[user + ":" + mid] = {"market": mid, "user": user, "ldec": ldec, "lpx": float(stt.get("borrowAssetsUsd") or 0) / bamt}
    state["watch"] = w
    state["watch_t"] = now
    state["watch_dropped"] = dropped
    state["watch_truncated"] = 1 if len(got) >= 1000 else 0      # 最後のページまで満杯 ＝ まだ続きがある（読み切れていない）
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


def read_positions(state, watch):
    """見張りの借り手を multicall で読む。→ [{key, user, market, mp, borrowed, shares, collateral, price, lltv, ldec, lpx}]（清算できるものだけ）"""
    params = state.setdefault("params", {})
    need = sorted({w["market"] for w in watch.values()} - set(params))
    if need:
        for m, (ok, b) in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need])):
            if ok and len(b) >= 160:
                loan, coll, oracle, irm, lltv = decode(["address", "address", "address", "address", "uint256"], b[:160])
                params[m] = [loan.lower(), coll.lower(), oracle.lower(), irm.lower(), lltv]
    keys = [k for k, w in watch.items() if w["market"] in params]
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
    liq = read_positions(state, watch) if watch else []
    eps = state.setdefault("episodes", {})
    live_keys = {p["key"] for p in liq}
    for k in [k for k in eps if k not in live_keys]:
        eps.pop(k)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    native_usd = native_price(state, t0) if liq else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if liq else 0
    skip = {k: u for k, u in state.get("skip", {}).items() if u > t0 and k in live_keys}
    state["skip"] = skip
    liq.sort(key=lambda p: -p["borrowed"] / 10 ** p["ldec"] * p["lpx"])
    todo = [p for p in liq if p["key"] not in skip][:MAX_CANDIDATES]
    cands, reverts, positive_now, big_usd, big_capital, big_atomic = [], {}, 0, 0.0, 0.0, 0.0
    read_sec = time.time() - t0
    deadline = time.time() + STEP_BUDGET_SEC      # 試算の時間は、読み終わったここから数える（必ず 1 件は試算する）
    for p in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        mp, user, lpx, ldec = p["mp"], p["user"], p["lpx"], p["ldec"]
        if lpx <= 0 or native_usd <= 0:
            fail(res, "price_unreliable")
            continue
        pl = plan(p["borrowed"], p["shares"], p["collateral"], p["price"], p["lltv"], int(CAPITAL_USD / lpx * 10 ** ldec))
        potential = pl["full_repay"] * (lif_of(p["lltv"]) - 1) / 10 ** ldec * lpx
        if potential < MIN_POTENTIAL_USD:
            fail(res, "dust_skipped")
            skip[p["key"]] = t0 + SKIP_LONG_SEC["dust_skipped"]
            continue
        if not funded(state, mp[0]):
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
        if full and full[0] != seized and c["full"]["hold_usd"] > cost:
            # 清算できる最大の分を同じ取引の中で売り切った場合の額（観測。est_net_usd には入れない。元手が要らないコールバックの形の見込み）
            f_sold = sell_usd(mp[1], full[0], mp[0], lpx, ldec, native_usd)
            c["full"]["net_atomic_usd"] = round(f_sold - full[1] / 10 ** ldec * lpx - cost, 6)
            big_atomic += max(0.0, c["full"]["net_atomic_usd"])
        if net <= 0:
            fail(res, "sim_negative")
            skip[p["key"]] = t0 + SKIP_FAIL_SEC
            continue
        sold = sell_usd(mp[1], seized, mp[0], lpx, ldec, native_usd)
        c["sell_usd"] = round(sold, 6)
        # 12-18 17:20 オーナー指示「1 つの取引の中で担保を全部売り、売れなければ取引ごと取り消される形に作り直して」：
        # 担保を持つ前提（オラクル価格の評価益）では数えない。同じ取引の中で全部売った額 − 返済 − ガス代 がプラスのときだけ数える
        # （sUSDX のような閉じ込めを起こさない形。売れない・足りない清算は取り消しになるので数えない）。
        net_atomic = sold - repaid / 10 ** ldec * lpx - cost
        c["net_atomic_usd"] = round(net_atomic, 6)
        if net_atomic <= 0:
            fail(res, "not_sellable" if sold <= 0 else "sell_short")
            c["result"] = "not_sellable" if sold <= 0 else "sell_short"
            skip[p["key"]] = t0 + SKIP_LONG_SEC[c["result"]]
            continue
        net = net_atomic
        if not (full and full[0] != seized):
            big_atomic += net_atomic       # 元手の上限の中で全部取れた清算は、最大の分も同じ額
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
        "head": head, "watching": len(watch), "watch_dropped_small": state.get("watch_dropped", 0), "watch_truncated": state.get("watch_truncated", 0),
        "read_sec": round(read_sec, 2), "liquidatable": len(liq), "skipped_positions": len(liq) - len(todo),
        "capital_usd": CAPITAL_USD, "mark": "atomic_sell（12-18 17:20 から：同じ取引の中で担保を全部売った額 − 返済 − ガス代。持つ前提の評価益は hold_usd に観測だけ）",
        "full_hold_usd_now": round(big_usd, 4), "full_capital_usd_now": round(big_capital, 2),
        "full_atomic_usd_now": round(big_atomic, 4),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": reverts,
        "native_usd": round(native_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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
