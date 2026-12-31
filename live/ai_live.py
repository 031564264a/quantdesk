#!/usr/bin/env python3
"""AI（Astra などの作り手）が作った本番用 bot を、機械の関門で調べてデプロイし、依頼を送る（12-16 22:35 オーナー決定 A）。

あいかわさんと同じく「試算でプラスなら AI の bot をそのまま本番に出す」。ただし AI のコードには署名の鍵を触らせない：
  - AI の単位（bots/cx_*/ など、qdbot で動き AWS に届かない）は、本番用の契約のソース live/Contract.sol と live/live.yaml を持ち、
    step の戻り値に intents（依頼：{"chain", "data", "why"}）を書くだけ。宛先（to）は書けない。
  - このプログラム（Opus が書いた固定のもの）が：
      gate     … 機械の関門（ソースの静的検査・サーバーでのコンパイル・審査済みか paper の試算のプラス・guarantor）。置く時も送る時も通る
      deploy   … 関門を通った単位の契約をデプロイ（KMS で署名。12-19・12-22 オーナー指示で、回数とチェーンの一覧では絞らない）。
                  試算のプラスがまだ無いのに置くのは、見込みの票が通った単位と、いま動いている単位だけ（12-31 オーナー決定。no_ticket）
      execute  … 依頼を調べて送る（宛先は自分がデプロイした契約だけ・value 0・選べる関数は live.yaml の entry だけ・
                  直前の eth_call が成功・ガス代が x_per_tx_usd 以下・1 日の損失 n_daily_loss_usd 以下・停止スイッチ）
  - 入口のスイッチ /etc/quantdesk/AUTO_RELEASE（オーナー）が無ければ何もしない。limits.yaml・入金・KILL はオーナーのまま。
失っても上限は limits.yaml の範囲（1 回・1 日・合計の額はその表）。契約は資金を持たない形（フラッシュローン、利益はその取引の中で owner へ）を関門で求める。
"""
import contextlib
import copy
import functools
import hashlib
import importlib.util
import itertools
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

try:
    import fcntl
except ImportError:                          # 手元の Windows（テスト）には無い
    fcntl = None
try:
    from live import comet_wait, early, feed_burst, moon_timed
except ImportError:                          # python live/ai_live.py として動くとき
    import comet_wait
    import early
    import feed_burst
    import moon_timed

ROOT = Path(__file__).resolve().parents[1]
ETC = Path("/etc/quantdesk")
SWITCH, KILL = ETC / "AUTO_RELEASE", ETC / "KILL"
KMS_ENV = ETC / "liq_flash_l2.env"          # KMS_KEY_ID（キー ID は公開情報。鍵の値ではない）
OWNER = os.environ.get("KMS_ADDRESS", "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3")
RELAY = "http://127.0.0.1:8545/live/"
HDR = {"X-QD-Caller": "ai_live", "X-QD-Fresh": "1"}
# 12-20（要因 1「利益の 8 割は同じブロックで取られる」）：単位の依頼を拾う間隔 5 秒 → 1 秒（12-17 に 20 → 5 秒）。
# 依頼が無い回はファイルを読むだけで RPC を使わない。単位そのものは runner の最短 30 秒ごとなので、同じブロックには届かない
EXEC_POLL_SEC = float(os.environ.get("QD_AI_EXEC_POLL_SEC", "1"))
EXEC_WATCH_SEC = 0.01                         # 依頼のフォルダを見る間隔（inotify が使えるときは、その知らせでもっと早く起きる）
REG = ROOT / "live" / "ai_deployed.json"     # {単位: {チェーン: 契約}}（このプログラムだけが書く）
LEDGER = ROOT / "live" / "ai_ledger.json"
# 12-24 オーナー指示（「1 市場＝1 bot＝1 契約でなくてよい。複数掛け持つように」「2 で」）：共有の実行契約。チェーンごとに 1 つだけ置き、
# live.yaml に shared: executor と書いた単位は、自分の契約を置かずにこれを使う（手順だけを依頼で渡す）。置くのは最初の 1 回だけ。
# 守りは同じ：run は owner だけ・利益が minProfit 増えなければ取り消し・送る前の試算と閉じ込めの確認・金額の上限・停止スイッチ。
# 共有の契約そのものは、審査の一覧（ai_reviewed.json）の "_shared_executor" に今の版の sha256 が載っているときだけ使う。
SHARED_SRC = ROOT / "live" / "shared" / "Executor.sol"
SHARED_REG = ROOT / "live" / "ai_shared.json"   # {チェーン: 共有の契約}（このプログラムだけが書く）
SHARED_KEY = "_shared_executor"
OUT = ROOT / "wiki" / "status" / "ai_live.json"
PRIV = ROOT / "live" / "ai_private.json"     # 非公開の口に出して、結果を待っている取引（execute だけが書く）
SB = [ROOT / "runner" / "scoreboard_ds.json", ROOT / "runner" / "scoreboard.json"]
# 12-19 23:35 オーナー指示「1 日 3 回のデプロイ上限は無くしてください」：0＝回数の上限なし。費用の上限（1 回・1 日の n_daily_loss_usd）は残る
MAX_DEPLOYS_PER_DAY = 0
INTENT_MAX_AGE = 90                           # 依頼が古すぎれば送らない（秒）。12-17 02:17：30 秒ごとの単位に合わせて短く
# 12-23 オーナー指示（fb_peg_frxusd_eth の改善）：非公開の口（中継の qd_sendPrivate）だけに送る単位。失敗してもガス代がかからない
PRIVATE = {"fb_peg_frxusd_eth": "ethereum", "fb_peg_frxusd_v4_eth": "ethereum",
           "fb_redeem_yamato_eth": "ethereum",       # 同じ理由（12-05 は 2 者が同じ償還を取り合った）
           "fb_keeper_fxusd_eth": "ethereum",        # 12-23 18:35 稼ぎ手：開いたブロックの中で取られることが多い。先に取られても損 0 にする（公開の口には出さない）
           "fb_liq_midnight_eth": "ethereum",         # 12-23 17:40：期限（12-26 00:00 JST）の直後は先着。先に取られても損 0 にする
           "fb_keeper_fxusd_bid_eth": "ethereum",    # 12-23 19:10 稼ぎ手：fb_keeper_fxusd_eth の、利益から作り手に払う版（審査前）
           "fb_liq_monolith_eth": "ethereum",        # 12-23 20:55 稼ぎ手：相手は割れて 0〜3 ブロックで取る。先に取られても損 0 にする（審査前）
           "fb_keeper_thusd_eth": "ethereum",        # 12-25 16:10 判定役：相手は割れて 0〜1 ブロックで取る。先に取られても損 0 にする
           "fb_liq_crvusd_mint_eth": "ethereum",     # 12-25 17:10 判定役：作り手に払う額の競り。先に取られても損 0 にする（審査で見送り中。試算のプラスで置かれた時のため）
           "fb_liq_fluid_eth": "ethereum",           # 12-24 10:35 稼ぎ手：黒字の窓は 1 ブロックだけで取り合い。先に取られても損 0 にする（審査前）
           "fb_liq_aave4_eth": "ethereum",           # 12-24 10:20 稼ぎ手：取れるのは割れた次のブロックだけで取り合い。先に取られても損 0 にする（審査前）
           "fb_redeem_etherfi_eth": "ethereum",      # 12-24 11:30 稼ぎ手：窓の多くは開いた次のブロックまでに取られる。先に取られても損 0 にする（審査前）
           "fb_redeem_reth_eth": "ethereum",         # 12-25 稼ぎ手：窓が開いた直後は取り合いの見込み。先に取られても損 0 にする（審査前）
           "fb_liq_aave4_weeth_eth": "ethereum",     # 12-24 11:25 稼ぎ手：fb_liq_aave4_eth と同じ理由（審査前）
           "fb_liq_aave4_ethena_eth": "ethereum",    # 12-24 11:40 稼ぎ手：fb_liq_aave4_eth と同じ理由（審査前）
           "fb_liq_aave4_xaut_eth": "ethereum",      # 12-24 12:20 稼ぎ手：fb_liq_aave4_eth と同じ理由（審査前）
           "fb_liq_morpho_eth": "ethereum",          # 12-24 17:48 稼ぎ手：急落の日は十数者の取り合い。先に取られても損 0 にし、売りを挟まれないよう公開の口に出さない（審査前）
           "fb_keeper_curve_fees_eth": "ethereum",   # 12-24 17:00 判定役：溜まった次のブロックで取り合い。先に取られても損 0 にする
           "fb_keeper_cooler_eth": "ethereum",       # 12-24 17:00 判定役：gOHM を売る下限が試算の半分なので、売りを挟まれないよう公開の口に出さない
           "fb_liq_euler_eth": "ethereum",           # 12-25 10:05 稼ぎ手：値下がりの日は取り合い。先に取られても損 0 にし、売りを挟まれないよう公開の口に出さない（審査前）
           "fb_liq_comp2_main_eth": "ethereum",      # 12-25 10:25 稼ぎ手：値下がりの日は 20 者の取り合い。先に取られても損 0 にし、売りを挟まれないよう公開の口に出さない（審査前）
           "fb_liq_venus_eth": "ethereum",           # 12-25 10:32 稼ぎ手：値下がりの日は 6 者の取り合い。先に取られても損 0 にし、売りを挟まれないよう公開の口に出さない（審査前）
           "fb_liq_revert_eth": "ethereum",          # 12-25 15:00 判定役：10 秒おきに出し直す（回数の上限なし）。空振りの損を 0 にし、売りを挟まれないよう公開の口に出さない
           "fb_liq_midnight_bid_eth": "ethereum"}     # 12-23 19:08 稼ぎ手：上と同じ。契約の中で利益から作り手に払う版（審査前）
SKIPS_PER_UNIT, SKIPS_MAX = 20, 200           # 送らなかった理由の記録の数（note_skips）
PRIVATE_GAP = 10                              # 同じ番号（nonce）で新しいブロックごとに出し直す。入るのは 1 本だけ
PRIVATE_KEEP = 330                            # 送り先は 25 ブロック（約 5 分）試して捨てる。この秒数が過ぎて受領書が無ければ「入らなかった・損 0」
PRIVATE_PAY = 0.95                            # ガス代（チップ込み）に払ってよいのは受け取る額のここまで
PRIVATE_BID = 0.9                             # 残る利益のうち、作り手へのチップに回す割合。12-23 09:10：0.5 では 20 本出して 0 本。相手は約 98.6% を払う（失敗の損は 0）
SEND_GAP = 60                                 # 同じ単位の送信の間隔（秒）
# 12-23 19:20 稼ぎ手：成功した後の間隔だけを短くする単位（秒）。取り消しになったら、今までどおり SEND_GAP だけ休む（空振りのガス代は増えない）。
# 11-27 の Base の Midnight は、期限の 60〜120 秒後の 60 秒で 97 件が清算された。60 秒に 1 本では、最初の 1 本の残りを全部逃す
# 12-26 オーナー指示「小口の方は、最速で」：12-05 の値下がりでは 1 分に何件も並んだ。60 秒に 1 本では残りを全部逃すので、Moonwell の 2 単位も足す
# 12-30：清算の単位は全部、成功した後は 3 秒。急落の日は同じ市場で何件も続けて割れる（12-05 の Avalanche は 1 分に 5 件）。60 秒に 1 本では残りを全部逃す。
# 取り消し・受領書なしの後は、今までどおり SEND_GAP だけ休む（apply_result）。同じチェーンは結果が出るまで 1 本ずつなのも変わらない
SEND_GAP_LIQ = 3
SEND_GAP_OK = {"fb_liq_midnight_base": 3, "fb_liq_moonwell_base": 3, "fb_liq_moonwell_split_base": 3, "fb_liq_moonwell_early_base": 3,
               "fb_auction_comet_multi": 3,      # 12-30：Compound の割引買い。急落の日は、分けて買う方が多く残る（notes/2026-12-30-2330-comet-discount.md）
               "fb_sweep_comet": 1, "fb_sweep_comet_arb": 1}      # 12-31：その作り直し（Base と、2027-01-01 に分けた Arbitrum）。12-05 の Arbitrum の山の再現で、間隔 3 秒 5,450 ドル・1 秒 6,512 ドル
# 12-30 オーナー指示「利益が最大化する方法をお願いします」：取り消しの後の休み（SEND_GAP）の間でも、次の依頼の純益の見込みが「その取り消しで払ったガス代 × BAD_MUL」以上なら待たない。
# 01-31 の Optimism の Compound では、0.003 ドルの取り消し 1 回の後の 60 秒で、約 850 ドルを取り逃していた（再現）。続けて BAD_MAX 回取り消されたら、今までどおり休む。
# 送る前の確認（試算・閉じ込め・値段）と、1 回・1 日の上限は変わらない。自分の入札を持つ Moonwell（EV_UNITS）と、結果が分からない（受領書なし）ときは、今までどおり休む
BAD_MUL, BAD_MAX, BAD_FORGET = 20, 4, 600
# 12-31（2 つ目の監査の 4.2）：いつもの道で送る単位 1 本の、その日（UTC）の損（ガス代 − 受け取り）の上限。1 日の枠 n_daily_loss_usd は全部の bot で
# 分け合うのに、1 本ごとの枠が無く、1 本の失敗の繰り返しが、急落の日にいちばん稼ぐ bot の分まで使い切れた。時刻に合わせる道（feed_burst・moon_timed）には
# もう同じ 3 ドルの枠がある。依頼に書いた純益がその損の BAD_MUL 倍以上なら送る（急落の大きい機会を、朝の小さい取り消しで逃さない）。
UNIT_DAY_USD = 3.0
# 12-31：1 日の枠 n_daily_loss_usd のうち、小さい送信が使ってよい割合（(線, 割合)）。純益が線（ドル）にも、費用の線（倍）にも届かないものだけに掛ける。
# 枠には成功した送信のガス代も入るので、急落の日は小口が先に使い切ると、その後の大口を 1 日じゅう出せない（値は live/bots/liq_flash_l2/bot.py の DAY_PART と同じ）。
# 費用が枠の DAY_TINY 以下（20 ドルの枠なら 2 セント）のものは、何本出しても枠を使い切らないので止めない。合計の上限は変えない。
DAY_PART, DAY_TINY = ((30.0, 0.25), (100.0, 0.75)), 0.001
_BAD, _FREE = {}, {}                          # 単位 → (続けて取り消された数, 最後の取り消しのガス代（ドル）, その時刻) ／ 単位 → 最後に成功した送信の時刻
SOLC_VERSION = "0.8.24"
GUARANTORS = {"atomic_revert", "flashloan_revert"}
CALLBACKS = {"uniswapV3SwapCallback", "pancakeV3SwapCallback", "algebraSwapCallback", "executeOperation", "onMorphoFlashLoan", "onMorphoLiquidate",
             "receiveFlashLoan", "uniswapV3FlashCallback", "onFlashLoan", "hook", "uniswapV2Call", "callFunction",
             # 12-22 paper-judge：Cronos の VVS v3（中身は uniswapV3 と同じ形。呼び出し元の確かめは下の静的検査が今までどおり求める）
             "vvsV3FlashCallback", "vvsV3SwapCallback",
             # 12-23 paper-judge：Flare の Enosys（中身は uniswapV3SwapCallback と同じ形。呼び出し元の確かめは下の静的検査が求める）
             "enosysdexV3SwapCallback",
             # 12-23 paper-judge：Mantle の Agni・FusionX・Butter（中身は uniswapV3SwapCallback と同じ形。同上）
             "agniSwapCallback", "fusionXV3SwapCallback", "butterSwapCallback",
             # 12-22 paper-judge：Silo v1 の silo が必ず呼び返す名前（変えられない）
             "siloLiquidationCallback",
             # 12-23 05:00 paper-judge：Reserve の Folio の競売（bidCallback）と Uniswap v4 の PoolManager（unlockCallback）が必ず呼び返す名前（変えられない。
             # 呼び出し元の確かめは静的検査が今までどおり求める）
             "bidCallback", "unlockCallback",
             # 12-23 17:00 paper-judge：Morpho の PreLiquidation が必ず呼び返す名前（変えられない。呼び出し元の確かめは静的検査が今までどおり求める）
             "onPreLiquidate",
             # 12-23 20:00 paper-judge：PancakeSwap v3 のプールの flash が必ず呼び返す名前（変えられない。中身は uniswapV3FlashCallback と同じ形。同上）
             "pancakeV3FlashCallback",
             # 12-23 22:00 paper-judge：Sei の DragonSwap と工場 0x0596a046 のプールが必ず呼び返す名前（変えられない。中身は uniswapV3SwapCallback と同じ形。同上）
             "dragonswapV2SwapCallback", "xeiV3SwapCallback",
             # 12-23 10:00 paper-judge：Dolomite の DolomiteMargin が売り手の役に必ず呼び返す名前（変えられない。同上）
             "exchange"}
BANNED = [r"selfdestruct", r"delegatecall", r"tx\.origin", r"\bcreate2?\s*\(", r"assembly\s*\{[^}]*\bcall\b"]


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def jst(t=None):
    return time.strftime("%Y-%m-%d %H:%M JST", time.gmtime((t or time.time()) + 9 * 3600))


def load_limits():
    out = {}
    for line in (ROOT / "live" / "limits.yaml").read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith("{"):
            out[k.strip()] = {a.strip(): float(b) for a, b in (p.split(":") for p in v.strip("{}").split(",") if ":" in p)}
        elif v:
            try:
                out[k.strip()] = float(v)
            except ValueError:
                out[k.strip()] = v
    return out


def load_yaml_flat(p):
    out = {}
    for line in Path(p).read_text().splitlines():
        line = line.split("#", 1)[0].rstrip()
        m = re.match(r"^([\w-]+):\s*(.*)$", line)      # 12-22：チェーン名に - が入る（args_kaia-mainnet）
        if m:
            v = m.group(2).strip()
            if v.startswith("["):
                v = [x.strip().strip("'\"") for x in v.strip("[]").split(",") if x.strip()]
            out[m.group(1)] = v
    return out


def jload(p, default):
    try:
        return json.loads(Path(p).read_text())
    except Exception:  # noqa: BLE001
        return default


def jsave(p, d):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(d, indent=1, ensure_ascii=False))


def jload_strict(p):
    """お金に関わる控え（帳簿・契約の一覧）の読み取り。無ければ {}。あるのに読めなければ例外（空とみなすと 1 日の損失の数えが 0 に戻る）。12-22 meta P132"""
    p = Path(p)
    for i in range(5):
        if not p.exists():
            return {}
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except (OSError, ValueError):
            pass
        time.sleep(0.05 * (i + 1))
    raise RuntimeError(f"{p.name} が読めない。何も送らない")


def jsave_atomic(p, d):
    """別のファイルに書いてから入れ替える（読む側に書きかけを見せない）。"""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


_LEDGER_LOCK = threading.Lock()               # execute と burst（別スレッド）が同時に書かない


@contextlib.contextmanager
def ledger_file_lock(wait=2.0):
    """デプロイ（別のプログラム）と送る係が、同じ瞬間に帳簿を読んで書かないための鍵（12-29 の審査の指摘。前は、重なると片方の足し算が消えた）。
    鍵のファイルが開けない・wait 秒待っても空かない時は、前と同じく鍵なしで書く（書かないと、損の記録が残らない方が危ない）。"""
    f = None
    try:
        if fcntl:
            f, end = open(LEDGER.with_name(LEDGER.name + ".lock"), "a"), time.monotonic() + wait
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > end:
                        break
                    time.sleep(0.005)
    except OSError:
        pass
    try:
        yield
    finally:
        if f:
            f.close()      # 閉じると鍵も外れる（途中で落ちても残らない）


def save_ledger(led, before):
    with _LEDGER_LOCK, ledger_file_lock():
        _save_ledger(led, before)


def _save_ledger(led, before):
    """読んだ時（before）からの増分だけを、今の帳簿に足して書く。deploy と execute は別のプログラムなので、相手の分を消さない。変わらなければ書かない。"""
    if led == before:
        return
    cur = jload_strict(LEDGER)
    for k, v in led.items():
        old = before.get(k)
        if v == old:
            continue
        if k in ("_sent_hashes", "_settled"):      # _settled（12-24）：帳簿に入れ終えた結果待ちの番号。数と同じ 1 回の書き込みで残す
            have = cur.setdefault(k, [])
            have += [h for h in v if h not in have]
            del have[:-500]
        elif k == "_last_send":
            c = cur.setdefault(k, {})
            for u, t in v.items():
                c[u] = max(t, c.get(u, 0))
        else:
            c, o = cur.setdefault(k, {}), old or {}
            for x, n in v.items():
                if isinstance(n, list):      # 12-22 meta（P137）：deploy_failed はリスト。数として引くと TypeError で落ち、損失も失敗の印も残らなかった
                    was = o.get(x) or []
                    c[x] = [y for y in c.get(x) or [] if y not in was or y in n]
                    c[x] += [y for y in n if y not in was and y not in c[x]]
                elif isinstance(n, dict):      # 12-29（審査の指摘）：feed_loss_usd は単位ごとの表。数として引くと TypeError で落ち、その回の損が全部残らなかった
                    was, t = o.get(x) or {}, c.setdefault(x, {})
                    for y, m in n.items():
                        t[y] = round(t.get(y, 0) + m - was.get(y, 0), 6)
                else:
                    c[x] = round(c.get(x, 0) + n - o.get(x, 0), 6)
    jsave_atomic(LEDGER, cur)


INTENTS_DIR = ROOT / "runner" / "intents"   # 12-20：本番の単位が回の直後に書く依頼（runner.write_intents）


_BOARD_CACHE = {}   # 12-22：毎秒 2〜3 回、約 2MB の成績表（書き換わるのは 1 分ごと）を読み直して CPU の 12% を使っていた


def _board_file(f):
    """成績表の board。ファイルが変わっていなければ前に読んだものを返す（呼び出し側は中を書き換えない）。"""
    try:
        st = os.stat(f)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        return {}
    hit = _BOARD_CACHE.get(str(f))
    if hit and hit[0] == key:
        return hit[1]
    d = jload(f, None)
    if not isinstance(d, dict):      # 書いている途中で読めない：前と同じく空にし、覚えない
        return {}
    b = d.get("board", {})
    _BOARD_CACHE[str(f)] = (key, b)
    return b


_INTENT_CACHE = {}   # 12-24：依頼のファイル（約 70 本）を毎回読み直していた（手元で 1 周 19 ms）。変わったものだけ読む


def _intent_file(f):
    """依頼のファイルの中身。変わっていなければ前に読んだものを返す（runner は一時ファイルに書いて置き換えるので、書きかけは見えない）。
    中身のある依頼は呼ぶ側に写しを渡す（覚えたものを書き換えさせない）。読めないものは覚えない。"""
    try:
        st = os.stat(f)
        key = (st.st_mtime_ns, st.st_size, getattr(st, "st_ino", 0))
    except OSError:
        return None
    hit = _INTENT_CACHE.get(str(f))
    if not hit or hit[0] != key:
        j = jload(f, None)
        if not isinstance(j, dict):
            return j
        hit = _INTENT_CACHE[str(f)] = (key, j)
    j = hit[1]
    return copy.deepcopy(j) if j.get("intents") else dict(j)


def board():
    b = {}
    for f in SB:
        b.update(_board_file(f))
    # 12-20（同じブロックに届くように）：1 分ごとの成績表より新しい依頼のファイルがあれば、そちらを使う
    for f in INTENTS_DIR.glob("*.json") if INTENTS_DIR.exists() else []:
        j = _intent_file(f)
        if not isinstance(j, dict) or "t" not in j:
            continue
        v = dict(b.get(f.stem) or {})
        if float(j["t"]) >= float(v.get("last_ok") or 0):
            v["latest"] = {**(v.get("latest") or {}), "intents": j.get("intents") or []}
            v["last_ok"] = float(j["t"])
            v["intent_heads"] = j.get("heads")
            v["intent_tm"] = j.get("tm")
            b[f.stem] = v
    return b


def intents_signature():
    """依頼のファイルの更新時刻の組。変わったらすぐ execute する。"""
    try:
        return tuple(sorted((e.name, e.stat().st_mtime_ns) for e in os.scandir(INTENTS_DIR) if e.name.endswith(".json")))
    except OSError:
        return ()


def fresh_intents(old, new):
    """前に見た時から変わったファイルのどれかに、中身のある依頼があるか。12-23：空の依頼（何も無かった回）でも毎回 execute を起こし、
    CPU を使っていた。空の分は 1 秒ごとの回が読む。読めないファイルは「ある」とみなす（見逃さない側に倒す）。"""
    was = dict(old or ())
    for name, t in new:
        if was.get(name) != t:
            d = jload(INTENTS_DIR / name, None)
            if not isinstance(d, dict) or d.get("intents"):
                return True
    return False


_FAST = threading.local()      # 送る前の読み取り（timed の中）だけ、中継に「速い所へ同時に聞く」を頼む（12-26）


def rpc(chain, method, params, timeout=15):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={**HDR, "X-QD-Race": "1"} if getattr(_FAST, "on", False) else HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:300])
    return j["result"]


