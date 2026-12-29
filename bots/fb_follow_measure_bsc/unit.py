"""fb_follow_measure_bsc：BSC の Aave 型の清算が「値段の更新のすぐ後ろ」で取られているか、勝者の取引が公開の口に見えていたかを数える paper の単位。

なぜ（notes/2026-12-24-1300-follow-4chains.md）：BSC では Chainlink の値段の更新（forward 0x6fadcf72）が、ブロックに入る 0.1〜0.4 秒前に公開の口に見える（PC で 8/8）。
  Polygon と同じ「更新のすぐ後ろに並ぶ」形が使えるかは、勝者が公開の口から送っているか（winner_public）、作り手に直接渡しているか（winner_private）で決まる。
まねた相手：更新の 1 つ後ろで清算した取引 0x95d895c0f2…・0x6a5b4fa4ab…（Aave v3 BSC、ブロックの 2 番目、更新は 1 番目）、0xddbb489b04…（10 番目、更新は 9 番目）。
  形は live/bots/liq_flash_l2/follow.py（Polygon）と同じ。
やること：中継の pending の受け口（qd_pendingTx・qd_seenAt）と、清算のログ・同じブロックの AnswerUpdated を読むだけ。鍵なし・送信なし。live/ は無い。
"""
import json
import time

import requests

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_follow_measure_bsc"
RELAY = "http://127.0.0.1:8545/paper/bsc"
POOLS = ["0x6807dc923806fe8fd134338eabca509979a7e0cb",    # Aave v3
         "0xcb0620b181140e57d1c0d8b724cde623ca963c8c",    # Aave 型（市場の表 aave_auto_bsc_0xcb0620）
         "0xe29a55a6aeff5c8b1beede5bcf2f0cb3af8f91f5"]    # Aave 型（Valas）
T_LIQ = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"       # LiquidationCall
T_ANSWER = "0x0559884fd3a460db3073b7fc896cc77986f16e378210ded43186175bf646fc5f"    # AnswerUpdated
SPAN_MAX = 400          # 1 回に読む幅（約 3 分）。受け口が覚えている時間（約 4 分）より短くする
SESSION = requests.Session()


class RpcError(RuntimeError):
    pass


def rpc(method, params, timeout=15):
    r = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(json.dumps(j["error"])[:300])
    return j["result"]


def judge(liq_idx, updates, seen):
    """1 件の清算の分類。updates = [(ブロック内の番号, 取引)]、seen = {取引: 見た時刻}。"""
    before = [(i, h) for i, h in updates if i < liq_idx]
    if not before:
        return {"kind": "no_update"}
    i, h = max(before)
    return {"kind": "behind_update", "gap": liq_idx - i, "update": h, "update_seen": h in seen}


def _step(state, res):
    cum = state.setdefault("cum", {"updates_seen": 0, "liqs": 0, "no_update": 0, "behind_update": 0, "gap1": 0, "update_seen": 0,
                                   "winner_public": 0, "winner_private": 0, "skipped_blocks": 0, "since": int(time.time())})
    p = rpc("qd_pendingTx", [state.get("seq", 0), 0])
    cum["updates_seen"] += len(p["txs"]) if p["seq"] >= state.get("seq", 0) else 0
    state["seq"] = p["seq"]
    head = int(rpc("eth_blockNumber", []), 16) - 3
    start = state.get("next") or head - 60
    if head - start >= SPAN_MAX:
        cum["skipped_blocks"] += head - SPAN_MAX + 1 - start
        start = head - SPAN_MAX + 1
    state["next"] = start
    if head < start:
        return
    logs = rpc("eth_getLogs", [{"address": POOLS, "topics": [T_LIQ], "fromBlock": hex(start), "toBlock": hex(head)}])
    # 12-27：全部を数え終えてから次の区間へ進める（前はログを読んだ直後に進め、途中の 1 回の失敗で残りの清算を数え落とした）。数え終えた取引は、読み直しても二重に数えない
    done = set(state.get("done") or []) & {lg["transactionHash"] for lg in logs}
    for lg in logs:
        tx = lg["transactionHash"]
        if tx in done:
            continue
        ups = rpc("eth_getLogs", [{"blockHash": lg["blockHash"], "topics": [T_ANSWER]}])
        updates = sorted({(int(u["transactionIndex"], 16), u["transactionHash"]) for u in ups})
        seen = rpc("qd_seenAt", [[tx] + [h for _, h in updates]])
        r = judge(int(lg["transactionIndex"], 16), updates, seen)
        done.add(tx)
        state["done"] = sorted(done)
        cum["liqs"] += 1
        cum[r["kind"]] += 1
        res["opportunities"] += 1
        if r["kind"] == "behind_update":
            cum["gap1"] += r["gap"] == 1
            cum["update_seen"] += r["update_seen"]
            if r["update_seen"]:            # 受け口がこの時間帯を覚えている、と確かめられた回だけ数える
                pub = tx in seen
                cum["winner_public" if pub else "winner_private"] += 1
                r["winner_after_ms"] = round((seen[tx] - seen[r["update"]]) * 1000) if pub else None
        state["recent"] = (state.get("recent") or [])[-14:] + [{"tx": tx, "block": int(lg["blockNumber"], 16), "pool": lg["address"][:10], **r}]
    state["next"], state["done"] = head + 1, []


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    res.update(cum=state.get("cum"), recent=state.get("recent"))
    return res
