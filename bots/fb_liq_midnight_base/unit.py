"""fb_liq_midnight_base：Base の Morpho Midnight（期限つきの貸し借り、0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a）で、期限を過ぎた借り手を
まとめて清算する paper の単位。

作り手：earner（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（調査役のノート notes/earners/2026-12-23-base-morpho-midnight-maturity.md。11-27 15:00 UTC の期限の直後）：
  0x66a753361034380a00f72974d470cce01d17f35d、取引 0xdea26c32e39095dbd8adede15625b7056bfd7832396a69caf37dd8dd85ffeec5
    USDC 17,318.83 を返済 → cbBTC 0.29497 を集中流動性のプール 0xfbb6eed8 で売る。残り 12.50 USDC、ガス 約 0.47 ドル。
  0x191a6821d1602984e3089c853c0a06e57610765f（87 人分を取った相手）。
しくみ：期限（毎月 最後の金曜 15:00 UTC）を過ぎると、返していない人は値段に関係なく清算でき、上乗せが時間で増える。
  だから機会の時刻が前もって分かる。次は 2026-12-25 15:00 UTC（12-26 00:00 JST）、Base の残り 約 216 万 USDC。
確かめたこと（公開 RPC、11-27 の期限のブロックでの eth_call。live/Contract.sol の実行後バイトコードを state override で置いた。ガス代の前）：
  相手の 1 つ前のブロック：1 人（17,319 USDC）で 15.65、3 人（26,201）で 15.84、10 人（34,745）で 11.04 USDC の利益。60 人では売り場が足りず取り消し。
  5・15・40 ブロック前（1〜8 秒前）：どの人数でも返す額に届かない。＝黒字になるのは期限から約 83 秒後で、そこから約 1 秒の取り合い。
一部だけ返す形（12-23 01:40 に追加）：最後の 1 人は、借りた分だけ返す。11-27 の 6 ブロック前で 1.80 → 2.41、1 ブロック前で 15.84 → 16.26 USDC（4 ブロック前と、取り合いの後は同じ。黒字になるブロックも同じ）。
  いまの借金のまま時刻を期限の 120 秒後に進めた試しでは 5.40 → 11.77 USDC。前後は notes/fb/2026-12-23-0145-midnight_base-partial.md。
正直な見通し：1 回の期限で全員分を足しても 11 月は 約 129 ドル（調査役が 44 件の受領書で確かめた額）。うちの取り分は 1 回 十数ドルが上限の見込み。
  本番の依頼（intents）は、出してから送るまで 6〜10 秒かかった実績がある（status/ai_live_sent.json の intent_age_ms）。そのままでは大きい分は間に合わない。
  この単位の目的は、12-25 の期限で「いつ・いくら黒字になり、誰に何秒で取られたか」を 1 秒おきに記録すること。

やること：ふだんは 30 秒ごとに借り手の一覧を増やすだけ。期限の 60 秒後から 10 分間は、1 回の中で約 1 秒おきに試算をくり返す。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_midnight_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

EARNERS = ("0x66a753361034380a00f72974d470cce01d17f35d", "0x191a6821d1602984e3089c853c0a06e57610765f")
EVIDENCE_TX = "0xdea26c32e39095dbd8adede15625b7056bfd7832396a69caf37dd8dd85ffeec5"
MIDNIGHT = "0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue。flashLoan は手数料なし
# 借金の残る市場（12-23 に調査役が totalUnits − withdrawable を読んだもの）。期限は 12-25・2027-01-29・2027-03-26
MARKET_IDS = ("0x9593c3a6dba45b6106af8dc8b45ba8c505d90d3d68a3d33f7c278dd921b637da",)
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
EVIDENCE_POOL = "0xfbb6eed8e7aa03b138556eedaf5d271a5e1e43ef"   # cbBTC/USDC（相手が売った所）
UNI_FACTORY = "0x33128a8fc17869897dce68ed026d694621f6fdfd"     # Uniswap v3（Base）
UNI_FEES = (100, 500, 3000)
CL_TICKS = (1, 10, 50, 100, 200)                               # Aerodrome の集中流動性。工場は起動時に CL_FACTORIES から
# 12-23 15:10：新しい方の工場（0x9cb22058）を足した。cbBTC/USDC でいちばん深いプール 0x42609aa1（USDC 約 310 万、手数料 0.027%）はこちらにだけある
CL_FACTORIES = ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", "0x9cb220581b91b0c83223012fe69688b92ad07a76")
ETH_FEED = "0x71041dddad3595f9ced3dccfbe3d1f4b0a16bb70"        # Chainlink ETH/USD（Base）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

DRY_ADDR = "0x00000000000000000000000000000000000fb1a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MARKETS_TTL = 6 * 3600
MARKETS_V = 2             # find_pools を変えたら 1 つ上げる（12-23 16:10：売り場を足しても、覚えてある前の一覧を最大 6 時間使い続けていた）
LOG_CHUNK, MIN_CHUNK = 10_000, 500     # 断られたら半分に縮め、通ったら倍に戻す（12-24 07:00。縮めないと、止まった後の遅れが 2,000 ブロックを超えた時に新しい側を読めなくなる）
BACK_CHUNKS = 8
BACK_MAX = 30_000_000     # さかのぼる上限（約 70 日。Base は 1 秒に約 5 ブロック）
MC_CHUNK = 100
# 期限の何秒後から細かく見るか。12-23 15:10 に 60 → 1：黒字になる時を決めるのは経過時間ではなく、値段の窓口と市場のずれ（11-27 は −46〜−8 bp で動き、
# 105 秒目に窓口が更新されて一度に開いた）。ずれが逆なら期限の直後に開くので、60 秒を待たない
WATCH_FROM = 1
WATCH_TO = 660
HOT_BEFORE = 120
WATCH_SEC = 24            # 細かく見る 1 回の長さ
WATCH_GAP = 0.8
RACE_GAP, RACE_TO = 0.25, 240      # 期限からこの秒数までは、回と回の間を短くする（12-25。11-27 の取り合いは期限の約 105 秒後に始まり、約 1.6 秒で終わった）
BATCHES = (1, 3, 10, 30)  # まとめる人数
SMALL_BATCHES = ((3, 20), (10, 40))     # 大きい人を先に取られたあとの、小さい人だけの組（何番目から何番目まで）
PROBE = 2_000 * 10 ** 6   # 売り場ごとに最初に試す額。これで返す額に届かなければ、その売り場では大きい額も届かないので飛ばす
PARTS = tuple(n * 10 ** 6 for n in (5_000, 10_000, 20_000, 50_000, 100_000, 200_000))      # 一部だけ返す額。小さい方から、利益が減るまで
MAX_USERS = 30
SPARES = 20               # 依頼の後ろに足す予備の借り手（12-25。下の with_spares）
MAX_POOLS = 4
RANK_USD = 10_000 * 10 ** 6   # 売り場を並べる物差し：この額を売ったときに残る割合（手数料と滑り）
SIM_WORKERS = 4           # まとめた試算を並べて送る本数
SIM_GAS = 25_000_000
BATCH_GAS = 40_000_000    # 1 回の eth_call にまとめる試算のガスの合計（11-27 の再現は 2 人 58 万・18 人 209 万）
GAS_FALLBACK = 600_000
RESEND_SEC = 20           # 同じ組の依頼を出し直すまで
L1_FEE_USD = 0.001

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
S_COLL = sel("collateral(bytes32,address,uint256)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_CLPOOL = sel("getPool(address,address,int24)")
S_ANSWER = sel("latestAnswer()")
S_SLOT0, S_LIQUIDITY, S_FEE = sel("slot0()"), sel("liquidity()"), sel("fee()")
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


def call(to, data, frm=None, override=None, gas=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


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
    """本番の minProfit（借りた通貨の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方（試算の利益は超えない）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def id_bytes(i):
    return bytes.fromhex(i[2:])


