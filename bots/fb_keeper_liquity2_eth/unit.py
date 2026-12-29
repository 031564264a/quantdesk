"""fb_keeper_liquity2_eth：Liquity v2（Ethereum）の割れた Trove の清算を呼ぶと出る報酬（1 個ごとに固定の 0.0375 WETH ＋ 担保の一部）。元手なし。paper。

作り手：builder-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：TroveManager.batchLiquidateTroves(ids) は誰でも呼べる。借入は Stability Pool が払うので、呼ぶ人は元手を出さない。値段・下限・利息はプロトコルが自分で計算する。
まねた相手：0x48d7fd4cfaf3a05c2ba9beba63eef700227c3dd7（契約 0xf1d43b14bdc6d3263325dbec2dbbc416f750527c）。どちらも WETH の市場、2026-12-05：
  0x020913b28107f415cb80b2acdac5ffce851c72fb90710fa73f8cc01c9259ce9b（ブロック 26,559,885、位置 79。固定の報酬 0.2625 WETH ＋ 担保の分 2.2953 WETH）
  0xb9ddc4284a132d0349caf9b505a429130f3d5f04107473459e09b34bc3812cee（ブロック 26,559,845、位置 54。0.0375 ＋ 0.0115 WETH）
正直な限界：大半は割れたのと同じブロックで取られ、遅い者には取れない。上の 2 件の Trove 8 個のうち、1 つ前のブロックで清算できたのは 1 個（0.072 WETH）だけ。
  その 1 個は 10 ブロック（約 120 秒）前から開いていた。くわしい数字は notes/fb の同じ名前のノート。値下がりの日だけ動き、ふだんは機会 0 が普通。
重複なし：bots/fb_liq_trove_eth（WETH だけ・契約なし・停止）を、3 市場・本番用の契約つきで作り直したもの。redeem_paper_liquity2 は償還で別。
やること（30 秒ごと）：
  1. 3 つの市場の全部の Trove（12-23 に 86・73・17 個）を、1 回の eth_call の中で batchLiquidateTroves に渡し、そのあとの状態（清算済みか）を読む。＝ どれが割れているかが 1 回で分かる。
  2. 割れた Trove があれば、その id だけで本番と同じ取引（live/Contract.sol の liquidate）を試算する。利益は owner に届く WETH − ガス代。
  3. TroveManager のログから、だれがどのブロックで取ったか、先に試算でプラスを出していたか（won / lost / unknown）、割れてから取られるまでのブロック数を残す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_liquity2_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
# 市場：（名前, TroveManager, 担保, 担保を WETH に売る Uniswap v3 のプール（token0 = 担保）, 清算の境目 %）。番地・token0・token1・手数料は 12-23 に eth_call で確かめた
MARKETS = [
    ("WETH", "0x7bcb64b2c9206a5b699ed43363f6f98d4776cf5a", WETH, "0x" + "0" * 40, 110),
    ("wstETH", "0xa2895d6a3bf110561dfe4b71ca539d84e1928b22", "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0x109830a1aaad605bbf02a9dfa7b0b92ec2fb7daa", 120),
    ("rETH", "0xb2b2abeb5c357a234363ff5d180912d319e3e19e", "0xae78736cd615f374d3085123a210448e74fc6393", "0xa4e0faa58465a2d369aa21b3e42d43374c6f9613", 120),
]
PRICE_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"  # Uniswap v3 USDC/WETH 0.05%（ドル換算だけ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
DRY_ADDR = "0x00000000000000000000000000000000000fb1d7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MIN_NET_USD = 0.5
SIM_GAS = 16_000_000
GAS_FIXED, GAS_TROVE = 300_000, 350_000                    # eth_estimateGas が使えないときの目安
MAX_BATCH = 12                                             # 1 取引に入れる Trove の数
MAX_INTENTS = 3                                            # 送る係が 1 回に読む依頼の数
IDS_TTL = 600                                              # Trove の一覧と余裕の読み直し
RESEND_SEC = 60                                            # 同じ中身の依頼は、この秒数たつか、ガス価格が 2 割下がるまで出し直さない
STUDY_SEC = 120
LOG_CHUNK = 900
BACK = (1, 5, 10, 50)                                      # 取られた Trove が、何ブロック前から割れていたかを試すブロック
LIQUIDATED = 3                                             # getTroveStatus：closedByLiquidation
OP_LIQUIDATE = 5                                           # TroveOperation の 1 語目

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"Liquidation(uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
T_OP = "0x" + kec(b"TroveOperation(uint256,uint8,uint256,uint256,uint256,int256,uint256,int256)").hex()
S_BATCH = sel("batchLiquidateTroves(uint256[])")
S_COUNT = sel("getTroveIdsCount()")
S_ID_AT = sel("getTroveFromTroveIdsArray(uint256)")
S_STATUS = sel("getTroveStatus(uint256)")
S_ICR = sel("getCurrentICR(uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_SLOT0 = sel("slot0()")
S_LIQ = sel("liquidate(uint256,uint256[],uint256)")
NOTHING = sel("NothingToLiquidate()")
REVERT_KIND = {
    "0x" + NOTHING.hex(): ("no_opportunity", "NothingToLiquidate"),
    "0x" + sel("NotEnough(uint256,uint256)").hex(): ("sim_negative", "NotEnough"),
    "0x" + sel("NotAllSold(uint256)").hex(): ("sim_revert_route", "NotAllSold"),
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
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], ret)[0]]


def num(b):
    return int.from_bytes(b[:32], "big")


def u256(*xs):
    return b"".join(int(x).to_bytes(32, "big") for x in xs)


def eth_usd():
    p = num(eth_call({"to": PRICE_POOL, "data": "0x" + S_SLOT0.hex()}))
    p = 1e12 / (p / 2 ** 96) ** 2 if p else 0.0
    return p if 100 < p < 100_000 else 0.0


def load_ids(state, now, block="latest"):
    """全部の Trove の id（文字列）を市場ごとに読み、いちばん割れに近い Trove の担保の割合も残す。"""
    if state.get("ids") and now - state.get("ids_t", 0) < IDS_TTL:
        return
    head = multicall([(m[1], S_COUNT) for m in MARKETS] + [(m[3], S_SLOT0) for m in MARKETS[1:]], block)
    counts = [num(b) if ok and len(b) >= 32 else None for ok, b in head[:3]]
    if not any(counts) or max(n or 0 for n in counts) > 5000:
        raise ValueError("market_config_bad")
    got = multicall([(m[1], S_ID_AT + u256(i)) for m, n in zip(MARKETS, counts) for i in range(n or 0)], block)
    if not all(ok for ok, _ in got):
        raise ValueError("market_config_bad")
    ids, k = [], 0
    for n, was in zip(counts, state.get("ids") or [[]] * 3):
        ids.append(list(was) if n is None else [str(num(b)) for _, b in got[k:k + n]])
        k += n or 0
    # 12-27：件数が読めなかった市場は空とみなさず、前の一覧のまま見張って 60 秒後に読み直す（読めて 0 件なら 0 件）
    state["ids"], state["ids_t"] = ids, now - (IDS_TTL - 60 if None in counts else 0)
    try:                                                   # 見るだけの目安。清算できるかの判定には使わない
        usd = eth_usd()
        icr = multicall([(m[1], S_ICR + u256(t, 10 ** 18)) for m, part in zip(MARKETS, ids) for t in part], block)
        near, k = {}, 0
        for i, (m, part) in enumerate(zip(MARKETS, ids)):
            price = usd * ((num(head[2 + i][1]) / 2 ** 96) ** 2 if i else 1.0)
            vals = [num(b) / 1e18 * price * 100 for ok, b in icr[k:k + len(part)] if ok and len(b) >= 32]
            k += len(part)
            near[m[0]] = {"lowest_icr_pct": round(min(vals), 1) if vals else None, "liquidated_below_pct": m[4]}
        state["nearest"] = near
    except Exception:  # noqa: BLE001
        state["nearest"] = None


def find_broken(ids, block="latest"):
    """全部の id を各市場の batchLiquidateTroves に渡し、同じ eth_call の中で状態を読み直す。→ ([市場ごとの割れた id], [市場ごとの取り消しの名前])"""
    calls = []
    for m, part in zip(MARKETS, ids):
        now = [(m[1], S_STATUS + u256(t)) for t in part]   # 12-27：渡す前の状態も読む（先に取られて閉じた Trove が一覧に残っていても、割れたと数えない）
        calls += now + [(m[1], S_BATCH + encode(["uint256[]"], [[int(t) for t in part]]))] + now
    ret, k, broken, why = multicall(calls, block), 0, [], []
    for part in ids:
        n = len(part)
        was, (ok, b), rows = ret[k:k + n], ret[k + n], ret[k + n + 1:k + 2 * n + 1]
        k += 2 * n + 1
        broken.append([t for t, (_, s0), (o, s) in zip(part, was, rows) if o and len(s) >= 32 and num(s) == LIQUIDATED != num(s0)] if ok else [])
        why.append("" if ok or not part or b[:4] == NOTHING else ("0x" + b[:4].hex() if len(b) >= 4 else "revert_no_data"))
    return broken, why


# ---------- 試算 ----------

def liq_data(market, ids, min_out):
    """本番で送るのと同じ calldata。"""
    return S_LIQ + encode(["uint256", "uint256[]", "uint256"], [market, [int(t) for t in ids], min_out])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slots = [DRY_OWNER, WETH] + [m[1] for m in MARKETS] + [m[2] for m in MARKETS] + [m[3] for m in MARKETS]
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate(slots)}}}


def simulate(market, ids, block="latest"):
    """本番と同じ取引を試す。→ owner に届く WETH（wei）"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(market, ids, 1).hex(), "gas": hex(SIM_GAS)}
    return num(eth_call(tx, block, dry_override()))


