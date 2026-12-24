"""GitHub からの発見：DefiLlama/DefiLlama-Adapters の projects/ に書かれた契約の番地を、貸付プロトコルの「根」の候補として集める。

ログをさかのぼれないチェーン（公開の RPC が古い記録を返さない大きいチェーン）の補い。番地は候補にすぎず、
可否は enum_scan.py extra が同じ読み取りと試算で決める（読めない番地は市場に数えない）。
出力は data/coverage/github_roots.json（explorer_roots.json と同じ形）。

使い方：python coverage/github_roots.py <DefiLlama-Adapters を置いたフォルダ>
"""
import re
import sys
from pathlib import Path

from common import load, now, save, slug

LLAMA_KEY = {"bsc": "eip155:56", "avax": "eip155:43114", "xdai": "eip155:100", "era": "eip155:324", "polygon": "eip155:137",
             "optimism": "eip155:10", "arbitrum": "eip155:42161", "ethereum": "eip155:1", "base": "eip155:8453", "fantom": "eip155:250",
             "polygon_zkevm": "eip155:1101", "klaytn": "eip155:8217", "kava": "eip155:2222", "op_bnb": "eip155:204", "hyperliquid": "eip155:999"}
ADDR = re.compile(r"0x[0-9a-fA-F]{40}(?![0-9a-fA-F])")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MAX_PER_PROTO_CHAIN = 12


def main():
    root = Path(sys.argv[1]) / "projects"
    chains, protos, conn = load("chains.json", {}), load("protocols.json", {}), load("conn.json", {})
    alias = dict(LLAMA_KEY)
    for k, c in chains.items():
        if c["kind"] == "evm" and not c["testnet"]:
            for a in c["aliases"]:
                alias.setdefault(a, k)
    ok = {k for k, v in conn.items() if v.get("kind") == "evm" and v.get("state") == "rpc_ok"}
    dex = len(sys.argv) > 2 and sys.argv[2] == "dex"      # dex を付けると、DEX のプロトコルの番地（工場の候補）を集める
    out, n_files = {}, 0
    for p in protos.values():
        if not p.get("has_arb_category" if dex else "has_liquidation_category") or p.get("illegal") or not p.get("llama_module"):
            continue
        d = root / p["llama_module"].split("/")[0]
        if not d.is_dir():
            continue
        pch = [c for c in p.get("chains", []) if c in ok]
        for f in list(d.glob("*.js")) + list(d.glob("*.json")):
            try:
                t = f.read_text(encoding="utf-8", errors="replace")[:300000]
            except Exception:  # noqa: BLE001
                continue
            n_files += 1
            cur, per = None, {}
            pos = 0
            for m in ADDR.finditer(t):
                for w in WORD.finditer(t, pos, m.start()):       # 番地の前に最後に出てきたチェーン名
                    k = alias.get(slug(w.group(0))) if len(w.group(0)) >= 3 else None
                    if k and k in ok and k in pch:
                        cur = k
                pos = m.end()
                for k in ([cur] if cur else pch[:6]):
                    lst = per.setdefault(k, [])
                    a = m.group(0).lower()
                    if a not in lst and len(lst) < MAX_PER_PROTO_CHAIN:
                        lst.append(a)
            for k, lst in per.items():
                r = out.setdefault(k, {"key": k, "checked_at": now(), "state": "read", "roots": []})
                have = {x["address"] for x in r["roots"]}
                r["roots"] += [{"address": a, "name": p["name"], "query": "GitHub"} for a in lst if a not in have]
    save("github_dex_roots.json" if dex else "github_roots.json", out)
    print("files", n_files, "chains", len(out), "roots", sum(len(r["roots"]) for r in out.values()))


if __name__ == "__main__":
    main()
