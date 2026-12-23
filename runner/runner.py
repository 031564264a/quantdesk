"""取りまとめ役（runner）：多数の小さな paper bot（単位）を1つのプロセスで動かす。

- 単位 = bots/<name>/unit.py を持つフォルダ。unit.py は自己完結（他の bot や quantdesk を import しない）。
- unit.py が定義するもの:
    INTERVAL_SEC = 300            # 実行間隔（秒）。機会が少ない単位は長くする
    ENABLED = True                # False で止める（成績表で自動停止された単位もここでなく runner 側で止まる）
    def step(state: dict) -> dict # 1回分の処理。state は単位ごとに保存・復元される。戻り値は成績（下の標準キー）
  標準の成績キー（足し上げられる）: opportunities, est_net_usd, positive, errors
  12-16 06:30 追加（agents/failure_codes.md）：
    sim_positive_step … この回に「本番で送るのと同じ取引の eth_call」がプラスだった回数 → totals.positive_verified（昇格はこれで判断）
    fail_kind         … {理由コード: 回数}（no_opportunity・sim_revert_swap・race_lost など）→ totals.fail_by_kind に足す
  それ以外のキーは最新値として残る。
- 1つの単位が例外を出しても他は止まらない。連続10回失敗した単位は自動で一時停止（1時間後に再開）。
- 成績は runner/scoreboard.json に書く（qd-sync が wiki の status/ に送る）。
- 単位は bots/ を毎分見直すので、main に新しい単位が入ればプロセスの再起動なしで動き始める。
"""
import importlib.util
import json
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOTS = ROOT / "bots"
OUT = Path(os.environ.get("RUNNER_OUT", str(Path(__file__).resolve().parent / "scoreboard.json")))
# DeepSeek が作った単位（ds_*）は別の runner（権限の無い利用者 qdbot、AWS の認証情報に届かない）で動かす
# 2026-12-14：Codex が作った単位（cx_*）も qdbot の runner で動かす。カンマ区切りで複数の接頭辞を受ける
ONLY = tuple(x for x in os.environ.get("RUNNER_ONLY_PREFIX", "").split(",") if x)
SKIP = tuple(x for x in os.environ.get("RUNNER_SKIP_PREFIX", "ds_,cx_,fb_").split(",") if x)
WORKERS = int(os.environ.get("RUNNER_WORKERS", "8"))
SUM_KEYS = ("opportunities", "est_net_usd", "positive", "errors")
# 12-15 19:20 Opus（P41）：探索（scout）の単位は「他人の利益」を opportunities・est_net_usd・positive に入れていた
# （ds_ 144 単位中 104 が positive、ds_scout_liq_venus_bsc は 2.5e167 ドル）。判定役が「こちらの paper の利益」と
# 区別できないので、探索の単位はこの 3 つを observed_* に移す。探索でない単位でも 1 回 1 万ドル超・非有限の推定は
# 計算の誤りとして数えず est_net_rejected に数える（live-release 1A「1 回で数万ドル以上は除く」と同じ考え）。
OWN_KEYS = ("opportunities", "est_net_usd", "positive")
EST_NET_MAX_PER_STEP = 10_000.0


# 12-19 オーナー指示「paper で止めてる調査用の bot も使って調査役が調査するように。今の作業は止めずに追加する形で」：
# DISABLED の単位でも、同じフォルダに RESEARCH という印のファイルがあれば「調査専用」として低い頻度で回す。
#   - 成績には数えない（opportunities・est_net_usd・positive は observed_* に移す。判定役・本番の関門は見ない）。
#   - 間隔は RESEARCH_INTERVAL_SEC（既定 2 時間）以上、同時に動かすのは RESEARCH_WORKERS（既定 2）まで＝いつもの単位の邪魔をしない。
#   - 成績表に research: 1 を付ける。偵察役がそこから候補（アドレス・取引）を拾い、受領書で確かめてから notes に書く。
RESEARCH_INTERVAL_SEC = int(os.environ.get("RESEARCH_INTERVAL_SEC", "7200"))

