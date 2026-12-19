"""fb_liq_silo1_arb：Arbitrum の Silo v1（PENDLE の silo 0xea9961280b48fe521ece83f6cd8a7e9b2c4ffc2e）の清算を、
本物の silo の flashLiquidate の eth_call（相手と同じ「元手なし・1 取引」の形）で試算する paper の単位。

作り手：Fable（2026-12-19、定期の bot 作り）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ。依頼も出さない）。
まねた相手（notes/earners/arbitrum-0x628b1590.md。数字はサーバーが中継で読んだ RPC の答え fb-20261218-1705-silo1-arb-ea99 のログと
fb-20261218-1735-silo1-arb-tx の取引の要約）：
  送り主 0x628b159026103e7915fb54712256d8a2c3262c47 → 契約 0x10d1b4a53ed2702632386adde9232b6b1bf39ae6（関数 0xe88e498b）。
  証拠の取引 0x3fe31fa408500b9b4bed991e19f8a33f941ebec62a79002fb3a3a63f5d736513（ブロック 533872251、成功、ガス 1,165,000・0.0000449 ETH）：
  silo が借り手 0x7be48b7e69b51c8daafce350d17d02e38ab6cbe2 の担保 PENDLE（0x0c880f67…c9e8）286.209305 を出し（Liquidate の seizedCollateral と同じ）、
  0xdbaeb7f0…852c が PENDLE を受け取って WETH 0.174511 を払い、0x4d157615…8d57 が WETH 0.137168 を受け取って USDC.e 182.942857 を払い、
  silo に USDC.e 182.942857 が返る（Liquidate の USDC.e の行の返済額と同じ）。残りの WETH 0.037343 が 0x7f21763b…1c62 へ（当時 約 58 ドル）。
  silo のコード（21,568 バイト）に flashLiquidate(address[],bytes) 0x93a94ca3・isSolvent 0x38b51ce1・getAssets 0x67e4ac2c・repayFor 0x976ce495、
  VERSION() は 1、siloAsset() は PENDLE、資産は PENDLE・WETH・USDC.e（Base の silo 0x839aa8b0 と同じ Silo v1）。
  いまの silo（getAssetsWithState、12-18 17:45）：PENDLE の預かり 17,611・借金 4.15、WETH の預かり 0.7735・借金 0.0515、USDC.e の預かり 21,903・借金 7,373.9。
  ＝ 担保の PENDLE は silo に残っている（Base の silo で出た NotEnoughLiquidity の形になりにくい）。台帳（silo_or_firm）ではこの silo の清算は 7 日で 1 回。
  相手は利益を WETH で受け取った（PENDLE → WETH → USDC.e の 2 段目を返す分だけにした）。この単位は 2 段とも全部売り、利益を借金の通貨（USDC.e）で数える。
やること（1 回 = 60 秒ごと）：fb_liq_silo1_base と同じ（写し。import はしない）。
  1. silo の getAssets()・assetStorage(asset) で資産と借金の持分トークンを読む（読めなければ前提が外れているので止まる）。
  2. silo の Borrow(address indexed asset,address indexed user,uint256) と Liquidate(address indexed asset,address indexed user,uint256,uint256)
     のログで借り手と他人の清算を集める（Liquidate の形は RPC の答えの実際のログ 2 本と一致。Borrow はこの silo では未確認）。
  3. isSolvent(借り手) が false の借り手を見つけ、借金（持分 → 額）を読む。
  4. 仮の呼び手（state override で「コールバックで approve と repayFor だけをする小さなコード」と借金の通貨の残高を置く）から
     本物の silo の flashLiquidate([借り手], "") を eth_call する。戻り値の receivedCollaterals が、清算で実際に受け取る担保の量。
  5. 受け取る担保を Uniswap v3 の QuoterV2 の eth_call で借金の通貨に替えた量（直か WETH 経由の 2 段）− 返す額 ＝ 利益（借金の通貨で数える。
     オラクルの評価額では数えない）。ガス代（eth_estimateGas × gasPrice ＋ L1 の分）を引く。
  5b. プラスなら仕上げに、「元手なしの 1 取引の形」を 1 回の eth_call で通す：仮の呼び手にはコードだけを置き（残高は置かない）、
     コールバックの中で 担保を Uniswap v3 の SwapRouter02 で売る → repayFor で返す → 借金の通貨の残りが下限（試算の利益の 98% と
     ガス代の 1.5 倍の大きい方）未満なら取り消す。これが通ったときだけ sim_positive_step に数える（同じ借り手の同じ機会は 1 回だけ）。
  6. 他人の清算（Liquidate）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：仮の呼び手のコードは Solidity の契約ではなく、借り手ごとに Python で組む手組みの命令列（この作業場に solc が無い）。
  本番用の契約（live フォルダ）は無く、依頼も出さない。相手が換金に使った 0xdbaeb7f0・0x4d157615 の種類は未確認
  （RPC の依頼 fb-20261219-1250-silo1-arb-pools の答え待ち）。この単位は Uniswap v3（QuoterV2・SwapRouter02）で売る。PENDLE の Uniswap v3 の
  プールが薄ければ sim_negative・collateral_illiquid に出る。借金が USDC.e・USDC・USDT・WETH の 1 種類でない借り手は数えない（price_unreliable）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
読むのは確定したログといまの状態だけ。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_silo1_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

# ---------- 市場の設定（起動のたびにオンチェーンで確かめる） ----------
SILO = "0xea9961280b48fe521ece83f6cd8a7e9b2c4ffc2e"       # 相手が清算した silo（Silo v1。siloAsset は PENDLE。コードに flashLiquidate・isSolvent・getAssets の selector）
EARNER = "0x628b159026103e7915fb54712256d8a2c3262c47"
EVIDENCE_TX = "0x3fe31fa408500b9b4bed991e19f8a33f941ebec62a79002fb3a3a63f5d736513"
EVIDENCE_POOLS = ("0xdbaeb7f0dfe3a0aafd798ccecb5b22e708f7852c", "0x4d1576158518dd61924218446c1057cf03138d57")   # 相手が換金に使った場所（PENDLE → WETH、WETH → USDC.e。種類は未確認。記録だけ）
SEED_USERS = ("0x7be48b7e69b51c8daafce350d17d02e38ab6cbe2",)   # 相手が清算した借り手
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
STABLES = ("0xff970a61a04b1ca14834a43f5de4533ebddb5cc8", "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
           "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9")   # USDC.e（この silo の資産）・USDC・USDT（1 ドルとして数える）
QUOTER_V2 = "0x61fFE014bA17989E743c5F6cB21bF9697530B21e"   # Uniswap v3 QuoterV2（Arbitrum。fb_morpho_hold_arb と同じ）
ROUTER = "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45"      # Uniswap v3 SwapRouter02（Arbitrum）。exactInputSingle は期限なしの 7 項目（アドレスは RPC の依頼 fb-20261219-1250-silo1-arb-pools で確認中）
V3_FEES = (3000, 500, 10000, 100)
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
PRICE_URL = "https://coins.llama.fi/prices/current/coingecko:ethereum"
PRICE_TTL = 300
L1_FEE_USD = 0.01
SIM_GAS = 3_000_000       # 試算 1 回のガス上限（無いと中継に断られる。相手の取引は 116.5 万）
SWAP_GAS = 200_000        # 換金 1 回の分として見積もりに足すガス
REPAY_PAD_BPS = 5         # 返す額に足す余裕（利息の進み・切り上げ）0.05%

DRY_RECV = "0x00000000000000000000000000000000000fb51b"    # 仮の呼び手（コールバックを受ける。eth_call の from）
ZERO = "0x" + "0" * 40
BIG = 2 ** 120
SLOTS = tuple(range(0, 12)) + (51,)   # 残高の mapping の slot の候補（USDC は 9。Arbitrum の橋渡しの通貨 USDC.e・WETH は 51 のはず：依頼 fb-20261219-1255-silo1-arb-dryrun で確認中。置けなければ fund_override_failed に出る）

INFO_TTL = 6 * 3600
LOG_CHUNK = 10000         # 1 回の eth_getLogs の幅（断られたら半分にする）
MIN_CHUNK = 100           # 12-19 judge：中継の Arbitrum には幅 100 までの提供元がある（500 でも断られ rpc_range 53/54 runs）
LOG_LAG = 2
FWD_CHUNKS = 4
BACK_CHUNKS = 8           # 古い側へ 1 回に 8 区切り（最大 8 万ブロック。Arbitrum は 1 分に約 240 ブロック進むので、さかのぼりが主）
FWD_START = 20000
BACK_MAX = 450_000_000    # さかのぼる上限（Arbitrum は 1 ブロック約 0.25 秒 ＝ 約 3.5 年。Silo v1 は古い市場で、いまの借り手の借入は古い。全部読むのに数日かかる）
MAX_USERS = 3000
CHECK_PER_STEP = 600      # 1 回に isSolvent を読む借り手の数（多いときは順番に回す）
MC_CHUNK = 150
MAX_CANDIDATES = 4
MIN_DEBT_USD = 0.5
STEP_BUDGET_SEC = 40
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


T_BORROW = "0x" + kec(b"Borrow(address,address,uint256)").hex()
T_LIQUIDATE = "0x" + kec(b"Liquidate(address,address,uint256,uint256)").hex()
S_FLASH = sel("flashLiquidate(address[],bytes)")
S_REPAY_FOR = sel("repayFor(address,address,uint256)")
S_APPROVE = sel("approve(address,uint256)")
S_SOLVENT = sel("isSolvent(address)")
S_ASSETS = sel("getAssets()")
S_STORAGE = sel("assetStorage(address)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_SUPPLY = sel("totalSupply()")
S_SWAP = sel("exactInputSingle((address,address,uint24,address,uint256,uint256,uint160))")
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
E_STRING = "0x08c379a0"
REVERT_NAMES = {"0x" + sel("UserIsSolvent()").hex(): "UserIsSolvent", "0x" + sel("NotSolvent()").hex(): "NotSolvent",
                "0x" + sel("NotEnoughLiquidity()").hex(): "NotEnoughLiquidity"}     # 0x4323a555：担保が貸し出されていて silo から引き出せない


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
        # 中継の接続切れ（Connection reset）は 1 回だけ新しい接続でやり直す
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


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
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def revert_name(d):
    if d[:10] in REVERT_NAMES:
        return REVERT_NAMES[d[:10]]
    if d[:10] == E_STRING:
        try:
            return "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "req:?"
    return d[:10] if len(d) >= 10 else "revert_no_data"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", revert_name(d)
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def receiver_code(silo, user, debt_tokens, swaps=(), min_profit=0):
    """仮の呼び手に置く実行コード（手で組んだ EVM の命令列）。どんな呼び出し（＝silo からのコールバック）でも、順に：
    swaps の (担保, 受け取る通貨, 手数料, 量) ごとに 担保.approve(ROUTER, 最大) と ROUTER.exactInputSingle（受け取りは自分）、
    借金の通貨ごとに token.approve(silo, 最大) と silo.repayFor(token, user, 最大)、
    min_profit > 0 なら最後に 借金の通貨の自分の残高 < min_profit で取り消す。換金か repayFor が失敗しても取り消す。"""
    a20 = lambda a: bytes.fromhex(a[2:].rjust(40, "0"))  # noqa: E731
    head = lambda s: b"\x63" + s + bytes.fromhex("60e01b600052")              # mem[0:32] = selector << 224
    put = lambda a, off: b"\x73" + a20(a) + bytes([0x60, off, 0x52])          # mem[off:off+32] = address
    put_int = lambda v, off: b"\x7f" + v.to_bytes(32, "big") + bytes([0x60, off, 0x52])   # noqa: E731
    put_max = lambda off: bytes([0x60, 0x00, 0x19, 0x60, off, 0x52])          # mem[off:off+32] = 2^256-1
    do_call = lambda to, size: bytes([0x60, 0, 0x60, 0, 0x60, size, 0x60, 0, 0x60, 0, 0x73]) + a20(to) + b"\x5a\xf1"   # noqa: E731
    approve = lambda token, spender: head(S_APPROVE) + put(spender, 0x04) + put_max(0x24) + do_call(token, 0x44) + b"\x50"   # noqa: E731
    blocks = []          # 各ブロックの終わりは「スタックの先頭が 0 でなければ取り消しへ飛ぶ」
    for tin, tout, fee, amount in swaps:
        blocks.append(approve(tin, ROUTER) + head(S_SWAP) + put(tin, 0x04) + put(tout, 0x24) + put_int(fee, 0x44) + put(DRY_RECV, 0x64)
                      + put_int(amount, 0x84) + put_int(0, 0xa4) + put_int(0, 0xc4) + do_call(ROUTER, 0xe4) + b"\x15")
    for t in debt_tokens:
        blocks.append(approve(t, silo) + head(S_REPAY_FOR) + put(t, 0x04) + put(user, 0x24) + put_max(0x44) + do_call(silo, 0x64) + b"\x15")
    if min_profit > 0:
        # staticcall 借金の通貨.balanceOf(自分) → mem[0:32]。残高 < min_profit なら 1
        blocks.append(head(S_BALANCE) + put(DRY_RECV, 0x04) + bytes([0x60, 0x20, 0x60, 0, 0x60, 0x24, 0x60, 0, 0x73]) + a20(debt_tokens[0])
                      + b"\x5a\xfa\x50" + b"\x7f" + min_profit.to_bytes(32, "big") + bytes([0x60, 0, 0x51, 0x10]))
    body_len = sum(len(b) + 4 for b in blocks)        # 各ブロックのあとに PUSH2 dest JUMPI（4 バイト）
    dest = body_len + 1                               # STOP の次（JUMPDEST）
    code = b"".join(b + b"\x61" + dest.to_bytes(2, "big") + b"\x57" for b in blocks)
    return code + b"\x00" + bytes.fromhex("5b60006000fd")


def funds_override(tokens):
    """仮の呼び手に借金の通貨の残高を置く stateDiff（mapping の slot を一通り）。"""
    out, big = {}, "0x" + BIG.to_bytes(32, "big").hex()
    for t in tokens:
        out[t] = {"stateDiff": {"0x" + kec(encode(["address", "uint256"], [DRY_RECV, i])).hex(): big for i in SLOTS}}
    return out


def funded(state, token):
    """override で残高が本当に置けたか（置けない通貨は試算しない）。結果は覚えておく。"""
    memo = state.setdefault("funded", {})
    if token not in memo:
        try:
            memo[token] = bool(word_int(call(token, S_BALANCE + addr_word(DRY_RECV), override=funds_override([token]))) >= BIG)
        except RpcError:
            memo[token] = False
    return memo[token]


def sim_override(user, debt_tokens):
    ov = funds_override(debt_tokens)
    ov[DRY_RECV] = {"code": "0x" + receiver_code(SILO, user, debt_tokens).hex()}
    return ov


def atomic_override(user, debt, swaps, min_profit):
    """元手なしの 1 取引の形：仮の呼び手に置くのはコードだけ（残高は置かない）。受け取った担保を売って返し、残りが min_profit 未満なら取り消す。"""
    return {DRY_RECV: {"code": "0x" + receiver_code(SILO, user, [debt], swaps, min_profit).hex()}}


def simulate_atomic(user, debt, swaps, min_profit):
    """相手と同じ形（担保を受け取る → 売る → 返す → 利益が足りなければ取り消す）を 1 回の eth_call で通す。通らなければ RpcError。"""
    call(SILO, flash_data(user), frm=DRY_RECV, override=atomic_override(user, debt, swaps, min_profit), gas=SIM_GAS)


def min_profit_for(profit, cost_usd, px, decimals):
    """取り消しの下限（借金の通貨の量）：試算の利益の 98% と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。0 にはしない。"""
    gas_units = int(cost_usd * 1.5 / px * 10 ** decimals) if px > 0 else 0
    return max(1, min(profit, max(profit * 98 // 100, gas_units)))


def flash_data(user):
    """相手が呼んだのと同じ関数：flashLiquidate([借り手], 空のデータ)。"""
    return S_FLASH + encode(["address[]", "bytes"], [[user], b""])


def simulate(user, debt_tokens):
    """本物の silo の flashLiquidate を eth_call。→ {資産: 受け取る担保の量}。借り手が健全に戻らなければ silo が取り消す（RpcError）。"""
    ret = call(SILO, flash_data(user), frm=DRY_RECV, override=sim_override(user, debt_tokens), gas=SIM_GAS)
    assets, received, _shares = decode(["address[]", "uint256[][]", "uint256[][]"], ret)
    got = {}
    for a, amt in zip(assets, received[0] if received else []):
        if amt > 0:
            got[a.lower()] = got.get(a.lower(), 0) + amt
    return got


def gas_of(user, debt, swaps):
    """元手なしの 1 取引の形のガス。見積もれなければ、返すだけの形の見積もり＋換金の分、それも駄目なら決めた値。"""
    tx = {"from": DRY_RECV, "to": SILO, "data": "0x" + flash_data(user).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", atomic_override(user, debt, swaps, 0)]), 16), "estimate"
    except Exception:  # noqa: BLE001
        pass
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", sim_override(user, [debt])]), 16) + SWAP_GAS * len(swaps), "estimate_repay_only"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK + SWAP_GAS * len(swaps), "fallback"


def quote_single(token_in, token_out, amount):
    """Uniswap v3 の QuoterV2 の見積もり（手数料の段ごと）。→ (最良の受け取り, 手数料) か (0, 0)。"""
    best = (0, 0)
    for fee in V3_FEES:
        try:
            ret = call(QUOTER_V2, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(token_in, token_out, amount, fee, 0)]),
                       gas=SIM_GAS)
        except RpcError:
            continue
        if len(ret) >= 32 and word_int(ret) > best[0]:
            best = (word_int(ret), fee)
    return best


def sell_quote(coll, debt, amount):
    """担保 → 借金の通貨の見積もり。直、無ければ WETH 経由の 2 段。→ (受け取り, 道の説明, 換金の一覧 [(入れる通貨, 出る通貨, 手数料, 量)])"""
    if coll.lower() == debt.lower():
        return amount, "same", []
    out, fee = quote_single(coll, debt, amount)
    best = (out, "v3:%d" % fee, [(coll, debt, fee, amount)]) if out else (0, "no_pool", [])
    if WETH not in (coll.lower(), debt.lower()):
        mid, f1 = quote_single(coll, WETH, amount)
        if mid:
            out2, f2 = quote_single(WETH, debt, mid)
            if out2 > best[0]:
                best = (out2, "v3:%d>weth>v3:%d" % (f1, f2), [(coll, WETH, f1, amount), (WETH, debt, f2, mid)])
    return best


def token_usd(token, eth_usd):
    """借金の通貨 1 個のドル（ガス代と比べるためだけ）。ステーブルは 1、WETH は ETH の価格。それ以外は数えない（0）。"""
    t = token.lower()
    if t in STABLES:
        return 1.0
    if t == WETH:
        return float(eth_usd)
    return 0.0


def net_usd(profit, decimals, px, gas, gas_price_wei, eth_usd):
    """(利益のドル, ガス代のドル, 純益)。利益は借金の通貨の量。"""
    p = profit / 10 ** decimals * px
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return p, cost, p - cost


def repay_amount(shares, total_borrow, supply):
    """借金の持分 → 返す額（切り上げ＋余裕 0.05%）。"""
    if shares <= 0 or supply <= 0:
        return 0
    amt = -(-shares * total_borrow // supply)
    return amt + amt * REPAY_PAD_BPS // 10000 + 1


def eth_price(state, now):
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


# ---------- silo・借り手 ----------

def silo_info(state, now):
    """silo の資産 → {debt_token, dec}。6 時間おきに読み直す。読めなければ None（前提が外れている）。"""
    c = state.get("silo")
    if c and now - c["t"] < INFO_TTL:
        return c["assets"]
    try:
        assets = [a.lower() for a in decode(["address[]"], call(SILO, S_ASSETS))[0]]
    except Exception:  # noqa: BLE001
        return None
    if not assets:
        return None
    res = multicall([c for a in assets for c in ((SILO, S_STORAGE + addr_word(a)), (a, S_DECIMALS))])
    info = {}
    for i, a in enumerate(assets):
        (ok1, r1), (ok2, r2) = res[2 * i], res[2 * i + 1]
        if not (ok1 and ok2 and len(r1) >= 192 and len(r2) >= 32) or word_int(r2) > 36 or word_addr(r1[64:96]) == ZERO:
            return None
        info[a] = {"debt_token": word_addr(r1[64:96]), "coll_token": word_addr(r1[0:32]), "dec": word_int(r2)}
    state["silo"] = {"t": now, "assets": info}
    return info


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"address": SILO, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQUIDATE]]}], 30) or []


def parse_logs(logs):
    """→ (借り手 [(user, block)], 清算 [{block, tx, asset, user, shares, seized}])"""
    users, liqs = [], []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if (lg.get("address") or "").lower() != SILO or len(t) < 3:
            continue
        blk = int(lg["blockNumber"], 16)
        user = "0x" + t[2][-40:].lower()
        if t[0] == T_BORROW:
            users.append((user, blk))
        elif t[0] == T_LIQUIDATE and len(d) >= 64:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "asset": "0x" + t[1][-40:].lower(), "user": user,
                         "shares": word_int(d, 0), "seized": word_int(d, 1)})
    return users, liqs


def absorb(state, users, liqs):
    known = state.setdefault("users", {})
    for user, blk in users:
        known[user] = max(known.get(user, 0), blk)
    for lq in liqs:
        known.setdefault(lq["user"], lq["block"])
    return liqs


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("users", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh, shrunk = [], []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        shrunk.append(k)
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)

    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            fresh += absorb(state, *parse_logs(get_logs(frm, to)))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_fwd")
            break
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            _old = absorb(state, *parse_logs(get_logs(frm, to)))
            state["old_liqs"] = state.get("old_liqs", 0) + len({lq["tx"] for lq in _old})
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        state["back"] = frm
    if not shrunk and chunk < LOG_CHUNK:
        # 12-18 17:40：幅の狭い提供元（最大 100 ブロック）に 1 回当たると 500 のまま戻らなかった（さかのぼりが 1 分 2,500 ブロック）。
        # 断られなかった回は倍に戻す（中継は提供元を回すので、次の回は通ることが多い）
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
    if len(known) > MAX_USERS:
        state["users"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_USERS])
    return fresh


def insolvent(state):
    """isSolvent が false の借り手。多いときは CHECK_PER_STEP 人ずつ順番に回し、前の回に false だった借り手は毎回読む。→ (一覧, 読んだ数)"""
    users = sorted(state.get("users", {}))
    hot = [u for u in state.get("hot", []) if u in state.get("users", {})]
    if len(users) > CHECK_PER_STEP:
        start = state.get("cursor", 0) % len(users)
        window = (users + users)[start:start + CHECK_PER_STEP]
        state["cursor"] = (start + CHECK_PER_STEP) % len(users)
        users = list(dict.fromkeys(hot + window))
    res = multicall([(SILO, S_SOLVENT + addr_word(u)) for u in users]) if users else []
    bad = [u for u, (ok, ret) in zip(users, res) if ok and len(ret) >= 32 and word_int(ret) == 0]
    state["hot"] = bad[:200]
    return bad, len(users)


def debts_of(info, user):
    """借り手の借金 [(資産, 返す額)]（額の大きい資産から）。"""
    assets = list(info)
    res = multicall([c for a in assets for c in ((info[a]["debt_token"], S_BALANCE + addr_word(user)), (info[a]["debt_token"], S_SUPPLY),
                                                 (SILO, S_STORAGE + addr_word(a)))])
    out = []
    for i, a in enumerate(assets):
        (ok1, r1), (ok2, r2), (ok3, r3) = res[3 * i:3 * i + 3]
        if ok1 and ok2 and ok3 and len(r1) >= 32 and len(r2) >= 32 and len(r3) >= 192 and word_int(r1) > 0:
            out.append((a, repay_amount(word_int(r1), word_int(r3, 5), word_int(r2))))
    return sorted(out, key=lambda x: -x[1])


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race、
    借り手を知らなかった → unknown。同じ取引の Liquidate（資産ごとに 1 本）は 1 回と数える。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    seen = set()
    for lq in fresh:
        key = (lq["tx"], lq["user"])
        if key in seen:
            continue
        seen.add(key)
        ep = eps.get(lq["user"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race, len(seen)


def evaluate(state, info, user, eth_usd, gas_price, res, revert_detail, now):
    """借り手 1 人を試算する。→ (候補の記録, 純益 か None)"""
    c = {"user": user}
    debts = debts_of(info, user)
    if not debts:
        fail(res, "sim_revert_protocol")
        revert_detail["no_debt"] = revert_detail.get("no_debt", 0) + 1
        return dict(c, result="no_debt"), None, SKIP_FAIL_SEC
    debt, repay = debts[0]
    px = token_usd(debt, eth_usd)
    if px <= 0 or eth_usd <= 0 or len(debts) > 1:
        fail(res, "price_unreliable", "借金が USDC.e・USDC・USDT・WETH の 1 種類でない、または ETH の価格が取れない：" + ",".join(d[0] for d in debts))
        return dict(c, result="price_unreliable"), None, SKIP_FAIL_SEC
    dec = info[debt]["dec"]
    debt_usd = repay / 10 ** dec * px
    c.update({"debt": debt, "repay": str(repay), "debt_usd": round(debt_usd, 6)})
    if debt_usd < MIN_DEBT_USD:
        fail(res, "dust_skipped")
        return dict(c, result="dust"), None, SKIP_DUST_SEC
    if not funded(state, debt):
        fail(res, "sim_revert_protocol", "override で残高を置けない通貨：" + debt)
        return dict(c, result="fund_override_failed"), None, SKIP_FAIL_SEC
    res["opportunities"] += 1
    try:
        got = simulate(user, [debt])
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        if name == "NotEnoughLiquidity":
            # 12-18 17:50：証拠の取引の 1 つ前のブロックで実際にこれだった。相手は先に silo へ WETH を入れて（Balancer のフラッシュローン）
            # 引き出せるようにしてから清算し、入れた分の持分は手元に残している。この単位はまだその形を試算しない（数えない）
            kind = "collateral_illiquid"
        fail(res, kind, None if kind.startswith("sim_") or kind == "collateral_illiquid" else "simulate:" + str(e)[:120])
        revert_detail[name] = revert_detail.get(name, 0) + 1
        return dict(c, result=name), None, SKIP_FAIL_SEC
    out, paths, swaps, unsold = 0, [], [], []
    for coll, amt in got.items():
        o, path, hops = sell_quote(coll, debt, amt)
        if o <= 0:
            unsold.append(coll)       # 売れない担保は利益に数えない（手元に残る形は本番にしない）
            continue
        out += o
        swaps += hops
        paths.append(path)
    profit = out - repay
    gas, gas_src = gas_of(user, debt, swaps)
    p_usd, cost, net = net_usd(profit, dec, px, gas, gas_price, eth_usd)
    c.update({"result": "sim_ok", "received": {k: str(v) for k, v in got.items()}, "paths": paths, "unsold": unsold,
              "sell_out": str(out), "profit": str(profit), "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src,
              "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
    if unsold:
        fail(res, "collateral_illiquid")
        return c, None, SKIP_FAIL_SEC
    if net <= 0:
        fail(res, "sim_negative")
        return c, None, SKIP_FAIL_SEC
    # 仕上げ：元手なしの 1 取引の形（受け取る → 売る → 返す → 残りが下限未満なら取り消す）が 1 回の eth_call で通るか
    floor = min_profit_for(profit, cost, px, dec)
    c["min_profit"] = str(floor)
    try:
        simulate_atomic(user, debt, swaps, floor)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        kind = "sim_revert_swap" if kind == "sim_revert_protocol" else kind
        fail(res, kind, None if kind.startswith("sim_") else "atomic:" + str(e)[:120])
        revert_detail["atomic:" + name] = revert_detail.get("atomic:" + name, 0) + 1
        return dict(c, result="atomic_revert:" + name), None, SKIP_FAIL_SEC
    c["result"] = "atomic_ok"
    return c, net, 0


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    info = silo_info(state, t0)
    res["shape_verdict"] = "ok：資産 " + ",".join(info) if info else "silo が読めない（getAssets() か assetStorage() が合わない）"
    if not info:
        fail(res, "market_config_bad", res["shape_verdict"])
        res["errors"] += 1
        return
    known_before = set(state.get("users", {}))
    fresh = scan(state, head, res)
    race, third = judge_races(state, fresh, known_before, res)
    bad, watched = insolvent(state)
    eps = state.setdefault("episodes", {})
    bad_set = set(bad)
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd, gas_price = 0.0, 0
    if bad:
        eth_usd = eth_price(state, t0)
        gas_price = int(rpc("eth_gasPrice", []), 16)
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [b for b in bad if b not in skip][:MAX_CANDIDATES]
    cands, revert_detail, positive_now = [], {}, 0
    for user in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            c, net, wait = evaluate(state, info, user, eth_usd, gas_price, res, revert_detail, t0)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "evaluate:" + str(e)[:120])
            continue
        c["block"] = head
        cands.append(c)
        if net is None:
            skip[user] = t0 + wait
            continue
        positive_now += 1
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    res.update({
        "head": head, "users": len(state.get("users", {})), "checked_users": watched, "insolvent_users": len(bad),
        "skipped_users": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": third, "old_liqs_seen": state.get("old_liqs", 0), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:], "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail, "sim_kind": "見積もり（flashLiquidate＋QuoterV2）のあと、元手なしの 1 取引の形を 1 回の eth_call で通す",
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
