"""fb_keeper_arcadia_base：Arcadia（Base、LP などを担保にする貸し借り）の清算の競売の「始め」と「終わり」を呼ぶと出る報酬（借金の 0.12% ずつ）。元手なし。paper。

作り手：builder-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：清算の契約 0xa4b0b9fd… の liquidateAccount(口座)（割れた口座の競売を始める）と endAuction(口座)（持ち主が競売の途中で返した時に終わらせる）は誰でも呼べる。
  報酬は貸し手のプールの預かり分として付き、withdrawFromLendingPool で同じ取引の中で本物の USDC・WETH・cbBTC になる。cbBTC は同じ取引の中で USDC に売る。
まねた相手（調査役のノート notes/earners/2026-12-23-base-arcadia-liquidation-keeper.md）：
  終わり＝0xc516ae3b37b820ec4660433e3bb11c4228f60203：0x14c80c195e3f917296857f1fbf71bc2def1c2b80a6e1d4a6044fa1e658b16768（endAuction、ブロック 66,183,420）
  始め＝0x4da6fa436965c02fd72088e95eb84038ebc299aa：0x87f880233ba9319f8b716e21c5d7fd39c4ea8c63dfb1b9e4d114116982082ea2（契約 0x38e42620 から liquidateAccount、ブロック 66,170,445）
正直な限界：12-05 の値下がりの 10 時間に 55 件あったが、ふだんの日は 0 件かもしれない。「始め」は割れてから 1〜5 秒（1 ブロック 0.2 秒）で取られていた。
  「買い」（bid）は担保の LP をほどいて売る作りが要るので、この単位には入れない。
やること（毎回）：
  1. 借金のある口座の一覧：工場 0xda14fdd7…（口座 15,495 個、12-23）の全部の借金を 1 度読み、そのあとは借金のトークンの Transfer（0 番地から）で足す。半日ごとに全部読み直す。
  2. 1 回の eth_call の中で、余裕の小さい口座の isAccountLiquidatable()、全部の口座の inAuction()、競売中の口座の endAuction の試しをまとめて聞く。
  3. 取れるものがあれば、本番と同じ取引（live/Contract.sol の run）を試算する。利益は owner に届いた USDC・WETH − ガス代。
  4. 取れるものが無い時だけ、余裕の読み直し（少しずつ）・一覧の読み足し・相手の記録（だれがいつ取ったか、先に試算でプラスを出していたか）をする。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_arcadia_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

LIQUIDATOR = "0xa4b0b9fd1d91fa2de44f6abfd59cc14ba1e1a7af"
FACTORY = "0xda14fdd72345c4d2511357214c5b89a919768e59"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
WETH = "0x4200000000000000000000000000000000000006"
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
MARKET = "0xfbb6eed8e7aa03b138556eedaf5d271a5e1e43ef"        # Uniswap v3 の USDC/cbBTC 0.05%（工場 0x33128a8f…、token0・token1・fee を 12-23 に読んだ）
# 貸し手のプール：（名前, 番地, 借金の桁, 報酬の桁）。cbBTC の報酬は USDC で届く
POOLS = [("USDC", "0x3ec4a293fb906dd2cd440c20decb250def141df1", 6, 6), ("WETH", "0x803ea69c7e87d1d6c86adeb40cb636cc0e6b98e2", 18, 18),
         ("cbBTC", "0xa37e9b4369dc20940009030bfbc2088f09645e3b", 8, 6)]
FEEDS = ["0x71041dddad3595f9ced3dccfbe3d1f4b0a16bb70", "0x64c911996d3c6ac71f9b455b1e8e7266bcbd848f"]   # Chainlink の ETH/USD・BTC/USD（8 桁）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
DRY_ADDR = "0x00000000000000000000000000000000000fb1ac"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MIN_DEBT_USD = 250.0                                       # 報酬が 0.3 ドルに届かない口座は見ない
MIN_NET_USD = 0.3                                          # 送る係は同じ単位を 60 秒に 1 本しか出さない：小さい報酬で枠を使わない
L1_FEE_USD = 0.001                                         # fb_liq_moonwell_base の実測に合わせた多めの値
SIM_GAS = 30_000_000
GAS_GUESS = 1_000_000                                      # 1 口座の目安（12-05 の再現：始め 63〜97 万・終わり 51〜68 万）
HOT_RATIO, MAX_HOT = 1.10, 50                              # 毎回 isAccountLiquidatable を聞く口座（1 口座 約 20 万ガス）
MAX_AUCTIONS = 30                                          # 毎回 endAuction を試す口座（1 口座 約 50 万ガス）
MAX_BATCH, BATCH_COST_USD = 8, 1.0                          # 1 取引に入れる口座の数と、ガス代の目安の上限（本番の 1 回の上限 2 ドルより低く）
MAX_INTENTS = 3
RESEND_SEC = 15                                            # 同じ依頼は、この秒数たつか、ガス価格が 2 割下がるまで出し直さない
VALUE_GAP, VALUE_CHUNK, VALUE_SEC = 10, 25, 15             # 余裕の読み直し：10 秒おきに 25 口座ずつ（初めは 15 秒まで続けて）
VALUE_RETRY = 3                                            # 余裕が読めない口座は、続けてこの回数まで先に読み直す。その後は普通の順番に戻す
SCAN_CHUNK, SCAN_SEC, RESCAN = 400, 12, 43200              # 工場の口座の全部の読み：400 個ずつ・1 回 12 秒まで・半日ごと
LOG_GAP, LOG_CHUNK, LOG_TRIES = 15, 2000, 3
WATCH_BLOCKS = 200                                         # この幅の中に見た回があれば「見ていた」とする（40 秒）
OPEN_KEEP = 3000
BACK = (1, 5, 10, 25, 50, 150, 300)                        # 取られた機会が、何ブロック前から取れたかを試すブロック

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_START = "0x" + kec(b"AuctionStarted(address,address,uint128)").hex()
T_FINISH = "0x" + kec(b"AuctionFinished(address,address,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
ZERO = "0x" + "0" * 64
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_BLOCK = sel("getBlockNumber()")
S_PRICE = sel("latestAnswer()")
S_COUNT = sel("allAccountsLength()")
S_AT = sel("allAccounts(uint256)")
S_DEBT = sel("maxWithdraw(address)")                        # 借金のトークンでの、利息こみの借金
S_LIQABLE = sel("isAccountLiquidatable()")
S_INAUC = sel("inAuction()")
S_VALUE = sel("getLiquidationValue()")
S_USED = sel("getUsedMargin()")
S_START = sel("liquidateAccount(address)")
S_END = sel("endAuction(address)")
S_RUN = sel("run(uint256,address[],bool[],uint256)")
REVERT_KIND = {
    "0x" + sel("NotEnough(uint256,uint256)").hex(): ("sim_negative", "NotEnough"),
    "0x" + sel("NotAllSold(uint256)").hex(): ("sim_revert_route", "NotAllSold"),
    "0x" + sel("NotOwner()").hex(): ("sim_revert_route", "NotOwner"),
    "0x" + sel("LowGas()").hex(): ("sim_revert_route", "LowGas"),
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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def eth_call(tx, block="latest", override=None):
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []), 30)[2:])


def multicall(calls, block="latest"):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    ret = eth_call({"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, block)
    out = [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], ret)[0]]
    if len(out) != len(calls):
        raise ValueError("multicall_length")
    return out


def num(r):
    """multicall の 1 行 → 数。読めなければ None。"""
    return int.from_bytes(r[1][:32], "big") if r[0] and len(r[1]) >= 32 else None


def word(x):
    return (int(x, 16) if isinstance(x, str) else int(x)).to_bytes(32, "big")


def debt_usd(state, a):
    p, debt = state["debt"][a][:2]
    return (debt or 0) / 10 ** POOLS[p][2] * ([1.0] + state["px"])[p]


def scan(state, now):
    """工場の口座を全部読み、借金のある口座を state["debt"] に入れる。1 回で終わらなければ次の回に続ける。"""
    sc = state.setdefault("scan", {"next": 0, "total": None, "done_t": 0})
    if sc["total"] is not None and sc["next"] >= sc["total"] and now - sc["done_t"] < RESCAN:
        return
    t0 = time.time()
    if sc["total"] is None or sc["next"] >= sc["total"]:
        sc.update({"next": 0, "total": num(multicall([(FACTORY, S_COUNT)])[0])})
        if not sc["total"]:
            sc["total"] = None
            raise ValueError("market_config_bad")
    while sc["next"] < sc["total"] and time.time() - t0 < SCAN_SEC:
        ids = range(sc["next"], min(sc["total"], sc["next"] + SCAN_CHUNK))
        accs = [num(r) for r in multicall([(FACTORY, S_AT + word(i)) for i in ids])]
        if None in accs:
            raise ValueError("market_config_bad")
        accs = ["0x" + a.to_bytes(20, "big").hex() for a in accs]
        rows = multicall([(p[1], S_DEBT + word(a)) for p in POOLS for a in accs])
        for i, a in enumerate(accs):
            for p in range(len(POOLS)):
                d = num(rows[p * len(accs) + i])
                if d:
                    old = state["debt"].get(a)
                    state["debt"][a] = [p, d] + (old[2:] if old and old[0] == p else [None, 0])
        sc["next"] += len(accs)
    if sc["next"] >= sc["total"]:
        sc["done_t"] = now


def read_values(state, now, block="latest"):
    """余裕（清算の値 ÷ 使っている証拠金）の読み直し。古いものから少しずつ。まだ読んでいない口座があるうちは続けて読む。"""
    if not state["debt"] or (now - state.get("value_t", 0) < VALUE_GAP and all(v[3] for v in state["debt"].values())):
        return
    t0, miss = time.time(), state.setdefault("value_miss", {})
    while True:
        part = sorted(state["debt"], key=lambda a: state["debt"][a][3])[:VALUE_CHUNK]
        rows = multicall([c for a in part for c in ((a, S_VALUE), (a, S_USED), (POOLS[state["debt"][a][0]][1], S_DEBT + word(a)))], block)
        for i, a in enumerate(part):
            value, used, debt = (num(r) for r in rows[3 * i:3 * i + 3])
            if a in (state.get("auction") or []):               # 競売中は、持ち主が全部返しても終わりの報酬（始めの借金の 0.12%）が残る：借金は減らさない
                debt = max(debt or 0, state["debt"][a][1]) or debt
            if debt == 0:                                       # 返し終わった
                state["debt"].pop(a)
                miss.pop(a, None)
            elif None in (value, used, debt):                   # 12-27：読めなかっただけでは消さない。前の値のまま残し、次の回に先に読み直す（1 ＝ いちばん古い扱い。0 は「まだ読んでいない」）
                miss[a] = miss.get(a, 0) + 1
                state["debt"][a][3] = 1 if miss[a] <= VALUE_RETRY else now
            else:
                state["debt"][a] = [state["debt"][a][0], debt, round(value / used, 4) if used else 99.0, now]
                miss.pop(a, None)
        state["value_t"] = now
        if time.time() - t0 > VALUE_SEC or all(v[3] for v in state["debt"].values()):
            return


def watch(state, block="latest"):
    """1 回の eth_call で、今のブロック・値段・始められる口座・終われる口座・競売中の口座を読む。→ (ブロック, [(種類, 口座)])"""
    big = [a for a in state["debt"] if debt_usd(state, a) >= MIN_DEBT_USD or not state["px"][0]]
    miss, was = state.get("value_miss") or {}, state.get("auction") or []      # 余裕がずっと読めない口座は後ろへ（50 人の枠を取らない）
    hot = sorted((a for a in big if (state["debt"][a][2] or 0) < HOT_RATIO), key=lambda a: (miss.get(a, 0) > VALUE_RETRY, state["debt"][a][2] or 0, a))[:MAX_HOT]
    auc = [a for a in state.get("auction") or [] if a in state["debt"]][:MAX_AUCTIONS]
    rows = multicall([(MULTICALL3, S_BLOCK)] + [(f, S_PRICE) for f in FEEDS] + [(a, S_LIQABLE) for a in hot] + [(a, S_INAUC) for a in big]
                     + [(LIQUIDATOR, S_END + word(a)) for a in auc], block)
    head, px = num(rows[0]), [(num(r) or 0) / 1e8 for r in rows[1:3]]
    if head is None:
        raise ValueError("market_config_bad")
    state["px"] = [px[0] if 50 < px[0] < 100_000 else 0.0, px[1] if 1000 < px[1] < 5_000_000 else 0.0]
    k = 3 + len(hot)
    inauc = {a for a, r in zip(big, rows[k:]) if num(r) or (num(r) is None and a in was)}      # 12-27：読めなければ、前の回のまま
    found = [("start", a) for a, r in zip(hot, rows[3:k]) if num(r) and a not in inauc]
    found += [("end", a) for a, r in zip(auc, rows[k + len(big):]) if r[0]]
    state["auction"] = sorted(inauc, key=lambda a: -debt_usd(state, a))
    state["hot_n"] = len(hot)
    return head, sorted(found, key=lambda x: -debt_usd(state, x[1]))


# ---------- 試算 ----------

def run_data(pool, items, min_out):
    """本番で送るのと同じ calldata。items は [(種類, 口座)]。"""
    return S_RUN + encode(["uint256", "address[]", "bool[]", "uint256"], [pool, [a for _, a in items], [k == "end" for k, _ in items], min_out])


def dry_override():
    slots = [DRY_OWNER, LIQUIDATOR] + [p[1] for p in POOLS] + [USDC, CBBTC, MARKET]
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + word(i).hex(): "0x" + word(a).hex() for i, a in enumerate(slots)}}}


def dry_tx(pool, items):
    return {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(pool, items, 1).hex()}


def simulate(pool, items, block="latest"):
    """本番と同じ取引を試す。→ owner に届く額（報酬の通貨の最小の単位）"""
    return int.from_bytes(eth_call({**dry_tx(pool, items), "gas": hex(SIM_GAS)}, block, dry_override())[:32], "big")


def gas_of(pool, items):
    try:
        return int(rpc("eth_estimateGas", [dry_tx(pool, items), "latest", dry_override()], 30), 16), 0
    except Exception:  # noqa: BLE001
        return GAS_GUESS * len(items), 1


def out_px(state, pool):
    return state["px"][0] if POOLS[pool][0] == "WETH" else 1.0


def min_out_for(got, cost_usd, px, dec):
    """本番の下限：ガス代の 1.5 倍（報酬の通貨で）。試算がそれに届かないときは None（依頼を出さない）。"""
    floor = int(cost_usd * 1.5 / px * 10 ** dec) + 1
    return None if got < floor else floor


# ---------- 相手 ----------

def open_since(kind, pool, account, blk):
    """取られた機会が、何ブロック前から取れたか（相手の分。自分の成績には数えない）。→ {何ブロック前: 報酬 か 断られた理由}"""
    out = {}
    for n in BACK:
        try:
            out[str(n)] = simulate(pool, [(kind, account)], hex(blk - n))
        except Exception as e:  # noqa: BLE001
            out[str(n)] = classify_revert(e)[1]
            break
    return out


def study(state, head, res):
    """プールのログから、新しい借り手を足し、だれがいつ取ったかを残す。先に試算でプラスを出していた → won_race、
    見ていたのに見えないうちに取られた → lost_race、その前を見ていなかった → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    fwd = state.setdefault("fwd", max(0, head - LOG_CHUNK))
    if head - fwd > LOG_CHUNK * LOG_TRIES * 4:              # 止まっていた間が長い：ログは飛ばし、口座を全部読み直す
        state["fwd"] = fwd = head - LOG_CHUNK
        state["scan"] = {"next": 0, "total": None, "done_t": 0}
    idx = {p[1]: i for i, p in enumerate(POOLS)}
    for _ in range(LOG_TRIES):
        to = min(head, fwd + LOG_CHUNK - 1)
        if fwd > to:
            return
        try:
            logs = rpc("eth_getLogs", [{"address": [p[1] for p in POOLS], "topics": [[T_TRANSFER, T_START, T_FINISH]], "fromBlock": hex(fwd), "toBlock": hex(to)}], 30) or []
        except Exception as e:  # noqa: BLE001
            return fail(res, rpc_kind(e), "logs:" + str(e)[:120])
        state["fwd"] = fwd = to + 1
        for lg in sorted(logs, key=lambda x: (int(x["blockNumber"], 16), int(x["logIndex"], 16))):
            pool, tp = idx[lg["address"].lower()], lg["topics"]
            if tp[0] == T_TRANSFER:
                a = "0x" + tp[2][-40:].lower()
                if tp[1] == ZERO and (a not in state["debt"] or state["debt"][a][0] != pool):
                    state["debt"][a] = [pool, 0, None, 0]
                elif a in state["debt"] and tp[1] == ZERO:
                    state["debt"][a][3] = 0                 # 借り増し：余裕を先に読み直す
                continue
            a, w = "0x" + tp[1][-40:].lower(), [int(lg["data"][i:i + 64], 16) for i in range(2, len(lg["data"]) - 63, 64)]
            blk = int(lg["blockNumber"], 16)
            if tp[0] == T_FINISH and (w[4] or w[5]):        # 買い（bid）で終わった競売。この単位の相手ではない
                state["bought"] = state.get("bought", 0) + 1
                state["open"].pop("end:" + a, None)
                continue
            kind = "start" if tp[0] == T_START else "end"
            if kind == "start":                             # 競売になった口座は、一覧に無くても見る
                state["debt"][a] = [pool, max(w[0], (state["debt"].get(a) or [0, 0])[1])] + (state["debt"].get(a) or [0, 0, None, 0])[2:]
                state["auction"] = [x for x in state.get("auction") or [] if x != a] + [a]
            ep = state["open"].pop(f"{kind}:{a}", None)
            watched = any(blk - WATCH_BLOCKS <= h < blk for h in state.get("heads") or [])
            k = "won_race" if ep and ep["block"] < blk else "lost_race" if watched else "unknown"
            cum[k] += 1
            if k == "lost_race":
                fail(res, "race_lost")
            row = {"kind": kind, "pool": POOLS[pool][0], "account": a, "debt": round(w[0] / 10 ** POOLS[pool][2], 6), "block": blk, "tx": lg["transactionHash"], "race": k,
                   "blocks_open": blk - ep["block"] if ep and ep["block"] < blk else None}
            try:
                row["by"] = (rpc("eth_getTransactionByHash", [lg["transactionHash"]]) or {}).get("from")
            except Exception:  # noqa: BLE001
                pass
            row["open_before"] = open_since(kind, pool, a, blk)
            state["takes"] = (state.get("takes") or [])[-29:] + [row]


