"""偵察役：印（topic0）の一覧を番地なしで直近 N ブロック読み、（契約, 印）ごとに回数と「違う呼び手の数」を数える（12-24 scout-pc）。

読むだけ。tools/rpc_quick.py（公開ノード）を使う。断られた区間は半分に割り、だめなら failed に数える（0 件と混ぜない）。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_sigscan.py <印の一覧.json（[[名前, 印], …]）> <出力.json> <チェーン>:<戻るブロック数>:<1 回の幅> ...
"""
import collections
import concurrent.futures as cf
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def quick(chain, calls):
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                       input=json.dumps({"calls": [{"method": m, "params": a} for m, a in calls]}).encode(),
                       capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    try:
        r = json.loads(p.stdout)["calls"]
    except Exception:  # noqa: BLE001
        return [None] * len(calls)
    return [c.get("result") for c in r] + [None] * (len(calls) - len(r))


def scan(spec, sigs):
    chain, back, step = spec.split(":")
    back, step = int(back), int(step)
    names = {h: n for n, h in sigs}
    tops = list(names)
    head = quick(chain, [("eth_blockNumber", [])])[0]
    if not head:
        return chain, {"error": "no head"}
    head = int(head, 16)
    rng = [(a, min(a + step - 1, head)) for a in range(head - back, head, step)]
    logs, failed = [], 0
    for lvl in range(2):
        bad = []
        for i in range(0, len(rng), 12):
            part = rng[i:i + 12]
            res = quick(chain, [("eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b), "topics": [tops]}]) for a, b in part])
            for (a, b), r in zip(part, res):
                if isinstance(r, list):
                    logs += r
                else:
                    bad.append((a, b))
        rng = [x for a, b in bad for x in ((a, (a + b) // 2), ((a + b) // 2 + 1, b))] if lvl == 0 else bad
    failed = len(rng)
    g = collections.defaultdict(lambda: [0, set(), []])
    for x in logs:
        k = (x["address"].lower(), names[x["topics"][0]])
        g[k][0] += 1
        g[k][1].add(x["topics"][1] if len(x["topics"]) > 1 else x["data"][:66])
        if len(g[k][2]) < 5:
            g[k][2].append(x["transactionHash"])
    rows = sorted(([a, n, v[0], len(v[1]), v[2]] for (a, n), v in g.items()), key=lambda r: -r[2])
    return chain, {"head": head, "back": back, "failed_ranges": failed, "logs": len(logs), "rows": rows}


def main():
    sigs = json.load(open(sys.argv[1], encoding="utf8"))
    out = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for ch, r in ex.map(lambda s: scan(s, sigs), sys.argv[3:]):
            out[ch] = r
            json.dump(out, open(sys.argv[2], "w", encoding="utf8"))
            print(ch, {k: v for k, v in r.items() if k != "rows"}, "契約と印", len(r.get("rows", [])), flush=True)


if __name__ == "__main__":
    main()
