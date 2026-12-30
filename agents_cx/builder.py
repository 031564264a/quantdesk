#!/usr/bin/env python3
"""Codex 作り手（earn/codex）：1回の実行で、稼いでいる相手の手口をまねる paper の単位（bots/cx_*）を1つ作る。

役割分担（オーナー指示 2026-12-14 12:49「Codex が稼ぎ手をやって bot を作って」）：
  - 作る側 = DeepSeek（bots/ds_*）と Codex（bots/cx_*、このプログラム）
  - 判定 = Opus（改善ループ）。ChatGPT 判定役（agents_gpt/judge.py）は cx_* を判定しない（作った本人に採点させない）。
Codex は権限の無い利用者 qdbot で `codex exec --sandbox read-only --ephemeral` を空のフォルダで動かす（agents_gpt/judge.py と同じ）。
材料は標準入力で渡し、返ってきた JSON のファイルだけを受け取る。受け取ったコードは DeepSeek の作り手と同じ
静的検査（agents_ds/builder.py の check_code）と qdbot での試運転（dry_run）を通ったものだけ main に push する。
"""
import importlib.util
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "agents_cx" / "builder_log.jsonl"
STATUS = ROOT / "wiki" / "status"
MAX_ACTIVE = int(os.environ.get("CX_MAX_ACTIVE", "80"))   # 16:30：8GB に。15→80
NEW_PER_HOUR = int(os.environ.get("CX_NEW_PER_HOUR", "60"))   # 21:57 オーナー「連続で」：18→60   # 19:25：6→18（10 分ごとに 2 回）
MIN_MEM_MB = int(os.environ.get("CX_MIN_MEM_MB", "800"))


def _load(name, rel):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


DS = _load("ds_builder", "agents_ds/builder.py")     # check_code・dry_run・git・blocked_by_disabled・mem_available_mb を使う
GPT = _load("gpt_judge", "agents_gpt/judge.py")      # ask_codex・codex_ready・parse_json を使う


def jst(fmt="%Y-%m-%d %H:%M JST"):
    return time.strftime(fmt, time.gmtime(time.time() + 9 * 3600))


def log(rec):
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": int(time.time()), **rec}, ensure_ascii=False) + "\n")


def read(p, n):
    p = Path(p)
    return p.read_text()[-n:] if p.exists() else ""


def active_cx():
    return [d.name for d in (ROOT / "bots").glob("cx_*") if d.is_dir() and not (d / "DISABLED").exists()]


def new_in_last_hour():
    if not LOG.exists():
        return 0
    cut = time.time() - 3600
    n = 0
    for line in LOG.read_text().splitlines()[-200:]:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        n += r.get("kind") in ("new_unit", "new_scout") and r.get("result") == "pushed" and r.get("ts", 0) >= cut
    return n


def slot():
    if len(active_cx()) >= MAX_ACTIVE:
        return False, f"動いている cx_ 単位が {len(active_cx())} 個（上限 {MAX_ACTIVE}）"
    if DS.mem_available_mb() < MIN_MEM_MB:
        return False, f"空きメモリ {DS.mem_available_mb()}MB（下限 {MIN_MEM_MB}MB）"
    if new_in_last_hour() >= NEW_PER_HOUR:
        return False, f"直近60分に {NEW_PER_HOUR} つ作った"
    return True, ""


def verified_earners():
    """u_earner_verify の結果（wiki status の runner 成績表）。plausible を優先して渡す。"""
    try:
        b = json.loads((STATUS / "runner.scoreboard.json").read_text())["board"]
        return (b.get("u_earner_verify", {}).get("latest") or {}).get("earners", [])
    except Exception:  # noqa: BLE001
        return []


def no_edge_notes():
    try:
        b = json.loads((ROOT / "runner" / "scoreboard.json").read_text())["board"]
        ds = (b.get("u_earner_follow", {}).get("latest") or {}).get("dataset", {})
        return [k for k, v in ds.items() if v.get("edge") == "no_edge"]
    except Exception:  # noqa: BLE001
        return []


