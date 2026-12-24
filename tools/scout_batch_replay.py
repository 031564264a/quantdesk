"""偵察役：清算・競売の「残っていた長さ」を、相手の取引そのものを前のブロックで流して測る（12-24 scout-fable-pc）。

なぜ：notes/coverage_axes.md の軸「残っていた長さを、相手の取引そのものを前のブロックで流して測ったか」。
健全度の計算も自分の契約も要らない。相手の from・to・data・value をそのまま 1・3・10・30・100 ブロック前の状態で
eth_estimateGas し、通ったいちばん遠い所を「少なくともそれだけ残っていた」と読む。
通っても、見積もりのガスが実際の 6 割に満たないものは「空振り」（引数なしで自分で探す契約は、獲物が無くても成功で返る）として通った数に入れない。
台帳（wiki の status/event_ledger.json の top）の清算・競売の行の例の取引を、全チェーンまとめて測る。

読み方の注意：
  - 通る＝相手の契約がその時点でも最後まで動いた（多くの契約は利益が出ないと取り消す）。相手が損を確かめない作りなら「通る」は黒字を意味しない。
  - 取り消し＝まだ割れていない・売り道が足りない・相手の契約の事情（nonce・期限・署名）のどれか。期限つきの data は前のブロックでも通る。
  - 昔の状態を持たない公開ノードは「読めない」。
  - 対照：取引の入ったブロックの後の状態（獲物はもう無い）でも同じように流す。そこでも通るものは「判別できない」
    （12-24 の最初の版は対照が無く、208 件中 87 件が「10 ブロック以上」に見えた。昔のブロックの指定を無視して今の状態で答えるノード・
    失敗を飲み込む契約があるため）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。1 回 7 取引（取引の中身と受領書 14 ＋ 流し直し 42 呼び出し）。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_replay.py [--chains base,sonic] [--kinds liquidation,auction] [--per-chain 16] [--out x.md] [--json x.json]
  PYTHONUTF8=1 python tools/scout_batch_replay.py --txs sonic:0x…,base:0x…     台帳でなく、渡した取引を測る（多いときは --txs @ファイル）
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OFFSETS = (1, 3, 10, 30, 100)
PER_RUN = 7


def wiki(p):
    return json.loads(subprocess.run(["git", "show", "origin/wiki:status/" + p], capture_output=True, cwd=ROOT).stdout)


def quick(chain, calls, tag):
    """rpc_quick を 1 回呼ぶ。答えの calls（順番は依頼と同じ）を返す。"""
    f = os.path.join(tempfile.gettempdir(), f"sfpc_replay_{tag}_{os.getpid()}.json")
    with open(f, "w", encoding="utf-8") as h:
        json.dump({"chain": chain, "calls": calls}, h)
    try:
        o = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", f], capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120)
        return json.loads(o.stdout).get("calls") or []
    except Exception:  # noqa: BLE001
        return []
    finally:
        try:
            os.remove(f)
        except OSError:
            pass


def verdict(r, gas_used=0):
    """eth_estimateGas の答え 1 つを ok・noop（通るがガスが実際の 6 割未満＝空振り）・revert・unread に分ける。"""
    if not isinstance(r, dict):
        return "unread"
    if "result" in r and isinstance(r["result"], str):
        try:
            return "ok" if int(r["result"], 16) >= 0.6 * gas_used else "noop"
        except ValueError:
            return "unread"
    e = r.get("error")
    if isinstance(e, dict) and (e.get("code") == 3 or "revert" in str(e.get("message", "")).lower()):
        return "revert"
    return "unread"


def lasted(marks):
    """marks：OFFSETS の順の ok・revert・unread。続けて通ったいちばん遠い所（ブロック数）。1 ブロック前が読めなければ None。"""
    if not marks or marks[0] == "unread":
        return None
    far = 0
    for off, m in zip(OFFSETS, marks):
        if m != "ok":
            break
        far = off
    return far


def targets(ledger, kinds, per_chain, only):
    """台帳の行 → チェーンごとの（取引・行）の並び。7 日に動いた行だけ、1 行 1 取引、7 日の件数の多い順。"""
    out = defaultdict(list)
    seen = set()
    for row in sorted(ledger.get("top", []), key=lambda x: -x.get("n_7d", 0)):
        if row.get("kind") not in kinds or not row.get("n_7d") or (only and row["chain"] not in only):
            continue
        for t in row.get("top", [])[:1]:
            tx = t.get("tx")
            if tx and tx not in seen and len(out[row["chain"]]) < per_chain:
                seen.add(tx)
                out[row["chain"]].append({"tx": tx, "addr": row["addr"], "sig": row.get("sig"), "kind": row["kind"], "n_7d": row["n_7d"],
                                          "actors": row.get("actors"), "from": t.get("from"), "to": t.get("to")})
    return out


def measure(chain, rows):
    """1 チェーン分。rows に block・marks・lasted を足して返す。"""
    for i in range(0, len(rows), PER_RUN):
        part = rows[i:i + PER_RUN]
        got = quick(chain, [{"method": m, "params": [r["tx"]]} for r in part for m in ("eth_getTransactionByHash", "eth_getTransactionReceipt")], f"{chain}_{i}a")
        calls, owner = [], []
        for k, r in enumerate(part):
            g, rc = (got[2 * k], got[2 * k + 1]) if len(got) > 2 * k + 1 else ({}, {})
            t = g.get("result") if isinstance(g, dict) else None
            rc = rc.get("result") if isinstance(rc, dict) else None
            if not isinstance(t, dict) or not t.get("blockNumber") or not t.get("to") or not isinstance(rc, dict):
                r["marks"] = None
                continue
            r["block"] = int(t["blockNumber"], 16)
            r["gas_used"] = int(rc.get("gasUsed", "0x0"), 16)
            r["from"], r["to"], r["selector"] = t["from"], t["to"], t["input"][:10]
            for off in (0,) + OFFSETS:
                calls.append({"method": "eth_estimateGas", "params": [{"from": t["from"], "to": t["to"], "data": t["input"], "value": t.get("value", "0x0")}, hex(r["block"] - off)]})
                owner.append(r)
        ans = quick(chain, calls, f"{chain}_{i}b") if calls else []
        for j, r in enumerate(owner):
            r.setdefault("marks", []).append(verdict(ans[j], r.get("gas_used", 0)) if j < len(ans) else "unread")
        for r in part:
            m = r.get("marks")
            r["control"] = m[0] if m else None
            r["marks"] = m[1:] if m else None
            r["lasted"] = lasted(r["marks"]) if r["control"] in ("revert", "noop") else None
    return chain, rows


def table(res):
    lines = ["| チェーン | 種類 | 契約（台帳の行） | 7 日 | 取り手の数 | 相手の契約 | 関数 | 取引 | ブロック | 後（対照） | 1・3・10・30・100 前 | 残っていた長さ |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    rows = [dict(r, chain=c) for c, rs in res.items() for r in rs]
    for r in sorted(rows, key=lambda x: (-(x["lasted"] if x.get("lasted") is not None else -1), x["chain"])):
        sym = {"ok": "通", "noop": "空", "revert": "×", "unread": "?", None: "?"}
        m = " ".join(sym[x] for x in (r.get("marks") or [])) or "取引が読めない"
        la = ("判別できない" if r.get("control") == "ok" else "読めない") if r.get("lasted") is None else ("1 ブロック未満" if r["lasted"] == 0 else f"{r['lasted']} ブロック以上")
        lines.append(f"| {r['chain']} | {r['kind']}／{r.get('sig')} | {r['addr']} | {r['n_7d']} | {r.get('actors')} | {r.get('to')} | {r.get('selector', '')} | {r['tx']} | {r.get('block', '')} | {sym[r.get('control')]} | {m} | {la} |")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="")
    ap.add_argument("--kinds", default="liquidation,auction")
    ap.add_argument("--per-chain", type=int, default=16)
    ap.add_argument("--txs", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    if a.txs:
        tg = defaultdict(list)
        src = open(a.txs[1:], encoding="utf-8").read().strip() if a.txs.startswith("@") else a.txs
        for x in src.split(","):
            c, tx = x.split(":")
            tg[c].append({"tx": tx, "addr": "-", "sig": "-", "kind": "given", "n_7d": 0, "actors": None})
    else:
        tg = targets(wiki("event_ledger.json"), set(a.kinds.split(",")), a.per_chain, set(x for x in a.chains.split(",") if x))
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=12) as ex:
        res = dict(ex.map(lambda kv: measure(*kv), tg.items()))
    n = sum(len(v) for v in res.values())
    read = [r for v in res.values() for r in v if r.get("lasted") is not None]
    head = [f"取引 {n} 件（{len(res)} チェーン）、対照で判別できない {sum(1 for v in res.values() for r in v if r.get('control') == 'ok')} 件、読めた {len(read)} 件、うち 1 ブロック未満 {sum(1 for r in read if r['lasted'] == 0)}・"
            f"1〜3 ブロック {sum(1 for r in read if r['lasted'] in (1, 3))}・10 ブロック以上 {sum(1 for r in read if r['lasted'] >= 10)}。{int(time.time() - t0)} 秒。", ""]
    text = "\n".join(head + table(res))
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as h:
            h.write(text + "\n")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as h:
            json.dump(res, h)
    print(text if not a.out else head[0])


if __name__ == "__main__":
    main()
