"""偵察役：scout_batch_burners の結果（json）から、焼いた人ごとに 1 件ずつ受領書を読み、「増えただけ」の取引を並べる（2026-12-25 scout-pc）。

送り主＋呼び出し先＋焼いた人の合計で見る。WETH などの包み・ほどき（wrap_net）も足す。減ったトークンが 1 つも無く、増えたトークンがあるものを gain とする。
読むだけ。tools/rpc_quick.py（公開ノード）を 1 回 25 件ずつ呼ぶ。読めない取引は unread に数える。
落とし穴：native の支払い・別の取引にまたがる往復（Enzyme の預け入れ → 3 ブロック後の払い戻し）は gain に出ない。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_burncheck.py b-ethereum.json [--seen seen.txt] [--max 150] [--out x.json]
"""
import argparse
import collections
import json
import subprocess
import sys


def net(t, burner):
    """相手の側（送り主・呼び出し先・焼いた人）の合計 {トークン: 量}。"""
    side = {t["from"], t.get("to"), burner}
    out = collections.Counter()
    for part in ("erc20_net", "wrap_net"):
        for a, m in (t.get(part) or {}).items():
            if a in side:
                for k, v in m.items():
                    out[k] += int(v)
    return {k: v for k, v in out.items() if v}


def kind(n):
    big = {k: v for k, v in n.items() if abs(v) > 1000}
    if not big:
        return "flat"
    return "gain" if all(v > 0 for v in big.values()) else ("cost" if all(v < 0 for v in big.values()) else "swap")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("file")
    a.add_argument("--seen", help="ノートに出た番地（0x＋8 桁）の一覧。あれば出てこないものだけ")
    a.add_argument("--max", type=int, default=150)
    a.add_argument("--out")
    o = a.parse_args()
    rows = json.load(open(o.file, encoding="utf-8"))
    seen = set(open(o.seen).read().split()) if o.seen else set()
    pick = {}
    for r in rows:
        if r["burner"][:10] not in seen and int(r["burner"], 16) > 1 << 32:
            pick.setdefault(r["burner"], r)
    todo = list(pick.values())[:o.max]
    chain = rows[0]["chain"] if rows else "?"
    got, unread, cnt = [], 0, collections.Counter()
    for i in range(0, len(todo), 25):
        part = todo[i:i + 25]
        p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--tx", ",".join(r["txs"][-1] for r in part)], capture_output=True, text=True, encoding="utf-8")
        try:
            txs = json.loads(p.stdout)["txs"]
        except Exception:  # noqa: BLE001
            unread += len(part)
            continue
        for r, t in zip(part, txs):
            if "from" not in t:
                unread += 1
                continue
            n = net(t, t["from"] if r.get("side") == "mint" else r["burner"])  # 発行を受けた人は池のことがあるので足さない
            k = kind(n)
            cnt[k] += 1
            got.append({**{x: r[x] for x in ("chain", "token", "symbol", "burner", "code", "n")}, "kind": k, "net": {x: str(v) for x, v in n.items()},
                        "tx": t["tx"], "from": t["from"], "to": t.get("to"), "selector": t.get("selector"), "value": t.get("value_wei"), "gas": t.get("gas_cost_wei"), "logs": t.get("n_logs")})
    print(f"{chain}：焼いた人 {len({r['burner'] for r in rows})}・ノートに無い {len(pick)}・読んだ {len(got)}・読めない {unread}・{dict(cnt)}")
    for g in got:
        if g["kind"] == "gain":
            print(f"  {g['symbol'][:16]:16} 焼 {g['burner']} code={g['code']} n={g['n']} {g['from'][:10]}→{str(g['to'])[:10]} {g['selector']} val={int(g['value'] or 0) / 1e18:.5f} gas={int(g['gas'] or 0) / 1e18:.6f} logs={g['logs']} "
                  + " ".join(f"{k[:10]}:{int(v)}" for k, v in g["net"].items()) + f" {g['tx']}")
    if o.out:
        json.dump(got, open(o.out, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
