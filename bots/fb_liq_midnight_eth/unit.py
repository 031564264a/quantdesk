"""fb_liq_midnight_eth：Ethereum の Morpho Midnight（期限つきの貸し借り、0x471686c42792f93528b000bef54bc10e3aa2045f）で、期限を過ぎた借り手を
清算する paper の単位（速さを競わない型。bots/fb_liq_midnight_base の Ethereum 版だが、市場を自分で見つける・一部だけ返す・大きさを探す点が違う）。

作り手：builder（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-base-morpho-midnight-maturity.md。2026-11-27 15:00 UTC の期限の後。関数 0x9e580092）：
  0x844124693a429cb9ed04472a23d6aebfd1395dfe
    取引 0x218fcc25820b341939e6bd23d0cd47ae0b04674d18c0a424cb0b2997d7b65ee9（期限の 347 秒後、WBTC、残り 0.000022 USDC）
    取引 0x4d229d94ba163be94a7c7af3683dc2cc12108fea244f10a99ab38910a3ef6753（1,955 秒後、PT-USDat、残り 0.084 USDC＋0.076 USDat）
    取引 0x403ebec1664a3183f795c86fcfe5f446d9f50deb266b814e46bb8e5c99a06c90（2,615 秒後、残り 0.0014 USDC）
  0xf1d1aba8bd488c0f0b1ea4d2085b243091f9d410
    取引 0xd314f7f395c36496585415ad5e93ccae15b30dee940a1bfecd744f6d99aa9ddc（7,007 秒後、100.34 USDC を返済、残り 0.606 USDC）
  （残りはガス代の前。取引のブロックの Transfer のログを足し引きした値）
正直な見通し：11 月の Ethereum で清算されたのは 4 件・約 115 USDC だけで、全部足しても 1 ドル未満。借り手の大半は期限までに返した。
  12-25 15:00 UTC の期限は、確かめた 3 つの市場の合計が 約 8,366 万 USDC（totalUnits）と大きいが、返されずに残る額は分からない。
確かめたこと（公開ノード、2026-12-23 01:17〜01:25、ブロック 26,687,087〜26,687,123。いまの状態のまま時刻だけ期限の後に進めた eth_call。
  「もし返されなかったら」の数字で、見込みの収入ではない。ガス代の前）：
  WBTC の 1 人（借金 307,100 USDC）：120 秒後は 10,000 だけ返すと +11.50（18 ブロック後には 2,000 で +1.50。値段の動きで変わる）、
  600 秒後は 100,000 で +271.16、全部は赤字。1,800 秒後は全部で +2,972.66。＝早い時間は「一部だけ返す」ことが要るので、小さい額から順に試す。
  cbBTC の市場は 120 秒後 +1.84・300 秒後 +50.04、wstETH の市場は 120 秒後は赤字・300 秒後 +6.11〜22.59。
  ガスは 1 人で 64〜72 万（eth_estimateGas）、約 0.35 gwei・ETH 1,467 ドルで 約 0.31〜0.35 ドル。
対象から外したもの（同じ取引の中で USDC に戻せない）：Tenor strUSD/USDC の金庫 0xef6955d8…（受け取れる相手が決まっていて、うちの契約への送りは
  0x861a96d6 で断られる）、PT-USDat（Pendle の専用の売り場が要る）。売り道が見つからない担保は no_route に数えるだけ。

やること：ふだんは借り手と市場を集め、30 分に 1 回、時刻を進めた試し（rehearsal。成績には数えない）をする。
  期限の 36 秒後から 10 分は 12 秒おき、約 2 時間後まで 30 秒おき、その後 3 日は 10 分おきに試算する。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_midnight_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

EARNERS = ("0x844124693a429cb9ed04472a23d6aebfd1395dfe", "0xf1d1aba8bd488c0f0b1ea4d2085b243091f9d410")
EVIDENCE_TXS = ("0x218fcc25820b341939e6bd23d0cd47ae0b04674d18c0a424cb0b2997d7b65ee9", "0x4d229d94ba163be94a7c7af3683dc2cc12108fea244f10a99ab38910a3ef6753",
                "0x403ebec1664a3183f795c86fcfe5f446d9f50deb266b814e46bb8e5c99a06c90", "0xd314f7f395c36496585415ad5e93ccae15b30dee940a1bfecd744f6d99aa9ddc")
MIDNIGHT = "0x471686c42792f93528b000bef54bc10e3aa2045f"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue（Ethereum。コードあり・この住所からの flashLoan が通ることを確かめた）
# 12-23 に見つけた市場（toMarket で中身を確かめた）。ほかの市場は SupplyCollateral のログから自分で足す
MARKET_IDS = (
    "0x3323abf2d2a3ec804f46552db920d900bb9c7ffd3f48143ab879a918fd6c0977",      # WBTC → USDC、12-25、614.8 万
    "0xcf447db8cff164867b02edbf7ee7af06d241d4f3a44b34d6e3a3ea872ddea5d6",      # cbBTC → USDC、12-25、5,335.6 万
    "0x20db6336fa557dab4d29e3d6c3eaca63d99911b8d9106c4642c165b054ce4f03",      # wstETH → USDC、12-25、2,415.3 万
    "0x54a722a6dbaa237cfe088afd295417091bfb792fe3fac96999af41635977b2b0",      # WBTC → USDC、2027-03-26、116.9 万
)
# symbol()・decimals() で確かめた住所
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
# 12-23 に担保を入れたログから拾い、debt() で借金を確かめた人（古いログが中継で読めないときの備え）
SEED_USERS = {
    MARKET_IDS[0]: {"0x19cf0dbf3a68bdc82f553fee607c349d7e2e3c1a": WBTC, "0x44cef90678495c9748b048765d330e976bf65c78": WBTC},      # 307,100・0.02 USDC
    MARKET_IDS[1]: {"0x28355886a65848488cf0a3646fca395db0a762b1": CBBTC, "0x1fc158d19409e4df4a7fefc90253d2b5d210bc61": CBBTC},      # 15,969,619・784,191
    MARKET_IDS[2]: {"0x1b36972588d214aea7b8f5322f349246bf571cd6": WSTETH},      # 9,850,030
    MARKET_IDS[3]: {"0x24b89d942f4b0c8f1380247187c63a9d0fc16e60": WBTC},      # 819,975
}
MID_MIN = {USDC: 50_000 * 10 ** 6, WETH: 20 * 10 ** 18, WBTC: 10 ** 8, USDT: 50_000 * 10 ** 6}      # 売る先のプールに要る最低の残高
UNI_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"     # Uniswap v3（getPool が証拠の取引のプール 0xe0554a47… を返す）
UNI_FEES = (100, 500, 3000)
ETH_FEED = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"        # Chainlink。description() = "ETH / USD"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

DRY_ADDR = "0x00000000000000000000000000000000000fb1a6"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

ROUTES_TTL = 6 * 3600
ROUTES_V = 2              # find_routes を変えたら 1 つ上げる（12-23 16:10：3 段の道を足しても、覚えてある前の一覧を最大 6 時間使い続けていた）
LOG_CHUNK, MIN_CHUNK = 2_000, 100
FWD_CHUNKS, BACK_CHUNKS = 5, 6
BACK_MAX = 700_000        # さかのぼる上限（約 97 日）
HOLE_AFTER = 8            # 同じ所で続けてこの回数読めなければ、穴として記録して先へ進む
MC_CHUNK = 100
WATCH_FROM = 1            # 期限の何秒後から見るか。12-23 15:10 に 36 → 1：値段の窓口と市場のずれしだいで、期限の直後に黒字になりうる（Base の 11-27 の測定。notes/fb/2026-12-23-1510-midnight-open-early.md）
FAST_TO = 660             # ここまでは 1 回の中で 12 秒（1 ブロック）おき
WATCH_TO = 7_500          # ここまでは毎回
TAIL_TO, TAIL_GAP = 3 * 86_400, 600
HOT_BEFORE = 120          # 期限のこの秒数前から、さかのぼりを止める
WATCH_SEC = 22
REHEARSE_BUDGET = 40      # 予行に使う時間（予行の始めから数える。前は回の始めから 22 秒で、集める時間だけで過ぎて 0 行になっていた）
WATCH_GAP = 12
AMOUNTS = tuple(n * 10 ** 6 for n in (2_000, 5_000, 10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000, 2_000_000))
# 期限からの秒数ごとの、試す額の上限。12-25：予行の記録（36 時間から 44 版）で、いちばん良い額の最大は 120 秒後 20 万・600 秒後 50 万・1,800 秒後 50 万。
# 大きい額（と全員を一度に返す重い試算）は早い時間には毎回「足りない」で、1 市場の試算が 2 回の読み取りに分かれて 6〜36 秒かかっていた
EARLY_CAPS = ((180, 500_000 * 10 ** 6), (900, 1_000_000 * 10 ** 6))
SMALL = 5_000 * 10 ** 6   # これより小さい人だけをまとめた組も試す（大きい人を先に取られたあと）
MAX_USERS = 25
SPARES = 8                # 依頼の後ろに足す予備の借り手（12-25。下の with_spares。1 人 約 6,300 ガス）
SIM_GAS = 25_000_000
BATCH_GAS = 40_000_000    # 1 回の eth_call にまとめる試算のガスの合計（多くのノードの上限 5,000 万より下）
GAS_FIRST, GAS_NEXT = 700_000, 300_000      # 順位づけだけに使う見積もり（1 人の実測は 53〜75 万）。選んだものは eth_estimateGas で測る
FLOOR_X = 1.5             # 利益がガス代の何倍なら依頼を出すか（minProfit の下限も同じ）
RESEND_SEC = 12           # 同じ組の依頼を出し直すまで（12-25：60 → 12＝1 ブロック。送る係は非公開の口に 10 秒ごとに出し直せて、入らなければ損 0。取り分は毎秒増えるので、古い利益のままのチップで 60 秒待たない）。さらに、借金が減ったか純益が 1.2 倍になったときだけ
REHEARSE_SEC = 1_800
REHEARSE_AT = (120, 600, 1_800)
REHEARSE_DAYS = 10

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_SUPPLY = "0x968f3d07613cff19e0b1a7b034a330cfc3c90e73c1112e14495b79f436a4a074"      # 担保を入れた（topic は 市場・担保・借り手）
T_LIQ = "0xb137b989b9fd54b984273db8f16364f52f383aaca56076a320c1896e9fc2dad9"         # 清算（topic は 市場・担保・借り手、data は 呼んだ人・担保・返済 …）
LIQ_TYPES = ["bytes32", "uint256", "address[]", "uint256", "(address,address)[]", "uint256"]
S_LIQUIDATE = sel("liquidate(bytes32,uint256,address[],uint256,(address,address)[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_MARKET = sel("toMarket(bytes32)")
S_DEBT = sel("debt(bytes32,address)")
S_UNITS = sel("totalUnits(bytes32)")
S_WITHDRAWABLE = sel("withdrawable(bytes32)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_ANSWER = sel("latestAnswer()")
MARKET_ABI = "(uint256,address,address,(address,uint256,uint256,address)[],uint256,uint256,address,address)"
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NothingLiquidated()").hex(): ("sim_revert_protocol", "NothingLiquidated"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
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


def call(to, data, frm=None, override=None, gas=None, block="latest", at=None):
    """at：ブロックの時刻だけを進めて試すとき（試しの rehearsal だけが使う）。"""
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    extra = [override or {}, {"time": hex(int(at))}] if at else ([override] if override else [])
    return bytes.fromhex(rpc("eth_call", [tx, block] + extra)[2:])


def try_aggregate(part, block="latest"):
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block)
    return list(decode(["(bool,bytes)[]"], ret)[0])


def too_heavy(e):
    m = str(e).lower()
    return "out of gas" in m or "gas required exceeds" in m


def _mc_part(part, block="latest"):
    try:
        return try_aggregate(part, block)
    except RpcError as e:
        if len(part) > 1 and too_heavy(e):       # 重すぎたら半分に割って読み直す
            h = len(part) // 2
            return _mc_part(part[:h], block) + _mc_part(part[h:], block)
        raise


def multicall(calls, block="latest"):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]], block)
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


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


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if too_heavy(e):
        return "sim_too_heavy", "out_of_gas"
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
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・midnight は slot 0〜2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(owner or DRY_OWNER), slot(1): word(MORPHO), slot(2): word(MIDNIGHT)}}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（USDC の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方（試算の利益は超えない）。"""
    if p_usd <= 0:
        return max(1, profit)
    return max(1, min(profit, max(profit // 2, int(profit * FLOOR_X * cost_usd / p_usd) + 1)))


def id_bytes(i):
    return bytes.fromhex(i[2:])


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def liq_data(mid, index, users, borrow, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, tokenOut), ...]（担保 → USDC。担保が USDC なら空）。"""
    return S_LIQUIDATE + encode(LIQ_TYPES, [id_bytes(mid), index, users, borrow, [tuple(h) for h in route], min_profit])


def parse_market(raw):
    m = decode([MARKET_ABI], raw)[0]
    return {"loan": m[2].lower(), "colls": [c[0].lower() for c in m[3]], "maturity": m[4]}


def load_markets(state):
    """まだ中身を読んでいない市場だけ読む（中身は変わらない）。"""
    mk = state.setdefault("markets", {})
    want = [i for i in dict.fromkeys((*MARKET_IDS, *state.setdefault("users", {}))) if i not in mk]
    for i, (ok, r) in zip(want, multicall([(MIDNIGHT, S_MARKET + id_bytes(i)) for i in want])):
        if ok and len(r) > 256:
            mk[i] = parse_market(r)
    if not any(m["loan"] == USDC for m in mk.values()):
        raise ValueError("market_config_bad")


def best_pool(a, b, need):
    """a を売って b を受け取るプール。b の残高がいちばん多いプールの 2 割以上を持つものの中で、手数料がいちばん安いもの
    （残高だけで選ぶと 0.3% ばかりになり、上乗せの小さい早い時間に負ける）。"""
    qs = [(UNI_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [a, b, f])) for f in UNI_FEES]
    ps = [word_addr(r[:32]) for ok, r in multicall(qs) if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO]      # 手数料の安い順
    if not ps:
        return None
    bal = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in multicall([(b, S_BALANCE + addr_word(p)) for p in ps])]
    return next((p for p, n in zip(ps, bal) if n >= max(need, max(bal) // 5)), None)


def find_routes(coll):
    """担保 → USDC の道：直接と、WETH・WBTC・USDT を 1 回はさむもの。"""
    if coll == USDC:
        return [[]]
    out = []
    p = best_pool(coll, USDC, MID_MIN[USDC])
    if p:
        out.append([[p, USDC]])
    for mid in (WETH, WBTC, USDT):
        if mid == coll:
            continue
        p1 = best_pool(coll, mid, MID_MIN[mid])
        p2 = best_pool(mid, USDC, MID_MIN[USDC]) if p1 else None
        if p1 and p2:
            out.append([[p1, mid], [p2, USDC]])
    # 12-23 15:35：3 段（契約の上限）。BTC の仲間は WBTC → USDC の直が 0.3% のプールしか深くなく、USDT か WETH をはさむ方が約 0.45% 高く売れる
    for m1, m2 in ((WBTC, USDT), (WBTC, WETH), (WETH, USDT)):
        if coll in (m1, m2):
            continue
        ps = [best_pool(coll, m1, MID_MIN[m1])]
        for a, b in ((m1, m2), (m2, USDC)):
            ps.append(best_pool(a, b, MID_MIN[b]) if ps[-1] else None)
        if ps[-1]:
            out.append([[ps[0], m1], [ps[1], m2], [ps[2], USDC]])
    return out


def routes_of(state, coll, now):
    r = state.setdefault("routes", {}).get(coll)
    if not r or ((now - r["t"] > ROUTES_TTL or r.get("v") != ROUTES_V) and not state.get("hot")):      # 期限の前後は読み直さない（最初のブロックに遅れる）
        r = state["routes"][coll] = {"t": now, "v": ROUTES_V, "r": find_routes(coll)}
    return r["r"]


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"address": MIDNIGHT, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_SUPPLY, T_LIQ]]}], 30) or []


def add_user(state, mid, user, coll):
    cs = state["users"].setdefault(mid, {}).setdefault(user, [])
    if coll not in cs:
        cs.append(coll)
        state.setdefault("dead", {}).pop(mid + user, None)


def scan(state, head, res, back=True):
    """担保を入れた人（全部の市場）を集める。新しい側と、古い側（back）。→ 新しい側で見えた清算"""
    state.setdefault("users", {})
    for mid, us in SEED_USERS.items():
        for u, c in us.items():
            add_user(state, mid, u, c)
    if "fwd" not in state:
        state["fwd"] = state["back"] = head
        state["back_floor"] = max(0, head - BACK_MAX)
    fresh = []

    def take(lo, hi, new):
        for lg in get_logs(lo, hi):
            t = lg["topics"]
            mid, coll, user = t[1].lower(), "0x" + t[2][-40:].lower(), "0x" + t[3][-40:].lower()
            if t[0] == T_SUPPLY:
                add_user(state, mid, user, coll)
                if new:
                    state.setdefault("dead", {}).pop(mid + user, None)      # また借りるかもしれない人は読み直す
            elif new:
                d = bytes.fromhex(lg["data"][2:])
                fresh.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "by": word_addr(d[:32]),
                              "mid": mid, "user": user, "repaid": word_int(d, 2) / 1e6})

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
    if not back:
        return fresh
    try:
        for _ in range(BACK_CHUNKS):
            hi = state["back"] - 1
            lo = max(state["back_floor"], hi - state.get("chunk", LOG_CHUNK) + 1)
            if hi < lo:
                break
            take(lo, hi, False)
            state["back"], state["back_fail"] = lo, 0
    except Exception as e:  # noqa: BLE001
        shrink(e)
        state["back_fail"] = state.get("back_fail", 0) + 1
        res["back_error"] = str(e)[:120]             # 古い側は後で読み直すので errors には数えない
        if state["back_fail"] >= HOLE_AFTER:
            hi = state["back"] - 1
            lo = max(state["back_floor"], hi - state.get("chunk", LOG_CHUNK) + 1)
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


def read_debts(state, mid, everyone=False):
    dead = state.setdefault("dead", {})
    us = [u for u in state["users"].get(mid, {}) if everyone or mid + u not in dead]
    out = {}
    for u, (ok, r) in zip(us, multicall([(MIDNIGHT, S_DEBT + id_bytes(mid) + addr_word(u)) for u in us])):
        if ok and len(r) >= 32:
            out[u] = word_int(r)
            if out[u]:
                dead.pop(mid + u, None)
            else:
                dead[mid + u] = 1
    return out


def with_spares(best, debts, users, coll):
    """依頼に載せる借り手の並び：選んだ組の後ろに、次に借金の大きい人を予備として足す。
    契約は、もう取られた人を飛ばして次の人へ進み、借りた額を使い切ったら残りは見るだけで終わる。誰も取っていなければ利益は同じで、
    先に取られていても同じ取引が次の人で成り立つ（Base の 11-27 の再現は notes/fb/2026-12-25-1500-midnight-spares.md）。"""
    have = set(best["users"])
    order = sorted((u for u, d in debts.items() if d > 0 and coll in users.get(u, []) and u not in have), key=lambda u: -debts[u])
    return best["users"] + order[:SPARES]


def early_cap(m, t):
    """期限からの時刻 t で試す額の上限（USDC の最小単位）。None＝上限なし。"""
    after = t - m.get("maturity", 0)
    return next((cap for sec, cap in EARLY_CAPS if 0 <= after <= sec), None)


def plans(debts, users, coll, cap=None):
    """(借り手の並び, 返す額) の列を 2 種類：大きい人から小さい額で順に／小さい人だけをまとめて。額は小さい順。"""
    order = sorted((u for u, d in debts.items() if d > 0 and coll in users.get(u, [])), key=lambda u: -debts[u])
    out = []
    for us in (order, [u for u in order if debts[u] < SMALL]):
        us = us[:MAX_USERS]
        total = sum(debts[u] for u in us)
        if not us:
            continue
        rows = []
        for a in [x for x in [y for y in AMOUNTS if y < total] + [total + 1] if cap is None or x <= cap]:
            n, s = 0, 0
            while n < len(us) and s < a - 1:
                s += debts[us[n]]
                n += 1
            rows.append((us[:n], a))
        if rows not in out:
            out.append(rows)
    return out


def sim_batch(mid, jobs, at=None):
    """[(index, 借り手, 額, 道)] を 1 回の eth_call でまとめて試す。最低利益をわざと届かない値にすると、契約は NotEnoughProfit(利益, 最低) で取り消して
    状態が元に戻るので、互いに影響しない（Multicall3 を仮の owner にする）。→ [利益 か 理由の名前]"""
    calls = [(DRY_ADDR, liq_data(mid, i, us, borrow, route, 2 ** 255)) for i, us, borrow, route in jobs]
    raw = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]), override=dry_override(MULTICALL3), gas=min(BATCH_GAS, sum(job_gas(j) for j in jobs)) + 2_000_000, at=at)
    out = []
    for ok, b in decode(["(bool,bytes)[]"], raw)[0]:
        key = "0x" + bytes(b[:4]).hex()
        name = REVERT_KIND.get(key, ("", key if b else "revert_no_data"))[1]
        out.append(word_int(b[4:]) if not ok and name == "NotEnoughProfit" and len(b) >= 68 else "ok?" if ok else name)
    if len(out) != len(jobs):
        raise ValueError("batch_size")
    return out


def job_gas(j):
    """試算 1 つに見込むガス（1.4 倍の余裕つき）。"""
    return int(1.4 * (GAS_FIRST + GAS_NEXT * (len(j[1]) - 1)))


def sim_split(mid, jobs, at=None):
    """sim_batch。まとめた試算のガスが多すぎると断られたら（提供元で上限が違う。12-23 02:20 に WBTC で out of gas）、半分ずつに分けて試す。"""
    try:
        return sim_batch(mid, jobs, at)
    except Exception as e:  # noqa: BLE001
        if len(jobs) < 2 or "gas" not in str(e).lower():
            raise
        h = len(jobs) // 2
        return sim_split(mid, jobs[:h], at) + sim_split(mid, jobs[h:], at)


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


def search(state, mid, m, debts, now, eth_usd, gas_price, at=None):
    """全部の道と額を、まとめて試す（12-23：1 つずつだと 1 市場に 10 秒以上かかり、期限の直後に間に合わない）。
    まとめて試せないときは search_slow（前からの 1 つずつ）に落とす。→ (いちばん残る案 or None, 失敗の名前の数)"""
    users, jobs, whys = state["users"].get(mid, {}), [], {}
    for index, coll in enumerate(m["colls"]):
        rowsets = plans(debts, users, coll, early_cap(m, at or now))
        routes = routes_of(state, coll, now) if rowsets else []
        if rowsets and not routes:
            whys["no_route"] = whys.get("no_route", 0) + 1
        jobs += [(index, us, borrow, route) for rows in rowsets for route in routes for us, borrow in rows]
    if not jobs:
        return None, whys
    parts, errs = batches(jobs), []

    def one(part):
        try:
            return sim_split(mid, part, at)
        except Exception as e:  # noqa: BLE001
            errs.append(str(e)[:60])
            return ["part_failed"] * len(part)
    done = [one(p) for p in parts]
    if len(errs) == len(parts):      # 1 つも読めないときだけ、1 つずつの試しに落とす（前は 1 つの失敗で全部を遅い方にやり直していた）
        best, whys = search_slow(state, mid, m, debts, now, eth_usd, gas_price, at)
        whys["batch_failed:" + errs[0]] = 1
        return best, whys
    got = [x for d in done for x in d]
    best = None
    for (index, us, borrow, route), p in zip(jobs, got):
        if isinstance(p, str):
            whys[p] = whys.get(p, 0) + 1
            continue
        net = p / 1e6 - (GAS_FIRST + GAS_NEXT * (len(us) - 1)) * gas_price / 1e18 * eth_usd
        if best is None or net > best["rank"]:
            best = {"rank": net, "profit": p, "route": route, "users": us, "borrow": borrow, "index": index, "mid": mid}
    return best, whys


def search_slow(state, mid, m, debts, now, eth_usd, gas_price, at=None):
    """道ごとに、返す額を小さい方から増やし、利益が減り始めたら止める。→ (いちばん残る案 or None, 失敗の名前の数)"""
    users, best, whys = state["users"].get(mid, {}), None, {}

    def note(name):
        whys[name] = whys.get(name, 0) + 1
    for index, coll in enumerate(m["colls"]):
        rowsets = plans(debts, users, coll, early_cap(m, at or now))
        if not rowsets:
            continue
        routes = routes_of(state, coll, now)
        if not routes:
            note("no_route")
        for rows in rowsets:
            for route in routes:
                last = None
                for us, borrow in rows:
                    try:
                        p = word_int(call(DRY_ADDR, liq_data(mid, index, us, borrow, route), frm=DRY_OWNER, override=dry_override(), gas=SIM_GAS, at=at))
                    except Exception as e:  # noqa: BLE001
                        kind, name = classify_revert(e)
                        note(name if not kind.startswith("rpc_") else kind)
                        break
                    net = p / 1e6 - (GAS_FIRST + GAS_NEXT * (len(us) - 1)) * gas_price / 1e18 * eth_usd
                    if best is None or net > best["rank"]:
                        best = {"rank": net, "profit": p, "route": route, "users": us, "borrow": borrow, "index": index, "mid": mid}
                    if last is not None and p <= last:
                        break
                    last = p
    return best, whys


def gas_usd(best, eth_usd, gas_price):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(best["mid"], best["index"], best["users"], best["borrow"], best["route"]).hex()}
    try:
        gas, src = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
        if gas < 21_000:                  # 12-26 判定役：提供元が 0 を返すことがあった（00:26、ガス代 0 で偽のプラス +0.02 ドル）。取引の最低より小さい答えは使わない
            raise ValueError("estimate_too_small")
    except Exception:  # noqa: BLE001
        gas, src = GAS_FIRST + GAS_NEXT * (best.get("n", len(best["users"])) - 1), "fallback"
    return gas * gas_price / 1e18 * eth_usd, gas, src


def prices():
    """ETH のドル価格と、いまのガス価格（eth_gasPrice。最新のブロックの base fee より下にはしない）。"""
    eth = word_int(call(ETH_FEED, S_ANSWER)) / 1e8
    base = int((rpc("eth_getBlockByNumber", ["latest", False]) or {}).get("baseFeePerGas") or "0x0", 16)
    return eth, max(base, int(rpc("eth_gasPrice", []), 16))


def look(state, mid, m, now, res):
    """期限の後の 1 回分：残っている借金を読み、返す額を探し、いちばん良いものを数える。"""
    eth, gp = prices()
    debts = read_debts(state, mid)
    row = {"mid": mid[:10], "after_sec": round(now - m["maturity"], 1), "left_users": sum(1 for d in debts.values() if d > 0),
           "left_usd": round(sum(debts.values()) / 1e6, 2), "best_usd": None}
    if not 100 < eth < 100_000 or not gp:      # 12-27：ガス単価が 0 と返ったときも、費用 0 の黒字にしない
        fail(res, "price_unreliable", "ETH の価格かガス単価が読めない")
        return row
    if not row["left_users"]:
        return row
    best, row["why"] = search(state, mid, m, debts, now, eth, gp)
    for k, n in row["why"].items():
        if k.startswith("rpc_"):
            fail(res, k)
    if not best:
        return row
    line = with_spares(best, debts, state["users"].get(mid, {}), m["colls"][best["index"]])
    cost, gas, src = gas_usd({**best, "users": line, "n": len(best["users"])}, eth, gp)
    p = best["profit"] / 1e6
    net = p - cost
    row.update({"best_usd": round(p, 4), "gas_usd": round(cost, 4), "gas": gas, "gas_src": src, "net_usd": round(net, 4),
                "n": len(best["users"]), "spares": len(line) - len(best["users"]), "borrow_usd": round(best["borrow"] / 1e6, 2), "hops": len(best["route"])})
    res["opportunities"] += 1
    if p < FLOOR_X * cost or net <= 0:
        fail(res, "sim_negative")
        return row
    res["sim_positive_now"] = 1
    key = kec((mid + str(best["index"]) + ",".join(best["users"])).encode()).hex()[:16]      # 12-27：全員で見分ける（前は先頭の約 5 人だけで、後ろだけ違う組も「依頼済み」にしていた）
    sent = state.setdefault("sent", {})
    old = sent.get(key)
    owed = sum(debts[u] for u in best["users"])
    if old and (now - old[0] < RESEND_SEC or (owed == old[2] and net < 1.2 * old[1])):
        return row
    sent[key] = [now, net, owed]
    res.setdefault("intents", []).append({
        "chain": CHAIN, "why": f"期限切れ {len(best['users'])} 人 {best['borrow'] / 1e6:.0f} USDC 純益 {net:.4f} ドル",
        "data": "0x" + liq_data(mid, best["index"], line, best["borrow"], best["route"], min_profit_floor(best["profit"], p, cost)).hex()})
    seen = state.setdefault("seen", {})
    if not any(mid + u in seen for u in best["users"]):      # 同じ借り手は 1 回だけ数える
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    at = block_now(res) if any(mid + u not in seen for u in best["users"]) else None
    for u in best["users"]:
        seen.setdefault(mid + u, {"block": at, "net": round(net, 4), "race": "unknown"})
    return row


def block_now(res):
    """試算が終わった時点のブロック（12-27。前は回の始めの番号で、12 秒待った後の試算まで、実際より早く見えたことにしていた）。読めなければ None＝勝敗を決めない。"""
    try:
        return max(res["head"], int(rpc("eth_blockNumber", []), 16))
    except Exception:  # noqa: BLE001
        return None


def judge_race(state, fresh):
    """うちが黒字と見たブロックの次より後に他人が取っていれば won_race（先に出せていた）、そうでなければ lost_race。"""
    for x in fresh:
        if state["markets"].get(x["mid"], {}).get("maturity", 1 << 60) > time.time():
            continue                      # 期限の前の清算（値下がりによるもの）はこの単位の相手ではない
        s = state.get("seen", {}).get(x["mid"] + x["user"])
        if s and s["race"] == "unknown" and s["block"] is not None:
            s.update({"race": "won_race" if x["block"] > s["block"] + 1 else "lost_race", "taken": x["block"], "by": x["by"], "tx": x["tx"]})
        elif s is None and x["repaid"] > 0:
            state.setdefault("seen", {})[x["mid"] + x["user"]] = {"block": None, "race": "lost_race", "taken": x["block"], "by": x["by"], "tx": x["tx"]}


def rehearse(state, t0):
    """期限の前の試し：いまの借金が期限の後も残っていたら、を時刻だけ進めて試す。成績には数えない。"""
    began = time.time()
    eth, gp = prices()
    out, done = [], state.setdefault("rehearsed", {})      # done：市場＋秒 → 最後に予行した時刻。12-25：前は毎回 1 つ目の市場から始め、中継が混むと後ろの市場が時間切れになっていた
    todo = [(mid, m, sec) for mid, m in sorted(state["markets"].items(), key=lambda kv: kv[1]["maturity"])
            if m["loan"] == USDC and t0 < m["maturity"] < t0 + REHEARSE_DAYS * 86_400 for sec in REHEARSE_AT]
    todo.sort(key=lambda x: done.get(f"{x[0][:10]}:{x[2]}", 0))      # 長く試していないものから（同じなら期限の近い順のまま）
    seen_debts = {}
    for mid, m, sec in todo:
        if mid not in seen_debts:
            seen_debts[mid] = read_debts(state, mid)
        debts = seen_debts[mid]
        if any(debts.values()):
            s0 = time.time()
            if s0 > began + REHEARSE_BUDGET:
                out.append({"mid": mid[:10], "sec": sec, "why": {"out_of_time": 1}})      # 黙って 0 行にしない
                return out
            best, why = search(state, mid, m, debts, t0, eth, gp, at=m["maturity"] + sec)
            done[f"{mid[:10]}:{sec}"] = int(began)
            out.append({"mid": mid[:10], "sec": sec, "rank_usd": round(best["rank"], 2) if best else None, "n": len(best["users"]) if best else 0,
                        "borrow_usd": round(best["borrow"] / 1e6) if best else None, "why": why, "took": round(time.time() - s0, 2)})
    return out


def leftovers(state, ids):
    """市場ごとの残り：全体（totalUnits − withdrawable）と、見つけた借り手の分。差が大きければ借り手を集め切れていない。"""
    got = multicall([(MIDNIGHT, s + id_bytes(i)) for i in ids for s in (S_UNITS, S_WITHDRAWABLE)])
    out = {}
    for k, i in enumerate(ids):
        a, b = got[2 * k], got[2 * k + 1]
        v = sorted((d / 1e6 for d in read_debts(state, i, True).values() if d > 0), reverse=True)
        out[i[:10]] = {"all_usd": round((word_int(a[1]) - word_int(b[1])) / 1e6) if a[0] and b[0] else None,
                       "known_usd": round(sum(v), 2), "n": len(v), "top": [round(x, 2) for x in v[:5]]}
    return out


def due_now(state, t0):
    """いま見る市場。期限の少し前から、約 2 時間後まで毎回、その後は 10 分おき。"""
    out = []
    for i, m in state["markets"].items():
        after = t0 - m["maturity"]
        if m["loan"] != USDC or not WATCH_FROM - WATCH_SEC <= after <= TAIL_TO:
            continue
        if after > WATCH_TO and t0 - state.setdefault("tail_t", {}).get(i, 0) < TAIL_GAP:
            continue
        out.append(i)
    return out


def _step(state, res):
    t0 = time.time()
    head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    # 12-23：期限の前後は古い側を読まない（1 回 12.88 秒のうち多くがさかのぼりで、期限の直後に見る時間が無くなる）
    hot = any(-HOT_BEFORE <= t0 - m["maturity"] <= WATCH_TO for m in state.get("markets", {}).values() if m["loan"] == USDC)
    state["hot"] = hot
    fresh = scan(state, head, res, back=not hot)
    try:
        load_markets(state)
    except ValueError:
        fail(res, "market_config_bad", "Midnight の市場が読めない")
        res["errors"] += 1
        return
    judge_race(state, fresh)
    mk = state["markets"]
    due = due_now(state, t0)
    log = state.setdefault("watch_log", [])
    while due:
        now = time.time()
        looked = state.setdefault("tail_t", {})
        for i in sorted(due, key=lambda x: looked.get(x, 0)):      # 12-25：いちばん長く見ていない市場から
            if now < mk[i]["maturity"] + WATCH_FROM:
                continue
            log.append(look(state, i, mk[i], now, res))
            looked[i] = now
            now = time.time()
            if res.get("intents"):      # 12-25：残りの市場を待たずに送る係へ渡す（前は全部の市場を試し終わるまで渡さず、cbBTC の市場だけで 13〜24 秒遅れた）
                break
        fast = any(now < mk[i]["maturity"] + FAST_TO for i in due)
        if res.get("intents") or not fast or time.time() + WATCH_GAP > t0 + WATCH_SEC:      # 依頼が出たら早く終えて送る係に渡す
            break
        time.sleep(WATCH_GAP)
    state["watch_log"] = log = log[-600:]
    if not due:
        fail(res, "no_opportunity")
        if t0 - state.get("rehearse_t", 0) > REHEARSE_SEC:
            state["rehearse_t"] = t0
            near = sorted((i for i, m in mk.items() if m["loan"] == USDC and m["maturity"] > t0 - TAIL_TO), key=lambda i: mk[i]["maturity"])[:12]
            state["left"] = leftovers(state, near)
            try:
                state["rehearsal"] = {"t": int(t0), "rows": rehearse(state, t0)}
            except Exception as e:  # noqa: BLE001
                state["rehearsal"] = {"t": int(t0), "error": str(e)[:160]}
    state["takes"] = takes = (state.get("takes", []) + fresh)[-300:]
    good = [r for r in log if (r.get("net_usd") or 0) > 0]
    races = [s["race"] for s in state.get("seen", {}).values()]
    res.setdefault("sim_positive_now", 0)
    res.update({
        "markets": len(mk), "users": sum(len(v) for v in state["users"].values()), "left": state.get("left"), "rehearsal": state.get("rehearsal"),
        "next": sorted(({"market": i[:10], "in_sec": int(m["maturity"] - t0)} for i, m in mk.items() if m["maturity"] > t0), key=lambda x: x["in_sec"])[:6],
        "scan": {k: state.get(k) for k in ("fwd", "back", "back_floor", "chunk")}, "holes": len(state.get("holes", [])),
        "no_route": [c for c, r in state.get("routes", {}).items() if not r["r"]],
        "third_party_liqs": len(fresh), "takes_n": len(takes), "takes_usd": round(sum(x["repaid"] for x in takes), 2),
        "earner_seen": sum(1 for x in takes if x["by"] in EARNERS), "last_take": takes[-1] if takes else None,
        "won_race": races.count("won_race"), "lost_race": races.count("lost_race"), "unknown": races.count("unknown"),
        "first_positive": good[0] if good else None, "best_positive": max(good, key=lambda r: r["net_usd"]) if good else None,
        "watch_n": len(log), "watch_last": log[-3:], "sec": round(time.time() - t0, 2),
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


# MidnightLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_midnight_eth.py が、作り直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100d65780639120cb4e146100e8578063d8fbc83314610109578063fa461e331461011c575f80fd5b806331f570721461007e5780637372014e146100935780637a4e4ecf146100c3575b5f80fd5b61009161008c366004611000565b61012f565b005b6002546100a6906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100916100d136600461105f565b610491565b5f546100a6906001600160a01b031681565b6100fb6100f63660046110ca565b6104d6565b6040519081526020016100ba565b6001546100a6906001600160a01b031681565b61009161012a366004611185565b610833565b6001546001600160a01b03163314158061014c5750600354600114155b1561016a57604051630d84beff60e31b815260040160405180910390fd5b5f80808061017a85870187611348565b600254604051633f08041b60e21b81526004810186905294985092965090945092505f916001600160a01b039091169063fc20106c906024015f60405180830381865afa1580156101cd573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f191682016040526101f491908101906114c8565b6040810151600254919250610212916001600160a01b03168a6108ac565b5f805b845181101561025e5761024383888888858151811061023657610236611593565b60200260200101516109a1565b156102565781610252816115bb565b9250505b600101610215565b50805f0361027f57604051636e902f5b60e11b815260040160405180910390fd5b5f8260600151868151811061029657610296611593565b60200260200101515f0151905083515f1480156102c9575082604001516001600160a01b0316816001600160a01b031614155b156102e75760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561032b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061034f91906115d3565b90505f5b85518110156103ac5761038086828151811061037157610371611593565b60200260200101518484610b70565b915085818151811061039457610394611593565b60209081029190910181015101519250600101610353565b5060408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156103f5573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061041991906115d3565b90508b81101561044b5760405163ba0e3cc360e01b815260048101829052602481018d90526044015b60405180910390fd5b604085015160025461046791906001600160a01b03165f6108ac565b604085015160015461048391906001600160a01b03168e6108ac565b505050505050505050505050565b5f546001600160a01b031633146104bb576040516330cd747160e01b815260040160405180910390fd5b5f546104d29083906001600160a01b031683610ebe565b5050565b5f80546001600160a01b03163314610501576040516330cd747160e01b815260040160405180910390fd5b6003541561052257604051633ef3337560e01b815260040160405180910390fd5b600254604051633f08041b60e21b8152600481018b90525f916001600160a01b03169063fc20106c906024015f60405180830381865afa158015610568573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f1916820160405261058f91908101906114c8565b60400151905060038411806105f3575083158015906105f357506001600160a01b03811685856105c06001826115ea565b8181106105cf576105cf611593565b90506040020160200160208101906105e79190611603565b6001600160a01b031614155b156106115760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561065a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067e91906115d3565b905060015f9054906101000a90046001600160a01b03166001600160a01b031663e0232b4283898e8e8e8e8d8d6040516020016106c096959493929190611625565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016106ed9392919061172e565b5f604051808303815f87803b158015610704575f80fd5b505af1158015610716573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa15801561075e573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061078291906115d3565b9050818111610791575f61079b565b61079b82826115ea565b9350848410156107c85760405163c7cdcdad60e01b81526004810185905260248101869052604401610442565b5f60035580156107e9575f546107e99084906001600160a01b031683610ebe565b604080518a8152602081018690528d917f80ac5fd24af441fabbc2cf0b40d6b9110c9c1637bd77dcb5f70b12dba26d1a65910160405180910390a250505098975050505050505050565b6004546001600160a01b03163314158061085657506004546001600160a01b0316155b806108645750600354600114155b1561088257604051630d84beff60e31b815260040160405180910390fd5b6005546108a6906001600160a01b0316335f87136108a05785610ebe565b86610ebe565b50505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610910919061175d565b5f604051808303815f865af19150503d805f8114610949576040519150601f19603f3d011682016040523d82523d5f602084013e61094e565b606091505b509150915081158061097c575080511580159061097c57508080602001905181019061097a9190611778565b155b1561099a57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6002546040516349d7a8e160e11b8152600481018590526001600160a01b0383811660248301525f9283929116906393af51c290604401602060405180830381865afa1580156109f3573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a1791906115d3565b60408088015190516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a64573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a8891906115d3565b9050811580610a95575080155b15610aa4575f92505050610b68565b610abf87865f848610610ab75784610ab9565b855b88610eed565b92508215610ad257600192505050610b68565b60025460405163ecdcc72d60e01b8152600481018890526001600160a01b038681166024830152604482018890525f92169063ecdcc72d90606401602060405180830381865afa158015610b28573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b4c91906115d3565b90508015610b6457610b618887835f89610eed565b93505b5050505b949350505050565b5f811580610b935750826001600160a01b031684602001516001600160a01b0316145b15610bb15760405163c4c321d160e01b815260040160405180910390fd5b60208401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610bf9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c1d91906115d3565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c64573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c8891906115d3565b60208701518751600480546001600160a01b03199081166001600160a01b03938416908117909255600580548b851692168217905593945091169091109063128acb0830838881610ced5773fffd8963efd1fc6a506488495d951d5263988d25610cf4565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610d5b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d7f9190611797565b5050600480546001600160a01b031990811682556005805490911690556040516370a0823160e01b815230918101919091525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610de2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e0691906115d3565b610e1090846115ea565b9050858114610e3c5760405163ba0e3cc360e01b81526004810182905260248101879052604401610442565b60208801516040516370a0823160e01b815230600482015285916001600160a01b0316906370a0823190602401602060405180830381865afa158015610e84573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ea891906115d3565b610eb291906115ea565b98975050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb906064016108d7565b600254604080516020810182525f808252915191926001600160a01b031691634f2c004960e11b91610f32918a918a918a918a918a9160019130918c9160240161181f565b60408051601f198184030181529181526020820180516001600160e01b03166001600160e01b0319909416939093179092529051610f70919061175d565b5f604051808303815f865af19150503d805f8114610fa9576040519150601f19603f3d011682016040523d82523d5f602084013e610fae565b606091505b5090979650505050505050565b5f8083601f840112610fcb575f80fd5b50813567ffffffffffffffff811115610fe2575f80fd5b602083019150836020828501011115610ff9575f80fd5b9250929050565b5f805f60408486031215611012575f80fd5b83359250602084013567ffffffffffffffff81111561102f575f80fd5b61103b86828701610fbb565b9497909650939450505050565b6001600160a01b038116811461105c575f80fd5b50565b5f8060408385031215611070575f80fd5b823561107b81611048565b946020939093013593505050565b5f8083601f840112611099575f80fd5b50813567ffffffffffffffff8111156110b0575f80fd5b6020830191508360208260061b8501011115610ff9575f80fd5b5f805f805f805f8060c0898b0312156110e1575f80fd5b8835975060208901359650604089013567ffffffffffffffff80821115611106575f80fd5b818b0191508b601f830112611119575f80fd5b813581811115611127575f80fd5b8c60208260051b850101111561113b575f80fd5b6020830198508097505060608b0135955060808b013591508082111561115f575f80fd5b5061116c8b828c01611089565b999c989b50969995989497949560a00135949350505050565b5f805f8060608587031215611198575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156111bc575f80fd5b6111c887828801610fbb565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff8111828210171561120b5761120b6111d4565b60405290565b6040516080810167ffffffffffffffff8111828210171561120b5761120b6111d4565b604051610100810167ffffffffffffffff8111828210171561120b5761120b6111d4565b604051601f8201601f1916810167ffffffffffffffff81118282101715611281576112816111d4565b604052919050565b5f67ffffffffffffffff8211156112a2576112a26111d4565b5060051b60200190565b5f82601f8301126112bb575f80fd5b813560206112d06112cb83611289565b611258565b82815260069290921b840181019181810190868411156112ee575f80fd5b8286015b8481101561133d5760408189031215611309575f80fd5b6113116111e8565b813561131c81611048565b81528185013561132b81611048565b818601528352918301916040016112f2565b509695505050505050565b5f805f806080858703121561135b575f80fd5b843593506020808601359350604086013567ffffffffffffffff80821115611381575f80fd5b818801915088601f830112611394575f80fd5b81356113a26112cb82611289565b81815260059190911b8301840190848101908b8311156113c0575f80fd5b938501935b828510156113e75784356113d881611048565b825293850193908501906113c5565b9650505060608801359250808311156113fe575f80fd5b505061140c878288016112ac565b91505092959194509250565b805161142381611048565b919050565b5f82601f830112611437575f80fd5b815160206114476112cb83611289565b82815260079290921b84018101918181019086841115611465575f80fd5b8286015b8481101561133d5760808189031215611480575f80fd5b611488611211565b815161149381611048565b81528185015185820152604080830151908201526060808301516114b681611048565b90820152835291830191608001611469565b5f602082840312156114d8575f80fd5b815167ffffffffffffffff808211156114ef575f80fd5b908301906101008286031215611503575f80fd5b61150b611234565b8251815261151b60208401611418565b602082015261152c60408401611418565b6040820152606083015182811115611542575f80fd5b61154e87828601611428565b6060830152506080830151608082015260a083015160a082015261157460c08401611418565b60c082015261158560e08401611418565b60e082015295945050505050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b5f600182016115cc576115cc6115a7565b5060010190565b5f602082840312156115e3575f80fd5b5051919050565b818103818111156115fd576115fd6115a7565b92915050565b5f60208284031215611613575f80fd5b813561161e81611048565b9392505050565b5f60808201888352602088818501526040608060408601528288845260a0860190508993505f5b8981101561167a57843561165f81611048565b6001600160a01b03168252938301939083019060010161164c565b50858103606087015286815282019250865f5b878110156116d05781356116a081611048565b6001600160a01b03908116865282850135906116bb82611048565b1685850152938201939082019060010161168d565b50929b9a5050505050505050505050565b5f5b838110156116fb5781810151838201526020016116e3565b50505f910152565b5f815180845261171a8160208601602086016116e1565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f6117546060830184611703565b95945050505050565b5f825161176e8184602087016116e1565b9190910192915050565b5f60208284031215611788575f80fd5b8151801515811461161e575f80fd5b5f80604083850312156117a8575f80fd5b505080516020909101519092909150565b5f815180845260208085019450602084015f5b8381101561181457815180516001600160a01b03908116895284820151858a0152604080830151908a01526060918201511690880152608090960195908201906001016117cc565b509495945050505050565b6101208082528a519082015260208a01516001600160a01b0390811661014083015260408b01511661016082015260608a015161010061018083018190525f919061186e6102208501836117b9565b915060808d01516101a085015260a08d01516101c085015260c08d01516118a16101e08601826001600160a01b03169052565b5060e08d01516001600160a01b038116610200860152508b60208501528a60408501528960608501526118df608085018a6001600160a01b03169052565b87151560a08501526001600160a01b03871660c08501526001600160a01b03861660e0850152838203908401526119168185611703565b9c9b50505050505050505050505056fea264697066735822122098b3488422bf9183aedb51bb6ff5f27c456e84137532cdd19f469945a41dbc2864736f6c63430008180033"
