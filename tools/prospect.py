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
  python tools/prospect.py live/prospects/<市場>.json   … 常駐の清算 bot（live/bots/liq_flash_l2）の市場の票を確かめる
  python tools/prospect.py --table        … 票のある単位を、月の見込みの大きい順に並べて notes/coverage/prospects.md に書く
  12-31：動かす一覧（live/only_units.txt）に、12-30 の精査で選んだ単位（agents/running_baseline.txt）に無い単位を足すときも、通る票が要る。もうある単位なので、
        線は月 MIN_KNOWN_USD ドル（オーナー「利益が1ドルでも出るなら本番に」）。「paper:」と書く試算だけの単位と、試算でプラスが出た日を行の後ろに
        「# plus 2026-12-31」と書いた単位は、票が無くてよい（12-16 決定 A・12-22「利益が出た時点で本番デプロイして」）
  12-31 オーナー決定「はい、変えていいです」：契約を置く係（live/ai_live.py・live/auto_release.py の no_ticket）も同じ票を見る。試算のプラスがまだ無い単位は、
        審査が済んでいても、票が通るまで置かない・共有の契約につながない。試算でプラスが出た単位を置くことと、もう置いた契約の送信は変えていない

票の項目（数字はドル。測っていないものを推測で埋めない。測れなければ decision を watch か skip にする）：
  kind            repeat（続けて稼いでいる相手をまねる）／port（勝っている型を別のチェーンへ持っていく）／event（待っている出来事・一度きり）／
                  crash（急落の日だけに稼ぐ型。日常の見込みではなく、別々の急落の日で数える）／research（調べるだけ。送らない）
  chain           動かすチェーン。live.yaml・中継と同じ小文字の名前（例 ethereum。「Ethereum」「Hyperliquid L1」は通らない）。2 つ以上はコンマで並べる（例 arbitrum,base）
  copied_from     まねた相手（notes/earners のノートか番地）
  measured_at     測った日（YYYY-MM-DD）
  decision        build（作る・本番用の live/ を付けてよい）／watch（まだ作らない。票だけ残し、revisit の数字を見張る）／skip（作らない。理由を残す）
  why             決めた理由を 1 行
  revisit         watch・skip のときに要る（research は除く）：何の数字がいくつになったら見直すか。12-31：前は「やめた」だけが残り、いつ見直すかが分からなかった
 build のときに要るもの：
  window_days     測った日数（30 以上。event は 1 以上）
  events          その期間に、相手（全員）が取った件数
  winners         取った人の数
  winner_net_usd  全員の手取りの合計（受領書で確かめた額。ガス代とブロックの作り手への払いの後）
  max_day_usd     いちばん多い 1 日の額
  open_sec        {"p10": 下位 1 割, "p50": 中央, "measured": 測れた件数}。取れる状態になってから、相手が取るまでの秒（だれも取っていない場所は、開いたまま残っている秒）
  our_delay_sec   自分の遅れ（出来事 → 自分の取引がブロックに入るまで）。チェーンの下限（DELAY_FLOOR）より小さく書けない
  catchable_events・catchable_usd      「開いていた秒 > 自分の遅れ」で、1 回の上限とガスの残高に収まる件の数と手取り
  catchable_max_day_usd               そのうち、いちばん多い 1 日の額（急落の日だけの見込みを分けるため）
  unseen_usd      catchable_usd のうち、作り方（値段・大きさ・間隔の決め方）を決めるのに使っていない期間の額。0 では通らない（event は除く。12-31：合わせ過ぎを見分けるため）
  deploy_usd      契約を置く費用（共有の実行契約なら 0）
  evidence_txs    確かめた取引（3 件以上。event で相手が 1〜2 件しか取っていないときは、その全部）
  source          利益の源：{"what": 何が差を作っているか, "refills": 取られた後にまた溜まるか（true／false）, "now": いまも残っていると確かめた値, "checked_at": 測った日}
                  （12-30：急落の日の Avalanche の大口は、池に残っていた古い値段（市場の 2.7 倍）が源で、12-05 に使い切られていた。過去の手取りだけを見て気づかなかった）
  port のときは dest（行き先の市場）：{"size_usd": 借入か預かりの総額, "events_90d": 行き先で同じ出来事が起きた回数}。0 回なら、見込みを測れていないので watch。
                  events から catchable_max_day_usd までは、行き先で起きた件数と額を書く（元のチェーンの値を写さない。だれも取っていない分は、時間どおりの再現で取れた額）
  event のときは next_event：待っている出来事と、次に起きうる時刻
                  だれもまだ取っていない場所（events が 0）は trial も要る：{"block": 本番と同じ取引の試算がプラスだったブロック, "net_usd": そのときの、ガス代を引いた純益}
  crash のときは episodes：別々の急落 [{"day": "YYYY-MM-DD", "usd": その日に取れた額（時間どおりの再現で、外れのガス代を引いた後）}, …]。3 日以上離れた 3 回以上。
                  window_days は 365 以上。いちばん大きい 1 回を除いた合計を 1 年あたりにして、12 で割った額を線と比べる
