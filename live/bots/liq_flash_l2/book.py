"""売り場の帳面（liq_flash_l2 の一部、12-30）。notes/2026-12-30-0800-polygon-crash-day.md

担保をどの売り場でいくら売るかを、手元の計算で決める。前は道 × 額を 1 本ずつ試算に聞いていたので、使える売り場は 4 本まで・Uniswap v3 と DODO だけで、
何人分も決めるのに 2〜3 往復かかった。まねた相手＝12-03〜05 に清算を取った勝者（385 件）：Balancer・QuickSwap・Sushi・Uniswap v4 でも売っている。同じ売り場まで使うと、
過去の本物 116 件（1 つ前のブロックの状態）で取れる額の合計が 27,229 → 約 6 万ドルになった。

- 静かなうちに、売り場ごとの「値段の段」（どの値段にいくら置いてあるか）を読んでおく。
- ブロックごとに、今の値段と厚さだけを 1 回で読む（借り手の HF と同じ 1 回に入れる）。
- 担保を少しずつ、そのとき一番高く売れる道に割り当てていく。最後の 1 単位の受け取りが、返す額に届かなくなったら止める。
ここは計算だけ。送る前には必ず、本当の状態で同じ取引を試して確かめる（batch.py・bot.py の守りは変わらない）。
"""
import bisect
import json
import math
import threading
import time
from pathlib import Path

from Crypto.Hash import keccak as _keccak
from eth_abi import decode, encode

V3, V2, DODO, BAL, V4 = range(5)      # 契約（FlashLiquidatorWide）の Step.kind と同じ
MIN_GAIN, MIN_GAIN_USD = 0.002, 0.03      # 使って増える利益が、全体のこの割合かこの額（USD）に届かない売り場は使わない（1 か所 約 25 万ガス＝急落の日で 約 0.01 ドル）
BULK = 0.003                          # 外す順は「増える利益 ＋ 売る額のこの割合」を、そこで使うガスで割った値の小さい方から。増える利益だけで決めると、量を受け持つ所まで外してしまう
# 使うガスの見込み：清算そのもの・売り場の種類ごと・値段の段を 1 つまたぐごと。12-30 に、過去の本物 13 件 × 売り場の数 3〜20 の 48 通りの試算（1.4〜6.8 百万）に合わせた（ずれは中央 1.8%・最大 8.8%）
GAS_LIQ, GAS_TICK, GAS_KIND, GAS_ALG = 1_050_000, 29_000, {0: 145_000, 1: 101_000, 2: 154_000, 3: 177_000, 4: 60_000}, 457_000
MAX_GAS, MAX_STEPS = 8_500_000, 24    # 1 回の清算で使ってよいガスの見込み（枠は使う数の 1.3 倍＝約 1,150 万まで。batch.py の GAS_STEP）・契約が受け付ける手の数
FIRST_USD, GROW, GROW_ROUGH, MAX_PIECES = 60.0, 0.05, 0.12, 400      # 割り当ての 1 回分：最初は FIRST_USD、そのあとは割り当て済みの GROW 倍（使う売り場を絞る間は粗く）
LOAN = 1.0005                         # フラッシュローンの手数料込みで返す額（batch.py と同じ）


class Curve:
    """1 つの売り場の、片方向の売値。段 [(ここまでの売る量, ここまでの受け取り, A, B)]：段の中の受け取りは n/(A+B·n)（x·y=k の形。Uniswap v3 も段の中は同じ）。"""
    __slots__ = ("at", "got", "seg", "end", "x", "y")

    def __init__(self, segs, end):
        self.at, self.got, self.seg, self.end, self.x, self.y = [s[0] for s in segs], [s[1] for s in segs], [(s[2], s[3]) for s in segs], end, 0.0, 0.0

    def out(self, n):
        """合計 n を売ったときの受け取り。段が尽きた先は、増えない。"""
        n = min(n, self.end)
        if n <= 0:
            return 0.0
        i = bisect.bisect_right(self.at, n) - 1
        m = n - self.at[i]
        a, b = self.seg[i]
        return self.got[i] + m / (a + b * m)

    def more(self, dn):
        """いまの所から、あと dn 売ったときの受け取り。"""
        return self.out(self.x + dn) - self.y

    def add(self, dn):
        self.x += dn
        self.y = self.out(self.x)

    def crossed(self, dn):
        """いまの所から dn 売る間にまたぐ段の数（1 つごとにガスがかかる）。"""
        return bisect.bisect_right(self.at, self.x + dn) - bisect.bisect_right(self.at, self.x)

    def save(self):
        return self.x, self.y

    def load(self, x):
        self.x, self.y = x


