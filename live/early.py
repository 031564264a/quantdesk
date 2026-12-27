"""利息だけで割れる Aave v2 の借り手を、割れる最初のブロックに合わせて 1 本だけ送る（ai_live.py の一部）。

オーナー許可（12-23）：下の UNITS に書いた 6 単位だけ。ほかの単位・チェーンには広げない。
オーナー許可（12-25 15:09）：LP を担保にする貸し借りの fb_liq_impermax_base だけを足す（下の「LP を担保にする貸し借り」。上の 6 単位の動きと値は変えない）。
同じ考えの、もう動いている実装：live/bots/liq_flash_l2/interest.py。まねた相手：割れた最初のブロックで取っている勝者
（Avalanche 0x8368a3f6…・0x42f2caf3…・0xb84e8763…、Polygon 0xc13aa614…・0x71034972…。notes/audit-1223/a.md）。
割り込みではない：ほかの人の取引は見ない。時刻で開く清算に、開く時刻に合わせて出すだけ。

流れ：
  1. 単位が「だれが・いつ割れるか」と、割れた後の時刻の試算で通った取引（due_at の付いた依頼）を出す
  2. 借り手 1 人に 1 本の見張り（Watch）を立てる。割れる時刻は自分で計算し直す（1 秒前は健全・その時刻は割れる、を確かめる）
  3. 3 単位の取引を、割れる時刻に進めて本番の契約で試し、出せる値段がいちばん高い 1 本だけを選ぶ
  4. 送る約 1 秒前に、最新の状態でもう一度ぜんぶ確かめてから、割れる最初のブロックに入る時刻に送る。1 人 1 本
送る前の守り（1 つでも外れたら・確かめられなければ、送らない）：
  - 時刻を進めた同じ取引の試算が通り、換金できるお金（CASH）以外が 1 つも増えない（閉じ込めの確認）
  - ガスの上限 × 値段が、契約の最低利益（試算の 95%）より小さい＝通れば必ず黒字
  - 1 回の上限 interest_max_usd・ガス価格の上限 interest_max_gwei（Avalanche は early_max_gwei）・1 日の上限 n_daily_loss_usd・残高・停止スイッチ
早すぎた・先を越されたら取り消しになり、失うのはガス代だけ（Avalanche は、使った量がガスの上限の半分より少なくても半分まで払う）。
"""
import ast
import copy
import hashlib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from eth_abi import decode, encode

UNITS = {"fb_liq_aave2_avax": "avalanche", "fb_liq_aave2v3_avax": "avalanche", "fb_liq_aave2_curve_avax": "avalanche",
         "fb_liq_aave2_poly_3f4a": "polygon", "fb_liq_aave2_curve_poly": "polygon", "fb_liq_aave2_loop_poly": "polygon"}
# block_sec：決まった間隔でブロックを作るチェーン。None＝取引が来たときに、その時の時計でブロックを作る（Avalanche）
# offset：Polygon は作り始めの 0.30 秒後（12-23 の測定：+0.25〜+0.45 秒に見えた取引が先頭に入る）。Avalanche は割れる秒ちょうど
# （過去 9 件の勝者のブロックは、割れる秒の 0.02〜1.8 秒後。大口は 0.4〜1.0 秒後）
CHAINS = {"avalanche": {"pool": "0x4F01AeD16D97E3aB5ab2B501154DC9bb0F1A5A2C", "block_sec": None, "offset": 0.0, "late": 1.0, "min_tip": 0},
          "polygon": {"pool": "0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf", "block_sec": 1.5, "offset": 0.30, "late": 0.35, "min_tip": 30 * 10 ** 9}}
# 止めているチェーン（依頼は受けない）。12-23 夜：過去 30 日の利息の型 23 件に今の値段の決め方を当てると、Avalanche は全部勝っても −3.8 ドル
# （勝率 50% で −21.8）。取り消しでもガスの上限の半分を払い（大口で 1 回 5 ドル）、大きい 3 件の勝者は 3,709・4,025・6,129 gwei で上限 2,500 を超える。
# Polygon は損益 0 の勝率が 12%（負けても使った分だけ）なので続ける。notes/deposit-1223/interest-30d.md。再開するときは数字で確かめてから消す
# 12-25 オーナー決定「今日 17:55 の Polygon の時刻合わせ送信を止めますか → はい」：Polygon も止める。2 本とも取り消しで計 −2.28 ドル
# （2 本目は割れたブロックの先頭で他人が取り、こちらは 49 番目）。いつもの依頼（割れた後）は止まらない。再開はオーナーに聞いてから
OFF = {"avalanche": "Avalanche は止めている（30 日の再現で、全部勝っても赤字）",
       "polygon": "Polygon は止めている（12-25 オーナー決定。2 本とも取り消しで計 −2.28 ドル）"}
ARM_SEC, LATE_SEC = 1200, 60     # 割れる見込みの何秒前から、何秒後まで受けるか
ROW_SEC = 150                    # 単位がこの秒数、同じ人の依頼を出さなければ捨てる（返した・値段が動いた）
SPAN_SEC = 900                   # 割れる時刻を探す幅（見込みから）
REPICK_SEC = 8                   # 送るまでこれより短ければ、単位が新しい取引を出しても選び直さない（選ぶのに数秒かかる）
PLAN_SEC, FINAL_SEC = 25, 1.2    # 送る何秒前に取引を選ぶか・最後の確認を始めるか
READ_WAIT = 3.0                  # 割れるまで PLAN_SEC より時間が残っている間に読み取りが失敗したとき、読み直すまで
GAP_SEC = 3600                   # 同じ人にもう 1 本出すまで
CLAIM_SEC = 90                   # 同じ人に送った取引の結果を待つ間、ほかの道（いつもの依頼）を止める上限
SHARE = 0.8                      # 利益のうち、ガス代に回す割合（ガスの上限で数えた最悪の額）
KEEP = 0.97                      # 契約の最低利益のうち、ガス代に使ってよい上限（通ったら必ず黒字にする）
# 残高で出せる値段が、出したい値段のこの割合に届かなければ送らない（負けてガス代だけ失う）。Polygon の勝者は 7 件中 5 件が利益の 80〜91% を払っていたので、
# 下げると負ける。Avalanche の勝者は、小さいものは 5 件中 4 件が底の値段、大きいものでも 27〜64% だった。
SHORT = {"polygon": 0.9, "avalanche": 0.5}
MIN_NET_USD = 0.01
GAS_LO, GAS_HI, GAS_ROOM = 300_000, 4_000_000, 1.03
WATCH_MAX = 6
ACCOUNT, RESERVES, RESERVE = "0xbf92857c", "0xd1946dbc", "0x35ea6a75"      # getUserAccountData・getReservesList・getReserveData

