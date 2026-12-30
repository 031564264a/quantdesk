#!/usr/bin/env python3
"""見込みの票（bots/<単位>/prospect.json）を機械で確かめる。

なぜ要るか（2026-12-30、notes/2026-12-30-0300-structural-diagnosis.md）：
17 日で 490 本を作り、機会を 1 回でも見た単位は 95 本、本番の手取りは 1 ドル未満だった。
「相手が稼いでいる」ことは確かめていたが、「自分の遅れ・上限・残高で、月にいくら取れるか」を作る前に測っていなかった。
この道具は、新しい単位に票を義務づけ、数字のつじつまを確かめる。票は作り手が測って書き、判定役が取引で確かめ直す。

使い方：
  python tools/prospect.py                … 新しい単位（agents/prospect_grandfathered.txt に無いもの）の票を全部確かめる。だめが 1 件でもあれば終了コード 1
                                            （もう作った単位の票が古くなるのは当たり前なので、日付の古さは見ない）
  python tools/prospect.py bots/<単位>    … 1 本だけ確かめる（作る前・審査の前に使う）。measured_at と checked_at が MAX_AGE_DAYS 日より古い build の票は通らない
  python tools/prospect.py --table        … 票のある単位を、月の見込みの大きい順に並べて notes/coverage/prospects.md に書く
  12-31：動かす一覧（live/only_units.txt）に、12-30 の精査で選んだ 33 本（agents/running_baseline.txt）に無い単位を足すときも、通る票が要る
        （「paper:」と書く試算だけの単位は除く）。もうある単位なので、線は月 MIN_KNOWN_USD ドル（オーナー「利益が1ドルでも出るなら本番に」）

票の項目（数字はドル。測っていないものを推測で埋めない。測れなければ decision を watch か skip にする）：
  kind            repeat（続けて稼いでいる相手をまねる）／port（勝っている型を別のチェーンへ持っていく）／event（待っている出来事・一度きり）／
                  crash（急落の日だけに稼ぐ型。日常の見込みではなく、別々の急落の日で数える）／research（調べるだけ。送らない）
  chain           動かすチェーン
  copied_from     まねた相手（notes/earners のノートか番地）
  measured_at     測った日（YYYY-MM-DD）
  decision        build（作る・本番用の live/ を付けてよい）／watch（軽い見張りだけ。live/ は付けない）／skip（作らない。理由を残す）
  why             決めた理由を 1 行
  revisit         watch・skip のときに要る（research は除く）：何の数字がいくつになったら見直すか。12-31：前は「やめた」だけが残り、いつ見直すかが分からなかった
 build のときに要るもの：
  window_days     測った日数（30 以上。event は 1 以上）
  events          その期間に、相手（全員）が取った件数
  winners         取った人の数
  winner_net_usd  全員の手取りの合計（受領書で確かめた額。ガス代とブロックの作り手への払いの後）
  max_day_usd     いちばん多い 1 日の額
  open_sec        {"p10": 下位 1 割, "p50": 中央, "measured": 測れた件数}。取れる状態になってから、相手が取るまでの秒
  our_delay_sec   自分の遅れ（出来事 → 自分の取引がブロックに入るまで）。チェーンの下限（DELAY_FLOOR）より小さく書けない
  catchable_events・catchable_usd      「開いていた秒 > 自分の遅れ」で、1 回の上限とガスの残高に収まる件の数と手取り
  catchable_max_day_usd               そのうち、いちばん多い 1 日の額（急落の日だけの見込みを分けるため）
  unseen_usd      catchable_usd のうち、作り方（値段・大きさ・間隔の決め方）を決めるのに使っていない期間の額。0 では通らない（event は除く。12-31：合わせ過ぎを見分けるため）
  deploy_usd      契約を置く費用（共有の実行契約なら 0）
  evidence_txs    確かめた取引（3 件以上）
  source          利益の源：{"what": 何が差を作っているか, "refills": 取られた後にまた溜まるか（true／false）, "now": いまも残っていると確かめた値, "checked_at": 測った日}
                  （12-30：急落の日の Avalanche の大口は、池に残っていた古い値段（市場の 2.7 倍）が源で、12-05 に使い切られていた。過去の手取りだけを見て気づかなかった）
  port のときは dest（行き先の市場）：{"size_usd": 借入か預かりの総額, "events_90d": 行き先で同じ出来事が起きた回数}
  event のときは next_event：待っている出来事と、次に起きうる時刻
  crash のときは episodes：別々の急落 [{"day": "YYYY-MM-DD", "usd": その日に取れた額（時間どおりの再現で、外れのガス代を引いた後）}, …]。3 日以上離れた 3 回以上。
                  window_days は 365 以上。いちばん大きい 1 回を除いた合計を 1 年あたりにして、12 で割った額を線と比べる
"""
import datetime
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRANDFATHERED = ROOT / "agents" / "prospect_grandfathered.txt"
TABLE = ROOT / "notes" / "coverage" / "prospects.md"

