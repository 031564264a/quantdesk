"""fb_liq_monolith_eth：Ethereum の Monolith（だれでも作れる「担保 1 つ・自前のステーブル 1 つ」の貸し借り。工場 2 つ）で、割れた借り手を清算する paper の単位。

作り手：builder（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-ethereum-monolith-swanusd-liquidation.md）：送り主 0xf878d9fcfe07af1963dc16d5d44eb16211a40031、
  契約 0x71b137a93a325a93552eb0e9ba9091df1ff9a8e4（関数 0x8b674b1d）。
    取引 0x300cde0d1045ccf0dc1cfe6aa3f8147e6af2c798b71007f693cbedd1156c6a8c（ブロック 26563902、1,501 SwanUSD）
    取引 0x1b2a5507c2c087f8e616c24c36fa4f14c48ddb4cb0550b0a73aabd59243a2ad9（ブロック 26564087、1,701＋1,401 SwanUSD）
  道：Morpho のフラッシュローンで USDC → 1:1 の窓口で USDS → Lender の buy で SwanUSD → Lender の liquidate → wstETH を Uniswap v3 で WETH → 要る分だけ USDC → 返済。
この単位の契約（live/Contract.sol）も同じ道。利益は WETH で残り、同じ取引で owner に渡る。
作り手への払い：利益の 30%（相手が払った割合は、作り手への払い ÷ 契約に残った ETH で 7%・25%・23%。それより少し上）。契約がガス代の 1.5 倍を owner に残すように減らす。

確かめたこと（公開ノード xrpc.cl の過去の状態。12-23 20:28〜20:35。契約を state override で仮置きした eth_call。ガス代と作り手への払いの前）：
  2 人まとめた形で、相手の取引の 1 つ前のブロック +0.04076・2 つ前 +0.04174・3 つ前 +0.01157 WETH、4 つ前は赤字で取り消し。1 人の形で、1 つ前 +0.00692 WETH、2 つ前は取り消し。
  この単位の look() をそのまま 1 つ前のブロックで動かした試算（ガス代と作り手への払いの後、未実現）：26564086 で 2 人 +17.02 ドル（ガス 20.24）、26563901 で 1 人 +4.95 ドル。
  Lender は借金より多く返そうとすると借金までしか受け取らない（余りが出る → 契約は取り消す）ので、返す額は切り捨てて少し下にする。端数の借金が残るのは通る。
  1 回に返せるのは「借金の 1/4 か 10,000 の大きい方」まで（1/4 は、値段を下げた試しで 161,778 のうち 40,445 だけ受け取られたことから。10,000 は MIN_LIQUIDATION_DEBT()）。
正直な見通し：直近 約 130 万ブロックのうち読めた 110 万ブロックのログで、wstETH の市場の清算は 10 件（約 1,000〜10,000 ドル、全部この相手）。1 件の残りは 10〜60 ドル。大口（161,778・125,088）は wstETH が約 24% 下がるまで割れない。
対象外：sINV（invUSD。12 月に 3 件の清算あり、売り場が Uniswap v3 の直のプールに見つからなければ no_route に数えるだけ）、PDR（値段が 10.0 固定。売り場なし）。
他人の利益は est_net_usd に数えない。est_net_usd は試算（未実現）。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_monolith_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

EARNERS = ("0xf878d9fcfe07af1963dc16d5d44eb16211a40031", "0x71b137a93a325a93552eb0e9ba9091df1ff9a8e4")
EVIDENCE_TXS = ("0x300cde0d1045ccf0dc1cfe6aa3f8147e6af2c798b71007f693cbedd1156c6a8c", "0x1b2a5507c2c087f8e616c24c36fa4f14c48ddb4cb0550b0a73aabd59243a2ad9")
FACTORIES = ("0x6d961c9dcf1ad73566822ba4b087892e3839b849", "0xc68f3e777f28c52ff9db0276a14f59d96aa2f931")
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
PSM = "0xa188eec8f81263234da3622a406892f3d630f98c"             # USDC → USDS（証拠の取引と同じ窓口。sellGem）
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
USDS = "0xdc035d45d973e3ec169d2276ddab16f1e407384f"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
USDC_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"       # Uniswap v3 の USDC/WETH 0.05%（証拠の取引と同じ）
UNI_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
UNI_FEES = (100, 500, 3000)
MID_MIN = {WETH: 20 * 10 ** 18, USDC: 50_000 * 10 ** 6, USDT: 50_000 * 10 ** 6, WBTC: 10 ** 8}      # 売る先のプールに要る最低の残高
ETH_FEED = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"        # Chainlink の ETH / USD
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 12-23 に PositionAdjusted のログから拾い、getDebtOf で借金を確かめた人（古いログが読めないときの備え。SwanUSD の借金の 99.7%、invUSD の 100%）
SEED_USERS = {
    "0x4ed5c72816abc1b67ac31ddabe31cff4a8c56a15": (
        "0x000000e28faa823d5b53ff6c2922c28335840375",
        "0x0987eeb9ccb6306c097938f03a59eafb17298789",
        "0x3e258aae11d7ea394b2eb1176ccd54d9eb83861b",
        "0x3fe2461f7cb328629f2924993c6218748c740c83",
        "0x495886947eace9788360f46be55c758f92ecd074",
        "0x571ebd4c979f1725593bfb129a24d595d6adfc23",
        "0x5eeed4e355efa76d706e8790e3fe5a637cbe511c",
        "0x62dfa6eba6a34e55c454894dd9b3e688f88cb09b",
        "0x6330cdfe9ab3b9f9600f61f9ef5c06477bfd8d58",
        "0x6ee5bef0c49154f89749ab4057683da6f4429331",
        "0x72c7d3aacca03d6d679558d9461232b0940f7e2d",
        "0x72f4a88f11a902deebe698d811ecb254aa0a4bbb",
        "0x91e8357d8ee819024b43bed47d8e6f7daad339d8",
        "0xa426bfdda22814a691fabcb44dcbe696b0fd16d8",
        "0xa6c427e695a12c111e70709a675ad4ae5d5f5a69",
        "0xa8c2d5698334dcdcbbb04f25c5bc8d8301a9a660",
        "0xada66e3d530fb2febab1da1e6a1b0404b922a6e2",
        "0xcdfaf9e5004df3b14d0ba06feb45a7aa4da08db9",
        "0xd9bb597fbfa363b76629451d7bcbdf7250204616",
        "0xdd426b8907c3a7ddba8205813537c97475a598b5",
        "0xe80a0a301d4affc9527d9093c645c6920ffeae1d",
        "0xeab5b236d05545ef7e1671902ca8fffa194c1d3a",
        "0xeb4576fe753dab07635c0bb6c8f0a355e1db5d31",
        "0xf46e183e8b010cfdebe57a50064149e65504c2bf",
        "0xfb2e6733f50ef663c5f5dab751677e8e02f4d098",
    ),
    "0xf8b349da9244253288f6853835e6582955fd49c9": (
        "0x009d13e9bec94bf16791098ce4e5c168d27a9f07",
        "0x0447d8b00a82e973149c8414d1830e272b2c782f",
        "0x34a7a276ed77c6fe866c75bbc8d79127c4e14a09",
        "0x3a2a201cd7ac1685409fb5a8b395cd827e83af98",
        "0x5eeed4e355efa76d706e8790e3fe5a637cbe511c",
        "0x759a159d78342340ebacffb027c05910c093f430",
        "0x95a0dae2c7c5a6324f5d6e6d276cd0cddb9542de",
        "0x9c0d1f4a029c46265831d120dee9cdc72f0ab3c3",
    ),
    "0xc311f96f4872346713ac61be34784d01145b3255": (
        "0xef939afe90e787080c261451e732ede5fc7186ff",
    ),
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1a7"        # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"       # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

LENDERS_TTL, ROUTES_TTL = 86_400, 6 * 3600
LENDERS_RETRY = 600           # 12-27：一覧に読めない所があった時、次に読み直すまで
SENT_MAX = 200
LOG_CHUNK, MIN_CHUNK = 5_000, 100
FWD_CHUNKS, BACK_CHUNKS = 4, 6
BACK_MAX = 1_200_000
HOLE_AFTER = 8                # 同じ所で続けてこの回数読めなければ、穴として記録して先へ進む
MC_CHUNK = 100
ALL_SEC = 600                 # 全員の借金と担保を読み直す間隔。値段は毎回読む
NEAR = 0.90                   # 割れる割合のこの倍より上の人は毎回読み直す
MAX_ITEMS = 8
SIM_GAS = 16_000_000
BATCH_GAS = 40_000_000
GAS_FIRST, GAS_NEXT = 1_150_000, 150_000      # 契約の GAS_ALLOW・GAS_MORE と同じ（eth_estimateGas は 1 件で 1,085,393）
BID_BPS = 3000
FLOOR_X = 1.5                 # 利益がガス代の何倍なら依頼を出すか（minProfit の下限も同じ）
RESEND_SEC = 60
REHEARSE_SEC = 3_600
WAD = 10 ** 18

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_ADJ = "0x" + kec(b"PositionAdjusted(address,int256,int256)").hex()              # 借り手は topic1（12-23 に実際のログで確かめた）
T_LIQ = "0x" + kec(b"Liquidated(address,address,uint256,uint256)").hex()          # 借り手・呼んだ人は topic、data は 返した額・担保
LIQ_TYPES = ["address", "address[]", "uint256[]", "uint256", "(address,address)[]", "uint256", "uint256"]
S_LIQUIDATE = sel("liquidate(address,address[],uint256[],uint256,(address,address)[],uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_DEBT, S_COLL = sel("getDebtOf(address)"), sel("collateralBalances(address)")
S_PRICE, S_CF, S_MINLIQ = sel("getCollateralPrice()"), sel("collateralFactor()"), sel("MIN_LIQUIDATION_DEBT()")
S_COIN, S_COLLATERAL, S_ASSET, S_FEED = sel("coin()"), sel("collateral()"), sel("psmAsset()"), sel("feed()")
S_FREE, S_PAID = sel("totalFreeDebt()"), sel("totalPaidDebt()")
S_LEN, S_DEPLOYMENTS = sel("deploymentsLength()"), sel("deployments(uint256)")
S_BALANCE, S_V3POOL, S_ANSWER = sel("balanceOf(address)"), sel("getPool(address,address,uint24)"), sel("latestAnswer()")
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadInput()").hex(): ("sim_revert_input", "BadInput"),
    "0x" + sel("Leftover(address,uint256)").hex(): ("sim_revert_leftover", "Leftover"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("PayFailed()").hex(): ("sim_revert_protocol", "PayFailed"),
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


def call(to, data, frm=None, override=None, gas=None, gas_price=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    if gas_price:
        tx["gasPrice"] = hex(gas_price)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def too_heavy(e):
    m = str(e).lower()
    return "out of gas" in m or "gas required exceeds" in m


def _mc_part(part):
    try:
        return list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part])))[0])
    except RpcError as e:
        if len(part) > 1 and too_heavy(e):       # 重すぎたら半分に割って読み直す
            h = len(part) // 2
            return _mc_part(part[:h]) + _mc_part(part[h:])
        raise


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]])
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
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if too_heavy(e):
        return "sim_too_heavy", "out_of_gas"
    if "insufficient liquidatable debt" in str(e):
        return "sim_revert_healthy", "insufficient_liquidatable_debt"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def dry_override(owner=None):
    """未デプロイの契約を仮のアドレスに置く state override（slot 0〜6 は constructor の引数の順）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    vals = (owner or DRY_OWNER, MORPHO, PSM, USDC, USDS, WETH, USDC_POOL)
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(i): word(a) for i, a in enumerate(vals)}}}