class Weighted:
    """Balancer の重みつきの売り場の、片方向。1 つの売り場に 3 つの通貨があり、どの向きで使っても同じ残高が動くので、残高（bal：通貨 → 量）は向きどうしで共有する。"""
    __slots__ = ("bal", "a", "b", "r", "keep", "most")

    def __init__(self, bal, a, b, w, fee):
        self.bal, self.a, self.b, self.r, self.keep, self.most = bal, a, b, w[a] / w[b], 1 - fee / 1e6, bal[a] * 1.29      # 1 回に売れるのは残高の 3 割まで

    def more(self, dn):
        x, y = self.bal[self.a], self.bal[self.b]
        return y * (1 - (x / (x + min(dn, max(0.0, self.most - x)) * self.keep)) ** self.r)

    def add(self, dn):
        g = self.more(dn)
        self.bal[self.a] += dn
        self.bal[self.b] -= g

    def crossed(self, dn):
        return 0

    def save(self):
        return self.bal[self.a], self.bal[self.b]

    def load(self, x):
        self.bal[self.a], self.bal[self.b] = x


def v3_curve(sq, liq, marks, fee, zero, reach=0.12):
    """Uniswap v3 の形。sq：√値段（token1/token0、生の量）、liq：今の厚さ、marks：[(段の√値段, 増える厚さ)] 小さい順、fee：手数料（1e-6 単位）、zero：token0 を売るか。
    reach：値段がこの割合まで動く所で打ち切る（清算の上乗せより大きく下がる所までは売らない）。"""
    f, segs, n, got = 1 - fee / 1e6, [], 0.0, 0.0
    lim = sq * (math.sqrt(1 - reach) if zero else 1 / math.sqrt(1 - reach))
    i = bisect.bisect_right(marks, (sq, math.inf))
    near = marks[i - 1::-1] if zero and i else [] if zero else marks[i:]
    for to, d in near:
        if to <= lim if zero else to >= lim:
            break
        if liq > 0 and to != sq:
            segs, n, got = _seg(segs, n, got, sq, to, liq, f, zero)
        sq = to
        liq += -d if zero else d
    if liq > 0:
        segs, n, got = _seg(segs, n, got, sq, lim, liq, f, zero)
    return Curve(segs, n) if segs else None


def _seg(segs, n, got, sq, to, liq, f, zero):
    if zero:
        m, g, a, b = liq * (1 / to - 1 / sq) / f, liq * (sq - to), 1 / (f * sq * sq), 1 / (liq * sq)
    else:
        m, g, a, b = liq * (to - sq) / f, liq * (1 / sq - 1 / to), sq * sq / f, sq / liq
    segs.append((n, got, a, b))
    return segs, n + m, got + g


def v2_curve(r_in, r_out, fee):
    """x·y=k の売り場（手数料 fee は 1 万分率）。"""
    f = 1 - fee / 1e4
    return Curve([(0.0, 0.0, r_in / (f * r_out), 1 / r_out)], r_in * 3) if r_in > 0 and r_out > 0 else None


def points_curve(pts):
    """[(売る量, 受け取り)] から。DODO（式が違うもの）は、いくつかの量の受け取りを段でつなぐ。"""
    segs, n0, g0 = [], 0.0, 0.0
    for n, g in pts:
        if g <= g0 or n <= n0:
            break
        # 段の始めの値段は、前の段の終わりの値段（無ければ最初の点の平均）に近い形にせず、両端を通る直線にする：受け取りは少なめに出る
        segs.append((n0, g0, (n - n0) / (g - g0), 0.0))
        n0, g0 = n, g
    return Curve(segs, n0) if segs else None


