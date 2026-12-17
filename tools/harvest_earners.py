#!/usr/bin/env python3
"""scout が見つけた稼ぎ手を notes/earners に書き、main に commit・push する（qd-sync が 15 分ごとに実行。LLM を使わない）。

なぜ（12-16 14:10、オーナー指示「利益が取れる方法があればすぐに真似をする」）：
  これまでは DeepSeek の作り手（agents_ds/builder.py の harvest_scouts）の中で書いていた。作り手が止まると（API キーが無い・Fable に交代）
  稼ぎ手のノートも止まる（12-16 01:07 以降 13 時間、新しいノート 0）。機械的な処理なので作り手から切り離す。
  各 scout の earners をすべて書く（以前は 1 単位 10 件まで）。
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
MAX_PER_RUN = 400


def jst():
    return time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(time.time() + 9 * 3600))


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def board():
    b = {}
    for f in ("scoreboard_ds.json", "scoreboard.json"):
        try:
            b.update(json.loads((ROOT / "runner" / f).read_text()).get("board", {}))
        except Exception:  # noqa: BLE001
            continue
    return b


def body(unit, chain, addr, e):
    return (f"# {chain} {addr}（scout: {unit}、{jst()} 更新）\n\n"
            f"- 手口：{e.get('method','')}（呼び出し先 {e.get('contract','')}）\n"
            f"- 直近24時間：{e.get('count_24h','?')} 回、推定利益 {e.get('est_profit_usd_24h','?')} ドル、平均ガス代 {e.get('gas_usd_avg','?')} ドル\n"
            f"- 速さ勝負：{e.get('speed_race','unknown')}\n"
            f"- 証拠の取引：{', '.join(map(str, (e.get('evidence_tx') or [])[:5]))}\n"
            f"- 出典：scout 単位 {unit} の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）\n")


def harvest(write=True):
    ed = ROOT / "notes" / "earners"
    ed.mkdir(parents=True, exist_ok=True)
    n = 0
    done = set()
    for unit, v in sorted(board().items()):
        if not unit.startswith(("ds_scout_", "u_scout_")) or not isinstance(v, dict):
            continue
        for e in (v.get("latest") or {}).get("earners", []):
            if n >= MAX_PER_RUN:
                break
            addr = str(e.get("address", "")).lower()
            chain = re.sub(r"[^a-z0-9-]", "", str(e.get("chain", "")).lower())
            if not re.fullmatch(r"0x[0-9a-f]{40}", addr) or not chain:
                continue
            f = ed / f"{chain}-{addr[:10]}.md"
            if f in done:
                continue        # 12-18 07:15：同じ相手を複数の scout が出すと、1 回の中で上書きし合い、時刻だけ変わったコミットが 15 分ごとに出ていた
            done.add(f)
            new = body(unit, chain, addr, e)
            old = f.read_text() if f.exists() else ""
            same = re.sub(r"、[0-9: -]+JST 更新", "", old) == re.sub(r"、[0-9: -]+JST 更新", "", new)
            if (not f.exists() or "scout:" in old[:200]) and not same:
                if write:
                    f.write_text(new)
                n += 1
    return n


if __name__ == "__main__":
    n = harvest()
    if n:
        git("add", "notes/earners")
        git("-c", "user.name=quantdesk harvest", "-c", "user.email=harvest@quantdesk.local", "commit", "-qm",
            f"earn/harvest: scout の結果から稼いでいる主体 {n} 件を notes/earners に記録")
        r = git("push", "-q", "origin", "HEAD:main")
        if r.returncode:
            git("pull", "-q", "--rebase", "origin", "main")
            git("push", "-q", "origin", "HEAD:main")
    print(f"{jst()} harvest {n}")