RUNNING = ROOT / "live" / "only_units.txt"
BASELINE = ROOT / "agents" / "running_baseline.txt"

KINDS = ("repeat", "port", "event", "crash", "research")
DECISIONS = ("build", "watch", "skip")
# 作ってよい線：最大の日を除いた見込みが月 30 ドル以上。作る・審査する・置く費用を 2 週間ほどで取り戻せる額（変えるときはオーナーに聞く）
MIN_MONTH_USD = 30.0
MIN_EVENT_USD = 30.0
MIN_KNOWN_USD = 1.0    # もうある単位を戻すときの、月の線（オーナー 12-30「利益が1ドルでも出るなら本番に出すことに優先してほしい」）
MIN_EPISODES, EPISODE_GAP_DAYS = 3, 3
MIN_EVIDENCE = 3
MAX_AGE_DAYS = 14      # 12-31 監査：票に期限が無く、源がもう無い古い測定でも通った（12-30 の Avalanche の大口は 25 日前の急落の日に使い切られていた）
# 自分の遅れの下限（秒）。出来事が起きてから自分の取引がブロックに入るまで。実測のあるチェーンだけ個別に書く。
# base：値段の更新に気づいてから送るまで 中央 0.14〜0.20 秒・95% 0.35 秒（status/ai_live_practice.json、12-30）＋ブロックに入るまで。
# ほかのチェーンは実測が無いので、2 ブロック＋2 秒か 4 秒の大きい方。実測が取れたら、その数字に書き換える（小さくするのは実測があるときだけ）。
BLOCK_SEC = {"ethereum": 12.0, "base": 2.0, "optimism": 2.0, "arbitrum": 0.26, "polygon": 1.5, "avalanche": 1.07, "bsc": 0.45, "gnosis": 5.1,
             "linea": 9.88, "scroll": 2.0, "berachain": 2.0, "sei": 0.47, "soneium": 2.0}
DELAY_FLOOR = {"base": 1.0}
DEFAULT_BLOCK_SEC = 2.0
TX = re.compile(r"^0x[0-9a-fA-F]{64}$")
DAY = re.compile(r"^20\d\d-\d\d-\d\d$")


def delay_floor(chain):
    if chain in DELAY_FLOOR:
        return DELAY_FLOOR[chain]
    return max(8.0, 2 * BLOCK_SEC.get(chain, DEFAULT_BLOCK_SEC) + 2.0)


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v >= 0


def bad_day(v, today, max_age=None):
    """日付 v のだめな点（無ければ None）。today は日本時間の今日。max_age（日）より古いものもだめ。"""
    try:
        d = datetime.date.fromisoformat(v if DAY.match(v) else "")
    except (TypeError, ValueError):
        return "が無い・日付ではない"
    if d > today:
        return f"（{v}）が今日より先"
    if max_age is not None and (today - d).days > max_age:
        return f"（{v}）が {max_age} 日より古い。測り直す"
    return None


def jst_today():
    return datetime.datetime.fromtimestamp(time.time(), datetime.timezone(datetime.timedelta(hours=9))).date()


def episodes(p):
    """crash の票の、別々の急落（日の順）。形がおかしければ None。"""
    try:
        e = sorted((datetime.date.fromisoformat(x["day"]), x["usd"]) for x in p["episodes"])
        return e if all(num(u) for _, u in e) else None
    except (KeyError, TypeError, ValueError):
        return None


