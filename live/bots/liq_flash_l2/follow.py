"""値段の更新のすぐ後ろに並ぶ清算（Polygon の Aave v3）。liq_flash_l2 の一部。

まねた相手（notes/2026-12-22-2350-polygon-follow.md）：
  0x5f6ff18d4bd6b4b8a72566de92993d7197a91dfa・0xf18401443033029c04b9f30979f9f422d973a5c2（7 日で約 753・516 ドル）。
  Chainlink の更新の取引（forward、0x6fadcf72）と同じガス価格で後ろに並び、直前に自分あての 0 円の取引を 1 本入れて、
  次の 1 本を 1 wei だけ高くする（例：99441492・99464893・99490150・99490326）。

割り込みではない：更新の前には並ばない（前に並ぶと HF が 1 以上で清算できず、取り消されるだけ）。一般の利用者の取引を挟まない。

流れ：
  1. prep（20 秒ごと）：見張りのうち HF が 1 に近い借り手の、返す額と経路を見積もりの良い順に決めておく
  2. 更新の取引が pending に現れる → 「更新 → 清算」の順に並べた試算（eth_simulateV1）を同時に出す
  3. 試算が成功し、ガス代の上限を引いて黒字で、利益が換金できる通貨のときだけ送る（守りは bot.py の send と同じ）
SEND が False の間は送らず、間に合っていたか（競争相手の取引が見えた時刻との差）だけを記録する。

12-24（notes/2026-12-24-0200-polygon-follow-faster.md）：
  - 1 本目（自分あての 0 円）は中身が番号とガス価格だけで決まるので、試算を待つ間に署名しておく（presign）。
    送るのは今までどおり、試算が通って守りを全部通った後だけ。試算の後に残る署名は清算の 1 回。
  - type 2 でチップと上限が違う更新も対象にする。チップと上限をそのまま写せば、base fee がいくつでも更新と同じ順位になる。
    ガス代の見積もり・1 回と 1 日の上限・残高の確認は、上限（maxFeePerGas）の方で数える（多めに数える側）。
"""
import itertools
import json
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import Future, ThreadPoolExecutor

from eth_abi import decode, encode

CHAINS = {"polygon": {"quoter": "0x61fFE014bA17989E743c5F6cB21bF9697530B21e"}}   # Uniswap 公式の QuoterV2
SEND = True                 # 12-23 オーナー許可「はい本番でお願いします」（計測では 3 回とも準備でき、比べられた 2 回は相手より先）
FORWARD = "0x6fadcf72"
NEAR_HF, NEAR_MAX = 1.02, 40      # 更新 1 回で動くのはふつう 0.1〜0.5%、大きいときは 1.1%（99379806）
SPEC_HF, SPEC_MAX = 1.011, 8      # HF と同じ 1 回の試算に清算も並べる借り手（12-23：1.003・4 人 → 1.011・8 人。往復が増えないため）
GAS_HF = 25_000_000              # 40 人の HF をまとめて読むガス
SEND_GAP_SEC = 0.01              # 1 本目を出してから 2 本目を出すまで。返事は待たない
PREP_SEC, PLAN_SEC, FEED_SEC = 20, 180, 3600
GAS_SIM = 3_000_000
GAS_SPLIT = 6_000_000            # 分けて売る組（12-23 の再現：99490305 で 386 万・99489697 で 292 万。300 万では必ず取り消しになる）
GAS_SPEC = 24_000_000            # 1 回の試算に並べる清算のガスの合計（前と同じ 8 人 × 300 万。提供元の上限を超えないように）
# 12-24：1 本目（自分あて）を試算の間に署名しておく。KMS の署名は 1 回ごとに料金がかかるので、1 日の回数に上限を置く。
# Aave の feed の更新は 1 日 約 24,500 件（12-24 の 400 ブロックで 170 件）だが、同じ番号・同じ価格の 1 本は使い回すので、
# 署名は価格の種類の数だけ（同じ 400 ブロックで 16 種類＝1 日 約 2,300 回）。上限を超えた後は前と同じ（試算の後に 2 本とも署名）
PRESIGN = True
PRESIGN_MAX_DAY = 5_000
PRESIGN_KEEP = 16                # 覚えておく署名済みの 1 本目の数（最近使った順。番号が進めば古いものは使えないので捨てる）


def gas_cap(plan):
    return GAS_SPLIT if plan["fee"].startswith(("split:", "dodo")) else GAS_SIM


def within_gas(spec):
    """並べる清算を、ガスの合計が GAS_SPEC に収まるまでにする（見積もりの良い順）。外れた人は後の 1 件ずつの試算に回る。"""
    out, n = [], 0
    for u, p in spec:
        if n + gas_cap(p) <= GAS_SPEC:
            out.append((u, p))
            n += gas_cap(p)
    return out
TOP_JOBS = 3
QUOTE_CHUNK = 4
# 1 回の更新で割れた人に続けて送る数（12-23、notes/fb/2026-12-23-0355-follow-multi.md。前は 1 人だけ）。
# 12-24：3 → 5（notes/2026-12-24-0500-win-rate.md）。12-03〜05 の「更新のすぐ後ろ」の清算 1,703 件で、同じブロックの上位 3 件は上乗せの 93.2%、5 件は 97.9%。
# 外れても損はガス代だけ（その日の更新の値段は最大 1,917 gwei＝1 本の最悪 0.35 ドル。1 回・1 日の上限はそのまま preflight と帳簿が見る）
MULTI_MAX = 5
MORE_PRESIGN = True         # 2 人目からの清算を、1 人目を出している間に署名しておく（送るのは今までどおり守りを通った後、番号も中身も同じときだけ）
# 12-23（notes/fb/2026-12-23-0345-follow-weth-route.md）：WETH を挟む道も見積もる。勝者の 24 件のうち大口 3 件で、いちばん良い道の見積もりが
# 合計 187 → 396 ドルになった。読む回数を増やしすぎないよう、良かった手数料の組だけ
WETH_FEES = ("500/500", "500/3000")
# 12-23 オーナー許可（notes/fb/2026-12-23-0350-split-sale.md）：5,000 ドル以上の借金は、担保を別々のプールの道に分けて売る組も見積もる。
# 契約が分けて売る版（bot.py の ch.split）のときだけ。返す額は 500 ドルきざみ
SPLIT_MIN_USD, SPLIT_UNIT, SPLIT_GAIN = 5000, 500, 0.5
# 12-30：残高は、割れて残っている人を取る見張りの側（急落の日の再現で 6 割が通る）を優先する。更新のすぐ後ろが急落の日に通るかは、まだ測れていない（12-26 までに 3 回・送信 0）。
# 直前の勝ちから後に出した分（結果待ちを含む。使ってよいガスの上限で数える）が残高の PART を超えたら、TRY_SEC たつまで出さない
PART, TRY_SEC, HOLD_BLOCKS = 0.25, 600, 2.5
FOR_ALL = {"kill_switch", "gas_price_over_cap", "chain_not_allowed", "quiet"}      # だれでも同じ見送りの理由：残りの人は見ない
SPLIT_STEPS = (1, 2, 3, 4, 6, 8, 10, 14, 20)


