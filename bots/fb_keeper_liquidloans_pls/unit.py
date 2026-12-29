"""fb_keeper_liquidloans_pls：LiquidLoans（PulseChain、Liquity v1 型）の割れた Vault の清算を呼ぶと出る報酬（1 個 200 USDL ＋ 担保の 0.5% の PLS）。元手なし。paper。

作り手：builder-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：VaultManager.batchLiquidateVaults(address[]) は誰でも呼べる。借金は Stability Pool が払うので、呼ぶ人は元手を出さない。値段・下限はプロトコルが自分で計算する。
まねた相手（notes/earners/2026-12-23-pulsechain-liquidloans-liquidation.md。どちらも受領書を読んだ）：
  0xb1c9b8d6b1cb132d38ef6a1cbfa228c02c49be78 の 0xf5798956439ab79c91ba38afb5070dca0a65db94cb3a458851b99861bc2427a6（ブロック 28,225,611、6 個、483.65 百万 PLS、ガス 122.82 百万 PLS）
  0x547a396e22f06735aad0e54820ae10137e5ae792 の 0x2b9405c27cd62af393f7d33d550b2f6056c2a4bdfadb9af380ba4127a02809d9（ブロック 28,226,988、1 個、538.9 百万 PLS、ガス 86.13 百万 PLS）
開くきっかけは 2 つ：(a) その Vault の担保の割合が 110% を割る。(b) 全体の担保の割合（TCR）が 150% を割ると、110% より上の Vault も低い順に清算できる（リカバリーモード）。
  12-05 の清算は (b)。低い順に渡さないと、途中で TCR が 150% に戻って残りが清算されず、報酬が減る（0xf5798956 の 6 個：番地の順 194.8、低い順 483.6 百万 PLS）。
正直な限界：この単位は「今のブロックで清算できる」と確かめてから依頼を出す。10 件のうち 9 件は開いた最初のブロックで取られたので、この形で間に合うのは残り 1 件の形だけ。
  開く前に送る作りはオーナーの判断待ちなので作っていない。いつから分かっていたか・いくら取れたかの予想（forecast）だけを残す。
やること（30 秒ごと）：
  1. 1 回の eth_call で、値段・TCR・全部の Vault の担保の割合を読む（今と、ブロックの時刻を 20・40・70 秒進めたもの）。
  2. 今清算できるなら、低い順の Vault の並びで本番と同じ取引（live/Contract.sol の liquidate）を試算し、依頼を出す。利益は owner に届く WPLS − 払うガス代（競りの分を含む）。
  3. 先の時刻で開くと分かったら、開く時刻・Vault・試算の額を残す。40 秒以内に開くなら、その時刻のブロックが出るまで待って 2 をやる。
  4. VaultLiquidated のログから、だれが取ったか、先に試算でプラスを出していたか（won / lost / unknown）、何ブロック前から分かったかを残す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_liquidloans_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

# 番地・つながり（priceFeed、token0・token1）は 12-23 に eth_call で確かめた
VM = "0xd79bfb86fa06e8782b401bc0197d92563602d2ab"          # VaultManager
FEED = "0xc65abc8b9b4b3cee03430f6fc3d8a4760221a113"        # fetchPrice()：1 PLS のドルの値段（18 桁）
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"
USDL = "0x0deed1486bc52aa0d3e6f8849cec5add6598a162"
PAIR = "0x27557d148293d1c8e8f8c5deeab93545b1eb8410"        # PulseX v2 の USDL/WPLS（token0 = USDL）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
DRY_ADDR = "0x00000000000000000000000000000000000fb1d8"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

E18 = 10 ** 18
MCR, CCR = 11 * 10 ** 17, 15 * 10 ** 17                    # 110%・150%
SLOT_SEC = 10                                              # 1 ブロックの時刻の刻み
AHEAD = (2, 4, 7)                                          # 何ブロック先の時刻まで試すか。開く 60〜70 秒前から値段が契約の中にある（10 件中 9 件）
WAIT_SEC, POLL_SEC = 40, 2                                 # この秒数以内に開くなら、1 回の中で待つ
MIN_NET_USD = 0.5
SIM_GAS = 16_000_000
GAS_FIXED, GAS_VAULT = 520_000, 100_000                    # eth_estimateGas が使えないときの目安（相手は 1 個 59 万〜8 個 125 万）
MAX_CANDS, MAX_BATCH = 60, 20                              # 候補に見る数、1 取引に入れる数
IDS_TTL = 600
RESEND_SEC = 60
STUDY_SEC = 120
LOG_CHUNK = 900
# 払うガス代（受け取る PLS に対する割合）。勝者は、開いた最初のブロックで 13〜32%、だれも取らずに 1 ブロック残っていた 1 件では 0.5% を払った（notes/fb）
BID_FIRST = 0.33                                           # 開いた最初のブロックを取りに行くなら（予想に書くだけ。送らない）
BID_LEFT = 0.05                                            # 残っているのを見てから取るとき（依頼・成績に使う）
BID_FLOOR = 1.2                                            # 下限：いまのガス価格のこの倍

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_VLIQ = "0x" + kec(b"VaultLiquidated(address,uint256,uint256,uint8)").hex()
S_COUNT = sel("getVaultOwnersCount()")
S_ID_AT = sel("getVaultFromVaultOwnersArray(uint256)")
S_ICR = sel("getCurrentICR(address,uint256)")
S_TCR = sel("getTCR(uint256)")
S_SIZE = sel("getEntireDebtAndColl(address)")               # 1 語目が借金、2 語目が担保
S_PRICE = sel("fetchPrice()")
S_TIME = sel("getCurrentBlockTimestamp()")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_LIQ = sel("liquidate(address[],uint256)")
REVERT_KIND = {
    "0x" + sel("NotEnough(uint256,uint256)").hex(): ("sim_negative", "NotEnough"),
    "0x" + sel("NotOwner()").hex(): ("sim_revert_route", "NotOwner"),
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
    if "nothing to liquidate" in str(e) or b"nothing to liquidate".hex() in d:
        return "no_opportunity", "nothing to liquidate"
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

def eth_call(tx, block="latest", override=None, at=None):
    """at を渡すと、ブロックの時刻だけをその秒に進めて試す。"""
    extra = [override or {}, {"time": hex(at)}] if at else [override] if override else []
    return bytes.fromhex(rpc("eth_call", [tx, block] + extra, 30)[2:])


def multicall(calls, block="latest", at=None):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    ret = eth_call({"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, block, None, at)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], ret)[0]]


def num(b):
    return int.from_bytes(b[:32], "big")


def u256(*xs):
    return b"".join(int(x).to_bytes(32, "big") for x in xs)


def load_ids(state, now, block="latest"):
    if state.get("ids") and now - state.get("ids_t", 0) < IDS_TTL:
        return
    ok, b = multicall([(VM, S_COUNT)], block)[0]
    n = num(b) if ok and len(b) >= 32 else 0
    if not 0 < n < 3000:
        raise ValueError("market_config_bad")
    got = multicall([(VM, S_ID_AT + u256(i)) for i in range(n)], block)
    if not all(o and len(x) >= 32 for o, x in got):
        raise ValueError("market_config_bad")
    state["ids"], state["ids_t"] = ["0x" + x[12:32].hex() for _, x in got], now


def look(ids, block="latest", at=None):
    """→ {ts, price, tcr, lowest, cands}。cands は清算の候補（担保の割合の低い順）。
    担保の割合は値段に比例するので、値段 1 で読んで、同じ eth_call の中の fetchPrice の値段を掛ける。"""
    r = multicall([(MULTICALL3, S_TIME), (FEED, S_PRICE), (VM, S_TCR + u256(E18))] + [(VM, S_ICR + encode(["address", "uint256"], [v, E18])) for v in ids], block, at)
    if not all(ok and len(b) >= 32 for ok, b in r):
        raise ValueError("market_config_bad")
    ts, price, tcr = (num(b) for _, b in r[:3])
    if at and ts != at:
        raise ValueError("time_override_ignored")          # 時刻の上書きを無視するノードの答えは使わない
    if not price:
        raise ValueError("price_unreliable")
    rows = sorted((num(b) * price // E18, v) for v, (_, b) in zip(ids, r[3:]))
    tcr = tcr * price // E18
    line = max(MCR, tcr) if tcr < CCR else MCR             # リカバリーモードなら、全体の割合より低い Vault も候補（清算するかは VaultManager が決める）
    return {"ts": ts, "price": price, "tcr": tcr, "lowest": rows[0][0] if rows else 0, "cands": [v for r_, v in rows if r_ < line][:MAX_CANDS]}


# ---------- 試算 ----------

def liq_data(ids, min_out):
    """本番で送るのと同じ calldata。"""
    return S_LIQ + encode(["address[]", "uint256"], [ids, min_out])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate([DRY_OWNER, WPLS, VM, PAIR, USDL])}}}


def simulate(ids, block="latest", at=None):
    """本番と同じ取引を試す。→ owner に届く WPLS（wei）"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(ids, 1).hex(), "gas": hex(SIM_GAS)}
    return num(eth_call(tx, block, dry_override(), at))