def month_usd(p):
    """最大の日を除いた、月（30 日）の見込み。急落の 1 日だけに頼る額を「毎月の見込み」に数えないため。
    急落型（crash）は、いちばん大きい 1 回を除いた合計を 1 年あたりにして 12 で割る（12-31：日常型の数え方だと急落型はいつも 0 になる）。"""
    if p.get("kind") == "crash":
        e = episodes(p)
        return (sum(u for _, u in e) - max(u for _, u in e)) / (p["window_days"] / 365) / 12 if e and p.get("window_days") else 0.0
    days = p.get("window_days") or 0
    if not days:
        return 0.0
    rest = max(0.0, (p.get("catchable_usd") or 0) - (p.get("catchable_max_day_usd") or 0))
    return rest / max(1, days - 1) * 30


def check(p, has_live=False, today=None, fresh=False, known=False):
    """票 p のだめな点を並べて返す（空なら通る）。has_live は、その単位に live/ があるか。fresh は、build の票の日付の古さも見る（作る前・審査の前）。
    known は、もうある単位（12-30 より前）を動かす一覧に戻すとき：作る費用はもう払ったので、線は月 MIN_KNOWN_USD ドル。"""
    today, bad = today or jst_today(), []
    line_month, line_event = (MIN_KNOWN_USD, MIN_KNOWN_USD) if known else (MIN_MONTH_USD, MIN_EVENT_USD)
    if not isinstance(p, dict):
        return ["票が JSON のオブジェクトではない"]
    if p.get("kind") not in KINDS:
        bad.append(f"kind は {'・'.join(KINDS)} のどれか")
    if p.get("decision") not in DECISIONS:
        bad.append(f"decision は {'・'.join(DECISIONS)} のどれか")
    for k in ("chain", "copied_from", "why"):
        if not isinstance(p.get(k), str) or not p.get(k).strip():
            bad.append(f"{k} が無い")
    old = bad_day(p.get("measured_at"), today, MAX_AGE_DAYS if fresh and p.get("decision") == "build" else None)
    if old:
        bad.append(f"measured_at（測った日 YYYY-MM-DD）{old}")
    if bad:
        return bad
    if p["kind"] == "research":
        if has_live:
            bad.append("調べるだけの単位（research）に live/ は付けない")
        if p["decision"] == "build":
            bad.append("research の decision は watch か skip")
        return bad
    if p["decision"] != "build":
        if has_live:
            bad.append("live/ を付けてよいのは decision が build の単位だけ")
        if not isinstance(p.get("revisit"), str) or not p["revisit"].strip():
            bad.append("revisit（何の数字がいくつになったら見直すか）が無い")
        return bad
    # ここから build
    need = ["window_days", "events", "winners", "winner_net_usd", "max_day_usd", "our_delay_sec", "catchable_events", "catchable_usd",
            "catchable_max_day_usd", "deploy_usd"]
    miss = [k for k in need if not num(p.get(k))]
    if miss:
        return [f"build に要る数字が無い：{'・'.join(miss)}"]
    o = p.get("open_sec")
    if not isinstance(o, dict) or not all(num(o.get(k)) for k in ("p10", "p50", "measured")):
        return ["open_sec（取れる状態が続いた秒：p10・p50・measured）が無い"]
    ev = [t for t in (p.get("evidence_txs") or []) if isinstance(t, str) and TX.match(t)]
    if len(set(t.lower() for t in ev)) < MIN_EVIDENCE:
        bad.append(f"確かめた取引（evidence_txs）が {MIN_EVIDENCE} 件に足りない")
    event = p["kind"] == "event"
    s = p.get("source")
    if not isinstance(s, dict) or not all(isinstance(s.get(k), str) and s[k].strip() for k in ("what", "now")) or not isinstance(s.get("refills"), bool):
        bad.append("source（利益の源と、いまも残っていると確かめた値：what・refills・now・checked_at）が無い")
    elif bad_day(s.get("checked_at"), today, MAX_AGE_DAYS if fresh else None):
        bad.append(f"source の checked_at（利益の源を確かめた日）{bad_day(s.get('checked_at'), today, MAX_AGE_DAYS if fresh else None)}")
    elif not s["refills"] and not event:
        bad.append("取られた後に溜まらない源（refills が false）は一度きり。kind は event にする（毎月の見込みに数えない）")
    crash = p["kind"] == "crash"
    if p["window_days"] < (1 if event else 365 if crash else 30):
        bad.append("window_days は 30 以上（event は 1 以上・crash は 365 以上）")
    if crash:
        e = episodes(p)
        apart = [d for i, (d, _) in enumerate(e or []) if i == 0 or (d - e[i - 1][0]).days >= EPISODE_GAP_DAYS]
        if not e or len(apart) < MIN_EPISODES:
            return bad + [f"crash は episodes（{EPISODE_GAP_DAYS} 日以上離れた別々の急落 {MIN_EPISODES} 回以上の、日と取れた額）が要る"]
        if abs(sum(u for _, u in e) - p["catchable_usd"]) > max(1.0, 0.01 * p["catchable_usd"]):
            bad.append("episodes の額の合計が catchable_usd と合わない")
    if not event and p["events"] < 3:
        bad.append("相手の件数（events）が 3 件に足りない")
    floor = delay_floor(p["chain"])
    if p["our_delay_sec"] < floor:
        bad.append(f"our_delay_sec がこのチェーンの下限 {floor:g} 秒より小さい（小さくできるのは実測を DELAY_FLOOR に書いたときだけ）")
    if o["measured"] < min(p["events"], 5):
        bad.append("開いていた秒を測った件数（open_sec.measured）が足りない（5 件、または全部）")
    if o["p10"] > o["p50"]:
        bad.append("open_sec の p10 が p50 より大きい")
    if p["catchable_events"] > p["events"] or p["catchable_usd"] > p["winner_net_usd"] + 1e-9:
        bad.append("取れる見込み（catchable）が、相手が取った件数・額より大きい")
    if not event and not (num(p.get("unseen_usd")) and 0 < p["unseen_usd"] <= p["catchable_usd"] + 1e-9):
        bad.append("unseen_usd（作り方を決めるのに使っていない期間で取れた額）が無い・0・見込みより大きい")
    if p["catchable_max_day_usd"] > p["catchable_usd"] + 1e-9 or p["max_day_usd"] > p["winner_net_usd"] + 1e-9:
        bad.append("いちばん多い 1 日の額が、合計より大きい")
    if o["p50"] <= p["our_delay_sec"] and p["catchable_events"] > p["events"] / 2:
        bad.append("開いていた秒の中央が自分の遅れ以下なのに、半分より多く取れると書いている")
    if o["p10"] > p["our_delay_sec"] and p["catchable_events"] == 0:
        bad.append("ほとんどの件が自分の遅れより長く開いていたのに、取れる件が 0（上限か残高で外れたなら why に書いて decision を watch に）")
    if event:
        if not isinstance(p.get("next_event"), str) or not p["next_event"].strip():
            bad.append("event は next_event（待っている出来事と、次に起きうる時刻）が要る")
        if p["catchable_usd"] < line_event:
            bad.append(f"1 回の見込み {p['catchable_usd']:.2f} ドルが、作ってよい線 {line_event:g} ドルに届かない（watch にする）")
        if p["deploy_usd"] > p["catchable_usd"] / 2:
            bad.append("契約を置く費用が、見込みの半分を超える")
    else:
        m = month_usd(p)
        if m < line_month:
            bad.append(f"最大の日{'（急落）' if crash else ''}を除いた月の見込み {m:.2f} ドルが、作ってよい線 {line_month:g} ドルに届かない（watch にする）")
        if p["deploy_usd"] > max(m, 0):
            bad.append("契約を置く費用が、月の見込みを超える（30 日で戻らない）")
    if p["kind"] == "port":
        d = p.get("dest")
        if not isinstance(d, dict) or not num(d.get("size_usd")) or not num(d.get("events_90d")):
            bad.append("port は dest（行き先の市場の size_usd と events_90d）が要る")
    return bad