# 12-20 オーナー指示「全ての bot が同じブロックに届くようにして」：本番に契約がある単位（live/ai_deployed.json）は、
# 30 秒ごとではなく、その単位のチェーンに新しいブロックが来るたびに動かす（前の回が終わっていれば）。
# 依頼（intents）は 1 分ごとの成績表を待たずに、回が終わった直後に runner/intents/<単位>.json に書く（送る係が 0.05 秒ごとに見る）。
# 前：単位は最短 30 秒ごと＋成績表の書き出しが 60 秒ごと＋送る係が 1〜5 秒ごと＝依頼が届くまで最大 約 95 秒。
DEPLOYED = Path(os.environ.get("RUNNER_DEPLOYED", str(ROOT / "live" / "ai_deployed.json")))
INTENTS_DIR = Path(os.environ.get("RUNNER_INTENTS", str(OUT.parent / "intents")))
FAST_WORKERS = int(os.environ.get("RUNNER_FAST_WORKERS", "16"))
HEAD_POLL_SEC = float(os.environ.get("RUNNER_HEAD_POLL_SEC", "0.25"))
HEAD_MIN_SEC, HEAD_MAX_SEC = float(os.environ.get("RUNNER_HEAD_MIN_SEC", "1.5")), 3.0      # 間隔が 1 秒より短いチェーンの聞く間隔／長いチェーンで一度に待つ上限
HEAD_BACK = 50
# 12-23 13:15：単位を毎ブロック動かしたら、本番の清算 bot（Aave v3 の大口を同じブロックで取る follow）の Polygon の空き待ちが
# 1 分 約 85 → 約 200 回に増えた。Polygon の稼ぎの大半は follow の側なので、単位は 4 秒おきにして提供元の枠を譲る
HEAD_GAP = {"polygon": 4.0}
FAST_IDLE_SEC = 30          # ブロックが読めないときも、この間隔では動かす（前と同じ）
HEAD_RELAY = os.environ.get("RUNNER_HEAD_RELAY", "http://127.0.0.1:8545/paper/")


# 12-23 オーナー指示「サーバーの混雑の原因を調べて直して」：本番に契約がある単位が、調査用の 160 本以上と同じプロセス・同じ低い CPU の
# 優先度（重み 30）で動き、調査用の読み込みが重なるたびに全部が一斉に遅くなっていた（1 回の中央値 1.8 秒、混む時 4〜15 秒）。
#   - RUNNER_FAST_ONLY=1 の runner（qd-runner-fast）は、本番の単位だけを動かす。CPU の優先度は高い（deploy/qd-sync.sh）。
#   - いつもの runner（qd-runner-ds）は、qd-runner-fast が動いていると言っている単位（FAST_OUT の serving）を動かさない。
#     FAST_OUT が FAST_ALIVE_SEC より古ければ自分で動かす（qd-runner-fast が止まっても本番の単位は止まらない）。
#   - 成績表は今までどおり scoreboard_ds.json の 1 枚に入る（qd-runner-ds が写す）。
FAST_ONLY = os.environ.get("RUNNER_FAST_ONLY") == "1"
FAST_OUT = Path(os.environ.get("RUNNER_FAST_OUT", str(Path(__file__).resolve().parent / "scoreboard_fast.json")))
SEED = Path(os.environ.get("RUNNER_SEED", str(Path(__file__).resolve().parent / "scoreboard_ds.json")))
FAST_ALIVE_SEC = 180
SCAN_SEC = float(os.environ.get("RUNNER_SCAN_SEC", "60"))
HANDOVER_SEC = 3             # 引き継ぎの時、前の runner が手を離すのを待つ


class Elsewhere:
    """qd-runner-fast が動かしている単位。ファイルが変わったときだけ読み直す。"""

    def __init__(self, path=None):
        self.path, self.key, self.serving, self.board, self.mtime = path or FAST_OUT, None, frozenset(), {}, 0
        self.since = {}          # 単位 → 向こうに移ったと最初に知った時刻

    def refresh(self, now):
        try:
            st = os.stat(self.path)
            if (st.st_mtime_ns, st.st_size) != self.key:
                d = json.loads(self.path.read_text())
                self.serving, self.board = frozenset(d.get("serving") or []), d.get("board") or {}
                self.key, self.mtime = (st.st_mtime_ns, st.st_size), st.st_mtime
                self.since = {n: self.since.get(n, now) for n in self.serving}
        except Exception:  # noqa: BLE001 — 無い・書いている途中：前に読んだものを、古くなるまで使う
            pass
        return self.serving if now - self.mtime <= FAST_ALIVE_SEC else frozenset()

    def taken(self, name, now):
        """もう向こうが動かし始めているか。知ってから 1.5 秒まではまだ始めていない（向こうは HANDOVER_SEC 待つ）ので、こちらの回を残す。"""
        return name in self.refresh(now) and now - self.since.get(name, now) > HANDOVER_SEC / 2