class Net:
    """売り場の集まり。edges：[(売る通貨, 受け取る通貨, Curve, 印)]。px：通貨 → 1 単位（生の量）の USD。rank：通貨の順番（小さい方から大きい方へだけ売る。最後が借入の通貨）。
    cost：印 → その売り場を 1 回使うガス（段をまたぐ分は別）。"""

    def __init__(self, edges, px, rank, cost=lambda tag: GAS_KIND[0]):
        self.edges = [(a, b, c, tag) for a, b, c, tag in edges if c is not None and a in rank and b in rank and rank[a] < rank[b]]
        self.px, self.rank = px, rank
        by = {}
        for i, (a, b, _, _) in enumerate(self.edges):
            by.setdefault(a, []).append((i, rank[b]))
        self.order = sorted(((rank[t], es) for t, es in by.items()), reverse=True)      # [(通貨の番号, [(edge, 受け取る通貨の番号)])] 借入の通貨に近い方から
        self.unit, self.cost = [px[e[0]] for e in self.edges], [cost(e[3]) for e in self.edges]

    def fill(self, coll, debt, most, least_rate, off=(), grow=GROW):
        """担保 coll を most まで、1 単位の受け取り（debt）が least_rate を上回る間だけ売る。売り場は元に戻す。
        → {edge の番号: (売った量, 受け取り)}, 売った担保, 受け取った debt, 終わったときの通貨ごとの値打ち（debt で。番号は rank）"""
        edges, unit, order, rank = self.edges, self.unit, self.order, self.rank
        cs = [e[2] for e in edges]
        was = [c.save() for c in cs]
        used, total, got, usd, p0 = {}, 0.0, 0.0, FIRST_USD, self.px[coll]
        size = max(rank.values()) + 1
        best, via, end = [0.0] * size, [-1] * size, rank[debt]
        best[end], start = 1.0, rank[coll]
        rate = [0.0 if i in off else c.more(usd / p) * p / usd for i, (c, p) in enumerate(zip(cs, unit))]      # edge → いまの 1 単位の受け取り（1 回分の大きさで）
        full = False
        for _ in range(MAX_PIECES):
            for t, es in order:
                top, w = 0.0, -1
                for i, z in es:
                    r = rate[i] * best[z]
                    if r > top:
                        top, w = r, i
                best[t], via[t] = top, w
            if best[start] <= least_rate:
                break
            dn = usd / p0
            if total + dn >= most:
                dn, full = most - total, True
            t, n = start, dn
            while t != end:
                i = via[t]
                c, p = cs[i], unit[i]
                g = c.more(n)
                c.add(n)
                u = used.get(i)
                used[i] = (u[0] + n, u[1] + g) if u else (n, g)
                rate[i] = c.more(usd / p) * p / usd
                t, n = rank[edges[i][1]], g
            total, got = total + dn, got + n
            if full:
                break
            new = grow * total * p0
            if new > usd * 1.3:              # 1 回分を大きくしたら、全部の売り場を測り直す
                usd = new
                rate = [r and c.more(usd / p) * p / usd for r, c, p in zip(rate, cs, unit)]
        for c, x in zip(cs, was):
            c.load(x)
        return used, total, got, best

    def gas(self, used):
        """この割り当てで売り場が使うガスの見込み {edge: ガス}（清算そのものの分は入らない）。"""
        return {i: self.cost[i] + GAS_TICK * self.edges[i][2].crossed(n) for i, (n, _) in used.items()}

    def plan(self, coll, debt, most, least_rate, room=MAX_GAS, off=()):
        """fill のうち、使っても利益がほとんど増えない売り場と、ガスの枠 room に収まらない分を外してやり直す。→ ({edge の番号: (売る量, 受け取り)}, 売る担保, 受け取る debt, ガスの見込み) か None。
        増える利益：その売り場で受け取った分の値打ちから、同じ量をほかの売り場で（最後の 1 単位の値段で）売ったときの値打ちを引いたもの。
        売る量の少ない順に外すと、少ししか売れないが値段の良い所を外し、量は多いが値段は変わらない所を残していた。"""
        off, rank, usd = set(off), self.rank, self.px[debt]
        for _ in range(16):
            used, total, got, w = self.fill(coll, debt, most, least_rate, off, GROW_ROUGH)
            if not used:
                return None
            gain = {i: (g * w[rank[self.edges[i][1]]] - n * w[rank[self.edges[i][0]]]) * usd for i, (n, g) in used.items()}
            gas, least = self.gas(used), max(MIN_GAIN_USD, MIN_GAIN * sum(gain.values()))
            over = GAS_LIQ + sum(gas.values()) - room
            cut = over if over < 500_000 else over * 2 // 3      # 1 度に全部は外さない（外した分がほかへ流れて、また小さい所を使い始めるので）
            legs, small, freed = {}, set(), 0
            for i in used:
                legs[self.edges[i][0]] = legs.get(self.edges[i][0], 0) + 1
            for i in sorted(used, key=lambda i: (gain[i] + BULK * used[i][0] * self.unit[i]) / gas[i]):
                a = self.edges[i][0]
                if (gain[i] < least or freed < cut or len(used) - len(small) > MAX_STEPS) and legs[a] > 1:      # その通貨の最後の 1 か所は外さない（そこへ来る道が全部使えなくなる）
                    small.add(i)
                    legs[a], freed = legs[a] - 1, freed + gas[i]
            if not small:
                break
            off |= small
        off |= {i for i in range(len(self.edges)) if i not in used}      # 細かく割り当て直す間に、使っていない売り場が増えないように
        used, total, got, _ = self.fill(coll, debt, most, least_rate, off)
        return (used, total, got, GAS_LIQ + sum(self.gas(used).values())) if used else None

    def apply(self, used):
        """この割り当てで売ったことにする（次の人の計算が、その後の値段になる）。→ {(売り場の番号, 売る通貨): 量}（結果が分かるまで覚えておく分）"""
        for i, (n, _) in used.items():
            self.edges[i][2].add(n)
        return {(self.edges[i][3], self.edges[i][0], self.edges[i][1]): n for i, (n, _) in used.items()}

    def steps(self, used):
        """{edge: (売る量, 受け取り)} → 契約の手順。通貨の順に、その通貨の残りの何割を売るか。最後の 1 か所は残り全部。"""
        out = []
        for t in sorted({self.edges[i][0] for i in used}, key=lambda t: self.rank[t]):
            legs = sorted((i for i in used if self.edges[i][0] == t), key=lambda i: used[i][0])
            left = sum(used[i][0] for i in legs)
            for i in legs[:-1]:
                bps = max(1, min(9999, round(used[i][0] / left * 10_000)))
                out.append((i, bps))
                left -= used[i][0]
            out.append((legs[-1], 10_000))
        return out


