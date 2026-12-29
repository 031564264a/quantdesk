"""fb_lp_kitten_hyperevm：Kittenswap の WHYPE/USDC の池に狭い幅で預け、KITTEN の報酬を受け取る形を、少額で採算が合うか前向きに測る。試算だけ。

作り手：サブエージェントの作り手（2026-12-29）。実資金なし・送信なし・鍵なし・依頼（intents）なし。元手を持ち続ける型で、失う額を機械で止められないため、本番の部品（live/）は作らない。
まねた相手：0x218c601cc1cd4edabbd25c7631fc2c294f7efccb → 契約 0x09174e3ccab69b10d4a450d54857d995da5a7b94
  12-01〜12-29（日本時間）で資産 +1,429 ドル（HYPE の値動きを除いて +1,102 ドル）、平均の元手 約 1,830 ドル、17,601 回の入れ直し。
  写した動き：荒い時間は休む・範囲から外れたらすぐ出る・HYPE と USDC を両方持って交換を減らす・報酬は受け取って売る。
  同じ池でも、休まず入れ直す 0xfb493d4b693bf7e982153ff7a0d7a955d2f454a5 は、HYPE の値動きを除くと 28 日で −237 ドル（notes/fb/2026-12-29-2330-fb_lp_kitten_hyperevm.md）。
やること（1 回）：前の回の続きから、池の全部の出来事（交換・入れ・外し）を 500 ブロックずつ読み、1 ブロックずつ順に判断する。
  ブロック b の判断に使うのは b までの情報だけ。動きが入るのは b＋遅れ（主は 5 ブロック）の終わりの状態。入れる範囲は b で決め、着いた時に外れていれば取り消し（ガスだけ払う）。
  ガスは、そのブロックの本物の基本料で払う。外れて出る時は荒い時で、ガスも高い（区切りの終わりの 1 点で代えると、28 日の主のガス代が 25 ドルでなく 17 ドルに見えた）。
  報酬 ＝ 報酬の速さ × 時間 × 自分の流動性 ÷（池の流動性 ＋ 自分の流動性）。範囲の中にいる間だけ。交換手数料は全部運営に行くので 0。
決まり（2026-12-29 に固定。変えたら VERSION を上げ、数え直す）：下の VARIANTS。「main」が主で、幅 0.5% の 8 通りのうち、12-01〜12-29 の成績が 40 通りの真ん中に一番近いもの。
  ほかは 1 つだけ変えた比べ。best28 は同じ 28 日で一番良かった決まり（甘い見方の見本。合否には使わない）。
うまくいっている印：main の「ex」（HYPE をただ持っていた分を除いた損益）が、14 日で、いちばん良い 1 日を引いてもプラス。
だめな印：stops（やめる条件）に記録が付く。rival の ratio（計算 ÷ 実際の受け取り）が 0.9〜1.1 から外れる（報酬の計算が現実と合っていない）。gap が増える。
読めなかった区間は埋めない：位置をその手前で閉じ、間の値動きは損益に入れず、gap に数える。
"""
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True
NO_COOL = True
NAME = "fb_lp_kitten_hyperevm"
RELAY = "http://127.0.0.1:8545/paper/hyperevm"
VERSION = "2026-12-29a"

POOL = "0x12df9913e9e08453440e3c4b1ae73819160b513e"        # WHYPE/USDC（Algebra 型、目盛り 10 ＝ 0.1%）
KPOOL = "0x71d1fde797e1810711e4c9abcfca6ef04c266196"       # WHYPE/KITTEN（報酬の売り先）
FARM = "0xf3b57fe4d5d0927c3a5e549cb6af1866687e2d62"        # 報酬の契約
VPOOL = "0x3f91aec29ff0a1b5a20b54f3902bc561b4fa4db3"       # この池の報酬の計算（速さと残り）
PLUGIN = "0x84510aa9ed5b356f2b223aa10b930cf6a9604943"      # 池の付属の契約。incentive() が VPOOL でなくなれば、この報酬は終わり
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
RIVAL = "0x09174e3ccab69b10d4a450d54857d995da5a7b94"

# 名前 → 元手（ドル）・幅（0.1% の目盛りの数）・遅れ（ブロック）・荒さを見る秒数・見込みの報酬が費用の何倍なら入るか
VARIANTS = {
    "main": {"C": 300, "k": 5, "delay": 5, "W": 600, "m": 6.0},
    "delay2": {"C": 300, "k": 5, "delay": 2, "W": 600, "m": 6.0},
    "delay10": {"C": 300, "k": 5, "delay": 10, "W": 600, "m": 6.0},
    "delay20": {"C": 300, "k": 5, "delay": 20, "W": 600, "m": 6.0},
    "cap100": {"C": 100, "k": 5, "delay": 5, "W": 600, "m": 6.0},
    "cap700": {"C": 700, "k": 5, "delay": 5, "W": 600, "m": 6.0},
    "width3": {"C": 300, "k": 3, "delay": 5, "W": 600, "m": 6.0},
    "width10": {"C": 300, "k": 10, "delay": 5, "W": 600, "m": 6.0},
    "best28": {"C": 300, "k": 5, "delay": 5, "W": 600, "m": 4.0},
}
WMAX = max(v["W"] for v in VARIANTS.values())

