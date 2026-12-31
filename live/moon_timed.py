"""Moonwell（Base）で、値段の更新が入るブロックに、前もって安い取引を何本か並べておく（ai_live.py の一部）。

オーナー許可（12-29、会話）：「Moonwell の bot が、値段の更新と運営の変更の直前から取引を送れるように変えて、別の役の審査に通ったら本番に出してよいですか？
  （損の上限は 1 回の場面で 1 ドル、1 日 3 ドル）」→「はい」。許可は Moonwell のこの場面だけ。ほかの単位・チェーンには広げない。
  運営の変更の場面は入れていない：1 ドルの上限では、12-28 23:15 の実例を 1 件も取れなかった（notes/2026-12-29-2000-moonwell-ahead-of-update.md）
まねた相手（notes/2026-12-29-1530-moonwell-two-moments.md）：
  0x86bb8786c438e1641725ed9cfff8d5da39a6fe7b（契約 0x70bc0b56…、取引 0x5b9f636f…）。30 秒ごとの刻みの前から、1 ブロックに 1 本ずつ送る
  0x4b3c2994595f1c0d7aff7bed696ae0df68d90055（契約 0x74a9fea5…、取引 0xf4918c33…）。更新と同じ計算のチップから 1 wei 引いて、1 ブロックに 2〜3 本並べる
割り込みではない：見るのは、ブロックに入った更新の時刻と、公開の取引所の値段と、公開の eth_feeHistory だけ。待っている取引は見ない。値段は動かさない。
早すぎた分・先を越された分は、契約の最初の確かめで終わる（約 5〜7 万ガス）。割れなかった分は契約の中で取り消される。失うのはガス代だけ。

送る前の守り（1 つでも外れたら送らない）：
  - 契約（MOON_TIMED の contract）が live/ai_reviewed.json に載っていて、審査の後に変わっていない時だけ。関数は live.yaml の entry だけ（呼ぶ側の execute と、ここの jobs_of が見る）
  - 起きた後の状態を仮に置いた試算が通り、残るのが換金できるお金だけ（閉じ込めの確認）
  - 期待純利益がプラス：受け取り × 起きる見込み（likely：単位の見込みと、ここの計算の小さい方）× 先に取れる見込み が、全部空振りした時のガス代と、清算に失敗した時のガス代より大きい
  - 送る前に最悪の額を帳簿に書く（書けなければ送らない）。結果が出たら差額だけ戻す。途中で止まっても、損は多めのまま残る
  - 続けて送る途中で 1 本でも断られたら、残りを出さない。通算の赤字が STOP_USD になったら、もう送らない
  - 最悪の額には、毎回読んだ L1 の費用も本数分入れる（読めなければ送らない）。遅れたブロックの分は出さない
  - 1 回の場面 SCENE_USD・この送り方の 1 日 DAY_USD・通算の赤字の残り・1 回 x_per_tx_usd・全体の 1 日 n_daily_loss_usd・ガス価格の上限・残高・停止スイッチ・AUTO_RELEASE

12-31：署名の前の 9 回の読み取りを、順番ではなく同時に聞く（reads。往復 9 回分 → 3 回分：値段の口など → 試算 → 番号）。見る中身・断る順番・ブロックの時計を見る所（確かめの後）・
  番号を読む所（いつもの送信を止めた後）は前と同じで、答えは全部見る：1 つでも読めなければ送らない。
12-31：起きる見込みは、単位の見込みと、ここの計算の小さい方（likely）。
12-31：練習（practice）。作り物の場面を、本物と同じ関数で署名の直前まで通して、工程ごとの時間を ai_live_moon.json の practice に残す。署名・送信・帳簿・番号の取り置きはできない（Dry）。
"""
import copy
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from eth_abi import decode, encode