# ---- 売り場の状態を読む ----

VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"
MANAGER = "0x67366782805870060151383f4bbff9dab53e5cd6"      # Uniswap v4（Polygon）
Q96 = 2 ** 96
LOOK = 0.12                    # 値段の段は、いまの値段からこの割合の範囲を読む（60 秒ごとに読み直すので、その間の値動きと、1 回で売れる深さが入ればよい）
WORDS = 5                      # 1 か所で読む段の目次の数の上限（1 つ＝256 段）
DODO_PTS = (0.02, 0.06, 0.15, 0.3, 0.5)      # DODO は、売り場にある受け取り側の量に対するこの割合の所を聞く


def keccak(b):
    k = _keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return keccak(sig.encode())[:4]


S_SLOT0, S_GLOBAL, S_LIQ, S_RES = sel("slot0()"), sel("globalState()"), sel("liquidity()"), sel("getReserves()")
S_BMP, S_TTAB, S_TICKS = sel("tickBitmap(int16)"), sel("tickTable(int16)"), sel("ticks(int24)")
S_TOKENS, S_EXT = sel("getPoolTokens(bytes32)"), sel("extsload(bytes32)")
S_SELLB, S_SELLQ = sel("querySellBase(address,uint256)"), sel("querySellQuote(address,uint256)")


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def signed(x, bits):
    x &= (1 << bits) - 1
    return x - (1 << bits) if x >> (bits - 1) else x