FEE = 0.0004                  # 交換の費用（池の手数料 0.02〜0.034% ＋ ずれ）。相手の実際は 約 0.037%
KSELL = 0.98                  # KITTEN を売って残る割合（中値に対して）
THETA = 0.25                  # 手持ちのうち使える額がこの割合を下回る時だけ交換する
SELL_FRAC = 0.10              # たまった報酬が元手のこの割合を超えたら売る（または日が変わった後の最初の外しで）
GAS = {"enter": 670_000, "exit": 400_000, "swap": 240_000, "sell": 300_000, "miss": 100_000}      # 相手の受領書から（中央値）
TIP_GWEI = 0.05               # 基本料に足す分（相手は 0.004〜0.05）
GAS_CAP = 5.0                 # 基本料がこれ（gwei）を超える間は動かず、下がるまで待つ。ふだんは 0.1、荒い時は 1,000 を超える。相手が 5 を超えて出たのは 17,600 回のうち 4 回
DEAD_FRAC = 0.15              # 元手のこの割合を切ったら終わり

GRID = 500                    # この幅の区切りごとに読む。区切りが同じなら、どこで止めて続けても同じ数字になる
LAG = 300                     # 最新からこの数だけ手前までしか読まない（中継の提供元に 約 120 ブロック遅れるものがある）
MAX_CHUNKS, TIME_BUDGET = 4, 15      # 1 回に読む区切りの数と秒の上限。遅れを取り戻す時だけ増える
GAP_TRIES = 12                # 同じ区切りがこの回数（約 1 時間）読めなければ「欠け」にして先へ進む
KEEP_DAYS = 40
TRACK_BLOCKS = 22_000         # 相手の位置を追うのは 約 6 時間まで（預けっぱなしの人を追わない）
TRACK_MAX = 200

# やめる条件（当たった日時と理由を残す。数えるのは続ける）
STOP_LOSS = 0.15              # 1. 累計が元手の −15%
STOP_KITTEN = 0.0022          # 3. KITTEN が 12-29 の値段 0.00366 ドルの 6 割以下
STOP_RANGE = 5070             # 4. 1 目盛りの中のお金の 1 日平均が、12-22〜12-28 の平均 3,380 ドルの 1.5 倍以上
STOP_RATE = 3.5               # 5. 報酬の速さ（枚/秒）
SESSION = requests.Session()
CALLS = [0]


class ReadError(Exception):
    """読めなかった。推測で埋めずに、次の回にやり直す。"""


def sel(sig):
    return keccak.new(digest_bits=256, data=sig.encode()).digest()[:4]


def topic(sig):
    return "0x" + keccak.new(digest_bits=256, data=sig.encode()).hexdigest()


T_SWAP = topic("Swap(address,address,int256,int256,uint160,uint128,int24)")
T_MINT = topic("Mint(address,address,int24,int24,uint128,uint256,uint256)")
T_BURN = topic("Burn(address,int24,int24,uint128,uint256,uint256)")
T_ENTER = topic("FarmEntered(uint256,bytes32,uint128)")
T_END = topic("FarmEnded(uint256,bytes32,address,address,address,uint256,uint256)")
SNAP = [(POOL, sel("globalState()")), (POOL, sel("liquidity()")), (KPOOL, sel("globalState()")), (VPOOL, sel("rewardRates()")), (VPOOL, sel("rewardReserves()")), (PLUGIN, sel("incentive()"))]


# ---------- 読む ----------

def rpc(method, params, timeout=20):
    """中継の接続切れだけ 1 回やり直す。"""
    for i in range(2):
        try:
            CALLS[0] += 1
            j = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers={"X-QD-Caller": NAME}, timeout=timeout).json()
            break
        except requests.ConnectionError:
            if i:
                raise ReadError(f"{method}: 中継につながらない") from None
            time.sleep(0.2)
        except (requests.RequestException, ValueError) as e:
            raise ReadError(f"{method}: {type(e).__name__}") from e
    if j.get("error") or j.get("result") is None:
        raise ReadError(f"{method}: {j.get('error') or '空の答え'}"[:200])
    return j["result"]


def word(data, i, signed=False):
    v = int(data[2 + 64 * i:66 + 64 * i], 16)
    return v - (1 << 256) if signed and v >> 255 else v