def liq_earners():
    """12-15 22:40 Opus（P49）：市場の観測の 24 時間の清算で、3 件以上取って利益（ボーナス − ガス）がプラスの清算 bot。
    清算 bot は u_earner_verify（流し見）に載らないので、ここを根拠 (c) にする。12-31 から観測は runner ではなく tools/observe_liq.py。"""
    try:
        s = json.loads((ROOT / "data" / "observe" / "latest.json").read_text())["summary_24h"]
    except Exception:  # noqa: BLE001
        return []
    out = []
    for m, x in s.items():
        if (x.get("net_pos_usd") or 0) <= 0:
            continue
        for t in x.get("top_liquidators", []):
            if t.get("count", 0) >= 3:
                out.append({"market": m, "liquidator": t["addr"].lower(), "count_24h": t["count"],
                            "market_count_24h": x.get("count"), "market_net_usd_24h": x.get("net_pos_usd"),
                            "speed": x.get("speed")})
    return out


def follow_data():
    try:
        b = json.loads((ROOT / "runner" / "scoreboard.json").read_text())["board"]
        ds = (b.get("u_earner_follow", {}).get("latest") or {}).get("dataset", {})
        ds = {k: v for k, v in ds.items() if v.get("edge") != "no_edge"}   # P22：稼いでいない相手はまねる材料に出さない
        return json.dumps(ds, ensure_ascii=False)[:6000]
    except Exception:  # noqa: BLE001
        return "なし"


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
    files = sorted(f for f in tdir.glob("*.md") if f.name != "oracle-lag-perp.md")
    if not files:
        return "", ""
    f = files[(int(_t.time()) // 600 + 2) % len(files)]   # DeepSeek と別の型にする
    return f.stem, f.read_text()[:3500]


def market_addrs():
    try:
        rows = json.loads((ROOT / "wiki" / "status" / "markets.json").read_text())
    except Exception:  # noqa: BLE001
        return []
    out = []
    for r in rows:
        if r.get("addr"):
            out.append(r["addr"])
        out += [t if isinstance(t, str) else t.get("addr") for t in (r.get("top_liquidators") or [])]      # 12-31：表は番地の文字列の一覧（前は辞書として読んで落ちた）
    return [a for a in out if re.fullmatch(r"0x[0-9a-fA-F]{40}", a or "")]


def market_table(n=40):
    """12-16 19:30：市場の表（u_liq_missed の 24 時間、清算イベント起点・45 チェーン）。清算者が少なく、遅くても取れた割合が高い順。"""
    try:
        rows = json.loads((ROOT / "wiki" / "status" / "markets.json").read_text())
    except Exception:  # noqa: BLE001
        return "なし"
    rows = [r for r in rows if r.get("count_24h", 0) >= 1]
    rows.sort(key=lambda r: ((r.get("n_liquidators") or 99), -(r.get("slow_share") or 0), -(r.get("count_24h") or 0)))
    keep = ("market", "chain", "kind", "addr", "count_24h", "net_pos_usd", "n_liquidators", "slow_share", "open12_net_usd", "top_liquidators", "evidence", "routes")
    return json.dumps([{k: r.get(k) for k in keep} for r in rows[:n]], ensure_ascii=False)[:9000]


def context():
    earners = sorted((ROOT / "notes" / "earners").glob("*.md"), key=lambda f: f.stat().st_mtime)[-15:]
    ver = verified_earners()
    plaus = [e["note"] for e in ver if e.get("verdict") == "plausible"]
    units = sorted(d.name for d in (ROOT / "bots").iterdir() if d.is_dir())
    return "\n\n".join([
        DS.rules(),
        "# 見込みの票（tools/prospect.py の説明）\n" + DS.ticket_guide(),
        "# 単位の書き方（runner/README.md）\n" + read(ROOT / "runner" / "README.md", 2500),
        "# 見本の単位（bots/u_gas_monitor/unit.py）\n" + read(ROOT / "bots" / "u_gas_monitor" / "unit.py", 2500),
        "# 検証済みの稼ぎ手（u_earner_verify。plausible を最優先でまねる）\n" + json.dumps(
            [{k: e.get(k) for k in ("note", "chain", "claim_24h", "verified_24h_usd", "verdict")} for e in ver], ensure_ascii=False),
        "# plausible なノート\n" + (", ".join(plaus) or "なし"),
        "# 本物と確認済みの稼ぎ手のノート全文（最優先。同じ手口の単位が既にあれば、別のチェーン・別のプール・別のトークンへ広げてよい。どれも、見込みの票が通るものだけ）\n" + plausible_notes(),
        "# 稼いでいる相手の記録（notes/earners、新しい順に最大15件）\n" +
        "\n\n".join(f"## {f.name}\n{f.read_text()[:1500]}" for f in reversed(earners)),
        "# 既にある単位（同じ手口・同じ名前は作らない）\n" + ", ".join(units),
        "# 清算で稼いでいる bot（u_liq_missed の 24 時間。根拠 (c)）\n" + json.dumps(liq_earners(), ensure_ascii=False)[:3000],
        "# 市場の表（清算者が少ない・遅くても取れた割合が高い順。routes＝相手の換金ルート：借りた元・スワップのプールと量。最優先でここから候補を選ぶ。作るのは、見込みの票が通るものだけ）\n" + market_table(),
        "# 稼ぎ手ごとのまねるデータ（u_earner_follow：取引数・純益の中央値・プラスの割合・よく使うトークン・相手・関数・時間帯）\n" + follow_data(),
        "# wiki の要点（あいかわ原則・問題の台帳・取れなかった記録・目次）\n" + wiki_digest(),
        "# 判定役の最新の判定（notes/judge/latest.md）\n" + read(ROOT / "notes" / "judge" / "latest.md", 3000),
    ] + ([f"# 今回の型（試験中：{template_text()[0]}。期限 2026-12-15 20:00、notes/sources/nomipoyo.md）\n"
          "新しく作るなら、この型の手順で「実際に稼いでいる相手」を探す scout か、この型の機会を測る単位を、見込みの票が通るものだけ作ってよい"
          "（型の出典が実在の稼ぎ手の記事なので 0→1 にはあたらない）。manifest に template: " + template_text()[0] + " を書く。"
          "署名・送金・割り込み（フロントラン・サンドイッチ）はしない。\n" + template_text()[1]] if template_text()[0] else []))


# 12-31：2a の前の版は「数を出す・根拠があれば必ず作る」で、12-30 の進め方（見込みの票が通るものだけ・0 本でよい）と逆だった
SYSTEM = """あなたは quantdesk の「作り手」（Codex、earn/codex）です。paper（実資金なし）の bot の単位を1つ作ります。
ファイルは読まず、コマンドも実行せず、下の材料だけで考え、JSON だけを返してください。
守ること：
1. 0→1 をしない。notes/earners の実在するノートの手口をまねる。根拠に使えるのは次のどちらか（19:40 追加：本物確認済みが 2 人だけで、毎回 skip になっていたため）：
   (a) u_earner_verify が plausible にしたノート
   (b) u_earner_follow の dataset で priced_txs が 10 以上かつ positive_share が 0.7 以上の稼ぎ手（実際の取引で繰り返しプラス）
   (c) 清算のみ（12-15 22:40）：下の「清算で稼いでいる bot（u_liq_missed）」の liquidator（24h で 3 件以上・市場の利益がプラス）。
       earner_evidence にその 0x… アドレス（40 桁）と市場を書き、unit はその相手の LiquidationCall（Morpho は Liquidate）のログを中継で読んで、
       相手が取った条件（借り手の健全度・担保・借入・返済額・スワップの経路）を写し、同じ条件の借り手を当方が eth_call で試算する。
   既にある単位と同じ (呼び出し先, 関数, チェーン) は作らない。根拠のノート名・相手のアドレス・関数を earner_evidence に書く。根拠が無ければ kind を "skip" にする。
2a. 作ってよいのは、見込みの票（files の "prospect.json"。書き方は下の「見込みの票」）を、材料にある数字だけで書けて、関門（tools/prospect.py）を通る候補だけ。
   票の数字が材料に無い・線に届かないときは、足りない数字か届かない額を why に書いて kind を "skip" にする。0 本で終わってよい。数字を推測で埋めない。
   機会カードや登録済みの型が無いことだけを理由に skip しない（市場の表の 1 行＝addr・evidence の取引・top_liquidators・routes も根拠 (c) になる）。
   1 つの単位で複数の市場・チェーンを掛け持ちしてよい（12-24 オーナー指示）。換金ルート（routes）があれば同じプール・同じ順で売る試算にする。
   manifest.yaml に labels を書く：type（清算・裁定・keeper・harvest・オークション・償還）、continuity（一回きり／常にある）、
   counterpart（旧世代・停止／active）、competition（いない／いる）、capital（フラッシュ／自己資金）。
2. 狙い（12-15 19:35 オーナー指示で更新）：清算も作ってよい（あいかわさんの収益の 65% は清算）。大手の Aave・Compound の活発な市場ではなく、旧世代・放置・競争の少ない市場（フォーク、小さいチェーン、古いバージョン）で実際に清算して稼いでいる bot をまねる。一回きりの機会も歓迎。
2b. （12-16 22:40 オーナー決定 A：あいかわさんと同じく、paper でプラスなら AI の bot をそのまま本番に出す）
   清算・裁定など 1 つの取引で完結する手口は、本番用も一緒に作る（files に入れる）：
   - "live/Contract.sol"：pragma solidity 0.8.24。constructor の最初の引数は owner（address）、残りはプール等のアドレス。
     状態を変える external/public の関数は必ず `require(msg.sender == owner)` か `if (msg.sender != owner) revert`。
     callback（onMorphoFlashLoan・executeOperation・uniswapV3SwapCallback など）は必ず msg.sender を確かめる。
     フラッシュローンで借りて清算・売却・返済し、利益が minProfit 未満なら revert。利益はその取引の中で owner へ送る（契約に残さない）。
     payable・selfdestruct・delegatecall・tx.origin・create は使わない（関門で落ちる）。資金を預かる形にしない。
   - "live/live.yaml"：guarantor: flashloan_revert（か atomic_revert）／entry: <送る関数の名前>／contract: <契約名>／
     chains: [<チェーン>]／args_<チェーン>: [<constructor の 2 番目以降のアドレス>]
   - unit.py の step は、本番で送る取引を eth_call で試算してプラスだったときだけ、戻り値に
     "intents": [{"chain": "<チェーン>", "data": "0x<entry の calldata>", "why": "<一言>"}] と "sim_positive_step": 1 を入れる。
     宛先は書かない（送る係がデプロイした契約に送る）。試算は state override で契約を仮のアドレスに置いて行う。
   本番に出るのは機械の関門（live/ai_live.py：静的検査・コンパイル・審査か paper のプラス・金額の上限。プラスがまだ無ければ見込みの票も）を通ったものだけ。
3a. コードとコメントに「private key」「秘密鍵」「mnemonic」「seed」などの鍵の言葉を書かない（検査で落ちる。20:32 に 1 体落ちた）。
3. bot は自己完結。他の bot や quantdesk を import しない。使える import は json, time, math, re, decimal, collections, itertools, functools, statistics, hashlib, typing, dataclasses, datetime, requests, eth_abi, Crypto.Hash だけ。
4. チェーンは中継 http://127.0.0.1:8545/<paper|research>/<chain> だけで読む（ヘッダ X-QD-Caller に単位名）。取引の送信・署名・鍵・ファイル操作・OS 操作はしない。外部 API は api.morpho.org・*.llama.fi・api.geckoterminal.com・api.dexscreener.com だけ。
5. 単位の形：INTERVAL_SEC（300以上）、ENABLED = True、def step(state: dict) -> dict。opportunities・est_net_usd（ガス後）・positive・errors を返す。
   本番の条件 1A に近づけるため、機会ごとに「本番で送るのと同じ取引」を eth_call で試算し、sim_ok・sim_net_usd・calldata の要約を latest に出す。step は60秒以内。
6. 他人の取引への割り込み（サンドイッチ・フロントラン）、脆弱性の悪用、オラクル操作、予測市場・賭博は作らない。
出力：{"kind":"new_unit|skip","name":"cx_英小文字と_","why":"日本語2文","earner_evidence":"根拠のノート名・アドレス・関数",
 "files":{"prospect.json":"{...}","unit.py":"...","manifest.yaml":"..."},"note":"notes に残す markdown（仮説・測定方法・前後で比べる指標）"}"""


COOL = ROOT / "agents_cx" / ".usage_cooldown"


def fable_active():
    """12-16 06:40 オーナー指示「bot 作成は Fable 5.2」：Fable の作り手が 24 時間以内に答えていれば、Codex は作らない（判定役は続ける）。"""
    try:
        return time.time() - float((ROOT / "agents_fable" / ".active").read_text()) < 86400
    except Exception:  # noqa: BLE001
        return False


def main():
    if fable_active():
        return
    try:
        if time.time() < float(COOL.read_text()):
            return   # ChatGPT の使用上限で休み中（記録もしない）
    except Exception:  # noqa: BLE001
        pass
    if not GPT.codex_ready():
        print("Codex にログインしていない（qdbot で codex login --device-auth）")
        log({"at": jst(), "result": "not_ready", "reason": "codex_login"})   # 12-15 04:17 Opus：黙って止まらない
        return
    # 12-16 06:30 Opus（オーナー指示「bot 作りを 0 から作らない」）：既定は機会カードを型に当てはめるだけ（agents/cardfill.py）。
    # カードが無ければ Codex を呼ばない（使用上限の節約）。以前の「unit.py を 0 から書く」は BUILDER_LEGACY=1 のときだけ。
    if os.environ.get("BUILDER_LEGACY") != "1":
        CF = _load("cardfill", "agents/cardfill.py")

        def ask(system, user):
            text, _ = GPT.ask_codex(system + "\n\n" + user)
            return GPT.parse_json(text)
        try:
            did = CF.run(ask, "codex")
        except Exception as e:  # noqa: BLE001
            # 12-16 21:45：ここで黙って抜けていた（20:32 から 2 時間、作り手の記録が 0 件）。理由を残す
            log({"at": jst(), "stage": "cardfill", "error": f"{type(e).__name__}: {str(e)[:300]}"})
            if "usage limit" in str(e) or "rate limit" in str(e).lower():
                COOL.write_text(str(time.time() + 1800))
            return
        # 12-16 23:10：カードを処理した回（skip を含む）も、そのまま新しい単位を作る回へ進む（22:31 以降、カードの skip で毎回抜けていた疑い）
        # 12-16 19:30 オーナー指示「あいかわさんと全く同じに」：あいかわさんは AI に bot を大量に作らせる（同時に約 450 体）。
        # 型に当てはまるカードが無いときも、市場の表・稼ぎ手から候補を選ぶ（下の作る回へ進む。作るのは、見込みの票が通る単位だけ。無ければ skip）。
        if os.environ.get("BUILDER_CARD_ONLY") == "1":
            return
    ok, why = slot()
    if not ok:
        log({"at": jst(), "result": "no_slot", "reason": why})
        return
    DS.git("pull", "-q", "--rebase", "origin", "main")
    try:
        text, meta = GPT.ask_codex(SYSTEM + "\n\n" + context() + f"\n\n# この回\n{jst()}。見込みの票が通る新しい単位を 1 つ（通る候補が無ければ skip）。")
        out = GPT.parse_json(text)
    except Exception as e:  # noqa: BLE001
        log({"at": jst(), "error": f"{type(e).__name__}: {str(e)[:300]}"})
        if "usage limit" in str(e) or "rate limit" in str(e).lower():   # 12-15 23:20 Opus（P52）：上限中に毎分 2 回叩いていた。30 分休む
            COOL.write_text(str(time.time() + 1800))
        return
    name = str(out.get("name", "")).strip()
    rec = {"at": jst(), "model": meta.get("model"), "kind": out.get("kind"), "name": name, "why": out.get("why"), "evidence": out.get("earner_evidence")}
    if out.get("kind") != "new_unit":
        log({**rec, "result": "skip"})
        return
    files = {k.split("/")[-1]: v for k, v in (out.get("files") or {}).items()
             if k.split("/")[-1] in ("unit.py", "manifest.yaml", "README.md", "prospect.json") and isinstance(v, str)}
    # 12-16 22:40：本番用（live/Contract.sol・live/live.yaml）。関門（live/ai_live.py）がデプロイ前に調べる
    live_files = {k.split("/")[-1]: v for k, v in (out.get("files") or {}).items()
                  if k.split("/")[-1] in ("Contract.sol", "live.yaml") and isinstance(v, str)}
    problems = []
    if not re.fullmatch(r"cx_[a-z0-9_]{3,40}", name):
        problems.append("名前は cx_ で始める英小文字")
    if "unit.py" not in files:
        problems.append("unit.py が無い")
    if (ROOT / "bots" / name).exists():
        problems.append("同じ名前の単位がある")
    if DS.blocked_by_disabled(name):
        problems.append("止めた単位と同じ手口")
    ev = json.dumps(out.get("earner_evidence") or "", ensure_ascii=False)
    known = [f.name for f in (ROOT / "notes" / "earners").glob("*.md")]
    liq_ok = any(x["liquidator"] in ev.lower() for x in liq_earners())   # 根拠 (c)：清算で稼いでいる bot のアドレス
    # 12-16 20:35：市場の表（status/markets.json）の市場のアドレス・清算者のアドレスも根拠にする（20:22〜20:29 の 4 体がここで落ちた）
    liq_ok = liq_ok or any(a and a.lower() in ev.lower() for a in market_addrs())
    if not liq_ok and not any(k in ev or k[:-3] in ev for k in known):
        problems.append("0→1 禁止：根拠が notes/earners の実在ファイルを指していない")
    dead = no_edge_notes()   # 12-15 04:17 Opus（P33）：judge の古い数字ではなく、今の follow で no_edge の相手は根拠にしない
    hit = [k for k in dead if k in ev or k[:-3] in ev or k[:-3] in json.dumps(files, ensure_ascii=False)]
    if hit:
        problems.append(f"根拠の稼ぎ手が今の follow で no_edge：{hit[:3]}")
    # 12-15 19:50 Opus（P46）：judge の「sonic の探索はもう作らない」を無視して cx_sonic_split_earners_scout が作られた。
    # 同じチェーンで動く cx_ が 5 本以上あるときは、探索（scout・map・forensics・flow）の新規を機械的に断る
    parts = name.split("_")
    if len(parts) > 2 and any(w in name for w in ("scout", "map", "forensic", "flow")):
        same = [n for n in active_cx() if n.split("_")[1:2] == parts[1:2]]
        if len(same) >= 5:
            problems.append(f"同じチェーン（{parts[1]}）の cx_ が {len(same)} 本動いている。探索の新規は作らない")
    if not problems:
        problems += DS.check_code(files["unit.py"])
    if problems:
        log({**rec, "result": "rejected", "reason": problems[:6]})
        return
    d = ROOT / "bots" / name
    d.mkdir(parents=True)
    for f, txt in files.items():
        (d / f).write_text(txt)
    if live_files:
        (d / "live").mkdir()
        for f, txt in live_files.items():
            (d / "live" / f).write_text(txt)
    bad = DS.ticket_problems(d)
    ok, msg = (False, "") if bad else DS.dry_run(d)
    if not ok:
        import shutil
        shutil.rmtree(d, ignore_errors=True)
        log({**rec, "result": "rejected", "reason": bad[:6]} if bad else {**rec, "result": "dry_run_failed", "detail": msg})
        return
    nd = ROOT / "notes" / "cx"
    nd.mkdir(parents=True, exist_ok=True)
    (nd / f"{jst('%Y-%m-%d-%H%M')}-{name}.md").write_text(
        f"# {name}（Codex 作り手、{jst()}）\n\n## なぜ\n{out.get('why','')}\n\n## まねる相手（根拠）\n{out.get('earner_evidence','')}\n\n"
        f"## 試運転の結果\n```\n{msg}\n```\n\n{out.get('note','')}\n")
    DS.git("add", f"bots/{name}", "notes/cx")
    DS.git("-c", "user.name=Codex earner", "-c", "user.email=codex@quantdesk.local", "commit", "-qm",
           f"earn/codex: new_unit {name} — {str(out.get('why',''))[:80]}")
    p = DS.git("push", "-q", "origin", "HEAD:main")
    if p.returncode != 0:
        DS.git("pull", "-q", "--rebase", "origin", "main")
        p = DS.git("push", "-q", "origin", "HEAD:main")
    log({**rec, "result": "pushed" if p.returncode == 0 else "push_failed", "dry_run": msg[:300]})


if __name__ == "__main__":
    for _ in range(int(os.environ.get("CX_ROUNDS", "2"))):   # 16:30：1 回の起動で 2 つまで（1 時間 3 回 × 2 = 6）
        main()