def grandfathered():
    try:
        return {x.strip() for x in GRANDFATHERED.read_text(encoding="utf8").splitlines() if x.strip() and not x.startswith("#")}
    except OSError:
        return set()


def units():
    return sorted(d for d in (ROOT / "bots").iterdir() if d.is_dir() and (d / "unit.py").exists())


def load(d):
    f = d / "prospect.json"
    if not f.exists():
        return None, "見込みの票（prospect.json）が無い"
    try:
        return json.loads(f.read_text(encoding="utf8")), None
    except ValueError as e:
        return None, f"票が読めない（{str(e)[:60]}）"


def names(f, paper=True):
    """1 行 1 つの一覧（# の後ろは説明）。paper=False なら「paper:」と書いた試算だけの単位を除く。"""
    try:
        rows = [x.split("#")[0].strip() for x in f.read_text(encoding="utf8").splitlines()]
    except OSError:
        return []
    return [x.split(":")[-1] for x in rows if x and (paper or not x.startswith("paper:"))]


def restored():
    """動かす一覧にあるのに、12-30 の精査で選んだ一覧に無い単位（＝後から戻した・足した単位）。"""
    base = set(names(BASELINE))
    return [n for n in names(RUNNING, paper=False) if n not in base] if base else []


def check_unit(d, fresh=False, known=False):
    p, err = load(d)
    if err:
        return [err]
    return check(p, has_live=(d / "live").is_dir(), fresh=fresh, known=known)


