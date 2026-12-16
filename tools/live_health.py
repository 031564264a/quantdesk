#!/usr/bin/env python3
"""本番 bot の健康診断（読むだけ）。12-17 01:25 オーナー指示「今後このようなことは起きないように」。

起きたこと：本番の liq_flash_l2 が借り手を Base 2 人・Arbitrum 1 人・Polygon 0 人しか見ておらず（試し打ちは数万人）、
送る係は古いコードのまま Moonwell の依頼を見送っていた。どちらも数字には出ていたのに、誰も気づかなかった。
→ 15 分ごとに本番と試し打ちの数字を比べ、おかしいものを wiki の status/live_health.json と STATUS の先頭に出す。

調べること（チェーンごと）：
  - blind     … 本番の見張りが試し打ちの 1 割未満（試し打ちが 20 人以上見張っているとき）
  - no_seed   … 本番が試し打ちの見張りを読み込めていない（seeded_from_dryrun が無い）
  - stale     … stats が 30 分以上更新されていない
  - outdated  … 契約が古い版（contract_outdated）
  - exec_skip … 送る係が依頼を「entry でない」「契約が無い」で見送っている
"""
import json
import sys
import time
from pathlib import Path

R = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/quantdesk")
LIVE = R / "live" / "bots"
OUT = R / "wiki" / "status" / "live_health.json"


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return {}


def per_chain(d):
    return {k: v for k, v in d.items() if isinstance(v, dict) and ("watching" in v or "candidates" in v)} if d else {}


def check(now=None):
    now = now or time.time()
    probs = []
    for bot in sorted(p for p in LIVE.iterdir() if p.is_dir()):
        send, dry = load(bot / "stats_send.json"), load(bot / "stats_dryrun.json")
        if not send:
            continue
        upd = float(send.get("updated") or 0)
        if upd and now - upd > 1800:
            probs.append({"bot": bot.name, "kind": "stale", "detail": f"{int((now - upd) / 60)} 分更新なし"})
        if send.get("contract_outdated"):
            probs.append({"bot": bot.name, "kind": "outdated", "detail": "契約が古い版"})
        sc, dc = per_chain(send), per_chain(dry)
        for ch, v in sc.items():
            w, dw = v.get("watching") or 0, (dc.get(ch) or {}).get("watching") or 0
            if dw >= 20 and w < dw * 0.1:
                probs.append({"bot": bot.name, "chain": ch, "kind": "blind",
                              "detail": f"本番の見張り {w} 人 / 試し打ち {dw} 人"})
            if bot.name == "liq_flash_l2" and dw and "seeded_from_dryrun" not in v:
                probs.append({"bot": bot.name, "chain": ch, "kind": "no_seed", "detail": "試し打ちの見張りを読み込めていない"})
    ex = load(R / "wiki" / "status" / "ai_live_exec.json")
    for k, why in (ex.get("skipped") or {}).items():
        if "entry でない" in why or "契約が無い" in why:
            probs.append({"bot": "ai_live", "chain": k, "kind": "exec_skip", "detail": why})
    return probs


def main():
    probs = check()
    rep = {"updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(time.time() + 9 * 3600)),
           "ok": not probs, "problems": probs}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