def gas_of(market, ids):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(market, ids, 1).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16), 0
    except Exception:  # noqa: BLE001
        return GAS_FIXED + GAS_TROVE * len(ids), 1


def min_out_for(got, cost):
    """本番の下限：試算の半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に試算が届かないときは None（依頼を出さない）。"""
    return None if got < cost * 3 // 2 else max(1, got // 2, cost * 3 // 2)


# ---------- 相手 ----------

def liquidations(logs):
    """TroveManager のログ → [(ブロック, 位置, tx, [清算された id])]。"""
    by = {}
    for lg in logs:
        k = (int(lg["blockNumber"], 16), int(lg["transactionIndex"], 16), lg["transactionHash"])
        x = by.setdefault(k, {"liq": 0, "ids": []})
        if lg["topics"][0] == T_LIQ:
            x["liq"] = 1
        elif lg["topics"][0] == T_OP and int(lg["data"][2:66], 16) == OP_LIQUIDATE:
            x["ids"].append(str(int(lg["topics"][1], 16)))
    return [(*k, x["ids"]) for k, x in sorted(by.items()) if x["liq"]]


def open_since(market, ids, blk):
    """取られた Trove のうち、何ブロック前に清算できたか（相手の分。自分の成績には数えない）。→ {何ブロック前: [数, WETH]}"""
    out = {}
    for n in BACK:
        try:
            part = [ids if i == market else [] for i in range(3)]
            broken = find_broken(part, hex(blk - n))[0][market]
            out[str(n)] = [len(broken), round(simulate(market, broken, hex(blk - n)) / 1e18, 5) if broken else 0]
        except Exception as e:  # noqa: BLE001
            out[str(n)] = ["unreadable", classify_revert(e)[1]]
            break
        if not broken:
            break
    return out