def snapshot(b):
    """ブロック b の終わりの状態。どれか 1 つでも読めなければ ReadError。"""
    data = "0x" + (sel("aggregate3((address,bool,bytes)[])") + encode(["(address,bool,bytes)[]"], [[(a, True, d) for a, d in SNAP]])).hex()
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": data}, hex(b)])
    try:
        out = ["0x" + r.hex() if ok else "" for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
        sq, tick, liq, ksq = word(out[0], 0), word(out[0], 1, True), word(out[1], 0), word(out[2], 0)
        rate, left, inc = word(out[3], 0) / 1e18, word(out[4], 0), "0x" + out[5][-40:]
    except Exception as e:  # noqa: BLE001
        raise ReadError(f"池の値が読めない（{b}）: {type(e).__name__}") from e
    if not sq or not ksq:
        raise ReadError(f"池の値が 0（{b}）")
    h = rpc("eth_getBlockByNumber", [hex(b), False])
    on = inc.lower() == VPOOL and left > 0
    return {"b": b, "t": int(h["timestamp"], 16), "gwei": int(h.get("baseFeePerGas") or "0x5f5e100", 16) / 1e9, "sq": sq, "tick": tick, "L": liq, "ksq": ksq, "r": rate if on else 0.0}


def parse(logs):
    """ログ → (ブロック, 番号, 種類, 中身) を順に並べたもの。"""
    mints, out = {}, []
    for x in logs:
        if x["topics"][0] == T_MINT and x["address"].lower() == POOL:
            mints.setdefault((x["transactionHash"], word(x["data"], 1)), []).append((word(x["topics"][2], 0, True), word(x["topics"][3], 0, True)))
    for x in logs:
        a, t, d, at = x["address"].lower(), x["topics"], x["data"], (int(x["blockNumber"], 16), int(x["logIndex"], 16))
        if a == KPOOL:
            if t[0] == T_SWAP:
                out.append((*at, "k", word(d, 2)))
        elif a == FARM:
            if t[0] == T_ENTER:
                rng = mints.get((x["transactionHash"], word(d, 0)))
                if rng:
                    out.append((*at, "in", (str(word(t[1], 0)), word(d, 0), *rng[0])))
            elif t[0] == T_END:
                out.append((*at, "end", (str(word(t[1], 0)), "0x" + d[90:130].lower(), word(d, 2))))
        elif t[0] == T_SWAP:
            out.append((*at, "s", (word(d, 2), word(d, 3), word(d, 4, True))))
        elif t[0] == T_MINT:
            out.append((*at, "l", (word(t[2], 0, True), word(t[3], 0, True), word(d, 1))))
        elif t[0] == T_BURN:
            out.append((*at, "l", (word(t[2], 0, True), word(t[3], 0, True), -word(d, 0))))
    out.sort(key=lambda e: e[:2])
    return out


def base_fees(lo, hi):
    """lo〜hi の 1 ブロックごとの基本料（gwei）。1 つ前のブロックとの高い方にする：約 1 分に 1 回の大きいブロックは、周りが 800 でも 0.1 のままで、ふつうの取引は入れない。
    5 ブロック分しか返さない提供元があるので、足りなければ本数を変えて聞き直す（同じ問いは中継が 2 秒覚えている）。"""
    want = hi - lo + 2                            # lo の 1 つ前から
    for i in range(4):
        h = rpc("eth_feeHistory", [hex(want + i), hex(hi), []])
        try:
            at = lo - 1 - int(h["oldestBlock"], 16)
            raw = [int(x, 16) / 1e9 for x in h["baseFeePerGas"][max(at, 0):][:want]]
        except Exception as e:  # noqa: BLE001
            raise ReadError(f"基本料の形が違う（{lo}〜{hi}）: {type(e).__name__}") from e
        if at >= 0 and len(raw) == want:
            return [max(x, y) for x, y in zip(raw, raw[1:])]
    raise ReadError(f"基本料が途中まで（{lo}〜{hi}）")


def fetch(px, hi):
    """px の次のブロックから hi までの出来事・hi の池の値・1 ブロックごとの基本料。どんな失敗も ReadError にする（状態はまだ変えていないので、次の回にやり直せる）。"""
    q = {"address": [POOL, KPOOL, FARM], "fromBlock": hex(px["b"] + 1), "toBlock": hex(hi), "topics": [[T_SWAP, T_MINT, T_BURN, T_ENTER, T_END]]}
    logs = rpc("eth_getLogs", [q], 30)
    try:
        evs = parse(logs)
    except Exception as e:  # noqa: BLE001
        raise ReadError(f"ログの形が違う（{px['b'] + 1}〜{hi}）: {type(e).__name__}") from e
    snap = snapshot(hi)
    if not tail_ok(px, evs, snap):
        raise ReadError(f"ログが途中まで（{px['b'] + 1}〜{hi}）")
    return evs, snap, base_fees(px["b"] + 1, hi)


def tail_ok(px, evs, snap):
    """ログを全部当てた終わりの値段と流動性が、その区切りの終わりの池の値と同じか（遅れた提供元が途中までしか返さないのを見つける）。"""
    sq, tick, liq, ksq = px["sq"], px["tick"], px["L"], px["ksq"]
    for e in evs:
        if e[2] == "s":
            sq, liq, tick = e[3]
        elif e[2] == "l" and e[3][0] <= tick < e[3][1]:
            liq += e[3][2]
        elif e[2] == "k":
            ksq = e[3]
    return sq == snap["sq"] and ksq == snap["ksq"] and abs(liq - snap["L"]) <= 1e-6 * max(snap["L"], 1)


# ---------- 試算の中身 ----------

DAY_KEYS = ("rew", "cut", "kpx", "mv", "hold", "sw", "gas", "n", "miss", "inr", "pos", "idle", "wait", "lag")


def zero():
    return dict.fromkeys(DAY_KEYS, 0.0)


def day_of(t):
    return int((t + 32400) // 86400)


def day_str(d):
    return time.strftime("%Y-%m-%d", time.gmtime(d * 86400))


def net(d):
    return d["rew"] - d["cut"] + d["kpx"] + d["mv"] - d["sw"] - d["gas"]


def newer(times, t):
    """小さい順の時刻の並びのうち、t より後の数。"""
    lo, hi = 0, len(times)
    while lo < hi:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if times[mid] > t else (mid + 1, hi)
    return len(times) - lo


def usd(px):
    """HYPE の値段（ドル）と KITTEN の値段（ドル）。"""
    p = (px["sq"] / 2 ** 96) ** 2 * 1e12
    return p, p / (px["ksq"] / 2 ** 96) ** 2


def new_sim(v, px):
    p, _ = usd(px)
    x = v["C"] / 2 / p
    return {"in": 0, "pb": 0, "lo": 0, "hi": 0, "l": 0.0, "ob": 0, "X": x, "Y": v["C"] / 2, "Z": 0.0, "K": 0.0, "kv": 0.0, "v": float(v["C"]), "p": p, "X0": x, "sold": 0, "dead": 0, "d": zero(), "tot": zero(), "days": []}


def held(s, sq):
    """位置の中の HYPE と USDC。"""
    a, b = 1.0001 ** (s["lo"] / 2), 1.0001 ** (s["hi"] / 2)
    q = min(max(sq, a), b)
    return s["l"] * (1 / q - 1 / b) / 1e18, s["l"] * (q - a) / 1e6


def mark(s, px, p, ku):
    """いまの値段で評価し直し、前からの差を足す。戻り値は持っている HYPE の全部。"""
    x, y = held(s, px["sq"] / 2 ** 96) if s["in"] else (0.0, 0.0)
    x += s["X"]
    v = x * p + y + s["Y"] + s["Z"]
    d = s["d"]
    d["mv"] += v - s["v"]
    d["hold"] += s["X0"] * (p - s["p"])
    d["kpx"] += (s["K"] * ku - s["kv"]) * KSELL
    s["v"], s["p"], s["kv"] = v, p, s["K"] * ku
    return x


def pay_gas(s, px, p, kind):
    g = GAS[kind] * (px["gwei"] + TIP_GWEI) / 1e9 * p
    s["d"]["gas"] += g
    s["Z"] -= g
    s["v"] -= g


def level(s, C, p):
    """受け取った分（Z）で元手を C まで戻す。Z がマイナスなら USDC、足りなければ HYPE から払う。"""
    if s["Z"] < 0:
        s["Y"], s["Z"] = s["Y"] + s["Z"], 0.0
        if s["Y"] < 0:
            s["X"], s["Y"] = s["X"] + s["Y"] / p, 0.0
    else:
        add = min(s["Z"], max(C - s["X"] * p - s["Y"], 0.0))
        s["Y"], s["Z"] = s["Y"] + add, s["Z"] - add


def land(s, v, px, p, ku, b, t):
    """送った動きが b の終わりの状態に入る。"""
    d = s["d"]
    s["pb"] = 0
    sq, tick = px["sq"] / 2 ** 96, px["tick"]
    mark(s, px, p, ku)
    if s["in"]:                                   # 外す（報酬の受け取りも同じ取引）
        x, y = held(s, sq)
        s["X"], s["Y"], s["in"], s["l"] = s["X"] + x, s["Y"] + y, 0, 0.0
        d["n"] += 1
        d["lag"] += b - s["ob"]
        pay_gas(s, px, p, "exit")
        if s["K"] > 0 and (s["K"] * ku >= SELL_FRAC * v["C"] or s["sold"] != day_of(t)):
            s["Z"] += s["K"] * ku * KSELL         # 売った分は、もう損益に入っている（受け取った時に値引き後の額で数えた）
            s["v"] += s["K"] * ku * KSELL
            s["K"], s["kv"], s["sold"] = 0.0, 0.0, day_of(t)
            pay_gas(s, px, p, "sell")
        level(s, v["C"], p)
        if s["v"] + s["K"] * ku * KSELL < DEAD_FRAC * v["C"]:
            s["dead"], s["Y"], s["X"], s["X0"] = int(t), s["Y"] + s["X"] * p, 0.0, 0.0
        return
    if not s["lo"] <= tick < s["hi"]:             # 着いた時に範囲の外：契約が取り消す
        d["miss"] += 1
        pay_gas(s, px, p, "miss")
        return level(s, v["C"], p)
    a, bb = 1.0001 ** (s["lo"] / 2), 1.0001 ** (s["hi"] / 2)
    q = min(max(sq, a), bb)
    ux, uy = (1 / q - 1 / bb) / 1e18, (q - a) / 1e6      # 流動性 1 あたりの HYPE と USDC
    val, inv = ux * p + uy, s["X"] * p + s["Y"]
    fit = lambda: min(s["X"] / ux if ux > 0 else 1e99, s["Y"] / uy if uy > 0 else 1e99)      # noqa: E731
    liq = fit()
    if liq * val < THETA * inv:                   # 手持ちが偏っている：範囲に合う割合に交換してから入れる
        c = abs(inv / val * ux - s["X"]) * p * FEE
        s["X"] = inv / val * ux * (inv - c) / inv
        s["Y"] = inv - c - s["X"] * p
        d["sw"] += c
        s["v"] -= c
        pay_gas(s, px, p, "swap")
        liq = fit()
    s["l"] = max(liq * (1 - 1e-9), 0.0)
    s["X"], s["Y"], s["in"] = s["X"] - s["l"] * ux, s["Y"] - s["l"] * uy, 1
    pay_gas(s, px, p, "enter")


def decide(s, v, px, p, ku, rng, crosses, b, t, warm):
    """b の終わりの状態だけを見て、入る・出るを決める。"""
    if s["pb"] or s["dead"]:
        return
    tick, k = px["tick"], v["k"]
    if s["in"]:
        if not s["lo"] <= tick < s["hi"]:
            s["pb"], s["ob"] = b + v["delay"], b
        return
    if t - warm < v["W"] or px["gwei"] > GAS_CAP:      # 荒さを見る時間がまだ足りない・ガスが高すぎる
        return
    n = newer(crosses, t - v["W"])
    gas = (GAS["enter"] + GAS["exit"] + GAS["swap"]) * (px["gwei"] + TIP_GWEI) / 1e9 * p / v["C"]
    each = px["r"] * ku * KSELL / (rng + v["C"] / k) * v["W"] / max(n, 0.5) * k      # 1 回入って期待できる報酬（1 ドルあたり）
    if each <= v["m"] * (0.00025 * k + FEE / 2 + gas):         # 1 回の費用：値動きの損・交換・ガス
        return
    lo = 10 * round((tick - 5 * k) / 10)
    if not lo <= tick < lo + 10 * k:
        lo = tick // 10 * 10
    s["lo"], s["hi"], s["pb"] = lo, lo + 10 * k, b + v["delay"]


def accrue(s, px, ku, dt):
    d = s["d"]
    if s["in"]:
        d["pos"] += dt
        if s["lo"] <= px["tick"] < s["hi"]:
            d["inr"] += dt
            q = px["r"] * dt * s["l"] / (px["L"] + s["l"]) if s["l"] > 0 else 0.0
            if q:
                s["K"] += q
                s["kv"] += q * ku
                d["rew"] += q * ku
                d["cut"] += q * ku * (1 - KSELL)
    else:
        d["wait" if s["pb"] else "idle"] += dt


def one_tick(px):
    """いまの 1 目盛り（0.1%）の中のお金（ドル）。"""
    a = px["tick"] // 10 * 10
    return px["L"] * (1.0001 ** ((a + 10) / 2) - 1.0001 ** (a / 2)) / 1e6


def close_day(st, px, p, ku, day):
    """日が変わる前に、その日の合計を締める。"""
    old = st["day"]
    for name, s in st["sims"].items():
        x = mark(s, px, p, ku)
        d = s["d"]
        for key in DAY_KEYS:
            s["tot"][key] += d[key]
        s["days"].append([old, *(round(d[key], 4) for key in DAY_KEYS)] if name == "main" else [old, round(net(d), 4), round(net(d) - d["hold"], 4)])
        del s["days"][:-KEEP_DAYS]
        s["d"], s["X0"] = zero(), x
    m = st["mkt"]
    st["mdays"].append([old, round(m["obs"]), round(m["gap"]), round(m["rng"] / m["obs"]) if m["obs"] else 0, m["cross"], round(p, 3), round(ku, 6), round(px["r"], 3)])
    del st["mdays"][:-KEEP_DAYS]
    r = st["riv"]
    for key in r:
        st["rtot"][key] = st["rtot"].get(key, 0) + r[key]
    st["rdays"].append([old, *(round(r[key], 2) for key in ("n", "kit", "usd", "real", "model", "lag", "lagn"))])
    del st["rdays"][:-KEEP_DAYS]
    if m["obs"] >= 72000 and m["rng"] / m["obs"] >= STOP_RANGE:
        stop(st, "range_1.5x", px["t"], f"1 目盛りの中のお金の 1 日平均 {m['rng'] / m['obs']:.0f} ドル（線 {STOP_RANGE}）")
    last = st["sims"]["main"]["days"][-7:]
    if len(last) == 7 and sum(net(dict(zip(DAY_KEYS, x[1:]))) for x in last) < 0:
        stop(st, "week_minus", px["t"], f"直近 7 日の合計 {sum(net(dict(zip(DAY_KEYS, x[1:]))) for x in last):.2f} ドル")
    st["mkt"], st["riv"], st["day"] = {"obs": 0.0, "gap": 0.0, "rng": 0.0, "cross": 0}, new_rival(), day


def new_rival():
    return {"n": 0, "kit": 0.0, "usd": 0.0, "real": 0.0, "model": 0.0, "lag": 0, "lagn": 0}


def stop(st, key, t, why):
    """やめる条件に当たった最初の時刻・理由・その時の main の累計を残す。"""
    if key not in st["stops"]:
        n, h = total(st["sims"]["main"])
        st["stops"][key] = {"at": time.strftime("%m-%d %H:%M", time.gmtime(t + 32400)), "why": why, "net": round(n, 2), "ex": round(n - h, 2)}


def total(s):
    """始めてからの損益と、そのうち HYPE をただ持っていた分。"""
    return net(s["tot"]) + net(s["d"]), s["tot"]["hold"] + s["d"]["hold"]


def run_chunk(st, evs, snap, fees):
    """1 つの区切りを、1 ブロックずつ順に進める。evs は区切りの中の出来事、snap は区切りの終わりの池の値、fees は 1 ブロックごとの基本料。"""
    px, sims = st["px"], [(s, VARIANTS[n]) for n, s in st["sims"].items() if not s["dead"]]
    lo, t_lo, hi = px["b"], px["t"], snap["b"]
    slope = (snap["t"] - t_lo) / (hi - lo)
    p, ku = usd(px)
    rng, i, n = one_tick(px), 0, len(evs)
    crosses, track = st["cross"], st["track"]
    while True:
        end = i >= n
        b = hi + 1 if end else evs[i][0]
        t = float(snap["t"]) if end else t_lo + (b - lo) * slope
        # 1. この間（前の出来事 → b の手前）に着いた動きと、たまった報酬
        dt = t - px["t"]
        for s, v in sims:
            if s["dead"]:
                continue
            t0 = px["t"]
            while s["pb"] and s["pb"] < b:
                if fees[s["pb"] - lo - 1] > GAS_CAP:      # ガスが高すぎる：次のブロックまで待つ
                    s["pb"] += 1
                    continue
                at, tp = s["pb"], max(t_lo + (s["pb"] - lo) * slope, t0)
                px["gwei"] = fees[at - lo - 1]
                accrue(s, px, ku, tp - t0)
                land(s, v, px, p, ku, at, tp)
                t0 = tp
                decide(s, v, px, p, ku, rng, crosses, at, tp, st["warm"])
            accrue(s, px, ku, t - t0)
        for x in track.values():                  # 相手の位置：[下, 上, 流動性, 計算した報酬, 入ったブロック, 外れたブロック]
            if x[0] <= px["tick"] < x[1]:
                x[3] += px["r"] * dt * x[2] / max(px["L"], x[2])
                x[5] = 0
            elif not x[5]:
                x[5] = px["b"]
        st["mkt"]["obs"] += dt
        st["mkt"]["rng"] += rng * dt
        if day_of(t) != st["day"]:
            close_day(st, px, p, ku, day_of(t))
        px["t"] = t
        if end:
            break
        # 2. b の出来事を当てる
        cell = px["tick"] // 10
        while i < n and evs[i][0] == b:
            _, _, kind, e = evs[i]
            i += 1
            if kind == "s":
                px["sq"], px["L"], px["tick"] = e
            elif kind == "l":
                if e[0] <= px["tick"] < e[1]:
                    px["L"] += e[2]
            elif kind == "k":
                px["ksq"] = e
            elif kind == "in":
                track[e[0]] = [e[2], e[3], e[1], 0.0, b, 0]
            else:
                rival_end(st, e, ku, b)
        px["b"], px["gwei"] = b, fees[b - lo - 1]
        p, ku = usd(px)
        rng = one_tick(px)
        if px["tick"] // 10 != cell:
            crosses.append(round(t, 3))
            st["mkt"]["cross"] += 1
        # 3. b の終わりの状態で決める
        for s, v in sims:
            decide(s, v, px, p, ku, rng, crosses, b, t, st["warm"])
    px.update(snap, t=float(snap["t"]))           # 終わりの値は、確かめた池の値に合わせる（報酬の速さは次の区切りから使う）
    del crosses[:len(crosses) - newer(crosses, px["t"] - WMAX)]
    for key in [key for key, x in track.items() if hi - x[4] > TRACK_BLOCKS] + list(track)[:-TRACK_MAX]:
        track.pop(key, None)
    for s, v in sims:
        mark(s, px, p, ku)
    n_main, _ = total(st["sims"]["main"])
    if n_main <= -STOP_LOSS * VARIANTS["main"]["C"]:
        stop(st, "loss_15pct", px["t"], f"累計 {n_main:.2f} ドル")
    if ku <= STOP_KITTEN:
        stop(st, "kitten_60pct", px["t"], f"KITTEN {ku:.5f} ドル（線 {STOP_KITTEN}）")
    if px["r"] <= STOP_RATE:
        stop(st, "rate_low", px["t"], f"報酬の速さ {px['r']:.3f} 枚/秒（線 {STOP_RATE}）")


def rival_end(st, e, ku, b):
    """報酬の位置が終わった。まねる相手のものなら、実際の受け取りと、同じ位置をこちらの式で計算した額を並べる。"""
    token, owner, reward = e
    x = st["track"].pop(token, None)
    if owner != RIVAL:
        return
    r = st["riv"]
    real = reward / 1e18
    r["n"] += 1
    r["kit"] += real
    r["usd"] += real * ku
    if x:
        r["real"] += real
        r["model"] += x[3]
        if x[5]:
            r["lag"] += b - x[5]
            r["lagn"] += 1


def start(st, snap):
    st.clear()
    st.update({"v": VERSION, "px": {**snap, "t": float(snap["t"])}, "since": snap["t"], "day": day_of(snap["t"]), "warm": float(snap["t"]), "cross": [], "track": {},
               "sims": {n: new_sim(v, snap) for n, v in VARIANTS.items()}, "mkt": {"obs": 0.0, "gap": 0.0, "rng": 0.0, "cross": 0}, "mdays": [],
               "riv": new_rival(), "rtot": {}, "rdays": [], "stops": {}, "gaps": {"n": 0, "blocks": 0, "sec": 0.0, "last": []}, "stuck": None})


def skip_gap(st, snap, why):
    """読めなかった区間を飛ばす。位置は手前で閉じ（外すガスは払う）、間の値動きは損益に入れない。"""
    px = st["px"]
    p, ku = usd(px)
    q, ku2 = usd(snap)
    for n, s in st["sims"].items():
        if s["dead"]:
            continue
        mark(s, px, p, ku)
        if s["in"]:
            x, y = held(s, px["sq"] / 2 ** 96)
            s["X"], s["Y"], s["in"], s["l"] = s["X"] + x, s["Y"] + y, 0, 0.0
            s["d"]["n"] += 1
            pay_gas(s, px, p, "exit")
            level(s, VARIANTS[n]["C"], p)
        s["pb"] = 0
        e = s["X"] * p + s["Y"]
        s["X"], s["Y"], s["p"], s["K"] = e / 2 / q, e / 2, q, s["kv"] / ku2      # 持っている物の価値を、欠けの前と同じにそろえ直す
        s["v"] = e + s["Z"]
    t, end = px["t"], float(snap["t"])
    while t < end:                                # 欠けた秒数を、日ごとに分けて数える
        cut = min(end, (day_of(t) + 1) * 86400 - 32400)
        st["mkt"]["gap"] += cut - t
        t = cut
        if day_of(t) != st["day"]:
            close_day(st, snap, q, ku2, day_of(t))
    for s in st["sims"].values():
        s["X0"] = s["X"]
    g = st["gaps"]
    g["n"] += 1
    g["blocks"] += snap["b"] - px["b"]
    g["sec"] += end - px["t"]
    g["last"] = (g["last"] + [[px["b"] + 1, snap["b"], str(why)[:80]]])[-5:]
    st["px"], st["warm"], st["cross"], st["track"] = {**snap, "t": end}, end, [], {}


def advance(st, res):
    head = int(rpc("eth_blockNumber", []), 16)
    top = (head - LAG) // GRID * GRID
    res["head"] = head
    if st.get("v") != VERSION:
        return start(st, snapshot(top))
    t0 = time.time()
    for _ in range(MAX_CHUNKS):
        lo = st["px"]["b"]
        hi = lo + GRID
        if hi > top or time.time() - t0 > TIME_BUDGET:
            break
        try:
            got = fetch(st["px"], hi)
        except ReadError as e:
            k = st["stuck"] if st["stuck"] and st["stuck"][0] == lo else [lo, 0]
            st["stuck"] = [lo, k[1] + 1]
            if st["stuck"][1] < GAP_TRIES:
                raise
            last = st["gaps"]["last"]             # あきらめて先へ。続けて 2 つ目の時と、次の区切りの値も読めない時（古すぎる）は、いまの手前（top）まで飛ばす
            try:
                after = snapshot(top if last and last[-1][1] == lo else hi)
            except ReadError:
                after = snapshot(top)
            skip_gap(st, after, e)
            st["stuck"] = None
            res["errors"] += 1
            continue
        st["stuck"] = None
        run_chunk(st, *got)
        res["chunks"] = res.get("chunks", 0) + 1


def judge(st):
    """合否の材料：始めた日の次の日から 14 日（日本時間の日付ごとの合計）。いちばん良い 1 日を引いた額を必ず出す。"""
    rows = [x for x in st["sims"]["main"]["days"] if x[0] > day_of(st["since"])][:14]
    n = [net(dict(zip(DAY_KEYS, x[1:]))) for x in rows]
    ex = [a - dict(zip(DAY_KEYS, x[1:]))["hold"] for a, x in zip(n, rows)]
    out = {"days": len(rows), "net": round(sum(n), 2), "ex": round(sum(ex), 2)}
    if rows:
        out.update({"ex_minus_best_day": round(sum(ex) - max(ex), 2), "worst_day": round(min(ex), 2), "week1": round(sum(ex[:7]), 2), "week2": round(sum(ex[7:]), 2)})
    if len(rows) == 14:
        out["pass"] = out["ex_minus_best_day"] > 0
    return out


def show(s):
    a = {key: s["tot"][key] + s["d"][key] for key in DAY_KEYS}
    n = net(a)
    return {"net": round(n, 2), "ex": round(n - a["hold"], 2), "reward": round(a["rew"], 2), "reward_cut": round(-a["cut"], 2), "kitten_move": round(a["kpx"], 2), "lp": round(a["mv"] - a["hold"], 2), "hype_hold": round(a["hold"], 2),
            "swap": round(-a["sw"], 2), "gas": round(-a["gas"], 2), "n": int(a["n"]), "miss": int(a["miss"]), "in_range_h": round(a["inr"] / 3600, 1), "in_pos_h": round(a["pos"] / 3600, 1), "rest_h": round(a["idle"] / 3600, 1),
            "exit_blocks": round(a["lag"] / a["n"], 1) if a["n"] else None, "dead": s["dead"] or None}


def report(st, res):
    r = {key: st["rtot"].get(key, 0) + st["riv"][key] for key in st["riv"]}
    m = st["sims"]["main"]
    rows = []
    for x in m["days"]:
        d = dict(zip(DAY_KEYS, x[1:]))
        rows.append([day_str(x[0])[5:], round(net(d), 2), round(net(d) - d["hold"], 2), round(d["rew"] - d["cut"] + d["kpx"], 2), round(d["mv"] - d["hold"], 2), round(-d["sw"], 2), round(-d["gas"], 2), int(d["n"]), round(d["idle"] / 3600, 1)])
    res.update({"block": st["px"]["b"], "behind_blocks": res["head"] - st["px"]["b"], "since": time.strftime("%m-%d %H:%M", time.gmtime(st["since"] + 32400)), "main": show(m), "main_in": m["in"],
                "compare": {n: {key: q[key] for key in ("net", "ex", "n", "dead")} for n, q in ((n, show(s)) for n, s in st["sims"].items()) if n != "main"},
                "days_cols": "日・損益・HYPE の値動きを除く・報酬（売った後）・値動きの損・交換・ガス・回数・休んだ時間", "days": rows, "judge": judge(st), "stops": st["stops"], "gap": st["gaps"], "stuck": st["stuck"],
                "rival": {"n": r["n"], "kitten": round(r["kit"]), "usd": round(r["usd"], 2), "ratio": round(r["model"] / r["real"], 3) if r["real"] else None, "exit_blocks": round(r["lag"] / r["lagn"], 1) if r["lagn"] else None},
                "market": {"hype": round(usd(st["px"])[0], 3), "kitten": round(usd(st["px"])[1], 6), "rate": round(st["px"]["r"], 3), "one_tick_usd": round(one_tick(st["px"])), "gwei": round(st["px"]["gwei"], 3)}})


def step(state: dict) -> dict:
    t0 = time.time()
    CALLS[0] = 0
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "fail_kind": {}}
    fresh = state.get("v") == VERSION
    m = state["sims"]["main"] if fresh else None
    before = (total(m), m["tot"]["n"] + m["d"]["n"], state["day"], len(m["days"])) if fresh else ((0.0, 0.0), 0, 0, 0)
    try:
        advance(state, res)
    except ReadError as e:                        # 読めなかっただけ。試算の中の誤りは外へ出す（runner が状態を保存しない）
        res["errors"] += 1
        text = str(e).lower()
        res["fail_kind"]["rpc_range" if "range" in text else "rpc_lag" if "途中まで" in text or "not found" in text else "rpc_denied"] = 1
        res["last_error"] = f"{type(e).__name__}: {e}"[:200]
    if state.get("v") == VERSION and "head" in res:
        report(state, res)
        m = state["sims"]["main"]
        (n1, h1), (n0, h0) = total(m), before[0]
        res["est_net_usd"] = round(n1 - h1 - n0 + h0, 6)          # この回の損益（HYPE をただ持っていた分を除く）。含めた額は main.net
        res["opportunities"] = int(m["tot"]["n"] + m["d"]["n"] - before[1])
        if fresh and state["day"] != before[2]:   # 締めた日のうち、HYPE の値動きを除いて黒字だった日の数
            res["positive"] = sum(1 for x in m["days"] if x[0] >= before[2] and net(dict(zip(DAY_KEYS, x[1:]))) > x[1 + DAY_KEYS.index("hold")])
    res.update({"calls": CALLS[0], "sec": round(time.time() - t0, 2)})
    return res