class Book:
    """売り場の表（venues：[{k, a, b, p, fee, sp, …}]。a < b は通貨の番地）と、その状態。read：[(番地, 呼び出し)] → [(ok, bytes)]。"""

    def __init__(self, venues, read):
        self.v, self.read = venues, read
        self.ticks = {}              # 売り場の番号 → ([(段の√値段, 増える厚さ)] 小さい順, (読んだ範囲の下, 上) の√値段)
        self.rows = None             # ブロックごとの状態
        for x in venues:
            if x["k"] == V4:
                x["id"] = keccak(encode(["address", "address", "uint24", "int24", "address"], [x["a"], x["b"], x["fee"], x["sp"], "0x" + "00" * 20]))
                x["at"] = int.from_bytes(keccak(x["id"] + encode(["uint256"], [6])), "big")      # PoolManager の pools[id] の置き場所

    # --- 静かなうちに（60 秒に 1 回ほど）：値段の段 ---
    def _bitmap(self, x, w):
        if x["k"] == V4:
            return MANAGER, S_EXT + keccak(encode(["int16", "uint256"], [w, x["at"] + 5]))
        return x["p"], (S_TTAB if x["q"] == "alg" else S_BMP) + encode(["int16"], [w])

    def _tick(self, x, t):
        if x["k"] == V4:
            return MANAGER, S_EXT + keccak(encode(["int24", "uint256"], [t, x["at"] + 4]))
        return x["p"], S_TICKS + encode(["int24"], [t])

    def load(self):
        """v3・v4 の形の売り場の、いまの値段のまわりの段を読む。3 往復。読めた所だけ入れ替える。"""
        i3 = [i for i, x in enumerate(self.v) if x["k"] in (V3, V4)]
        now = self.read([self._price(self.v[i]) for i in i3])
        jobs = []
        for i, (ok, b) in zip(i3, now):
            x = self.v[i]
            sq = self._sq(x, b) if ok and b else 0
            if not sq:
                continue
            t = math.log(sq * sq) / math.log(1.0001)
            sp = x["sp"]
            d = math.log(1 / (1 - LOOK)) / math.log(1.0001)
            lo, hi, mid = int((t - d) // sp) >> 8, int((t + d) // sp) >> 8, int(t // sp) >> 8
            lo, hi = max(lo, mid - x.get("w", WORDS)), min(hi, mid + x.get("w", WORDS))
            jobs += [(i, sp, w) for w in range(lo, hi + 1)]
        got = self.read([self._bitmap(self.v[i], w) for i, _, w in jobs])
        marks, span = [], {}
        for (i, sp, w), (ok, b) in zip(jobs, got):
            if not ok or len(b) < 32:
                span[i] = None
                continue
            if span.get(i, 0) is not None:
                lo, hi = span.get(i) or (w * 256 * sp, w * 256 * sp)
                span[i] = (min(lo, w * 256 * sp), max(hi, (w * 256 + 255) * sp))
            m = word(b)
            while m:
                j = m & -m
                marks.append((i, (w * 256 + j.bit_length() - 1) * sp))
                m ^= j
        got = self.read([self._tick(self.v[i], t) for i, t in marks])
        out = {i: [] for i, s in span.items() if s}
        for (i, t), (ok, b) in zip(marks, got):
            if i in out:
                if not ok or len(b) < 32:
                    out.pop(i)      # 1 つでも読めなければ、この売り場は前のまま
                    continue
                net = signed(word(b) >> 128 if self.v[i]["k"] == V4 else word(b, 1), 128)
                if net:
                    out[i].append((t, net))
        for i, m in out.items():
            self.ticks[i] = ([(1.0001 ** (t / 2), d) for t, d in sorted(m)], tuple(1.0001 ** (t / 2) for t in span[i]))
        return len(out), len(marks)

    # --- ブロックごとに：いまの値段と厚さ ---
    def _price(self, x):
        if x["k"] == V4:
            return MANAGER, S_EXT + x["at"].to_bytes(32, "big")
        return x["p"], S_GLOBAL if x["q"] == "alg" else S_SLOT0

    @staticmethod
    def _sq(x, b):
        return (word(b) & ((1 << 160) - 1)) / Q96

    def calls(self):
        out = []
        for x in self.v:
            k = x["k"]
            if k == V3:
                out += [self._price(x), (x["p"], S_LIQ)]
            elif k == V4:
                out += [self._price(x), (MANAGER, S_EXT + (x["at"] + 3).to_bytes(32, "big"))]
            elif k == V2:
                out.append((x["p"], S_RES))
            elif k == BAL:
                out.append((VAULT, S_TOKENS + bytes.fromhex(x["p"][2:])))
            elif k == DODO:
                out += [(x["p"], S_SELLB + encode(["address", "uint256"], [VAULT, n])) for n in x["base_pts"]]
                out += [(x["p"], S_SELLQ + encode(["address", "uint256"], [VAULT, n])) for n in x["quote_pts"]]
        return out

    def take(self, got):
        self.rows = list(got)

    def curves(self, tokens=None):
        """→ [(売る通貨, 受け取る通貨, Curve, 売り場の番号)]。tokens を渡すと、その通貨どうしの売り場だけ。"""
        out, at = [], 0
        for i, x in enumerate(self.v):
            k = x["k"]
            n = 2 if k in (V3, V4) else len(x["base_pts"]) + len(x["quote_pts"]) if k == DODO else 1
            r, at = self.rows[at:at + n], at + n
            if any(not ok or len(b) < 32 for ok, b in r):
                continue
            a, b = x.get("a"), x.get("b")
            if k != BAL and tokens is not None and (a not in tokens or b not in tokens):
                continue
            if k in (V3, V4):
                if i not in self.ticks:
                    continue
                w0 = r[0][1]
                sq, liq = self._sq(x, w0), word(r[1][1])
                if k == V4:
                    f = (word(w0) >> 208) & 0xffffff
                    more = word(w0) >> 184 & 0xffffff      # PoolManager の側の手数料（下の 12 ビットが a を売るとき、上が b を売るとき）
                elif x["q"] == "alg":
                    f = word(w0, 2)
                else:
                    f = x["fee"]
                if not sq:
                    continue
                marks, (lo, hi) = self.ticks[i]
                if not lo < sq < hi:
                    continue      # 読んである段の外まで値段が動いた：次に読むまで使わない
                for zero in (True, False):
                    m = (more & 0xfff if zero else more >> 12) if k == V4 else 0
                    c = v3_curve(sq, liq, marks, f + m - f * m / 1e6, zero, min(LOOK, 1 - (lo / sq) ** 2 if zero else 1 - (sq / hi) ** 2))
                    if c:
                        out.append((a, b, c, i) if zero else (b, a, c, i))
            elif k == V2:
                r0, r1 = word(r[0][1]), word(r[0][1], 1)
                out += [(a, b, v2_curve(r0, r1, 30), i), (b, a, v2_curve(r1, r0, 30), i)]
            elif k == BAL:
                toks, bals, _ = decode(["address[]", "uint256[]", "uint256"], r[0][1])
                bal = dict(zip(toks, map(float, bals)))
                out += [(t0, t1, Weighted(bal, t0, t1, x["w"], x["fee"]), i) for t0 in toks for t1 in toks if t0 != t1 and (tokens is None or t0 in tokens and t1 in tokens)]
            elif k == DODO:
                nb = len(x["base_pts"])
                out.append((x["base"], x["quote"], points_curve([(n, word(b)) for n, (_, b) in zip(x["base_pts"], r[:nb])]), i))
                out.append((x["quote"], x["base"], points_curve([(n, word(b)) for n, (_, b) in zip(x["quote_pts"], r[nb:])]), i))
        return [e for e in out if e[2]]

    def cost(self, i):
        """売り場 i を 1 回使うガスの見込み（段をまたぐ分は別）。"""
        return GAS_ALG if self.v[i]["q"] == "alg" else GAS_KIND[self.v[i]["k"]]

    def step(self, i, tin, tout, bps):
        """売り場 i で tin を bps 売る手順（契約の Step）。"""
        x = self.v[i]
        k = x["k"]
        pool = bytes.fromhex(x["p"][2:]).rjust(32, b"\0") if k in (V3, V2, DODO, BAL) else (x["fee"] << 24 | x["sp"]).to_bytes(32, "big")
        return k, bps, tin, tout, pool


# ---- bot とのつなぎ：いつ読むか・だれのどの担保をいくら売るか ----
STEP_ABI = ["(uint8,uint16,address,address,bytes32)[]"]
PART = 240                            # 1 回の読み取りに並べる数（口の答えは 100,000 バイトまで）
LOAD_SEC, LOAD_CALM_SEC = 60.0, 900.0      # 値段の段を読み直す間隔（割れそうな人がいるとき／いないとき）
STALE_SEC = 1800.0                    # 段がこれより古ければ、帳面は使わない（前のやり方で試す）
HOT_HF = 1.003                        # この HF 未満の人がいる間は、売り場の値段を見張りと同時に読む
WAIT_SEC, PLAN_SEC = 0.6, 0.35        # 読み終わるのを待つ時間・割り当ての計算に使う時間の上限（残った人は前のやり方で試す）
GAS_SHARE, GAS_SPARE, GAS_LEAST = 3, 1.35, 2_000_000      # 残高で払えるガスを、何人までで分けるか・枠の余裕（bot.py の gas_room）・残高が少なくてもこれだけは使う形を作る
DUST_USD, WHOLE_USD = 1003.0, 2000.0  # Aave v3.3：借入も担保も残すなら、それぞれ 1,000 ドル以上／どちらかが 2,000 ドル未満なら全額まで返せる
NEAR_HF = 0.95                        # これ未満なら、大口でも全額まで返せる
MIN_USD = 0.02                        # 見込みがこれ未満なら試さない（ガス代に届かない。送るかどうかは bot.py がガス代を引いて決める）


class Shelf:
    """売り場の帳面を、割れた人の試算（batch.chain）に渡す行にする。読めない・古い・表に無い通貨のときは何も返さず、bot.py が前のやり方で試す。"""

    def __init__(self, batch, table):
        self.b, self.ch, self.api = batch, batch.ch, batch.api
        self.hub = {a.lower() for a in table["hub"]}                    # 途中に通ってよい通貨
        self.order = [a.lower() for a in table["order"]]                # 通貨の順番（前の方から後ろの方へだけ売る。担保がいちばん前、借入がいちばん後ろ）
        self.book = Book(table["venues"], self.read_quiet)
        self.at, self.tried, self.busy = 0.0, 0.0, False                # 段を読んだ時刻・最後に読み始めた時刻・読んでいる途中か
        self.now = (0.0, [])                                            # (読み始めた時刻, 答えの列)
        self.sold = {}                                                  # 借り手 → [(手順の経路, {(売り場, 売る通貨, 受け取る通貨): 量})]
        self.s, self.ms = batch.s.setdefault("book", {}), []

    # --- 読む ---
    def _read(self, part, bulk=False):
        """まとめて読む。急ぐとき（bulk でない）は、いま見えているブロックより古い状態の答えなら聞き直す。"""
        a = self.api
        return a.read_many(self.ch.n, part, 0 if bulk or getattr(a.TAG, "v", "latest") != "latest" else self.ch.head_no, 8, bulk)

    def read_quiet(self, calls):
        """段を読む（急がない。paper の列で 1 回ずつ）。"""
        return [x for i in range(0, len(calls), PART) for x in self._read(calls[i:i + PART], True)]

    def tend(self, near):
        """段が古ければ、裏で読み直す（新しいブロックのたびに呼ぶ）。"""
        now = time.time()
        if self.busy or now - self.tried < (LOAD_SEC if near else LOAD_CALM_SEC) and (self.at or now - self.tried < 10):
            return
        self.busy, self.tried = True, now
        threading.Thread(target=self.load, args=(getattr(self.api.TAG, "v", "latest"),), daemon=True).start()

    def load(self, tag="latest"):
        self.api.TAG.v, t = tag, time.time()
        try:
            self.s["venues"], self.s["ticks"] = self.book.load()
            self.at = t
            self.s["load_ms"] = round((time.time() - t) * 1000)
        except Exception as e:  # noqa: BLE001  次に呼ばれたときに読み直す
            self.s["load_error"] = f"{type(e).__name__}: {e}"[:160]
        finally:
            self.busy = False

    def hot(self):
        """売り場の値段を、見張りと同時に読んでおくか（割れそうな人・割れたばかりの人がいる）。"""
        ch, hf = self.ch, self.ch.hf             # 全員の見直し（別のスレッド）が、途中で入れ替えることがある
        return self.at > 0 and any(hf.get(u, 9.0) < HOT_HF and (hf[u] >= 1 or ch.is_fresh(u)) for u in ch.watch)

    def fetch(self):
        """いまの値段と厚さを読み始める。"""
        calls = self.book.calls()
        self.now = (time.time(), [self.api.submit(self._read, calls[i:i + PART]) for i in range(0, len(calls), PART)])

    def begin(self):
        """このブロックの値段と厚さを、まだ読み始めていなければ読み始める。"""
        if 0 < self.at and time.time() - self.now[0] > self.ch.c["block_sec"] * 0.8:
            self.fetch()

    def fresh(self):
        """いまの値段と厚さが揃っているか（読み始めていなければ始めて待つ）。"""
        if time.time() - self.at > STALE_SEC:
            return False
        self.begin()
        t, jobs = self.now
        try:
            self.book.take([x for j in jobs for x in j.result(max(0.01, t + WAIT_SEC - time.time()))])
        except Exception as e:  # noqa: BLE001
            self.s["late"], self.s["last_error"] = self.s.get("late", 0) + 1, f"{type(e).__name__}: {e}"[:160]
            self.now = (0.0, [])
            return False
        return True

    # --- 決める ---
    def rows(self, users, gas=None):
        """gas：いまの残高で払えるガスの合計（次のブロックに入れる値段で。None なら絞らない）。
        → (行 [(見込みの USD, 借り手, 借入の行, [試す組…], {組: (利益, ガス)})], いま取れる形が無い人)。どちらにも入らない人は、前のやり方で試す。"""
        ch, b, t0 = self.ch, self.b, time.time()
        pos = {u: ch.held(u) for u in users}
        if not any(pos.values()) or not self.fresh():
            return [], []
        t1 = time.time()
        edges, px = self.book.curves(), {a: p / 1e8 / 10 ** ch.reserves[a][3] for a, p in ch._px[1].items() if p and a in ch.reserves}
        self.replay(edges)
        out, none, room = [], [], MAX_GAS
        if gas is not None:                      # 残高が少ない：売り場を減らしてガスの枠を小さくする（1 人に使い切ると、次の人を出せない）
            room = max(GAS_LEAST, min(MAX_GAS, int(gas / min(GAS_SHARE, len(users)) / GAS_SPARE)))
        for u in sorted((u for u in users if pos[u]), key=lambda u: -sum(x[4] for x in pos[u][0])):
            if time.time() - t1 > PLAN_SEC:      # 時間切れ：残りの人は前のやり方で
                self.s["cut"] = self.s.get("cut", 0) + 1
                break
            d = b.debt_of(pos[u][0])
            (ch.big.add if d and d[4] >= self.api.PARTIAL_MIN_USD else ch.big.discard)(u)      # 大口は待ちを短く（batch.py と同じ。入れないと 1 時間まで延びる）
            r = self.one(u, pos[u], edges, px, room)
            if r is None:
                continue
            old = b.ready(u)                     # 前の試算の良い組も一緒に確かめる（帳面に無い売り場・上乗せの違う人のため）
            js, res = [j for j in old[3] if not j[3].startswith("step:")][:2] if old else [], {j: x for j, x in old[4].items() if not j[3].startswith("step:")} if old else {}
            if not r and not js:
                none.append(u)
                continue
            unit = d[4] / d[1]
            for value, j, g, _, _ in r:
                res[j] = (int(value / unit), g)
            self.sold[u] = [(j[4], {(net.edges[i][3], net.edges[i][0], net.edges[i][1]): n for i, (n, _) in used.items()}) for _, j, _, net, used in r]
            if r:
                r[0][3].apply(r[0][4])           # 次の人は、この人が売った後の値段で決める
            js = [x[1] for x in r] + js          # 前の試算の利益は古いので、並べるときは帳面の組を先に
            out.append((res[js[0]][0] * unit, u, d, js, res))
        for u in [u for u in self.sold if u not in ch.sent_calls and u not in pos]:
            self.sold.pop(u, None)
        ch._timing(self.ms, (time.time() - t0) * 1000, "book_ms")
        self.s["rows"] = self.s.get("rows", 0) + len(out)
        return out, none

    def replay(self, edges):
        """結果を待っている自分の清算が売った分を、先に入れておく（まだ値段に出ていない）。"""
        at = {(i, a, b): c for a, b, c, i in edges}
        for u, call in list(self.ch.sent_calls.items()):
            for path, used in self.sold.get(u, []):
                if path.hex() in call["data"]:
                    for k, n in used.items():
                        if k in at:
                            at[k].add(n)
                    break

    def one(self, user, pos, edges, px, room=MAX_GAS):
        """1 人分：担保 3 つまでと、返す額 2 通りまで。→ [(見込みの USD, 組, ガス, Net, 割り当て)] 良い順（無ければ []）。表に無い通貨なら None。"""
        ch, (debts, cols) = self.ch, pos
        d = self.b.debt_of(debts)
        if d is None or d[0].lower() not in self.hub or not px.get(d[0].lower()):
            return None
        debt, total, stock, out, seen = d[0].lower(), sum(x[4] for x in debts), ch.stock_of(d[0]), [], False
        unit = d[4] / d[1]                       # 借入 1 単位（生の量）の USD
        can = [(c[4], c[0].lower() in self.order and px.get(c[0].lower())) for c in cols[:3] if c[0].lower() != debt and ch.bonus.get(c[0].lower(), (0, 0))[0] > 1]
        if max((v for v, ok in can if not ok), default=0) > max([1000, *(v for v, ok in can if ok)]):
            return None                          # いちばん大きい担保が表に無い：小さい担保だけで決めず、前のやり方に回す
        for c in cols[:3]:
            ca = c[0].lower()
            bon, cut = ch.bonus.get(ca, (0, 0))
            if ca == debt or ca not in self.order or bon <= 1 or c[4] < 1 or not px.get(ca):
                continue
            seen = True
            have = self.hub | {ca, debt}
            rank = {t: i for i, t in enumerate([ca] + [t for t in self.order if t in have and t not in (ca, debt)] + [debt])}
            net = Net(edges, {t: px[t] for t in rank if t in px}, {t: i for t, i in rank.items() if t in px}, self.book.cost)
            per = (bon - (bon - 1) * cut) / px[ca]      # 返した 1 ドルで手元に来る担保（生の量。Aave の取り分を引いた後）
            best = net.plan(ca, debt, min(c[1], d[4] * per), LOAN / unit / per, room)
            if not best:
                continue
            whole = min(d[4], c[4]) < WHOLE_USD or ch.hf.get(user, 1.0) < NEAR_HF
            top = min(d[4] if whole else min(d[4], total / 2) * 0.9999, c[4] / bon, d[4] if stock is None else stock * 0.99 * unit)
            for x in pick_sizes(best[1] / per, top, d[4], c[4], bon):
                p = best if abs(x * per / best[1] - 1) < 1e-6 else net.plan(ca, debt, x * per, 0.0, room)
                if not p or p[1] < x * per * 0.999:      # 売り場が足りない
                    continue
                value = p[2] * unit - x * LOAN
                if value < MIN_USD:
                    continue
                legs = [self.book.step(net.edges[i][3], net.edges[i][0], net.edges[i][1], bps) for i, bps in net.steps(p[0])]
                if x >= d[4] * 0.9999:
                    kind, n = "full", d[1] + d[1] // 1000 + 1
                elif x >= c[4] / bon * 0.9999:           # 担保を全部受け取る額（多めに頼む。余りはローンの返済に戻る）
                    kind, n = "coll", int(x / unit * 1.01) + 1
                else:
                    kind, n = "part", int(x / unit)
                out.append((value, (c[0], kind, n, f"step:{len(legs)}", b"step" + encode(STEP_ABI, [legs])), p[3], net, p[0]))
        return sorted(out, key=lambda x: -x[0])[:3] if seen else None


def pick_sizes(best, top, d_usd, c_usd, bon):
    """売り場の深さだけで決めた得な額 best（USD）に近い、Aave が受け付ける額：best そのもの。駄目なら、best 以下でいちばん大きい額と、best より上でいちばん小さい額。top：1 回に返せる上限。"""
    def ok(x):
        left_d, left_c = d_usd - x, c_usd - x * bon
        return 0 < x <= top * 1.000001 and (left_d <= d_usd * 1e-4 or left_c <= c_usd * 1e-4 or left_d >= DUST_USD and left_c >= DUST_USD)
    if ok(best):
        return [best]
    xs = {min(best, top), top, min(best, top, d_usd - DUST_USD, (c_usd - DUST_USD) / bon)}
    low, high = [x for x in xs if x <= best and ok(x)], [x for x in xs if x > best and ok(x)]
    return ([max(low)] if low else []) + ([min(high)] if high else [])


def shelf_of(batch, folder=Path(__file__).resolve().parent):
    """このチェーンの売り場の表があれば Shelf を作る（無ければ None）。"""
    p = folder / f"venues_{batch.ch.n.split('@')[0]}.json"
    return Shelf(batch, json.loads(p.read_text(encoding="utf-8"))) if p.exists() else None
