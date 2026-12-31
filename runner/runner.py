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
import sys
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
REVIEWED = ROOT / "live" / "ai_reviewed.json"
INTENTS_DIR = Path(os.environ.get("RUNNER_INTENTS", str(OUT.parent / "intents")))
FAST_WORKERS = int(os.environ.get("RUNNER_FAST_WORKERS", "16"))
HEAD_POLL_SEC = float(os.environ.get("RUNNER_HEAD_POLL_SEC", "0.25"))
HEAD_MIN_SEC, HEAD_MAX_SEC = float(os.environ.get("RUNNER_HEAD_MIN_SEC", "1.5")), 3.0      # 間隔が 1 秒より短いチェーンの聞く間隔／長いチェーンで一度に待つ上限
HEAD_BACK = 50
HEAD_NEAR_FRAC, HEAD_NEAR_SEC, HEAD_NEAR_SPAN = 0.9, float(os.environ.get("RUNNER_HEAD_NEAR_SEC", "0.1")), 0.5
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
PULLED = Path(os.environ.get("RUNNER_PULLED", "/var/lib/quantdesk/pulled"))      # 12-31：サーバーが main を取り込むたびに新しくなる印（deploy/qd-pull.sh）
HANDOVER_SEC = 3             # 引き継ぎの時、前の runner が手を離すのを待つ
# 12-25 オーナー許可「はい」（notes/proposals/2026-12-25-runner-fast-split.md の 1）：本番の単位を 2 つのプロセスに分ける。
#   - 組 2（qd-runner-fast2、runner/fast2.py、RUNNER_FAST_GROUP=2）が、runner/fast_split.json の chains2 だけを使う単位を受け持つ。
#   - 組 1（qd-runner-fast）は「組 2 が受け持つと言っていない本番の単位」を全部動かす。組 2 が止まる・割り当てが読めないときも、残る単位は無い。
#   - どの瞬間も 1 単位は 1 か所：単位ごとのロック（runner/own/<単位>.lock。プロセスが死ねば OS が外す）を持つ者だけが動かす。取れなければ動かさない。
#   - 1 つに戻す：fast_split.json の groups を 1 にする（戻し方は notes/2026-12-25-runner-fast-split.md）。
FAST_GROUP = int(os.environ.get("RUNNER_FAST_GROUP", "1"))
FAST2_OUT = Path(os.environ.get("RUNNER_FAST2_OUT", str(Path(__file__).resolve().parent / "scoreboard_fast2.json")))
SPLIT = Path(os.environ.get("RUNNER_SPLIT", str(Path(__file__).resolve().parent / "fast_split.json")))
OWN_DIR = Path(os.environ.get("RUNNER_OWN", str(OUT.parent / "own")))
OWN_RETRY_SEC = 0.5          # ロックが取れなかった単位を、次に試すまで
STALL_SEC = float(os.environ.get("RUNNER_STALL_SEC", "300"))      # 主ループがこの秒数進まなければ自分で終わる（ロックを持ったまま固まって、単位が止まるのを防ぐ）