def orders(cands, size):
    """渡す順番の案。リカバリーモードでは、TCR が 150% に戻ったところで残りが清算されなくなるので、順番で報酬が変わる。
    担保の割合の低い順（0xb1c9b8d6 の liquidateVaults と同じ）、担保の大きい順（0x547a396e は 12-05 に大きい 1 個だけを選んだ）、借金の小さい順、小さい k 個のあとに大きい順。"""
    big = sorted(cands, key=lambda v: -size[v][1])
    small = sorted(cands, key=lambda v: size[v][0])
    out = [list(cands), big, small]
    for k in (1, 2, 3, 5, 8):
        if k < len(cands):
            rest = [v for v in big if v not in small[:k]]
            out.append(small[:k] + rest)
    return [list(x) for x in dict.fromkeys(tuple(o[:MAX_BATCH]) for o in out)]


def plan(cands, block="latest", at=None):
    """案のうち報酬がいちばん大きいもの。報酬が増えなくなったあとの Vault は、ガスが無駄なので落とす。→ (ids, WPLS)"""
    def reward(ids):
        try:
            return simulate(ids, block, at)
        except RpcError as e:
            if classify_revert(e)[0] != "no_opportunity":
                raise
            return 0
    ways = [list(cands)]
    if len(cands) > 1:
        r = multicall([(VM, S_SIZE + encode(["address"], [v])) for v in cands], block, at)
        ways = orders(cands, {v: (num(b), num(b[32:])) if ok and len(b) >= 64 else (0, 0) for v, (ok, b) in zip(cands, r)})
    full, way = max(((reward(w), w) for w in ways), key=lambda x: x[0])
    if not full:
        raise RpcError({"message": "execution reverted: nothing to liquidate"})
    lo, hi = 0, len(way)                                   # 頭の hi 個なら full に届く、lo 個では届かない
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if reward(way[:mid]) >= full * 999 // 1000 else (mid, hi)
    return way[:hi], full if hi == len(way) else simulate(way[:hi], block, at)


