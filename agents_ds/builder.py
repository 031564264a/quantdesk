#!/usr/bin/env python3
"""DeepSeek 作り手（earner）：1回の実行で、稼いでいる主体の手口をまねる paper の単位を1つ作る（または自分の単位を1つ直す）。

役割分担（オーナー決定 2026-12-14）：作る側 = DeepSeek（このプログラム）、本番に出すかを決める側 = Opus（改善ループ）。
原則（CLAUDE.md・agents/objective.md）：
  - 0→1 をしない。手法を発明しない。notes/earners/ に記録された「実際に稼いでいる主体」の手口だけをまねる。
  - bot は自己完結。共通ライブラリを持たない。知見は文章で notes/ に書く。
  - 良くなったかは数字で決める。変更の前後を必ず測る（manifest の expectation と測り方を書く）。
安全：
  - 書けるのは bots/ds_<名前>/ の unit.py・manifest.yaml・README.md と notes/ds/ だけ。
  - 生成コードは静的検査（使ってよい import の一覧、送信・鍵・OS 操作・外部 URL の禁止）を通す。
  - 試運転は権限の無い利用者 qdbot で、時間制限付きで行う（AWS の認証情報には届かない）。
  - 通ったものだけ main に commit・push する。作者は「earn/deepseek」。
"""
import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.deepseek.com/chat/completions"
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")  # DeepSeek V4.1 Flash
ALLOWED_IMPORTS = {"json", "time", "math", "re", "decimal", "collections", "itertools", "functools", "statistics",
                   "hashlib", "typing", "dataclasses", "requests", "eth_abi", "Crypto", "Crypto.Hash", "datetime"}
ALLOWED_URL = re.compile(r"^https?://(127\.0\.0\.1:8545|api\.morpho\.org|api\.llama\.fi|coins\.llama\.fi|yields\.llama\.fi|"
                         r"api\.geckoterminal\.com|api\.dexscreener\.com)(/|$)")
BANNED = [r"\bopen\s*\(", r"\beval\s*\(", r"\bexec\s*\(", r"__import__", r"\bsubprocess\b", r"\bos\.", r"\bsocket\b",
          r"169\.254", r"secretsmanager", r"\bkms\b", r"sendRawTransaction", r"eth_sendTransaction", r"eth_sign",
          r"personal_", r"(?i)private[_ ]?key", r"(?i)mnemonic", r"/etc/", r"\.\./", r"/live/", r"boto", r"getattr\s*\("]
LOG = ROOT / "agents_ds" / "builder_log.jsonl"


def jst():
    return time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(time.time() + 9 * 3600))


def read(p, n):
    p = ROOT / p
    return p.read_text()[-n:] if p.exists() else ""


def context():
    earners = sorted((ROOT / "notes" / "earners").glob("*.md"), key=lambda f: f.stat().st_mtime)[-12:]
    ds_units = sorted(d.name for d in (ROOT / "bots").glob("ds_*") if d.is_dir())
    board = read("runner/scoreboard_ds.json", 6000)
    judge = read("notes/judge/latest.md", 4000)
    parts = [
        "# ルール（CLAUDE.md より）\n" + read("CLAUDE.md", 3500),
        "# 方針（agents/objective.md の末尾）\n" + read("agents/objective.md", 5000),
        "# 単位の書き方（runner/README.md）\n" + read("runner/README.md", 2500),
        "# 見本の単位（bots/u_gas_monitor/unit.py）\n" + read("bots/u_gas_monitor/unit.py", 2500),
        "# 稼いでいる主体の記録（notes/earners/、新しい順に最大12件）\n" +
        "\n\n".join(f"## {f.name}\n{f.read_text()[:1800]}" for f in reversed(earners)),
        "# 既存の DeepSeek の単位\n" + ", ".join(ds_units) + "\n## 成績表\n" + board,
        "# Opus（判定役）の最新の判定\n" + judge,
    ]
    return "\n\n".join(parts)


SYSTEM = """あなたは quantdesk の「作り手」（DeepSeek）です。paper（実資金なし）の bot の単位を1つ作るか、自分の単位（ds_*）を1つ直します。
守ること：
1. 0→1 をしない。自分で手法を発明しない。必ず notes/earners/ に記録された「実際に稼いでいる主体」の手口をまねる。根拠のファイル名と、相手のアドレス・呼んでいる関数を earner_evidence に書く。根拠が無ければ kind を "skip" にする。
2. bot は自己完結。他の bot や quantdesk を import しない。使える import は json, time, math, re, decimal, collections, itertools, functools, statistics, hashlib, typing, dataclasses, datetime, requests, eth_abi, Crypto.Hash だけ。
3. チェーンは中継 http://127.0.0.1:8545/<paper|research>/<chain> だけで読む（リクエストに X-QD-Caller ヘッダで単位名を名乗る）。取引の送信・署名・鍵・ファイル操作・OS 操作は一切しない。外部 API は api.morpho.org・*.llama.fi・api.geckoterminal.com・api.dexscreener.com だけ。
4. 単位の形：INTERVAL_SEC（300以上）、ENABLED = True、def step(state: dict) -> dict。成績は opportunities（機会の回数）、est_net_usd（ガス代・手数料を引いた推定純益の合計）、positive（推定純益がプラスの回数）、errors を返す。推定は実際の値（Quoter の見積もり、資産ごとのボーナス、ガス価格）で出す。step は60秒以内に終わること。
5. 良くなったかは数字で決める。manifest.yaml の expectation に、期待値・良い印・悪い印・待っている出来事と、変更前後で比べる指標を書く。
6. 速さ勝負（数秒を争う）の手口、他人の取引への割り込み、脆弱性の悪用、オラクル操作は作らない。本番の上限は全体10ドル・1回0.50ドル（L2、Ethereum 本体は対象外）。
出力は JSON だけ：
{"kind":"new_unit|fix_unit|skip","name":"ds_英小文字と_","why":"日本語2文","earner_evidence":"根拠のノート名・アドレス・関数",
 "files":{"unit.py":"...","manifest.yaml":"..."},"note":"notes に残す markdown（仮説・測定方法・結論の見込み・前後で比べる指標）"}"""


