"""まとめた試算（liq_flash_l2 の一部、12-30）。notes/2026-12-30-0800-polygon-crash-day.md

前の作り：清算 1 人の試算に、道（最大 23 本）× 額を 1 本ずつ eth_call で聞いていた（22〜40 回）。本番の Polygon の口は 1 秒 約 12 回なので、
1 人に 2〜3 秒かかる。次のブロックに 95% 入れるのは、前のブロックが見えてから 1.0 秒以内に出した取引まで（12-30 に 1.9 万件で実測）。

ここでの作り：契約は利益が最低額に届かないと NotEnoughProfit(利益, 最低額) で取り消す。最低額を絶対に届かない値（ASK_ALL）にすると、
どの試算も必ず取り消しになって次の試算に影響せず、利益だけが読める。これを eth_simulateV1 の 1 回に並べる。
  1 段目：いちばん小さい額で全部の道（同じ組の道が GOOD_SEC 以内に分かっていれば、その道だけで全部の額）
  2 段目：通った道の上位だけ、残りの額
  3 段目：いちばん良い額の前後と、別々の売り場に分けて売る組（Polygon の契約は 4 本までに分けて売れる）
送る前の守り（最低利益・金額の上限・残高・停止スイッチ・換金できる通貨だけ）は bot.py の send のまま。ここは試算だけで、署名も送信もしない。
聞けなかったときは (False, None) を返し、bot.py が前のやり方（1 本ずつ）で試す。
"""
import math
import time
from concurrent.futures import ThreadPoolExecutor

CHAINS = {"polygon"}          # eth_simulateV1 が公開の口で通り、答えが 1 本ずつの eth_call と同じだと確かめたチェーンだけ
ASK_ALL = (1 << 256) - 1      # 届くはずのない最低利益
E_SWAP_SHORT = "0xba0e3cc3"   # SwapShort(売った後の残高, 返す額)
CALLS, CALLS_MIN = 96, 8      # 1 回に並べる本数の上限と下限
# 1 回に使ってよいガスの合計・まだ試していない組の見込み。12-30 の実測：いちばん速い口は 220 本・1.55 億ガスまで 1 回で答える（100 本で 0.24 秒）。1 秒の回数の枠が先に尽きるので、
# 回数を減らすほど速い。公開の口 4 本は 5,000 万で断るが、中継が覚えて避ける。どこも空いていなければ半分ずつ聞き直す
GAS_ALL, GAS_GUESS = 90_000_000, 1_000_000
GAS_ONE, GAS_SPLIT, GAS_STEP = 3_000_000, 6_000_000, 12_000_000      # 1 本・分けて売る組・売り場の帳面（book.py）で決めた手順の、ガスの上限（bot.py の GAS_LIMIT_MAX・follow.py の GAS_SPLIT と同じ）。手順は 800 万だと、いちばん大きい清算が途中でガス切れになった
MIXED = ("split:", "step:")   # 1 本の道ではない組（売値の線・深さを覚えるのには使わない）
KEEP, KEEP_SOME = 4, 6        # ほかの額を全部試す道の数・そのあとの、分けて売る先として SOME の額だけ試す道の数
SOME = 8000.0                 # その、線を引くために試す額の上限（USD）
GOOD_SEC, GOOD_MIN_SEC = 60, 5      # 全部の道を試した結果を使い回す時間／使い回して駄目だったとき、これより新しければ全部は試し直さない
URGENT, MAX_GAIN = 0.45, 0.06    # 小口の試算を急ぐ列で聞いてよい間（ブロックが来てから、ブロックの間隔の何倍か）・借金に対する利益の上限の目安（まだ試していない人が大口かもしれないかを見る）
FINER_MIN_USD = 2.0           # これより小さい利益は、額の前後と分けて売る組を試さない（中継の枠を大きい人に回す）
WAVE = 2 * CALLS              # 1 段に聞く本数の上限（並べて聞く）。超える分は、人ごとに見込みの低い組から削る
CHAIN_USERS, CHAIN_TRY = 8, 10      # 送る順に続けて入れたとして確かめる：1 回に並べる人数・1 人の組の数（このほかに、入れたことにする 1 本）
APART = 0.6                   # 先に送る人と売り場が重ならない組の利益が、いちばん良い組のこの割合以上なら、そちらを使う
KEEP_EARLY = 8                # 割れる前の試算で、ほかの額も試す道の数（割れた瞬間は、いちばん良い売り場から競合に使われている。代わりの道を多めに持っておく）
# 割れる前の試算：HF が REHEARSE_MOVE 以上動いた人だけ、間を空けてやり直す（HF 1.000 で 6 秒、1.010 で 21 秒。取れる形が無かった人は 60 秒）。
# 動いていない人は REHEARSE_OLD_SEC ごと（静かな日も HF 1.01 未満で止まっている人が何人もいる。口の枠を使い続けない）
REHEARSE_SEC, REHEARSE_NONE_SEC, REHEARSE_MOVE, REHEARSE_OLD_SEC = (6.0, 1500.0), 60.0, 0.001, 300.0
REHEARSE_FULL_SEC, REHEARSE_PAR = 20.0, 4      # 全部の段でやり直す間隔・同時に試す人数
REHEARSE_HF = 0.995           # 割れる前の試算で、担保の値段を下げて作る HF
REHEARSE_WHEN, REHEARSE_WAIT_SEC = (0.1, 0.5), 6.0      # 割れる前の試算を聞いてよい間（ブロックが来てから、ブロックの間隔の何倍か）。次が来るころは、本番の問い合わせに口を空ける。待つ時間の上限
READY_SEC = 360.0             # 割れる前の試算の結果を使ってよい時間（道と額の当たりを付けるだけ。送る前に必ず本当の状態で確かめる）
SRC_SEC = 3600.0              # 値段の元の番地を読み直す間隔
HURRY = (0.55, 1.0)           # 前のブロックが見えてからこの間（秒）なら 3 段目を省いて送る（次のブロックに入れるのは約 1.0 秒まで。署名と送信に約 0.2 秒）
AGAIN_SEC = 30.0              # 1 人ずつ試すとき、全部の段で試してからこの間は、前の結果の良い組だけを 1 回で聞く
AGAIN_TOP = 6                 # そのとき、前の結果のまま聞き直す組の数
OFF_AFTER, OFF_SEC, FAIL_GAP = 3, 6.0, 0.7      # 続けて聞けなかったら、この間は前のやり方だけにする（急落の日は数秒も惜しいので短く）。FAIL_GAP：同じ段で並べて聞いた分の失敗は 1 回と数える
GRID = (1000.0, 3000.0, 8000.0, 20_000.0, 50_000.0, 150_000.0, 500_000.0)      # 一部だけ返す額（USD）
DEEP, DEEP_SEC = 3.0, 30.0    # 同じ担保と借入で、この時間のうちに通った一番大きい額の DEEP 倍を超える額は聞かない（急落の日は 1 本 280 万ガスを使って必ず落ちる）
REFINE = (0.55, 0.75, 1.35, 1.8)      # いちばん良い額の前後
# 分けて売る組（12-30 に作り直し）：試した額ごとの受け取りから道ごとの売値の線を引き、最後の 1 単位の受け取りが全部の道で同じになるように分ける。
# 前は、試した額（1,000・3,000・10,000…ドル）をそのまま足した組だけだったので、分け方が粗く、過去の 13 件で取れるはずの額の 7 割しか取れていなかった
LEGS = 4                      # 1 回に分けられる本数（契約の上限）
SPLIT_SCALE, SPLIT_GAIN = (0.7, 0.85, 1.0, 1.2, 1.45), 0.5      # 確かめる額の倍率・分けて増える見込みの下限（USD）
LEG_SHARE, LEGS_LOOK = 0.01, 10      # 利益の見込みがこの割合に届かない道は使わない（1 本 約 13 万ガス）・組を探すときに見る道の数
FAR, NEAR = 2.5, 1.15         # 線を伸ばしてよいのは、試した一番大きい額の FAR 倍まで。その上の額がガス切れなどで落ちていれば NEAR 倍まで
GAS_BASE, GAS_PLAN = 1_100_000, 5_200_000      # 清算そのもののガス（道ごとのガスを足すときに引く）・分けて売る組に見込んでよいガスの合計
LOAN = 1.0005                 # フラッシュローンの手数料込みで返す額
DUST_USD, WHOLE_USD = 1000.0, 2000.0      # Aave v3.3：残すなら 1,000 ドル以上／どちらかが 2,000 ドル未満なら全額まで返せる
BONUS = 1.1                   # 担保が足りるかを見るときの、多めの上乗せ


