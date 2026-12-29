"""fb_keeper_ripcord：Index Coop のレバレッジ指数の緊急の巻き戻し（ripcord）で、呼んだ人に出る固定の報酬の見張り。paper だけ。

作り手：earner（2026-12-23）。この単位は鍵を持たず、送信しない。
まねた相手（notes/earners/2026-12-23-index-coop-ripcord.md。関数 ripcord(string)＝0x095f0273）：
  ethereum 0xf6b842b40ef3d476e90e7ed8cb0093d3fc5371da … 0x13855ad551e9e802fd661a95c97b0deb783ba335049180891ca0e9b5b9524834（ETH3x、+0.0971 ETH、9 ブロック＝108 秒 開いていた）
  base     0x655df34d586296e176831d5079aba36d4975b817 … 0x36a0843b3ca8959f1261de887a77ac686b8eb0613e9bc6aefcfc2e18ffb8c58a（ETH3X、+0.0477 ETH、1 秒）
  base     0xe862225f3392a50f9c4f9098cc9bfa7fe1a84523 … 0x7751de5f3af88bef951aecc3b7525421ea4081e765f036ad0fc54fad0d03600b（ETH2X、+0.0493 ETH）
  ethereum GOLD3x（金の 3 倍。0x9865f79b…）は 2026-01〜02 に 5 回、1 回 0.25 ETH（今の設定は 0.1 ETH）、ガスは 0.09〜5.6 gwei：
           0xd2306a7187fe8b0c0dee59b50fdc438d2075d24c … 0x70fa029c26b73dbf0fb798100a6010d7092b342a9396e83925450de43a163848（+0.2205 ETH、2 ブロック開いていた）
           0xfa0253943c3ff0e43898cba5a7a0da9d17c27995 … 0x67c8b84860c174dc1fab66a5e800527f6e727ed8ca2883c0c0016a379d0aabf0 ほか 2 回（1 ブロック）
確かめたこと（2026-12-23、公開 RPC）：
  - getCurrentEtherIncentive()＝0xb8e0eeb7 は、線の下では 0、線を超えると報酬の額を返す。11-08 の回は 9 ブロック前から 0.1 ETH で、同じ間だけ ripcord の試算も通った。
  - 呼べるのは口座だけ。契約から呼ぶと「Caller must be EOA Address」。GOLD3x の勝者は口座に契約の動きを持たせて（EIP-7702、コード 0xef0100…）呼んでいた。今の送る係ではどちらもできないので live/ は付けない。
  - 報酬は native の ETH が呼んだ人に直接来る。元手も、売るトークンも無い。
やること：10 本の契約の倍率・報酬・残高を 30 秒に 1 回、チェーンごとに 1 回の読み取りで見る。報酬が出ていれば、本番で送るのと同じ取引を eth_call と estimateGas し、報酬 − ガス代を出す。
  誰かが取ったら（RipcordCalled）、いつから取れたか・こちらの試算が先に通っていたかを残す（won_race / lost_race / unknown）。
ふだんは 30 秒に 1 回。Ethereum の 1 本でも線まで NEAR_PCT % 以内か、もう開いている間だけ、1 回の中で毎ブロック見る（12-25。GOLD3x の 1〜2 ブロックの回が
  先に出せたかを数えるため。12-24 00:20 に GOLD3x は線まで 0.93% まで来た）。L2 の 1〜10 秒の回には間に合わないまま。
取られた後に、何秒前から開いていたかをさかのぼって読むので、毎ブロック見ていれば間に合ったかは open_sec で分かる。数えるのは「間に合う回が何回あるか」。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_ripcord"
RELAY = "http://127.0.0.1:8545/paper/"

# チェーン → 契約 → 名前（Index Coop の strategy extension。トークンの manager() → getExtensions() で見つけたもの）
TARGETS = {
    "ethereum": {"0x1434f1eae027b0f30071e0b858449a522a5c4b25": "ETH3x", "0x500f8a8b67153966dfdf770bc41ccfbe5dd5f0e7": "ETH2X",
                 "0xd9b86cadbdf1fd260b9d4e70f5f4067729cdcd77": "BTC2X",
                 # 12-23 05:35：Rebalanced の印でチェーン全体から見つけた 2 本（調査役の一覧に無かった）
                 "0xf3055e1e19b7f68420db8f1334bdbf25a0d7bd37": "BTC3x", "0x9865f79bb187e81bccb8d3d10d314b9ae4e1ed3b": "GOLD3x"},
    "base": {"0x3f2212159eea736436f7985bace971fd8051b1e9": "BTC3X", "0x1cf7c6c4c8997fc047effa0d5b119f174f08b08b": "ETH3X",
             "0xafbd1f46aa2db385bb09e40e40c857bd2e755f92": "ETH2X", "0xcd48c0e328dad40d0e55c992670c2a4588a92f51": "BTC2X"},
    "arbitrum": {"0xb5ef3fe96e4cf0bb8529c9a761e2cb6f2f440cb3": "ETH2X"},
}
BLOCK_SEC = {"ethereum": 12, "base": 0.2, "arbitrum": 0.25}      # 何秒前から開いていたかを見るときの目安
MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
ETH_USD = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"           # Chainlink（Ethereum）。ドル換算だけに使う
CALLER = "0x00000000000000000000000000000000000fb0e1"            # 仮の口座（eth_call の from に使うだけ）

S_RIPCORD = bytes.fromhex("095f0273")      # ripcord(string)
S_LEVERAGE = bytes.fromhex("c31443bb")     # getCurrentLeverageRatio()
S_REWARD = bytes.fromhex("b8e0eeb7")       # getCurrentEtherIncentive()
S_CONFIG = bytes.fromhex("dde5aa69")       # getIncentive()：（報酬, 線, 滑り, 間隔）
S_VENUES = bytes.fromhex("da390480")       # getEnabledExchanges()
S_BALANCE = bytes.fromhex("4d2301cc")      # Multicall3.getEthBalance(address)
S_PRICE = bytes.fromhex("50d25bcd")        # latestAnswer()
S_AGG = bytes.fromhex("82ad56cb")          # aggregate3((address,bool,bytes)[])
T_RIPCORD = "0x3ef50471c967ac74a1fec015a5fb439eefe1994f80029752c082a26c3133c932"   # RipcordCalled。data＝前の倍率・後の倍率・量・報酬。本物の受領書で形を確かめた

SIM_GAS = 3_000_000                        # 実際は 約 77〜83 万
GAS_PAD = 1.25                             # ガス価格の余裕。L2 の L1 手数料は base の受領書で 約 0.00000003 ETH（0x36a0843b…）なので数えない
MIN_NET_USD = 0.5
LOOKBACK_SEC = (2, 12, 36, 60, 108, 300)   # 取られた回が、何秒前から開いていたか
MAX_LOG_RANGE = 3000
NEAR_PCT = 1.0                             # 線までの値下がりがこれ以内なら、毎ブロック見る（ふだんは見ない＝runner の枠を塞がない）
WATCH_SEC, WATCH_GAP = 22, 4               # 1 回の中で見続ける秒数と、先頭を聞く間隔（Ethereum は 1 ブロック 12 秒）
RETRY_GAP = 1.5                            # 中継が「空きなし」と断ったとき、1 回だけ聞き直すまでの秒数

SESSION = requests.Session()


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


def rpc(chain, method, params, timeout=12):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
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
    return (m[m.lower().index("revert") + 6:].strip(" :")[:60] or "revert_no_data") if "revert" in m.lower() else None


# ---------- 読む ----------

def word(b):
    return int.from_bytes(b[:32], "big")


def read_chain(chain, tag):
    """1 回の読み取りで、契約ごとの 倍率・いま出る報酬・設定の報酬・線・残高・売り場の名前。Ethereum では ETH の値段も。"""
    addrs = list(TARGETS[chain])
    calls = [(a, s) for a in addrs for s in (S_LEVERAGE, S_REWARD, S_CONFIG, S_VENUES)]
    calls += [(MULTICALL, S_BALANCE + encode(["address"], [a])) for a in addrs]
    if chain == "ethereum":
        calls.append((ETH_USD, S_PRICE))
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(t, True, d) for t, d in calls]])
    out = rpc(chain, "eth_call", [{"to": MULTICALL, "data": "0x" + data.hex()}, tag])
    r = decode(["(bool,bytes)[]"], bytes.fromhex(out[2:]))[0]
    if len(r) != len(calls):
        raise RuntimeError("multicall_size")
    rows = {}
    for i, a in enumerate(addrs):
        lev, rew, cfg, ven = r[4 * i:4 * i + 4]
        bal = r[4 * len(addrs) + i]
        if not all(ok and len(b) >= 32 for ok, b in (lev, rew, cfg, bal)) or len(cfg[1]) < 64:
            continue                                  # 読めなかった契約は「開いていない」と数えない
        rows[a] = {"lev": word(lev[1]) / 1e18, "reward": word(rew[1]), "full": word(cfg[1]), "line": word(cfg[1][32:]) / 1e18, "bal": word(bal[1]),
                   "venues": list(decode(["string[]"], ven[1])[0]) if ven[0] and len(ven[1]) >= 64 else []}
    price = word(r[-1][1]) / 1e8 if chain == "ethereum" and r[-1][0] and len(r[-1][1]) >= 32 else 0.0
    return rows, price if 100 < price < 100_000 else 0.0


def drop_to_line(lev, line):
    """線を超えるまでの担保の値下がり（巻き戻しが無いとき）。倍率 L、値下がり x で L(1−x)/(1−Lx)。"""
    return (line - lev) / (lev * (line - 1)) if lev > 1 and line > 1 else None


# ---------- 試算 ----------

def ripcord_data(venue):
    """本番で送るのと同じ calldata（相手の取引の入力と同じ形）。"""
    return "0x" + (S_RIPCORD + encode(["string"], [venue])).hex()


def simulate(chain, addr, venues):
    """売り場を順に試す。(理由 or None, ガス, calldata)。理由 None＝通った。RPC の失敗は例外。"""
    why = "no_venue"
    for v in venues[:4]:
        tx = {"from": CALLER, "to": addr, "data": ripcord_data(v)}
        try:
            rpc(chain, "eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest"])
            return None, int(rpc(chain, "eth_estimateGas", [tx, "latest"]), 16), tx["data"]
        except RpcError as e:
            why = revert_reason(e)
            if why is None:
                raise
    return why, 0, None


def net_of(reward, gas, gas_price):
    return reward - int(gas * gas_price * GAS_PAD)


def attempt(state, res, chain, addr, x, head, usd):
    """報酬が出ている契約 1 本を試す。同じ回（開いてから閉じるまで）は 1 回だけ数える。"""
    key = f"{chain}:{addr}"
    w = state["open"].setdefault(key, {"from": head, "t": round(time.time())})
    if "counted" not in w:
        w["counted"] = 1
        res["opportunities"] += 1
    w["last"] = head
    why, gas, data = simulate(chain, addr, x["venues"])
    if why is not None:
        w["why"] = why[:50]
        return fail(res, "sim_revert_protocol", f"{key[:18]}:{why}")
    gas_price = int(rpc(chain, "eth_gasPrice", []), 16)
    net = net_of(x["reward"], gas, gas_price)
    w.update(why="ok", gas=gas, gwei=round(gas_price / 1e9, 4), net_eth=round(net / 1e18, 6))
    w["best_eth"] = max(w.get("best_eth", -1e9), w["net_eth"])
    if not usd:
        return fail(res, "price_unreliable")
    if net / 1e18 * usd < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["ready"].append({"chain": chain, "name": TARGETS[chain][addr], "net_eth": w["net_eth"], "to": addr, "data": data})
    if "first_ok" not in w:
        w["first_ok"] = head
        res["positive"] += 1
        res["sim_positive_step"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net / 1e18 * usd, 6)


# ---------- 取った相手 ----------

def race_of(first_ok, block):
    """first_ok：試算が初めて黒字で通ったブロック。次のブロックに入れるとして、それより後に取られていれば先に出せていた。"""
    if first_ok is None or block <= first_ok:
        return "lost_race"
    return "won_race" if block > first_ok + 1 else "unknown"


def open_before(chain, addr, block):
    """取られた時から数えて、開いていたと確かめられた秒数（開いていない・読めない所で止める）。見るのは LOOKBACK_SEC の飛び飛びの点だけで、間で閉じていたかは分からない。
    12-27：秒数はブロックの時刻の差で出す（1 ブロックの秒数はチェーンの更新で変わる）。時刻が読めないときは目安（BLOCK_SEC）のまま。"""
    sec, far, end = 0, None, "still_open"
    for s in LOOKBACK_SEC:
        n = block - max(1, round(s / BLOCK_SEC[chain]))
        try:
            out = rpc(chain, "eth_call", [{"to": addr, "data": "0x" + S_REWARD.hex()}, hex(n)])
        except Exception:  # noqa: BLE001
            end = "unread"
            break
        if int(out, 16) == 0:
            end = "closed"
            break
        sec, far = s, n
    if far is not None:
        try:
            t0, t1 = (int(rpc(chain, "eth_getBlockByNumber", [hex(n), False])["timestamp"], 16) for n in (far, block))
            sec = t1 - t0
        except Exception:  # noqa: BLE001
            pass
    return sec, end


def follow(state, res, chain, lo, hi):
    """lo〜hi で払われた報酬を全部読む。こちらの記録（open）と比べて勝ち負けを残す。"""
    logs = rpc(chain, "eth_getLogs", [{"address": list(TARGETS[chain]), "topics": [T_RIPCORD], "fromBlock": hex(lo), "toBlock": hex(hi)}])
    done = {t["tx"] for t in state["takes"]}
    for lg in logs:
        a, b, d = lg["address"].lower(), int(lg["blockNumber"], 16), lg["data"][2:]
        if lg["transactionHash"] in done or a not in TARGETS[chain] or len(d) < 256:
            continue
        w = state["open"].get(f"{chain}:{a}") or {}
        sec, end = open_before(chain, a, b)
        row = {"chain": chain, "name": TARGETS[chain][a], "tx": lg["transactionHash"], "block": b, "reward_eth": int(d[192:256], 16) / 1e18,
               "open_sec": sec, "open_end": end, "first_ok": w.get("first_ok"), "race": race_of(w.get("first_ok"), b)}
        if row["race"] == "lost_race":
            fail(res, "race_lost")
        cum = state["race_cum"]
        cum[row["race"]] = cum.get(row["race"], 0) + 1
        state["takes"] = state["takes"][-29:] + [row]
        state["open"].pop(f"{chain}:{a}", None)


# ---------- 1 回 ----------

def one_chain(chain, newer_than=None):
    """newer_than があって先頭が進んでいなければ None（同じブロックは読み直さない）。"""
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    if newer_than is not None and head <= newer_than:
        return None
    rows, usd = read_chain(chain, hex(head))
    return head, rows, usd


def near(state, table):
    """Ethereum のどれかが開いているか、線のすぐ手前か。"""
    return any(k.startswith("ethereum:") for k in state["open"]) or any(
        t["chain"] == "ethereum" and t["drop_pct"] is not None and t["drop_pct"] <= NEAR_PCT for t in table.values())


def watch(state, res, usd, start, table):
    """線の近くだけ、Ethereum を 1 ブロックごとに見る。1 度でも読めなければ、その回はやめる（次の回がすぐ来る）。"""
    n = 0
    while near(state, table) and time.time() - start < WATCH_SEC:
        time.sleep(WATCH_GAP)
        try:
            r = one_chain("ethereum", state["seen"].get("ethereum"))
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_denied", f"ethereum:watch:{e}")
            break
        if r is not None:
            handle(state, res, {"ethereum": r}, usd, time.time(), table)
            n += 1
    return n


def _step(state, res):
    now = time.time()
    for k, v in (("open", {}), ("takes", []), ("race_cum", {}), ("closed", []), ("seen", {}), ("nearest", {})):
        state.setdefault(k, v)

    def safe(c):
        for last in (False, True):
            try:
                return c, one_chain(c)
            except Exception as e:  # noqa: BLE001
                if last or "no capacity" not in str(e):      # 時間切れは聞き直さない（1 回が長くなりすぎる）
                    return c, e
                time.sleep(RETRY_GAP)
    with ThreadPoolExecutor(len(TARGETS)) as ex:
        got = dict(ex.map(safe, TARGETS))
    if not isinstance(got["ethereum"], Exception) and got["ethereum"][2]:
        state["eth_usd"] = got["ethereum"][2]
        state["eth_usd_t"] = now
    usd = state.get("eth_usd", 0.0) if now - state.get("eth_usd_t", 0) < 3600 else 0.0
    table = {}
    handle(state, res, got, usd, now, table)
    watched = watch(state, res, usd, now, table)
    if not res["opportunities"] and not state["open"]:
        fail(res, "no_opportunity")
    rows = sorted(table.values(), key=lambda t: 1e9 if t["drop_pct"] is None else t["drop_pct"])
    res.update(eth_usd=round(usd, 2), table=rows, open=state["open"], nearest=state["nearest"], race_cum=state["race_cum"], last_takes=state["takes"][-5:],
               last_closed=state["closed"][-5:], skipped_blocks=state.get("skipped_blocks", 0), watched=watched, sec=round(time.time() - now, 2))


def handle(state, res, got, usd, now, table):
    """読めたチェーンごとに：払われた報酬を追い、開いている契約を試し、表を書き直す。"""
    for chain, r in got.items():
        if isinstance(r, Exception):
            fail(res, "rpc_denied", f"{chain}:{r}")
            continue
        head, rows, _ = r
        lo = state["seen"].get(chain, head) + 1
        if lo <= head:
            if head - lo > MAX_LOG_RANGE:             # 長く止まっていた間は読まない（読まなかった数を残す）
                state["skipped_blocks"] = state.get("skipped_blocks", 0) + head - MAX_LOG_RANGE - lo
                lo = head - MAX_LOG_RANGE
            try:
                follow(state, res, chain, lo, head)
                state["seen"][chain] = head
            except Exception as e:  # noqa: BLE001
                fail(res, "rpc_denied", f"{chain}:logs:{e}")
        else:
            state["seen"].setdefault(chain, head)
        missing = len(TARGETS[chain]) - len(rows)
        if missing:
            fail(res, "rpc_denied", f"{chain}:unread:{missing}")
        for a, x in rows.items():
            key = f"{chain}:{a}"
            # 1 回の中で何度も見るので、同じ契約は新しい試算に置き換える。12-27：閉じた・通らなくなったときも前の成功を消す（ready ＝いま出せる取引）
            res["ready"] = [y for y in res["ready"] if (y["chain"], y["to"]) != (chain, a)]
            if x["reward"]:
                try:
                    attempt(state, res, chain, a, x, head, usd)
                except Exception as e:  # noqa: BLE001
                    fail(res, "rpc_denied", f"{key[:18]}:{e}")
            elif key in state["open"] and state["seen"].get(chain) == head:   # 誰も取らずに閉じた（ふつうの巻き戻しか値段の戻り）
                w = state["open"].pop(key)
                state["closed"] = state["closed"][-19:] + [{"chain": chain, "name": TARGETS[chain][a], **w, "sec": round(now - w["t"])}]
            d = drop_to_line(x["lev"], x["line"])
            table[key] = {"chain": chain, "name": TARGETS[chain][a], "lev": round(x["lev"], 4), "line": round(x["line"], 4),
                          "drop_pct": None if d is None else round(d * 100, 2), "reward_eth": x["full"] / 1e18, "bal_eth": round(x["bal"] / 1e18, 4)}
            if d is not None and d * 100 < state["nearest"].get("drop_pct", 1e9):
                state["nearest"] = {"chain": chain, "name": TARGETS[chain][a], "drop_pct": round(d * 100, 2), "at": round(now)}


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "ready": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied")
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
