"""u_gas_monitor（runner の単位）：中継が知っている全チェーンのガス価格を記録する。

清算・裁定の推定純益は「ガス代」で決まるので、チェーンごとの実測を残して他の bot の見積もりに使う
（結果は runner の成績表 → wiki status/runner.scoreboard.json の latest.gwei に出る）。自己完結。
"""
import json
from pathlib import Path

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAINS = ["ethereum", "arbitrum", "base", "optimism", "polygon", "avalanche", "bsc", "gnosis", "scroll", "zksync",
          "sonic", "celo", "linea", "mantle", "metis", "soneium", "plasma", "ink", "fantom"]


def chains():
    """固定の一覧に、config/chains.json（確かめ済みのチェーン）を足す。"""
    p = Path(__file__).resolve().parents[2] / "config" / "chains.json"
    extra = [c["net"] for c in json.loads(p.read_text())] if p.exists() else []
    return list(dict.fromkeys(CHAINS + extra))


def step(state):
    gwei, errors = {}, 0
    for c in chains():
        try:
            j = requests.post(f"{RELAY}/paper/{c}", json={"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice",
                                                          "params": []}, timeout=20).json()
            gwei[c] = round(int(j["result"], 16) / 1e9, 4)
        except Exception:  # noqa: BLE001
            errors += 1
    hist = state.setdefault("hist", {})
    for c, g in gwei.items():
        hist[c] = (hist.get(c, []) + [g])[-96:]
    return {"errors": errors, "chains_ok": len(gwei), "gwei": gwei,
            "gwei_median_24h": {c: sorted(v)[len(v) // 2] for c, v in hist.items() if v}}
