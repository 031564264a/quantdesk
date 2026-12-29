"""fb_keeper_sovryn_rsk：Rootstock の Sovryn で、期限の来た借りを延ばす（rollover）と native の RBTC で報酬が出る仕事の見張り。paper だけ。

作り手：builder（2026-12-23）。この単位は鍵を持たず、送信しない。
まねた相手（notes/earners/2026-12-23-rootstock-sovryn-rollover.md。契約 0x5a0d867e0d70fcc6ade25c3f1b89d618b5b4eaa7、rollover(bytes32,bytes)＝0xcf0eda84）：
  0xe3796b5cbca1b6bccbf5c2fdd3964b8aab5deac5 … 0x455ea696f966b1a11d66adbc5d702418d36a2320e7d659cd4112d0529c0f8620（窓が開いて 2 秒、報酬 0.0003 RBTC、ガス 0.0000428）
                                              0xe98d879662b9677b085eb3371b6bc86a5efa7aae5404e843238f5faf46e1380f（期限から 16 日後、同 0.0003、ガス 0.0000882）
  0x7e316034d5d0057d8a6924eba790de9fc46caedf … 0x593879c8606895f541bc061b5e40e6a536f377aa5ad64db2bdbfd9094196449b（期限から 32 日後、同 0.0003、ガス 0.0000908）
確かめたこと（2026-12-23、公開 RPC）：
  - 延ばせるのは期限の 1 時間前から。早いと「healthy position」。protocol が止まっている間は「Paused」（10-31 のブロック 9,373,082 から）。
  - 呼べるのはふつうの口座だけ。契約から呼ぶと「EOAs call」で断られる（ブロック 9,371,803 の、口座からなら通る借りで確かめた）。だから本番用の契約は作れない。
  - 返り値は空なので、試算（eth_call）では報酬の額が見えない。報酬は rolloverBaseReward × 2 で計算し（受領書 3 件と一致）、取られた後の受領書の額と毎回比べる。
やること：
  1. 止まっている間：60 秒に 1 回、1 回の読み取りで止まっているかを見るだけ。機会は数えない。
  2. 解けたら：借りの一覧を読み、窓の開いた借りごとに、本番で送るのと同じ rollover を pending の状態で eth_call と estimateGas し、報酬 − ガス代を出す。
  3. 延ばされた借りは、延ばした取引を見つけて、こちらの試算が先に通っていたかを残す（won_race / lost_race / unknown）。
止まっているのを避けて動かす方法は扱わない（止まっていれば何もしない）。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30                 # Rootstock のブロックは約 30 秒
ENABLED = True
NAME = "fb_keeper_sovryn_rsk"
CHAIN = "rsk"
RELAY = "http://127.0.0.1:8545/paper/rsk"

PROTOCOL = "0x5a0d867e0d70fcc6ade25c3f1b89d618b5b4eaa7"
FEEDS = "0x437ac62769f386b2d238409b7f0a7596d36506e4"        # priceFeeds()。ドル換算だけに使う
WRBTC = "0x542fda317318ebf1d3deaf76e0b632741a7e677d"
DOC = "0xe700691da7b9851f2f35f8b8182c69c53ccad9db"          # ドル建ての安定通貨
MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
CALLER = "0x00000000000000000000000000000000000fb0e1"       # 仮の口座（eth_call の from に使うだけ）

PAUSED_SEC = 60
LIST_SEC = 600
EARLY_SEC = 3600                  # 期限の何秒前から延ばせるか
WAIT_SEC = 25                     # 窓がこの秒数以内に開くなら、この回の中で待つ
LIST_N, LIST_PAGES = 400, 5       # 一覧の 1 回分の件数と、続けて読む回数の上限
MAX_SIMS, SIM_WORKERS, SIM_DEADLINE = 24, 6, 20
MAX_TRACK = 40
SIM_GAS = 3_000_000               # 実際は 約 122〜126 万（ブロックの上限は 1,000 万）
BID_MULT = 3                      # 勝者のガス価格は最低の 1.4〜3.1 倍。eth_gasPrice（最低の 1.1 倍）の 3 倍で見積もる
GAS_PAD = 1.05                    # estimateGas と実際の差（−3%〜＋3%）
MIN_COLL = 10 ** 15               # 小さい借りは延ばす代わりに閉じられて報酬が出ない恐れがあるので数えない
MIN_NET_USD = 0.5
RETRY = {"healthy position": 0, "price disagreement": 60, "unhealthy position": 3600, "insufficient dest amount": 3600,
         "insufficient source tokens provided.": 3600}
RETRY_OTHER, RETRY_OK = 600, 60

SESSION = requests.Session()
LOAN = "(bytes32,address,address,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256)"
I_ID, I_COLL_TOKEN, I_COLL, I_END = 0, 2, 4, 12


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(s):
    return kec(s.encode())[:4]


S_ROLL = sel("rollover(bytes32,bytes)")
S_LOAN = sel("getLoan(bytes32)")
S_LIST = sel("getActiveLoans(uint256,uint256,bool)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
T_ROLL = "0x78b8779281d19f907a0a8560da6a9de438b3f2006ced1b2f843352851f1757a2"   # Rollover(user, lender, loanId, …, rewardReceiver, reward)。本物の受領書で形を確かめた


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


def rpc(method, params, timeout=15):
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


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def revert_reason(e):
    """契約が断った理由の文字。契約の断りでなければ None（RPC の失敗）。"""
    if not isinstance(e, RpcError):
        return None
    d = e.err.get("data")
    if isinstance(d, dict):
        d = d.get("data")
    if isinstance(d, str) and d.startswith("0x08c379a0"):
        try:
            return decode(["string"], bytes.fromhex(d[10:]))[0]
        except Exception:  # noqa: BLE001
            pass
    m = str(e.err.get("message", ""))
    if "revert" in m.lower():
        return m[m.lower().index("revert") + 6:].strip(" :")[:60] or "revert_no_data"
    return None


# ---------- 読む ----------

def multicall(calls, tag):
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(t, True, d) for t, d in calls]])
    out = rpc("eth_call", [{"to": MULTICALL, "data": "0x" + data.hex()}, tag])
    return decode(["(bool,bytes)[]"], bytes.fromhex(out[2:]))[0]


def status():
    """1 回の読み取りで：止まっているか・次のブロックの時刻と番号・報酬の元・RBTC のドルの値段。"""
    q = [(PROTOCOL, sel("isProtocolPaused()")), (MULTICALL, sel("getCurrentBlockTimestamp()")), (MULTICALL, sel("getBlockNumber()")),
         (PROTOCOL, sel("rolloverBaseReward()")), (FEEDS, sel("queryRate(address,address)") + encode(["address", "address"], [WRBTC, DOC]))]
    r = multicall(q, "pending")
    if not all(ok and len(b) >= 32 for ok, b in r[:4]):
        raise RuntimeError("status_read_failed")
    n = [int.from_bytes(b[:32], "big") for _, b in r]
    usd = 0.0
    if r[4][0] and len(r[4][1]) >= 64:
        rate, prec = decode(["uint256", "uint256"], r[4][1])
        usd = rate / prec if prec else 0.0
    return {"paused": n[0] != 0, "ts": n[1], "next_block": n[2], "reward": 2 * n[3], "usd": usd if 1000 < usd < 1_000_000 else 0.0}


def loans(tag="latest"):
    """(借りの一覧, 最後まで読めたか)。12-27：LIST_N 件を越えた分も同じブロックで続きを読む（先頭の分だけだと、越えた借りを閉じたと取り違える）。"""
    book = {}
    for n in range(LIST_PAGES):
        out = rpc("eth_call", [{"to": PROTOCOL, "data": "0x" + (S_LIST + encode(["uint256", "uint256", "bool"], [n * LIST_N, LIST_N, False])).hex()}, tag], 30)
        rows = decode([LOAN + "[]"], bytes.fromhex(out[2:]))[0]
        book.update({x[I_ID].hex(): {"end": x[I_END], "token": x[I_COLL_TOKEN].lower(), "coll": str(x[I_COLL])} for x in rows})
        if len(rows) < LIST_N:
            return book, True
    return book, False


def ends(ids, tag="latest"):
    """借り → いまの期限（閉じられていれば 0）。"""
    r = multicall([(PROTOCOL, S_LOAN + bytes.fromhex(i)) for i in ids], tag)
    return {i: decode([LOAN], b)[0][I_END] for i, (ok, b) in zip(ids, r) if ok and len(b) >= 480}


# ---------- 試算 ----------

def roll_data(loan_id):
    """本番で送るのと同じ calldata（相手の取引の入力と同じ形）。"""
    return "0x" + (S_ROLL + bytes.fromhex(loan_id) + encode(["uint256", "uint256"], [64, 0])).hex()


def simulate(loan_id):
    """(理由 or None, ガス)。理由 None＝通った。RPC の失敗は例外。"""
    tx = {"from": CALLER, "to": PROTOCOL, "data": roll_data(loan_id)}
    try:
        rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "pending"])
        return None, int(rpc("eth_estimateGas", [tx, "pending"]), 16)
    except RpcError as e:
        why = revert_reason(e)
        if why is None:
            raise
        return why, 0


def net_of(reward, gas, gas_price):
    return reward - int(gas * GAS_PAD) * gas_price * BID_MULT


def eligible(x):
    """報酬が native で出る借りだけ（担保が WRBTC）。ほかの担保は報酬も その通貨になるとみて数えない。"""
    return x["token"] == WRBTC and int(x["coll"]) >= MIN_COLL


def due(book, ts, now):
    rows = [(x.get("next_try", 0), -int(x["coll"]), i) for i, x in book.items()
            if eligible(x) and x["end"] - EARLY_SEC <= ts and x.get("next_try", 0) <= now]
    # 窓が開いたばかりのもの・まだ試していないものを先に、次に担保の大きい順
    return [i for _, _, i in sorted(rows, key=lambda r: (not (ts - book[r[2]]["end"] < 0 or r[0] == 0), r[1]))][:MAX_SIMS]


# ---------- 取った相手 ----------

def find_take(loan_id, old_end, lo, hi):
    """期限が old_end でなくなった最初のブロックを二分で探し、そこの rollover の取引を読む。lo はまだ old_end だったブロック。"""
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if ends([loan_id], hex(mid)).get(loan_id) == old_end:
            lo = mid
        else:
            hi = mid
    blk = rpc("eth_getBlockByNumber", [hex(hi), True]) or {}
    head = roll_data(loan_id)[:74]
    txs = [t for t in blk.get("transactions") or [] if (t.get("to") or "").lower() == PROTOCOL and str(t.get("input", "")).lower().startswith(head)]
    row = {"loan": loan_id[:8], "block": hi, "t": int(blk.get("timestamp", "0x0"), 16), "bids": len(txs)}
    for t in txs:
        r = rpc("eth_getTransactionReceipt", [t["hash"]]) or {}
        for lg in r.get("logs") or [] if r.get("status") == "0x1" else []:
            if lg["topics"][0].lower() == T_ROLL and lg["topics"][3][2:].lower() == loan_id:
                d = lg["data"][2:]
                row.update({"tx": t["hash"], "by": t["from"], "index": int(t["transactionIndex"], 16), "gas": int(r["gasUsed"], 16), "gas_price": int(t["gasPrice"], 16),
                            "reward": int(d[256:320], 16)})
    return row


def race_of(first_ok, block):
    """first_ok：試算が初めて通ったときに、次に来るはずだったブロック。そこより後に取られていれば先に出せていた。同じブロックは順番次第で分からない。"""
    if first_ok is None or block < first_ok:
        return "lost_race"
    return "won_race" if block > first_ok else "unknown"


def settle(state, res, loan_id, x, lo, hi):
    """期限が変わった借りを 1 件片づける。"""
    row = find_take(loan_id, x["end"], lo, hi)
    if "tx" not in row:
        return                                       # rollover でない（借り手が自分で変えた・清算など）
    row["sec_after_open"] = row["t"] - (x["end"] - EARLY_SEC)
    row["race"] = race_of(x.get("first_ok"), row["block"])
    if row["race"] == "lost_race":
        fail(res, "race_lost")
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    cum[row["race"]] += 1
    chk = state.setdefault("reward_check", {"same": 0, "different": 0})
    if x["token"] == WRBTC:
        chk["same" if row["reward"] == state.get("reward") else "different"] += 1
    state["takes"] = (state.get("takes") or [])[-19:] + [row]


def follow(state, res, new_ends, hi):
    """新しい期限と比べて、延ばされた・閉じられた借りを片づける。調べられなかったものは次の回に残す。"""
    book = state["book"]
    for i, end in new_ends.items():
        x = book.get(i)
        if not x or x["end"] == end:
            if x:
                x["seen"] = hi
            continue
        if end:
            try:
                settle(state, res, i, x, x.get("seen", hi - 1), hi)
            except Exception as e:  # noqa: BLE001
                x["miss"] = x.get("miss", 0) + 1
                fail(res, "rpc_denied", f"take:{i[:8]}:{e}")
                if x["miss"] < 3:
                    continue
            book[i] = {"end": end, "token": x["token"], "coll": x["coll"], "seen": hi}
        else:
            del book[i]


# ---------- 1 回 ----------

def refresh(state, res, hi, now):
    """借りの一覧を読み直す。"""
    new, whole = loans(hex(hi))
    book = state.setdefault("book", {})
    follow(state, res, {i: new[i]["end"] if i in new else 0 for i in list(book) if whole or i in new}, hi)      # 閉じたとみなすのは、一覧を最後まで読めたときだけ
    for i, x in new.items():
        if i in book:
            book[i].update(token=x["token"], coll=x["coll"])
        else:
            book[i] = {**x, "seen": hi}
    state["list_t"] = now


def try_all(state, res, st, now):
    book, ids = state["book"], due(state["book"], st["ts"], now)
    if not ids:
        return fail(res, "no_opportunity")
    if not st["usd"]:
        return fail(res, "price_unreliable")
    gas_price = int(rpc("eth_gasPrice", []), 16)
    t0 = time.time()

    def one(i):
        if time.time() - t0 > SIM_DEADLINE:
            return i, "deadline", 0
        try:
            return (i, *simulate(i))
        except Exception as e:  # noqa: BLE001
            return i, e, 0
    with ThreadPoolExecutor(SIM_WORKERS) as ex:
        out = list(ex.map(one, ids))
    ready = []
    for i, why, gas in out:
        x = book[i]
        if why == "deadline":
            continue
        if isinstance(why, Exception):
            fail(res, "rpc_denied", f"{i[:8]}:{why}")
            continue
        if why is not None:
            x.update(why=why[:40], next_try=now + RETRY.get(why, RETRY_OTHER))
            fail(res, "no_opportunity" if why == "healthy position" else "sim_revert_protocol")
            continue
        net = net_of(st["reward"], gas, gas_price)
        usd = net / 1e18 * st["usd"]
        x.update(why="ok", next_try=now + RETRY_OK)
        res["opportunities"] += 1
        if usd < MIN_NET_USD:
            fail(res, "sim_negative" if usd <= 0 else "dust_skipped")
            continue
        ready.append({"loan": i, "gas": gas, "net_rbtc": round(net / 1e18, 8), "net_usd": round(usd, 3), "late_sec": int(st["ts"] - x["end"] + EARLY_SEC), "data": roll_data(i)})
        if x.get("first_ok") is None:                # 同じ期限の機会は 1 回だけ数える
            x["first_ok"] = st["next_block"]
            res["positive"] += 1
            res["sim_positive_step"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + usd, 6)
    res["ready_n"], res["ready"] = res.get("ready_n", 0) + len(ready), sorted(res.get("ready", []) + ready, key=lambda r: -r["net_usd"])[:3]


def _step(state, res):
    now = time.time()
    if state.get("paused") and now - state.get("check_t", 0) < PAUSED_SEC - 5:
        fail(res, "no_opportunity")
        return res.update(paused=1, note="止まっている", paused_checks=state.get("paused_checks", 0))
    st = status()
    state["check_t"] = now
    res.update(next_block=st["next_block"], rbtc_usd=round(st["usd"], 1), reward_rbtc=st["reward"] / 1e18)
    if st["paused"]:
        state.update(paused=True, paused_checks=state.get("paused_checks", 0) + 1)
        state.pop("book", None)                      # 止まっている間の古い一覧で、解けた直後を取り違えない
        fail(res, "no_opportunity")
        return res.update(paused=1, note="止まっている", paused_checks=state["paused_checks"])
    if state.get("paused"):
        state["unpaused"] = {"block": st["next_block"], "at": round(now)}
    state.update(paused=False, reward=st["reward"])
    hi = st["next_block"] - 1
    book = state.get("book")
    if not book or now - state.get("list_t", 0) >= LIST_SEC:
        refresh(state, res, hi, now)
    else:
        track = [i for i, x in book.items() if x["end"] - EARLY_SEC <= st["ts"] and (x.get("why") == "ok" or st["ts"] - x["end"] < EARLY_SEC)][:MAX_TRACK]
        if track:
            follow(state, res, ends(track, hex(hi)), hi)
    # 12-27：もう開いている借りを先に試し、まもなく開く借りはその後で待つ（先に待つと、開いている分まで最大 26 秒遅れる）
    t1, first = time.time(), due(state["book"], st["ts"], now)
    opens = [x["end"] - EARLY_SEC - t1 for x in state["book"].values() if eligible(x)]
    soon = min((s for s in opens if 0 < s <= WAIT_SEC), default=None)
    if first or soon is None:
        try_all(state, res, st, now)
    if soon is not None:
        time.sleep(max(0, t1 + soon + 1 - time.time()))
        late = status()
        if not late["paused"] and (not first or due(state["book"], late["ts"], now)):
            st = late
            res["next_block"] = st["next_block"]
            try_all(state, res, st, now)
    book = state["book"]
    whys = {}
    for x in book.values():
        if x["end"] - EARLY_SEC <= st["ts"]:
            k = x.get("why", "untried") if eligible(x) else "not_counted"
            whys[k] = whys.get(k, 0) + 1
    nxt = min((x["end"] - EARLY_SEC for x in book.values() if eligible(x) and x["end"] - EARLY_SEC > st["ts"]), default=None)
    res.update(paused=0, loans=len(book), open_by_why=whys, next_open_in_sec=nxt and nxt - st["ts"], unpaused=state.get("unpaused"),
               race_cum=state.get("race_cum"), reward_check=state.get("reward_check"), last_takes=(state.get("takes") or [])[-5:], sec=round(time.time() - now, 2))


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied")
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
