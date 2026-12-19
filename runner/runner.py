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
def merge(sb, res):
    """1 回分の成績（sanitize 済み）を単位の成績表に足す。"""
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


def load_board():
    """前回の成績表を読む。以前の版は {"board": {...}} を入れ子で重ねて保存していたので、すべての層から単位の成績を拾う。"""
    if not OUT.exists():
        return {}
    try:
        d = json.loads(OUT.read_text())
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


def main():
    board = load_board()
    units, mtimes, next_run, running = {}, {}, {}, set()
    pool = ThreadPoolExecutor(max_workers=WORKERS)
    last_scan = 0

    def run(name):
        u = units[name]
        sb = board.setdefault(name, {"runs": 0, "fail_streak": 0, "paused_until": 0, "totals": {}, "latest": {}})
        statef = u["dir"] / "state.json"
        try:
            st = json.loads(statef.read_text()) if statef.exists() else {}
        except Exception:  # noqa: BLE001
            st = {}
        t0 = time.time()
        try:
            res = sanitize(name, u["dir"], u["mod"].step(st) or {})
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
        if now - last_scan > 60:
            last_scan = now
            for f in sorted(BOTS.glob("*/unit.py")):
                name, m = f.parent.name, f.stat().st_mtime
                if (ONLY and not name.startswith(ONLY)) or (not ONLY and SKIP and name.startswith(SKIP)):
                    continue
                if (f.parent / "DISABLED").exists() and not is_research(f.parent):
                    continue
                if mtimes.get(name) == m:
                    continue
                try:
                    units[name] = {"mod": load_unit(f), "dir": f.parent, "research": is_research(f.parent)}
                    mtimes[name] = m
                    next_run.setdefault(name, now + (stagger(name, RESEARCH_INTERVAL_SEC) if units[name]["research"] else 0))
                except Exception as e:  # noqa: BLE001
                    board.setdefault(name, {"runs": 0, "fail_streak": 0, "paused_until": 0, "totals": {}, "latest": {}})
                    board[name]["load_error"] = f"{type(e).__name__}: {str(e)[:200]}"
            for name in [n for n in units if not (BOTS / n / "unit.py").exists()
                         or ((BOTS / n / "DISABLED").exists() and not is_research(BOTS / n))
                         or units[n].get("research") != is_research(BOTS / n)]:
                units.pop(name)
                mtimes.pop(name, None)
            with lock:
                OUT.write_text(json.dumps({"updated": int(now), "units": len(units),
                                           "active": sum(1 for n in units if getattr(units[n]["mod"], "ENABLED", True)),
                                           "board": board}, indent=1))
        for name, u in list(units.items()):
            if not getattr(u["mod"], "ENABLED", True) or name in running or now < next_run.get(name, 0):
                continue
            if board.get(name, {}).get("paused_until", 0) > now:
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
        time.sleep(1)


if __name__ == "__main__":
    main()
