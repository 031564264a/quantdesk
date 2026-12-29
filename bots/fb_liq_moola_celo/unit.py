"""fb_liq_moola_celo：Celo の Moola（Aave v2 型、プール 0x970b1252…f670）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

オーナー依頼（2026-12-22「Celo の清算 bot を、まず paper で作って試して」）。実資金なし・送信なし・鍵なし。契約は未デプロイで、live/ は置いていない。
まねた相手：
  1. 契約 0xd66b0b8eb56d7cdd7a87adf218bb690e01b2c413（送信者 0xc2c0cd05ae69984740daa4917da64aecb338262a、関数 0x4634fded）。
     担保 CELO・借入 USDm。CELO を集中流動性のプール（USDT 行きと WETH 経由）に分けて売り、Curve 型のプールで USDm にする。残った額 172.3 USDm。
     証拠の取引 0x2ce406fd7207ac903e0eea73441dfa9c65c83a6e067e7d167699af09a3ed37cb（ブロック 86022434、値段の更新と同じブロック）。
  2. 契約 0xa42ad273e41b82cf0a5d7296b994e0ace182ad8c（担保 EURm・借入 USDm、直のプール 1 段）。
作る前の測定（2026-12-22、12 日・52 件）：返済 5,500〜6,850 ドルの大口 4 件はすべて同じブロックで取られ、1 ブロック前は健全（最新の値段で数えた HF は 1.002〜1.009。notes/2026-12-22-2235-celo-same-block.md）。
  60 秒おきのこの単位が取れるのは、急がなくてよい小口だけの見込み。大口は race の lost_race として数字に残す。
違い：fb_liq_aave2_avax を写し、貸し手を Aave v3（Celo）だけ、換金に Curve 型（種類 5）を足した。12-23 からは相手 1 と同じく、担保 CELO を 2 本の道に分けて売る試算も並べる（1 本の道も残し、残る額の多い方を選ぶ）。
値段：Moola のオラクルは CELO 建て（18 桁）。USDm の値段から CELO のドルを出す（1 USDm = 1 ドルとみなす）。
12-22 23:00（オーナー承認「はい」）：値段の更新のすぐ後ろに並ぶ形を足した。まねた相手は大口の勝者 4 人（notes/2026-12-22-2235-celo-same-block.md）。
  - Moola の CELO の値段は、誰でも呼べる relay() を呼んだときだけ動く。試算はどれも「relay() → 清算 → 換金」の 1 取引で行う。
  - Chainlink の更新 1 回ごとに：前の更新から 270 秒±2 秒で来たか（timing_hit）、10 ブロック前に危ない口座として準備できていたか（armed）、
    更新の 1 ブロック前の状態に新しい値段を置いた試算でいくら残るか、同じブロックで他人が取ったか（contested）を数える（timing）。
  - 他人が同じブロックで取った分は timing.contested_usd、取らなかった分は timing.free_usd に分けて出す。どちらも仮の試算なので、
    利益（positive・est_net_usd）には入れない（12-23 paper-judge。前は free を入れていて、positive_verified 1 はこの仮の 0.039 ドルだった）。
自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_moola_celo"
CHAIN = "celo"
RELAY = "http://127.0.0.1:8545/paper/celo"

# ---------- 市場の設定（2026-12-22 に Celo の公開ノードで読んで確かめた） ----------
POOL = "0x970b12522ca9b4054807a2c5b736149a5be6f670"       # Moola の LendingPool（Aave v2 型）
EARNER = "0xd66b0b8eb56d7cdd7a87adf218bb690e01b2c413"     # 相手 1（大口）
EARNER_SENDER = "0xc2c0cd05ae69984740daa4917da64aecb338262a"
EARNER2 = "0xa42ad273e41b82cf0a5d7296b994e0ace182ad8c"    # 相手 2（小口）
EARNERS = (EARNER, EARNER2)
EVIDENCE_TX = "0x2ce406fd7207ac903e0eea73441dfa9c65c83a6e067e7d167699af09a3ed37cb"
WNATIVE = "0x471ece3750da237f93b8e339c536989b8978a438"    # CELO（ネイティブと同じ通貨の ERC20 の口）
USDM = "0x765de816845861e75a25fca122bb6898b8b1282a"       # USDm（前の名前は cUSD）
EURM = "0xd8763cba276a3738e6de85b4b3bf5fded6d6ca73"
USDT = "0x48065fbbe25f71c9282ddf5e1cd6d6a887483d5e"
USDC = "0xceba9300f2b948710d2653dd7b07f33a8b32118c"
WETH = "0xd221812de1bd094f35587ee8e174b07b6167d9af"
EVIDENCE_ASSETS = (WNATIVE, USDM, EURM)
SEED_USERS = ("0xf67973e1ed409b4f31d42244bc7ad973f701fd7e", "0xaec49b06a2819dfad65175106702e522fe97a228", "0x516227eb4defa9219fa5b5bcb1f16e89575c2ec6")
AAVE = "0x3e59a31363e2ad014dcbc521c4a0d5757d9f3402"       # Aave v3（Celo）の Pool。手数料 0.05%。CELO・USDm・EURm の残高がある
SRCS = (3,)
# 相手が換金に使った集中流動性のプール（種類 0）。工場・通貨・手数料はここから読む
EVIDENCE_POOLS = ("0x6cde5f5a192fbf3fd84df983aa6dc30dbd9f8fac", "0x0d76866f78fcbca2730e60c5997d59d6ba585613",
                  "0xf55791afbb35ad42984f18d6fe3e1ff73d81900c", "0x1f18cd7d1c7ba0dbe3d9abe0d3ec84ce1ad10066")
EVIDENCE_V2_POOLS = ()
CURVE_POOLS = {"0x28f209844029755fc563c1bd4fd21f42dc7ce0e4": (USDM, USDC, USDT)}      # Curve 型（種類 5）。coins(0..2) を読んで確かめた
CASH_POOL, CASH_FROM, CASH_TO = tuple(CURVE_POOLS)[0], USDM, USDT     # 残った USDm を同じ取引で USDT に替える（12-23。USDm は送る係の換金できるお金の一覧に無い）
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS + tuple(CURVE_POOLS)
# 担保を 2 本に分けて売るときの 2 本目（相手 1 の取引と、もう 1 件 0x8e9c0815…a720 で測った道。notes/fb/2026-12-23-0245-none-celo-moola-duplicate.md）
SPLIT_ROUTES = {(WNATIVE, USDM): (("0x0d76866f78fcbca2730e60c5997d59d6ba585613", 0, WETH), ("0xf55791afbb35ad42984f18d6fe3e1ff73d81900c", 0, USDT),
                                  ("0x28f209844029755fc563c1bd4fd21f42dc7ce0e4", 5, USDM))}
SPLIT_BPS = 2000                                          # 2 本目に回す割合（1/10000）。大きさはこの割合で選ぶ
SPLIT_BPS_MORE = (1000, 1500, 2500, 3000)                 # 選んだ大きさで試す割合
SPLIT_MIN_USD = 1000                                      # 返済がこれ未満なら 1 本だけ（分けても増えない）
ZERO = "0x" + "0" * 40
MORPHO = ZERO
VAULT = ZERO
STABLES = (USDM,)
MIDS = (USDT, USDC, WETH, USDM, WNATIVE)                  # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.005       # CELO の価格（12-22 は約 0.045 ドル）がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Celo の L1 分は受領書の合計に入っていて、1 件 0.02 ドル未満
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 8_000_000         # さかのぼる上限（1 ブロック 1 秒で約 92 日）

RELAYER = "0xf2de36f13159b24f71b017ffdbbe2707e9276eec"    # Mento の中継。relay() で Chainlink の CELO/USD を Moola の値段に写す
FEED = "0x0568fd19986748ceff3301e55c0eb1e729e0ab7e"       # RELAYER の getAggregators() が返す Chainlink の口
FEED_AGG = "0x5fb8bfaebe2dd6db2af308d293ea25e607d3a922"   # FEED の中身。AnswerUpdated をここから読む
HEARTBEAT = 270           # 更新の間隔（12.2 日・3,981 回の 95% が 270±1 秒。1 ブロック 1 秒）
HIT_WIN = 2               # 予想の時刻から何ブロック以内なら当たりとするか
ARM_BLOCKS = 10           # 何ブロック前に準備できていたかを見るか
ARM_HF = 1.01             # relay() した場合の HF がこれ未満の口座があれば、次の更新で送る（準備）
SPRAY_GAS = 4 * 43_000 + 3 * 274_000   # 1 回の更新で外れる取引のガス（相手の実測：更新前 4.3 万、負けた後 27.4 万）
FEED_MAX_LAG = 100        # これより古い更新は、過去の状態を読めないことがあるので試算しない
FEED_STALE = 1500         # 更新がこのブロック数見えなければ、読み先が変わった疑い
MAX_UPDATES = 3           # 1 回に試算する更新の数
TIMED_MIN_DEBT = 1000     # 更新の時刻に合わせて送る依頼を出す、いちばん小さい借金（ドル）。塵のために外れのガス代を払わない
TIMED_MIN_USD = 20        # その試算の利益の下限（ドル）
TIMED_TTL = 600           # 道と量の選び直し（秒）。間は同じ中身で、待つ更新の時刻だけを進める

DRY_ADDR = "0x00000000000000000000000000000000000fb2ce"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
CHUNK_UP_OK = 40          # 12-23 paper-judge（P139）：続けて 40 回読めたら幅を倍に戻す（前は一度縮むと最小のまま戻らなかった。bsc_cb06 の P136 と同じ）
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 60 ブロック進む（1 ブロック 1 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 2000
MAX_BORROWERS = 3000      # getUserAccountData を毎回全員に読む（Multicall 150 人ずつ）
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 12), (1, 8), (1, 20), (1, 5), (1, 2))   # 返済額の試し方（プールの上限は借入の半分。全部を借りると手数料だけ増える：12-23 の実測 126.49 → 122.77 なので外した）
SIZES_USD = (6850, 5500, 8500, 4500, 10500)   # 大口で足す返済額（ドル。測った 2 件の最良は 1 本で 5,500、2 本で 6,850）。借入の半分まで
PROBE_USD = 500           # 道を選ぶときの返済額の目安
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（1 件の利益が数セントに届かない）
STEP_BUDGET_SEC = 22
SKIP_DUST_SEC = 6 * 3600
SKIP_SOON_SEC = 300          # 12-27：値段か残高が読めないだけの人の休み（前は塵と同じ 6 時間で、戻っても見なかった）
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 1_200_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW_V3 = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_BORROW_V2 = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint16)").hex()
T_REPAY_V2 = "0x" + kec(b"Repay(address,address,address,uint256)").hex()          # topics[2] = 借り手
T_REPAY_V3 = "0x" + kec(b"Repay(address,address,address,uint256,bool)").hex()     # topics[2] = 借り手
USER_TOPICS = (T_BORROW_V3, T_BORROW_V2, T_REPAY_V2, T_REPAY_V3)                   # どれも topics[2] が借り手
LOG_TOPICS = list(USER_TOPICS) + [T_LIQ]
HOP = "(address,uint8,address)[]"
PATHS = "(" + HOP + "," + HOP + ",uint16)"                 # (道, 2 本目の道（1 本なら空）, 2 本目の割合)
S_AFTER_RELAY = sel("liquidateAfterRelay((address,uint256,address),uint8,address,address,address,uint256," + PATHS + ",uint256)")
S_RELAY = sel("relay()")
S_ROUND = sel("latestRoundData()")
T_ANSWER = "0x" + kec(b"AnswerUpdated(int256,uint256,uint256)").hex()
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_PROVIDER_V3 = sel("ADDRESSES_PROVIDER()")
S_PROVIDER_V2 = sel("getAddressesProvider()")
S_ORACLE = sel("getPriceOracle()")
S_UNIT = sel("BASE_CURRENCY_UNIT()")
S_RDATA = sel("getReserveData(address)")
S_USERCONF = sel("getUserConfiguration(address)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_PRICE = sel("getAssetPrice(address)")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("NotUpdatedYet()").hex(): ("no_opportunity", "NotUpdatedYet"),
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
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


AT = {"block": "latest", "ov": {}}      # 読む時点と、そこに置く仮の状態。at() の中だけ変わる


class at:
    def __init__(self, block, ov=None):
        self.new = {"block": hex(block), "ov": ov or {}}

    def __enter__(self):
        self.old = dict(AT)
        AT.update(self.new)

    def __exit__(self, *_):
        AT.update(self.old)


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    ov = {**AT["ov"], **(override or {})}
    return bytes.fromhex(rpc("eth_call", [tx, AT["block"]] + ([ov] if ov else []))[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        out += decode(["(bool,bytes)[]"], ret)[0]
    return out


def refreshed(calls):
    """relay() を先に呼んでから読む（同じ eth_call の中なので、読む値は更新後のもの）。relay() の失敗（もう新しい）は無視。"""
    out, n = [], MC_CHUNK - 1
    for i in range(0, len(calls), n):
        out += multicall([(RELAYER, S_RELAY)] + calls[i:i + n])[1:]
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


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3、aave は slot 7、利益を USDT に替える口は slot 8〜10）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT),
                                                      slot(7): word(AAVE), slot(8): word(CASH_POOL),
                                                      slot(9): word(CASH_FROM), slot(10): word(CASH_TO)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, coll, debt, user, amount, route, min_profit=0, min_updated=0, split=None):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。split は (2 本目の道, 割合)。"""
    route2, bps2 = split or ((), 0)
    return S_AFTER_RELAY + encode(["(address,uint256,address)", "uint8", "address", "address", "address", "uint256", PATHS, "uint256"],
                                  [(FEED, min_updated, RELAYER), src, coll, debt, user, amount, ([tuple(h) for h in route], [tuple(h) for h in route2], bps2), min_profit])