# 依頼を出す単位 → 使う契約の単位（置く・審査するのは契約の単位。bots/fb_liq_moonwell_timed_base/live/Contract.sol）
MOON_TIMED = {"fb_liq_moonwell_early_base": {"chain": "base", "kind": "tick", "contract": "fb_liq_moonwell_timed_base"}}
SCENE_USD, DAY_USD = 1.0, 3.0      # 許可をもらった額。limits.yaml を上げても、ここは変えない
DAY_KEY, WON_KEY = "moonwell_timed_loss_usd", "moonwell_timed_won_usd"      # 帳簿の 1 日の行の中で、この送り方のガス代と受け取りを数える項目
STOP_USD = 3.0                     # 通算（ガス代 − 受け取り。帳簿の全部の日の合計）の赤字がこの額になったら止める。続けるかは人が決める
L1_USD, L1_ROOM = 0.001, 1.5       # 1 本ごとの L1 の費用：毎回読んだ値の 1.5 倍（ふだんは約 0.00001 ドル、12-05 の値下がりの日は 0.011 ドル）。最低でもこの額
GAS_ORACLE, S_L1 = "0x420000000000000000000000000000000000000f", "0x49948e0e"      # Base の決まった番地の getL1Fee(bytes)
LATE_SEC = 0.2                     # 予定よりこれだけ遅れたら出さない（1 ブロック分）
SIGN_SEC, FEE_SEC = 0.15, 0.1       # 送る何秒前に署名を始めるか・その何秒前から手数料の履歴を聞くか（2 回）
BLOCK_SEC, LAND = 0.2, 2           # Base のブロックの間隔。ブロック h が見えた時に送ると h + LAND に入る（12-26〜12-29 の実測 約 0.4 秒）
P_UNSAID = 0.1                     # 単位の見込み（依頼の p）が無い・読めない時に、起きる見込みとして信じる上限
WIN = 0.2                          # 先に取れる見込み（bots/fb_liq_moonwell_early_base の WIN_PRIOR と同じ）。この送り方では未測定：最初の数十場面で測り直す
JOBS_MAX, JOB_GAS_MAX = 4, 2_500_000      # 1 本に入れる人数と、1 人分のガスの上限（実例は 122 万〜147 万）
JOB_KEEP = 60_000                  # 契約の KEEP_GAS と同じ：1 人分の後に残しておくガス
MISS_ROOM = 1.3                    # 空振り 1 本のガスの余裕（12-29 の実例は 1〜4 人で 4.5 万〜6.9 万）
GONE_GAS = 17_000                  # 全員を先に取られた後の空振りは、1 人ごとにこれだけ増える（審査の実測：4 人で 13.1 万）
ENTRY = "0x8e846e23"               # liquidateAfter(address,uint256,(…)[])
JOBS = "(uint8,address,address,address,uint256,(address,uint8,address)[],uint256,uint256,uint256)[]"
T_UP = "0x0559884fd3a460db3073b7fc896cc77986f16e378210ded43186175bf646fc5f"      # Chainlink の AnswerUpdated
T_LIQ = "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"      # Moonwell の LiquidateBorrow
# 値段の口（Chainlink の代理の番地 → 更新の線）。12-27〜12-29 の 2 日の更新 2,000 件の、変化の下から 5〜10% の値。表に無い口は送らない
FEEDS = {
    "0x4ec5970fc728c5f65ba413992cd5ff6fd70fcff0": 0.005,      # AERO
    "0x50015f8b17fb2c290dde41fdc246ed0dcee93a8b": 0.0015,      # WETH
    "0xc01502b887d09b0f329981764268fc32a94cb453": 0.001,      # cbBTC
    "0x281f1d237fa1382d96f7a4fd190500d182042e3b": 0.005,      # cbXRP
    "0xeaf310161c9ef7c813a14f8fef6fb271434019f7": 0.005,      # VIRTUAL
    "0xc15d9944daefe2db03e53bef8dda25a56832c5fe": 0.005,      # WELL
    "0xe95e258bb6615d47515fc849f8542da651f12bf6": 0.005,      # MORPHO
    "0xaabc55ca55d70b034e4daa2551a224239890282f": 0.005,      # VVV
    "0xef7541b388a77c1709a3d44bfbfc5c1ed3f0ac94": 0.005,      # MAMO
}
# 予想のブロックとの差 → 並べる本数。12-28〜12-29 の更新 226 回で、予想どおり 47%・±1 以内 86%・±2 以内 96%。上限に収まらなければ下の行へ減らす
SHOTS = ({-3: 1, -2: 3, -1: 5, 0: 8, 1: 5, 2: 3, 3: 1}, {-2: 2, -1: 4, 0: 6, 1: 4, 2: 2}, {-1: 3, 0: 5, 1: 3}, {-1: 1, 0: 3, 1: 1})
# 更新の取引のチップ＝連続する 10 ブロックの「60% の値」（eth_feeHistory）の平均。298 回の更新が全部、1 wei まで一致した。
# 使われる 10 ブロックの終わりが、更新のブロックの何個前か（k = 0 が 1 つ前）の回数。相手 2 人も、この計算の値からちょうど 1 wei 引いた値で並べている
TIP_K = {0: 1, 1: 24, 2: 35, 3: 22, 4: 18, 5: 28, 6: 36, 7: 29, 8: 29, 9: 36, 10: 22, 11: 12, 12: 3}
TIP_N, TIP_PCT = 10, 60
WAITING = 16                       # 同時に待つ本数の上限（送ってから入るまで約 2 ブロック。3 ブロック分でいちばん多い所が 18 本、2 ブロック分なら 13 本）
TIP_LOW, TIP_MAX = 1_200_000, 20_000_000      # 計算できない時の値（更新のチップの 96% より低い）と、払う上限（wei）
REST_SEC, SCENE_OLD_SEC, CACHE_SEC = 60, 1800, 2.2      # 練習：本物の場面からこの秒数は休む・これより古い作り物の場面は使わない・中継が同じ答えを使い回す秒数（2 秒）の少し上
_ARM = {"th": None, "quiet": {}, "done": {}}
_LOCK, _FILE = threading.Lock(), threading.Lock()      # _FILE：記録のファイルは、本物の場面と練習の 2 つの糸が読んで書く
POOL = ThreadPoolExecutor(max_workers=32)      # 署名・送信・履歴を聞くのが重なる（真ん中の 3 ブロックで 18 本）。ほかの送り方の席を使わない
DRY_POOL = ThreadPoolExecutor(max_workers=8)      # 練習だけの席（本物の場面の席を使わない）。同時に聞く 8 つ分
VERSION = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def quiet(chain, now=None):
    """続けて送る間（約 2〜3 秒）、同じアドレスのほかの取引を止める。番号がずれると、残りが届かない。"""
    return (time.time() if now is None else now) < _ARM["quiet"].get(chain, 0.0)


def p_move(ratio):
    """値段のずれ ÷ 更新の線 → 次の刻みで更新が来る見込み。12-28〜12-29 の AERO と cbXRP の刻みを、3 秒前の取引所の値段と比べて数えた値
    （2 つの合計で 12/114・24/53・41/55。cbXRP だけなら 0/38・4/11・6/6 で、低い方は表より悪い）。"""
    return 0.0 if ratio < 0.9 else 0.1 if ratio < 1.0 else 0.4 if ratio < 1.1 else 0.7


def likely(t, own):
    """起きる見込み：単位が依頼に書いた p と、ここの計算 own（試す値段から）の小さい方。p が無い・数でない・0〜1 の外なら、own と P_UNSAID の小さい方。
    12-31 から単位は、取引所の値段が線の手前でも、来た時の値段（線の 1.02 倍か、それより安い値段）で試す。ここの計算だけだと、単位が 0.1 と見る場面も必ず 0.4 以上に見えて、期待純利益の確かめが 4 倍ゆるかった。"""
    p = t.get("p")
    return min(own, p if type(p) in (int, float) and 0 <= p <= 1 else P_UNSAID)      # NaN は大小の比べが必ず外れるので、P_UNSAID になる