def more_runs(a, b):
    """同じ単位の成績 2 つのうち、回数の多い方（引き継ぎで累計を減らさない）。"""
    return b if (b or {}).get("runs", 0) > (a or {}).get("runs", 0) else a


def write_board(path, d):
    """読む側が書きかけを読まないように、別名で書いてから置き換える。"""
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(d, indent=1))
    os.replace(tmp, path)


def fast_units():
    """本番に契約がある単位 → チェーンの一覧。読めなければ空（その回は前の動き）。"""
    try:
        d = json.loads(DEPLOYED.read_text())
    except Exception:  # noqa: BLE001
        return {}
    return {u: sorted(c for c in v if not c.startswith("_")) for u, v in d.items()
            if isinstance(v, dict) and not u.startswith("_")}


def ask_head(c):
    import urllib.request
    req = urllib.request.Request(HEAD_RELAY + c, data=json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}).encode(),
        headers={"Content-Type": "application/json", "X-QD-Caller": "runner_heads", "X-QD-Fresh": "1"})
    return int(json.loads(urllib.request.urlopen(req, timeout=3).read())["result"], 16)


def head_wait(block_sec, since_new):
    """次に番号を聞くまでの秒数。ブロックの間隔が分かれば、次が来そうな時刻の少し前までは聞かない（聞く回数を増やしすぎない）。
    間隔が 1 秒より短いチェーン（Base・Arbitrum）は、聞けばいつも新しいので HEAD_MIN_SEC ごと。"""
    if block_sec is None:
        return HEAD_POLL_SEC
    if block_sec < 1:
        return HEAD_MIN_SEC
    return max(HEAD_POLL_SEC, min(HEAD_MAX_SEC, block_sec * 0.75 - since_new))


class Heads(threading.Thread):
    """チェーンごとの最新ブロックを読む（中継の paper レーン、標準ライブラリだけ）。
    12-23：前は 1 本のスレッドで全チェーンを順番に聞いていて、1 周 約 2.7 秒かかっていた（本番の単位はどれも 1 分に 22 回しか動かなかった）。
    → チェーンごとに別のスレッドで聞く。1 つのチェーンの提供元が遅くても、ほかを待たせない。"""

    def __init__(self):
        super().__init__(daemon=True)
        self.chains, self.h, self.block_sec, self.workers = set(), {}, {}, {}
        self.seen = {}      # チェーン → いまの最新ブロックに気づいた時刻（計測だけ。動かすかどうかには使わない）

    def watch(self, c):
        first = new_at = None      # (番号, 時刻)：ブロックの間隔は、見始めてからの平均で測る
        while c in self.chains:
            wait = 1.0
            try:
                n, now = ask_head(c), time.time()
                if n > self.h.get(c, -1):
                    self.h[c], new_at = n, now
                    self.seen[c] = now
                elif n < self.h[c] - HEAD_BACK:      # 大きく戻った：前の番号がおかしい。数え直す
                    self.h[c], first = n, None
                if first is None or now - first[1] > 600:
                    first = (n, now)
                elif n - first[0] >= 5:
                    self.block_sec[c] = (now - first[1]) / (n - first[0])
                wait = max(HEAD_GAP.get(c, 0), head_wait(self.block_sec.get(c), now - (new_at or now)))
            except Exception:  # noqa: BLE001
                pass
            time.sleep(wait)

    def run(self):
        while True:
            for c in list(self.chains):
                if not (self.workers.get(c) and self.workers[c].is_alive()):
                    self.workers[c] = threading.Thread(target=self.watch, args=(c,), daemon=True)
                    self.workers[c].start()
            time.sleep(HEAD_POLL_SEC)


def fast_due(chains, heads, last_heads, last_start, now):
    """本番の単位を今動かすか：どれかのチェーンに前の回より新しいブロックが来た／FAST_IDLE_SEC たった。"""
    if now - last_start >= FAST_IDLE_SEC:
        return True
    return any(heads.get(c) is not None and heads[c] > last_heads.get(c, -1) for c in chains)