def feed_stub(answer, updated_at):
    """Chainlink の口の中身を「更新後の値段」に置き換えるコード。どの関数にも（8, 値段, 時刻, 時刻, 8）を返す（decimals() も 8 になる）。"""
    c = b"".join(b"\x7f" + int(v).to_bytes(32, "big") + b"\x60" + bytes([32 * i]) + b"\x52"
                 for i, v in enumerate((8, answer, updated_at, updated_at, 8)))
    return {FEED_AGG: {"code": "0x" + (c + b"\x60\xa0\x60\x00\xf3").hex()}}


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: val(p, "debt"))
    c = max(colls, key=lambda p: val(p, "coll"))
    return {"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"],
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)}


def base_and_native(prices, unit):
    """(基準通貨のドル, ネイティブのドル)。基準がドルかネイティブかは、ステーブルの価格で見分ける。分からなければ 0。"""
    base = 0.0
    for s in STABLES:
        p = prices.get(s.lower(), 0) / unit
        if p > 0:
            base = 1.0 if 0.9 < p < 1.1 else 1.0 / p
            break
    if base == 0.0 and unit == 10 ** 8:
        base = 1.0           # Aave v3 型の既定（ドル建て・8 桁）
    native = prices.get(WNATIVE.lower(), 0) / unit * base
    if native <= 0:
        native = NATIVE_USD_FALLBACK
    if not (NATIVE_MIN_USD < native < 100000):
        native = 0.0
    if not (0 < base < 100000):
        base = 0.0
    return base, native