def feed_stub(rid, answer, at, dec):
    """値段の口の中身を「更新の後」に置き換えるコード（試算の中だけ）。decimals() には桁を、ほかの読みには（番号, 値段, 時刻, 時刻, 番号）を返す。"""
    word = lambda v: b"\x7f" + int(v).to_bytes(32, "big")  # noqa: E731
    head = bytes.fromhex("60003560e01c63313ce5671461")            # 先頭 4 バイトが decimals() か
    body = b"".join(word(v) + b"\x60" + bytes([32 * i]) + b"\x52" for i, v in enumerate((rid, answer, at, at, rid))) + bytes.fromhex("60a06000f3")
    return "0x" + (head + (len(head) + 3 + len(body)).to_bytes(2, "big") + b"\x57" + body + b"\x5b" + word(dec) + bytes.fromhex("60005260206000f3")).hex()


def _words(r):
    return [int(r[i:i + 64], 16) for i in range(2, len(r) - 63, 64)]


def _call(api, chain, to, data):
    return api.rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"], timeout=3)


def start(api, ms, name, fn, *a):
    """fn(*a) を別の糸で始める。→ Future（答えは result()。読めなければ、そこで例外＝送らない）。かかった時間を ms[name] に残す。
    中継への印「速い所へ同時に聞く」（X-QD-Race）は、ai_live.timed がその糸の中だけで付けて外す（ai_live.ask_all と同じ形）。ほかの糸の署名・送信・読み取りには移らない。"""
    timed, pool = getattr(api, "timed", None), getattr(api, "pool", None) or POOL
    return pool.submit(timed, ms, name, fn, *a) if timed else pool.submit(fn, *a)


def reads(api, ms, chain, pf, data):
    """互いの答えを待たなくてよい読み取りを、全部同時に始める。→ {名前: Future}。前は 1 つずつ順に聞いていた。
    ここで読まないもの：番号（いつもの送信を止めた後に読む）と、ブロックの時計（plan の後に見る。先に見ると、確かめの間に知らせが止まっても気づけない）。"""
    ask = lambda name, method, params: start(api, ms, name, api.rpc, chain, method, params, 3)  # noqa: E731
    call = lambda name, to, d: ask(name, "eth_call", [{"to": to, "data": d}, "latest"])  # noqa: E731
    return {"round": call("r_round_ms", pf, "0xfeaf968c"), "agg": call("r_agg_ms", pf, "0x245a7bfc"), "dec": call("r_dec_ms", pf, "0x313ce567"),
            "base": ask("r_base_ms", "eth_getBlockByNumber", ["latest", False]), "l1": call("r_l1_ms", GAS_ORACLE, l1_data(data)),
            "bal": ask("r_bal_ms", "eth_getBalance", [api.OWNER, "latest"])}


def numbers(api, ms, chain):
    """→ (次に使う番号, チェーンの番号)。2 つを同時に聞く。本物の場面では、いつもの送信を止めた（quiet）後にだけ呼ぶ：止める前に読んだ番号は、間に入った送信とずれる。
    読むだけで、どこにも残さない（番号を覚えるのは replies）。"""
    cid = start(api, ms, "r_cid_ms", api.rpc, chain, "eth_chainId", [], 3)
    nonce = start(api, ms, "r_nonce_ms", api.rpc, chain, "eth_getTransactionCount", [api.OWNER, "pending"], 3)
    return api.nonce_pick(chain, int(nonce.result(), 16)), int(cid.result(), 16)


def ahead(t, f):
    """更新の後の状態の置き方。f は reads の返り値。→ (試算の 1 ブロックの中身, 更新が来る見込み, いまの番号)。表と合わなければ例外（送らない）。"""
    line = FEEDS[str(t["proxy"]).lower()]
    full, now, _, _, _ = _words(f["round"].result())[:5]
    agg = "0x" + f["agg"].result()[-40:]
    dec = int(f["dec"].result(), 16)
    new, rid = int(t["answer"]), full & (2 ** 64 - 1)
    if rid != int(t["after_round"]):
        raise RuntimeError("もう新しい更新が来た")
    if not 0.9 * now < new < now:
        raise RuntimeError("予想の値段が、今より安くないか離れすぎている")
    return {"stateOverrides": {agg: {"code": feed_stub(rid + 1, new, int(time.time()), dec)}}}, likely(t, p_move((1 - new / now) / line)), full


def jobs_of(data, t, full_round):
    """依頼の中身を読んで確かめる。→ [(借り手, 借金の市場, ガスの上限)]。依頼の印と合わない・大きすぎる時は例外（送らない）。"""
    if data[:10].lower() != ENTRY:
        raise RuntimeError("関数が liquidateAfter でない")
    proxy, after, jobs = decode(["address", "uint256", JOBS], bytes.fromhex(data[10:]))
    if proxy.lower() != str(t["proxy"]).lower() or after != full_round:
        raise RuntimeError("中身の値段の口か番号が、依頼の印と違う")
    if not 1 <= len(jobs) <= JOBS_MAX or any(j[8] > JOB_GAS_MAX or j[6] < 1 for j in jobs) or len({(j[3], j[1]) for j in jobs}) != len(jobs):
        raise RuntimeError("中身の人数・ガスの上限・利益の下限")
    return [(j[3], j[1], j[8]) for j in jobs]


def simulate(api, ms, chain, to, data, state):
    """本番と同じ取引を 3 回続けて試す：更新の前 → 更新の後 → もう一度。→ (更新の後のログ, そのガス, 空振りのガス)。
    更新の前と 2 度目が安く終わらない・更新の後に 1 人も取れない時は例外（送らない）。"""
    call = {"from": api.OWNER, "to": to, "data": data, "gas": hex(JOBS_MAX * JOB_GAS_MAX)}
    r = start(api, ms, "r_sim_ms", api.rpc, chain, "eth_simulateV1", [{"blockStateCalls": [{"calls": [call]}, {**state, "calls": [call, call]}], "traceTransfers": True}, "latest"], 4).result()
    c = [x for b in r for x in b["calls"]]
    if len(c) != 3 or any(x.get("status") != "0x1" for x in c):
        raise RuntimeError(f"起きた後の試算で取り消し：{str([x.get('error') for x in c])[:160]}")
    if int(c[1]["returnData"], 16) < 1:
        raise RuntimeError("起きた後の試算で、1 人も取れない")
    if any(int(x["returnData"], 16) or x.get("logs") for x in (c[0], c[2])):
        raise RuntimeError("空振りが、何もせずに終わっていない")
    return c[1].get("logs") or [], int(c[1]["gasUsed"], 16), max(int(c[0]["gasUsed"], 16), int(c[2]["gasUsed"], 16))