def write_intents(name, res, t, heads, tm=None):
    """回が終わった直後に、この回の依頼（無ければ空）を書く。送る係はこのファイルを成績表より先に読む。"""
    INTENTS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = INTENTS_DIR / f".{name}.tmp"
    d = {"t": t, "heads": heads, "intents": res.get("intents") or []}
    if tm:      # 12-24 計測だけ：回を始めた時刻（t0）と、そのとき最新だったブロックに気づいた時刻（head_seen）。送る係が工程ごとの所要を出すのに使う
        d["tm"] = tm
    tmp.write_text(json.dumps(d))
    os.replace(tmp, INTENTS_DIR / f"{name}.json")
RESEARCH_WORKERS = int(os.environ.get("RESEARCH_WORKERS", "2"))


def is_research(unit_dir):
    return (unit_dir / "RESEARCH").exists() and (unit_dir / "DISABLED").exists()


def stagger(name, span):
    """調査専用の単位の最初の回を、間隔の中にばらして置く（再起動のたびに 100 本が一斉に走らないように）。名前で決まる。"""
    import zlib
    return zlib.crc32(name.encode()) % max(1, int(span))


def is_exploration(name, unit_dir):
    if "scout" in name or is_research(unit_dir):
        return True
    try:
        return "exploration_only: true" in (unit_dir / "manifest.yaml").read_text()
    except Exception:  # noqa: BLE001
        return False


def sanitize(name, unit_dir, res):
    """step の戻り値を、こちらの paper の成績（OWN_KEYS）と探索・誤りの欄に分ける。"""
    res = dict(res)
    if is_exploration(name, unit_dir):
        for k in OWN_KEYS:
            if k in res:
                res["observed_" + k] = res.pop(k)
        return res
    v = res.get("est_net_usd")
    if isinstance(v, (int, float)) and (v != v or abs(v) == float("inf") or abs(v) > EST_NET_MAX_PER_STEP):
        res.pop("est_net_usd")
        res["est_net_rejected"] = 1
    return res
def keep(sb, res):
    """12-23 オーナー指示（paper の利益の数え方を直す）：プラスを見つけた回では利益に数えず、**後のブロックでもまだプラスだった分だけ**
    totals.kept_verified・est_net_kept_usd に足す。前は見えた時点で全部足し、frxUSD は paper 10.6 ドル・本番 68 本で 0 本だった。
    見つけた取引が入れるのは早くて次のブロックなので、そこで他人に取られていたら取れていない。
    sim_positive_now（いまプラスの数）から、この回に新しく見つけた数を引いた残り＝前から続いている分。"""
    head, now, new = res.get("head"), res.get("sim_positive_now"), res.get("sim_positive_step") or 0
    if not isinstance(head, int) or not isinstance(now, (int, float)) or not isinstance(new, (int, float)):
        return
    w = sb.get("seen_gain")
    if w and head > w["head"]:
        left = min(w["n"], max(0, now - new))
        t = sb["totals"]
        if left:
            t["kept_verified"] = t.get("kept_verified", 0) + left
            t["est_net_kept_usd"] = round(t.get("est_net_kept_usd", 0) + w["usd"] * left / w["n"], 6)
        t["gone_verified"] = t.get("gone_verified", 0) + w["n"] - left
        sb.pop("seen_gain")
        w = None
    if new > 0 and isinstance(res.get("est_net_usd"), (int, float)):
        w = w or {"head": head, "n": 0, "usd": 0.0}
        sb["seen_gain"] = {"head": w["head"], "n": w["n"] + new, "usd": w["usd"] + res["est_net_usd"]}


def merge(sb, res):
    """1 回分の成績（sanitize 済み）を単位の成績表に足す。"""
    keep(sb, res)
    # 12-18 Opus：本番の依頼（intents）は「この回に出したもの」だけ。前は出さなかった回も古い依頼が latest に残り、
    # 送る係（ai_live）が 30 秒ごとに同じ古い清算を試して取り消されていた（fb_liq_moonwell_base：LiquidateFailed(3) が続く）
    if "intents" not in res:
        sb["latest"].pop("intents", None)
    for k, v in res.items():
        if k == "sim_positive_step" and isinstance(v, (int, float)):
            sb["totals"]["positive_verified"] = sb["totals"].get("positive_verified", 0) + v
            continue
        if k == "fail_kind" and isinstance(v, dict):
            fk = sb["totals"].setdefault("fail_by_kind", {})
            for kk, vv in v.items():
                if isinstance(vv, (int, float)):
                    fk[str(kk)[:40]] = fk.get(str(kk)[:40], 0) + vv
            continue
        if (k in SUM_KEYS or k.startswith("observed_") or k == "est_net_rejected") and isinstance(v, (int, float)):
            sb["totals"][k] = round(sb["totals"].get(k, 0) + v, 4)
        else:
            sb["latest"][k] = v


