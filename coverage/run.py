"""coverage の 1 巡（要件 10：続けて回せる形）。段ごとに別のプロセスで動かし、1 つが失敗しても次へ進む。

  python coverage/run.py            … 全部（発見 → 接続 → つながらなかった分の再試行 → 清算 → 裁定 → 取引所 → 報告）
  python coverage/run.py shadow     … 影の取引だけもう 1 回（池が 2 つ以上の組があったチェーンの裁定＋取引所）＋報告
  python coverage/run.py report     … 報告だけ作り直す

どの段も「古い順（まだ見ていないものが先）」に、時間の上限まで進み、続きは次の回で見る。結果は data/coverage/ に上書きではなく足していく
（chains.json・protocols.json は毎回作り直し、前回に無かったものを new_found.jsonl に残す）。
実資金・鍵・中継・本番 bot には触らない（このディレクトリのコードは署名も送信もしない。tests/test_coverage.py が機械で確かめる）。
"""
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FULL = [("discover.py", ["600"], 1500), ("probe.py", ["all", "1500"], 2400), ("probe.py", ["retry", "1200"], 1800),
        ("liq_scan.py", ["all", "1800"], 2700), ("arb_scan.py", ["all", "1500"], 2400), ("cex_scan.py", [], 600), ("report.py", [], 600)]
SHADOW = [("arb_scan.py", ["pairs", "900"], 1500), ("cex_scan.py", [], 600), ("report.py", [], 600)]


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "full"
    steps = {"full": FULL, "shadow": SHADOW, "report": [("report.py", [], 600)]}[mode]
    for script, args, limit in steps:
        t = time.time()
        try:
            r = subprocess.run([sys.executable, str(HERE / script), *args], cwd=HERE, timeout=limit)
            print(f"[run] {script} {' '.join(args)} → exit {r.returncode} {round(time.time() - t)}s", flush=True)
        except subprocess.TimeoutExpired:
            print(f"[run] {script} → {limit} 秒で打ち切り（続きは次の回）", flush=True)


if __name__ == "__main__":
    main()