POOL = ThreadPoolExecutor(max_workers=12)
_LOCK = threading.Lock()
_ROWS, _WATCH, _CLAIM, _COST, _TOKENS = {}, {}, {}, {}, {}


class NotYet(RuntimeError):
    """送らない理由。"""


class Later(NotYet):
    """割れる時刻がずれた。見張りを続けて、計算し直す。"""


def words(data):
    body = data[10:]
    return [body[i:i + 64] for i in range(0, len(body) - 63, 64)]


def parse(data):
    """6 単位の liquidate の引数は同じ並び：(貸し手, 担保, 借入, 借り手, 額, 道, 最低利益)。"""
    w = words(data)
    if len(w) < 8:
        raise NotYet("依頼の中身が短い")
    addr = lambda x: "0x" + x[24:].lower()  # noqa: E731
    return {"coll": addr(w[1]), "debt": addr(w[2]), "user": addr(w[3]), "min_profit": int(w[6], 16)}


# ---------- 同じ人に 2 本出さない ----------
def claim(chain, user, now=None):
    """この借り手に送る権利を取る。だれかが取っていれば False。"""
    now = time.time() if now is None else now
    k = (chain, user.lower())
    with _LOCK:
        if now - _CLAIM.get(k, -1e18) < CLAIM_SEC:
            return False
        _CLAIM[k] = now
        return True


def release(chain, user):
    with _LOCK:
        _CLAIM.pop((chain, user.lower()), None)


def claim_data(unit, data):
    """いつもの依頼（割れた後）の側。6 単位でなければ何も見ない。返り値：(送ってよいか, 終わったら呼ぶ関数)"""
    if unit in LP_UNITS:                     # 共有の契約の依頼は借り手の場所が決まっていない。見張っている人・送った人の番地が中にあるかで見る
        with _LOCK:
            user = next((x[1] for x in [*_WATCH, *_CLAIM] if x[0] == LP_UNITS[unit] and x[1][2:] in data.lower()), None)
        return (claim(LP_UNITS[unit], user), lambda: release(LP_UNITS[unit], user)) if user else (True, lambda: None)
    if unit not in UNITS:
        return True, lambda: None
    try:
        user = parse(data)["user"]
    except (NotYet, ValueError):              # 6 単位の形でない依頼は、いつもの道の確認だけに任せる
        return True, lambda: None
    return claim(UNITS[unit], user), lambda: release(UNITS[unit], user)


def fired_at(api, chain, user):
    return float((api.jload_strict(api.ROOT / "live" / "ai_early.json").get("fired") or {}).get(f"{chain}|{user}") or 0)


def mark_fired(api, chain, user, now):
    """送る前に書く（途中で止められても 2 本目を出さない）。書けなければ例外＝送らない。"""
    p = api.ROOT / "live" / "ai_early.json"
    with _LOCK:
        d = api.jload_strict(p)
        f = {k: t for k, t in (d.get("fired") or {}).items() if now - t < 86400}
        f[f"{chain}|{user}"] = now
        api.jsave_atomic(p, {"fired": f})


# ---------- 読み取り ----------
def ask(api, chain, tx, at=None, timeout=5):
    return api.rpc(chain, "eth_call", [tx, "latest"] + ([{}, {"time": hex(int(at))}] if at else []), timeout=timeout)


def healthy(api, chain, user, at=None):
    """at の時刻（None＝最新のブロックのまま）で、まだ清算できないか。読めなければ例外。"""
    r = ask(api, chain, {"to": CHAINS[chain]["pool"], "data": ACCOUNT + user[2:].rjust(64, "0")}, at)
    if len(r) < 2 + 64 * 6:
        raise NotYet("健全度が読めない")
    return int(r[2 + 64 * 5:2 + 64 * 6], 16) >= 10 ** 18


def opening(api, chain, user, due, now, known=None):
    """割れる最初の秒。いまの状態から、時刻だけを進めて探す（known があれば、まずその前後だけ確かめる）。
    最新のブロックでもう割れていれば例外：最初のブロックは過ぎたので、いつもの道に任せる。"""
    if not healthy(api, chain, user):
        raise NotYet("もう割れている（最初のブロックは過ぎた）")
    f = lambda t: healthy(api, chain, user, t)  # noqa: E731
    # 最新のブロックの時刻より前には戻せない（直前に市場が動いていると、契約の引き算が失敗する。12-23 の再現の 103648638）
    lo = int(api.rpc(chain, "eth_getBlockByNumber", ["latest", False], timeout=4)["timestamp"], 16)
    if known and known - 1 > lo:
        a, b = POOL.map(f, (known - 1, known))
        if a and not b:
            return known
    hi = int(max(due, now, lo)) + SPAN_SEC
    if f(hi):
        raise NotYet("まだ割れない（値段が動いたか、返した）")
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if f(mid) else (lo, mid)
    return hi


def runs(api, chain, row, at, gas):
    """ガスの上限を gas にした本番と同じ取引が、at の時刻で通るか。取り消し以外の失敗は例外。"""
    try:
        ask(api, chain, {"from": api.OWNER, "to": row["to"], "data": row["data"], "gas": hex(gas)}, at, 8)
        return True
    except RuntimeError as e:
        m = str(e).lower()
        if "revert" in m or "out of gas" in m or "gas required" in m or "intrinsic gas" in m:
            return False
        raise


def fit_gas(api, chain, row, at):
    """通るガスの上限のうち、小さいもの（約 2% の幅で）。上限が小さいほど、同じ金額と残高で高い値段を出せる。"""
    if not runs(api, chain, row, at, GAS_HI):
        raise NotYet("割れる時刻に進めた試算で取り消し")
    lo, hi = GAS_LO, GAS_HI
    while hi > lo * 1.02:
        mid = int((lo * hi) ** 0.5)
        lo, hi = (lo, mid) if runs(api, chain, row, at, mid) else (mid, hi)
    return int(hi * GAS_ROOM)


def pool_tokens(api, chain, refresh=False):
    """この市場の通貨・預かり証・借入の証を全部。取引を選ぶとき（refresh）に、6 時間より古ければ読み直す。"""
    now, hit = time.time(), _TOKENS.get(chain)
    if hit and not (refresh and now - hit[0] > 6 * 3600):
        return hit[1]
    pool = CHAINS[chain]["pool"]
    w = words("0x" + "0" * 8 + api.rpc(chain, "eth_call", [{"to": pool, "data": RESERVES}, "latest"])[2:])
    assets = ["0x" + x[24:].lower() for x in w[2:2 + int(w[1], 16)]]
    out = set(assets)
    for r in POOL.map(lambda a: api.rpc(chain, "eth_call", [{"to": pool, "data": RESERVE + a[2:].rjust(64, "0")}, "latest"]), assets):
        d = words("0x" + "0" * 8 + r[2:])
        out |= {"0x" + d[i][24:].lower() for i in (7, 8, 9)}
    out.discard("0x" + "0" * 40)
    if len(assets) < 3:
        raise NotYet("市場の通貨の一覧が読めない")
    _TOKENS[chain] = (now, frozenset(out))
    return _TOKENS[chain][1]