# ---------- 1 回 ----------

def ask(state, res, key, data, why, now, gas_price):
    """送る係への依頼。同じ機会は、時間がたつかガス価格が下がるまで出し直さない。"""
    old = (state.get("asked") or {}).get(key)
    if len(res.get("intents") or []) >= MAX_INTENTS or (old and now - old["t"] < RESEND_SEC and gas_price > old["g"] * 0.8):
        return
    state["asked"] = {**{k: v for k, v in (state.get("asked") or {}).items() if now - v["t"] < 3600}, key: {"t": now, "g": gas_price}}
    res.setdefault("intents", []).append({"chain": CHAIN, "why": why, "data": "0x" + data.hex()})


def _step(state, res):
    t0 = time.time()
    res["sim_positive_now"] = 0
    for k, v in (("debt", {}), ("open", {}), ("px", [0.0, 0.0])):
        state.setdefault(k, v)
    head, found = watch(state)
    state["heads"] = (state.get("heads") or [])[-199:] + [head]
    state["open"] = {k: v for k, v in state["open"].items() if head - v["last"] < OPEN_KEEP}
    rows = []
    if found:
        gas_price = int(rpc("eth_gasPrice", []), 16)
        res["gwei"] = round(gas_price / 1e9, 5)
        res["opportunities"] += sum(f"{k}:{a}" not in state["open"] for k, a in found)
        if not state["px"][0]:
            fail(res, "price_unreliable")
            found = []
    todo = [(p, [x for x in found if state["debt"][x[1]][0] == p]) for p in range(len(POOLS))]
    for p, group in sorted((x for x in todo if x[1]), key=lambda x: -debt_usd(state, x[1][0][1])):
        # 1 本に入れる数：ガス代が 1 回の上限（ドル）に収まるまで。溢れた分は、次の回（1 ブロック後）に取る
        fit = max(1, min(MAX_BATCH, int(BATCH_COST_USD / (GAS_GUESS * gas_price / 1e18 * state["px"][0]))))
        name, _, _, dec = POOLS[p]
        items, px = group[:fit], out_px(state, p)
        row = {"pool": name, "block": head, "found": len(group), "items": [[k, a, round(debt_usd(state, a), 2)] for k, a in items]}
        rows.append(row)
        try:
            got = simulate(p, items)
        except Exception as e:  # noqa: BLE001
            fk, why = classify_revert(e)
            fail(res, fk, f"{name}:{why}")
            row["result"] = why
            continue
        gas, guess = gas_of(p, items)
        cost = gas * gas_price / 1e18 * state["px"][0] + L1_FEE_USD
        net = got / 10 ** dec * px - cost
        row.update({"reward": got / 10 ** dec, "gas": gas, "gas_guess": guess, "gas_usd": round(cost, 4), "net_usd": round(net, 4), "result": "sim_ok"})
        mo = min_out_for(got, cost, px, dec)
        if net < MIN_NET_USD or mo is None:
            fail(res, "sim_negative" if net <= 0 else "dust_skipped")
            continue
        res["sim_positive_now"] += 1
        keys = [f"{k}:{a}" for k, a in items]
        ask(state, res, f"{p}:" + ",".join(sorted(keys)), run_data(p, items, mo), f"Arcadia {name} の競売の始め・終わり {len(items)} 件 純益 {net:.2f} ドル", t0, gas_price)
        fresh = [k for k in keys if k not in state["open"]]
        for k in keys:
            state["open"].setdefault(k, {"block": head})["last"] = head
        if fresh:                                          # 同じ機会は 1 回だけ、新しい分の割合で数える
            # 12-27：報酬は借金に比例するので借金の割合で、ガス代は件数で割る（全部を件数で割ると、小口が増えただけの回に、前に数えた大口の分まで入る）
            part = sum(debt_usd(state, a) for k, a in items if f"{k}:{a}" in fresh) / (sum(debt_usd(state, a) for _, a in items) or 1)
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + got / 10 ** dec * px * part - cost * len(fresh) / len(keys), 6)
    state["seen"] = (state.get("seen") or [])[-19:] + [r for r in rows if r.get("result") == "sim_ok"]
    if not found:
        fail(res, "no_opportunity")
    if not res.get("intents"):                             # 依頼がある回は、すぐ返す（遅れると先を越される）
        for job in (lambda: scan(state, t0), lambda: read_values(state, t0)):
            try:
                job()
            except Exception as e:  # noqa: BLE001
                kind = str(e) if str(e) == "market_config_bad" else classify_revert(e)[0]
                res["errors"] += not kind.startswith("rpc_")
                fail(res, kind, str(e)[:120])
        if t0 - state.get("log_t", 0) >= LOG_GAP:
            state["log_t"] = t0
            study(state, head, res)
    near = sorted((v[2], POOLS[v[0]][0], round(debt_usd(state, a), 2), a) for a, v in state["debt"].items() if v[2] is not None and debt_usd(state, a) >= MIN_DEBT_USD)
    res.update({"head": head, "accounts": len(state["debt"]), "scan": state.get("scan"), "in_auction": len(state["auction"]), "watched_hot": state["hot_n"], "eth_usd": state["px"][0],
                "debt_usd_total": round(sum(debt_usd(state, a) for a in state["debt"]), 2), "nearest": near[:5],
                "debt_usd_below": {str(m): round(sum(x[2] for x in near if x[0] < m), 2) for m in (1.05, 1.1, 1.2)},
                "candidates": rows, "seen": state["seen"][-3:], "race_cum": state.get("race_cum"), "bought_by_bid": state.get("bought", 0), "last_takes": (state.get("takes") or [])[-5:],
                "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        if not kind.startswith("rpc_"):
            res["errors"] += 1
        fail(res, kind, name)
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# ArcadiaKeeper の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061009b575f3560e01c80638da5cb5b116100635780638da5cb5b1461011d578063aa60e7331461012f578063ac4afa3814610142578063e5fa05de14610155578063fa461e3314610176575f80fd5b806319e29c511461009f5780633e413bee146100cf5780634046ebae146100e25780637a4e4ecf146100f557806380f556051461010a575b5f80fd5b6006546100b2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6005546100b2906001600160a01b031681565b6001546100b2906001600160a01b031681565b610108610103366004610a95565b610189565b005b6007546100b2906001600160a01b031681565b5f546100b2906001600160a01b031681565b61010861013d366004610abf565b610247565b6100b2610150366004610abf565b610359565b610168610163366004610b1e565b610378565b6040519081526020016100c6565b610108610184366004610b9a565b6109ae565b5f546001600160a01b031633146101b3576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af1158015610202573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102269190610c20565b61024357604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f546001600160a01b03163314610271576040516330cd747160e01b815260040160405180910390fd5b5f6002826003811061028557610285610c42565b0154604051633c4750df60e01b81523060048201526001600160a01b03909116915081906362c9b0f0908290633c4750df90602401602060405180830381865afa1580156102d5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f99190610c56565b5f5460405160e084901b6001600160e01b031916815260048101929092526001600160a01b031660248201526044015f604051808303815f87803b15801561033f575f80fd5b505af1158015610351573d5f803e3d5ffd5b505050505050565b60028160038110610368575f80fd5b01546001600160a01b0316905081565b5f80546001600160a01b031633146103a3576040516330cd747160e01b815260040160405180910390fd5b5f600288600381106103b7576103b7610c42565b01546001600160a01b031690505f5b86811015610562575f5a90505f8787848181106103e5576103e5610c42565b90506020020160208101906103fa9190610c6d565b15610493576001546001600160a01b0316632872abbc8b8b8681811061042257610422610c42565b90506020020160208101906104379190610c88565b6040516001600160e01b031960e084901b1681526001600160a01b0390911660048201526024015f604051808303815f87803b158015610475575f80fd5b505af1925050508015610486575060015b1561052357506001610523565b6001546001600160a01b0316638ac5d4a38b8b868181106104b6576104b6610c42565b90506020020160208101906104cb9190610c88565b6040516001600160e01b031960e084901b1681526001600160a01b0390911660048201526024015f604051808303815f87803b158015610509575f80fd5b505af192505050801561051a575060015b15610523575060015b8015801561053a5750610537601083610ca3565b5a105b1561055857604051634a48966d60e01b815260040160405180910390fd5b50506001016103c6565b50604051633c4750df60e01b81523060048201525f906001600160a01b03831690633c4750df90602401602060405180830381865afa1580156105a7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105cb9190610c56565b9050805f036105fb57604051638b29af5960e01b81525f6004820152602481018590526044015b60405180910390fd5b5f8960021461066957826001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa158015610640573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106649190610cc2565b610676565b6005546001600160a01b03165b5f80546040516370a0823160e01b81526001600160a01b0391821660048201529293509091908316906370a0823190602401602060405180830381865afa1580156106c3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106e79190610c56565b90508a6002036108935760405163062c9b0f60e41b8152600481018490523060248201526001600160a01b038516906362c9b0f0906044015f604051808303815f87803b158015610736575f80fd5b505af1158015610748573d5f803e3d5ffd5b5050600160085550506007545f8054604051630251596160e31b81526001600160a01b039182166004820152602481018390526044810187905273fffd8963efd1fc6a506488495d951d5263988d25606482015260a0608482015260a48101929092529091169063128acb089060c40160408051808303815f875af11580156107d3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107f79190610cdd565b50505f60088190556006546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610845573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108699190610c56565b9050801561088d5760405163214876d360e11b8152600481018290526024016105f2565b506108f4565b5f5460405163062c9b0f60e41b8152600481018590526001600160a01b039182166024820152908516906362c9b0f0906044015f604051808303815f87803b1580156108dd575f80fd5b505af11580156108ef573d5f803e3d5ffd5b505050505b5f546040516370a0823160e01b81526001600160a01b03918216600482015282918416906370a0823190602401602060405180830381865afa15801561093c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109609190610c56565b61096a9190610cff565b945085851080610978575084155b156109a057604051638b29af5960e01b815260048101869052602481018790526044016105f2565b505050509695505050505050565b6007546001600160a01b0316331415806109cb5750600854600114155b156109e95760405163c4bbea6960e01b815260040160405180910390fd5b60065460405163a9059cbb60e01b8152336004820152602481018590526001600160a01b039091169063a9059cbb906044016020604051808303815f875af1158015610a37573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a5b9190610c20565b610a7857604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b6001600160a01b0381168114610a92575f80fd5b50565b5f8060408385031215610aa6575f80fd5b8235610ab181610a7e565b946020939093013593505050565b5f60208284031215610acf575f80fd5b5035919050565b5f8083601f840112610ae6575f80fd5b50813567ffffffffffffffff811115610afd575f80fd5b6020830191508360208260051b8501011115610b17575f80fd5b9250929050565b5f805f805f8060808789031215610b33575f80fd5b86359550602087013567ffffffffffffffff80821115610b51575f80fd5b610b5d8a838b01610ad6565b90975095506040890135915080821115610b75575f80fd5b50610b8289828a01610ad6565b979a9699509497949695606090950135949350505050565b5f805f8060608587031215610bad575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115610bd2575f80fd5b818701915087601f830112610be5575f80fd5b813581811115610bf3575f80fd5b886020828501011115610c04575f80fd5b95989497505060200194505050565b8015158114610a92575f80fd5b5f60208284031215610c30575f80fd5b8151610c3b81610c13565b9392505050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215610c66575f80fd5b5051919050565b5f60208284031215610c7d575f80fd5b8135610c3b81610c13565b5f60208284031215610c98575f80fd5b8135610c3b81610a7e565b5f82610cbd57634e487b7160e01b5f52601260045260245ffd5b500490565b5f60208284031215610cd2575f80fd5b8151610c3b81610a7e565b5f8060408385031215610cee575f80fd5b505080516020909101519092909150565b81810381811115610d1e57634e487b7160e01b5f52601160045260245ffd5b9291505056fea26469706673582212209b24dec8517033d55525657380e28aac072b8365f7d668daeb506e4bdff7021464736f6c63430008180033"