def read_split(path=None):
    """組分け。ファイルが無い＝"gone"、読めない・形が違う＝None（呼ぶ側は前に読んだものを使う）、読めた＝組 2 のチェーンの集合（groups が 1 なら空）。
    units2（無くてもよい）に名前を書いた単位は、チェーンに関係なく組 2（12-29：Base でも Moonwell の清算と同じプロセスで動かさないため）。集合の中では "unit:名前"。"""
    try:
        d = json.loads((path or SPLIT).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "gone"
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(d, dict) or d.get("groups") not in (1, 2) or not isinstance(d.get("chains2"), list) \
            or not all(isinstance(c, str) for c in d["chains2"]):
        return None
    units = d.get("units2", [])
    if not isinstance(units, list) or not all(isinstance(u, str) for u in units):
        return None
    return frozenset(d["chains2"]) | {"unit:" + u for u in units} if d["groups"] == 2 else frozenset()


def in_group2(chains, split, name=""):
    """使うチェーンが全部 chains2 に入っている単位と、units2 に名前のある単位だけが組 2。1 つでも外れれば（複数チェーン・新しいチェーン・分からない）組 1。"""
    return isinstance(split, frozenset) and bool(chains) and ("unit:" + name in split or all(c in split for c in chains))


def _lock_fd(fd):
    """待たずにロックを取る。ほかが持っていれば OSError。サーバーは flock、手元の Windows（テスト）は msvcrt。どちらもプロセスが死ねば外れる。"""
    try:
        import fcntl
    except ImportError:
        import msvcrt
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


class Own:
    """単位ごとのロック。持っている間だけ動かしてよい。手放すときに成績（1 件）を <単位>.json に残し、次に取った runner が累計を引き継ぐ。"""

    def __init__(self, path=None):
        self.dir, self.held, self.retry, self.error, self.lock = path or OWN_DIR, {}, {}, "", threading.Lock()

    def take(self, name, now=None):
        now = time.time() if now is None else now
        with self.lock:
            if name in self.held:
                return True
            if now < self.retry.get(name, 0):
                return False
            fd = None
            try:
                self.dir.mkdir(parents=True, exist_ok=True)
                fd = os.open(self.dir / f"{name}.lock", os.O_RDWR | os.O_CREAT, 0o664)
            except OSError as e:                  # 場所が作れない・開けない：動かさない側に倒し、成績表に出す
                self.error = f"{type(e).__name__}: {str(e)[:160]}"
                self.retry[name] = now + OWN_RETRY_SEC
                return False
            try:
                _lock_fd(fd)
            except OSError:
                os.close(fd)
                self.retry[name] = now + OWN_RETRY_SEC
                return False
            self.held[name] = fd
            self.retry.pop(name, None)
            return True

    def left(self, name):
        """前の持ち主が残した成績。無ければ None。"""
        try:
            d = json.loads((self.dir / f"{name}.json").read_text())
            return d if isinstance(d, dict) and "runs" in d else None
        except Exception:  # noqa: BLE001
            return None

    def drop(self, name, sb=None):
        with self.lock:
            fd = self.held.get(name)
            if fd is None:
                return
            if sb:
                try:
                    write_board(self.dir / f"{name}.json", sb)
                except Exception as e:  # noqa: BLE001
                    self.error = f"{type(e).__name__}: {str(e)[:160]}"
            self.held.pop(name)
            os.close(fd)                          # 閉じればロックも外れる


class Elsewhere:
    """qd-runner-fast が動かしている単位。ファイルが変わったときだけ読み直す。"""

    def __init__(self, path=None):
        self.path, self.key, self.serving, self.board, self.mtime = path or FAST_OUT, None, frozenset(), {}, 0
        self.since = {}          # 単位 → 向こうに移ったと最初に知った時刻
        self.alert = {}          # qd-runner-fast が書いた警報（急落の間、paper の回を始めない）
        self.locks = False       # 向こうがロックを使う版か（使わない古い版が動いている間は、組 2 は何も取らない）

    def crash(self, now):
        """qd-runner-fast が「急落」と言っているか。成績表が古い・期限を過ぎた・長すぎる（CRASH_HOLD_SEC）ときは False＝paper を止めたままにしない。"""
        a = self.alert
        try:
            return bool(a.get("crash")) and now - self.mtime <= FAST_ALIVE_SEC and now < float(a.get("until") or 0) \
                and now - float(a.get("since") or now) <= CRASH_HOLD_SEC
        except (TypeError, ValueError):
            return False

    def refresh(self, now):
        try:
            st = os.stat(self.path)
            if (st.st_mtime_ns, st.st_size) != self.key:
                d = json.loads(self.path.read_text())
                self.serving, self.board = frozenset(d.get("serving") or []), d.get("board") or {}
                self.alert = d.get("alert") or {}
                self.locks = d.get("locks") == 1
                self.key, self.mtime = (st.st_mtime_ns, st.st_size), st.st_mtime
                self.since = {n: self.since.get(n, now) for n in self.serving}
        except Exception:  # noqa: BLE001 — 無い・書いている途中：前に読んだものを、古くなるまで使う
            pass
        return self.serving if now - self.mtime <= FAST_ALIVE_SEC else frozenset()

    def taken(self, name, now):
        """もう向こうが動かし始めているか。知ってから 1.5 秒まではまだ始めていない（向こうは HANDOVER_SEC 待つ）ので、こちらの回を残す。"""
        return name in self.refresh(now) and now - self.since.get(name, now) > HANDOVER_SEC / 2


class Elsewheres:
    """qd-runner-fast と qd-runner-fast2 の両方を 1 つに見せる（Elsewhere と同じ使い方）。"""

    def __init__(self, paths):
        self.all, self.board = [Elsewhere(p) for p in paths], {}

    def refresh(self, now):
        names, self.board = frozenset(), {}
        for e in self.all:
            got = e.refresh(now)
            names |= got
            for n in got:
                self.board[n] = more_runs(self.board.get(n), e.board.get(n))
        return names

    def crash(self, now):
        return any(e.crash(now) for e in self.all)

    def taken(self, name, now):
        """ロックを使わない古い版の runner へ移ったか。使う版なら、こちらがロックを持っている間は向こうは動かないので、終わった回は捨てない。"""
        return any(e.taken(name, now) and not e.locks for e in self.all)


def runs_without_locks(path, now):
    """この成績表を書いている runner が、ロックを使わない古い版かもしれないか。新しい（動いている）のに印が無い・読めないときは True。"""
    try:
        if now - path.stat().st_mtime > FAST_ALIVE_SEC:
            return False
        return json.loads(path.read_text()).get("locks") != 1
    except FileNotFoundError:
        return False
    except Exception:  # noqa: BLE001
        return True


def more_runs(a, b):
    """同じ単位の成績 2 つのうち、回数の多い方（引き継ぎで累計を減らさない）。"""
    return b if (b or {}).get("runs", 0) > (a or {}).get("runs", 0) else a


def write_board(path, d):
    """読む側が書きかけを読まないように、別名で書いてから置き換える。"""
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(d, indent=1))
    for i in range(50):
        try:
            return os.replace(tmp, path)
        except PermissionError:                   # Windows だけ：ほかのプロセスが読んでいる間は置き換えられない（サーバーの Linux では起きない）
            if os.name != "nt" or i == 49:
                raise
            time.sleep(0.02)


def write_state(path, blob):
    """単位の状態を、別名で書いてから置き換える（12-25：書いている途中で runner が止まっても、前の状態が残る）。"""
    tmp = path.with_name(".state.json.tmp")
    try:
        tmp.write_text(blob)
        os.replace(tmp, path)
    except OSError:                               # 置き換えられない所では、前と同じくそのまま書く
        path.write_text(blob)


# 12-25（オーナー「急落の警報の間も、この試算用のプログラム 1 本だけは動かし続けるように、サーバーの設定を変えてよいですか？ → はい」）：
# 未審査でも急落の間に止めない単位。清算がいちばん出る時間に休むと、型のプログラムの成績が測れない。足すときは 1 本ずつオーナーに確かめる。
CRASH_KEEP_PAPER = frozenset({"fb_liq_aave3_multi"})


def crash_keep():
    """急落の間も止めない paper の単位：審査済み（live/ai_reviewed.json）で、まだ本番に置かれていないもの（置かれた単位は qd-runner-fast が動かす）。
    12-24 paper-judge（P194）：置くのは試算のプラスか依頼が 1 回出た時（12-23 オーナー決定）。急落の時だけ開く市場の単位が急落の間に止まると、
    プラスが出ず、いつまでも置かれない。読めなければ空（前の動き＝全部止める）。"""
    try:
        return frozenset(json.loads(REVIEWED.read_text(encoding="utf-8"))) | CRASH_KEEP_PAPER
    except Exception:  # noqa: BLE001
        return frozenset()


def pulled():
    """最後に main を取り込んだ時刻。変わっていたら、次の見直し（SCAN_SEC）を待たずに、変わった単位を読み直す。"""
    try:
        return PULLED.stat().st_mtime_ns
    except OSError:
        return 0


def only_units():
    """live/only_units.txt に名前があれば、その単位だけを動かす（12-26 オーナー指示「このbot以外一旦全部止めて」）。ファイルが無い・空なら今までどおり全部。"""
    try:
        t = (BOTS.parent / "live" / "only_units.txt").read_text(encoding="utf-8")
    except FileNotFoundError:
        return frozenset()
    return frozenset(ln.split("#")[0].strip().removeprefix("paper:").strip() for ln in t.splitlines()) - {""}      # 12-29：「paper:名前」は試算だけ（送る係は見ない）