def liq_data(lender, users, repays, borrow, route, min_profit=0, bid=0):
    """本番で送るのと同じ calldata。route は [(pool, tokenOut), ...]（担保 → WETH。担保が WETH なら空）。"""
    return S_LIQUIDATE + encode(LIQ_TYPES, [lender, users, repays, borrow, [tuple(h) for h in route], min_profit, bid])


def gas_guess(n):
    return GAS_FIRST + GAS_NEXT * (n - 1)


def split_profit(gross, n, gas_price):
    """契約の _bid と同じ分け方（wei）。→ (作り手に払う額, owner に残る額。ガス代の前)"""
    need = gas_price * gas_guess(n) * 3 // 2
    pay = min(gross * BID_BPS // 10_000, max(0, gross - need))
    return pay, gross - pay


def min_profit_floor(gross, cost_wei):
    """本番の minProfit（wei）。試算の利益の半分と、ガス代の 1.5 倍の大きい方。利益がガス代の 1.5 倍に届かない依頼は出さない。"""
    return max(1, gross // 2, int(cost_wei * FLOOR_X) + 1)


# ---------- 市場 ----------

def load_lenders(state, now):
    """工場の一覧から Lender を全部読む（1 日 1 回）。ステーブルの買い口が USDC か USDS のものだけが対象。"""
    if state.get("lenders") and now - state.get("lenders_t", 0) < LENDERS_TTL:
        return
    ns, old = multicall([(f, S_LEN) for f in FACTORIES]), state.get("lenders", {})
    got = multicall([(f, S_DEPLOYMENTS + encode(["uint256"], [i])) for f, (ok, r) in zip(FACTORIES, ns) if ok and len(r) >= 32 for i in range(min(word_int(r), 200))])
    ids = [word_addr(r) for ok, r in got if ok and len(r) >= 32]
    # 12-27：前は読めない工場の件数を 0 とみなし、その工場の貸し手が 1 日消えた。読めない所がある回は前の一覧の貸し手を残し、早めに読み直す
    whole = all(ok and len(r) >= 32 for ok, r in ns + got)
    if not whole:
        ids += [x for x in old if x not in ids]
    if not ids:
        raise ValueError("market_config_bad")
    sels = (S_COIN, S_COLLATERAL, S_ASSET, S_CF, S_MINLIQ, S_FEED)
    rows = multicall([(x, s) for x in ids for s in sels])
    out = {}
    for k, x in enumerate(ids):
        part = rows[len(sels) * k:len(sels) * (k + 1)]
        if not all(ok and len(r) >= 32 for ok, r in part):
            whole = False
            if x in old:
                out[x] = old[x]
            continue
        v = [r for _, r in part]
        out[x] = {"coin": word_addr(v[0]), "coll": word_addr(v[1]), "asset": word_addr(v[2]), "cf": word_int(v[3]), "min": word_int(v[4]), "feed": word_addr(v[5])}
    new = [x for x in out if x not in old]
    if old and new:                # 新しい Lender の古いログを読む
        state["back"], state["holes"] = state.get("fwd", state.get("back")), []
    state["lenders"], state["lenders_t"] = out, now if whole else now - LENDERS_TTL + LENDERS_RETRY


def usable(m):
    return m["asset"] in (USDC, USDS)


def best_pool(a, b):
    """a を売って b を受け取るプール。b の残高がいちばん多いプールの 2 割以上を持つものの中で、手数料がいちばん安いもの。"""
    qs = [(UNI_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [a, b, f])) for f in UNI_FEES]
    ps = [word_addr(r[:32]) for ok, r in multicall(qs) if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO]      # 手数料の安い順
    if not ps:
        return None
    bal = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in multicall([(b, S_BALANCE + addr_word(p)) for p in ps])]
    return next((p for p, n in zip(ps, bal) if n >= max(MID_MIN[b], max(bal) // 5)), None)


def find_routes(coll):
    """担保 → WETH の道：直接と、USDC・USDT・WBTC を 1 回はさむもの。"""
    if coll == WETH:
        return [[]]
    p = best_pool(coll, WETH)
    out = [[[p, WETH]]] if p else []
    for mid in (USDC, USDT, WBTC):
        if mid == coll:
            continue
        p1 = best_pool(coll, mid)
        p2 = best_pool(mid, WETH) if p1 else None
        if p1 and p2:
            out.append([[p1, mid], [p2, WETH]])
    return out


def routes_of(state, coll, now):
    r = state.setdefault("routes", {}).get(coll)
    if not r or now - r["t"] > ROUTES_TTL:
        r = state["routes"][coll] = {"t": now, "r": find_routes(coll)}
    return r["r"]


# ---------- 借り手 ----------

def get_logs(state, frm, to):
    return rpc("eth_getLogs", [{"address": sorted(state["lenders"]), "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_ADJ, T_LIQ]]}], 30) or []


def add_user(state, lender, user):
    state.setdefault("users", {}).setdefault(lender, {}).setdefault(user, None)      # None：まだ借金と担保を読んでいない


def scan(state, head, res):
    """借り手を集める。新しい側と古い側。→ 新しい側で見えた清算"""
    for lender, us in SEED_USERS.items():
        for x in us:
            add_user(state, lender, x)
    if "fwd" not in state:
        state["fwd"] = state["back"] = head
        state["back_floor"] = max(0, head - BACK_MAX)
    fresh = []

    def take(lo, hi, new):
        for lg in get_logs(state, lo, hi):
            lender, t = lg["address"].lower(), lg["topics"]
            user = "0x" + t[1][-40:].lower()
            add_user(state, lender, user)
            if new:
                state["users"][lender][user] = None           # 動いた人は読み直す
                if t[0] == T_LIQ:
                    fresh.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "by": "0x" + t[2][-40:].lower(),
                                  "lender": lender, "user": user, "repaid": round(word_int(bytes.fromhex(lg["data"][2:])) / WAD, 4)})

    def shrink(e):
        state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2) if rpc_kind(e) == "rpc_range" else state.get("chunk", LOG_CHUNK)
    try:
        for _ in range(FWD_CHUNKS):
            if state["fwd"] > head:
                break
            hi = min(state["fwd"] + state.get("chunk", LOG_CHUNK) - 1, head)
            take(state["fwd"], hi, True)
            state["fwd"] = hi + 1
    except Exception as e:  # noqa: BLE001
        shrink(e)
        fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])

    def back_range():
        hi = state["back"] - 1
        return max(state["back_floor"], hi - state.get("chunk", LOG_CHUNK) + 1), hi
    try:
        for _ in range(BACK_CHUNKS):
            lo, hi = back_range()
            if hi < lo:
                break
            take(lo, hi, False)
            state["back"], state["back_fail"] = lo, 0
    except Exception as e:  # noqa: BLE001
        shrink(e)
        state["back_fail"] = state.get("back_fail", 0) + 1
        res["back_error"] = str(e)[:120]             # 古い側は後で読み直すので errors には数えない
        if state["back_fail"] >= HOLE_AFTER:
            lo, hi = back_range()
            state["holes"] = (state.get("holes", []) + [[lo, hi]])[-200:]
            state["back"], state["back_fail"] = lo, 0
    if state["back"] <= state["back_floor"] and state.get("holes"):      # 一周したら穴を 1 つずつ読み直す
        lo, hi = state["holes"][0]
        try:
            take(lo, hi, False)
            state["holes"].pop(0)
        except Exception:  # noqa: BLE001
            state["holes"].append(state["holes"].pop(0))
    return fresh


def read_prices(state):
    """Lender ごとの (値段, 清算してよいか)。値段 × 担保 ÷ 1e18 がステーブルの量になる。"""
    ids = [x for x, m in state["lenders"].items() if usable(m)]
    out = {}
    for x, (ok, r) in zip(ids, multicall([(x, S_PRICE) for x in ids])):
        if ok and len(r) >= 96:
            out[x] = (word_int(r), word_int(r, 2) == 1)
    return out


def ltv(pos, price):
    """担保に対する借金の割合。担保が 0 なら None。"""
    return pos[0] * WAD / (pos[1] * price) if pos and pos[1] and price else None


def read_users(state, prices, now):
    """借金と担保：割れる手前の人・まだ読んでいない人は毎回、全員は 10 分に 1 回。"""
    everyone = now - state.get("all_t", 0) > ALL_SEC
    want = []
    for lender, us in state.get("users", {}).items():
        m = state["lenders"].get(lender)
        if not m or lender not in prices:
            continue
        for x, pos in us.items():
            r = ltv(pos, prices[lender][0])
            if everyone or pos is None or (r is not None and r > NEAR * m["cf"] / 1e4):
                want.append((lender, x))
    got = multicall([(lender, s + addr_word(x)) for lender, x in want for s in (S_DEBT, S_COLL)])
    for k, (lender, x) in enumerate(want):
        (a, d), (b, c) = got[2 * k], got[2 * k + 1]
        if a and b and len(d) >= 32 and len(c) >= 32:
            state["users"][lender][x] = [word_int(d), word_int(c)]
    if everyone:
        state["all_t"] = now
    return len(want)


def broken(state, prices):
    """割れている人：{lender: [(user, 借金)]}。担保の無い人（貸し倒れ）は除く。"""
    out = {}
    for lender, (price, allowed) in prices.items():
        cf = state["lenders"][lender]["cf"] / 1e4
        for x, pos in state.get("users", {}).get(lender, {}).items():
            r = ltv(pos, price)
            if allowed and r is not None and r > cf:
                out.setdefault(lender, []).append((x, pos[0]))
    return {k: sorted(v, key=lambda y: -y[1]) for k, v in out.items()}


# ---------- 試算 ----------

def chunk_of(debt, least):
    """1 回に返せる上限：借金の 1/4 と least（MIN_LIQUIDATION_DEBT）の大きい方。借金まで。"""
    return min(debt, max(debt // 4, least))


def rounds(user, debt, least, n):
    """同じ人を n 回まで続けて返す並び。"""
    out = []
    while debt > 0 and len(out) < n:
        c = chunk_of(debt, least)
        out.append((user, c))
        debt -= c
    return out


def plans(rows, least):
    """[(借り手の並び, 返す額の並び, 借りる USDC)]。全員 1 回ずつ・1 人ずつ・続けて何回か・一部だけ。"""
    alone = [rounds(x, d, least, 1) for x, d in rows[:MAX_ITEMS]]
    cand = [[r for a in alone for r in a]] + alone
    for x, d in rows[:3]:
        cand += [rounds(x, d, least, n) for n in (2, 4) if chunk_of(d, least) < d]
        c = chunk_of(d, least)
        cand += [[(x, c // k)] for k in (2, 4) if c // k >= 1_000 * WAD]
    out, seen = [], set()
    for c in cand:
        key = tuple(c)
        borrow = sum(r for _, r in c) // 10 ** 12      # 切り捨て：借金より多く返そうとすると余って取り消しになる
        if key in seen or borrow <= 0:
            continue
        seen.add(key)
        out.append(([x for x, _ in c], [r for _, r in c], borrow))
    return out


def job_gas(j):
    return int(1.5 * gas_guess(len(j[1])))


def sim_batch(jobs, extra=None):
    """[(lender, 借り手, 返す額, USDC, 道)] を 1 回の eth_call でまとめて試す。最低利益を届かない値にすると、契約は NotEnoughProfit(利益, 最低) で
    取り消して状態が元に戻るので、互いに影響しない（Multicall3 を仮の owner にする）。→ [利益（wei） か 理由の名前]"""
    calls = [(DRY_ADDR, liq_data(*j, 2 ** 255)) for j in jobs]
    raw = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]), override={**dry_override(MULTICALL3), **(extra or {})},
               gas=sum(job_gas(j) for j in jobs) + 2_000_000)
    out = []
    for ok, b in decode(["(bool,bytes)[]"], raw)[0]:
        b = bytes(b)
        name = REVERT_KIND.get("0x" + b[:4].hex(), ("", None))[1]
        if name is None:
            name = "insufficient_liquidatable_debt" if b"insufficient liquidatable debt" in b else "0x" + b[:4].hex() if b else "revert_no_data"
        out.append(word_int(b[4:]) if not ok and name == "NotEnoughProfit" and len(b) >= 68 else "ok?" if ok else name)
    if len(out) != len(jobs):
        raise ValueError("batch_size")
    return out


def sim_split(jobs, extra=None):
    """まとめた試算のガスが多すぎると断られたら、半分ずつに分けて試す。"""
    try:
        return sim_batch(jobs, extra)
    except Exception as e:  # noqa: BLE001
        if len(jobs) < 2 or "gas" not in str(e).lower():
            raise
        h = len(jobs) // 2
        return sim_split(jobs[:h], extra) + sim_split(jobs[h:], extra)


def batches(jobs):
    out, used = [], BATCH_GAS + 1
    for j in jobs:
        g = job_gas(j)
        if used + g > BATCH_GAS:
            out.append([])
            used = 0
        out[-1].append(j)
        used += g
    return out


def search(state, lender, rows, now, gas_price, extra=None):
    """→ (ガス代の後でいちばん残る案 or None, 失敗の名前の数)"""
    m, whys = state["lenders"][lender], {}
    routes = routes_of(state, m["coll"], now)
    if not routes:
        return None, {"no_route": 1}
    jobs = [(lender, us, rs, borrow, route) for us, rs, borrow in plans(rows, m["min"]) for route in routes]
    got = [x for part in batches(jobs) for x in sim_split(part, extra)]
    best = None
    for (_, us, rs, borrow, route), p in zip(jobs, got):
        if isinstance(p, str):
            whys[p] = whys.get(p, 0) + 1
            continue
        rank = split_profit(p, len(us), gas_price)[1] - gas_guess(len(us)) * gas_price
        if best is None or rank > best["rank"]:
            best = {"rank": rank, "profit": p, "lender": lender, "users": us, "repays": rs, "borrow": borrow, "route": route}
    return best, whys


def best_data(b, min_profit, bid=BID_BPS):
    return liq_data(b["lender"], b["users"], b["repays"], b["borrow"], b["route"], min_profit, bid)


def measure_gas(b, gas_price):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + best_data(b, 0).hex(), "gasPrice": hex(gas_price)}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", {**dry_override(), DRY_OWNER: {"balance": hex(10 ** 24)}}]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return gas_guess(len(b["users"])), "fallback"


def prices_eth():
    """ETH のドル価格と、いまのガス価格（最新のブロックの base fee より下にはしない）。"""
    eth = word_int(call(ETH_FEED, S_ANSWER)) / 1e8
    base = int((rpc("eth_getBlockByNumber", ["latest", False]) or {}).get("baseFeePerGas") or "0x0", 16)
    return eth, max(base, int(rpc("eth_gasPrice", []), 16))


def look(state, lender, rows, now, res):
    """割れた人がいる市場の 1 回分。"""
    row = {"lender": lender[:10], "block": res.get("head"), "n_broken": len(rows), "debt": round(sum(d for _, d in rows) / WAD, 2), "net_usd": None}
    eth, gp = prices_eth()
    if not 100 < eth < 100_000 or gp <= 0:
        fail(res, "price_unreliable", "ETH の価格かガス価格が読めない")
        return row
    best, row["why"] = search(state, lender, rows, now, gp)
    if not best:
        for k in row["why"]:
            fail(res, "sim_revert_healthy" if k == "insufficient_liquidatable_debt" else "sim_negative" if k == "NotEnoughProfit" else "sim_revert_protocol", k)
        return row
    gas, src = measure_gas(best, gp)
    cost, p = gas * gp, best["profit"]
    pay, kept = split_profit(p, len(best["users"]), gp)
    usd = lambda w: round(w / WAD * eth, 4)  # noqa: E731
    net = usd(kept - cost)
    row.update({"gross_usd": usd(p), "pay_usd": usd(pay), "gas_usd": usd(cost), "gas": gas, "gas_src": src, "net_usd": net, "n": len(best["users"]),
                "borrow_usd": round(best["borrow"] / 1e6, 2), "hops": len(best["route"])})
    res["opportunities"] += 1
    if p < FLOOR_X * cost or net <= 0:
        fail(res, "sim_negative")
        return row
    # 本番で送るのと同じ取引（最低利益・作り手への払い・ガス価格つき）をもう一度だけ試す
    data = best_data(best, min_profit_floor(p, cost))
    try:
        call(DRY_ADDR, data, frm=DRY_OWNER, override={**dry_override(), DRY_OWNER: {"balance": hex(10 ** 24)}}, gas=SIM_GAS, gas_price=gp)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        fail(res, kind, "final:" + name)
        return {**row, "final": name, "net_usd": None}
    res["sim_positive_now"] = 1
    seen = state.setdefault("seen", {})
    keys = [lender + x for x in dict.fromkeys(best["users"])]
    if not any(k in seen for k in keys):              # 同じ借り手は 1 回だけ数える
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    for k in keys:
        seen.setdefault(k, {"block": res.get("head", 0), "net": net, "race": "unknown"})
    key = lender + ":" + ",".join(best["users"])      # 12-27：前は先頭 200 文字（約 4 人半）で、後ろの人だけ違う組を「出した」とみなした
    sent, owed = state.setdefault("sent", {}), sum(d for x, d in rows if x in best["users"])
    old = sent.get(key)
    if old and (now - old[0] < RESEND_SEC or (owed >= old[2] and p < 1.2 * old[1])):      # 借金が減ったか利益が 1.2 倍のときだけ出し直す
        return row
    sent.pop(key, None)
    sent[key] = [now, p, owed]
    while len(sent) > SENT_MAX:                       # 古い順に忘れる
        sent.pop(next(iter(sent)))
    res.setdefault("intents", []).append({
        "chain": CHAIN, "why": f"Monolith {lender[:10]} {len(best['users'])} 件 {best['borrow'] / 1e6:.0f} USDC 利益 {usd(p):.2f} 作り手へ {usd(pay):.2f} 純益 {net:.2f} ドル（試算）",
        "data": "0x" + data.hex()})
    return row


def judge_race(state, fresh):
    """うちが黒字と見たブロックの次より後に他人が取っていれば won_race（先に出せていた）、そうでなければ lost_race。"""
    for x in fresh:
        k = x["lender"] + x["user"]
        s = state.setdefault("seen", {}).get(k)
        if s is None or s["race"] != "unknown":
            state["seen"][k + ":" + x["tx"][:12]] = {"block": None, "race": "lost_race", "taken": x["block"], "by": x["by"], "tx": x["tx"]}
        else:
            s.update({"race": "won_race" if x["block"] > s["block"] + 1 else "lost_race", "taken": x["block"], "by": x["by"], "tx": x["tx"]})
            state["seen"][k + ":" + x["tx"][:12]] = state["seen"].pop(k)      # 次に割れたときは新しい機会として数える
    while len(state.get("seen", {})) > 500:
        state["seen"].pop(next(iter(state["seen"])))


def rehearse(state, prices, now):
    """予行：借金の多い順に、値段の出どころを「その人がちょうど割れて 1.5% 深い」値に差し替え、本物の売り場まで通るかを見る。
    売り場は今の値段のままなので利益は大きく出すぎる。額は出さず、通ったかだけを残す。成績には数えない。"""
    out = []
    for lender, (_, allowed) in prices.items():
        m = state["lenders"][lender]
        rows = sorted(((x, p) for x, p in state["users"].get(lender, {}).items() if p and p[0] and p[1]), key=lambda y: -y[1][0])[:1]
        if not rows or not routes_of(state, m["coll"], now):
            continue
        (x, (debt, coll)), = rows
        price = int(debt * WAD / coll / (m["cf"] / 1e4 + 0.015))
        extra = {m["feed"]: {"code": STUB, "stateDiff": {"0x" + "0" * 64: "0x" + price.to_bytes(32, "big").hex()}}}
        best, whys = search(state, lender, [(x, debt)], now, 0, extra)
        out.append({"lender": lender[:10], "debt": round(debt / WAD), "ok": bool(best), "borrow_usd": round(best["borrow"] / 1e6) if best else None, "why": whys})
    return out


def _step(state, res):
    t0 = time.time()
    head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    try:
        load_lenders(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Monolith の工場が読めない")
        res["errors"] += 1
        return
    fresh = scan(state, head, res)
    prices = read_prices(state)
    if not prices:
        fail(res, "rpc_denied", "値段が 1 つも読めない")
        return
    n_read = read_users(state, prices, t0)
    todo = {}
    for lender, rows in broken(state, prices).items():
        if routes_of(state, state["lenders"][lender]["coll"], t0):
            todo[lender] = rows
        else:                              # 売り場の無い担保（PDR など）は数えるだけ
            res["broken_no_route"] = res.get("broken_no_route", 0) + len(rows)
    log = state.setdefault("watch_log", [])
    for lender, rows in todo.items():
        try:
            log.append(look(state, lender, rows, t0, res))
        except Exception as e:  # noqa: BLE001
            fail(res, classify_revert(e)[0], "look:" + str(e)[:120])
    judge_race(state, fresh)           # 先に見た・後に見たの判定は、この回の試算を記録してから
    if not todo:
        fail(res, "no_opportunity")
        if t0 - state.get("rehearse_t", 0) > REHEARSE_SEC:
            state["rehearse_t"] = t0
            try:
                state["rehearsal"] = {"t": int(t0), "rows": rehearse(state, prices, t0)}
            except Exception as e:  # noqa: BLE001
                state["rehearsal"] = {"t": int(t0), "error": str(e)[:160]}
    state["watch_log"] = log = log[-300:]
    state["takes"] = takes = (state.get("takes", []) + fresh)[-300:]
    near = sorted(({"lender": k[:10], "user": x, "debt": round(p[0] / WAD), "to_break": round(1 - ltv(p, prices[k][0]) / (state["lenders"][k]["cf"] / 1e4), 4)}
                   for k, us in state["users"].items() if k in prices for x, p in us.items() if p and p[0] > WAD and p[1] and prices[k][0]),
                  key=lambda y: y["to_break"])
    good = [r for r in log if (r.get("net_usd") or 0) > 0]
    races = [s["race"] for s in state.get("seen", {}).values()]
    res.setdefault("sim_positive_now", 0)
    res.update({
        "lenders": len(state["lenders"]), "users": sum(len(v) for v in state["users"].values()), "read_now": n_read, "near": near[:6],
        "known_debt": {k[:10]: round(sum(p[0] for p in us.values() if p) / WAD) for k, us in state["users"].items()},
        "no_route": [c for c, r in state.get("routes", {}).items() if not r["r"]], "rehearsal": state.get("rehearsal"),
        "scan": {k: state.get(k) for k in ("fwd", "back", "back_floor", "chunk")}, "holes": len(state.get("holes", [])),
        "third_party_liqs": len(fresh), "takes_n": len(takes), "last_take": takes[-1] if takes else None, "earner_seen": sum(1 for x in takes if x["by"] in EARNERS),
        "won_race": races.count("won_race"), "lost_race": races.count("lost_race"), "unknown": races.count("unknown"),
        "best_positive": max(good, key=lambda r: r["net_usd"]) if good else None, "watch_last": log[-3:], "sec": round(time.time() - t0, 2),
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


# 予行だけで使う、値段の出どころのまね（contracts/test/Mocks.sol の FeedStub）。slot 0 の値を latestRoundData で返す
STUB = "0x6080604052348015600e575f80fd5b50600436106044575f3560e01c8063313ce56714604857806350d25bcd14605c578063e5c19b2d14606b578063feaf968c14607c575b5f80fd5b604051601281526020015b60405180910390f35b5f546040519081526020016053565b607a607636600460ad565b5f55565b005b5f546040805160018082526020820193909352429181018290526060810191909152608081019190915260a0016053565b5f6020828403121560bc575f80fd5b503591905056fea264697066735822122038fe4d049124abcd21e842b8a6ae8c0d1b54ac2c275fb16bedc0a1835e67ea9364736f6c63430008180033"
# MonolithLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストが、作り直した結果と一致することを確かめる）
RUNTIME = "0x60806040526004361061009d575f3560e01c80637a4e4ecf116100625780637a4e4ecf146101625780638da5cb5b146101815780639538f3891461019f578063d8fbc833146101cc578063e49bd61e146101eb578063fa461e331461020a575f80fd5b806304bda262146100a857806331f57072146100e45780633e413bee146101055780633fc8cef3146101245780634cf282fb14610143575f80fd5b366100a457005b5f80fd5b3480156100b3575f80fd5b506002546100c7906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100ef575f80fd5b506101036100fe3660046116dd565b610229565b005b348015610110575f80fd5b506003546100c7906001600160a01b031681565b34801561012f575f80fd5b506005546100c7906001600160a01b031681565b34801561014e575f80fd5b506004546100c7906001600160a01b031681565b34801561016d575f80fd5b5061010361017c36600461173c565b610409565b34801561018c575f80fd5b505f546100c7906001600160a01b031681565b3480156101aa575f80fd5b506101be6101b93660046117a7565b61044e565b6040519081526020016100db565b3480156101d7575f80fd5b506001546100c7906001600160a01b031681565b3480156101f6575f80fd5b506006546100c7906001600160a01b031681565b348015610215575f80fd5b50610103610224366004611891565b61076b565b6001546001600160a01b0316331415806102465750600754600114155b1561026457604051630d84beff60e31b815260040160405180910390fd5b5f80808061027485870187611a69565b93509350935093506102918461028a868a610885565b8585610bc8565b61029b8482610e59565b6003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156102e1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103059190611b5c565b90508781101561034657600654600554600354610346926001600160a01b0390811692811691168110610338858d611b87565b61034190611ba0565b610fbd565b6003546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa15801561038c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103b09190611b5c565b9050878110156103e25760405163ba0e3cc360e01b815260048101829052602481018990526044015b60405180910390fd5b6003546001546103ff916001600160a01b0390811691168a6110c8565b5050505050505050565b5f546001600160a01b03163314610433576040516330cd747160e01b815260040160405180910390fd5b5f5461044a9083906001600160a01b0316836111b6565b5050565b5f80546001600160a01b03163314610479576040516330cd747160e01b815260040160405180910390fd5b6007541561049a57604051633ef3337560e01b815260040160405180910390fd5b8815806104a75750888714155b806104b0575085155b806104bc575061232882115b156104da57604051632bb9acf760e01b815260040160405180910390fd5b600384118061053a5750831580159061053a57506005546001600160a01b03168585610507600182611b87565b81811061051657610516611bba565b905060400201602001602081019061052e9190611bce565b6001600160a01b031614155b156105585760405163c4c321d160e01b815260040160405180910390fd5b60016007556005546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa1580156105a3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105c79190611b5c565b905060015f9054906101000a90046001600160a01b03166001600160a01b031663e0232b4260035f9054906101000a90046001600160a01b0316888e8e8e8e8e8d8d60405160200161061f9796959493929190611c48565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161064c93929190611d0e565b5f604051808303815f87803b158015610663575f80fd5b505af1158015610675573d5f803e3d5ffd5b50505050610682816111e5565b9050828110156106af5760405163c7cdcdad60e01b815260048101829052602481018490526044016103d9565b5f6106df82846106c060018e611b87565b6106cd90620249f0611d56565b6106da9062118c30611d6d565b611273565b5f6007556003549091506106fb906001600160a01b03166113b1565b600554610710906001600160a01b03166113b1565b604080518b8152602081018490529081018290526001600160a01b038d16907f5b139eba78ea635d9730fabca1ca3904a0984d47bc5a7dd5366083847d0875ef9060600160405180910390a2509a9950505050505050505050565b6008546001600160a01b03163314158061078e57506008546001600160a01b0316155b8061079c5750600754600114155b156107ba57604051630d84beff60e31b815260040160405180910390fd5b5f8085136107c857836107ca565b845b6009546040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610815573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108399190611b5c565b9050818110156108665760405163ba0e3cc360e01b815260048101829052602481018390526044016103d9565b60095461087d906001600160a01b031633846111b6565b505050505050565b5f80836001600160a01b031663bc1fc2bb6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156108c3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108e79190611d80565b60045490915083906001600160a01b0390811690831603610a045760035460025461091f916001600160a01b039081169116866110c8565b600254604051634acc893b60e11b8152306004820152602481018690526001600160a01b03909116906395991276906044016020604051808303815f875af115801561096d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109919190611b5c565b50600480546040516370a0823160e01b815230928101929092526001600160a01b0316906370a0823190602401602060405180830381865afa1580156109d9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109fd9190611b5c565b9050610a32565b6003546001600160a01b03838116911614610a3257604051632bb9acf760e01b815260040160405180910390fd5b610a3d8286836110c8565b604051631adfd7bd60e31b8152600481018290525f60248201526001600160a01b0386169063d6febde8906044016020604051808303815f875af1158015610a87573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aab9190611b5c565b506004546001600160a01b0390811690831603610b5f576040516370a0823160e01b81523060048201525f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610b06573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b2a9190611b5c565b90508015610b5d57604051634f6f40a360e01b81526001600160a01b0384166004820152602481018290526044016103d9565b505b846001600160a01b03166311df99956040518163ffffffff1660e01b8152600401602060405180830381865afa158015610b9b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bbf9190611d80565b95945050505050565b6040516370a0823160e01b8152306004820152610c3b90849086906001600160a01b038316906370a0823190602401602060405180830381865afa158015610c12573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c369190611b5c565b6110c8565b5f5b8251811015610db6576040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c8a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cae9190611b5c565b9050805f03610cd057604051632bb9acf760e01b815260040160405180910390fd5b856001600160a01b0316630710285c858481518110610cf157610cf1611bba565b602002602001015183868681518110610d0c57610d0c611bba565b602002602001015110610d1f5783610d3a565b858581518110610d3157610d31611bba565b60200260200101515b6040516001600160e01b031960e085901b1681526001600160a01b03909216600483015260248201525f60448201526064016020604051808303815f875af1158015610d88573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dac9190611b5c565b5050600101610c3d565b506040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610dfb573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e1f9190611b5c565b90508015610e5257604051634f6f40a360e01b81526001600160a01b0385166004820152602481018290526044016103d9565b5050505050565b5f826001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e96573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610eba9190611d80565b905081515f148015610eda57506005546001600160a01b03828116911614155b15610ef85760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610f3c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f609190611b5c565b90505f5b8351811015610e5257610f91848281518110610f8257610f82611bba565b60200260200101518484611438565b9150838181518110610fa557610fa5611bba565b60209081029190910181015101519250600101610f64565b600880546001600160a01b038087166001600160a01b03199283168117909355600980549187169190921617905563128acb08308484816110125773fffd8963efd1fc6a506488495d951d5263988d25611019565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611080573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110a49190611d9b565b5050600880546001600160a01b031990811690915560098054909116905550505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b03838183161783525050505060405161112c9190611dbd565b5f604051808303815f865af19150503d805f8114611165576040519150601f19603f3d011682016040523d82523d5f602084013e61116a565b606091505b509150915081158061119857508051158015906111985750808060200190518101906111969190611dd8565b155b15610e5257604051631fa04fcd60e11b815260040160405180910390fd5b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb906064016110f3565b6005546040516370a0823160e01b81523060048201525f9182916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561122f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112539190611b5c565b9050828111611262575f61126c565b61126c8382611b87565b9392505050565b5f6127106112818486611d56565b61128b9190611df7565b90505f600261129a843a611d56565b6112a5906003611d56565b6112af9190611df7565b90505f8186116112bf575f6112c9565b6112c98287611b87565b9050808311156112d7578092505b825f036112e8575f9250505061126c565b600554604051632e1a7d4d60e01b8152600481018590526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b15801561132b575f80fd5b505af115801561133d573d5f803e3d5ffd5b50506040515f925041915085908381818185875af1925050503d805f8114611380576040519150601f19603f3d011682016040523d82523d5f602084013e611385565b606091505b50509050806113a75760405163197121f560e01b815260040160405180910390fd5b5050509392505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156113f5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114199190611b5c565b9050801561044a575f5461044a9083906001600160a01b0316836111b6565b5f81158061145b5750826001600160a01b031684602001516001600160a01b0316145b156114795760405163c4c321d160e01b815260040160405180910390fd5b60208401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156114c1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114e59190611b5c565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561152c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906115509190611b5c565b9050611579865f01518688602001516001600160a01b0316886001600160a01b03161087610fbd565b6040516370a0823160e01b81523060048201525f906001600160a01b038716906370a0823190602401602060405180830381865afa1580156115bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906115e19190611b5c565b6115eb9083611b87565b90508481146116175760405163ba0e3cc360e01b815260048101829052602481018690526044016103d9565b60208701516040516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa15801561165f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906116839190611b5c565b61168d9190611b87565b979650505050505050565b5f8083601f8401126116a8575f80fd5b50813567ffffffffffffffff8111156116bf575f80fd5b6020830191508360208285010111156116d6575f80fd5b9250929050565b5f805f604084860312156116ef575f80fd5b83359250602084013567ffffffffffffffff81111561170c575f80fd5b61171886828701611698565b9497909650939450505050565b6001600160a01b0381168114611739575f80fd5b50565b5f806040838503121561174d575f80fd5b823561175881611725565b946020939093013593505050565b5f8083601f840112611776575f80fd5b50813567ffffffffffffffff81111561178d575f80fd5b6020830191508360208260051b85010111156116d6575f80fd5b5f805f805f805f805f8060e08b8d0312156117c0575f80fd5b8a356117cb81611725565b995060208b013567ffffffffffffffff808211156117e7575f80fd5b6117f38e838f01611766565b909b50995060408d013591508082111561180b575f80fd5b6118178e838f01611766565b909950975060608d0135965060808d0135915080821115611836575f80fd5b818d0191508d601f830112611849575f80fd5b813581811115611857575f80fd5b8e60208260061b850101111561186b575f80fd5b9b9e9a9d50989b979a96999598506020019660a08101359560c090910135945092505050565b5f805f80606085870312156118a4575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156118c8575f80fd5b6118d487828801611698565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff81118282101715611917576119176118e0565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611946576119466118e0565b604052919050565b5f67ffffffffffffffff821115611967576119676118e0565b5060051b60200190565b5f82601f830112611980575f80fd5b813560206119956119908361194e565b61191d565b8083825260208201915060208460051b8701019350868411156119b6575f80fd5b602086015b848110156119d257803583529183019183016119bb565b509695505050505050565b5f82601f8301126119ec575f80fd5b813560206119fc6119908361194e565b82815260069290921b84018101918181019086841115611a1a575f80fd5b8286015b848110156119d25760408189031215611a35575f80fd5b611a3d6118f4565b8135611a4881611725565b815281850135611a5781611725565b81860152835291830191604001611a1e565b5f805f8060808587031215611a7c575f80fd5b8435611a8781611725565b935060208581013567ffffffffffffffff80821115611aa4575f80fd5b818801915088601f830112611ab7575f80fd5b8135611ac56119908261194e565b81815260059190911b8301840190848101908b831115611ae3575f80fd5b938501935b82851015611b0a578435611afb81611725565b82529385019390850190611ae8565b975050506040880135925080831115611b21575f80fd5b611b2d89848a01611971565b94506060880135925080831115611b42575f80fd5b5050611b50878288016119dd565b91505092959194509250565b5f60208284031215611b6c575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115611b9a57611b9a611b73565b92915050565b5f600160ff1b8201611bb457611bb4611b73565b505f0390565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611bde575f80fd5b813561126c81611725565b8183525f60208085019450825f5b85811015611c3d578135611c0a81611725565b6001600160a01b0390811688528284013590611c2582611725565b16878401526040968701969190910190600101611bf7565b509495945050505050565b6001600160a01b038881168252608060208084018290529083018890525f91899160a08501845b8b811015611c96578435611c8281611725565b841682529382019390820190600101611c6f565b5085810360408701528881526001600160fb1b03891115611cb5575f80fd5b8860051b9350838a838301379092018481038301606086015291611cdc8184018789611be9565b9c9b505050505050505050505050565b5f5b83811015611d06578181015183820152602001611cee565b50505f910152565b60018060a01b0384168152826020820152606060408201525f8251806060840152611d40816080850160208701611cec565b601f01601f191691909101608001949350505050565b8082028115828204841417611b9a57611b9a611b73565b80820180821115611b9a57611b9a611b73565b5f60208284031215611d90575f80fd5b815161126c81611725565b5f8060408385031215611dac575f80fd5b505080516020909101519092909150565b5f8251611dce818460208701611cec565b9190910192915050565b5f60208284031215611de8575f80fd5b8151801515811461126c575f80fd5b5f82611e1157634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220671584e5695b3ed28556d1c36d6af697ff264aaeff0c954e02ae7946d4c98a4964736f6c63430008180033"
