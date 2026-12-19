"""fb_liq_surge_arb：Arbitrum の Surge 型の貸し借りプール（1 プール = 担保 1 種類・貸す通貨 1 種類、オラクルなし）の清算を、
本物のプールの liquidate(借り手, 最大) の eth_call で試算する paper の単位。

作り手：Fable（2026-12-20、定期の bot 作り）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ。依頼も出さない）。
まねた相手（数字はサーバーが中継で読んだ RPC の答え fb-20261219-2310-arbitrum-new-liq-logs のログと
fb-20261219-2345-arbitrum-silo-like-txs の取引の要約。notes/fb/2026-12-20-0030-fb_liq_surge_arb.md）：
  1. 送り主 0xdda9128988bfba5fe415850e7de7902a8944d918 → 契約 0x1fa4431bc113d308bee1d46b0e98cb805fb48c13（関数 0x374f435d）。
     証拠の取引 0x0ff4773527e0cf0104d02a44ea06c477e9a4370396ca57a868a6caf84e785802（ブロック 534651920、成功、ガス 389,513・0.00000779 ETH）：
     プール 0x027e578ab1886e1fdb8922be6df9cbf48e0a7ef6（name() は「Surge A9 Pool」）が USDT 6.985784 を受け取り WETH 0.004614 を出す
     （Liquidate の amount・collateralReward と同じ。借り手 0xc901d5b8c28725ef8cd283a6f58db0126515e451）。0x641c00a8…c79d が WETH 0.004614 を受け取り
     USDT 7.181959 を払う（＝担保を全部売る）。差の USDT 0.196175 が 送り主 +0.186075・0x9954afb6 +0.010081・契約 +0.000019 に残る。
  2. 送り主 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1 → 契約 0xf68bf16aa0d86b3cd2f2da17f027e32d5d320de3（関数 0xf183befe）。
     証拠の取引 0xb506b9b33ea461332185dd9ae7b73dfe4eee4ef89ba6e03075ee23812b0aeac7（ブロック 534634767、成功、ガス 387,545・0.00000892 ETH）：
     プール 0x61c7c9ea51a7a535d807692e14c0b9c84bcf52ff（「Surge A94 Pool」）が DAI 4.587504 を受け取り WETH 0.003 を出す。0x31fa55e0…6001 が
     WETH 0.003 を受け取り DAI 4.666337 を払う。差の DAI 0.078833 が契約に残る。
  イベントの形：topic0 0xf3fa0eaee8f258c23b013654df25d1527f98a5c7ccd5e951dd77caca400ef972 は keccak で
  Liquidate(address indexed user, address indexed caller, uint256 amount, uint256 collateralReward) と一致（実際のログ 2 本：topics 3 つ・data 2 語）。
  どちらも 1 取引で「貸す通貨を用立てる → liquidate → 受け取った担保を全部売る → 残りが利益」。利益は貸す通貨（USDT・DAI）で残る。小口（1 件 0.08〜0.19 ドル）。
  台帳（event_ledger の silo_or_firm）では同じ形のプールが Arbitrum に 4 つ（24 時間に 1 件ずつ）。清算者は 2 者。
やること（1 回 = 60 秒ごと）：
  1. プール（SEED_POOLS）の LOAN_TOKEN()・COLLATERAL_TOKEN()・decimals を読む（読めないプールは外す。1 つも読めなければ前提が外れているので止まる）。
  2. プールの Borrow(address indexed user,uint256) と Liquidate のログで借り手と他人の清算を集める（Borrow の形はこのプールでは未確認＝依頼 fb-20261220-0340-arbitrum-surge-borrow-logs。
     清算された借り手は Liquidate から入る）。
  3. debtSharesBalanceOf(借り手)・collateralBalanceOf(借り手) で、借金と担保が残っている借り手だけに絞る。
  4. 仮の呼び手（state override で「貸す通貨を approve して プール.liquidate(借り手, 最大) を呼び、貸す通貨と担保の残高を返す小さなコード」と
     貸す通貨の残高を置く）を Multicall3 から順に呼ぶ eth_call（ガス上限付き）。通った借り手 ＝ いま清算できる。
     残高の差 ＝ 実際に返す額と、実際に受け取る担保の量（オラクルの評価ではない）。
  5. 受け取る担保を Uniswap v3 の QuoterV2 の eth_call で貸す通貨に替えた量（直か WETH・USDC 経由の 2 段）− 返す額 ＝ 利益（貸す通貨で数える）。
     ガス代（eth_estimateGas × gasPrice ＋ 換金の分 ＋ L1 の分）を引く。
  5b. プラスなら仕上げに、相手と同じ「元手なしの 1 取引の形」を 1 回の eth_call で通す：仮の呼び手にはコードだけを置き（残高は置かない）、
     Uniswap v3 のプールの swap で貸す通貨を先に受け取り → 呼び戻しの中で liquidate → 受け取った担保でプールに払う → 貸す通貨の残りが下限
     （試算の利益の 98% と ガス代の 1.5 倍の大きい方）未満なら取り消す。これが通り、残りがガス後プラスのときだけ sim_positive_step に数える
     （同じ借り手の同じ機会は 1 回だけ）。換金が 2 段になる組は数えない。
  6. 他人の清算（Liquidate）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：オラクルが無いので「清算できる」と「得になる」は別（担保の市場の値段が借金より高いときだけ得）。清算できるが損の借り手は
  sim_negative に出て、しばらく読み直さない。換金は見積もり（QuoterV2）で、相手の換金場所（0x641c00a8・0x31fa55e0 ＝ Uniswap v3 の 0.05% のプール WETH/USDT・WETH/DAI、factory 0x1f98431c。RPC の答え
  fb-20261220-0012-arbitrum-surge-pools で確認）と同じ工場の getPool を使う。仮の呼び手のコードは Solidity の契約ではなく、借り手ごとに Python で組む
  手組みの命令列（この作業場に solc が無い）。貸す通貨が USDT・USDC・USDC.e・DAI・WETH でないプールは数えない（price_unreliable）。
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
NAME = "fb_liq_surge_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

# ---------- 市場の設定（起動のたびにオンチェーンで確かめる） ----------
SEED_POOLS = (
    "0x027e578ab1886e1fdb8922be6df9cbf48e0a7ef6",   # Surge A9 Pool（証拠 1。USDT を貸す・担保 WETH）
    "0x61c7c9ea51a7a535d807692e14c0b9c84bcf52ff",   # Surge A94 Pool（証拠 2。DAI を貸す・担保 WETH）
    "0x2f1d464bfb0c2f1167ea887a31cc688d46eb517e",   # A4（USDC.e を貸す・担保 WETH。RPC の答え fb-20261220-0012 で確認。清算 1 件：ブロック 534714450）
    "0x58863574d9bd4717867f0e1830d7364c9ff0470f",   # A60（USDC.e を貸す・担保 WETH。清算 1 件：ブロック 534716657）
)
EARNERS = ("0xdda9128988bfba5fe415850e7de7902a8944d918", "0xfe836081738af7cc0b7c7e5edc5127a3f62602e1")
EVIDENCE_TXS = ("0x0ff4773527e0cf0104d02a44ea06c477e9a4370396ca57a868a6caf84e785802",
                "0xb506b9b33ea461332185dd9ae7b73dfe4eee4ef89ba6e03075ee23812b0aeac7")
SEED_USERS = (("0x027e578ab1886e1fdb8922be6df9cbf48e0a7ef6", "0xc901d5b8c28725ef8cd283a6f58db0126515e451"),
              ("0x61c7c9ea51a7a535d807692e14c0b9c84bcf52ff", "0x4bba6ee787697cb84aa6d264e916a2febdf42f3b"),
              ("0x2f1d464bfb0c2f1167ea887a31cc688d46eb517e", "0xc901d5b8c28725ef8cd283a6f58db0126515e451"),
              ("0x58863574d9bd4717867f0e1830d7364c9ff0470f", "0xc901d5b8c28725ef8cd283a6f58db0126515e451"))   # 相手が清算した借り手
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
STABLES = ("0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9", USDC, "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8",
           "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1")   # USDT・USDC・USDC.e・DAI（1 ドルとして数える。ガス代と比べるためだけ）
QUOTER_V2 = "0x61fFE014bA17989E743c5F6cB21bF9697530B21e"   # Uniswap v3 QuoterV2（Arbitrum。fb_liq_silo1_arb と同じ）
V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"  # Uniswap v3 の工場（getPool で換金のプールを引く。0 が返れば 1 取引の形は試さない）
MIN_SQRT = 4295128739 + 1                                   # スワップの値段の限度（Uniswap v3 の下限＋1・上限−1 ＝ 限度なし）
MAX_SQRT = 1461446703485210103287273052203988822378723970342 - 1
SIM_FROM = "0x00000000000000000000000000000000000fb5aa"    # 1 取引の形の eth_call の送り主（仮）
V3_FEES = (500, 3000, 100, 10000)
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
PRICE_URL = "https://coins.llama.fi/prices/current/coingecko:ethereum"
PRICE_TTL = 300
L1_FEE_USD = 0.01
SIM_GAS = 9_000_000       # 試算 1 回のガス上限（無いと中継に断られる。中継の上限は 1,000 万）
SIM_BATCH = 12            # 1 回の eth_call で順に試す借り手の数（相手の取引は 1 件 約 39 万ガス。清算だけなら 20 万前後）
SWAP_GAS = 150_000        # 換金 1 段の分として見積もりに足すガス
FLASH_GAS = 80_000        # 貸す通貨を用立てる分として足すガス
GAS_FALLBACK = 250_000    # 清算だけのガスが見積もれないときの値（相手の取引は全部で 389,513・387,545）

DRY_RECV = "0x00000000000000000000000000000000000fb5a9"    # 仮の呼び手（eth_call の中だけ。override でコードと残高を置く）
ZERO = "0x" + "0" * 40
BIG = 2 ** 120
MAXU = 2 ** 256 - 1
SLOTS = tuple(range(0, 12)) + (51,)   # 残高の mapping の slot の候補（DAI は 2、USDC は 9、Arbitrum の橋渡しの通貨は 51。置けなければ fund_override_failed に出る）

INFO_TTL = 6 * 3600
LOG_CHUNK = 10000
MIN_CHUNK = 100
LOG_LAG = 2
FWD_CHUNKS = 4
BACK_CHUNKS = 8
FWD_START = 20000
BACK_MAX = 450_000_000    # さかのぼる上限（プールが作られた時期は未確認。全部読むのに数日かかる）
MAX_USERS = 3000
CHECK_PER_STEP = 900
MC_CHUNK = 150
MAX_SIM_USERS = 48        # 1 回に liquidate を試す借り手の数（多いときは順番に回す。前の回に通った借り手は毎回）
MAX_CANDIDATES = 6
MIN_DEBT_USD = 0.5
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
SKIP_NEAR_SEC = 120       # 損が小さい（値段が少し動けば得になる）借り手はすぐ読み直す

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_BORROW = "0x" + kec(b"Borrow(address,uint256)").hex()
T_LIQUIDATE = "0x" + kec(b"Liquidate(address,address,uint256,uint256)").hex()   # 0xf3fa0eae…（実際のログ 2 本と一致）
S_LIQUIDATE = sel("liquidate(address,uint256)")
S_LOAN = sel("LOAN_TOKEN()")
S_COLL = sel("COLLATERAL_TOKEN()")
S_DEBT_SHARES = sel("debtSharesBalanceOf(address)")
S_COLL_BAL = sel("collateralBalanceOf(address)")
S_APPROVE = sel("approve(address,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
S_GET_POOL = sel("getPool(address,address,uint24)")
S_UNI_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
S_TRANSFER = sel("transfer(address,uint256)")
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
        return "provider_window"      # 提供元が古いブロックの logs を出さない（単位の誤りではないので errors に数えない）
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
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
    return d[:10] if len(d) >= 10 else "revert_no_data"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- 試算する取引 ----------

def receiver_code():
    """仮の呼び手に置く実行コード（手で組んだ EVM の命令列。借り手によらず同じ）。
    呼び出しのデータ ＝ プール・借り手・貸す通貨・担保 の 4 語（関数番号なし）。順に：
      貸す通貨.approve(プール, 最大) → プール.liquidate(借り手, 最大)（失敗したらプールの理由をそのまま付けて取り消す）
      → 貸す通貨.balanceOf(自分) と 担保.balanceOf(自分) の 2 語を返す。"""
    head = lambda s: b"\x63" + s + bytes.fromhex("60e01b600052")     # noqa: E731  mem[0:32] = selector << 224
    arg = lambda off: bytes([0x60, off, 0x35, 0x60, 0x04, 0x52])     # noqa: E731  mem[4:36] = calldata[off:off+32]
    put_max = bytes.fromhex("6000196024" + "52")                     # mem[36:68] = 2^256-1
    # CALL(gas, calldata[off] の宛先, 0, 0, 0x44, 0, 0)
    do_call = lambda off: bytes([0x60, 0, 0x60, 0, 0x60, 0x44, 0x60, 0, 0x60, 0, 0x60, off, 0x35, 0x5a, 0xf1])   # noqa: E731
    # STATICCALL(gas, calldata[off] の宛先, 0, 0x24, ret, 0x20)
    bal = lambda off, ret: bytes([0x60, 0x20, 0x60, ret, 0x60, 0x24, 0x60, 0, 0x60, off, 0x35, 0x5a, 0xfa, 0x50])   # noqa: E731
    a = head(S_APPROVE) + arg(0x00) + put_max + do_call(0x40) + b"\x50"
    b = head(S_LIQUIDATE) + arg(0x20) + do_call(0x00) + b"\x15"
    c = head(S_BALANCE) + bytes([0x30, 0x60, 0x04, 0x52]) + bal(0x40, 0x80) + bal(0x60, 0xa0) + bytes([0x60, 0x40, 0x60, 0x80, 0xf3])
    dest = len(a) + len(b) + 4 + len(c)
    return a + b + b"\x61" + dest.to_bytes(2, "big") + b"\x57" + c + bytes.fromhex("5b3d60006000" + "3e3d6000fd")


def funds_override(tokens):
    """仮の呼び手に貸す通貨の残高を置く stateDiff（mapping の slot を一通り）。"""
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


def sim_override(tokens):
    ov = funds_override(tokens)
    ov[DRY_RECV] = {"code": "0x" + receiver_code().hex()}
    return ov


def sim_data(pool, user, p):
    return encode(["address", "address", "address", "address"], [pool, user, p["loan"], p["coll"]])


def simulate_batch(pools, pairs):
    """本物のプールの liquidate(借り手, 最大) を、仮の呼び手から順に eth_call（Multicall3 経由・1 回）。
    → [(通ったか, 返す額, 受け取る担保, 理由)]（pairs と同じ順）。額は残高の差（順に呼ぶので通貨ごとに前の残高を覚える）。
    担保と貸す通貨が同じプールは数えない（差が混ざる）。"""
    tokens = sorted({pools[p]["loan"] for p, _ in pairs})
    res = multicall([(DRY_RECV, sim_data(p, u, pools[p])) for p, u in pairs], override=sim_override(tokens), gas=SIM_GAS)
    bal, out = {t: BIG for t in tokens}, []       # 残高を置いた通貨は BIG から始まる（別のプールの担保がそれと同じでも差が合う）
    for (p, _u), (ok, ret) in zip(pairs, res):
        loan, coll = pools[p]["loan"], pools[p]["coll"]
        if not ok or len(ret) < 64:
            out.append((False, 0, 0, revert_name(ret)))
            continue
        l_now, c_now = word_int(ret, 0), word_int(ret, 1)
        repay = bal[loan] - l_now
        got = c_now - bal.get(coll, 0)
        bal[loan], bal[coll] = l_now, c_now
        if repay <= 0 or got <= 0 or loan == coll:
            out.append((False, 0, 0, "no_transfer"))
            continue
        out.append((True, repay, got, ""))
    return out


def atomic_code(pool, user, loan, coll, uni, amount_in, min_profit):
    """元手なしの 1 取引の形（相手と同じ：換金のプールから貸す通貨を先に受け取り、清算で得た担保で払う）の、仮の呼び手に置くコード。
    外から呼ばれたとき：uni.swap(自分, 向き, amount_in（担保を入れる量）, 限度なし, 空) → 貸す通貨の自分の残高が min_profit 未満なら取り消す → 残高を返す。
    uni から呼び戻されたとき（スワップの途中。貸す通貨はもう届いている）：貸す通貨.approve(プール, 最大) → プール.liquidate(借り手, 最大)
      → 担保.transfer(uni, amount_in)。どれかが失敗したら理由を付けて取り消す。"""
    a20 = lambda a: bytes.fromhex(a[2:].rjust(40, "0"))                         # noqa: E731
    head = lambda s: b"\x63" + s + bytes.fromhex("60e01b600052")                # noqa: E731
    put = lambda a, off: b"\x73" + a20(a) + bytes([0x60, off, 0x52])            # noqa: E731
    put_int = lambda v, off: b"\x7f" + v.to_bytes(32, "big") + bytes([0x60, off, 0x52])   # noqa: E731
    put_max = lambda off: bytes([0x60, 0x00, 0x19, 0x60, off, 0x52])            # noqa: E731
    do_call = lambda to, size: bytes([0x60, 0, 0x60, 0, 0x60, size, 0x60, 0, 0x60, 0, 0x73]) + a20(to) + b"\x5a\xf1"   # noqa: E731
    zero_for_one = int(coll.lower(), 16) < int(loan.lower(), 16)
    prog = [
        b"\x33\x73" + a20(uni) + b"\x14", ("jumpi", "cb"),
        head(S_UNI_SWAP) + put(DRY_RECV, 0x04) + put_int(1 if zero_for_one else 0, 0x24) + put_int(amount_in, 0x44)
        + put_int(MIN_SQRT if zero_for_one else MAX_SQRT, 0x64) + put_int(0xa0, 0x84) + put_int(0, 0xa4) + do_call(uni, 0xc4) + b"\x15",
        ("jumpi", "bubble"),
        head(S_BALANCE) + put(DRY_RECV, 0x04) + bytes([0x60, 0x20, 0x60, 0, 0x60, 0x24, 0x60, 0, 0x73]) + a20(loan) + b"\x5a\xfa\x50"
        + b"\x7f" + min_profit.to_bytes(32, "big") + bytes([0x60, 0, 0x51, 0x10]), ("jumpi", "short"),
        bytes([0x60, 0x20, 0x60, 0, 0xf3]),
        ("label", "cb"),
        head(S_APPROVE) + put(pool, 0x04) + put_max(0x24) + do_call(loan, 0x44) + b"\x50"
        + head(S_LIQUIDATE) + put(user, 0x04) + put_max(0x24) + do_call(pool, 0x44) + b"\x15", ("jumpi", "bubble"),
        head(S_TRANSFER) + put(uni, 0x04) + put_int(amount_in, 0x24) + do_call(coll, 0x44) + b"\x15", ("jumpi", "bubble"),
        b"\x00",
        ("label", "bubble"), bytes.fromhex("3d600060003e3d6000fd"),
        ("label", "short"), bytes.fromhex("60006000fd"),
    ]
    size = lambda it: len(it) if isinstance(it, bytes) else (4 if it[0] == "jumpi" else 1)   # noqa: E731
    labels, off = {}, 0
    for it in prog:
        if not isinstance(it, bytes) and it[0] == "label":
            labels[it[1]] = off
        off += size(it)
    return b"".join(it if isinstance(it, bytes) else (b"\x61" + labels[it[1]].to_bytes(2, "big") + b"\x57" if it[0] == "jumpi" else b"\x5b")
                    for it in prog)


def uni_pool(state, coll, loan, fee):
    """換金のプール（Uniswap v3 の工場の getPool）。無ければ ""。結果は覚えておく。"""
    memo = state.setdefault("uni_pools", {})
    key = "%s|%s|%d" % (coll, loan, fee)
    if key not in memo:
        ret = call(V3_FACTORY, S_GET_POOL + encode(["address", "address", "uint24"], [coll, loan, fee]))
        memo[key] = word_addr(ret) if len(ret) >= 32 and word_addr(ret) != ZERO else ""
    return memo[key]


def atomic_tx(pool, user, p, uni, amount_in, min_profit):
    return ({"from": SIM_FROM, "to": DRY_RECV, "data": "0x"},
            {DRY_RECV: {"code": "0x" + atomic_code(pool, user, p["loan"], p["coll"], uni, amount_in, min_profit).hex()}})


def simulate_atomic(pool, user, p, uni, amount_in, min_profit):
    """元手なしの 1 取引の形を 1 回の eth_call で通す（残高は置かない。置くのはコードだけ）。→ 残る貸す通貨の量。通らなければ RpcError。"""
    tx, ov = atomic_tx(pool, user, p, uni, amount_in, min_profit)
    return word_int(bytes.fromhex(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", ov])[2:]))


def gas_atomic(pool, user, p, uni, amount_in, fallback):
    tx, ov = atomic_tx(pool, user, p, uni, amount_in, 1)
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", ov]), 16), "estimate_atomic"
    except Exception:  # noqa: BLE001
        return fallback, "estimate_parts"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_swap", revert_name(d)
    return rpc_kind(e), "rpc"


def gas_of(pool, user, p, hops):
    """清算だけの見積もり（仮の呼び手の形）＋ 換金と用立ての分。見積もれなければ決めた値。"""
    tx = {"from": ZERO[:-1] + "1", "to": DRY_RECV, "data": "0x" + sim_data(pool, user, p).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", sim_override([p["loan"]])]), 16) + SWAP_GAS * hops + FLASH_GAS, "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK + SWAP_GAS * hops + FLASH_GAS, "fallback"


def quote_single(token_in, token_out, amount):
    """Uniswap v3 の QuoterV2 の見積もり（手数料の段ごと）。→ (最良の受け取り, 手数料) か (0, 0)。"""
    best = (0, 0)
    for fee in V3_FEES:
        try:
            ret = call(QUOTER_V2, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(token_in, token_out, amount, fee, 0)]),
                       gas=3_000_000)
        except RpcError:
            continue
        if len(ret) >= 32 and word_int(ret) > best[0]:
            best = (word_int(ret), fee)
    return best


def sell_quote(coll, loan, amount):
    """担保 → 貸す通貨の見積もり。直、無ければ WETH か USDC 経由の 2 段。→ (受け取り, 道の説明, 段の数)"""
    out, fee = quote_single(coll, loan, amount)
    best = (out, "v3:%d" % fee, 1) if out else (0, "no_pool", 0)
    for mid, tag in ((WETH, "weth"), (USDC, "usdc")):
        if mid in (coll, loan):
            continue
        m, f1 = quote_single(coll, mid, amount)
        if m:
            out2, f2 = quote_single(mid, loan, m)
            if out2 > best[0]:
                best = (out2, "v3:%d>%s>v3:%d" % (f1, tag, f2), 2)
    return best


def token_usd(token, eth_usd):
    """貸す通貨 1 個のドル（ガス代と比べるためだけ）。ステーブルは 1、WETH は ETH の価格。それ以外は数えない（0）。"""
    t = token.lower()
    if t in STABLES:
        return 1.0
    if t == WETH:
        return float(eth_usd)
    return 0.0


def net_usd(profit, decimals, px, gas, gas_price_wei, eth_usd):
    """(利益のドル, ガス代のドル, 純益)。利益は貸す通貨の量。"""
    p = profit / 10 ** decimals * px
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return p, cost, p - cost


def min_profit_for(profit, cost_usd, px, decimals):
    """取り消しの下限（貸す通貨の量）：試算の利益の 98% と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。0 にはしない。"""
    gas_units = int(cost_usd * 1.5 / px * 10 ** decimals) if px > 0 else 0
    return max(1, min(profit, max(profit * 98 // 100, gas_units)))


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


# ---------- プール・借り手 ----------

def pool_info(state, now):
    """プール → {loan, coll, loan_dec, coll_dec}。6 時間おきに読み直す。読めないプールは外す。1 つも読めなければ {}。"""
    c = state.get("pools")
    if c and c.get("info") and now - c["t"] < INFO_TTL:
        return c["info"]
    pools = [p.lower() for p in SEED_POOLS]
    try:
        r1 = multicall([c2 for p in pools for c2 in ((p, S_LOAN), (p, S_COLL))])
    except Exception:  # noqa: BLE001
        return (c or {}).get("info") or {}
    found = {}
    for i, p in enumerate(pools):
        (ok1, a), (ok2, b) = r1[2 * i], r1[2 * i + 1]
        if ok1 and ok2 and len(a) >= 32 and len(b) >= 32 and word_addr(a) != ZERO and word_addr(b) != ZERO:
            found[p] = {"loan": word_addr(a), "coll": word_addr(b)}
    if found:
        r2 = multicall([c2 for p in found for c2 in ((found[p]["loan"], S_DECIMALS), (found[p]["coll"], S_DECIMALS))])
        for i, p in enumerate(list(found)):
            (ok1, a), (ok2, b) = r2[2 * i], r2[2 * i + 1]
            if not (ok1 and ok2 and len(a) >= 32 and len(b) >= 32) or word_int(a) > 36 or word_int(b) > 36:
                found.pop(p)
                continue
            found[p].update({"loan_dec": word_int(a), "coll_dec": word_int(b)})
    state["pools"] = {"t": now, "info": found}
    return found


def get_logs(pools, frm, to):
    return rpc("eth_getLogs", [{"address": sorted(pools), "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQUIDATE]]}], 30) or []


def parse_logs(logs, pools):
    """→ (借り手 [(key, block)], 清算 [{block, tx, pool, user, key, caller, amount, collateral}])。key は「プール|借り手」。"""
    users, liqs = [], []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        pool = (lg.get("address") or "").lower()
        if pool not in pools or len(t) < 2:
            continue
        blk = int(lg["blockNumber"], 16)
        key = pool + "|0x" + t[1][-40:].lower()
        if t[0] == T_BORROW:
            users.append((key, blk))
        elif t[0] == T_LIQUIDATE and len(t) >= 3 and len(d) >= 64:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "pool": pool, "user": key.split("|")[1], "key": key,
                         "caller": "0x" + t[2][-40:].lower(), "amount": word_int(d, 0), "collateral": word_int(d, 1)})
    return users, liqs


def absorb(state, users, liqs):
    known = state.setdefault("users", {})
    for key, blk in users:
        known[key] = max(known.get(key, 0), blk)
    for lq in liqs:
        known.setdefault(lq["key"], lq["block"])
    return liqs


def scan(state, pools, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("users", {})
    for p, u in SEED_USERS:
        if p in pools:
            known.setdefault(p + "|" + u.lower(), 0)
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
            fresh += absorb(state, *parse_logs(get_logs(pools, frm, to), pools))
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
            old = absorb(state, *parse_logs(get_logs(pools, frm, to), pools))
            state["old_liqs"] = state.get("old_liqs", 0) + len({lq["tx"] for lq in old})
            tops = state.setdefault("top_liquidators", {})
            for lq in old:
                tops[lq["caller"]] = tops.get(lq["caller"], 0) + 1
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        state["back"] = frm
    if not shrunk and chunk < LOG_CHUNK:
        state["chunk"] = min(LOG_CHUNK, chunk * 2)     # 断られなかった回は幅を倍に戻す（中継は提供元を回す）
    if len(known) > MAX_USERS:
        state["users"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_USERS])
    return fresh


def debtors(state, pools):
    """借金と担保が残っている借り手 [(プール, 借り手)]。多いときは CHECK_PER_STEP 人ずつ順番に回す。→ (一覧, 読んだ数)"""
    keys = sorted(k for k in state.get("users", {}) if k.split("|")[0] in pools)
    if len(keys) > CHECK_PER_STEP:
        start = state.get("cursor", 0) % len(keys)
        window = (keys + keys)[start:start + CHECK_PER_STEP]
        state["cursor"] = (start + CHECK_PER_STEP) % len(keys)
        keys = list(dict.fromkeys([k for k in state.get("hot", []) if k in state["users"]] + window))
    pairs = [tuple(k.split("|")) for k in keys]
    res = multicall([c for p, u in pairs for c in ((p, S_DEBT_SHARES + addr_word(u)), (p, S_COLL_BAL + addr_word(u)))]) if pairs else []
    out = []
    for i, pu in enumerate(pairs):
        (ok1, a), (ok2, b) = res[2 * i], res[2 * i + 1]
        if ok1 and ok2 and len(a) >= 32 and len(b) >= 32 and word_int(a) > 0 and word_int(b) > 0:
            out.append(pu)
    return out, len(pairs)


def liquidatable(state, pools, debt_pairs, res):
    """いま liquidate が通る借り手 {key: (返す額, 受け取る担保)}。前の回に通った借り手を先に、残りは順番に回す。"""
    hot = set(state.get("hot", []))
    ready = [pu for pu in debt_pairs if funded(state, pools[pu[0]]["loan"])]
    res["fund_override_failed"] = len(debt_pairs) - len(ready)
    first = [pu for pu in ready if "|".join(pu) in hot]
    rest = [pu for pu in ready if "|".join(pu) not in hot]
    start = state.get("sim_cursor", 0) % len(rest) if rest else 0
    rest = (rest + rest)[start:start + min(len(rest), max(0, MAX_SIM_USERS - len(first)))]
    state["sim_cursor"] = start + len(rest)
    todo, ok_map, reasons = first + rest, {}, {}
    for i in range(0, len(todo), SIM_BATCH):
        part = todo[i:i + SIM_BATCH]
        try:
            outs = simulate_batch(pools, part)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "sim_batch:" + str(e)[:120])
            continue
        for pu, (ok, repay, got, why) in zip(part, outs):
            if ok:
                ok_map["|".join(pu)] = (repay, got)
            else:
                reasons[why] = reasons.get(why, 0) + 1
    state["hot"] = list(ok_map)[:200]
    res["not_liquidatable"] = reasons
    return ok_map, len(todo)


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race、
    借り手を知らなかった → unknown。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    tops = state.setdefault("top_liquidators", {})
    seen = set()
    for lq in fresh:
        key = (lq["tx"], lq["key"])
        if key in seen:
            continue
        seen.add(key)
        tops[lq["caller"]] = tops.get(lq["caller"], 0) + 1
        ep = eps.get(lq["key"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["key"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["key"], None)
        elif lq["key"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race, len(seen)


def evaluate(state, p, pool, user, repay, got, eth_usd, gas_price, res):
    """清算できる借り手 1 人の損得。→ (候補の記録, 純益 か None, 次に読むまでの秒)"""
    c = {"pool": pool, "user": user, "loan": p["loan"], "coll": p["coll"], "repay": str(repay), "received": str(got)}
    px = token_usd(p["loan"], eth_usd)
    if px <= 0 or eth_usd <= 0:
        fail(res, "price_unreliable", "貸す通貨が USDT・USDC・USDC.e・DAI・WETH でない、または ETH の価格が取れない：" + p["loan"])
        return dict(c, result="price_unreliable"), None, SKIP_FAIL_SEC
    debt_usd = repay / 10 ** p["loan_dec"] * px
    c["debt_usd"] = round(debt_usd, 6)
    if debt_usd < MIN_DEBT_USD:
        fail(res, "dust_skipped")
        return dict(c, result="dust"), None, SKIP_DUST_SEC
    res["opportunities"] += 1
    out, path, hops = sell_quote(p["coll"], p["loan"], got)
    if out <= 0:
        fail(res, "collateral_illiquid")      # 売れない担保は利益に数えない（手元に残る形は本番にしない）
        return dict(c, result="no_pool"), None, SKIP_FAIL_SEC
    profit = out - repay
    gas, gas_src = gas_of(pool, user, p, hops)
    p_usd, cost, net = net_usd(profit, p["loan_dec"], px, gas, gas_price, eth_usd)
    c.update({"result": "sim_ok", "path": path, "sell_out": str(out), "profit": str(profit), "profit_usd": round(p_usd, 6),
              "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
    if net <= 0:
        fail(res, "sim_negative")
        return dict(c, result="sim_negative"), None, SKIP_NEAR_SEC if net > -max(0.5, debt_usd * 0.02) else SKIP_FAIL_SEC
    # 仕上げ：相手と同じ「元手なしの 1 取引」（換金のプールから先に受け取る → 清算 → 担保で払う → 残りが下限未満なら取り消す）を 1 回の eth_call で通す
    if hops != 1:
        fail(res, "sim_revert_route", "換金が 2 段（%s）：1 つのプールの先渡しでは閉じないので数えない" % path)
        return dict(c, result="quote_only_2hop"), None, SKIP_FAIL_SEC
    uni = uni_pool(state, p["coll"], p["loan"], int(path.split(":")[1]))
    if not uni:
        fail(res, "sim_revert_route")
        return dict(c, result="no_flash_pool"), None, SKIP_FAIL_SEC
    gas, gas_src = gas_atomic(pool, user, p, uni, got, gas)
    p_usd, cost, net = net_usd(profit, p["loan_dec"], px, gas, gas_price, eth_usd)
    floor = min_profit_for(profit, cost, px, p["loan_dec"])
    c.update({"flash_pool": uni, "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "min_profit": str(floor)})
    try:
        left = simulate_atomic(pool, user, p, uni, got, floor)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        fail(res, kind, None if kind.startswith("sim_") else "atomic:" + str(e)[:120])
        return dict(c, result="atomic_revert:" + name), None, SKIP_NEAR_SEC
    p_usd, cost, net = net_usd(left, p["loan_dec"], px, gas, gas_price, eth_usd)
    c.update({"result": "atomic_ok", "profit": str(left), "profit_usd": round(p_usd, 6), "net_usd": round(net, 6)})
    if net <= 0:
        fail(res, "sim_negative")
        return c, None, SKIP_NEAR_SEC
    return c, net, 0


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    pools = pool_info(state, t0)
    res["shape_verdict"] = ("ok：プール %d／%d" % (len(pools), len(SEED_POOLS))) if pools else \
        "プールが読めない（LOAN_TOKEN()・COLLATERAL_TOKEN() が合わない）"
    if not pools:
        fail(res, "market_config_bad", res["shape_verdict"])
        res["errors"] += 1
        return
    known_before = set(state.get("users", {}))
    fresh = scan(state, pools, head, res)
    race, third = judge_races(state, fresh, known_before, res)
    debt_pairs, watched = debtors(state, pools)
    deadline = max(t0 + STEP_BUDGET_SEC, time.time() + 14)      # 試算の持ち時間は読み終わってから数える
    ok_map, simmed = liquidatable(state, pools, debt_pairs, res) if debt_pairs else ({}, 0)
    eps = state.setdefault("episodes", {})
    for k in [k for k in eps if k not in ok_map]:
        eps.pop(k)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    eth_usd, gas_price = 0.0, 0
    if ok_map:
        eth_usd = eth_price(state, t0)
        gas_price = int(rpc("eth_gasPrice", []), 16)
    skip = {k: v for k, v in state.get("skip", {}).items() if v > t0 and k in ok_map}
    state["skip"] = skip
    todo = [k for k in ok_map if k not in skip][:MAX_CANDIDATES]
    cands, positive_now = [], 0
    for key in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        pool, user = key.split("|")
        try:
            c, net, wait = evaluate(state, pools[pool], pool, user, ok_map[key][0], ok_map[key][1], eth_usd, gas_price, res)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "evaluate:" + str(e)[:120])
            continue
        c["block"] = head
        cands.append(c)
        if net is None:
            skip[key] = t0 + wait
            continue
        positive_now += 1
        if key not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[key] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    tops = sorted(state.get("top_liquidators", {}).items(), key=lambda kv: -kv[1])[:5]
    res.update({
        "head": head, "pools": {p[:10]: v["loan"][:10] + "/" + v["coll"][:10] for p, v in pools.items()},
        "users": len(state.get("users", {})), "checked_users": watched, "debtors": len(debt_pairs), "simulated": simmed,
        "liquidatable": len(ok_map), "skipped_users": len(ok_map) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": third, "old_liqs_seen": state.get("old_liqs", 0), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:], "top_liquidators": tops, "earner_seen": sum(1 for a, _ in tops if a in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps), "candidates": cands[:5],
        "sim_kind": "本物のプールの liquidate(借り手, 最大) を仮の呼び手から eth_call（残高の差）＋ QuoterV2 の見積もりのあと、元手なしの 1 取引の形を 1 回の eth_call で通す",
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