def sizes(d_bal, d_usd, c_usd, total, old_pool=False, stock=None):
    """この担保で試す返済額 [(名前, 量)] を小さい順に。Aave が必ず断る額（端数が残る・半分を超える）は入れない。stock：借りられる在庫（量）。"""
    if d_bal <= 0 or d_usd <= 0 or c_usd <= 0:
        return []
    whole = min(d_usd, c_usd) < WHOLE_USD and not old_pool
    cap = d_usd if whole else min(d_usd, total / 2)
    out = [("part", int(d_bal * u / d_usd)) for u in GRID if fits(u, d_usd, c_usd, cap)]
    if (d_usd >= WHOLE_USD or old_pool) and c_usd >= d_usd * 0.5 * 1.05:
        out.append(("half", d_bal // 2))
    if c_usd < d_usd * BONUS and c_usd * 1.01 < d_usd:      # 担保を全部受け取る額（多めに頼む。Aave は担保の分だけ返させ、余りはローンの返済に戻る）
        out.append(("coll", int(d_bal * c_usd * 1.01 / d_usd) + 1))
    if c_usd >= d_usd * 0.5:
        out.append(("full", d_bal + d_bal // 1000 + 1))
    if stock is not None:
        lim = stock * 99 // 100
        kept = [x for x in out if x[1] <= lim]
        if len(kept) < len(out) and lim > 0 and fits(lim * d_usd / d_bal, d_usd, c_usd, cap):
            kept.append(("part", lim))
        out = kept
    seen, res = set(), []
    for k, a in sorted(out, key=lambda x: x[1]):
        if a > 0 and a not in seen:
            seen.add(a)
            res.append((k, a))
    return res


def fits(usd, d_usd, c_usd, cap):
    """一部だけ返す額として通るか：上限の内側で、借入も担保も 1,000 ドル以上残る。"""
    return 0 < usd <= cap and d_usd - usd >= DUST_USD and c_usd - usd * BONUS >= DUST_USD


def gas_max(name):
    """組の名前 → ガスの上限。"""
    return GAS_STEP if name.startswith("step:") else GAS_SPLIT if name.startswith("split:") else GAS_ONE


def asks(c):
    """利益を聞くだけの 1 本か（最低利益が ASK_ALL）。違えば「入れたことにする」本。"""
    return c["data"][10 + 64 * 5:10 + 64 * 6] == "f" * 64


class Row(tuple):
    """1 本の答え (利益 か None, ガス)。loss：売った額が返す額に届かなかったときの差（マイナス）。売値の線を引くのに使う。"""
    loss = None


def line(pts, bad=None):
    """[(返す額, 売って受け取った額)] → 売値の線 [(始め, 終わり, a, b)]。その間の受け取りは n/(a+b·n)。x·y=k の売り場なら正確な形。
    bad：受け取りの分からないまま落ちた、いちばん小さい額（ガス切れなど）。線はその手前で止める。"""
    r = [(n, n / o) for n, o in sorted(pts) if n > 0 and o > 0]
    out, lo = [], 0.0
    for i in range(max(min(len(r), 1), len(r) - 1)):
        (n1, r1), (n2, r2) = r[i], r[min(i + 1, len(r) - 1)]
        b = max(0.0, (r2 - r1) / (n2 - n1)) if n2 > n1 else 0.0
        out.append((lo, float(n2), r1 - b * n1, b))
        lo = float(n2)
    if len(r) > 1:
        s, e, a, b = out[-1]
        out[-1] = (s, e * FAR if bad is None or bad <= e else min(e * NEAR, bad), a, b)
    return out


def sold(ln, n):
    """線の上で、n を返して受け取る額。"""
    for s, e, a, b in ln:
        if n <= e:
            break
    return n / (a + b * n) if n > 0 and a + b * n > 0 else 0.0


def amount(ln, m):
    """最後の 1 単位の受け取りが m になるまで売る額。"""
    n = 0.0
    for s, e, a, b in ln:
        if a <= 0:
            break
        x = (math.sqrt(a / m) - a) / b if b > 0 else (e if 1 / a >= m else s)
        if x <= s:
            break
        n = min(x, e)
        if x < e:
            break
    return n


def allot(lines, most, goal=None):
    """道ごとに売る額 {道: 額}。goal が無ければ利益がいちばん大きい所（合計は most まで）。"""
    at = lambda m: {k: amount(ln, m) for k, ln in lines.items()}  # noqa: E731
    x = at(LOAN)
    if goal is None and sum(x.values()) <= most:
        return x
    goal, lo, hi = min(goal or most, most), 0.05, 20.0      # 受け取りの割合が大きいほど、売る額は小さい
    for _ in range(40):
        m = math.sqrt(lo * hi)
        if sum(at(m).values()) > goal:
            lo = m
        else:
            hi = m
    return at(hi)


class NotNow(Exception):
    """割れる前の試算を聞ける時間が来なかった（失敗には数えない。次の周でまた試す）。"""


class Batch:
    def __init__(self, ch, api, follow):
        self.ch, self.api, self.follow = ch, api, follow
        self.good = {}                       # (担保, 借入) → (全部の道を試した時刻, [(道の名前, 経路)…]) 通った道を良い順に
        self.prev = {}                       # 借り手 → (全部の段で試した時刻, 借入, 結果)
        self.probing = {}                    # いま全部の道を試している組 → 始めた時刻（同じ組を同時に試すのは 1 人だけ。ほかの人は結果を待って使う）
        self.legs = {}                       # 分けて売る組の経路 → 1 本ずつの経路
        self.deep = {}                       # (担保, 借入) → (時刻, 通った一番大きい額の USD)
        # 割れる前の試算：借り手 → (最後に試した時刻, そのときの HF)／試している人／スレッド／続けて失敗した数／休み／(読んだ時刻, 資産 → 値段の元の番地)
        self.tried, self.trying, self.pool, self.re_fails, self.re_off, self.src = {}, set(), None, 0, 0.0, (0.0, {})
        self.fails, self.fail_at, self.off, self.last_try = 0, 0.0, 0.0, {}
        self.gas_avg = GAS_GUESS             # 最近の試算 1 本が使ったガス（均した値）
        self.s = ch.s.setdefault("batch", {})
        self.book = None                     # 売り場の帳面（book.Shelf。bot.py の load_batch が、契約が売り場を増やした版のときだけ作る）
        self.nep = "0x" + api.E_NOT_ENOUGH.hex()
        self.t_ask = []

    # ---- 聞く ----
    def call_of(self, user, debt, j, least=ASK_ALL):
        a = self.api
        return {"from": a.OWNER, "to": self.ch.contract, "data": "0x" + a.liq_data(j[0], debt, user, j[2], j[4], least).hex(),
                "gas": hex(gas_max(j[3]))}

    def ask(self, jobs, over=None, slow=False):
        """over：割れる前の試算で差し替える状態。jobs：[(借り手, 借入, 組)]。組＝(担保, 名前, 量, 道の名前, 経路) → 同じ並びの [(利益 か None, ガス)]。聞けなかった所は None。"""
        pre = list(self.ch.sent_calls.values())      # 結果を待っている自分の清算を先に並べる：それが売った後の値段で試す（もう入っていれば取り消しになるだけ）
        parts, room = [], 0
        for j in jobs:                               # ガスの合計が GAS_ALL を超えない本数ずつ
            g = self.gas_of(j[0], j[2])
            if not parts or len(parts[-1]) >= CALLS or (room < g and len(parts[-1]) >= CALLS_MIN):
                parts.append([])
                room = GAS_ALL - len(pre) * 1_500_000
            parts[-1].append(self.call_of(*j))
            room -= g
        more = [self.api.submit(self._ask, pre, p, over, slow) for p in parts[1:]]
        rows = []
        for i, part in enumerate(parts):
            try:
                rows += self._ask(pre, part, over, slow) if i == 0 else more[i - 1].result()
                if over is None and not slow:
                    self.fails = 0
            except Exception as e:  # noqa: BLE001
                if over is not None:             # 割れる前の試算の失敗は、本番の試算を止める数に入れない
                    raise
                self.failed(e, slow)
                rows += [None] * len(part)
        return rows

    def gas_of(self, user, j):
        """この組が使うガスの見込み（前に試していればその値）。"""
        return (self.prev.get(user, (0, "", {}))[2].get(j) or (0, 0))[1] or self.gas_avg

    def failed(self, e, slow=False):
        """聞けなかった。slow：急がない列（本番の列とは枠が別）の失敗は、本番の試算を止める数に入れない。"""
        if slow:
            self.s["slow_failed"], self.s["slow_error"] = self.s.get("slow_failed", 0) + 1, f"{type(e).__name__}: {e}"[:200]
            return
        now = time.time()
        if now - self.fail_at > FAIL_GAP:
            self.fails, self.fail_at = self.fails + 1, now
        self.s["failed"] = self.s.get("failed", 0) + 1
        self.s["last_error"] = f"{type(e).__name__}: {e}"[:200]
        if self.fails >= OFF_AFTER:
            self.fails, self.off = 0, time.time() + OFF_SEC
            self.s["turned_off"] = self.s.get("turned_off", 0) + 1

    def apart(self, fn, *args):
        """自分だけのスレッドで動かす。共有の POOL の中から POOL に頼んで待つと、同時に半分に割られたとき、全員が空きを待って止まる。"""
        tag, one = getattr(self.api.TAG, "v", "latest"), ThreadPoolExecutor(1)

        def job():
            self.api.TAG.v = tag
            return fn(*args)
        try:
            return one.submit(job)
        finally:
            one.shutdown(wait=False)

    def urgent(self, users, usd=0.0):
        """急ぐ試算か。急がない分（この時刻からでは次のブロックに間に合わない小口・前に試して取れる形が無かった人の試し直し）は、急がない列（paper）で聞く。
        12-30：新しいブロックが見えた直後の読み取りが、速い口の 1 秒の枠を前のブロックの小口の試算に使われて遅い口に回り、大きい波の送信が 0.4〜0.5 秒遅れていた。"""
        a, ch = self.api, self.ch
        if usd >= a.BIG_USD or any(u not in ch.wait and ch.uad.get(u, 0.0) * MAX_GAIN >= a.BIG_USD for u in users):
            return True
        return time.time() - ch.head_at < URGENT * ch.c["block_sec"] and any(u not in ch.wait for u in users)

    def _ask(self, pre, part, over=None, slow=False):
        a, ch = self.api, self.ch
        st, change = {"calls": pre + part}, {**(a.dry_override(ch.c) if a.MODE != "send" else {}), **(over or {})}
        if change:
            st["stateOverrides"] = change
        if over is not None:
            self.calm()
        t, k = time.time(), "asked" if over is None else "rehearse_asked"
        self.s[k] = self.s.get(k, 0) + 1
        try:      # 割れる前の試算は、急ぐ試算・送信と枠を取り合わない列（bulk＝paper）で聞く
            for wait in (a.BEHIND_WAIT[0], a.BEHIND_WAIT[1], None):
                r = a.rpc(ch.n, "eth_simulateV1", [{"blockStateCalls": [st], "validation": False}, getattr(a.TAG, "v", "latest")], 4, over is not None or slow)[0]
                n = int(r.get("number") or "0x0", 16)      # 試したブロックの番号＝もとにした状態の次。見えているブロックより古い状態で試していたら聞き直す（bot.read_many と同じ理由）
                if wait is None or over is not None or not n or n > ch.head_no:
                    break
                self.s["behind"] = self.s.get("behind", 0) + 1
                time.sleep(wait)
            r = r["calls"]
        except RuntimeError as e:
            if len(part) > 3 and "gas" in str(e).lower():      # 1 回に使えるガスを超えた：半分ずつ（前の半分で「入れたことにする」本は、後ろの半分の前にも並べる）
                h, self.s["halved"] = len(part) // 2, self.s.get("halved", 0) + 1
                back = self.apart(self._ask, pre + [c for c in part[:h] if not asks(c)], part[h:], over, slow)
                return self._ask(pre, part[:h], over, slow) + back.result()
            raise
        if len(r) != len(pre) + len(part):
            raise RuntimeError(f"batch: {len(r)} answers for {len(pre) + len(part)} calls")
        if over is None:
            ch._timing(self.t_ask, (time.time() - t) * 1000, "batch_ms")
        rows = [self.row(x, over is None) for x in r[len(pre):]]
        if rows:
            self.gas_avg = int(0.7 * self.gas_avg + 0.3 * max(300_000, sum(g for _, g in rows) / len(rows)))
        return rows

    def row(self, x, count=True):
        """1 本の答え → (利益 か None, ガス)。NotEnoughProfit(利益, 最低額) だけを「通った」とみなす。"""
        d = str((x.get("error") or {}).get("data") or x.get("returnData") or "")
        gas = int(x.get("gasUsed") or "0x0", 16)
        if d[:10].lower() == self.nep and len(d) >= 138:
            return int(d[10:74], 16), gas
        if count and len(d) >= 10:
            k = self.api.REVERT_NAMES.get(d[:10].lower(), d[:10].lower())
            by = self.s.setdefault("revert_by", {})
            if k in by or len(by) < 30:
                by[k] = by.get(k, 0) + 1
        r = Row((None, gas))
        if d[:10].lower() == E_SWAP_SHORT and len(d) >= 138:
            r.loss = int(d[10:74], 16) - int(d[74:138], 16)
        return r

    # ---- 道 ----
    def routes(self, coll, debt):
        a, ch = self.api, self.ch
        rs = a.routes(coll, debt, ch.c, ch.n) + a.weth_routes(coll, debt, ch.n) + a.usdt_routes(coll, debt, ch.n) + a.usdce_routes(coll, debt, ch.n)
        p = self.follow.dodo_path(coll, debt) if getattr(ch, "dodo", False) is True else None
        out, seen = [], set()
        for f, path in rs + ([("dodo", p)] if p else []):
            if path not in seen:
                seen.add(path)
                out.append((f, path))
        return out

    def known(self, coll, debt):
        t, rs = self.good.get((coll.lower(), debt.lower()), (0.0, []))
        return rs if time.time() - t <= GOOD_SEC else []

    def learn(self, coll, debt, routes, wide):
        """通った道を良い順に覚える。時刻は、全部の道を試したときだけ進める（使い回しだけが続くと、ほかの道が良くなっても気づけない）。"""
        k = (coll.lower(), debt.lower())
        if routes:
            self.good[k] = (time.time() if wide else self.good.get(k, (time.time(),))[0], routes[:KEEP_EARLY])

    # ---- 何人もまとめて ----
    def simulate(self, user):
        """1 人だけ試す。→ (True, いちばん良い組 か None)。(False, None) は聞けなかった（bot.py が前のやり方で試す）。"""
        got = []
        self.wave([user], lambda out, waiting: got.extend(out), hurry=True)
        return got[0][1:]

    def wave(self, users, fire, over=None, pos=None, hurry=False):
        """何人分もの試算を、段をそろえて少ない回数で聞く。12-30：4 人ずつ試していた間は、12 人が同時に割れると残りが 1 ブロック遅れ、相手に取られた。
        段が終わるたびに、決まった人を fire([(借り手, 聞けたか, いちばん良い組 か None)], まだ試している人数) に渡す。hurry：いつも急ぐ列で聞く。"""
        if time.time() < self.off:
            return fire([(u, False, None) for u in users], 0)
        live, want, out = {u: self._plan(u, pos) for u in users}, {}, []

        def step(u, rows):
            try:
                want[u] = live[u].send(rows)
                return
            except StopIteration as e:
                out.append((u, True, e.value))
                if e.value and over is None:
                    self.s["found"] = self.s.get("found", 0) + 1
                    self.s["found_split"] = self.s.get("found_split", 0) + e.value["fee"].startswith("split:")
            except Exception as e:  # noqa: BLE001
                if over is not None:
                    raise
                self.failed(e)
                out.append((u, False, None))
            del live[u]
        for u in users:
            step(u, None)
        while live or out:
            done, out[:] = list(out), []
            if done:
                fire(done, len(live))
            if not live:
                break
            jobs = self.trim({u: want[u] for u in live})
            if not jobs:                         # みんな、ほかの回が同じ組の道を試し終わるのを待っている
                time.sleep(0.01)
            rows, bad, slow = {u: {} for u in live}, set(), over is None and not hurry and not self.urgent(live)
            for (u, _, j), r in zip(jobs, self.ask(jobs, over, slow) if jobs else []):
                if r is None:
                    bad.add(u)
                else:
                    rows[u][j] = r
            for u in list(live):
                if u in bad:
                    del live[u]
                    if not slow:                 # 急がない列で聞けなかった人は、次のブロックで（急ぐ列で 1 人ずつ試し直さない）
                        out.append((u, False, None))
                else:
                    step(u, rows[u])
        return None

    @staticmethod
    def trim(want):
        """1 段に聞く分を WAVE 本までにする。人ごとに見込みの高い順に並んでいるので、少ない人の余りを多い人に回しながら、後ろを切る。"""
        left, out = WAVE, {}
        for i, u in enumerate(sorted(want, key=lambda u: len(want[u][1]))):
            out[u] = want[u][1][:max(left // (len(want) - i), 1)]
            left -= len(out[u])
        return [(u, want[u][0], j) for u in want for j in out[u]]

    # ---- 割れる前 ----
    def rehearse(self, users):
        """割れそうな人を、割れたことにして先に試しておく（担保の値段の元を「少し下げた値を返すだけのコード」に差し替えた試算。送らない）。
        割れたときは、この結果の良い組だけを 1 回で確かめて送る。12-30：割れてから道と額を探すと 2〜3 往復かかり、次のブロックの締め切り（約 1.0 秒）ぎりぎりだった。"""
        now = time.time()
        if now < max(self.re_off, self.off):
            return
        if self.pool is None:
            self.pool = ThreadPoolExecutor(REHEARSE_PAR)
        for u in users:
            hf, (t, was) = self.ch.hf.get(u, 1.0), self.tried.get(u, (0.0, 0.0))
            gap = REHEARSE_OLD_SEC if abs(hf - was) < REHEARSE_MOVE else REHEARSE_SEC[0] + REHEARSE_SEC[1] * max(hf - 1, 0) if self.prev.get(u) else REHEARSE_NONE_SEC
            pos = self.ch.held(u) if u not in self.trying and now - t > gap else None
            if pos and pos[0] and pos[1]:
                self.trying.add(u)
                self.pool.submit(self._rehearse, u, hf, pos, getattr(self.api.TAG, "v", "latest"))

    def _rehearse(self, user, hf, pos, tag):
        self.api.TAG.v, at = tag, 0.0
        try:
            over = self.lower(pos, REHEARSE_HF / hf)
            if time.time() < self.off:       # 口が止まっている間は聞かない（試したことにもしない）
                raise NotNow()
            if over:
                self.wave([user], lambda out, waiting: None, over, pos)
                self.s["rehearsed"], self.re_fails = self.s.get("rehearsed", 0) + 1, 0
            at = time.time()
        except NotNow:
            self.s["rehearse_late"] = self.s.get("rehearse_late", 0) + 1
        except Exception as e:  # noqa: BLE001  先に試せなくても、割れたときに今までどおり試す。試したことにはしないで、少し休んでやり直す
            self.s["rehearse_error"], self.re_fails = f"{type(e).__name__}: {e}"[:200], self.re_fails + 1
            if self.re_fails >= OFF_AFTER:
                self.re_fails, self.re_off = 0, time.time() + 3 * OFF_SEC
        finally:
            if at:
                self.tried[user] = (at, hf)
            self.trying.discard(user)

    def calm(self):
        """割れる前の試算を聞いてよい時まで待つ。次のブロックが来るころは聞かない（中継の 1 秒あたりの枠は、本番の問い合わせと同じ）。
        割れた人を試している間も聞く：割れたまま黒字にならない人が何人もいる急落の日に、待つと 1 人も先に試せなかった（中継は本番の列を先に通す）。"""
        end = time.time() + REHEARSE_WAIT_SEC
        while time.time() < end:
            dt = (time.time() - self.ch.head_at) / self.ch.c["block_sec"]
            if dt >= 2 or REHEARSE_WHEN[0] <= dt < REHEARSE_WHEN[1]:      # 2 以上：ブロックの知らせが遅れている
                return
            time.sleep(0.03)
        raise NotNow()

    def lower(self, pos, k):
        """担保の値段が k 倍になったことにする差し替え。値段の元（Aave の oracle が聞く先）を、決まった値を返すだけのコードにする。借入と同じ資産は動かさない。"""
        a, ch = self.api, self.ch
        if time.time() - self.src[0] > SRC_SEC:
            rows = a.multicall(ch.n, [(ch.oracle, a.sel("getSourceOfAsset(address)") + a.encode(["address"], [x])) for x in ch.reserves])
            self.src = (time.time(), {x: "0x" + b[12:32].hex() for x, (ok, b) in zip(ch.reserves, rows) if ok and len(b) >= 32 and any(b[12:32])})
        debts, cols = pos
        own = {x[0].lower() for x in debts}
        return {self.src[1][c[0].lower()]: {"code": "0x7f" + int(c[3] * k).to_bytes(32, "big").hex() + "60005260206000f3"}
                for c in cols if c[4] > 0 and c[0].lower() not in own and c[0].lower() in self.src[1]}

    # ---- 1 人 ----
    def _plan(self, user, pos=None):
        """1 人分の試し方。(借入, [組…]) を出して {組: (利益, ガス)} を受け取り、最後にいちばん良い組（無ければ None）を返す。pos：割れる前の試算のときの持ち高。"""
        a, ch, early = self.api, self.ch, pos is not None
        debts, cols = pos or ch.positions(user)
        if not debts or not cols:
            return None
        d = self.debt_of(debts)
        if d is None:                        # 利益が換金できない通貨で残る借入しかない（送る所で必ず見送る）
            ch.s["skip_not_cash"] = ch.s.get("skip_not_cash", 0) + (not early)
            return None
        debt, d_bal, _, _, d_usd = d
        (ch.big.add if d_usd >= a.PARTIAL_MIN_USD else ch.big.discard)(user)
        total, stock = sum(x[4] for x in debts), ch.stock_of(debt)
        opts = []
        for c in cols[:3]:
            z = sizes(d_bal, d_usd, c[4], total, getattr(ch, "old_pool", False), stock)
            if z:
                opts.append((c[0], c[4], z, self.routes(c[0], debt)))
        if not opts:
            ch.s["skipped"] += not early
            ch.s["skip_no_coll"] = ch.s.get("skip_no_coll", 0) + (not early)
            return None
        rows, now, seen = {}, time.time(), set(ch.sent_calls)

        def passed(coll):
            """通った道を、いちばん良い利益の順に。[(道の名前, 経路)]"""
            top = {}
            for j, (p, _) in rows.items():
                if j[0] == coll and p is not None and p > top.get(j[3:], -1):
                    top[j[3:]] = p
            return sorted(top, key=lambda k: -top[k])

        def grid(c, z, routes):
            return [(c, k, n, f, p) for f, p in routes for k, n in z if (c, k, n, f, p) not in rows]

        # 続けて試す人・割れる前に試しておいた人：前の結果の良い組と、その額の前後・分けて売る組だけを 1 回で聞く。1 本も通らなければ、下の全部の段で試す
        t_full, d0, old = self.prev.get(user, (0.0, "", {}))
        old = {j: x for j, x in old.items() if any(j[0] == c for c, *_ in opts)}
        was = self.top(old, AGAIN_TOP)
        if was and d0 == debt and now - t_full < (REHEARSE_FULL_SEC if early else AGAIN_SEC):
            c = was[0][0]
            z = next(z for x, _, z, _ in opts if x == c)
            more = [x for x in self.finer(opts, old, was[0], d_bal, d_usd, total, stock) if x not in old]
            rows.update((yield debt, list(dict.fromkeys(was + more + grid(c, z, self.known(c, debt)[:2])))))
            if any(p for p, _ in rows.values()):
                if not early:
                    self.s["again"] = self.s.get("again", 0) + 1
                self.prev[user] = (t_full, debt, {**old, **rows})
                return (yield from self.settle(user, debt, d, rows, seen))
            if early:                        # 売り場が動いた：次は全部の段でやり直す
                self.prev[user] = (0.0, debt, {**old, **rows})
                return None
        # 1 段目：道が分かっていない組は、いちばん小さい額で全部の道を試す（同じ組を試している人がいれば、その結果を待って使う）
        key = lambda c: (c.lower(), debt.lower())  # noqa: E731
        while not early and any(now - self.probing.get(key(c), 0.0) < 0.6 for c, *_ in opts if not self.known(c, debt)) and time.time() - now < 0.6:
            yield debt, []
        wide = {c for c, *_ in opts if not self.known(c, debt)}
        try:
            if not early:
                self.probing.update({key(c): time.time() for c in wide})
            jobs = []
            for c, _, z, rs in opts:
                if c in wide:
                    jobs += grid(c, z[:1], rs)
                    continue
                k, z = KEEP_EARLY if early else KEEP + 1, self.shallow(c, debt, z, d_usd / d_bal)
                jobs += grid(c, z, self.known(c, debt)[:k])
                if getattr(self.ch, "split", False) is True:
                    jobs += grid(c, [x for x in z if x[0] == "part" and x[1] * d_usd / d_bal <= SOME * 1.01], self.known(c, debt)[k:])
            rows.update((yield debt, jobs))
            for c in wide:
                self.learn(c, debt, passed(c), True)
        finally:
            for c in wide if not early else ():
                self.probing.pop(key(c), None)
        # 使い回した道が 1 本も通らなければ、全部の道で試し直す（確かめたばかりの道なら、売り場の値段が追いついていないだけなので次のブロックに任せる）
        again = [(c, z, rs) for c, _, z, rs in opts if c not in wide and not passed(c)
                 and now - self.good.get(key(c), (0.0,))[0] > GOOD_MIN_SEC]
        wide |= {c for c, _, _ in again}
        # 2 段目：通った道の上位だけ、残りの額
        second = [x for c, z, rs in again for x in grid(c, z[:1], rs)]
        for c, _, z, _ in opts:
            if c in wide:
                ok, keep = passed(c), KEEP_EARLY if early else KEEP
                z = self.shallow(c, debt, z, d_usd / d_bal)
                second += grid(c, z[1:], ok[:keep] + [x for x in ok[keep:] if x[0] == "dodo"])
                if getattr(self.ch, "split", False) is True:      # 分けて売る先になる道は、売値の線が引けるだけの額を試す
                    second += grid(c, [x for x in z[1:] if x[0] == "part" and x[1] * d_usd / d_bal <= SOME * 1.01], [x for x in ok[keep:keep + KEEP_SOME] if x[0] != "dodo"])
        if second:
            rows.update((yield debt, second))
        for c, *_ in opts:
            self.learn(c, debt, passed(c), c in wide)
        done = [(p, j) for j, (p, _) in rows.items() if p]
        if not done:
            return None
        self.deepen(debt, rows, d_usd / d_bal)
        # 3 段目：額の前後と、分けて売る組
        if max(done)[0] * d_usd / d_bal >= FINER_MIN_USD:
            if not early and HURRY[0] < time.time() - ch.head_at < HURRY[1]:
                self.s["hurried"] = self.s.get("hurried", 0) + 1
            else:
                rows.update((yield debt, self.finer(opts, rows, max(done)[1], d_bal, d_usd, total, stock)))
        self.prev[user] = (now, debt, rows)
        return (yield from self.settle(user, debt, d, rows, seen))

    def settle(self, user, debt, d, rows, seen):
        """いちばん良い組を選ぶ。試している間に自分の別の清算を出していれば、それが売った後の値段で、上位の組だけをもう一度試す。"""
        if set(self.ch.sent_calls) - seen:
            self.s["again_after_send"] = self.s.get("again_after_send", 0) + 1
            rows = yield debt, self.top(rows, 2 * CHAIN_TRY)
            if not any(p for p, _ in rows.values()):
                return None
        return self.pick(rows, d)

    def top(self, rows, n):
        """利益の大きい順に n 組。先に売り場の違う組を 1 つずつ、3 分の 1 は上位の売り場の 2 つ目の額（売り場が使われていたときの逃げ道を残す）。"""
        by = {}
        for j in sorted((j for j, (p, _) in rows.items() if p), key=lambda j: -rows[j][0]):
            by.setdefault(frozenset(self.pools_of(j[4])), []).append(j)
        one, two = [v[0] for v in by.values()], [v[1] for v in by.values() if len(v) > 1]
        out = one[:n - min(len(two), n // 3)]
        return out + two[:n - len(out)]

    def pools_of(self, path):
        if path[:4] == b"step":              # 帳面で決めた手順：先に送る人が売った後の値段で決めてあるので、重なりは見ない
            return set()
        return set().union(*(self.follow.pools(p) for p in self.legs.get(path, [path])))

    def ready(self, user):
        """前の試算（割れる前の分を含む）がまだ使える人 → (見込みの USD, 借り手, 借入の行, [試す組…], 前の試算の結果)。無ければ None。"""
        t, debt, old = self.prev.get(user, (0.0, "", {}))
        js = self.top(old, CHAIN_TRY) if time.time() - t < READY_SEC else []
        pos = self.ch.held(user, False) if js else None      # 額は前の試算のまま確かめるので、量が少し変わっていてもよい
        d = self.debt_of(pos[0]) if pos else None
        return (old[js[0]][0] * d[4] / d[1], user, d, js, old) if d and d[0] == debt and d[1] > 0 else None

    def debt_of(self, debts):
        """返す借入：換金できる通貨の中でいちばん大きいもの。"""
        cash = self.api.CASH_TOKENS.get(self.ch.n.split("@")[0], set())
        return next((x for x in debts if x[0].lower() in cash and x[4] > 0), None)

    def chain(self, rows):
        """ready の人たちを、見込みの大きい順に「続けて入れた」として 1 往復で確かめる。→ (送る [(借り手, 組)], もう一度確かめる人, 取れる形が無かった人, 聞けなかった人)。
        12-30：同じ売り場で続けて売ると後の人の利益は減る。1 人ずつ試して送ると 1 人 0.15 秒ずつ遅れ、別々に試すと重なった分（9 本のうち 5 本）が取り消しになった。"""
        rows, used, plan, calls, jobs = sorted(rows, key=lambda x: -x[0]), set(), [], [], []
        for _, u, d, js, old in rows:
            j = next((j for j in js if not used & self.pools_of(j[4]) and old[j][0] >= APART * old[js[0]][0]), js[0])
            used |= self.pools_of(j[4])
            plan.append(j)
            calls.append(self.call_of(u, d[0], j, 0))
        sent, gas = list(self.ch.sent_calls.values()), [x[4][j][1] or self.gas_avg for x, j in zip(rows, plan)]
        slow = not self.urgent([x[1] for x in rows], rows[0][0])
        i = 0
        while i < len(rows):                 # CHAIN_USERS 人まで。ガスの合計が GAS_ALL を超えるなら人数を減らす
            k, room = i, GAS_ALL - 1_500_000 * len(sent) - sum(gas[:i])
            while k < len(rows) and k - i < CHAIN_USERS:
                need = gas[k] + sum(rows[k][4][j][1] or self.gas_avg for j in rows[k][3])
                if k > i and need > room:
                    break
                room, k = room - need, k + 1
            part = [c for (_, u, d, js, _), p in zip(rows[i:k], calls[i:]) for c in [self.call_of(u, d[0], j) for j in js] + [p]]
            jobs.append((i, k, self.api.submit(self._ask, sent + calls[:i], part, None, slow)))
            i = k
        good, again, none, unheard, taken = [], [], [], [], set()
        for i, k, job in jobs:
            try:
                got = iter(job.result())
                self.fails = self.fails if slow else 0
            except Exception as e:  # noqa: BLE001  聞けなかった：道と額を探す段で試す
                self.failed(e, slow)
                unheard += [x[1] for x in rows[i:k]]
                continue
            for (_, u, d, js, old), mine in zip(rows[i:k], plan[i:]):
                now = {j: x for j, x in zip(js, got)}
                next(got)
                seen = {j[3:] for j in js}
                self.prev[u] = (self.prev.get(u, (time.time(),))[0], d[0], {**{j: x for j, x in old.items() if j[3:] not in seen}, **now})      # 聞いた道の、聞いていない額は古いので捨てる
                ok = {j: x for j, x in now.items() if x[0]}
                free = {j: x for j, x in ok.items() if not taken & self.pools_of(j[4])}      # 先に送る人が、確かめに入っていない売り場を使うなら、そこは避ける
                if not ok:
                    none.append(u)
                elif not free or max(x[0] for x in free.values()) < APART * max(x[0] for x in ok.values()):
                    again.append(u)
                else:
                    b = self.pick(free, d)
                    good.append((u, b))
                    if not ok.get(mine) or (b["collateral"], b["amount"], b["path"]) != (mine[0], mine[2], mine[4].hex()):
                        taken |= self.pools_of(bytes.fromhex(b["path"]))
        self.s["chain"] = self.s.get("chain", 0) + 1
        return good, again, none, unheard

    def finer(self, opts, rows, best, d_bal, d_usd, total, stock):
        """いちばん良い額の前後と、別々の売り場に分けて売る組。"""
        out, unit = [], d_usd / d_bal
        c_usd = {c: u for c, u, _, _ in opts}
        lim = d_bal if stock is None else stock * 99 // 100

        def okay(c, n):
            whole = min(d_usd, c_usd[c]) < WHOLE_USD
            return 0 < n <= lim and fits(n * unit, d_usd, c_usd[c], d_usd if whole else min(d_usd, total / 2))
        for x in REFINE:
            n = int(best[2] * x)
            if okay(best[0], n):
                out.append((best[0], "part", n, *best[3:]))
        if getattr(self.ch, "split", False) is not True:
            return out
        top, names = rows[best][0], {}
        for c, _, z, _ in opts:
            whole = min(d_usd, c_usd[c]) < WHOLE_USD
            # 一部だけ返す額の上限（借入も担保も 1,000 ドル以上残す）と、全部・半分・担保の分だけ返す額（名前つき。実際に返る額で分け方を決める）
            most = min(lim, *(int(x / unit) for x in ((d_usd if whole else min(d_usd, total / 2)), d_usd - DUST_USD, (c_usd[c] - DUST_USD) / BONUS)))
            tops = [(k, n, min(n, d_bal, int(c_usd[c] / 1.06 / unit))) for k, n in z if k != "part"]
            legs, most_all = self.legs_of(c, rows), max([most] + [x[2] for x in tops])
            if len(legs) < 2 or most_all <= 0:
                continue
            x = allot(legs, most_all)
            n0 = sum(x.values())
            if sum(sold(legs[k], n) - n * LOAN for k, n in x.items()) - top <= SPLIT_GAIN / unit:
                continue
            for k, n, real in [("part", int(n0 * s), n0 * s) for s in SPLIT_SCALE] + [t for t in tops if 0.5 * n0 <= t[2] <= 2.0 * n0]:
                if k == "part" and not okay(c, n):
                    continue
                y = {r: v for r, v in allot(legs, most_all, real).items() if v > 0}
                if len(y) < 2 or sum(y.values()) < real * 0.98 or self.gas_sum(c, rows, y) > GAS_PLAN:      # 線の先まで売らないと届かない額・ガスが多すぎる額は試さない
                    continue
                y = sorted(y.items(), key=lambda r: r[1])      # 最後の道が端数を受け持つので、いちばん多く売る道を最後に
                names[(c, k, n)] = ("split:" + "+".join(r[0] for r, _ in y), [r[1] for r, _ in y], [int(v) for _, v in y])
            for (name, path), n in x.items():      # 分けた 1 本ずつの額も試しておく（次のブロックで、線がその近くで正確になる）
                if n > 0 and okay(c, int(n)) and all(abs(n / j[2] - 1) > 0.15 for j in rows if j[0] == c and j[4] == path):
                    out.append((c, "part", int(n), name, path))
        for (c, k, n), (name, paths, ks) in names.items():
            path = self.follow.split_path(paths, ks)
            if len(self.legs) > 5000:
                self.legs.clear()
            self.legs[path] = paths
            out.append((c, k, n, name, path))
        return out

    def legs_of(self, c, rows):
        """この担保を分けて売る道（4 本まで）→ {(道の名前, 経路): 売値の線}。同じ売り場を使わない道の組のうち、利益の見込みの合計がいちばん大きいもの。
        見込みは、試した額の範囲の中で比べる（線を伸ばした先の見込みで比べると、少ししか試していない道が良く見える）。"""
        pts, bad = {}, {}
        for j, r in rows.items():
            if j[0] == c and j[1] in ("part", "half") and not j[3].startswith(MIXED):
                p = r[0] if r[0] is not None else getattr(r, "loss", None)
                if p is not None:
                    pts.setdefault(j[3:], []).append((j[2], p + j[2] * LOAN))
                else:
                    bad[j[3:]] = min(j[2], bad.get(j[3:], j[2]))
        lines = {k: ln for k, v in pts.items() if (ln := line(v, bad.get(k)))}
        far = {k: max(n for n, _ in v) for k, v in pts.items()}
        worth = {k: sold(lines[k], n) - n * LOAN for k, x in (allot(lines, math.inf) if lines else {}).items() for n in [min(x, far[k])]}
        least = LEG_SHARE * max(worth.values(), default=0.0)
        ks = sorted((k for k in worth if worth[k] > least), key=lambda k: -worth[k])[:LEGS_LOOK]
        at = {k: {x for x in self.follow.pools(k[1]) if not self.thick(x)} for k in ks}
        best = (0.0, ())
        todo = [(0.0, (), set(), 0)]         # (見込みの合計, 選んだ道, 使った売り場, 次に見る道)
        while todo:
            v, got, used, i = todo.pop()
            if v > best[0]:
                best = (v, got)
            if len(got) < LEGS:
                todo += [(v + worth[ks[n]], (*got, ks[n]), used | at[ks[n]], n + 1) for n in range(i, len(ks)) if not at[ks[n]] & used]
        return {k: lines[k] for k in best[1]}

    def gas_sum(self, c, rows, y):
        """分けて売る組 {道: 額} が使うガスの見込み：1 本ずつ試したときのガスから、清算そのものの分を引いて足す。"""
        out = GAS_BASE
        for k, n in y.items():
            g = sorted((j[2], r[1]) for j, r in rows.items() if j[0] == c and j[3:] == k and r[0] is not None)
            up = next(((m, x) for m, x in g if m >= n), None)      # その額より大きい所で通っていれば、そのガス（多めの見込み）。無ければ、額に比例して伸ばす
            out += max(0, (up[1] if up else GAS_BASE + (g[-1][1] - GAS_BASE) * n / g[-1][0] if g else GAS_GUESS) - GAS_BASE)
        return out

    def deepen(self, debt, rows, unit):
        """同じ担保と借入で、1 本の道で通った、いちばん大きい額（USD）を覚える。その道でもっと大きい額が落ちたときだけ（借入が小さいだけの人の額を、売り場の深さと取り違えない）。"""
        now, big = time.time(), {}
        for j, (p, _) in rows.items():
            if p and j[1] in ("part", "half") and not j[3].startswith(MIXED) and j[2] > big.get(j[0], (0,))[0]:
                big[j[0]] = (j[2], j[3:])
        for c, (n, way) in big.items():
            k = (c.lower(), debt.lower())
            t, was = self.deep.get(k, (0.0, 0.0))
            if any(not p and j[0] == c and j[3:] == way and j[2] > n for j, (p, _) in rows.items()):
                self.deep[k] = (now, max(n * unit, was if now - t < DEEP_SEC else 0.0))
            elif n * unit > was:             # もっと深いかもしれない：覚えた深さは忘れる
                self.deep.pop(k, None)

    def shallow(self, c, debt, z, unit):
        """聞いても必ず落ちる、大きすぎる額を外す（通った一番大きい額の DEEP 倍まで。分からなければ全部）。"""
        t, usd = self.deep.get((c.lower(), debt.lower()), (0.0, 0.0))
        return z if time.time() - t > DEEP_SEC or usd <= 0 else [x for x in z if x[0] == "coll" or x[1] * unit <= max(usd, 1000.0) * DEEP] or z[:1]

    def thick(self, pool):
        """ドルどうしの、手数料 0.01% の売り場か（とても厚いので、2 本の道が同じ所を通っても値段はほとんど動かない）。"""
        return isinstance(pool, tuple) and pool[1] == b"\x00\x00\x64" and all("0x" + t.hex() in self.api.STABLES for t in pool[0])

    def pick(self, rows, d):
        """ガス代の見込みを引いて、いちばん残る組。"""
        debt, _, d_dec, d_px, _ = d
        usd = lambda p: p * d_px / 10 ** d_dec / 1e8  # noqa: E731
        gas_usd = self.ch.gas_price_usd()
        ok = [(usd(p) - gas * gas_usd, j, p, gas) for j, (p, gas) in rows.items() if p]
        _, j, p, gas = max(ok, key=lambda x: x[0])
        return {"collateral": j[0], "debt": debt, "amount": j[2], "fee": j[3], "path": j[4].hex(), "profit": p, "profit_usd": round(usd(p), 6),
                "debt_price": d_px, "debt_dec": d_dec, "size": j[1], "gas_used": gas, "gas_max": gas_max(j[3])}