def fast_units():
    """本番に契約がある単位 → チェーンの一覧。読めなければ空（その回は前の動き）。"""
    try:
        d = json.loads(DEPLOYED.read_text())
    except Exception:  # noqa: BLE001
        return {}
    return {u: sorted(c for c in v if not c.startswith("_")) for u, v in d.items()
            if isinstance(v, dict) and not u.startswith("_")}


def watch_chains(fast, units, mine=lambda n: True):
    """最新ブロックを聞くチェーン＝この runner が今動かしている本番の単位のチェーンだけ。
    12-25 meta（P230）：前は台帳（ai_deployed.json）の全部の単位のチェーンだったので、止まった単位（DISABLED）が 1 本でもあるチェーンは、
    qd-runner-fast・qd-runner-ds・qd-runner の 3 つが別々に聞き続けていた（arbitrum・avalanche・polygon など 6 チェーンで約 3.2 倍）。"""
    return {c for n, cs in fast.items() if n in units and mine(n) and not units[n].get("research")
            and getattr(units[n]["mod"], "ENABLED", True) for c in cs}


def ask_head(c):
    import urllib.request
    req = urllib.request.Request(HEAD_RELAY + c, data=json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}).encode(),
        headers={"Content-Type": "application/json", "X-QD-Caller": "runner_heads", "X-QD-Fresh": "1"})
    return int(json.loads(urllib.request.urlopen(req, timeout=3).read())["result"], 16)


def head_wait(block_sec, since_new):
    """次に番号を聞くまでの秒数。ブロックの間隔が分かれば、次が来そうな時刻の少し前までは聞かない（聞く回数を増やしすぎない）。
    間隔が 1 秒より短いチェーン（Base・Arbitrum）は、聞けばいつも新しいので HEAD_MIN_SEC ごと。
    12-24：前は間隔の 75% から 0.25 秒おき（気づく遅れは平均 約 125 ms）。今は 90% まで待ち、そこから HEAD_NEAR_SEC（0.1 秒）おきに
    HEAD_NEAR_SPAN 秒だけ細かく聞く（平均 約 50 ms）。それを過ぎても来ないブロック（遅れている）は前と同じ 0.25 秒おき＝聞く回数は増やさない。"""
    if block_sec is None:
        return HEAD_POLL_SEC
    if block_sec < 1:
        return HEAD_MIN_SEC
    first = block_sec * HEAD_NEAR_FRAC
    if since_new < first:
        return max(HEAD_NEAR_SEC, min(HEAD_MAX_SEC, first - since_new))
    return HEAD_NEAR_SEC if since_new < first + HEAD_NEAR_SPAN else HEAD_POLL_SEC


class Heads(threading.Thread):
    """チェーンごとの最新ブロックを読む（中継の paper レーン、標準ライブラリだけ）。
    12-23：前は 1 本のスレッドで全チェーンを順番に聞いていて、1 周 約 2.7 秒かかっていた（本番の単位はどれも 1 分に 22 回しか動かなかった）。
    → チェーンごとに別のスレッドで聞く。1 つのチェーンの提供元が遅くても、ほかを待たせない。"""

    def __init__(self):
        super().__init__(daemon=True)
        self.chains, self.h, self.block_sec, self.workers = set(), {}, {}, {}
        self.seen = {}      # チェーン → いまの最新ブロックに気づいた時刻（計測だけ。動かすかどうかには使わない）
        self.event = threading.Event()      # 12-24：新しいブロックに気づいたら main を起こす（前は main が 0.05 秒おきに見に来るのを待っていた）
        self.polls = {}     # チェーン → 番号を聞いた回数（計測だけ）

    def watch(self, c):
        first = new_at = None      # (番号, 時刻)：ブロックの間隔は、見始めてからの平均で測る
        while c in self.chains:
            wait = 1.0
            try:
                n, now = ask_head(c), time.time()
                self.polls[c] = self.polls.get(c, 0) + 1
                if n > self.h.get(c, -1):
                    self.h[c], new_at = n, now
                    self.seen[c] = now
                    self.event.set()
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


# 12-24 オーナー指示（巡回エンジン）：「機会の少ない bot の巡回頻度を動的に下げる」「清算条件に近い借り手を優先監視」「急落時には高収益市場の
# 監視資源を増やす」。本番に出た単位は全部が毎ブロック動いていた（48 本中 38 本は出てから機会 0 件）。notes/2026-12-24-0500-engine-fast.md
#   下げる条件（全部を満たすときだけ）：COOL_MIN_RUNS 回以上動いた／出てからプラスの試算・依頼が 1 回も無い／機会が OPP_KEEP_SEC の間（24 時間）1 回も無い（P238）／時刻に合わせて送る単位でない／
#     清算の線に近い借り手がいない（単位が nearest に書く HF の最小が COOL_HF 以上。HF を書かない単位は「分からない」）／警報が出ていない。
#     → HF が分からない単位は COOL_GAP_SEC（6 秒）おき、HF が COLD_HF 以上と分かる単位は COLD_GAP_SEC（12 秒）おき。
#   戻す条件（どれか 1 つ）：その回に機会・プラスの試算・依頼が出た（HOT_SEC の間は「熱い」＝先に動かす）／HF が COOL_HF を割った／
#     同じチェーンのどれかの単位に新しい機会が出た（同じ数のまま居座る機会は数えない。Pace.fresh）・値段が ALERT_SEC の間に ALERT_MOVE 以上動いた（そのチェーンの警報）／
#     2 本以上の単位で値段が CRASH_MOVE 以上動いた・ALERT_CHAINS 以上のチェーンで値段が ALERT_MOVE 以上動いた（全体の警報＝急落。機会だけでは出さない）。警報の間は誰も間隔を空けない。
#   全体の警報の間、paper の runner（qd-runner・qd-runner-ds）は新しい回を始めない（CPU と中継の枠を本番の単位に回す。最長 CRASH_HOLD_SEC）。
COOL = os.environ.get("RUNNER_COOL", "1") == "1"
COOL_MIN_RUNS, COOL_GAP_SEC, COLD_GAP_SEC = 3000, 6.0, 12.0
# 12-30 オーナー指示「利益が出ない要因を…全て修正」：清算の線までの近さが読めない単位は、割れそうな人がいても気づけないのに 6 秒おきだった
# （本番 27 本のうち 9 本。相手は 4〜8 秒で取る）。近さの書き方を 3 つ足して読み（min_hf）、それでも分からない単位は 2 秒おきにする。
UNKNOWN_GAP_SEC = 2.0
# 12-30：COOL_HF 1.02 → 1.05。HF 1.02〜1.05 の人がいる単位を 6 秒おきにしていたが、相手は割れてから 4〜8 秒で取る（30 日の精査で、4 秒未満 57%・4〜8 秒 5.5%）。
# 借入 50 ドル以上の人が線まで 5% 以内にいる単位は毎ブロック見る。全部の bot を戻す時は CPU を測って見直す（今は live/only_units.txt の約 30 本だけ）
COOL_HF, COLD_HF, HF_MIN_DEBT_USD = 1.05, 1.05, 50.0
OPP_KEEP_SEC = 86400.0
HOT_SEC, ALERT_SEC, ALERT_MOVE, CRASH_MOVE, ALERT_CHAINS, CRASH_HOLD_SEC = 1800, 600, 0.01, 0.02, 3, 1800
# 時刻に合わせて送る単位（live/ai_live.py の DEPLOY_FIRST・PRE_OPEN・BURST、live/early.py の UNITS、live/feed_burst.py の FEED_BURST）。
# 開く瞬間に依頼を出すので間隔を空けない。一覧がずれないことは tests/test_engine_fast_1224.py が見る。単位の側で NO_COOL = True と書いても同じ
NO_COOL = frozenset(x for x in os.environ.get("RUNNER_NO_COOL", "").split(",") if x) | {
    "fb_liq_midnight_base", "fb_liq_midnight_eth", "fb_liq_midnight_bid_eth", "fb_liq_abra_weth_arb", "fb_keeper_vlcvx_kick_eth", "fb_keeper_rain_poly", "fb_liq_moola_celo",
    "fb_liq_aave2_avax", "fb_liq_aave2v3_avax", "fb_liq_aave2_curve_avax", "fb_liq_aave2_poly_3f4a", "fb_liq_aave2_curve_poly", "fb_liq_aave2_loop_poly"}


