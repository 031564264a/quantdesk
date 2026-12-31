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

12-31（notes/2026-12-31-1530-polygon-follow-faster.md）：早い道（FAST）。
  1. 更新の中の新しい値段を手元で読み（report_answer）、見張りが毎ブロック読んでいる HF から、更新の後の HF を予想する（people）
  2. 割れる見込みの人だけの軽い試算（light。急ぎの並走）と、同じ中身の清算の署名を同時に始める（begin）
  3. 軽い試算が通り、守りを今までと同じに全部通ったら、署名済みの 1 本をそのまま出す（quick → send_ready）。中身・番号・値段・ガスが 1 つでも違えば今までの道
  予想は「先に試す人・先に署名する人」を選ぶだけ。送るかどうかは必ず試算と守りが決める。今までの大きい試算は、予想に無い人のための保険として並行で残す。
"""
import itertools
import json
import re
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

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
# 12-31：早い道。False にすると、前の道（大きい試算 → 1 本目 → 清算の署名）だけになる
FAST = True
FAST_HF, FAST_MAX = 1.0001, 3    # 更新の後の HF の見込みがこれ未満の人を、見込みの大きい順にこの人数まで（予想と試算の差は、同じブロックの状態なら最大 0.1 bps 未満）
LIGHT_SEC, SIM_SEC = 0.4, 1.5    # 軽い試算・大きい試算の返事を待つ長さ（前は 4 秒。時間切れが 1 日 約 30 件）
MORE_SEC = 0.25                  # 2 回目の試算（清算 1 本ずつ）は、ここまでに通った物があれば残りを待たない
SLACK_SEC, SIGN_SEC = 0.06, 0.6  # 大きい試算が先に終わったとき、軽い試算をあと何秒待つか／軽い試算が通った後、先に始めた署名を待つ長さ
GAS_STEP, GAS_FIRST = 12_000_000, 1_500_000      # 売り場の帳面で決めた手順の、ガスの上限（batch.py と同じ）／使うガスが分からない 1 本の道の枠（実測は 1 回 約 90 万）
GAS_SPARE = 1.15                 # 署名したガスの枠が、軽い試算で使った分のこの倍に足りなければ、署名し直す
AGAIN_SEC, AGAIN_MOVE = 60, 0.0001      # 試して割れていなかった人は、この間、HF の見込みがその時よりこれだけ下がるまで試さない（1 のすぐ上に居続ける人に、更新のたびに署名しない）
FAST_SHARE = 5                   # 1 日の署名の数（PRESIGN_MAX_DAY）のうち 1/5 は、早い道の清算のために残しておく
HF_OLD_SEC, PX_OLD_SEC, HELD_OLD_SEC = 10, 6, 150      # 見張りの HF・値段・持ち高の量を、予想に使ってよい古さ
SPEC_GUESS = 1.002               # 予想できた人は、HF の見込みがこれ未満なら、大きい試算に清算も並べる（予想の外れの分の余裕）
GUESS_HF = 1.03                  # 持ち高の量を読んでおく人の HF（予想のため。1.01 未満の人は、見張りの側が 5 秒ごとに読んでいる）
EARLY_HF = 0.995                 # 割れる前の試算は、担保の値段を下げて HF をここまで落として試す（batch.py の REHEARSE_HF と同じ）。割れた瞬間の利益は、その下げ幅の分だけ少ない
READY_SEC, LEND_SEC = 360, 600   # 割れる前の試算の組・同じ担保と借入でほかの人に通った道を、案に使ってよい古さ
LEND_USD = 5000.0                # ほかの人の道をあてはめるときの、返す額の目安（1 本の道では、大きい額は通りにくい）
# 帳面の組（大口の利益がいちばん多い）：HF と借金がこの範囲の人を、借金の大きい順にこの人数まで、prep の時だけ決める（1 人 約 8 ms、重い人で 25 ms）。
# HF が BOOK_MOVE 動くか BOOK_SEC たつまでは決め直さない。BOOK_WORK：1 回に使ってよい秒
BOOK_HF, BOOK_USD, BOOK_MAX, BOOK_MOVE, BOOK_SEC, BOOK_WORK = 1.01, 1000.0, 8, 0.0003, 300, 0.35
# まだ入っていない前の更新が先に入ったことにして試す（急落の日は 1 ブロックに Aave の更新が 1 件近く来るので、2 つ重なって初めて割れる人がいる）。
# 値段の元が違い、チップも上限もこの更新以上のもの（＝先に入るもの）だけ。もう入っていれば、試算の中で取り消しになるだけ
STACK, STACK_SEC, STACK_MAX = True, 4.0, 3
# 12-31 夜：更新と同じ値段では、ほとんど取れない。更新の入る「組」（約 0.1 秒ごとに、着いた取引を値段の順に足す）は、見えてから中央 約 0.1 秒で閉じ、
# 同じ値段の列には、その前に 100 本以上が並ぶ。12-03〜05 の本物の更新 64 件の再現では、同じ値段で 0.07 秒で着いても 60 ドル、次の組の先頭に 1,000 gwei で並べば 6,453 ドル（ガス 10 ドル）。
# だから見込みの大きい人は、組が閉じるころ（JUMP_SEC）まで待って、高い値段で 1 本出す。まだ同じ組なら、更新より前に並んで取り消し（1 本 0.03〜0.08 ドル）。
# 満杯のブロックや、締め切りの後に来た更新は、次のブロックの 1 組目に入る：次のブロックが見えてもまだ入っていなければ、NEXT_SEC 後にもう 1 回だけ出す（once_more）。
# 値段は、残高・1 回と 1 日の上限・limits.yaml の単価に入り、費用が見込みの JUMP_SHARE までの、いちばん高い物。どれも無理なら前と同じ（更新と同じ値段・待たない）。False で前の形
JUMP = True
JUMP_GWEI, JUMP_USD, JUMP_SHARE = (1000, 850, 700, 600, 500), 10.0, 0.05
JUMP_SEC, NEXT_SEC, NEXT_MAX = 0.15, 0.15, 4.0
# 残高が少ない間（12-31 は 6.4 POL）も、大きい人（BIG_USD 以上）には高い値段で出せるように、残しておく分は「もう 1 回出せるガス」だけにする（ふだんは 1,000 万ガス分）。
# 使いすぎは losing が止める：600 秒に、残高の JUMP_PART まで（1 回目と 2 回目の 2 本分）。1 回勝てば、契約が 55 POL まで足す
JUMP_KEEP, JUMP_PART = 1_500_000, 0.5
TOO_HIGH = frozenset({"balance", "losing", "small_for_jump"})      # 高い値段のせいで出せない理由：この時だけ、値段を決め直す
SMALL_SHARE = 0.2                # 次の組の先頭の値段で出すのは、最悪の費用が利益のこの割合までの人だけ（2 人目からも）
LEAST_PART = 0.1                 # 早い道の最低利益は、費用＋余裕と、見込みのこの割合の大きい方（前は費用＋余裕だけ。出した後に横から値を動かされた時に、手元にほとんど残らない）。0.3 だと、見込みが大きめに出た相手（12-04 の 1 件。見込みの 3 割 ＞ 取れた 1,151 ドル）が取り消しになった
LOW_PROFIT = "0xc7cdcdad"        # 契約の NotEnoughProfit(uint256,uint256)
NONCE_WORDS = re.compile("nonce|replacement", re.I)      # 番号の断り：早い道から今までの道に回って出し直してよいのは、この時だけ
DRILL_SEC = 600                  # 送らない練習の間隔（1 日 約 140 回の軽い試算）
URGENT_HF, URGENT_USD, URGENT_SEC = 1.004, 3.0, 30      # この人がいる間だけ、qd_pendingTx に急ぎの秒数を付ける
LOG_DAY = {"follow": 1_500, "follow_out": 200, "follow_taken": 600}      # 記録（send.jsonl）に 1 日に書く行の上限（合わせて 約 1.7 MB。画面が読むのは後ろの 2 MB）。送った分は、数に関係なく書く
OUT_SEC, OUT_USD = 8, 50.0       # 割れたのに直前の更新で見ていなかった人（follow_out）：直前とみなす秒・借金の下限
TAKEN_SEC, TAKEN_BACK = 60, 3    # 取られた清算の記録（follow_taken）を読む間隔（急がない列で 1 日 1,440 回）／直前とみなす更新：入ったブロックの何ブロック前までに見えた物か


def gas_cap(plan):
    return GAS_STEP if plan["fee"].startswith("step:") else GAS_SPLIT if plan["fee"].startswith(("split:", "dodo")) else GAS_SIM


def within_gas(spec, gas=gas_cap):
    """並べる清算を、ガスの合計が GAS_SPEC に収まるまでにする（見積もりの良い順）。外れた人は後の 1 件ずつの試算に回る。gas：1 件のガスの数え方（使うガスが分かっていれば gas_for）。"""
    out, n = [], 0
    for u, p in spec:
        if n + gas(p) <= GAS_SPEC:
            out.append((u, p))
            n += gas(p)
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


TRANSMIT = "b1dc65a4"            # transmit(bytes32[3],bytes,bytes32[],bytes32[],bytes32)


def report_answer(tx):
    """更新の中の報告から、新しい値段（小さい順に並んだ観測値の中央）を読む。形が少しでも違えば None（予想をしないだけで、今までの道で試す）。
    12-31：本物の 16 の集約の契約で、入った後の AnswerUpdated と 16 件とも同じ値だった。報告の中身は 時刻・観測した人・観測値の並び・もう 1 語。"""
    word = lambda b, i: int.from_bytes(b[32 * i:32 * i + 32], "big")  # noqa: E731
    try:
        s = tx["input"]
        d = bytes.fromhex(s[10:]) if s.startswith(FORWARD) else b""
        size = word(d, 2)
        if word(d, 1) != 64 or len(d) < 96 + size or d[96:100].hex() != TRANSMIT:
            return None
        a = d[100:96 + size]
        at = word(a, 3)
        if at % 32 or at + 32 > len(a):
            return None
        n, rep = word(a, at // 32), a[at + 32:]
        k = word(rep, 4)
        if not 1 <= k <= 31 or n != 32 * (5 + k) or len(rep) < n or word(rep, 2) != 128:
            return None
        seen = [word(rep, 5 + i) for i in range(k)]
        return seen[k // 2] if seen == sorted(seen) and 0 < seen[0] and seen[-1] < 1 << 96 else None
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


class Fee(int):
    """更新の取引のガス価格。値そのものは上限（maxFeePerGas。ガス代・上限・残高はこれで数える）、tip はチップ。
    legacy と、チップ＝上限の type 2 は tip も同じ値。jump：更新の次の組の先頭に並ぶための値段（bid）。"""
    jump = False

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


def as_call(tx):
    """見えた取引を、試算に並べる形にする。"""
    return {"from": tx["from"], "to": tx["to"], "data": tx["input"], "gas": tx["gas"]}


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
        self.done, self.spent = {}, deque(maxlen=200)      # spent：直前の勝ちから後に出した [時刻, 使ってよいガス代の上限 wei（取り消しと分かったら、実際に払った額）]
        self.paid = {}                              # 出した清算のハッシュ → spent の行
        self.box = api.outbox(self.n)      # 番号は、同じチェーンを見張る bot.py の送信と共有する
        self.ms = []
        # 先に署名した 1 本目：{(番号, チップ, 上限): 署名済みの取引}。別のプールで署名する（api.submit の POOL の中で待つと詰まる）
        self.after, self.after_lock = {}, threading.Lock()      # 更新の取引 → 入ったブロックの受領書と、その後の清算（_found）
        self.anchors, self.alock, self.pre_pool, self.pre_job, self.pre_day = OrderedDict(), threading.Lock(), ThreadPoolExecutor(2), None, ["", 0]
        # 12-31 早い道
        self.marks, self.lt = {}, {}                # 更新の宛先 → [(資産, 値段の決まり方, 上限 か 元が同じ資産)]／資産 → 清算の線（1 万分の何か）
        self.fast_pool, self.fast = ThreadPoolExecutor(16), self.s.setdefault("fast", {})      # 軽い試算・署名・並行の大きい試算（共有の POOL が混む急落の日に待たない）
        self.fast.update(on=FAST)
        self.fast_signed = ["", 0]                  # 早い道で署名した数（日ごと）
        self.recent, self.looked = deque(maxlen=12), deque(maxlen=400)     # 見えた更新（時刻, 取引, 宛先, 値段, 新しい値段）／更新ごとに見た人（時刻, 見た人, 近いのに案が無かった人, ブロック, 値段の動く資産）
        self.taken_at = [0.0, 0]                    # 取られた清算の記録を最後に読んだ時刻・どのブロックまで読んだか
        self.missed, self.told, self.log_day = {}, {}, ["", {}]      # 試して割れていなかった人 → (時刻, HF の見込み)／割れたと数えた人 → 時刻／書いた行の数
        self.jumped = {}                 # 高い値段で出した借り手 → (更新の取引, うちの番号, 見張りの側に付けた印)
        self.used, self.from_prev, self.hf_read = OrderedDict(), {}, (None, "")      # (担保, 借入, 道) → 使ったガス／借り手 → (割れる前の試算, 案)／HF を読む中身の控え
        self.booked, self.born = {}, time.time()    # 借り手 → (時刻, 帳面で決めた案, その時の HF)／起動した時刻
        self.gaps, self.steps_ms, self.drill_at = deque(maxlen=3000), {}, 0.0      # 予想と試算の HF の差（bps）／工程 → 最近の ms／最後に練習した時刻

    amounts = staticmethod(amounts)      # Aave v2（follow_v2.py）は半分だけ
    plan_amounts = staticmethod(plan_amounts)      # Aave v2 には端数の決まりが無い（follow_v2.py は何も外さない）
    MORE_GETS = ()

    # ---- 準備 ----
    def load_feeds(self):
        """Aave の値段の出どころをたどり、更新の宛先になる契約の一覧を作る（出どころ → aggregator() など 3 段）。"""
        a, ch = self.api, self.ch
        assets = list(ch.reserves)
        res = a.multicall(self.n, [(ch.oracle, a.sel("getSourceOfAsset(address)") + encode(["address"], [x])) for x in assets])
        src = {x: "0x" + b[12:32].hex() for x, (ok, b) in zip(assets, res) if ok and len(b) >= 32}
        cur, kids = set(src.values()), {}
        seen = set(cur)
        gets = [a.sel(g) for g in ("aggregator()", "BASE_TO_USD_AGGREGATOR()", "ASSET_TO_USD_AGGREGATOR()", "ASSET_TO_PEG()", "PEG_TO_BASE()")] + list(self.MORE_GETS)
        for _ in range(3):
            q = [(x, g) for x in cur for g in gets]
            got = {k: "0x" + b[12:32].hex() for k, (ok, b) in zip(q, a.multicall(self.n, q)) if ok and len(b) == 32 and not any(b[:12]) and any(b[12:])}
            kids.update(got)
            cur = set(got.values()) - seen
            seen |= cur
            if not cur:
                break
        # 清算の上乗せ（getReserveData の設定の 32〜47 ビット。10500 = 5%）
        for x, (ok, b) in zip(assets, a.multicall(self.n, [(ch.c["pool"], a.S_RDATA + encode(["address"], [x])) for x in assets])):
            v = int.from_bytes(b[:32], "big") >> 32 & 0xFFFF if ok else 0
            if 10000 < v < 13000:
                self.bonus[x] = v / 1e4
            if ok:
                self.lt[x] = int.from_bytes(b[:32], "big") >> 16 & 0xFFFF
        self.feeds, self.feeds_at = seen, time.time()
        self.s["feeds"] = len(seen)
        if getattr(ch, "hf", None) is not None:      # 予想に使う対応（計測だけの市場 follow_v2 には要らない）
            try:
                self.marks = self.mark(src, kids, gets)
            except Exception as e:  # noqa: BLE001  対応が作れなくても、今までの道はそのまま動く（予想をしないだけ）
                self.marks = {}
                self._err(e)
            self.s["marks"] = {str(k): sum(x[1] == k for v in self.marks.values() for x in v) for k in ("same", "cap", "ratio", None)}

    def mark(self, src, kids, gets):
        """更新の宛先 → [(資産, 決まり方, 相手)]。same：更新の値がそのまま値段／cap：上限（相手）つき／ratio：元の資産（相手）の値段 × ゆっくり動く比率／None：決められない。"""
        a, out, base = self.api, {}, {}
        agg, ratio, cap = gets[:3]
        for x, s in src.items():
            todo, done = [(s, "same")], {s}
            while todo:
                at, how = todo.pop()
                out.setdefault(at, []).append((x, how))
                if how == "same":
                    base.setdefault(at, x)             # この番地の値が、そのまま値段になる資産
                for g in gets:
                    to = kids.get((at, g))
                    if to and to not in done:
                        done.add(to)
                        todo.append((to, how if g == agg else {cap: "cap", ratio: "ratio"}.get(g) if at == s else None))
        capped = sorted({x for rows in out.values() for x, how in rows if how == "cap"})
        got = a.multicall(self.n, [(src[x], a.sel("getPriceCap()")) for x in capped]) if capped else []
        top = {x: int.from_bytes(b[:32], "big") for x, (ok, b) in zip(capped, got) if ok and len(b) >= 32}
        rows = {}
        for at, xs in out.items():
            for x, how in xs:
                to = top.get(x) if how == "cap" else base.get(at) if how == "ratio" else None
                rows.setdefault(at, []).append((x, how if how == "same" or to else None, to))
        return rows

    def plans_of(self, u):
        """この人の案（良い順）。見張りの側が割れる前に試して通った組（使うガスも分かっている）と帳面の組が先、次に見積もりだけの案（make_plan）、
        どれも無ければ、ほかの人に通った道のあてはめ。"""
        b = getattr(self.ch, "batch", None)
        if b is None:
            return self.plans.get(u, (0, []))[1]
        out, (at, book, _) = self.tested(u, b), self.booked.get(u, (0.0, [], 0.0))
        if book and time.time() - at < BOOK_SEC + 3 * PREP_SEC:
            out = sorted(out + book, key=lambda p: -p["est_usd"])
        return out or self.plans.get(u, (0, []))[1] or self.lend(u, b)

    @staticmethod
    def spare(ps):
        """1 番目の案が駄目だった時の控えの番号。帳面の組とほかの組のうち、1 番目と違う方（同じ作りの組は、同じ理由で落ちやすい）。無ければ 2 番目。"""
        step = [p["fee"].startswith("step:") for p in ps]
        return next((i for i, x in enumerate(step) if x != step[0]), min(1, len(ps) - 1))

    def tested(self, u, b):
        """割れる前の試算（batch.py の prev）で通った組 → 案（良い順）。同じ試算の間は使い回す。"""
        was = b.prev.get(u)
        if not was or time.time() - was[0] > READY_SEC:
            return []
        memo = self.from_prev.get(u)
        if memo is None or memo[0] is not was:
            _, debt, rows = was
            px, res, out = self.ch._px[1].get(debt.lower()), (self.ch.reserves or {}).get(debt.lower()), []
            at, h = b.tried.get(u, (0.0, 1.0))       # 最後に「割れる前の試算」をした時刻と、その時の HF
            down = max(0.0, 1 - EARLY_HF / h) if at >= was[0] and h else 0.0
            for j in b.top(rows, 2 * TOP_JOBS) if px and res else ():
                unit = px / 10 ** res[3] / 1e8
                usd = (rows[j][0] - j[2] * self.bonus.get(j[0].lower(), 1.05) * down) * unit
                if usd > 0:
                    out.append({"est_usd": round(usd, 4), "collateral": j[0], "debt": debt, "amount": j[2], "fee": j[3], "path": j[4],
                                "debt_price": px, "debt_dec": res[3], "gas_used": rows[j][1]})
            memo = self.from_prev[u] = (was, sorted(out, key=lambda p: -p["est_usd"]))
        return memo[1]

    def held(self, u):
        """見張りが読んである量 × いまの値段 → (借入, 担保)。[(資産, 量, 桁, 値段, USD)] を大きい順に。古ければ None。"""
        (t, rows), px = getattr(self.ch, "_held", {}).get(u, (0.0, None)), self.ch._px[1]
        if not rows or time.time() - t > HELD_OLD_SEC:
            return None
        out = ([], [])
        for a, n, dec, side in rows:
            out[side].append((a, n, dec, px.get(a, 0), n * px.get(a, 0) / 10 ** dec / 1e8))
        return tuple(sorted(x, key=lambda r: -r[4]) for x in out)

    def lend(self, u, b):
        """案の無い人（急に近づいた人）：同じ担保・借入でほかの人に通った道から、問い合わせ無しで案を作る。見込みの額は粗い（送るかは試算が決める）。"""
        pos = self.held(u)
        d = b.debt_of(pos[0]) if pos and pos[1] else None
        if d is None:
            return []
        c, total = pos[1][0], sum(x[4] for x in pos[0])
        at, ways = b.good.get((c[0].lower(), d[0].lower()), (0.0, []))
        if not ways or time.time() - at > LEND_SEC or not d[1]:
            return []
        bonus, out = self.bonus.get(c[0], 1.05), []
        for amt, real in self.plan_amounts(self.amounts(d[1], d[4], total), d[1], d[4], c[4], bonus, total):
            usd = real * d[4] / d[1]
            out.append({"est_usd": round(usd * (bonus - 1) / 2, 4), "collateral": c[0], "debt": d[0], "amount": amt, "fee": ways[0][0], "path": ways[0][1],
                        "debt_price": d[3], "debt_dec": d[2], "lent": True, "usd": usd})
        return sorted(out, key=lambda p: (p["usd"] > LEND_USD, -p["usd"]))[:TOP_JOBS]      # 1 本の道では大きい額は通りにくい：LEND_USD までの、いちばん大きい額から

    def by_book(self, near):
        """売り場の帳面（book.py）で、近くて大きい人の組を決めておく。near：[(HF, 借り手)]。計算が重いので prep のとき（20 秒ごと）だけ、前に決めてから動いた人だけ。"""
        ch, now = self.ch, time.time()
        shelf = ch.shelf() if hasattr(ch, "shelf") else None
        big = []
        for h, u in near if shelf is not None else ():
            pos = self.held(u) if h < BOOK_HF else None
            d = shelf.b.debt_of(pos[0]) if pos and pos[1] else None
            if d is not None and d[4] >= BOOK_USD:
                big.append((d[4], h, u, pos, d))
        todo = []
        for x in sorted(big, key=lambda x: -x[0])[:BOOK_MAX]:
            at, _, was = self.booked.get(x[2], (0.0, [], 0.0))
            if now - at > BOOK_SEC or abs(x[1] - was) >= BOOK_MOVE:
                todo.append(x)
        if not todo or not shelf.fresh():
            return
        t, edges, px = time.time(), shelf.book.curves(), {a: p / 1e8 / 10 ** ch.reserves[a][3] for a, p in ch._px[1].items() if p and a in ch.reserves}
        for _, h, u, pos, d in todo:
            if time.time() - t > BOOK_WORK:      # 残りの人は次の回に
                self.s["book_cut"] = self.s.get("book_cut", 0) + 1
                break
            rows = shelf.one(u, pos, edges, px) or []
            self.booked[u] = (time.time(), [{"est_usd": round(v, 4), "collateral": j[0], "debt": d[0], "amount": j[2], "fee": j[3], "path": j[4],
                                             "debt_price": d[3], "debt_dec": d[2], "gas_used": g} for v, j, g, _, _ in rows], h)
        self.s["booked"], self.s["book_ms"] = sum(1 for x in self.booked.values() if x[1]), round((time.time() - t) * 1000)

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
        watch, hf = list(ch.watch), self.hf_now()
        if hf is not None:      # 12-31：見張りが毎ブロック読んでいる HF（前は、ここでも 20 秒ごとに全員を読み直していた）
            near = [(hf[u], u) for u in watch if 1 <= hf.get(u, 0.0) < NEAR_HF]
            old = [u for u in watch if 1 <= hf.get(u, 0.0) < GUESS_HF and time.time() - ch._held.get(u, (0.0,))[0] > HELD_OLD_SEC / 2]
            if old:
                try:
                    ch.read_held(old)      # 予想に使う量。1.01 未満の人は見張りの側が 5 秒ごとに読んでいる
                except Exception as e:  # noqa: BLE001  読めなければ、その人の予想をしないだけ
                    self._err(e)
        else:
            res = a.multicall(self.n, [(ch.c["pool"], a.S_UAD + encode(["address"], [u])) for u in watch]) if watch else []
            near = [(h, u) for u, (ok, b) in zip(watch, res) if ok and 1 <= (h := int.from_bytes(b[160:192], "big") / 1e18) < NEAR_HF]
        near.sort()
        # 12-24：見張りの幅が足りているかを数字で見る（HF が NEAR_HF 未満の人数と、切り捨てた後のいちばん遠い人の HF）
        self.s["near_band"] = len(near)
        near = near[:NEAR_MAX]
        self.near = near
        self.s["near"] = len(near)
        self.s["near_max_hf"] = round(near[-1][0], 5) if near else None
        now, b = time.time(), getattr(ch, "batch", None)
        for _, u in near:
            old = self.plans.get(u)
            if b is not None and self.tested(u, b):      # 割れる前の試算で通った組がある人は、見積もり（1 人に何回も聞く）を省く
                continue
            if old is None or now - old[0] > PLAN_SEC:
                if time.time() - now > PREP_SEC:      # 急落の日に近い人が急に増えた：残りは、次の回にその時の近い順で
                    self.s["prep_cut"] = self.s.get("prep_cut", 0) + 1
                    break
                try:
                    self.plans[u] = (time.time(), self.make_plan(u))
                except Exception as e:  # noqa: BLE001
                    self._err(e)
        keep = {u for _, u in near}
        for u in [u for u, x in self.plans.items() if u not in keep and now - x[0] > PLAN_SEC]:      # 出入りする人の案は、古くなるまで残す
            self.plans.pop(u, None)
        for d in (self.from_prev, self.booked, self.missed):
            for u in set(d) - keep - set(watch):
                d.pop(u, None)
        if b is not None:
            try:
                self.by_book(near)
            except Exception as e:  # noqa: BLE001  帳面で決められなくても、ほかの案で動く
                self._err(e)
        plans = {u: p for _, u in near if (p := self.plans_of(u))}
        self.s["planned"] = len(plans)
        self.s["best_plans"] = [{"user": u, "hf": round(h, 5), "est_usd": plans[u][0]["est_usd"]} for h, u in near if u in plans][:5]
        self.balance, self.native = ch.balance_quote(), ch.native_usd()
        self.s["prep_sec"] = round(time.time() - now, 2)      # 12-24：計画の作り直しにかかった秒（値下がりの日に 20 秒の周期に収まっているかを見る）
        self.sum_up()

    def hf_now(self):
        """見張りが毎ブロック読んでいる HF {借り手: HF}（全員の見直しが途中で入れ替えることがあるので、使う側は 1 回だけ取る）。古ければ None。"""
        hf = getattr(self.ch, "hf", None)
        return hf if hf and time.time() - getattr(self.ch, "head_at", 0.0) < HF_OLD_SEC else None

    @staticmethod
    def how_seen(u, who):
        """この人を、直前の更新（who：looked の行）で見ていたか。no_update：更新が見えていない／no_plan：近いのに案が無かった／not_looked：割れないと見た（または見張りにいない）。"""
        return "no_update" if not who else "looked" if any(u in x[1] for x in who) else "no_plan" if any(u in x[2] for x in who) else "not_looked"

    def tally(self):
        """割れたと見張りの側で分かった人（ch.fell）を、直前の更新で見ていた人・見ていなかった人に分けて数える。見ていなかった人は記録に書く（1 日の行の上限は LOG_DAY）。"""
        looked, s = list(self.looked), self.s.setdefault("fell", {"looked": 0, "no_plan": 0, "not_looked": 0, "no_update": 0})
        for u, t in list(getattr(self.ch, "fell", {}).items()):
            usd = getattr(self.ch, "uad", {}).get(u, 0.0)
            if usd < OUT_USD or t < self.born + 60 or t - self.told.get(u, 0.0) < 600:      # ごく小さい人・起動の前から割れていた人・もう数えた人（一部だけ清算されると、時刻が新しくなる）
                continue
            self.told[u] = t
            k = self.how_seen(u, [x for x in looked if t - OUT_SEC < x[0] < t + 1])
            s[k] += 1
            if k != "looked" and self.may_log("follow_out"):
                self.api.log_event({"event": "follow_out", "chain": self.n, "t": t, "block": getattr(self.ch, "head_no", 0), "user": u, "why": k, "debt_usd": round(usd, 2)})
        for u in [u for u, t in self.told.items() if time.time() - t > 3600]:
            self.told.pop(u, None)

    def taken(self):
        """取られた清算（Aave の LiquidationCall の記録）を 1 分に 1 回まとめて読み、その人を直前の更新で見ていたかに分けて [件数, 返済額 USD] を数える。
        更新のすぐ後ろで取られた人は、ブロックの終わりにはもう割れていないので、tally には出ない（静かな日は 34 件中 31 件が、更新から 10 ms 以内に取られていた）。
        直前の更新：その人の担保か借入の値段が動く物だけ。broken：前から割れて残っていた人（見張りの側の担当）／not_watched：見張りにいない／mine：うちが取った。"""
        try:
            ch, now, hi = self.ch, time.time(), getattr(self.ch, "head_no", 0) - 2      # 2：新しいブロックの記録がまだ揃っていない口がある
            if hi <= 0 or now - self.taken_at[0] < TAKEN_SEC:
                return
            lo, self.taken_at[0] = self.taken_at[1], now
            logs = self.api.get_logs(self.n, ch.c["pool"], self.api.T_LIQCALL, max(lo + 1, hi - 200), hi) if 0 < lo < hi else []
            self.taken_at[1] = max(lo, hi)      # 読めなかった回は進めない（次の回に続きから）
            px, seen, watch, s = ch._px[1], list(self.looked), set(ch.watch), self.s.setdefault("taken", {})
            for x in logs:
                c, d, u = ("0x" + v[-40:].lower() for v in x["topics"][1:4])
                data, b, res = bytes.fromhex(x["data"][2:]), int(x["blockNumber"], 16), (ch.reserves or {}).get(d)
                usd = int.from_bytes(data[:32], "big") * px.get(d, 0) / 10 ** res[3] / 1e8 if res else 0.0
                if usd < OUT_USD:
                    continue
                who = [v for v in seen if b - TAKEN_BACK <= v[3] < b and (c in v[4] or d in v[4])]
                k = self.how_seen(u, who)
                if data[76:96].hex() == str(ch.contract or "")[2:].lower():
                    k = "mine"
                elif k != "looked" and (u in self.told or u not in watch):
                    k = "broken" if u in self.told else "not_watched"
                n, v = s.get(k, (0, 0.0))
                s[k] = [n + 1, round(v + usd, 2)]
                if self.may_log("follow_taken"):
                    self.api.log_event({"event": "follow_taken", "chain": self.n, "t": round(now, 1), "block": b, "index": int(x["transactionIndex"], 16), "user": u, "why": k,
                                        "updates": len(who), "debt_usd": round(usd, 2), "tx": x["transactionHash"]})
        except Exception as e:  # noqa: BLE001  数えられなくても、本体は止めない
            self._err(e)

    def may_log(self, kind):
        """今日の行数が上限の中か（急落の日に、記録のファイルが膨らまないように）。書かなかった数は log_cut。"""
        day = time.strftime("%Y-%m-%d", time.gmtime())
        with self.alock:
            if self.log_day[0] != day:
                self.log_day[:] = [day, {}]
            n = self.log_day[1][kind] = self.log_day[1].get(kind, 0) + 1
        if n > LOG_DAY[kind]:
            self.s["log_cut"] = self.s.get("log_cut", 0) + 1
        return n <= LOG_DAY[kind]

    def prep_loop(self):
        while True:
            try:
                if not self.api.live_twin(self.n):
                    self.prep()
                    self.tally()
                    if self.api.MODE == "send":
                        self.api.rpc(self.n, "qd_warm", [2], 4)      # 送信の接続を開いたままにする
                    threading.Thread(target=self.taken, daemon=True).start()      # 急がない列は遅いことがあるので、準備を待たせない
            except Exception as e:  # noqa: BLE001
                self._err(e)
            time.sleep(PREP_SEC)

    # ---- 予想（手元の計算だけ。先に試す人・先に署名する人を選ぶため） ----
    def moved(self, agg, tx):
        """更新が入った後の値段 {資産: 8 桁の値段。決められない資産は None}。更新の中身が読めない・対応が無い・いまの値段が古ければ None（予想しない）。"""
        at, px = getattr(self.ch, "_px", (0.0, {}))
        ans = report_answer(tx) if agg in self.marks and time.time() - at < PX_OLD_SEC else None
        if not ans:
            return None
        out = {}
        for a, how, x in self.marks[agg]:
            old, v = px.get(a), None
            if how == "same":
                v = ans
            elif how == "cap":
                v = min(ans, x)
            elif how == "ratio" and old and px.get(x):
                v = old * ans // px[x]
            out[a] = v if v and old and old < 2 * v < 4 * old else None      # 桁の違い・読み間違いの用心
        return out

    def expect(self, agg, tx, price):
        """(先に並べる前の更新, 新しい値段)。前の更新：まだ値段に出ていない、別の値段の元のもので、この更新より先に入るもの（同じ値段なら着いた順）。"""
        new, front, now = self.moved(agg, tx), {}, time.time()
        if new is None or price is None:
            return [], new
        px = self.ch._px[1]
        for t, x, g, p, v in list(self.recent) if STACK else ():
            if g != agg and now - t < STACK_SEC and p.tip >= price.tip and p >= price and any(n and px.get(a) and abs(n / px[a] - 1) > 2e-6 for a, n in v.items()):
                front.pop(g, None)      # 同じ元の更新は、新しい方だけ
                front[g] = (x, v)
        self.recent.append((now, tx, agg, price, new))
        front = list(front.values())[-STACK_MAX:]
        for _, v in front:
            new = {**v, **new}
        return [x for x, _ in front], new

    def guess(self, u, hf, new):
        """更新が入った後の HF の見込み。見張りの読んだ HF に、担保と借入の値打ちの変わり方だけを掛ける。量が古い・動く資産の値段が決められない人は None。
        清算の線が資産ごとの表と合わない人（eMode の人）は、線を全部同じとみなした時と、資産ごとの表で見た時の、低い方（組の外の担保も持つ人は、どちらとも少しずれる。割れるかは試算で決まる）。"""
        t, rows = self.ch._held.get(u, (0.0, None))
        if not rows or time.time() - t > HELD_OLD_SEC:
            return None
        px, c0, c1, w0, w1, d0, d1 = self.ch._px[1], 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        for a, n, dec, side in rows:
            p = px.get(a)
            q = new.get(a, p)
            if not n:
                continue
            if not p or q is None:
                return None
            v = n * p / 10 ** dec
            m = v * q / p
            if side:
                w = self.lt.get(a, 0)
                c0, c1, w0, w1 = c0 + v, c1 + m, w0 + v * w, w1 + m * w
            else:
                d0, d1 = d0 + v, d1 + m
        if not c0 or not d0:
            return None
        own = w1 / w0 if w0 else c1 / c0
        return hf * (own if w0 and abs(w0 / 1e4 / d0 / hf - 1) < 0.005 else min(own, c1 / c0)) * d0 / d1

    def people(self, new):
        """([(HF の見込み, 借り手)] を近い順に, 予想できた人 {借り手: 更新の後の HF})。見張りが毎ブロック読んでいる HF から取る。
        前は 20 秒前の一覧で、急落の日は、割れる人が入っていないことがあった。見張りの HF が無ければ、前と同じ一覧。"""
        hf = self.hf_now()
        if hf is None:
            return list(self.near), {}
        rows, after = [], {}
        for u in list(self.ch.watch):
            h = hf.get(u, 0.0)
            if h >= 1:                       # もう割れている人は、見張りの側が試している
                g = self.guess(u, h, new) if new else None
                if g is not None:
                    after[u] = g
                rows.append((h if g is None else g, u))
        return sorted(rows), after

    def compare(self, after, hf, head, note):
        """予想と試算の HF の差（bps）と、外れた人の数を残す。予想のもとと試算のもとが、同じブロックの状態のときだけ。"""
        if not after or not head or note.get("no") != head + 1:
            return
        g = self.s.setdefault("guess", {"broke_not_guessed": 0, "guessed_not_broke": 0, "right": 0})
        for u, h in hf.items():
            x = after.get(u)
            if x is not None and h > 0:
                self.gaps.append(abs(x / h - 1) * 1e4)
                if h < 1 or x < 1:
                    g["right" if h < 1 and x < 1 else "broke_not_guessed" if h < 1 else "guessed_not_broke"] += 1

    def took(self, step, ms):
        """工程ごとの所要（ms。最近 50 回）。まとめは sum_up。"""
        self.steps_ms.setdefault(step, deque(maxlen=50)).append(ms)

    def sum_up(self):
        mid = lambda x, q: round(x[int((len(x) - 1) * q)], 2)  # noqa: E731
        x = sorted(list(self.gaps))
        if x:
            self.s["guess_bps"] = {"n": len(x), "p50": mid(x, 0.5), "p95": mid(x, 0.95), "max": round(x[-1], 2)}
        x = sorted(getattr(getattr(self.ch, "signer", None), "pings", ()))
        if x:
            self.s["kms_ping_ms"] = {"p50": mid(x, 0.5), "p90": mid(x, 0.9), "n": len(x)}      # 署名の口まで（接続を温める往復。署名はしない）
        self.fast["ms"] = {k: {"p50": mid(x, 0.5), "p90": mid(x, 0.9), "n": len(x)} for k, v in list(self.steps_ms.items()) if (x := sorted(list(v)))}

    # ---- 早い道（予想 → 軽い試算と署名を同時に → 守り → 出す） ----
    def hurry(self, fn, *args):
        """この間の読み取りを、急ぎの並走（中継が速い 3 か所に同時に聞き、最初の答えを返す。bot.py の RACE_ON）にする。計測だけの市場（follow_v2）では使わない。"""
        tl = getattr(self.api, "_TL", None)
        if tl is None or self.api.MODE == "measure":
            return fn(*args)
        tl.race = True
        try:
            return fn(*args)
        finally:
            tl.race = False

    def gas_for(self, p):
        """この案のガスの枠。前の試算などで使ったガスが分かっていれば、見張りの側（bot.gas_room）と同じ決め方（× 1.3 ＋ 10 万。契約が利益でガスを足す回の分も入れる）。
        分からない 1 本の道は GAS_FIRST、分けて売る組は上限。"""
        cap, used = gas_cap(p), p.get("gas_used") or self.used.get((p["collateral"], p["debt"], p["fee"]))
        if not used:
            return GAS_FIRST if cap == GAS_SIM else cap
        return self.api.gas_room({"gas_used": used, "gas_max": cap}, getattr(self.ch, "fills", False) is True and (self.balance or 0) < self.api.FILL_BELOW_WEI)

    def bid(self, price, est, plan, gas):
        """うちの清算の値段 → (値段, 更新の次の組の先頭に並ぶ値段か)。est：見込みの利益（ドル）。払えなければ、更新と同じ値段。"""
        if JUMP and est >= JUMP_USD:
            for g in JUMP_GWEI:
                b = Fee(g * 10 ** 9)
                b.jump = True
                if b <= getattr(price, "tip", price):      # 更新の方が高い：前と同じ
                    break
                cost = self.gas_cost({"gas_fix": gas}, b)[1]
                if cost <= JUMP_SHARE * est and self.why_not({**plan, "profit_usd": est}, gas, cost, b) is None:
                    return b, True
        return price, False

    def rebid(self, tx, best, price, ev):
        """いちばん大きい人の「試算の利益」で、値段を決め直す → (値段, 記録)。price：いまの値段（ガスの枠を数えるためだけに使う）。"""
        price, jump = self.bid(gas_price(tx), best["profit_usd"], best, self.gas_cost(best, price)[0])
        ev = {k: v for k, v in ev.items() if k != "jump"}
        return price, {**ev, "jump": price / 1e9} if jump else ev

    def stopped(self):
        """停止スイッチ。守りを通した後に待つ所（組が閉じるまで・署名）の後で、もう一度見る。"""
        k = getattr(self.api, "KILL", None)
        return bool(k and k.exists())

    def fit(self, near, after, plans, again=()):
        """予想で割れて、いま出していない・試したばかりでない人を、見込みの大きい順に。again：同じ更新で、もう 1 回だけ出してよい人（once_more）。"""
        ch, now, out = self.ch, time.time(), []
        for u in sorted((u for _, u in near if after.get(u, 9.0) < FAST_HF), key=lambda u: -plans[u][0]["est_usd"]):
            t, was = self.missed.get(u, (0.0, 9.0))
            if not (now - self.done.get(u, 0) < 10 and u not in again or now - t < AGAIN_SEC and after[u] > was - AGAIN_MOVE or u in getattr(ch, "inflight", ()) or u in getattr(ch, "busy", ())):
                out.append(u)
        return out

    def aim(self, near, after, plans, price, again=()):
        """早い道で試す人と、うちの値段 → ([choose の行], 値段, 次の組の先頭に並ぶ値段か)。値段は、試す人のうち見込みがいちばん大きい人で決める。"""
        us, jump = self.fit(near, after, plans, again), False
        if us:
            p = plans[us[0]][0]
            price, jump = self.bid(price, p["est_usd"], p, self.gas_for(p))
        return self.choose(us, plans, price), price, jump

    def choose(self, us, plans, price):
        """その値段で送れる人（見込みの額で why_not を見る）を、FAST_MAX 人まで → [(借り手, 案, ガス, 費用)]。us：fit の答え。"""
        out, room = [], GAS_SPEC
        for u in us:
            p = plans[u][0]
            gas = self.gas_for(p)
            cost = self.gas_cost({"gas_fix": gas}, price)[1]
            if gas > room or self.why_not({**p, "profit_usd": p["est_usd"]}, gas, cost, price):
                continue
            out.append((u, p, gas, cost))
            room -= gas
            if len(out) == FAST_MAX:
                break
        return out

    def numbers(self, pending, k):
        """次に使う番号を k 個、押さえずに見る（1 人目は box.claim、2 人目からは send_more と同じ決まり）。"""
        box = self.box
        with box.lock:
            holes, n = sorted(x for x in box.holes if x >= max(pending, box.done + 1)), box.next_nonce(pending)
        return (holes[:1] + [n + i for i in range(k)])[:k]

    def may_sign(self):
        """早い道の署名を 1 つ使ってよいか（1 日の合計は PRESIGN_MAX_DAY まで）。"""
        day = time.strftime("%Y-%m-%d", time.gmtime())
        with self.alock:
            for d in (self.pre_day, self.fast_signed):
                if d[0] != day:
                    d[:] = [day, 0]
            if self.pre_day[1] >= PRESIGN_MAX_DAY:
                self.fast["over_day"] = self.fast.get("over_day", 0) + 1
                return False
            self.pre_day[1] += 1
            self.fast_signed[1] += 1
            self.fast["signed_today"] = self.fast_signed[1]
            return True

    def _sign(self, x):
        t = time.time()
        raw = self.api.sign_tx(x["tx"], self.ch.signer)
        self._sign_ms(t)
        x.setdefault("signed_at", time.time())
        return raw

    @staticmethod
    def first_of(jobs, sec):
        """同じ署名を 2 つ頼んだうち、先に終わった方（署名は 90% が 85 ms と遅い時がある）。失敗した方は飛ばす。どちらも駄目なら None。"""
        end, left = time.time() + sec, set(jobs)
        while left:
            done, left = wait(left, max(0.0, end - time.time()), FIRST_COMPLETED)
            if not done:
                return None
            for j in done:
                if j.exception() is None:
                    return j.result()
        return None

    def light(self, tx, txs, front=()):
        """軽い試算：［まだ入っていない前の更新 →］更新 → 清算（txs。署名する取引と宛先・中身・ガスの枠が同じ）だけを順に。HF は読まない。急ぎの並走で聞く。
        → (更新が成功したか, [清算の答え], 試したブロックの番号)。署名も送信もしない。"""
        calls = [as_call(x) for x in (*front, tx)] + [{"from": self.api.OWNER, "to": x["to"], "data": x["data"], "gas": hex(x["gas"])} for x in txs]
        r = self.hurry(self.ask, calls, LIGHT_SEC)
        c, k = r["calls"], len(front)
        if len(c) != len(calls):
            raise RuntimeError(f"light: {len(c)} answers for {len(calls)} calls")
        return c[k]["status"] == "0x1", c[k + 1:], int(r.get("number") or "0x0", 16)

    def begin(self, tx, front, chosen, price):
        """早い道の始め：軽い試算を先に出し、その間に、同じ中身の清算の署名を始める（1 人目は同じ署名を 2 つ頼んで早い方を使う）。
        中身は先に決まる：ガスの枠＝gas_for、最低利益＝費用＋余裕、値段＝更新と同じ（2 人目からは +1 wei）、番号＝次に使うはずの番号。"""
        if not chosen or self.api.quiet(self.n):
            return None
        ch, rows = self.ch, []
        n = ch.newest("nonce") if SEND and self.api.MODE == "send" else None      # 見張りの側が毎ブロック聞いている（待たない）
        pending = int(n, 16) if n else None
        nums = self.numbers(pending, len(chosen)) if n else [0] * len(chosen)
        for i, (u, p, gas, cost) in enumerate(chosen):
            least = max(self.need(p, cost), int(LEAST_PART * p["est_usd"] * 1e8 * 10 ** p["debt_dec"] / p["debt_price"]))
            rows.append({"user": u, "plan": p, "gas": gas, "least": least, "pending": pending, "jobs": [],
                         "tx": self.more_tx(self.least_data({**p, "user": u}, least), gas, price, nums[i], min(i, 1))})
        q = {"rows": rows, "t": time.time(), "head": getattr(ch, "head_no", 0), "light": self.fast_pool.submit(self.light, tx, [x["tx"] for x in rows], front)}
        self.fast["tried"] = self.fast.get("tried", 0) + 1
        for i, x in enumerate(rows if n else ()):
            x["jobs"] = [self.fast_pool.submit(self._sign, x) for _ in range(1 if i else 2) if self.may_sign()]
        return q

    def quick(self, q, big, tx, price, ev, nonce, after):
        """早い道の後半：軽い試算で通った人を、守りを今までと同じに全部通してから、先に署名した 1 本のまま出す。
        → (記録, 1 人目, 片づいた人)。だれでも同じ理由の見送りなら、片づいた人は None。使えない答え（時間切れ・古い状態）なら、今までの道に任せる。"""
        f, none = self.fast, (None, None, set())
        try:
            wait([q["light"], big], LIGHT_SEC, FIRST_COMPLETED)
            ok, got, no = q["light"].result(SLACK_SEC if big.done() and big.exception() is None else max(SLACK_SEC, q["t"] + LIGHT_SEC - time.time()))
        except Exception as e:  # noqa: BLE001
            f["failed"], f["error"] = f.get("failed", 0) + 1, f"{type(e).__name__}: {e}"[:160]
            return none
        t = time.time()
        self.took("light", (t - q["t"]) * 1000)
        if not ok:                                   # 更新がもう入っていた：大きい試算も同じ答えになる
            f["gone"] = f.get("gone", 0) + 1
            return none
        if not no or no <= q["head"]:                # 見えているブロックより古い状態で試した答え・番号の無い答え：使わない
            f["old_state"] = f.get("old_state", 0) + 1
            return none
        q["heard"], good = True, []
        for x, r in zip(q["rows"], got):
            if r["status"] != "0x1":
                why = f.setdefault("why", {})
                k = self.why(r)
                if k == LOW_PROFIT:                  # 割れてはいるが、見込みの LEAST_PART に届かない：今までの道で、同じ案を試し直す
                    q.setdefault("low", set()).add(x["user"])
                else:
                    self.missed[x["user"]] = (t, after[x["user"]])
                if k in why or len(why) < 20:
                    why[k] = why.get(k, 0) + 1
                continue
            best = self._liq_row(x["user"], x["plan"], r)
            if best["gas_used"] * GAS_SPARE <= x["gas"]:
                best.update(gas_fix=x["gas"], _signed=x if x["jobs"] else None)
            else:                                    # 署名した枠では足りなくなるかもしれない：枠を取り直して署名し直す（今までの道）
                f["tight"] = f.get("tight", 0) + 1
            good.append(best)
        if not good:
            f["none"] = f.get("none", 0) + 1
            return none
        ev = {**ev, "path": "fast", "hit": [x["user"] for x in good][:5], "ready_ms": round((t - ev["t"]) * 1000), "light_ms": round((t - q["t"]) * 1000), "ok": len(good),
              "guess_hf": [round(after[x["user"]], 5) for x in good]}
        out, first = self.each(good, tx, price, ev, nonce)
        high = [x for x in good if x.get("_why") in TOO_HIGH] if first is None and getattr(price, "jump", False) else []
        if high:      # 見込みで決めた高い値段では、だれも出せない：今までの道に渡し、大きい試算の答えと合わせて、いちばん大きい人の利益で値段を決め直す（断られた人・見張りの側が試している人は渡さない。01-01 の審査）
            f["lower"] = f.get("lower", 0) + 1
            for x in high:
                x.pop("_signed", None)
            q["good"] = high
            return out, None, {x["user"] for x in good} - {x["user"] for x in high}
        return out, first, None if out and out.get("skip") in FOR_ALL else {x["user"] for x in good}

    def why(self, r):
        """取り消しの理由の名前（bot.py の REVERT_NAMES。無ければ最初の 4 バイト）。"""
        d = str((r.get("error") or {}).get("data") or r.get("returnData") or "")[:10].lower()
        return self.api.REVERT_NAMES.get(d, d or "no_data")

    def drill(self, tx, front, user, plan, price, ms, after):
        """送らない練習（DRILL_SEC に 1 回）：本物の更新で、いちばん近い人の案を早い道の試算まで通し、工程ごとの ms を残す。割れていないので、取り消しになるのが正しい。
        署名も送信もしない（その関数をここから呼ばない）。署名は、最近の実際の署名の中央を見込みとして使う。"""
        try:
            gas = self.gas_for(plan)
            least = self.need(plan, (gas + 21000) * (price + 1) / 1e18 * self.native_usd())
            t = time.time()
            ok, got, no = self.light(tx, [self.more_tx(self.least_data({**plan, "user": user}, least), gas, price, 0, 0)], front)
            light = (time.time() - t) * 1000
            if not ok:                               # 更新がもう入っていた回は数えない（30 秒おいてやり直す）
                self.s["drill_gone"], self.drill_at = self.s.get("drill_gone", 0) + 1, time.time() - DRILL_SEC + 30
                return
            sign = (self.s.get("sign_ms") or {}).get("p50")
            row = {"t": round(time.time(), 1), **ms, "light_ms": round(light, 1), "sign_ms_est": sign, "total_ms_est": round(sum(ms.values()) + max(light, sign or 0.0), 1),
                   "hf_guess": round(after, 5), "ok": got[0]["status"] == "0x1", "why": None if got[0]["status"] == "0x1" else self.why(got[0]), "block": no}
            self.s["drills"] = self.s.get("drills", 0) + 1
            self.s["drill"] = (self.s.get("drill") or [])[-9:] + [row]
            for k, v in (("drill_light", light), ("drill_total_est", row["total_ms_est"])):
                self.took(k, v)
        except Exception as e:  # noqa: BLE001
            self.s["drill_failed"], self.s["drill_error"] = self.s.get("drill_failed", 0) + 1, f"{type(e).__name__}: {e}"[:160]

    def asking(self, since):
        """qd_pendingTx の引数。割れそうで見込みのある人がいる間だけ、3 つ目に急ぎの秒数を付ける（中継の受け取りを増やす合図。いまの中継は読まないので、動きは変わらない）。"""
        if since is None:
            return [0, 0]
        hf = self.hf_now() or {}
        near = any(1 <= hf.get(u, h) < URGENT_HF and (p := self.plans_of(u)) and p[0]["est_usd"] >= URGENT_USD for h, u in list(self.near))
        return [since, 2000] + ([URGENT_SEC] if near else [])

    # ---- 更新が見えたとき ----
    def ask(self, calls, sec):
        """calls を順に試す（最新のブロックの次に並んだ状態）→ {"calls": [...], "number": ...}"""
        st = {"calls": calls}
        if self.api.MODE != "send":
            st["stateOverrides"] = self.api.dry_override(self.ch.c)
        return self.api.rpc(self.n, "eth_simulateV1", [{"blockStateCalls": [st], "validation": False}, "latest"], sec)[0]

    def _sim(self, tx, last, front=()):
        """「［前の更新 →］更新の取引 → last」を順に試す。(更新が成功したか, last の結果)"""
        c = self.ask([as_call(x) for x in (*front, tx)] + [last], SIM_SEC)["calls"]
        return c[len(front)]["status"] == "0x1", c[len(front) + 1]

    def hf_call(self, users):
        """users の HF をまとめて読む呼び出し。同じ人の並びの間は、作った中身を使い回す（40 人で 約 2.5 ms）。"""
        a, key = self.api, tuple(users)
        k, data = self.hf_read
        if k != key:
            data = "0x" + (a.S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(self.ch.c["pool"], a.S_UAD + encode(["address"], [u])) for u in users]])).hex()
            self.hf_read = (key, data)
        return {"to": a.MULTICALL3, "data": data}

    def sim_all(self, tx, users, spec, front=(), note=None):
        """1 回の往復で「［前の更新 →］更新 → 全員の HF → 清算（見積もりの良い順）」を試す。({借り手: HF} か None, [成功した清算])。
        清算は続けて動くので、2 つ目以降は前の清算で値が動いた後の利益（少なめに出る）。割れていない人の清算は取り消しになり、後ろに影響しない。note：試したブロックの番号を入れて返す。"""
        a, k = self.api, len(front)
        calls = [as_call(x) for x in (*front, tx)] + [{**self.hf_call(users), "gas": hex(GAS_HF)}]
        for u, p in spec:
            d = a.liq_data(p["collateral"], p["debt"], u, p["amount"], p["path"], 0)
            calls.append({"from": a.OWNER, "to": self.ch.contract, "data": "0x" + d.hex(), "gas": hex(gas_cap(p))})
        r = self.ask(calls, SIM_SEC)
        if note is not None:
            note["no"] = int(r.get("number") or "0x0", 16)
        c = r["calls"][k:]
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

    def sim_hf(self, tx, users, front=()):
        ok, r = self._sim(tx, self.hf_call(users), front)
        if not ok:
            return None
        if r["status"] != "0x1":
            raise RuntimeError("hf simulation failed")
        rows = decode(["(bool,bytes)[]"], bytes.fromhex(r["returnData"][2:]))[0]
        return {u: int.from_bytes(b[160:192], "big") / 1e18 for u, (k, b) in zip(users, rows) if k}

    def sim_liq(self, tx, user, plan, front=()):
        a = self.api
        data = a.liq_data(plan["collateral"], plan["debt"], user, plan["amount"], plan["path"], 0)
        ok, r = self._sim(tx, {"from": a.OWNER, "to": self.ch.contract, "data": "0x" + data.hex(), "gas": hex(gas_cap(plan))}, front)
        if not ok or r["status"] != "0x1":
            return None
        return self._liq_row(user, plan, r)

    def on_update(self, item, now=None):
        """pending の更新 1 件。送れる清算があれば計測（SEND なら送信）する。
        12-31：予想で割れる人がいれば、早い道（begin → quick）を先に通す。大きい試算は並行で走らせ、残りの人・早い道が駄目だったときは、今までの道で続ける。"""
        t_seen, tx, again = item["t"], item["tx"], bool(item.get("again"))
        self.s["updates"] += not again
        agg = inner_target(tx)
        if agg not in self.feeds:
            return None
        self.s["aave_updates"] += not again
        item.setdefault("head", getattr(self.ch, "head_no", 0))
        t_in, price = time.time(), gas_price(tx)
        if price is not None and price.tip != price and not again:
            self.s["float_updates"] = self.s.get("float_updates", 0) + 1      # チップと上限が違う更新の数（12-24 から対象）
        front, rows, after = [], list(self.near), {}
        try:
            front, new = self.expect(agg, tx, price)
            rows, after = self.people(new)
        except Exception as e:  # noqa: BLE001  予想で失敗しても、前と同じ一覧で、今までの道を続ける
            self._err(e)
        plans, near, bare = {}, [], set()
        for h, u in rows:
            if len(near) < NEAR_MAX and h < (SPEC_HF if u in after else NEAR_HF):
                p = self.plans_of(u)
                if p:
                    plans[u] = p
                    near.append((h, u))
                else:
                    bare.add(u)
        self.looked.append((t_seen, {u for _, u in near}, bare, getattr(self.ch, "head_no", 0), {x[0] for x in self.marks.get(agg, ())}))
        if price is None or not near:
            return None
        est = lambda u: plans[u][0]["est_usd"]  # noqa: E731
        t_guess, theirs, jump = time.time(), price, False
        self.took("recv", (t_in - t_seen) * 1000)
        self.took("guess", (t_guess - t_in) * 1000)
        head = self.ch.head_no if after and self.ch._px[0] >= self.ch.head_at else 0      # 予想に使った状態のブロック（値段をまだ読み直していない間は、差を比べない）
        q = None
        try:
            if FAST and after:      # うちの値段もここで決まる。予想できない人だけの時は、試算の後（each）で決める
                who, price, jump = self.aim(near, after, plans, price, {u for u, x in list(self.jumped.items()) if x[0] == tx["hash"]} if again else ())
                q = self.begin(tx, front, who, price)
        except Exception as e:  # noqa: BLE001  早い道を始められなくても、今までの道で続ける
            self._err(e)
        # 番号（nonce）は試算と同時に読み始める（前は送る直前に読んでいた）。新しさは同じ
        nonce = self.api.submit(self.api.rpc, self.n, "eth_getTransactionCount", [self.api.OWNER, "pending"]) if SEND and self.api.MODE == "send" else None
        if nonce is not None and PRESIGN:      # 1 本目（自分あて）を、試算を待つ間に署名しておく。送るのは守りを通った後だけ
            self.pre_job = self.pre_pool.submit(self.presign, nonce, price)
        if q is None and FAST and time.time() - self.drill_at > DRILL_SEC and (one := next(((u, h) for h, u in near if u in after), None)):
            self.drill_at = time.time()
            self.fast_pool.submit(self.drill, tx, front, one[0], plans[one[0]][0], price, {"recv_ms": round((t_in - t_seen) * 1000, 1), "guess_ms": round((t_guess - t_in) * 1000, 1)}, one[1])
        # 大きい試算に並べる清算：予想できた人は、割れる見込み（SPEC_GUESS 未満）の人だけ。早い道で試している人は、控えの案（spare）
        mine = {x["user"] for x in q["rows"]} if q else set()
        turn = {u: self.spare(plans[u]) if u in mine else 0 for u in sorted([u for h, u in near if h < (SPEC_GUESS if u in after else SPEC_HF)], key=est, reverse=True)[:SPEC_MAX]}
        spec = within_gas([(u, plans[u][i]) for u, i in turn.items()], self.gas_for)
        tried = {(u, turn[u]) for u, _ in spec} | {(u, 0) for u in mine}
        users, note, out, first, over = sorted(u for _, u in near), {}, None, None, set()
        ev = {"event": "follow", "chain": self.n, "t": t_seen, "oracle_tx": tx["hash"], "gas_gwei": theirs / 1e9, "tip_gwei": theirs.tip / 1e9, "turn": item.get("not_before") or t_seen + JUMP_SEC,
              **({"jump": price / 1e9} if jump else {}), **({"again": True} if again else {}),
              "recv_ms": round((t_in - t_seen) * 1000), "guess_ms": round((t_guess - t_in) * 1000, 1), "head": getattr(self.ch, "head_no", 0), **({"stack": len(front)} if front else {})}
        if q is not None:
            big = self.fast_pool.submit(self.sim_all, tx, users, spec, front, note)
            try:
                out, first, over = self.quick(q, big, tx, price, ev, nonce, after)
            except Exception as e:  # noqa: BLE001  思わぬ答えで止まっても、今までの道で続ける（もう出した人には done の印がある）
                self._err(e)
            if over is None:
                return out
            if not q.get("heard"):           # 軽い試算の答えが使えなかった：1 番目の案は、まだ試していない
                tried = {(u, turn[u]) for u, _ in spec}
            tried -= {(u, 0) for u in q.get("low", ())}
        try:
            hf, got = big.result(2 * SIM_SEC) if q is not None else self.sim_all(tx, users, spec, front, note)
        except Exception as e:  # noqa: BLE001
            self.s["batch_failed"] = self.s.get("batch_failed", 0) + 1      # まとめた試算が通らない提供元・時間切れ：分けて、急ぎの並走で聞く
            self.s["batch_error"] = str(e)[:160]
            if first or again:      # 早い道でもう出した／2 回目：どのブロックの状態か分からない答えでは出さない（01-01 の審査）
                return out
            hf, got, tried = self.hurry(self.sim_hf, tx, users, front), [], {(u, 0) for u in mine} if q is not None and q.get("heard") else set()
        if hf is None:
            self.s["update_failed"] += 1      # もう入った後の更新など
            return out
        if again and (note.get("no") or 0) <= ev["head"]:      # 2 回目：番号が見えた直後は、口が 1 つ前のブロックの状態で答えることがある（12-30 の実測で 106 回中 22。0.05 秒後なら 53 回中 1）。更新がもう入っていても「まだ」に見える
            self.s["again_old"] = self.s.get("again_old", 0) + 1
            try:      # 組が閉じるのを待っている間に、1 回だけ聞き直す
                hf, got = self.hurry(self.sim_all, tx, users, spec, front, note)
            except Exception as e:  # noqa: BLE001
                self._err(e)
                return out
            if hf is None or (note.get("no") or 0) <= ev["head"]:      # もう入っていた・まだ古い
                return out
            self.s["again_new"] = self.s.get("again_new", 0) + 1
        t_hf = time.time()
        self.compare(after, hf, head, note)
        hit = [u for _, u in near if hf.get(u, 9) < 1 and u not in over]
        self.s["min_hf_recent"] = (self.s.get("min_hf_recent") or [])[-9:] + [round(min(hf.values()), 5)] if hf else []
        if not hit:
            return out
        got = [r for r in got if r["user"] not in over] + (q or {}).get("good", [])
        rest = [(u, p) for u in sorted(hit, key=est, reverse=True) for i, p in enumerate(plans[u][:TOP_JOBS]) if (u, i) not in tried]
        # 見積もりで一番良い組がもう通っていれば、残りを待たない（待つほど並びが後ろになる）
        if not got or any(est(u) > 1.5 * max(r["profit_usd"] for r in got) for u in hit if u not in {r["user"] for r in got}):
            more = [self.api.submit(*((self.hurry,) if i < 4 else ()), self.sim_liq, tx, u, p, front) for i, (u, p) in enumerate(rest[:12])]
            got += self.passed(more)
        ev = {**ev, "path": "old", "hit": hit[:5], "hf_ms": round((t_hf - t_seen) * 1000), "ready_ms": round((time.time() - t_seen) * 1000), "ok": len(got)}
        top = {}
        for x in sorted(got, key=lambda r: -r["profit_usd"]):
            top.setdefault(x["user"], x)
        if not top:
            self._later(ev, None)
            return out or ev
        people = list(top.values())[:MULTI_MAX - (len(over) if first else 0)]
        if not first:      # まだ 1 人も出していない：いちばん大きい人の、試算の利益で、値段を決める（見込みで決めた値段があっても、決め直す）
            may = {u for u, x in list(self.jumped.items()) if x[0] == tx["hash"]} if again else ()
            busy = {*getattr(self.ch, "inflight", ()), *getattr(self.ch, "busy", ())}
            lead = next((x for x in people if x["user"] not in busy and (x["user"] in may or time.time() - self.done.get(x["user"], 0) >= 10)), people[0])      # もう出した人・見張りの側が試している人の利益では決めない
            new, ev2 = self.rebid(tx, lead, price, ev)
            if getattr(new, "jump", False) or not getattr(price, "jump", False) or self.why_not(lead, *self.gas_cost(lead, price), price):      # 高い値段でなくなる時は、いまの値段では出せない時だけ下げる
                price, ev = new, ev2
        early = people if first else people[1:]
        if early and nonce is not None and PRESIGN and MORE_PRESIGN:
            self.presign_more(early, price, nonce, 0 if first else 2)
        got, _ = self.each(people, tx, price, ev, nonce, first)
        return got if got and (out is None or out.get("skip")) else out

    def passed(self, jobs):
        """通った清算。12-31：前は 12 件の全部を待っていて、1 件が時間切れになると、この更新の全員を見送っていた。いまは MORE_SEC までに通った物があれば、それで進む。"""
        for sec in (MORE_SEC, SIM_SEC):
            wait(jobs, sec)
            got = [r for j in jobs if j.done() and j.exception() is None and (r := j.result())]
            if got:
                return got
        for e in [j.exception() for j in jobs if j.done() and j.exception() is not None][:1]:
            self._err(e)
        return []

    def each(self, people, tx, price, ev, nonce, first=None):
        """順に見て、最初に出せた人が 1 人目。残りはそのすぐ後ろの番号で出す（12-30：一番大きい人を見張りの側が試しているだけで、ほかの全員を見送っていた）。
        first：もう出した人（早い道）。→ (返す記録, 1 人目)"""
        out = None
        for x in people:
            self.learn(x)
            got = self.decide(tx, price, x, {**ev, "follows": first} if first else dict(ev), nonce, more=first is not None)
            if first is None:
                out = out or got
                if got is not None and not got.get("skip"):
                    out, first = got, x["user"]
                elif got is not None and got["skip"] in FOR_ALL:
                    break
        return out, first

    def learn(self, x):
        """通った組が使ったガスを覚える（同じ担保・借入・道の、次の人のガスの枠に使う）。"""
        k = (x["collateral"], x["debt"], x["fee"])
        self.used[k] = max(x["gas_used"], self.used.pop(k, 0) * 9 // 10)
        while len(self.used) > 300:
            self.used.popitem(last=False)

    def native_usd(self):
        """POL の値段。prep が 20 秒ごとに読んだものを使う（更新が見えてから読むと遅れる）。"""
        if self.native is None:
            self.native = self.ch.native_usd()
        return self.native

    def gas_cost(self, best, price):
        """(ガスの上限, 最悪の費用 USD)。decide と、2 人目からの署名の前倒しが同じ値を使う。"""
        gas = best.get("gas_fix") or min(int(best["gas_used"] * 1.3), max(self.api.GAS_LIMIT_MAX, gas_cap(best)))      # gas_fix：早い道で先に署名した枠（その枠のまま試算が通っている）
        return gas, (gas + 21000) * (price + 1) / 1e18 * self.native_usd()

    def keep(self, best, price):
        """見張りの側のために残しておく残高（wei）。決まりは bot.py の Chain.keep と同じで、大きい人のときも 1,000 万ガス分は残す。計測だけの市場（follow_v2）には無い。"""
        k = getattr(self.ch, "keep", None)
        n = k(best["profit_usd"], price, self.native_usd(), self.api.KEEP_GAS[0]) if k else 0
        return min(n, JUMP_KEEP * int(price)) if self.leaps(best, price) else n

    def leaps(self, best, price):
        """次の組の先頭に並ぶ値段で出す、大きい人か。"""
        return getattr(price, "jump", False) and best["profit_usd"] >= self.api.BIG_USD

    def losing(self, worst, part=PART):
        """直前の勝ちから後に出した分と合わせて、残高の part を超えるか（1 本目はいつでも出せる）。結果が見えた取り消しは、実際に払った額で数える。"""
        used = sum(w for t, w in list(self.spent) if time.time() - t < TRY_SEC)
        return used > 0 and self.balance is not None and used + worst > part * self.balance

    def why_not(self, best, gas, cost, price):
        """いま送れない理由（送れるなら None）。decide が、試算の利益で必ず見る。早い道は、試す・署名する前にも、見込みの額で同じ物を見る（送れない間に、署名を使い切らない）。"""
        a = self.api
        if best["debt"].lower() not in a.CASH_TOKENS.get(self.n.split("@")[0], set()):
            return "not_cash"
        if best["profit_usd"] - cost < a.SAFETY_USD:
            return "not_positive"
        if getattr(price, "jump", False) and cost > SMALL_SHARE * best["profit_usd"]:      # 値段は、いちばん大きい人で決まる。取り消しの方が多い見込みなので、小さい人は割に合わない
            return "small_for_jump"
        if self.balance is not None and self.balance - self.box.wei - self.keep(best, price) < (gas + 21000) * (price + 1):      # 結果を待っている取引が使いうる分と、小口のときは次の大きい清算の分は残す
            return "balance"
        if self.losing((gas + 21000) * (price + 1), JUMP_PART if self.leaps(best, price) else PART):
            return "losing"
        return a.preflight(cost, a.day_caps(self.ch.limits, best["profit_usd"]), self.ch.ledger, self.n, price + 1, 0)

    def decide(self, tx, price, best, ev, nonce=None, more=False):
        a, ch = self.api, self.ch
        gas, cost = self.gas_cost(best, price)
        ev.update({"user": best["user"], "collateral": best["collateral"], "debt": best["debt"], "amount": best["amount"], "fee": best["fee"],
                   "profit_usd": round(best["profit_usd"], 6), "gas": gas, "gas_cost_usd": round(cost, 6),
                   "debt_price": best["debt_price"], "debt_dec": best["debt_dec"]})
        why = self.why_not(best, gas, cost, price)
        if why:
            self.s[why] = self.s.get(why, 0) + 1
            ev["skip"] = best["_why"] = why
            self._later(ev, None)
            return ev
        self.s["ready"] += 1
        with self.lock:      # 続けて来た 2 つの更新が、同じ人を同時に出さないように、見るのと書くのを一緒にする
            was = self.jumped.get(best["user"], ("",))
            second = bool(ev.get("again")) and was[0] == ev["oracle_tx"]
            if time.time() - self.done.get(best["user"], 0) < 10 and not second:      # 同じ借り手に続けて出さない（同じ更新の、2 回目の 1 本だけは出す）
                return None
            if best["user"] in getattr(ch, "inflight", ()) or best["user"] in getattr(ch, "busy", ()):      # 見張りの側が、もう出した・いま試している
                self.s["watched"] = self.s.get("watched", 0) + 1
                return None
            if second:      # 使った印：2 回目は 1 本だけ
                self.jumped[best["user"]] = ("", *was[1:])
            had, self.done[best["user"]] = self.done.get(best["user"]), time.time()
        sent, wei, broke = None, (gas + 21000) * (price + 1), False
        if SEND and a.MODE == "send":
            with self.box.lock:      # ブロックに入るころまで、見張りの側と同じ残高を二重に使わない（署名と送信の間も。前は送った後に押さえていた）
                self.box.wei += wei
            row = [time.time(), wei]
            self.spent.append(row)      # 組が閉じるのを待っている間に来た、ほかの更新の歯止めにも数える（01-01 の審査。前は出した後に足していた）
            lost, mark = getattr(ch, "lost", {}), (0, time.time() + 2 * ch.c["block_sec"])
            before = lost.get(best["user"])
            lost[best["user"]] = mark      # 結果が見えるまで、見張りの側から同じ人へ 2 本目を出さない
            try:
                sent = self.guarded_send(best, gas, cost, price, nonce, ev, more)
            except Exception as e:  # noqa: BLE001  1 人の失敗で、ほかの人・もう出した人の後始末を止めない
                broke = True            # 出した後の例外かもしれない：2 回目の印は戻さない（3 本目を出さない）
                self._err(e)
                return None
            finally:
                if not sent:      # 出せなかった：見張りの側がすぐ試せるように、印と残高を返す（1 本目がまだ飛んでいる人は、1 本目の印に戻す）
                    self._unhold(wei)
                    row[1] = 0      # 時刻も額も同じ、ほかの糸の行を消さない
                    try:
                        self.spent.remove(row)
                    except ValueError:      # 勝った後に、全部消えている
                        pass
                    with self.lock:
                        if lost.get(best["user"]) is mark:
                            if before is None:
                                lost.pop(best["user"], None)
                            else:
                                lost[best["user"]] = before
                        if had is None:
                            self.done.pop(best["user"], None)
                        else:
                            self.done[best["user"]] = had
                        if second and not broke:
                            self.jumped[best["user"]] = was
            if sent:
                if not any(x is row for x in list(self.spent)):      # 待っている間に、ほかの人の勝ちで全部消えていた
                    self.spent.append(row)
                self.paid[sent[0]] = row
                if ev.get("jump"):
                    with self.lock:
                        self.jumped[best["user"]] = ("" if second else ev["oracle_tx"], max(sent[3], default=-1) if len(sent) > 3 else -1, mark)      # 2 回目まで出した人は、もう出さない
                        for k in list(self.jumped)[:-50]:
                            del self.jumped[k]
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
        left = ev.get("turn", 0.0) - time.time() if ev.get("jump") and not more else 0.0
        if left > 0:      # 高い値段の 1 人目は、更新の組が閉じるころまで待つ（まだ同じ組なら、更新より前に並んで取り消しになる）
            time.sleep(min(left, 1.0))
            ev["held_ms"] = round(left * 1000)
        if self.stopped():
            ev["skip"] = "kill_switch"
            return None
        led = self.ch.ledger
        if not led.hold(cost, self.api.day_caps(self.ch.limits, best["profit_usd"]).get("n_daily_loss_usd", 0)):
            self.s["daily_loss_limit"] = self.s.get("daily_loss_limit", 0) + 1
            ev["skip"] = "daily_loss_limit"
            return None
        try:
            if best.get("_signed"):      # 早い道：先に署名した 1 本。使えなければ、今までの道で出す
                sent = self.send_ready(best, gas, cost, price, ev, more)
                if sent:
                    return sent
                if self.stopped():
                    led.release(cost)
                    ev["skip"] = "kill_switch"
                    return None
            return self.send_more(best, gas, cost, price) if more else self.send(best, gas, cost, price, nonce)
        except Exception as e:  # noqa: BLE001
            if self.api.maybe_sent(e):      # 返事が来ない：届いたかもしれないので最悪の額を損として数える（12-27：中継の「どこからも返事が無い」も含める）
                led.add(loss_usd=cost)
            led.release(cost)
            raise

    def send(self, best, gas, cost, price, nonce=None):
        """2 本：自分あての 0 円（21,000 ガス・更新と同じ価格）→ 清算（1 wei だけ高い）。番号が続くので清算は必ず 1 本目の後ろ。"""
        return self._send2(self.more_data(best, cost), gas, cost, price, nonce)

    def need(self, best, cost):
        """費用＋余裕（SAFETY_USD）を、借入の通貨の量に直したもの。契約に渡す最低利益は、これを下回らせない。"""
        return int((cost + self.api.SAFETY_USD) * 1e8 * 10 ** best["debt_dec"] / best["debt_price"]) + 1

    def least_data(self, best, least):
        return self.api.liq_data(best["collateral"], best["debt"], best["user"], best["amount"], best["path"], least)

    def send_ready(self, best, gas, cost, price, ev, more=False):
        """早い道：先に署名しておいた清算を 1 本だけ出す（自分あての 1 本目は付けない）。1 人目は更新とちょうど同じ値段：同じ値段の中は着いた順なので、
        並ぶ所は 1 本目を付けた時と同じで、出し終わりが 約 10 ms 早く、21,000 ガスと番号 1 つが要らない。2 人目からは、続きの番号で 1 wei 高い（1 人目のすぐ後ろ）。
        いま出すなら作る取引（番号・ガス・値段・宛先・中身）が、署名した物＝軽い試算で通った物と全部同じで、最低利益が費用＋余裕を下回らない時だけ使う。
        使えなければ、押さえた番号を返して None（呼んだ側が、今までの道で署名し直して出す）。"""
        a, x, f = self.api, best["_signed"], self.fast
        n = x["tx"]["nonce"]
        if x["least"] < self.need(best, cost) or self.more_tx(self.least_data(best, x["least"]), gas, price, n, int(more)) != x["tx"]:
            f["changed"] = f.get("changed", 0) + 1
            return None
        with self.box.lock:
            if not more:
                mine = self.box.claim(x["pending"])
            elif time.time() - self.box.at <= 5 and self.box.next_nonce(self.box.last + 1) == n:      # 1 人目から離れすぎていれば、番号が分からない
                mine = n
                self.box.claimed.add(n)
            else:
                mine = None
        raw = self.first_of(x["jobs"], SIGN_SEC) if mine == n else None
        if raw is None:
            if mine is not None:
                self._free([mine], {})
            k = "unsigned" if mine == n else "number_moved"
            f[k] = f.get(k, 0) + 1
            return None
        if self.stopped():      # 署名を待っている間に、停止スイッチが入った
            self._free([n], {})
            return None
        ev["sign_ms"] = round((x.get("signed_at", time.time()) - ev["t"]) * 1000)      # 更新が見えてから、署名が 1 つ終わるまで
        try:
            h = self._put(raw, n)
        except Exception as e:  # noqa: BLE001  はっきり断られた：番号を返して、今までの道（番号を読み直す）に任せる
            self._free([n], {}, str(e))
            f["refused"] = f.get("refused", 0) + 1
            if not NONCE_WORDS.search(str(e)):      # 番号の断りでなければ、この人は諦める（全部の口が断ったのに実は届いていた時、同じ人に 2 本目を出さない）
                raise
            self._err(e)
            return None
        self._free([n], {n: raw})
        t = time.time()
        ev["direct"] = True
        self.s["sent"] += 1
        self.ch.s["sent"] = self.ch.s.get("sent", 0) + 1
        f["sent"] = f.get("sent", 0) + 1
        if more:
            self.s["sent_more"] = self.s.get("sent_more", 0) + 1
        self.took("sent", (t - ev["t"]) * 1000)
        return h, t, cost, {n: raw}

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
                if self.pre_day[1] >= PRESIGN_MAX_DAY - max(0, PRESIGN_MAX_DAY // FAST_SHARE - (self.fast_signed[1] if self.fast_signed[0] == day else 0)):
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

    def more_tx(self, data, gas, price, nonce, add=1):
        """清算の取引。add：更新の値段に足す wei（早い道の 1 人目だけ 0）。"""
        tip, cap = fees(price, add)
        return {"chainId": self.ch.c["chain_id"], "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": cap,
                "gas": gas, "to": self.ch.contract, "value": 0, "data": "0x" + data.hex()}

    def more_data(self, best, cost):
        """清算の中身。最低利益は、試算の利益の 8 割（費用＋余裕を下回らない）。"""
        return self.least_data(best, min(best["profit"], max(best["profit"] * 8 // 10, self.need(best, cost))))

    def presign_more(self, others, price, early, skip=2):
        """2 人目からの清算を、1 人目を署名して出している間に署名しておく。ここでは送らない：送るのは send_more で、decide の守り
        （CASH・黒字・残高・上限・帳簿の押さえ）を通った後、番号・ガス・中身が同じ取引のときだけ。番号は 1 人目が 2 つ使う前提で先に決める
        （途中の人を見送る・別の送信が入ると番号がずれて使えない＝今までどおり署名し直す）。失敗しても何も変わらない。skip：先に使う番号の数（1 人目をもう出していれば 0）。"""
        try:
            day = time.strftime("%Y-%m-%d", time.gmtime())
            n0 = self.box.next_nonce(int(early.result(0.05), 16)) + skip      # 番号がまだ読めていなければ待たない（1 人目を遅らせない）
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
                self.paid.pop(sent[0], None)
                self.ch.ledger.release(sent[2])
                for n, raw in (sent[3] if len(sent) > 3 else {}).items():      # 結果を見終わった：1 本目も清算も、もう出し直さない
                    with self.box.lock:
                        self.box.drop(n, raw)
        if sent or self.may_log("follow"):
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
        row = self.paid.pop(h, None)
        if not r:
            self.ch.ledger.add(loss_usd=cost)
            ev["result"] = "no_receipt"
            return
        wei = (int(r["gasUsed"], 16) + (0 if ev.get("follows") or ev.get("direct") else 21000)) * int(r["effectiveGasPrice"], 16)      # direct：1 本目（自分あて）を付けていない
        fee = wei / 1e18 * self.native
        ok = r["status"] == "0x1"
        got = a.received(r, ev["debt"], a.OWNER) if ok else None      # 12-27：受領書の実際の受け取り（前は送る前の試算の額）
        usd = None if got is None else got * ev["debt_price"] / 10 ** ev["debt_dec"] / 1e8 + a.gas_added(r, self.ch.contract) / 1e18 * self.native      # 後ろ：利益のうち、契約がガスで足した分
        ev.update({"result": "landed" if ok else "reverted", "fee_usd": fee, "index": int(r["transactionIndex"], 16), "received_usd": usd})
        if ev.get("oracle_block") and r.get("blockNumber"):      # 何ブロック遅れたか・同じブロックなら更新の後ろの何本目か
            late = int(r["blockNumber"], 16) - ev["oracle_block"]
            ev.update({"blocks_late": late, **({"behind": ev["index"] - ev["oracle_index"]} if late == 0 else {})})
        self.s["landed" if ok else "reverted"] += 1
        self.ch.s["landed" if ok else "reverted"] += 1
        for k in ("jump", "again", "stack"):      # 高い値段で並んだ分・2 回目の分・前の更新に重ねた分の、成功と取り消し（前の形に戻すかを、これで決める）
            if ev.get(k):
                c = self.s.setdefault("by_kind", {}).setdefault(k, {"landed": 0, "reverted": 0, "fee_usd": 0.0, "got_usd": 0.0})
                c["landed" if ok else "reverted"] += 1
                c["fee_usd"], c["got_usd"] = round(c["fee_usd"] + fee, 6), round(c["got_usd"] + (usd or 0.0), 4)
        if ok:
            self.spent.clear()
        elif row:      # 取り消し：使ってよい上限でなく、実際に払った額で数える（取り消しは 2〜3 割のガスで終わる。上限のままだと、2 本の外れで 10 分休む）
            row[1] = min(row[1], wei)
        if ok and usd is None:      # 受け取った額が読めない：見込みを利益に足さない
            self.ch.s["unpriced"] = self.ch.s.get("unpriced", 0) + 1
            self.ch.s["profit_est_usd"] = round(self.ch.s.get("profit_est_usd", 0.0) + ev["profit_usd"] - fee, 6)
        net = (usd or 0.0) - fee
        self.ch.ledger.add(loss_usd=max(-net, 0.0), profit_usd=max(net, 0.0), landed=int(ok), reverted=int(not ok))

    def _err(self, e):
        self.s["errors"] += 1
        self.s["last_error"] = f"{type(e).__name__}: {e}"[:200]

    def once_more(self, item):
        """高い値段で出した更新が、次のブロックが見えてもまだ入っていなければ（満杯・締め切りの後に来た）、その次の 1 組目に更新が入る。
        1 本目は更新より前に並んで取り消しになるので、同じ手順（試算・守り・上限）で、もう 1 回だけ出す。
        もう入っていて、1 本目もブロックに入った後なら、見張りの側がすぐ試せるように印を外す（1 本目が更新より前に並んで取り消された時のため）。"""
        h = item["tx"]["hash"]
        mine = {u: x for u, x in list(self.jumped.items()) if x[0] == h}
        end = time.time() + NEXT_MAX
        while mine and self.ch.head_no <= item["head"]:
            if time.time() > end:
                return None
            time.sleep(0.005)
        if not mine:
            return None
        out = self.on_update({"t": time.time(), "tx": item["tx"], "again": True, "not_before": self.ch.head_at + NEXT_SEC})
        for u, (_, n, mark) in mine.items():
            if self.jumped.get(u, (0, 0, None))[2] is mark and 0 <= n <= self.box.done and self.ch.lost.get(u) is mark:
                self.ch.lost.pop(u, None)
        return out

    def _one(self, item):
        try:
            self.on_update(item)
            if JUMP:
                self.once_more(item)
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
                r = self.api.rpc(self.n, "qd_pendingTx", self.asking(since), 6)
                if since is not None:         # 起動したときに溜まっていた古い更新は見ない
                    for x in r["txs"]:
                        if r["now"] - x["t"] < 3:
                            threading.Thread(target=self._one, args=(x,), daemon=True).start()
                since = r["seq"]
            except Exception as e:  # noqa: BLE001
                self._err(e)
                time.sleep(5)