# ---------- プール探し ----------

def load_venues(state, now):
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。
    → {"factories"（集中流動性）, "factories_v2"（v2 型）, "fees", "pools": {"a|b": [[pool, 種類]]}}
    読めなかったプールは飛ばす（何も読めなければルートは見つからず sim_revert_route になる）。"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 3) for p in EVIDENCE_V2_POOLS]
    calls = []
    for p, _ in known:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, facs2, fees, pools = [], [], list(V3_FEES), {}
    for i, (p, kind) in enumerate(known):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append([p, kind])
        fac = word_addr(rf[:32]) if okf and len(rf) >= 32 else ZERO
        bucket = facs if kind == 0 else facs2
        if fac != ZERO and fac not in bucket:
            bucket.append(fac)
        if kind == 0 and oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    for p, coins in CURVE_POOLS.items():
        for x in range(len(coins)):
            for y in range(x + 1, len(coins)):
                pools.setdefault(pair_key(coins[x], coins[y]), []).append([p, 5])
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "factories_v2": facs2[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
    if pools:                 # 何も読めなかったときは覚えない（次の回に読み直す）
        state["venues"] = v
    return v


def pair_key(a, b):
    return "|".join(sorted((a.lower(), b.lower())))


def pool_queries(a, b, venues=None):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in tuple(V3_FACTORIES) + tuple((venues or {}).get("factories", ())):
        for f in (venues or {}).get("fees", V3_FEES):
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in tuple(V2_FACTORIES) + tuple((venues or {}).get("factories_v2", ())):
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p, kind in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, kind))
    qs = pool_queries(a, b, venues)
    res = multicall([(f, d) for f, d, _ in qs]) if qs else []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    if len(out) > 1:
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_routes(coll, debt, venues=None):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt, venues)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid, venues)
        second = direct_pools(mid, debt, venues) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    same = coll.lower() == debt.lower()      # 同じ資産なら換金なし（プールを読まない）
    r = find_routes(coll, debt, None if same else load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def reserve_tokens(ret):
    """getReserveData の戻り値 → (aToken, stableDebt, variableDebt)。v3 は 8 番目の語が id（小さい数）、v2 は aToken。"""
    if len(ret) < 32 * 11:
        return None
    i = 8 if word_int(ret, 7) < 2 ** 16 else 7
    return word_addr(ret[32 * i:32 * i + 32]), word_addr(ret[32 * (i + 1):32 * (i + 2)]), word_addr(ret[32 * (i + 2):32 * (i + 3)])


def reserve_use(ret):
    """getReserveData の戻り値 → {"id": 資産の番号, "off": 担保として清算できない資産か}。
    12-23 13:00 paper-judge：v2 は清算の線（設定の 16〜31 ビット）が 0 の資産を担保に選ぶと Error 43 で必ず取り消される（Polygon の USDT）。
    v3 は eMode だけの担保があるので、線では決めず、借り手の設定だけで見る。"""
    if word_int(ret, 7) < 2 ** 16:
        return {"id": word_int(ret, 7), "off": False}
    return {"id": word_int(ret, 11) if len(ret) >= 32 * 12 else None, "off": (word_int(ret, 0) >> 16) & 0xFFFF == 0}


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    rs = state.get("reserves")      # 12-23 15:00 paper-judge：前の版が覚えた一覧（担保に使えるかの印 off が無い）は読み直す（P171）
    if rs and now - state.get("market_t", 0) < MARKET_TTL and all("off" in r for r in rs.values()):
        return
    try:
        assets = [a.lower() for a in decode(["address[]"], call(POOL, S_RESERVES))[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    head = multicall([(POOL, S_PROVIDER_V3), (POOL, S_PROVIDER_V2)])
    prov = next((word_addr(r[:32]) for ok, r in head if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO), None)
    if not assets or not prov:
        raise ValueError("market_config_bad")
    try:
        oracle = word_addr(call(prov, S_ORACLE)[:32])
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(oracle, S_UNIT)] + [(POOL, S_RDATA + addr_word(a)) for a in assets] + [(a, S_DECIMALS) for a in assets])
    unit_ok = res[0][0] and len(res[0][1]) >= 32 and word_int(res[0][1]) > 0
    unit = word_int(res[0][1]) if unit_ok else 10 ** 18
    n = len(assets)
    reserves = {}
    for i, a in enumerate(assets):
        okr, rr = res[1 + i]
        okd, rd = res[1 + n + i]
        toks = reserve_tokens(rr) if okr else None
        if not toks or not okd or len(rd) < 32 or toks[0] == ZERO:
            continue
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd), **reserve_use(rr)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "unit_src": "oracle" if unit_ok else "default", "market_t": now})


def fix_unit(state, prices):
    """オラクルに BASE_CURRENCY_UNIT() が無く（目盛りを 18 桁と仮に置いた）、ステーブルの価格が 8 桁の 1 ドル前後なら、
    目盛りを 8 桁（ドル建て）に直す。ネイティブ建て（18 桁）なら、ステーブルの価格は 1e8 よりずっと大きいので当たらない。"""
    if state.get("unit_src") != "default":
        return
    for s in STABLES:
        if 5 * 10 ** 7 < prices.get(s.lower(), 0) < 2 * 10 ** 8:
            state["unit"], state["unit_src"] = 10 ** 8, "guess_usd8"
            return