"""
import datetime
import json
import math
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
# 作ってよい線：最大の日を除いた見込みが月 30 ドル以上。作る・審査する・置く費用を 2 週間ほどで取り戻せる額（12-30 に AI が決めた目安。オーナーが決めた額ではない）
MIN_MONTH_USD = 30.0
MIN_EVENT_USD = 30.0
MIN_KNOWN_USD = 1.0    # もうある単位を戻すときの、月の線（オーナー 12-30「利益が1ドルでも出るなら本番に出すことに優先してほしい」）
MIN_EPISODES, EPISODE_GAP_DAYS = 3, 3
MIN_EVIDENCE = 3
MAX_AGE_DAYS = 14      # 12-31 監査：票に期限が無く、源がもう無い古い測定でも通った（12-30 の Avalanche の大口は 25 日前の急落の日に使い切られていた）
# 自分の遅れの下限（秒）。出来事が起きてから自分の取引がブロックに入るまで。実測のあるチェーンだけ個別に書く。
# base：値段の更新に気づいてから送るまで 中央 0.14〜0.20 秒・95% 0.35 秒（status/ai_live_practice.json、12-30）＋ブロックに入るまで。
# arbitrum：サーバーの練習の 95% の和（2027-01-01）。取引の時刻 → 単位の依頼 1.33 秒（125 件）＋ 送る係が気づくまで 0.09 秒（111 件）＋ 送る直前の確かめ 0.18 秒（102 件）
#   ＋ 署名と送信 0.3 秒 ＋ 着地 0.4 秒（この 2 つは余裕を見た推定。Base で本当に送った 4 本は 0.10〜0.17 秒と 0.26〜0.37 秒）＝ 2.30 秒を切り上げて 3 秒。
#   Arbitrum で本当に送って測った値ではない（決め方：notes/2026-12-31-0930-arb-practice.md の 3 章、数字：notes/2027-01-01-0600-comet-sweeper-arbitrum.md）
# ほかのチェーンは実測が無いので、2 ブロック＋2 秒か 4 秒の大きい方。実測が取れたら、その数字に書き換える（小さくするのは実測があるときだけ）。
BLOCK_SEC = {"ethereum": 12.0, "base": 2.0, "optimism": 2.0, "arbitrum": 0.26, "polygon": 1.5, "avalanche": 1.07, "bsc": 0.45, "gnosis": 5.1,
             "linea": 9.88, "scroll": 2.0, "berachain": 2.0, "sei": 0.47, "soneium": 2.0}
DELAY_FLOOR = {"base": 1.0, "arbitrum": 3.0}
DEFAULT_BLOCK_SEC = 2.0
TX = re.compile(r"^0x[0-9a-fA-F]{64}$")
DAY = re.compile(r"^20\d\d-\d\d-\d\d$")
PLUS = re.compile(r"#\s*plus 20\d\d-\d\d-\d\d\b")


def delay_floor(chain):
    if chain in DELAY_FLOOR:
        return DELAY_FLOOR[chain]
    return max(8.0, 2 * BLOCK_SEC.get(chain, DEFAULT_BLOCK_SEC) + 2.0)


def chains(p):
    """票の chain に書いたチェーン（2 つ以上なら「arbitrum,base」のようにコンマで並べる）。"""
    return [c for c in re.split(r"[\s,、・]+", str(p.get("chain") or "")) if c]


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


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


def check(p, has_live=False, today=None, fresh=False, known=False, made=False):
    """票 p のだめな点を並べて返す（空なら通る）。has_live は、その単位に live/ があるか。made は、unit.py があるか。fresh は、build の票の日付の古さも見る（作る前・審査の前）。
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
    odd = [c for c in chains(p) if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", c)]
    if isinstance(p.get("chain"), str) and p["chain"].strip() and (odd or not chains(p)):
        bad.append(f"chain は live.yaml と同じ小文字の名前だけ（例 ethereum。2 つ以上はコンマ。説明は why に）。読めない：{'・'.join(odd) or p['chain']}")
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
        elif made and not known:
            bad.append("unit.py を作ってよいのは decision が build の単位だけ（watch・skip は票とノートだけを残す。調べるだけの単位は kind を research にする）")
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
    event, tr = p["kind"] == "event", p.get("trial")
    # だれもまだ取っていない場所：相手の取引の代わりに、自分の試算が通ったブロックと純益で見る（12-24 オーナー指示「古い場所」「一度きり」は、相手の回数が少なくても作ってよい）
    own = event and p["events"] == 0 and isinstance(tr, dict) and num(tr.get("block")) and tr["block"] > 0 and num(tr.get("net_usd"))
    least = 0 if own else min(MIN_EVIDENCE, max(1, math.ceil(p["events"]))) if event else MIN_EVIDENCE
    ev = [t for t in (p.get("evidence_txs") or []) if isinstance(t, str) and TX.match(t)]
    if len(set(t.lower() for t in ev)) < least:
        bad.append(f"確かめた取引（evidence_txs）が {least} 件に足りない" + ("（だれも取っていない場所なら trial〔block・net_usd〕を書く）" if event and not p["events"] else ""))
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
        end = datetime.date.fromisoformat(p["measured_at"])
        if e[-1][0] > end or (end - e[0][0]).days > p["window_days"]:
            bad.append(f"episodes の日が、測った期間（measured_at までの window_days＝{p['window_days']:g} 日）の外にある")
        if abs(sum(u for _, u in e) - p["catchable_usd"]) > max(1.0, 0.01 * p["catchable_usd"]):
            bad.append("episodes の額の合計が catchable_usd と合わない")
    if not event and p["events"] < 3:
        bad.append("相手の件数（events）が 3 件に足りない")
    floor = max(map(delay_floor, chains(p)))      # チェーンが 2 つ以上なら、いちばん遅い所
    if p["our_delay_sec"] < floor:
        bad.append(f"our_delay_sec がこのチェーンの下限 {floor:g} 秒より小さい（小さくできるのは実測を DELAY_FLOOR に書いたときだけ）")
    if o["measured"] < min(p["events"], 5):
        bad.append("開いていた秒を測った件数（open_sec.measured）が足りない（5 件、または全部）")
    if o["p10"] > o["p50"]:
        bad.append("open_sec の p10 が p50 より大きい")
    if p["catchable_events"] > (1 if own else p["events"]) or p["catchable_usd"] > (tr["net_usd"] if own else p["winner_net_usd"]) + 1e-9:
        bad.append("取れる見込み（catchable）が、" + ("自分の試算（trial の純益・1 件）" if own else "相手が取った件数・額") + "より大きい")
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
        elif d["events_90d"] < 1:
            bad.append("行き先で 90 日に 1 回も起きていない（dest.events_90d が 0）：見込みを測れていないので watch にする")
    return bad


def grandfathered():
    try:
        return {x.strip() for x in GRANDFATHERED.read_text(encoding="utf8").splitlines() if x.strip() and not x.startswith("#")}
    except OSError:
        return set()


def units():
    """単位のフォルダ。unit.py が無くても、契約（live/live.yaml。値段の更新の直前から送る専用の契約など）か、票だけ（まだ作らないと決めたもの）があれば数える。"""
    return sorted(d for d in (ROOT / "bots").iterdir() if d.is_dir() and any((d / f).exists() for f in ("unit.py", "live/live.yaml", "prospect.json")))


def load(d):
    f = d if d.suffix == ".json" else d / "prospect.json"
    if not f.exists():
        return None, "見込みの票（prospect.json）が無い"
    try:
        return json.loads(f.read_text(encoding="utf8")), None
    except ValueError as e:
        return None, f"票が読めない（{str(e)[:60]}）"


def names(f, paper=True, plus=True):
    """1 行 1 つの一覧（# の後ろは説明、名前の後ろはチェーン）。paper=False なら「paper:」と書いた試算だけの単位を、plus=False なら「# plus 日付」と書いた単位（試算でプラスが出た）を除く。"""
    try:
        rows = [x.split("#")[0].strip() for x in f.read_text(encoding="utf8").splitlines() if plus or not PLUS.search(x)]
    except OSError:
        return []
    return [x.split(":")[-1].split()[0] for x in rows if x and (paper or not x.startswith("paper:"))]


def restored():
    """動かす一覧にあるのに、12-30 の精査で選んだ一覧に無い単位（＝後から戻した・足した・試算だけから本番に上げた単位）。
    動かす一覧が無い・空のときは「全部を動かす」の意味になるので、契約のある単位を全部数える（一覧を消して票を避けられないように）。"""
    base = set(names(BASELINE, paper=False))
    run = names(RUNNING, paper=False, plus=False) if names(RUNNING) else [d.name for d in units() if (d / "live" / "live.yaml").exists() and not (d / "DISABLED").exists()]
    return [n for n in run if n not in base]


def check_unit(d, fresh=False, known=False):
    p, err = load(d)
    if err:
        return [err]
    # 作った後に測り直して「やめる」（watch・skip）と決めた票も残せるように、前からある単位と、止めた単位（DISABLED のファイルがある）では、もうある unit.py・live/ を理由にしない（置く係は build だけを通す）
    later = isinstance(p, dict) and p.get("decision") in ("watch", "skip") and (known or (d / "DISABLED").exists())
    return check(p, has_live=(d / "live").is_dir() and not later, fresh=fresh, known=known, made=(d / "unit.py").exists() and not later)


def problems(only=None):
    """だめな単位 → 理由。only（名前）を渡すのは、作る前・審査の前の確かめ：前からある単位でも、票が無ければ「無い」と答える（許すのは、いま動いている単位だけ）。"""
    old, back = grandfathered(), restored()
    out = {}
    for d in [ROOT / "bots" / n for n in sorted(only)] if only else units():      # 1 本だけのときは、unit.py がまだ無い単位も見る（作る前に使うため）
        if not (d / "prospect.json").exists() and (d.name in names(BASELINE, paper=False) if only else d.name in old and d.name not in back):
            continue                                  # 全部を見る回は、12-30 より前からある単位を、票が無くても落とさない（票を足したら確かめる）
        bad = check_unit(d, fresh=bool(only), known=d.name in old)
        if d.name in back and not bad and load(d)[0].get("decision") != "build":
            bad = ["動かす一覧に足してよいのは、decision が build の単位だけ（試算だけなら「paper:名前」と書く）"]
        if bad:
            out[d.name] = bad
    return out


def table():
    rows, old = [], grandfathered()
    for d in units():
        p, err = load(d)
        if err or not isinstance(p, dict):
            continue
        bad = check_unit(d, known=d.name in old)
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
    args = [Path(x) for a in argv if not a.startswith("-") for x in a.split()]
    markets = [a for a in args if a.parent.name == "prospects"]      # 常駐の清算 bot の市場の票。bot はもうあるので、線は月 MIN_KNOWN_USD ドル
    only = {(a.parent if a.name == "prospect.json" else a).name for a in args if a not in markets} or None
    bad = {a.stem: [err] if err else check(p, has_live=True, fresh=True, known=True) or ([] if a.stem.split("@")[0] in chains(p) else [f"票の chain（{p['chain']}）に、ファイル名のチェーン（{a.stem.split('@')[0]}）が無い"])
           for a in markets for p, err in [load(a)]}
    bad = {**{k: v for k, v in bad.items() if v}, **(problems(only) if only or not markets else {})}
    for name, why in bad.items():
        print(f"{name}：{'；'.join(why)}")
    for name in sorted((only or set()) - set(bad)):
        p = load(ROOT / "bots" / name)[0]
        if p and p["decision"] != "build":
            print(f"{name}：票の書き方は正しい。decision が {p['decision']} なので、作らない・審査しない・置かない")
    print(f"だめ {len(bad)} 本" if bad else "票は全部通った")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