# 12-23 13:17 オーナー指示「利益が出る方を優先」（notes/2026-12-23-1250-polygon-dodo-route.md）：DODO V2 のプールでも売る。
# 契約が DODO 版（bot.py の ch.dodo）のときだけ。まねた相手 0x5f6ff18d4bd6b4b8a72566de92993d7197a91dfa（99489697）
DODO_MIN_USD = 3000      # 小さい清算では今までの道の方が残る（99498139：借入 1,169 ドルで 64.2 → 56.9 ドル）
_USDCE, _USDC = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
DODO_POOLS = {      # 担保 → (プール, 受け取る通貨)。担保はどれもプールの base（sellBase）
    "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": ("0x1093ced81987bf532c2b7907b2a8525cd0c17295", _USDCE),      # WPOL
    # 12-23 15:40（notes/2026-12-23-1600-crash-day-weights.md）：12-05 の大口 60 件のうち 28 件（上乗せの 69%）で勝者が使っていた 2 つ
    "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6": ("0x4b2d96a6b63609ce629888e0829673c577aa97eb", _USDC),       # WBTC
    "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": ("0x4b543e89351faa242cb0172b2da0cdb52db699b4", _USDCE),      # WETH
}
DODO_TAIL = {"0xc2132d05d31c914a87c6611c10748aeb04b58e8f": 100, _USDC: 100, _USDCE: 100,      # 借入が受け取る通貨と違えば
             "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063": 100, "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": 500}      # Uniswap v3 で続けて替える


def dodo_path(coll, debt):
    """FlashLiquidatorDodo の DODO の道：担保 ffffff プール 受け取る通貨 [手数料 借入]。使えない組なら None。"""
    c, d, x = coll.lower(), debt.lower(), lambda a: bytes.fromhex(a[2:])
    pool, quote = DODO_POOLS.get(c, (None, None))
    if not pool or d == c or (d != quote and d not in DODO_TAIL):
        return None
    p = x(c) + b"\xff\xff\xff" + x(pool) + x(quote)
    return p if d == quote else p + DODO_TAIL[d].to_bytes(3, "big") + x(d)


def is_dodo(path):
    return path[20:23] == b"\xff\xff\xff"


def pools(path):
    """道が通るプール（通貨の組と手数料、DODO はプールの番地）。同じプールを 2 本の道で使うと、別々に聞いた受取額は足せない。"""
    out = set()
    if is_dodo(path):
        out.add(path[23:43])
        path = path[43:]
    for i in range(0, len(path) - 42, 23):
        out.add((frozenset((path[i:i + 20], path[i + 23:i + 43])), path[i + 20:i + 23]))
    return out