def read_prices(state):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = refreshed([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra])
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets + extra, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL,
                                "topics": [LOG_TOPICS]}], 30) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt, amount}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        if t[0] in USER_TOPICS and len(t) >= 3:
            b = "0x" + t[2][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t[0] == T_LIQ and len(t) >= 4 and len(d) >= 96:
            b = "0x" + t[3][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": b,
                         "coll": "0x" + t[1][-40:].lower(), "debt": "0x" + t[2][-40:].lower(), "amount": word_int(d)})
    return borrowers, liqs


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)
            state["chunk_ok"] = 0

    def grow():
        state["chunk_ok"] = state.get("chunk_ok", 0) + 1
        if state["chunk_ok"] >= CHUNK_UP_OK:      # 次の回から効く
            state["chunk"], state["chunk_ok"] = min(LOG_CHUNK, chunk * 2), 0

    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(frm, to))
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
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        grow()
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def unhealthy(state, limit=1.0):
    """relay() した後の getUserAccountData で healthFactor < limit の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。"""
    bs = list(dict.fromkeys([*state.get("borrowers", {}), *state.get("episodes", {})]))      # 12-27：機会が開いている人は、名簿の上限で外れても読む
    out = []
    res = refreshed([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])
    PIN["read"] = set()
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 192:
            PIN["read"].add(b)
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            if debt > 0 and 0 < hf < int(limit * 10 ** 18):
                out.append((b, debt, hf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, user):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    calls.append((POOL, S_USERCONF + addr_word(user)))
    res = multicall(calls)
    okc, conf = res[-1] if len(res) == len(calls) else (False, b"")
    conf = word_int(conf) if okc and len(conf) >= 32 else None      # 読めなければ今までどおり（残高だけで決める）
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
        if k == "a" and (rs[a].get("off") or (conf is not None and rs[a].get("id") is not None and not conf >> (2 * rs[a]["id"] + 1) & 1)):
            v = 0           # 担保として使われていない預け入れは清算できない（Error 43）
        p["coll" if k == "a" else "debt"] += v
        if not ok or len(ret) < 32:
            p["unread"] = 1      # 12-27：0 と読めたのではなく、読めなかった
    return [p for p in pos.values() if p["coll"] or p["debt"] or p.get("unread")]


def simulate(state, user, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = dry_override()

    def one(src, route, amount, split=None):
        data = liq_data(src, pair["coll"], pair["debt"], user, amount, route, split=split)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"src": src, "route": route, "amount": amount, "profit": profit, "data": data, "split": split}

    # 先に小さい量（PROBE_USD まで）で道を 1 本選び、その道だけで量を変える（大口は CELO の板が薄く、全部・半分では必ず足りない）
    # 12-27：プールが受けるのは借入の半分まで。前は 1,000 ドル未満の借入で全部を借り（手数料だけ増える）、それより少ない量も試していなかった。
    # 目安の量でどの道もだめなら、いちばん少ない量でもう一度だけ道を比べる
    best, amounts, tried = None, sizes_for(pair), []
    first = max(1, min(pair["amount"] // 2, pair["amount"] // max(1, int(pair["debt_usd"] / PROBE_USD))))
    for amount in dict.fromkeys((first, max(1, min(amounts + [first])))):
        tried.append(amount)
        for src, route in [(src, r) for src in SRCS for r in routes]:
            if time.time() > deadline:
                return best
            c = one(src, route, amount)
            if c and (best is None or c["profit"] > best["profit"]):
                best = c
        if best:
            break
    if best is None:
        return None
    src, route, first = best["src"], best["route"], best["amount"]
    usd = lambda x: x * pair["debt_usd"] / pair["amount"]  # noqa: E731
    # 大きい返済では、担保を 2 本に分けた売り方を先に試す（時間切れでも、残る額の多い方が先に終わる）
    route2 = split_route(pair, route)
    best2 = None
    if route2:
        for amount in amounts:
            if time.time() > deadline:
                break
            if usd(amount) < SPLIT_MIN_USD:
                continue
            c = one(src, route, amount, (route2, SPLIT_BPS))
            if c and (best2 is None or c["profit"] > best2["profit"]):
                best2 = c
        for bps in SPLIT_BPS_MORE if best2 else ():
            if time.time() > deadline:
                break
            c = one(src, route, best2["amount"], (route2, bps))
            if c and c["profit"] > best2["profit"]:
                best2 = c
    for amount in sorted(amounts, key=lambda a: a < first):      # 道を選んだ量より多い方が先。そちらで増えたら、少ない方は見ない
        if time.time() > deadline or amount < first < best["amount"]:
            break
        if amount in tried:
            continue
        c = one(src, route, amount)
        if c and c["profit"] > best["profit"]:
            best = c
    one_path = best["profit"]
    if best2 and best2["profit"] > best["profit"]:
        best = best2
    best["one_path_profit"] = one_path
    return best


def sizes_for(pair):
    """試す返済額：借入に対する割合（SIZES）と、大口のドル建ての額（SIZES_USD、借入の半分まで）。"""
    out = []
    for x in SIZES_USD:
        a = int(pair["amount"] * x / pair["debt_usd"]) if pair["debt_usd"] > 0 else 0
        if 0 < a <= pair["amount"] // 2:
            out.append(a)
    for num, den in SIZES:
        a = pair["amount"] * num // den
        if a not in out:
            out.append(a)
    return out


def split_route(pair, route):
    """2 本目の道。1 本目と同じ集中流動性のプールを通るなら分ける意味が無いので None。"""
    r2 = SPLIT_ROUTES.get((pair["coll"].lower(), pair["debt"].lower()))
    if not r2 or not route or {h[0].lower() for h in route if h[1] == 0} & {h[0] for h in r2}:
        return None
    return r2


def split_info(best, pair):
    """何本に分けたか・返済額・1 本のときに残る額（借入の資産の単位）。"""
    d = 10 ** pair["debt_dec"]
    return {"split_bps": (best["split"] or ((), 0))[1], "repay": round(best["amount"] / d, 2),
            "one_path_profit": round(best.get("one_path_profit", best["profit"]) / d, 4)}


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, AT["block"], {**AT["ov"], **dry_override()}]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


OUR_SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"    # うちの送信者（公開の番地）。清算の取引の from がこれなら、本当に着地して勝った


def ours(tx):
    """その清算はうちの取引か（from がうちの送信者）。読めなければ None（12-27：前は False で、読めないだけの清算も負けに数えていた）。"""
    try:
        return rpc("eth_getTransactionByHash", [tx])["from"].lower() == OUR_SENDER
    except Exception:  # noqa: BLE001
        return None


def sent_by_us(state, lq):
    """ours() を清算者ごとに 1 回だけ聞く（うちの契約はうちの送信者しか動かせないので、清算者が分かれば足りる。値下がりの日は清算が何百件も並ぶ）。
    読めなければ覚えずに None。12-27"""
    seen, who = state.setdefault("senders", {}), lq["liquidator"]
    if who not in seen:
        mine = ours(lq["tx"])
        if mine is None:
            return None
        seen[who] = mine
        for old in list(seen)[:-200]:
            seen.pop(old)
    return seen[who]


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人・送信者が読めない）。
    sim_first は、清算より前のブロックで試算がプラスだった数。先に試算できただけでは勝ちと数えない（12-25 まではこれを won_race と数えていた）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0, "sim_first": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        simmed = bool(ep and lq["block"] > ep["block"])
        race["sim_first"] += simmed
        # 12-27：試算の記録が無い清算も送信者を見る（前は、うちの取引でも記録が無ければ負けに数えていた）
        mine = sent_by_us(state, lq) if simmed or lq["user"] in known_before else None
        out = "unknown" if mine is None else "won_race" if mine else "lost_race"
        if mine is False:
            fail(res, "race_lost")
        race[out] += 1
        if simmed:
            state["races"] = ((state.get("races") or []) + [{"user": lq["user"], "out": out, "our_block": ep["block"], "their_block": lq["block"],
                                                            "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]}])[-10:]
            eps.pop(lq["user"], None)
    state.pop("won", None)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def feed_updates(state, res):
    """前の回から後の Chainlink の更新 [(ブロック, 値段, 時刻)]（古い順）。清算のログを読み終えたブロックまで。"""
    hi = state.get("fwd", 0) - 1
    lo = max(state.get("feed_fwd", hi - 600), hi - LOG_CHUNK + 1)
    if hi < lo:
        return []
    logs = rpc("eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "address": FEED_AGG, "topics": [T_ANSWER]}], 30) or []
    state["feed_fwd"] = hi + 1
    ups = sorted((int(x["blockNumber"], 16), int(x["topics"][1], 16), int(x["data"], 16)) for x in logs)
    if not ups and hi - state.get("feed_last", hi) > FEED_STALE:
        fail(res, "market_config_bad", "Chainlink の更新が見えない（読み先が変わった疑い）")
    return ups


def at_update(state, block, answer, updated_at, t0, deadline):
    """更新 1 回の試算：1 ブロック前の状態に新しい値段を置き、relay() → 清算 → 換金を試す。→ 清算できた口座の一覧"""
    out = []
    ts = int(rpc("eth_getBlockByNumber", [hex(block - 1), False])["timestamp"], 16)
    with at(block - 1, feed_stub(answer, min(updated_at, ts))):
        bad = unhealthy(state)
        if not bad:
            return out
        prices = read_prices(state)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
        for user, _d, hf in bad[:MAX_CANDIDATES]:
            pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
            if not pair or pair["debt_usd"] < MIN_DEBT_USD or native_usd <= 0:
                continue
            reverts = []
            best = simulate(state, user, pair, t0, deadline, reverts)
            c = {"user": user, "block": block, "hf": round(hf / 1e18, 5), "debt_usd": pair["debt_usd"], "net_usd": 0.0}
            if best:
                gas, _src = gas_of(best["data"])
                p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
                c["net_usd"] = round(net_usd(p_usd, gas, gas_price, native_usd)[1], 6)
                c.update(split_info(best, pair))
            else:
                c["reverts"] = [n for _k, n in reverts][:4]
            out.append(c)
        state["spray_usd_1"] = SPRAY_GAS * gas_price / 1e18 * native_usd
    return out


def timing(state, fresh, head, t0, res):
    """値段の更新ごとに、時刻を当てられたか・準備できていたか・清算できたか・他人が取ったかを数える。"""
    cum = state.setdefault("timing", {"updates": 0, "timing_hit": 0, "armed": 0, "armed_hit": 0, "liquidatable": 0, "ready": 0,
                                      "contested": 0, "contested_usd": 0.0, "free": 0, "free_usd": 0.0, "spray_usd": 0.0, "skipped": 0})
    taken = {(x["block"], x["user"]) for x in fresh}
    seen = state.setdefault("feed_seen", [])
    ups = feed_updates(state, res)
    for n, (block, answer, updated_at) in enumerate(ups):
        gap = block - state["feed_last"] if state.get("feed_last") else None
        state["feed_last"] = block
        if gap is None:
            continue                 # 1 回目は前の更新が分からない
        if head - block > FEED_MAX_LAG or n < len(ups) - MAX_UPDATES:
            cum["skipped"] += 1
            continue
        hit = abs(gap - HEARTBEAT) <= HIT_WIN
        try:
            with at(block - ARM_BLOCKS):
                armed = {u for u, _d, _h in unhealthy(state, ARM_HF)}
            got = at_update(state, block, answer, updated_at, t0, time.time() + 12)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "timing:" + str(e)[:120])
            cum["skipped"] += 1
            continue
        cum["updates"] += 1
        cum["timing_hit"] += hit
        cum["armed"] += bool(armed)
        cum["armed_hit"] += bool(armed) and hit
        if armed:
            cum["spray_usd"] = round(cum["spray_usd"] + state.get("spray_usd_1", SPRAY_GAS * 200e9 / 1e18 * 0.045), 6)
        for c in got:
            ready = hit and c["user"] in armed
            other = (block, c["user"]) in taken
            c.update({"gap": gap, "ready": ready, "contested": other})
            cum["liquidatable"] += 1
            if c["net_usd"] > 0 and ready:
                cum["ready"] += 1
                k = "contested" if other else "free"
                cum[k] += 1
                cum[k + "_usd"] = round(cum[k + "_usd"] + c["net_usd"], 6)
                # 12-23 paper-judge（P147）：これは更新の前のブロックに新しい値段を置いた仮の試算で、外れた分のガス代（spray_usd）も引いていない。
                # 本物のブロックの eth_call のプラス（positive・est_net_usd）には入れない。並ぶ形の損得は free_usd − spray_usd で見る
            seen.append(c)
    state["feed_seen"] = seen[-10:]
    res.update({"timing": dict(cum), "timing_examples": state["feed_seen"][-4:], "feed_last": state.get("feed_last")})


def latest_round():
    """Chainlink の口の (今の値段, 最後の更新の時刻)。"""
    w = call(FEED, S_ROUND)
    return word_int(w, 1), word_int(w, 3)


def timed(state, head, t0, res):
    """次の更新で割れそうな大口がいれば、その更新の時刻に合わせた依頼を 1 件出す（12-23 オーナー許可「きょかします」。Moola だけ）。
    割れるかは更新の値段しだいなので、利益には数えない。送る係（live/feed_burst.py）が、確かめ直してから予定の時刻の前後に送る。"""
    with at(head):
        near = [(u, d, h) for u, d, h in unhealthy(state, ARM_HF) if h >= 10 ** 18]      # もう割れているのに残っている口座（売れない担保など）は、いつもの道が見る
    answer, updated = latest_round()
    out = {"near": len(near), "due_in": updated + HEARTBEAT - int(time.time())}
    prices = read_prices(state) if near else {}
    base_usd, native_usd = base_and_native(prices, state["unit"]) if near else (0.0, 0.0)
    big = []
    for user, _d, hf in near if base_usd > 0 and native_usd > 0 else ():
        pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
        if pair and pair["debt_usd"] >= TIMED_MIN_DEBT:
            big.append((hf, user, pair))
    out["big"] = [{"user": u, "hf": round(h / 1e18, 5), "debt_usd": round(p["debt_usd"])} for h, u, p in sorted(big, key=lambda x: x[0])[:3]]
    res["timed"] = out
    if not big or not 10 <= out["due_in"] <= HEARTBEAT + 5:
        return
    bad = {k: v for k, v in (state.get("timed_bad") or {}).items() if t0 - v < TIMED_TTL}      # 値段が下がっても割れない・売れない口座は、しばらく飛ばす
    state["timed_bad"] = bad
    big = [x for x in big if x[1] not in bad]
    if not big:
        out["why"] = "no_plan"
        return
    hf, user, pair = min(big, key=lambda x: x[0])
    c = state.get("timed_plan") or {}
    # 12-27：担保か借入の通貨が替わった・返済で上限（借入の半分）が前の量を下回ったら選び直す（前は人だけを見て、古い組のまま頼んでいた）
    if (c.get("user"), c.get("coll"), c.get("debt")) != (user, pair["coll"], pair["debt"]) or int(c["amount"]) > pair["amount"] // 2 or t0 - c["t"] > TIMED_TTL:
        low = int(answer * min(1.0, 0.9995 * 1e18 / hf))        # ちょうど割れる値段で、道と量を選ぶ
        with at(head, feed_stub(low, updated)):
            best = simulate(state, user, pair, t0, time.time() + 10, [])
            if not best:
                out["why"] = "no_plan"
                bad[user], state["timed_plan"] = t0, {}
                return
            gas, _src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        cost, net = net_usd(p_usd, gas, 230 * 10 ** 9, native_usd)
        c = state["timed_plan"] = {"user": user, "t": t0, "net_usd": round(net, 4), "gas": gas, "src": best["src"], "coll": pair["coll"], "debt": pair["debt"],
                                   "amount": str(best["amount"]), "route": best["route"], "split": best["split"],
                                   "min": str(min_profit_floor(best["profit"], p_usd, cost)), **split_info(best, pair)}
    out.update({k: c[k] for k in ("user", "net_usd", "gas", "split_bps", "repay")})
    if c["net_usd"] < TIMED_MIN_USD:
        out["why"] = "small"
        return
    route, split = [tuple(h) for h in c["route"]], c["split"] and (tuple(tuple(h) for h in c["split"][0]), c["split"][1])
    res.setdefault("intents", []).insert(0, {
        "chain": CHAIN, "opens_at": updated + HEARTBEAT, "why": f"次の値段の更新に合わせる：{user[:10]} HF {hf / 1e18:.4f}、割れれば 約 {c['net_usd']:.0f} ドル",
        "data": "0x" + liq_data(c["src"], c["coll"], c["debt"], user, int(c["amount"]), route, int(c["min"]), updated + 1, split).hex()})


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    PIN["block"] = hex(head)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "プールの資産・オラクルが読めない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    try:
        timing(state, fresh, head, t0, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "timing:" + str(e)[:120])
    try:
        timed(state, head, t0, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "timed:" + str(e)[:120])
    bad = unhealthy(state)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad}
    gone = PIN["read"] - bad_set      # 12-27：健全と読めた人だけ。読めなかった人の機会は閉じない（同じ機会を 2 回数えていた）
    for b in [b for b in eps if b in gone]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad:
        prices = read_prices(state)
        fix_unit(state, prices)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b not in gone}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        rest = SKIP_SOON_SEC if any(p.get("unread") or prices.get(p["asset"], 0) <= 0 for p in positions) else SKIP_DUST_SEC
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user] = t0 + rest
            continue
        if pair["debt_usd"] < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[user] = t0 + rest
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            if reverts and not top.startswith("rpc_"):      # 12-27：通信の失敗・時間切れだけの人は休ませない（まだ試せていない）
                skip[user] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6), **split_info(best, pair),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                    min_profit_floor(best["profit"], p_usd, cost), split=best["split"]).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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