lock = threading.Lock()


def load_unit(path):
    spec = importlib.util.spec_from_file_location(f"unit_{path.parent.name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_board(path=None):
    """前回の成績表を読む。以前の版は {"board": {...}} を入れ子で重ねて保存していたので、すべての層から単位の成績を拾う。"""
    path = path or OUT
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    while isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, dict) and "runs" in v and k not in out:
                out[k] = v
        d = d.get("board")
    # P41：以前の総計の移し替え（1 回だけ）。探索の単位の OWN_KEYS を observed_* へ
    for k, v in out.items():
        t = v.get("totals", {})
        if "scout" in k and not v.get("p41_migrated"):
            for o in OWN_KEYS:
                if o in t:
                    t["observed_" + o] = t.pop(o)
            v["p41_migrated"] = 1
    return out


# 12-20 21:45 meta（P122）：16:22 に本番の単位を毎ブロック動かし始めてから、本番 liq_flash_l2 の見張りが全市場で 2〜4 倍遅くなった
# （base watch_mc_ms p50 116→929 ms・head_gap 2→8、提供元の違う Scroll・Optimism も 2.3 倍＝共通の CPU の取り合いと見る。
# notes/proposals/2026-12-20-fast-units-slow-live.md）。オーナー指示「全ての bot が同じブロックに届くように」は変えず、
# runner（paper と AI の単位）の CPU の優先度だけ下げて、本番 bot・中継に先を譲る。main の最初に呼ぶので、後で作るスレッドも引き継ぐ。
RUNNER_NICE = int(os.environ.get("RUNNER_NICE", "10"))


def lower_priority(n=None):
    """このプロセスの nice を n 上げる（下げる方向には使わない）。Windows・権限が無いときは何もしない。上げた量を返す。"""
    n = RUNNER_NICE if n is None else n
    if n <= 0 or not hasattr(os, "nice"):
        return 0
    try:
        os.nice(n)
        return n
    except Exception:  # noqa: BLE001
        return 0