def check_code(src):
    errs = []
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [f"構文エラー: {e}"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in {x.split(".")[0] for x in ALLOWED_IMPORTS}:
                    errs.append(f"使えない import: {a.name}")
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] not in {x.split(".")[0] for x in ALLOWED_IMPORTS}:
            errs.append(f"使えない import: {node.module}")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("http"):
            if not ALLOWED_URL.match(node.value):
                errs.append(f"許可されていない URL: {node.value[:60]}")
    for pat in BANNED:
        if re.search(pat, src):
            errs.append(f"禁止された書き方: {pat}")
    if "def step" not in src or "INTERVAL_SEC" not in src:
        errs.append("step か INTERVAL_SEC がない")
    return errs


def dry_run(unit_dir):
    code = ("import importlib.util,json,sys;s=importlib.util.spec_from_file_location('u',sys.argv[1]);"
            "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);r=m.step({});"
            "assert isinstance(r,dict);print(json.dumps(r)[:500])")
    try:
        p = subprocess.run(["sudo", "-n", "-u", "qdbot", "/home/ubuntu/qd/bin/python", "-c", code, str(unit_dir / "unit.py")],
                           capture_output=True, text=True, timeout=120)
        return p.returncode == 0, (p.stdout or p.stderr)[-600:]
    except subprocess.TimeoutExpired:
        return False, "時間切れ（120秒）"


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def log(rec):
    with open(LOG, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        print("DEEPSEEK_API_KEY がない")
        return
    git("pull", "-q", "--rebase", "origin", "main")
    body = {"model": MODEL, "temperature": 0.3, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": context()}]}
    r = requests.post(API, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=600)
    if r.status_code != 200:
        log({"at": jst(), "error": f"HTTP {r.status_code}", "body": r.text[:300]})
        return
    j = r.json()
    usage = j.get("usage", {})
    try:
        out = json.loads(j["choices"][0]["message"]["content"])
    except Exception as e:  # noqa: BLE001
        log({"at": jst(), "error": f"JSON でない: {e}", "usage": usage})
        return
    rec = {"at": jst(), "kind": out.get("kind"), "name": out.get("name"), "why": out.get("why"),
           "evidence": out.get("earner_evidence"), "usage": usage}
    if out.get("kind") not in ("new_unit", "fix_unit"):
        log({**rec, "result": "skip"})
        return
    name = out.get("name", "")
    files = out.get("files") or {}
    if not re.fullmatch(r"ds_[a-z0-9_]{3,40}", name) or set(files) - {"unit.py", "manifest.yaml", "README.md"} \
            or "unit.py" not in files or any(len(v) > 40000 for v in files.values()):
        log({**rec, "result": "rejected", "reason": "名前かファイルが決まりに合わない"})
        return
    if out["kind"] == "new_unit" and (ROOT / "bots" / name).exists():
        log({**rec, "result": "rejected", "reason": "同じ名前の単位がある"})
        return
    if not out.get("earner_evidence"):
        log({**rec, "result": "rejected", "reason": "稼いでいる主体の根拠がない（0→1 禁止）"})
        return
    errs = check_code(files["unit.py"])
    if errs:
        log({**rec, "result": "rejected", "reason": errs[:6]})
        return
    d = ROOT / "bots" / name
    d.mkdir(parents=True, exist_ok=True)
    before = {f: (d / f).read_text() for f in files if (d / f).exists()}
    for f, txt in files.items():
        (d / f).write_text(txt)
    ok, msg = dry_run(d)
    if not ok:
        for f in files:
            if f in before:
                (d / f).write_text(before[f])
            else:
                (d / f).unlink(missing_ok=True)
        if not any(d.iterdir()):
            d.rmdir()
        log({**rec, "result": "dry_run_failed", "detail": msg})
        return
    nd = ROOT / "notes" / "ds"
    nd.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d-%H%M", time.gmtime(time.time() + 9 * 3600))
    (nd / f"{stamp}-{name}.md").write_text(
        f"# {name}（DeepSeek 作り手、{jst()}、{out['kind']}）\n\n## なぜ\n{out.get('why','')}\n\n## まねる相手（根拠）\n"
        f"{out.get('earner_evidence','')}\n\n## 試運転の結果\n```\n{msg}\n```\n\n{out.get('note','')}\n")
    git("add", f"bots/{name}", "notes/ds")
    c = git("-c", "user.name=DeepSeek earner", "-c", "user.email=deepseek@quantdesk.local", "commit", "-qm",
            f"earn/deepseek: {out['kind']} {name} — {out.get('why','')[:80]}")
    p = git("push", "-q", "origin", "HEAD:main")
    if p.returncode != 0:
        git("pull", "-q", "--rebase", "origin", "main")
        p = git("push", "-q", "origin", "HEAD:main")
    log({**rec, "result": "pushed" if p.returncode == 0 else "push_failed", "dry_run": msg[:300],
         "commit": c.returncode == 0})


if __name__ == "__main__":
    main()