def min_hf(latest):
    """単位が書いた「清算の線までの近さ」のうち、借入が HF_MIN_DEBT_USD 以上の人の HF の最小。読めなければ None。読む形：
    nearest の {"hf": .., "debt_usd": ..}／{"margin_pct_of_debt": 余裕（借金の %）}（Benqi 型。HF ≒ 1 + 余裕）／
    [借入の割合 ÷ 線, 市場, 借り手, 借金ドル]（Morpho の早期清算。HF ≒ 1 ÷ その値）、near の [担保率 ÷ 下限, 金庫, 番号]（QiDao 型）。"""
    best = None

    def take(hf, debt=None):
        nonlocal best
        if isinstance(hf, (int, float)) and not isinstance(hf, bool) and 0 < hf < 100 \
                and (not isinstance(debt, (int, float)) or debt >= HF_MIN_DEBT_USD):
            best = hf if best is None else min(best, hf)
    try:
        for x in (latest or {}).get("nearest") or []:
            if isinstance(x, dict):
                if isinstance(x.get("hf"), (int, float)):
                    take(x["hf"], x.get("debt_usd"))
                elif isinstance(x.get("margin_pct_of_debt"), (int, float)):
                    take(1 + x["margin_pct_of_debt"] / 100, x.get("debt_usd"))
            elif isinstance(x, (list, tuple)) and len(x) >= 4 and isinstance(x[0], (int, float)) and x[0] > 0:
                take(1 / x[0], x[3])
        near = (latest or {}).get("near")
        for x in near if isinstance(near, list) else []:
            if isinstance(x, (list, tuple)) and x:
                take(x[0])
    except Exception:  # noqa: BLE001
        return None
    return best


def _num(res, k):
    return res.get(k) if isinstance(res.get(k), (int, float)) else 0


def gain(res):
    """この回に、プラスの試算か依頼が出たか。予約（wait の印：値段が線を越えたら入る依頼。live/comet_wait.py）は、まだプラスではないので数えない。"""
    return any(not (isinstance(i, dict) and i.get("wait")) for i in res.get("intents") or []) or _num(res, "sim_positive_step") > 0 or _num(res, "sim_positive_now") > 0


def found(res):
    """この回に、機会・プラスの試算・依頼のどれかが出たか。"""
    return gain(res) or _num(res, "opportunities") > 0


