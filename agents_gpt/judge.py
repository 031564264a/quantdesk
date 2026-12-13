#!/usr/bin/env python3
"""ChatGPT 判定役（paper_judge/openai）：毎時の成績判定を1回行い、notes/judge/ に書く。

役割分担（オーナー決定 2026-12-14 07:42）：
  - 作る側 = DeepSeek（agents_ds/builder.py）
  - 毎時の判定 = ChatGPT（このプログラム）。Claude のトークンを節約するため。
  - 本番に出すかの最終判断・コードの修正・市場の追加 = Opus（改善ループ）。ここでの promote は「Opus に確かめてもらう候補」にすぎない。
作った本人に採点させない：作り手（DeepSeek）とモデルが違うので quantdesk.agentdesk.gates.check_judge を満たす。
安全：
  - 書くのは notes/judge/ と、demote と判定した ds_* 単位の bots/ds_*/DISABLED だけ。コードは書かない。
  - 鍵は環境変数 OPENAI_API_KEY（run_judge.sh が Secrets Manager から読む）。表示・記録しない。
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / "wiki" / "status"
API = "https://api.openai.com/v1/chat/completions"
MODEL = os.environ.get("OPENAI_MODEL", "gpt-5.4-mini")
LOG = ROOT / "agents_gpt" / "judge_log.jsonl"
DS_NAME = re.compile(r"^ds_[a-z0-9_]+$")


def jst(fmt="%Y-%m-%d %H:%M JST"):
    return time.strftime(fmt, time.gmtime(time.time() + 9 * 3600))


def read(p, n):
    p = Path(p)
    return p.read_text()[-n:] if p.exists() else ""


def head(p, n):
    p = Path(p)
    return p.read_text()[:n] if p.exists() else ""


def compact_stats():
    """各 bot の stats.json を短くまとめる（長い文字列・入れ子は切る）。"""
    out = []
    for f in sorted(STATUS.glob("*.stats.json")):
        try:
            s = json.dumps(json.loads(f.read_text()), ensure_ascii=False)
        except Exception:  # noqa: BLE001
            continue
        out.append(f"## {f.name}\n{s[:1500]}")
    return "\n".join(out)


def context():
    ds_units = sorted(d.name for d in (ROOT / "bots").glob("ds_*") if d.is_dir() and not (d / "DISABLED").exists())
    manifests = "\n\n".join(f"## {u}\n{head(ROOT / 'bots' / u / 'manifest.yaml', 1500)}" for u in ds_units[-8:])
    ds_notes = sorted((ROOT / "notes" / "ds").glob("*.md"), key=lambda f: f.stat().st_mtime)[-4:]
    parts = [
        "# ルール（CLAUDE.md）\n" + head(ROOT / "CLAUDE.md", 4500),
        "# 方針（agents/objective.md の末尾）\n" + read(ROOT / "agents" / "objective.md", 3500),
        "# 前回の判定（notes/judge/latest.md）\n" + head(ROOT / "notes" / "judge" / "latest.md", 6000),
        "# runner の成績表（既存の単位）\n" + read(STATUS / "runner.scoreboard.json", 9000),
        "# DeepSeek の単位の成績表\n" + read(STATUS / "runner_ds.scoreboard.json", 5000),
        "# DeepSeek が作ろうとしたもの（直近）\n" + read(STATUS / "deepseek_builder.tail.jsonl", 3000),
        "# 各 bot の stats.json（要約）\n" + compact_stats()[:12000],
        "# サービスとメモリ\n" + head(STATUS / "services.txt", 1500),
        "# 稼働中の DeepSeek の単位の manifest\n" + manifests,
        "# DeepSeek のノート（直近）\n" + "\n\n".join(f"## {f.name}\n{f.read_text()[:1500]}" for f in ds_notes),
    ]
    return "\n\n".join(parts)


SYSTEM = """あなたは quantdesk の「判定役」（ChatGPT、paper_judge/openai）です。毎時、paper（実資金なし）の bot の成績を判定します。日本語で、時刻は日本時間で書きます。
役割：作る側は DeepSeek（bots/ds_*）。本番に出すかの最終判断と、コードの修正は Opus です。あなたは判定と、DeepSeek への直し方の指示を書きます。コードは書きません。
判定のしかた：
A. DeepSeek の新しい・変わった単位ごとに：まねた相手の根拠（notes/earners/）があるか、推定が実際の値（Quoter・資産ごとのボーナス・ガス価格）か、ルール違反（送信・鍵・割り込み）が無いかを見る。
B. 全単位（ds_* と既存の bot）を promote / fix / wait / demote に分ける。前回の判定と比べ、数字を「前→今」で書く。数字が無いものは推測で埋めず「データなし」と書く。
   - promote は「推定純益がプラスの機会が別々の日に5回以上・先を越されたのが半分未満・実際の値で確認済み」のときだけ。promote は Opus が確かめる候補にすぎない。
   - model_only（計算モデル上だけ）の機会や、試算を入れる前の古い合計は、成績として数えない。
   - demote は「機会0のまま errors が増え続ける」「24時間以上動いて判断材料が増えない」など、理由を数字で言えるときだけ。