def main():
    lower_priority()
    board = load_board()
    units, mtimes, next_run, running = {}, {}, {}, set()
    pool = ThreadPoolExecutor(max_workers=WORKERS)
    fast_pool = ThreadPoolExecutor(max_workers=FAST_WORKERS)
    heads = Heads()
    heads.start()
    fast, last_heads, last_start = {}, {}, {}
    last_scan = 0
    other, away, last_away = (None if FAST_ONLY else Elsewhere()), frozenset(), 0

    def run(name):
        u = units[name]
        sb = board.setdefault(name, {"runs": 0, "fail_streak": 0, "paused_until": 0, "totals": {}, "latest": {}})
        statef = u["dir"] / "state.json"
        try:
            st = json.loads(statef.read_text()) if statef.exists() else {}
        except Exception:  # noqa: BLE001
            st = {}
        t0, c0 = time.time(), time.thread_time()
        seen0 = {c: heads.seen.get(c) for c in fast.get(name, ())}
        try:
            res = sanitize(name, u["dir"], u["mod"].step(st) or {})
            if other and other.taken(name, time.time()):
                return              # 動かしている間に qd-runner-fast へ移った：状態も依頼も上書きしない
            statef.write_text(json.dumps(st))
            with lock:
                sb["runs"] += 1
                sb["fail_streak"] = 0
                if u.get("research"):
                    sb["research"] = 1
                else:
                    sb.pop("research", None)
                merge(sb, res)
                sb["last_ok"] = int(t0)
                sb["last_sec"] = round(time.time() - t0, 2)
                cpu = (time.thread_time() - c0) * 1000      # 1 回の CPU（ならした値。単位の中の別スレッドは入らない）。どの単位が重いかを次から分けるため
                sb["cpu_ms"] = round(0.9 * sb.get("cpu_ms", cpu) + 0.1 * cpu, 1)
            if name in fast:
                write_intents(name, res, time.time(), {c: heads.h.get(c) for c in fast[name]}, {"t0": round(t0, 3), "head_seen": seen0})
                with lock:
                    sb["fast"] = 1
                    sb["fast_runs"] = sb.get("fast_runs", 0) + 1
        except Exception as e:  # noqa: BLE001
            with lock:
                sb["fail_streak"] += 1
                sb["last_error"] = f"{type(e).__name__}: {str(e)[:200]}"
                sb["last_trace"] = traceback.format_exc()[-600:]
                if sb["fail_streak"] >= 10:
                    sb["paused_until"] = int(time.time() + 3600)
                    sb["fail_streak"] = 0
        finally:
            running.discard(name)

    while True:
        now = time.time()
        if now - last_scan > SCAN_SEC:
            last_scan = now
            fast = fast_units() or (fast if FAST_ONLY else {})      # 書きかけで読めない回に、本番の単位を手放さない
            heads.chains = {c for n, cs in fast.items() if n not in away for c in cs}
            seed = None
            for f in sorted(BOTS.glob("*/unit.py")):
                name, m = f.parent.name, f.stat().st_mtime
                if (ONLY and not name.startswith(ONLY)) or (not ONLY and SKIP and name.startswith(SKIP)):
                    continue
                if (f.parent / "DISABLED").exists() and not is_research(f.parent):
                    continue
                if FAST_ONLY and (name not in fast or is_research(f.parent)):
                    continue
                if FAST_ONLY and name not in units:                 # 初めて受け持つ：今までの累計を引き継ぐ
                    seed = load_board(SEED) if seed is None else seed
                    if more_runs(board.get(name), seed.get(name)):
                        board[name] = more_runs(board.get(name), seed.get(name))
                if mtimes.get(name) == m:
                    continue
                try:
                    units[name] = {"mod": load_unit(f), "dir": f.parent, "research": is_research(f.parent)}
                    mtimes[name] = m
                    next_run.setdefault(name, now + (stagger(name, RESEARCH_INTERVAL_SEC) if units[name]["research"]
                                                     else HANDOVER_SEC if FAST_ONLY else 0))
                except Exception as e:  # noqa: BLE001
                    board.setdefault(name, {"runs": 0, "fail_streak": 0, "paused_until": 0, "totals": {}, "latest": {}})
                    board[name]["load_error"] = f"{type(e).__name__}: {str(e)[:200]}"
            for name in [n for n in units if not (BOTS / n / "unit.py").exists()
                         or ((BOTS / n / "DISABLED").exists() and not is_research(BOTS / n))
                         or units[n].get("research") != is_research(BOTS / n)
                         or (FAST_ONLY and n not in fast)]:
                units.pop(name)
                mtimes.pop(name, None)
            with lock:
                for name in away:                                   # 成績表は 1 枚のまま：qd-runner-fast の成績を写す
                    if other.board.get(name):
                        board[name] = more_runs(board.get(name), other.board[name])
                rep = {"updated": int(now), "units": len(units),
                       "active": sum(1 for n in units if getattr(units[n]["mod"], "ENABLED", True)),
                       "board": {n: board[n] for n in units if n in board} if FAST_ONLY else board}
                if FAST_ONLY:
                    rep["serving"] = sorted(n for n in units if getattr(units[n]["mod"], "ENABLED", True))
                write_board(OUT, rep)
        if other and now - last_away >= 1:
            last_away, was = now, away
            away = other.refresh(now)
            if away != was:
                heads.chains = {c for n, cs in fast.items() if n not in away for c in cs}
        for name, u in list(units.items()):
            if not getattr(u["mod"], "ENABLED", True) or name in running or now < next_run.get(name, 0):
                continue
            if board.get(name, {}).get("paused_until", 0) > now:
                continue
            if name in away and not u.get("research"):
                continue
            if name in fast and not u.get("research"):
                if not fast_due(fast[name], heads.h, last_heads.get(name, {}), last_start.get(name, 0), now):
                    continue
                last_heads[name] = {c: heads.h.get(c, -1) for c in fast[name]}
                last_start[name] = now
                running.add(name)
                fast_pool.submit(run, name)
                continue
            if u.get("research"):
                if sum(1 for n in running if units.get(n, {}).get("research")) >= RESEARCH_WORKERS:
                    continue
                next_run[name] = now + max(RESEARCH_INTERVAL_SEC, int(getattr(u["mod"], "INTERVAL_SEC", 300)))
                running.add(name)
                pool.submit(run, name)
                continue
            next_run[name] = now + max(30, int(getattr(u["mod"], "INTERVAL_SEC", 300)))
            running.add(name)
            pool.submit(run, name)
        time.sleep(0.05 if fast else 1)


if __name__ == "__main__":
    main()
