"""fb_probe_flr_pending：Flare の「作りかけのブロック」（pending）で、次の値段が確定より何秒先に読めるかを、サーバーから測るだけの単位。

作り手：earner（2026-12-23）。鍵なし・送信なし・依頼なし。利益は数えない（positive は常に 0）。
なぜ：Flare の Enosys Loans の清算の報酬（148 日で 112 件・約 9,170 ドル、元手なし）は、約 9 割が値段の更新と同じブロックで取られている。
  例の勝者 0x5f78b116ecb3160261135b143a7435bd8a7b1eed の 0xb7080c5727a6c9cb15627a30f5288f78ba9b7f29deb033db9c24238cb253a193 は、更新 2 本のすぐ後ろ（位置 2）。
  確定の前に値段が読める秒数が分かれば、同じブロックを狙う作りにするかを決められる（notes/fb/2026-12-23-0633-flare-pending.md。この PC からは 84 回中 9 回、0.2〜0.4 秒）。
やること（5 分ごとに 10 秒だけ）：latest と pending を交互に読み、直前の latest が 1 つ前のブロックだった回だけを「先に読めた」と数える。割り込みはしない。自己完結。
  12-27：pairs・ahead・right・moved は読んだ組の数（同じブロックを何度も先に読めば何回も入る）。blocks_* と秒数は、次のブロック 1 つにつき、当たりを初めて読めた 1 回だけ。
  確定した時刻そのものは見えない。lead_sec は「latest が初めてそのブロックを答えた」まで（長めの見積もり）、lead_low_sec は「latest がまだ前のブロックを答えた、最後に聞いた時刻」まで（短めの見積もり）。本当の先行はこの間。
"""
import json
import time

import requests
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
NAME = "fb_probe_flr_pending"
CHAIN = "flr"
RELAY = "http://127.0.0.1:8545/paper/flr"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
FEED = "0xfc35d431ce1445b9c79ff38594ef454618d2ec49"          # Enosys Loans の FXRP の PriceFeed。fetchPrice()
RUN_SEC, MAX_CALLS, GAP_SEC = 10, 40, 0.1
CALLS = [(MULTICALL3, True, bytes.fromhex("42cbb15c")), (FEED, True, bytes.fromhex("0fdb11cf"))]      # getBlockNumber()・fetchPrice()
DATA = "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [CALLS]).hex()
SESSION = requests.Session()


def rpc(method, params, timeout=5):
    # X-QD-Fresh：中継の 2 秒の使い回しを読まない（使い回すと、先に見えたかどうかが分からなくなる）
    j = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers={"X-QD-Caller": NAME, "X-QD-Fresh": "1"}, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:200])
    return j["result"]


def read(tag):
    """→ (ブロック, 値段, 送った時刻, 届いた時刻)"""
    a = time.time()
    r = decode(["(bool,bytes)[]"], bytes.fromhex(rpc("eth_call", [{"to": MULTICALL3, "data": DATA}, tag])[2:]))[0]
    if not all(ok and len(b) >= 32 for ok, b in r):
        raise RuntimeError("price_unread")
    return int.from_bytes(r[0][1][:32], "big"), int.from_bytes(r[1][1][:32], "big"), a, time.time()


def score(seq):
    """seq：[(latest か pending, ブロック, 値段, 送った, 届いた)] → 先に読めた回だけの数え。"""
    fin, first, asked, seen, hit = {}, {}, {}, set(), set()
    for tag, n, p, a, z in seq:
        if tag == "latest":
            fin[n] = p
            first.setdefault(n, z)
            asked[n] = a                 # このブロックが最新だと答えた、最後に聞いた時刻
    out = {"pairs": 0, "ahead": 0, "right": 0, "moved": 0, "moved_right": 0, "blocks": 0, "blocks_right": 0, "blocks_moved": 0, "blocks_moved_right": 0, "lead": []}
    for (g, n0, p0, _a, _z), (h, n, p, _b, z) in zip(seq, seq[1:]):
        if (g, h) != ("latest", "pending"):
            continue
        out["pairs"] += 1
        if n == n0 + 1 and n in fin and first[n] > z:      # 確定した後に読んだ回は数えない
            out["ahead"] += 1
            out["right"] += p == fin[n]
            out["moved"] += p0 != fin[n]
            out["moved_right"] += p0 != fin[n] and p == fin[n]
            if n not in seen:                              # 12-27：ブロックごとに 1 回（前は値段の変化 1 件が、読んだ回数だけの先行の例になっていた）
                seen.add(n)
                out["blocks"] += 1
                out["blocks_moved"] += p0 != fin[n]
            if p == fin[n] and n not in hit:
                hit.add(n)
                out["blocks_right"] += 1
                out["blocks_moved_right"] += p0 != fin[n]
                lead = first[n] - z
                out["lead"].append([round(lead, 3), round(min(lead, max(0.0, asked.get(n0, 0) - z)), 3)])
    return out


def spread(v):
    s = sorted(v)
    return {"p50": s[len(s) // 2], "p90": s[len(s) * 9 // 10], "max": s[-1], "n": len(s)} if s else None


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {"no_opportunity": 1}}
    seq, t0, bad = [], time.time(), 0
    for i in range(MAX_CALLS):
        if time.time() - t0 > RUN_SEC or bad >= 3:
            break
        tag = "pending" if i % 2 else "latest"
        try:
            seq.append((tag, *read(tag)))
        except Exception as e:  # noqa: BLE001
            bad += 1
            res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
        time.sleep(GAP_SEC)
    if bad:
        res["errors"] = 1
        res["fail_kind"]["rpc_denied"] = 1
    now = score(seq)
    cum = state.setdefault("cum", {"runs": 0})
    cum["runs"] += 1
    for k in now:
        if k != "lead":
            cum[k] = cum.get(k, 0) + now[k]
    state.pop("leads", None)                               # 12-27 より前の、読んだ組ごとの秒数。数え方が違うので混ぜない
    state["leads2"] = (state.get("leads2") or [])[-300:] + now["lead"]
    rt = sorted(z - a for _t, _n, _p, a, z in seq)
    res.update(cum=dict(cum), lead_sec=spread([x[0] for x in state["leads2"]]), lead_low_sec=spread([x[1] for x in state["leads2"]]),
               roundtrip_sec=round(rt[len(rt) // 2], 3) if rt else None, sec=round(time.time() - t0, 2))
    return res