C. fix の単位には、直し方を番号付きで具体的に書く（DeepSeek が次の回で直す）。
D. オーナーの判断が要るもの（お金・鍵・サーバー増強・既存 bot の停止）は「オーナー向け」に分けて書く。
出力は JSON だけ：
{"markdown":"判定の本文（# 判定 <日時>（ChatGPT・判定役） で始める。前回の判定と同じ見出しの形）",
 "demote_ds":["止める ds_ 単位の名前（ds_ で始まるものだけ。理由は markdown に）"],
 "promote_candidates":["Opus に確かめてほしい単位名"],
 "owner_summary":"オーナー向けの3〜5行の要約"}"""


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def log(rec):
    with open(LOG, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        print("OPENAI_API_KEY がない（Secrets Manager の quantdesk/rpc に OPENAI_API_KEY を入れると動く）")
        return
    git("pull", "-q", "--rebase", "origin", "main")
    body = {"model": MODEL, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": context() + f"\n\n# この回\n{jst()} の判定。"}]}
    r = requests.post(API, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=600)
    if r.status_code != 200:
        log({"at": jst(), "error": f"HTTP {r.status_code}", "body": r.text[:300]})
        return
    j = r.json()
    usage = j.get("usage", {})
    try:
        out = json.loads(j["choices"][0]["message"]["content"])
        md = str(out["markdown"]).strip()
    except Exception as e:  # noqa: BLE001
        log({"at": jst(), "error": f"JSON でない: {e}", "usage": usage})
        return
    stopped = []
    for name in out.get("demote_ds") or []:
        name = str(name).strip()
        d = ROOT / "bots" / name
        if DS_NAME.match(name) and d.is_dir() and not (d / "DISABLED").exists():
            (d / "DISABLED").write_text(f"{jst()} ChatGPT 判定役が demote。理由は notes/judge/latest.md\n")
            stopped.append(name)
    md += f"\n\n---\n判定役：ChatGPT（{MODEL}）。promote は Opus が確かめる候補：{', '.join(out.get('promote_candidates') or []) or 'なし'}。"
    md += f"\nこの回で止めた ds_ 単位：{', '.join(stopped) or 'なし'}。\n"
    jd = ROOT / "notes" / "judge"
    jd.mkdir(parents=True, exist_ok=True)
    (jd / f"{jst('%Y-%m-%d-%H%M')}.md").write_text(md)
    (jd / "latest.md").write_text(md)
    (ROOT / "agents_gpt" / "owner_summary.md").write_text(f"# {jst()}\n{out.get('owner_summary', '')}\n")
    git("add", "notes/judge", "agents_gpt/owner_summary.md", *[f"bots/{n}/DISABLED" for n in stopped])
    git("-c", "user.name=ChatGPT judge", "-c", "user.email=chatgpt@quantdesk.local", "commit", "-qm",
        f"judge/chatgpt: {jst()} の判定（demote {len(stopped)}、promote 候補 {len(out.get('promote_candidates') or [])}）")
    p = git("push", "-q", "origin", "HEAD:main")
    log({"at": jst(), "result": "ok", "stopped": stopped, "promote": out.get("promote_candidates"),
         "usage": usage, "push": p.returncode})


if __name__ == "__main__":
    main()