class Pace:
    """単位ごとの「次の回までに空ける秒数」と、チェーン・全体の警報。数字を持つだけで、RPC は聞かない（単位が返した成績だけを見る）。"""

    def __init__(self):
        self.hot, self.chain_alert, self.crash_until, self.crash_why, self.px, self.movers = {}, {}, 0.0, "", {}, {}
        self.stand = {}     # 単位 → {機会の数: 最後に見た時刻}。居座っている機会を見分ける（fresh）
        self.moved = {}     # チェーン → 値動きの警報の期限。急落（全体の警報）はこれだけで数える
        self.lock = threading.Lock()

    def fresh(self, name, res, now):
        """知らせるほど新しい機会か（lock を持って呼ぶ）。プラスの試算・依頼はいつも知らせる。機会だけのときは、HOT_SEC の間に見た数より増えた回だけ。
        12-25 meta（P234）：売ると赤字の塵を毎回「機会」と数える単位（fb_liq_silo1_all_arb など）が、arbitrum・base・ethereum の警報を出しっぱなしにし、
        その 3 チェーンでは誰の間隔も空かなかった。機会を出した単位そのものは、前と同じく毎ブロック動く（tier）。"""
        n = _num(res, "opportunities")
        q = {k: t for k, t in self.stand.get(name, {}).items() if now - t <= HOT_SEC}
        new = n > max(q, default=0)
        if n > 0:
            q[n] = now
        self.stand[name] = q
        return gain(res) or new

    def note(self, name, chains, res, now):
        """1 回の成績から、熱い単位・値動き・警報を更新する。"""
        with self.lock:
            if self.fresh(name, res, now):
                self.hot[name] = now + HOT_SEC
                for c in chains:
                    self.chain_alert[c] = (now + ALERT_SEC, f"{name} に機会")
            for k in ("native_usd", "eth_usd"):
                v = res.get(k)
                if not isinstance(v, (int, float)) or v <= 0:
                    continue
                key = (k, name)
                q = [x for x in self.px.get(key, []) if now - x[0] <= ALERT_SEC] + [(now, v)]
                self.px[key] = q
                move = max(abs(v / x[1] - 1) for x in q)
                if move >= ALERT_MOVE:
                    for c in chains:
                        self.chain_alert[c] = (now + ALERT_SEC, f"{k} が {ALERT_SEC // 60} 分で {move * 100:.1f}% 動いた")
                        self.moved[c] = now + ALERT_SEC
                if move >= CRASH_MOVE:      # 1 本の単位の値段の読み違いで全体を動かさない：2 本以上が同じ時期に言ったときだけ
                    self.movers[name] = now + ALERT_SEC
                    n = sum(1 for t in self.movers.values() if t > now)
                    if n >= 2:
                        self.crash_until, self.crash_why = now + ALERT_SEC, f"{n} 本の単位で値段が {ALERT_SEC // 60} 分に {CRASH_MOVE * 100:.0f}% 以上動いた"
            self._judge(now)

    def _judge(self, now):
        """チェーンの数で急落を決める（lock を持って呼ぶ）。"""
        # 12-24 meta：機会の警報は数えない。機会はふだんから 3 チェーンで重なり、過去 26 時間に当てはめると値動きが無くても急落が 6 回・時間の 12.8% になり、paper が止まる
        live = [c for c, t in self.moved.items() if t > now]
        if len(live) >= ALERT_CHAINS and self.crash_until < now + ALERT_SEC / 2:
            self.crash_until, self.crash_why = now + ALERT_SEC, f"{len(live)} チェーンで値段が {ALERT_SEC // 60} 分に {ALERT_MOVE * 100:.0f}% 以上動いた"

    def share(self):
        """もう 1 つの組に渡す警報（12-25：2 つに分けても、3 チェーン・2 単位で数える急落を今までどおり合わせて数える）。"""
        with self.lock:
            return {"chain_alert": {c: list(v) for c, v in self.chain_alert.items()}, "moved": dict(self.moved), "movers": dict(self.movers),
                    "crash_until": self.crash_until, "crash_why": self.crash_why}

    def learn(self, d, now):
        """もう 1 つの組の警報を合わせる。期限は長い方を残すだけなので、2 つの間で行き来しても延び続けない。"""
        top = now + ALERT_SEC
        try:
            with self.lock:
                for c, (t, w) in (d.get("chain_alert") or {}).items():
                    if self.chain_alert.get(c, (0, ""))[0] < float(t) <= top:
                        self.chain_alert[c] = (float(t), str(w))
                for mine, k in ((self.moved, "moved"), (self.movers, "movers")):
                    for n, t in (d.get(k) or {}).items():
                        if mine.get(n, 0) < float(t) <= top:
                            mine[n] = float(t)
                n = sum(1 for t in self.movers.values() if t > now)
                if n >= 2 and self.crash_until < max(self.movers.values()):
                    self.crash_until, self.crash_why = max(self.movers.values()), f"{n} 本の単位で値段が {ALERT_SEC // 60} 分に {CRASH_MOVE * 100:.0f}% 以上動いた"
                if self.crash_until < float(d.get("crash_until") or 0) <= top:
                    self.crash_until, self.crash_why = float(d["crash_until"]), str(d.get("crash_why") or "")
                self._judge(now)
        except (TypeError, ValueError, AttributeError):
            pass

    def crash(self, now):
        return self.crash_until > now

    def alert(self, chains, now):
        return self.crash(now) or any(self.chain_alert.get(c, (0, ""))[0] > now for c in chains)

    def tier(self, name, mod, chains, sb, now):
        """(段, 空ける秒数)。段は hot・normal・cool・cold。空ける秒数は、前の回の開始からこの秒数たつまで次を始めない、の意味（0 は毎ブロック）。"""
        if self.hot.get(name, 0) > now:
            return "hot", 0.0
        if not COOL or name in NO_COOL or getattr(mod, "NO_COOL", False) or self.alert(chains, now):
            return "normal", 0.0
        t = (sb or {}).get("totals") or {}
        if (sb or {}).get("fast_runs", 0) < COOL_MIN_RUNS or (sb or {}).get("had_intent") \
                or (t.get("positive_verified") or 0) > 0:
            return "normal", 0.0
        # 12-26 meta（P238）：前は、昔 1 回でも機会を数えた単位はずっと毎ブロックだった。最後の機会の時刻（opp_t）が無ければ、まだ分からないので空けない
        if (t.get("opportunities") or 0) > 0 and now - (sb.get("opp_t") or now) < OPP_KEEP_SEC:
            return "normal", 0.0
        hf = min_hf((sb or {}).get("latest"))
        if hf is not None and hf < COOL_HF:
            return "normal", 0.0
        if hf is None:
            return "cool", UNKNOWN_GAP_SEC
        return ("cold", COLD_GAP_SEC) if hf >= COLD_HF else ("cool", COOL_GAP_SEC)

    def report(self, now):
        return {"crash": self.crash(now), "why": self.crash_why if self.crash(now) else "", "until": int(self.crash_until),
                "chains": {c: w for c, (t, w) in self.chain_alert.items() if t > now}, "hot": sorted(n for n, t in self.hot.items() if t > now)}