def received(api, chain, row, at, gas):
    """割れる時刻に進めた同じ取引で (自分に残るお金の USD, 使うガス)。CASH 以外が増える・読めない・取り消しなら例外（送らない）。
    ログを出す試算が使えるチェーン（Polygon）はログで、使えないチェーン（Avalanche）は残高の前後の差で見る。
    残高で見るときの一覧：依頼に出てくる番地の全部（借入・担保・道の各段の通貨）＋この市場の全通貨と証＋CASH。
    触る契約を並べる eth_createAccessList は時刻を進められないので使えないが、6 単位の契約に通貨が入る口は、借りた借入・清算の担保か預かり証・
    道に書いた通貨の 3 つだけで、どれもこの一覧に入る（12-23 に過去の清算の実行の記録と比べた。記録が取れた 20 本で外れ 0。notes/2026-12-23-1910-early-v2.md）。"""
    cash = api.CASH.get(chain)
    if not cash:
        raise NotYet("換金できるお金の表に無いチェーン")
    if chain in api.PROBE_FIRST:
        toks = {t for t in ("0x" + x[24:].lower() for x in words(row["data"]) if x[:24] == "0" * 24) if t[2:10].strip("0")}
        net = api._probe_read(chain, row["to"], row["data"], toks | set(pool_tokens(api, chain)) | set(cash), at)
        used = gas                    # Avalanche はガスの払い戻しが無いので、要る上限＝ほぼ使う量
        ok, why, usd = api._net_usd(chain, net, cash)
    else:
        logs, used = api._sim_at(chain, row["to"], row["data"], at, gas)
        ok, why, usd = api.cash_delta(chain, row["to"], logs, cash)
    if not ok:
        raise NotYet(why)
    return usd, min(used, gas)


