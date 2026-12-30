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
  - 通ったものだけ main に commit・push する。作者は「earn/{LLM_NAME}」。
"""
import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
# 12-15 06:25 オーナー指示「無料で LLM を増やしたい」：OpenAI 互換の別の提供元（Gemini・Groq・OpenRouter の無料枠）でも
# 同じ作り手を動かせるように、送り先・モデル・鍵・出力上限を環境変数で差し替えられるようにした（agents_free/run_builder.sh が設定）。
API = os.environ.get("DS_API_URL", "https://api.deepseek.com/chat/completions")
MODEL = os.environ.get("DS_MODEL") or os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")  # 既定は DeepSeek V4.1 Flash
LLM_NAME = os.environ.get("DS_LLM_NAME", "deepseek")
MAX_TOKENS = int(os.environ.get("DS_MAX_TOKENS", "48000"))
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


def follow_data():
    try:
        b = json.loads((ROOT / "runner" / "scoreboard.json").read_text())["board"]
        ds = (b.get("u_earner_follow", {}).get("latest") or {}).get("dataset", {})
        ds = {k: v for k, v in ds.items() if v.get("edge") != "no_edge"}   # P22：稼いでいない相手はまねる材料に出さない
        return json.dumps(ds, ensure_ascii=False)[:5000]
    except Exception:  # noqa: BLE001
        return "なし"


BAD_VERDICTS = {"one_sided", "no_profit", "own_funds", "dust"}
OK_VERDICTS = {"plausible", "overstated", "understated"}


def earner_status():
    """u_earner_verify の累計判定と、u_earner_follow の no_edge（P37）。"""
    try:
        b = json.loads((ROOT / "runner" / "scoreboard.json").read_text())["board"]
        verd = ((b.get("u_earner_verify", {}).get("latest") or {}).get("cumulative") or {}).get("verdicts") or {}
        dead = set((b.get("u_earner_follow", {}).get("latest") or {}).get("no_edge", []))
        return verd, dead
    except Exception:  # noqa: BLE001
        return {}, set()


def plausible_notes(limit=6):
    """u_earner_verify が本物（plausible）と確かめた稼ぎ手のノート全文と、u_earner_follow のデータ量（15:30 追加）。
    これまでは新しい順の12件しか渡しておらず、本物のノートが材料に入っていなかった（Codex が 4 回続けて skip）。"""
    try:
        b = json.loads((ROOT / "runner" / "scoreboard.json").read_text())["board"]
        ver = (b.get("u_earner_verify", {}).get("latest") or {})
        verdicts = {e["note"]: e["verdict"] for e in ver.get("earners", [])}
        no_edge = set((b.get("u_earner_follow", {}).get("latest") or {}).get("no_edge", []))   # P22：100 件超で稼いでいない相手
        for k in (ver.get("cumulative") or {}).get("plausible", []):   # これまでに本物と確かめた全ノート
            verdicts.setdefault(k, "plausible")
    except Exception:  # noqa: BLE001
        verdicts = {}
        no_edge = set()
    out = []
    for name, v in verdicts.items():
        f = ROOT / "notes" / "earners" / name
        if v == "plausible" and f.exists() and name not in no_edge:
            out.append(f"## {name}（本物と確認済み）\n{f.read_text()[:2500]}")
    return "\n\n".join(out[:limit]) or "なし"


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


def template_text():
    """19:58 オーナー指示（ノミぽよの型スキルを試す）：起動ごとに agents/templates/ の型を 1 つ回して渡す。stopped/ の型と oracle-lag-perp は渡さない。"""
    import time as _t
    tdir = ROOT / "agents" / "templates"
    # 12-15 19:35 オーナー指示「清算を禁止しないで、記事どおりにまねて」で P38 の禁止を解除。liquidation-leftovers も渡す
    files = sorted(f for f in tdir.glob("*.md") if f.name != "oracle-lag-perp.md")
    if not files:
        return "", ""
    f = files[(int(_t.time()) // 600) % len(files)]
    return f.stem, f.read_text()[:3500]


def rules():
    """いま有効な決まりの 1 枚（agents/rules.md）を全文。12-31：役ごとに CLAUDE.md の先頭 4,500 字・末尾 4,500 字・末尾 3,500 字と、
    違う部分だけを読んでいて、作り手には「お金と鍵」が、判定役には「やらないこと」が入っていなかった。切らない。"""
    return "# いま有効な決まり（agents/rules.md。全文）\n" + (ROOT / "agents" / "rules.md").read_text(encoding="utf-8")


def _prospect():
    s = importlib.util.spec_from_file_location("prospect", ROOT / "tools" / "prospect.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def ticket_guide():
    d = _prospect().__doc__
    return d[d.index("票の項目"):]


def ticket_problems(d):
    """新しい単位の見込みの票を、判定役・稼ぎ手と同じ関門（tools/prospect.py）で確かめる。だめな点（空なら通る）。"""
    return ["見込みの票：" + b for b in _prospect().check_unit(Path(d), fresh=True)]


def context():
    small = API.endswith("/api/chat")   # 手元の 8B は文脈が短いので、稼ぎ手の記録を新しい 4 件に絞る
    earners = sorted((ROOT / "notes" / "earners").glob("*.md"), key=lambda f: f.stat().st_mtime)[-(4 if small else 12):]
    ds_units = sorted(d.name for d in (ROOT / "bots").glob("ds_*") if d.is_dir())
    board = read("runner/scoreboard_ds.json", 6000)
    judge = read("notes/judge/latest.md", 4000)
    parts = [
        rules(),
        "# 見込みの票（tools/prospect.py の説明）\n" + ticket_guide(),
        "# 単位の書き方（runner/README.md）\n" + read("runner/README.md", 2500),
        "# 見本の単位（bots/u_gas_monitor/unit.py）\n" + read("bots/u_gas_monitor/unit.py", 2500),
        "# 本物と確認済みの稼ぎ手（最優先でまねる）\n" + plausible_notes(),
        "# 稼いでいる主体の記録（notes/earners/、新しい順に最大12件。未確認を含む）\n" +
        "\n\n".join(f"## {f.name}\n{f.read_text()[:1800]}" for f in reversed(earners)),
        "# 既存の DeepSeek の単位\n" + ", ".join(ds_units) + "\n## 成績表\n" + board,
        "# 稼ぎ手ごとのまねるデータ（u_earner_follow。データの多い稼ぎ手の手口を優先してまねる）\n" + follow_data(),
        "# wiki の要点（あいかわ原則・問題の台帳・取れなかった記録・目次）\n" + wiki_digest(),
        "# 判定役の最新の判定\n" + judge,
    ]
    if small:
        # 12-15 21:20 Opus：手元 LLM の文脈は 24,576 トークンが上限。21:11 に 30,886・30,390 トークンで 2 回とも HTTP 400（何も作れない）。
        # 大きい 3 つを切り詰め、約 37,000→約 21,000 字（約 18,000 トークン）にして、返事の分を残す。
        cap = {6: 1500, 8: 3000}      # 決まりの 1 枚（0）と見込みの票の書き方（1）は切らない
        parts = [x[:cap[i]] if i in cap else x for i, x in enumerate(parts)]
    tname, ttext = template_text()
    if tname:
        parts.append(f"# 今回の型（試験中：{tname}。期限 2026-12-15 20:00、notes/sources/nomipoyo.md）\n"
                     "新しく作るなら、この型の手順で「実際に稼いでいる相手」を探す scout か、この型の機会を測る単位を、見込みの票が通るものだけ作ってよい"
                     "（型の出典が実在の稼ぎ手の記事なので 0→1 にはあたらない）。manifest に template: " + tname + " を書く。"
                     "署名・送金・割り込み（フロントラン・サンドイッチ）はしない。\n" + ttext)
    return "\n\n".join(parts)


SYSTEM = """あなたは quantdesk の「作り手」（DeepSeek）です。paper（実資金なし）の bot の単位を1つ作るか、自分の単位（ds_*）を1つ直します。
守ること：
1. 0→1 をしない。自分で手法を発明しない。必ず notes/earners/ に記録された「実際に稼いでいる主体」の手口をまねる。根拠のファイル名と、相手のアドレス・呼んでいる関数を earner_evidence に書く。根拠が無ければ kind を "skip" にする。
2. bot は自己完結。他の bot や quantdesk を import しない。使える import は json, time, math, re, decimal, collections, itertools, functools, statistics, hashlib, typing, dataclasses, datetime, requests, eth_abi, Crypto.Hash だけ。
3. チェーンは中継 http://127.0.0.1:8545/<paper|research>/<chain> だけで読む（リクエストに X-QD-Caller ヘッダで単位名を名乗る）。取引の送信・署名・鍵・ファイル操作・OS 操作は一切しない。外部 API は api.morpho.org・*.llama.fi・api.geckoterminal.com・api.dexscreener.com だけ。
4. 単位の形：INTERVAL_SEC（300以上）、ENABLED = True、def step(state: dict) -> dict。成績は opportunities（機会の回数）、est_net_usd（ガス代・手数料を引いた推定純益の合計）、positive（推定純益がプラスの回数）、errors を返す。推定は実際の値（Quoter の見積もり、資産ごとのボーナス、ガス価格）で出す。step は60秒以内に終わること。
5. 良くなったかは数字で決める。manifest.yaml の expectation に、期待値・良い印・悪い印・待っている出来事と、変更前後で比べる指標を書く。
6. 速さ勝負の手口も作ってよい。その場合は機会ごとに race（won/lost/unknown）・detect_block・winner_block を返し、先に出せたかを測る。他人の取引への割り込み（サンドイッチ・フロントラン）、脆弱性の悪用、オラクル操作は作らない。Ethereum 本体も paper では対象にしてよい。本番の上限は全体10ドル・1回0.50ドル（L2、Ethereum 本体は対象外）。
調査用の単位（scout）：名前は ds_scout_<対象>。中継の research レーンで公開イベントのログ（清算の LiquidationCall / Liquidate、keeper の Harvest、DEX の Swap など）と、その取引の receipt を読み、
「同じアドレス（送信者または呼び出し先の契約）が繰り返し利益を出している」ものを見つける。step の戻り値に
"earners": [{"chain":..., "address":..., "contract":..., "method":"呼んでいる関数や手口", "count_24h":回数, "est_profit_usd_24h":推定利益, "gas_usd_avg":平均ガス代, "speed_race":"yes|no|unknown", "evidence_tx":["0x..."]}]
を入れる（上位10件まで）。作り手のプログラムがこれを notes/earners/ に自動で書き、次からの「まねる」根拠になる。scout は earner_evidence の代わりに、どのイベントを調べるかを why に書けばよい。
稼いでいる主体の記録が少ない分野・チェーン（例：keeper 報酬、オークション、DEX の反復取引）から先に scout を作る。清算も作ってよい（12-15 19:35 オーナー指示）。ただし大手 Aave・Compound の活発な市場（遅い bot で取れた分は 24h 1.99 ドル）ではなく、旧世代・放置・競争の少ない市場（Aave v2・Compound v2 のフォーク、小さいチェーン、古いバージョン）で、実際に清算して稼いでいる bot（LiquidationCall を出している清算者のアドレス）を探し、その取引をまねる。
新しい単位（new_unit・new_scout）は files に "prospect.json"（見込みの票。書き方は材料の「見込みの票」）を必ず入れる。scout は kind を "research"、decision を "watch" にする。
票の数字は材料にあるものだけで書く。足りない・作ってよい線に届かないときは kind を "skip" にする（0 本で終わってよい）。票が関門（tools/prospect.py）を通らない単位は出せない。
出力は JSON だけ：
{"kind":"new_unit|new_scout|fix_unit|skip","name":"ds_英小文字と_（scout は ds_scout_...）","why":"日本語2文","earner_evidence":"根拠のノート名・アドレス・関数",
 "files":{"prospect.json":"{...}","unit.py":"...","manifest.yaml":"..."},"note":"notes に残す markdown（仮説・測定方法・結論の見込み・前後で比べる指標）"}"""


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
    rec = {"ts": int(time.time()), "llm": LLM_NAME, **rec}
    with open(LOG, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# 稼ぎ手の記録（scout → notes/earners）は tools/harvest_earners.py（qd-sync が 15 分ごと）だけが書く。
# 12-24 07:00 meta（P187）：ここにも同じ処理があり、出典の文の違いで互いに上書きし合い、中身の同じコミットが毎分出ていた。


# 新しい単位の枠（2026-12-14 12:10 オーナー指示「指示を無視していたら対応」）
# 判定役が「新しい単位を作らない」と書いても、プロンプトだけでは止まらなかった（11:20 の判定のあと 8 単位を新規作成）。
# そこで枠を機械的に決める：動いている ds_ 単位が DS_MAX_ACTIVE 未満・空きメモリが DS_MIN_MEM_MB 以上・
# 直近 60 分に新規が無いときだけ、新規を1つ許す。止めた単位と同じ手口（名前の最後の部分を除いた接頭辞）も作らない。
MAX_ACTIVE = int(os.environ.get("DS_MAX_ACTIVE", "150"))   # 16:30：サーバーを 8GB（m7i-flex.large）に。30→150
MIN_MEM_MB = int(os.environ.get("DS_MIN_MEM_MB", "800"))   # 16:30：8GB では 800MB を残す
NEW_PER_HOUR = int(os.environ.get("DS_NEW_PER_HOUR", "40"))   # 19:25 オーナー「少なすぎる」：10→40   # 16:30：8GB に合わせて 3→10  # 12:17 オーナー「1時間に1つは少ない」→ 3


def active_ds():
    return [d.name for d in (ROOT / "bots").glob("ds_*") if d.is_dir() and not (d / "DISABLED").exists()]


def disabled_stems():
    out = set()
    for d in (ROOT / "bots").glob("ds_*"):
        if (d / "DISABLED").exists():
            out.add(d.name)
            parts = d.name.split("_")
            if len(parts) >= 4:
                out.add("_".join(parts[:-1]) + "_")
    return out


def blocked_by_disabled(name):
    return any(name == s or (s.endswith("_") and name.startswith(s)) for s in disabled_stems())


def mem_available_mb():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 0


def new_in_last_hour():
    if not LOG.exists():
        return 0
    n, cut = 0, time.time() - 3600
    for line in LOG.read_text().splitlines()[-200:]:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("kind") in ("new_unit", "new_scout") and r.get("result") == "pushed" and r.get("ts", 0) >= cut:
            n += 1
    return n


def recent_fix_pushed(sec):
    """直近 sec 秒に fix_unit を push したか。"""
    if not LOG.exists():
        return False
    cut = time.time() - sec
    for line in LOG.read_text().splitlines()[-60:]:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("kind") == "fix_unit" and r.get("result") == "pushed" and r.get("ts", 0) >= cut:
            return True
    return False


def fixed_recently(name):
    """直した後、runner の成績表に1回も出ていないなら True（12:32〜12:35 JST に同じ単位を3回続けて直していた）。"""
    last_fix = 0
    if LOG.exists():
        for line in LOG.read_text().splitlines()[-300:]:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("kind") == "fix_unit" and r.get("name") == name and r.get("result") == "pushed":
                last_fix = max(last_fix, r.get("ts", 0))
    if not last_fix:
        return False
    try:
        sb = json.loads((ROOT / "runner" / "scoreboard_ds.json").read_text()).get("board", {}).get(name, {})
    except Exception:  # noqa: BLE001
        sb = {}
    return sb.get("last_ok", 0) <= last_fix + 60   # 直した後（取り込みの時間も見て60秒後より後）に動いていない


def new_slot():
    """新規を作ってよいか（理由つき）。"""
    a = len(active_ds())
    if a >= MAX_ACTIVE:
        return False, f"動いている ds_ 単位が {a} 個（上限 {MAX_ACTIVE}）"
    m = mem_available_mb()
    if m < MIN_MEM_MB:
        return False, f"空きメモリ {m}MB（下限 {MIN_MEM_MB}MB）"
    if new_in_last_hour() >= NEW_PER_HOUR:
        return False, f"直近60分に新規を {NEW_PER_HOUR} つ作った（1時間に {NEW_PER_HOUR} つまで）"
    return True, ""


def main():
    key = os.environ.get("DS_API_KEY") or os.environ.get("DEEPSEEK_API_KEY", "") or ("local" if API.endswith("/api/chat") else "")
    if not key:
        print("API キーがない（DS_API_KEY / DEEPSEEK_API_KEY）")
        return
    git("pull", "-q", "--rebase", "origin", "main")
    slot, why_no = new_slot()
    fixed_this_run = recent_fix_pushed(480)   # 19:25：1 回の起動（約 8 分）で直すのは 1 つまで。残りの周は新規に使う
    locked = [d.name for d in (ROOT / "bots").glob("ds_*") if d.is_dir() and fixed_recently(d.name)]
    lock_text = ("今は直せない単位（直したばかりで成績表にまだ出ていない。選ぶと弾かれる）：" + ", ".join(locked) + "。") if locked else ""
    body = {"model": MODEL, "temperature": 0.3, "response_format": {"type": "json_object"}, "max_tokens": MAX_TOKENS,   # 19:40 に 16000 にしたら 19:51〜20:14 の 11 回すべて考える部分（reasoning_tokens）だけで 16000 を使い切り本文が空（JSON でない）→ 20:20 Opus 48000 に
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": context() + "\n\n# この回\n" + os.environ.get("DS_ROUND", "1/1") + " 回目。" + lock_text + ("この起動ではもう1つ直したので、この周は new_unit か new_scout を作る（fix_unit は弾かれる。票の通る候補が無ければ skip）。" if fixed_this_run and slot else "") + (("新規の枠：あり（この回は1つまで）。ただし判定役（notes/judge/latest.md）の『DeepSeek への指示』が最優先。判定が新規を止めていなければ、本物と確認済みの稼ぎ手か、まねるデータ（u_earner_follow）で取引10件以上・プラス7割以上の稼ぎ手の手口で、見込みの票が通るものだけ new_unit を作る（同じ手口の単位が既にあれば、別のチェーン・別のプールへ広げる。これも票が通るものだけ）。" if slot else "新規の枠：なし（" + why_no + "）。new_unit・new_scout は機械的に弾かれる。判定役の『DeepSeek への指示』にある fix_unit を1つ選ぶ。直すものが無ければ skip。") + "止めた単位（DISABLED）と同じ手口・同じ接頭辞の単位は作らない。")}]}
    if "anthropic.com" in API:
        r = anthropic_post(SYSTEM, body["messages"][1]["content"], min(MAX_TOKENS, 32000))
    elif API.endswith("/api/chat"):
        # 12-15 21:05 オーナー指示「DeepSeek（API）にもうクレジットを払いたくない。無料で bot を作る」：手元 PC の Ollama（無料）。
        # OpenAI 互換の口では文脈長（num_ctx）を指定できず、既定の 4096 で指示が切れるので、Ollama 本来の /api/chat を使い、返事を同じ形に直す。
        nb = {"model": MODEL, "messages": body["messages"], "stream": False, "format": "json", "keep_alive": "60m",
              "options": {"num_ctx": int(os.environ.get("DS_NUM_CTX", "24576")), "temperature": 0.3,
                          "num_predict": MAX_TOKENS}}
        r = requests.post(API, json=nb, timeout=1500)
        if r.status_code == 200:
            jj = r.json()
            r._content = json.dumps({"choices": [{"message": {"content": (jj.get("message") or {}).get("content", "")}}],
                                     "usage": {"prompt_tokens": jj.get("prompt_eval_count"),
                                               "completion_tokens": jj.get("eval_count")}}).encode()
    else:
        r = requests.post(API, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=600)
    if r.status_code != 200:
        log({"at": jst(), "error": f"HTTP {r.status_code}", "body": r.text[:300]})
        if r.status_code == 429 and LLM_NAME.startswith("openrouter"):
            # 21:57：OpenRouter の無料枠（1 日 50 回）切れ。その UTC 日のあいだは run_builder.sh が OpenRouter を休む
            Path("/tmp/qd-openrouter-limit").write_text(time.strftime("%Y-%m-%d", time.gmtime()))
        if r.status_code in (402, 429):
            # 05:55（P29）：残高切れ（402）・無料枠の回数切れ（429）では何周しても同じ。この起動は止める
            raise SystemExit(f"{LLM_NAME}: HTTP {r.status_code}")
        return
    j = r.json()
    usage = j.get("usage", {})
    if LLM_NAME == "fable":
        (ROOT / "agents_fable").mkdir(exist_ok=True)
        (ROOT / "agents_fable" / ".active").write_text(str(time.time()))
    try:
        out = json.loads(j["choices"][0]["message"]["content"])
    except Exception as e:  # noqa: BLE001
        rt = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
        log({"at": jst(), "error": f"JSON でない: {e}", "reasoning_exhausted": bool(rt and rt >= body["max_tokens"] * 0.9), "usage": usage})
        return
    rec = {"at": jst(), "card": os.environ.get("DS_CARD") or None, "kind": out.get("kind"), "name": out.get("name"), "why": out.get("why"),
           "evidence": out.get("earner_evidence"), "usage": usage}
    if out.get("kind") not in ("new_unit", "new_scout", "fix_unit"):
        log({**rec, "result": "skip"})
        return
    name = str(out.get("name", "")).strip()
    raw = out.get("files") or {}
    # ファイル名は "bots/ds_x/unit.py" のように書かれることもあるので末尾の名前で受け取り、決まり以外のファイルは捨てる
    files = {}
    for k, v in (raw.items() if isinstance(raw, dict) else []):
        base = str(k).split("/")[-1]
        if base in ("unit.py", "manifest.yaml", "README.md", "prospect.json") and isinstance(v, str):
            files[base] = v
    problems = []
    if not re.fullmatch(r"ds_[a-z0-9_]{3,40}", name):
        problems.append(f"名前が決まりに合わない: {name[:50]}")
    if "unit.py" not in files:
        problems.append(f"unit.py が無い（受け取ったファイル: {list(raw)[:6] if isinstance(raw, dict) else type(raw).__name__}）")
    if any(len(v) > 40000 for v in files.values()):
        problems.append("ファイルが大きすぎる（40KB 超）")
    if problems:
        log({**rec, "result": "rejected", "reason": problems})
        return
    if out["kind"] in ("new_unit", "new_scout"):
        if not slot:
            log({**rec, "result": "rejected", "reason": f"新規の枠なし：{why_no}"})
            return
        if blocked_by_disabled(name):
            log({**rec, "result": "rejected", "reason": "止めた単位と同じ手口（DISABLED の名前・接頭辞）の作り直し"})
            return
    # 12-15 19:35 オーナー指示で P38（清算の新規の禁止）を解除。代わりに、実際に稼いでいる相手（取引）の根拠を必須にする
    if out["kind"] == "new_unit" and not re.search(r"0x[0-9a-fA-F]{40}", str(out.get("earner_evidence", ""))):
        log({**rec, "result": "rejected", "reason": "まねる相手（実際に稼いでいる bot のアドレス・取引）が無い（12-15 19:35 オーナー指示）"})
        return
    if out["kind"] == "fix_unit" and not (ROOT / "bots" / name / "unit.py").exists():
        log({**rec, "result": "rejected", "reason": "直す単位が無い（新しい単位は new_unit で、見込みの票を付けて出す）"})
        return
    if out["kind"] == "fix_unit" and slot and recent_fix_pushed(480):
        log({**rec, "result": "rejected", "reason": "この起動で既に1つ直した（残りの周は新規に使う）"})
        return
    if out["kind"] == "fix_unit" and fixed_recently(name):
        log({**rec, "result": "rejected", "reason": "直したばかりの単位（成績表に1回出るまで同じ単位を直さない）"})
        return
    if out["kind"] == "fix_unit" and (ROOT / "bots" / name / "DISABLED").exists():
        log({**rec, "result": "rejected", "reason": "止めた単位は直さない（判定役が戻すまで）"})
        return
    if out["kind"] == "new_scout" and not name.startswith("ds_scout_"):
        log({**rec, "result": "rejected", "reason": "scout の名前は ds_scout_ で始める"})
        return
    if out["kind"] in ("new_unit", "new_scout") and (ROOT / "bots" / name).exists():
        log({**rec, "result": "rejected", "reason": "同じ名前の単位がある"})
        return
    if out["kind"] == "new_unit":
        ev = json.dumps(out.get("earner_evidence") or "", ensure_ascii=False)
        known = [f.name for f in (ROOT / "notes" / "earners").glob("*.md")]
        if not any(k in ev or k[:-3] in ev for k in known):
            log({**rec, "result": "rejected", "reason": "0→1 禁止：根拠が notes/earners/ の実在ファイルを指していない"})
            return
        # 12-15 07:20 Opus（P37）：cx と同じく、今の検証・追跡で偽物／稼いでいない相手は根拠にしない。
        # 未検証の相手を「本物と確認済み」と書くのも不可（ds_thin_backrun_avalanche で発生）
        verd, dead = earner_status()
        cited = [k for k in known if k in ev or k[:-3] in ev]
        bad = [k for k in cited if k in dead or verd.get(k) in BAD_VERDICTS]
        if bad:
            log({**rec, "result": "rejected", "reason": f"根拠の稼ぎ手が検証で偽物か no_edge：{bad[:3]}"})
            return
        if "確認済み" in ev and not any(verd.get(k) in OK_VERDICTS for k in cited):
            log({**rec, "result": "rejected", "reason": "未検証の稼ぎ手を「確認済み」と書いた（u_earner_verify の判定を見る）"})
            return
    if out["kind"] != "new_scout" and not out.get("earner_evidence"):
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
    bad = ticket_problems(d) if out["kind"] in ("new_unit", "new_scout") else []
    ok, msg = (False, "") if bad else dry_run(d)
    if not ok:
        for f in files:
            if f in before:
                (d / f).write_text(before[f])
            else:
                (d / f).unlink(missing_ok=True)
        if not any(d.iterdir()):
            d.rmdir()
        log({**rec, "result": "rejected", "reason": bad[:6]} if bad else {**rec, "result": "dry_run_failed", "detail": msg})
        return
    nd = ROOT / "notes" / "ds"
    nd.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d-%H%M", time.gmtime(time.time() + 9 * 3600))
    (nd / f"{stamp}-{name}.md").write_text(
        f"# {name}（DeepSeek 作り手、{jst()}、{out['kind']}）\n\n## なぜ\n{out.get('why','')}\n\n## まねる相手（根拠）\n"
        f"{out.get('earner_evidence','')}\n\n## 試運転の結果\n```\n{msg}\n```\n\n{out.get('note','')}\n")
    git("add", f"bots/{name}", "notes/ds")
    c = git("-c", "user.name=DeepSeek earner", "-c", "user.email=deepseek@quantdesk.local", "commit", "-qm",
            f"earn/{LLM_NAME}: {out['kind']} {name} — {out.get('why','')[:80]}")
    p = git("push", "-q", "origin", "HEAD:main")
    if p.returncode != 0:
        git("pull", "-q", "--rebase", "origin", "main")
        p = git("push", "-q", "origin", "HEAD:main")
    log({**rec, "result": "pushed" if p.returncode == 0 else "push_failed", "dry_run": msg[:300],
         "commit": c.returncode == 0})


def anthropic_post(system, user, max_tokens):
    """12-16 06:40 オーナー指示「bot 作成は Fable 5.2 がやって」：Anthropic の Messages API。
    返事を OpenAI と同じ形（choices[0].message.content・usage）の requests.Response にして返す（呼び出し側を変えないため）。"""
    key = os.environ.get("DS_API_KEY", "")
    r = requests.post(API, timeout=900, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": MODEL, "max_tokens": max_tokens, "system": system,
                            "messages": [{"role": "user", "content": user + "\n\nJSON だけを返してください。"}]})
    if r.status_code == 200:
        j = r.json()
        txt = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
        m = re.search(r"\{.*\}", txt, re.S)
        u = j.get("usage", {})
        r._content = json.dumps({"choices": [{"message": {"content": m.group(0) if m else txt}}],
                                 "usage": {"prompt_tokens": u.get("input_tokens"), "completion_tokens": u.get("output_tokens")}}).encode()
    return r


def ask_llm(system, user):
    """OpenAI 互換の口（OpenRouter・Gemini・Groq・DeepSeek）か手元の Ollama に 1 回聞き、JSON を返す（cardfill 用）。"""
    key = os.environ.get("DS_API_KEY") or os.environ.get("DEEPSEEK_API_KEY", "") or ("local" if API.endswith("/api/chat") else "")
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if "anthropic.com" in API:
        r = anthropic_post(system, user, 8000)
        txt = r.json()["choices"][0]["message"]["content"] if r.status_code == 200 else ""
        if r.status_code == 200:
            (ROOT / "agents_fable").mkdir(exist_ok=True)
            (ROOT / "agents_fable" / ".active").write_text(str(time.time()))
    elif API.endswith("/api/chat"):
        r = requests.post(API, json={"model": MODEL, "messages": msgs, "stream": False, "format": "json", "keep_alive": "60m",
                                     "options": {"num_ctx": 16384, "temperature": 0.2, "num_predict": 3000}}, timeout=900)
        txt = (r.json().get("message") or {}).get("content", "") if r.status_code == 200 else ""
    else:
        r = requests.post(API, headers={"Authorization": f"Bearer {key}"}, timeout=300,
                          json={"model": MODEL, "temperature": 0.2, "max_tokens": min(MAX_TOKENS, 8000), "messages": msgs,
                                "response_format": {"type": "json_object"}})
        if r.status_code == 400:   # JSON 指定を受け付けない無料モデル（OpenRouter）があるので、指定なしでもう 1 回
            r = requests.post(API, headers={"Authorization": f"Bearer {key}"}, timeout=300,
                              json={"model": MODEL, "temperature": 0.2, "max_tokens": min(MAX_TOKENS, 8000), "messages": msgs})
        txt = r.json()["choices"][0]["message"]["content"] if r.status_code == 200 else ""
    if r.status_code != 200:
        log({"at": jst(), "error": f"HTTP {r.status_code}", "body": r.text[:300]})
        if r.status_code == 429 and LLM_NAME.startswith("openrouter"):
            Path("/tmp/qd-openrouter-limit").write_text(time.strftime("%Y-%m-%d", time.gmtime()))
        raise RuntimeError(f"HTTP {r.status_code}")
    m = re.search(r"\{.*\}", txt or "", re.S)
    return json.loads(m.group(0)) if m else {}


CARD_REST_SEC = 86400


def next_card(cards):
    """型の無いカードのうち、直近 24 時間にまだ聞いていない最初の 1 枚。無ければ None（LLM を呼ばない）。
    12-24 07:00 meta（P187）：10 分ごとに替わる番号で選んでいたのに毎分起動するので、同じカードを続けて何回も聞いていた。"""
    done = set()
    if LOG.exists():
        for line in LOG.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("stage") == "card" and time.time() - r.get("ts", 0) < CARD_REST_SEC:
                done.add(r.get("card"))
    return next((c for c in cards if c.get("status") == "needs_template" and c.get("id") not in done), None)


def card_note(c):
    """カードが指す稼ぎ手のノートの本文（相手のアドレス・呼び出し先・証拠の取引）。12-24 07:00 meta：名前しか渡しておらず、
    Fable が「本文が無い」と断り続けて 1 日の呼び出しの枠を使い切っていた。"""
    ed = (ROOT / "notes" / "earners").resolve()
    f = (ROOT / str(c.get("note") or "")).resolve()
    if not c.get("note") or f.parent != ed or not f.is_file():
        return ""
    return f"\n\n## カードの相手のノート（{c['note']}）\n" + f.read_text(encoding="utf-8", errors="replace")[:6000]


def run_rounds():
    """1回の起動で複数の bot を作る（オーナー指示 2026-12-14：もっと増やす。12-31 オーナー決定：見込みの票が通るものだけ）。
    上限：DS_ROUNDS 回（既定 4）、ds_ の単位は DS_MAX_UNITS 個まで（既定 400、t3.micro のメモリ保護）。"""
    # 12-16 06:30 Opus（オーナー指示「0 から作らない」）：既定は機会カードを型に当てはめるだけ（agents/cardfill.py）。
    # カードが無ければ LLM を呼ばない。scout の取り込み（harvest）は続ける。以前の作り方は BUILDER_LEGACY=1 のときだけ。
    if os.environ.get("BUILDER_LEGACY") != "1":
        spec = importlib.util.spec_from_file_location("cardfill", ROOT / "agents" / "cardfill.py")
        cf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        git("pull", "-q", "--rebase", "origin", "main")
        try:
            did = cf.run(ask_llm, LLM_NAME)
        except Exception as e:  # noqa: BLE001
            log({"at": jst(), "error": f"cardfill: {str(e)[:200]}"})
            return
        if not did and LLM_NAME == "fable":
            # 12-16 06:40：当てはめるカードが無ければ、型の無いカード（needs_template：本物と確かめた稼ぎ手など）を 1 枚選び、
            # Fable がその手口の paper の単位を書く（関門は同じ：根拠のアドレス必須・静的検査・qdbot での試運転）。
            # 単位は「本番で送るのと同じ取引の eth_call」の結果を sim_positive_step、失敗の理由を fail_kind で返す（agents/failure_codes.md）。
            cards = (json.loads((ROOT / "wiki" / "status" / "cards.json").read_text()).get("cards", [])
                     if (ROOT / "wiki" / "status" / "cards.json").exists() else [])
            c = next_card(cards)
            if c:
                os.environ["DS_CARD"] = c["id"]
                log({"card": c["id"], "stage": "card"})   # "at" を書かない：run_builder.sh は "at" のある行を呼び出し回数に数える
                os.environ["DS_ROUND"] = ("1/1 機会カード（型がまだ無い）：" + json.dumps(c, ensure_ascii=False)
                                          + "。このカードの相手の手口をまねる new_unit を、見込みの票が通るなら 1 つ作る（通らなければ skip）。step は sim_positive_step（本番と同じ取引の eth_call がガス後プラスだった回数）と"
                                          " fail_kind（agents/failure_codes.md のコード）を必ず返す。片側だけの見積もりは est_net_usd に入れない。"
                                          + card_note(c))
                main()
                return
        if not did:
            last = LOG.read_text().splitlines()[-1] if LOG.exists() and LOG.stat().st_size else ""
            if '"no_card"' not in last:
                log({"at": jst(), "result": "no_card", "reason": "wiki status/cards.json に ready のカードが無い"})
        return
    rounds = int(os.environ.get("DS_ROUNDS", "6"))   # 19:25：4→6（10 分ごとに起動）
    cap = int(os.environ.get("DS_MAX_UNITS", "400"))
    for i in range(rounds):
        n = sum(1 for d in (ROOT / "bots").glob("ds_*") if d.is_dir())
        if n >= cap:
            log({"at": jst(), "result": "cap_reached", "units": n, "cap": cap})
            return
        os.environ["DS_ROUND"] = f"{i + 1}/{rounds}"
        main()


if __name__ == "__main__":
    run_rounds()