def l1_data(data):
    """L1 の費用を聞く中身：送る中身に、署名などの約 150 バイト（縮まない文字）を足す。"""
    return S_L1 + encode(["bytes"], [bytes.fromhex(data[2:]) + b"".join(hashlib.sha256(bytes([i])).digest() for i in range(5))]).hex()


def l1_usd(r, npx):
    """1 本の L1 の費用（ドル、いまの値）。読めなければ例外（送らない）。"""
    if len(r) < 66:
        raise RuntimeError("L1 の費用が読めない")
    return int(r[2:66], 16) / 1e18 * npx


def shots(base, miss, full, npx, cap_gwei, room, l1):
    """→ (本数の並べ方, 1 場面の最悪の額)。最悪＝全部が空振り＋全員分の清算の失敗が 1 回ずつ（契約が、同じ場面の同じ人を 2 度試さない）。
    チップは TIP_MAX まで払うとして数える。room に収まる中でいちばん多い並べ方。どれも収まらなければ例外（送らない）。"""
    top = base * 3 // 2 + TIP_MAX
    for plan_ in SHOTS:
        worst = scene_worst(sum(plan_.values()), miss, full, top, npx, l1)
        if top <= int(cap_gwei * 1e9) and worst <= room:
            return plan_, worst
    raise RuntimeError("1 回の場面の上限かガス価格の上限に収まらない")


def scene_worst(n, miss, full, top, npx, l1):
    return n * (miss * top / 1e18 * npx + l1) + full * top / 1e18 * npx


def rewards(r):
    """eth_feeHistory の答え → {ブロック: 60% の値}"""
    first = int(r["oldestBlock"], 16)
    return {first + i: int(x[0], 16) for i, x in enumerate(r["reward"])}