# ---------- 値段 ----------
def price(usd, floor_usd, gas, used, base, bal, npx, limits, chain, room_usd, c=None, share=SHARE, short=None):
    """(maxFeePerGas, チップ, 最悪のガス代 USD)。出せなければ NotYet。
    試算で使ったガス × 値段を利益の SHARE まで、最悪のガス代（ガスの上限 × 値段）を契約の最低利益・1 回の上限・1 日の残りの全部に収める。"""
    c, short = c or CHAINS[chain], SHORT[chain] if short is None else short
    cap_usd, cap_gwei = float(limits.get("interest_max_usd") or 0), {**(limits.get("interest_max_gwei") or {}), **(limits.get("early_max_gwei") or {})}.get(chain)
    general = (limits.get("max_gas_gwei") or {}).get(chain)
    if not cap_usd or not cap_gwei or general == 0:
        raise NotYet("limits.yaml に上限が無い（interest_max_usd・interest_max_gwei）")
    if npx <= 0:
        raise NotYet("ガス代の通貨の値段が取れない")
    want_usd = min(usd * share * gas / used, floor_usd * KEEP, usd - MIN_NET_USD, cap_usd, room_usd)
    want = min(int(want_usd / npx * 1e18 / gas), int(cap_gwei * 1e9)) if want_usd > 0 else 0
    least = base * 9 // 8 + c["min_tip"]                # 次のブロックに必ず入れる下限
    if want < least:
        raise NotYet(f"ガス代を引くと黒字にならないか、上限を超える（受け取り {usd:.4f} ドル）")
    top = min(want, bal // gas)
    if top < max(least, int(want * short)):
        raise NotYet(f"残高不足（要る {gas * want / 1e18:.4f}、ある {bal / 1e18:.4f}）")
    return top, top - base, gas * top / 1e18 * npx


def room(api, limits):
    """今日あと失ってよい額（USD）。ほかの bot の分と、送って結果待ちの分も引く。"""
    today = api.ledger()[1]
    with _LOCK:
        waiting = sum(_COST.values())
    return limits.get("n_daily_loss_usd", 0) - api.others_loss() - today["loss_usd"] + today.get("deploy_usd", 0.0) - waiting


def check(api, chain, row, at, gas, limits, npx=None):
    """最新の状態で、送る直前の確認を全部。→ dict(usd, top, tip, cost, base, nonce)。1 つでもだめなら例外。"""
    user = row["user"]
    j = {"usd": POOL.submit(received, api, chain, row, at, gas), "runs": POOL.submit(runs, api, chain, row, at, gas),
         "now": POOL.submit(healthy, api, chain, user), "open": POOL.submit(healthy, api, chain, user, at),
         "blk": POOL.submit(api.rpc, chain, "eth_getBlockByNumber", ["latest", False], 4),
         "bal": POOL.submit(api.rpc, chain, "eth_getBalance", [api.OWNER, "latest"], 4),
         "nonce": POOL.submit(api.rpc, chain, "eth_getTransactionCount", [api.OWNER, "pending"], 4)}
    r = {k: f.result(6) for k, f in j.items()}
    if not r["now"]:
        raise NotYet("もう割れている（最初のブロックは過ぎた）")
    if r["open"]:
        raise Later("その時刻ではまだ割れない")
    if not r["runs"]:
        raise NotYet("割れる時刻に進めた試算で取り消し")
    npx = npx or api.native_usd(chain) or 0
    # 契約の最低利益（借入の通貨の量）を USD に直す。これより安いガス代なら、通ったときは必ず黒字
    floor_usd = api._net_usd(chain, {row["debt"]: row["min_profit"]}, api.CASH[chain])
    if not floor_usd[0]:
        raise NotYet(floor_usd[1])
    base = int(r["blk"]["baseFeePerGas"], 16)
    usd, used = r["usd"]
    top, tip, cost = price(usd, floor_usd[2], gas, used, base, int(r["bal"], 16), npx, limits, chain, room(api, limits))
    return {"usd": usd, "used": used, "top": top, "tip": tip, "cost": cost, "base": base, "nonce": getattr(api, "nonce_pick", lambda c, n: n)(chain, int(r["nonce"], 16)), "npx": npx,
            "head": int(r["blk"]["number"], 16)}


def pick(api, chain, rows, at, limits):
    """3 単位の取引を比べ、1 ガスあたりの受け取りがいちばん多い（＝いちばん高い値段を出せる）1 本を選ぶ。→ (依頼, ガスの上限)
    残高でその値段を出せないもの（何人分もまとめて返す大きな取引など）は、出せるものが 1 本も無いときだけ選ぶ。"""
    npx = api.native_usd(chain) or 0
    bal = int(api.rpc(chain, "eth_getBalance", [api.OWNER, "latest"], timeout=4), 16)

    def one(row):
        try:
            gas = fit_gas(api, chain, row, at)
            usd, used = received(api, chain, row, at, gas)
            return bal / 1e18 * npx >= min(usd * SHARE * gas / used, float(limits.get("interest_max_usd") or 0)) * SHORT[chain], usd / used, row, gas, None
        except Exception as e:  # noqa: BLE001
            return False, 0.0, row, 0, str(e)[:160]
    if chain in api.PROBE_FIRST:
        pool_tokens(api, chain, refresh=True)
    got = [one(r) for r in rows]
    best = max(got, key=lambda x: x[:2])
    if best[1] <= 0:
        raise NotYet("どの取引も通らない：" + " / ".join(f"{x[2]['unit'][7:]} {x[4]}" for x in got)[:240])
    return best[2], best[3]


def fire_time(api, chain, opens):
    """(送る時刻, その取引が入るブロックに書かれる時刻)"""
    c = CHAINS[chain]
    if c["block_sec"] is None:                     # もう時計では割れているが、まだブロックができていないときは、今すぐ
        at = max(opens + c["offset"], time.time())
        return at, max(opens, int(at))
    first, stamp = api.opening_block(api._stamps(chain), opens, c["block_sec"])
    return first - c["block_sec"] + c["offset"], stamp


# ---------- 見張り（借り手 1 人に 1 本） ----------
class Watch(threading.Thread):
    def __init__(self, api, chain, user, signer_fn):
        super().__init__(daemon=True)
        self.api, self.chain, self.user, self.signer_fn = api, chain, user, signer_fn
        self.log = {"chain": chain, "user": user, "at": api.jst()}

    def rows(self):
        now = time.time()
        with _LOCK:
            return [r for r in _ROWS.get((self.chain, self.user), {}).values() if now - r["seen"] < ROW_SEC]

    def on(self):
        return self.api.SWITCH.exists() and not self.api.KILL.exists()

    def run(self):
        try:
            self.follow()
        except NotYet as e:
            self.log["skipped"] = str(e)[:300]
        except Exception as e:  # noqa: BLE001
            self.log["skipped"] = f"確かめられない：{type(e).__name__} {str(e)[:260]}"
        finally:
            with _LOCK:
                _WATCH.pop((self.chain, self.user), None)
            write_log(self.api, self.log)

    def follow(self):
        api, chain, user = self.api, self.chain, self.user
        opens = chosen = None
        errors = 0
        while True:
            rows = self.rows()
            if not self.on():
                raise NotYet("停止スイッチか、入口のスイッチが無い")
            if not rows:
                raise NotYet("依頼が消えた（返したか、値段が動いた）")
            due = min(r["due_at"] for r in rows)
            try:
                opens = opening(api, chain, user, due, time.time(), opens)
                at_fire, stamp = fire_time(api, chain, opens)
                left = at_fire - time.time()
                self.log.update(opens_at=opens, stamp=stamp)
                if left > PLAN_SEC:
                    time.sleep(min(15.0, max(1.0, left - PLAN_SEC + 0.5)))
                    continue
                newest = max(r["made"] for r in rows)
                if chosen is None or abs(chosen[2] - stamp) > 5 or (chosen[3] != newest and left > REPICK_SEC):
                    row, gas = pick(api, chain, rows, stamp, api.load_limits())
                    self.signer_fn()               # 署名の口を先に用意しておく（ガス代の通貨の値段は pick が読んで 60 秒覚える）
                    chosen = (row, gas, stamp, newest)
                    self.log.update(unit=row["unit"], gas=gas)
                    continue                       # 選んでいる間に時間がたつので、割れる時刻から確かめ直す
                errors = 0
            except NotYet:
                raise
            except Exception:  # noqa: BLE001  1 回の読み取りの失敗では諦めない
                if (opens or due) - time.time() > PLAN_SEC + READ_WAIT:      # まだ時間がある（12-24 20:30 は割れる 15 分前に読みの空 4 回でやめた）
                    self.log["reread"] = self.log.get("reread", 0) + 1
                    time.sleep(READ_WAIT)
                    continue
                errors += 1
                if errors >= 4:
                    raise
                time.sleep(0.4)
                continue
            if left > FINAL_SEC:
                time.sleep(min(2.0, max(0.05, left - FINAL_SEC)))
                if left - FINAL_SEC > 2.0:
                    continue
            try:
                return self.send(chosen[0], chosen[1], stamp, at_fire)
            except Later:
                opens = None

    def send(self, row, gas, stamp, at_fire):
        api, chain, user = self.api, self.chain, self.user
        limits = api.load_limits()
        for last in (False, True):                # 読み取りが 1 回失敗しても、時間が残っていればもう 1 度だけ
            try:
                p = check(api, chain, row, stamp, gas, limits)
                break
            except NotYet:
                raise
            except Exception:  # noqa: BLE001
                if last or time.time() > at_fire - 0.2:
                    raise
        self.log.update(usd=round(p["usd"], 4), gwei=round(p["top"] / 1e9, 2), base_gwei=round(p["base"] / 1e9, 2), worst_usd=round(p["cost"], 4), head=p["head"])
        if api.burst_quiet(chain):
            raise NotYet("時刻に合わせて送る単位に番号を譲る")
        if time.time() - fired_at(api, chain, user) < GAP_SEC:
            raise NotYet("この人にはもう 1 本出した")
        if not claim(chain, user):
            raise NotYet("同じ人への取引の結果を待っている")
        try:
            raw = api.raw_tx({"avalanche": 43114, "polygon": 137}[chain], p["nonce"], self.signer_fn(), row["to"], row["data"], gas, p["top"], p["tip"])
            time.sleep(max(0.0, at_fire - time.time()))
            if time.time() > at_fire + CHAINS[chain]["late"]:
                raise NotYet("間に合わない")
            if not self.on():
                raise NotYet("停止スイッチか、入口のスイッチが無い")
            mark_fired(api, chain, user, time.time())
            with _LOCK:
                _COST[(chain, user)] = p["cost"]
            self.log["sent_after_open"] = round(time.time() - self.log.get("opens_at", stamp), 3)
            settle(api, chain, row, gas, p, raw, self.log)
        finally:
            with _LOCK:
                _COST.pop((chain, user), None)
            release(chain, user)


def settle(api, chain, row, gas, p, raw, log):
    """送って、受領書で結果を確かめ、帳簿に書く。受領書が無ければ最悪の額を損に数える。"""
    used, won, ok = p["cost"], 0.0, False
    try:
        log["tx"] = api.rpc(chain, "eth_sendRawTransaction", [raw], 6)
        getattr(api, "nonce_note", lambda c, n: None)(chain, p["nonce"])      # 12-24：番号は送る係の中の 1 か所（ai_live.nonce_pick）で数える
        rec = api.wait_receipt(chain, log["tx"], 30)
        if rec:
            l1 = int(rec.get("l1Fee") or "0x0", 16) if chain == "base" else 0      # Base は L1 に書き込む分が別に引かれる（12-27）
            used = (int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice") or "0x0", 16) + l1) / 1e18 * p["npx"]
            ok = rec.get("status") == "0x1"
            log.update(status=rec.get("status"), block=int(rec["blockNumber"], 16), index=int(rec["transactionIndex"], 16), gas_used=int(rec["gasUsed"], 16))
            if ok:
                read, _, got = api.cash_delta(chain, row["to"], rec.get("logs") or [], api.CASH[chain])
                log["received_usd"], won = (round(got, 4), max(got, 0.0)) if read else (None, 0.0)
    except Exception as e:  # noqa: BLE001
        log["error"] = str(e)[:200]
        m = log["error"].lower()
        if "tx" not in log and ("insufficient funds" in m or "nonce too low" in m or "underpriced" in m):
            used = 0.0                                    # 受け付けられていない
    log["gas_usd"] = round(used, 6)

    def book():
        led, today = api.ledger()
        before = copy.deepcopy(led)
        today["loss_usd"] = round(today["loss_usd"] + used, 6)
        today["profit_usd"] = round(today.get("profit_usd", 0.0) + won, 6)
        today["sent"] += 1
        k = "landed" if ok else "reverted" if log.get("status") else "unknown"      # 受領書が無い＝結果不明は、取り消しに数えない（12-27）
        today[k] = today.get(k, 0) + 1
        api.save_ledger(led, before)
    api._retry(book, time.time() + 10)                    # 帳簿がほかの係の書き込みと重なっても、損の数え落としをしない


def write_log(api, row):
    """見張りの結果（送った・送らなかった理由）を 1 人 1 行で残す。"""
    try:
        with _LOCK:
            f = api.OUT.with_name("ai_live_early.json")
            old = api.jload(f, {}) or {}
            api.jsave(f, {"updated": api.jst(), "rows": ((old.get("rows") or []) + [row])[-150:]})
    except Exception:  # noqa: BLE001
        pass
    print("early", json.dumps(row, ensure_ascii=False)[:600], flush=True)


_DONE = {}


def arm(api, unit, to, it, selector, signer_fn, now, reviewed):
    """due_at の付いた依頼を 1 件受ける。返り値は状態の文（送らない理由か「待っている」）。"""
    chain, data, due = str(it.get("chain", "")), str(it.get("data", "")), it.get("due_at")
    if UNITS.get(unit) != chain or not chain:
        return "割れる前の送信を許していない単位・チェーン"
    if chain in OFF:
        return OFF[chain]
    if unit not in reviewed:
        return "契約がまだ審査されていない"
    if not to:
        return "その単位のそのチェーンに契約が無い"
    if not (selector and len(data) > 10 and data[:10].lower() == selector and all(c in "0123456789abcdefABCDEF" for c in data[2:])):
        return "関数が live.yaml の entry でない"
    if type(due) is not int or not -LATE_SEC <= due - now <= ARM_SEC:
        return "割れる時刻が近くない"
    try:
        p = parse(data)
    except (NotYet, ValueError):
        return "依頼の中身が読めない"
    if p["user"] != str(it.get("user", "")).lower():
        return "借り手が依頼の中身と違う"
    if p["debt"] not in (api.CASH.get(chain) or {}) or p["min_profit"] <= 1:
        return "利益の通貨が換金できるお金でないか、最低利益が無い"
    k = (chain, p["user"])
    with _LOCK:
        for old in [x for x, t in _DONE.items() if now - t > 300]:
            _DONE.pop(old)
        mine = _ROWS.setdefault(k, {})
        was = mine.get(unit)
        mine[unit] = {"unit": unit, "to": to, "data": data, "due_at": due, "seen": now, "made": was["made"] if was and was["data"] == data else now, **p}
        for x in [x for x, v in _ROWS.items() if all(now - r["seen"] > ROW_SEC for r in v.values())]:
            _ROWS.pop(x)
        if k in _WATCH:
            return "割れる時刻を待っている"
        if k in _DONE and due - now < 30:
            return "この人の見張りは終わった"
        if len(_WATCH) >= WATCH_MAX:
            return "見張りがいっぱい"
        w = _WATCH[k] = Watch(api, chain, p["user"], signer_fn)
        _DONE[k] = now
    w.start()
    return "割れる時刻を待っている"


# ---------- LP を担保にする貸し借り（Impermax・Tarot）。12-25 15:09 オーナー許可、fb_liq_impermax_base だけ ----------
# まねた相手：割れた最初のブロックで取った 2 者（Base 0x68acd626… の 0xb335f521…、0x7ea9cc58… の 0x38c271c8…。notes/earners/2026-12-25-base-impermax-0x7ea9cc58-sibling-borrow.md）
# 違い：割れる時刻は、契約そのもの（利息を帳簿に載せる → accountLiquidity）を時刻だけ進めて聞く。担保の値段は時間平均なので、
#   続けて同じ値の間だけ信じる。見込みの前後で 1 秒ごとに「次の 1 秒の時刻での同じ取引の試算」を回し、通った秒にだけ 1 本送る。
LP_UNITS = {"fb_liq_impermax_base": "base"}
LP_CID = {"base": 8453}
LP_MULTI = "0xca11bde05977b3631167028862be2a173976ca11"
# lead：割れる秒の何秒前に送り始めるか。Base は 1 秒に 5 ブロックで、T と書かれる最初のブロックは本当の時刻で約 T − 0.13 秒に出来上がる（12-25 の測定）。
#   1 つ前のブロックは約 T − 0.33 秒。間に届けたいので、届くまでの約 0.05〜0.13 秒（推定。本番の Base の送信は、中継から公式の口の答えまで 0.04 秒、送る係から見て 0.10〜0.15 秒）を引いて 0.34 秒前。late：それより遅れてよい秒数
# min_tip：過去の勝者 2 件のうち低い方（0.4036 gwei）を下回るなら送らない
LP = {"lead": 0.34, "late": 0.06, "min_tip": 41 * 10 ** 7}
LP_SHARE = 0.5                   # 利益のうちガス代に回す割合。過去の勝者は 14%（0.40 gwei）と 32%（2.54 gwei）。上は limits.yaml の interest_max_gwei（base 3）
LP_FLOOR = 0.9                   # 契約の最低利益 ＝ 試算の受け取りのこの割合
LP_STEADY_SEC = 60               # 担保の値段がこの秒数、続けて同じ値のときだけ送る
LP_FINAL, LP_LOOK, LP_TRY = 2.6, 0.45, 8      # 送る何秒前に全部の確認を始めるか・何秒前に最後の試算を出すか・見込みの後の何秒まで試すか
LP_MIN_DEBT_USD, LP_COOL, LP_STALE = 50, 120, 400      # 見る借金の下限・見張りが終わってから次を立てるまで・単位の全員の読み直し（300 秒）と成績表（60 秒）の古さ
LP_L1_USD = 0.02                 # Base がガスと別に取る L1 の分（実測は 1 件 0.00001 ドル未満。余りを見る）
_LP_END, _LP_SRC = {}, {}
_STEP = "(address,address,address,uint256,bytes)"
_Z = "0x" + "0" * 40


def _sel(sig):
    from Crypto.Hash import keccak
    return keccak.new(digest_bits=256, data=sig.encode()).digest()[:4]


def _fn(sig, *args):
    t = sig[sig.index("(") + 1:-1]
    return _sel(sig) + encode(t.split(",") if t else [], list(args))


def lp_table(api, unit, reviewed):
    """審査済みの版の unit.py から、池の表と固定の番地だけを読む（プログラムとしては動かさない）。版が違えば例外（送らない）。"""
    src = (api.ROOT / "bots" / unit / "unit.py").read_bytes().replace(b"\r\n", b"\n")
    sha, m = hashlib.sha256(src).hexdigest(), re.search(r"sha256:([0-9a-f]{64})", str((reviewed or {}).get(unit, "")))
    if not m or m.group(1) != sha:
        raise NotYet("unit.py が審査済みの版でない")
    if sha not in _LP_SRC:
        _LP_SRC.clear()
        _LP_SRC[sha] = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(src).body
                        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("MARKETS", "LENDER", "ROUTER", "FACTORY")}
    return _LP_SRC[sha]


def lp_read(api, chain, t, m, user, at=None):
    """at の時刻（None＝最新のブロックのまま）の池と借り手。利息を帳簿に載せてから契約に聞く。読めなければ例外。"""
    s = m[10]
    q = [(LP_MULTI, _fn("getCurrentBlockTimestamp()")), (m[1], _fn("accrueInterest()")), (m[2], _fn("accrueInterest()")), (m[0], _fn("getPrices()")),
         (m[0], _fn("accountLiquidity(address)", user)), (m[0], _fn("balanceOf(address)", user)), (m[0], _fn("exchangeRate()")),
         (m[1 + s], _fn("borrowBalance(address)", user)), (m[3], _fn("exchangeRate()")), (m[4], _fn("getReserves()")), (m[4], _fn("totalSupply()")),
         (t["FACTORY"], _fn("getFee(address,bool)", m[4], m[9]))]
    raw = ask(api, chain, {"to": LP_MULTI, "data": "0x" + (_sel("aggregate3((address,bool,bytes)[])") + encode(["(address,bool,bytes)[]"], [[(a, True, d) for a, d in q]])).hex()}, at)
    r = [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    if len(r) != len(q) or any(len(b) < (64 if i in (3, 4, 9) else 0 if i in (1, 2) else 32) for i, b in enumerate(r)):
        raise RuntimeError("池か借り手が読めない")
    n = lambda i, k=0: int.from_bytes(r[i][32 * k:32 * k + 32], "big")  # noqa: E731
    if not n(3) or not n(3, 1):
        raise RuntimeError("担保の値段が読めない")
    return {"ts": n(0), "p": (n(3), n(3, 1)), "short": n(4, 1) > 0, "col": n(5), "xr": n(6), "debt": n(7), "vxr": n(8), "r": (n(9), n(9, 1)), "lp": n(10), "fee": n(11)}


def lp_opening(api, chain, t, m, user, lo, due, known=None):
    """割れる最初の秒。lo は最新のブロックの時刻（まだ割れていない）。8 点ずつ同時に聞いて狭める。"""
    f = lambda x: lp_read(api, chain, t, m, user, x)["short"]  # noqa: E731
    if known and known - 1 > lo:
        a, b = POOL.map(f, (known - 1, known))
        if b and not a:
            return known
    hi = int(max(due, time.time(), lo)) + SPAN_SEC
    if not f(hi):
        raise NotYet("まだ割れない（値段が動いたか、返した）")
    while hi - lo > 1:
        xs = sorted({lo + (hi - lo) * i // 9 for i in range(1, 9)} - {lo, hi})
        got = dict(zip(xs, POOL.map(f, xs)))
        hi = min([x for x in xs if got[x]] + [hi])
        lo = max([x for x in xs if x < hi] + [lo])
    return hi


def lp_repay(m, r):
    """同じ組で売り切ったときに儲けが最大の返済額（bots/fb_liq_impermax_base の model・choices の、借金が現金の側と同じ式）。無ければ 0。"""
    s, best = m[10], (0, 0)
    cap = min(r["debt"], r["col"] * r["xr"] // m[12] * 10 ** 18 // r["p"][s])
    rc, rx, fee = r["r"][s], r["r"][1 - s], 10000 - r["fee"]
    for n in range(1, 201):
        rep = cap * n // 200
        lp = rep * r["p"][s] // 10 ** 18 * m[13] // 10 ** 18 * r["vxr"] // 10 ** 18
        if not rep or lp >= r["lp"]:
            break
        c, x = rc * lp // r["lp"], rx * lp // r["lp"] * fee // 10000
        best = max(best, (c + x * (rc - c) // (rx - rx * lp // r["lp"] + x) - rep, rep))
    return best[1]


def lp_data(t, m, user, repay, floor, me):
    """共有の実行契約の run(...) の calldata。審査済みの単位の run_data（借金が現金の側・同じ組で売る形）と 1 バイトも違わない（テストで確かめる）。"""
    s = m[10]
    c, x = m[5 + s], m[6 - s]
    xfer = lambda to, v=0: _fn("transfer(address,uint256)", to, v)  # noqa: E731
    swap = _sel("swapExactTokensForTokens(uint256,uint256,(address,address,bool,address)[],address,uint256)") + encode(
        ["uint256", "uint256", "(address,address,bool,address)[]", "address", "uint256"], [0, 0, [(x, c, m[9], t["FACTORY"])], me, 2 ** 256 - 1])
    st = [(m[2 - s], _Z, _Z, 0, _fn("accrueInterest()")), (c, _Z, _Z, 0, xfer(m[1 + s], repay)), (m[1 + s], _Z, _Z, 0, _fn("liquidate(address,address)", user, me)),
          (m[0], _Z, m[0], 36, xfer(m[0])), (m[0], _Z, _Z, 0, _fn("redeem(address)", me)), (m[3], _Z, m[3], 36, xfer(m[3])), (m[3], _Z, _Z, 0, _fn("redeem(address)", me)),
          (m[4], _Z, m[4], 36, xfer(m[4])), (m[4], _Z, _Z, 0, _fn("burn(address)", me)),
          (x, _Z, x, 36, _fn("approve(address,uint256)", t["ROUTER"], 0)), (t["ROUTER"], _Z, x, 4, swap)]
    inner = encode(["address", _STEP + "[]"], [c, st])
    outer = [(t["LENDER"], t["LENDER"], _Z, 0, _fn("flashLoan(address,uint256,bytes)", c, repay, inner))]
    return "0x" + (_sel(f"run({_STEP}[],address,uint256,address[])") + encode([_STEP + "[]", "address", "uint256", "address[]"], [outer, c, floor, [x]])).hex()


def lp_pick(api, chain, t, m, user, to, at):
    """割れる時刻に進めた試算でいちばん残る返済額を選ぶ。→ (依頼, ガスの上限)"""
    cash, rep, best = m[5 + m[10]], lp_repay(m, lp_read(api, chain, t, m, user, at)), None
    if cash not in (api.CASH.get(chain) or {}):
        raise NotYet("利益の通貨が換金できるお金でない")
    for r in (rep, rep * 9 // 10) if rep else ():
        row = {"to": to, "user": user, "debt": cash, "repay": r, "data": lp_data(t, m, user, r, 1, to)}
        try:
            usd = received(api, chain, row, at, GAS_HI)[0]
        except RuntimeError as e:
            why = str(e)[:160]
            continue
        if best is None or usd > best[0]:
            best = (usd, row)
    if best is None or best[0] <= 0:
        raise NotYet("儲けの出る返済額が無い" + ("" if not rep or best else "：" + why))
    ok, why, one = api._net_usd(chain, {cash: 10 ** 18}, api.CASH[chain])
    if not ok:
        raise NotYet(why)
    row = best[1]
    row["min_profit"] = int(best[0] / one * 10 ** 18 * LP_FLOOR)
    row["data"] = lp_data(t, m, user, row["repay"], row["min_profit"], to)
    return row, fit_gas(api, chain, row, at)


def lp_check(api, chain, row, at, gas, limits):
    """送る前の確認（check と同じ中身。割れているかは lp_look が見る）。1 つでもだめなら例外。"""
    j = {"usd": POOL.submit(received, api, chain, row, at, gas), "runs": POOL.submit(runs, api, chain, row, at, gas),
         "blk": POOL.submit(api.rpc, chain, "eth_getBlockByNumber", ["latest", False], 4),
         "bal": POOL.submit(api.rpc, chain, "eth_getBalance", [api.OWNER, "latest"], 4),
         "nonce": POOL.submit(api.rpc, chain, "eth_getTransactionCount", [api.OWNER, "pending"], 4)}
    r = {k: f.result(6) for k, f in j.items()}
    if not r["runs"]:
        raise NotYet("割れる時刻に進めた試算で取り消し")
    npx = api.native_usd(chain) or 0
    floor = api._net_usd(chain, {row["debt"]: row["min_profit"]}, api.CASH[chain])
    if not floor[0]:
        raise NotYet(floor[1])
    base, (usd, used) = int(r["blk"]["baseFeePerGas"], 16), r["usd"]
    lim = {**limits, "interest_max_usd": min(float(limits.get(k) or 0) for k in ("interest_max_usd", "x_per_tx_usd"))}      # 1 回の上限は、低い方
    top, tip, cost = price(usd - LP_L1_USD, floor[2] - LP_L1_USD, gas, used, base, int(r["bal"], 16) - int(LP_L1_USD / max(npx, 1) * 1e18), npx, lim, chain, room(api, limits), LP, LP_SHARE, 0)
    return {"usd": usd, "used": used, "top": top, "tip": tip, "cost": cost, "base": base, "nonce": getattr(api, "nonce_pick", lambda c, n: n)(chain, int(r["nonce"], 16)), "npx": npx,
            "head": int(r["blk"]["number"], 16)}


def lp_look(api, chain, t, m, row, gas, at, p, until):
    """送る直前の試算：いまは割れておらず、値段も同じで、時刻が at になれば同じ取引が通るか。答えが until までにそろわなければ例外（送らない）。"""
    j = [POOL.submit(lp_read, api, chain, t, m, row["user"]), POOL.submit(lp_read, api, chain, t, m, row["user"], at), POOL.submit(runs, api, chain, row, at, gas)]
    now, then, ok = (f.result(max(0.01, until - time.time())) for f in j)
    if now["short"]:
        raise NotYet("もう割れている（最初のブロックは過ぎた）")
    if now["p"] != p or then["p"] != p:
        raise Later("担保の値段が動いた")
    return ok and then["short"]


class LpWatch(Watch):
    """LP の担保の借り手 1 人の見張り。ふるまいの骨組み（スイッチ・記録・1 人 1 本）は Watch と同じ。"""

    def __init__(self, api, unit, chain, user, pool, to, due, table, signer_fn):
        super().__init__(api, chain, user, signer_fn)
        self.unit, self.pool, self.to, self.due, self.table = unit, pool, to, due, table
        self.log.update(unit=unit, pool=pool)

    def run(self):
        try:
            super().run()
        finally:
            with _LOCK:
                _LP_END[(self.chain, self.user)] = time.time()

    def market(self):
        """同じ名前の池が 2 つあるので、この人の借金がある方を選ぶ。"""
        for m in [m for m in self.table["MARKETS"] if m[14] == self.pool]:
            r = lp_read(self.api, self.chain, self.table, m, self.user)
            if r["debt"] and r["col"]:
                return m
        raise NotYet("この池に現金の側の借金が無い")

    def follow(self):
        api, chain, user, t = self.api, self.chain, self.user, self.table
        m = api._retry(self.market, time.time() + 10)
        same = opens = plan = None
        errors = 0
        while True:
            if not self.on():
                raise NotYet("停止スイッチか、入口のスイッチが無い")
            if time.time() > self.due + SPAN_SEC:
                raise NotYet("見込みの時刻を過ぎても割れない")
            try:
                r = lp_read(api, chain, t, m, user)
                if r["short"]:
                    raise NotYet("もう割れている（最初のブロックは過ぎた）")
                if same is None or same[0] != r["p"]:
                    if same:
                        self.log["price_moves"] = self.log.get("price_moves", 0) + 1
                    same = (r["p"], time.time())
                opens = lp_opening(api, chain, t, m, user, r["ts"], self.due, opens)
                left = opens - LP["lead"] - time.time()
                self.log.update(opens_at=opens, stamp=opens)
                if left > PLAN_SEC:
                    time.sleep(min(15.0, max(1.0, left - PLAN_SEC + 0.5)))
                    continue
                if plan is None or abs(plan[2] - opens) > 5 or time.time() - plan[3] > 60:
                    row, gas = lp_pick(api, chain, t, m, user, self.to, opens)
                    row["unit"] = self.unit
                    self.signer_fn()
                    plan = (row, gas, opens, time.time())
                    self.log.update(gas=gas, repay=row["repay"])
                    continue                       # 選んでいる間に時間がたつので、割れる時刻から確かめ直す
                errors = 0
            except NotYet:
                raise
            except Exception:  # noqa: BLE001  1 回の読み取りの失敗では諦めない
                if (opens or self.due) - time.time() > PLAN_SEC + READ_WAIT:
                    self.log["reread"] = self.log.get("reread", 0) + 1
                    time.sleep(READ_WAIT)
                    continue
                errors += 1
                if errors >= 4:
                    raise
                time.sleep(0.4)
                continue
            if left > LP_FINAL:
                time.sleep(min(2.0, max(0.05, left - LP_FINAL)))
                if left - LP_FINAL > 2.0:
                    continue
            if time.time() - same[1] < LP_STEADY_SEC:
                self.log["unsteady"] = "担保の値段が続けて同じ値になっていない"
                time.sleep(0.3)
                continue
            try:
                return self.send_lp(m, plan[0], plan[1], opens, same[0])
            except Later as e:
                self.log["later"] = str(e)[:120]
                time.sleep(0.1)

    def send_lp(self, m, row, gas, opens, p0):
        """全部の確認と署名を先に済ませ、1 秒ごとに「次の 1 秒の時刻」で試し、通った秒にだけ送る。"""
        api, chain, user = self.api, self.chain, self.user
        lp_table(api, self.unit, api._reviewed())          # 見張りの間に単位が変わっていないか
        p = lp_check(api, chain, row, opens, gas, api.load_limits())
        self.log.update(usd=round(p["usd"], 4), gwei=round(p["top"] / 1e9, 4), base_gwei=round(p["base"] / 1e9, 4), worst_usd=round(p["cost"], 4), head=p["head"])
        if api.burst_quiet(chain):
            raise NotYet("時刻に合わせて送る単位に番号を譲る")
        if time.time() - fired_at(api, chain, user) < GAP_SEC:
            raise NotYet("この人にはもう 1 本出した")
        if not claim(chain, user):
            raise NotYet("同じ人への取引の結果を待っている")
        try:
            POOL.submit(api.rpc, chain, "qd_warm", [2], 2)      # 送信の接続を先に開いておく（待たない。失敗しても送る道は同じ）
            raw = api.raw_tx(LP_CID[chain], p["nonce"], self.signer_fn(), row["to"], row["data"], gas, p["top"], p["tip"])
            for at in range(int(time.time()) + 1, opens + LP_TRY):
                go = at - LP["lead"]
                if time.time() > go - LP_LOOK / 2:         # この秒は、確かめる時間が無い
                    continue
                time.sleep(max(0.0, go - LP_LOOK - time.time()))
                self.log["looks"] = self.log.get("looks", 0) + 1
                try:
                    ok = lp_look(api, chain, self.table, m, row, gas, at, p0, go + LP["late"])
                except NotYet:
                    raise
                except Exception as e:  # noqa: BLE001  確かめられない秒は送らない
                    self.log["look_error"] = f"{type(e).__name__} {str(e)[:120]}"
                    continue
                if not ok:
                    continue
                time.sleep(max(0.0, go - time.time()))
                if time.time() > go + LP["late"]:
                    raise NotYet("間に合わない")
                if not self.on():
                    raise NotYet("停止スイッチか、入口のスイッチが無い")
                mark_fired(api, chain, user, time.time())
                with _LOCK:
                    _COST[(chain, user)] = p["cost"]
                self.log.update(opens_at=at, stamp=at, sent_at=round(time.time(), 3), sent_after_open=round(time.time() - at, 3))
                return settle(api, chain, row, gas, p, raw, self.log)
            raise Later("見込みの秒の後も、まだ割れない")
        finally:
            with _LOCK:
                _COST.pop((chain, user), None)
            release(chain, user)


def arm_lp(api, unit, to, v, signer_fn, now, reviewed):
    """成績表の nearest（割れるまでの秒数）を見て、近い人に見張りを立てる。→ {借り手: 状態の文}。単位は変えていないので、依頼ではなく成績表から読む。"""
    chain, out = LP_UNITS[unit], {}
    t_seen = float(v.get("last_ok") or 0)
    for x in (v.get("latest") or {}).get("nearest") or []:
        user, sec = str(x.get("user", "")).lower(), x.get("next_cross_sec")
        if not re.fullmatch(r"0x[0-9a-f]{40}", user) or type(sec) is not int or float(x.get("debt_usd") or 0) < LP_MIN_DEBT_USD:
            continue
        due = t_seen + sec                       # 本当の見込みは、これより LP_STALE 秒まで早い
        if not -LATE_SEC <= due - now <= ARM_SEC + LP_STALE:
            continue
        k = (chain, user)
        try:
            if not to:
                raise NotYet("このチェーンに共有の契約が無い")
            if unit not in reviewed:
                raise NotYet("単位がまだ審査されていない")
            table = lp_table(api, unit, reviewed)
            with _LOCK:
                if k in _WATCH:
                    raise NotYet("割れる時刻を待っている")
                if now - _LP_END.get(k, -1e18) < LP_COOL:
                    raise NotYet("この人の見張りは終わったばかり")
                if len(_WATCH) >= WATCH_MAX:
                    raise NotYet("見張りがいっぱい")
                w = _WATCH[k] = LpWatch(api, unit, chain, user, str(x.get("pool")), to, due, table, signer_fn)
            w.start()
            out[user] = "割れる時刻を待っている"
        except NotYet as e:
            out[user] = str(e)
    return out