def steps(cap, dodo):
    """見積もる量（きざみの数）。DODO は量が多くても値段がほとんど下がらないので、返せる上限までの 8 等分と、
    ほかの道の分（1,000〜6,000 ドル）を残した量も聞く（前は 1 本 1 万ドルで頭打ち）。"""
    more = {*(cap * i // 8 for i in range(1, 9)), *(cap - k for k in (2, 4, 8, 12))} if dodo else set()
    return sorted({k for k in {*SPLIT_STEPS, *more} if 0 < k <= cap})


def best_split(quotes, cap, unit_cost):
    """quotes：道ごとの {きざみの数: 受取額}。合計が cap 以下で、受取 − 返す額（手数料 0.05% 込み）がいちばん大きい組。(利益, [きざみの数…]) か None"""
    best = None
    for ks in itertools.product(*[[0, *q] for q in quotes]):
        n = sum(ks)
        if 0 < n <= cap:
            p = sum(q[k] for q, k in zip(quotes, ks) if k) - n * unit_cost * 10005 // 10000
            if best is None or p > best[0]:
                best = (p, list(ks))
    return best


def split_path(paths, ks):
    """FlashLiquidatorSplit に渡す形。1 本だけならふつうの経路。"""
    legs = [(k, p) for k, p in zip(ks, paths) if k]
    if len(legs) == 1:
        return legs[0][1]
    return encode(["uint16[]", "bytes[]"], [[k * 10000 // sum(ks) for k, _ in legs], [p for _, p in legs]])


def inner_target(tx):
    """forward(address to, bytes data) の宛先（Chainlink の集約の契約）。"""
    d = tx.get("input") or ""
    return ("0x" + d[34:74]).lower() if d.startswith(FORWARD) and len(d) >= 74 else None


class Fee(int):
    """更新の取引のガス価格。値そのものは上限（maxFeePerGas。ガス代・上限・残高はこれで数える）、tip はチップ。
    legacy と、チップ＝上限の type 2 は tip も同じ値。"""
    def __new__(cls, cap, tip=None):
        o = super().__new__(cls, cap)
        o.tip = int(cap) if tip is None else int(tip)
        return o


def fees(price, add=0):
    """(チップ, 上限)。add は後ろに並べる wei（清算は 1）。両方に同じだけ足すので、base fee がいくつでも順位は更新＋add。"""
    return int(getattr(price, "tip", price)) + add, int(price) + add


def gas_price(tx):
    """更新の取引のガス価格（Fee）。後ろに並ぶために同じ値を使う。読めなければ None。
    12-24：type 2 でチップと上限が違う更新も、2 つをそのまま写す（前は対象外）。順位は min(チップ, 上限 − base fee) で決まるので、
    2 つとも同じなら base fee がいくつでも更新と同じ順位になる。"""
    try:
        if tx.get("type") in ("0x2", 2):
            cap, tip = int(tx["maxFeePerGas"], 16), int(tx["maxPriorityFeePerGas"], 16)
            return Fee(cap, tip) if 0 < tip <= cap else None
        v = tx.get("gasPrice") or tx.get("maxFeePerGas")
        return Fee(int(v, 16)) if v and int(v, 16) > 0 else None
    except (KeyError, TypeError, ValueError):
        return None       # 読めない更新は対象にしない


def amounts(debt_bal, debt_usd, total_debt_usd):
    """試す返済額。2,000 ドル未満は全額だけ（0.1% 多く渡す。ちょうどだと MustNotLeaveDust）。それ以上は半分と全額。
    5,000 ドル以上は、薄いプールで値が滑るので 1 万・5,000・2,500 ドルも（99490305：借入 88,651 ドルの半分では赤字、小さい額なら黒字）。"""
    full = debt_bal + debt_bal // 1000 + 1
    if total_debt_usd < 2000:
        return [full]
    if debt_usd < 5000:
        return [debt_bal // 2, full]
    return [debt_bal // 2] + [int(debt_bal * u / debt_usd) for u in (10_000, 5_000, 2_500) if u < debt_usd / 2]


# 12-24（notes/2026-12-24-0500-win-rate.md）：Aave v3.3 は「借入を全部返す／その担保を全部受け取る／どちらにも 1,000 ドル以上残す」のどれかでないと
# 取り消す（MustNotLeaveDust）。担保が 2 つ以上ある人は、半分の返済で担保に端数が残って落ちていた。12-05 の 98479312 で勝者
# （0x705dfa3a… ほか）が取った 0x7bd0fd5c…（借入 USDC 2,427 ドル、担保 AAVE 1,346 ドルを全部）・0xcb160df6…（担保 WETH 1,320 ドルを全部）の形をまねる
DUST_USD, CLOSE_ALL_USD, ALL_COLL_EXTRA = 1000.0, 2000.0, 0.005


def plan_amounts(amts, d_bal, d_usd, c_usd, bonus, total):
    """担保 1 つについて試す返済額 [(頼む額, 実際に返る額)]。必ず落ちる額（端数が残る）は外し、「この担保を全部受け取る」額を足す。
    担保を全部受け取るときは少し多めに頼む（Aave は担保の分だけ返させ、余りはフラッシュローンの返済に戻る。全額の 0.1% 増しと同じ考え方）。"""
    if d_bal <= 0 or d_usd <= 0 or c_usd <= 0 or bonus <= 0:
        return [(a, a) for a in amts]
    out, all_c = [], c_usd / bonus                     # この担保を全部受け取るのに要る返済額（USD）
    for amt in amts:
        a = min(amt, d_bal) * d_usd / d_bal
        if a * bonus >= c_usd:                         # 担保の方が先に尽きる：下の「全部受け取る」で扱う（前は返す額を多く見て赤字と数えていた）
            continue
        if amt < d_bal and (d_usd - a < DUST_USD or c_usd - a * bonus < DUST_USD):
            continue                                   # 借入も担保も残り、どちらかが 1,000 ドル未満：MustNotLeaveDust
        out.append((amt, amt))
    cap = d_usd if min(c_usd, d_usd) < CLOSE_ALL_USD else min(d_usd, total / 2)      # どちらかが 2,000 ドル未満なら全額まで、それ以外は半分まで
    if all_c < d_usd and all_c <= cap:
        real = int(d_bal * all_c / d_usd)
        out.append((real + int(real * ALL_COLL_EXTRA) + 1, real))
    return out


class AnchorSent(Exception):
    """1 本目（自分あて）を出した後で、清算を出せなかった。RuntimeError にしない（guarded_send が最悪の額を損として数える）。"""


class Follow(threading.Thread):
    def __init__(self, ch, api):
        super().__init__(daemon=True)
        self.ch, self.api, self.n = ch, api, ch.n
        self.quoter = CHAINS[ch.n]["quoter"]
        self.s = ch.s.setdefault("follow", {})
        self.s["send"] = SEND
        for k in ("updates", "aave_updates", "update_failed", "ready", "not_positive", "not_cash", "sent", "landed", "reverted",
                  "won_race", "lost_race", "unknown", "errors"):
            self.s.setdefault(k, 0)
        self.feeds, self.feeds_at, self.bonus = set(), 0, {}
        self.near, self.plans, self.lock = [], {}, threading.Lock()
        self.balance = self.native = None
        self.done, self.spent = {}, deque(maxlen=200)      # spent：直前の勝ちから後に出した（時刻, 使ってよいガス代の上限 wei）
        self.box = api.outbox(self.n)      # 番号は、同じチェーンを見張る bot.py の送信と共有する
        self.ms = []
        # 先に署名した 1 本目：{(番号, チップ, 上限): 署名済みの取引}。別のプールで署名する（api.submit の POOL の中で待つと詰まる）
        self.after, self.after_lock = {}, threading.Lock()      # 更新の取引 → 入ったブロックの受領書と、その後の清算（_found）
        self.anchors, self.alock, self.pre_pool, self.pre_job, self.pre_day = OrderedDict(), threading.Lock(), ThreadPoolExecutor(2), None, ["", 0]

    amounts = staticmethod(amounts)      # Aave v2（follow_v2.py）は半分だけ
    plan_amounts = staticmethod(plan_amounts)      # Aave v2 には端数の決まりが無い（follow_v2.py は何も外さない）
    MORE_GETS = ()

    # ---- 準備 ----
    def load_feeds(self):
        """Aave の値段の出どころをたどり、更新の宛先になる契約の一覧を作る（出どころ → aggregator() など 3 段）。"""
        a, ch = self.api, self.ch
        assets = list(ch.reserves)
        res = a.multicall(self.n, [(ch.oracle, a.sel("getSourceOfAsset(address)") + encode(["address"], [x])) for x in assets])
        cur = {"0x" + b[12:32].hex() for ok, b in res if ok and len(b) >= 32}
        seen = set(cur)
        gets = [a.sel(g) for g in ("aggregator()", "BASE_TO_USD_AGGREGATOR()", "ASSET_TO_USD_AGGREGATOR()", "ASSET_TO_PEG()", "PEG_TO_BASE()")] + list(self.MORE_GETS)
        for _ in range(3):
            q = [(x, g) for x in cur for g in gets]
            cur = {"0x" + b[12:32].hex() for ok, b in a.multicall(self.n, q) if ok and len(b) == 32 and not any(b[:12]) and any(b[12:])} - seen
            seen |= cur
            if not cur:
                break
        # 清算の上乗せ（getReserveData の設定の 32〜47 ビット。10500 = 5%）
        for x, (ok, b) in zip(assets, a.multicall(self.n, [(ch.c["pool"], a.S_RDATA + encode(["address"], [x])) for x in assets])):
            v = int.from_bytes(b[:32], "big") >> 32 & 0xFFFF if ok else 0
            if 10000 < v < 13000:
                self.bonus[x] = v / 1e4
        self.feeds, self.feeds_at = seen, time.time()
        self.s["feeds"] = len(seen)

    def make_plan(self, user):
        """借り手 1 人の (見積もりの利益 USD, 担保, 借入, 返す額, 経路) を良い順に。"""
        a, ch = self.api, self.ch
        debts, cols = ch.positions(user)
        cash = [x for x in debts if x[0].lower() in a.CASH_TOKENS.get(self.n.split("@")[0], set())]   # 利益は借入の通貨で残る
        if not cash or not cols:
            return []
        d, d_bal, d_dec, d_px, d_usd = cash[0]
        total = sum(x[4] for x in debts)
        opts, real_of = [], {}
        for c, c_bal, c_dec, c_px, c_usd in cols[:2]:
            if not c_px or c_usd < min(d_usd, total / 2) * 0.25:
                continue
            for amt, real in self.plan_amounts(self.amounts(d_bal, d_usd, total), d_bal, d_usd, c_usd, self.bonus.get(c, 1.05), total):
                real_of[(c, amt)] = real           # 見積もりの利益は、実際に返る額で数える（頼む額は少し多い）
                got = min(int(amt * d_px * self.bonus.get(c, 1.05) / c_px * 10 ** c_dec / 10 ** d_dec), c_bal)
                weth = [r for r in a.weth_routes(c, d, self.n) if r[0].rsplit(":", 1)[-1] in WETH_FEES]
                dodo = dodo_path(c, d) if getattr(ch, "dodo", False) is True and d_usd >= DODO_MIN_USD else None
                for name, path in a.routes(c, d, ch.c, self.n) + weth + a.usdt_routes(c, d, self.n) + ([("dodo", dodo)] if dodo else []):
                    opts.append((c, amt, got, name, path))
        if not opts:
            return []
        same = [o for o in opts if o[3] == "same"]
        quote = [o for o in opts if o[3] != "same"]
        cost = lambda o: real_of.get((o[0], o[1]), o[1])  # noqa: E731
        out = [(o[2] - cost(o), o) for o in same]
        for i in range(0, len(quote), QUOTE_CHUNK):
            part = quote[i:i + QUOTE_CHUNK]
            for o, got in zip(part, self.quote(part)):
                if got:
                    out.append((got - cost(o) - cost(o) // 2000, o))
        if getattr(ch, "split", False) is True and d_usd >= SPLIT_MIN_USD:
            try:
                out += self.split_opts(out, d_bal, d_dec, d_px, d_usd, cols)
            except Exception as e:  # noqa: BLE001  分け方が決められなくても、1 本の道は使う
                self._err(e)
        out.sort(key=lambda x: -x[0])
        return [{"est_usd": round(p * d_px / 10 ** d_dec / 1e8, 4), "collateral": o[0], "debt": d, "amount": o[1], "fee": o[3], "path": o[4],
                 "debt_price": d_px, "debt_dec": d_dec} for p, o in out[:6] if p > 0]

    def split_opts(self, out, d_bal, d_dec, d_px, d_usd, cols):
        """別々のプールを通る道（直・USDC 経由・WETH 経由から 1 本ずつ）に分ける、いちばん良い組。[(利益, 組)] か []。"""
        one = [x for x in out if x[1][3] != "same"]
        if not one:
            return []
        top = max(one, key=lambda x: x[0])
        c = top[1][0]
        _, _, c_dec, c_px, c_usd = next(x for x in cols if x[0] == c)
        small, top3, used = min(o[1] for _, o in one if o[0] == c), [], set()
        # DODO は量が多いほど有利なので、小さい額の順位では落とさない。使うプールが重ならない道だけを足す（12-23 15:50：USDC→DAI の薄いプールを
        # DODO の続きとほかの道の両方で使い、98479238・98482446 が取り消しになっていた）
        for p, path in sorted(((p, o[4]) for p, o in one if o[0] == c and o[1] == small), key=lambda x: (not is_dodo(x[1]), -x[0])):
            uses = pools(path) | {path[23:43] if len(path) > 43 else b""}      # 途中の通貨も別にする（前からの決まり）
            if len(top3) < 3 and not uses & used:
                top3.append((p, path))
                used |= uses
        paths = [p for _, p in sorted(top3, key=lambda x: -x[0])]
        if len(paths) < 2:
            return []
        bonus = self.bonus.get(c, 1.05)
        cap = int(min(d_usd / 2, (c_usd - 1000) / bonus) // SPLIT_UNIT)      # 半分まで。残る担保も 1,000 ドルを切らせない（MustNotLeaveDust）
        amt = int(d_bal * SPLIT_UNIT / d_usd)
        got = int(amt * d_px * bonus / c_px * 10 ** c_dec / 10 ** d_dec)
        ask = [(i, k, (c, amt * k, got * k, "", p)) for i, p in enumerate(paths) for k in steps(cap, is_dodo(p))]
        quotes = [{} for _ in paths]
        for i in range(0, len(ask), QUOTE_CHUNK):
            part = ask[i:i + QUOTE_CHUNK]
            for (j, k, _), v in zip(part, self.quote([x[2] for x in part])):
                if v:
                    quotes[j][k] = v
        best = best_split(quotes, cap, amt)
        if best is None or (best[0] - top[0]) * d_px / 10 ** d_dec / 1e8 < SPLIT_GAIN:
            return []
        self.s["split_planned"] = self.s.get("split_planned", 0) + 1
        n = sum(best[1])
        return [(best[0], (c, amt * n, got * n, "split:" + "/".join(str(k * SPLIT_UNIT) for k in best[1]), split_path(paths, best[1])))]

    def quote(self, part):
        """経路ごとの受取額。薄いプールの見積もりはガスを使い切り、まとめた全部が「out of gas」になるので、そのときは 1 本ずつ聞き直す。"""
        a = self.api
        dodo = [i for i, o in enumerate(part) if is_dodo(o[4])]
        if dodo:
            out = dict(zip(dodo, self.quote_dodo([part[i] for i in dodo])))
            rest = [i for i in range(len(part)) if i not in out]
            out.update(zip(rest, self.quote([part[i] for i in rest]) if rest else []))
            return [out[i] for i in range(len(part))]
        calls = [(self.quoter, a.sel("quoteExactInput(bytes,uint256)") + encode(["bytes", "uint256"], [o[4], o[2]])) for o in part]
        try:
            res = a.multicall(self.n, calls)
        except RuntimeError as e:
            if len(part) == 1:
                return [None]
            if "out of gas" not in str(e).lower():
                raise
            return [x for o in part for x in self.quote([o])]
        return [int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else None for ok, b in res]

    def quote_dodo(self, part):
        """DODO で受け取る額を聞き、続きがあれば Uniswap v3 の見積もりに渡す。"""
        a = self.api
        res = a.multicall(self.n, [("0x" + o[4][23:43].hex(), a.sel("querySellBase(address,uint256)") + encode(["address", "uint256"], [a.OWNER, o[2]])) for o in part])
        got = [int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else None for ok, b in res]
        tail = [i for i, o in enumerate(part) if got[i] and len(o[4]) > 63]
        if tail:
            more = self.quote([(None, None, got[i], "", part[i][4][43:]) for i in tail])
            for i, v in zip(tail, more):
                got[i] = v
        return got

    def prep(self):
        a, ch = self.api, self.ch
        if ch.reserves is None:
            ch.load_reserves()
        if ch.s.get("contract_check_error"):      # 起動のときに契約を読めなかった：読み直す（読めるまでは分けずに売る）
            ch.check_contract()
        if time.time() - self.feeds_at > FEED_SEC:
            self.load_feeds()
        watch = list(ch.watch)
        res = a.multicall(self.n, [(ch.c["pool"], a.S_UAD + encode(["address"], [u])) for u in watch]) if watch else []
        near = []
        for u, (ok, b) in zip(watch, res):
            if ok:
                hf = int.from_bytes(b[160:192], "big") / 1e18
                if 1 <= hf < NEAR_HF:
                    near.append((hf, u))
        near.sort()
        # 12-24：見張りの幅が足りているかを数字で見る（HF が NEAR_HF 未満の人数と、切り捨てた後のいちばん遠い人の HF）
        self.s["near_band"] = len(near)
        near = near[:NEAR_MAX]
        self.near = near
        self.s["near"] = len(near)
        self.s["near_max_hf"] = round(near[-1][0], 5) if near else None
        now = time.time()
        for _, u in near:
            old = self.plans.get(u)
            if old is None or now - old[0] > PLAN_SEC:
                try:
                    self.plans[u] = (time.time(), self.make_plan(u))
                except Exception as e:  # noqa: BLE001
                    self._err(e)
        keep = {u for _, u in near}
        for u in [u for u in self.plans if u not in keep]:
            self.plans.pop(u, None)
        self.s["planned"] = sum(1 for _, p in self.plans.values() if p)
        self.s["best_plans"] = [{"user": u, "hf": round(h, 5), "est_usd": self.plans[u][1][0]["est_usd"]}
                                for h, u in near if self.plans.get(u, (0, []))[1]][:5]
        self.balance, self.native = ch.balance_quote(), ch.native_usd()
        self.s["prep_sec"] = round(time.time() - now, 2)      # 12-24：計画の作り直しにかかった秒（値下がりの日に 20 秒の周期に収まっているかを見る）

    def prep_loop(self):
        while True:
            try:
                if not self.api.live_twin(self.n):
                    self.prep()
                    if self.api.MODE == "send":
                        self.api.rpc(self.n, "qd_warm", [2], 4)      # 送信の接続を開いたままにする
            except Exception as e:  # noqa: BLE001
                self._err(e)
            time.sleep(PREP_SEC)

    # ---- 更新が見えたとき ----
    def _sim(self, tx, last):
        """「更新の取引 → last」を順に試す（最新のブロックの次に並んだ状態）。(更新が成功したか, last の結果)"""
        first = {"from": tx["from"], "to": tx["to"], "data": tx["input"], "gas": tx["gas"]}
        st = {"calls": [first, last]}
        if self.api.MODE != "send":
            st["stateOverrides"] = self.api.dry_override(self.ch.c)
        r = self.api.rpc(self.n, "eth_simulateV1", [{"blockStateCalls": [st], "validation": False}, "latest"], 4)
        c = r[0]["calls"]
        return c[0]["status"] == "0x1", c[1]

    def sim_all(self, tx, users, spec):
        """1 回の往復で「更新 → 全員の HF → 清算（見積もりの良い順）」を試す。({借り手: HF} か None, [成功した清算])。
        清算は続けて動くので、2 つ目以降は前の清算で値が動いた後の利益（少なめに出る）。割れていない人の清算は取り消しになり、後ろに影響しない。"""
        a = self.api
        data = a.S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(self.ch.c["pool"], a.S_UAD + encode(["address"], [u])) for u in users]])
        calls = [{"from": tx["from"], "to": tx["to"], "data": tx["input"], "gas": tx["gas"]}, {"to": a.MULTICALL3, "data": "0x" + data.hex(), "gas": hex(GAS_HF)}]
        for u, p in spec:
            d = a.liq_data(p["collateral"], p["debt"], u, p["amount"], p["path"], 0)
            calls.append({"from": a.OWNER, "to": self.ch.contract, "data": "0x" + d.hex(), "gas": hex(gas_cap(p))})
        st = {"calls": calls}
        if a.MODE != "send":
            st["stateOverrides"] = a.dry_override(self.ch.c)
        c = a.rpc(self.n, "eth_simulateV1", [{"blockStateCalls": [st], "validation": False}, "latest"], 4)[0]["calls"]
        if c[0]["status"] != "0x1":
            return None, []
        if c[1]["status"] != "0x1":
            raise RuntimeError("hf simulation failed")
        rows = decode(["(bool,bytes)[]"], bytes.fromhex(c[1]["returnData"][2:]))[0]
        hf = {u: int.from_bytes(b[160:192], "big") / 1e18 for u, (k, b) in zip(users, rows) if k}
        return hf, [self._liq_row(u, p, r) for (u, p), r in zip(spec, c[2:]) if r["status"] == "0x1"]

    @staticmethod
    def _liq_row(user, plan, r):
        profit = int(r["returnData"], 16)
        return {**plan, "user": user, "profit": profit, "gas_used": int(r["gasUsed"], 16),
                "profit_usd": profit * plan["debt_price"] / 10 ** plan["debt_dec"] / 1e8}

    def sim_hf(self, tx, users):
        a = self.api
        data = a.S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(self.ch.c["pool"], a.S_UAD + encode(["address"], [u])) for u in users]])
        ok, r = self._sim(tx, {"to": a.MULTICALL3, "data": "0x" + data.hex()})
        if not ok:
            return None
        if r["status"] != "0x1":
            raise RuntimeError("hf simulation failed")
        rows = decode(["(bool,bytes)[]"], bytes.fromhex(r["returnData"][2:]))[0]
        return {u: int.from_bytes(b[160:192], "big") / 1e18 for u, (k, b) in zip(users, rows) if k}

    def sim_liq(self, tx, user, plan):
        a = self.api
        data = a.liq_data(plan["collateral"], plan["debt"], user, plan["amount"], plan["path"], 0)
        ok, r = self._sim(tx, {"from": a.OWNER, "to": self.ch.contract, "data": "0x" + data.hex(), "gas": hex(gas_cap(plan))})
        if not ok or r["status"] != "0x1":
            return None
        return self._liq_row(user, plan, r)

    def on_update(self, item, now=None):
        """pending の更新 1 件。送れる清算があれば計測（SEND なら送信）する。"""
        t_seen, tx = item["t"], item["tx"]
        self.s["updates"] += 1
        if inner_target(tx) not in self.feeds:
            return None
        self.s["aave_updates"] += 1
        price, near = gas_price(tx), [(h, u) for h, u in self.near if self.plans.get(u, (0, []))[1]]
        if price is not None and price.tip != price:
            self.s["float_updates"] = self.s.get("float_updates", 0) + 1      # チップと上限が違う更新の数（12-24 から対象）
        if price is None or not near:
            return None
        est = lambda u: self.plans[u][1][0]["est_usd"]  # noqa: E731
        spec = within_gas([(u, self.plans[u][1][0]) for u in sorted([u for h, u in near if h < SPEC_HF], key=est, reverse=True)[:SPEC_MAX]])
        # 番号（nonce）は試算と同時に読み始める（前は送る直前に読んでいた）。新しさは同じ
        nonce = self.api.submit(self.api.rpc, self.n, "eth_getTransactionCount", [self.api.OWNER, "pending"]) if SEND and self.api.MODE == "send" else None
        if nonce is not None and PRESIGN:      # 1 本目（自分あて）を、試算を待つ間に署名しておく。送るのは守りを通った後だけ
            self.pre_job = self.pre_pool.submit(self.presign, nonce, price)
        tried = {u for u, _ in spec}
        try:
            hf, got = self.sim_all(tx, [u for _, u in near], spec)
        except Exception as e:  # noqa: BLE001
            self.s["batch_failed"] = self.s.get("batch_failed", 0) + 1      # まとめた試算が通らない提供元：前と同じく分けて聞く
            self.s["batch_error"] = str(e)[:160]
            hf, got, tried = self.sim_hf(tx, [u for _, u in near]), [], set()
        if hf is None:
            self.s["update_failed"] += 1      # もう入った後の更新など
            return None
        t_hf = time.time()
        hit = [u for _, u in near if hf.get(u, 9) < 1]
        self.s["min_hf_recent"] = (self.s.get("min_hf_recent") or [])[-9:] + [round(min(hf.values()), 5)] if hf else []
        if not hit:
            return None
        rest = [(u, p) for u in sorted(hit, key=est, reverse=True) for i, p in enumerate(self.plans[u][1][:TOP_JOBS]) if not (i == 0 and u in tried)]
        # 見積もりで一番良い組がもう通っていれば、残りを待たない（待つほど並びが後ろになる）
        if not got or any(est(u) > 1.5 * max(r["profit_usd"] for r in got) for u in hit if u not in {r["user"] for r in got}):
            more = [self.api.submit(self.sim_liq, tx, u, p) for u, p in rest[:12]]
            got += [r for j in more if (r := j.result())]
        ev = {"event": "follow", "chain": self.n, "t": t_seen, "oracle_tx": tx["hash"], "gas_gwei": price / 1e9, "tip_gwei": price.tip / 1e9, "hit": hit[:5],
              "hf_ms": round((t_hf - t_seen) * 1000), "ready_ms": round((time.time() - t_seen) * 1000), "ok": len(got)}
        top = {}
        for x in sorted(got, key=lambda r: -r["profit_usd"]):
            top.setdefault(x["user"], x)
        if not top:
            self._later(ev, None)
            return ev
        people = list(top.values())[:MULTI_MAX]
        if people[1:] and nonce is not None and PRESIGN and MORE_PRESIGN:
            self.presign_more(people[1:], price, nonce)
        out = first = None
        for x in people:      # 利益の大きい順に見て、最初に出せた人が 1 人目。残りはそのすぐ後ろの番号で出す（12-30：一番大きい人を見張りの側が試しているだけで、ほかの全員を見送っていた）
            got = self.decide(tx, price, x, {**ev, "follows": first} if first else dict(ev), nonce, more=first is not None)
            if first is None:
                out = out or got
                if got is not None and not got.get("skip"):
                    out, first = got, x["user"]
                elif got is not None and got["skip"] in FOR_ALL:
                    break
        return out

    def native_usd(self):
        """POL の値段。prep が 20 秒ごとに読んだものを使う（更新が見えてから読むと遅れる）。"""
        if self.native is None:
            self.native = self.ch.native_usd()
        return self.native

    def gas_cost(self, best, price):
        """(ガスの上限, 最悪の費用 USD)。decide と、2 人目からの署名の前倒しが同じ値を使う。"""
        gas = min(int(best["gas_used"] * 1.3), max(self.api.GAS_LIMIT_MAX, gas_cap(best)))
        return gas, (gas + 21000) * (price + 1) / 1e18 * self.native_usd()

    def keep(self, best, price):
        """見張りの側のために残しておく残高（wei）。決まりは bot.py の Chain.keep と同じで、大きい人のときも 1,000 万ガス分は残す。計測だけの市場（follow_v2）には無い。"""
        k = getattr(self.ch, "keep", None)
        return k(best["profit_usd"], price, self.native_usd(), self.api.KEEP_GAS[0]) if k else 0

    def losing(self, worst):
        """直前の勝ちから後に出した分と合わせて、残高の PART を超えるか（1 本目はいつでも出せる）。"""
        used = sum(w for t, w in list(self.spent) if time.time() - t < TRY_SEC)
        return used > 0 and self.balance is not None and used + worst > PART * self.balance

    def decide(self, tx, price, best, ev, nonce=None, more=False):
        a, ch = self.api, self.ch
        gas, cost = self.gas_cost(best, price)
        ev.update({"user": best["user"], "collateral": best["collateral"], "debt": best["debt"], "amount": best["amount"], "fee": best["fee"],
                   "profit_usd": round(best["profit_usd"], 6), "gas": gas, "gas_cost_usd": round(cost, 6),
                   "debt_price": best["debt_price"], "debt_dec": best["debt_dec"]})
        why = None
        if best["debt"].lower() not in a.CASH_TOKENS.get(self.n.split("@")[0], set()):
            why = "not_cash"
        elif best["profit_usd"] - cost < a.SAFETY_USD:
            why = "not_positive"
        elif self.balance is not None and self.balance - self.box.wei - self.keep(best, price) < (gas + 21000) * (price + 1):      # 結果を待っている取引が使いうる分と、小口のときは次の大きい清算の分は残す
            why = "balance"
        elif self.losing((gas + 21000) * (price + 1)):
            why = "losing"
        else:
            why = a.preflight(cost, a.day_caps(ch.limits, best["profit_usd"]), ch.ledger, self.n, price + 1, 0)
        if why:
            self.s[why] = self.s.get(why, 0) + 1
            ev["skip"] = why
            self._later(ev, None)
            return ev
        self.s["ready"] += 1
        last = self.done.get(best["user"], 0)
        if time.time() - last < 10:          # 同じ借り手に続けて出さない
            return None
        if best["user"] in getattr(ch, "inflight", ()) or best["user"] in getattr(ch, "busy", ()):      # 見張りの側が、もう出した・いま試している
            self.s["watched"] = self.s.get("watched", 0) + 1
            return None
        self.done[best["user"]] = time.time()
        sent, wei = None, (gas + 21000) * (price + 1)
        if SEND and a.MODE == "send":
            with self.box.lock:      # ブロックに入るころまで、見張りの側と同じ残高を二重に使わない（署名と送信の間も。前は送った後に押さえていた）
                self.box.wei += wei
            lost, mark = getattr(ch, "lost", {}), (0, time.time() + 2 * ch.c["block_sec"])
            lost[best["user"]] = mark      # 結果が見えるまで、見張りの側から同じ人へ 2 本目を出さない
            try:
                sent = self.guarded_send(best, gas, cost, price, nonce, ev, more)
            except Exception as e:  # noqa: BLE001  1 人の失敗で、ほかの人・もう出した人の後始末を止めない
                self._err(e)
                return None
            finally:
                if not sent:      # 出せなかった：見張りの側がすぐ試せるように、印と残高を返す
                    self._unhold(wei)
                    self.done.pop(best["user"], None)
                    if lost.get(best["user"]) is mark:
                        lost.pop(best["user"], None)
            if sent:
                self.spent.append((time.time(), wei))
                t = threading.Timer(HOLD_BLOCKS * ch.c["block_sec"], self._unhold, (wei,))
                t.daemon = True
                t.start()
        self._later(ev, sent)
        return ev

    def _unhold(self, wei):
        with self.box.lock:
            self.box.wei = max(0, self.box.wei - wei)

    def guarded_send(self, best, gas, cost, price, nonce, ev, more=False):
        """結果が出るまで、最悪の額を 1 日の上限から押さえておく（返すのは _check_safe）。"""
        if self.api.quiet(self.n):              # 00:00 UTC の前後は RAIN の送信に番号を譲る（bot.py の QUIET）
            self.s["skip_quiet"] = self.s.get("skip_quiet", 0) + 1
            ev["skip"] = "quiet"
            return None
        led = self.ch.ledger
        if not led.hold(cost, self.api.day_caps(self.ch.limits, best["profit_usd"]).get("n_daily_loss_usd", 0)):
            self.s["daily_loss_limit"] = self.s.get("daily_loss_limit", 0) + 1
            ev["skip"] = "daily_loss_limit"
            return None
        try:
            return self.send_more(best, gas, cost, price) if more else self.send(best, gas, cost, price, nonce)
        except Exception as e:  # noqa: BLE001
            if self.api.maybe_sent(e):      # 返事が来ない：届いたかもしれないので最悪の額を損として数える（12-27：中継の「どこからも返事が無い」も含める）
                led.add(loss_usd=cost)
            led.release(cost)
            raise

    def send(self, best, gas, cost, price, nonce=None):
        """2 本：自分あての 0 円（21,000 ガス・更新と同じ価格）→ 清算（1 wei だけ高い）。番号が続くので清算は必ず 1 本目の後ろ。"""
        a, ch = self.api, self.ch
        need = int((cost + a.SAFETY_USD) * 1e8 * 10 ** best["debt_dec"] / best["debt_price"]) + 1
        data = a.liq_data(best["collateral"], best["debt"], best["user"], best["amount"], best["path"], min(best["profit"], max(best["profit"] * 8 // 10, need)))
        return self._send2(data, gas, cost, price, nonce)

    def _free(self, nonces, out, why=""):
        """押さえた番号の結果。out：出した番号 → 署名済みの取引（入るまで、見張りの側が毎ブロック出し直す）。
        出していない番号は大きい方から返す（2 つとも出していないのに、小さい方だけ「空いた番号」と数えないように）。"""
        with self.box.lock:
            for n in sorted(nonces, key=lambda n: (n not in out, -n)):
                self.box.settle(n, n in out, why, out.get(n))

    def _put(self, raw, nonce):
        """清算を 1 本出す。→ ハッシュ。返事が来なければ、届いたかもしれないので出したことにして、裏で出し直す。断られたら例外。"""
        a = self.api
        try:
            return a.rpc(self.n, "eth_sendRawTransaction", [raw])
        except Exception as e:  # noqa: BLE001
            if not a.maybe_sent(e):
                raise
            self._err(e)
            self.s["send_unknown"] = self.s.get("send_unknown", 0) + 1
            a.submit(a.send_again, self.n, raw, nonce)
            return "0x" + a.kec(bytes.fromhex(raw.removeprefix("0x"))).hex()

    def _anchor(self, raw, nonce):
        """1 本目（自分あて）を出す。これが入らないと、後ろの清算は全部入れない：返事が無い・断られたら出し直し、それでもどの口にも断られたら、空いた番号として返す（次の送信が埋める）。"""
        a = self.api
        try:
            return a.rpc(self.n, "eth_sendRawTransaction", [raw])
        except Exception as e:  # noqa: BLE001
            if "known" in str(e).lower():
                return None
            self._err(e)
            return a.send_again(self.n, raw, nonce)

    # ---- 1 本目（自分あて）を先に署名しておく ----
    def anchor_tx(self, nonce, tip, cap):
        """自分あての 0 円・21,000 ガス。中身は番号とガス価格だけで決まる（先に署名したものも、後で署名するものも同じ）。"""
        return {"chainId": self.ch.c["chain_id"], "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": cap,
                "gas": 21000, "to": self.api.OWNER, "value": 0, "data": "0x"}

    def presign(self, early, price):
        """試算を待つ間に 1 本目を署名して覚える。ここでは送らない（送るのは _send2。守りを通った後）。
        署名できなくても何も変わらない（_send2 が前と同じく 2 本とも署名する）。"""
        try:
            day = time.strftime("%Y-%m-%d", time.gmtime())
            if self.pre_day[0] != day:
                self.pre_day[:] = [day, 0]
            tip, cap = fees(price)
            key = (self.box.next_nonce(int(early.result(2), 16)), tip, cap)
            with self.alock:
                if key in self.anchors:      # 同じ番号・同じ価格の 1 本はもうある（中身が同じ）
                    self.anchors.move_to_end(key)
                    self.s["presign_cached"] = self.s.get("presign_cached", 0) + 1
                    return
                if self.pre_day[1] >= PRESIGN_MAX_DAY:
                    self.s["presign_over_day"] = self.s.get("presign_over_day", 0) + 1
                    return
                self.pre_day[1] += 1
            t = time.time()
            raw = self.api.sign_tx(self.anchor_tx(*key), self.ch.signer)
            self._sign_ms(t)
            with self.alock:
                self.anchors[key] = raw
                while len(self.anchors) > PRESIGN_KEEP:
                    self.anchors.popitem(last=False)
            self.s["presigned"] = self.s.get("presigned", 0) + 1
            self.s["presigned_today"] = self.pre_day[1]
        except Exception as e:  # noqa: BLE001
            self.s["presign_failed"] = self.s.get("presign_failed", 0) + 1
            self.s["presign_error"] = f"{type(e).__name__}: {e}"[:160]

    def _sign_ms(self, t):
        """KMS の署名 1 回の所要（最近 50 回）。前は記録が無かった。"""
        self.sign_ms = (getattr(self, "sign_ms", None) or [])[-49:] + [round((time.time() - t) * 1000)]
        x = sorted(self.sign_ms)
        self.s["sign_ms"] = {"p50": x[len(x) // 2], "p90": x[int((len(x) - 1) * 0.9)], "n": len(x)}

    def more_tx(self, data, gas, price, nonce):
        tip, cap = fees(price, 1)
        return {"chainId": self.ch.c["chain_id"], "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": cap,
                "gas": gas, "to": self.ch.contract, "value": 0, "data": "0x" + data.hex()}

    def more_data(self, best, cost):
        a = self.api
        need = int((cost + a.SAFETY_USD) * 1e8 * 10 ** best["debt_dec"] / best["debt_price"]) + 1
        return a.liq_data(best["collateral"], best["debt"], best["user"], best["amount"], best["path"], min(best["profit"], max(best["profit"] * 8 // 10, need)))

    def presign_more(self, others, price, early):
        """2 人目からの清算を、1 人目を署名して出している間に署名しておく。ここでは送らない：送るのは send_more で、decide の守り
        （CASH・黒字・残高・上限・帳簿の押さえ）を通った後、番号・ガス・中身が同じ取引のときだけ。番号は 1 人目が 2 つ使う前提で先に決める
        （途中の人を見送る・別の送信が入ると番号がずれて使えない＝今までどおり署名し直す）。失敗しても何も変わらない。"""
        try:
            day = time.strftime("%Y-%m-%d", time.gmtime())
            n0 = self.box.next_nonce(int(early.result(0.05), 16)) + 2      # 番号がまだ読めていなければ待たない（1 人目を遅らせない）
            for i, x in enumerate(others):
                with self.alock:
                    if self.pre_day[0] != day:
                        self.pre_day[:] = [day, 0]
                    if self.pre_day[1] >= PRESIGN_MAX_DAY:
                        return
                    self.pre_day[1] += 1
                gas, cost = self.gas_cost(x, price)
                liq = self.more_tx(self.more_data(x, cost), gas, price, n0 + i)
                x["_pre"] = {json.dumps(liq, sort_keys=True): self.api.submit(self.api.sign_tx, liq, self.ch.signer)}
                self.s["more_presigned"] = self.s.get("more_presigned", 0) + 1
        except Exception as e:  # noqa: BLE001
            self.s["presign_failed"] = self.s.get("presign_failed", 0) + 1
            self.s["presign_error"] = f"{type(e).__name__}: {e}"[:160]

    def send_more(self, best, gas, cost, price):
        """2 人目から：先に出した清算のすぐ次の番号で 1 本だけ。値段は同じ（1 wei だけ高い）なので、1 人目のすぐ後ろに入る。"""
        a, ch = self.api, self.ch
        data = self.more_data(best, cost)
        with self.box.lock:       # 押さえるのは番号だけ。12-30：署名と送信（約 0.15〜0.4 秒）の間も鍵を持っていて、見張りの側の送信がその分遅れていた
            if time.time() - self.box.at > 5:      # 1 人目から離れすぎた（番号が分からない）
                raise RuntimeError("first tx is too old")
            nonce = self.box.next_nonce(self.box.last + 1)      # ふだんは last + 1。見張りの側が押さえた番号があれば、その次
            self.box.claimed.add(nonce)
        try:
            liq = self.more_tx(data, gas, price, nonce)
            raw, job = None, (best.get("_pre") or {}).get(json.dumps(liq, sort_keys=True))
            if job is not None:          # 番号・ガス・中身が全部同じ取引の署名だけを使う（1 つでも違えば今までどおり署名し直す）
                try:
                    raw = job.result(1)
                    self.s["more_presign_used"] = self.s.get("more_presign_used", 0) + 1
                except Exception:  # noqa: BLE001
                    raw = None
            if raw is None:
                raw = a.sign_tx(liq, ch.signer)
            h = self._put(raw, nonce)
        except Exception as e:
            self._free([nonce], {}, str(e))
            raise
        self._free([nonce], {nonce: raw})
        self.s["sent"] += 1
        self.s["sent_more"] = self.s.get("sent_more", 0) + 1
        ch.s["sent"] = ch.s.get("sent", 0) + 1
        return h, time.time(), cost, {nonce: raw}

    def _send2(self, data, gas, cost, price, early=None):
        a, ch = self.api, self.ch
        try:
            nonce = int(early.result(1) if early else a.rpc(self.n, "eth_getTransactionCount", [a.OWNER, "pending"]), 16)
        except Exception:  # noqa: BLE001
            nonce = int(a.rpc(self.n, "eth_getTransactionCount", [a.OWNER, "pending"]), 16)
        with self.box.lock:       # 更新が続けて来ると別のスレッドが同時に送る：続きの番号を 2 つ押さえる（空いた番号があれば先に埋める）。署名と送信は鍵の外（send_more と同じ）
            n1, n2 = self.box.claim(nonce), self.box.claim(nonce)      # 送った直後は、別の提供元の pending にまだ出ていないことがある
        out = {}                                     # 出した（かもしれない）番号 → 署名済みの取引
        try:
            h = self._pair(data, gas, price, n1, n2, out)
        except Exception as e:
            self._free([n1, n2], out, str(e))
            raise
        self._free([n1, n2], out)
        self.s["sent"] += 1
        ch.s["sent"] = ch.s.get("sent", 0) + 1
        return h, time.time(), cost, out

    def _pair(self, data, gas, price, n1, n2, out):
        """1 本目（自分あて、番号 n1）と清算（n2）を署名して続けて出す。→ 清算のハッシュ。out：出した番号を順に入れる。"""
        a, ch = self.api, self.ch
        (tip, cap), (tip1, cap1) = fees(price), fees(price, 1)
        liq = {"chainId": ch.c["chain_id"], "nonce": n2, "maxPriorityFeePerGas": tip1, "maxFeePerGas": cap1,
               "gas": gas, "to": ch.contract, "value": 0, "data": "0x" + data.hex()}
        with self.alock:      # 先に署名した 1 本目。番号か価格が違えば使わない（番号が進んだ・別の更新のもの）
            ready = self.anchors.pop((n1, tip, cap), None)
        t0, raw, early = time.time(), None, ready is not None
        if ready is None:     # 前と同じ：2 本を同時に署名してから出す
            ready, raw = [j.result() for j in [a.submit(a.sign_tx, t, ch.signer) for t in (self.anchor_tx(n1, tip, cap), liq)]]
            self._sign_ms(t0)
        out[n1], t1 = ready, time.time()
        a.submit(self._anchor, ready, n1)      # 1 本目の結果は待たない（断られたら、_anchor が番号を空きとして返す）
        if raw is None:       # 1 本目は清算の署名を待たずに出した（同じ価格の中は着いた順）。清算の署名はその間に 1 回
            try:
                raw = a.sign_tx(liq, ch.signer)
            except Exception as e:  # noqa: BLE001  1 本目はもう出た：番号を進め、最悪の額を損に数えさせる（guarded_send）
                raise AnchorSent(f"{type(e).__name__}: {e}"[:160]) from e
            self._sign_ms(t1)
            self.s["presign_used"] = self.s.get("presign_used", 0) + 1
        time.sleep(max(0.0, SEND_GAP_SEC - (time.time() - t1)))
        h = self._put(raw, n2)
        out[n2] = raw
        self.s["send_timing"] = (self.s.get("send_timing") or [])[-9:] + [{"presigned": early, "first_ms": round((t1 - t0) * 1000), "liq_ms": round((time.time() - t0) * 1000)}]
        return h

    # ---- 結果の確認（裏で） ----
    def _later(self, ev, sent):
        self.ms = self.ms[-99:] + [ev["ready_ms"]]
        x = sorted(self.ms)
        self.s["ready_ms"] = {"p50": x[len(x) // 2], "p90": x[int((len(x) - 1) * 0.9)], "n": len(x)}
        threading.Thread(target=self._check_safe, args=(ev, sent), daemon=True).start()

    def _check_safe(self, ev, sent):
        try:
            time.sleep(12)
            self.check(ev, sent)
        except Exception as e:  # noqa: BLE001
            self._err(e)
            if sent:          # 結果が読めない：最悪の額を損として数える
                self.ch.ledger.add(loss_usd=sent[2])
        finally:
            if sent:
                self.ch.ledger.release(sent[2])
                for n, raw in (sent[3] if len(sent) > 3 else {}).items():      # 結果を見終わった：1 本目も清算も、もう出し直さない
                    with self.box.lock:
                        self.box.drop(n, raw)
        self.api.log_event(ev)

    def _found(self, tx):
        """(更新の受領書, 入ったブロックから 2 ブロック後までの清算)。同じ更新で何人も見送ったときは 1 回だけ聞く（12-30：1 人ごとに聞くと 5 人で 10 回になり、急落の日に口の枠を使う）。"""
        with self.after_lock:
            job = self.after.get(tx)
            mine = job is None
            if mine:
                job = self.after[tx] = Future()
                for k in list(self.after)[:-50]:
                    del self.after[k]
        if mine:
            try:
                rec = self.api.rpc(self.n, "eth_getTransactionReceipt", [tx])
                b = int(rec["blockNumber"], 16) if rec else 0
                job.set_result((rec, self.api.rpc(self.n, "eth_getLogs", [{"address": self.ch.c["pool"], "topics": [self.api.T_LIQCALL], "fromBlock": hex(b), "toBlock": hex(b + 2)}]) if rec else []))
            except Exception as e:  # noqa: BLE001  待っている人にも同じ失敗を渡す
                job.set_exception(e)
        return job.result(60)

    def check(self, ev, sent):
        """更新が入ったブロックで、同じ借り手を誰が清算したか。競争相手の取引が見えた時刻と、うちの準備ができた時刻を比べる。"""
        a = self.api
        rec, logs = self._found(ev["oracle_tx"])
        if rec:
            ev["oracle_block"], ev["oracle_index"] = int(rec["blockNumber"], 16), int(rec["transactionIndex"], 16)
            users = {ev["user"]} if ev.get("user") else set(ev["hit"])
            win = [x for x in logs if "0x" + x["topics"][3][-40:] in {u.lower() for u in users}]
            if win:
                w = win[0]["transactionHash"]
                seen = a.rpc(self.n, "qd_seenAt", [[w]]).get(w)
                ev.update({"winner_tx": w, "winner_block": int(win[0]["blockNumber"], 16), "winner_index": int(win[0]["transactionIndex"], 16),
                           "winner_ms": round((seen - ev["t"]) * 1000) if seen else None})
            if ev.get("profit_usd") and not ev.get("skip"):
                if sent:
                    k = None
                elif not win or ev.get("winner_ms") is None:
                    k = "unknown"
                else:
                    k = "won_race" if ev["ready_ms"] < ev["winner_ms"] else "lost_race"
                if k:
                    ev["race"] = k
                    self.s[k] += 1
        self.s["recent"] = (self.s.get("recent") or [])[-9:] + [{k: ev.get(k) for k in
                            ("t", "user", "profit_usd", "ready_ms", "winner_ms", "race", "skip", "ok", "winner_tx")}]
        if sent:
            self.settle(ev, sent)

    def settle(self, ev, sent):
        a, (h, t, cost) = self.api, sent[:3]
        r = a.rpc(self.n, "eth_getTransactionReceipt", [h])
        ev["tx"], ev["sent_ms"] = h, round((t - ev["t"]) * 1000)
        if not r:
            self.ch.ledger.add(loss_usd=cost)
            ev["result"] = "no_receipt"
            return
        fee = (int(r["gasUsed"], 16) + (0 if ev.get("follows") else 21000)) * int(r["effectiveGasPrice"], 16) / 1e18 * self.native
        ok = r["status"] == "0x1"
        got = a.received(r, ev["debt"], a.OWNER) if ok else None      # 12-27：受領書の実際の受け取り（前は送る前の試算の額）
        usd = None if got is None else got * ev["debt_price"] / 10 ** ev["debt_dec"] / 1e8 + a.gas_added(r, self.ch.contract) / 1e18 * self.native      # 後ろ：利益のうち、契約がガスで足した分
        ev.update({"result": "landed" if ok else "reverted", "fee_usd": fee, "index": int(r["transactionIndex"], 16), "received_usd": usd})
        self.s["landed" if ok else "reverted"] += 1
        self.ch.s["landed" if ok else "reverted"] += 1
        if ok:
            self.spent.clear()
        if ok and usd is None:      # 受け取った額が読めない：見込みを利益に足さない
            self.ch.s["unpriced"] = self.ch.s.get("unpriced", 0) + 1
            self.ch.s["profit_est_usd"] = round(self.ch.s.get("profit_est_usd", 0.0) + ev["profit_usd"] - fee, 6)
        net = (usd or 0.0) - fee
        self.ch.ledger.add(loss_usd=max(-net, 0.0), profit_usd=max(net, 0.0))

    def _err(self, e):
        self.s["errors"] += 1
        self.s["last_error"] = f"{type(e).__name__}: {e}"[:200]

    def _one(self, item):
        try:
            self.on_update(item)
        except Exception as e:  # noqa: BLE001
            self._err(e)

    def run(self):
        threading.Thread(target=self.prep_loop, daemon=True).start()
        since = None
        while True:
            try:
                if self.api.live_twin(self.n):
                    time.sleep(15)
                    continue
                r = self.api.rpc(self.n, "qd_pendingTx", [since if since is not None else 0, 2000 if since is not None else 0], 6)
                if since is not None:         # 起動したときに溜まっていた古い更新は見ない
                    for x in r["txs"]:
                        if r["now"] - x["t"] < 3:
                            threading.Thread(target=self._one, args=(x,), daemon=True).start()
                since = r["seq"]
            except Exception as e:  # noqa: BLE001
                self._err(e)
                time.sleep(5)