def study(state, head, res):
    """だれがいつ取ったか。先に試算でプラスを出していた → won_race、見ていたのに割れが見えないうちに取られた → lost_race、その間を見ていなかった → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    fwd = state.setdefault("fwd", [max(0, head - LOG_CHUNK)] * 3)
    for i, m in enumerate(MARKETS):
        to = min(head, fwd[i] + LOG_CHUNK - 1)
        if fwd[i] > to:
            continue
        try:
            logs = rpc("eth_getLogs", [{"address": m[1], "fromBlock": hex(fwd[i]), "toBlock": hex(to)}], 30) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            continue
        fwd[i] = to + 1
        for blk, idx, tx, ids in liquidations(logs):
            state["ids_t"] = 0                             # 一覧が変わった
            row = {"market": m[0], "block": blk, "index": idx, "tx": tx, "n": len(ids), "won_race": 0, "lost_race": 0, "unknown": 0, "blocks_open": []}
            watched = any(blk - 6 <= h < blk for h in state.get("heads") or [])
            for t in ids:
                ep = state.setdefault("open", {}).pop(f"{i}:{t}", None)
                k = "won_race" if ep and ep["block"] < blk else "lost_race" if watched else "unknown"
                row[k] += 1
                cum[k] += 1
                row["blocks_open"].append(blk - ep["block"] if ep and ep["block"] < blk else None)
                if k == "lost_race":
                    fail(res, "race_lost")
            try:
                row["by"] = (rpc("eth_getTransactionByHash", [tx]) or {}).get("from")
            except Exception:  # noqa: BLE001
                pass
            row["open_before"] = open_since(i, ids, blk)
            state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def ask(state, res, market, ids, row, now, gas_price):
    """送る係への依頼。同じ中身は、時間がたつかガス価格が下がるまで出し直さない。"""
    mo = min_out_for(row["got"], row["cost"])
    key = f"{market}:" + ",".join(sorted(ids))
    old = (state.get("asked") or {}).get(key)
    if mo is None or len(res.get("intents") or []) >= MAX_INTENTS or (old and now - old["t"] < RESEND_SEC and gas_price > old["g"] * 0.8):
        return
    state["asked"] = {**{k: v for k, v in (state.get("asked") or {}).items() if now - v["t"] < 3600}, key: {"t": now, "g": gas_price}}
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Liquity v2 {MARKETS[market][0]} の Trove {len(ids)} 個の清算 純益 {row['net_usd']:.2f} ドル",
                                          "data": "0x" + liq_data(market, ids, mo).hex()})


def _step(state, res):
    t0 = time.time()
    res["sim_positive_now"] = 0
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_ids(state, t0)
    except ValueError as e:
        res["errors"] += 1
        return fail(res, str(e), "Trove の一覧が読めない")
    broken, why = find_broken(state["ids"])
    state["heads"] = (state.get("heads") or [])[-59:] + [head]
    for m, w in zip(MARKETS, why):
        if w:
            fail(res, "sim_revert_protocol", f"{m[0]}:{w}")
    live = {f"{i}:{t}" for i, part in enumerate(broken) for t in part}
    # もう割れていないものは忘れる。ただし取られて消えたものは、相手の記録（study）が読むまで残す
    state["open"] = {k: v for k, v in (state.get("open") or {}).items() if k in live or head - v["last"] < 100}
    rows, ready = [], []
    if live:
        usd, gas_price = eth_usd(), int(rpc("eth_gasPrice", []), 16)
        res["gwei"], res["eth_usd"] = round(gas_price / 1e9, 4), round(usd, 2)
        for i, part in enumerate(broken):
            for j in range(0, len(part), MAX_BATCH):
                ids = part[j:j + MAX_BATCH]
                fresh = [t for t in ids if f"{i}:{t}" not in state["open"]]
                res["opportunities"] += len(fresh)
                row = {"market": MARKETS[i][0], "block": head, "n": len(ids), "ids": [hex(int(t))[:12] for t in ids]}
                rows.append(row)
                if not usd:
                    fail(res, "price_unreliable")
                    continue
                try:
                    got = simulate(i, ids)
                except Exception as e:  # noqa: BLE001
                    kind, name = classify_revert(e)
                    fail(res, kind, f"{MARKETS[i][0]}:{name}")
                    row["result"] = name
                    continue
                gas, guess = gas_of(i, ids)
                cost = gas * gas_price
                net = (got - cost) / 1e18 * usd
                row.update({"weth": round(got / 1e18, 6), "gas": gas, "gas_guess": guess, "gas_usd": round(cost / 1e18 * usd, 4), "net_usd": round(net, 4), "result": "sim_ok"})
                if net < MIN_NET_USD or min_out_for(got, cost) is None:      # 12-27：下限（ガス代の 1.5 倍）に届かず依頼を出せない分は、黒字の実績に入れない
                    fail(res, "sim_negative" if net <= 0 else "dust_skipped")
                    continue
                res["sim_positive_now"] += 1
                ready.append((net, i, ids, {**row, "got": got, "cost": cost}))
                for t in ids:
                    state["open"].setdefault(f"{i}:{t}", {"block": head})["last"] = head
                if fresh:                                  # 同じ Trove の機会は 1 回だけ、新しい分の割合で数える
                    res["sim_positive_step"] += 1
                    res["positive"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + net * len(fresh) / len(ids), 6)
        for _, i, ids, row in sorted(ready, key=lambda x: -x[0]):            # 12-27：依頼は MAX_INTENTS 件までなので、市場の並び順ではなく純益の大きい順に出す
            ask(state, res, i, ids, row, t0, gas_price)
        state["seen"] = (state.get("seen") or [])[-19:] + rows
    else:
        fail(res, "no_opportunity")
    # 12-27：依頼が出た回は、相手の記録を後に回して先に返す（送る係へ渡るのは回の終わり）。依頼が続くときも、間隔の 2 倍までには読む
    if t0 - state.get("study_t", 0) >= (STUDY_SEC * 2 if res.get("intents") else 0 if live else STUDY_SEC):
        state["study_t"] = t0
        study(state, head, res)
    res.update({"head": head, "troves": {m[0]: len(p) for m, p in zip(MARKETS, state["ids"])}, "broken_now": len(live), "nearest": state.get("nearest"), "candidates": rows,
                "seen": (state.get("seen") or [])[-3:], "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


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


# TroveLiquidator の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c80637a4e4ecf116100585780637a4e4ecf146101005780638da5cb5b14610115578063ac4afa3814610127578063fa461e331461013a575f80fd5b80631223c104146100895780633d39c260146100b95780633fc8cef3146100cc578063428ed361146100df575b5f80fd5b61009c6100973660046106ee565b61014d565b6040516001600160a01b0390911681526020015b60405180910390f35b61009c6100c73660046106ee565b61016c565b60015461009c906001600160a01b031681565b6100f26100ed366004610705565b61017b565b6040519081526020016100b0565b61011361010e366004610783565b610522565b005b5f5461009c906001600160a01b031681565b61009c6101353660046106ee565b6105e0565b6101136101483660046107b8565b6105ef565b6005816003811061015c575f80fd5b01546001600160a01b0316905081565b6002816003811061015c575f80fd5b5f80546001600160a01b031633146101a6576040516330cd747160e01b815260040160405180910390fd5b600285600381106101b9576101b9610831565b0154604051633bd269ad60e21b81526001600160a01b039091169063ef49a6b4906101ea9087908790600401610845565b5f604051808303815f87803b158015610201575f80fd5b505af1158015610213573d5f803e3d5ffd5b50505050845f146103e8575f6005866003811061023257610232610831565b01546040516370a0823160e01b81523060048201526001600160a01b0390911691505f9082906370a0823190602401602060405180830381865afa15801561027c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102a0919061087c565b905080156103e557600887600381106102bb576102bb610831565b01546040805160208082018b90528251808303909101815281830192839052630251596160e31b9092526001600160a01b039092169163128acb089161031191309160019187916401000276a491604401610893565b60408051808303815f875af115801561032c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610350919061090b565b50506040516370a0823160e01b81523060048201525f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610396573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103ba919061087c565b905080156103e35760405163214876d360e11b8152600481018290526024015b60405180910390fd5b505b50505b6001546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa15801561042e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610452919061087c565b905081811080610460575080155b1561048857604051638b29af5960e01b815260048101829052602481018390526044016103da565b6001545f5460405163a9059cbb60e01b81526001600160a01b0391821660048201526024810184905291169063a9059cbb906044016020604051808303815f875af11580156104d9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104fd919061092d565b61051a57604051631fa04fcd60e11b815260040160405180910390fd5b949350505050565b5f546001600160a01b0316331461054c576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af115801561059b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105bf919061092d565b6105dc57604051631fa04fcd60e11b815260040160405180910390fd5b5050565b6008816003811061015c575f80fd5b5f6105fc828401846106ee565b905080158061062857506008816003811061061957610619610831565b01546001600160a01b03163314155b1561064657604051636f61f64160e01b815260040160405180910390fd5b6005816003811061065957610659610831565b015460405163a9059cbb60e01b8152336004820152602481018790526001600160a01b039091169063a9059cbb906044016020604051808303815f875af11580156106a6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106ca919061092d565b6106e757604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f602082840312156106fe575f80fd5b5035919050565b5f805f8060608587031215610718575f80fd5b84359350602085013567ffffffffffffffff80821115610736575f80fd5b818701915087601f830112610749575f80fd5b813581811115610757575f80fd5b8860208260051b850101111561076b575f80fd5b95986020929092019750949560400135945092505050565b5f8060408385031215610794575f80fd5b82356001600160a01b03811681146107aa575f80fd5b946020939093013593505050565b5f805f80606085870312156107cb575f80fd5b8435935060208501359250604085013567ffffffffffffffff808211156107f0575f80fd5b818701915087601f830112610803575f80fd5b813581811115610811575f80fd5b886020828501011115610822575f80fd5b95989497505060200194505050565b634e487b7160e01b5f52603260045260245ffd5b602080825281018290525f6001600160fb1b03831115610863575f80fd5b8260051b80856040850137919091016040019392505050565b5f6020828403121561088c575f80fd5b5051919050565b5f60018060a01b03808816835260208715156020850152866040850152818616606085015260a06080850152845191508160a08501525f5b828110156108e75785810182015185820160c0015281016108cb565b50505f60c0828501015260c0601f19601f8301168401019150509695505050505050565b5f806040838503121561091c575f80fd5b505080516020909101519092909150565b5f6020828403121561093d575f80fd5b8151801515811461094c575f80fd5b939250505056fea2646970667358221220ab0c92a8b4b2b324845ecb3ea349246f6e3dea861bb4bd5fdc28ca5480947eec64736f6c63430008180033"