def pct3(xs):
    x = sorted(xs)
    return {"p50": x[len(x) // 2], "p95": x[int((len(x) - 1) * 0.95)], "p99": x[int((len(x) - 1) * 0.99)], "n": len(x)} if x else None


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


def sanitize(name, unit_dir, res, explore=None):
    """step の戻り値を、こちらの paper の成績（OWN_KEYS）と探索・誤りの欄に分ける。explore は読んでおいた is_exploration の答え。"""
    res = dict(res)
    if is_exploration(name, unit_dir) if explore is None else explore:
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


def shared_executors(path=None):
    """live/ai_shared.json（{チェーン: 共有の実行契約の番地}。送る係だけが書く）。無い・壊れている時は {}。"""
    try:
        d = json.loads((path or ROOT / "live" / "ai_shared.json").read_text())
        return {str(c): str(a) for c, a in d.items() if isinstance(a, str) and len(a) == 42}
    except Exception:  # noqa: BLE001
        return {}


class Executors:
    """共有の実行契約の番地を EXEC_SEC おきに読む（12-25 meta、P227：前は本番の単位の 1 回ごとに読み直していた）。"""
    EXEC_SEC = 5.0

    def __init__(self, path=None):
        self.path, self.at, self.d = path, -1e18, {}

    def get(self, now=None):
        now = time.monotonic() if now is None else now
        if now - self.at >= self.EXEC_SEC:
            self.d, self.at = shared_executors(self.path), now
        return dict(self.d)


# 12-25 meta（P227）：qd-runner-fast は 1 プロセスの上限（1 コア）に張り付いている。何に使っているかを、動かしたまま数える（中継の cpu_sample と同じやり方）。
# 0.2 秒に 1 回、全スレッドの「いま実行している関数」を見て数えるだけ。計測だけで、動かし方には使わない。RUNNER_SAMPLE_HZ=0 で止まる。
# C の中で GIL を持ったままの処理（大きい JSON の読み書き）は少なめに出るので、そちらは成績表の state_kb・state_ms で見る
SAMPLE_HZ = float(os.environ.get("RUNNER_SAMPLE_HZ", "5"))
SAMPLE_IDLE = {("socket.py", "readinto"), ("socket.py", "create_connection"), ("ssl.py", "read"), ("ssl.py", "recv_into"), ("ssl.py", "do_handshake"),
               ("threading.py", "wait"), ("threading.py", "_wait_for_tstate_lock"), ("thread.py", "_worker"), ("connection.py", "create_connection"),
               ("runner.py", "watch"), ("runner.py", "run")}      # 番号の見張りの眠り


def sample_once(acc, me=None):
    """全スレッドの、待っていない関数（と、それを呼んだ関数）を数える。"""
    acc["n"] = acc.get("n", 0) + 1
    by = acc.setdefault("by", {})
    for tid, f in sys._current_frames().items():
        leaf = (os.path.basename(f.f_code.co_filename), f.f_code.co_name)
        if tid == me or leaf in SAMPLE_IDLE:
            continue
        b = f.f_back
        k = ":".join(leaf) + (f" < {os.path.basename(b.f_code.co_filename)}:{b.f_code.co_name}" if b is not None else "")
        by[k] = by.get(k, 0) + 1
        acc["busy"] = acc.get("busy", 0) + 1
    if len(by) > 4000:                                      # 増えすぎたら少ないものを捨てる
        for k in [k for k, v in by.items() if v <= 1]:
            del by[k]


def sample_stats(acc, top=40):
    n = acc.get("n", 0)
    return {"samples": n, "hz": SAMPLE_HZ, "busy_avg": round(acc.get("busy", 0) / n, 2) if n else None,
            "top": [[k, round(v / n, 3)] for k, v in sorted(dict(acc.get("by") or {}).items(), key=lambda x: -x[1])[:top]]}


def start_sampler(acc):
    if SAMPLE_HZ <= 0:
        return

    def loop():
        me = threading.get_ident()
        while True:
            time.sleep(1.0 / SAMPLE_HZ)
            try:
                sample_once(acc, me)
            except Exception:  # noqa: BLE001  数えるだけの係なので、何があっても単位は止めない
                pass
    threading.Thread(target=loop, daemon=True, name="cpu-sample").start()


# 12-25 meta（P227 の計測の答え）：cpu_sample の上から 3 番目が requests の get_netrc_auth だった。requests.post は 1 回ごとに ~/.netrc・~/_netrc が
# あるかと、プロキシの環境変数を探し直す。ファイルを見るたびに GIL を手放して取り直すので、スレッドが混んでいると CPU の時間より長く待つ。
# 中継（rpc_relay.py）は 12-22 に同じ理由で止めてある。設定が 1 つでもあれば何も変えない（起動時に 1 回だけ見る）。
REQUESTS_ENV = ("http_proxy", "https_proxy", "all_proxy", "requests_ca_bundle", "curl_ca_bundle", "netrc")


def skip_env_lookup(env=None, home=None):
    """requests が呼び出しごとに設定を探し直すのをやめる。やめたら True、設定がある・requests が無いときは False。"""
    env = os.environ if env is None else env
    if any(v and k.lower() in REQUESTS_ENV for k, v in env.items()):
        return False
    try:
        home = Path.home() if home is None else Path(home)
        if any((home / f).exists() for f in (".netrc", "_netrc")):
            return False
        import requests
    except Exception:  # noqa: BLE001
        return False
    init = requests.Session.__init__
    if not getattr(init, "no_env", False):
        def quick(self, *a, **k):
            init(self, *a, **k)
            self.trust_env = False
        quick.no_env = True
        requests.Session.__init__ = quick
    return True


def main():
    lower_priority()
    no_env = skip_env_lookup()
    sampled = {}
    start_sampler(sampled)
    board = load_board()
    units, mtimes, next_run, running = {}, {}, {}, set()
    pool = ThreadPoolExecutor(max_workers=WORKERS)
    fast_pool = ThreadPoolExecutor(max_workers=FAST_WORKERS)
    heads = Heads()
    heads.start()
    fast, last_heads, last_start = {}, {}, {}
    pace, tiers, start_ms, crash_since = Pace(), {}, [], [0.0]
    last_scan = 0
    executors = Executors()
    # 12-25：組 1 は組 2 だけを見る。組 2 は誰にも譲らない（受け持つのは自分の割り当てだけ）。paper の runner は両方を見る
    other = Elsewheres([FAST2_OUT] if FAST_ONLY and FAST_GROUP == 1 else [] if FAST_ONLY else [FAST_OUT, FAST2_OUT])
    away, last_away, took_in = frozenset(), 0, pulled()
    own = Own() if ONLY or FAST_ONLY else None      # qd-runner（ubuntu で動く 12 本。本番の単位は無い）はロックを使わない
    split, gone, tick, shared_was = read_split(), 0, [time.time()], None
    old_peers = [FAST_OUT, SEED] if FAST_ONLY and FAST_GROUP == 2 else []

    def mine(name):
        """この本番の単位を、このプロセスが受け持つか。"""
        if FAST_GROUP == 2:
            return not old_peers and in_group2(fast.get(name), split, name)
        return name not in away

    def give_back():
        """受け持ちでなくなった単位を、動いていないものから手放す。"""
        for n in [n for n in own.held if n not in running and not (n in fast and n in units and mine(n))]:
            own.drop(n, board.get(n))

    if FAST_ONLY:
        def stall():
            while time.time() - tick[0] < STALL_SEC:
                time.sleep(min(5, STALL_SEC / 4))
            os._exit(3)                           # systemd が入れ直す
        threading.Thread(target=stall, daemon=True, name="stall").start()

    def run(name):
        u = units[name]
        sb = board.setdefault(name, {"runs": 0, "fail_streak": 0, "paused_until": 0, "totals": {}, "latest": {}})
        statef = u["dir"] / "state.json"
        s0 = time.thread_time()
        try:
            st = json.loads(statef.read_text()) if statef.exists() else {}
        except Exception:  # noqa: BLE001
            st = {}
        t0, c0 = time.time(), time.thread_time()
        load_ms = (c0 - s0) * 1000
        seen0 = {c: heads.seen.get(c) for c in fast.get(name, ())}
        if name in fast:
            # 12-24：bot 間で安全に分けられる読み取り（runner がもう知っている最新ブロックと警報）を、単位のモジュールに置く。
            # 使うかどうかは単位しだい（globals().get("RUNNER_CTX")）。import は要らず、state にも入れない（自己完結の決まりは同じ）
            u["mod"].RUNNER_CTX = {"heads": {c: heads.h.get(c) for c in fast[name]}, "head_seen": seen0,
                                   "alert": pace.alert(fast[name], t0), "crash": pace.crash(t0),
                                   "gap": pace.tier(name, u["mod"], fast[name], sb, t0)[1],      # 空ける秒数。1 回の中で見続ける単位が使う（P237）
                                   "executors": executors.get()}      # 共有の実行契約の番地（手順の中に自分の番地が要る単位のため）
            late = [t0 - v for v in seen0.values() if v]
            if late:
                start_ms.append(round(min(late) * 1000))
                del start_ms[:-2000]
        try:
            res = sanitize(name, u["dir"], u["mod"].step(st) or {}, u.get("explore"))
            if other.taken(name, time.time()):
                return              # 動かしている間に qd-runner-fast へ移った：状態も依頼も上書きしない
            early = name in fast and bool(res.get("intents"))
            if early:      # 12-26：中身のある依頼は、状態の保存（数百 KB）より先に書く。送る係が待つ時間を減らす
                write_intents(name, res, time.time(), {c: heads.h.get(c) for c in fast[name]}, {"t0": round(t0, 3), "head_seen": seen0})
            s1 = time.thread_time()
            blob = json.dumps(st)
            write_state(statef, blob)
            state_ms = load_ms + (time.thread_time() - s1) * 1000      # 状態の読み書きの CPU。この間は GIL を持つので、ほかの単位も止まる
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
                sb["state_kb"] = round(len(blob) / 1024, 1)
                sb["state_ms"] = round(0.9 * sb.get("state_ms", state_ms) + 0.1 * state_ms, 1)
            if name in fast:
                if not early:
                    write_intents(name, res, time.time(), {c: heads.h.get(c) for c in fast[name]}, {"t0": round(t0, 3), "head_seen": seen0})
                pace.note(name, fast[name], res, time.time())
                with lock:
                    sb["fast"] = 1
                    sb["fast_runs"] = sb.get("fast_runs", 0) + 1
                    if res.get("intents"):
                        sb["had_intent"] = 1
                    if _num(res, "opportunities") > 0 or (sb["totals"].get("opportunities") and "opp_t" not in sb):
                        sb["opp_t"] = int(t0)       # 最後に機会を数えた時刻（P238）。記録が無い単位は、いまから数え始める
        except Exception as e:  # noqa: BLE001
            with lock:
                sb["fail_streak"] += 1
                sb["last_error"] = f"{type(e).__name__}: {str(e)[:200]}"
                sb["last_trace"] = traceback.format_exc()[-600:]
                if sb["fail_streak"] >= 10:
                    sb["paused_until"] = int(time.time() + 3600)
                    sb["fail_streak"] = 0
        finally:
            if own and not FAST_ONLY:             # paper の runner は 1 回ごとに手放す（本番に移った単位を、qd-runner-fast がすぐ取れる）
                own.drop(name, board.get(name) if name in fast else None)
            running.discard(name)

    def may_run(name):
        """ロックを取れたときだけ動かす。初めて取った本番の単位は、前の持ち主の成績から続ける。"""
        if own is None or name in own.held:
            return True
        if not own.take(name):
            return False
        if name in fast:
            with lock:
                got = more_runs(board.get(name), own.left(name))
                if got:
                    board[name] = got
        return True

    while True:
        now = tick[0] = time.time()
        if FAST_ONLY and FAST_GROUP == 2 and now - last_away >= 1:
            new = read_split()
            gone = gone + 1 if new == "gone" else 0
            if gone >= 2:                         # 組分けごと無くなった（コミットを戻した）：古い版の qd-runner-fast が全部を動かし始める前に、すぐ終わる
                os._exit(0)
            split = new if isinstance(new, frozenset) else split
            if old_peers:
                old_peers = [f for f in old_peers if runs_without_locks(f, now)]
                last_scan = last_scan if old_peers else 0
        if now - last_scan > SCAN_SEC:
            last_scan = now
            fast = fast_units() or (fast if FAST_ONLY else {})      # 書きかけで読めない回に、本番の単位を手放さない
            away = other.refresh(now)
            seed = None
            pick = only_units()
            for f in sorted(BOTS.glob("*/unit.py")):
                name, m = f.parent.name, f.stat().st_mtime
                if pick and name not in pick:
                    continue
                if (ONLY and not name.startswith(ONLY)) or (not ONLY and SKIP and name.startswith(SKIP)):
                    continue
                if (f.parent / "DISABLED").exists() and not is_research(f.parent):
                    continue
                if FAST_ONLY and (name not in fast or is_research(f.parent) or not mine(name)):
                    continue
                if FAST_ONLY and name not in units:                 # 初めて受け持つ：今までの累計を引き継ぐ
                    seed = load_board(SEED) if seed is None else seed      # 直前の持ち主の分は、ロックを取った時にもう 1 度合わせる（may_run）
                    if more_runs(board.get(name), seed.get(name)):
                        board[name] = more_runs(board.get(name), seed.get(name))
                if mtimes.get(name) == m:
                    units[name]["explore"] = is_exploration(name, f.parent)      # 1 分に 1 回だけ読む（前は 1 回動かすごと）
                    continue
                try:
                    units[name] = {"mod": load_unit(f), "dir": f.parent, "research": is_research(f.parent),
                                   "explore": is_exploration(name, f.parent)}
                    mtimes[name] = m
                    next_run.setdefault(name, now + (stagger(name, RESEARCH_INTERVAL_SEC) if units[name]["research"]
                                                     else HANDOVER_SEC if FAST_ONLY else 0))
                except Exception as e:  # noqa: BLE001
                    board.setdefault(name, {"runs": 0, "fail_streak": 0, "paused_until": 0, "totals": {}, "latest": {}})
                    board[name]["load_error"] = f"{type(e).__name__}: {str(e)[:200]}"
            for name in [n for n in units if not (BOTS / n / "unit.py").exists() or (pick and n not in pick)
                         or ((BOTS / n / "DISABLED").exists() and not is_research(BOTS / n))
                         or units[n].get("research") != is_research(BOTS / n)
                         or (FAST_ONLY and (n not in fast or not mine(n)))]:
                if name in running:               # 動いている間は外さない（次の見直しで外す）
                    continue
                units.pop(name)
                mtimes.pop(name, None)
            heads.chains = watch_chains(fast, units, mine)
            with lock:
                for name in (() if FAST_ONLY else away):            # 成績表は 1 枚のまま：qd-runner-fast・fast2 の成績を写す
                    if other.board.get(name):
                        board[name] = more_runs(board.get(name), other.board[name])
                rep = {"updated": int(now), "units": len(units),
                       "active": sum(1 for n in units if getattr(units[n]["mod"], "ENABLED", True)),
                       "only": sorted(pick),      # 12-26：絞り込み（live/only_units.txt）が効いているかを外から確かめる
                       "board": {n: board[n] for n in units if n in board} if FAST_ONLY else board}
                if own:                           # 12-25：ロックを使う版の印。held＝いま持っている本番の単位、waiting＝受け持ちなのに取れていない単位
                    rep["locks"], rep["own_error"] = 1, own.error
                if FAST_ONLY:
                    rep["group"], rep["held"] = FAST_GROUP, sorted(own.held)
                    rep["waiting"] = sorted(n for n in units if n not in own.held and getattr(units[n]["mod"], "ENABLED", True))
                    rep["serving"] = sorted(n for n in units if getattr(units[n]["mod"], "ENABLED", True))
                if fast:      # 12-24 計測と警報：段ごとの本数・ブロックに気づいてから動かし始めるまで・見張りの回数。alert は paper の runner が読む
                    al = pace.report(now)
                    crash_since[0] = (crash_since[0] or now) if al["crash"] else 0.0
                    al["since"] = int(crash_since[0])
                    rep["alert"] = al
                    rep["tiers"] = {k: sum(1 for v in tiers.values() if v == k) for k in ("hot", "normal", "cool", "cold")}
                    rep["start_ms"] = pct3(start_ms)
                    rep["cpu_sample"] = sample_stats(sampled)
                    rep["no_env"] = no_env
                    rep["heads"] = {c: {"block_sec": round(heads.block_sec[c], 3) if c in heads.block_sec else None, "polls": heads.polls.get(c, 0)}
                                    for c in sorted(heads.chains)}
                    for n, k in tiers.items():
                        if n in board:
                            board[n]["tier"] = k
                write_board(OUT, rep)
        if now - last_away >= 1:
            if pulled() != took_in:
                took_in, last_scan = pulled(), 0
            last_away, was = now, away
            away = other.refresh(now)
            if away != was or (FAST_GROUP == 2 and FAST_ONLY):
                heads.chains = watch_chains(fast, units, mine)
            if FAST_ONLY:
                if away != was:                   # 組 2 が止まった・戻った：次の見直しを待たずに読み込み、成績表を書く
                    last_scan = 0
                give_back()
                sh = pace.share()                 # 警報はもう 1 つの組と分け合う（変わったときだけ書く）
                try:
                    if sh != shared_was:
                        write_board(own.dir / f"alert-{FAST_GROUP}.json", sh)
                        shared_was = sh
                    pace.learn(json.loads((own.dir / f"alert-{3 - FAST_GROUP}.json").read_text()), now)
                except (OSError, ValueError):
                    pass
        hold = not FAST_ONLY and other.crash(now)      # 急落の間、paper の回は始めない（本番の単位は qd-runner-fast が動かす）
        keep = crash_keep() if hold else frozenset()      # 審査済みでまだ置かれていない単位だけは動かし続ける
        order = list(units.items())
        if fast:      # 熱い単位（機会・依頼が出たばかり）から先に動かす。同時に動かせる本数が足りないときに効く
            order.sort(key=lambda x: 0 if pace.hot.get(x[0], 0) > now else 1)
        for name, u in order:
            if not getattr(u["mod"], "ENABLED", True) or name in running or now < next_run.get(name, 0):
                continue
            if board.get(name, {}).get("paused_until", 0) > now:
                continue
            if name in away and not u.get("research"):
                continue
            if FAST_ONLY and not mine(name):
                continue
            if name in fast and not u.get("research"):
                tiers[name], gap = pace.tier(name, u["mod"], fast[name], board.get(name), now)
                if gap and now - last_start.get(name, 0) < gap:
                    # 空けている間に来たブロックは「もう見た」ことにする：空け終わった後の最初の新しいブロックで動かす（ブロックの途中で動かさない）
                    last_heads[name] = {c: heads.h.get(c, -1) for c in fast[name]}
                    continue
                if not fast_due(fast[name], heads.h, last_heads.get(name, {}), last_start.get(name, 0), now):
                    continue
                if not may_run(name):
                    continue
                last_heads[name] = {c: heads.h.get(c, -1) for c in fast[name]}
                last_start[name] = now
                running.add(name)
                fast_pool.submit(run, name)
                continue
            if hold and (name not in keep or u.get("research")):
                continue
            if u.get("research"):
                if sum(1 for n in running if units.get(n, {}).get("research")) >= RESEARCH_WORKERS:
                    continue
                if not may_run(name):
                    continue
                next_run[name] = now + max(RESEARCH_INTERVAL_SEC, int(getattr(u["mod"], "INTERVAL_SEC", 300)))
                running.add(name)
                pool.submit(run, name)
                continue
            if not may_run(name):
                continue
            next_run[name] = now + max(30, int(getattr(u["mod"], "INTERVAL_SEC", 300)))
            running.add(name)
            pool.submit(run, name)
        if fast:      # 12-24：新しいブロックに気づいたらすぐ起きる（前は 0.05 秒おきに見るだけ＝平均 25 ms 遅い）。何も無ければ前と同じ 0.05 秒
            heads.event.wait(0.05)
            heads.event.clear()
        else:
            time.sleep(1)


if __name__ == "__main__":
    main()