def problems(only=None):
    old, back = grandfathered(), restored()
    out = {}
    for d in units():
        if only and d.name not in only:
            continue
        if d.name in old and not (d / "prospect.json").exists() and d.name not in back:
            continue                                  # 12-30 より前からある単位は、票が無くても落とさない（票を足したら確かめる）
        bad = check_unit(d, fresh=bool(only), known=d.name in old)
        if d.name in back and not bad and load(d)[0].get("decision") != "build":
            bad = ["動かす一覧に足してよいのは、decision が build の単位だけ（試算だけなら「paper:名前」と書く）"]
        if bad:
            out[d.name] = bad
    return out


def table():
    rows = []
    for d in units():
        p, err = load(d)
        if err or not isinstance(p, dict):
            continue
        bad = check(p, has_live=(d / "live").is_dir())
        rows.append((month_usd(p) if p.get("decision") == "build" and p.get("kind") != "event" else 0.0, d.name, p, bad))
    rows.sort(key=lambda r: (-r[0], r[1]))
    lines = ["# 見込みの票の一覧（tools/prospect.py --table が作る。手で直さない）", "",
             "月の見込みは「開いていた秒 > 自分の遅れ」で上限と残高に収まる件だけの手取りで、いちばん多い 1 日を除いた額。相手が取った額ではない。", "",
             "| 単位 | 種類 | チェーン | 決定 | 月の見込み（最大の日を除く） | 相手の手取り（期間） | 開いていた秒 中央 | 自分の遅れ | だめな点 |", "|---|---|---|---|---|---|---|---|---|"]
    for m, name, p, bad in rows:
        o = p.get("open_sec") if isinstance(p.get("open_sec"), dict) else {}
        lines.append(f"| {name} | {p.get('kind')} | {p.get('chain')} | {p.get('decision')} | {m:.2f} | "
                     f"{p.get('winner_net_usd', '')}（{p.get('window_days', '')} 日） | {o.get('p50', '')} | {p.get('our_delay_sec', '')} | {'；'.join(bad)} |")
    if not rows:
        lines.append("| （票のある単位はまだ無い） | | | | | | | | |")
    return "\n".join(lines) + "\n"


def main(argv):
    if "--table" in argv:
        TABLE.parent.mkdir(parents=True, exist_ok=True)
        TABLE.write_text(table(), encoding="utf8", newline="\n")
        print(f"書いた：{TABLE.relative_to(ROOT)}")
        return 0
    only = {Path(a).name for a in argv if not a.startswith("-")} or None
    bad = problems(only)
    for name, why in bad.items():
        print(f"{name}：{'；'.join(why)}")
    print(f"だめ {len(bad)} 本" if bad else "票は全部通った")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
