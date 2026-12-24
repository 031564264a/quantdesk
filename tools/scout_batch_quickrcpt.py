"""偵察役：小さい依頼（合計 30 件くらいまで）を、サーバーの答えを待たずに tools/rpc_quick.py で読んで仕分ける（2026-12-25 scout-pc）。

requests/rpc/<prefix>*.json の txs を読み、取引ごとに「送り主＋宛先の合計」の増減・ガス・値の付いた native を 1 行にする。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_quickrcpt.py <prefix> [<prefix> ...]
読んだ後は、その依頼のファイルを消す（同じものをサーバーに読ませない）。
"""
import glob, json, subprocess, sys

for pre in sys.argv[1:]:
    for f in sorted(glob.glob(f"requests/rpc/{pre}*.json")):
        q = json.load(open(f, encoding="utf-8"))
        chain, txs = q["chain"], q.get("txs", [])
        print("##", chain, len(txs))
        for i in range(0, len(txs), 25):
            p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--tx", ",".join(txs[i:i + 25])],
                               capture_output=True, text=True, encoding="utf-8")
            try:
                got = json.loads(p.stdout)["txs"]
            except Exception:
                print("  読めない", (p.stdout + p.stderr)[-200:])
                continue
            for t in got:
                if "from" not in t:
                    print("  読めない", str(t)[:150])
                    continue
                net = {}
                for a in {t["from"], t.get("to")}:
                    for k, v in (t.get("erc20_net", {}).get(a) or {}).items():
                        net[k] = net.get(k, 0) + int(v)
                s = " ".join(f"{k[:10]}:{v:+.4g}" for k, v in net.items() if v)
                ok = "" if t["status"] == 1 else "失敗 "
                print(f"  {t['tx'][:12]} {t['from'][:10]}->{(t.get('to') or '作成')[:10]} {t.get('selector')} "
                      f"value={int(t.get('value_wei') or 0) / 1e18:.4g} gas={int(t['gas_cost_wei']) / 1e18:.3g} logs={t['n_logs']} {ok}| {s}")
