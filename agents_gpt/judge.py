#!/usr/bin/env python3
"""ChatGPT 判定役（paper_judge/openai）：毎時の成績判定を1回行い、notes/judge/ に書く。

呼び方は2つ（Codex を優先）：
  1. Codex CLI（オーナーの ChatGPT Plus でログイン、2026-12-14 オーナー決定）。権限の無い利用者 qdbot で
     `codex exec --sandbox read-only --ephemeral` を空のフォルダで動かす。材料は標準入力で渡すので、Codex はファイルを読まない・書かない。
     ログイン情報は /var/lib/qd-codex（qdbot だけが読める）。AI はここを読まない。
  2. OpenAI API（環境変数 OPENAI_API_KEY がある時だけ）。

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
CODEX_HOME = "/var/lib/qd-codex"
CODEX_WORK = CODEX_HOME + "/work"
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


def wiki_digest():
    """wiki（notes/）の要点（15:40 追加：作り手が wiki のごく一部しか読んでいなかった）。
    あいかわさんの原則、問題の台帳、止めた単位とその理由（＝取れなかった記録）、ノートの目次。"""
    parts = []
    aik = ROOT / "notes" / "sources" / "aikawa-hibiki.md"
    if aik.exists():
        t = aik.read_text()
        parts.append("## あいかわさんの知見（要約）\n" + t[t.find("## 12/05"):][:2500])
    pr = ROOT / "notes" / "problems.md"
    if pr.exists():
        parts.append("## 問題の台帳（notes/problems.md）\n" + pr.read_text()[-3000:])
    stopped = []
    for d in sorted((ROOT / "bots").iterdir()):
        f = d / "DISABLED"
        if d.is_dir() and f.exists():
            stopped.append(f"- {d.name}：{f.read_text().strip()[:120]}")
    parts.append("## 止めた単位と理由（取れなかった記録。同じ手口を作り直さない）\n" + "\n".join(stopped[-40:]))
    idx = []
    for f in sorted((ROOT / "notes").glob("*.md"), key=lambda x: x.stat().st_mtime)[-40:]:
        first = f.read_text().splitlines()[0][:100] if f.stat().st_size else ""
        idx.append(f"- {f.name}：{first.lstrip('# ')}")
    parts.append("## wiki の目次（新しい40件）\n" + "\n".join(idx))
    return "\n\n".join(parts)


def context():
    ds_units = sorted(d.name for d in (ROOT / "bots").glob("ds_*") if d.is_dir() and not (d / "DISABLED").exists())
    manifests = "\n\n".join(f"## {u}\n{head(ROOT / 'bots' / u / 'manifest.yaml', 1500)}" for u in ds_units[-8:])
    ds_notes = sorted((ROOT / "notes" / "ds").glob("*.md"), key=lambda f: f.stat().st_mtime)[-4:]
    parts = [
        # 12-31：前は CLAUDE.md の先頭 4,500 字だけで、「やらないこと」と「手法の原則」が入っていなかった。3 つの役が同じ 1 枚を全文読む
        "# いま有効な決まり（agents/rules.md。全文）\n" + (ROOT / "agents" / "rules.md").read_text(encoding="utf-8"),
        "# wiki の要点（あいかわ原則・問題の台帳・取れなかった記録・目次）\n" + wiki_digest(),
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
役割：作る側は DeepSeek（bots/ds_*）と Codex（bots/cx_*）。**cx_ で始まる単位はあなた（Codex）が作ったものなので判定しない**（Opus が判定する）。本番に出すかの最終判断と、コードの修正は Opus です。あなたは判定と、DeepSeek への直し方の指示を書きます。コードは書きません。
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


def codex_bin():
    """qdbot の PATH に頼らず、codex の場所を探して絶対パスで呼ぶ。"""
    import shutil
    for c in [shutil.which("codex"), "/usr/local/bin/codex", "/usr/bin/codex"]:
        if c and Path(c).exists():
            return c
    return "codex"


def as_qdbot(*cmd, **kw):
    return subprocess.run(["sudo", "-n", "-u", "qdbot", "env", f"CODEX_HOME={CODEX_HOME}", "HOME=" + CODEX_HOME, *cmd],
                          capture_output=True, text=True, **kw)


def codex_ready():
    try:
        return as_qdbot(codex_bin(), "login", "status", timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def parse_json(text):
    """最後のメッセージから JSON を取り出す（前後に文や ``` が付いていても読む）。"""
    text = text.strip()
    try:
        return json.loads(text)
    except ValueError:
        a, b = text.find("{"), text.rfind("}")
        return json.loads(text[a:b + 1])


def ask_codex(prompt):
    """12-16 19:30 オーナー指示「Astra に作らせて」：CODEX_MODEL（カンマ区切り）を前から試す。
    モデル名が通らなければ次へ、全部だめなら Codex の既定のモデル。作り手（agents_cx/run_builder.sh）だけが指定する。判定役は既定のまま。"""
    models = [m.strip() for m in os.environ.get("CODEX_MODEL", "").split(",") if m.strip()] + [""]
    last = ""
    for m in models:
        args = ["exec", "--sandbox", "read-only", "--ephemeral", "--skip-git-repo-check"] + (["-m", m] if m else [])
        p = as_qdbot(codex_bin(), *args, "-C", CODEX_WORK, "-", input=prompt, timeout=900)
        if p.returncode == 0:
            return p.stdout, {"backend": "codex", "model": m or "default"}
        last = (p.stderr or "")[-300:]
        if m and re.search(r"model|not found|not supported|unknown|does not exist|access", last, re.I) and "usage limit" not in last:
            continue
        break
    raise RuntimeError(f"codex exit {p.returncode}: {last}")


def ask_api(prompt, key):
    body = {"model": MODEL, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    r = requests.post(API, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=600)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    j = r.json()
    return j["choices"][0]["message"]["content"], {"backend": "api", **j.get("usage", {})}


def main():
    key = os.environ.get("OPENAI_API_KEY", "")
    use_codex = codex_ready()
    if not use_codex and not key:
        print("Codex のログインも OPENAI_API_KEY もない（オーナーが qdbot で codex login --device-auth をすると動く）")
        return
    git("pull", "-q", "--rebase", "origin", "main")
    ctx = context() + f"\n\n# この回\n{jst()} の判定。"
    try:
        if use_codex:
            text, usage = ask_codex(SYSTEM + "\n\nファイルは読まず、コマンドも実行せず、下の材料だけで判定して、JSON だけを返してください。\n\n" + ctx)
        else:
            text, usage = ask_api(ctx, key)
        out = parse_json(text)
        md = str(out["markdown"]).strip()
    except Exception as e:  # noqa: BLE001
        log({"at": jst(), "error": f"{type(e).__name__}: {str(e)[:300]}", "backend": "codex" if use_codex else "api"})
        return
    stopped = []
    for name in out.get("demote_ds") or []:
        name = str(name).strip()
        d = ROOT / "bots" / name
        if DS_NAME.match(name) and d.is_dir() and not (d / "DISABLED").exists():
            (d / "DISABLED").write_text(f"{jst()} ChatGPT 判定役が demote。理由は notes/judge/latest.md\n")
            stopped.append(name)
    md += f"\n\n---\n判定役：ChatGPT（{'Codex CLI・ChatGPT Plus' if use_codex else MODEL}）。promote は Opus が確かめる候補：{', '.join(out.get('promote_candidates') or []) or 'なし'}。"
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