def ladder(rw, target, m):
    """target のブロックに更新が入るとして、そのチップの 1 wei 下になりうる値を、見込みの高い順に m 個（高い値から並べて返す）。
    いちばん低い候補は必ず入れる（ほかが全部、更新より前に並んでしまった時の分）。計算できなければ TIP_LOW の 1 本。"""
    w = {}
    for k, n in TIP_K.items():
        z = [rw.get(b) for b in range(target - k - TIP_N, target - k)]
        if None in z or not any(z):
            continue
        z = [v for v in z if v]
        v = min(sum(z) // len(z) - 1, TIP_MAX)
        w[v] = w.get(v, 0) + n
    if not w:
        return [TIP_LOW]
    top = sorted(w, key=lambda v: -w[v])[:m]
    if min(w) not in top:
        top[-1] = min(w)
    return sorted(top, reverse=True)


def deficit(led):
    """この送り方の、全部の日の（ガス代 − 受け取り）。"""
    return sum(float(r.get(DAY_KEY, 0.0)) - float(r.get(WON_KEY, 0.0)) for r in led.values() if isinstance(r, dict))


def plan(api, unit, to, t, data, limits, ms=None):
    """送る前の確認。→ dict。だめなら例外（送らない）。ms には、読み取りごとの所要を残す（計測だけ）。"""
    chain, ms, pf = MOON_TIMED[unit]["chain"], {} if ms is None else ms, str(t.get("proxy", "")).lower()
    if pf not in FEEDS:
        raise RuntimeError("表に無い値段の口")
    f = reads(api, ms, chain, pf, data)
    state, p, full_round = ahead(t, f)
    jobs = jobs_of(data, t, full_round)
    logs, used, dud = simulate(api, ms, chain, to, data, state)
    ok, why, usd = api.cash_delta(chain, to, logs, api.CASH.get(chain) or {})
    if not ok:
        raise RuntimeError(why)
    npx, cap = api.native_usd(chain) or 0, api.chain_cap(limits, chain)
    if not npx or not cap:
        raise RuntimeError("ガスの上限・価格")
    led, today = api.ledger()
    left = STOP_USD - deficit(led)
    if left <= 0:
        raise RuntimeError(f"通算の赤字が {STOP_USD:.0f} ドルになったので止めている")
    lost = float(today.get(DAY_KEY, 0.0))
    room = min(SCENE_USD, DAY_USD - lost, left, limits.get("x_per_tx_usd", 0),
               limits.get("n_daily_loss_usd", 0) - api.others_loss() - today["loss_usd"] + today.get("deploy_usd", 0.0)) * 0.999
    if room <= 0:
        raise RuntimeError(f"1 日の損の上限（この送り方で {lost:.2f} ドル使った）")
    base = int(f["base"].result()["baseFeePerGas"], 16)
    l1_now = l1_usd(f["l1"].result(), npx)
    l1 = max(L1_USD, l1_now * L1_ROOM)
    dud += GONE_GAS * len(jobs)
    miss = int(dud * MISS_ROOM)
    full = sum(g + g // 63 + JOB_KEEP for _, _, g in jobs)
    layout, worst = shots(base, miss, full, npx, cap, room, l1)
    n, gas = sum(layout.values()), miss + full + JOB_KEEP
    lose = (dud * n + used * p) * (base + 2 * TIP_LOW) / 1e18 * npx + n * l1_now      # 更新のチップの真ん中は 0.0025 gwei
    if usd * p * WIN <= lose:
        raise RuntimeError(f"期待純利益がマイナス（受け取り {usd:.2f}・起きる見込み {p:.2f} × 先に取れる見込み {WIN:.2f}・ガス代 {lose:.3f} ドル）")
    top = base * 3 // 2 + TIP_MAX
    if int(f["bal"].result(), 16) < min(n, WAITING) * gas * top:      # 受け付ける側は、待っている全部の「ガスの上限 × 値段」が残高にあるかを見る
        raise RuntimeError("残高不足")
    return {"n": n, "shots": layout, "gas": gas, "top": top, "npx": npx, "usd": usd, "p": p, "worst": worst, "lose": lose, "jobs": jobs,
            "l1": l1, "miss_usd": miss * top / 1e18 * npx + l1, "full_usd": full * top / 1e18 * npx}


def report_path(api):
    return api.OUT.with_name("ai_live_moon.json")


def keep(api, make):
    """記録のファイルの、make(前の中身) が返す項目だけを入れ替える。ほかの項目（本物の場面なら practice、練習なら total と rows）は残す。"""
    with _FILE:
        old = api.jload(report_path(api), {}) or {}
        api.jsave(report_path(api), {**old, "updated": api.jst(), **make(old)})


def book(api, day, add):
    """帳簿の day の行に足す（引く時は負の数）。書けなければ例外。→ その日の行"""
    led, _ = api.ledger()
    before = copy.deepcopy(led)
    row = led.setdefault(day, {"loss_usd": 0.0, "sent": 0, "deploys": 0})
    for k, v in add.items():
        row[k] = round(row.get(k, 0) + v, 6)
    api.save_ledger(led, before)
    return api.ledger()[0][day]      # 書いた後の値を読み直す（同時に書いたほかの分も入る）


def replies(api, chain, jobs):
    """送った返事を番号の順に集める。最初に断られた番号より後ろは覚えない（覚えると、いつもの送信が抜けた番号を飛ばして詰まる）。"""
    gap = False
    for x, j in jobs:
        try:
            x["tx"] = j.result(15)
        except Exception as e:  # noqa: BLE001
            x["error"], gap = str(e)[:200], True
        if not gap:
            api.nonce_note(chain, x["nonce"])


def settle(api, chain, to, row, p, day, held):
    """受領書で確かめて、押さえた額 held との差を帳簿に戻す。受領書が無い・返事が無い分は、空振り 1 本ずつ＋全員分の清算の失敗 1 回ずつの最悪の額のまま。
    押さえた後の値 row["after_hold_usd"] より帳簿が小さければ、別のプログラムの書き込みで押さえが消えているので、その分を足し戻す。"""
    tot, won, n, lost = 0.0, 0.0, {"landed": 0, "reverted": 0, "unknown": 0}, 0
    recs = POOL.map(lambda x: _quiet_receipt(api, chain, x), row["txs"])
    for x, rec in zip(row["txs"], recs):
        used, got = p["miss_usd"], 0.0
        try:
            if "tx" not in x and "insufficient funds" in x.get("error", "").lower():
                used, x["status"] = 0.0, "refused"      # 受け付けられていない
            elif rec:
                used = api.fee_paid_usd(chain, rec, p["npx"])
                x.update(status=rec["status"], block=int(rec["blockNumber"], 16), index=int(rec["transactionIndex"], 16), gas_used=int(rec["gasUsed"], 16))
                if rec["status"] == "0x1" and rec.get("logs"):
                    read, _, cash = api.cash_delta(chain, to, rec["logs"], api.CASH.get(chain) or {})
                    got = max(cash or 0.0, 0.0) if read else 0.0
                    x["received_usd"] = round(got, 4) if read else None
        except Exception as e:  # noqa: BLE001
            x["error"] = str(e)[:200]
        lost += "status" not in x
        x["gas_usd"] = round(used, 6)
        tot, won = tot + used, won + got
        n["landed" if got > 0 else "reverted" if "status" in x else "unknown"] += 1      # 取れなかった本数は、空振り（取り消しではなく、何もせず終わる）も reverted に数える
    tot += p["full_usd"] if lost else 0.0
    gone = max(0.0, row["after_hold_usd"] - float((api.ledger()[0].get(day) or {}).get(DAY_KEY, 0.0)))
    held -= gone
    r = book(api, day, {"loss_usd": tot - held, DAY_KEY: tot - held, WON_KEY: won, "profit_usd": won, "sent": len(row["txs"]), **{k: v for k, v in n.items() if v}})
    row.update(day_loss_usd=r[DAY_KEY], gas_usd=round(tot, 6), received_usd=round(won, 4), landed=n["landed"], unknown=n["unknown"])


def _quiet_receipt(api, chain, x):
    try:
        return api.wait_receipt(chain, x["tx"], 12) if "tx" in x else None
    except Exception:  # noqa: BLE001
        return None


def outcome(api, chain, t, row, p):
    """計測だけ：更新は来たか・その取引の位置とチップ・狙った人を誰がどこで取ったか（見込み p・WIN・並べ方を直すため）。失敗しても何も止めない。"""
    try:
        lo, hi = hex(row["block"] - 5), hex(row["block"] + 10)
        row["came"] = _words(_call(api, chain, t["proxy"], "0xfeaf968c"))[0] & (2 ** 64 - 1) > int(t["after_round"])
        agg = "0x" + _call(api, chain, t["proxy"], "0x245a7bfc")[-40:]
        up = api.rpc(chain, "eth_getLogs", [{"address": agg, "topics": [T_UP], "fromBlock": lo, "toBlock": hi}], timeout=4)
        if up:
            r = api.rpc(chain, "eth_getTransactionReceipt", [up[0]["transactionHash"]], timeout=4)
            bf = int(api.rpc(chain, "eth_getBlockByNumber", [up[0]["blockNumber"], False], timeout=4)["baseFeePerGas"], 16)
            row["update"] = [int(up[0]["blockNumber"], 16) - row["block"], int(r["transactionIndex"], 16), int(r["effectiveGasPrice"], 16) - bf]
        logs = api.rpc(chain, "eth_getLogs", [{"address": sorted({m for _, m, _ in p["jobs"]}), "topics": [T_LIQ], "fromBlock": lo, "toBlock": hi}], timeout=4)
        who = {b[2:].lower() for b, _, _ in p["jobs"]}
        hit = [x for x in logs if x["data"][2 + 64 + 24:2 + 128].lower() in who]
        row["taken"] = [[int(x["blockNumber"], 16) - row["block"], int(x["transactionIndex"], 16), x["transactionHash"], x["data"][2 + 64 + 24:2 + 64 + 32]] for x in hit[:6]]
    except Exception as e:  # noqa: BLE001
        row["outcome_error"] = str(e)[:120]


def clock(api, chain):
    """→ (ブロックの番号, そのブロックが届いた時刻)。中継の qd_newHead が、届いた時刻も返す（同じサーバーの時計）。知らせが切れて古ければ例外（送らない）。"""
    r = api.rpc(chain, "qd_newHead", [0, 0], timeout=1)
    age = float(r["now"]) - float(r["t"])
    if not r["n"] or not 0 <= age < 1.0:
        raise RuntimeError(f"新しいブロックの知らせが古い（{age:.1f} 秒前）")
    return int(r["n"]), time.time() - age


def fire(api, unit, to, it, signer, limits):
    """確かめて、狙うブロックごとに決めた本数を送る。1 つの場面に 1 度だけ。
    チップは、そのブロックの直前まで待って計算する（使うのは更新の 1〜13 個前のブロックまでの値）。署名は送る SIGN_SEC 前に、別の糸で同時に。"""
    t, chain, ms = it["timed"], MOON_TIMED[unit]["chain"], {}
    row = {"unit": unit, "kind": t["kind"], "at": api.jst(), "why": str(it.get("why", ""))[:120], "txs": []}
    t0 = time.time()
    try:
        if t.get("practice"):
            raise RuntimeError("練習の場面は送らない")
        p = plan(api, unit, to, t, it["data"], limits, ms)
        row.update(expected_usd=round(p["usd"], 3), p=p["p"], people=len(p["jobs"]), gas=p["gas"], worst_usd=round(p["worst"], 4), l1_usd=round(p["l1"], 6), plan_ms=round((time.time() - t0) * 1000))
        head, seen = start(api, ms, "clock_ms", clock, api, chain).result()
        block = int(t["block"])
        due = {k: seen + (block + k - LAND - head) * BLOCK_SEC for k in sorted(p["shots"])}      # ブロック h が見えた時に送ると h + LAND に入る
        row.update(block=block, head=head)
        if max(due.values()) - seen > 8:
            raise RuntimeError("時刻が遠すぎる")
        ks = [k for k, d in due.items() if d - time.time() > SIGN_SEC]      # 署名が間に合わないブロックは狙わない
        if 0 not in ks:
            raise RuntimeError("間に合わない（予想のブロックを過ぎる）")
        _ARM["quiet"][chain] = max(due.values()) + 20      # 返事を集めて番号を覚えたら外す
        if api.chain_busy(chain):
            raise RuntimeError("いつもの送信の結果を待っている")
        nonce, cid = numbers(api, ms, chain)      # 番号は、いつもの送信を止めた後に読み始める
        day, held = datetime.now(timezone.utc).strftime("%Y-%m-%d"), p["worst"]
        now = book(api, day, {"loss_usd": held, DAY_KEY: held})      # 送る前に最悪の額を数える。書けなければ、ここで止まる（送らない）
        row.update(held_usd=round(held, 6), after_hold_usd=now[DAY_KEY])
        ks = [k for k in ks if due[k] - time.time() > SIGN_SEC - LATE_SEC / 2]      # 番号などを読む間に過ぎたブロックを外す
        if now[DAY_KEY] > DAY_USD or 0 not in ks or api.others_loss() + now["loss_usd"] - now.get("deploy_usd", 0.0) > limits.get("n_daily_loss_usd", 0) or api.chain_busy(chain):
            book(api, day, {"loss_usd": -held, DAY_KEY: -held})
            raise RuntimeError("1 日の損の上限か、いつもの送信と重なったか、間に合わない")
        jobs = []
        row["ready_ms"] = round((time.time() - t0) * 1000)      # 依頼を受けてから、署名を始められるまで
        try:
            volley(api, chain, to, it["data"], signer, p, block, {k: due[k] for k in ks}, nonce, cid, row, jobs, ms)
        except Exception as e:  # noqa: BLE001  途中で止まっても、もう送った分の番号と費用は必ず数える
            row["broke"] = str(e)[:160]
        replies(api, chain, jobs)
        _ARM["quiet"].pop(chain, None)
        settle(api, chain, to, row, p, day, held)
        if jobs:
            outcome(api, chain, t, row, p)
    except Exception as e:  # noqa: BLE001
        row["skipped"] = str(e)[:260]
    finally:
        _ARM["quiet"].pop(chain, None)
    row["ms"] = dict(ms)

    def add(old):
        tot = {"scenes": 0, "sent": 0, "landed": 0, "gas_usd": 0.0, "received_usd": 0.0, "skipped": 0, **(old.get("total") or {})}
        tot["skipped" if "skipped" in row and not row["txs"] else "scenes"] += 1
        tot["sent"] += len(row["txs"])
        tot["landed"] += row.get("landed", 0)
        tot["gas_usd"] = round(tot["gas_usd"] + row.get("gas_usd", 0.0), 6)
        tot["received_usd"] = round(tot["received_usd"] + row.get("received_usd", 0.0), 4)
        # 1 場面 26 本なので、1 本は [狙ったブロックの差, チップ, 遅れ ms, 入ったブロックの差, 順番, ガス, 受け取り か 誤り] だけにして残す
        lite = [[x["offset"], x["tip"], x["late_ms"], x["block"] - row["block"] if "block" in x else None, x.get("index"), x.get("gas_used"), x.get("received_usd") or x.get("error", "")[:60]] for x in row["txs"]]
        return {"total": tot, "rows": ((old.get("rows") or []) + [{**row, "txs": lite}])[-60:]}
    try:
        keep(api, add)
    except Exception:  # noqa: BLE001
        pass
    print("moon_timed", json.dumps(row, ensure_ascii=False)[:900], flush=True)
    return row


def ask_tips(api, ms, chain, i):
    """手数料の履歴を聞き始める。長さを毎回変えて、中継が前の答えを使い回さないようにする。"""
    return start(api, ms, f"r_tips{i}_ms", api.rpc, chain, "eth_feeHistory", [hex(max(TIP_K) + TIP_N + 2 + i), "latest", [TIP_PCT]], 1)


def take_tips(asks, rw):
    """もう届いている履歴を rw に足して、asks から外す。読めない・形が違う答えは使わない（計算できなければ固定の値になる）。"""
    for a in [a for a in asks if a.done()]:
        asks.remove(a)
        try:
            rw.update(rewards(a.result()))
        except Exception:  # noqa: BLE001
            pass


def volley(api, chain, to, data, signer, p, block, due, nonce, cid, row, jobs, ms):
    """時刻の順に、手数料の履歴を聞く → 署名する → 送る。送った分を jobs に（1 本の記録, 送った返事）で足す。
    止める合図・断られた 1 本・署名の失敗・大きな遅れがあれば、残りは出さない。"""
    todo = sorted([(d - SIGN_SEC - FEE_SEC * i, 0, k) for k, d in due.items() for i in (1, 2)] + [(d - SIGN_SEC, 1, k) for k, d in due.items()] + [(d, 2, k) for k, d in due.items()])
    asks, rw, signed, base_top = [], {}, {}, p["top"] - TIP_MAX
    for i, (at, what, k) in enumerate(todo):
        time.sleep(max(0.0, at - time.time()))
        if what == 0:
            asks.append(ask_tips(api, ms, chain, i))
        elif what == 1:
            take_tips(asks, rw)
            if time.time() - at > LATE_SEC:      # 署名の前なら、番号を使わずに 1 ブロック分だけ飛ばせる
                row["late"] = row.get("late", 0) + 1
                continue
            signed[k] = []
            for tip in ladder(rw, block + k, p["shots"][k]):
                signed[k].append((nonce, tip, POOL.submit(api.raw_tx, cid, nonce, signer, to, data, p["gas"], base_top + tip, tip)))
                nonce += 1
            if k == 0:
                row["known"] = max(rw) - block if rw else None      # 予想のブロックの署名の時に、どこまでの履歴を知っていたか（-3 なら 3 つ前まで）
        elif k in signed:
            try:
                raws = [(n, tip, r.result(3)) for n, tip, r in signed[k]]
            except Exception as e:  # noqa: BLE001  1 本でも署名できなければ、番号が抜けるので、残りも出さない（もう送った分の集計は続ける）
                row["unsigned"] = str(e)[:120]
                return
            if time.time() - at > 2 * LATE_SEC:      # 署名に時間がかかった：飛ばすと番号が抜けるので、残りも出さない
                row["unsigned"] = "署名が遅い"
                return
            for n, tip, raw in raws:
                if api.KILL.exists() or not api.SWITCH.exists():
                    row["stopped"] = True
                    return
                if any(j.done() and j.exception() for _, j in jobs):
                    row["refused"] = True
                    return
                x = {"offset": k, "tip": tip, "late_ms": round((time.time() - at) * 1000), "nonce": n}
                row["txs"].append(x)
                jobs.append((x, POOL.submit(api.rpc, chain, "eth_sendRawTransaction", [raw])))


def arm(api, unit, to, it, signer_fn, limits, now, reviewed):
    """依頼を見たら、その場面の 1 度だけ別スレッドで送る。返り値は状態の文。"""
    c, t = MOON_TIMED[unit], it.get("timed")
    if unit not in reviewed or c["contract"] not in reviewed or "sha256:" + VERSION not in str(reviewed.get("_moon_timed", "")):      # この部品も、別の役が今の版を審査するまで動かない
        return "直前から送る：まだ審査されていない"
    if not isinstance(t, dict) or t.get("practice") or t.get("kind") != c["kind"] or it.get("chain") != c["chain"] or not to:
        return "直前から送る：許していない単位・チェーン・場面"
    try:
        key = (unit, str(t["proxy"]).lower(), int(t["block"]))
    except (KeyError, TypeError, ValueError):
        return "直前から送る：依頼の中身が足りない"
    with _LOCK:
        for k in [k for k, v in _ARM["done"].items() if v < now - 3600]:
            del _ARM["done"][k]
        if key in _ARM["done"]:
            return "直前から送る：この場面はもう受けた"
        if _ARM["th"] is not None and _ARM["th"].is_alive():
            return "直前から送る：前の場面の結果を待っている"
        _ARM["done"][key] = now
        th = _ARM["th"] = threading.Thread(target=lambda: fire(api, unit, to, it, signer_fn(), limits), daemon=True)
        th.start()
    return "直前から送る：受けた"


# ---------------- 練習（12-31）：送らずに、署名の直前まで通す ----------------
class Dry:
    """練習に渡す ai_live。読むだけの名前とメソッドのほかは、呼んだ瞬間に例外になる：署名（raw_tx）・送信・帳簿の書き込み（save_ledger）・番号の取り置き（nonce_note）には届かない。"""
    NAMES = frozenset({"OWNER", "CASH", "cash_delta", "native_usd", "chain_cap", "ledger", "others_loss", "nonce_pick", "timed"})
    METHODS = frozenset({"eth_call", "eth_simulateV1", "eth_getBlockByNumber", "eth_getBalance", "eth_getTransactionCount", "eth_chainId", "eth_feeHistory", "qd_newHead"})
    pool = property(lambda self: DRY_POOL)

    def __init__(self, api):
        self._api = api

    def __getattr__(self, name):
        if name not in self.NAMES:
            raise RuntimeError(f"練習では使えない：{name}")
        return getattr(self._api, name)

    def rpc(self, chain, method, params, timeout=15):
        if method not in self.METHODS:
            raise RuntimeError(f"練習では使えない：{method}")
        return self._api.rpc(chain, method, params, timeout)


def scene_near(chain, now):
    """本物の場面の最中か、受けてから REST_SEC 秒以内か（練習を休むため。_ARM は読むだけ）。"""
    th = _ARM["th"]
    return (th is not None and th.is_alive()) or quiet(chain, now) or any(now - v < REST_SEC for v in list(_ARM["done"].values()))


def staged(api, chain, src, now):
    """単位が成績表に置いた作り物の場面を、いまの番号に合わせて組み直す（番号は数分で変わる）。→ (印, 中身)。使えない時は例外（理由を記録に残す）。"""
    if not src.get("data"):
        raise RuntimeError(str(src.get("none") or "単位が、まだ場面を置いていない"))
    if not 0 <= now - float(src["at"]) < SCENE_OLD_SEC:
        raise RuntimeError("置いてある場面が古い")
    pf = str(src["proxy"]).lower()
    full, jobs = _words(_call(api, chain, pf, "0xfeaf968c"))[0], decode(["address", "uint256", JOBS], bytes.fromhex(src["data"][10:]))[2]
    return {"kind": "tick", "proxy": pf, "answer": int(src["answer"]), "after_round": full & (2 ** 64 - 1), "p": src.get("p"), "practice": True}, ENTRY + encode(["address", "uint256", JOBS], [pf, full, jobs]).hex()


def need_blocks(ready):
    """準備に ready 秒かかる時、更新の何ブロック前に依頼が届いていれば間に合ったか（予想のブロックを狙う分）。
    ブロック h が見えた時に送ると h + LAND に入り、その SIGN_SEC 前に署名を始める。＋2 は、端数の切り上げと、届いた時にもうブロックの途中だった分（最大 1 つ）。"""
    return LAND + int((ready + SIGN_SEC) / BLOCK_SEC) + 2


def practice(api, unit, to, src, limits):
    """作り物の場面（いまの借り手と市場のまま、値段の下がり方だけを深くしたもの。単位が成績表に置く）を、依頼を受けてから署名の直前まで、本物と同じ関数で通す。→ 記録 1 行。
    plan → numbers → 手数料の履歴を 2 回 → ladder。断られても、理由を why に残して残りの工程を測る。使える場面が無い時（no_scene）は、試算のほかの読み取りだけを測る。
    署名する人（signer）は受け取らない。本物の場面のうち、ここに入らないのは帳簿の書き込み（手元のファイル、数 ms）だけ。quiet は立てず、_ARM も書かない。本物の場面が来たら途中でやめる。"""
    dry, chain, ms, src = Dry(api), MOON_TIMED[unit]["chain"], {}, src if isinstance(src, dict) else {}
    row = {"at": api.jst(), "unit": unit, "ok": False, **{k: src[k] for k in ("sym", "drop", "people") if k in src}}

    def go_on():
        if scene_near(chain, time.time()) or api.chain_busy(chain):
            raise RuntimeError("本物の場面か送信が来たので、途中でやめた")
    try:
        try:
            if not to:
                raise RuntimeError("専用の契約が、まだ置かれていない")
            t, data = staged(dry, chain, src, time.time())
        except Exception as e:  # noqa: BLE001
            t, data, row["no_scene"] = None, ENTRY + "00" * 640, str(e)[:120]
        time.sleep(CACHE_SEC)      # いま読んだ答えを、中継が使い回さなくなるまで待つ（本物の場面は、いつも新しく聞く）
        go_on()
        t0, p = time.time(), None
        if t:
            try:
                p = plan(dry, unit, to, t, data, limits, ms)
                row.update(expected_usd=round(p["usd"], 3), p=p["p"], worst_usd=round(p["worst"], 4), n=p["n"])
                start(dry, ms, "clock_ms", clock, dry, chain).result()
            except Exception as e:  # noqa: BLE001
                p, row["why"] = None, str(e)[:200]
        else:
            for f in reads(dry, ms, chain, next(iter(FEEDS)), data).values():
                f.result()
            start(dry, ms, "clock_ms", clock, dry, chain).result()
        row["plan_ms"] = round((time.time() - t0) * 1000)
        go_on()
        numbers(dry, ms, chain)      # 本物の場面では、この前に quiet を立てる
        ready = time.time() - t0
        row["ready_ms"] = round(ready * 1000)
        if "r_sim_ms" in ms:
            row["need_blocks"], row["need_blocks_all"] = need_blocks(ready), need_blocks(ready) - min(SHOTS[0])      # all：いちばん早く出す分（3 ブロック前を狙う 1 本）まで全部
        asks, rw = [], {}
        for i in (41, 42):      # 間隔は本物と同じ。長さは、本物の場面が使わない値（中継に残った答えを、本物の場面に使わせない）
            go_on()
            asks.append(ask_tips(dry, ms, chain, i))
            time.sleep(FEE_SEC)
        head, _ = clock(dry, chain)
        target = head + LAND + 1      # 本物が署名を始める時は、狙うブロックの LAND + 1 個前までが見えている
        take_tips(asks, rw)
        row["known"] = max(rw) - target if rw else None      # 署名の時に、どこまでの履歴が届いていたか（-3 が最新。null は間に合わず、本物なら固定のチップになる）
        for a in asks:      # 遅れて届く分も待って、計算が通るかまで見る
            a.exception()
        take_tips(asks, rw)
        t1 = time.time()
        tips = ladder(rw, target, max(SHOTS[0].values()))
        row.update(ladder_ms=round((time.time() - t1) * 1000, 1), tips=len(tips), ok=p is not None)
    except Exception as e:  # noqa: BLE001
        row.setdefault("why", str(e)[:200])
    row["ms"] = dict(ms)
    keep(api, lambda old: {"practice": ((old.get("practice") or []) + [row])[-60:]})
    return row