# ---------------- 関門（デプロイ前） ----------------
def strip_comments(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def functions(src):
    """(名前, 修飾子と本体の先頭) の一覧。external/public で view/pure でないもの。"""
    out = []
    for m in re.finditer(r"function\s+(\w+)\s*\(([^)]*)\)([^{;]*)\{", src):
        name, mods = m.group(1), m.group(3)
        if not re.search(r"\b(external|public)\b", mods) or re.search(r"\b(view|pure)\b", mods):
            continue
        depth, i = 1, m.end()
        while i < len(src) and depth:          # 本体は対応する } まで（次の関数の require を数えない）
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            i += 1
        out.append((name, mods, src[m.end():i]))
    return out


def static_check(src, entry):
    """ソースの静的検査。問題の一覧を返す（空なら通過）。"""
    s = strip_comments(src)
    probs = []
    for pat in BANNED:
        if re.search(pat, s):
            probs.append(f"使えない書き方：{pat}")
    if not re.search(r"constructor\s*\(\s*address\s+\w+", s):
        probs.append("constructor の最初の引数が owner の address でない")
    if "payable" in re.sub(r"address\s+payable", "", s) and not re.search(r"receive\s*\(\s*\)\s*external\s+payable\s*\{\s*\}", s):
        probs.append("payable の関数がある（ETH を受けて持つ形は不可。空の receive だけ可）")
    found_entry = False
    for name, mods, body in functions(s):
        guarded = "onlyOwner" in mods or re.search(r"require\s*\(\s*msg\.sender\s*==\s*owner", body) or \
            re.search(r"if\s*\(\s*msg\.sender\s*!=\s*owner\s*\)\s*revert", body)
        if name == entry:
            found_entry = True
        if name in CALLBACKS:
            if not re.search(r"msg\.sender\s*(==|!=)", body):
                probs.append(f"callback {name} が呼び出し元を確かめていない")
            continue
        if name in ("receive", "fallback"):
            continue
        if not guarded:
            probs.append(f"{name} を owner 以外が呼べる")
    if not found_entry:
        probs.append(f"entry の関数 {entry} が external/public に無い")
    if not re.search(r"\brevert\b|\brequire\s*\(", s):
        probs.append("利益が無いときに取り消す（revert/require）が無い")
    return probs


def compile_src(src, name):
    """サーバーでコンパイル（solcx）。(bytecode, abi) を返す。"""
    import solcx
    if SOLC_VERSION not in [str(v) for v in solcx.get_installed_solc_versions()]:
        solcx.install_solc(SOLC_VERSION)
    out = solcx.compile_source(src, output_values=["abi", "bin"], solc_version=SOLC_VERSION, optimize=True, optimize_runs=200)
    cands = {k.split(":")[-1]: v for k, v in out.items()}
    c = cands.get(name) or max(cands.values(), key=lambda v: len(v["bin"]))
    return c["bin"], c["abi"]


_FILE_CACHE = {}   # 12-23：依頼のファイルが変わるたびに全単位の契約を読んで検査し直し、1 回 109 ms（送る係の CPU 0.34 コアのほとんど）を使っていた


def _by_file(p, make):
    """make(p) の結果を、ファイルの更新時刻と大きさが変わるまで覚える。失敗（例外）は覚えない。呼び出し側は中を書き換えない。"""
    st = os.stat(p)
    key, k = (st.st_mtime_ns, st.st_ctime_ns, st.st_size), (str(p), make)
    hit = _FILE_CACHE.get(k)
    if hit and hit[0] == key:
        return hit[1]
    v = make(p)
    _FILE_CACHE[k] = (key, v)
    return v


def _read_src(p):
    return Path(p).read_text()


def _read_json(p):
    return json.loads(Path(p).read_text())


@functools.lru_cache(maxsize=512)
def _static_cached(src, entry):
    """同じソース・同じ entry の検査は 1 度だけ。中身が 1 文字でも違えば検査し直す。"""
    return tuple(static_check(src, entry))


def _reviewed():
    try:
        return _by_file(ROOT / "live" / "ai_reviewed.json", _read_json)
    except Exception:  # noqa: BLE001
        return {}


def _name_list(p):
    """1 行 1 つの名前の一覧 → {名前: 後ろに書いたチェーン}（# の後ろは説明）。"""
    rows = [ln.split("#")[0].split() for ln in p.read_text(encoding="utf-8").splitlines()]
    return {r[0]: r[1:] for r in rows if r}


def no_ticket(unit, chain):
    """見込みの票が通っていない理由（通っているか、いま動いている単位なら None）。12-31 オーナー決定「はい、変えていいです」：「審査が通れば利益が出ていなくても置く」は、
    自分の遅れ・上限・残高でいくら取れるかを測った票（bots/<単位>/prospect.json）が tools/prospect.py を通り、decision が build の単位だけに当てる。
    見るのは deploy だけで、試算のプラスがまだ無いのに契約を置く・共有の契約につなぐとき。試算でプラスが出た単位（12-16 決定 A・12-22）と、もう置いた契約の送信は変えない。
    12-30 の精査で選んで動かしている単位（agents/running_baseline.txt。「paper:」は試算だけなので含まない）は、一覧に書いたチェーンでは今までどおり。
    測った日の古さは、作る前と審査の前に見る。確かめられないときは置かない（次の回にまた見る）。"""
    try:
        if chain in _name_list(ROOT / "agents" / "running_baseline.txt").get(unit, []):
            return None
        s = importlib.util.spec_from_file_location("qd_prospect", Path(__file__).resolve().parents[1] / "tools" / "prospect.py")
        tool = importlib.util.module_from_spec(s)
        s.loader.exec_module(tool)
        p, bad = tool.load(ROOT / "bots" / unit)
        bad = bad or next(iter(tool.check(p, has_live=True, known=unit in _name_list(ROOT / "agents" / "prospect_grandfathered.txt"))), None)
        if not bad and chain not in tool.chains(p):
            bad = f"票のチェーン（{p['chain'][:60]}）に {chain} が無い"
    except Exception as e:  # noqa: BLE001
        bad = f"確かめられない（{str(e)[:80]}）"
    return bad and "票が無いか通らない：" + bad


def gate(unit, b=None):
    """単位を本番に出してよいか。(ok, 問題の一覧, 設定) を返す。"""
    d = ROOT / "bots" / unit / "live"
    probs = []
    if not (d / "live.yaml").exists():
        return False, ["live/Contract.sol と live/live.yaml が無い"], None
    cfg = _by_file(d / "live.yaml", load_yaml_flat)
    shared = cfg.get("shared")
    if not shared and not (d / "Contract.sol").exists():
        return False, ["live/Contract.sol と live/live.yaml が無い"], None
    if (ROOT / "bots" / unit / "DISABLED").exists():
        return False, ["単位が止まっている"], None
    if shared:
        if shared != "executor" or not SHARED_SRC.exists():
            return False, ["shared は executor だけ"], None
        if (d / "Contract.sol").exists():
            probs.append("shared の単位に Contract.sol がある（どちらか 1 つ）")
        if cfg.get("entry") != "run":
            probs.append("shared の単位の entry は run")
        if any(k.startswith("args_") for k in cfg):
            probs.append("shared の単位に args_ は書けない（共有の契約の引数は owner だけ）")
        m = re.search(r"sha256:([0-9a-f]{64})", str(_reviewed().get(SHARED_KEY, "")))
        if not m or hashlib.sha256(_by_file(SHARED_SRC, _read_src).encode()).hexdigest() != m.group(1):
            probs.append("共有の契約が未審査（ai_reviewed.json の _shared_executor に今の版の sha256 が無い）")
    if cfg.get("guarantor") not in GUARANTORS:
        probs.append(f"guarantor が {sorted(GUARANTORS)} でない")
    entry = cfg.get("entry", "")
    if not re.fullmatch(r"\w+", entry or ""):
        probs.append("live.yaml に entry（送る関数の名前）が無い")
    chains = cfg.get("chains") or []
    if not isinstance(chains, list) or not chains:
        probs.append("live.yaml に chains が無い")
    for k in [k for k in cfg if k.startswith("args_")]:
        for a in cfg[k] if isinstance(cfg[k], list) else [cfg[k]]:
            if not re.fullmatch(r"0x[0-9a-fA-F]{40}", a):
                probs.append(f"{k} の {a} がアドレスでない")
    src = _by_file(SHARED_SRC if shared else d / "Contract.sol", _read_src)
    probs += _static_cached(src, entry)
    if shared:
        cfg = {**cfg, "contract": "SharedExecutor"}
    v = (b or board()).get(unit) or {}
    tot = v.get("totals") or {}
    reviewed = _reviewed()      # 12-17 オーナー指示：Opus が確かめた契約は paper のプラスを待たない
    # 12-18 meta（P68）：見積もりだけの positive では通さない。eth_call で確かめた positive_verified だけを数える
    if unit not in reviewed and (tot.get("positive_verified") or 0) < 1:
        probs.append("paper の試算でプラスが 1 回も無い" if (tot.get("positive") or 0) < 1
                     else "paper のプラスが見積もりだけ（eth_call で確かめた positive_verified が 0）")
    return not probs, probs, {**cfg, "src": src}


# ---------------- 署名（KMS。鍵の値は KMS の外に出ない） ----------------
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def der_to_rs(der):
    i = 2 if der[1] < 0x80 else 2 + (der[1] & 0x7F)
    lr = der[i + 1]
    r = int.from_bytes(der[i + 2:i + 2 + lr], "big")
    j = i + 2 + lr
    ls = der[j + 1]
    s = int.from_bytes(der[j + 2:j + 2 + ls], "big")
    return r, (SECP_N - s if s > SECP_N // 2 else s)


class FastV:
    """KMS の署名 (r, s) に付ける v（曲線の点 R の y の奇偶）を、公開鍵の表から速く決める。鍵や秘密は扱わない（公開鍵だけ）。中身は live/bots/liq_flash_l2/fastv.py と同じ（Polygon の本番 bot で 12-31 から動いている）。
    R ＝ (z/s)·G ＋ (r/s)·Q を計算し、x が r と一致したときだけ y の奇偶を返す。一致しなければ ValueError（呼ぶ側が今までの方法に戻る）。
    12-31：今までの復元は 1 回 約 13 ms（サーバーの recover_ms）で、最大 2 回。確認の読み取りと同時に走ると、もっとかかる。これは 1 本 約 1 ms（表を作るのは 1 回だけ 約 0.1 秒）。"""
    P = 2 ** 256 - 2 ** 32 - 977
    G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)

    def __init__(self, pub):
        self.tables = self.table(self.G), self.table((int.from_bytes(pub[:32], "big"), int.from_bytes(pub[32:64], "big")))

    @classmethod
    def table(cls, pt):
        """pt × 1〜15 × 16 の 0〜63 乗（ふつうの座標）。"""
        P = cls.P

        def line(a, b, m):
            x = (m * m - a[0] - b[0]) % P
            return x, (m * (a[0] - x) - a[1]) % P

        def twice(a):
            return line(a, a, 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P)
        out = []
        for _ in range(64):
            row = [pt, twice(pt)]
            while len(row) < 15:
                row.append(line(row[-1], pt, (pt[1] - row[-1][1]) * pow(pt[0] - row[-1][0], -1, P) % P))
            out.append(row)
            pt = twice(row[7])
        return out

    @classmethod
    def add(cls, p, q):
        """p（ヤコビ座標。None は無限遠点）＋ q（ふつうの座標）。同じ x になったら ValueError（表と署名の値からは、まず起きない）。"""
        P = cls.P
        if p is None:
            return (*q, 1)
        x, y, z = p
        zz = z * z % P
        h = (q[0] * zz - x) % P
        if h == 0:
            raise ValueError("同じ点")
        r, hh = (q[1] * zz * z - y) % P, h * h % P
        hhh, v = h * hh % P, x * hh % P
        a = (r * r - hhh - 2 * v) % P
        return a, (r * (v - a) - y * hhh) % P, z * h % P

    def __call__(self, digest, r, s):
        P, w, p = self.P, pow(s, -1, SECP_N), None
        for rows, k in zip(self.tables, (int.from_bytes(digest, "big") * w % SECP_N, r * w % SECP_N)):
            for row in rows:
                if k & 15:
                    p = self.add(p, row[(k & 15) - 1])
                k >>= 4
        zi = pow(p[2], -1, P)
        if p[0] * zi * zi % P != r:
            raise ValueError("署名が公開鍵と合わない")
        return p[1] * zi * zi * zi % P & 1


USE_FAST_V = True      # False にすると、署名の v は今までの方法だけで決める（表を作らない）


class KmsSigner:
    fast, asked, learning = None, False, threading.Lock()      # 署名の v を速く決める表（FastV。作れるまでは今までの方法）・公開鍵を聞いたか・表を作るのは同時に 1 枚だけ

    def __init__(self, key_id):
        import boto3
        from botocore.config import Config
        # 12-23：既定の待ちは 60 秒。1 本が固まると、時刻に合わせて送る単位がその日を逃す
        self.kms = boto3.client("kms", region_name=os.environ.get("AWS_REGION", "us-east-1"),
                                config=Config(connect_timeout=2, read_timeout=3, retries={"max_attempts": 2}, tcp_keepalive=True, max_pool_connections=32))      # 12-24：つないだ口を保つ（使い回しは cached_signer）
        self.key_id = key_id

    def warm(self, n=1):
        """KMS までの接続だけを開けておく（12-26）。前は送るたびに、使われずに切れた接続をつなぎ直していた。
        /ping は認証も鍵も要らない生存確認の口で、署名とは関係ない（費用もかからない）。
        n：同時に署名する数だけ開けておく。中身を読むまで接続は返らないので、続けて出すと n 本が別々の接続になる。→ いちばん遅かった往復の ms"""
        from botocore.awsrequest import AWSRequest
        held, worst = [], 0
        try:
            for _ in range(n):
                t = time.time()
                held.append(self.kms._endpoint.http_session.send(AWSRequest(method="GET", url=self.kms.meta.endpoint_url.rstrip("/") + "/ping", stream_output=True).prepare()))
                worst = max(worst, _ms(t, time.time()))
        finally:
            for r in held:
                r.content      # 読み終えると、接続が使い回しの列に戻る
        return worst

    def learn(self, pub=None):
        """公開鍵（鍵の値ではない）から FastV の表を作る。番地が OWNER と合う公開鍵だけ。読めなければ（権限が無いなど）、最初の署名で分かった公開鍵から作る。失敗しても、速くならないだけ。"""
        self.asked = True
        if not USE_FAST_V or self.fast is not None or not self.learning.acquire(blocking=False):
            return
        try:
            pub = pub or self.kms.get_public_key(KeyId=self.key_id)["PublicKey"][-64:]
            if "0x" + kec(pub)[-20:].hex() == OWNER.lower():
                self.fast = FastV(pub)
        except Exception as e:  # noqa: BLE001
            print("kms learn", type(e).__name__, flush=True)
        finally:
            self.learning.release()

    def parity(self, digest, r, s):
        """署名の v。表で決まらなければ（まだ無い・合わない）、今までの方法で確かめる。"""
        if self.fast is not None:
            try:
                return self.fast(digest, r, s)
            except Exception:  # noqa: BLE001
                pass
        from eth_keys import keys
        for v in (0, 1):
            try:
                pub = keys.Signature(vrs=(v, r, s)).recover_public_key_from_msg_hash(digest)
                if pub.to_checksum_address().lower() == OWNER.lower():
                    break
            except Exception:  # noqa: BLE001
                continue
        else:
            raise ValueError("署名が KMS のアドレスと合わない")
        if USE_FAST_V and self.fast is None:
            t = threading.Timer(LEARN_WAIT_SEC, self.learn, (pub.to_bytes(),))      # 表を作る 約 0.1 秒の計算は、いまの 1 本を送り終えてから
            t.daemon = True
            t.start()
        return v

    def sign_digest(self, digest):
        der = self.kms.sign(KeyId=self.key_id, Message=digest, MessageType="DIGEST", SigningAlgorithm="ECDSA_SHA_256")["Signature"]
        r, s = der_to_rs(der)
        return self.parity(digest, r, s), r, s


def burst_quiet(chain, now=None):
    """時刻に合わせて続けて送る単位（BURST）が番号（nonce）を使っている間か（開く 20 秒前〜12 秒後）。同じアドレスのほかの取引を
    その間に出すと番号がずれ、続けて送る分が届かない（12-23 の再確認）。"""
    now = time.time() if now is None else now
    if moon_timed.quiet(chain, now):      # 12-29：Moonwell の直前から送る 2〜3 秒
        return True
    return any(c["chain"] == chain and (now + 20) % c["period"] < 32 for u, c in BURST.items() if u not in BURST_OFF)


_CID = {}      # チェーン → chainId。変わらない値なので 1 回だけ聞く（12-24。前は送るたびに往復 1 回）。送信が失敗したら捨てて聞き直す


def chain_id(chain):
    if chain not in _CID:
        _CID[chain] = int(rpc(chain, "eth_chainId", []), 16)
    return _CID[chain]


_EARLY_NONCE = {}      # チェーン → 確認の読み取りと同時に読み始めた番号（Future）。execute が send_tx の直前に置き、send_tx が 1 回で取り出す


# 確認と並行して進めた署名（12-26 オーナー指示「1秒から0.6秒への短縮」）。署名しただけでは何も起きない：送るのは send_tx だけで、
# execute は確認（最新の試算・閉じ込め・純益・上限・停止スイッチ）が全部通った後にしか send_tx を呼ばない。通らなければ署名は捨てる（ファイルにも書かない）
_PRESIGN = {}


def tx_fields(chain, nonce, to, data, gas, max_fee, tip):
    return [chain_id(chain), nonce, tip, max_fee, gas, bytes.fromhex(to[2:]) if to else b"", 0, bytes.fromhex(data[2:]), []]


def presign(chain, signer, to, data, gas, max_fee, tip, f_nonce):
    """→ (取引の中身, 署名)。停止スイッチがあれば署名もしない。"""
    import rlp
    if KILL.exists():
        raise RuntimeError("停止スイッチ")
    f = tx_fields(chain, nonce_pick(chain, int(f_nonce.result(3), 16)), to, data, gas, max_fee, tip)
    return f, signer.sign_digest(kec(b"\x02" + rlp.encode(f)))


def adopt_fee(pre, gas, max_fee, tip, floor):
    """先に署名した値段を使ってよいか。確認の後に決まった値段より高くなく（＝払う額は許された額まで）、3 割以上は安くないときだけ（30 日の実測で、勝ち負けは値段より早さで決まっていた）。"""
    if not pre or pre["gas"] != gas:
        return False
    return floor <= pre["max_fee"] <= max_fee and pre["max_fee"] >= max_fee * 0.7 and tip * 0.7 <= pre["tip"] <= max(tip, 0) and pre["tip"] <= pre["max_fee"]


def send_unsure(e):
    """送信の失敗が「返事が無い・読めない」（届いたか分からない）なら True。はっきり断られた（RuntimeError）・中継につながらなかったなら False。"""
    if isinstance(e, requests.exceptions.ConnectionError) and "NewConnectionError" in str(e):
        return False
    return "no_answer" in str(e) if isinstance(e, RuntimeError) else True


def send_tx(chain, signer, to, data, gas, max_fee, tip):
    """_EARLY_NONCE に番号があれば、それを使う（12-24。前は確認が全部終わってから読んでいた＝往復 1 回分遅い）。
    読めていなければ今までどおりここで読む。同じアドレスの別の送信が間に入ると番号が重なり、この 1 本は入らない（損は無い。署名の間は前も同じ）。"""
    import rlp
    pre = _PRESIGN.pop(chain, None)            # 確認と並行して進めた署名（あれば）
    nonce = _EARLY_NONCE.pop(chain, None)      # 必ず取り出す（この先で断っても、古い番号を次の送信に残さない）
    if burst_quiet(chain):
        raise RuntimeError("時刻に合わせて送る単位に番号を譲る（開く前後の 32 秒）")
    t0 = time.time()
    try:
        nonce = int(nonce.result(3), 16) if nonce is not None else None
    except Exception:  # noqa: BLE001
        nonce = None
    if nonce is None:
        nonce = int(rpc(chain, "eth_getTransactionCount", [OWNER, "pending"]), 16)
    nonce = nonce_pick(chain, nonce)      # このプロセスが直前に出した番号より前には戻らない（別の提供元の pending にまだ出ていないことがある）
    f = tx_fields(chain, nonce, to, data, gas, max_fee, tip)
    digest = kec(b"\x02" + rlp.encode(f))
    t1 = time.time()
    sig = None
    if pre is not None:
        try:
            pf, psig = pre.result(4)
            sig = psig if pf == f else None      # 1 か所でも違えば使わない（下で署名し直す）
        except Exception:  # noqa: BLE001
            sig = None
    v, r, s = sig or signer.sign_digest(digest)
    t2 = time.time()
    raw = b"\x02" + rlp.encode(f + [v, r, s])
    _SENT[chain] = time.time()
    try:
        h = rpc(chain, "eth_sendRawTransaction", ["0x" + raw.hex()])
    except Exception as e:
        _CID.pop(chain, None)      # 覚えた chainId が違っていた場合に備えて、次は聞き直す
        if to is None or not send_unsure(e):
            raise
        # 12-26：返事が無いだけで、届いているかもしれない。送れなかったことにせず、番号（ハッシュ）を自分で計算して受領書を待つ。
        # 押さえた額は結果が出るまで外さず、受領書が無ければ最悪の額を損に数える。取引の番号（nonce）は覚えない（届いていなければ次が詰まる）
        _SEND_MS.update(nonce_ms=_ms(t0, t1), sign_ms=_ms(t1, t2), send_ms=_ms(t2, time.time()), presigned=bool(sig), send_unsure=str(e)[:80])
        return "0x" + kec(raw).hex()
    nonce_note(chain, nonce)
    _SEND_MS.update(nonce_ms=_ms(t0, t1), sign_ms=_ms(t1, t2), send_ms=_ms(t2, time.time()), presigned=bool(sig))      # 計測だけ
    return h


def wait_receipt(chain, h, tries=60):
    """受領書を待つ。待つ長さは前と同じ（tries が 30 なら 51 秒、60 なら 111 秒）。時間内に読めなければ None＝結果不明。
    12-27：①1 回読めなかっただけで待つのをやめない（前は例外で終わり、入った取引まで結果不明＝最悪の額の損に数えていた）。
    ②最初の 3 秒は 0.1 秒おきに聞く。Base で入るのは送った 0.29〜0.37 秒後（実測 3 件）だが、前は必ず 0.5 秒待ち、その間は同じチェーンの次を送れなかった。"""
    t0, total = time.time(), 3 + 2 * max(0, tries - 6)
    for w in [0.25] + [0.1] * 20 + [0.25] * 3 + [2] * max(0, tries - 6):
        time.sleep(w)
        try:
            rec = rpc(chain, "eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            rec = None
        if rec:
            return rec
        if time.time() - t0 > total:      # 答えが遅い読み取りが続いても、待つ長さは伸ばさない
            break
    return None


# ガス代の通貨（CoinGecko の名前）。表に無いチェーンは None を返し、費用を計算できないので送らない
# （前は無いチェーンを全部 ETH とみなしていた。BTC がガス代のチェーンだと費用を 1/30 に見誤る）
NATIVE_CG = {"polygon": "polygon-ecosystem-token", "bsc": "binancecoin", "avalanche": "avalanche-2", "gnosis": "xdai",
             "sonic": "sonic-3", "mantle": "mantle", "celo": "celo", "hyperevm": "hyperliquid", "sei": "sei-network", "kaia-mainnet": "kaia",
             "berachain": "berachain-bera", "flr": "flare-networks", "plume-mainnet": "plume", "okb": "okb", "xdc": "xdce-crowd-sale", "pls": "pulsechain", "metis": "metis-token", "moonbeam": "moonbeam", "cronos": "crypto-com-chain", "cro": "crypto-com-chain",
             "arc": "usd-coin",      # 12-24：Arc はガスの通貨が USDC（18 桁で数える）
             "monad": "monad", "fantom": "fantom", "opbnb": "binancecoin", "fraxtal": "frax-share", "frax": "frax-share", "apechain": "apecoin", "plasma": "plasma",
             **{c: "ethereum" for c in ("ethereum", "base", "arbitrum", "optimism", "scroll", "ink", "linea", "blast", "mode", "zksync",
                                        "unichain", "soneium", "robinhood", "worldchain", "taiko", "manta", "zora", "lisk", "bob", "swellchain",
                                        "arbitrum_nova", "katana", "abstract", "megaeth")}}


# 12-23 paper-judge：上の名前で値段が返らないチェーン（pls は 09:40 に price_unknown）は、ラップした native の番地でもう 1 回聞く。どちらも無ければ None のまま（送らない）
NATIVE_ALT = {"pls": "pulse:0xa1077a294dde1b09bb078844df40758a5d0f9a27"}


def chain_cap(limits, chain):
    """ガス価格の上限（gwei）。表に無いチェーンは None＝価格の上限なし（1 回・1 日の金額の上限だけで守る）。0 は「出さない」。
    12-22 オーナー指示「許可されたチェーンの一覧は取り下げ。選択肢を狭めたくない」"""
    v = (limits.get("max_gas_gwei") or {}).get(chain)
    return None if v is None else float(v)


# 12-23（稼ぎ手）：値段は送るたびに外の API（DefiLlama）へ聞いていた。60 秒だけ覚える。読めなかったとき（None）は覚えない＝次も聞き直し、読めなければ送らない
PRICE_TTL = 60
_PRICES = {}


def _llama_usd(key):
    hit = _PRICES.get(key)
    if hit and 0 <= time.time() - hit[0] < PRICE_TTL:
        return hit[1]
    try:
        px = requests.get(f"https://coins.llama.fi/prices/current/{key}", timeout=20).json()["coins"][key]["price"]
    except Exception:  # noqa: BLE001
        return None
    if px:
        _PRICES[key] = (time.time(), px)
    return px


WARM_SEC = 15
_WARM_MS, _KMS_MS = [], []
# 12-31：KMS の口は、使わない接続を 約 6 秒で切る（PC から鍵の要らない /ping で測った。5.5 秒あけは使い回せ、6.0〜6.5 秒で切れた）。前は値段と同じ 15〜16 秒ごとに温めていたので、
# 署名の時の 6 割ほどは切れた後で、つなぎ直していた見込み（/ping 1 回が 中央 63 ms、本物の署名が 77〜101 ms。notes/2026-12-31-1830-send-sign-faster.md）
KMS_PING_SEC, KMS_LINES, LEARN_WAIT_SEC = 4.0, 8, 5.0      # KMS_LINES：開けておく接続の数。直前から送る道（live/moon_timed.py）が、最大 8 本を同時に署名する


def warm_prices(chains=("base",)):
    """ガスの通貨と、値段で数えるお金（CASH の price。Base では WETH）の値段を、期限（PRICE_TTL）が切れる前に裏で読み直しておく（12-26）。
    前は送る直前に外のサイトを待っていた（取引がまれなので、送るときはほぼ毎回が期限切れ）。ガスの通貨だけ温めた後も、WETH は別の名前
    （base:0x4200…0006）で覚えるので、利益が WETH で残る形だけ閉じ込めの確認で 61〜95 ms 待っていた。
    値段の出どころと、覚えてよい秒数は変えない。読めなければ今までどおり、送る直前に読む。"""
    for chain in chains:
        toks = [t for t, kind in CASH.get(chain, {}).items() if kind == "price" and t != WRAPPED_NATIVE.get(chain)]
        keys = [f"coingecko:{NATIVE_CG[chain]}"] + [f"{LLAMA_CHAIN.get(chain, chain)}:{t}" for t in toks]
        if all(k in _PRICES and time.time() - _PRICES[k][0] < PRICE_TTL / 2 for k in keys):
            continue
        t0 = time.time()
        try:
            got = requests.get("https://coins.llama.fi/prices/current/" + ",".join(keys), timeout=10).json()["coins"]
        except Exception:  # noqa: BLE001
            continue
        _WARM_MS.append(_ms(t0, time.time()))      # 計測だけ：前は送る直前にこれを待っていた
        del _WARM_MS[:-300]
        for k in keys:
            px = (got.get(k) or {}).get("price")
            if px:
                _PRICES[k] = (time.time(), px)


def warm_decimals(chains=("base",)):
    """換金できるお金の桁（変わらない）を、起動の後に 1 回だけ先に聞いておく。読めなければ、使うときに聞く。"""
    for chain in chains:
        for tok in CASH.get(chain, {}):
            if (chain, tok) not in _DEC:
                try:
                    _DEC[(chain, tok)] = int(rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"]), 16)
                except Exception:  # noqa: BLE001
                    pass


HOT_SEC, HOT_KEEP = 2.0, 6.0
_HOT = {}      # チェーン → {"t", "fee": fees() の答え, "nonce", "bal"}。依頼を見た瞬間に署名を始めるための下書き用。送るかの判断と、最後の番号・値段には使わない


# 12-31：Base だけ、送る直前の確かめが遅かった（中央 0.25〜0.30 秒。Arbitrum は 0.06 秒）。7 つの読み取りを 3 か所ずつ同時に出すので、速い口の 1 秒の枠を自分で使い切り、
# 後に出した分が 0.1〜0.24 秒かかる口に回っていた。手元で分かる 2 つは、外に聞かない：基本料金は、新しいブロックの知らせ（中継の qd_newHead）に付いてくる値。残高は、裏で 2 秒ごとに
# 読んでいる値（warm_hot）で、この BAL_QUIET 秒の間に何も送っていない時だけ。無い・古い時は、今までどおり聞く。試算（eth_call・simulateV1）・ガスの見積もり・番号は、毎回聞く
HEAD_FEE, HEAD_FRESH, HEAD_LATE = frozenset({"base"}), 1.0, 3.0      # HEAD_FEE を空にすると、基本料金は前の聞き方に戻る。使うのは、届いてから HEAD_FRESH 秒・ブロックの時刻から HEAD_LATE 秒までの知らせだけ
BAL_FRESH, BAL_QUIET = 4.0, 8.0                      # BAL_FRESH を 0 にすると、残高は前の聞き方に戻る
_SENT = {}                                           # チェーン → 最後に取引を出した時刻


def head_fee(chain):
    """新しいブロックの知らせに付いてきた基本料金（wei）。手元の中継に聞くだけ。表に無いチェーン・知らせが無い・古い・読めない時は None。"""
    if chain not in HEAD_FEE:
        return None
    try:
        r = rpc(chain, "qd_newHead", [0, 0], timeout=1)
        return int(r["fee"]) if r.get("fee") and 0 <= r["now"] - r["t"] <= HEAD_FRESH and r["now"] - r["ts"] <= HEAD_LATE else None
    except Exception:  # noqa: BLE001
        return None


def balance(chain):
    """送る財布の残高（eth_getBalance と同じ形）。裏で読んだばかりで、その前後に何も送っていなければ、その値。"""
    h, now = _HOT.get(chain) or {}, time.time()
    if 0 <= now - h.get("at", 0.0) <= BAL_FRESH and now - _SENT.get(chain, 0.0) > BAL_QUIET:
        return hex(h["bal"])
    return rpc(chain, "eth_getBalance", [OWNER, "latest"])


def warm_hot(chain, limits):
    f_fee = AUX_POOL.submit(fees, chain, limits, True)
    f_n = AUX_POOL.submit(rpc, chain, "eth_getTransactionCount", [OWNER, "pending"])
    at = time.time()
    bal = int(rpc(chain, "eth_getBalance", [OWNER, "latest"]), 16)
    _HOT[chain] = {"t": time.time(), "at": at, "fee": f_fee.result(), "nonce": f_n.result(), "bal": bal}


def _warm_loop():
    last = 0.0
    while True:
        try:
            if time.time() - last >= WARM_SEC:
                last = time.time()
                warm_prices()
                warm_decimals()
                chain_id("base")
            if not chain_busy("base"):
                warm_hot("base", load_limits())
        except Exception as e:  # noqa: BLE001
            print("warm", str(e)[:160], flush=True)
        time.sleep(HOT_SEC)


def warm_kms():
    """署名の係の口への接続を、切れる前に使っておく（/ping だけ。署名はしない）。公開鍵は、起動の後に 1 回だけ聞く。"""
    for sg in list(_SIGNERS.values()):
        if hasattr(sg, "warm"):
            try:
                if not sg.asked:
                    sg.learn()
                _KMS_MS.append(sg.warm(KMS_LINES))
                del _KMS_MS[:-300]
            except Exception as e:  # noqa: BLE001  温められなくても署名はできる
                print("warm kms", type(e).__name__, flush=True)


def _kms_loop():
    while True:
        warm_kms()
        time.sleep(KMS_PING_SEC)


class _Ready:
    """もう分かっている値を Future と同じ形で渡す。"""
    def __init__(self, v):
        self.v = v

    def result(self, timeout=None):
        return self.v


def early_sign(unit, chain, signer, to, data, it, limits, room, p_ok):
    """依頼を見た瞬間に、単位の見込み（profit・gas・ptoken）と 2 秒前までの基本料金・番号で署名の下書きを始める。→ start_presign と同じ形か None。
    使うのは、確認が全部通り、確認で決まった値段・ガスの量・番号と合うときだけ（adopt_fee・send_tx）。合わなければ捨てて署名し直す。"""
    h = _HOT.get(chain)
    try:
        gas, profit = int(it.get("gas") or 0), int(it.get("profit") or 0)
    except (TypeError, ValueError):
        return None
    if not h or time.time() - h["t"] > HOT_KEEP or not 100_000 <= gas <= 5_000_000 or profit <= 0:
        return None
    max_fee, tip, cap = h["fee"]
    npx = native_usd(chain) or 0
    if not npx or not cap:
        return None
    fee0, floor = (max_fee, tip) if max_fee < cap else None, min(cap, (max_fee - tip) * 9 // 16 + tip)
    if max_fee < cap:
        max_fee = fit_fee(max_fee, floor, gas, npx, room, h["bal"])
    return start_presign(unit, chain, signer, to, data, it, limits, "0x" + f"{profit:064x}", room, gas, max_fee, tip, cap, fee0, floor, npx, h["bal"], p_ok, _Ready(h["nonce"]))


def native_usd(chain):
    cg = NATIVE_CG.get(chain)
    px = _llama_usd(f"coingecko:{cg}") if cg else None
    return px or (_llama_usd(NATIVE_ALT[chain]) if chain in NATIVE_ALT else None)


TIP_KEEP = 3.0      # 12-26：裏で読んだチップの相場（warm_hot、2 秒ごと）を、送る直前の確認で使ってよい秒数。基本料金は必ず読み直す
_TIP = {}           # チェーン → (読んだ時刻, チップ)


def fees(chain, limits, warm=False):
    """12-26：チップの相場は、裏で読んだばかりの値があれば聞き直さない（確認が、2 本のうち遅い方の返事を待っていた）。上限の数え方は同じ。"""
    at, tip = _TIP.get(chain, (0.0, 0))
    f_tip = None
    if warm or not 0 <= time.time() - at <= TIP_KEEP:
        f_tip = AUX_POOL.submit(timed, {}, "tip", rpc, chain, "eth_maxPriorityFeePerGas", [])      # 12-24：最新ブロックと同時に聞く（前は順番＝往復 2 回）
    t, base = time.time(), head_fee(chain)
    if base is None:
        base = int(rpc(chain, "eth_getBlockByNumber", ["latest", False]).get("baseFeePerGas") or "0x0", 16)
    if f_tip is not None:
        try:
            tip = int(f_tip.result(), 16)
            if warm:
                _TIP[chain] = (t, tip)
        except RuntimeError:
            tip = 0
    g = chain_cap(limits, chain)
    cap = base * 2 + tip if g is None else int(g * 1e9)
    return min(base * 2 + tip, cap), min(tip, cap), cap


# 12-30 オーナー指示「利益が最大化する方法をお願いします。これ以上インフラにお金はかけられません」：混んだブロックに入る値段を付ける（notes/2026-12-30-0345-price-not-speed.md）。
# 前は「基本料金 × 2 ＋ 口のすすめるチップ」だけ。急落の日（12-03・12-05）の Avalanche は、調べた 193 ブロックのうち 120 が 9 割以上埋まり、その次に入るのに基本料金の 2.7 倍（中央）が要った。
# 次のブロックに入れた数（193 回中）：前の値段 78、いちばん新しいブロックで要ったチップ × 1.2 で 124。直前 3 ブロックの最大 × 1.5 は、払いすぎて手取りが減った（金額はノート）。
# 上限（1 回・1 日の額、limits.yaml の単価、残高）は今までどおり。受け取りの半分を超えて払わない。入れない値段しか払えないときは送らない（番号をふさいで、次の依頼を止めるため）。
CROWD_FULL, CROWD_MUL, CROWD_SHARE, CROWD_NEAR = 0.9, 1.2, 0.5, 0.8
CROWD_PCT = (2, 5, 10, 20, 35, 50)      # ガスの量で下から数えた割合（%）。自分の取引が入るには、下からこの割合の取引を押しのける
TIP_SHARE = {"polygon": 0.02}           # 受け取りのこの割合まではチップに回す（同じブロックの中は単価の高い順）。相手の払った割合は中央 1.0%・上位 1/4 で 1.9%（30 日・56 件）。Avalanche は 1 日の枠を食うだけで損だった
IDLE_TIP = {"avalanche": 0.05}          # いちばん新しいブロックが空いているときは、チップをこの割合（基本料金に対して）まで下げてよいチェーン（最低のチップの決まりが無い）
NO_CROWD = frozenset({"base", "arbitrum", "ethereum"})      # Base は別の入札（big_bid・moon_timed）、Arbitrum は届いた順、Ethereum は別の道


def crowd_read(chain):
    """いちばん新しいブロックの混み具合。→ {"base": 次のブロックの基本料金, "ratio": 埋まった割合, "tips": [CROWD_PCT ごとのチップ], "limit": ブロックのガスの上限}。読めなければ例外。"""
    h = rpc(chain, "eth_feeHistory", ["0x1", "latest", list(CROWD_PCT)])
    ratio, tips = float(h["gasUsedRatio"][-1]), [int(x, 16) for x in (h.get("reward") or [[]])[-1]]
    limit = int(rpc(chain, "eth_getBlockByNumber", ["latest", False])["gasLimit"], 16) if ratio >= CROWD_FULL else 0
    return {"base": int(h["baseFeePerGas"][-1], 16), "ratio": ratio, "tips": tips, "limit": limit}


def crowd_tip(c, gas):
    """次のブロックに入るのに要りそうなチップ（wei）＝いちばん新しいブロックで、gas の分の場所を空けるのに要ったチップ。空いていれば 0。"""
    if c["ratio"] < CROWD_FULL or not c["tips"] or c["limit"] <= 0:
        return 0
    share = 100 * max(0.0, gas - c["limit"] * (1 - c["ratio"])) / (c["limit"] * c["ratio"])
    k = next((i for i, p in enumerate(CROWD_PCT) if p >= share), len(CROWD_PCT) - 1)
    return c["tips"][min(k, len(c["tips"]) - 1)]


def crowd_fee(chain, c, gwei_cap, got_usd, room, gas, max_fee, tip, npx, bal):
    """混み具合 c と受け取りから値段を決め直す。→ (断る理由か None, maxFeePerGas, チップ)。c・受け取りが分からないときは、今までの値段のまま。
    払う上限は「room（1 回・1 日の上限の残り）・受け取りの半分・単価の上限・残高」のいちばん小さい所。"""
    if not c or not got_usd or got_usd <= 0 or gas <= 0 or npx <= 0:
        return None, max_fee, tip
    per_usd = 1e18 / gas / npx                     # 1 ドルで払える単価（wei）
    top = int(min(room, got_usd * CROWD_SHARE) * per_usd)
    if gwei_cap is not None:
        top = min(top, int(gwei_cap * 1e9))
    if isinstance(bal, int):
        top = min(top, bal // gas)
    raw, base, idle = crowd_tip(c, gas), c["base"], IDLE_TIP.get(chain)
    want = max(int(raw * CROWD_MUL), int(got_usd * TIP_SHARE.get(chain, 0.0) * per_usd))
    if idle is None:
        want = max(want, tip)                      # 口のすすめる値は下回らない（最低のチップの決まりがあるチェーンのため）
    elif not raw:
        want = max(want, min(tip, int(base * idle)))
    if want == tip:                                # 混んでいない・小さい件：今までの値段のまま
        return None, max_fee, tip
    if base + want > top:                          # 払える所まで下げる
        low = top - base
        if raw and low < raw * CROWD_NEAR:         # いちばん新しいブロックで要ったチップに届かない
            return f"混んでいて入れない値段（要る {(base + raw) / 1e9:.3f} gwei・払える {max(top, 0) / 1e9:.3f} gwei）", max_fee, tip
        if low <= 0 or (not raw and low < tip):
            return None, max_fee, tip
        want = low
    return None, max(base + want, min(top, max(max_fee, base * 5 // 4 + want))), want


def fit_fee(max_fee, floor, gas, native, room_usd, balance=None):
    """maxFeePerGas を、払ってよい額（room_usd）と残高（wei）に収まるまで下げる。floor（次のブロックに入れる下限）を割るなら元のまま返す（後の判断が見送る）。
    12-23：標準の値は基本料金の 2 倍。実際に払うのは基本料金とチップだけなのに、2 倍で数えて 1 回の上限に当たっていた（12-05 の Arbitrum）。"""
    if gas <= 0 or native <= 0:
        return max_fee
    top = int(room_usd / native * 1e18 / gas)
    if balance is not None:
        top = min(top, balance // gas)
    return min(max_fee, top) if top >= floor else max_fee


# 12-26 オーナー許可「はい」（Base の Moonwell の bot の、大口だけのガス代の引き上げ）。この表の単位だけ。値は「受け取りのうちガス代に回してよい割合」の上限
# 12-26 オーナー指示「paper を通さず本番で使う」。止めるときは空（{}）にする
# 12-26 オーナー指示「利益を最大化するためのガス代を算出する」：0.8 → 0.1。30 日の実測では、勝ち負けは値段ではなく何ブロック早いかで決まり、
# 払いすぎると減るだけだった（大口の純益、5 ブロック遅れ：割合 0.1 で 194 ドル・0.8 で 130 ドル。3 ブロック遅れ：294 ドル・228 ドル）
BIG_BID = {"fb_liq_moonwell_split_base": 0.1}
BIG_BID_MIN_USD = 1.0        # 受け取り（ガス代の前）がこれ未満なら、今までの値段のまま


# 12-26 夜 オーナー指示「入札額別の期待利益判定をアストラの言う通りにして」：上乗せの割合ごとの勝率から、期待純利益が最大の額を選ぶ。BIG_BID は割合の上限。
# 値は 30 日の実測（先に取れた 95 件、うちの遅れの分布で計算。notes/2026-12-26-1100-moonwell-bid-ev.md）。（受け取りの下限, {割合: 勝率}）
BID_WIN = ((20.0, {0.0: 0.497, 0.05: 0.565, 0.10: 0.633, 0.15: 0.633, 0.20: 0.633}),
           (5.0, {0.0: 0.620, 0.05: 0.634, 0.10: 0.660, 0.15: 0.677, 0.20: 0.677}),
           (0.0, {0.0: 0.924, 0.05: 0.924, 0.10: 0.924, 0.15: 0.924, 0.20: 0.924}))
# 費用を「ガスの上限（見積もりの 1.2 倍）」ではなく「実際に使う見込みの量（見積もり）」で数える単位。1 回・1 日の上限と残高は、今までどおり上限の量で数える
USED_GAS_UNITS = frozenset({"fb_liq_moonwell_split_base"})


def best_share(got_usd, top):
    """上乗せに回す割合。期待純利益 ＝ 勝率 ×（受け取り − 入札）−（1 − 勝率）× 入札 が最大のもの（同じなら安い方）。0 なら上乗せしない。"""
    win = next(w for lo, w in BID_WIN if got_usd >= lo)
    return max((f for f in win if f <= top), key=lambda f: (round(win[f] - f, 6), -f))


# 12-26 オーナー指示「どちらのbotも期待純利益がマイナスの場合は送信しない」。取り消しになる見込みまで入れて数える単位
EV_UNITS = frozenset({"fb_liq_moonwell_base", "fb_liq_moonwell_split_base", "fb_liq_moonwell_early_base"})
# 依頼が重なった時に、上の Moonwell のすぐ次に確かめる単位（2027-01-01）。Base のブロックは 0.2 秒ごとで、割引買いは入るまで 0.8〜1.0 秒なら 3 日で 2,163〜2,838 ドル、1.2 秒なら 192 ドル（12-03〜05 の再現）。
# ほかの 1 本の確認は 0.1〜0.3 秒かかるので、数秒の窓のほかのチェーンは後にする
FIRST = frozenset({"fb_sweep_comet"})
EV_PRIOR = (9, 1)      # 記録が少ない間の見積もり（10 本中 9 本成功）。実際の成功・取り消しをこれに足して割合を出す
# 実績の無い早い入口は、先に取られることを多めに見込む（30 日の再現で、1 秒の遅れなら 59 件中 19 件の勝ち）
EV_PRIOR_BY = {"fb_liq_moonwell_early_base": (2, 8)}


def win_rate(unit, led):
    """この単位の取引が成功する見込み（0〜1）。帳簿の _rate の実績と EV_PRIOR から。"""
    rate = led.get("_rate") or {}
    ok, bad = rate.get(unit + "|ok", 0), rate.get(unit + "|bad", 0)
    prior = EV_PRIOR_BY.get(unit, EV_PRIOR)
    return (ok + prior[0]) / (ok + bad + sum(prior))


def ev_ok(got_usd, cost, p):
    """期待純利益 = 成功の見込み × 受け取り − ガス代（取り消しでも全額払うとみなす）。プラスのときだけ True。"""
    return got_usd * p - cost > 0


def big_bid(unit, chain, limits, data, profit_hex, got_usd, room_usd, gas, max_fee, tip, native, balance):
    """大口のときだけ、払う上限とチップを上げる。→ (maxFeePerGas, チップ) か None（今までの値段のまま）。
    払うのは「受け取りのうち、期待純利益が最大の割合（best_share。上限は BIG_BID）」「契約の minProfit が守る割合 − 5%」「room_usd（1 回・1 日の上限の残り）」のいちばん小さい所まで。
    だから、取引が通れば必ず黒字、取り消されても 1 回の上限（x_per_tx_usd）まで。ガス価格の上限は limits.yaml の big_bid_max_gwei（無いチェーンは上げない）。"""
    top_gwei = float((limits.get("big_bid_max_gwei") or {}).get(chain) or 0)
    if unit not in BIG_BID or top_gwei <= 0 or got_usd < BIG_BID_MIN_USD or gas <= 0 or native <= 0 or not balance:
        return None
    try:
        profit, floor = int(str(profit_hex)[2:66], 16), int(data[10 + 64 * 7:10 + 64 * 8], 16)      # liquidateAfterSplit の 8 番目の引数が minProfit
    except ValueError:
        return None
    if profit <= 0 or floor > profit:
        return None
    pay = min(got_usd * min(best_share(got_usd, BIG_BID[unit]), floor / profit - 0.05), room_usd)
    if pay <= 0:
        return None
    new = min(int(pay / native * 1e18 / gas), int(top_gwei * 1e9), balance // gas)
    base = max(0, max_fee - tip) // 2                       # fees() は 基本料金 × 2 ＋ チップ
    return (new, max(tip, new - base * 9 // 8)) if new > max_fee else None


# 12-30 オーナー指示「現状で利益が出ない要因を考えて重み付けした上で全て修正」：小口がガスを使い切り、後の大口を送れなくなる
# （30 日の精査：いまの残高のままの見込みが 700 → 312 ドル。notes/2026-12-29-2110-liq-30days-under10.md）。取った利益は借入の通貨で戻り、ガスの通貨は減るだけ。
# 決まり：手取り（ガス代の後）が GAS_KEEP_NET_USD 未満の件が使ってよいのは、そのチェーンで見たいちばん多い残高の半分まで。それ以上の件はいつも送る。
# 入金で残高が増えれば、小口もまた送る。いちばん多い残高は GAS_KEEP_DAYS 日で数え直す（引き出した後に、小口がずっと止まらないように）。
# **いまは止めてある（GAS_KEEP_FRAC = 0）。** 理由：(1) 根拠の精査（700 → 312 ドル）を 12-30 に別の目でやり直している最中。(2) オーナーの指示
# 「1 ドル未満でも損しないなら可能な限り取る」（12-26）と当たる。入れるときは 0.5 にする（オーナーに聞いてから）。
GAS_KEEP_FRAC, GAS_KEEP_NET_USD, GAS_KEEP_DAYS = 0.0, 1.0, 14
GAS_KEEP_FILE = "ai_gas_keep.json"                 # live/ の下。{チェーン: [いちばん多かった残高（wei）, 見た時刻]}（このプログラムだけが書く）


def gas_keep(chain, bal, cost_wei, net_usd, seen, now):
    """小口のためにガスを使い切らない。→ 断る理由か None。seen（{チェーン: [残高, 時刻]}）を書き換える。残高や手取りが分からないときは止めない（ほかの守りが見る）。"""
    if not GAS_KEEP_FRAC or not isinstance(bal, int) or bal <= 0:
        return None
    try:
        top, at = int((seen.get(chain) or [0, 0])[0]), float((seen.get(chain) or [0, 0])[1])
    except (TypeError, ValueError, IndexError):
        top, at = 0, 0.0
    if bal > top or not 0 <= now - at <= GAS_KEEP_DAYS * 86400:
        top, at = bal, now
        seen[chain] = [top, at]
    if net_usd is None or net_usd >= GAS_KEEP_NET_USD or bal - cost_wei >= top * GAS_KEEP_FRAC:
        return None
    return f"小口は残高の半分まで（残高 {bal / 1e18:.6f}・取り置き {top * GAS_KEEP_FRAC / 1e18:.6f}・手取り {net_usd:.4f} ドル）"


def gas_keep_check(chain, bal, cost_wei, net_usd):
    """控え（GAS_KEEP_FILE）を読んで gas_keep にかけ、変わっていれば書く。控えが読めない・書けないときは止めない。止めてある間は何も読まない。"""
    if not GAS_KEEP_FRAC:
        return None
    try:
        path = ROOT / "live" / GAS_KEEP_FILE
        seen = jload(path, {})
        seen = seen if isinstance(seen, dict) else {}
        before = json.dumps(seen, sort_keys=True)
        why = gas_keep(chain, bal, cost_wei, net_usd, seen, time.time())
        if json.dumps(seen, sort_keys=True) != before:
            jsave_atomic(path, seen)
        return why
    except Exception:  # noqa: BLE001
        return None


def only_units():
    """live/only_units.txt に名前があれば、その単位だけをデプロイ・送信の対象にする（12-26 オーナー指示「このbot以外一旦全部止めて」）。無い・空なら全部。"""
    try:
        t = (ROOT / "live" / "only_units.txt").read_text(encoding="utf-8")
    except FileNotFoundError:
        return frozenset()
    names = frozenset(ln.split("#")[0].strip() for ln in t.splitlines()) - {""}
    # 12-29：「paper:名前」は試算だけ（runner は動かす。ここではデプロイも送信もしない）。全部が paper: でも「空＝全部に出す」にはしない
    return frozenset(n for n in names if not n.startswith("paper:")) or (frozenset({"（送る単位なし）"}) if names else names)


def ledger():
    d = jload_strict(LEDGER)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return d, d.setdefault(day, {"loss_usd": 0.0, "sent": 0, "deploys": 0})


def others_loss():
    """ほかの本番 bot が今日失った額（USD）。1 日の上限は全部の bot の合計で数える（12-23 オーナー指示）。あるのに読めなければ例外（送らない）。"""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # 12-24：受領書を待っている自分の送信の最悪の額（held_usd）も足す。1 日の上限を見る所（execute・非公開・時刻に合わせる道）は全部ここを通る
    # 12-27：ほかの本番 bot が結果を待っている送信の最悪の額（ledger_held.json）も足す。前は終わった分（ledger.json）だけで、待っている間は互いに見えなかった
    bots = ROOT / "live" / "bots"
    held = sum(max(0.0, float(h.get("usd") or 0.0)) for h in map(jload_strict, sorted(bots.glob("*/ledger_held.json"))) if h.get("day") == day)
    return sum(max(0.0, (jload_strict(p).get(day) or {}).get("loss_usd", 0.0)) for p in sorted(bots.glob("*/ledger.json"))) + held + held_usd()


# ---- 12-24：受領書を待つ間、ほかの依頼を止めない（notes/2026-12-24-0500-send-path.md）----
# 前は送る係が 1 本のスレッドで、受領書を待つ間（最短 0.5 秒、最長 51 秒）はどの単位の依頼も見なかった。
# qd-ai-exec の常駐の回（ASYNC_RECEIPT）だけ、受領書は別のスレッドで待つ。まねたのは live/bots/liq_flash_l2/follow.py の guarded_send：
#   送る前に最悪の額（ガス代の上限）を押さえる（held_usd。1 日の上限の計算に入る）→ 結果が出たら次の回の頭で帳簿に入れる → 帳簿を書いてから押さえを外す。
# 帳簿を書くのは今までどおり execute の 1 本だけ（待つスレッドは帳簿に触れない）。同じチェーンは結果が出るまで次を送らない（番号を重ねない）。
# 押さえと結果待ちは live/ai_pending.json にも残し、再起動の後に引き継ぐ（recover_pending）。
ASYNC_RECEIPT = False
SETTLE_POOL = ThreadPoolExecutor(max_workers=8)
_SETTLE_LOCK = threading.RLock()
_HELD = {}          # 押さえの番号 → 結果待ちの最悪の額（USD）
_INFLIGHT = {}      # チェーン → 押さえの番号（結果待ちの取引がある）
_DONE = []          # 結果が出た送信（settle_result の返り値）。次の execute が帳簿に入れてから消す
_GONE = []          # 帳簿には入ったが、結果待ちのファイルから消せなかった行（次の回でもう一度消す。それまで押さえは残す）
_HOLD_SEQ = itertools.count(1)
_WAKE = threading.Event()
_WAITER = [None]


def held_usd():
    """結果待ちの送信の最悪の額の合計。送る係（常駐）はメモリの値。ほかのプロセス（qd-sync が動かす deploy など）は、送る係が残したファイルを読む
    （読めなければ例外＝上限の計算ができないので、呼ぶ側は送らない・出さない）。"""
    if not ASYNC_RECEIPT:
        return sum(float(j.get("cost") or 0.0) for j in (jload_strict(pending_path()).get("jobs") or {}).values())
    with _SETTLE_LOCK:
        return sum(_HELD.values())


def chain_busy(chain):
    with _SETTLE_LOCK:
        return chain in _INFLIGHT


def pending_path():
    return ROOT / "live" / "ai_pending.json"      # 結果待ちの送信（qd-ai-exec だけが書く）


def _pending_write(change):
    """_SETTLE_LOCK の中で呼ぶ。読めない・書けないときは例外（送る前なら、送らない側に倒れる）。"""
    d = jload_strict(pending_path())
    change(d.setdefault("jobs", {}))
    jsave_atomic(pending_path(), d)


def _job_json(job):
    return {k: v for k, v in job.items() if k != "done"}


def hold_add(job):
    """送る前に呼ぶ：最悪の額を押さえ、チェーンを「結果待ち」にし、ファイルに残す。ファイルに書けなければ例外（送らない）。"""
    with _SETTLE_LOCK:
        k = job["hold"] = f"{int(time.time() * 1000)}-{os.getpid()}-{next(_HOLD_SEQ)}"
        _pending_write(lambda jobs: jobs.__setitem__(k, _job_json(job)))
        _HELD[k], _INFLIGHT[job["chain"]] = float(job["cost"]), k
    return k


def hold_sent(job):
    """送った直後：取引のハッシュをファイルに足す。書けなくても送信は取り消せないので例外にしない
    （そのまま再起動すると「ハッシュが分からない結果待ち」になり、最悪の額を損に数える）。"""
    try:
        with _SETTLE_LOCK:
            _pending_write(lambda jobs: jobs.__setitem__(job["hold"], _job_json(job)))
    except Exception as e:  # noqa: BLE001
        print("ai_pending", str(e)[:160])


def hold_drop(job):
    """送らなかった（send_tx が例外）とき：押さえとファイルの行を外す。"""
    with _SETTLE_LOCK:
        k = job.get("hold")
        _HELD.pop(k, None)
        if _INFLIGHT.get(job["chain"]) == k:
            del _INFLIGHT[job["chain"]]
        try:
            _pending_write(lambda jobs: jobs.pop(k, None))
        except Exception as e:  # noqa: BLE001
            print("ai_pending", str(e)[:160])


def _wake():
    _WAKE.set()
    w = _WAITER[0]
    if w is not None:
        w.poke()


LAND_STEP = {"base": 0.2, "arbitrum": 0.25, "optimism": 2.0}      # ブロックの間隔（秒）。12-31：Arbitrum・Optimism を足した（計測だけ）


def landing(chain, rec, last_ok, t_sent):
    """12-26：見つけてから・送ってから、取引の入ったブロックの時刻まで（ms）。Base は 0.2 秒ごとなのに時刻は秒までしか書かれないので、
    秒が変わった所のブロックから数えて 0.2 秒刻みに直す。計測だけ：読めなければ空。
    12-31：Arbitrum は約 0.25 秒ごと（きっちりではない）なので、最大 0.25 秒ほど短く出る。Optimism は 2 秒ごとで、時刻がそのまま使える。"""
    if chain not in LAND_STEP or not rec:
        return {}
    try:
        n = int(rec["blockNumber"], 16)
        ts = {k: int(rpc(chain, "eth_getBlockByNumber", [hex(k), False])["timestamp"], 16) for k in range(n - 5, n + 1)}
        edge = max(k for k in ts if k - 1 in ts and ts[k] > ts[k - 1])
        at = ts[edge] + (n - edge) * LAND_STEP[chain]
        return {"land_after_send_ms": _ms(t_sent, at), "land_after_intent_ms": _ms(last_ok, at), "tx_index": int(rec["transactionIndex"], 16)}
    except Exception:  # noqa: BLE001
        return {}


_HIST_LOCK = threading.Lock()      # 送信の履歴（ai_live_sent.json）を書くのは execute と note_landing の 2 つのスレッド


def note_landing(job, rec):
    """着地の時刻（計測だけ）を、結果を渡してチェーンを空けた後で読み、送信の履歴の同じ取引の行に書き足す。失敗しても何も止めない。
    12-27：前は結果を渡す前に 6 回続けて読んでいて、その間は同じチェーンの次の依頼が待っていた。
    land_after_send_ms は送信の返事が来てから。land_after_post_ms は送り始めてから（返事を待った時間を含む）。"""
    try:
        d = landing(job["chain"], rec, job["last_ok"], job["t_sent"])
        if not d:
            return
        if job["stage"].get("send_ms") is not None:
            d["land_after_post_ms"] = d["land_after_send_ms"] + job["stage"]["send_ms"]
        hp = OUT.with_name("ai_live_sent.json")
        for _ in range(30):      # 行は次の回の頭で書かれる
            with _HIST_LOCK:
                hist = json.loads(hp.read_text(encoding="utf-8")) if hp.exists() else {}
                row = next((x for x in reversed(hist.get("sent") or []) if x.get("tx") == job["h"]), None)
                if row is not None:
                    row["stage_ms"] = {**(row.get("stage_ms") or {}), **d}
                    jsave_atomic(hp, hist)
                    return
            time.sleep(1)
    except Exception as e:  # noqa: BLE001
        print("note_landing", str(e)[:160])


# ガス代のほかに、受領書の l1Fee が別に引かれるチェーン（OP Stack と Scroll）
L1FEE = frozenset({"base", "optimism", "ink", "unichain", "soneium", "worldchain", "mode", "zora", "lisk", "bob", "swellchain", "blast", "scroll", "mantle"})


def fee_paid_usd(chain, rec, npx):
    """受領書から、実際に払ったガス代（USD）。12-27：L1 に書き込む分（l1Fee）も足す。前は L2 の分だけだった（Base で 1 件 0.00002 ドルほど）。
    12-31：Mantle は l1Fee と、使ったガスごとの手数料（operatorFee）も別に引く。15 チェーンの設置の取引で、財布の残高の減りと同じになることを確かめた。"""
    used = int(rec["gasUsed"], 16)
    wei = used * int(rec.get("effectiveGasPrice") or "0x0", 16)
    if chain in L1FEE:
        wei += int(rec.get("l1Fee") or "0x0", 16)
        op = int(rec.get("operatorFeeScalar") or "0x0", 16)      # 新しい版（daFootprintGasScalar がある）は × 100、前の版は ÷ 100 万
        wei += (used * op * 100 if rec.get("daFootprintGasScalar") else used * op // 10 ** 6) + int(rec.get("operatorFeeConstant") or "0x0", 16)
    return wei / 1e18 * npx


def paid_or_est(chain, rec, npx, est):
    """払った額。受領書が無い・項目が足りないときだけ、送る前に見積もった上限 est のまま（少なく書かない側）。"""
    try:
        return fee_paid_usd(chain, rec, npx)
    except (TypeError, KeyError, ValueError):
        return est


def settle_result(job, rec):
    """受領書（無ければ None）から、帳簿に足す数と記録の 1 行を作る。帳簿には触れない（足すのは apply_result）。"""
    chain, to, cost, npx = job["chain"], job["to"], job["cost"], job["npx"]
    used = fee_paid_usd(chain, rec, npx) if rec else cost
    ok_tx = bool(rec) and rec.get("status") == "0x1"
    # 12-22：利益は受領書のログから数える（前は送る前の試算。Moonwell の 5 件は実際の受け取り 0.033 ドルを 0.012 と書いていた）
    got = None
    if ok_tx and "logs" in rec:
        try:
            read, _, usd = cash_delta(chain, to, rec["logs"], CASH.get(chain) or {})
            got = round(usd, 6) if read else None
        except Exception:  # noqa: BLE001
            got = None
    row = {"unit": job["unit"], "chain": chain, "tx": job["h"], "status": rec and rec.get("status"),
           "gas_usd": round(used, 4), "received_usd": got,
           "profit_is": "estimate_before_send" if got is None else "receipt", "why": job["why"][:120],
           # 12-23：intent_age_ms は受領書を待った後の時刻なので「送るまで」ではない。送るまでは age_at_send_ms、そのうち調べる時間は check_ms
           "intent_age_ms": round((time.time() - job["last_ok"]) * 1000),
           "age_at_send_ms": round((job["t_sent"] - job["last_ok"]) * 1000),
           "check_ms": round((job["t_sent"] - job["t_seen"]) * 1000), "sent_at": round(job["t_sent"], 3), "block": rec and int(rec.get("blockNumber") or "0x0", 16),
           "intent_head": job["intent_head"], "pre_open": job["pre"], "stage_ms": job["stage"]}
    if rec and row["block"] and job["intent_head"]:
        row["blocks_to_land"] = row["block"] - job["intent_head"]      # 見つけたブロックから入ったブロックまで（時刻の推計を使わない数え方）
    return {"job": job, "used": used, "ok": ok_tx, "got": got, "row": row}


def note_rest(unit, ok, known, used, sent):
    """取り消しの後の休みを、見込みの大きい依頼だけは待たせないための覚え書き（worth_now・last_send が読む）。この起動の間だけ。再起動の後は、今までどおり休む。"""
    if ok:
        _BAD.pop(unit, None)
        _FREE[unit] = max(_FREE.get(unit, 0), sent)
        return
    n, _, at = _BAD.get(unit, (0, 0.0, 0))
    _BAD[unit] = ((n if sent - at < BAD_FORGET else 0) + 1 if known else BAD_MAX, used, sent)
    _FREE.pop(unit, None)


def last_send(unit, state):
    """間隔を数える元の時刻。取り消しの後は、state に先の時刻が入っている。その休みの間に送ったものが成功したら、成功した送信の時刻から数え直す。"""
    t = state.get(unit, 0)
    return min(t, _FREE[unit]) if unit in _FREE else t


def worth_now(unit, it):
    """取り消しの後の休みを待たずに、送る前の確認へ進めてよい依頼か。"""
    n, used, _ = _BAD.get(unit, (BAD_MAX, 0.0, 0))
    own = unit in EV_UNITS or unit in BURST or unit in PRIVATE or unit in feed_burst.FEED_BURST      # 自分の送り方を持つ単位は、今までどおり休む
    return not own and n < BAD_MAX and _said_net(it) >= BAD_MUL * max(used, 0.0005)


def apply_result(res, today, state, led=None):
    """settle_result の数を、その日の帳簿（today）と単位ごとの最後の送信（state）に足す。順番と中身は 12-23 までの execute と同じ。
    led を渡すと、押さえの番号を帳簿の _settled に足す（数と同じ 1 回の書き込みで残る。その後で止まっても、再起動の後に 2 度数えない）。"""
    job, used, ok_tx, got = res["job"], res["used"], res["ok"], res["got"]
    if led is not None and job.get("hold"):
        led.setdefault("_settled", []).append(job["hold"])
    today["loss_usd"] = round(today["loss_usd"] + used, 6)
    today["sent"] += 1
    # 12-17 01:58：通知とダッシュボード用に、成功・取り消しと利益（送る直前の試算の純益。依頼の why の「純益 X ドル」）を帳簿に残す
    if not ok_tx:
        state[job["unit"]] = job["now"] + SEND_GAP - job["gap"]      # 次は now + SEND_GAP から（間隔の短い単位も、取り消し・受領書なしの後は普通に休む）
    note_rest(job["unit"], ok_tx, res["row"].get("status") is not None, used, job["now"])
    if led is not None and job["unit"] in EV_UNITS and res["row"].get("status") is not None:      # 受領書が無い＝結果不明は、成功の割合に入れない
        rate, k = led.setdefault("_rate", {}), job["unit"] + ("|ok" if ok_tx else "|bad")      # 数だけの形（帳簿は増分を足して合わせる）
        rate[k] = rate.get(k, 0) + 1
    k = "landed" if ok_tx else "reverted" if res["row"].get("status") is not None else "unknown"      # 12-26：受領書が無い＝結果不明は、取り消しに数えない（損は今までどおり最悪の額で足す）
    today[k] = today.get(k, 0) + 1
    net = today.setdefault("unit_net_usd", {})      # 単位ごとの、その日の差し引き（unit_spent が読む）。受け取りが読めない成功は 0 として足す
    net[job["unit"]] = round(net.get(job["unit"], 0.0) + (0.0 if ok_tx and got is None else (got or 0.0) - used), 6)
    pm = re.search(r"純益\s*([0-9.]+)\s*ドル", job["why"])
    if got is not None:
        today["profit_usd"] = round(today.get("profit_usd", 0.0) + max(got, 0.0), 6)
        today["loss_usd"] = round(today["loss_usd"] + max(-got, 0.0), 6)
    elif ok_tx:      # 12-27：受け取った額が受領書から読めない成功は、見込みの額を利益に足さない（前は試算の純益が実際の利益に混ざった）。件数と見込みを別に残す
        today["unpriced"] = today.get("unpriced", 0) + 1
        if pm:
            today["profit_est_usd"] = round(today.get("profit_est_usd", 0.0) + float(pm.group(1)) + used, 6)   # why の純益はガス代を引いた後


def small_share(net, cost, today, limits):
    """純益 net（直前の試算、ドル）の小さい送信が、1 日の枠のうち自分の分（DAY_PART）を使い切っていれば、見送る理由を返す。送ってよければ None。"""
    day = limits.get("n_daily_loss_usd", 0)
    part = next((p for x, p in DAY_PART if net < x and net < x * cost), 1.0) if cost > day * DAY_TINY else 1.0
    if part < 1 and others_loss() + today["loss_usd"] - today.get("deploy_usd", 0.0) + cost > day * part:
        return f"見込みの小さい送信は、1 日の枠の {part:.0%} まで（残りは大きい機会のために残す）"
    return None


def unit_spent(today, unit, it):
    """この単位の今日の損が UNIT_DAY_USD に届いていて、この依頼がそれに見合うほど大きくなければ、見送る理由を返す。送ってよければ None。"""
    lost = -float((today.get("unit_net_usd") or {}).get(unit, 0.0))
    if lost < UNIT_DAY_USD or _said_net(it) >= BAD_MUL * lost:
        return None
    return f"この単位の今日の損 {lost:.2f} ドル（1 本の上限 {UNIT_DAY_USD:g} ドル）"


def _settle_bg(job):
    """別のスレッドで受領書を待つ。帳簿には触れず、結果を _DONE に置いて送る係を起こす。何が起きても、チェーンの「結果待ち」は必ず外す
    （押さえた額は、帳簿に入るまで外さない）。受領書が読めない・計算できないときは、最悪の額を損として数える側に倒す。"""
    res = rec = None
    try:
        try:
            rec = wait_receipt(job["chain"], job["h"], 30)
        except Exception:  # noqa: BLE001
            rec = None
        job["stage"]["receipt_ms"] = _ms(job["t_sent"], time.time())      # 受領書が読めるまで（聞く間隔の刻みを含む）
        try:
            job["done"]()
        except Exception:  # noqa: BLE001
            pass
        try:
            res = settle_result(job, rec)
        except Exception as e:  # noqa: BLE001
            res = settle_result(job, None)
            res["row"]["settle_error"] = str(e)[:160]
    finally:
        with _SETTLE_LOCK:
            if res is None:      # ここまで来るのは想定外：最悪の額を損にする最小の 1 行
                res = {"job": job, "used": job["cost"], "ok": False, "got": None,
                       "row": {"unit": job["unit"], "chain": job["chain"], "tx": job.get("h"), "status": None, "gas_usd": round(job["cost"], 4),
                               "received_usd": None, "profit_is": "estimate_before_send", "why": str(job.get("why"))[:120], "settle_error": "unexpected"}}
            _DONE.append(res)
            if _INFLIGHT.get(job["chain"]) == job["hold"]:
                del _INFLIGHT[job["chain"]]
        _wake()
    note_landing(job, rec)


def take_done():
    with _SETTLE_LOCK:
        return list(_DONE)


def _forget(keys):
    """_SETTLE_LOCK の中で呼ぶ：結果待ちのファイルから消し、消せたら押さえを外す。消せなければ押さえも残す
    （押さえが残るのは安全な側。次の回でもう一度消す）。"""
    try:
        if keys:
            _pending_write(lambda jobs: [jobs.pop(k, None) for k in keys])
    except Exception as e:  # noqa: BLE001
        print("ai_pending", str(e)[:160])
        _GONE.extend(k for k in keys if k not in _GONE)
        return
    for k in keys:
        _HELD.pop(k, None)
        if k in _GONE:
            _GONE.remove(k)


def drop_done(settled):
    """帳簿を書いた後に呼ぶ：結果の列から消し、押さえた額を外す（帳簿に入った後なので、外しても上限の計算から漏れない）。"""
    with _SETTLE_LOCK:
        for res in settled:
            if res in _DONE:
                _DONE.remove(res)
        _forget([res["job"].get("hold") for res in settled] + list(_GONE))


def recover_pending():
    """起動の直後に 1 回：前の起動が残した結果待ちを引き継ぐ（押さえた額・チェーンの結果待ち・送り済みの印）。
    ハッシュが分かるものは受領書を待ち直す。分からないもの（送る直前か直後に止まった）は、最悪の額を損として数える。
    ファイルが読めなければ例外：呼ぶ側は、引き継げるまで execute を始めない（押さえが消えたまま送らない）。"""
    led, _ = ledger()
    before = copy.deepcopy(led)
    with _SETTLE_LOCK:
        jobs = dict(jload_strict(pending_path()).get("jobs") or {})
        booked = [k for k in jobs if k in (led.get("_settled") or [])]      # 帳簿には入っていて、ファイルから消す前に止まった行：数え直さない
        if booked:
            _pending_write(lambda js: [js.pop(k, None) for k in booked])
            jobs = {k: v for k, v in jobs.items() if k not in booked}
    if not jobs:
        return 0
    state, seen = led.setdefault("_last_send", {}), led.setdefault("_sent_hashes", [])
    for job in jobs.values():      # 送り済みの印と最後の送信の時刻（回の終わりに書く前に止まっていても、同じ依頼を 2 度送らない）
        if job.get("hk") and job["hk"] not in seen:
            seen.append(job["hk"])
        state[job["unit"]] = max(state.get(job["unit"], 0), job.get("now") or 0)
    del seen[:-500]
    save_ledger(led, before)
    for k, job in jobs.items():
        job = {**job, "hold": k, "done": lambda: None}
        job["t_sent"] = job.get("t_sent") or job.get("t_seen") or time.time()
        with _SETTLE_LOCK:
            _HELD[k] = float(job["cost"])
            if job.get("h"):
                _INFLIGHT[job["chain"]] = k
        if job.get("h"):
            SETTLE_POOL.submit(_settle_bg, job)
        else:
            res = settle_result(job, None)
            res["row"]["settle_error"] = "再起動でハッシュが分からない：最悪の額を損に数えた"
            with _SETTLE_LOCK:
                _DONE.append(res)
    return len(jobs)


def write_history(report, now):
    """12-20 00:20：送った取引の記録が次の回に上書きされて消え、「どの単位がどの取引で稼いだか」を後から追えなかった。
    送信の履歴を別のファイルに足していく（新しい 300 件）。"""
    if not report["sent"]:
        return
    try:
        hp = OUT.with_name("ai_live_sent.json")
        with _HIST_LOCK:
            hist = (json.loads(hp.read_text(encoding="utf-8")) if hp.exists() else {}).get("sent") or []
            hist += [{**x, "at": jst(now)} for x in report["sent"]]
            jsave_atomic(hp, {"updated": jst(now), "sent": hist[-300:]})
    except Exception:  # noqa: BLE001
        pass


def settle_only(report, now):
    """入口のスイッチが無い・停止スイッチがある回でも、もう出した取引の結果だけは帳簿に入れる（送信はしない）。"""
    settled = take_done()
    if not settled:
        return
    led, today = ledger()
    before = copy.deepcopy(led)
    state = led.setdefault("_last_send", {})
    for res in settled:
        apply_result(res, today, state, led)
        report["sent"].append(res["row"])
    save_ledger(led, before)
    drop_done(settled)
    write_history(report, now)


def _hot(b, unit, now):
    """この単位に、まだ新しい中身のある依頼があるか（先に調べる順番を決めるためだけ。送るかどうかには使わない）。"""
    v = b.get(unit) or {}
    try:
        return bool((v.get("latest") or {}).get("intents")) and now - float(v.get("last_ok") or 0) <= INTENT_MAX_AGE or bool(_waiting(unit, now))
    except (TypeError, ValueError):
        return False


def _said_net(it):
    """依頼の why に単位が書いた「純益 X ドル」。無ければ 0。並べる順番だけに使う（送るかどうかは、直前の試算が決める）。"""
    m = re.search(r"純益\s*([0-9.]+)\s*ドル", str((it or {}).get("why", "")))
    try:
        return float(m[1]) if m else 0.0
    except ValueError:
        return 0.0


def _top_net(b, unit, now):
    """この単位の新しい依頼のうち、いちばん大きい純益の見込み。12-30：同じチェーンは 1 本ずつなので、並んだときは大きい件から送る。"""
    return max((_said_net(i) for i in [*(((b.get(unit) or {}).get("latest") or {}).get("intents") or []), *(w["it"] for w in _waiting(unit, now))]), default=0.0) if _hot(b, unit, now) else 0.0


# ---- 見送った依頼を少しの間だけ取っておく（12-30、notes/2026-12-30-0345-price-not-speed.md） ----
# 単位は同じ借り手の依頼を 30〜60 秒に 1 回しか出さない。送る係は、同じチェーンの結果待ち・単位の間隔・混んでいて入れない値段のときに依頼を捨てていたので、
# 急落の日（機会は 2 ブロック＝約 11 秒）に同時に割れた 2 人目からは、次に頼まれる前に終わっていた。
# 取っておいた依頼も、送る前の確認（試算・閉じ込め・値段・金額の上限・停止スイッチ）は、新しい依頼と同じものを全部通る。
WAIT_SEC, WAIT_AGAIN = 30, 2.0      # 取っておく長さ（単位が作ってから）と、値段・読み取りの失敗で見送ったものを確かめ直すまでの間（秒）
_WAIT = {}                          # (単位, チェーン, data) → {"it": 依頼, "ok": 単位が作った時刻, "head": その時のブロック, "next": 次に確かめてよい時刻}


def _who(it):
    """同じ機会の依頼かを見分ける印：説明文の「純益」より前から、毎回変わる数字（◯ ドル）を除いたもの。例「0x804dba42」「QiDao の清算 0xa9d8… の 123 番」。
    同じ印の新しい依頼が来たら、古いほうを捨てる。読めなければ None（取り替えず、30 秒で消える）。"""
    head, sep, _ = str((it or {}).get("why", "")).partition("純益")
    head = re.sub(r"[0-9][0-9.,]*\s*ドル", "", head).strip()
    return head if sep and "0x" in head else None


def _waiting(unit, now):
    return [w for k, w in list(_WAIT.items()) if k[0] == unit and w["next"] <= now and now - float(w["ok"] or 0) <= WAIT_SEC]


def wait_keep(unit, it, ok, head, now, later=0.0):
    """見送った依頼を取っておく。清算の単位のいつもの道だけ（時刻に合わせる依頼と、自分の入札を持つ Moonwell は今までどおり）。"""
    if (not unit.startswith("fb_liq_") or unit in EV_UNITS or unit in BURST or unit in feed_burst.FEED_BURST or now - float(ok or 0) > WAIT_SEC
            or any(it.get(k) for k in ("opens_at", "due_at", "timed"))):
        return
    _WAIT[(unit, str(it.get("chain", "")), str(it.get("data", "")))] = {"it": it, "ok": ok, "head": head, "next": now + later}


def wait_take(unit, its, v, now):
    """この回に確かめる依頼：新しい依頼に、取っておいた依頼を足す。→ [(依頼, 単位が作った時刻, その時のブロック, 取っておいた依頼か)]
    純益の見込みの大きい順（数字が無ければ並べた順。Moonwell は単位が並べた順のまま）。30 秒を過ぎたもの・同じ借り手の新しい依頼が来たものは捨てる。"""
    ok, heads = v.get("last_ok"), v.get("intent_heads") or {}
    out = [(i, ok, heads.get(str(i.get("chain", ""))), False) for i in its]
    new = {(str(i.get("chain", "")), k) for i in its for k in (str(i.get("data", "")), _who(i)) if k}
    for k, w in [x for x in list(_WAIT.items()) if x[0][0] == unit]:
        if now - float(w["ok"] or 0) > WAIT_SEC or (k[1], k[2]) in new or (k[1], _who(w["it"])) in new:
            _WAIT.pop(k, None)
        elif w["next"] <= now:
            _WAIT.pop(k, None)                 # また見送るなら wait_keep が戻す
            out.append((w["it"], w["ok"], w["head"], True))
    return out if unit in EV_UNITS else sorted(out, key=lambda x: -_said_net(x[0]))


# ---- 番号（nonce）：送る係のプロセスの中では 1 か所で数える ----
# 送った直後は、別の提供元の pending にまだ出ていないことがある（live/bots/liq_flash_l2/bot.py の Outbox と同じ考え・同じ 10 秒）。
# このプロセスが最後に出した番号を覚え、読んだ番号がそれ以下なら次の番号にする。常駐の bot（別のプロセス）の番号はここでは分からない。
NONCE_KEEP_SEC = 10
_NONCE, _NONCE_LOCK = {}, threading.Lock()


# 12-24 オーナー決定（案 C）：常駐の bot（live/bots/liq_flash_l2・liq_morpho_base）とも、最後に出した番号をファイルで知らせ合う。
# 場所と中身は live/bots/liq_flash_l2/bot.py と同じ：live/nonce/<チェーン>.json（QD_NONCE_DIR で変えられる）、
# {"nonce": 番号, "t": UNIX 秒, "owner": 送り元（小文字）, "by": 書いたプログラム}。ロックは持たない。10 秒より古い・別のアドレス・読めないものは使わない。
# 書けない・読めないときは今までどおり（pending と、このプロセスの中の記録だけ）。送る条件・上限・守りは変えない。
def nonce_dir():
    return Path(os.environ.get("QD_NONCE_DIR") or ROOT / "live" / "nonce")


def nonce_shared(chain, now=None):
    try:
        j = json.loads((nonce_dir() / f"{chain.split('@')[0]}.json").read_text(encoding="utf-8"))
        if str(j.get("owner", "")).lower() == OWNER.lower() and 0 <= (time.time() if now is None else now) - float(j["t"]) < NONCE_KEEP_SEC:
            return int(j["nonce"])
    except Exception:  # noqa: BLE001
        pass
    return -1


def nonce_share(chain, nonce):
    try:
        name = chain.split("@")[0]
        if not name or nonce_shared(chain) > nonce:
            return False
        d = nonce_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".{name}.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps({"nonce": int(nonce), "t": time.time(), "owner": OWNER.lower(), "by": "ai_live"}), encoding="utf-8")
        os.replace(tmp, d / f"{name}.json")
        return True
    except Exception:  # noqa: BLE001
        return False


def nonce_pick(chain, read):
    with _NONCE_LOCK:
        last, at = _NONCE.get(chain, (-1, 0.0))
    own = last if time.time() - at < NONCE_KEEP_SEC else -1
    return max(read, own + 1, nonce_shared(chain) + 1)


def nonce_note(chain, nonce):
    """ノードが受け取った取引の番号を覚える（受け取りが確かなときだけ呼ぶ。出せなかった番号を覚えると、次の取引が詰まる）。"""
    _SENT[chain] = time.time()
    with _NONCE_LOCK:
        last, at = _NONCE.get(chain, (-1, 0.0))
        if nonce >= last or time.time() - at >= NONCE_KEEP_SEC:
            _NONCE[chain] = (nonce, time.time())
    nonce_share(chain, nonce)


class Waiter:
    """依頼のフォルダに新しいファイルが置かれたら起きる（Linux の inotify。runner は一時ファイルに書いて os.replace するので「移動して来た」を待つ）。
    使えないとき（Linux でない・フォルダが無い・失敗）は、時間まで眠るだけ＝今までの 0.05 秒ごとの見張りと同じ。
    知らせはただの「起きろ」で、中身は読まない：起きた後に、今までどおりファイルの更新時刻と中身を自分で見る。書く側（qdbot）は何も変えない。"""
    MASK = 0x80 | 0x400 | 0x800       # IN_MOVED_TO | IN_DELETE_SELF | IN_MOVE_SELF
    GONE = 0x400 | 0x800 | 0x8000     # フォルダが消えた・動いた・見張りが外れた（IN_IGNORED）→ 見張りを付け直す

    def __init__(self, path, use=True):
        self.path, self.fd, self.wd, self.libc, self.tried, self.r, self.w = str(path), None, None, None, 0.0, None, None
        self.events, self.use, self.spins = 0, use, 0

    def _open(self):
        if not self.use or not sys.platform.startswith("linux") or self.wd is not None or time.time() - self.tried < 5:
            return
        self.tried = time.time()
        try:
            import ctypes
            import ctypes.util
            if self.libc is None:
                self.libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
            if self.fd is None:
                fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
                if fd < 0:
                    return
                self.fd = fd
                self.r, self.w = os.pipe()
                os.set_blocking(self.r, False)
                os.set_blocking(self.w, False)
            wd = self.libc.inotify_add_watch(self.fd, self.path.encode(), self.MASK)
            self.wd = wd if wd >= 0 else None
        except Exception:  # noqa: BLE001
            self.wd = None

    def poke(self):
        """ほかのスレッドから起こす（受領書が出たとき）。"""
        if self.w is not None:
            try:
                os.write(self.w, b"x")
            except OSError:
                pass

    def wait(self, timeout):
        """timeout 秒まで待つ。フォルダの知らせで起きたら True。"""
        self._open()
        if self.fd is None or self.wd is None:
            _WAKE.wait(timeout)
            _WAKE.clear()
            return False
        import select
        _WAKE.clear()
        t0 = time.time()
        try:
            rd, _, _ = select.select([self.fd, self.r], [], [], timeout)
        except (OSError, ValueError):
            time.sleep(timeout)
            return False
        # 知らせが読み切れずに、待たずに戻り続ける形（CPU を使い切る）への守り：続けて 200 回すぐ戻ったら、inotify をやめて今までの見張りに戻す
        self.spins = self.spins + 1 if time.time() - t0 < 0.001 else 0
        if self.spins >= 200:
            self.use, self.wd = False, None
            print("inotify をやめた（待たずに戻り続けた）")
        got = False
        for fd in rd:
            try:
                buf = os.read(fd, 65536)
            except OSError:
                continue
            if fd != self.fd:
                continue
            got, i = True, 0
            self.events += 1
            while i + 16 <= len(buf):      # struct inotify_event { int wd; uint32 mask, cookie, len; char name[len]; }
                mask, n = int.from_bytes(buf[i + 4:i + 8], sys.byteorder), int.from_bytes(buf[i + 12:i + 16], sys.byteorder)
                if mask & self.GONE:
                    self.wd, self.tried = None, 0.0
                i += 16 + n
        return got


def ready(report):
    if not SWITCH.exists() or KILL.exists():
        report["note"] = "入口のスイッチ /etc/quantdesk/AUTO_RELEASE が無いか、停止スイッチがある。何もしない"
        return None
    if os.environ.get("KMS_KEY_ID"):          # systemd の EnvironmentFile か qd-sync が渡す（ubuntu はファイルを読めないことがある）
        return os.environ["KMS_KEY_ID"]
    env = {}
    try:
        lines = KMS_ENV.read_text().splitlines() if KMS_ENV.exists() else []
    except OSError:
        lines = []
    for line in lines:
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    if not env.get("KMS_KEY_ID"):
        report["note"] = "KMS_KEY_ID が無い"
        return None
    return env["KMS_KEY_ID"]


# ---------------- デプロイ ----------------
def changed_after_review(unit, src):
    """審査の文に「sha256:<64 桁>」があり、今の契約（改行は LF）と違えば True。12-23 paper-judge（P144）：
    審査の一覧は単位の名前だけなので、審査の後に作り手が契約を変えると、確かめていない版がデプロイされる形だった。
    デプロイの前だけに見る（もう出ている契約の送信は止めない）。"""
    m = re.search(r"sha256:([0-9a-f]{64})", str(jload(ROOT / "live" / "ai_reviewed.json", {}).get(unit, "")))
    return bool(m) and hashlib.sha256(src.encode()).hexdigest() != m.group(1)


# 開く時刻が前もって決まっていて、プラスを見てから置くと間に合わない単位。審査済みなら先に置く（BURST・PRE_OPEN・early.UNITS も同じ扱い）
# 12-24 11:00 オーナー決定（「Abracadabra の清算 bot を、試算のプラスを待たずに先にデプロイしてよいですか → いいよ」）：fb_liq_abra_weth_arb だけ。
# プラスが出るのは値下がりで割れた瞬間（約 0.25 秒）だけなので、待つと最初の 1 回を必ず逃す。審査（ai_reviewed.json）・送る前の守り・金額の上限は変わらない
DEPLOY_FIRST = {"fb_liq_midnight_base", "fb_liq_midnight_eth", "fb_liq_abra_weth_arb", "fb_liq_midnight_bid_eth"}      # 最後の 1 つは 12-24 オーナー決定（利益の一部を作り手に払う契約）
# 12-24 14:00 オーナー指示（「あなたが全て判断してデプロイして」）：審査済みのうち、プラスを待つと最初の 1 回を逃し、デプロイ代が小さく、
# 判定役の採算に入るものを先に置く（notes/2026-12-24-1400-place-ahead.md）。開く時刻は決まっていないので、runner の間隔（NO_COOL）は変えない。
# 審査（ai_reviewed.json）・送る前の守り・金額の上限・停止スイッチは変わらない
# 12-24 14:40 オーナー指示（「ガスの残高があること → 後で出せばいいので必要ない」）：残高 0 のチェーンの審査済みも入れる。
# 残高が足りない間は deposit_needed と出るだけで、費用はかからない。入金されたら置く
PLACE_AHEAD = {"fb_liq_revert_base", "fb_liq_revert_arb",
               "fb_liq_aave3_zksync", "fb_liq_venus_zksync", "fb_liq_aave3_xlayer", "fb_liq_morpho_plume", "fb_liq_aave3_sei",
               # 12-26 オーナー「専用の入り口は本番でいいです」「本番にデプロイさせといて」。約 0.02 ドル。機会は 0.4〜0.6 秒で終わるので、依頼が出てから置くと最初の 1 回を必ず逃す
               "fb_liq_moonwell_early_base",
               # 12-29 オーナー「はい」（値段の更新の直前から送る）。約 0.03 ドル。依頼から送るまで 2 秒しか無いので、先に置く
               "fb_liq_moonwell_timed_base",
               # 12-30 オーナー「利益が1ドルでも出るなら本番に出すことに優先してほしい」。機会は急落の時だけなので、出てから置くと最初の 1 回を逃す。
               # 置く費用（12-30 の実測のガス価格）と 30 日の見込み：fluid_poly 約 0.06／39.5、rmm_gnosis 0.001 未満／1.2、mendi_linea 約 0.56／6.3 ドル（約 3 日で戻る）
               "fb_liq_fluid_poly", "fb_liq_rmm_gnosis", "fb_liq_mendi_linea",
               # 12-30 オーナー指示「利益が出ない要因を…全て修正」。契約が無い単位は 30 秒おきにしか動かず（契約があればブロックごと）、相手は 4〜8 秒で取る。
               # 置く費用は約 0.2〜0.37 ドル（L1 の費用が大半。前に 0.0008 ドルと書いたのは誤り）。30 日の見込みは notes/2026-12-30-0010-which-bots-run.md
               "fb_liq_aave3_scroll",
               # 12-31：Compound の割引買いの新しい契約（Base）。約 0.02 ドル。在庫が溜まるのは 1 年に 5〜6 回の急落の時だけで、取れるのは最初の 1 秒なので、依頼が出てから置くと間に合わない
               # 見込みの票：bots/fb_sweep_comet/prospect.json、理由と数字：notes/2026-12-31-2355-comet-sweeper-base.md
               "fb_sweep_comet",
               # 2027-01-01 オーナー「本番出していいですよ」：同じ契約を Arbitrum に。約 0.07 ドル。見込みの票：bots/fb_sweep_comet_arb/prospect.json、数字：notes/2027-01-01-0600-comet-sweeper-arbitrum.md
               "fb_sweep_comet_arb"}


def plus_seen(unit, chain, v):
    """この単位を置いてよいか（置く前だけに見る。もう置いた契約の送信は止めない）。12-23 オーナー決定：審査済みでも、試算のプラスか依頼が
    初めて出た時に置く。前は載せるとすぐ置き、本番の損 9.02 ドルのうち 8.48 ドルがデプロイ代だった（notes/proposals/2026-12-23-deploy-cost.md）。"""
    if unit in DEPLOY_FIRST or unit in PLACE_AHEAD or unit in BURST or unit in PRE_OPEN or unit in early.UNITS or time.time() < PRE_OPEN_ONCE.get(unit, {}).get("until", 0):
        return True
    return trial_plus(chain, v)


def trial_plus(chain, v):
    """試算で確かめたプラスが 1 回以上あるか、このチェーンの依頼が 1 回出たか。"""
    if ((v.get("totals") or {}).get("positive_verified") or 0) >= 1:
        return True
    return any(isinstance(i, dict) and i.get("chain") == chain and not i.get("due_at") and not i.get("wait") for i in (v.get("latest") or {}).get("intents") or [])


def deploy(compile_fn=compile_src, signer_cls=KmsSigner):
    report = {"updated": jst(), "mode": "deploy", "units": {}}
    key = ready(report)
    if not key:
        return finish(report)
    limits = load_limits()
    reg = jload_strict(REG)
    led, today = ledger()
    before, reg0 = copy.deepcopy(led), copy.deepcopy(reg)
    shared_reg = jload(SHARED_REG, {})
    shared0 = copy.deepcopy(shared_reg)
    b = board()
    signer = None
    pick = only_units()
    pick |= {c["contract"] for u, c in moon_timed.MOON_TIMED.items() if u in pick}      # 直前から送る専用の契約は、依頼を出す単位と一緒に置く（試算のプログラムは無いので、一覧には書かない）
    for d in sorted((ROOT / "bots").glob("*/live/live.yaml")):
        unit = d.parent.parent.name
        if pick and unit not in pick:
            continue
        ok, probs, cfg = gate(unit, b)
        if not ok:
            report["units"][unit] = {"gate": probs[:6]}
            continue
        for chain in cfg["chains"]:
            if reg.get(unit, {}).get(chain):
                continue
            if chain_cap(limits, chain) == 0:
                report["units"].setdefault(unit, {})[chain] = "chain_off（limits.yaml で 0）"
                continue
            if cfg.get("shared"):
                # 共有の単位の審査は unit.py（手順を作るプログラム）が相手。審査の後に変わっていたら、つなぐ前にもう一度審査
                if changed_after_review(unit, _read_src(ROOT / "bots" / unit / "unit.py")):
                    report["units"].setdefault(unit, {})[chain] = "unit.py が審査の後に変わった（審査がもう一度要る）"
                    continue
            elif changed_after_review(unit, cfg["src"]):
                report["units"].setdefault(unit, {})[chain] = "契約が審査の後に変わった（審査がもう一度要る）"
                continue
            # 12-24 オーナー指示（「審査が通ったら、paper で利益が出なくてもデプロイしてください」）：審査済みの共有の単位は、プラスを待たずに
            # そのチェーンの共有の契約を置く（チェーンごとに 1 回だけ。2 本目からはつなぐだけ）。未審査の単位は今までどおり待つ
            v = b.get(unit) or {}
            if not (cfg.get("shared") and unit in _reviewed()) and not plus_seen(unit, chain, v):
                report["units"].setdefault(unit, {})[chain] = "plus_waiting（審査済み。試算のプラスか依頼が 1 回出たら置く）"
                continue
            # 12-31 オーナー決定：プラスがまだ無いのに置く・つなぐのは、見込みの票が通った単位と、いま動いている単位（一覧に書いたチェーン）だけ
            why = None if trial_plus(chain, v) else no_ticket(unit, chain)
            if why:
                report["units"].setdefault(unit, {})[chain] = why
                continue
            if cfg.get("shared") and shared_reg.get(chain):      # そのチェーンにもう置いてある：つなぐだけ（費用 0）
                reg.setdefault(unit, {})[chain] = shared_reg[chain]
                report["units"].setdefault(unit, {})[chain] = f"shared {shared_reg[chain]}（置いてある共有の契約を使う。費用 0）"
                continue
            if MAX_DEPLOYS_PER_DAY and today["deploys"] >= MAX_DEPLOYS_PER_DAY:
                report["units"].setdefault(unit, {})[chain] = "daily_cap"
                continue
            try:
                bytecode, _abi = compile_fn(cfg["src"], cfg.get("contract", "Contract"))
                args = [OWNER] + (cfg.get(f"args_{chain}") or [])
                code = "0x" + bytecode + encode(["address"] * len(args), args).hex()
                gas = int(int(rpc(chain, "eth_estimateGas", [{"from": OWNER, "data": code}]), 16) * 1.2)
                max_fee, tip, _ = fees(chain, limits)
                npx = native_usd(chain) or 0
                # 12-30：Scroll は L1 に書き込む分（契約 8.4 KB で 約 0.00012 ETH）が別に要る。数えていなかったので「残高は足りる」と見て出し、口に断られ、
                # 記録には「設置に失敗」とだけ残っていた（取引は出ていない）。足りないときは deposit_needed と出す
                cost = gas * max_fee / 1e18 * npx + l1_cost_usd(chain, code, npx)
                bal = int(rpc(chain, "eth_getBalance", [OWNER, "latest"]), 16) * npx / 1e18
                # 12-22 オーナー指示「費用と残高（デプロイ費の上限・その日の損失との合計・残高 1.5 倍）これは消して」：デプロイ費の上限は無し。
                # 残高が見積もりに足りないと取引自体が出せないので、それだけは見る。送る取引の上限（1 回・1 日）は変えない
                if not npx:
                    report["units"].setdefault(unit, {})[chain] = "price_unknown（ガス代の通貨の値段が分からない）"
                    continue
                # 12-24 meta（P211）：共有の契約は、どの単位から置いても同じ 1 つ。単位の名前で覚えると、失敗した後に次の共有の単位がまた出す
                tried = f"{SHARED_KEY if cfg.get('shared') else unit}@{chain}:{hashlib.sha256(code.encode()).hexdigest()[:12]}"
                if tried in today.setdefault("deploy_failed", []):      # 失敗した同じ契約を同期のたびに出し直して残高を使い切らない
                    report["units"].setdefault(unit, {})[chain] = "deploy_failed（同じ契約は今日はもう出さない）"
                    continue
                if bal < cost:
                    report["units"].setdefault(unit, {})[chain] = f"deposit_needed（残高 ${bal:.4f}・要る額 ${cost:.4f}）"
                    continue
                if burst_quiet(chain):
                    report["units"].setdefault(unit, {})[chain] = "次の回に出す（時刻に合わせて送る単位に番号を譲る）"
                    continue
                signer = signer or signer_cls(key)
                today["deploy_failed"].append(tried)      # 成功したら外す
                save_ledger(led, before)                  # 12-22 meta（P137）：送る前に残す（途中で止められても繰り返さない）。書けなければ送らない
                before = copy.deepcopy(led)
                h = send_tx(chain, signer, None, code, gas, max_fee, tip)
                rec = wait_receipt(chain, h)
                # 12-31：前は、置く前の上限（ガスの枠 1.2 倍 × 基本料金の 2 倍）を、払った額として書いていた。実際の約 2 倍（notes/2026-12-31-0330-audit-check.md）
                paid = paid_or_est(chain, rec, npx, cost)
                today["deploys"] += 1
                today["loss_usd"] = round(today["loss_usd"] + paid, 6)
                today["deploy_usd"] = round(today.get("deploy_usd", 0.0) + paid, 6)      # 送る取引の 1 日の上限には数えない
                if not rec or rec.get("status") != "0x1" or not rec.get("contractAddress"):
                    report["units"].setdefault(unit, {})[chain] = f"deploy_failed {h}"
                    continue
                today["deploy_failed"].remove(tried)
                reg.setdefault(unit, {})[chain] = rec["contractAddress"]
                if cfg.get("shared"):
                    shared_reg[chain] = rec["contractAddress"]
                    jsave_atomic(SHARED_REG, shared_reg)      # すぐ残す（次の単位が同じチェーンにもう 1 つ置かない）
                    shared0 = copy.deepcopy(shared_reg)
                report["units"].setdefault(unit, {})[chain] = f"deployed {rec['contractAddress']}"
            except Exception as e:  # noqa: BLE001
                report["units"].setdefault(unit, {})[chain] = f"error {str(e)[:160]}"
    if reg != reg0:
        jsave_atomic(REG, reg)
    if shared_reg != shared0:
        jsave_atomic(SHARED_REG, shared_reg)
    save_ledger(led, before)
    return finish(report)


# ---------------- 依頼を送る ----------------
def selector_of(abi_or_src, entry):
    """ソースから entry の関数のセレクタ。struct は ABI の形（tuple）に展開する。"""
    src = strip_comments(abi_or_src)
    structs = {}
    for sm in re.finditer(r"struct\s+(\w+)\s*\{([^}]*)\}", src):
        structs[sm.group(1)] = [f.strip().split()[0] for f in sm.group(2).split(";") if f.strip()]

    def canon(t):
        arr = ""
        while t.endswith("]"):
            i = t.rindex("[")
            arr = t[i:] + arr
            t = t[:i]
        t = {"uint": "uint256", "int": "int256"}.get(t, t)
        if t in structs:
            t = "(" + ",".join(canon(x) for x in structs[t]) + ")"
        return t + arr
    # 12-22：中身（{）のある関数を先に見る。interface に同じ名前の宣言（; で終わる）があると、そちらの番号を返して依頼を全部断っていた（Morpho の liquidate）
    m = re.search(rf"function\s+{entry}\s*\(([^)]*)\)[^{{;]*\{{", src) or re.search(rf"function\s+{entry}\s*\(([^)]*)\)", src)
    if not m:
        return None
    types = [canon(re.split(r"\s+", a.strip())[0]) for a in m.group(1).split(",") if a.strip()]
    return "0x" + kec(f"{entry}({','.join(types)})".encode()).hex()[:8]


# ---------------- 閉じ込めの守り（12-18 16:55 オーナー指示） ----------------
# 「dry run でガス代を引いてプラスになればいい。でも sUSDX のように閉じ込められてしまうことは絶対ないようにして」
# 送る直前に同じ取引を試しに動かし（eth_simulateV1、無ければ debug_traceCall）、自分（OWNER と自分の契約）に残るトークンを数える。
# - 換金できるお金（下の CASH：ラップした native・USDC・USDT・DAI・WETH）以外のトークンが 1 つでも増えるなら送らない。
# - 増えるお金の USD − ガス代 が 0 以下なら送らない（dry run の純益がガス代を引いてプラスのときだけ送る）。
# - 試しに動かせない・数えられない・知らないチェーンなら送らない（確かめられないときは送らない側に倒す）。
NATIVE_PSEUDO = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"   # eth_simulateV1 の traceTransfers が native の移動に使う番地
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
T_DEPOSIT = "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"      # WETH9 の Deposit(address indexed dst, uint wad)
T_WITHDRAWAL = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"   # WETH9 の Withdrawal(address indexed src, uint wad)
LLAMA_CHAIN = {"gnosis": "xdai", "zksync": "era", "avalanche": "avax", "hyperevm": "hyperliquid", "kaia-mainnet": "kaia", "cro": "cronos", "flr": "flare", "pls": "pulse", "frax": "fraxtal"}
# 12-24（オーナー決定「Arc のお金の数え方の提案を送る係に入れますか → はい」、notes/proposals/2026-12-24-arc-cash-counting.md）
# ガスの通貨が ERC20 でもあるチェーン：チェーン -> (native の動きを写す番地, 同じお金の ERC20)。
# Arc は USDC（0x3600…、6 桁）がガスの通貨で、USDC の動きは ERC20 経由でも value でも 0xffff…fffe の Transfer（18 桁）に 1 回ずつ写り、
# ERC20 のときは 0x3600… の Transfer（6 桁）も出る（受領書 0xa6094d43… と、公開ノード・サーバーの中継の eth_simulateV1 で確かめた）。
# 数え方（_net_usd）：ERC20 の分は数えず、写し（残高で見る方法では native の増減）だけを native 1 本として数える。両方に出たら数えられないので送らない。
NATIVE_MIRROR = {"arc": ("0xfffffffffffffffffffffffffffffffffffffffe", "0x3600000000000000000000000000000000000000")}
CASH = {   # チェーン -> {トークン（小文字）: 種類}。usd＝ドル建ての安定通貨、price＝値段を DefiLlama で引く
    # 12-24 稼ぎ手（earner-fable-pc）：arc＝USDC（6 桁。ガスの通貨と同じお金）。数え方は上の NATIVE_MIRROR。eth_simulateV1 はサーバーの中継で 4 回中 4 回、
    # eth_createAccessList も通った（status/rpc_answers/earner-fable-20261224-1342-sendcheck-arc.json）。debug_traceCall は使えない。
    "arc": {"0x3600000000000000000000000000000000000000": "usd"},
    # 12-23（稼ぎ手）：WSEI（18 桁）・USDC（6 桁）・USD₮0（6 桁）。symbol()・decimals() を公開 RPC で確かめた
    "sei": {"0xe30fedd158a2e3b13e9badaeabafc5516e95e8c7": "price", "0xe15fc38f6d8c56af07bbcbe3baf5708a2bf42392": "usd",
            "0x9151434b16b9763660705744891fa906f660ecc5": "usd"},
    "ethereum": {"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": "price", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": "usd",
                 "0xdac17f958d2ee523a2206206994597c13d831ec7": "usd", "0x6b175474e89094c44da98b954eedeac495271d0f": "usd"},
    "base": {"0x4200000000000000000000000000000000000006": "price", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": "usd",
             "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca": "usd", "0x50c5725949a6f0c72e6c4a641f24049a917db0cb": "usd"},
    "arbitrum": {"0x82af49447d8a07e3bd95bd0d56f35241523fbab1": "price", "0xaf88d065e77c8cc2239327c5edb3a432268e5831": "usd",
                 "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": "usd", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": "usd",
                 "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": "usd"},
    "optimism": {"0x4200000000000000000000000000000000000006": "price", "0x0b2c639c533813f4aa9d7837caf62653d097ff85": "usd",
                 "0x7f5c764cbc14f9669b88837ca1490cca17c31607": "usd", "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58": "usd",
                 "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": "usd"},
    "polygon": {"0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": "price", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": "price",
                "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359": "usd", "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": "usd",
                "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": "usd", "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063": "usd"},
    "scroll": {"0x5300000000000000000000000000000000000004": "price", "0x06efdbff2a14a7c8e15944d1f4a48f9f95f663a4": "usd"},
    "gnosis": {"0xe91d153e0b41518a2ce8dd3d7944fa863463a97d": "usd", "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83": "usd"},
    "ink": {"0x4200000000000000000000000000000000000006": "price"},
    # 12-23 稼ぎ手：zksync＝WETH（18 桁）・USDC・USDC.e・USDT（6 桁）。symbol()・decimals() を公開 RPC で読んだ（17:40）
    "zksync": {"0x5aea5775959fbc2557cc8789bc1bf90a239d9a91": "price", "0x1d17cbcf0d6d143135ae902365d2e5e2a16538d4": "usd",
               "0x3355df6d4c9c3035724fd0e3914de96a5a83aaf4": "usd", "0x493257fd37edb34451f62edf8d2a0c418852ba4c": "usd"},
    # 12-19 オーナー指示「Mantle を本番に出す」。symbol() をサーバーの RPC で確かめた（status/rpc_answers/pc-20261219-1330-mantle-live-check.json）：
    # WMNT・WETH・USDC・USDT。稼ぎ手が中継に使う USDT0（0x779ded0c…）は決まりの一覧（ラップした native・WETH・USDC・USDT・DAI）に無いので入れない
    "mantle": {"0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8": "price", "0xdeaddeaddeaddeaddeaddeaddeaddeaddead1111": "price",
               "0x09bc4e0d864854c6afb6eb9a9cdf58ac190d0df9": "usd", "0x201eba5cc46d216ce6dc03f6a759e8e766e956ae": "usd"},
    # 12-19 オーナー指示「本番の契約を持って動いてる単位を全て本番に」。symbol・decimals をサーバーの RPC で確かめた
    # （status/rpc_answers/pc-20261219-2255-cash-*.json）：avalanche＝WAVAX・WETH.e・USDC・USDt・DAI.e、bsc＝WBNB・ETH・USDC・USDT・DAI、
    # hyperevm＝WHYPE・USDC（USDT0 は決まりの一覧に無いので入れない）
    "avalanche": {"0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7": "price", "0x49d5c2bdffac6ce2bfdb6640f4f80f226bc10bab": "price",
                  "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e": "usd", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7": "usd",
                  "0xd586e7f844cea2f87f50152665bcbc2c279d8d70": "usd",
                  # 12-23 paper-judge：橋の USDC.e・USDT.e（6 桁）。symbol・decimals をサーバーの RPC で確かめた（status/rpc_answers/judge-20261223-0200-cash-avax.json）
                  "0xa7d7079b0fead91f3e65f86e8915cb59c1a4c664": "usd", "0xc7198437980c041c805a1edcba50c1ce5db95118": "usd"},
    "bsc": {"0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c": "price", "0x2170ed0880ac9a755fd29b2688956bd959f933f8": "price",
            "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d": "usd", "0x55d398326f99059ff775485246999027b3197955": "usd",
            "0x1af3f329e8be154074d8769d1ffa4ee058b1dbc3": "usd"},
    "hyperevm": {"0x5555555555555555555555555555555555555555": "price", "0xb88339cb7199b77e23db6e890353e22632ba630f": "usd"},
    # 12-22：celo＝CELO（native そのもの）・WETH・USDC・USDT。symbol・decimals を forno.celo.org と publicnode の 2 つで確かめた
    "celo": {"0x471ece3750da237f93b8e339c536989b8978a438": "price", "0xd221812de1bd094f35587ee8e174b07b6167d9af": "price",
             "0xceba9300f2b948710d2653dd7b07f33a8b32118c": "usd", "0x48065fbbe25f71c9282ddf5e1cd6d6a887483d5e": "usd"},
    # 12-22（稼ぎ手）：kaia-mainnet＝WKAIA（ラップした native。symbol は WKLAY・18 桁）・USDT（symbol は USD₮・6 桁）。symbol()・decimals() を公開 RPC で読んだ
    "kaia-mainnet": {"0x19aac5f612f524b754ca7e7c41cbfa2e981a4432": "price", "0xd077a400968890eacc75cdc901f0356c943e4fdb": "usd"},
    # 12-22 paper-judge：cro＝WCRO・WETH・USDC・USDT・DAI。symbol・decimals をサーバーの RPC で確かめた（status/rpc_answers/judge-20261222-2300-cro-cash.json）
    "cro": {"0x5c7f8a570d578ed84e63fdfa7b1ee72deae1ae23": "price", "0xe44fd7fcb2b1581822d0c862b68222998a0c299a": "price",
            "0xc21223249ca28397b4b6541dffaecc539bff0c59": "usd", "0x66e428c3f67a68878562e79a0234c1f83c208770": "usd",
            "0xf2001b145b43032aaf5ee2884e456ccd805f677d": "usd"},
    # 12-23（稼ぎ手）：berachain＝WBERA（ラップした native）・WETH・USDC.e（橋の USDC、6 桁）。symbol()・decimals() を公開 RPC で読んだ。
    # HONEY（0xfcbd14dc…、symbol は "BUSD"）と USD₮0（0x779ded0c…）は決まりの一覧に無いので入れない
    "berachain": {"0x6969696969696969696969696969696969696969": "price", "0x2f6f07cdcf3588944bf4c42ac74ff24bf56e7590": "price",
                  "0x549943e04f40284185054145c6e4e9568c1d3241": "usd"},
    # 12-23 paper-judge：linea＝WETH・USDC・USDT。symbol・decimals をサーバーの RPC で確かめた（status/rpc_answers/judge-20261223-0200-cash-linea.json）
    "linea": {"0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f": "price", "0x176211869ca2b568f2a7d4ee941e073a821ee1ff": "usd",
              "0xa219439258ca9da29e9cc4ce5596924745e12b93": "usd"},
    # 12-23（稼ぎ手）：flr（Flare）＝WFLR（ラップした native、18 桁）・USDC.e（橋の USDC、6 桁）。symbol()・decimals() を公開 RPC で読んだ。
    # USDT0（0xe7cd86e1…）は決まりの一覧に無いので入れない（fb_liq_morpho_flr は利益を同じ取引で WFLR に替える）
    "flr": {"0x1d80c49bbbcd1c0911346656b529df9e5c2f783d": "price", "0xfbda5f676cb37624f28265a144a48b0d6e87d3b6": "usd"},
    # 12-23 paper-judge：pls（PulseChain）＝WPLS（ラップした native、18 桁）。symbol・decimals をサーバーの RPC で確かめた（status/rpc_answers/judge-20261223-0800-cash-pls.json）
    "pls": {"0xa1077a294dde1b09bb078844df40758a5d0f9a27": "price"},
    # 12-23 builder-pc：plume-mainnet＝WPLUME（ラップした native、18 桁）。symbol()・decimals() を公開 RPC で読んだ。pUSD（0xdddd73f5…）は決まりの一覧に無いので入れない
    "plume-mainnet": {"0xea237441c92cae6fc17caaf9a7acb3f953be4bd1": "price"},
    # 12-23 22:00 paper-judge：okb（X Layer）＝WOKB（ラップした native、18 桁）・USDC（6 桁）。symbol・decimals をサーバーの RPC で確かめた
    # （status/rpc_answers/judge-20261223-2000-okb-cash.json）。USDG・USD₮0 は入れない（fb_liq_aave3_xlayer は利益を同じ取引で USDC に替える）
    "okb": {"0xe538905cf8410324e03a5a23c1c177a474d59b2b": "price", "0xb6ceceab302e2e4948951ee7843fc24e92933061": "usd"},
    # 12-23 23:00 paper-judge：unichain＝WETH（18 桁）・USDC（6 桁）。symbol・decimals と、閉じ込めの確認の読み取り（eth_simulateV1・debug_traceCall）をサーバーの RPC で確かめた
    # （status/rpc_answers/judge-20261223-2200-cash-unichain.json）。USD₮0（0x9151434b…）は決まりの一覧に無いので入れない＝USD₮0 で利益が残る依頼は送られない
    "unichain": {"0x4200000000000000000000000000000000000006": "price", "0x078d782b760474a361dda0af3839290b0ef57ad6": "usd"},
    # 12-24 稼ぎ手（earner-pc）：frax（Fraxtal）＝WFRAX（ラップした native の FRAX、18 桁）・USDC（6 桁）。symbol()・decimals() を公開 RPC で読み、
    # 閉じ込めの確認の読み取り（eth_simulateV1・debug_traceCall・eth_createAccessList）が通ることも確かめた。frxUSD・dUSD は決まりの一覧に無いので入れない（fb_liq_dlend_frax は利益を同じ取引で USDC に替える）
    "frax": {"0xfc00000000000000000000000000000000000002": "price", "0xdcc0f2d8f90fde85b10ac1c8ab57dc0ae946a543": "usd"},
    # 12-24 作り手（builder-fable-pc）：monad＝WMON（ラップした native、18 桁）・USDC（6 桁）。symbol()・decimals() を公開 RPC（tools/rpc_quick.py）で読んだ。
    # AUSD は決まりの一覧に無いので入れない（fb_liq_morpho_monad は利益を USDC で受け取る）。NATIVE_CG の "monad"（CoinGecko の名前）と、
    # 閉じ込めの確認の読み取り（eth_simulateV1・debug_traceCall）が Monad で通るかは未確認＝通らなければ送られない（判定役が確かめる）
    "monad": {"0x3bd359c1119da7da1d913d1c4d2b7c461115433a": "price", "0x754704bc059f8c67012fed69bc8a327a5aafb603": "usd"},
    # 12-24 稼ぎ手（earner-pc）：megaeth＝WETH（18 桁）だけ。symbol()・decimals() を公開 RPC で読んだ。USDm・USDT0 は決まりの一覧に無いので入れない
    # （fb_liq_aave3_megaeth は利益を同じ取引で WETH に替える）。eth_simulateV1・debug_traceCall・eth_createAccessList は公開ノードで通った（サーバーの中継では未確認）
    "megaeth": {"0x4200000000000000000000000000000000000006": "price"},
    # 12-25 稼ぎ手（earner-pc）：soneium＝WETH（18 桁）だけ。symbol()・桁を公開 RPC で読んだ（fb_liq_aavefork_sake_soneium は利益を同じ取引で WETH に替える）。
    # eth_simulateV1・eth_createAccessList は公開ノードで通った（debug_traceCall は 403。サーバーの中継では未確認）。USDC.e・SONE は入れない＝残れば送らない
    "soneium": {"0x4200000000000000000000000000000000000006": "price"},
    # 12-25 稼ぎ手（earner-pc）：xdc＝WXDC（ラップした native、18 桁）・USDC（6 桁）。symbol()・桁を公開 RPC で読んだ。公開ノードでは eth_simulateV1 は無く debug_traceCall は 403、
    # eth_createAccessList と eth_call の override は通った＝残高で見る方法で確かめる。サーバーの中継では未確認。NATIVE_CG の "xdce-crowd-sale" で値段が返るかも未確認（返らなければ送られない）
    "xdc": {"0x951857744785e80e2de051c32ee7b25f9c458c42": "price", "0xfa2958cb79b0491cc627c1557f441ef849ca8eb1": "usd"},
    # 12-25 05:51 paper-judge：robinhood＝WETH（18 桁、ガス代も ETH）だけ。symbol・decimals と eth_simulateV1 をサーバーの RPC で確かめた
    # （status/rpc_answers/judge-20261225-0446-cash-robinhood.json・tbc-1-20261225-0250-cash-robinhood.json。debug_traceCall・eth_createAccessList は無い）。USDG は決まりの一覧に無いので入れない＝残れば送らない
    "robinhood": {"0x0bd7d308f8e1639fab988df18a8011f41eacad73": "price"},
    # 12-25 10:00 paper-judge：sonic＝wS（18 桁）・USDC（6 桁）・WETH（18 桁）。symbol・decimals と eth_simulateV1 をサーバーの RPC で確かめた（status/rpc_answers/judge-20261225-0551-cash-sonic.json）
    "sonic": {"0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38": "price", "0x29219dd400f2bf60e5a23d13be72b486d4038894": "usd", "0x50c42deacd8fc9773493ed674b675be577f2634b": "price"},
    # 12-25 10:00 paper-judge：plasma＝WXPL（18 桁）・USD₮0（6 桁）・WETH（18 桁）。同じく status/rpc_answers/judge-20261224-1910-plasma-cash.json。値段が返るかは未確認（返らなければ送られない）
    "plasma": {"0x6100e367285b01f48d07953803a2d8dca5d19873": "price", "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb": "usd", "0x9895d81bb462a195b4922ed7de0e3acd007c32cb": "price"},
    # 12-25 稼ぎ手（earner-fable-pc）：manta＝WETH（18 桁、ガス代も ETH）・USDC（6 桁）・USDT（6 桁）。symbol()・decimals()・name() を公開 RPC で読んだ。
    # 閉じ込めの確認の読み取り（eth_simulateV1・debug_traceCall・eth_createAccessList）と state override つきの eth_call がサーバーの中継で通った
    # （status/rpc_answers/earner-fable-pc-20261225-1032-guard-manta.json）。katana は同じ確認が通った（debug_traceCall だけ不可）が、通貨が vbUSDC・vbUSDT・vbETH で
    # 決まりの一覧（ラップした native・WETH・USDC・USDT・DAI）に当たるかをオーナーに聞いている（notes/proposals/2026-12-25-katana-cash.md）ので入れない
    "manta": {"0x0dc808adce2099a9f62aa87d9670745aba741746": "price", "0xb73603c5d87fa094b7314c74ace2e64d165016fb": "usd", "0xf417f5a458ec102b90352f697d6e2ac3a3d2851f": "usd"},
}
# 12-23 22:00 paper-judge：DefiLlama でのチェーンの名前を確かめていないチェーンの、ラップした native。1 枚はいつでも native 1 枚にほどけるので、native の値段で数える
WRAPPED_NATIVE = {"plume-mainnet": "0xea237441c92cae6fc17caaf9a7acb3f953be4bd1", "okb": "0xe538905cf8410324e03a5a23c1c177a474d59b2b",
                  "xdc": "0x951857744785e80e2de051c32ee7b25f9c458c42",
                  "frax": "0xfc00000000000000000000000000000000000002",
                  "megaeth": "0x4200000000000000000000000000000000000006", "soneium": "0x4200000000000000000000000000000000000006",
                  "robinhood": "0x0bd7d308f8e1639fab988df18a8011f41eacad73", "plasma": "0x6100e367285b01f48d07953803a2d8dca5d19873",
                  "manta": "0x0dc808adce2099a9f62aa87d9670745aba741746"}      # 12-25：manta の WETH は ETH の値段で数える（DefiLlama でのチェーンの名前は確かめていない）


def _sim_logs(chain, to, data, over=None, tag="latest"):
    """同じ取引を試しに動かしたときのログ（Transfer を数えるため）。動かせなければ例外。"""
    call = {"from": OWNER, "to": to, "data": data}
    try:
        r = rpc(chain, "eth_simulateV1", [{"blockStateCalls": [{**({"stateOverrides": over} if over else {}), "calls": [call]}], "traceTransfers": True}, tag], timeout=30)
        c = r[0]["calls"][0]
        if c.get("status") != "0x1":
            raise RuntimeError(f"試しに動かすと取り消し：{str(c.get('error'))[:160]}")
        return c.get("logs") or []
    except RuntimeError as e:
        if "取り消し" in str(e):
            raise
    tr = rpc(chain, "debug_traceCall", [call, tag, {"tracer": "callTracer", "tracerConfig": {"withLog": True}, **({"stateOverrides": over} if over else {})}], timeout=30)
    if tr.get("error"):
        raise RuntimeError(f"試しに動かすと取り消し：{str(tr.get('error'))[:160]}")
    out, stack = [], [tr]
    while stack:
        f = stack.pop()
        if f.get("error"):                   # 途中で取り消された呼び出し：中身ごと無かったことになる
            continue
        out += f.get("logs") or []
        stack += f.get("calls") or []
        frm, dst = (f.get("from") or "0x").lower(), (f.get("to") or "0x").lower()
        # native の出入り。delegatecall・callcode の value は動かないお金なので数えない
        if f is not tr and f.get("type") not in ("DELEGATECALL", "CALLCODE", "STATICCALL") and int(f.get("value") or "0x0", 16) \
                and {frm, dst} & {OWNER.lower(), to.lower()}:
            out.append({"address": NATIVE_PSEUDO, "topics": [T_TRANSFER, "0x" + frm[2:].rjust(64, "0"), "0x" + dst[2:].rjust(64, "0")],
                        "data": f["value"]})
    return out


# 12-23 18:40：eth_simulateV1 も debug_traceCall も使えないチェーンがある。サーバーの中継で 3 回ずつ試すと、Avalanche は 6 回中 1 回、
# Flare・Kaia・Scroll は 0 回しか動かず、そこに出した 11 単位は機会があっても「試しに動かせない」で 1 本も送れなかった。
# → ログの代わりに残高を直接比べる。(1) eth_createAccessList で、その取引が触る契約を全部出す（残高が動くトークンは必ず触る）
#   (2) eth_call の state override で OWNER の番地に計りもの（live/probe/BalanceProbe.sol。デプロイしない）を置き、
#   同じ取引の前と後で、触った契約すべての balanceOf（OWNER と自分の契約）と native の残高を読む。
# 守りの中身は同じ：CASH 以外が 1 つでも増えるなら送らない・増えた USD がガス代以下なら送らない・読めなければ送らない。
PROBE_FIRST = {"avalanche", "flr", "kaia-mainnet", "scroll", "zksync"}      # ログを出す方法が無い（ほぼ無い）と測ったチェーン：待たずに残高で見る
PROBE_MAX = 150                                                   # 触る契約がこれより多い取引は確かめない（＝送らない）
PROBE_CODE = "0x" + (
    "6080604052600436106100225760003560e01c80630fb5c7e01461002e57600080fd5b3661002957005b600080fd5b34801561003a57600080fd5b50"
    "61004e6100493660046103ca565b610065565b60405161005c9291906104e2565b60405180910390f35b6060806100738785856100ff565b91506000"
    "80886001600160a01b03168888604051610092929190610510565b6000604051808303816000865af19150503d80600081146100cf57604051915060"
    "1f19603f3d011682016040523d82523d6000602084013e6100d4565b606091505b5091509150816100e657805160208201fd5b6100f18987876100ff"
    "565b925050509550959350505050565b60608161010d816002610536565b61011890600261054d565b67ffffffffffffffff81111561013057610130"
    "610560565b604051908082528060200260200182016040528015610159578160200160208202803683370190505b50915060005b8181101561022957"
    "61019785858381811061017c5761017c610576565b9050602002016020810190610191919061058c565b30610298565b836101a3836002610536565b"
    "815181106101b3576101b3610576565b6020026020010181815250506101ef8585838181106101d4576101d4610576565b9050602002016020810190"
    "6101e9919061058c565b87610298565b836101fb836002610536565b61020690600161054d565b8151811061021657610216610576565b6020908102"
    "91909101015260010161015f565b504782610237836002610536565b8151811061024757610247610576565b60209081029190910101526001600160"
    "a01b0385163182610269836002610536565b61027490600161054d565b8151811061028457610284610576565b602002602001018181525050509392"
    "505050565b60006213d6205a116102d65760405162461bcd60e51b815260206004820152600360248201526267617360e81b60448201526064016040"
    "5180910390fd5b6040516001600160a01b0383811660248301526000918291861690620f42409060440160408051601f198184030181529181526020"
    "820180516001600160e01b03166370a0823160e01b1790525161032e91906105ae565b6000604051808303818686fa925050503d806000811461036a"
    "576040519150601f19603f3d011682016040523d82523d6000602084013e61036f565b606091505b509150915081801561038357506020815110155b"
    "61038f576000196103a3565b808060200190518101906103a391906105dd565b925050505b92915050565b80356001600160a01b03811681146103c5"
    "57600080fd5b919050565b6000806000806000606086880312156103e257600080fd5b6103eb866103ae565b9450602086013567ffffffffffffffff"
    "8082111561040857600080fd5b818801915088601f83011261041c57600080fd5b81358181111561042b57600080fd5b89602082850101111561043d"
    "57600080fd5b60208301965080955050604088013591508082111561045b57600080fd5b818801915088601f83011261046f57600080fd5b81358181"
    "111561047e57600080fd5b8960208260051b850101111561049357600080fd5b9699959850939650602001949392505050565b600081518084526020"
    "80850194506020840160005b838110156104d7578151875295820195908201906001016104bb565b509495945050505050565b6040815260006104f5"
    "60408301856104a6565b828103602084015261050781856104a6565b95945050505050565b8183823760009101908152919050565b634e487b7160e0"
    "1b600052601160045260246000fd5b80820281158282048414176103a8576103a8610520565b808201808211156103a8576103a8610520565b634e48"
    "7b7160e01b600052604160045260246000fd5b634e487b7160e01b600052603260045260246000fd5b60006020828403121561059e57600080fd5b61"
    "05a7826103ae565b9392505050565b6000825160005b818110156105cf57602081860181015185830152016105b5565b506000920191825250919050"
    "565b6000602082840312156105ef57600080fd5b505191905056fea164736f6c6343000818000a")


def _touched_zksync(tx):
    """zkSync 用（12-23 稼ぎ手、P178）：eth_createAccessList も eth_simulateV1 も無く、debug_traceCall は onlyTopCall を書かないと断られる。
    trace にログの欄は無い（「何も残らない」に見える）ので、増減には使わず、呼び出しの木に出てくる番地を全部並べるのにだけ使う。"""
    tr = rpc("zksync", "debug_traceCall", [tx, "latest", {"tracer": "callTracer", "tracerConfig": {"withLog": True, "onlyTopCall": False}}], timeout=15)
    if tr.get("error") or tr.get("revertReason"):
        raise RuntimeError(f"試しに動かすと取り消し：{str(tr.get('revertReason') or tr.get('error'))[:160]}")
    if not tr.get("calls"):
        raise RuntimeError("呼び出しの木が空：触る契約を並べられない")
    out, stack = set(), [tr]
    while stack:
        f = stack.pop()
        out |= {(f.get(k) or "").lower() for k in ("from", "to")}
        stack += f.get("calls") or []
    return [{"address": a} for a in out if a and int(a, 16) > 0xffff]      # 0xffff まではチェーンの組み込みの契約


def _probe_net(chain, to, data, fee=None):
    """同じ取引を試しに動かし、{トークン: 自分（OWNER と契約）の残高の増減} を返す。確かめられなければ例外。"""
    tx = {"from": OWNER, "to": to, "data": data}
    # この方法だけは提供元が「送り手がガス代を払えるか」も見る（手数料 0 は断られる）。省くと提供元の大きな既定値で残高不足になるので、
    # 本番で送るときのガスの量（一覧を付けると増えるので 1.5 倍）と、次のブロックに入れる下限の手数料を渡す
    pay = {"gas": hex(int(fee[0] * 1.5)), "maxFeePerGas": hex(fee[1]), "maxPriorityFeePerGas": "0x0"} if fee else {}
    r = {"accessList": _touched_zksync(tx)} if chain == "zksync" else rpc(chain, "eth_createAccessList", [{**tx, **pay}, "latest"], timeout=15)
    if r.get("error"):
        raise RuntimeError(f"試しに動かすと取り消し：{str(r['error'])[:160]}")
    if not isinstance(r.get("accessList"), list):
        raise RuntimeError("触る契約の一覧が読めない")
    body = data[10:]
    words = {"0x" + body[i + 24:i + 64].lower() for i in range(0, len(body) - 63, 64)      # 引数に出てくる番地も足す（道が変わったときのため）
             if body[i:i + 24] == "0" * 24 and body[i + 24:i + 32].strip("0")}
    return _probe_read(chain, to, data, {x["address"].lower() for x in r["accessList"]} | set(CASH.get(chain) or {}) | words)


def _probe_read(chain, to, data, toks, at=None):
    """toks（トークンの候補）と native の残高が、同じ取引の前と後でどう変わるか。at があれば、時刻だけをその秒に進めて試す。"""
    toks = sorted(set(toks) - {OWNER.lower()})
    if len(toks) > PROBE_MAX:
        raise RuntimeError(f"触る契約が多すぎる（{len(toks)}）")
    arg = encode(["address", "bytes", "address[]"], [to, bytes.fromhex(data[2:]), toks])
    call = {"from": OWNER, "to": OWNER, "data": "0x" + (kec(b"probe(address,bytes,address[])")[:4] + arg).hex()}
    try:
        out = rpc(chain, "eth_call", [call, "latest", {OWNER: {"code": PROBE_CODE}}, *([{"time": hex(int(at))}] if at else [])], timeout=15)
    except RuntimeError as e:
        raise RuntimeError(f"試しに動かすと取り消し：{str(e)[:160]}" if "revert" in str(e).lower() else str(e)) from e
    a, b = decode(["uint256[]", "uint256[]"], bytes.fromhex(out[2:]))      # override が効かない提供元は空を返す → ここで例外
    if not len(a) == len(b) == 2 * len(toks) + 2:
        raise RuntimeError("残高の数が合わない")
    net, bad = {NATIVE_PSEUDO: b[-2] + b[-1] - a[-2] - a[-1]}, 2 ** 256 - 1
    for i, t in enumerate(toks):
        x, y = a[2 * i:2 * i + 2], b[2 * i:2 * i + 2]
        if all(v == bad for v in (*x, *y)):
            continue                                   # balanceOf が無い＝トークンではない（プール・ルーターなど）
        if bad in (*x, *y):
            raise RuntimeError(f"{t} の残高が読めない")
        net[t] = sum(y) - sum(x)
    return net


def sim_early(chain, to, data, stage=None, over=None, tag="latest"):
    """閉じ込めの確認に使う試しの実行（ログで見る方法）を、ほかの読み取りと同時に出しておく（12-24）。返すのは Future か None。
    判断（CASH 以外が残らないか・ガス代を引いてプラスか）は今までどおり no_trap_check が、全部の答えがそろってから行う。
    残高で見る方法のチェーン（PROBE_FIRST）は手数料が決まってからでないと聞けないので、今までどおり後で聞く。"""
    if not CASH.get(chain) or chain in PROBE_FIRST:
        return None
    return AUX_POOL.submit(timed, stage if stage is not None else {}, "r_sim_ms", _sim_logs, chain, to, data, *([over] if over or tag != "latest" else []), *([tag] if tag != "latest" else []))


def _net_after(chain, to, data, cash, fee=None, logs=None):
    """(読めたか, 理由, 残るお金の USD)。ログで見る方法と残高で見る方法のうち、使えるほうで確かめる。
    logs（sim_early の Future）があれば、ログで見る方法はその答えを使う（同じ読み取りを先に出しただけ。失敗の扱いも同じ）。"""
    ways = [lambda: cash_delta(chain, to, logs.result() if logs is not None else _sim_logs(chain, to, data), cash), lambda: _net_usd(chain, _probe_net(chain, to, data, fee), cash)]
    errs = []
    for way in ways[1:] if chain == "zksync" else reversed(ways) if chain in PROBE_FIRST else ways:
        try:
            return way()
        except Exception as e:  # noqa: BLE001
            errs.append(str(e)[:120])
            if "取り消し" in str(e):               # 動かせた結果の取り消し：別の方法で聞き直しても同じ
                break
    return False, "試しに動かせない：" + " / ".join(errs), None


def _token_usd(chain, token, kind):
    if token == NATIVE_PSEUDO or token == WRAPPED_NATIVE.get(chain):
        return native_usd(chain)
    if kind == "usd":
        return 1.0
    return _llama_usd(f"{LLAMA_CHAIN.get(chain, chain)}:{token}")


L1_ORACLE = {"scroll": "0x5300000000000000000000000000000000000002"}      # getL1Fee(bytes) を答える固定の番地。ガスの見積もりに L1 の費用が入らず、混んだ日は無視できないチェーンだけ
L1_HEAD, L1_ROOM = 110, 1.2      # 署名などの分のバイト数と、読んだ値に足す余裕（読んだ値は受領書の 0.83〜2.4 倍・中央値 1.09 倍、bots/fb_liq_aave3_scroll の 40 件）


def l1_cost_usd(chain, data, npx):
    """L1 に書き込む分の費用（USD、いまの値の 1.2 倍）。12-30：Scroll は混んだ日に 1 件 0.2 ドルほどかかるのに、送る直前の計算に入っていなかった。
    要らないチェーンは 0。読めなければ例外（送らない）。"""
    if chain not in L1_ORACLE:
        return 0.0
    raw = bytes.fromhex(data[2:] if isinstance(data, str) else data.hex())
    size = L1_HEAD + len(re.sub(rb"\0+", b"\1\1\1", raw))      # 縮めた後の長さで決まるので、0 の続きは 3 バイトと数える
    r = rpc(chain, "eth_call", [{"to": L1_ORACLE[chain], "data": "0x49948e0e" + encode(["bytes"], [b"\1" * size]).hex()}, "latest"], timeout=3)
    fee = int(r, 16) if r and r != "0x" else 0
    if fee <= 0:
        raise RuntimeError("L1 の費用が読めない")
    return fee / 1e18 * npx * L1_ROOM


def no_trap_check(chain, to, data, gas_usd, fee=None, logs=None):
    """(送ってよいか, 理由, 純益 USD)。自分に残るのが換金できるお金だけで、その価値がガス代を超えるときだけ True。"""
    cash = CASH.get(chain)
    if not cash:
        return False, f"{chain} は換金できるお金の表（CASH）に無い：閉じ込めを確かめられない", None
    ok, why, usd = _net_after(chain, to, data, cash, fee, logs)
    if not ok:
        return False, why, None
    if usd - gas_usd <= 0:
        return False, f"dry run の純益がガス代以下（受け取り {usd:.4f} − ガス {gas_usd:.4f} ドル）", usd - gas_usd
    return True, "", usd - gas_usd


def wraps(logs, cash):
    """包む・ほどく（Deposit・Withdrawal）を、0 番地との Transfer の形に直して足す。WETH9 は包む・ほどくときに Transfer を出さないので、
    ほどいて払った分が引かれず、利益が大きく出すぎていた（12-23 オーナー許可。notes/2026-12-23-0500-cash-delta-weth-wrap.md）。
    CASH にあるトークンだけ。同じ相手・同じ額の 0 番地との Transfer も出すトークンは、2 回数えない。"""
    zero, minted, out = "0x" + "0" * 64, {}, []
    key = lambda lg, a, b: ((lg.get("address") or "").lower(), a.lower(), b.lower(), int(lg.get("data") or "0x0", 16))  # noqa: E731
    for lg in logs:
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0].lower() == T_TRANSFER and (lg.get("address") or "").lower() in cash and zero in (tp[1], tp[2]):
            k = key(lg, tp[1], tp[2])
            minted[k] = minted.get(k, 0) + 1
    for lg in logs:
        tp = lg.get("topics") or []
        if len(tp) != 2 or tp[0].lower() not in (T_DEPOSIT, T_WITHDRAWAL) or (lg.get("address") or "").lower() not in cash:
            continue
        a, b = (zero, tp[1]) if tp[0].lower() == T_DEPOSIT else (tp[1], zero)
        k = key(lg, a, b)
        if minted.get(k):
            minted[k] -= 1
            continue
        out.append({"address": lg["address"], "topics": [T_TRANSFER, a, b], "data": lg["data"]})
    return list(logs) + out


def cash_delta(chain, to, logs, cash):
    """(読めたか, 理由, 自分（KMS のアドレスと契約）に残ったお金の USD)。試しの実行のログにも、本物の受領書のログにも使う。"""
    me = {OWNER.lower(), to.lower()}
    net = {}
    for lg in wraps(logs, cash):
        tp = lg.get("topics") or []
        if len(tp) < 3 or tp[0].lower() != T_TRANSFER:
            continue
        tok = (lg.get("address") or "").lower()
        frm, dst = ("0x" + tp[1][-40:]).lower(), ("0x" + tp[2][-40:]).lower()
        try:
            amt = int(lg.get("data") or "0x0", 16)
        except ValueError:
            return False, f"{tok} の Transfer の量が読めない（ERC721 など）", None
        if frm in me and dst in me:
            continue
        net[tok] = net.get(tok, 0) + (amt if dst in me else 0) - (amt if frm in me else 0)
    return _net_usd(chain, net, cash)


def _net_usd(chain, net, cash):
    """トークンごとの増減 → (よいか, 理由, USD)。CASH に無いトークンが増えていれば「閉じ込めの恐れ」で断る。"""
    usd = 0.0
    if chain in NATIVE_MIRROR:
        mirror, erc = NATIVE_MIRROR[chain]
        net = dict(net)
        a, b = net.pop(mirror, 0), net.pop(NATIVE_PSEUDO, 0)
        if a and b:
            return False, f"{chain}：native の動きが写しと native の両方に出て、数えられない", None
        net.pop(erc, None)                     # 同じお金の ERC20 の分は数えない（写し・native に 1 回ずつ出ている）
        net[NATIVE_PSEUDO] = a or b
    for tok, n in net.items():
        if n == 0:
            continue
        kind = "price" if tok == NATIVE_PSEUDO else cash.get(tok)
        if kind is None:
            if n > 0:
                return False, f"閉じ込めの恐れ：換金できるお金でない {tok} が残る", None
            continue
        px = _token_usd(chain, tok, kind)
        if px is None:
            return False, f"{tok} の値段が取れない", None
        dec = 18
        if tok != NATIVE_PSEUDO:
            try:
                dec = _DEC.get((chain, tok))
                if dec is None:
                    dec = _DEC[(chain, tok)] = int(rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"]), 16)
            except Exception:  # noqa: BLE001
                return False, f"{tok} の桁が取れない", None
        usd += n / 10 ** dec * px
    return True, "", usd


BAL_POOL = ThreadPoolExecutor(max_workers=4)
AUX_POOL = ThreadPoolExecutor(max_workers=16)      # 12-24：POOL の中の仕事（fees）から出す読み取り・番号・試しの実行。POOL に入れ子で出すと詰まるので分ける
PRIV_POOL = ThreadPoolExecutor(max_workers=6)
_PRIV_SEEN = {}
_DEC = {}                                     # (チェーン, トークン) → 桁。変わらないので 1 回だけ聞く
POOL = ThreadPoolExecutor(max_workers=12)      # 送る前の読み取りを同時に聞く（12-26：練習と重なっても待たないよう 6 → 12）
_SIGNERS = {}
# 12-24 計測だけ（送るかどうかには使わない）：工程ごとの所要（ms）。notes/2026-12-24-0330-stage-timing.md
_SEND_MS, _STAGE_SKIP, _PICK = {}, {}, {"seen": {}, "ms": [], "warm": False}


def _ms(a, b):
    return round((b - a) * 1000)


def stage_before(v, chain, t_seen):
    """依頼を受け取るまでの工程：ブロックに気づく → 単位を動かし始める（start_ms）→ 単位が見つけて依頼を書く（step_ms）→ 送る係が調べ始める（pickup_ms）。"""
    out = {}
    try:
        tm, t = v.get("intent_tm") or {}, float(v.get("last_ok") or 0)
        hs, t0 = (tm.get("head_seen") or {}).get(chain), tm.get("t0")
        if hs and t0:
            out["start_ms"] = _ms(hs, t0)
        if t0:
            out["step_ms"] = _ms(t0, t)
        if t:
            out["pickup_ms"] = _ms(t, t_seen)
    except (TypeError, ValueError):
        pass
    return out


def note_pickup(unit, v, now):
    """中身のある新しい依頼を、書かれてから何 ms 後に見たか（最近 500 件）。起動の直後に溜まっていた分は数えない。"""
    p = _PICK
    if p["seen"].get(unit) == v.get("last_ok"):
        return
    p["seen"][unit] = v.get("last_ok")
    if p["warm"]:
        try:
            p["ms"] = p["ms"][-499:] + [_ms(float(v.get("last_ok") or 0), now)]
        except (TypeError, ValueError):
            pass


def pct(xs):
    x = sorted(xs)
    return {"p50": x[len(x) // 2], "p95": x[int((len(x) - 1) * 0.95)], "p99": x[int((len(x) - 1) * 0.99)], "n": len(x)} if x else None


_SKIP_LOG = {"rows": None}                    # 送らなかった依頼の履歴（note_skips）


def note_skips(report, b, out):
    """12-23 07:00 paper-judge（P156）：ai_live_exec.json は 1 秒ごとに書き換わるので、依頼を送らなかった理由が次の秒に消えていた
    （fb_redeem_base_6b29 の初めてのプラス 2 回が、なぜ送られなかったか追えない）。依頼が出ている単位の理由を、1 単位 SKIPS_PER_UNIT 件・全体 SKIPS_MAX 件まで残す。
    同じ回（last_ok）の同じ単位は 1 行にまとめ、最初の理由（first）と最後の理由（why）を持つ。表示だけで、送るかどうかには使わない。"""
    try:
        if _SKIP_LOG["rows"] is None:             # 再起動の後は、書いてあるファイルから続ける
            _SKIP_LOG["rows"] = list(jload(out, {}).get("last_skips") or [])
        rows = _SKIP_LOG["rows"]
        for key, why in report["skipped"].items():
            unit, _, chain = key.partition("@")
            v = b.get(unit) or {}
            its = [i for i in ((v.get("latest") or {}).get("intents") or []) if str(i.get("chain", "")) == chain]
            if not chain or not its or why == "送り済みの依頼":
                continue
            run = round(float(v.get("last_ok") or 0), 3)
            old = next((r for r in rows if r["unit"] == key and r["run"] == run), None)
            if old:
                old["why"] = str(why)[:200]
            else:
                rows.append({"unit": key, "run": run, "at": report["updated"], "age_ms": round((time.time() - run) * 1000),
                             **({"stage_ms": _STAGE_SKIP.pop(key)} if key in _STAGE_SKIP else {}),
                             "intent": str(its[0].get("why", ""))[:100], "head": (v.get("intent_heads") or {}).get(chain),
                             "first": str(why)[:200], "why": str(why)[:200]})
        # 12-23 17:50：全体で 40 件だと、時刻待ちを続ける 1 単位（RAIN）が 23 件を占めて、ほかの単位の理由を押し出していた
        kept, count = [], {}
        for r in reversed(rows):
            count[r["unit"]] = count.get(r["unit"], 0) + 1
            if count[r["unit"]] <= SKIPS_PER_UNIT:
                kept.append(r)
        rows[:] = kept[:SKIPS_MAX][::-1]
        report["last_skips"] = rows
    except Exception:  # noqa: BLE001
        pass


def cached_signer(cls, key):
    """KMS につなぐ口（鍵の値は持たない）を、送るたびに作り直さず使い回す。"""
    k = (cls, key)
    if k not in _SIGNERS:
        _SIGNERS[k] = cls(key)
    return _SIGNERS[k]


# 12-23 オーナー許可「この単位だけ、時刻を進めた試算が通れば開く数秒前に送ることを許しますか → 許可します」。
# ここに書いた単位だけ。単位の依頼（opens_at）だけでは使えない。値は「開く時刻の周期（秒）」で、合わない opens_at は断る。
PRE_OPEN = {"fb_keeper_vlcvx_kick_eth": 7 * 86400}
# 12-24 オーナー許可「12-29 に割れる 1 件を、割れる時刻に合わせて送ってよいですか → はい」（notes/proposals/2026-12-24-aave4-eth-timed.md）。
# この 1 件だけ：単位・借り手・期限（2027-01-01 00:00 JST）が全部合う依頼しか通さない。利息で割れる時刻は前後するので、周期の代わりに
# 「次のブロックの時刻に進めた試算が通るか」で決める。ほかの借り手に広げるときは、オーナーにもう一度聞く
PRE_OPEN_ONCE = {"fb_liq_aave4_eth": {"user": "0xd185e7fafa5d75c7fcb3ff0844fe4c307d8fd57a", "until": 1798729200}}
PRE_ONCE_LATE = 900                          # 見込みの時刻を過ぎても、まだ割れていなければこの秒数まで待つ


def once_ok(unit, data, opens_at):
    """PRE_OPEN_ONCE の許可の中か。借り手は liquidate(uint8,uint256,uint256,address,…) の 4 つ目の引数。"""
    c = PRE_OPEN_ONCE.get(unit)
    return bool(c) and type(opens_at) is int and opens_at < c["until"] and time.time() < c["until"] \
        and data[10 + 64 * 3:10 + 64 * 4].lower() == c["user"][2:].rjust(64, "0")


SLOT = {"ethereum": 12}                      # ブロックの時刻の刻み（秒）。固定のチェーンだけ
PRE_MIN_TIP = 10 ** 7                        # 0.01 gwei も積めないなら送らない


def timed_cap(limits):
    """時刻に合わせて送る単位（PRE_OPEN・BURST）の 1 回の上限（USD）。出せるだけチップに積むので、ほかの上限を上げても 1 ドルまで（12-23）。"""
    return min(limits.get("x_per_tx_usd", 0), limits.get("n_daily_loss_usd", 0), 1)


def pre_open(chain, unit, to, data, opens_at, limits):
    """開く前の送信。次のブロックの時刻が必ず開いた後になるとき（最新のブロックの時刻 + 刻み >= opens_at）だけ、その時刻に進めた試算で確かめる。
    早く送ると 1 つ前のブロックに入って取り消されるので、時計ではなくブロックの時刻で決める。
    返り値：(理由, gas, max_fee, tip, 費用 USD, 送る期限)。もう開いた後（いつもの道へ）なら None。"""
    no = lambda why: (why, 0, 0, 0, 0.0, 0.0)  # noqa: E731
    period, slot, once = PRE_OPEN.get(unit), SLOT.get(chain), once_ok(unit, data, opens_at)
    if not slot or not once and (not period or not isinstance(opens_at, int) or opens_at % period):
        return no("開く前の送信を許していない単位・チェーン・時刻")
    if time.time() < opens_at - 3 * slot:
        return no("まだ開かない")
    head = rpc(chain, "eth_getBlockByNumber", ["latest", False])
    ts, base = int(head["timestamp"], 16), int(head["baseFeePerGas"], 16)
    if once:                                 # 時刻は見込みなので、早くても遅くても、次のブロックの時刻に進めた下の試算が通ったときだけ送る
        if ts > opens_at + PRE_ONCE_LATE:
            return no("見込みの時刻を過ぎた。割れた後は、いつもの先に取られても損 0 の道で出す")
    elif ts >= opens_at:
        return None
    elif ts + slot < opens_at:
        return no("次のブロックではまだ開かない")
    at, cash = ts + slot, CASH.get(chain) or {}
    _, used = _sim_at(chain, to, data, at)
    gas = int(used * 1.3)                    # 使った量は払い戻しの後の値。足りるかは下の試算（gas つき）で確かめる
    logs, _ = _sim_at(chain, to, data, at, gas)
    npx, g = native_usd(chain) or 0, chain_cap(limits, chain)
    if not npx or g == 0:
        return no("ガスの上限・価格")
    bal = int(rpc(chain, "eth_getBalance", [OWNER, "latest"]), 16)
    # 取れるのは 1 ブロックだけ。1 回の上限・ガス価格の上限・残高の範囲でチップを積む（取れたときだけ高く付き、先に取られた取り消しは使うガスが少ない）
    top = min(int(timed_cap(limits) * 0.98 / npx * 1e18 / gas), bal // gas, *([int(g * 1e9)] if g is not None else []))
    tip = top - base * 9 // 8                # base fee が 12.5% 上がっても入る分を残す
    if tip < PRE_MIN_TIP:
        return no(f"上限と残高の範囲では次のブロックに入れない（出せる {top / 1e9:.3f} gwei・base {base / 1e9:.3f}）")
    cost = gas * top / 1e18 * npx
    ok, why, usd = cash_delta(chain, to, logs, cash)
    if not ok:
        return no(why)
    if usd - cost <= 0:
        return no(f"試算の純益がガス代以下（受け取り {usd:.4f} − ガス {cost:.4f} ドル）")
    return "", gas, top, tip, cost, at - 1


# 12-23 オーナー許可「rainも時刻の直前に送るのを許可します」「いきなり本番でいい」。ここに書いた単位だけ。
# RAIN（Polygon、毎日 00:00 UTC）は、開く最初のブロックの先頭 0〜4 番目で取られる。値段より着く順で決まる日がある
# （12-12・12-13 は 484 gwei が 150,251 gwei に勝った）。前のブロックを見てからでは遅いので、ブロックの時刻を計算し、
# 作り始める時刻の前後に、署名を済ませた同じ取引を数本続けて出す（まねた相手 0x51e86f41・0x0d7accc5 と同じ形）。
# 早すぎた分・取った後の分は契約の最初で取り消され、損はそのガス代だけ。全部の合計が 1 回の上限（x_per_tx_usd）に入る値段にする。
BURST = {"fb_keeper_rain_poly": {"chain": "polygon", "period": 86400, "block_sec": 1.5, "keep_native": 2.0,
                                 "check_data": "0x4fd9efc4" + "1".rjust(64, "0"),      # 見えるように試すとき（burst_check）の中身：take(1)
                                 # 作り始める時刻からの秒。先頭 5 番目までに入れる幅は約 0.2〜0.3 秒（12-23 実測 2,181 件）なので 0.09 秒おき
                                 # 12-23 05:30：サーバーの時計で 240 ブロックを数え、先頭 5 番目までに入るのは作り始めの +0.25〜+0.45 秒に見えた取引、
                                 # +0.2 秒より前は約 7 割が 1 つ前のブロックに入ると分かったので後ろへ寄せた（前は -0.35〜+0.28）。送ってから見えるまで約 0.05 秒とみる
                                 "offsets": (0.16, 0.21, 0.26, 0.30, 0.34, 0.38, 0.43, 0.48)}}
# 12-24 オーナー指示「rainやめる」：ここに書いた単位は送らない（予行・時刻の測定もしない、ほかの送信も待たせない）。
# BURST からは消さない：消すと、いつもの道（開いた後の試算で送る）に入ってしまう。戻すときは、ここと bots/<単位>/DISABLED と
# live/bots/liq_flash_l2/bot.py の QUIET の 3 か所（オーナーの指示があるときだけ）
BURST_OFF = {"fb_keeper_rain_poly"}
# 依頼を見たら、開く時刻のこの秒数前から別スレッドで待つ。12-23 の再確認：前は 85 秒。execute は 1 本ずつなので、ほかの単位の
# 受領書待ち（最大 約 55 秒）や値段の読み取り（最大 20 秒）が重なると、受ける時間を過ぎてその日を逃しうる
BURST_ARM_SEC = 300
BURST_PLAN_SEC = 30                          # 送る前の確認を始める時刻（開く前の秒）。前は 14 秒で、読み取りが詰まると間に合わない恐れ
_BURSTS = {}
BURST_POOL = ThreadPoolExecutor(max_workers=12)   # 同じ時刻にほかの単位が POOL を使っていても待たない


def opening_block(stamps, opens_at, step=1.5):
    """古い順のブロックの時刻（整数の秒）から、開く最初のブロックの (本当の時刻, 書かれる時刻)。
    1.5 秒ごとのブロックは差が 1・2・1・2…。差が 2 の直後のブロックがちょうど整数の秒。崩れていれば例外（送らない）。"""
    d = [b - a for a, b in zip(stamps, stamps[1:])]
    if len(d) < 3 or any(x not in (1, 2) for x in d) or any(x == y for x, y in zip(d, d[1:])):
        raise RuntimeError(f"ブロックの間隔が 1.5 秒でない：{d}")
    t = stamps[-1] + (0.0 if d[-1] == 2 else 0.5)
    while int(t) < opens_at:
        t += step
    return t, int(t)


def _retry(fn, until):
    """1 回の読み取りの失敗でその日を逃さない。until（時刻）まで 0.3 秒おきにやり直し、だめなら最後の例外。"""
    while True:
        try:
            return fn()
        except Exception:  # noqa: BLE001
            if time.time() + 0.3 >= until:
                raise
            time.sleep(0.3)


def _stamps(chain, n=5, timeout=4):
    h = int(rpc(chain, "eth_blockNumber", [], timeout=timeout), 16)
    return [int(b["timestamp"], 16) for b in BURST_POOL.map(lambda i: rpc(chain, "eth_getBlockByNumber", [hex(i), False], timeout=timeout), range(h - n + 1, h + 1))]


def next_base(blk):
    """次のブロックの基本料金。EIP-1559 の式で決まるので、余裕を取らずに分かる。"""
    base, used, half = int(blk["baseFeePerGas"], 16), int(blk["gasUsed"], 16), int(blk["gasLimit"], 16) // 2
    if used > half:
        return base + max(base * (used - half) // half // 8, 1)
    return base - base * (half - used) // half // 8


def private_fee(recv_usd, est, base, bal, npx, room_usd, cap):
    """(見送る理由, ガスの上限, maxFeePerGas, チップ, 見込みのガス代 USD)。取り消しはブロックに入らないので、ガスの余裕は 5% だけ。
    どの値段で入っても、払う額は受け取る額を超えない。"""
    gas, used = est * 105 // 100, est * 92 // 100        # 実際に使うのは見積もりの 85〜87%（手元のフォーク 3 件）
    pay = int(PRIVATE_PAY * recv_usd / npx * 1e18 / used)
    top = min(pay, int(room_usd / npx * 1e18 / gas))
    if cap:
        top = min(top, cap)
    if top <= base:
        return f"ガス代が利益か上限を超える（受け取り {recv_usd:.4f}、ガス {used * base / 1e18 * npx:.4f} ドル）", 0, 0, 0, 0.0
    if bal // gas <= base:
        return f"残高不足（要る {gas * base / 1e18:.6f}、ある {bal / 1e18:.6f} ETH）", 0, 0, 0, 0.0
    top = min(top, bal // gas)
    tip = min(max(int((pay - base) * PRIVATE_BID), 1), top - base)
    return None, gas, top, tip, used * (base + tip) / 1e18 * npx


def private_send(chain, to, data, signer_fn, limits, today, waiting):
    """(見送る理由, 記録)。読み取りは全部同時に聞く。守りは今までどおり：試算が通る・閉じ込め無し・1 回と 1 日の上限・停止スイッチ。"""
    t0 = time.time()
    call = {"from": OWNER, "to": to, "data": data}
    q = {"gas": PRIV_POOL.submit(rpc, chain, "eth_estimateGas", [call]), "blk": PRIV_POOL.submit(rpc, chain, "eth_getBlockByNumber", ["latest", False]),
         "bal": PRIV_POOL.submit(rpc, chain, "eth_getBalance", [OWNER, "latest"]), "px": PRIV_POOL.submit(native_usd, chain),
         "logs": PRIV_POOL.submit(_sim_logs, chain, to, data), "nonce": PRIV_POOL.submit(rpc, chain, "eth_getTransactionCount", [OWNER, "latest"])}
    r = {k: f.result() for k, f in q.items()}            # どれか 1 つでも読めなければ例外＝送らない
    if not r["px"] or not CASH.get(chain):
        return "価格か CASH の表が無い", None
    ok, why, recv = cash_delta(chain, to, r["logs"], CASH[chain])
    if not ok:
        return why, None
    g = chain_cap(limits, chain)
    if g is not None and g <= 0:
        return "ガスの上限が 0", None
    spent = others_loss() + today["loss_usd"] - today.get("deploy_usd", 0.0) + max([x["max_usd"] for x in waiting] or [0.0])
    room = min(limits.get("x_per_tx_usd", 0), limits.get("n_daily_loss_usd", 0) - spent) * 0.999
    why, gas, max_fee, tip, cost = private_fee(recv, int(r["gas"], 16), next_base(r["blk"]), int(r["bal"], 16), r["px"], room, int(g * 1e9) if g else None)
    if why:
        return why, None
    if KILL.exists() or burst_quiet(chain):
        return "停止スイッチか、時刻に合わせて送る単位に番号を譲る", None
    nonce = int(r["nonce"], 16)
    h = rpc(chain, "qd_sendPrivate", [raw_tx(1, nonce, signer_fn(), to, data, gas, max_fee, tip)])
    return None, {"tx": h, "nonce": nonce, "at": time.time(), "head": int(r["blk"]["number"], 16), "recv_usd": round(recv, 6), "gas_usd": round(cost, 6),
                  "max_usd": round(gas * max_fee / 1e18 * r["px"], 6), "tip_gwei": round(tip / 1e9, 4), "base_gwei": round(next_base(r["blk"]) / 1e9, 4),
                  "check_ms": round((time.time() - t0) * 1000)}


_PRIV_LOOK = [0.0]


def private_settle(today, report, now):
    """非公開の口に出した取引の結果を拾う。入っていれば帳簿と履歴に書き、時間切れなら損 0 で捨てる。送る係は待たずに次へ進む。"""
    st = jload(PRIV, {})
    waiting = st.get("waiting") or []
    if not waiting or now - _PRIV_LOOK[0] < 4:
        return st
    _PRIV_LOOK[0] = now
    keep, tot = [], st.setdefault("total", {"sent": 0, "landed": 0, "dropped": 0, "reverted": 0})
    for x in waiting:
        try:
            rec = rpc(x["chain"], "eth_getTransactionReceipt", [x["tx"]])
        except Exception:  # noqa: BLE001
            keep.append(x)                               # 読めないうちは捨てない（入った取引の数え落としを防ぐ）
            continue
        if not rec:
            if now - x["at"] < PRIVATE_KEEP:
                keep.append(x)
            else:
                tot["dropped"] += 1
            continue
        try:
            used = int(rec["gasUsed"], 16) * int(rec["effectiveGasPrice"], 16) / 1e18 * (native_usd(x["chain"]) or 0) or x["max_usd"]
        except Exception:  # noqa: BLE001
            used = x["max_usd"]
        ok_tx, got = rec.get("status") == "0x1", None
        if ok_tx:
            try:
                read, _, usd = cash_delta(x["chain"], x["to"], rec.get("logs") or [], CASH.get(x["chain"]) or {})
                got = round(usd, 6) if read else None
            except Exception:  # noqa: BLE001
                got = None
        k = "landed" if ok_tx else "reverted"
        tot[k] += 1
        today[k] = today.get(k, 0) + 1
        today["sent"] += 1
        today["loss_usd"] = round(today["loss_usd"] + used + max(-(got or 0.0), 0.0), 6)
        if ok_tx and got is not None:
            today["profit_usd"] = round(today.get("profit_usd", 0.0) + max(got, 0.0), 6)
        elif ok_tx:                                      # 受け取りが読めない成功は、見込みを利益に足さない（apply_result と同じ）
            today["unpriced"] = today.get("unpriced", 0) + 1
            today["profit_est_usd"] = round(today.get("profit_est_usd", 0.0) + max(x["recv_usd"], 0.0), 6)
        report["sent"].append({"unit": x["unit"], "chain": x["chain"], "tx": x["tx"], "status": rec.get("status"), "gas_usd": round(used, 4), "received_usd": got,
                               "profit_is": "estimate_before_send" if got is None else "receipt", "why": x["why"], "private": True,
                               "age_at_send_ms": x.get("age_ms"), "check_ms": x["check_ms"], "block": int(rec.get("blockNumber") or "0x0", 16), "intent_head": x["head"]})
    st["waiting"] = keep
    jsave_atomic(PRIV, st)
    try:
        jsave(OUT.with_name("ai_live_private.json"), {"updated": jst(now), **st})
    except Exception:  # noqa: BLE001
        pass
    return st


def private_unit(unit, chains, sel, v, limits, today, state, signer_fn, report, now):
    """PRIVATE の単位の依頼を、良い順に 1 本だけ出す。"""
    if now - state.get(unit, 0) < PRIVATE_GAP:
        return
    for it in ((v.get("latest") or {}).get("intents") or [])[:3]:
        chain, data = str(it.get("chain", "")), str(it.get("data", ""))
        to, key = chains.get(chain), f"{unit}@{chain}"
        if chain != PRIVATE[unit] or not to or not re.fullmatch(r"0x[0-9a-fA-F]+", data) or not sel or data[:10].lower() != sel:
            report["skipped"][key] = "チェーンか関数が live.yaml と違う"
            continue
        st = jload(PRIV, {})
        waiting = st.setdefault("waiting", [])
        try:
            why, row = private_send(chain, to, data, signer_fn, limits, today, waiting)
        except Exception as e:  # noqa: BLE001
            why, row = f"試算で取り消し・エラー：{str(e)[:260]}", None
        if why:
            report["skipped"][key] = why
            st["last_skips"] = ((st.get("last_skips") or []) + [{"at": jst(now), "why": why[:200], "intent": str(it.get("why", ""))[:80]}])[-30:]
        else:
            row.update(unit=unit, chain=chain, to=to, why=str(it.get("why", ""))[:120], age_ms=round((time.time() - float(v.get("last_ok") or 0)) * 1000))
            waiting.append(row)
            tot = st.setdefault("total", {"sent": 0, "landed": 0, "dropped": 0, "reverted": 0})
            tot["sent"] += 1
            state[unit] = now
        jsave_atomic(PRIV, st)
        try:
            jsave(OUT.with_name("ai_live_private.json"), {"updated": jst(now), **st})
        except Exception:  # noqa: BLE001
            pass
        if not why:
            return


def raw_tx(cid, nonce, signer, to, data, gas, max_fee, tip):
    import rlp
    f = [cid, nonce, tip, max_fee, gas, bytes.fromhex(to[2:]), 0, bytes.fromhex(data[2:]), []]
    v, r, s = signer.sign_digest(kec(b"\x02" + rlp.encode(f)))
    return "0x" + (b"\x02" + rlp.encode(f + [v, r, s])).hex()


def drop_gone(logs, cash, left):
    """換金できるお金でないトークンのうち、取引で本当の残高が増えていないもの（left(トークン)＝契約と OWNER の合計の増えた量が 0）の記録を外す。
    送るたびに手数料が引かれるトークン（RAIN は 1%）は、全部送り出しても記録の足し引きでは残って見えるため（12-23）。
    1 でも増えていれば外さない＝ cash_delta が「閉じ込め」で止める。読めなければ例外（送らない）。"""
    toks = {(lg.get("address") or "").lower() for lg in logs if (lg.get("topics") or [""])[0].lower() == T_TRANSFER}
    gone = {t for t in toks if t != NATIVE_PSEUDO and t not in cash and left(t) == 0}
    return [lg for lg in logs if (lg.get("address") or "").lower() not in gone]


def _balance_calls(to, tok):
    return [{"to": tok, "data": "0x70a08231" + a[2:].lower().rjust(64, "0")} for a in (OWNER, to)]


def _held(chain, to, tok, block):
    """残高の合計（契約と OWNER）が、入ったブロックの前から後でどれだけ増えたか。"""
    a, b = (sum(int(rpc(chain, "eth_call", [c, hex(n)]), 16) for c in _balance_calls(to, tok)) for n in (block, block - 1))
    return max(0, a - b)


def _left_at(chain, to, data, at, gas, tok):
    """時刻を at に進めた試算で、取引の前から後で増えた量（契約と OWNER の合計）。
    12-23 の再確認：前は後の残高そのものを見ていたので、だれかが OWNER に 1 粒でも送りつけると、毎日「閉じ込め」で送れなくなるところだった。"""
    calls = _balance_calls(to, tok) + [{"from": OWNER, "to": to, "data": data, "gas": hex(gas)}] + _balance_calls(to, tok)
    r = rpc(chain, "eth_simulateV1", [{"blockStateCalls": [{"blockOverrides": {"time": hex(at)}, "calls": calls}]}, "latest"], timeout=4)[0]["calls"]
    if len(r) != 5 or any(c.get("status") != "0x1" for c in r):
        raise RuntimeError(f"{tok} の残りを確かめられない")
    n = [int(c["returnData"], 16) for c in (*r[:2], *r[3:])]
    return max(0, sum(n[2:]) - sum(n[:2]))


def burst_plan(unit, to, data, opens_at, limits):
    """送る前の確認。(ガス, 1 本の max_fee, tip, 本数, 受け取り USD, native の値段)。だめなら例外（送らない）。"""
    c = BURST[unit]
    chain, n = c["chain"], len(c["offsets"])
    stamps = _stamps(chain)
    if stamps[-1] >= opens_at:
        raise RuntimeError("もう開いた")
    _, at = opening_block(stamps, opens_at, c["block_sec"])
    _, used = _sim_at(chain, to, data, at)
    gas = int(used * 1.15)                   # 残高は「本数 × ガス × 値段」を預ける形で見られるので、余りは小さく。足りるかは次の試算で確かめる
    logs, _ = _sim_at(chain, to, data, at, gas)
    npx = native_usd(chain) or 0
    cap = float((limits.get("burst_max_gwei") or {}).get(unit) or 0)
    if not npx or not cap or chain_cap(limits, chain) == 0:
        raise RuntimeError("ガスの上限・価格")
    cash = CASH.get(chain) or {}
    ok, why, usd = cash_delta(chain, to, drop_gone(logs, cash, lambda tok: _left_at(chain, to, data, at, gas, tok)), cash)
    if not ok:
        raise RuntimeError(why)
    base = int(rpc(chain, "eth_getBlockByNumber", ["latest", False], timeout=4)["baseFeePerGas"], 16)
    bal = int(rpc(chain, "eth_getBalance", [OWNER, "latest"], timeout=4), 16) - int(c["keep_native"] * 1e18)
    top = min(int(cap * 1e9), int(timed_cap(limits) * 0.98 / npx * 1e18 / gas / n), bal // (gas * n))
    tip = top - base * 9 // 8
    if tip < 30 * 10 ** 9:                   # Polygon は 25 gwei 未満のチップを受け付けない
        raise RuntimeError(f"上限と残高の範囲では入れない（出せる {top / 1e9:.0f} gwei）")
    cost = gas * n * top / 1e18 * npx
    if usd - cost <= 0:
        raise RuntimeError(f"純益がガス代以下（受け取り {usd:.4f} − 最悪のガス {cost:.4f} ドル）")
    return gas, top, tip, n, usd, npx


def burst(unit, to, data, opens_at, signer, limits):
    """開く時刻に合わせて続けて送る。結果を帳簿と ai_live_burst.json に残す。"""
    c = BURST[unit]
    chain = c["chain"]
    row = {"unit": unit, "chain": chain, "opens_at": opens_at, "at": jst(), "txs": []}
    try:
        time.sleep(max(0.0, opens_at - BURST_PLAN_SEC - 20 - time.time()))
        try:                                   # 値段（外のサイト。最大 20 秒かかりうる）を先に覚えておくための空回し。結果は使わない
            burst_plan(unit, to, data, opens_at, limits)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(max(0.0, opens_at - BURST_PLAN_SEC - time.time()))
        gas, top, tip, n, usd, npx = _retry(lambda: burst_plan(unit, to, data, opens_at, limits), opens_at - 6)
        worst = gas * n * top / 1e18 * npx
        # 帳簿は、ほかの bot が書いている途中で読めないことがある（1 回の失敗でその日を逃さない）
        spent = _retry(lambda: others_loss() + (lambda d: d["loss_usd"] - d.get("deploy_usd", 0.0))(ledger()[1]), opens_at - 5.5)
        if spent + worst > limits.get("n_daily_loss_usd", 0):
            raise RuntimeError("1 日の損失の上限")
        time.sleep(max(0.0, opens_at - 14 - time.time()))      # 番号は、ほかの送信が止まってから（burst_quiet は 20 秒前から）読む
        nonce, cid = _retry(lambda: (int(rpc(chain, "eth_getTransactionCount", [OWNER, "pending"], timeout=3), 16), int(rpc(chain, "eth_chainId", [], timeout=3), 16)), opens_at - 5)
        nonce = nonce_pick(chain, nonce)      # 12-24：番号は 1 か所で数える（このプロセスが直前に出した番号より前に戻らない）
        # まだ 1 本も出していないので、署名の失敗（KMS の一時的な断り）はやり直してよい
        raws = _retry(lambda: list(BURST_POOL.map(lambda i: raw_tx(cid, nonce + i, signer, to, data, gas, top, tip), range(n))), opens_at - 3)
        row.update(expected_usd=round(usd, 4), gwei=round(top / 1e9), gas=gas, worst_usd=round(worst, 4), ready_before_sec=round(opens_at - time.time(), 2))
        # 開くブロックの時刻は、ここで 1 度計算しておく（過去 14 日は 30 秒前の計算でも全部合った）。直前の読み直しが固まったらこれを使う
        first = _retry(lambda: opening_block(_stamps(chain, timeout=1), opens_at, c["block_sec"])[0], opens_at - 2.5)
        time.sleep(max(0.0, opens_at - 4.5 - time.time()))
        BURST_POOL.submit(rpc, chain, "qd_warm", [4], timeout=2)      # 送信の接続を先に開いておく。待たない（前は最大 1 秒待ち、送り始めに食い込みえた）
        time.sleep(max(0.0, opens_at - 4 - time.time()))
        try:
            first = _retry(lambda: opening_block(_stamps(chain, timeout=0.6), opens_at, c["block_sec"])[0], opens_at - 3)
        except Exception as e:  # noqa: BLE001
            row["start_from_early_read"] = str(e)[:120]
        start = first - c["block_sec"]
        if time.time() > start + c["offsets"][5]:      # 遅れても、開く頃に着く分が 3 本残っていれば出す（前は 3 本目を過ぎたら 1 本も出さなかった）
            raise RuntimeError("間に合わない")
        jobs = []
        for off, raw in zip(c["offsets"], raws):
            time.sleep(max(0.0, start + off - time.time()))
            if KILL.exists() or not SWITCH.exists():
                break
            jobs.append((off, time.time() - start, BURST_POOL.submit(rpc, chain, "eth_sendRawTransaction", [raw])))
        led, today = ledger()
        before = copy.deepcopy(led)
        for i, (off, sent_at, j) in enumerate(jobs):
            t = {"offset": off, "sent": round(sent_at, 3)}
            row["txs"].append(t)
            used = gas * top / 1e18 * npx            # 受領書が無ければ最悪の額を損に数える
            try:
                t["tx"] = j.result(15)
                nonce_note(chain, nonce + i)
                rec = wait_receipt(chain, t["tx"], 12)
                if rec:
                    used = int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice", "0x0"), 16) / 1e18 * npx
                    t.update(status=rec["status"], block=int(rec["blockNumber"], 16), index=int(rec["transactionIndex"], 16))
                    if rec["status"] == "0x1":
                        cash = CASH.get(chain) or {}
                        read, _, got = cash_delta(chain, to, drop_gone(rec["logs"], cash, lambda tok: _held(chain, to, tok, t["block"])), cash)
                        t["received_usd"] = round(got, 4) if read else None
                        today["profit_usd"] = round(today.get("profit_usd", 0.0) + max(got or 0.0, 0.0), 6)
            except Exception as e:  # noqa: BLE001
                t["error"] = str(e)[:200]
            t["gas_usd"] = round(used, 6)
            today["loss_usd"] = round(today["loss_usd"] + used, 6)
            today["sent"] += 1
            k = "landed" if t.get("status") == "0x1" else "reverted" if t.get("status") else "unknown"      # 受領書が無い＝結果不明は、取り消しに数えない
            today[k] = today.get(k, 0) + 1
        save_ledger(led, before)
    except Exception as e:  # noqa: BLE001
        row["skipped"] = str(e)[:260]
    try:
        p = OUT.with_name("ai_live_burst.json")
        old = (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}).get("rows") or []
        jsave(p, {"updated": jst(), "rows": (old + [row])[-60:]})
    except Exception:  # noqa: BLE001
        pass
    print("burst", json.dumps(row, ensure_ascii=False)[:900], flush=True)
    return row


def burst_check(now=None):
    """30 分ごとに、次の回の送る前の確認（burst_plan）を本番と同じ道で試すだけ（署名も送信もしない）。
    結果を ai_live_burst_check.json に残す。9 時になって初めて「確認が通らない」と分かるのを防ぐ（12-23 の再確認）。"""
    now = time.time() if now is None else now
    p = OUT.with_name("ai_live_burst_check.json")
    rows = ((jload(p, None) or {}).get("rows") or [])[-47:]
    for unit, c in BURST.items():
        if unit in BURST_OFF:
            continue
        to, at = (jload_strict(REG).get(unit) or {}).get(c["chain"]), int(now // c["period"] + 1) * c["period"]
        if not to or at - now < 600:
            continue
        t0, row = time.time(), {"unit": unit, "at": jst(now)}
        try:
            gas, top, _, n, usd, _ = burst_plan(unit, to, c["check_data"], at, load_limits())
            row.update(ok=True, usd=round(usd, 3), gwei=round(top / 1e9), gas=gas, n=n)
        except Exception as e:  # noqa: BLE001
            row.update(ok=False, error=str(e)[:200])
        row["sec"] = round(time.time() - t0, 2)
        rows.append(row)
    jsave(p, {"updated": jst(now), "ok": sum(1 for r in rows if r["ok"]), "of": len(rows), "rows": rows})


def timing_rows(hashes, seen, stamps, step=1.5):
    """[(作り始めから何秒で見えたか, ブロックの中の番目)]。hashes・stamps は古い順に並んだブロックの取引と時刻、seen は {取引: 見えた時刻}。"""
    out = []
    for i in range(1, len(stamps)):
        gap = stamps[i] - stamps[i - 1]
        if gap not in (1, 2):
            continue
        start = stamps[i] + (0.0 if gap == 2 else 0.5) - step
        out += [(seen[h] - start, k) for k, h in enumerate(hashes[i]) if h in seen]
    return out


def burst_timing(n=60):
    """サーバーの時計で「いつ見えた取引が、開くブロックの先頭に入るか」を数え、送る時刻（offsets）を決める材料にする（12-23 の再確認。読むだけ）。
    PC から測ると、時計のずれと通信の遠さで 0.3 秒ほど動いてしまう。0.05 秒ごとに [見えた数, 5 番目まで, 10 番目まで] を足していく。"""
    p = OUT.with_name("ai_live_burst_timing.json")
    old = jload(p, None) or {}
    for chain in {c["chain"] for u, c in BURST.items() if u not in BURST_OFF}:
        head = int(rpc(chain, "eth_blockNumber", [], timeout=4), 16) - 2
        lo = max(head - n, int((old.get(chain) or {}).get("to") or 0))       # 数えた所の続きから（境目の 1 つは時刻だけ使う）
        blocks = list(BURST_POOL.map(lambda i: rpc(chain, "eth_getBlockByNumber", [hex(i), False], timeout=6), range(lo, head + 1)))
        hashes = [b["transactions"] for b in blocks]
        flat, seen = [h for hs in hashes[1:] for h in hs], {}
        for i in range(0, len(flat), 200):
            seen.update(rpc(chain, "qd_seenAt", [flat[i:i + 200]], timeout=4))
        d = old.setdefault(chain, {"bins": {}, "blocks": 0})
        for x, k in timing_rows(hashes, seen, [int(b["timestamp"], 16) for b in blocks], 1.5):
            if -1.5 <= x < 2.0:
                r = d["bins"].setdefault(f"{math.floor(x * 20 + 1e-9) / 20:+.2f}", [0, 0, 0])
                r[0] += 1
                r[1] += k < 5
                r[2] += k < 10
        d.update(to=head, blocks=d["blocks"] + len(blocks) - 1, seen_last=[len(seen), len(flat)])
        d["bins"] = dict(sorted(d["bins"].items(), key=lambda kv: float(kv[0])))
    old["updated"] = jst()
    jsave(p, old)


def _burst_timing_loop():
    while True:
        time.sleep(300)
        if 60 < time.time() % 86400 < 86400 - 600:      # 00:00 UTC の前後は、本番の送信のじゃまをしない
            try:
                burst_timing()
            except Exception as e:  # noqa: BLE001
                print("burst_timing", str(e)[:200], flush=True)


def _burst_check_loop():
    while True:
        try:
            burst_check()
        except Exception as e:  # noqa: BLE001
            print("burst_check", str(e)[:200], flush=True)
        time.sleep(1800)


def arm_burst(unit, to, it, signer_cls, key, limits, now):
    """依頼を見たら、その回の 1 度だけ、別スレッドで開く時刻を待つ（待つ間も、ほかの単位は送れる）。返り値は状態の文。"""
    if unit in BURST_OFF:
        return "続けて送る：オーナーの指示で止めている"
    c, at = BURST[unit], it.get("opens_at")
    if it.get("chain") != c["chain"] or not isinstance(at, int) or at % c["period"]:
        return "続けて送ることを許していないチェーン・時刻"
    if not 5 <= at - now <= BURST_ARM_SEC:
        return "続けて送る：時刻の前でない"
    if (unit, at) not in _BURSTS:
        th = _BURSTS[(unit, at)] = threading.Thread(target=lambda: burst(unit, to, it["data"], at, cached_signer(signer_cls, key), limits), daemon=True)
        th.start()
    return "続けて送る：時刻を待っている"


def _sim_at(chain, to, data, at, gas=None):
    """ブロックの時刻だけを at に進めて同じ取引を試す。(ログ, 使ったガス)。取り消し・試せないときは例外（送らない）。"""
    call = {"from": OWNER, "to": to, "data": data, **({"gas": hex(gas)} if gas else {})}
    r = rpc(chain, "eth_simulateV1", [{"blockStateCalls": [{"blockOverrides": {"time": hex(at)}, "calls": [call]}], "traceTransfers": True}, "latest"], timeout=4)
    c = r[0]["calls"][0]
    if c.get("status") != "0x1":
        raise RuntimeError(f"時刻を進めた試算で取り消し：{str(c.get('error'))[:160]}")
    return c.get("logs") or [], int(c["gasUsed"], 16)


def timed(stage, name, fn, *a):
    """計測だけ：1 つの読み取りにかかった時間を stage に残す（12-26。確認の 0.5〜0.8 秒を、どの読み取りが決めているか）。答えと例外はそのまま。"""
    t = time.time()
    _FAST.on = True
    try:
        return fn(*a)
    finally:
        _FAST.on = False
        stage[name] = _ms(t, time.time())


# 確定前（Flashblocks の pending）の状態で確かめてよいチェーン（12-26）。印の付いた依頼だけ。確かめる項目は同じで、読む状態だけが約 1 ブロック新しい。
# 単位は確定前の現金を見て依頼を出すので、ふつうの最新で確かめると「まだ現金が無い」と断ってしまう
# 12-26 夜：base を外した。Base の無料の窓口の pending は、1 つ前のブロックの状態と同じ中身だった（60 回中 60 回）。最新なら 3 か所へ同時に聞ける
PENDING_OK = frozenset()


def state_tag(it, chain):
    return "pending" if it.get("pending") is True and chain in PENDING_OK else "latest"


def ask_all(chain, to, data, limits, stage, over=None, tag="latest"):
    """送る前の読み取りを全部同時に出す。execute と practice（練習）が同じものを通る。over は練習だけが使う状態の書き換え。
    12-23：前は順番に聞いていた（往復の数だけ遅い）。12-24：番号と、閉じ込めの確認の試しの実行も同時。使うのは、確認を全部通った後だけ。"""
    call, ex = {"from": OWNER, "to": to, "data": data}, [over] if over else []
    f_call = POOL.submit(timed, stage, "r_call_ms", rpc, chain, "eth_call", [call, tag, *ex])   # 利益が無ければ契約が取り消す
    f_gas = POOL.submit(timed, stage, "r_gas_ms", rpc, chain, "eth_estimateGas", [call, tag, *ex] if over or tag != "latest" else [call])
    f_fee, f_px = POOL.submit(timed, stage, "r_fee_ms", fees, chain, limits), POOL.submit(timed, stage, "r_px_ms", native_usd, chain)
    f_bal = BAL_POOL.submit(timed, stage, "r_bal_ms", balance, chain)
    f_nonce = AUX_POOL.submit(timed, stage, "r_nonce_ms", rpc, chain, "eth_getTransactionCount", [OWNER, "pending"])
    return f_call, f_gas, f_fee, f_px, f_bal, f_nonce, sim_early(chain, to, data, stage, over, tag)


# ---------------- 練習（12-26 オーナー指示「送信が発生しない場合も、paperで署名直前までの処理時間を計測する」） ----------------
# 署名の係には触れない・送らない。単位が成績表に置いた practice（用意済みの借り手の calldata と、市場に現金があることにする書き換え）を、
# 本番と同じ関数（ask_all・fit_fee・no_trap_check・取引の組み立て）に通し、工程ごとの所要を ai_live_practice.json に残す
PRACTICE_SEC = 45
PRACTICE_KEEP = 300
PRACTICE_GAP_SEC = 3      # 単位と単位の間。続けて流すと、1 本目が同じ 1 秒の読み取りの枠を使い、2 本目だけが空きを待つ（12-26：p95 が 70 ms と 613 ms）。本番は 1 本ずつ送る
_PRACTICE = {}
# 12-31：入れ直すたびに数え直しになり、「100 回そろったら遅れの線を決める」がいつまでもそろわなかった。1 回ごとの数字をファイルに残し、起動の時に読み戻す。
# 送る道（ask_all・no_trap_check・fee_plan・send_tx）の速さが変わる直しを入れた時は PRACTICE_VER を変える（前の道の数字と混ぜない）
PRACTICE_VER = "1231-2"


def practice_file():
    return REG.with_name("ai_practice.json")      # サーバーだけに置く（.gitignore）


def practice_load():
    d = jload(practice_file(), {})
    if isinstance(d, dict) and d.get("ver") == PRACTICE_VER and isinstance(d.get("rows"), dict):
        _PRACTICE.update({k: v[-PRACTICE_KEEP:] for k, v in d["rows"].items() if v and isinstance(v, list) and all(isinstance(x, dict) for x in v)})


def practice(unit, chain, to, data, over, limits):
    """→ 工程ごとの所要（ms）。最後まで通れば total_ms がある。通らなければ why と、止まった工程（at_stage）・そこまでの ms（fail_ms）。"""
    import rlp
    stage, t0, at = {}, time.time(), "試算"
    try:
        f_call, f_gas, f_fee, f_px, f_bal, f_nonce, f_logs = ask_all(chain, to, data, limits, stage, over, state_tag({"pending": unit in EV_UNITS}, chain))
        f_crowd = None if chain in NO_CROWD or unit in EV_UNITS else AUX_POOL.submit(timed, stage, "r_crowd_ms", crowd_read, chain)      # 本番と同じ：混み具合を見るチェーンだけ
        call_hex = f_call.result()
        at = "ガスの見積もり"
        est = int(f_gas.result(), 16)
        gas = int(est * 1.2)
        at = "手数料・値段・残高"
        max_fee, tip, cap = f_fee.result()
        npx, bal = f_px.result() or 0, int(f_bal.result(), 16)
        stage["quote_ms"] = _ms(t0, time.time())
        fee0, floor = (max_fee, tip) if max_fee < cap else None, (max_fee - tip) * 9 // 16 + tip
        max_fee = fit_fee(max_fee, floor, gas, npx, limits.get("x_per_tx_usd", 0), bal)
        at, t1, cost = "閉じ込めの確認", time.time(), gas * max_fee / 1e18 * npx
        safe, why, net = no_trap_check(chain, to, data, cost, (gas, floor), f_logs)
        stage["trap_ms"] = _ms(t1, time.time())
        if unit not in EV_UNITS:      # 12-31：Moonwell のほかは、本番が送る直前に見る「上限」と「払う値段」（fee_plan）も同じ順で通す。Moonwell の測り方は前のまま
            at = "上限と払う値段"
            stage["cost_usd"], stage["bal_usd"] = round(cost, 4), round(bal / 1e18 * npx, 2)      # この取引に払う上限と、いまの残高（急落の日はガスの値段が上がる。何本分あるかを見る）
            if not cap or not npx:
                raise RuntimeError("ガスの上限・価格が無い")
            if cost > limits.get("x_per_tx_usd", 0):
                raise RuntimeError(f"ガス代の上限 ${cost:.4f}")
            try:
                crowd = f_crowd.result(timeout=1) if f_crowd else None
            except Exception as e:  # noqa: BLE001  本番と同じ：混み具合が読めなければ、今までの値段のまま
                crowd, stage["crowd_err"] = None, str(e)[:100]
            why, max_fee, tip, _ = fee_plan(unit, chain, limits, data, call_hex, None if net is None else net + cost, safe, why, limits.get("x_per_tx_usd", 0) * 0.999,
                                            gas, max_fee, tip, cap, fee0, floor, npx, bal, 1.0, est, crowd)
            safe = not why
        at, t2 = "取引の組み立て", time.time()
        nonce = int(f_nonce.result(3), 16)
        kec(b"\x02" + rlp.encode([chain_id(chain), nonce, tip, max_fee, gas, bytes.fromhex(to[2:]), 0, bytes.fromhex(data[2:]), []]))
        stage["build_ms"] = _ms(t2, time.time())
        stage["total_ms"] = _ms(t0, time.time())      # 依頼を調べ始めてから、署名の直前まで
        stage["safe"], stage["net_usd"] = bool(safe), None if net is None else round(net, 4)
        if not safe:
            stage["why"] = str(why)[:160]
    except Exception as e:  # noqa: BLE001
        stage.update(why=f"{type(e).__name__}: {str(e)[:160]}", at_stage=at, fail_ms=_ms(t0, time.time()))
    return stage


def recover_ms():
    """署名の答えの確かめ（公開鍵の復元）だけの所要。誰でも作れる試験用の値で測る（本物の鍵・署名の係には触れない）。"""
    from eth_keys import keys
    d = b"\x02" * 32
    sg = keys.PrivateKey(b"\x01" * 32).sign_msg_hash(d)
    t = time.time()
    sg.recover_public_key_from_msg_hash(d)
    return round((time.time() - t) * 1000, 1)


def practice_over(cash, book=True):
    """「この市場に現金がある」ことにする状態の書き換え（トークンの残高と、市場の帳簿の現金）。book=False は残高だけ。"""
    key = kec(bytes(12) + bytes.fromhex(cash["holder"][2:]) + int(cash["slot"]).to_bytes(32, "big"))
    val = "0x" + int(cash["amount"]).to_bytes(32, "big").hex()
    over = {cash["token"]: {"stateDiff": {"0x" + bytes(key).hex(): val}}}
    if book:
        over[cash["holder"]] = {"stateDiff": {"0x" + (20).to_bytes(32, "big").hex(): val}}      # 市場が自分で数えている現金（getCash は残高とこの値の小さい方）
    return over


def stock_over(chain, s):
    """「Comet に担保の在庫がある」ことにする状態の書き換え。割引で買える量は「担保トークンの Comet の残高 − 帳簿の担保の合計」なので、残高だけを、いまの値より add 多くする（帳簿は触らない）。
    残高は練習の直前に読み直す：単位が入力を作った後に預け入れ・引き出しがあると、作った時の残高のままでは在庫が減って見える。"""
    if not all(re.fullmatch(r"0x[0-9a-fA-F]{40}", str(s[k])) for k in ("token", "holder")) or not 0 <= int(s["slot"]) < 2 ** 32 or not 0 < int(s["add"]) < 2 ** 128:
        raise ValueError("在庫の書き方が違う")
    have = int(rpc(chain, "eth_call", [{"to": s["token"], "data": "0x70a08231" + s["holder"][2:].lower().rjust(64, "0")}, "latest"]), 16)
    return practice_over({**s, "amount": have + int(s["add"])}, book=False)


def practice_input_of(unit, key="practice"):
    """単位が成績表に置いた練習の入力。成績表は 2 つあり（SB）、止まった古いほうにも同じ単位の行が残っているので、新しいほうを読む（12-26）。"""
    rows = [x for x in (_board_file(f).get(unit) for f in SB) if isinstance(x, dict)]
    v = max(rows, key=lambda x: float(x.get("last_ok") or 0), default={})
    return (v.get("latest") or {}).get(key) or {}


def practice_once():
    reg, b, limits, n = jload(REG, {}), board(), load_limits(), 0
    for unit in sorted(EV_UNITS):
        pr = practice_input_of(unit)
        chain, data = pr.get("chain"), str(pr.get("data") or "")
        to = (reg.get(unit) or {}).get(chain)
        if not to or not re.fullmatch(r"0x[0-9a-fA-F]+", data) or chain_busy(chain) or _hot(b, unit, time.time()):
            continue
        if n:
            time.sleep(PRACTICE_GAP_SEC)
            if chain_busy(chain) or _hot(b, unit, time.time()):
                continue
        practice_keep(unit, practice(unit, chain, to, data, practice_over(pr["cash"]), limits))
        n += 1
    if n:
        practice_save()
    return n


def practice_keep(key, st):
    rows = _PRACTICE.setdefault(key, [])
    rows.append(st)
    del rows[:-PRACTICE_KEEP]
    if "@" not in key:                         # Moonwell の分は 4 時間で 300 回そろうので残さない
        return
    try:
        tmp = practice_file().with_suffix(".tmp")
        tmp.write_text(json.dumps({"ver": PRACTICE_VER, "rows": {k: v for k, v in _PRACTICE.items() if "@" in k}}))
        os.replace(tmp, practice_file())
    except OSError as e:                       # 残せなくても、練習も送信も続ける
        print("practice rows", type(e).__name__, flush=True)


def practice_save():
    """練習の成績を ai_live_practice.json に書く。割引買いの分（単位@チェーン）は、通らなかった回の理由と工程（fails）、休んでいる理由（rest）も。"""
    keys_ = ("total_ms", "quote_ms", "trap_ms", "build_ms", "r_call_ms", "r_gas_ms", "r_fee_ms", "r_px_ms", "r_bal_ms", "r_nonce_ms", "r_sim_ms")
    more = lambda u, rs: {} if u in EV_UNITS else {"r_crowd_ms": pct([x["r_crowd_ms"] for x in rs if "r_crowd_ms" in x and "total_ms" in x]), "fails": [x for x in rs if not x.get("safe")][-5:]}  # noqa: E731
    jsave(OUT.with_name("ai_live_practice.json"), {
        "updated": jst(), "v": 2, "recover_ms": recover_ms(), "price_site_ms": pct(_WARM_MS), "kms_ping_ms": pct(_KMS_MS), "fast_v": any(getattr(sg, "fast", None) is not None for sg in list(_SIGNERS.values())), "hot_age_ms": _ms((_HOT.get("base") or {}).get("t") or time.time(), time.time()),
        "units": {u: {"n": len(rs), "done": sum(1 for x in rs if "total_ms" in x), "safe": sum(1 for x in rs if x.get("safe")),
                      **{k: pct([x[k] for x in rs if k in x and "total_ms" in x]) for k in keys_}, "last": rs[-1], **more(u, rs)} for u, rs in _PRACTICE.items()},
        **({"rest": dict(_PRACTICE_REST)} if _PRACTICE_REST else {})})


# ---- 割引買い（Compound v3 の在庫）の練習。12-31：Arbitrum・Optimism は本番の送信が 0 件で、送る道が最後まで通るか・何 ms かかるかを、急落の日の前に確かめておく。notes/2026-12-31-0930-arb-practice.md ----
# 単位が静かな時に作った依頼（作り物の在庫で、本番と同じ見つけ方・決め方をしたもの）を成績表の practice に置く。ここではそれを、在庫があることにして署名の直前まで通す。
# 署名の係・送信・番号の取り置き・帳簿には触れない（Moonwell の練習と同じ）。1 つの入力は 1 回だけ（live の口を使うと、同じチェーンのほかの口の枠が 10 秒減るため）
PRACTICE_STOCK = ("fb_sweep_comet", "fb_sweep_comet_arb", "fb_auction_comet_multi")
PRACTICE_OLD_SEC = 900                 # これより前に作られた入力は使わない（値段が動いたための取り消しを、道の故障と見分ける）
_PRACTICE_SEEN, _PRACTICE_REST = {}, {}      # 「単位@チェーン」→ 通した入力の時刻・まだ通していない理由


def yaml_chains(unit):
    """live.yaml に書いてある、契約を置くチェーン。読めない時は空。"""
    try:
        got = _by_file(ROOT / "bots" / unit / "live" / "live.yaml", load_yaml_flat).get("chains")
    except (OSError, ValueError):
        return []
    return got if isinstance(got, list) else [got]


def practice_stock_once():
    """まだ通していない入力を 1 つだけ通す。→ 通した数（0 か 1）"""
    reg, b, limits, now, pick = jload(REG, {}), board(), load_limits(), time.time(), only_units()
    for unit in PRACTICE_STOCK:
        prs = practice_input_of(unit)
        for pr in [x for x in prs if isinstance(x, dict)] if isinstance(prs, list) else []:
            chain, data, t = str(pr.get("chain")), str(pr.get("data") or ""), float(pr.get("t") or 0)
            key, to = f"{unit}@{chain}", (reg.get(unit) or {}).get(chain)
            if _PRACTICE_SEEN.get(key) == t or not to and chain not in yaml_chains(unit):      # 置かないと決めてあるチェーンの分は、単位が速さを測っているだけ
                continue
            rest = ("動かす一覧に無い" if pick and unit not in pick else "入力が古い" if now - t > PRACTICE_OLD_SEC else "本物の依頼がある" if any(_hot(b, u, now) for u in reg)
                    else "同じチェーンの結果待ち・番号を使っている" if chain_busy(chain) or burst_quiet(chain, now) else "直前から送る道の練習の最中" if moon_running(now) else None)
            if rest:
                _PRACTICE_REST[key] = f"{jst(now)} {rest}"
                continue
            _PRACTICE_REST.pop(key, None)
            _PRACTICE_SEEN[key] = t
            try:                       # 本番と同じ入口の確かめ（関門・契約の番地・関数）
                ok, probs, cfg = gate(unit, b)
                if not ok or not to:
                    raise RuntimeError("関門：" + "; ".join(probs[:3]) if not ok else "その単位のそのチェーンに契約が無い")
                if not re.fullmatch(r"0x[0-9a-fA-F]+", data) or data[:10].lower() != selector_of(cfg["src"], cfg["entry"]):
                    raise RuntimeError("関数が live.yaml の entry でない")
                over = stock_over(chain, pr["stock"])
            except Exception as e:  # noqa: BLE001
                st = {"why": str(e)[:200], "at_stage": "始める前"}
            else:
                st = practice(unit, chain, to, data, over, limits)
            st.update(at=jst(now), input_age_sec=round(now - t))
            practice_keep(key, st)
            practice_save()
            return 1
    return 0


# 12-31：値段の更新の直前から送る道（moon_timed）の練習。本物の場面は月に数回しか無く、12-29 に入れてから、最後まで動く所を一度も見られていなかった。
# 10 分に 1 回、署名の直前まで通して時間を測る（送らない。守りは moon_timed.Dry）。ほかの 2 単位の練習が終わって間をあけてから別の糸で動かすので、その練習も見張りも待たせない
MOON_PRACTICE_SEC = 600
ALARM_FILES = [ROOT / "runner" / f for f in ("scoreboard_fast.json", "scoreboard_fast2.json", "scoreboard_ds.json")]
ALARM_OLD_SEC = 300
_MOON = {"th": None, "go": 0.0, "at": 0.0, "why": "", "why_at": 0.0}      # go：糸を始めた時刻、at：前に練習した時刻


def moon_running(now):
    """直前から送る道の練習が、いま動いているか。始めてからふつうは約 6 秒で終わり、22.5 秒後の割引買いの練習とは重ならない。口も値段のサイトも遅い時（最大 約 41 秒）だけ重なりうるので、
    割引買いの方がその回を休む（同じ入力は次の回にまた見る）。止まったままの糸がほかの練習まで止めないよう、PRACTICE_SEC より前に始めたものは数えない。"""
    return bool(_MOON["th"] and _MOON["th"].is_alive()) and now - _MOON["go"] < PRACTICE_SEC


def alarm(chain, now):
    """runner が成績表に書く警報（急落・このチェーンの大きな値動きや機会）。→ 理由（無ければ None）。新しい成績表が 1 つも読めない時は、分からないので「ある」とみなす。"""
    got = [d for d in (jload(f, None) for f in ALARM_FILES) if isinstance(d, dict) and 0 <= now - float(d.get("updated") or 0) < ALARM_OLD_SEC]
    for a in [d.get("alert") or {} for d in got]:
        if a.get("crash") or chain in (a.get("chains") or {}):
            return "警報：" + str(a.get("why") if a.get("crash") else a["chains"][chain])[:80]
    return None if got else "警報が読めない"


def moon_rest(chain, now):
    """直前から送る道の練習を、いま休む理由（無ければ None）。"""
    b = board()
    if KILL.exists():
        return "停止スイッチ"
    if burst_quiet(chain, now) or chain_busy(chain) or any(_hot(b, u, now) for u in EV_UNITS):
        return "いつもの送信か、Moonwell の依頼がある"
    return "本物の場面の最中か直後" if moon_timed.scene_near(chain, now) else alarm(chain, now)


def moon_practice(now=None):
    """直前から送る道を 1 回練習する。休む時は、理由を残して何もしない（45 秒後にまた見る）。→ 練習したか"""
    now, api = time.time() if now is None else now, sys.modules[__name__]
    for unit, c in moon_timed.MOON_TIMED.items():
        why = moon_rest(c["chain"], now)
        if not why:
            _MOON.update(at=now, why="")
            moon_timed.practice(api, unit, (jload(REG, {}).get(c["contract"]) or {}).get(c["chain"]), practice_input_of(unit, "practice_timed"), load_limits())
        elif why != _MOON["why"] or now - _MOON["why_at"] >= MOON_PRACTICE_SEC:
            _MOON.update(why=why, why_at=now)
            moon_timed.keep(api, lambda old: {"practice_rest": {"at": jst(now), "why": why}})
    return _MOON["at"] == now


def _moon_practice_bg():
    time.sleep(PRACTICE_GAP_SEC)
    try:
        moon_practice()
    except Exception as e:  # noqa: BLE001
        print("moon_practice", str(e)[:200], flush=True)


def moon_practice_start():
    """前の練習から MOON_PRACTICE_SEC たっていれば、別の糸で始める（待たない）。"""
    if time.time() - _MOON["at"] >= MOON_PRACTICE_SEC and not (_MOON["th"] and _MOON["th"].is_alive()):
        _MOON.update(th=threading.Thread(target=_moon_practice_bg, daemon=True), go=time.time())
        _MOON["th"].start()


def wait_practice():
    """予約（comet_wait）の練習と、公式の口の確かめ。間隔と休む条件は向こうが見る。"""
    key = ready({})
    return comet_wait.tick(sys.modules[__name__], lambda: cached_signer(KmsSigner, key)) if key else None


def _practice_loop():
    practice_load()
    while True:                        # Moonwell の練習は今までどおり PRACTICE_SEC ごと。割引買いの分は、そのちょうど間で（続けて流すと、後の方が読み取りの枠を待って遅く出る）。直前から送る道の分は、Moonwell の練習の後に別の糸で
        t = time.time()
        for sec, fn in ((PRACTICE_SEC / 2, practice_stock_once), (PRACTICE_SEC, practice_once), (PRACTICE_SEC, moon_practice_start), (PRACTICE_SEC, wait_practice)):
            time.sleep(max(0.0, t + sec - time.time()))
            try:
                if not burst_quiet("base") and not KILL.exists():
                    fn()
            except Exception as e:  # noqa: BLE001
                print("practice", str(e)[:200], flush=True)


def fee_plan(unit, chain, limits, data, call_hex, got_usd, safe, why, room, gas, max_fee, tip, cap, fee0, floor, npx, bal, p_ok, est=None, crowd=None):
    """確かめた受け取り（got_usd、ガス代の前）から、送ってよいかと払う値段を決める。→ (断る理由か None, maxFeePerGas, チップ, 大口の入札か)
    est は見積もりのガスの量。USED_GAS_UNITS の単位だけ、黒字かどうかをこの量で数える（払う上限は、この量で受け取りを超えない所まで下げる）。"""
    lim_gas, gas = gas, (min(est, gas) if est and unit in USED_GAS_UNITS else gas)
    cost = gas * max_fee / 1e18 * npx
    if not safe and got_usd is not None and max_fee < cap:
        # 12-23：基本料金の 2 倍で数えると赤字でも、払う上限（maxFeePerGas）を受け取る額に収まるまで下げれば黒字。
        # 次のブロックに入れる下限（基本料金 × 1.125 ＋ チップ）を割るなら今までどおり送らない。どう転んでもガス代は受け取る額を超えない
        low = int(got_usd * 0.95 / npx * 1e18 / gas)
        # 12-26：低い線が今の値段より上（見込みの量で数えればもう黒字）なら、値段はそのまま送る。前はこの幅だけ断っていた
        if floor <= low:
            max_fee = min(max_fee, low)
            cost, safe = gas * max_fee / 1e18 * npx, True
    if not safe:
        return why or "確かめられない", max_fee, tip, False
    big = False
    if unit in BIG_BID and got_usd is not None and fee0:
        up = big_bid(unit, chain, limits, data, call_hex, got_usd, room, lim_gas, fee0[0], fee0[1], npx, bal)
        if up and unit in EV_UNITS and not ev_ok(got_usd, gas * up[0] / 1e18 * npx, p_ok):
            up = None                  # 上げると期待純利益がマイナス：今までの値段のまま（下でもう一度確かめる）
        if up:
            max_fee, tip = up
            cost, big = gas * max_fee / 1e18 * npx, True
    if unit in EV_UNITS and (got_usd is None or not ev_ok(got_usd, cost, p_ok)):
        low = int((got_usd or 0) * p_ok * 0.99 / npx * 1e18 / gas)      # 払う上限を下げて黒字になるなら、下げて送る
        if low >= floor and low >= tip:
            max_fee = min(max_fee, low)
        else:
            return f"期待純利益がマイナス（受け取り {got_usd or 0:.4f} × 成功の見込み {p_ok:.2f} − ガス {cost:.4f} ドル）", max_fee, tip, big
    if crowd and unit not in EV_UNITS and not big:      # 12-30：混んだブロックに入る値段（EV_UNITS の Moonwell は自分の入札を持つ）
        why, max_fee, tip = crowd_fee(chain, crowd, chain_cap(limits, chain), got_usd, room, lim_gas, max_fee, tip, npx, bal)
        return why, max_fee, tip, big
    return None, max_fee, tip, big


def guess_got(chain, token, call_hex):
    """契約の答え（利益の量）と単位が書いた利益のお金の種類から、受け取りの USD の見込み。先回しの署名の値段を当てるためだけに使う（送るかの判断には使わない）。"""
    kind = (CASH.get(chain) or {}).get(str(token or "").lower())
    if not kind:
        return None
    px = _token_usd(chain, str(token).lower(), kind)
    return int(str(call_hex)[2:66], 16) / (1e6 if kind == "usd" else 1e18) * px if px else None


def start_presign(unit, chain, signer, to, data, it, limits, call_hex, room, gas, max_fee, tip, cap, fee0, floor, npx, bal, p_ok, f_nonce, est=None):
    """閉じ込めの確認を待つ間に、見込みの値段で署名を始める。→ {"gas", "max_fee", "tip", "fut"} か None（先回ししない）。"""
    if unit not in EV_UNITS or f_nonce is None or not npx or not cap or burst_quiet(chain):
        return None
    got = guess_got(chain, it.get("ptoken"), call_hex)
    if not got:
        return None
    got *= 0.995                       # 決まる値段より高くならないよう、少し低く見込む
    safe = got > gas * max_fee / 1e18 * npx
    why, mf, tp, _ = fee_plan(unit, chain, limits, data, call_hex, got, safe, "", room, gas, max_fee, tip, cap, fee0, floor, npx, bal, p_ok, est)
    if why or gas * mf / 1e18 * npx > min(limits.get("x_per_tx_usd", 0), room):
        return None
    return {"gas": gas, "max_fee": mf, "tip": tp, "fut": AUX_POOL.submit(presign, chain, signer, to, data, gas, mf, tp, f_nonce)}


def execute(signer_cls=KmsSigner, now=None):
    now0 = time.time()
    now = now or now0
    report = {"updated": jst(now), "mode": "execute", "sent": [], "skipped": {}}
    key = ready(report)
    if not key:
        settle_only(report, now)      # もう出した取引の結果だけは帳簿に入れる（送信はしない）
        return finish(report, OUT.with_name("ai_live_exec.json"), quiet=not report["sent"])
    limits = load_limits()
    if signer_cls is KmsSigner:      # 12-26：署名の係の口（鍵の値は持たない。署名もしない）を先に作っておく。前は最初の送信の途中で作り、0.35〜0.44 秒かかっていた
        try:
            cached_signer(signer_cls, key)
        except Exception as e:  # noqa: BLE001  作れなければ、今までどおり送る直前に作る
            report["signer_warm"] = str(e)[:120]
    reg = jload_strict(REG)
    led, today = ledger()
    before, loss0 = copy.deepcopy(led), today["loss_usd"]

    def day_row():
        """いまの 1 日の行。回の始めの写し（today）に無い分＝回の途中に、予約・直前から送る形が帳簿に書いた押さえと損も入れる（2027-01-01 の審査の指摘。前は写しだけで 1 日の上限を見た）。読めなければ例外＝送らない"""
        row = ledger()[1]
        return {**row, "loss_usd": row["loss_usd"] + today["loss_usd"] - loss0}

    def day_loss():
        """いまの 1 日の損。デプロイ代を除き、ほかの本番 bot と、結果を待っている送信の最悪の額を含む。"""
        row = day_row()
        return others_loss() + row["loss_usd"] - row.get("deploy_usd", 0.0)
    state = led.setdefault("_last_send", {})
    seen = led.setdefault("_sent_hashes", [])           # 同じ依頼を 2 度送らない
    settled = take_done()                               # 12-24：別のスレッドで待っていた受領書の結果を、この回の帳簿に入れる（書くのは回の終わり）
    for res in settled:
        apply_result(res, today, state, led)
        report["sent"].append(res["row"])
    b = board()
    signer = None
    private_settle(today, report, now)
    # 開く時刻が決まっている単位を先に。12-24：その次に、中身のある依頼がある単位を先に（前は台帳の順で、依頼のある単位が後ろだと前の単位の関門の分だけ待った）
    pick = only_units()
    # 12-30：依頼のある Moonwell をいちばん先に（0.2〜数秒の勝負。ほかの bot を本番に戻したので、急落で依頼が重なっても、その確認を待たせない）。01-01：その次に、依頼のある Base の割引買い（FIRST）
    for unit, chains in sorted(reg.items(), key=lambda x: ((0 if x[0] in EV_UNITS else 1 if x[0] in FIRST else 2) if _hot(b, x[0], now) else 2, x[0] not in PRE_OPEN and x[0] not in PRE_OPEN_ONCE, not _hot(b, x[0], now), -_top_net(b, x[0], now))):
        if pick and unit not in pick:
            continue
        v = b.get(unit) or {}
        latest = v.get("latest") or {}
        ok, probs, cfg = gate(unit, b)
        if not ok:
            report["skipped"][unit] = "gate: " + "; ".join(probs[:3])
            continue
        if now - float(v.get("last_ok") or 0) > INTENT_MAX_AGE:
            continue
        its = latest.get("intents") or []
        if unit in PRIVATE:
            once = [i for i in its if i.get("opens_at") and once_ok(unit, str(i.get("data", "")), i["opens_at"])]      # 12-24 許可の 1 件だけは下の道（開く前）へ
            if _PRIV_SEEN.get(unit) != v.get("last_ok"):      # 同じ回の依頼は 1 度だけ調べる
                _PRIV_SEEN[unit] = v.get("last_ok")
                rest = {**v, "latest": {**latest, "intents": [i for i in its if not i.get("opens_at")]}}
                private_unit(unit, chains, selector_of(cfg["src"], cfg["entry"]), rest, limits, today, state, lambda: cached_signer(signer_cls, key), report, now)
            if not once:
                continue
            its = once
        if its:
            note_pickup(unit, v, time.time())
        if unit in early.UNITS:                    # 利息だけで割れる時刻に合わせる依頼（due_at 付き）。12-23 オーナー許可、Aave v2 の 6 単位だけ
            for it in [i for i in its if i.get("due_at")]:
                try:
                    why = early.arm(sys.modules[__name__], unit, chains.get(str(it.get("chain", ""))), it, selector_of(cfg["src"], cfg["entry"]),
                                    lambda: cached_signer(signer_cls, key), time.time(), _reviewed())
                except Exception as e:  # noqa: BLE001  ここの失敗で、ほかの単位の送信を止めない
                    why = f"受け取れない：{str(e)[:120]}"
                report.setdefault("early", {})[f"{unit}@{it.get('chain')}:{str(it.get('user'))[:10]}"] = why
            its = [i for i in its if not i.get("due_at")]
        if unit in early.LP_UNITS:                 # LP を担保にする貸し借りの、利息だけで割れる時刻に合わせる見張り。12-25 オーナー許可、fb_liq_impermax_base だけ
            try:
                for who, why in early.arm_lp(sys.modules[__name__], unit, chains.get(early.LP_UNITS[unit]), v, lambda: cached_signer(signer_cls, key), time.time(), _reviewed()).items():
                    report.setdefault("early", {})[f"{unit}:{who[:10]}"] = why
            except Exception as e:  # noqa: BLE001  ここの失敗で、ほかの単位の送信を止めない
                report.setdefault("early", {})[unit] = f"受け取れない：{str(e)[:120]}"
        if unit in moon_timed.MOON_TIMED:          # 値段の更新の直前から送る（timed 付きの依頼）。12-29 オーナー許可、Moonwell の早い入口の単位だけ
            for it in [i for i in its if i.get("timed")]:
                data, cu = str(it.get("data", "")), moon_timed.MOON_TIMED[unit]["contract"]      # 送る先は、直前から送る専用の契約（単位の契約とは別）
                try:
                    cok, cprobs, ccfg = gate(cu, b)
                    if not cok or changed_after_review(cu, ccfg["src"]):
                        why = "専用の契約が関門を通らない：" + "; ".join(cprobs[:2] or ["審査の後に変わった"])
                    elif not re.fullmatch(r"0x[0-9a-fA-F]+", data) or data[:10].lower() != selector_of(ccfg["src"], ccfg["entry"]):
                        why = "関数が live.yaml の entry でない"
                    elif comet_wait.waiting(str(it.get("chain", ""))):      # 2027-01-01：予約の 1 本が同じ番号で待っている（1 本は最長 5 秒。割引の在庫が残る急落の間は、次の 1 本がほぼ続けて待つ）。依頼は次の回にもう一度見る
                        why = "予約の 1 本が待っている"
                    else:
                        why = moon_timed.arm(sys.modules[__name__], unit, (reg.get(cu) or {}).get(str(it.get("chain", ""))), it, lambda: cached_signer(signer_cls, key), limits, time.time(), _reviewed())
                except Exception as e:  # noqa: BLE001  ここの失敗で、いつもの送信を止めない
                    why = f"受け取れない：{str(e)[:120]}"
                report.setdefault("moon", {})[unit] = why
        for it in [i for i in its if i.get("wait")] if unit in comet_wait.WAITS else []:      # 値段が線を越えるのを、公式の「条件つきの送信」で前もって待つ依頼。2027-01-01 オーナー許可、Base の割引買いだけ
            to, data = chains.get(str(it.get("chain", ""))), str(it.get("data", ""))
            try:
                if changed_after_review(unit, cfg["src"]) or not re.fullmatch(r"0x[0-9a-fA-F]+", data) or data[:10].lower() != selector_of(cfg["src"], cfg["entry"]):
                    why = "予約：契約が審査の後に変わったか、関数が live.yaml の entry でない"
                else:
                    why = comet_wait.arm(sys.modules[__name__], unit, to, it, lambda: cached_signer(signer_cls, key), float(v.get("last_ok") or 0), _reviewed())
            except Exception as e:  # noqa: BLE001  ここの失敗で、いつもの送信を止めない
                why = f"受け取れない：{str(e)[:120]}"
            report.setdefault("wait", {})[unit] = why
        its = [i for i in its if not i.get("timed") and not i.get("wait")]      # 印の付いた依頼は、いつもの道では送らない（まだ起きていない状態の試算が前提のため）
        gap = SEND_GAP_OK.get(unit, SEND_GAP_LIQ if unit.startswith("fb_liq_") else SEND_GAP)
        rows = wait_take(unit, its, v, now)        # 12-30：前の回に見送った依頼（最大 30 秒）も一緒に、純益の見込みの大きい順に見る
        if now - last_send(unit, state) < gap:     # 休みの間。取り消しの後の休みだけは、見込みが取り消しのガス代よりずっと大きい依頼を通す
            for it, ok_at, head, _ in [r for r in rows if not worth_now(unit, r[0])]:
                wait_keep(unit, it, ok_at, head, now)
            rows = [r for r in rows if worth_now(unit, r[0])]
        for it, ok_at, head, _ in rows[3:]:
            wait_keep(unit, it, ok_at, head, now)
        if not rows:                               # 12-24：依頼の無い単位は、関数の番号の計算もしない（下のループは何もしないので同じ）
            continue
        sel, sent_here = selector_of(cfg["src"], cfg["entry"]), False
        for it, ok_at, head, held in rows[:3]:
            chain, data = str(it.get("chain", "")), str(it.get("data", ""))
            to = chains.get(chain)
            why = None
            if not to:
                why = "その単位のそのチェーンに契約が無い"
            elif not re.fullmatch(r"0x[0-9a-fA-F]+", data) or not sel or data[:10].lower() != sel:
                why = "関数が live.yaml の entry でない"
            hk = kec(f"{unit}|{chain}|{data}|{ok_at}".encode()).hex()[:16]
            if not why and hk in seen:
                why = "送り済みの依頼"
            if why:
                report["skipped"][f"{unit}@{chain}"] = why
                continue
            if unit in BURST:                      # 開いた最初のブロックで終わる機会なので、いつもの道（開いた後の試算）は使わない
                report["skipped"][f"{unit}@{chain}"] = arm_burst(unit, to, it, signer_cls, key, limits, time.time())
                break
            if unit in feed_burst.FEED_BURST and it.get("opens_at"):      # 値段の更新の時刻に合わせる単位（12-23 オーナー許可、Celo の Moola だけ）
                report["skipped"][f"{unit}@{chain}"] = feed_burst.arm(sys.modules[__name__], unit, to, it, lambda: cached_signer(signer_cls, key), limits,
                                                                      time.time(), jload(ROOT / "live" / "ai_reviewed.json", {}))
                continue                           # いま取れる依頼（いつもの道）は止めない
            why = unit_spent(today, unit, it)
            if why:
                report["skipped"][f"{unit}@{chain}"] = why
                continue
            if held and sent_here:      # この回にもう 1 本出した：取っておいた分は、間隔が空いてから 1 本ずつ
                wait_keep(unit, it, ok_at, head, now)
                continue
            if chain_busy(chain):                  # 12-24：このチェーンに結果待ちの取引がある。番号（nonce）を重ねないよう、結果が出てから（前は全チェーンが待っていた）
                report["skipped"][f"{unit}@{chain}"] = "同じチェーンの前の取引の結果を待っている"
                wait_keep(unit, it, ok_at, head, now)
                continue
            going = False                          # 送る命令を出したか（出した後の失敗は、入っているかもしれないので取っておかない）
            comet_wait.hold_off(chain, True)       # この確認の間は、新しい予約を出さない（いま待っている 1 本は、下で置き換えられる値段にする）
            try:
                t_seen = time.time()
                stage = stage_before(v, chain, t_seen)
                if held:
                    stage["waited_ms"] = _ms(float(ok_at or 0), t_seen)
                f_nonce = f_logs = pre_sig = None
                _PRESIGN.pop(chain, None)
                room_of = lambda: min(limits.get("x_per_tx_usd", 0), limits.get("n_daily_loss_usd", 0) - day_loss()) * 0.999  # noqa: E731
                pre = pre_open(chain, unit, to, data, it["opens_at"], limits) if it.get("opens_at") else None
                if pre and pre[0]:
                    report["skipped"][f"{unit}@{chain}"] = "開く前：" + pre[0]
                    continue
                if pre:
                    _, gas, max_fee, tip, cost, deadline = pre
                    cap, npx = max_fee, native_usd(chain) or 0
                else:
                    # 送る前の読み取りを全部同時に出す（ask_all）。取り消し・読めないときは、ここで例外になって送らない
                    f_call, f_gas, f_fee, f_px, f_bal, f_nonce, f_logs = ask_all(chain, to, data, limits, stage, None, state_tag(it, chain))
                    f_crowd = None if chain in NO_CROWD or unit in EV_UNITS else AUX_POOL.submit(timed, stage, "r_crowd_ms", crowd_read, chain)
                    try:
                        if ASYNC_RECEIPT and unit in EV_UNITS and not KILL.exists():
                            pre_sig = early_sign(unit, chain, cached_signer(signer_cls, key), to, data, it, limits, room_of(), win_rate(unit, led))
                    except Exception as e:  # noqa: BLE001  下書きの失敗で、いつもの道を止めない
                        stage["early_err"] = str(e)[:100]
                    f_call.result()
                    est = int(f_gas.result(), 16)
                    gas = int(est * 1.2)
                    if pre_sig and est * 1.1 <= pre_sig["gas"] <= est * 1.6:
                        gas = pre_sig["gas"]           # 下書きのガスの量をそのまま使う（この先の費用・上限・純益は、全部この量で数える）
                    elif pre_sig:
                        pre_sig = None
                    max_fee, tip, cap = f_fee.result()
                    npx = f_px.result() or 0
                    try:
                        bal = int(f_bal.result(), 16)
                    except Exception:  # noqa: BLE001
                        bal = None
                    stage["quote_ms"] = _ms(t_seen, time.time())
                    fee0 = (max_fee, tip) if max_fee < cap else None      # 大口の入札（big_bid）が基本料金を逆算する元
                    floor = min(cap, (max_fee - tip) * 9 // 16 + tip)      # 次のブロックに入れる下限（基本料金 × 1.125 ＋ チップ）
                    if max_fee < cap:                  # 上限で切られていないときだけ、max_fee = 基本料金 × 2 + チップ と分かる
                        max_fee = fit_fee(max_fee, (max_fee - tip) * 9 // 16 + tip, gas, npx, room_of(), bal)
                l1 = l1_cost_usd(chain, data, npx) if npx else 0.0      # Scroll だけ。ほかは 0
                cost = gas * max_fee / 1e18 * npx + l1
                if KILL.exists() or not cap or not npx:
                    why = "kill・ガスの上限・価格"
                elif cost > limits.get("x_per_tx_usd", 0):
                    why = f"ガス代の上限 ${cost:.4f}"
                elif day_loss() + cost > limits.get("n_daily_loss_usd", 0):
                    why = "1 日の損失の上限"
                if not why and pre:                    # 閉じ込めと純益は pre_open が時刻を進めた試算で確かめた
                    why = "開く前：間に合わない" if time.time() > deadline else None
                elif not why:
                    t_trap = time.time()
                    try:                               # 閉じ込めの確認の答えを待つ間に、署名だけ先に進める（送るのは全部通った後）
                        if ASYNC_RECEIPT and pre_sig is None:
                            pre_sig = start_presign(unit, chain, cached_signer(signer_cls, key), to, data, it, limits, f_call.result(), room_of(), gas, max_fee, tip, cap, fee0, floor, npx, bal, win_rate(unit, led), f_nonce, est)
                    except Exception as e:  # noqa: BLE001  先回しの失敗で、いつもの道を止めない
                        stage["presign_err"] = str(e)[:100]
                    safe, why_t, net_usd = no_trap_check(chain, to, data, cost, (gas, floor), f_logs)   # 12-18 16:55：閉じ込めの守りと dry run の純益
                    stage["trap_ms"] = _ms(t_trap, time.time())
                    got_usd = None if net_usd is None else net_usd + cost - l1      # ガス代の前の受け取り（L1 の費用は引いておく）
                    try:
                        crowd = f_crowd.result(timeout=1) if f_crowd else None
                    except Exception as e:  # noqa: BLE001  混み具合が読めなければ、今までの値段のまま送る
                        crowd, stage["crowd_err"] = None, str(e)[:100]
                    why, max_fee, tip, big = fee_plan(unit, chain, limits, data, f_call.result(), got_usd, safe, why_t, room_of(), gas, max_fee, tip, cap, fee0, floor, npx, bal, win_rate(unit, led), est, crowd)
                    if crowd and not why:
                        stage["tip_gwei"], stage["next_base_gwei"] = round(tip / 1e9, 4), round(crowd["base"] / 1e9, 4)
                    if big:
                        stage["big_bid_gwei"] = round(max_fee / 1e9, 3)
                    if not why and adopt_fee(pre_sig, gas, max_fee, tip, floor):      # 先に署名した値段（決まった値段以下）をそのまま使う
                        max_fee, tip = pre_sig["max_fee"], pre_sig["tip"]
                    if not why and comet_wait.waiting(chain):      # 予約の 1 本が同じ番号で待っている：置き換えられる値段まで上げる。上げると赤字・上限を超えるなら送らない
                        max_fee, tip, why = comet_wait.over(chain, max_fee, tip, cap, lambda mf: gas * mf / 1e18 * npx + l1 < min(room_of(), 0.0 if got_usd is None else got_usd + l1))
                    cost = gas * max_fee / 1e18 * npx + l1
                    if not why:                        # 12-30：小口がガスを使い切らない（手取り 1 ドル以上はいつも送る）
                        why = gas_keep_check(chain, bal, gas * max_fee, None if got_usd is None else got_usd - (cost - l1))
                    if not why and got_usd is not None:
                        why = small_share(got_usd - (cost - l1), cost, day_row(), limits)
                if why:
                    report["skipped"][f"{unit}@{chain}"] = why
                    _STAGE_SKIP[f"{unit}@{chain}"] = {**stage, "checked_ms": _ms(t_seen, time.time())}
                    if why.startswith("混んでいて入れない値段"):
                        wait_keep(unit, it, ok_at, head, now, WAIT_AGAIN)
                    continue
                if pre:
                    stage["pre_ms"] = _ms(t_seen, time.time())
                t_key = time.time()
                signer = signer or cached_signer(signer_cls, key)
                stage["signer_ms"] = _ms(t_key, time.time())      # 署名の係の用意（2 回目からは使い回しで 0）
                mine, done = early.claim_data(unit, data)      # 割れる時刻に合わせた 1 本の結果を待っている間は、同じ借り手に 2 本目を出さない
                if not mine:
                    report["skipped"][f"{unit}@{chain}"] = "同じ借り手への取引の結果を待っている"
                    continue
                job = {"unit": unit, "chain": chain, "to": to, "h": None, "cost": cost, "npx": npx, "why": str(it.get("why", "")),
                       "last_ok": float(ok_at or 0), "intent_head": head, "pre": bool(pre),
                       "t_seen": t_seen, "t_sent": None, "stage": stage, "gap": gap, "now": now, "hk": hk, "hold": None, "done": done}
                if ASYNC_RECEIPT:
                    try:
                        hold_add(job)              # 送る前に、最悪の額を 1 日の上限から押さえてファイルに残す。書けなければ送らない
                        if day_loss() > limits.get("n_daily_loss_usd", 0):      # 押さえた後にもう一度（自分の分を含む）：同時に押さえたほかの bot と一緒に超えないように
                            hold_drop(job)
                            done()
                            report["skipped"][f"{unit}@{chain}"] = "1 日の損失の上限（ほかの bot の結果待ちを含む）"
                            continue
                    except Exception:
                        hold_drop(job)
                        done()
                        raise
                _SEND_MS.clear()
                if KILL.exists():                      # 署名を先に進めたので、送る直前にもう一度見る
                    if ASYNC_RECEIPT:
                        hold_drop(job)
                    done()
                    report["skipped"][f"{unit}@{chain}"] = "kill"
                    continue
                if f_nonce is not None:
                    _EARLY_NONCE[chain] = f_nonce
                if pre_sig and (pre_sig["gas"], pre_sig["max_fee"], pre_sig["tip"]) == (gas, max_fee, tip):
                    _PRESIGN[chain] = pre_sig["fut"]
                going = True
                try:
                    h = send_tx(chain, signer, to, data, gas, max_fee, tip)
                except BaseException:
                    if ASYNC_RECEIPT:              # 送れなかった：押さえを外す（数え方は前と同じ。前も、ここの例外は損に数えていない）
                        hold_drop(job)
                        done()
                    raise
                _EARLY_NONCE.pop(chain, None)
                t_sent = time.time()
                stage.update(_SEND_MS)
                job["h"], job["t_sent"] = h, t_sent
                state[unit], sent_here = now, True
                if unit in _FREE:
                    _FREE[unit] = now
                seen.append(hk)
                del seen[:-500]
                if ASYNC_RECEIPT:
                    hold_sent(job)
                    SETTLE_POOL.submit(_settle_bg, job)      # 受領書は別のスレッドで待つ。結果は次の回の頭で帳簿と report["sent"] に入る
                    report.setdefault("pending", []).append({"unit": unit, "chain": chain, "tx": h, "worst_usd": round(cost, 4)})
                else:
                    rec = wait_receipt(chain, h, 30)
                    stage["receipt_ms"] = _ms(t_sent, time.time())      # 受領書が読めるまで（聞く間隔の刻みを含む）
                    done()
                    res = settle_result(job, rec)
                    apply_result(res, today, state, led)
                    report["sent"].append(res["row"])
                if it.get("opens_at"):
                    break                              # 残りは同じ機会の小さい版。2 本目は出さない
            except Exception as e:  # noqa: BLE001
                report["skipped"][f"{unit}@{chain}"] = f"試算で取り消し・エラー：{str(e)[:260]}"
                _STAGE_SKIP[f"{unit}@{chain}"] = {**stage, "checked_ms": _ms(t_seen, time.time())}
                if not going and not re.search(r"revert|取り消し", str(e), re.I):      # 時間切れなどの読み取りの失敗だけ。取り消しは機会が無い
                    wait_keep(unit, it, ok_at, head, now, WAIT_AGAIN)
            finally:
                comet_wait.hold_off(chain, False)
    save_ledger(led, before)
    drop_done(settled)                          # 帳簿に入った後で、押さえた額と結果待ちのファイルの行を外す
    _PICK["warm"] = True
    report["pickup_ms"] = pct(_PICK["ms"])      # 計測だけ：中身のある依頼が書かれてから、送る係が見るまで
    report["execute_ms"] = _ms(now0, time.time())
    note_skips(report, b, OUT.with_name("ai_live_exec.json"))
    write_history(report, now)
    return finish(report, OUT.with_name("ai_live_exec.json"), quiet=not (report["sent"] or report.get("pending")))


def finish(report, out=OUT, quiet=False):
    try:
        jsave(out, report)
    except Exception:  # noqa: BLE001
        pass
    if not quiet:   # 12-20：execute は 1 秒ごとなので、送った回だけ書く（ログがあふれないように）
        print(json.dumps(report, ensure_ascii=False)[:600])
    return report


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "deploy"
    if cmd == "deploy":
        deploy()
    elif cmd == "execute":
        threading.Thread(target=_burst_check_loop, daemon=True).start()
        threading.Thread(target=_burst_timing_loop, daemon=True).start()
        threading.Thread(target=_warm_loop, daemon=True).start()
        threading.Thread(target=_kms_loop, daemon=True).start()
        threading.Thread(target=_practice_loop, daemon=True).start()
        # 12-24：受領書を別のスレッドで待つ（QD_AI_EXEC_ASYNC=0 で前の形に戻せる）。前の起動が残した結果待ちを引き継げるまで、execute は始めない
        ASYNC_RECEIPT = os.environ.get("QD_AI_EXEC_ASYNC", "1") != "0"
        while True:
            try:
                n = recover_pending()
                if n:
                    print("recover_pending", n)
                break
            except Exception as e:  # noqa: BLE001
                print("recover_pending", str(e)[:200])
                time.sleep(2)
        # フォルダの知らせ（inotify）で起きるのは QD_AI_EXEC_INOTIFY=1 のときだけ（12-24：Linux で試せていないので、まず切っておく）。
        # 切ってあれば今までどおり 0.05 秒ごとに見る（受領書が出たときだけ、待たずに起きる）
        waiter = _WAITER[0] = Waiter(INTENTS_DIR, use=os.environ.get("QD_AI_EXEC_INOTIFY", "0") == "1")
        last_sig, last_run = None, 0.0      # qd-ai-exec.service が動かす。依頼のファイルが変わったらすぐ、無くても 1 秒ごと
        while True:
            sig = intents_signature()
            hot = sig != last_sig and fresh_intents(last_sig, sig)
            last_sig = sig
            # 受領書の結果が出たら、次の見回りを待たずに帳簿に入れる（0.2 秒より詰めない：帳簿が読めないときに回り続けない）
            if hot or time.time() - last_run >= EXEC_POLL_SEC or (_DONE and time.time() - last_run >= 0.2):
                last_run = time.time()
                try:
                    execute()
                except Exception as e:  # noqa: BLE001
                    print("execute", e)
            try:
                waiter.wait(EXEC_WATCH_SEC)
            except Exception as e:  # noqa: BLE001
                print("waiter", str(e)[:120])
                time.sleep(EXEC_WATCH_SEC)
    elif cmd == "gate":
        print(json.dumps({u: gate(u)[:2] for u in sys.argv[2:]}, ensure_ascii=False, indent=1))