# AaveForkLiquidator の実行後バイトコード（contracts/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80637ac26a4b11610093578063d8fbc83311610063578063d8fbc83314610201578063f04f270714610214578063fa461e3314610227578063fbfa77cf1461023a575f80fd5b80637ac26a4b146101a8578063819faf7b146101c95780638da5cb5b146101dc578063ac76aff7146101ee575f80fd5b80633ae446dd116100ce5780633ae446dd1461015c578063475054421461016f5780634ce2f7f2146101825780637a4e4ecf14610195575f80fd5b806316f0115b146100f45780631b11d0ff1461012457806331f5707214610147575b5f80fd5b600154610107906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b610137610132366004611b7c565b61024d565b604051901515815260200161011b565b61015a610155366004611bf2565b610355565b005b600954610107906001600160a01b031681565b600854610107906001600160a01b031681565b600a54610107906001600160a01b031681565b61015a6101a3366004611c39565b6103f2565b6101bb6101b6366004611c87565b610437565b60405190815260200161011b565b600754610107906001600160a01b031681565b5f54610107906001600160a01b031681565b6101bb6101fc366004611d2f565b610591565b600254610107906001600160a01b031681565b61015a610222366004611f28565b6105f8565b61015a610235366004612029565b610713565b600354610107906001600160a01b031681565b6001545f906001600160a01b0316331480159061027557506007546001600160a01b03163314155b8061028957506001600160a01b0384163014155b806102975750600454600114155b156102b557604051630d84beff60e31b815260040160405180910390fd5b5f6102ff876102c4888261208b565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f9201919091525061079392505050565b9050876001600160a01b0316816001600160a01b03161461033357604051630d84beff60e31b815260040160405180910390fd5b6103478833610342898b61208b565b6109de565b506001979650505050505050565b6002546001600160a01b0316331415806103725750600454600114155b1561039057604051630d84beff60e31b815260040160405180910390fd5b5f6103d1848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f9201919091525061079392505050565b6002549091506103ec9082906001600160a01b0316866109de565b50505050565b5f546001600160a01b0316331461041c576040516330cd747160e01b815260040160405180910390fd5b5f546104339083906001600160a01b031683610bb1565b5050565b5f80546001600160a01b03163314610462576040516330cd747160e01b815260040160405180910390fd5b6004541561048357604051633ef3337560e01b815260040160405180910390fd5b5f61049160208b018b6120a4565b6001600160a01b031663feaf968c6040518163ffffffff1660e01b815260040160a060405180830381865afa1580156104cc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104f091906120e4565b509350505050896020013581101561051b576040516351c0c40960e01b815260040160405180910390fd5b61052b60608b0160408c016120a4565b6001600160a01b031663b59589d16040518163ffffffff1660e01b81526004015f604051808303815f87803b158015610562575f80fd5b505af1925050508015610573575060015b5061058389898989898989610c76565b9a9950505050505050505050565b5f80546001600160a01b031633146105bc576040516330cd747160e01b815260040160405180910390fd5b600454156105dd57604051633ef3337560e01b815260040160405180910390fd5b6105ec88888888888888610c76565b98975050505050505050565b6003546001600160a01b0316331415806106155750600454600114155b8061062257508351600114155b1561064057604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061065357610653612130565b6020026020010151845f8151811061066d5761066d612130565b602002602001015161067f919061208b565b90505f6106a6855f8151811061069757610697612130565b60200260200101518385610793565b9050855f815181106106ba576106ba612130565b60200260200101516001600160a01b0316816001600160a01b0316146106f357604051630d84beff60e31b815260040160405180910390fd5b60035461070b9082906001600160a01b031684610bb1565b505050505050565b6005546001600160a01b03163314158061073657506005546001600160a01b0316155b806107445750600454600114155b1561076257604051630d84beff60e31b815260040160405180910390fd5b5f8085136107705783610772565b845b60065490915061078c906001600160a01b03163383610bb1565b5050505050565b604080516060808201835280825260208201525f91810182905281908190848060200190518101906107c591906121fd565b60015492975092955093509091506107e89085906001600160a01b0316896109de565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610847575f80fd5b505af1158015610859573d5f803e3d5ffd5b505060015461087592508691506001600160a01b03165f6109de565b80515115610939576040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156108c1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e591906122d8565b90505f612710836040015161ffff16836108ff91906122ef565b6109099190612306565b905080156109205761092083602001518683611335565b825161093690866109318486612325565b611335565b50505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561097d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109a191906122d8565b9050868110156109d35760405163ba0e3cc360e01b815260048101829052602481018890526044015b60405180910390fd5b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610a379161235a565b5f604051808303815f865af19150503d805f8114610a70576040519150601f19603f3d011682016040523d82523d5f602084013e610a75565b606091505b5091509150811580610aa35750805115801590610aa3575080806020019051810190610aa19190612375565b155b15610ac157604051631fa04fcd60e11b815260040160405180910390fd5b825f03610acf575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610b26919061235a565b5f604051808303815f865af19150503d805f8114610b5f576040519150601f19603f3d011682016040523d82523d5f602084013e610b64565b606091505b509092509050811580610b935750805115801590610b93575080806020019051810190610b919190612375565b155b1561078c57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610c0c919061235a565b5f604051808303815f865af19150503d805f8114610c45576040519150601f19603f3d011682016040523d82523d5f602084013e610c4a565b606091505b5091509150811580610b935750805115801590610b93575080806020019051810190610b919190612375565b5f610c82838888611391565b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610ccf573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cf391906122d8565b90505f88888887604051602001610d0d9493929190612450565b60405160208183030381529060405290508960ff165f03610db7576002546001600160a01b0316610d5157604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610d85908b908a90869060040161250e565b5f604051808303815f87803b158015610d9c575f80fd5b505af1158015610dae573d5f803e3d5ffd5b50505050610fb1565b8960ff16600103610ee9576003546001600160a01b0316610deb57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f9291506020808301908036833701905050905089825f81518110610e4157610e41612130565b60200260200101906001600160a01b031690816001600160a01b03168152505087815f81518110610e7457610e74612130565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e90610eb590309086908690899060040161253d565b5f604051808303815f87803b158015610ecc575f80fd5b505af1158015610ede573d5f803e3d5ffd5b505050505050610fb1565b8960ff16600203610f2c576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c90610d859030908c908b9087905f906004016125e2565b8960ff16600303610f98576007546001600160a01b0316610f6057604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c90610d859030908c908b9087905f906004016125e2565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610ff5573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061101991906122d8565b9050828111611028575f611032565b6110328382612325565b60095490945089906001600160a01b03808316911614801561105e57506008546001600160a01b031615155b801561106957505f82115b1561121d5750600a54604080516060810182526008546001600160a01b03908116825260056020830152909216908201819052905f906110aa908c85611564565b90505f600a5f9054906101000a90046001600160a01b03166001600160a01b031663313ce5676040518163ffffffff1660e01b8152600401602060405180830381865afa1580156110fd573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611121919061262a565b61112c90600a612725565b8c6001600160a01b031663313ce5676040518163ffffffff1660e01b8152600401602060405180830381865afa158015611168573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061118c919061262a565b61119790600a612725565b6111a190846122ef565b6111ab9190612306565b90506111b88460626122ef565b6111c38260646122ef565b1015611203578060646111d78660626122ef565b6111e19190612306565b60405163ba0e3cc360e01b8152600481019290925260248201526044016109ca565b8361120e82896122ef565b6112189190612306565b965050505b858510156112485760405163c7cdcdad60e01b815260048101869052602481018790526044016109ca565b5f60048181556040516370a0823160e01b815230918101919091526001600160a01b038316906370a0823190602401602060405180830381865afa158015611292573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112b691906122d8565b905080156112d5575f546112d59083906001600160a01b031683610bb1565b604080516001600160a01b038e811682528d81166020830152918101889052908b16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a25050505050979650505050505050565b5f5b83518110156103ec5761136484828151811061135557611355612130565b60200260200101518484611564565b915083818151811061137857611378612130565b6020908102919091010151604001519250600101611337565b5f61139c8480612733565b91505f90506113ae6020860186612733565b91505060038211806113c05750600381115b156113de5760405163c4c321d160e01b815260040160405180910390fd5b811561143a576001600160a01b0383166113f88680612733565b611403600186612325565b81811061141257611412612130565b905060600201604001602081019061142a91906120a4565b6001600160a01b03161415611451565b826001600160a01b0316846001600160a01b031614155b1561146f5760405163c4c321d160e01b815260040160405180910390fd5b805f036114ad576114866060860160408701612777565b61ffff16156114a85760405163c4c321d160e01b815260040160405180910390fd5b61078c565b8115806114cb57506114c56060860160408701612777565b61ffff16155b806114eb57506127106114e46060870160408801612777565b61ffff1610155b8061154657506001600160a01b0383166115086020870187612733565b611513600185612325565b81811061152257611522612130565b905060600201604001602081019061153a91906120a4565b6001600160a01b031614155b1561078c5760405163c4c321d160e01b815260040160405180910390fd5b5f8115806115875750826001600160a01b031684604001516001600160a01b0316145b156115a55760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156115ed573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061161191906122d8565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f0361174d578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb08308387816116985773fffd8963efd1fc6a506488495d951d5263988d2561169f565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611706573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061172a9190612792565b5050600580546001600160a01b03199081169091556006805490911690556119b0565b856020015160ff166003036118dd575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa15801561179d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906117c191906127ca565b50915091505f80846117e657826001600160701b0316846001600160701b03166117fb565b836001600160701b0316836001600160701b03165b90925090505f61180d896103e56122ef565b90508061181c846103e86122ef565b611826919061208b565b61183083836122ef565b61183a9190612306565b975061184a8a8c5f01518b610bb1565b5f808761185857895f61185b565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b1580156118bb575f80fd5b505af11580156118cd573d5f803e3d5ffd5b50505050505050505050506119b0565b856020015160ff16600503611997575f80611900885f0151888a60400151611a30565b9150915061191287895f0151886109de565b8751604051630f7c084960e21b8152600f84810b600483015283900b6024820152604481018890525f60648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b15801561196c575f80fd5b505af115801561197e573d5f803e3d5ffd5b5050505061199087895f01515f6109de565b50506119b0565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156119f8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611a1c91906122d8565b611a269190612325565b9695505050505050565b5f19805f5b6004811015611ae75760405163c661065760e01b8152600481018290526001600160a01b0387169063c661065790602401602060405180830381865afa925050508015611a9f575060408051601f3d908101601f19168201909252611a9c91810190612816565b60015b15611ae757856001600160a01b0316816001600160a01b031603611ac1578193505b846001600160a01b0316816001600160a01b031603611ade578192505b50600101611a35565b505f82600f0b1280611afb57505f81600f0b125b15611b195760405163c4c321d160e01b815260040160405180910390fd5b935093915050565b6001600160a01b0381168114611b35575f80fd5b50565b5f8083601f840112611b48575f80fd5b5081356001600160401b03811115611b5e575f80fd5b602083019150836020828501011115611b75575f80fd5b9250929050565b5f805f805f8060a08789031215611b91575f80fd5b8635611b9c81611b21565b955060208701359450604087013593506060870135611bba81611b21565b925060808701356001600160401b03811115611bd4575f80fd5b611be089828a01611b38565b979a9699509497509295939492505050565b5f805f60408486031215611c04575f80fd5b8335925060208401356001600160401b03811115611c20575f80fd5b611c2c86828701611b38565b9497909650939450505050565b5f8060408385031215611c4a575f80fd5b8235611c5581611b21565b946020939093013593505050565b5f60608284031215611c73575f80fd5b50919050565b60ff81168114611b35575f80fd5b5f805f805f805f80610140898b031215611c9f575f80fd5b611ca98a8a611c63565b97506060890135611cb981611c79565b96506080890135611cc981611b21565b955060a0890135611cd981611b21565b945060c0890135611ce981611b21565b935060e089013592506101008901356001600160401b03811115611d0b575f80fd5b611d178b828c01611c63565b92505061012089013590509295985092959890939650565b5f805f805f805f60e0888a031215611d45575f80fd5b8735611d5081611c79565b96506020880135611d6081611b21565b95506040880135611d7081611b21565b94506060880135611d8081611b21565b93506080880135925060a08801356001600160401b03811115611da1575f80fd5b611dad8a828b01611c63565b92505060c0880135905092959891949750929550565b634e487b7160e01b5f52604160045260245ffd5b604051606081016001600160401b0381118282101715611df957611df9611dc3565b60405290565b604051601f8201601f191681016001600160401b0381118282101715611e2757611e27611dc3565b604052919050565b5f6001600160401b03821115611e4757611e47611dc3565b5060051b60200190565b5f82601f830112611e60575f80fd5b81356020611e75611e7083611e2f565b611dff565b8083825260208201915060208460051b870101935086841115611e96575f80fd5b602086015b84811015611eb25780358352918301918301611e9b565b509695505050505050565b5f82601f830112611ecc575f80fd5b81356001600160401b03811115611ee557611ee5611dc3565b611ef8601f8201601f1916602001611dff565b818152846020838601011115611f0c575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611f3b575f80fd5b84356001600160401b0380821115611f51575f80fd5b818701915087601f830112611f64575f80fd5b81356020611f74611e7083611e2f565b82815260059290921b8401810191818101908b841115611f92575f80fd5b948201945b83861015611fb9578535611faa81611b21565b82529482019490820190611f97565b98505088013592505080821115611fce575f80fd5b611fda88838901611e51565b94506040870135915080821115611fef575f80fd5b611ffb88838901611e51565b93506060870135915080821115612010575f80fd5b5061201d87828801611ebd565b91505092959194509250565b5f805f806060858703121561203c575f80fd5b843593506020850135925060408501356001600160401b0381111561205f575f80fd5b61206b87828801611b38565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561209e5761209e612077565b92915050565b5f602082840312156120b4575f80fd5b81356120bf81611b21565b9392505050565b805169ffffffffffffffffffff811681146120df575f80fd5b919050565b5f805f805f60a086880312156120f8575f80fd5b612101866120c6565b9450602086015193506040860151925060608601519150612124608087016120c6565b90509295509295909350565b634e487b7160e01b5f52603260045260245ffd5b5f82601f830112612153575f80fd5b81516020612163611e7083611e2f565b82815260609283028501820192828201919087851115612181575f80fd5b8387015b858110156121e15781818a03121561219b575f80fd5b6121a3611dd7565b81516121ae81611b21565b8152818601516121bd81611c79565b818701526040828101516121d081611b21565b908201528452928401928101612185565b5090979650505050505050565b61ffff81168114611b35575f80fd5b5f805f8060808587031215612210575f80fd5b845161221b81611b21565b602086015190945061222c81611b21565b604086015190935061223d81611b21565b60608601519092506001600160401b0380821115612259575f80fd5b908601906060828903121561226c575f80fd5b612274611dd7565b825182811115612282575f80fd5b61228e8a828601612144565b8252506020830151828111156122a2575f80fd5b6122ae8a828601612144565b602083015250604083015192506122c4836121ee565b604081019290925250939692955090935050565b5f602082840312156122e8575f80fd5b5051919050565b808202811582820484141761209e5761209e612077565b5f8261232057634e487b7160e01b5f52601260045260245ffd5b500490565b8181038181111561209e5761209e612077565b5f5b8381101561235257818101518382015260200161233a565b50505f910152565b5f825161236b818460208701612338565b9190910192915050565b5f60208284031215612385575f80fd5b815180151581146120bf575f80fd5b5f808335601e198436030181126123a9575f80fd5b83016020810192503590506001600160401b038111156123c7575f80fd5b606081023603821315611b75575f80fd5b8183525f60208085019450825f5b858110156124455781356123f981611b21565b6001600160a01b039081168852828401359061241482611c79565b60ff8216858a0152604091508184013561242d81611b21565b169088015260609687019691909101906001016123e6565b509495945050505050565b6001600160a01b038581168252848116602083015283166040820152608060608201525f61247e8380612394565b6060608085015261249360e0850182846123d8565b9150506124a36020850185612394565b848303607f190160a08601526124ba8382846123d8565b9250505060408401356124cc816121ee565b61ffff1660c0939093019290925250949350505050565b5f81518084526124fa816020860160208601612338565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61253460608301846124e3565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b8181101561258a57855185168352948301949183019160010161256c565b505085810360408701528751808252908201935091508087015f5b838110156125c1578151855293820193908201906001016125a5565b5050505082810360608401526125d781856124e3565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90612614908301856124e3565b905061ffff831660808301529695505050505050565b5f6020828403121561263a575f80fd5b81516120bf81611c79565b600181815b8085111561267f57815f190482111561266557612665612077565b8085161561267257918102915b93841c939080029061264a565b509250929050565b5f826126955750600161209e565b816126a157505f61209e565b81600181146126b757600281146126c1576126dd565b600191505061209e565b60ff8411156126d2576126d2612077565b50506001821b61209e565b5060208310610133831016604e8410600b8410161715612700575081810a61209e565b61270a8383612645565b805f190482111561271d5761271d612077565b029392505050565b5f6120bf60ff841683612687565b5f808335601e19843603018112612748575f80fd5b8301803591506001600160401b03821115612761575f80fd5b6020019150606081023603821315611b75575f80fd5b5f60208284031215612787575f80fd5b81356120bf816121ee565b5f80604083850312156127a3575f80fd5b505080516020909101519092909150565b80516001600160701b03811681146120df575f80fd5b5f805f606084860312156127dc575f80fd5b6127e5846127b4565b92506127f3602085016127b4565b9150604084015163ffffffff8116811461280b575f80fd5b809150509250925092565b5f60208284031215612826575f80fd5b81516120bf81611b2156fea26469706673582212206f85f3c764e4837430026ef04ee6a07212b73314700df3de40d1d81f8e8b97b064736f6c63430008180033"
