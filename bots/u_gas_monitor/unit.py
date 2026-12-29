"""u_gas_monitor（runner の単位）：中継が知っている全チェーンのガス価格を記録する。

清算・裁定の推定純益は「ガス代」で決まるので、チェーンごとの実測を残して他の bot の見積もりに使う
（結果は runner の成績表 → wiki status/runner.scoreboard.json の latest.gwei に出る）。自己完結。
"""
import json
import statistics
import time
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
    try:
        names, config_error = chains(), None
    except Exception as e:  # noqa: BLE001  12-27：設定の不備で固定の一覧の測定まで止めない
        names, config_error, errors = list(CHAINS), str(e)[:160], 1
    for c in names:
        try:
            j = requests.post(f"{RELAY}/paper/{c}", json={"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice",
                                                          "params": []}, timeout=20).json()
            gwei[c] = int(j["result"], 16) / 1e9
        except Exception:  # noqa: BLE001
            errors += 1
    # 12-27：観測は時刻つきで持ち、24 時間より古いものは捨てる（時刻の無い前の版の値も捨てる）。丸めは出力だけ
    now = int(time.time())
    hist = state.setdefault("hist", {})
    for c, g in gwei.items():
        hist.setdefault(c, []).append([now, g])
    for c in list(hist):
        hist[c] = [x for x in hist[c] if isinstance(x, list) and now - x[0] <= 86400][-200:]
        if not hist[c]:
            del hist[c]
    out = {"errors": errors, "chains_ok": len(gwei), "gwei": {c: round(g, 4) for c, g in gwei.items()},
           "gwei_median_24h": {c: round(statistics.median(x[1] for x in v), 4) for c, v in hist.items()},
           "gwei_samples_24h": {c: len(v) for c, v in hist.items()}, "gwei_last_at": {c: v[-1][0] for c, v in hist.items()}}
    if config_error:
        out["config_error"] = config_error
    return out