def gas_guess(n):
    return GAS_FIXED + GAS_VAULT * n


def gas_of(ids):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(ids, 1).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16), 0
    except Exception:  # noqa: BLE001
        return gas_guess(len(ids)), 1


def bid_price(got, gas, gas_price, share):
    """払うガス価格（wei）：受け取る PLS の share 倍を使い切る値段。下限はいまのガス価格の 1.2 倍。"""
    return max(int(gas_price * BID_FLOOR), int(got * share) // gas)


def min_out_for(got, cost):
    """本番の下限：試算の半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に試算が届かないときは None（依頼を出さない）。"""
    return None if got < cost * 3 // 2 else max(1, got // 2, cost * 3 // 2)


# ---------- 相手 ----------

def liquidations(logs):
    """VaultManager のログ → [(ブロック, 位置, tx, [清算された Vault])]。"""
    by = {}
    for lg in logs:
        if lg["topics"][0] == T_VLIQ and len(lg["topics"]) == 2:
            by.setdefault((int(lg["blockNumber"], 16), int(lg["transactionIndex"], 16), lg["transactionHash"]), []).append("0x" + lg["topics"][1][-40:].lower())
    return [(*k, v) for k, v in sorted(by.items())]


def known_since(ids, blk):
    """相手の分（自分の成績には数えない）。1 つ前のブロックで開いていたか、時刻だけ進めると何ブロック前から候補に見えたか。"""
    out = {"open_1_before": None, "seen_ahead": 0}
    try:
        before = look(ids, hex(blk - 1))["cands"]          # 12-27：Vault の数だけ同じものを読み直していた
        out["open_1_before"] = sum(v in before for v in ids)
        ts = int(rpc("eth_getBlockByNumber", [hex(blk), False])["timestamp"], 16)
        for n in (1, 3, 5, 6, 7, 10):
            if not look(ids, hex(blk - n), ts)["cands"]:
                break
            out["seen_ahead"] = n
    except Exception as e:  # noqa: BLE001
        out["unreadable"] = classify_revert(e)[1] if isinstance(e, RpcError) else str(e)[:60]
    return out


def study(state, head, res):
    """だれがいつ取ったか。先に「今清算できる」試算でプラスを出していた → won_race、見ていたのに見えないうちに取られた → lost_race、見ていなかった → unknown。
    予想（forecast）だけでは won に数えない。forecast_sec は、取られた時刻の何秒前に予想していたか。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0, "forecasted": 0})
    lo = state.setdefault("fwd", max(0, head - LOG_CHUNK))
    to = min(head, lo + LOG_CHUNK - 1)
    if lo > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"address": VM, "topics": [T_VLIQ], "fromBlock": hex(lo), "toBlock": hex(to)}], 30) or []
    except Exception as e:  # noqa: BLE001
        return fail(res, rpc_kind(e), "logs:" + str(e)[:120])
    state["fwd"] = to + 1
    for blk, idx, tx, ids in liquidations(logs):
        state["ids_t"] = 0                                 # 一覧が変わった
        row = {"block": blk, "index": idx, "tx": tx, "n": len(ids), "won_race": 0, "lost_race": 0, "unknown": 0, "blocks_open": [], "forecast_blocks": []}
        watched = any(blk - 6 <= h < blk for h in state.get("heads") or [])
        for v in ids:
            ep, fc = state.setdefault("open", {}).pop(v, None), state.setdefault("fc", {}).pop(v, None)
            k = "won_race" if ep and ep["block"] < blk else "lost_race" if watched else "unknown"
            row[k] += 1
            cum[k] += 1
            row["blocks_open"].append(blk - ep["block"] if ep and ep["block"] < blk else None)
            row["forecast_blocks"].append(blk - fc["block"] if fc and fc["block"] < blk else None)
            cum["forecasted"] += bool(fc and fc["block"] < blk)
            if k == "lost_race":
                fail(res, "race_lost")
        try:
            r = rpc("eth_getTransactionReceipt", [tx]) or {}
            row["by"], row["gas_pls"] = r.get("from"), round(int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16) / 1e18)
        except Exception:  # noqa: BLE001
            pass
        row["known"] = known_since(ids, blk)
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def forecast(state, res, now, head):
    """先の時刻で開くか。開くなら、いちばん早い時刻・Vault・試算の額を残す。→ 開く時刻（無ければ None）"""
    prev, hit = 0, None
    for k in AHEAD:
        x = look(state["ids"], "latest", now["ts"] + k * SLOT_SEC)
        if x["cands"]:
            hit = (k, x)
            break
        prev = k
    if not hit:
        return None
    for k in range(prev + 1, hit[0]):
        x = look(state["ids"], "latest", now["ts"] + k * SLOT_SEC)
        if x["cands"]:
            hit = (k, x)
            break
    k, x = hit
    at = now["ts"] + k * SLOT_SEC
    row = {"block": head, "opens_at": at, "lead_sec": k * SLOT_SEC, "tcr_pct": round(x["tcr"] / 1e16, 2)}
    try:
        ids, got = plan(x["cands"], "latest", at)
        gas = gas_guess(len(ids))
        bid = bid_price(got, gas, int(rpc("eth_gasPrice", []), 16), BID_FIRST)
        row.update({"n": len(ids), "pls": round(got / 1e18), "bid_gwei": round(bid / 1e9), "usd_after_bid": round((got - bid * gas) / 1e18 * x["price"] / 1e18, 2)})
        for v in ids:
            state.setdefault("fc", {}).setdefault(v, {"block": head, "t": at})
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row["result"] = name
        if kind != "no_opportunity":
            fail(res, kind, "forecast:" + name)
    state["forecasts"] = (state.get("forecasts") or [])[-19:] + [row]
    res["forecast"] = row
    return at


def wait_open(at):
    """開く時刻のブロックが出るまで待つ。出なければ False。"""
    end = time.time() + WAIT_SEC + 15
    while time.time() < end:
        if int(rpc("eth_getBlockByNumber", ["latest", False])["timestamp"], 16) >= at:
            return True
        time.sleep(POLL_SEC)
    return False


def take(state, res, now, head, t0):
    """今清算できるもの：試算して依頼を出す。"""
    try:
        ids, got = plan(now["cands"])
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        return fail(res, kind, "take:" + name)             # 候補でも清算できない Vault だけのことがある（Stability Pool より大きいなど）
    gas_price, usd = int(rpc("eth_gasPrice", []), 16), now["price"] / 1e18
    gas, guess = gas_of(ids)
    bid = bid_price(got, gas, gas_price, BID_LEFT)
    cost = gas * bid
    net = (got - cost) / 1e18 * usd
    fresh = [v for v in ids if v not in state["open"]]
    res["opportunities"] += len(fresh)
    row = {"block": head, "n": len(ids), "ids": [v[:10] for v in ids], "tcr_pct": round(now["tcr"] / 1e16, 2), "pls": round(got / 1e18), "gas": gas, "gas_guess": guess,
           "bid_gwei": round(bid / 1e9), "gas_usd": round(cost / 1e18 * usd, 4), "net_usd": round(net, 4), "result": "sim_ok"}
    res["candidates"] = [row]
    state["seen"] = (state.get("seen") or [])[-19:] + [row]
    mo = min_out_for(got, cost)
    if net < MIN_NET_USD or mo is None:                    # 12-27：下限（ガス代の 1.5 倍）に届かず依頼を出せない分は、黒字の実績に入れない
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] = 1
    for v in ids:
        state["open"].setdefault(v, {"block": head})["last"] = head
    if fresh:                                              # 同じ Vault の機会は 1 回だけ、新しい分の割合で数える
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net * len(fresh) / len(ids), 6)
    key, old = ",".join(ids), state.get("asked") or {}     # 12-27：順番で報酬が変わるので、順番の違う案は別の依頼（並べ直して比べない）
    if old.get("key") == key and t0 - old["t"] < RESEND_SEC and gas_price > old["g"] * 0.8 and got < old.get("got", got) * 1.2:
        return None                                        # 同じ中身は、時間がたつか、ガス価格が下がるか、報酬が 2 割増えるまで出し直さない
    state["asked"] = {"key": key, "t": t0, "g": gas_price, "got": got}
    res["intents"] = [{"chain": CHAIN, "why": f"LiquidLoans の Vault {len(ids)} 個の清算 純益 {net:.2f} ドル", "data": "0x" + liq_data(ids, mo).hex()}]


def _step(state, res):
    t0 = time.time()
    res["sim_positive_now"], res["candidates"] = 0, []
    head = int(rpc("eth_blockNumber", []), 16)
    state["heads"] = (state.get("heads") or [])[-59:] + [head]
    load_ids(state, t0)
    now = look(state["ids"])
    if not now["cands"]:
        at = forecast(state, res, now, head)
        if at and at - now["ts"] <= WAIT_SEC and wait_open(at):
            head = int(rpc("eth_blockNumber", []), 16)
            state["heads"].append(head)
            now = look(state["ids"])
            res["waited"] = 1
    # もう割れていないものは忘れる。ただし取られて消えたものは、相手の記録（study）が読むまで残す
    state["open"] = {k: v for k, v in (state.get("open") or {}).items() if k in now["cands"] or head - v["last"] < 100}
    state["fc"] = {k: v for k, v in (state.get("fc") or {}).items() if now["ts"] - v["t"] < 1800}
    if now["cands"]:
        take(state, res, now, head, t0)
    else:
        fail(res, "no_opportunity")
    # 12-27：依頼が出た回は、相手の記録を後に回して先に返す（送る係へ渡るのは回の終わり）。依頼が続くときも、間隔の 2 倍までには読む
    if t0 - state.get("study_t", 0) >= (STUDY_SEC * 2 if res.get("intents") else 0 if now["cands"] or res.get("forecast") else STUDY_SEC):
        state["study_t"] = t0
        study(state, head, res)
    drop = lambda line, x: round((1 - line / x) * 100, 1) if x else None  # noqa: E731
    res.update({"head": head, "vaults": len(state["ids"]), "broken_now": len(now["cands"]), "pls_usd": now["price"] / 1e18, "tcr_pct": round(now["tcr"] / 1e16, 2),
                "lowest_icr_pct": round(now["lowest"] / 1e16, 2), "pls_drop_to_open_pct": {"tcr_150": drop(CCR, now["tcr"]), "vault_110": drop(MCR, now["lowest"])},
                "seen": (state.get("seen") or [])[-3:], "forecasts": (state.get("forecasts") or [])[-5:], "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except ValueError as e:                                # 読めた答えがおかしい（JSON が壊れた答えもここ）
        kind = str(e) if str(e) in ("market_config_bad", "time_override_ignored", "price_unreliable") else "rpc_bad_answer"
        res["errors"] += not kind.startswith("rpc_")
        fail(res, kind)
        res["last_error"] = str(e)[:200]
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        if not kind.startswith("rpc_"):
            res["errors"] += 1
        fail(res, kind, name)
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# LiquidLoansLiquidator の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405260043610610071575f3560e01c80638da5cb5b1161004c5780638da5cb5b14610106578063927ef7fa14610124578063a8aa1b3114610143578063f073658a14610162575f80fd5b806301acaf6e1461007c578063481c6a75146100ae5780637a4e4ecf146100e5575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5061009b61009636600461072e565b610181565b6040519081526020015b60405180910390f35b3480156100b9575f80fd5b506002546100cd906001600160a01b031681565b6040516001600160a01b0390911681526020016100a5565b3480156100f0575f80fd5b506101046100ff3660046107bd565b610605565b005b348015610111575f80fd5b505f546100cd906001600160a01b031681565b34801561012f575f80fd5b506001546100cd906001600160a01b031681565b34801561014e575f80fd5b506003546100cd906001600160a01b031681565b34801561016d575f80fd5b506004546100cd906001600160a01b031681565b5f80546001600160a01b031633146101ac576040516330cd747160e01b815260040160405180910390fd5b60025460405163c590844f60e01b81526001600160a01b039091169063c590844f906101de90879087906004016107e5565b5f604051808303815f87803b1580156101f5575f80fd5b505af1158015610207573d5f803e3d5ffd5b5050600480546040516370a0823160e01b815230928101929092525f93506001600160a01b031691506370a0823190602401602060405180830381865afa158015610254573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102789190610830565b9050801561045c575f8060035f9054906101000a90046001600160a01b03166001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156102d2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f6919061085d565b506004805460035460405163a9059cbb60e01b81526001600160a01b0391821693810193909352602483018890526001600160701b03948516965092909316935091169063a9059cbb906044016020604051808303815f875af115801561035f573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038391906108a9565b6103a057604051631fa04fcd60e11b815260040160405180910390fd5b6003546001600160a01b031663022c0d9f5f6103be866126f36108e3565b6103ca866127106108e3565b6103d49190610900565b846103e1886126f36108e3565b6103eb91906108e3565b6103f59190610913565b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015610443575f80fd5b505af1158015610455573d5f803e3d5ffd5b5050505050505b47156104c75760015f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b1580156104af575f80fd5b505af11580156104c1573d5f803e3d5ffd5b50505050505b6001546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa15801561050d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105319190610830565b91508282108061053f575081155b1561056b57604051638b29af5960e01b8152600481018390526024810184905260440160405180910390fd5b6001545f5460405163a9059cbb60e01b81526001600160a01b0391821660048201526024810185905291169063a9059cbb906044016020604051808303815f875af11580156105bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105e091906108a9565b6105fd57604051631fa04fcd60e11b815260040160405180910390fd5b509392505050565b5f546001600160a01b0316331461062f576040516330cd747160e01b815260040160405180910390fd5b471561069a5760015f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610682575f80fd5b505af1158015610694573d5f803e3d5ffd5b50505050505b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af11580156106e9573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061070d91906108a9565b61072a57604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f805f60408486031215610740575f80fd5b833567ffffffffffffffff80821115610757575f80fd5b818601915086601f83011261076a575f80fd5b813581811115610778575f80fd5b8760208260051b850101111561078c575f80fd5b6020928301989097509590910135949350505050565b80356001600160a01b03811681146107b8575f80fd5b919050565b5f80604083850312156107ce575f80fd5b6107d7836107a2565b946020939093013593505050565b60208082528181018390525f908460408401835b86811015610825576001600160a01b03610812846107a2565b16825291830191908301906001016107f9565b509695505050505050565b5f60208284031215610840575f80fd5b5051919050565b80516001600160701b03811681146107b8575f80fd5b5f805f6060848603121561086f575f80fd5b61087884610847565b925061088660208501610847565b9150604084015163ffffffff8116811461089e575f80fd5b809150509250925092565b5f602082840312156108b9575f80fd5b815180151581146108c8575f80fd5b9392505050565b634e487b7160e01b5f52601160045260245ffd5b80820281158282048414176108fa576108fa6108cf565b92915050565b808201808211156108fa576108fa6108cf565b5f8261092d57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220c0b4e35e557aa9f8a3c4d9c4e13e6190500b8ceb2ae20bc229e2e67a2893eead64736f6c63430008180033"
