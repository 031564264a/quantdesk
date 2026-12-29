"""fb_liq_sumer_base：Base の Sumer（Compound v2 型。comptroller 0x3f2b7c60…）の市場 sdrETH「Sumerian ETH Deposit」で、
借金も担保も ETH（sdrETH）の借り手の清算を、本物の市場の liquidateBorrow の eth_call で試算する paper の単位。

作り手：Fable（2026-12-20、定期の bot 作り）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ。依頼も出さない）。
まねた相手（数字はサーバーが中継で読んだ RPC の答え fb-20261220-0025-base-sdr-comp2 の受領書と fb-20261220-0345-base-sumer-shape。
notes/fb/2026-12-20-0400-fb_liq_sumer_base.md、notes/earners/base-0xefd516e9.md）：
  送り主 0xefd516e9653bc000aeee3ba1cce06ad388ff7340 → 契約 0x139a46da68e88a43922d67eacffd71bc381be45a（関数 0x817a50bf）。
  証拠の取引 0xeda2338cbcbd823b41ff318cff9a51cff61178ffbcf3cddfe91540715880f620（Base のブロック 72274977・順番 2、成功、ガス 691,380・0.001208 ETH）：
    Balancer v3（0xba133333…9ba9）から WETH 0.371037 を借りる → ETH に戻す → 市場 0x2aa93d3142d7327307b770dba2e87c97b86b95bc（sdrETH）で
    借り手 0x2ad656b6ef6779711cccca8c22e7e22b60e83aa5 の借金 0.371037 ETH を返す（RepayBorrow。返した後の借金も 0.371037 ＝ ちょうど半分）
    → LiquidateBorrow（担保の市場も sdrETH。取り上げ 0.272383 sdrETH、うち清算者 0.270389・市場の取り分 0.001994）
    → Redeem で 0.377532 ETH → WETH に包む → 0.371037 を返す。**WETH 0.006495 が契約に残る**（ガス 0.001208 ETH を引いて 約 +0.0053 ETH）。
  担保と借金が同じ ETH なので換金が要らない。1 取引で「借りる → 清算 → 担保を ETH に戻す → 返す」が閉じ、利益は WETH で残る。
  イベントの形（実際の受領書のログ）：LiquidateBorrow 0x298637f6…（indexed なし、data 5 語：清算者・借り手・返した額・担保の市場・取り上げた量）、
  RepayBorrow 0x1a2a22cb…（data 5 語）、Redeem 0xe5b754fb…（data 3 語）。
  同じ契約 0x139a46da は Polygon・Arbitrum でも清算している多チェーンの清算者（notes/earners/polygon-0x139a46da.md）。
やること（1 回 = 60 秒ごと）：
  1. 市場の comptroller() が COMPTROLLER と同じかを確かめる（違えば market_config_bad で止まる）。
  2. 市場の Borrow と LiquidateBorrow のログで借り手と他人の清算を集める（新しい側へ進む＋古い側へ少しずつさかのぼる）。
  3. borrowBalanceStored(借り手)・balanceOf(借り手) で、ETH の借金と sdrETH の担保が両方ある借り手だけに絞る。
  4. 仮の呼び手（state override で「市場.liquidateBorrow{value: 返す額}(借り手, 市場) → 市場.balanceOf(自分) → 市場.redeem(全部) を呼び、
     受け取った sdrETH の量と自分の ETH の残高を返す手組みのコード」と ETH の残高を置く）を Multicall3 から順に呼ぶ eth_call（ガス上限付き）。
     返す額は借金の半分（相手と同じ）。通った借り手 ＝ いま清算できる。ETH の残高の差 ＝ 利益（オラクルの評価ではない。ETH で数える）。
  5. プラスなら仕上げに、元手なしの 1 取引の形を 1 回の eth_call で通す：仮の呼び手にはコードだけを置き（残高は置かない）、
     Morpho Blue の flashLoan（手数料なし）で WETH を借りる → 呼び戻しの中で WETH を ETH に戻す → liquidateBorrow → redeem → 全部 WETH に包む
     → 返す分を approve → WETH の残りが下限（試算の利益の 98% と ガス代の 1.5 倍の大きい方）未満なら取り消す。
     これが通り、残りがガス後プラスのときだけ sim_positive_step に数える（同じ借り手の同じ機会は 1 回だけ）。
  6. 他人の清算（LiquidateBorrow）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：相手は Balancer v3 で借りている（この単位は Morpho Blue。どちらも手数料なし）。相手は優先料 約 1.74 gwei を付けて順番 2 に入っている
  （速さ・入札の勝負の見込み。この単位のガス代は eth_gasPrice で数えるので、入札の分は入っていない＝ race_cum で測る）。
  借金が ETH で担保が別の市場（USDC など）の借り手は見ない（換金が要る。機会が出たら別の単位）。清算の件数は少ない（台帳では 7 日で 1 件）。
  仮の呼び手のコードは Solidity の契約ではなく Python で組む手組みの命令列（この作業場に solc が無い）。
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
NAME = "fb_liq_sumer_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

# ---------- 市場の設定（起動のたびにオンチェーンで確かめる） ----------
MARKET = "0x2aa93d3142d7327307b770dba2e87c97b86b95bc"        # sdrETH「Sumerian ETH Deposit」（underlying() は 0 ＝ ネイティブの市場。RPC の答えで確認）
COMPTROLLER = "0x3f2b7c60a7bb8f2dbb779ad14aa0a5614f008d3b"   # 市場の comptroller()（RPC の答え fb-20261219-2345-base-new-liq-txs で確認）
EARNER = "0xefd516e9653bc000aeee3ba1cce06ad388ff7340"
EARNER_CONTRACT = "0x139a46da68e88a43922d67eacffd71bc381be45a"
EVIDENCE_TX = "0xeda2338cbcbd823b41ff318cff9a51cff61178ffbcf3cddfe91540715880f620"
SEED_USERS = ("0x2ad656b6ef6779711cccca8c22e7e22b60e83aa5",)   # 相手が清算した借り手（借金は半分残っている）
WETH = "0x4200000000000000000000000000000000000006"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"          # Morpho Blue（Base）。flashLoan は手数料なし（fb_liq_moonwell_base と同じ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
SIM_FROM = "0x00000000000000000000000000000000000fb5ac"       # 1 取引の形の eth_call の送り主（仮）
DRY_RECV = "0x00000000000000000000000000000000000fb5ad"       # 仮の呼び手（eth_call の中だけ。override でコードと残高を置く）
ZERO = "0x" + "0" * 40
BIG = 2 ** 100                # 仮の呼び手に置く ETH の残高
PRICE_URL = "https://coins.llama.fi/prices/current/coingecko:ethereum"
PRICE_TTL = 300
L1_FEE_USD = 0.01
SIM_GAS = 9_000_000           # 試算 1 回のガス上限（無いと中継に断られる。中継の上限は 1,000 万）
SIM_BATCH = 8                 # 1 回の eth_call で順に試す借り手の数（相手の取引は全部で 691,380 ガス）
GAS_FALLBACK = 700_000        # 1 取引の形のガスが見積もれないときの値（相手の取引 691,380）
CLOSE_NUM, CLOSE_DEN = 1, 2   # 返す額 ＝ 借金の半分（相手の取引：返した額と残った借金が同じ）
MIN_DEBT_WEI = 5 * 10 ** 14   # これより小さい借金は見ない（0.0005 ETH）
LOG_CHUNK = 5000
MIN_CHUNK = 100
LOG_LAG = 30
FWD_CHUNKS = 4
BACK_CHUNKS = 6
FWD_START = 10000
BACK_MAX = 20_000_000         # さかのぼる上限（Base は 1 秒 5 ブロック。約 46 日ぶん）
MAX_USERS = 3000
CHECK_PER_STEP = 900
MC_CHUNK = 150
MAX_SIM_USERS = 32            # 1 回に liquidateBorrow を試す借り手の数（多いときは順番に回す。前に通った借り手は、休み中を除いて 24 人まで毎回）
MAX_CANDIDATES = 6
STEP_BUDGET_SEC = 40
SKIP_FAIL_SEC = 1800
SKIP_NEAR_SEC = 120

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()                       # indexed なし（Compound v2 と同じ）
T_LIQUIDATE = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()   # 0x298637f6…（実際のログと一致。indexed なし）
S_LIQUIDATE = sel("liquidateBorrow(address,address)")       # 0xaae40a2a（ネイティブの市場。value に返す額）
S_REDEEM = sel("redeem(uint256)")
S_BORROW_BAL = sel("borrowBalanceStored(address)")
S_BALANCE = sel("balanceOf(address)")
S_COMPTROLLER = sel("comptroller()")
S_FLASH = sel("flashLoan(address,uint256,bytes)")
S_WITHDRAW = sel("withdraw(uint256)")
S_DEPOSIT = sel("deposit()")
S_APPROVE = sel("approve(address,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_STRING = "0x08c379a0"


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


def multicall(calls, override=None, gas=None):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), override=override, gas=gas)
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
    if "state_window" in m:
        return "provider_window"
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m or "invalid block range" in m:
        return "rpc_lag"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m \
            or "invalid_params" in m or "invalid params" in m:
        return "rpc_range"
    return "rpc_denied"


def revert_name(d):
    """取り消しの理由（bytes か 16 進の文字列）→ 短い名前。"""
    if isinstance(d, (bytes, bytearray)):
        d = "0x" + bytes(d).hex()
    if d[:10] == E_STRING:
        try:
            return "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "req:?"
    if d[:10] == "0x095bf333":   # InsufficientShortfall()：健全（清算できない）。RPC の答え fb-20261220-0345-base-sumer-shape で確認
        return "InsufficientShortfall"
    return d[:10] if len(d) >= 10 else "revert_no_data"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind in ("rpc_denied", "rpc_range"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- 試算する取引（手組みの EVM の命令列） ----------

def a20(a):
    return bytes.fromhex(a[2:].rjust(40, "0"))


def _head(s):                    # mem[0:32] = selector << 224
    return b"\x63" + s + bytes.fromhex("60e01b600052")


def _put(a, off):                # mem[off:off+32] = アドレス
    return b"\x73" + a20(a) + bytes([0x60, off, 0x52])


def _put_int(v, off):            # mem[off:off+32] = 数
    return b"\x7f" + v.to_bytes(32, "big") + bytes([0x60, off, 0x52])


def _call(to, size, value=b"\x60\x00"):      # CALL(gas, to, value, 0, size, 0, 0)。value は「値を積む命令列」
    return bytes([0x60, 0, 0x60, 0, 0x60, size, 0x60, 0]) + value + b"\x73" + a20(to) + b"\x5a\xf1"


def _balance_to(token, who_code, ret):       # mem[ret:ret+32] = token.balanceOf(who)。who_code は「アドレスを積む命令列」
    return _head(S_BALANCE) + who_code + bytes([0x60, 0x04, 0x52, 0x60, 0x20, 0x60, ret, 0x60, 0x24, 0x60, 0, 0x73]) + a20(token) + b"\x5a\xfa\x50"


def _assemble(prog):
    size = lambda it: len(it) if isinstance(it, bytes) else (4 if it[0] == "jumpi" else 1)   # noqa: E731
    labels, off = {}, 0
    for it in prog:
        if not isinstance(it, bytes) and it[0] == "label":
            labels[it[1]] = off
        off += size(it)
    return b"".join(it if isinstance(it, bytes) else (b"\x61" + labels[it[1]].to_bytes(2, "big") + b"\x57" if it[0] == "jumpi" else b"\x5b")
                    for it in prog)


_BUBBLE = bytes.fromhex("3d600060003e3d6000fd")     # 呼び先の取り消しの理由をそのまま付けて取り消す


def receiver_code():
    """仮の呼び手に置く実行コード（借り手によらず同じ）。呼び出しのデータ ＝ 借り手・返す額 の 2 語（関数番号なし）。
    データが空（ETH の受け取り）なら何もしない。それ以外は順に：
      市場.liquidateBorrow{value: 返す額}(借り手, 市場)（失敗したら市場の理由をそのまま付けて取り消す）
      → 市場.balanceOf(自分) → 市場.redeem(その量) → 「受け取った sdrETH の量・自分の ETH の残高」の 2 語を返す。"""
    return _assemble([
        b"\x36\x15", ("jumpi", "stop"),
        _head(S_LIQUIDATE) + bytes([0x60, 0x00, 0x35, 0x60, 0x04, 0x52]) + _put(MARKET, 0x24)
        + _call(MARKET, 0x44, value=bytes([0x60, 0x20, 0x35])) + b"\x15", ("jumpi", "bubble"),
        _balance_to(MARKET, b"\x30", 0x80),
        _head(S_REDEEM) + bytes([0x60, 0x80, 0x51, 0x60, 0x04, 0x52]) + _call(MARKET, 0x24) + b"\x15", ("jumpi", "bubble"),
        bytes([0x47, 0x60, 0xa0, 0x52, 0x60, 0x40, 0x60, 0x80, 0xf3]),
        ("label", "stop"), b"\x00",
        ("label", "bubble"), _BUBBLE,
    ])


def atomic_code(user, repay, min_profit):
    """元手なしの 1 取引の形の、仮の呼び手に置くコード。
    データが空（ETH の受け取り）：何もしない。
    外から呼ばれたとき：Morpho.flashLoan(WETH, 返す額, 空) → WETH の自分の残高が min_profit 未満なら取り消す → 残高を返す。
    Morpho から呼び戻されたとき（WETH はもう届いている）：WETH.withdraw(返す額) → 市場.liquidateBorrow{value: 返す額}(借り手, 市場)
      → 市場.balanceOf(自分) → 市場.redeem(その量) → WETH.deposit{value: 自分の ETH 全部} → WETH.approve(Morpho, 返す額)。
      どれかが失敗したら理由を付けて取り消す。"""
    pv = b"\x7f" + repay.to_bytes(32, "big")
    return _assemble([
        b"\x36\x15", ("jumpi", "stop"),
        b"\x33\x73" + a20(MORPHO) + b"\x14", ("jumpi", "cb"),
        _head(S_FLASH) + _put(WETH, 0x04) + _put_int(repay, 0x24) + _put_int(0x60, 0x44) + _put_int(0, 0x64) + _call(MORPHO, 0x84) + b"\x15",
        ("jumpi", "bubble"),
        _balance_to(WETH, b"\x30", 0x00) + b"\x7f" + min_profit.to_bytes(32, "big") + bytes([0x60, 0, 0x51, 0x10]), ("jumpi", "short"),
        bytes([0x60, 0x20, 0x60, 0, 0xf3]),
        ("label", "cb"),
        _head(S_WITHDRAW) + _put_int(repay, 0x04) + _call(WETH, 0x24) + b"\x15", ("jumpi", "bubble"),
        _head(S_LIQUIDATE) + _put(user, 0x04) + _put(MARKET, 0x24) + _call(MARKET, 0x44, value=pv) + b"\x15", ("jumpi", "bubble"),
        _balance_to(MARKET, b"\x30", 0x80),
        _head(S_REDEEM) + bytes([0x60, 0x80, 0x51, 0x60, 0x04, 0x52]) + _call(MARKET, 0x24) + b"\x15", ("jumpi", "bubble"),
        _head(S_DEPOSIT) + _call(WETH, 0x04, value=b"\x47") + b"\x15", ("jumpi", "bubble"),
        _head(S_APPROVE) + _put(MORPHO, 0x04) + _put_int(repay, 0x24) + _call(WETH, 0x44) + b"\x15", ("jumpi", "bubble"),
        b"\x00",
        ("label", "stop"), b"\x00",
        ("label", "bubble"), _BUBBLE,
        ("label", "short"), bytes.fromhex("60006000fd"),
    ])


def sim_override():
    return {DRY_RECV: {"code": "0x" + receiver_code().hex(), "balance": hex(BIG)}}


def repay_for(debt):
    return debt * CLOSE_NUM // CLOSE_DEN


def simulate_batch(pairs):
    """本物の市場の liquidateBorrow → redeem を、仮の呼び手から順に eth_call（Multicall3 経由・1 回）。pairs ＝ [(借り手, 返す額)]。
    → [(通ったか, 受け取った sdrETH, ETH の残高の差（利益。マイナスもある）, 理由)]。差は順に呼ぶので前の残高から数える。"""
    res = multicall([(DRY_RECV, encode(["address", "uint256"], [u, r])) for u, r in pairs], override=sim_override(), gas=SIM_GAS)
    bal, out = BIG, []
    for (_u, _r), (ok, ret) in zip(pairs, res):
        if not ok or len(ret) < 64:
            out.append((False, 0, 0, revert_name(ret)))
            continue
        seized, now = word_int(ret, 0), word_int(ret, 1)
        diff, bal = now - bal, now
        if seized <= 0:
            out.append((False, 0, diff, "no_seize"))
            continue
        out.append((True, seized, diff, ""))
    return out


def atomic_tx(user, repay, min_profit):
    return ({"from": SIM_FROM, "to": DRY_RECV, "data": "0x01"},
            {DRY_RECV: {"code": "0x" + atomic_code(user, repay, min_profit).hex()}})


def simulate_atomic(user, repay, min_profit):
    """元手なしの 1 取引の形を 1 回の eth_call で通す（残高は置かない。置くのはコードだけ）。→ 残る WETH の量。通らなければ RpcError。"""
    tx, ov = atomic_tx(user, repay, min_profit)
    return word_int(bytes.fromhex(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", ov])[2:]))


def gas_atomic(user, repay):
    tx, ov = atomic_tx(user, repay, 1)
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", ov]), 16), "estimate_atomic"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", revert_name(d)
    return rpc_kind(e), "rpc"


def gas_cost_wei(gas, gas_price_wei, eth_usd):
    """ガス代（wei）：L2 の分 ＋ L1 の分（決めた額をドルから wei に）。"""
    return gas * gas_price_wei + (int(L1_FEE_USD / eth_usd * 1e18) if eth_usd > 0 else 0)


def min_profit_for(profit, cost_wei):
    """取り消しの下限（WETH の量）：試算の利益の 98% と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。0 にはしない。"""
    return max(1, min(profit, max(profit * 98 // 100, cost_wei * 3 // 2)))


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


# ---------- 市場・借り手 ----------

def config_ok(state, now):
    """市場の comptroller() が COMPTROLLER と同じか（6 時間おきに確かめる）。"""
    c = state.get("cfg") or {}
    if c.get("ok") and now - c.get("t", 0) < 6 * 3600:
        return True
    try:
        ret = call(MARKET, S_COMPTROLLER)
    except RpcError as e:
        if e.data or "revert" in str(e).lower():
            return False
        raise
    ok = len(ret) >= 32 and word_addr(ret) == COMPTROLLER
    state["cfg"] = {"ok": ok, "t": now}
    return ok


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"address": MARKET, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQUIDATE]]}], 30) or []


def parse_logs(logs):
    """→ (借り手 [(user, block)], 清算 [{block, tx, user, liquidator, repay, collateral, seized}])。どちらも indexed なし（data から読む）。"""
    users, liqs = [], []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if (lg.get("address") or "").lower() != MARKET:
            continue
        blk = int(lg["blockNumber"], 16)
        if t[0] == T_BORROW and len(d) >= 32:
            users.append((word_addr(d[:32]), blk))
        elif t[0] == T_LIQUIDATE and len(d) >= 160:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[0:32]), "user": word_addr(d[32:64]),
                         "repay": word_int(d, 2), "collateral": word_addr(d[96:128]), "seized": word_int(d, 4)})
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
    for usr in SEED_USERS:
        known.setdefault(usr, 0)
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
            old = absorb(state, *parse_logs(get_logs(frm, to)))
            state["old_liqs"] = state.get("old_liqs", 0) + len({lq["tx"] for lq in old})
            tops = state.setdefault("top_liquidators", {})
            for lq in old:
                tops[lq["liquidator"]] = tops.get(lq["liquidator"], 0) + 1
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        state["back"] = frm
    if not shrunk and chunk < LOG_CHUNK:
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
    if len(known) > MAX_USERS:
        state["users"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_USERS])
    return fresh


def debtors(state):
    """ETH の借金（MIN_DEBT_WEI 以上）と sdrETH の担保が両方ある借り手 {借り手: 借金}。多いときは CHECK_PER_STEP 人ずつ順番に回す。
    → (表, 読んだ数, 借金か担保が無いと読めた借り手)。読めなかった人はどちらにも入れない（12-27）"""
    keys = sorted(state.get("users", {}))
    if len(keys) > CHECK_PER_STEP:
        start = state.get("cursor", 0) % len(keys)
        window = (keys + keys)[start:start + CHECK_PER_STEP]
        state["cursor"] = (start + CHECK_PER_STEP) % len(keys)
        keys = list(dict.fromkeys([k for k in state.get("hot", []) if k in state["users"]] + window))
    res = multicall([c for usr in keys for c in ((MARKET, S_BORROW_BAL + addr_word(usr)), (MARKET, S_BALANCE + addr_word(usr)))]) if keys else []
    out, clear = {}, set()
    for i, usr in enumerate(keys):
        (ok1, a), (ok2, b) = res[2 * i], res[2 * i + 1]
        if not (ok1 and ok2 and len(a) >= 32 and len(b) >= 32):
            continue
        if word_int(a) >= MIN_DEBT_WEI and word_int(b) > 0:
            out[usr] = word_int(a)
        else:
            clear.add(usr)
    return out, len(keys), clear


def liquidatable(state, debts, res, now):
    """いま liquidateBorrow が通る借り手 {借り手: (返す額, 受け取る sdrETH, ETH の差)}。前に通った借り手を先に、残りは順番に回す。
    12-27：先に見るのは休み中でない人だけ、まだ機会に数えていない人から 24 人まで（前は通った人だけで 32 の枠が埋まり、新しい人の順番が来なかった）。
    → (表, 試した数, 答えが出た借り手)"""
    eps, skip = state.get("episodes", {}), state.get("skip", {})
    hot = [usr for usr in state.get("hot", []) if usr in debts and skip.get(usr, 0) <= now]
    first = sorted(hot, key=lambda usr: usr in eps)[:MAX_SIM_USERS - SIM_BATCH]
    rest = [usr for usr in debts if usr not in first]
    start = state.get("sim_cursor", 0) % len(rest) if rest else 0
    rest = (rest + rest)[start:start + min(len(rest), MAX_SIM_USERS - len(first))]
    state["sim_cursor"] = start + len(rest)
    todo, ok_map, reasons, seen = first + rest, {}, {}, set()
    for i in range(0, len(todo), SIM_BATCH):
        part = [(usr, repay_for(debts[usr])) for usr in todo[i:i + SIM_BATCH]]
        try:
            outs = simulate_batch(part)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "sim_batch:" + str(e)[:120])
            continue
        for (usr, repay), (ok, seized, diff, why) in zip(part, outs):
            seen.add(usr)
            if ok:
                ok_map[usr] = (repay, seized, diff)
            else:
                reasons[why] = reasons.get(why, 0) + 1
    res["not_liquidatable"] = reasons
    return ok_map, len(todo), seen


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race、
    借り手を知らなかった → unknown。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    tops = state.setdefault("top_liquidators", {})
    seen = set()
    for lq in fresh:
        key = (lq["tx"], lq["user"])
        if key in seen:
            continue
        seen.add(key)
        tops[lq["liquidator"]] = tops.get(lq["liquidator"], 0) + 1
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


def evaluate(user, repay, seized, diff, eth_usd, gas_price, res):
    """清算できる借り手 1 人の損得。→ (候補の記録, 純益（ドル）か None, 次に読むまでの秒)"""
    c = {"user": user, "repay_wei": str(repay), "seized": str(seized), "funded_profit_wei": str(diff)}
    if eth_usd <= 0 or gas_price <= 0:                       # 12-27：ガス単価 0 は読めていないのと同じ。費用が足りないまま黒字にしない
        fail(res, "price_unreliable", "ETH の価格かガスの単価が取れない")
        return dict(c, result="price_unreliable"), None, SKIP_NEAR_SEC
    res["opportunities"] += 1
    if diff <= 0:
        fail(res, "sim_negative")          # 清算は通るが、戻ってくる ETH が返した額より少ない（redeem が通らない・上乗せが無い）
        return dict(c, result="sim_negative"), None, SKIP_FAIL_SEC
    gas, gas_src = gas_atomic(user, repay)
    cost = gas_cost_wei(gas, gas_price, eth_usd)
    floor = min_profit_for(diff, cost)
    c.update({"gas": gas, "gas_src": gas_src, "gas_usd": round(cost / 1e18 * eth_usd, 6), "min_profit_wei": str(floor)})
    if diff <= cost:
        fail(res, "sim_negative")
        return dict(c, result="sim_negative", net_usd=round((diff - cost) / 1e18 * eth_usd, 6)), None, SKIP_NEAR_SEC
    # 仕上げ：元手なしの 1 取引の形（Morpho で借りる → 清算 → redeem → 包む → 返す → 残りが下限未満なら取り消す）を 1 回の eth_call で通す
    try:
        left = simulate_atomic(user, repay, floor)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        fail(res, kind, None if kind.startswith("sim_") else "atomic:" + str(e)[:120])
        return dict(c, result="atomic_revert:" + name), None, SKIP_NEAR_SEC
    net = (left - cost) / 1e18 * eth_usd
    c.update({"result": "atomic_ok", "profit_wei": str(left), "profit_usd": round(left / 1e18 * eth_usd, 6), "net_usd": round(net, 6)})
    if net <= 0:
        fail(res, "sim_negative")
        return c, None, SKIP_NEAR_SEC
    return c, net, 0


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    ok = config_ok(state, t0)
    res["shape_verdict"] = "ok：市場の comptroller() が一致" if ok else "市場の comptroller() が COMPTROLLER と違う（または読めない）"
    if not ok:
        fail(res, "market_config_bad", res["shape_verdict"])
        res["errors"] += 1
        return
    known_before = set(state.get("users", {}))
    fresh = scan(state, head, res)
    race, third = judge_races(state, fresh, known_before, res)
    debts, watched, gone = debtors(state)
    deadline = max(t0 + STEP_BUDGET_SEC, time.time() + 14)      # 試算の持ち時間は読み終わってから数える
    ok_map, simmed, seen = liquidatable(state, debts, res, t0) if debts else ({}, 0, set())
    gone |= seen - set(ok_map)      # 12-27：清算できないと確かめられた人だけ。読みや試算が失敗した人・順番が来なかった人は、機会も休みも前のまま
    state["hot"] = [*ok_map, *(k for k in state.get("hot", []) if k not in ok_map and k not in gone)][:200]
    eps = state.setdefault("episodes", {})
    for k in [k for k in eps if k in gone or k not in state["users"]]:
        eps.pop(k)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd, gas_price = 0.0, 0
    if ok_map:
        eth_usd = eth_price(state, t0)
        gas_price = int(rpc("eth_gasPrice", []), 16)
    skip = {k: v for k, v in state.get("skip", {}).items() if v > t0 and k not in gone}
    state["skip"] = skip
    todo = sorted((k for k in ok_map if k not in skip), key=lambda k: k in eps)[:MAX_CANDIDATES]      # 12-27：まだ数えていない人が先（続いている黒字 6 人で埋まった）
    cands, positive_now = [], 0
    for user in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        try:
            c, net, wait = evaluate(user, ok_map[user][0], ok_map[user][1], ok_map[user][2], eth_usd, gas_price, res)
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
    tops = sorted(state.get("top_liquidators", {}).items(), key=lambda kv: -kv[1])[:5]
    res.update({
        "head": head, "users": len(state.get("users", {})), "checked_users": watched, "debtors": len(debts),
        "debt_eth": round(sum(debts.values()) / 1e18, 6), "simulated": simmed,
        "liquidatable": len(ok_map), "skipped_users": len(ok_map) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": third, "old_liqs_seen": state.get("old_liqs", 0), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:], "top_liquidators": tops, "earner_seen": sum(1 for a, _ in tops if a == EARNER_CONTRACT),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "candidates": cands[:5],
        "sim_kind": "本物の市場の liquidateBorrow{value}（借金の半分）→ redeem を仮の呼び手から eth_call（ETH の残高の差）のあと、"
                    "Morpho の flashLoan で借りる元手なしの 1 取引の形を 1 回の eth_call で通す",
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
        res["last_error"] = str(e)[:200]
    return res