def liq_data(mid, index, users, borrow, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, tokenOut), ...]（担保 → USDC）。"""
    return S_LIQUIDATE + encode(LIQ_TYPES, [id_bytes(mid), index, users, borrow, [tuple(h) for h in route], min_profit])


def parse_market(raw):
    m = decode([MARKET_ABI], raw)[0]
    return {"loan": m[2].lower(), "colls": [c[0].lower() for c in m[3]], "maturity": m[4]}


def is_hot(state, now):
    return any(-HOT_BEFORE <= now - m["maturity"] <= WATCH_TO for m in state["markets"].values())


def load_markets(state, now):
    if state.get("markets") and ((now - state.get("markets_t", 0) < MARKETS_TTL and state.get("markets_v") == MARKETS_V) or is_hot(state, now)):      # 期限の前後は読み直さない（最初のブロックに遅れる）
        return
    out = {}
    for i in MARKET_IDS:
        m = parse_market(call(MIDNIGHT, S_MARKET + id_bytes(i)))
        if m["loan"] == USDC and m["colls"] and m["maturity"] > 1_700_000_000:
            m["pools"] = {str(k): find_pools(c) for k, c in enumerate(m["colls"]) if c != USDC}
            out[i] = m
    if not out:
        raise ValueError("market_config_bad")
    state["markets"], state["markets_t"], state["markets_v"] = out, now, MARKETS_V


def sale_share(coll, slot0, liquidity, fee):
    """RANK_USD 分の coll を売ったとき、いまの値段の何割が残るか（手数料と、今の幅の中での滑り）。読めなければ 0。"""
    sp, liq, f = (int.from_bytes(x[1][:32], "big") if x[0] and len(x[1]) >= 32 else 0 for x in (slot0, liquidity, fee))
    if not sp or not liq or f >= 10 ** 6:
        return 0.0
    sp /= 2 ** 96
    zero = int(coll, 16) < int(USDC, 16)                  # coll が token0 か
    price = sp * sp if zero else 1 / (sp * sp)            # coll 1 単位あたりの USDC（生の数）
    x = RANK_USD / price
    net = x * (1 - f / 1e6)
    out = liq * (sp - 1 / (1 / sp + net / liq)) if zero else liq * (1 / sp - 1 / (sp + net / liq))
    return out / RANK_USD


def find_pools(coll):
    """coll/USDC の集中流動性のプール。RANK_USD を売って多く残る順（12-23 までは USDC の残高の順で、手数料は見ていなかった）。"""
    ab = encode(["address", "address"], [coll, USDC])
    qs = [(UNI_FACTORY, S_V3POOL + ab + encode(["uint24"], [f])) for f in UNI_FEES]
    qs += [(fac, S_CLPOOL + ab + encode(["int24"], [t])) for fac in CL_FACTORIES for t in CL_TICKS]
    found = [EVIDENCE_POOL] + [word_addr(r[:32]) for ok, r in multicall(qs) if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO]
    found = list(dict.fromkeys(found))
    got = multicall([q for p in found for q in ((USDC, S_BALANCE + addr_word(p)), (coll, S_BALANCE + addr_word(p)), (p, S_SLOT0), (p, S_LIQUIDITY), (p, S_FEE))])
    amt = lambda x: int.from_bytes(x[1][:32], "big") if x[0] and len(x[1]) >= 32 else 0  # noqa: E731
    ok = [(sale_share(coll, *got[5 * i + 2:5 * i + 5]), amt(got[5 * i]), p) for i, p in enumerate(found) if amt(got[5 * i]) > 10 ** 9 and amt(got[5 * i + 1]) > 0]      # 両方を持つものだけ
    return [p for _s, _n, p in sorted(ok, reverse=True)[:MAX_POOLS]]


def get_logs(ids, topic, frm, to):
    return rpc("eth_getLogs", [{"address": MIDNIGHT, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [topic, list(ids)]}], 30) or []


def scan(state, head, res, back=True):
    """担保を入れた人を集める（新しい側と、古い側（back））。→ 新しい側で見えた清算"""
    ids = list(state["markets"])
    who = state.setdefault("users", {i: {} for i in ids})
    if "fwd" not in state:
        state["fwd"] = state["back"] = head
        state["back_floor"] = max(0, head - BACK_MAX)
    fresh = []

    def take(lo, hi, liqs):
        for lg in get_logs(ids, [T_SUPPLY, T_LIQ], lo, hi):
            t = lg["topics"]
            user, coll = "0x" + t[3][-40:].lower(), "0x" + t[2][-40:].lower()
            if t[0] == T_SUPPLY:
                had = who.setdefault(t[1].lower(), {})
                if not has(had, user, coll):      # 12-27：入れた担保を全部残す（前は、さかのぼって見つけた古い担保が、新しい担保を上書きしていた）
                    had[user] = had[user] + "," + coll if user in had else coll
            elif liqs:
                d = bytes.fromhex(lg["data"][2:])
                fresh.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "by": word_addr(d[:32]),
                              "user": user, "repaid": int.from_bytes(d[64:96], "big") / 1e6})
    width = lambda: state.get("chunk", LOG_CHUNK)  # noqa: E731
    try:
        while state["fwd"] <= head:
            hi = min(state["fwd"] + width() - 1, head)
            try:
                take(state["fwd"], hi, True)
            except Exception as e:  # noqa: BLE001
                if rpc_kind(e) != "rpc_range" or width() <= MIN_CHUNK:
                    raise
                state["chunk"] = max(MIN_CHUNK, min(width(), hi - state["fwd"] + 1) // 2)      # 同じ回のうちに、狭い幅で読み直す
                continue
            state["fwd"] = hi + 1
        for _ in range(BACK_CHUNKS if back else 0):
            hi = state["back"] - 1
            lo = max(state["back_floor"], hi - width() + 1)
            if hi < lo:
                break
            take(lo, hi, False)
            state["back"] = lo
        if state.get("chunk"):
            state["chunk"] = min(LOG_CHUNK, state["chunk"] * 2)
    except Exception as e:  # noqa: BLE001
        if rpc_kind(e) == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, width() // 2)
        fail(res, rpc_kind(e), "logs:" + str(e)[:120])
    return fresh


def read_debts(mid, users):
    """借り手ごとの残り。MC_CHUNK 人ずつ、同時に読む（12-25：382 人を順番に読むと 4 往復で、1〜2 秒の取り合いに遅れる）。"""
    calls = [(MIDNIGHT, S_DEBT + id_bytes(mid) + addr_word(u)) for u in users]
    if len(calls) <= MC_CHUNK:
        res = multicall(calls)
    else:
        with ThreadPoolExecutor(max_workers=SIM_WORKERS) as ex:                 # 順番は保たれる
            res = [x for r in ex.map(multicall, [calls[i:i + MC_CHUNK] for i in range(0, len(calls), MC_CHUNK)]) for x in r]
    return {u: int.from_bytes(r[:32], "big") for u, (ok, r) in zip(users, res) if ok and len(r) >= 32}


def has(users, u, coll):
    """その担保を入れたことのある借り手か（2 種類以上入れた人は "," でつないである）。"""
    return coll in (users.get(u) or "").split(",")


def held(mid, m, users, who):
    """担保を 2 種類以上入れたことのある人だけ、いま残っている担保に絞る（12-27）。読めない担保は残し、全部 0 と出た人は絞らない。"""
    qs = [(u, k, c) for u in who if "," in users[u] for k, c in enumerate(m["colls"]) if has(users, u, c)]
    left = {}
    try:
        for (u, _, c), (ok, r) in zip(qs, multicall([(MIDNIGHT, S_COLL + id_bytes(mid) + addr_word(u) + encode(["uint256"], [k])) for u, k, _ in qs])):
            if not ok or len(r) < 32 or int.from_bytes(r[:32], "big"):
                left.setdefault(u, []).append(c)
    except Exception:  # noqa: BLE001  絞れなくても試算は続ける（担保の無い人は契約が飛ばす）
        return {}
    return {u: ",".join(cs) for u, cs in left.items()}


def groups(debts, users, coll):
    """同じ担保の借り手を、借金の大きい順にまとめる組の候補。"""
    order = sorted((u for u, d in debts.items() if d > 0 and has(users, u, coll)), key=lambda u: -debts[u])
    out = [order[:n] for n in BATCHES] + [order[a:b] for a, b in SMALL_BATCHES]
    return [g for i, g in enumerate(out) if g and g not in out[:i]]


def prefix(debts, order, amount):
    """amount に届くまで、大きい人から順に取った並び（最後の人は一部だけになる）。"""
    n, total = 0, 0
    while n < min(len(order), MAX_USERS) and total < amount:
        total += debts[order[n]]
        n += 1
    return order[:n]


def with_spares(best, debts, users, coll):
    """依頼に載せる借り手の並び：選んだ組の後ろに、次に借金の大きい人を予備として足す。
    契約は、もう取られた人を飛ばして次の人へ進み、借りた額を使い切ったら残りは見るだけで終わる。だから誰も取っていなければ利益は同じで、
    先に取られていても同じ取引が次の人で成り立つ（11-27 の再現：前は NothingLiquidated で全部取り消し → 後は +5.49・+17.76 USDC）。"""
    have = set(best["users"])
    order = sorted((u for u, d in debts.items() if d > 0 and has(users, u, coll) and u not in have), key=lambda u: -debts[u])
    return best["users"] + order[:SPARES]


def sim_batch(mid, index, jobs):
    """[(売り場, 借り手, 額)] を 1 回の eth_call でまとめて試す。最低利益をわざと届かない値にすると、契約は NotEnoughProfit(利益, 最低) で取り消して
    状態が元に戻るので、互いに影響しない（Multicall3 を仮の owner にする）。→ [利益 か (理由コード, 名前)]"""
    calls = [(DRY_ADDR, liq_data(mid, index, g, borrow, [[pool, USDC]], 2 ** 255)) for pool, g, borrow in jobs]
    raw = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]), override=dry_override(MULTICALL3), gas=min(BATCH_GAS, sum(job_gas(j) for j in jobs)) + 2_000_000)
    got = decode(["(bool,bytes)[]"], raw)[0]
    if len(got) != len(jobs):
        raise ValueError("batch_size")
    out = []
    for ok, b in got:
        k = REVERT_KIND.get("0x" + bytes(b[:4]).hex(), ("sim_revert_protocol", "0x" + bytes(b[:4]).hex() if b else "revert_no_data"))
        out.append(int.from_bytes(b[4:36], "big") if not ok and k[1] == "NotEnoughProfit" and len(b) >= 68 else k)
    return out


def job_gas(j):
    """試算 1 つに見込むガス（1.4 倍の余裕つき）。"""
    return int(1.4 * (500_000 + 120_000 * len(j[1])))


def sim_split(mid, index, jobs):
    """sim_batch。まとめた試算のガスが多すぎると断られたら（提供元で上限が違う。12-23 02:20 に WBTC で out of gas）、半分ずつに分けて試す。"""
    try:
        return sim_batch(mid, index, jobs)
    except Exception as e:  # noqa: BLE001
        if len(jobs) < 2 or "gas" not in str(e).lower():
            raise
        h = len(jobs) // 2
        return sim_split(mid, index, jobs[:h]) + sim_split(mid, index, jobs[h:])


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


def try_pools(mid, m, index, debts, users, coll):
    """全部の売り場・組・額をまとめて試す（12-23：1 つずつだと 1 回に 12〜27 回の読み取りで、1 秒の取り合いに遅れる）。
    まとめて試せないときは try_pools_slow（前からの 1 つずつ）に落とす。→ (試算が通ったもの, 失敗の一覧)"""
    order = sorted((u for u, d in debts.items() if d > 0 and has(users, u, coll)), key=lambda u: -debts[u])
    total = sum(debts[u] for u in order[:MAX_USERS])
    if not order:
        return [], []
    sizes = [(prefix(debts, order, a), a) for a in (min(PROBE, total + 1), *[x for x in PARTS if x < total])]
    sizes += [(g, sum(debts[u] for u in g) + 1) for g in groups(debts, users, coll)]
    jobs = [(pool, g, a) for pool in m["pools"].get(str(index), []) for g, a in sizes]
    try:
        with ThreadPoolExecutor(max_workers=SIM_WORKERS) as ex:                 # 順番は保たれる
            got = [x for r in ex.map(lambda part: sim_split(mid, index, part), batches(jobs)) for x in r]
    except Exception as e:  # noqa: BLE001
        good, why = try_pools_slow(mid, m, index, debts, users, coll)
        return good, [*why, ("batch_failed", "batch_failed:" + str(e)[:60])]
    good = [{"profit": p, "route": [[pool, USDC]], "users": g, "borrow": a, "index": index, "mid": mid} for (pool, g, a), p in zip(jobs, got) if isinstance(p, int)]
    return good, [p for p in got if not isinstance(p, int)]


def try_pools_slow(mid, m, index, debts, users, coll):
    """売り場ごとに、まず小さい額、通れば組の全部と、一部だけ返す額を試す。→ (試算が通ったもの, 失敗の一覧)"""
    order = sorted((u for u, d in debts.items() if d > 0 and has(users, u, coll)), key=lambda u: -debts[u])
    total = sum(debts[u] for u in order[:MAX_USERS])
    good, why = [], []
    if not order:
        return good, why

    def one(pool, group, borrow):
        route = [[pool, USDC]]
        try:
            p = decode(["uint256"], call(DRY_ADDR, liq_data(mid, index, group, borrow, route), frm=DRY_OWNER, override=dry_override(), gas=SIM_GAS))[0]
        except Exception as e:  # noqa: BLE001
            why.append(classify_revert(e))
            return None
        good.append({"profit": p, "route": route, "users": group, "borrow": borrow, "index": index, "mid": mid})
        return p
    for pool in m["pools"].get(str(index), []):
        first = min(PROBE, total + 1)
        last = one(pool, prefix(debts, order, first), first)
        if last is None and why[-1][1] == "SwapShort":
            continue
        for g in groups(debts, users, coll):
            one(pool, g, sum(debts[u] for u in g) + 1)
        for amount in PARTS:
            if amount >= total:
                break
            p = one(pool, prefix(debts, order, amount), amount)
            if p is None or (last is not None and p <= last):
                break
            last = p
    return good, why


def gas_usd(best, eth_usd, gas_price):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(best["mid"], best["index"], best["users"], best["borrow"], best["route"]).hex()}
    try:
        gas, src = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
        if gas < 21_000:                  # 12-26 判定役：提供元が 0 を返すことがあった（00:26、ガス代 0 で偽のプラス +0.02 ドル）。取引の最低より小さい答えは使わない
            raise ValueError("estimate_too_small")
    except Exception:  # noqa: BLE001
        gas, src = GAS_FALLBACK * best.get("n", len(best["users"])), "fallback"
    return gas * gas_price / 1e18 * eth_usd + L1_FEE_USD, gas, src


def look(state, mid, m, now, res):
    """期限の後の 1 回分：残っている借金を読み、組ごとに試算し、いちばん良いものを数える。"""
    users = state["users"].get(mid, {})
    alive = [u for u in users if state.get("alive", {}).get(u, 1)]
    with ThreadPoolExecutor(max_workers=4) as ex:      # ETH の値段とガス価格は借金と関係ないので、同時に聞いておく（使うのは案が見つかったときだけ）
        f_debts, f_held = ex.submit(read_debts, mid, alive), ex.submit(held, mid, m, users, alive)
        f_eth, f_gas = ex.submit(call, ETH_FEED, S_ANSWER), ex.submit(rpc, "eth_gasPrice", [])
    debts, users = f_debts.result(), {**users, **f_held.result()}
    state["alive"] = {u: (1 if d > 0 else 0) for u, d in debts.items()}
    cands, whys = [], {}
    for index, coll in enumerate(m["colls"]):
        good, why = try_pools(mid, m, index, debts, users, coll)
        cands += good
        for kind, name in why:
            whys[name] = whys.get(name, 0) + 1
            if kind.startswith("rpc_"):
                fail(res, kind)
    row = {"after_sec": round(now - m["maturity"], 1), "left_users": sum(1 for d in debts.values() if d > 0),
           "left_usd": round(sum(debts.values()) / 1e6, 2), "best_usd": None, "why": whys}
    if cands:
        eth, price = int.from_bytes(f_eth.result()[:32], "big") / 1e8, int(f_gas.result(), 16)
        if not 100 < eth < 100_000 or not price:
            fail(res, "price_unreliable", "ETH の価格かガス単価が読めない")
            return row
        # 12-27：粗利の順ではなく、人数ぶんの見込みのガス代を引いた順に選ぶ。1 案目が見積もりで赤字なら、人数の違う次の案も見る（前は粗利が最大の組が赤字なら終わり）
        order = sorted(cands, key=lambda b: (500_000 + 120_000 * len(b["users"])) * price / 1e18 * eth - b["profit"] / 1e6)
        seen_net = None
        for best in order[:1] + [b for b in order if len(b["users"]) != len(order[0]["users"])][:1]:
            line = with_spares(best, debts, users, m["colls"][best["index"]])
            cost, gas, src = gas_usd({**best, "users": line, "n": len(best["users"])}, eth, price)
            p = best["profit"] / 1e6
            net = p - cost
            if seen_net is None or net > seen_net:
                seen_net = net
                row.update({"best_usd": round(p, 4), "gas_usd": round(cost, 4), "gas": gas, "gas_src": src, "net_usd": round(net, 4), "n": len(best["users"]), "spares": len(line) - len(best["users"]), "borrow_usd": round(best["borrow"] / 1e6, 2)})
            if net > 0:
                break
        res["opportunities"] += 1
        if net <= 0:
            fail(res, "sim_negative")
            return row
        # 12-23 19:20：残りの借金も目印に入れる。前は同じ人たちだと 20 秒待ったので、一部を返した（か他人が返した）後の残りをすぐ出せなかった
        # 12-27：全員と担保の番号で見分ける（前は先頭の約 5 人だけで、後ろだけ違う同額の組も「依頼済み」にしていた）
        key = kec((mid + str(best["index"]) + ",".join(best["users"])).encode()).hex()[:16] + ":" + str(sum(debts.get(u, 0) for u in best["users"]))
        sent = state.setdefault("sent", {})
        if now - sent.get(key, 0) >= RESEND_SEC:
            first = key not in sent
            sent[key] = now
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"期限切れ {len(best['users'])} 人 {best['borrow'] / 1e6:.0f} USDC 純益 {net:.4f} ドル",
                "data": "0x" + liq_data(mid, best["index"], line, best["borrow"], best["route"], min_profit_floor(best["profit"], p, cost)).hex()})
            if first and not any(u in state.setdefault("counted", {}) for u in best["users"]):      # 同じ借り手は 1 回だけ数える
                for u in best["users"]:
                    state["counted"][u] = int(now)
                res["sim_positive_step"] += 1
                res["positive"] += 1
                res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    return row


def _step(state, res):
    t0 = time.time()
    try:
        load_markets(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "Midnight の市場が読めない")
        res["errors"] += 1
        return
    head = int(rpc("eth_blockNumber", []), 16)
    # 12-23：期限の 2 分前から 11 分後までは古い側を読まない（さかのぼりの遅れで、黒字になる 83 秒後を見逃さないように）
    hot = is_hot(state, t0)
    fresh = scan(state, head, res, back=not hot)
    due = [(i, m) for i, m in state["markets"].items() if m["maturity"] + WATCH_FROM - WATCH_SEC <= t0 <= m["maturity"] + WATCH_TO]
    log = state.setdefault("watch_log", [])
    for i, m in due:
        while time.time() < t0 + WATCH_SEC:
            now = time.time()
            if now < m["maturity"] + WATCH_FROM:
                time.sleep(min(1.0, m["maturity"] + WATCH_FROM - now))
                continue
            row = look(state, i, m, now, res)
            log.append(row)
            if res.get("intents"):
                break                        # 依頼はこの回が終わると送る係に渡る。早く終えて渡す
            time.sleep(RACE_GAP if now < m["maturity"] + RACE_TO else WATCH_GAP)
    if len(log) > 1500:                      # 12-25：間を短くしたので、期限の直後の行（first_positive）が押し出されないように 600 → 1500
        state["watch_log"] = log = log[-1500:]
    if not due:
        fail(res, "no_opportunity")
        if t0 - state.get("debts_t", 0) > 1800:      # ふだんは 30 分ごとに残りを数える
            state["left"] = {i: summary(read_debts(i, list(state["users"].get(i, {})))) for i in state["markets"]}
            state["debts_t"] = t0
    takes = state.setdefault("takes", [])
    takes += fresh
    state["takes"] = takes = takes[-300:]
    good = [r for r in log if (r.get("net_usd") or 0) > 0]
    res.update({
        "head": head, "markets": len(state["markets"]), "users": sum(len(v) for v in state["users"].values()), "left": state.get("left"),
        "next": [{"market": i[:10], "maturity": m["maturity"], "in_sec": int(m["maturity"] - t0), "pools": m["pools"]} for i, m in state["markets"].items()],
        "scan": {"fwd": state["fwd"], "back": state["back"], "back_floor": state["back_floor"]},
        "third_party_liqs": len(fresh), "takes_n": len(takes), "takes_usd": round(sum(x["repaid"] for x in takes), 2),
        "earner_seen": sum(1 for x in takes if x["by"] in EARNERS), "first_take": takes[0] if takes else None,
        "first_positive": good[0] if good else None, "best_positive": max(good, key=lambda r: r["net_usd"]) if good else None,
        "watch_n": len(log), "watch_last": log[-3:], "sim_positive_now": 1 if log and due and (log[-1].get("net_usd") or 0) > 0 else 0,
        "sec": round(time.time() - t0, 2),
    })


def summary(debts):
    v = sorted((d / 1e6 for d in debts.values() if d > 0), reverse=True)
    return {"n": len(v), "usd": round(sum(v), 2), "top": [round(x, 2) for x in v[:5]]}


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
# tests/test_fb_liq_midnight_base.py が、作り直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100d65780639120cb4e146100e8578063d8fbc83314610109578063fa461e331461011c575f80fd5b806331f570721461007e5780637372014e146100935780637a4e4ecf146100c3575b5f80fd5b61009161008c366004610ef6565b61012f565b005b6002546100a6906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100916100d1366004610f55565b61044f565b5f546100a6906001600160a01b031681565b6100fb6100f6366004610fc0565b610494565b6040519081526020016100ba565b6001546100a6906001600160a01b031681565b61009161012a36600461107b565b6107f0565b6001546001600160a01b03163314158061014c5750600354600114155b1561016a57604051630d84beff60e31b815260040160405180910390fd5b5f80808061017a8587018761123e565b600254604051633f08041b60e21b81526004810186905294985092965090945092505f916001600160a01b039091169063fc20106c906024015f60405180830381865afa1580156101cd573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f191682016040526101f491908101906113be565b6040810151600254919250610212916001600160a01b03168a610869565b5f805b845181101561025e5761024383888888858151811061023657610236611489565b602002602001015161095e565b156102565781610252816114b1565b9250505b600101610215565b50805f0361027f57604051636e902f5b60e11b815260040160405180910390fd5b5f8260600151868151811061029657610296611489565b6020908102919091010151516040516370a0823160e01b81523060048201529091505f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102e9573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061030d91906114c9565b90505f5b855181101561036a5761033e86828151811061032f5761032f611489565b60200260200101518484610b34565b915085818151811061035257610352611489565b60209081029190910181015101519250600101610311565b5060408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156103b3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103d791906114c9565b90508b8110156104095760405163ba0e3cc360e01b815260048101829052602481018d90526044015b60405180910390fd5b604085015160025461042591906001600160a01b03165f610869565b604085015160015461044191906001600160a01b03168e610869565b505050505050505050505050565b5f546001600160a01b03163314610479576040516330cd747160e01b815260040160405180910390fd5b5f546104909083906001600160a01b031683610e82565b5050565b5f80546001600160a01b031633146104bf576040516330cd747160e01b815260040160405180910390fd5b600354156104e057604051633ef3337560e01b815260040160405180910390fd5b600254604051633f08041b60e21b8152600481018b90525f916001600160a01b03169063fc20106c906024015f60405180830381865afa158015610526573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f1916820160405261054d91908101906113be565b6040015190508315806105605750600384115b806105b057506001600160a01b038116858561057d6001826114e0565b81811061058c5761058c611489565b90506040020160200160208101906105a491906114f9565b6001600160a01b031614155b156105ce5760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610617573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061063b91906114c9565b905060015f9054906101000a90046001600160a01b03166001600160a01b031663e0232b4283898e8e8e8e8d8d60405160200161067d9695949392919061151b565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016106aa93929190611624565b5f604051808303815f87803b1580156106c1575f80fd5b505af11580156106d3573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa15801561071b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061073f91906114c9565b905081811161074e575f610758565b61075882826114e0565b9350848410156107855760405163c7cdcdad60e01b81526004810185905260248101869052604401610400565b5f60035580156107a6575f546107a69084906001600160a01b031683610e82565b604080518a8152602081018690528d917f80ac5fd24af441fabbc2cf0b40d6b9110c9c1637bd77dcb5f70b12dba26d1a65910160405180910390a250505098975050505050505050565b6004546001600160a01b03163314158061081357506004546001600160a01b0316155b806108215750600354600114155b1561083f57604051630d84beff60e31b815260040160405180910390fd5b600554610863906001600160a01b0316335f871361085d5785610e82565b86610e82565b50505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506040516108cd9190611653565b5f604051808303815f865af19150503d805f8114610906576040519150601f19603f3d011682016040523d82523d5f602084013e61090b565b606091505b50915091508115806109395750805115801590610939575080806020019051810190610937919061166e565b155b1561095757604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6002546040516349d7a8e160e11b8152600481018590526001600160a01b0383811660248301525f9283929116906393af51c290604401602060405180830381865afa1580156109b0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d491906114c9565b60408088015190516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a21573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a4591906114c9565b905080821115610a53578091505b815f03610a64575f92505050610b2c565b600254604080516020810182525f80825291516001600160a01b0390931692634f2c004960e11b92610aa8928c928b929189918c91600191309186916024016116f3565b60408051601f198184030181529181526020820180516001600160e01b03166001600160e01b0319909416939093179092529051610ae69190611653565b5f604051808303815f865af19150503d805f8114610b1f576040519150601f19603f3d011682016040523d82523d5f602084013e610b24565b606091505b509093505050505b949350505050565b5f811580610b575750826001600160a01b031684602001516001600160a01b0316145b15610b755760405163c4c321d160e01b815260040160405180910390fd5b60208401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610bbd573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610be191906114c9565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c28573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c4c91906114c9565b60208701518751600480546001600160a01b03199081166001600160a01b03938416908117909255600580548b851692168217905593945091169091109063128acb0830838881610cb15773fffd8963efd1fc6a506488495d951d5263988d25610cb8565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610d1f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d4391906117fa565b5050600480546001600160a01b031990811682556005805490911690556040516370a0823160e01b815230918101919091525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610da6573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dca91906114c9565b610dd490846114e0565b9050858114610e005760405163ba0e3cc360e01b81526004810182905260248101879052604401610400565b60208801516040516370a0823160e01b815230600482015285916001600160a01b0316906370a0823190602401602060405180830381865afa158015610e48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e6c91906114c9565b610e7691906114e0565b98975050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610894565b5f8083601f840112610ec1575f80fd5b50813567ffffffffffffffff811115610ed8575f80fd5b602083019150836020828501011115610eef575f80fd5b9250929050565b5f805f60408486031215610f08575f80fd5b83359250602084013567ffffffffffffffff811115610f25575f80fd5b610f3186828701610eb1565b9497909650939450505050565b6001600160a01b0381168114610f52575f80fd5b50565b5f8060408385031215610f66575f80fd5b8235610f7181610f3e565b946020939093013593505050565b5f8083601f840112610f8f575f80fd5b50813567ffffffffffffffff811115610fa6575f80fd5b6020830191508360208260061b8501011115610eef575f80fd5b5f805f805f805f8060c0898b031215610fd7575f80fd5b8835975060208901359650604089013567ffffffffffffffff80821115610ffc575f80fd5b818b0191508b601f83011261100f575f80fd5b81358181111561101d575f80fd5b8c60208260051b8501011115611031575f80fd5b6020830198508097505060608b0135955060808b0135915080821115611055575f80fd5b506110628b828c01610f7f565b999c989b50969995989497949560a00135949350505050565b5f805f806060858703121561108e575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110b2575f80fd5b6110be87828801610eb1565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff81118282101715611101576111016110ca565b60405290565b6040516080810167ffffffffffffffff81118282101715611101576111016110ca565b604051610100810167ffffffffffffffff81118282101715611101576111016110ca565b604051601f8201601f1916810167ffffffffffffffff81118282101715611177576111776110ca565b604052919050565b5f67ffffffffffffffff821115611198576111986110ca565b5060051b60200190565b5f82601f8301126111b1575f80fd5b813560206111c66111c18361117f565b61114e565b82815260069290921b840181019181810190868411156111e4575f80fd5b8286015b8481101561123357604081890312156111ff575f80fd5b6112076110de565b813561121281610f3e565b81528185013561122181610f3e565b818601528352918301916040016111e8565b509695505050505050565b5f805f8060808587031215611251575f80fd5b843593506020808601359350604086013567ffffffffffffffff80821115611277575f80fd5b818801915088601f83011261128a575f80fd5b81356112986111c18261117f565b81815260059190911b8301840190848101908b8311156112b6575f80fd5b938501935b828510156112dd5784356112ce81610f3e565b825293850193908501906112bb565b9650505060608801359250808311156112f4575f80fd5b5050611302878288016111a2565b91505092959194509250565b805161131981610f3e565b919050565b5f82601f83011261132d575f80fd5b8151602061133d6111c18361117f565b82815260079290921b8401810191818101908684111561135b575f80fd5b8286015b848110156112335760808189031215611376575f80fd5b61137e611107565b815161138981610f3e565b81528185015185820152604080830151908201526060808301516113ac81610f3e565b9082015283529183019160800161135f565b5f602082840312156113ce575f80fd5b815167ffffffffffffffff808211156113e5575f80fd5b9083019061010082860312156113f9575f80fd5b61140161112a565b825181526114116020840161130e565b60208201526114226040840161130e565b6040820152606083015182811115611438575f80fd5b6114448782860161131e565b6060830152506080830151608082015260a083015160a082015261146a60c0840161130e565b60c082015261147b60e0840161130e565b60e082015295945050505050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b5f600182016114c2576114c261149d565b5060010190565b5f602082840312156114d9575f80fd5b5051919050565b818103818111156114f3576114f361149d565b92915050565b5f60208284031215611509575f80fd5b813561151481610f3e565b9392505050565b5f60808201888352602088818501526040608060408601528288845260a0860190508993505f5b8981101561157057843561155581610f3e565b6001600160a01b031682529383019390830190600101611542565b50858103606087015286815282019250865f5b878110156115c657813561159681610f3e565b6001600160a01b03908116865282850135906115b182610f3e565b16858501529382019390820190600101611583565b50929b9a5050505050505050505050565b5f5b838110156115f15781810151838201526020016115d9565b50505f910152565b5f81518084526116108160208601602086016115d7565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61164a60608301846115f9565b95945050505050565b5f82516116648184602087016115d7565b9190910192915050565b5f6020828403121561167e575f80fd5b81518015158114611514575f80fd5b5f815180845260208085019450602084015f5b838110156116e857815180516001600160a01b03908116895284820151858a0152604080830151908a01526060918201511690880152608090960195908201906001016116a0565b509495945050505050565b6101208082528a519082015260208a01516001600160a01b0390811661014083015260408b01511661016082015260608a015161010061018083018190525f919061174261022085018361168d565b915060808d01516101a085015260a08d01516101c085015260c08d01516117756101e08601826001600160a01b03169052565b5060e08d01516001600160a01b038116610200860152508b60208501528a60408501528960608501526117b3608085018a6001600160a01b03169052565b87151560a08501526001600160a01b03871660c08501526001600160a01b03861660e0850152838203908401526117ea81856115f9565b9c9b505050505050505050505050565b5f806040838503121561180b575f80fd5b50508051602090910151909290915056fea2646970667358221220ab5a2ba00654540a71062a718c6a76add5297edf3e27216bbc98f61850affee464736f6c63430008180033"
