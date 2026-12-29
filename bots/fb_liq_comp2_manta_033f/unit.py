"""fb_liq_comp2_manta_033f：Manta Pacific の Compound v2 型の市場 sbSTONE（cToken 0x033f5e084a627cc420980ed9b1476c84a92fc5d4、
Comptroller 0x9f53cd350c3ac49ce6ce673abff647e5fe79a3cc）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。
**paper のみ（live/ は付けていない）。est_net_usd は「誰にも先を越されなければ」の額で、勝率は入っていない。**

作り手：builder-fable（Claude Fable 5.2、2026-12-24）。実資金なし・送信なし・鍵なし。
まねた相手：清算者の契約 0xab1ee4eccca4983f910124c91b29c4d4a26e5180（送り主 0x6678235f0b40631364dbba76d6b1d7b788dd20f7、関数 0xebf6e91d）。
証拠の取引 0xa98f3f6d5bf005787785ba25ff07a8a15da2a5ada9b9a5419681e99bd31e3ff1（ブロック 10381799、12-24 に公開 RPC で受領書を読んだ）：
  STONE/WETH の集中流動性プール 0x366b51393de6af97b28650148c764113ee9c2fbf（手数料 0.01%）の flash で 0.202 STONE →
  sbSTONE.liquidateBorrow(借り手 0xf5a1970a15b8f59f298465f97bd319b825a81a77, 0.202 STONE, 担保も sbSTONE) → 受け取った sbSTONE を redeem（0.21225 STONE）→
  flash を返す（0.2020202）。手元に +0.010232 STONE（うち 0.000201 は前から持っていた sbSTONE の分）。ガス代 0.00536 ETH（12.12 gwei。基本料 0.00016 gwei の約 7 万倍）。
過去のブロックでの再現（下の RUNTIME を state override で仮に置いた eth_call、ブロック 10381798 の状態・時刻だけ 1 ブロック先）：
  +0.010031320 STONE（相手の 0.010232485 − 前から持っていた 0.000201164 = 0.010031321 と一致）。時刻を進めないと sbSTONE が LiquidateComptrollerRejection(3)（まだ健全）で取り消す。
分かったこと（12-24、eth_call）：
  - 担保も借入も同じ STONE。値段が動いても割れない。割れるのは利息のせい：借入の利息が年 約 1,500%（borrowRatePerBlock 4.756e-7 は 1 秒あたり）、
    reserveFactor 0.9 なので、借りている人の余裕は時間に比例して減る（上の借り手は 10 秒ごとに 0.0017 ドル）。割れる時刻は前もって計算できる。
  - 相手は割れる最初のブロック（10381799）の 2 番目の取引で取った（1 つ前のブロックの終わりでは、利息を足しても余裕 +0.00086 ドル）。
    見えてからの時間は 0 秒。順番は優先手数料で買っている（粗利の約半分）。速さの勝負ではなく、手数料の入札の勝負。
  - 24 時間の 21 件のうち 20 件は塵（返済 5e-9〜8e-6 STONE、別の清算者 0x928dff78… が 1 取引に 3〜11 人まとめて、残り 約 0.0001 ドル）。
  - getAccountLiquidity は利息を足す前の値を返す。この単位は 1 回の eth_call の中で先に accrueInterest を呼んでから読む（Multicall3）。

やること（1 回 = 30 秒ごと）：
  1. closeFactor・報奨・値段（Comptroller の oracle）・ガスの値段を読む。
  2. Borrow・RepayBorrow・LiquidateBorrow のログで借り手を足す（新しい側と古い側の両方へ少しずつ）。
  3. 借り手の余裕を「利息を足した後」で読む。前の回との差から、割れるまでの秒数（eta_sec）を出す。
  4. 割れた人・次のブロックで割れる人に、CompFlashLiquidator.liquidate(プール, sbSTONE, sbSTONE, 借り手, 返済額, [], 0) を eth_call で試算する
     （flash → liquidateBorrow → redeem → 返す。次のブロックで割れる人は、時刻を 1 ブロック進めた試算。中継が時刻の上書きを通さなければ今の時刻だけ）。
     割れるまで 45 秒以内の人がいる回は、その人だけ 3 秒おきに試算し直す。
  5. ガス後プラスなら sim_positive_step（同じ借り手の同じ機会は 1 回だけ数える）。
  6. 他人の清算のログと見比べる：こちらがガス後プラスと見た 2 ブロック以上後に取られた = won_race、次のブロックで取られた = unknown（同じブロック。順番は入札しだい）、
     見る前に取られた・赤字の試算しか無かった = lost_race（12-27。前は赤字の試算だけでも won_race に数えた）。勝者のガスの値段（gwei）を last_winner に残す。塵（返済 1 ドル未満）は数えない。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300           # 12-25 live-ops：30 → 300。2,674 回で機会 0、1 回 約 21 秒で paper の 12 本の枠を使っていた。戻すときは 30（notes/2026-12-25-server-congestion.md）
ENABLED = True
NAME = "fb_liq_comp2_manta_033f"
CHAIN = "manta"
RELAY = "http://127.0.0.1:8545/paper/manta"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"      # 12-24 eth_getCode で確かめた（3,808 バイト）

CTOKEN = "0x033f5e084a627cc420980ed9b1476c84a92fc5d4"          # sbSTONE（symbol() で確かめた。underlying() = STONE、18 桁）
COMPTROLLER = "0x9f53cd350c3ac49ce6ce673abff647e5fe79a3cc"     # sbSTONE.comptroller()。closeFactor 0.5、報奨 1.08、担保率 0.7、取り分 2.8%
STONE = "0xec901da9c68e90798bbbb74c11406a32a70652c3"
FLASH_POOL = "0x366b51393de6af97b28650148c764113ee9c2fbf"      # token0 = WETH 0x0dc808ad…、token1 = STONE、fee() = 100
EARNERS = ("0xab1ee4eccca4983f910124c91b29c4d4a26e5180", "0x928dff78de3464f0ca7bf0e54ddec4afac43fba7")
EVIDENCE_TX = "0xa98f3f6d5bf005787785ba25ff07a8a15da2a5ada9b9a5419681e99bd31e3ff1"
SEED_BORROWERS = ("0xf5a1970a15b8f59f298465f97bd319b825a81a77",)

SIM_GAS = 3_000_000          # 試算のガス上限（無いと中継に断られる）
GAS_FALLBACK = 442_111       # 相手の受領書のガスの量
EARNER_BID_WEI = 12_124_500_804   # 相手が払ったガスの値段（12.12 gwei）。同じ値段を払ったときの純益も出す
L1_FEE_USD = 0.01            # L1 に載せる分（未確認の置き値。受領書の要約では 0 だった）
BLOCK_SEC = 10               # Manta の 1 ブロック（10381734 → 10381735 が 10 秒）
DRY_ADDR = "0x00000000000000000000000000000000000fb4a3"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 600
LOG_CHUNK = 20_000           # 1 回の eth_getLogs の幅（公開ノードの上限は 10 万。断られたら半分にする）
MIN_CHUNK = 500
LOG_LAG = 1
FWD_START = 20_000
FWD_CHUNKS = 3
BACK_CHUNKS = 4
HEAVY_BUDGET_SEC = 6
MAX_BORROWERS = 20_000
MC_CHUNK = 12                # 1 回の eth_call で読む人数。12-24：30 人を 1 回で読むと 3,000,000 ガスを超えて断られた（28 回中 26 回）。
                             # eth_estimateGas は 0 人 86,196・1 人 164,909・3 人 243,967・7 人 511,508（1 人 約 4〜8 万）＝ 12 人で約 100 万
SWEEP_N = 300                # 1 回に順に読む人数
HOT_LIQ_USD = 50.0           # 余裕がこれより小さい人は毎回読む
HOT_N = 200
MIN_REPAY_USD = 1.0          # これより小さい返済は塵（24 時間の 21 件のうち 20 件）
MAX_CANDIDATES = 4
POLL_ETA_SEC = 45            # 割れるまでこの秒数以内の人がいれば、回の中で読み直す
POLL_GAP_SEC = 3.0
STEP_BUDGET_SEC = 22
REPAY_SHAVE = 0.9995         # 上限ぎりぎりは利息の端数で断られるので少し引く（相手は 0.202 ÷ 0.20207）
OPEN_TTL_SEC = 3600
GONE_WAIT_SEC = 90

NOT_YET = "LiquidateComptrollerRejection(3)"

SESSION = requests.Session()


def nap(sec):
    time.sleep(sec)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


# 12-24 に実際のログで確かめた形：LiquidateBorrow・RepayBorrow は indexed なし（data から読む）。
# Borrow は直近 3 万ブロックに 1 件も無く、形は未確認（indexed なしを本線、topics[1] に借り手がある形も読む）。
T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_REPAY = "0x" + kec(b"RepayBorrow(address,address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(address,address,address,address,uint256," + HOP + ",uint256)")
S_AGG3 = sel("aggregate3((address,bool,bytes)[])")
S_ACCRUE = sel("accrueInterest()")
S_LIQUIDITY = sel("getAccountLiquidity(address)")
S_SNAPSHOT = sel("getAccountSnapshot(address)")
S_PRICE = sel("getUnderlyingPrice(address)")

REVERT_KIND = {
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
    "0x" + sel("BadMarket()").hex(): ("sim_revert_protocol", "BadMarket"),
    "0x" + sel("LiquidateFailed(uint256)").hex(): ("sim_revert_protocol", "LiquidateFailed"),
    # sbSTONE 自身の取り消し（契約を素通りして返る）。3 = まだ健全（12-24 の再現で実際に返った 0x1429a2f2…03）
    "0x" + sel("LiquidateComptrollerRejection(uint256)").hex(): ("sim_revert_protocol", "LiquidateComptrollerRejection"),
    "0x" + sel("RedeemFailed(uint256)").hex(): ("sim_revert_protocol", "RedeemFailed"),        # 市場の手元の STONE が足りない
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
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


def rpc(method, params, timeout=20):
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


def call(to, data, frm=None, override=None, block_override=None):
    tx = {"to": to, "data": "0x" + bytes(data).hex(), "gas": hex(SIM_GAS)}
    if frm:
        tx["from"] = frm
    extra = [override or {}, block_override] if block_override else ([override] if override else [])
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + extra)[2:])


def addr_word(a):
    return encode(["address"], [a])


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        k, name = REVERT_KIND[d[:10]]
        if name in ("LiquidateFailed", "LiquidateComptrollerRejection", "RedeemFailed") and len(d) >= 74:
            name += "(%d)" % int(d[10:74], 16)
        return k, name
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner は slot 0、comptroller は slot 1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(COMPTROLLER)}}}


def liq_data(user, amount, min_profit=0):
    """本番で送るのと同じ calldata。担保と借入が同じ STONE なので、売る道（route）は空。"""
    return S_LIQUIDATE + encode(["address", "address", "address", "address", "uint256", HOP, "uint256"],
                                [FLASH_POOL, CTOKEN, CTOKEN, user, amount, [], min_profit])


def usd(amount, price):
    """Comptroller のオラクルの値段（18 桁の通貨は 1e18 = 1 ドル）でドルにする。"""
    return amount * price / 1e36


def max_repay(borrow, c_bal, ex_rate, close, incentive):
    """返せる上限：借金 × closeFactor と、担保で受け取れる分（sbSTONE の残高 × 交換比 ÷ 報奨、端数の余裕 2%）の小さい方。"""
    by_coll = int(c_bal * ex_rate // 10**18 * 10**18 * 0.98 / max(incentive, 1))
    return max(0, min(int(borrow * close * REPAY_SHAVE // 10**18), by_coll))


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def eta_sec(liq_usd, rate_usd_per_sec):
    """割れるまでの秒数（余裕 ÷ 1 秒に減る額）。減っていなければ None。"""
    if rate_usd_per_sec is None or rate_usd_per_sec <= 0:
        return None
    return max(0.0, liq_usd / rate_usd_per_sec)


def race_verdict(seen_block, liq_block):
    """こちらが見たブロックと、取られたブロックを比べる。見た次のブロックは同じブロックの取り合い（順番は入札しだい）。"""
    if seen_block is None or liq_block <= seen_block:
        return "lost_race"
    return "won_race" if liq_block > seen_block + 1 else "unknown"


# ---------- 読む ----------

def load_market(state, now):
    m = state.get("market")
    if m and now - m["at"] < MARKET_TTL:
        return m
    close = word_int(call(COMPTROLLER, sel("closeFactorMantissa()")))
    incentive = word_int(call(COMPTROLLER, sel("liquidationIncentiveMantissa()")))
    oracle = "0x" + call(COMPTROLLER, sel("oracle()"))[12:32].hex()
    price = word_int(call(oracle, S_PRICE + addr_word(CTOKEN)))
    if not (0 < close <= 10**18 and 10**18 < incentive < 2 * 10**18 and price > 0):
        raise RuntimeError("market_config_bad close=%s incentive=%s price=%s" % (close, incentive, price))
    m = {"at": now, "close": close, "incentive": incentive, "price": price, "gas_price": int(rpc("eth_gasPrice", []), 16)}
    state["market"] = m
    return m


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"address": CTOKEN, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_REPAY, T_LIQ]]}])


def parse_log(lg):
    """ログ → (種類, 借り手, 清算者, 返済額)。"""
    t = lg["topics"]
    d = bytes.fromhex(lg["data"][2:])
    a = lambda i: "0x" + d[32 * i + 12:32 * i + 32].hex()  # noqa: E731
    if t[0] == T_LIQ and len(d) >= 160:
        return "liq", a(1), a(0), word_int(d, 2)
    if t[0] == T_REPAY and len(d) >= 96:
        return "repay", a(1), None, 0
    if t[0] == T_BORROW:
        if len(t) > 1:
            return "borrow", "0x" + t[1][-40:], None, 0
        if len(d) >= 32:
            return "borrow", a(0), None, 0
    return None, None, None, 0


def scan(state, head, deadline, res):
    """新しい側（清算の見比べにも使う）と古い側のログを少しずつ読み、借り手を足す。清算のログを返す。"""
    bs = state.setdefault("borrowers", {})
    for s in SEED_BORROWERS:
        bs.setdefault(s, {})
    top = head - LOG_LAG
    if "fwd" not in state:
        state["fwd"] = max(0, top - FWD_START)
        state["back"] = state["fwd"]
    chunk = state.get("chunk", LOG_CHUNK)
    liqs = []

    def read(frm, to):
        nonlocal chunk
        try:
            logs = get_logs(frm, to)
        except RpcError as e:
            if rpc_kind(e) == "rpc_range" or "limit" in str(e).lower():
                chunk = max(MIN_CHUNK, chunk // 2)
                state["chunk"] = chunk
            res["fail_kind"]["log_error"] = res["fail_kind"].get("log_error", 0) + 1
            return False
        for lg in logs:
            kind, user, liquidator, repay = parse_log(lg)
            if not user:
                continue
            if len(bs) < MAX_BORROWERS:
                bs.setdefault(user, {})
            if kind == "liq":
                liqs.append({"user": user, "liquidator": liquidator, "repay": repay, "block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash")})
        return True

    for _ in range(FWD_CHUNKS):
        if state["fwd"] >= top or time.time() > deadline:
            break
        to = min(top, state["fwd"] + chunk)
        if not read(state["fwd"] + 1, to):
            break
        state["fwd"] = to
    fwd_liqs = list(liqs)
    for _ in range(BACK_CHUNKS):
        if state["back"] <= 0 or time.time() > deadline:
            break
        frm = max(0, state["back"] - chunk)
        if not read(frm, state["back"]):
            break
        state["back"] = frm - 1 if frm > 0 else 0
    return fwd_liqs


def read_accounts(users):
    """1 回の eth_call の中で、先に accrueInterest を呼んでから余裕と残高を読む（利息を足した後の値）。
    返す：{借り手: (余裕, 不足, sbSTONE の残高, 借金, 交換比)}。"""
    out = {}
    todo = [users[i:i + MC_CHUNK] for i in range(0, len(users), MC_CHUNK)]
    while todo:
        part = todo.pop(0)
        calls = [(CTOKEN, True, S_ACCRUE)]
        for u_ in part:
            calls.append((COMPTROLLER, True, S_LIQUIDITY + addr_word(u_)))
            calls.append((CTOKEN, True, S_SNAPSHOT + addr_word(u_)))
        try:
            raw = call(MULTICALL3, S_AGG3 + encode(["(address,bool,bytes)[]"], [calls]))
        except RpcError as e:
            if "out of gas" in str(e).lower() and len(part) > 1:      # 市場に多く入っている人が混ざると足りない。半分に割って読み直す
                h = len(part) // 2
                todo[:0] = [part[:h], part[h:]]
                continue
            raise
        rows = decode(["(bool,bytes)[]"], raw)[0]
        for k, u_ in enumerate(part):
            (ok1, r1), (ok2, r2) = rows[1 + 2 * k], rows[2 + 2 * k]
            if not (ok1 and ok2 and len(r1) >= 96 and len(r2) >= 128) or word_int(r1, 0) or word_int(r2, 0):
                continue
            out[u_] = (word_int(r1, 1), word_int(r1, 2), word_int(r2, 1), word_int(r2, 2), word_int(r2, 3))
    return out


def update(state, got, now):
    """読んだ値を借り手の表に入れ、前の回との差から 1 秒に減る額（ドル）を出す。"""
    bs = state["borrowers"]
    for u_, (liq, short, c_bal, borrow, ex) in got.items():
        b = bs.setdefault(u_, {})
        margin = (liq - short) / 1e18
        if "margin" in b and now - b["t"] >= 5:
            b["rate"] = (b["margin"] - margin) / (now - b["t"])
        b.update({"margin": margin, "c_bal": c_bal, "borrow": borrow, "ex": ex, "t": now, "read": 1})


def pick_users(state):
    """毎回読む人（借金があり余裕の小さい人）＋ 順に読む人。"""
    bs = state["borrowers"]
    hot = sorted((u_ for u_, b in bs.items() if b.get("borrow") and b.get("margin", 0) < HOT_LIQ_USD), key=lambda u_: bs[u_]["margin"])[:HOT_N]
    rest = [u_ for u_ in bs if u_ not in set(hot)]
    pos = state.get("sweep", 0) % max(1, len(rest))
    sweep = (rest[pos:] + rest[:pos])[:SWEEP_N]
    state["sweep"] = pos + len(sweep)
    return hot + sweep


def bs_margin(state, user):
    return state["borrowers"].get(user, {}).get("margin", 0)


def simulate(user, amount, ahead_ts=None):
    """本番と同じ取引を eth_call。ahead_ts があれば時刻だけ次のブロックに進める。返す：借りた通貨で数えた利益。"""
    bo = {"time": hex(ahead_ts)} if ahead_ts else None
    return word_int(call(DRY_ADDR, liq_data(user, amount), frm=DRY_OWNER, override=dry_override(), block_override=bo))


def gas_of(user, amount):
    try:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(user, amount).hex(), "gas": hex(SIM_GAS)}
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, n=1):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + n


def judge_races(state, liqs, m, res):
    """他人の清算と見比べる。塵は数えない。"""
    race = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    seen_tx = state.setdefault("liq_seen", {})
    op = state.setdefault("open", {})
    for lq in liqs:
        key = "%s:%s" % (lq["tx"], lq["user"])
        if key in seen_tx:
            continue
        seen_tx[key] = lq["block"]
        if lq["block"] <= state.get("start_block", 0):      # 動き始める前の清算は見比べない
            continue
        if usd(lq["repay"], m["price"]) < MIN_REPAY_USD:
            state["dust_liq_seen"] = state.get("dust_liq_seen", 0) + 1
            continue
        o = op.pop(lq["user"], None)
        v = race_verdict(o.get("pos_block", o["block"]) if o and o["net"] > 0 else None, lq["block"])
        race[v] += 1
        last = {"tx": lq["tx"], "block": lq["block"], "user": lq["user"], "liquidator": lq["liquidator"], "repay": str(lq["repay"]),
                "verdict": v, "earner": lq["liquidator"] in EARNERS}
        try:
            t = rpc("eth_getTransactionByHash", [lq["tx"]])
            last["gas_gwei"] = round(int(t["gasPrice"], 16) / 1e9, 4)
        except Exception:  # noqa: BLE001
            pass
        state["last_winner"] = last
    while len(seen_tx) > 2000:
        seen_tx.pop(next(iter(seen_tx)))
    res["race_cum"] = dict(race)
    res["race"] = {"won": race["won_race"], "lost": race["lost_race"], "unknown": race["unknown"]}


def try_candidates(state, m, head, head_ts, res, now):
    """割れた人・次のブロックで割れる人を試算する。同じ借り手の同じ機会は 1 回だけ数える。"""
    bs, op = state["borrowers"], state.setdefault("open", {})
    cands = []
    for u_, b in bs.items():
        if not b.get("borrow") or "margin" not in b:
            continue
        eta = eta_sec(b["margin"], b.get("rate"))
        if b["margin"] < 0 or (eta is not None and eta <= POLL_ETA_SEC):
            amount = max_repay(b["borrow"], b["c_bal"], b["ex"], m["close"], m["incentive"])
            cands.append((usd(amount, m["price"]) < MIN_REPAY_USD, b["margin"], u_, eta, amount))
    cands.sort()                          # 塵は後ろ（12-27：割れたままの塵が 4 人いると枠が埋まり、次のブロックで割れる本物を試算しなかった）
    out = []
    for _dust, margin, u_, eta, amount in cands[:MAX_CANDIDATES]:
        c = {"user": u_, "margin_usd": round(margin, 6), "eta_sec": None if eta is None else round(eta, 1), "repay": str(amount), "block": head}
        out.append(c)
        if usd(amount, m["price"]) < MIN_REPAY_USD:
            c["result"] = "dust_skipped"
            fail(res, "dust_skipped")
            continue
        profit, ahead = None, False
        for ts in ((None,) if margin < 0 else (head_ts + BLOCK_SEC,)):
            try:
                profit, ahead = simulate(u_, amount, ts), ts is not None
            except RpcError as e:
                kind, name = classify_revert(e)
                c["result"], c["revert"] = kind, name
        if profit is None:
            if c.get("revert") != NOT_YET:      # まだ健全は失敗に数えない
                fail(res, c["result"])
            continue
        if u_ in op and op[u_]["net"] > 0:      # 黒字と数えた機会は、清算されるか消えるまで数え直さない
            op[u_].pop("gone_t", None)
            c["result"] = "already_counted"
            continue
        # 12-27：赤字だった機会は毎回計算し直す（前は 1 回目の赤字で打ち切り、ガス代が下がっても黒字に気づかなかった）。ガスの単価も、600 秒持つ市場の表でなく今の値で決める
        try:
            m["gas_price"] = int(rpc("eth_gasPrice", []), 16)
        except Exception:  # noqa: BLE001
            m["gas_price"] = 0
        if m["gas_price"] <= 0:
            c["result"] = "price_unreliable"
            fail(res, "price_unreliable")
            continue
        gas, gas_src = gas_of(u_, amount) if not ahead else (GAS_FALLBACK, "fallback")
        p_usd = usd(profit, m["price"])
        cost, net = net_usd(p_usd, gas, m["gas_price"], m["price"] / 1e18)     # ETH の値段は STONE の値段で代用（STONE の方が少し高い＝費用は多めに出る）
        _c2, net_bid = net_usd(p_usd, gas, EARNER_BID_WEI, m["price"] / 1e18)
        c.update({"result": "sim_ok", "ahead": ahead, "profit": str(profit), "profit_usd": round(p_usd, 4), "gas": gas, "gas_src": gas_src,
                  "cost_usd": round(cost, 4), "net_usd": round(net, 4), "net_at_earner_bid_usd": round(net_bid, 4)})
        if u_ not in op:
            res["opportunities"] += 1
            op[u_] = {"block": head, "t": now, "net": net}
            if net <= 0:
                fail(res, "sim_negative")
        op[u_].pop("gone_t", None)
        if net > 0:
            op[u_].update({"pos_block": head, "net": net})
            res["positive"] += 1
            res["sim_positive_step"] += 1
            res["est_net_usd"] += net
    return out


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    blk = rpc("eth_getBlockByNumber", ["latest", False])
    head, head_ts = int(blk["number"], 16), int(blk["timestamp"], 16)
    state.setdefault("start_block", head)
    m = load_market(state, t0)
    liqs = scan(state, head, t0 + HEAVY_BUDGET_SEC, res)
    judge_races(state, liqs, m, res)
    users = pick_users(state)
    update(state, read_accounts(users), t0)
    cands = try_candidates(state, m, head, head_ts, res, t0)
    # 割れるまで少しの人がいれば、その人だけ数秒おきに読み直して試算する
    polls = 0
    while cands and time.time() + POLL_GAP_SEC < deadline and not res["opportunities"] and not res["positive"]:
        nap(POLL_GAP_SEC)
        polls += 1
        blk = rpc("eth_getBlockByNumber", ["latest", False])
        head, head_ts = int(blk["number"], 16), int(blk["timestamp"], 16)
        now = time.time()
        update(state, read_accounts([c["user"] for c in cands]), now)
        cands = try_candidates(state, m, head, head_ts, res, now) or cands
    # 古い「見た」記録：割れが消えて清算のログも無ければ unknown
    op, race = state.setdefault("open", {}), state["race_cum"]
    for u_, o in list(op.items()):
        if bs_margin(state, u_) > 0 and u_ not in {c["user"] for c in cands}:
            o.setdefault("gone_t", t0)      # 割れが消えた（返した・清算された）。清算のログが届くのを GONE_WAIT_SEC だけ待つ
        if t0 - o["t"] > OPEN_TTL_SEC or t0 - o.get("gone_t", t0) > GONE_WAIT_SEC:
            op.pop(u_)
            race["unknown"] += 1
    bs = state["borrowers"]
    live = [(eta_sec(b["margin"], b.get("rate")), u_) for u_, b in bs.items() if b.get("borrow") and "margin" in b
            and usd(b["borrow"] * m["close"] // 10**18, m["price"]) >= MIN_REPAY_USD]
    near = sorted((e, u_) for e, u_ in live if e is not None)[:5]
    res.update({
        "block": head, "borrowers": len(bs), "borrowers_read": sum(1 for b in bs.values() if b.get("read")),
        "with_debt": sum(1 for b in bs.values() if b.get("borrow")), "sized_debt": len(live),
        "scanned_from": state.get("back"), "scanned_to": state.get("fwd"), "log_chunk": state.get("chunk", LOG_CHUNK),
        "nearest": [{"user": u_, "eta_sec": round(e), "margin_usd": round(bs[u_]["margin"], 4),
                     "debt_usd": round(usd(bs[u_]["borrow"], m["price"]), 2)} for e, u_ in near],
        "candidates": cands[:MAX_CANDIDATES], "polls": polls, "open": len(op), "dust_liq_seen": state.get("dust_liq_seen", 0),
        "last_winner": state.get("last_winner"), "stone_usd": round(m["price"] / 1e18, 2), "gas_gwei": round(m["gas_price"] / 1e9, 6),
        "race_cum": dict(race), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = "market_config_bad" if "market_config_bad" in str(e) else rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# CompFlashLiquidator の実行後バイトコード。fb_liq_venus_zksync の live/Contract.sol（VenusFlashLiquidator、solc 0.8.24・optimizer 200）と同じもの：
# liquidate(flashPool, cDebt, cColl, borrower, repay, route, minProfit) = 集中流動性プールの flash → liquidateBorrow → redeem →（route が空なら売らない）→ 返す。
# 12-24 に Manta のブロック 10381798 で相手の清算を再現した（+0.010031320 STONE）。この単位には live/ が無いので、置かれない・送られない。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c8063a1d4833611610058578063a1d48336146100f3578063c16548d114610106578063e9cbafb0146100f3578063fa461e3314610089575f80fd5b806323a69e75146100895780635fe3b5671461009e5780637a4e4ecf146100ce5780638da5cb5b146100e1575b5f80fd5b61009c610097366004611350565b610127565b005b6001546100b1906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b61009c6100dc3660046113b6565b6101a7565b5f546100b1906001600160a01b031681565b61009c610101366004611350565b6101ec565b6101196101143660046113e0565b610289565b6040519081526020016100c5565b6003546001600160a01b03163314158061014a57506003546001600160a01b0316155b806101585750600254600114155b1561017657604051630d84beff60e31b815260040160405180910390fd5b5f8085136101845783610186565b845b6004549091506101a0906001600160a01b03163383610433565b5050505050565b5f546001600160a01b031633146101d1576040516330cd747160e01b815260040160405180910390fd5b5f546101e89083906001600160a01b031683610433565b5050565b6005546001600160a01b03163314158061020f57506005546001600160a01b0316155b8061021d5750600254600114155b1561023b57604051630d84beff60e31b815260040160405180910390fd5b61028361024884866114be565b83838080601f0160208091040260200160405190810160405280939291908181526020018383808284375f9201919091525061051892505050565b50505050565b5f80546001600160a01b031633146102b4576040516330cd747160e01b815260040160405180910390fd5b600254156102d557604051633ef3337560e01b815260040160405180910390fd5b5f806102e68b8b8b8b8b8b8b610877565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561032f573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035391906114d7565b9050818111610362575f61036c565b61036c82826114ee565b93508484101561039e5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f6002819055600580546001600160a01b031916905560065580156103d4575f546103d49084906001600160a01b031683610433565b604080516001600160a01b038c811682528d81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f9283929087169161048e9190611523565b5f604051808303815f865af19150503d805f81146104c7576040519150601f19603f3d011682016040523d82523d5f602084013e6104cc565b606091505b50915091508115806104fa57508051158015906104fa5750808060200190518101906104f8919061153e565b155b156101a057604051631fa04fcd60e11b815260040160405180910390fd5b5f805f805f808680602001905181019061053291906115e0565b600654959b509399509197509550935091505f61054f8a836114be565b905061055c868984610d63565b604051637af1e23160e11b81526001600160a01b0385811660048301526024820184905288811660448301525f91908a169063f5e3c462906064016020604051808303815f875af11580156105b3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105d791906114d7565b905080156105fb57604051631fc9a2c360e21b815260048101829052602401610395565b610606878a5f610d63565b6040516370a0823160e01b81523060048201526001600160a01b0389169063db006a759082906370a0823190602401602060405180830381865afa158015610650573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067491906114d7565b6040518263ffffffff1660e01b815260040161069291815260200190565b6020604051808303815f875af11580156106ae573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106d291906114d7565b905080156106f65760405163eeddaac560e01b815260048101829052602401610395565b8351156107c9576040516370a0823160e01b815230600482015286905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610743573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061076791906114d7565b90505f5b86518110156107c5576107988782815181106107895761078961172c565b60200260200101518484610f16565b91508681815181106107ac576107ac61172c565b602090810291909101015160400151925060010161076b565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa15801561080d573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061083191906114d7565b90508281101561085e5760405163ba0e3cc360e01b81526004810182905260248101849052604401610395565b610869883385610433565b505050505050505050505050565b5f8060015f9054906101000a90046001600160a01b03166001600160a01b0316886001600160a01b0316635fe3b5676040518163ffffffff1660e01b8152600401602060405180830381865afa1580156108d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f79190611740565b6001600160a01b0316141580610982575060015460408051635fe3b56760e01b815290516001600160a01b03928316928a1691635fe3b5679160048083019260209291908290030181865afa158015610952573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109769190611740565b6001600160a01b031614155b156109a0576040516357cb452560e01b815260040160405180910390fd5b876001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa1580156109dc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a009190611740565b91505f876001600160a01b0316636f307dc36040518163ffffffff1660e01b8152600401602060405180830381865afa158015610a3f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a639190611740565b90506003841115610a875760405163c4c321d160e01b815260040160405180910390fd5b8315610adb576001600160a01b0383168585610aa46001826114ee565b818110610ab357610ab361172c565b9050606002016040016020810190610acb919061175b565b6001600160a01b03161415610af2565b826001600160a01b0316816001600160a01b031614155b15610b105760405163c4c321d160e01b815260040160405180910390fd5b5f836001600160a01b03168b6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610b57573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b7b9190611740565b6001600160a01b0316149050801581610c055750836001600160a01b03168b6001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610bd5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bf99190611740565b6001600160a01b031614155b15610c2357604051637bbdd1c960e01b815260040160405180910390fd5b6001600255600580546001600160a01b0319166001600160a01b038d81169190911790915560068890556040516370a0823160e01b8152306004820152908516906370a0823190602401602060405180830381865afa158015610c88573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cac91906114d7565b92505f8a8a86858c8b8b604051602001610ccc9796959493929190611776565b60405160208183030381529060405290508b6001600160a01b031663490e6cbc3084610cf8575f610cfa565b8a5b85610d05578b610d07565b5f5b856040518563ffffffff1660e01b8152600401610d27949392919061184f565b5f604051808303815f87803b158015610d3e575f80fd5b505af1158015610d50573d5f803e3d5ffd5b5050505050505097509795505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610dbc91611523565b5f604051808303815f865af19150503d805f8114610df5576040519150601f19603f3d011682016040523d82523d5f602084013e610dfa565b606091505b5091509150811580610e285750805115801590610e28575080806020019051810190610e26919061153e565b155b15610e4657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e54575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610eab9190611523565b5f604051808303815f865af19150503d805f8114610ee4576040519150601f19603f3d011682016040523d82523d5f602084013e610ee9565b606091505b5090925090508115806104fa57508051158015906104fa5750808060200190518101906104f8919061153e565b5f811580610f395750826001600160a01b031684604001516001600160a01b0316145b15610f575760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f9f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fc391906114d7565b9050846020015160ff165f036110eb5760408501518551600380546001600160a01b03199081166001600160a01b039384169081179092556004805489851692168217905591909216119063128acb08308387816110355773fffd8963efd1fc6a506488495d951d5263988d2561103c565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156110a3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110c79190611885565b5050600380546001600160a01b03199081169091556004805490911690555061128c565b846020015160ff16600403611273575f855f01516001600160a01b031663fbfa77cf6040518163ffffffff1660e01b8152600401602060405180830381865afa15801561113a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061115e9190611740565b905061116b858286610433565b8551604051631f2c13e160e31b81526001600160a01b03878116600483015291821660248201529082169063f9609f08906044016020604051808303815f875af11580156111bb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111df91906114d7565b508551604080516001600160a01b038881166020830152309282019290925260026060820152911690637132bb7f90608001604051602081830303815290604052305f6040518463ffffffff1660e01b8152600401611240939291906118a7565b5f604051808303815f87803b158015611257575f80fd5b505af1158015611269573d5f803e3d5ffd5b505050505061128c565b60405163c4c321d160e01b815260040160405180910390fd5b60408086015190516370a0823160e01b815230600482015282916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112d4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112f891906114d7565b61130291906114ee565b95945050505050565b5f8083601f84011261131b575f80fd5b50813567ffffffffffffffff811115611332575f80fd5b602083019150836020828501011115611349575f80fd5b9250929050565b5f805f8060608587031215611363575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611387575f80fd5b6113938782880161130b565b95989497509550505050565b6001600160a01b03811681146113b3575f80fd5b50565b5f80604083850312156113c7575f80fd5b82356113d28161139f565b946020939093013593505050565b5f805f805f805f8060e0898b0312156113f7575f80fd5b88356114028161139f565b975060208901356114128161139f565b965060408901356114228161139f565b955060608901356114328161139f565b94506080890135935060a089013567ffffffffffffffff80821115611455575f80fd5b818b0191508b601f830112611468575f80fd5b813581811115611476575f80fd5b8c602060608302850101111561148a575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52601160045260245ffd5b808201808211156114d1576114d16114aa565b92915050565b5f602082840312156114e7575f80fd5b5051919050565b818103818111156114d1576114d16114aa565b5f5b8381101561151b578181015183820152602001611503565b50505f910152565b5f8251611534818460208701611501565b9190910192915050565b5f6020828403121561154e575f80fd5b8151801515811461155d575f80fd5b9392505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561159b5761159b611564565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156115ca576115ca611564565b604052919050565b60ff811681146113b3575f80fd5b5f805f805f8060c087890312156115f5575f80fd5b86516116008161139f565b809650506020808801516116138161139f565b60408901519096506116248161139f565b809550506060808901516116378161139f565b60808a01519095506116488161139f565b60a08a015190945067ffffffffffffffff80821115611665575f80fd5b818b0191508b601f830112611678575f80fd5b81518181111561168a5761168a611564565b611698858260051b016115a1565b8181528581019250606090910283018501908d8211156116b6575f80fd5b928501925b818410156117195784848f0312156116d1575f80fd5b6116d9611578565b84516116e48161139f565b8152848701516116f3816115d2565b8188015260408501516117058161139f565b6040820152835292840192918501916116bb565b8096505050505050509295509295509295565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611750575f80fd5b815161155d8161139f565b5f6020828403121561176b575f80fd5b813561155d8161139f565b5f60c0820160018060a01b03808b1684526020818b1660208601526040828b1660408701526060838b166060880152838a16608088015260c060a08801528488865260e0880190508995505f5b898110156118115786356117d68161139f565b86168252868501356117e7816115d2565b60ff1682860152868401356117fb8161139f565b86168285015295820195908201906001016117c3565b509e9d5050505050505050505050505050565b5f815180845261183b816020860160208601611501565b601f01601f19169290920160200192915050565b60018060a01b0385168152836020820152826040820152608060608201525f61187b6080830184611824565b9695505050505050565b5f8060408385031215611896575f80fd5b505080516020909101519092909150565b608081525f6118b96080830186611824565b6001600160a01b03948516602084810191909152939094166040830152508083036060909101525f82520191905056fea2646970667358221220e44cc20955b7171aaf9085560eb9fa0654641d2c6a79ecde30280d211fbee3f964736f6c63430008180033"
