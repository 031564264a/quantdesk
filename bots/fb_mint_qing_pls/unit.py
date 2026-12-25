"""fb_mint_qing_pls：PulseChain の定額の売り場（Purchase(address,uint256)・GetMarketRate を持つトークン。AFFECTION の系統と「QING」という包み）で、定価で受け取ったコインを PulseX の池で売る差を、本番と同じ取引の eth_call で試算する paper の単位。清算以外・元手なし。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（受領書と callTracer を読んだ。notes/earners/2026-12-25-pls-qing-mint-window.md）：
  0x953c1ba7029c92741a1739dcd18a8a462109b618 の 0xa3ff702589a02004b27633b1de602151349d59d1a03670722e128fff6a1c87ef（ブロック 28378825）。0xd11f6892（q⩜）の参加の口 0x0764c80c を 900 回呼んで 900 枚を発行させ、
    定価（0.07 枚の 0xa45d0dca ＝ 1 枚）で買って池 2 つで売った。受け取り − 払い ＝ +1,310,711 PLS、ガス 15,797 PLS（約 6.6 ドル）。参加に要る利用者トークンは、直前の 0xd880f9eb4a071fe2c795288a3ba4a75657b958717c9a02d3f179f4fdfdf62dc6 で工場 0xba6ccd38 の New(string,string) で作った（送金 0・ガス 1,092 万）。
  0x515367edd1ff94dbd0156e0058ab38717e4b2add の 0xa19572928cb801d168828f02ab2e6187800571498f6b17a048c2e53025d56b61。AFFECTION 1 枚 ＝ 1 枚の売り場 0x455a4938 に、0x47574387 の口 0xcb4157bd で在庫を 9 枚発行させ、買って売った。約 33 分に 11 取引で +548,390 WPLS − ガス 118,700 PLS（約 2.2 ドル）。
しくみ：発行の口はだれでも・何度でも呼べ、1 回で 1 枚が売り場の在庫になる（公開された使い方で、上限の枚数まで）。売り場は定価なので、池の値段が定価より上がるたびに差が開く。
  1 取引の中で、池から WPLS を先に受け取り →（QING だけ）利用者トークンを作る → 発行の口を必要な回数呼ぶ → 払う通貨を池で買う → 定価で買う → 池で売る → WPLS を返す。利益が下限に届かなければ全部取り消し。

期待値：いま残っている差は 1 回 約 0.6 ドル（ブロック 28397009 の試算：受け取り 133,956 PLS − ガス 13,921 PLS、300 枚で 1 本。無関係の番地から流した。未実現）。取った後に開き直す速さは未測定で、「1 日いくら」は言えない。
  大きさの目安（過去のブロックの池の中身からの計算。試しの実行はしていない）：28250000〜28378700（約 15 日）は 4 つの売り場で 1 回ずつ合計 約 390〜420 万 PLS（約 20 ドル）の差が開いたままだった。12-23 以降に 2 者が取り、残りが上の 0.6 ドル。
うまくいっている印：candidates に sim_ok が出て、profit_pls が expect_pls の 9 割以上。nearest に q⩜（0xd11f6892）以外の売り場が 3,000 PLS を超えて出る。
だめな印：sim_revert_protocol が続く（発行の口か売り場が変わった）。banned が毎回増える（売れないコインの池ばかり選んでいる）。race_cum が lost_race だけ。
待っている出来事：(1) 池の値段が定価より上がる。最後に大きく取られたのはブロック 28378825（q⩜ 900 枚）と 28390072〜（0x455a4938 などの売り場、11 取引）。(2) QING の依頼には、送る番地が利用者トークンを 1 回だけ作っておくこと（OWN_LAU。ガス 約 1,120 万 ＝ 約 6,000〜10,000 PLS）と PLS のガス代が要る（どちらもオーナーだけ）。
一度きり：いいえ（取られても、値段が動けばまた開く）。ただし続けて出る回数は未測定。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_mint_qing_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"
AFF = "0x24f0154c1dce548adf15da2098fdd8b8a3b8151d"
FACTORY = "0xba6ccd38992839aee20d5bf9125b1d94190b091c"          # 利用者トークンの工場。New(string,string)
REACTOR = "0x4757438723055f14a1af5c9651c2e37730f41a9e"          # 0xcb4157bd の 5 番目の引数のトークンに 1 枚発行させる口
MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
USD_PAIR = "0xe56043671df55de5cdf8459710433c10324de0ae"         # PulseX v1 の WPLS／橋の DAI（0xefd766cc…。18 桁どうし）
FLASH_PAIRS = ("0xe56043671df55de5cdf8459710433c10324de0ae", "0x6753560538eca67617a9ce605178f788be7e524e", "0x149b2c629e652f2e89e11cd57e5d4d77ee166f9f")
ZERO = "0x" + "0" * 40
# 送る番地が持つ利用者トークン（1 回だけ工場で作り、名前を付けたもの）。空の間、QING の依頼は出さない：
# 取引の中で作ると、おまけのコイン 4 種が送り主に配られ（12-25 の callTracer）、送る係の「換金できないコインが増える取引は送らない」守りで必ず断られるため。試算は取引の中で作る形で流す
OWN_LAU = ""
# 12-25 paper-judge：発行の口（0x0764c80c・0xcb4157bd）を、作った側が「だれでも何度でも」使わせるつもりの口だと確かめるまで、発行を含む依頼は出さない（試算は続ける。在庫を定価で買うだけの依頼は今までどおり）
MINT_OK = False
DRY_ADDR, DRY_OWNER = "0x00000000000000000000000000000000000fb3f5", "0x00000000000000000000000000000000000fb0e4"   # 仮の契約と仮の owner（RUNTIME の owner と同じ。鍵は無い）
E18 = 10 ** 18
MAX_MINT = {"join": 300, "react": 150, "stock": 0}             # 1 取引で発行させる回数（取引の大きさの上限 128 KB に収まる数）
MINT_GAS = {"join": 45_000, "react": 175_000, "stock": 0}      # 見込みに使う 1 枚のガス。最後は eth_estimateGas で数え直す
FIX_GAS = {"join": 11_600_000, "react": 700_000, "stock": 700_000}
GAS_CAP = 40_000_000
MIN_LOOK_PLS = 3_000                                           # 見込みの純益がこれ以上のものだけ試算する（約 0.015 ドル）
MAX_SIMS, BAN_SEC, RATE_TTL = 6, 21_600, 1_800
ASK_GAP, ASK_MAX = 300, 3
STEP = "(address,address,address,uint256,bytes)[]"
READ_CHUNK = 400        # 1 回にまとめる読みの数。12-25 21:46 に 900 → 400：池の答えは 1 つ 224 バイトで、900 個だと 201,664 バイトになり、返事を 100,000 バイトまでにしているノードに断られた（12 回中 5 回）
SESSION = requests.Session()


def sel(sig):
    return keccak.new(digest_bits=256, data=sig.encode()).digest()[:4]


S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
S_SWAP, S_RES, S_T0 = sel("swap(uint256,uint256,address,bytes)"), sel("getReserves()"), sel("token0()")
S_XFER, S_APPROVE, S_BAL = sel("transfer(address,uint256)"), sel("approve(address,uint256)"), sel("balanceOf(address)")
S_RATE, S_BUY, S_SUPPLY, S_MAX = sel("GetMarketRate(address)"), sel("Purchase(address,uint256)"), sel("totalSupply()"), sel("maxSupply()")
S_NEW, S_NAME, S_JOIN, S_REACT = sel("New(string,string)"), sel("Username(string)"), bytes.fromhex("0764c80c"), bytes.fromhex("cb4157bd")
S_AGG = sel("tryAggregate(bool,(address,bytes)[])")
E_STEP, E_NOPROFIT = sel("StepFailed(uint256,bytes)"), sel("NoProfit(uint256,uint256)")


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "exceed" in m or "limit" in m or "too many" in m:
        return "rpc_range"
    return "rpc_lag" if "not found" in m or "lag" in m else "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multicall(calls):
    """[(to, data)] → [バイト列 か None]"""
    out = []
    for i in range(0, len(calls), READ_CHUNK):
        part = [(t, d) for t, d in calls[i:i + READ_CHUNK]]
        r = rpc("eth_call", [{"to": MULTICALL, "data": "0x" + (S_AGG + encode(["bool", "(address,bytes)[]"], [False, part])).hex(), "gas": hex(GAS_CAP)}, "latest"])
        got = decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]
        if len(got) != len(part):
            raise RuntimeError("multicall の答えの数が違う")
        out += [b if ok and len(b) >= 32 else None for ok, b in got]
    return out


def num(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big") if b else 0


def addr(a):
    return bytes(12) + bytes.fromhex(a[2:])


def executor():
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 計算 ----------

def go(a, x, y):
    """v2 の池（手数料 0.29%）に a を入れた受け取り"""
    return a * 9_971 * y // (x * 10_000 + a * 9_971) if x and y else 0


def back(o, x, y):
    """o を受け取るのに入れる量。足りなければ None"""
    return o * x * 10_000 // ((y - o) * 9_971) + 1 if 0 < o < y and x else None


def routes(pools, by, t, ban, buying):
    """t を WPLS に替える（buying なら WPLS で t を買う）道 ＝ 池 1 つか 2 つの並び [(池, 入れる通貨, 出る通貨)]"""
    out = []
    for p in by.get(t, ()):
        if p in ban or p not in pools:
            continue
        u = pools[p][1] if pools[p][0] == t else pools[p][0]
        if u == WPLS:
            out.append(((p, t, WPLS),))
            continue
        for q in by.get(u, ()):
            if q != p and q not in ban and q in pools and WPLS in pools[q][:2]:
                out.append(((p, t, u), (q, u, WPLS)))
    return [tuple((p, b, a) for p, a, b in reversed(r)) for r in out] if buying else out


def side(pools, p, tin):
    a, _b, x, y = pools[p]
    return (x, y) if a == tin else (y, x)


def apply(pools, p, tin, ain, aout):
    a, b, x, y = pools[p]
    pools[p] = (a, b, x + ain, y - aout) if a == tin else (a, b, x - aout, y + ain)


def quote_sell(pools, r, amt):
    for p, a, _b in r:
        amt = go(amt, *side(pools, p, a))
    return amt


def quote_buy(pools, r, out):
    for p, a, _b in reversed(r):
        out = back(out, *side(pools, p, a)) if out else None
    return out


def move(pools, r, amt):
    for p, a, _b in r:
        o = go(amt, *side(pools, p, a))
        apply(pools, p, a, amt, o)
        amt = o


def plan(pools0, by, door, ban, gas_price):
    """1 枚ずつ増やす代わりに、刻み（1・8・32 枚）ごとに「いちばん安い買い」と「いちばん高い売り」を足していく。いちばん残る案を返す。
    door ＝ {t, kind, stock, room, rates: {払う通貨: 定価}}"""
    t, kind = door["t"], door["kind"]
    most = door["stock"] // E18 + min(door["room"], MAX_MINT[kind])
    sells = routes(pools0, by, t, ban, False)
    buys = [(q, r, x) for q, r in door["rates"].items() for x in routes(pools0, by, q, ban, True)]
    best = None
    if most < 1 or not sells or not buys:
        return None
    for dn in (1, 8, 32):
        pools, n, cost, got, sl, bl = dict(pools0), 0, 0, 0, {}, {}
        while n + dn <= most and n < 60 * dn:
            amt = dn * E18
            s = max(sells, key=lambda r: quote_sell(pools, r, amt))
            sv = quote_sell(pools, s, amt)
            cand = [(quote_buy(pools, r, amt * rate // E18), q, r, amt * rate // E18) for q, rate, r in buys]
            cand = [c for c in cand if c[0]]
            if not cand:
                break
            c, q, r, need = min(cand, key=lambda z: z[0])
            mint = max(0, (n + dn) - door["stock"] // E18) - max(0, n - door["stock"] // E18)
            if sv - c - mint * MINT_GAS[kind] * gas_price <= 0:
                break
            move(pools, r, c)
            move(pools, s, amt)
            n, cost, got = n + dn, cost + c, got + sv
            sl[s] = sl.get(s, 0) + amt
            bl[(q, r)] = bl.get((q, r), 0) + need
        if not n:
            continue
        mints = max(0, n - door["stock"] // E18)
        fix = FIX_GAS[kind] if mints or kind != "join" else FIX_GAS["stock"]
        net = got - cost - (fix + mints * MINT_GAS[kind]) * gas_price
        if best is None or net > best["net"]:
            best = {"t": t, "kind": kind, "n": n, "mints": mints, "net": net, "gross": got - cost, "sells": sl, "buys": bl}
    return best


# ---------- 取引を作る ----------

def swap_steps(pools, r, amt, me):
    """池に直接送って替える。→ [(手順, 池)]、出る量。pools はその順に動かす"""
    out = []
    p0, a0, _ = r[0]
    out.append(((a0, ZERO, ZERO, 0, S_XFER + encode(["address", "uint256"], [p0, amt])), p0))
    for i, (p, a, _b) in enumerate(r):
        o = go(amt, *side(pools, p, a))
        to = r[i + 1][0] if i + 1 < len(r) else me
        z = pools[p][0] == a
        out.append(((p, ZERO, ZERO, 0, S_SWAP + encode(["uint256", "uint256", "address", "bytes"], [0 if z else o, o if z else 0, to, b""])), p))
        apply(pools, p, a, amt, o)
        amt = o
    return out, amt


def buy_steps(pools, r, need, me):
    """ちょうど need 枚を買う手順（端数を残さない：残ると送る係の閉じ込めの確認で断られる）。→ [(手順, 池)]、払う WPLS"""
    amts = [need]
    for p, a, _b in reversed(r):
        x = back(amts[0], *side(pools, p, a))
        if not x:
            return None, 0
        amts.insert(0, x)
    out = [((WPLS, ZERO, ZERO, 0, S_XFER + encode(["address", "uint256"], [r[0][0], amts[0]])), r[0][0])]
    for i, (p, a, _b) in enumerate(r):
        z, o = pools[p][0] == a, amts[i + 1]
        out.append(((p, ZERO, ZERO, 0, S_SWAP + encode(["uint256", "uint256", "address", "bytes"], [0 if z else o, o if z else 0, r[i + 1][0] if i + 1 < len(r) else me, b""])), p))
        apply(pools, p, a, amts[i], o)
    return out, amts[0]


def build(pools0, b, me, lau, flash, min_profit):
    """本番と同じ calldata。→ (calldata, 中の手順ごとの池の名札)"""
    pools, inner, used = dict(pools0), [], {}
    if b["mints"] and b["kind"] == "join" and lau != OWN_LAU:
        inner.append(((FACTORY, ZERO, ZERO, 0, S_NEW + encode(["string", "string"], ["qd", "qd"])), "lau"))
        inner.append(((lau, ZERO, ZERO, 0, S_NAME + encode(["string"], ["qd"])), "lau"))       # 名前が無いと参加の口が断る
    if b["mints"]:
        d = S_JOIN + addr(lau) if b["kind"] == "join" else S_REACT + b"".join(x.to_bytes(32, "big") for x in (0, 0, 0, 0, int(b["t"], 16), 0, 0, 0, 12345))
        inner += [((b["t"] if b["kind"] == "join" else REACTOR, ZERO, ZERO, 0, d), "mint")] * b["mints"]
    borrow = 0
    for (q, r), need in b["buys"].items():
        st, cost = buy_steps(pools, r, need, me)
        if not st:
            return None, []
        inner += st
        borrow += cost
        used[q] = used.get(q, 0) + need
    for q, need in used.items():
        n = need * E18 // b["rates"][q]
        inner += [((q, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [b["t"], need])), "door"),
                  ((b["t"], ZERO, ZERO, 0, S_BUY + encode(["address", "uint256"], [q, n])), "door")]
    for r, amt in b["sells"].items():
        inner += swap_steps(pools, r, amt, me)[0]
    owed = borrow * 10_000 // 9_971 + 1
    inner.append(((WPLS, ZERO, ZERO, 0, S_XFER + encode(["address", "uint256"], [flash[0], owed])), "flash"))
    z = flash[1] == WPLS
    outer = [(flash[0], flash[0], ZERO, 0, S_SWAP + encode(["uint256", "uint256", "address", "bytes"], [borrow if z else 0, 0 if z else borrow, me, encode([STEP], [[s for s, _ in inner]])]))]
    sweep = list(dict.fromkeys([b["t"], *used]))
    return S_RUN + encode([STEP, "address", "uint256", "address[]"], [outer, WPLS, max(1, min_profit), sweep]), [n for _, n in inner]


def unwrap(data):
    path = []
    while data[:4] == E_STEP and len(path) < 6:
        i, data = decode(["uint256", "bytes"], data[4:])
        path.append(i)
    return path, data


def simulate(pools, b, lau, flash):
    """最低利益をわざと大きくして呼び、NoProfit に出る額を利益として読む。→ (利益 か None, 理由, 悪い池)"""
    data, tags = build(pools, b, DRY_ADDR, lau, flash, 2 ** 200)
    if data is None:
        return None, "sim_revert_route", None
    if len(data) > 125_000:
        return None, "tx_too_big", None
    try:
        rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex(), "gas": hex(GAS_CAP)}, "latest", {DRY_ADDR: {"code": RUNTIME}}])
        return None, "override_ignored", None
    except RpcError as e:
        raw = bytes.fromhex(e.data[2:]) if e.data else b""
        if raw[:4] == E_NOPROFIT:
            return num(raw[4:]), None, None
        if not raw:
            if "revert" in str(e).lower() or "gas" in str(e).lower():
                return None, "sim_revert_protocol", None
            raise
        path, _ = unwrap(raw)
        tag = tags[path[1]] if len(path) > 1 and path[1] < len(tags) else None
        if tag in ("lau", "mint", "door"):
            return None, "sim_revert_protocol", None
        return None, "sim_revert_swap", tag if tag != "flash" else None


def gas_of(pools, b, lau, flash):
    data, _ = build(pools, b, DRY_ADDR, lau, flash, 1)
    try:
        return int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}, "latest", {DRY_ADDR: {"code": RUNTIME}}]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return FIX_GAS[b["kind"]] + b["mints"] * MINT_GAS[b["kind"]] + 60_000 * (len(b["buys"]) + len(b["sells"])), "fallback"


def min_profit_floor(profit, cost):
    """本番の minProfit（WPLS）：試算の半分と、ガス代の 1.5 倍の大きい方。試算は超えない。"""
    return max(1, min(profit, max(profit // 2, cost * 3 // 2 + 1)))


def next_lau():
    """工場が次に作る利用者トークンの番地 ＝ New を試しに呼んだ答え（だれが呼んでも同じ。先に他人が作れば変わり、取引は取り消しになる）"""
    r = rpc("eth_call", [{"from": DRY_OWNER, "to": FACTORY, "data": "0x" + (S_NEW + encode(["string", "string"], ["qd", "qd"])).hex(), "gas": hex(GAS_CAP)}, "latest"])
    if len(r) != 66 or int(r, 16) >> 160:
        raise RuntimeError("New の答えが番地でない")
    return "0x" + r[-40:]


# ---------- 読む ----------

def load_doors(state, now):
    """定価・在庫・残りの枠。定価は 30 分ごと、在庫と枠は毎回。"""
    pays = [(t, q) for t, qs in QING.items() for q in qs] + [(t, AFF) for t in AFF_DOORS]
    if now - state.get("rate_t", 0) > RATE_TTL or "rates" not in state:
        got = multicall([(t, S_RATE + addr(q)) for t, q in pays])
        state["rates"] = {t + q: str(num(b)) for (t, q), b in zip(pays, got) if num(b)}
        state["rate_t"] = now
    names = list(dict.fromkeys(t for t, _ in pays))
    got = multicall([(t, d) for t in names for d in (S_BAL + addr(t), S_SUPPLY, S_MAX)])
    out = []
    for i, t in enumerate(names):
        stock, sup, mx = (num(x) for x in got[3 * i:3 * i + 3])
        room = max(0, mx - sup // E18 - 1)                      # maxSupply は枚数（18 桁なし）
        rates = {q: int(state["rates"][t + q]) for tt, q in pays if tt == t and t + q in state["rates"]}
        kind = "join" if t in QING else "react" if t in REACT_DOORS else "stock"
        if rates and (stock >= E18 or (kind != "stock" and room)):
            out.append({"t": t, "kind": kind, "stock": stock, "room": room if kind != "stock" else 0, "rates": rates})
    return out


def load_pools():
    names = list(POOLS)
    got = multicall([(p, S_RES) for p in names])
    out = {}
    for p, b in zip(names, got):
        if b and num(b) and num(b, 1):
            out[p] = (*POOLS[p], num(b), num(b, 1))
    return out


def index(pools):
    by = {}
    for p, v in pools.items():
        for t in v[:2]:
            by.setdefault(t, []).append(p)
    return by


def watch_mints(state, res, head):
    """まねた相手の形（QING の発行の印）を数える。だれかが取った回に、先に試算でプラスを出していたか。"""
    lo = max(state.get("fwd", head - 5), head - 400) + 1
    if lo > head - 1:
        return
    names, logs = list(QING) + list(REACT_DOORS), []
    for i in range(0, len(names), 10):                          # 番地は 1 回 10 個までのノードがある
        logs += rpc("eth_getLogs", [{"address": names[i:i + 10], "topics": [T_XFER, "0x" + "0" * 64], "fromBlock": hex(lo), "toBlock": hex(head - 1)}])
    state["fwd"] = head - 1
    cum, eps, txs = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0}), state.setdefault("episodes", {}), {}
    for lg in logs:
        k = (lg["transactionHash"], lg["address"].lower())
        txs[k] = [int(lg["blockNumber"], 16), txs.get(k, [0, 0])[1] + 1]
    for (tx, t), (b, n) in txs.items():
        if n < 3:                # 1〜2 枚は普段の利用者
            continue
        ep = eps.pop(t, None)
        kind = "won_race" if ep and ep["block"] < b else "lost_race" if t in state.get("seen", []) else "unknown"
        cum[kind] += 1
        if kind == "lost_race":
            fail(res, "race_lost")
        state["takes"] = (state.get("takes") or [])[-9:] + [{"tx": tx, "block": b, "t": t, "n": n, "race": kind}]


T_XFER = "0x" + keccak.new(digest_bits=256, data=b"Transfer(address,address,uint256)").hexdigest()


def _step(state, res):
    now, head = time.time(), int(rpc("eth_blockNumber", []), 16)
    gas_price = int(rpc("eth_gasPrice", []), 16)
    ban = state.setdefault("ban", {})
    for p in [p for p, t in ban.items() if now - t > BAN_SEC]:
        ban.pop(p)
    try:
        watch_mints(state, res, head)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "logs:" + str(e)[:120])
    doors, pools = load_doors(state, now), load_pools()
    by = index(pools)
    a, _b, x, y = pools[USD_PAIR]
    usd = (y / x if a == WPLS else x / y)
    usd = usd if 1e-8 < usd < 1 else 0.0
    flash = next(((p, pools[p][0]) for p in FLASH_PAIRS if p in pools), None)
    if not usd or not flash:
        return fail(res, "price_unreliable", "WPLS の値段か、先に受け取る池が読めない")
    look, sims, lau, rows, seen = [], 0, None, [], []
    fban = set(ban) | set(FLASH_PAIRS)                          # 先に受け取る池は道に使わない（動いている間は入れない）
    for d in doors:
        b = plan(pools, by, d, fban, gas_price)
        if b:
            look.append((b["net"], d, b))
    look.sort(key=lambda z: -z[0])
    eps = state.setdefault("episodes", {})
    for _net, d, b in look:
        if b["net"] < MIN_LOOK_PLS * E18 or sims >= MAX_SIMS:
            break
        kind = best = None
        while sims < MAX_SIMS and b and b["net"] >= MIN_LOOK_PLS * E18:
            sims += 1
            b["rates"] = d["rates"]
            if b["kind"] == "join" and b["mints"] and lau is None:
                lau = next_lau()
            profit, kind, bad = simulate(pools, b, lau, flash)
            if profit is not None:
                best = (profit, b)
                break
            if not bad:
                break
            ban[bad] = now       # 売れない・手数料つきのコインの池。6 時間使わず、別の道で組み直す
            fban.add(bad)
            b = plan(pools, by, d, fban, gas_price)
        if best is None:
            if kind:
                res["opportunities"] += 1
                fail(res, kind)
                rows.append({"t": d["t"], "kind": d["kind"], "result": kind})
            continue
        profit, b = best
        res["opportunities"] += 1
        gas, src = gas_of(pools, b, lau, flash)
        cost = gas * gas_price
        net = (profit - cost) * usd / E18
        rows.append({"t": b["t"], "kind": b["kind"], "n": b["n"], "mints": b["mints"], "profit_pls": round(profit / E18), "expect_pls": round(b["gross"] / E18), "gas": gas, "gas_src": src,
                     "gas_pls": round(cost / E18), "net_usd": round(net, 4), "result": "sim_ok" if net > 0 else "sim_negative", "block": head})
        if net <= 0:
            fail(res, "sim_negative")
            continue
        seen.append(b["t"])
        if b["t"] not in eps:    # 同じ売り場の差は、閉じるまで 1 回だけ数える
            eps[b["t"]] = {"block": head, "net_usd": round(net, 4)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if b["kind"] == "join" and b["mints"] and not OWN_LAU:
            res["needs_lau"] = 1
            continue
        if b["mints"] and not MINT_OK:
            res["mint_unconfirmed"] = 1
            continue
        me, asked = executor(), state.setdefault("asked", {})
        if me is None:
            res["no_executor"] = 1
            continue
        t0, n = asked.get(b["t"], (0, 0))
        if n < ASK_MAX and now - t0 >= ASK_GAP:
            asked[b["t"]] = [int(now), n + 1]
            data, _ = build(pools, b, me, OWN_LAU or lau, flash, min_profit_floor(profit, cost))
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{b['t'][:10]} を {b['n']} 枚 純益 {net:.4f} ドル", "data": "0x" + data.hex()})
    for t in [t for t in eps if t not in seen and head - eps[t]["block"] > 200]:
        eps.pop(t)
        (state.get("asked") or {}).pop(t, None)
    state["seen"] = seen
    if not rows:
        fail(res, "no_opportunity")
    res.update(head=head, pls_usd=usd, gas_price_gwei=round(gas_price / 1e9), doors=len(doors), pools=len(pools), banned=len(ban), sims=sims, candidates=rows,
               nearest=[{"t": b["t"], "kind": b["kind"], "n": b["n"], "net_pls": round(net / E18)} for net, _d, b in look[:5]],
               sim_positive_now=len(seen), race_cum=state.get("race_cum"), last_takes=(state.get("takes") or [])[-3:],
               sim_kind="本番と同じ手順の eth_call（共有の実行契約を state override で置く）")


def step(state: dict) -> dict:
    t = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "candidates": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        net = isinstance(e, (RpcError, requests.RequestException))
        fail(res, rpc_kind(e) if net else "internal", (type(e).__name__ + ": " + str(e))[:160])
        res["errors"] += 0 if net else 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    res["sec"] = round(time.time() - t, 2)
    return res


# 定価で買える QING（参加の口が今だれでも通る 4 つ）と、払える通貨。12-25 に読んだ
QING = {
 "0xb0ba7d36b7f0505879179ece7401f24eb653c6e1": [
  "0x583d1c1427308f7f96bfd3e0d7a3f9674d8bf8ec"
 ],
 "0x553c41d0ef132c4e3ad993b6d74d871e2238cbb4": [
  "0xfb39ac1135b91109e56a69448ed2cbef59348974"
 ],
 "0xd127839b83cbf537c29b7d268c135f745a0da2e8": [
  "0x81a6923ca480fada78cb15254c8d8cc382d2fbc0"
 ],
 "0xd11f6892e2d7df8422fba01680ec8c7cd7d28457": [
  "0x24f0154c1dce548adf15da2098fdd8b8a3b8151d",
  "0xd3a7a95012edd46ea115c693b74c5e524b3dda75",
  "0x142c18fa7617393b7d33aaa1aa7a58d323112326",
  "0x16e7481d1dd3a71a1eede9e6c0cfae10883dce23",
  "0x29a924d9b0233026b9844f2afeb202f1791d7593",
  "0x4757438723055f14a1af5c9651c2e37730f41a9e",
  "0x603bb905524e0293a3dd3317eb38a1e0ae6d3f02",
  "0xa45d0dca56acf3fbef7a40527570c753565bfece",
  "0xb6be11f0a788014c1f68c92f8d6ccc1abf78f2ab"
 ]
}
# 0x47574387 の口で在庫を発行できる売り場（AFFECTION 1 枚 ＝ 1 枚）
REACT_DOORS = """
0x50fb48ae6662bc020b6d72097f196c2b27d28a4f 0x8eccff15ab3a39a5467930a9198ddc1d12d6d6ee 0x7ccdae34aaf5481510c5b41181b69b05f3dffe6d 0xa9c23bf2e510662418c93ecdc67430178b8804cd
0x47e67bf14e9cb732429609647f98f122087b1100 0x2060040d1084b1770362004355153594e4461f87 0x86979053e08d56ab61884911eca4749f620203d3 0xb8f7d2922e2afb74fe8f8cbb9502cd180cd7a21f
0x455a493803f264ce9d4717414f9253a24cdaa21d 0x8bddc6178d43ed7b246a426b9a704e5ee8da11c2 0x3538144155aece2cc64269db3f9ee8f7cbc313ba 0x2674633df0f3061f16033e5f2503c7d53cc04be0
0xce85049aa8acf2dcd1b6cdb298709e4fc48d1cc9 0x753a219c3c8a3d9baa7bd6342f9efd05d2e9feea 0x2d30e08ef558a2e800c0930cb1d21603c31b1580
""".split()
# AFFECTION 1 枚 ＝ 1 枚の売り場のうち、10 万 PLS 以上の池があるもの（在庫が置かれた時だけ買える）
AFF_DOORS = """
0x022ee96e0db63e2cdb090518bc1492abe41d1b74 0x02799f41252f9884018a9e1d2ad1cfd1ffe7932b 0x05f80b2fc11af26cf2f5d82c7f35bf5bdda512b0 0x08ac58574bb34a7a0d528c0dc0a41a3838d2ccd9
0x09e78242abb2af5a65c7a5470973de0650602eac 0x0a023b12e26240afea07e7b244256cb9efd36197 0x0b5bf3c14357c8c1f0dc9a2ee50eaf8c78f0c831 0x0b769844ee112588e38d0b64fb1053541b9d9a32
0x0cb03c4324722db10b9e6280ccd4111b48d04620 0x0d5628974146f73e31f5a96ac414d0389bc48a73 0x0e392e15ae4e2ff4791fc6d82584cf35a02eba57 0x0eaf0530c63e36647f0a8ce403e0a4e76ee21467
0x0f5a352fd4ca4850c2099c15b3600ff085b66197 0x11a1a908a04f9ec29ee7770512c4ea8b062e2377 0x128718658894682214596e8e505cd438f02dd3f1 0x13c7e24f133e07cf895f7230dffe564eb4402e4e
0x142c18fa7617393b7d33aaa1aa7a58d323112326 0x1574c84ec7fa78fc6c749e1d242dbde163675e72 0x1636efe24d235b003974a7d076c3cad1179c14ed 0x16bfa776a6270b148abdf4b1c3afd3ee55f995ad
0x16e7481d1dd3a71a1eede9e6c0cfae10883dce23 0x17e38655d82e70d10363b433225b415dd618a1ee 0x194eb58d0f3a3964e5d3a92d3a5b237dffb1063c 0x1f45433da3d6388602598438532d269dcc18c74f
0x20a07cb8308833bc2962fc300a6f0dcb04d33d4b 0x238c5daf0e1230191d4d4044273286901b8cd31f 0x24b5e500915aeafa0d2aabd82484cbac41dc976d 0x24e62c39e34d7fe2b7df1162e1344eb6eb3b3e15
0x2568f72284dd8fc9357f999f3b6d868914f0e192 0x26c94ba5f64f8304b632761e0a2bf03e3e34a20a 0x27a28ffb75cf6e92f54c10b2684f4a2d9767c38b 0x27bc21ff3dabb58cb84438ab6211766fa4ed3b4c
0x27fb661c45b7275b4698c7fbdf9f1b8060088007 0x282260f0e64f1161a3d38e04ea43c599004e6f48 0x29a924d9b0233026b9844f2afeb202f1791d7593 0x2addd0a565806e0131d988e921106925bbbddb71
0x2b379fce7d2599cfb87cd47d6c8590487ee23f01 0x2e52a9304e98867615395d14aa2a09ad918453b5 0x2e52e4d7e42c9c303fbd5a4c74f9fc7475838515 0x30aba73f51d5086b8d1fe28a93e51f307d33d6d7
0x310f8cc8efca5e1bb13aef2098fb1ffc1870b595 0x318316dd960778ee2a0035ab6f91fe598baf4eca 0x32a35c0b6a711eb3d42f762f19b912a359948b78 0x32d90e7f2ae66e2490e1f09c758f5be8f83c8421
0x33d7dbf8a38556f8dbfb5dcaac3e4f8e85d01bd6 0x3475f4cc8c830c74ba11fdeddf1820386380b575 0x354a131ccc25084196ae8eeed7751d2ded4ddc4c 0x371917dc27433b798586de8379f1bc143cde74da
0x395786d7bce181943b64c8a54e7aa1da6248a1c2 0x3b0c551fc41adb303a06b968922d69bcc9228987 0x3c2c890e5f627764cd16dca4f2cf62e58905b6ce 0x3cae44f090726accea2e5d5b46e1a3a8b2733c01
0x3d23084ca3f40465553797b5138cfc456e61fb5d 0x3dc54d46e030c42979f33c9992348a990acb6067 0x3f0cf0243ab873fdd707d4590c80ef8122d00920 0x3f17e7beb515bd35f18445b576f0d099ae547d0c
0x3f183dd40bb276b42e27e6adfa5584f6bf135c00 0x40daa09334d4e7788830b2d53c8ccbcda60b2364 0x41ce2fda73e27545001ede979cf40383149aef30 0x42b99ce10a94efc6018092ad0a346c606be450c1
0x42ef01067ffd6213aab9ea48b3c0308482723e12 0x43136735603d4060f226c279613a4dd97146937c 0x46eff99491624bea3fcffbc3991cc45a805bfe3f 0x472e150e70a660eaf648be4f3fc146a069f4bfa0
0x472e5fea4805ad9147937dd1478dc5e1d277e3e3 0x4757438723055f14a1af5c9651c2e37730f41a9e 0x4789fcee56327916c0d36699a75ef7e5b8ae0c76 0x47e67bf14e9cb732429609647f98f122087b1100
0x47f60533d9261f140aafed3d6064b9e5f10f6608 0x48654032d795f0e4d22068f6b18f0c9f1e1c5e27 0x49e6eca39628dce974283c466dc3baa8df643961 0x4b5357bfb0ad2a5fdb07a0161fe2a367b7b7ea89
0x4b80c0d468e1dda6fb02fd6eaf7ff5ea09c987dd 0x4d42950a111b195a9f069ffc05248f7c9613c1d9 0x4d9ce396be95dbc5f71808c38107eb7422fd9a03 0x4da41800584a9e20d7c554a2364cd741d740a619
0x4df51741f2926525a21bf63e4769ba70633d2792 0x4f3f4d419aa309e7c5c055eb99412b08c4c5fcf7 0x529e3e15da19c7c828f9cce13c53f7031a30ec7c 0x5391d14969ca25f657318d361df429698a77d26b
0x53b53155c20fb053dfb92b2ef1840f8139a149c3 0x557a0ec02b61fdbe5815177b72ebe04be2776453 0x56eb3a26efa493ea239b02bc9bed578d63ff364e 0x580b9eedb2e250bc7c2475821a3d9f001820af05
0x584b92a113b8740d845527e66fa033209e1ae0c6 0x5c05c1fb7fac4988dcec77291d8abb80288d85b8 0x5c712a3487ac8a46324a38b45587a72c62832da7 0x5cc318d0c01fed5942b5ed2f53db07727d36e261
0x5d1f33d911cf9928cc5154cfb6d3d89d3f910f03 0x5eca6e2aa989a0107d046846db63bb2cee38722e 0x5fab31de3dfec50359076819b67da8cdfbc8b874 0x5ff362ea2e5ff055663ea377d0cde2a4140eab6b
0x603bb905524e0293a3dd3317eb38a1e0ae6d3f02 0x6337de87de564dd9a79789afa43afad52702d00a 0x66a08aa12da955eb63d7ac121a88b2b210a07b03 0x66ebb73eb215dd71afa371243636d01fddc03cd9
0x6759466154cc21524a5f9ef72617556646bf665c 0x6784c1f63944f66749d7151c5e7acb5591a5f64e 0x6be06663a3e4bb73f1433fe05d35bba997cc5422 0x6c559390829453118f6b62dfcb4782b2c9e09440
0x6db334e06ce501df6f5f2c4f94bf74cfccc65c89 0x7256ada18089e841b6e5027e936214acf9879518 0x72caf2a263dd382cc5353d3ee27e587de81f443f 0x75a74c34bc8d5011365e4196ebfc0030c1109ea3
0x77b6f267f7cf600d469b568aa08ac0b7bb1f637e 0x78292ee7226c47c0aa4118260f1dd2a50443488b 0x78cca77adf329fdcef6d8607be13a6545e440e9e 0x7932f28055e70705ffe6ee56971c04fbfcfdc635
0x79a247b31797cf7cdc48e6615b9b197e7051465e 0x7ae73c498a308247be73688c09c96b3fd06ddb84 0x7b2756db6d2d51e5a80e9eca6f0feda06af9acb5 0x7c70d238193a0581d1d6b923fbd4887632465ab5
0x7ca64bf8c454d262cde31610a5f2afee6837fabc 0x7ccdae34aaf5481510c5b41181b69b05f3dffe6d 0x7e91d862a346659daeed93726e733c8c1347a225 0x7ea5b68380fe8666c20ff8c1012c06d0bfeb3e68
0x7f4a4dd4a6f233d2d82be38b2f9fc0fef46f25fa 0x81b9a3c1c1dfe2f32b676ed57c5d98f353f7f387 0x81f7b1ce252736344ca96f7f8141b2d631bad27c 0x82cfbcacdf76bd0be899f12c82b95111c1a00c16
0x84608e5d8900cc646fee8715e90f3b6401e515ce 0x859b63a21aa2218ddfe77a774e57d4754aceff0c 0x86d25439938b72f2e48704ee9dca93bd378f2fad 0x86ed74c851e5cd43328b69d51b3490365b674801
0x8704d7740735f6dea0103366fe297ba3f9fcacc4 0x874dc8790af04afbac82b0156b66fdf2a54dc267 0x88536a37d2d1b7b858b64df56229354dc1643978 0x891597695c3056d5067532235d61d71ffe1b7f8b
0x8b40ed0e2b996142f870768f634344c9190f60b8 0x8e79096b06676f96ea1bcc18142ce95ec8ffb33e 0x8ea910a4f1565b98b3f486583ba2aadec8b47b60 0x8eb71a89472dcd278947ed488e12b2716ae2cef5
0x8ff1b6dd59136aaf74d4facf2ac7248a91a14bce 0x9046f60077d0405fc2bfe00f11258ae935a79629 0x926baaaa9908008b87d4cb67d41604ed92fc8c95 0x93198bbb9dfa3d9606d3a16875f2b0571a7437d4
0x93f583905586b140309f842eb25c6fb3a64210e6 0x965b0d74591bf30327075a247c47dbf487dcff08 0x96955a39fedc3e0b650928e1ae7f90dc15efe5b3 0x96d25b47a0839273bdc163de9320381d7e80b4fe
0x97ef6f4be7ff926fb07a9a4a90eb198ace1f8586 0x99e2f6728aa8b1955ce0729be0fafc90012d4279 0x9a036bd922632a7762f2a5ed310fece5b7679045 0x9c38639c3879d6ec2c0dc31456b8b435eab59177
0x9c3d091740ccb2e0132bf73ee3eca5d4bc2364f4 0x9daf8da1eb9cf47aa1fd54859e12d94e066dca0e 0x9ee5e32c410664525111c063884834b4a42f2104 0xa1b1171222dc344258319225ab3769bbc31763b5
0xa1ca19c2cc145bed4a6eeb8f4829217bd6e12442 0xa2f8896832f4e3060b730a441594416b72bc530d 0xa32bebf6ea5590537575df26c507143a84ed43d1 0xa388f455cf20684f733ed7f402fa73943546ee97
0xa3d1aee45f442533dc6b7c468b924bc1dba0ef3f 0xa45d0dca56acf3fbef7a40527570c753565bfece 0xa4909a3190d4df03f679c9320f6851ef51f606fe 0xa49dbf7f8621244fb932261a5b3347a803991b8d
0xa4a75358a21ee31a9bc19eb8fe65c31daf82ca3d 0xa4f399c3179dd2d5c5b343d0ed444b6765bc999b 0xa552e67a5789977db2e7e5e277a925668bc4f22b 0xa58488fab7a9c1202015e57ef03514e85b720b66
0xa6da212f22d3df776e70aa7505ed7f2cf11a62f1 0xa7bf217284a1f58e46d8ad8cbd16281085339e3f 0xa9c23bf2e510662418c93ecdc67430178b8804cd 0xa9e27be9f711bf788c19a8cddfa2537dc4697daf
0xaa6e37b11c3254a693d6758799b0c18f9d13da38 0xab0e619a79420bfbf44ec1b970044368269635e1 0xabb529e2d4cf332f5172200f6e1e2763eee17699 0xabe495ac1927c421a0c7f8d3fa284c2e72529de8
0xadad93d7c0022257102a90d706793173f4df10ab 0xae652493279a8d08a128216d0438cd9759bf0e85 0xaf81b9c7e533db35c6e0c8be4551ca69d7e7df4e 0xb0b40a32c2291c3ce18f11b1e2ce073b075d0415
0xb282f3bfd5f57166fd4c31c6b08b3332a9f5cd57 0xb31cab28350c509285b1da89322095b391f0c136 0xb45bb1067f58a19f9af2848b43b1edb15b7eea8f 0xb5162bd492e6f76193da0647e49c10ea74c320c8
0xb5dd6e135742fe10e040feec967c8c6d588d5232 0xb60ed8471db944a45854f849d6b94f4d859b310a 0xb6be11f0a788014c1f68c92f8d6ccc1abf78f2ab 0xb8a8ffb2686571e769c378de48c91c6f9fa63c87
0xb9063e32b7930e085ce29155077322e671321e7d 0xb9ecf827bf24f2c633deb125998480be2491b478 0xba1207c2f5a3cf54c4fe0f0ebc0bd822a233f757 0xba1ae34221c8e666a9b57ddca3dfc69f54145091
0xba47ad05b3553376e5694e22433368fe66bef254 0xbb071c199b90a250c1276b4b4db74ce1c18261bd 0xbb87fc6ba3d62b86f1ad1fae8e9c410792ef1457 0xbe607b5e4d711d9d3a92594e6f6e247bb2d9e471
0xbea5ab05d0e83625b420b54c0add5f5697206320 0xc1d6f76220c053ada830662ed90b7bbb863ba445 0xc48b0a4e79ef302c8eb5be71f562d08fb8e6a3d8 0xc52d52f5089ea92ce6bd848c77ac623aa14131a0
0xc59411822997cc4d4a1b6dea498a187156164dac 0xc64ec2c5349539ba37d965ec1ed50b7b8634aa2f 0xc73194429a5e6521e4687a2971249ee15b326b59 0xc7a5e9de991e3099f3cad0c4377721306d2e03ed
0xc811168b0f5e3e4406908a0865c7425db173a0d2 0xc8d899046f61ac2a2685e008677fd51dae88b9e9 0xc9034c05f88f26104ce8577fd98d1a77a5343e89 0xc962e84e7870b2e001b85e31a2ee8dfa47307adc
0xca76c05dd8f0f175845b85d23b65420316876c50 0xcad522a251a385e6d5f6cd107ff0deceeec33baa 0xcb848ca44077443916c5d0f4c877e24ab77cce82 0xcbadd3c3957bd9d6c036863cb053feccf3d53338
0xcf435bf76bd28117469e9556beb94412c05235f0 0xcfc098bdee6c3b3d49dfd78adb728fdf4c096da0 0xd1ec0519cd26824e756f6a98df1ef6566730b064 0xd1f37b4d5108e5b9aecb275ee8efef35ccf86e3c
0xd2a00a61743f39fe74096653e564107cc80457ba 0xd2a11245ed15ba3a9cd39ff3522460047a1da700 0xd32c39fee49391c7952d1b30b15921b0d3b42e69 0xd3a7a95012edd46ea115c693b74c5e524b3dda75
0xd464db8427cbf69d33a581e28b6ab10f2034fe21 0xd5137f2c1162bce8ab6c6ebe58c17d1e969de1b3 0xd5939a0ba115fda29e8df83653dfb6dfbb39aa67 0xd7ee83c160763917561a6fbeb3c558482a063061
0xd96e8c91a856f6e0bff02dc266a22918f17aa0ea 0xd9b47e028123b6ad31a2cbb2e58d336be5649254 0xdace0f15aaae73a3c25b1445829729fd12aadd8e 0xdaf07de103b34b525533bee56649655b1d0cbe14
0xdbb1d8b4734725d136c9b09b162a5669521aacad 0xdc072dde0bd37a2448b82458e307466ba51d2269 0xdd4248c56900860cf4e1355b7adc58c3ea1021ee 0xdfe4ab966b348b885f1b7c72722889ebd273c16d
0xe250bf9729076b14a8399794b61c72d0f4aefcd8 0xe42cf435ca103601f5a07f60b3276aecba837c7c 0xe464cb5ce76d3e3d204922c849f1a39738770775 0xe4c6699d1e7bea6fc78cc40af514c1c3e7a189d8
0xe4d669bfd4914f28d5dc007338727efed7eb69a2 0xe5202d0d43ff3bd2131ac489849a605ce26ac969 0xe843765114992e18061498aed708537ce9d924fa 0xe933f32bc3250c18a69f77775652e5c473c77f23
0xe9de77fb0576353dd40a53ef6e174aac8fe23bb1 0xea6bec7c3eb7df06c5c9b0951fb236db2b342f81 0xee25ccd41671f3b67d660cf6532085586aec8457 0xee8530d894d001098fe95b874872856ff497ff6b
0xef274ae9fcf019a887eacdee10cdc57d39086c8a 0xf0248b9a40f815cdc068e5431c148c7f7850b9a4 0xf0d46b618abdaafcf649552138fa0ac8ecfbe0a4 0xf462a6fc4069d62d851b06d0c68cf5be7999c26e
0xf682b865dded67aff15276b621b1a4a433590dbb 0xf6c50ffe7efbdee63a92e52a4d5e9aff7fb4a4d7 0xf83977afca0907b5b06c82271bc6e1b8bea6726e 0xf9ec3e57f382e69f0af99c4edd5cff4452c2f535
0xfb39ac1135b91109e56a69448ed2cbef59348974 0xfc149c31e435492aee5a871a4dbbb3d4830d85e4 0xfc279fed28c6cbe977b61bc41ae0d7a4c4636309 0xfd36f83c76fd63395124285fab02653ac4b9b4c6
0xfd4105af0926c8c940c353c5e41ee50fb1b7b1b7
""".split()
# 池（PulseX v1・v2、売れる側に 10 万 PLS 以上。12-25 に全部の池 259,571 個から選んだ）。トークンの表と「池:token0:token1」
_TOKS = """
0x007957cb23c9044343b62a7fae2a4daa7265531e 0x00e339e18d6ca02907b36005c99544e41a426242 0x01369e5a37669185c8d98dd1ca5d668c60d96e13 0x0213236c0f5af163a9230823452fbd0ff4090334
0x022ee96e0db63e2cdb090518bc1492abe41d1b74 0x02799f41252f9884018a9e1d2ad1cfd1ffe7932b 0x02949282a0f9454797a6541d808bc0320e502aef 0x02dcdd04e3f455d838cd1249292c58f3b79e3c3c
0x0316eb71485b0ab14103307bf65a021042c6d380 0x037645963aece8c5beb947da5621362c9f7db5a6 0x041a80b38d3a5b4dbb30e56440ca8f0c8dfa6412 0x04963c27d83ce63fb7761b1829945cec704f7117
0x0503ec214705baf436fbca632ebd2b7771e354f4 0x05076bf151ac83680151111027cbfb08ca057a7a 0x056375aa60842d4a9c00ec4255b2db64b42a5284 0x056fd409e1d7a124bd7017459dfea2f387b6d5cd
0x05f80b2fc11af26cf2f5d82c7f35bf5bdda512b0 0x060900c06dddca1be22949974b0d20b448fce0e9 0x063e79cf6a555dac9033eaa3c61a8f02f1020759 0x069f475eff71a0c8268e0d094d47a560e866a587
0x06ffc4ca644bb08eabb44587f53ff0ea05df5b11 0x073dda14c250bd272122779fb1b116f10f414d24 0x075f7f657aead0e698edb4e0a47d1def869536b4 0x0767ed257beee2f4659e31ab80aee3fd2d5cd81b
0x079bb435478fbc3e934d719a8dde820daab0ee6c 0x07ffb053224a100b95e2dc3faa82bda9fc1b8899 0x08657ae1acdf579c02b4e9a38caed44b96fdef90 0x08ac58574bb34a7a0d528c0dc0a41a3838d2ccd9
0x090092dea833ec136a1203adb18c6e92d09ee5e2 0x0957c0d97974345d38f48530433c50576921c185 0x0972016095cdadfe763baeb0d221e9bc10f4761b 0x0990dead50d6a9e13a7cf44d00a6020ea725e7c8
0x09e78242abb2af5a65c7a5470973de0650602eac 0x0a023b12e26240afea07e7b244256cb9efd36197 0x0a0f70b227f782f2cead75554781af45a620a296 0x0a2321acee7977f1665f5f72fd49b1c60154ad69
0x0a76d81ccdbd5bee3d25f87a8dec1b572137c07c 0x0a9e3e257f0e2bbcd4abd184af729c60aa37be20 0x0b04a3af4c4d562694707fb93b7bca28c057dcb3 0x0b1307dc5d90a0b60be18d2634843343ebc098af
0x0b5bf3c14357c8c1f0dc9a2ee50eaf8c78f0c831 0x0b769844ee112588e38d0b64fb1053541b9d9a32 0x0b92741315ce565849b440354a010ed346cf2fb7 0x0bc1e003e2a3ce1428ec1c3b846e99ebc246baa7
0x0bc529c00c6401aef6d220be8c6ea1667f6ad93e 0x0bfecebfb8f770f04405463af78ec12326cda985 0x0c662a3df5d6fbf1902ab5fa2fe40a0ce377620f 0x0cb03c4324722db10b9e6280ccd4111b48d04620
0x0cb6f5a34ad42ec934882a05265a7d5f59b51a2f 0x0cd5c1141b56d9c2fc9ac1a1a2599bd95ea8e6a9 0x0d23370fcbb0f7e1dbbe782b8688c79a49907861 0x0d4b0c8c4c32def9c742014ff17bb21b30b3a762
0x0d4df81c334153d54a678ad0d25c617b69414e19 0x0d5628974146f73e31f5a96ac414d0389bc48a73 0x0d8ffa344581fa3e02e99ebb4724bfa427f9ffc3 0x0d964f1f97e72120550c448171e693f1bee3c9d2
0x0dbcd2b2fdb303a180c724e748d496610089ba2e 0x0e392e15ae4e2ff4791fc6d82584cf35a02eba57 0x0eaf0530c63e36647f0a8ce403e0a4e76ee21467 0x0eaf3e01426a2663b22d1f22c74d1b235d6556b8
0x0eb4ee7d5ff28cbf68565a174f7e5e186c36b4b3 0x0ecc1089cd0635de892d2937c5dae3d437af6b0c 0x0ed32d4fa3da5929f6d2cefd3e9904ffdbf59834 0x0f5a352fd4ca4850c2099c15b3600ff085b66197
0x0f8d5474b391b331a2acc8e4b4ef7dea729aa9fd 0x0febaf8bf81553b2bffa56f29134d0d176c07275 0x1003a2b5a9e4bb9ab465889b4ad7f9f097d9f6e9 0x109fbf388863f3f44a81c736054d79595c063306
0x10f82e0bc964df9aab1bbcc4dc605e2e84ab5f2e 0x111111111117dc0aa78b770fa6a738034120c302 0x11a1a908a04f9ec29ee7770512c4ea8b062e2377 0x120d7f68bb69a36ed65029645c980f4d17ef2cd4
0x1235fc9d69a215b898a38cdd0129eec13657b31f 0x1237f01db295736fd7a42fa1b70948a4db35d81d 0x128718658894682214596e8e505cd438f02dd3f1 0x12d164227a6c6b61de251aed640ea63169edeaaa
0x13c7e24f133e07cf895f7230dffe564eb4402e4e 0x140b0de93ebd0c005b547ad3eb5f66abc5e74567 0x142c18fa7617393b7d33aaa1aa7a58d323112326 0x1479f7d0a3a02fe45c2e0bdaff83789bd840495f
0x149b2c629e652f2e89e11cd57e5d4d77ee166f9f 0x14d1a739ad4ab95d643294577242215553c6566d 0x154f24fe8b0e4d41e5909c877278ee41f37c5def 0x1567750deb6d58cf101720e3a73f3f71cb0f1f7d
0x1574c84ec7fa78fc6c749e1d242dbde163675e72 0x15d38573d2feeb82e7ad5187ab8c1d52810b1f07 0x15d422abca925f3ad8a881223dfeb81dc865a2f2 0x15d4c048f83bd7e37d49ea4c83a07267ec4203da
0x1631844a50a2710a5f4306f6248cb70c3487fa6c 0x1636efe24d235b003974a7d076c3cad1179c14ed 0x1658b6e5d74cdc02a7e410cf877bed81029f5d01 0x1681e2bf93f47569ed1a7efc0a606147ed11207c
0x16a26f851e63015fbbf25b499d3f3ac137a7441d 0x16b79b5645b37607d95018e3f2e7a1ea58f37828 0x16bfa776a6270b148abdf4b1c3afd3ee55f995ad 0x16e7481d1dd3a71a1eede9e6c0cfae10883dce23
0x16ef59f9fdd1a36ccda287274152d41707fff207 0x17c36b342f6c93df7a872d625784ee0b402cd272 0x17e38655d82e70d10363b433225b415dd618a1ee 0x1814e48d3d6436b0f424f0dd0edbd4247355677d
0x194eb58d0f3a3964e5d3a92d3a5b237dffb1063c 0x1a2087d120ae21e2e3e5c47ce7bb485eac94c39d 0x1a4e22af07f52a1e68c908ff077fef183a50ebe3 0x1ac4691e8b308a7e01c1ed9611d198590bf3e18f
0x1af3c452ce32283d114b76813f22b385b9fea3e5 0x1b45b9148791d3a104184cd5dfe5ce57193a3ee9 0x1b537955db9fb0a7a89edec1c5c56a8d38261e58 0x1b71505d95ab3e7234ed2239b8ec7aa65b94ae7b
0x1b8f9e19360d1dc94295d984b7ca7ea9b810d9ee 0x1b98fcc59ef301f22f6af49f3aab9794f9d0ee74 0x1c3c50bd18e3f0c7c23666b8e8a843238a359386 0x1c86019cc2c591e7539b26d04351f4a97a7759f9
0x1ca9668a72da58c47bec5d15d989f8e65d90db97 0x1cf43d56cf32e754ffc894c2b0587d8bc9035952 0x1d0cedb75ad393ec21ed7b47eb53d53688ef4491 0x1d177cb9efeea49a8b97ab1c72785a3a37abc9ff
0x1d1ee30b5ce807b61abb138f805e9cc845487158 0x1d5857e8a6a2574523c4fd9a16bcec1ba434befb 0x1dc5ed611e1118d5f493282b7d3340a3a026204b 0x1df3da06c8047da659c8a5213ac2e7ded8dee7e3
0x1e0b2992079b620aa13a7c2e7c88d2e1e18e46e9 0x1e2b066d068eb087ccf85620b8306a283ea70816 0x1e598579a0ef591d8c4b6d848f77071842095b0b 0x1e81026d34f2202e63d8acf1a295de35d4124c69
0x1ee5c4ec1dafe9af57b1b38fa266b43a168ed29e 0x1efbabeb16d60e9e012c6bf7b999069efcdf7c9e 0x1efbb2820dd9ee10c9587783aea931d049c04125 0x1f0a2f560802a725d31d9f23b1b60b013abdedbd
0x1f1469a35c7e04a52d1379ee92e6e20ecc2e9d3e 0x1f2a1353189f15523319ff5cc396c88c9c6c1514 0x1f45433da3d6388602598438532d269dcc18c74f 0x1f6972a02b947f959466fb16ea822f969800d144
0x1f737f7994811fe994fe72957c374e5cd5d5418a 0x1f84b4e716b959e3ed1398fe967f3c4ec5ea4e3b 0x1f95536fc2303b66581b07e792525346a11b246f 0x1f9840a85d5af5bf1d1762f925bdaddc4201f984
0x1fb6d56038680cd1bd225ce544c7c8642b59b834 0x1ff493d1eca7041099f2cca0adcad5902e506162 0x203e366a1821570b2f84ff5ae8b3bdeb48dc4fa1 0x20a07cb8308833bc2962fc300a6f0dcb04d33d4b
0x20b46841a78946ba214ed509749c0abca5bc4427 0x20bc3b46b34cbb1b7b3ff98079a0551f2f0c1335 0x20d8f92b889d2846c1551c8cefc0a5674e4bf20e 0x210febcfd632ce314a72c4a83f416ccfa3bf847b
0x2191c78fcbcfebf94644365686c9836448651836 0x21ee884c6c2e83e6837c77f7ff617ba947f0afe7 0x2234da59c2d5edb197594c95dbba7a99bcd91230 0x2244fad558db2de5c8d6a7b9f743b0174f8e1a3c
0x225595ee39cd7748c97ef6473ebdbab6d51f02f3 0x2260fac5e5542a773aa44fbcfedf7c193bc2c599 0x226279e52253b173536e1dd5b1ed67715d277d24 0x22811d185d2996841e79f2668af87e574890aef8
0x234172b539e1f0b411c4505845f8185681643f5a 0x238c5daf0e1230191d4d4044273286901b8cd31f 0x23bbfffdfa200a237abe9e2dcf7f81ad0be08457 0x2460d92505e22a643f31a99d5619d864dbd7cc6f
0x2476b9357e8440ecc0b15766395ab999d2861378 0x24b5e500915aeafa0d2aabd82484cbac41dc976d 0x24e62c39e34d7fe2b7df1162e1344eb6eb3b3e15 0x24f0154c1dce548adf15da2098fdd8b8a3b8151d
0x251b0cbf09191d52f234a1a2cc8c5a6ba0c170e2 0x2544d1259fc8797e4bccbcff6f499f0a6c5b90cf 0x2556f7f8d82ebcdd7b821b0981c38d9da9439cdd 0x2568f72284dd8fc9357f999f3b6d868914f0e192
0x26010441f9bf138e92b7621cbae87108a44d475c 0x261babfcb9fc4f37ef331b81e7930704955c5e11 0x265324ae645b130fe56961cd296922fb291f12f1 0x26710182a3583d4b37edb2a6d307dd2abaf36144
0x26c94ba5f64f8304b632761e0a2bf03e3e34a20a 0x26d979a0c0830e02eb3b4ca6b1d1d0b6263c188f 0x271197efe41073681577cdbbfd6ee1da259baa3c 0x27a28ffb75cf6e92f54c10b2684f4a2d9767c38b
0x27a4f4db98798098748712f2317774f98cec7ed5 0x27b67bd4b710c352a5716b77ce1bfc2beb5ca1e2 0x27bc21ff3dabb58cb84438ab6211766fa4ed3b4c 0x27d553c8b14fc5102a570398d1a848b0d5284492
0x27fb661c45b7275b4698c7fbdf9f1b8060088007 0x2813c245531e66939df08321776a33414d49976f 0x282260f0e64f1161a3d38e04ea43c599004e6f48 0x283a7e68dbb4d26cb3878ca9084ed3d0e45cf5c5
0x28907fc065252fcf19888f21944064312436624f 0x29482090961e446ef8b37b0d983bda777cfeda0b 0x2959221675bdf0e59d0cc3de834a998fa5ffb9f4 0x2963cbf549efcd00b21e471d0a224c0bbdcb4be2
0x2963d507d9f14706716f63a70911162fea79d5d8 0x29880a387445d35aabf13e16a9c768572fc1cd40 0x299b107b8945cf3ac8ecd1f69dbb9204bf27fa20 0x29a924d9b0233026b9844f2afeb202f1791d7593
0x2a080cbae154d13e9e3cdce68adb61dd01304d59 0x2a8e1e676ec238d8a992307b495b45b3feaa5e86 0x2addd0a565806e0131d988e921106925bbbddb71 0x2b379fce7d2599cfb87cd47d6c8590487ee23f01
0x2b591e99afe9f32eaa6214f7b7629768c40eeb39 0x2b934716d5e6bcfed8b4027e335913f30c50ba34 0x2bff3a130ed3521521c8542f29bb162ebf343898 0x2c25d0fe7e12b7707517f8c9facc015e03600bdb
0x2c50d947ee1ae74d5c51d6ead46a4be490c27310 0x2c6dc358b2d92223ac178539538109b2af4fe83e 0x2cda6c4d9c0f27d2565d688d292d3b0568dd613b 0x2cfb81239baca2717ec0cef5caf3d9f0518259a3
0x2d465795d203c49de15f3f77369d8936e8eacb86 0x2d6f91aa29bea7eb0c32e5bc83868d3c3e3921b5 0x2d9e9025a68532121bf01c1364548a56c6843b5e 0x2dacce4cdba72a149f5282698a1f97939a66a1e6
0x2db160ceea0f1b4ca0159fcf67fccf8e549191ff 0x2db5ef4e8a7dbe195defae2d9b79948096a03274 0x2e2a9cc28922ffb239000f8fa23d753daaf71a69 0x2e52a9304e98867615395d14aa2a09ad918453b5
0x2e52e4d7e42c9c303fbd5a4c74f9fc7475838515 0x2e825d8eb9d6bef6a1696869cf7086eee064d169 0x2eac5ff91b1432827701e52cbbdad63fa0c32d0d 0x2f347e0b8d6af6065240983f8aacc19d06cb94a4
0x2f4c8656e2ab03e3a3b948c0fe4dce7e565dcae2 0x2f9a1a04d5894494616ec170828e32e2bc04af63 0x2fea68b0aed0cd176c9e14d4b458c90dee7a58ce 0x30655f1915ab39e06931aa3be10ad1a430982dd7
0x30aba73f51d5086b8d1fe28a93e51f307d33d6d7 0x310f8cc8efca5e1bb13aef2098fb1ffc1870b595 0x3121b828a1e0e746409a7c473ae32f9b2b9ee9aa 0x318316dd960778ee2a0035ab6f91fe598baf4eca
0x31cbbea28c08664762f8f4fec5daa3ba7c585f27 0x31ef9a41500e6bd18524404ac9c5b88d04aa924e 0x320252f4218271184967e090ad000dc4b50e51b6 0x320623b8e4ff03373931769a31fc52a4e78b5d70
0x32a35c0b6a711eb3d42f762f19b912a359948b78 0x32d90e7f2ae66e2490e1f09c758f5be8f83c8421 0x32e62d2ce8508521090d54b4ec6c00970f197b99 0x32fe87852390332daf169537f364f5642516daad
0x33d7dbf8a38556f8dbfb5dcaac3e4f8e85d01bd6 0x33f3355727e4f00d6422bf0a7bde6036fdf48bb5 0x345e15235a5a3d6f1a4a88234a7e611f14745475 0x3475f4cc8c830c74ba11fdeddf1820386380b575
0x347e2f417be3c9f3db94e15b0d4dfa99e953091c 0x34979853ec38fd32478146ca139f6fd5e63ed45d 0x34b21e393f2e018aa5f182aec469c07a70ce88e5 0x34f0915a5f15a66eba86f6a58be1a471fb7836a7
0x354a131ccc25084196ae8eeed7751d2ded4ddc4c 0x35829b37ae469f76d37681be2c8ef6dc263a34d4 0x35b7192487565fd861f655ad37ac7b8f970e4322 0x35c282ad04365e1de2d512ba1ad833a3bf5daaf6
0x3636832799afad5c362e18368d2868e0fa67deec 0x363dccbcabf8e602ba237399da4845cc45d0d68b 0x36824a24780ccf79e973d355cd16a12279cf8700 0x36941b2aef173ccbf929c1d116785705143a514c
0x36bfd9b78f5bb5f1fc107f22b27b5bdf300e1b6a 0x36d4ac3df7bf8aa3843ad40c8b3eb67e3d18b4e1 0x371917dc27433b798586de8379f1bc143cde74da 0x3744dbbc25bcc421fecc35b65950eabd349189ad
0x379877af60547140cad225457ca226c8a3cc8c67 0x37bc2807dd055c4bc85dd954a2ffa72e6857a110 0x37fb4a5bab756490d079766487be127d76741fb5 0x380f6a34844a7387501b1881d0d5a5dfb6946d16
0x38407c5a0c26675e34b6dd06bf98c571cbcdb6bf 0x3861254332677c8c00cf6c6aad71ce880b283ceb 0x38a3d6c44cfc5fb66cce59185ef3399f1d750a4c 0x38d47e9bc2ff68f168b5308d3e12e6ded96db1f4
0x38d739b86233f7bc9cf82b231aec4ffa749c2efb 0x395786d7bce181943b64c8a54e7aa1da6248a1c2 0x39729807615392bfa7ec1d9dd91709d8cd72bde3 0x39fbbabf11738317a448031930706cd3e612e1b9
0x3a326e4d53ed20d6a54131d18d696099e7eb9270 0x3a42fba0d94e2fa64d8deedab8a631d967af2631 0x3a6c545c9e07e6d3041dc802033400f7fbf96c9a 0x3ab667c153b8dd2248bb96e7a2e1575197667784
0x3b0c551fc41adb303a06b968922d69bcc9228987 0x3b7bae0a8c7b2881ad6f844c9a1b0728ae9bf2e6 0x3b94440c8c4f69d5c9f47bab9c5a93064df460f5 0x3bc7ab48ad7b6bfdcac1281c8b49861823452460
0x3c1c1d1e32897d3e8597bb3204f93fb66a0d863f 0x3c2c890e5f627764cd16dca4f2cf62e58905b6ce 0x3c3bd19ee00ebc1175b9a26af95657c7e6480bfe 0x3c5b8de790304069b44354a4446a4c37682f542b
0x3c889be6a3be50bfa148a0941b85255a35a2d1f8 0x3c99e55aaa0b09bb3fef4d44f84a4c686cd26489 0x3cae44f090726accea2e5d5b46e1a3a8b2733c01 0x3d23084ca3f40465553797b5138cfc456e61fb5d
0x3d550b715d5d6aa0201dd7bc472dab2a6143700c 0x3d67511733d976800467119264c3d4cd9fa23041 0x3d8b8c9f8d7658b5465c6b8d39906e5daecc1be3 0x3dc54d46e030c42979f33c9992348a990acb6067
0x3ddcdbb5abd86e96d1f6b4558f5cfa8961da07d9 0x3e434f7e9c857395280cf31ac6cb54e1e3c15a9b 0x3eb3bce16e760ab7e4e2b01babd11be15990edeb 0x3eb4185a9d4fe45a4b84f93911c9060070fd9f06
0x3ed293c659b62316a73a43a4ef1bcab45c2ac445 0x3f0cf0243ab873fdd707d4590c80ef8122d00920 0x3f105121a10247de9a92e818554dd5fcd2063ae7 0x3f13363f101d133c66bf0650fcd625959564107b
0x3f17870543665b314d6cbbaec3a440e5cad71187 0x3f17e7beb515bd35f18445b576f0d099ae547d0c 0x3f183dd40bb276b42e27e6adfa5584f6bf135c00 0x3f46862bbc3841753ac62dad62c98826293e938c
0x3f5335f7bbd1c01d407f8717e25a2de9e5a255e6 0x3f92d9ee64a3e1405302e68ee0fde9e085f8ce4b 0x3fea468112a565e77ed98d55e5d65cdd0777ee0c 0x3ff7b6041672fa001a2f11938b6efe6be2b3c172
0x406aa75aece4b1ffee55f122766104f0ae4861a9 0x4092c004b31b862937811dc8f4169cc9e975ce5b 0x40c944dc4c73868f779b5253bbffea2f0a77ac08 0x40d3de7fa72a0cfd753d004cd1e8cf28b74f85d2
0x40daa09334d4e7788830b2d53c8ccbcda60b2364 0x40e6d331e168815ff1a546a3b0cce71272e9f4cd 0x4156d3342d5c385a87d264f90653733592000581 0x41a60b97a72a9553c78975c54dac44686363ef31
0x41b6d8ba2acc273fe7b319fced7dd59f69592951 0x41cd8eef6314f41f209d228a254b2d822bc563ac 0x41ce2fda73e27545001ede979cf40383149aef30 0x42379c71f3b05a7e05f58b35c2b505cf5f5ac749
0x4243568fa2bbad327ee36e06c16824cad8b37819 0x4276a3ac9ce73dff3ff6882abdbf283a3e2b8228 0x429267a839cdc971d4e54ce0307211e18524a35a 0x42b99ce10a94efc6018092ad0a346c606be450c1
0x42ef01067ffd6213aab9ea48b3c0308482723e12 0x43136735603d4060f226c279613a4dd97146937c 0x44108f0223a3c3028f5fe7aec7f9bb2e66bef82f 0x45101a71de96219a70671b0d6975f92e99eff8a9
0x456548a9b56efbbd89ca0309edd17a9e20b04018 0x45804880de22913dafe09f4980848ece6ecbaf78 0x463413c579d29c26d59a65312657dfce30d545a1 0x46673118741b8f3b6f3f8ea107a7495f2dc5aaee
0x46b42ce5c0645e98463b93ce0afacaa2cf30fd62 0x46eff99491624bea3fcffbc3991cc45a805bfe3f 0x472e150e70a660eaf648be4f3fc146a069f4bfa0 0x472e5fea4805ad9147937dd1478dc5e1d277e3e3
0x473f54f2502e4c2fd63e3aa8f82fbe71a8db951f 0x474b13db8df722db45f57950ebe0682d5933969b 0x4757438723055f14a1af5c9651c2e37730f41a9e 0x4774e075c16989be68c26cc146fe707ef4393661
0x4789fcee56327916c0d36699a75ef7e5b8ae0c76 0x47e67bf14e9cb732429609647f98f122087b1100 0x47f60533d9261f140aafed3d6064b9e5f10f6608 0x48654032d795f0e4d22068f6b18f0c9f1e1c5e27
0x48ff7c6e125942e3fd37c4296c33d586bf874fe1 0x4914abb9892de7858b03ecc2ae092c5e295d05ac 0x495d9b70480a22a82d0fb81981480764ba55550e 0x497625f04ce1788154cfb86ef31ce221194588ce
0x49e6eca39628dce974283c466dc3baa8df643961 0x4b5357bfb0ad2a5fdb07a0161fe2a367b7b7ea89 0x4b80c0d468e1dda6fb02fd6eaf7ff5ea09c987dd 0x4b89964f2ae180723e2c0df365f53dfdebd75ee3
0x4becd9ddd5e65b3c14c709fac4b004ab45d918d4 0x4c01a0f0af0edb64cfd8721e56c51c1078bdd1ca 0x4c1518286e1b8d5669fe965ef174b8b4ae2f017b 0x4d09c8f37d2997611e52a776b7c906e71f51f2a4
0x4d0c6fb34d5e82c87e22395c01691634e826f629 0x4d36f2ab57f22c3d49aa61667402b384ec2d6050 0x4d3aea379b7689e0cb722826c909fab39e54123d 0x4d42950a111b195a9f069ffc05248f7c9613c1d9
0x4d6ae4b2753ea61579f4fac3c48f8bb741476f65 0x4d81a59f0b3da21bc8af2d5ff0b6afba5b8cba80 0x4d9ce396be95dbc5f71808c38107eb7422fd9a03 0x4da41800584a9e20d7c554a2364cd741d740a619
0x4df51741f2926525a21bf63e4769ba70633d2792 0x4e3fbd56cd56c3e72c1403e103b45db9da5b9d2b 0x4e4db7879f7e0389fab7516477b53bc646013a12 0x4ec5f865f6996ac424a1740ef97b8d1c862e0988
0x4ed2ad8a609ff412fe88113b998d6eb28a4d4542 0x4f16246755683eba5fe4fffe30c6b712047cd336 0x4f3f4d419aa309e7c5c055eb99412b08c4c5fcf7 0x4f8a5fcc0dda408d4296b65e3f8c171ab5399f0c
0x4f94812278c5d31eedaed1ce0268ada1c9a80120 0x4fabb145d64652a948d72533023f6e7a623c7c53 0x4fcd0c757699e163c6603f3884fa49e1df390227 0x500bf32c9b682a1da49cbc66b569bcfeb5a35700
0x502b41adabff7a93c8d742eb2576d2871bdb2ba1 0x514910771af9ca656af840dff83e8264ecf986ca 0x5168063c205a0420a50ef313e24db15c35e8087e 0x518076cce3729ef1a3877ea3647a26e278e764fe
0x519eef063ef34092b884748fc270b5a5668b25cc 0x51a7aabcca69b3c0f82b3b9ce5104fde3efaece6 0x51c36aa04ffc2139f6d34436d0edc7f5ffc6d6fb 0x5203fd77b8e04681dedb38cbeb4dc160c21f8a18
0x5228a22e72ccc52d415ecfd199f99d0665e7733b 0x5251d7c61ab2b910503445e77751ef340cee0862 0x529e3e15da19c7c828f9cce13c53f7031a30ec7c 0x52a4682880e990ebed5309764c7bd29c4ae22deb
0x535787a4d0797f9117d63648dee98e69490a558c 0x5391d14969ca25f657318d361df429698a77d26b 0x53b53155c20fb053dfb92b2ef1840f8139a149c3 0x53d8554e2c820b513dca4dbf8d76421a92b8fcff
0x53e665e1ce4254af1eb21441bb70c26e457aa060 0x54e51cfa1cf14cb03a7ef172439feca8804dbe1d 0x551393e8fd143cc2a099041488a26f9417596a1a 0x553b104a789d0665c0a8726140fe82ecf2df5d21
0x553c41d0ef132c4e3ad993b6d74d871e2238cbb4 0x557a0ec02b61fdbe5815177b72ebe04be2776453 0x557f7e30aa6d909cfe8a229a4cb178ab186ec622 0x5581f85703c435ce094723863ad500efcec452dd
0x559d01625d27fd16e5a7be1c665a3070c0f79861 0x562866b6483894240739211049e109312e9a9a67 0x56eb3a26efa493ea239b02bc9bed578d63ff364e 0x5708a510e0dc39219f24d4f397f211cfea70e43f
0x57f0fb68500d8753ae8db621c6308be6675f421b 0x57fde0a71132198bbec939b98976993d8d89d225 0x580b9eedb2e250bc7c2475821a3d9f001820af05 0x58358497811b4d1e6216a985ad7ffcc5393375a9
0x583d1c1427308f7f96bfd3e0d7a3f9674d8bf8ec 0x584b92a113b8740d845527e66fa033209e1ae0c6 0x589a1c531394b4660b8cf661610f1697b4cbb61a 0x58ac77f3d673d29e86edf30c1e52c439d80f9039
0x58b6a8a3302369daec383334672404ee733ab239 0x59e211c754f60711fffcf92472b2342c21ff6716 0x59fa8215700dd498fa88a1b5d9b0b75df7df9ae6 0x5a49433d997de8af3e83d8c59d0a196680174d98
0x5a9780bfe63f3ec57f01b087cd65bd656c9034a8 0x5a98fcbea516cf06857215779fd812ca3bef1b32 0x5b17a3d673c47c30a1e87e238dd31ad437158141 0x5c05c1fb7fac4988dcec77291d8abb80288d85b8
0x5c4ffdf8a6cf3e9ce8ff6f49f83275a831a6bf50 0x5c712a3487ac8a46324a38b45587a72c62832da7 0x5ca72b597738e28a06c9486b748ac54534aa6d3b 0x5cc318d0c01fed5942b5ed2f53db07727d36e261
0x5d1f33d911cf9928cc5154cfb6d3d89d3f910f03 0x5d4cb28ea61125a1fd3c927162c6f1969dd26788 0x5d63a74a7bd4460d21428adf9aa533fe3f0716af 0x5db83315591bd3c121700890e03b8fe6fe40a486
0x5de2624784ff1a95612e376470f5dda6a8d705b7 0x5e1d2943703e71e546567a43be1ca07fa08b1005 0x5e74c9036fb86bd7ecdcb084a0673efc32ea31cb 0x5e85a8fe3df6f263bdc687fdf0e35d4bd3ef7828
0x5eca6e2aa989a0107d046846db63bb2cee38722e 0x5ed5882164277cec6d5ae6f420721b199c0e5693 0x5ee5bf7ae06d1be5997a1a72006fe6c607ec6de8 0x5eee649c6c8de6a5a111eefb79104888ec8ee3b4
0x5f16f6c242e038437a7ba3c903dfedb747db4a5c 0x5fab31de3dfec50359076819b67da8cdfbc8b874 0x5ff362ea2e5ff055663ea377d0cde2a4140eab6b 0x600136da8cc6d1ea07449514604dc4ab7098db82
0x602e867abfbb0d4b81a6b99afb0595e7beae5104 0x603bb905524e0293a3dd3317eb38a1e0ae6d3f02 0x60b67e10efa8d3a4a092237c215845e996f9f36a 0x60c236b1bc4f6cb55e858687ec41c7986c3e4f5f
0x61ae7cdae7e1c5430b0c3d20ac3c640c8a0819bd 0x61dcf6a5df780a1e552f0f80afad23a9ae16755f 0x620db2c28f33d2b2ab5eb3deb5da599c1ada1b7d 0x62172b0ba3c3665d50b6714b706c386d865df0f1
0x6236073377ac7e0ab694957da5d7d4241e72ebc6 0x62803a41f065a84004ad46a1f804c4ed1eafbc60 0x628f327a4645145a0d27e155f5ffd5fd9e30aff5 0x6293373bf0dae2050641973d49b7b2f71adc91a1
0x6327772dd3158c510069e26606420f88fdcfcb92 0x6337de87de564dd9a79789afa43afad52702d00a 0x6402fdaf3b6fb2dcc734700e4ed4ce6eac6649d5 0x640b368fa944fbc1463cbd4c41549af9e0735f1f
0x640e2ccfc912397a02a6e770037494c6b8d065a3 0x64b43b22d2adaec58dbeafbacb4ac2521f94caee 0x6517e9a8489a933af9c967e83942514a54285f03 0x652561f25cddfee5e01cfe2173d01c1a40a0c6ee
0x655adbf729cbe35c3b10e73da30b00f66d7c0da3 0x657efb430a3d5b01bbd8f254ae3bd5b94cad590e 0x6646b38dab9a176d86a8b7329097732d62426591 0x667435b2b24f11f1112ec1669c1f15a014e9bf5c
0x66a08aa12da955eb63d7ac121a88b2b210a07b03 0x66acd69be87516b05a2678b001e24a445bd2ee3e 0x66d8c180072a34438bb68e27160e4d455dbf5e6f 0x66ebb73eb215dd71afa371243636d01fddc03cd9
0x6759466154cc21524a5f9ef72617556646bf665c 0x6784c1f63944f66749d7151c5e7acb5591a5f64e 0x67c13559f2eb56d8f8c088c4303d0c46583b4237 0x67e3fec6f92e1bcd82e1cd96835220ff9121595e
0x67fb369ab5a00f53e6cbd5611951093256efa5c5 0x6810e776880c02933d47db1b9fc05908e5386b96 0x68749665ff8d2d112fa859aa293f07a622782f38 0x68c75b57f04d229c42249d971f4e9280afdbd6fa
0x68ec413864b5863d192746f5117591780a4ea069 0x68f72fb56cc1f0c2d852d7be72b5c61d9d3a2e97 0x690ba91efefe2e0b9333734d8deefb93a2575ba1 0x6936ca2fc1bbd54bb0a42804285e59f63d353ee0
0x697fc467720b2a8e1b2f7f665d0e3f28793e65e8 0x6982508145454ce325ddbe47a25d4ec3d2311933 0x69d4d6842d47838da249fb6fd685757e18908545 0x6a964a6cf48e6c850c4ad8b8ab2d5a384e287be5
0x6b232f5421a257ee853129cbaf22668522884dbe 0x6be06663a3e4bb73f1433fe05d35bba997cc5422 0x6c0cd306ae8b915d823d538d88e8db592f141cb3 0x6c559390829453118f6b62dfcb4782b2c9e09440
0x6c6e51e18da5675695cc5dfc32d057e9e315331e 0x6cad69838eeff216013bbfa304cdcaaa8b85f8b0 0x6cd1f057812d573b8ef0f7b27d6fe784c59a37b8 0x6d2dc71afa00484c48bff8160dbddb7973c37a5e
0x6d9c678bcdece9b157872dab8e730a02b1a7fba7 0x6d9c8bb0605024d6d642bcaa4167b7e2cbe20335 0x6db334e06ce501df6f5f2c4f94bf74cfccc65c89 0x6dd2bb8544a026e1e36f2a71d1d666ca79c39897
0x6e22dcfdf550f35b68276216bd46f51d99b77263 0x6e29f6ea16e5010c2cb10d3f59921959096eba89 0x6e812e4e9a97771ee22dac4110e1277d51e905b8 0x6f0872a04a9b2cc1c4916a80d6fad53bd6119061
0x6f8cbfa5072462282f331967730edce532a73b69 0x6fc8dfdeeecc5a33f6e5c19cc274eb3137d33f0d 0x708130c48511942b1488118bbdf5ca68f0b5c6fe 0x70d667d58720934b53db660b7b1cb850e0b33303
0x71448a8888e5272c9b5b9a72a336eadf68b30fc2 0x715dfbd4a6650c00725984ee2a3148dccf1a86af 0x71769f8f268d4ee21b4749d00ebe86b734a85389 0x71852acd19a475aeb458020d119eedf503d82943
0x71a5606df1702d1a7d48c76a70a1887c972c0399 0x7256ada18089e841b6e5027e936214acf9879518 0x72ae7a4dcbef4bfde425c9a1811446ffcc29166e 0x72caf2a263dd382cc5353d3ee27e587de81f443f
0x72e4f9f808c49a2a61de9c5896298920dc4eeea9 0x7325bb0568725fd4b53ab75ce021ad8ff764490d 0x732cd53bfbbf9e12766d8dbe81ba3737ce2b3b05 0x73ea1e6538267d5a3e3863d53c01ba87fc8fcdab
0x74653f114a327bcbaafea3da46e500197586381b 0x748f3dedf7a31ded9cf6421f44f967e3ed85e83a 0x755b996ecf95d8ede29816556a624395252c167a 0x759dc7476a70acf4845276eb739334dbb70a2f2d
0x75a74c34bc8d5011365e4196ebfc0030c1109ea3 0x75a7e07ef2d50e47ea965a4e9de84e88578c37bc 0x75b29d1079d6faa4ae7e6209dd113889313cefce 0x75c84ca7ec3f14e4f53acabf6edd628cd1b22bc1
0x7614fabf7e0b0dfcc0e02a14e720677148c5141d 0x7674516ad438dd67a057fbc1119168d9a7d2a9b1 0x76de96f6899398741f937f8b07cb358387def654 0x770cfa2fb975e7bcaedde234d92c3858c517adca
0x7748a3b815e6440ad74ae09b3bc834551d087ead 0x7759a6d283192ef2ba082923d28bec6ebfaf9d68 0x77777feddddffc19ff86db637967013e6c6a116c 0x777e2ae845272a2f540ebf6a3d03734a5a8f618e
0x77a734490a135bbc03c1a3677a2100c270b9700c 0x77b6f267f7cf600d469b568aa08ac0b7bb1f637e 0x77bed67181cef592472bcb7f97736c560340e006 0x77e06c9eccf2e797fd462a92b6d7642ef85b0a44
0x78292ee7226c47c0aa4118260f1dd2a50443488b 0x789119d6973ff96a032d9a2a037afb8888a0fa80 0x78cc8565b6b9d5c1f562768604e8c749f75fc331 0x78cca77adf329fdcef6d8607be13a6545e440e9e
0x78d58247be592f3cb7b87a5650c6b466ce4a5476 0x7901a3569679aec3501dbec59399f327854a70fe 0x791367770e068208104fc1b5c1e15f3f5f4d143d 0x7932f28055e70705ffe6ee56971c04fbfcfdc635
0x796293b893216b4370423859811e882de0ab3217 0x79658f8d2ec8be2e7018e1537c1d10e3286843f3 0x7994d526a127979bcb9ec7c98509bb5c7ebd78fd 0x79a247b31797cf7cdc48e6615b9b197e7051465e
0x79bb3a0ee435f957ce4f54ee8c3cfadc7278da0c 0x7a14c8e2dfd8d1cb74d7b53cb3d011e02428e683 0x7a196ab5a2e98d1ef311f6af0e0f97a70b6a92d4 0x7a3e33ce772ef28438bcb4f564dc300289cc63f4
0x7ad74b94ebe76aa3046ecad2e09a4ab63eaf96bc 0x7ada5b15161baf6d3f011f5ed04aecc6c2233c21 0x7ae1e488450efcfc9d5d13c5e688c140cb0ef2fe 0x7ae73c498a308247be73688c09c96b3fd06ddb84
0x7b2756db6d2d51e5a80e9eca6f0feda06af9acb5 0x7b5a0aca554427e87bb16e64594ab7257be343e1 0x7c0867ee6ed365b3933d3cb194b58f6e70301ef1 0x7c206f580056535b67ba3b851e0d8fd9afed172b
0x7c4a08584ca8d889e87fc93331224bcb7947fe0c 0x7c70d238193a0581d1d6b923fbd4887632465ab5 0x7c8475f5e79b42d8d2473e059e34d6232d6cd105 0x7c890e58826054851a04627c2fc4cada72b5f992
0x7ca64bf8c454d262cde31610a5f2afee6837fabc 0x7ccdae34aaf5481510c5b41181b69b05f3dffe6d 0x7d1afa7b718fb893db30a3abc0cfc608aacfebb0 0x7d2520c0eff78c54948600ec6c68acc7a2e4d1cf
0x7e331e869efe976719b3719d9ad2d2d7ded47266 0x7e33f799f5431d34a04c0017cd13207de55bbb1d 0x7e80579ef57a2b80e1e7bc181a5cac98767d24ab 0x7e91d862a346659daeed93726e733c8c1347a225
0x7ea5b68380fe8666c20ff8c1012c06d0bfeb3e68 0x7ecb028b1d2c371e8bdccdaadd39c73bd5019fca 0x7ef21de765324c8def8145e7ba43f1062df6f9d3 0x7f30d1dd7b0579ce598827402ec81544fef6b0a8
0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0 0x7f3b635bb390fdfbc01d232856663b218722dc65 0x7f4a4dd4a6f233d2d82be38b2f9fc0fef46f25fa 0x7f4db854f2231c6c90749386db83e8d3089389a5
0x7f5067bea67f09d0c78d24942b287a5c878e9569 0x7f51fdb20246d7a673036f11c743e99a4af01de0 0x7fb09ee1a2c0e8b6d1c4e19c0248b3cbc0113af6 0x7fbf264a9b3b6a28c21cfc93ca91f081ddb09949
0x7fc66500c84a76ad7e9c93437bfc5ac33e2ddae9 0x806cd4fcca66a049e1f2e3a9cfd998d2500754bb 0x808507121b80c02388fad14726482e061b8da827 0x81046b9af9e84b261158c4c1c1116ee5284c15e7
0x811d2059af48e5f5e2f36d7be8011d0f9a8eaf34 0x812571a12330a74e2a3c1ff8953f6f3aac7a83e9 0x8191a3bddefa484bc6ba5d8c8b672b68d252e6f3 0x81a6923ca480fada78cb15254c8d8cc382d2fbc0
0x81b9a3c1c1dfe2f32b676ed57c5d98f353f7f387 0x81f7b1ce252736344ca96f7f8141b2d631bad27c 0x82b2c7ccaa8b7c78c191e3361a1f1c66f971b119 0x82cfbcacdf76bd0be899f12c82b95111c1a00c16
0x83f20f44975d03b1b09e64809b757c47f942beea 0x84099978a149d1b8c58ada2fd43b2775e653a920 0x845838df265dcd2c412a1dc9e959c7d08537f8a2 0x84608e5d8900cc646fee8715e90f3b6401e515ce
0x8490f7972e8085ac149a5bd49ac24f64a6de02d8 0x84d521108431cb7fe1d2efbadadb15699d7e9344 0x84e3de4726241cb1190b98e987bffc25f534eeb6 0x85119c9cda9b7755ee9ab17344d2f42b6215d459
0x853d955acef822db058eb8505911ed77f175b99e 0x8577f0fb9d709d5bebd808dddd0094fbaec667b4 0x859b63a21aa2218ddfe77a774e57d4754aceff0c 0x85f17cf997934a597031b2e18a9ab6ebd4b9f6a4
0x8671f201d035b315daabc3a6b17f86b0b1cc1e06 0x868c653acd878dafa2a4aa70421f40c0fec614a8 0x86d0422a5d1a1159187827c5f4ddc6f323e63629 0x86d25439938b72f2e48704ee9dca93bd378f2fad
0x86ed74c851e5cd43328b69d51b3490365b674801 0x8704d7740735f6dea0103366fe297ba3f9fcacc4 0x874dc8790af04afbac82b0156b66fdf2a54dc267 0x87f6458b9aa5beb83eab511dac0766e4a0f57336
0x88114031aff2f61c842cb06293cba21b244b4314 0x88536a37d2d1b7b858b64df56229354dc1643978 0x88a3fa0ae890dbc50911ada6d84c7b400099d3c3 0x88a63703d5c4846fc2a7fce61162c0f9366b3754
0x88df592f8eb5d7bd38bfef7deb0fbc02cf3778a0 0x88f1b368a7d0fa34d9abb953fa3e5d3a768f6458 0x891597695c3056d5067532235d61d71ffe1b7f8b 0x89601066c6e9c95732de2380220dc3e57e196c87
0x89f5d1c22394b4761f3bf746b60d54de03b59ec6 0x8a03b032c5494219b212e5a74a49e2aa7f9d206f 0x8aab1f878183853879aaf9af2b53569b9cf5ae9a 0x8ab9b6c7805de85f71d60a86aedcd6346e27440e
0x8b090509eae0feb4a0b934de1b4345161fa9a62d 0x8b40ed0e2b996142f870768f634344c9190f60b8 0x8b5e7a122f33ca048c8e784bffa1443d5b5a052a 0x8b615cb592f7c2addafbfaf4a3fef5e2323b88d7
0x8b7bfe70c512a9e27ef38675baab611754ad1fdc 0x8b84be5ed8071f6aca12af3311cf41c3bc673b84 0x8bc698d181bea985c67b4707f3a60199ad6fe886 0x8bc7ee537e892828c80bf36336891d1bc38c2647
0x8bf45680485b2ac15e452a9599e87b94c5a07792 0x8c3712c3d71bb53c29390c5caf0cf749324d2df6 0x8cc6d99114edd628249fabc8a4d64f9a759a77bf 0x8d569566a62422f43373ea3145c10654c857346e
0x8d8bf705441d9558bdcbf517591c2df2c77ef88a 0x8da17db850315a34532108f0f5458fc0401525f6 0x8daebade922df735c38c80c7ebd708af50815faa 0x8db1054f16fce112eb2b56d2d953f501f707ffaa
0x8dc751f4ce6669d2052ddaf6ad87110976a1907e 0x8e055da182d7e91908d32c1e60380a1e9e6be043 0x8e489d91eead60980f2909e598fb0447b9c45dbc 0x8e79096b06676f96ea1bcc18142ce95ec8ffb33e
0x8e870d67f660d95d5be530380d0ec0bd388289e1 0x8ea910a4f1565b98b3f486583ba2aadec8b47b60 0x8eb71a89472dcd278947ed488e12b2716ae2cef5 0x8f302c1558aeec26deb26721337b8d2d8ca40c9a
0x8f326f4530d02c6c5bbf8acd46ddbb0391871e85 0x8f8280ee0f5365a8dc1a7e7071ed4da9d82235f2 0x8ff1b6dd59136aaf74d4facf2ac7248a91a14bce 0x9008c2ddbb51eb648b892bcf11d480dfaaf1619b
0x9046f60077d0405fc2bfe00f11258ae935a79629 0x914fcc72920b55aad0a51d511a62d74c70e2f2da 0x9159f1d2a9f51998fc9ab03fbd8f265ab14a1b3b 0x918fa3fcb99586bbb606d1bfd06ecd29135a4c58
0x920401fdce49fc70a2d4cd70db0dd90212a97f98 0x922723fc4de3122f7dc837e2cd2b82dce9da81d2 0x9247376301e55e887319bca1cb096a8249b32270 0x926baaaa9908008b87d4cb67d41604ed92fc8c95
0x93198bbb9dfa3d9606d3a16875f2b0571a7437d4 0x93335cff017c0fd28fbc58971c9ffc78fea12081 0x933496de91da4c4d38faa1d76614634d91ad095f 0x9358380b59ae023a17e00c331dc55c3d9609b76b
0x9388775d774cd477673931327b7e36b0ccc5d3a5 0x93975f3cb08a6246fd8410fc8377879c0cb1f93b 0x93cf33cd453cfef4bc8fdb279f69b0e49121a65c 0x93f583905586b140309f842eb25c6fb3a64210e6
0x942b283d85f5c6ac3beb871b09987318e9564483 0x94534eeee131840b1c0f61847c572228bdfdde93 0x945ac5fda5a97ec85e7778c435064ac217a68d41 0x95032be41ffd6fea41781447332b5f7b1542d03d
0x953a5f4d1f09d4108a89f7da4e52a4d7d7d12dd5 0x956f47f50a910163d8bf957cf5846d573e7f87ca 0x95ad61b0a150d79219dcf64e1e6cc01f0b64c4ce 0x95b303987a60c71504d99aa1b13b4da07b0790ab
0x960177569daab6bd40463bb2aa848b31ec24060a 0x965b0d74591bf30327075a247c47dbf487dcff08 0x96955a39fedc3e0b650928e1ae7f90dc15efe5b3 0x96ab3dc55d800f98d771bec310001d91fe5b48b5
0x96d25b47a0839273bdc163de9320381d7e80b4fe 0x97e93b5af5a13805980c4f7fe8b86edfe9be707b 0x97ef6f4be7ff926fb07a9a4a90eb198ace1f8586 0x98297493dfab9bfa21039775182e4bdcf25ec3cb
0x982b52a54916b899c60031772cc85b041613510e 0x9830d84a35e870a9e6ea157409d22e0ff78b9a90 0x99717f0924f10beb9b818ae018914b94fa047fa6 0x99d6c086bf13f8dc7858629ca637fb900bb58925
0x99e2f6728aa8b1955ce0729be0fafc90012d4279 0x99f34177a5bc5aa887e743b5cb9d4450ac524cef 0x9a036bd922632a7762f2a5ed310fece5b7679045 0x9a126fb99ac94062c3fba1054e7270b66b249a63
0x9a2d446fc59c8c108fc8a1eb62fe7467d2eccb7c 0x9a59c3bc4857d2aba99313dca8926609031e2e5e 0x9aab071b4129b083b01cb5a0cb513ce7eca26fa5 0x9ac9468e7e3e1d194080827226b45d0b892c77fd
0x9b82aeac2d2ecbd9f80c3eaa9f10168ca1cdcc97 0x9be89d2a4cd102d8fecc6bf9da793be995c22541 0x9bf1d7d63dd7a4ce167cf4866388226eeefa702e 0x9bfbcec5ae5352f83cef23c57758b020c71394cb
0x9c38639c3879d6ec2c0dc31456b8b435eab59177 0x9c3d091740ccb2e0132bf73ee3eca5d4bc2364f4 0x9c3d2c93993f196aac232ede26321b95f5702545 0x9cbc940d8bed699a67b5d75fe900ba68cc6fb365
0x9cc7437978255e2c38b0d3d4671fb9ac411a68ac 0x9ced19668efcf09c842b2a6707d9c289851d993a 0x9d09c44c92fd400559bc915117436ca0241ed636 0x9daf8da1eb9cf47aa1fd54859e12d94e066dca0e
0x9dc72e4ad4d11841993f6c0a087f5b9fb458aa7c 0x9ebc0dda894766e4ece12049242b0172872ea809 0x9ee5e32c410664525111c063884834b4a42f2104 0x9efbc81924e6063ca508846693fbb0e48ae8df2d
0x9f8f72aa9304c8b593d555f12ef6589cc3a579a2 0x9ff6eae3d3aef19571bb561cf62bc9f94f01bc79 0xa0b73e1ff0b80914ab6fe0444e65848c4c34450b 0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48
0xa0bed124a09ac2bd941b10349d8d224fe3c955eb 0xa0f0879ec6c8600d239aac94d905d9d83cd2b1e9 0xa1066c3c303d0846818c8193243bef6d6f72aa0f 0xa1077a294dde1b09bb078844df40758a5d0f9a27
0xa17e2c8101aa6b02d0bf60e0025120c2cfe3c2b8 0xa1aed13d95c1eaf0c69a77bb339b07f382fcd7dd 0xa1b1171222dc344258319225ab3769bbc31763b5 0xa1bd12ae10ec1bd71a269453649a4e51cf5ea9ad
0xa1bee1dae9af77dac73aa0459ed63b4d93fc6d29 0xa1ca19c2cc145bed4a6eeb8f4829217bd6e12442 0xa210f609eb3c79f3090f733f6a4f58144565e721 0xa2262d7728c689526693ae893d0fd8a352c7073c
0xa277fca386f88ce546adb7e960a5468d4df8f2ca 0xa2cd3d43c775978a96bdbf12d733d5a1ed94fb18 0xa2e3356610840701bdf5611a53974510ae27e2e1 0xa2f8896832f4e3060b730a441594416b72bc530d
0xa2f9a0d1a3ee40eb318480e5632a7fda862ce9a5 0xa32bebf6ea5590537575df26c507143a84ed43d1 0xa37733f9dda982880be8c1f64b50ff6867650aa3 0xa388f455cf20684f733ed7f402fa73943546ee97
0xa3d1aee45f442533dc6b7c468b924bc1dba0ef3f 0xa4257afea2845eb1db130d8c0335932450176fd7 0xa45b0c5e8baca1b2356f78a660f89b084828102d 0xa45d0dca56acf3fbef7a40527570c753565bfece
0xa4909a3190d4df03f679c9320f6851ef51f606fe 0xa49dbf7f8621244fb932261a5b3347a803991b8d 0xa4a75358a21ee31a9bc19eb8fe65c31daf82ca3d 0xa4f399c3179dd2d5c5b343d0ed444b6765bc999b
0xa5019fa6ff4f8782eba6c59194b26fbf27feffbc 0xa52deb598845b2bed2e516c0e1327570414c89bd 0xa55067baa2b434392f9bfadc400dda7feb7e4f68 0xa552e67a5789977db2e7e5e277a925668bc4f22b
0xa58488fab7a9c1202015e57ef03514e85b720b66 0xa61d18e511feb7bd97b97cf4427d6c7d83c7d2ba 0xa62c512adba29f39c27ce49d75afa599fbbed09a 0xa63f8061a67ecdbf147cd1b60f91cf95464e868d
0xa6da212f22d3df776e70aa7505ed7f2cf11a62f1 0xa6f77e11543553b35069be36e017e2d58857b491 0xa70141a46bd0f8d5f136afe1ab5fcbdb5b739882 0xa72a8be84577e8f27f120c3658c064af8237250a
0xa7bf217284a1f58e46d8ad8cbd16281085339e3f 0xa81f993ca3c5ab3b1c5af63660fce6fd3dd201d0 0xa86c51aa78ce5bffbb61e38a247164d598861ae4 0xa8c5f48da17343ad3d88365abbade10deaeb3188
0xa8cc4625f8929a555fff916989f3ad1afa257f2b 0xa8da9ac87d6c2d6ef0437ad2fb22a516d14a93af 0xa8e8412d9b4341239269cba38ad949fe4870be34 0xa90b3250d8355476af4614c1a07280edf96e2fa9
0xa9208eed6251e5ccd4d495d8c1c63f78588453d7 0xa9607906406cf2cf98bc1a1f0224c85d779042bd 0xa96b079e104f2b8393314de164dc8dfcee066cbc 0xa9716b4e2d21ba4b241808b4d159a53277eb3c3f
0xa99c95f034cb10b725724f7679d10de1748ad8ca 0xa9c23bf2e510662418c93ecdc67430178b8804cd 0xa9cc98e566f12611ab142a4ec15bb260f6c563cf 0xa9d27362ff93f1bceaa8290ffc36b6d98f4669b9
0xa9e27be9f711bf788c19a8cddfa2537dc4697daf 0xa9e2d9ee6354b31ba30048ea6e277b2dbb82c5be 0xa9e8acf069c58aec8825542845fd754e41a9489a 0xaa1505c928fd85e10a550cfde9e8f464c3574d8a
0xaa45a201c61fed462e160d50c5e8c9c1e2a5a309 0xaa4bbcd72abcc2a83e739d03c0f39763aa5d73a4 0xaa6e37b11c3254a693d6758799b0c18f9d13da38 0xab0e619a79420bfbf44ec1b970044368269635e1
0xab533b3bd9a153f0d17b5a01ff4c0a8f269787a2 0xab8c1a6319dfaa57ba759de17cb24b797827aa99 0xaba034923f29bd8e7c09afe7f2e5b255b18bfd48 0xabb529e2d4cf332f5172200f6e1e2763eee17699
0xabce8202f296993d9b19dd537e16a36aaa6b7bff 0xabe495ac1927c421a0c7f8d3fa284c2e72529de8 0xac57300da6e17e9e83e71b9f6f75d08dc3836532 0xacce9560fd5e788c03ff3fc2429fc5446a4d34c2
0xad2c3fc5a5a5408b174811758102eb3c77627b5c 0xad704adf05edb9187cdcde5d29556aadaf92e2aa 0xad814c0a8d111274c3f6fac9b3b48aee96ed2a34 0xadad93d7c0022257102a90d706793173f4df10ab
0xadbd09faf339bd18d00430be1c2cba6c1119df1e 0xadd68e59493d0b62af6c4ab55bece8b8010b62c6 0xade6c7004d8d4df93f459c3a181c8a026a21a1cf 0xade6fdaba1643e4d1eef68da7170f234470938c6
0xae488a2b6fe8fe922019c1442c60f9dec0282894 0xae652493279a8d08a128216d0438cd9759bf0e85 0xae7712df4bcd58eeff8c72e811108eb840b954dd 0xae78736cd615f374d3085123a210448e74fc6393
0xae7ab96520de3a18e5e111b5eaab095312d7fe84 0xaea46a60368a7bd060eec7df8cba43b7ef41ad85 0xaefb058bd268bdb0764f66e810a57d29ff6438d6 0xaf81b9c7e533db35c6e0c8be4551ca69d7e7df4e
0xb04154b848da6d562cc4d25a54bbde73e33552b4 0xb0b40a32c2291c3ce18f11b1e2ce073b075d0415 0xb0ba7d36b7f0505879179ece7401f24eb653c6e1 0xb127a62f4410df578448fb70f1f306b728bb8565
0xb13539e31d10f19d9821247a386a1084bbea1e2b 0xb17d901469b9208b17d916112988a3fed19b5ca1 0xb1e1bc9b1785c17a2a2c0003366d5997ea0944ab 0xb220c1bfe54349d0b8cd6cb45b16c72b765b060e
0xb23d80f5fefcddaa212212f028021b41ded428cf 0xb282f3bfd5f57166fd4c31c6b08b3332a9f5cd57 0xb2cdb1359738e8d845cdf189af3ce06fba708c4b 0xb2fdcdadeb67de77c7f9ac11bce8f432559c7e74
0xb31cab28350c509285b1da89322095b391f0c136 0xb41991d42dea0e296153094e9f24465903ce9d58 0xb434ead3ab89407715f1c6ffabc397588a71ce06 0xb454967e2cd1498a81bee1d2024cccbc58408508
0xb45bb1067f58a19f9af2848b43b1edb15b7eea8f 0xb493edfba13ce0692f0c37b6a1ccba6983d25e06 0xb4c1248812dabf72cb2e82175b4c0acffe4d2b10 0xb5162bd492e6f76193da0647e49c10ea74c320c8
0xb550859a336b479ffd112cba2903f60bfd4eec3d 0xb5dd6e135742fe10e040feec967c8c6d588d5232 0xb60ed8471db944a45854f849d6b94f4d859b310a 0xb642f8338c4cb412a5876b7c206577a9eecfaba5
0xb680f0cc810317933f234f67eb6a9e923407f05d 0xb6b57227150a7097723e0c013752001aad01248f 0xb6bd5f9888ef4a612893a851f8bbeee1aad8c3fd 0xb6be11f0a788014c1f68c92f8d6ccc1abf78f2ab
0xb6fade60f8c15edb31ab305fb531d59dc334676c 0xb707e4866c1f1d61ffdcd5c4a87093016c62379d 0xb746234ce92bf9371109b3695a778cf1f23f4aa2 0xb79c22174c1e1f5d78419687e6002d4e25f17307
0xb7cefad6529dbdb4e7cf6718c0a33278f1695eed 0xb7dd55c4858f93b819435152d1ffa3cf9561fff5 0xb8a8ffb2686571e769c378de48c91c6f9fa63c87 0xb8c5477546869b5c15128035945d489f23bf077d
0xb8c77482e45f1f44de1745f52c74426c631bdd52 0xb8df0428623f41e87e1478a3d597e6e9c73b4eea 0xb9063e32b7930e085ce29155077322e671321e7d 0xb9ecf827bf24f2c633deb125998480be2491b478
0xba100000625a3754423978a60c9317c58a424e3d 0xba1207c2f5a3cf54c4fe0f0ebc0bd822a233f757 0xba1ae34221c8e666a9b57ddca3dfc69f54145091 0xba2a7ef51b053b2fa759addd11b759fdcd1c671a
0xba47ad05b3553376e5694e22433368fe66bef254 0xba5bcc299895b77d67f660962575b427b341bb88 0xbad066987ec4d4fcb9f01877cd99f08c982af7df 0xbb071c199b90a250c1276b4b4db74ce1c18261bd
0xbb341fd5c855c206f5538cc649f90d84df19b65a 0xbb87fc6ba3d62b86f1ad1fae8e9c410792ef1457 0xbba12590dff7da334bf413493884fd689153b991 0xbbea0fe1f2280e81c17e21256160895301cc1ad4
0xbc2f247b99b765cc601bbc9d82a1b77976c12de9 0xbc35ce9a4c5c4ae566e9db9720268a3101913eb4 0xbc5d52515d2473e6529f819925dc58e6cb5ac89e 0xbc66cf658d05305c3d6a34fb6a614d0c48ffaa23
0xbd31ea8212119f94a611fa969881cba3ea06fa3d 0xbd67072052d7ee32aa926386a07a55a0044cfed7 0xbdbdda2a215eb0c5f3fe3b5532b1c96f20310e91 0xbe2cd67164b3c1ae1d0b6e1def14df663a64b263
0xbe3381e831c035169b92ef0cc4759c570528577d 0xbe5dc5f420da74d4a142190f27dab59757279a07 0xbe607b5e4d711d9d3a92594e6f6e247bb2d9e471 0xbe615d8f29419b4df17511fbfe90e90a0324b6aa
0xbe9895146f7af43049ca1c1ae358b0541ea49704 0xbea5ab05d0e83625b420b54c0add5f5697206320 0xbed95dcc2b6e19f7c8022c8e71dd6602d9956310 0xbeec5c8ade88e2170a622a7e0f800ec3e6982c0b
0xbef60db7a8e370364d6d610cb1cda91e76f7fbbc 0xbf2dfab7017ae76dbe2015de2e7a5b4af28e6173 0xbf5fb11fe9e97daef9289c0423d34a44c5edc84d 0xbf99167e362715d4319bb02094150228ce3b7b81
0xbfcfa52225baa5feec5fbb54e6458957d53ddd94 0xbfe0266b3a0f9c4fa0ec987a1b4ef5081649117a 0xc00e94cb662c3520282e6f5717214004a7f26888 0xc02074a489487a0b4f81c2114555906a41cbb46c
0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2 0xc099943859c3cd2dc65d0a9f5e77c82d91c60fcc 0xc0db88d8c3c02d486419feee16f22adf47f3352b 0xc1042c35a077f5c77e0fdec0e5ea70e80b016d78
0xc10a4ed9b4042222d69ff0b374eddd47ed90fc1f 0xc15f11ff2765c2614c8360401606feebdb472974 0xc16c5be2b7db92ee3f6cd0b128b0d64bb080904a 0xc1b71f522c7b237871c24029772539501cee99df
0xc1b72a6f03f4039523e457e03f0ca3bdd288d2c5 0xc1d6f76220c053ada830662ed90b7bbb863ba445 0xc1ff1e62c78b0f3cef2348f61a7d634e35d8b91e 0xc26c78d6cb95e58228544462dd6e9a02868b1306
0xc3106036b5f691127017333d1571d274df912525 0xc3b7564ea12e13f8d5e28a7b9d6bb724ef0f4993 0xc3ea115f6af00e5f5e64044cc0f19b1a97335da8 0xc3f3041b5e1e6cbaaa2c501e5e270e1f0dc376f9
0xc438437218009edd656d319689c902ae56b4b96f 0xc482fd89a3d6cf1ee5bc14012b5eaff28a88944b 0xc485687a4d2debaa636ac072dd6d4a586eac1ad8 0xc48b0a4e79ef302c8eb5be71f562d08fb8e6a3d8
0xc4f24bb1bcd0582862f2f11de7a3af0facf0a817 0xc52d52f5089ea92ce6bd848c77ac623aa14131a0 0xc577d45ffac978dd327ce1c9ab807caf36ff4841 0xc59411822997cc4d4a1b6dea498a187156164dac
0xc59c67101b9a0e7a2ae61cd11e12685bd5e9263a 0xc607606c0dc9b084d4e4458449963a975a762093 0xc64ec2c5349539ba37d965ec1ed50b7b8634aa2f 0xc659cc2cc464c85e9dc498a3def5dc01670c50c6
0xc669928185dbce49d2230cc9b0979be6dc797957 0xc73194429a5e6521e4687a2971249ee15b326b59 0xc770eefad204b5180df6a14ee197d99d808ee52d 0xc797a6ef77a191788c18d657b6b7e3f84f1d20c1
0xc7a5e9de991e3099f3cad0c4377721306d2e03ed 0xc7df6af50f174291d71f53d6baa4d5cb5e5f69ab 0xc7eb14e178220e84530748a71b91f07c3545de50 0xc811168b0f5e3e4406908a0865c7425db173a0d2
0xc84c4c693111175750afed7b6d9fa1123050de8e 0xc85228c2a7bb5b1442c64cf69654d780d17f3205 0xc88153b37beab114ff45fdadb9d91374806a676c 0xc8d899046f61ac2a2685e008677fd51dae88b9e9
0xc8e83e528a7e0dede24a6bdda64053ee1ae57053 0xc9034c05f88f26104ce8577fd98d1a77a5343e89 0xc940e52f5d6eb2d0cf379f758cf116cdaffe2feb 0xc962e84e7870b2e001b85e31a2ee8dfa47307adc
0xc9b19853e1ac248925a5b879edf335348c0ccc3d 0xca76c05dd8f0f175845b85d23b65420316876c50 0xcab2ba690499993a543c20788e81a1b3b295b823 0xcac04a4077030d76c61a0125cc5533cd3f893656
0xcad522a251a385e6d5f6cd107ff0deceeec33baa 0xcb848ca44077443916c5d0f4c877e24ab77cce82 0xcb9d018ec1e6969a5757f60beffd0f80b4b401b6 0xcbadd3c3957bd9d6c036863cb053feccf3d53338
0xcc1c700b4cde776daad00132605301aeb58a91c2 0xcc78a0acdf847a2c1714d2a925bb4477df5d48a6 0xcc90edfb1c1fad5c803d121c3946bc6e7af7adbb 0xcd19062a6d3019b02a676d72e51d8de7a398de25
0xcd1c703f6c2a382b6aaa61a5191219c27d671c31 0xcd6159d0a1aae415e0c1504e90a5d741a28afc98 0xcd91538b91b4ba7797d39a2f66e63810b50a33d0 0xcdef104b0f96f564997d5a17092c3159035f7963
0xce1d47ce3a91e054c111d9cc3b4bae50843200da 0xcec82dd6584a5d6fbed3b868bbfd76857f7060e3 0xcf022d4eeaa201af726c62ad0c3dfd7575509f7a 0xcf435bf76bd28117469e9556beb94412c05235f0
0xcf8837c3b31a1ebdeec63d1ad757a760d90660b7 0xcfc098bdee6c3b3d49dfd78adb728fdf4c096da0 0xd026f66abcaa2e733c69a9bb750883f751daafa3 0xd0aa7b70b07b294a91bec51124d7143e525e0ef9
0xd0cb0120e6e9a06d46d1bba86d14add13100ac00 0xd100ecf770dc06d407787c3a991086a6e876cc17 0xd101dcc414f310268c37eeb4cd376ccfa507f571 0xd11f6892e2d7df8422fba01680ec8c7cd7d28457
0xd127839b83cbf537c29b7d268c135f745a0da2e8 0xd13795809d5d63e10b1267a66da39ca3f2daee9a 0xd1ca8e68a81ee7327bb7b96781bbc9ca76d415ef 0xd1ec0519cd26824e756f6a98df1ef6566730b064
0xd1f37b4d5108e5b9aecb275ee8efef35ccf86e3c 0xd2a00a61743f39fe74096653e564107cc80457ba 0xd2a048ef4e018348eebc245a4402db7b46c8e223 0xd2a11245ed15ba3a9cd39ff3522460047a1da700
0xd2a896c9cce4e2d75916a51d4d3fa4c68a7b3b82 0xd31a59c85ae9d8edefec411d448f90841571b89c 0xd31d5463991f61b6e53b9b5ca574fa731f94991e 0xd32c39fee49391c7952d1b30b15921b0d3b42e69
0xd3595377ea7eb1a8a8b8ec586c53d66144d4762e 0xd39bf12d353f4d7e46c4e250da2ce3357f8a93fc 0xd3a7a95012edd46ea115c693b74c5e524b3dda75 0xd41e6f7bb349085ac65107bfb3fadd49f1cfde1f
0xd43ec878d16b04ffded305f583ad5e1235b95e5c 0xd44abc09522153843e9acbe4447b3a8ac3e435ea 0xd464db8427cbf69d33a581e28b6ab10f2034fe21 0xd486088912f40e3d6f196e7cdc6ceae68a93803f
0xd4c11228780f2e0e412d5d5d76c6f5f6775c97e3 0xd4fd96ba83d3e6ff1a0baa44c32def94e641d97c 0xd5137f2c1162bce8ab6c6ebe58c17d1e969de1b3 0xd533a949740bb3306d119cc777fa900ba034cd52
0xd566372256aae96a908babe0278a011c911a2eb7 0xd5939a0ba115fda29e8df83653dfb6dfbb39aa67 0xd61465991c7bf410f7afbe61e00c977b294d8a18 0xd61c2e0dc5a844183cef9d070041b1fcfc30f0a4
0xd64f26bcf78df919d587b6743fcff5b155815bd6 0xd6bbb5d07a6ce2b81eb341829ca2e1f9690642d9 0xd6c31ba0754c4383a41c0e9df042c62b5e918f6d 0xd6fe698a94cee5dfa369cd4b7da4d7b74d70b0f1
0xd734705875c29bc84fb9c88435f334fbecf76d11 0xd7ee83c160763917561a6fbeb3c558482a063061 0xd826a77a9473c159b7b486903acff1a8357b6251 0xd8bb4b1f0ea029e021b1e14604ae8e4d0db5ccfe
0xd8c578f69c09076aa3eb5f6c226c762e7b5e1759 0xd8d4e2f77d9dde3add9069c482b04abd4d01fd87 0xd9278476796b0998b61a708921d835501d689203 0xd92c27d2a88dce60505497562d6aa0d59d9e1fa7
0xd96e8c91a856f6e0bff02dc266a22918f17aa0ea 0xd9b47e028123b6ad31a2cbb2e58d336be5649254 0xd9dc92c54df502ff781289e2c398689430ded95b 0xda7b9b34ed19f7d26374515ca38a268f6c880b9f
0xdaa5275b3c981ee28a42fdd870afa2589c391a59 0xdab5a0704cc22de2b196695ee06af8f6f9f910ce 0xdac17f958d2ee523a2206206994597c13d831ec7 0xdace0f15aaae73a3c25b1445829729fd12aadd8e
0xdae1125a522ef617ad1e46af45b5eced8aa51f10 0xdae9cb5688cd8d92f7591c219197c6e5da56c9cf 0xdaf07de103b34b525533bee56649655b1d0cbe14 0xdb270a4145fb52744f0a31d6c42a65db328d5a8a
0xdbb1d8b4734725d136c9b09b162a5669521aacad 0xdbc16cfbe2cd16d882839ddbd96cfa6a6dc6c10a 0xdbefce585b0fb43c53ad50c64eda4ade58b08ca8 0xdc072dde0bd37a2448b82458e307466ba51d2269
0xdc39988bc3f73d30b71eeb1a8467c7bf6e708c20 0xdc60f0ee40bed3078614be202555d2f07d38166e 0xdc8100a404b14b7f714ef246da31539d072e43ad 0xdc94d621fa0aca53e00adb695ad2e23531fbbdbe
0xdd4248c56900860cf4e1355b7adc58c3ea1021ee 0xdd6c9ea8f463af908b2f19af32b3e541cf77fe52 0xde65090088df0b2d80a5ec6a7b56ece36ee83ce8 0xde9f0e84d9af9ffc4796ef8398434d67509a9bca
0xdeb355f771242f6dc055309aa2093e0a3b09e8b9 0xdef1ca1fb7fbcdc777520aa7f396b4e015f497ab 0xdf6a16689a893095c721542e5d3ce55bbcc23ac6 0xdf99f14da76482b1d8da29ed8c7d93977b135704
0xdfe2ac9073c4ae5f6f8bbf91449fb35c99899ce8 0xdfe4ab966b348b885f1b7c72722889ebd273c16d 0xe0a71ec9a0a5949156e658f754a8af3e95753a19 0xe0f0ba6627af89a7ed1d887d1cddcccd8d79ae11
0xe15c3b393959de28337ba7230a8b7a249cc68b1c 0xe19122dddedad61b4994677dcfbfa8a6125ac349 0xe19de6276f593613b09ed3739b63c3bb4b6bbb61 0xe213cb067714a82809cf561d81ab53ffda17cd87
0xe250bf9729076b14a8399794b61c72d0f4aefcd8 0xe296621f14ad02f9f795bbecc360dfcd64247c05 0xe2d9a0aaa9e46e464a85998a82216a2ec2ca9700 0xe331adc4f497137af6fdcf3cb6d02d7fbc83ada6
0xe3365e17c8d4d0d41f0444489a0f4a839c170992 0xe33a5ae21f93acec5cfc0b7b0fdbb65a0f0be5cc 0xe350659d5feddca1e44ffa609a94373fae0ec10b 0xe35a842eb1edca4c710b6c1b1565ce7df13f5996
0xe3fadebffa0e577bd36cbea1f90537e5e42f881b 0xe42cf435ca103601f5a07f60b3276aecba837c7c 0xe464cb5ce76d3e3d204922c849f1a39738770775 0xe4b960ff9dbfb418af4e181966cd44ccb66acf7e
0xe4c6699d1e7bea6fc78cc40af514c1c3e7a189d8 0xe4d669bfd4914f28d5dc007338727efed7eb69a2 0xe4eaf77eda2f3f5db22d4ff1771cf87366e0a5a2 0xe5202d0d43ff3bd2131ac489849a605ce26ac969
0xe5ca7ab6980b3039e50ae4fb17dc6b968cbb1c52 0xe64c37bcf9f84aa1d761b0dad96b360ca96ab1cf 0xe659924a0bdb8d253539eb98c88921ba2d62de0e 0xe66a9c4cdabcb7c6dcd9436edd8df133a91f1de2
0xe678b0871a122230dafca10c79b1307544d1f25a 0xe6bb10c2ec68d76f5ebd3aa76422b85eac784bae 0xe7a549ea59c1717f611245e9f569fa1af055405e 0xe843765114992e18061498aed708537ce9d924fa
0xe8c032c9e9b2ba6cad2b33c98a03d2cedb0ecad4 0xe90c5a71454aca56b1a7d60039c381b062bd93ba 0xe933f32bc3250c18a69f77775652e5c473c77f23 0xe981ced8b779eb052882aedcddde8c07c532fadc
0xe9beb2f181cb7cc72f099313a12a879e6cfa999b 0xe9ce7430ec463b9cd9dddb9543f6fd3100708875 0xe9de77fb0576353dd40a53ef6e174aac8fe23bb1 0xe9e1340a2b31d5d2a2db28fb854a794e106b430a
0xea0a3ae400b3f5657f865adeb705804c5d96294c 0xea2f5d1b310417c6fbf6f59e6674679c48f1de65 0xea35ed662dc6c267ed18948afbb583263558637e 0xea46dde247ad9d06d4c5feaab661bcbbd2abe41a
0xea4ff5498882b63b1c4a6c9f6f43c219beaf9628 0xea6bec7c3eb7df06c5c9b0951fb236db2b342f81 0xea74629cc0f1ed75c164119a9d1942fd5cf4c6d2 0xeab7c22b8f5111559a2c2b1a3402d3fc713cac27
0xeb28c43c1d0aa30655b4ee3f7bb19c95baa394b2 0xeb4c2781e4eba804ce9a9803c67d0893436bb27d 0xebf698ede71af52ab1acb12975472ba2e302e810 0xec0e1eec7ba4a817670c3bbceaf0817d7a1b7bee
0xec1d68d36c9edc995de5f30e6517458ec4ccb766 0xec211e47c0859e6ef6d2ccbe121b8c3d6c989f80 0xec345429357e75e81d162372a48b6c4307e1922d 0xec4252e62c6de3d655ca9ce3afc12e553ebba274
0xed1fb376a40e062af9dbd4b4c19bae7bd74c4691 0xed507a390f53f30cd6a0b995885aaafff3d9174e 0xed52753272a291761a934b1398c14e0ffdaaeaa3 0xedd574203c293de59f5085c2f93ef7fb1636039a
0xee25ccd41671f3b67d660cf6532085586aec8457 0xee2d275dbb79c7871f8c6eb2a4d0687dd85409d1 0xee62ee9a354e55df7c39209b4304161369333ff7 0xee67825ef27588faee39cfefb465eb0a242a740c
0xee8530d894d001098fe95b874872856ff497ff6b 0xef2125f5d1f7a3d68038f27e681258d13a73e718 0xef274ae9fcf019a887eacdee10cdc57d39086c8a 0xef2eba34d5b7257d2ca635b4078212ee479c9a86
0xef625ab379c81ff5a1c97ed80aff2f0cf1692e78 0xefd5597eb45d69c3251f2fc0a22d64d248c783d1 0xefd766ccb38eaf1dfd701853bfce31359239f305 0xeff6b7c733a2800b95812b2f0e6e68a380c3d7a1
0xf002fff935c56be365791f43ce430929aeec55db 0xf0248b9a40f815cdc068e5431c148c7f7850b9a4 0xf03d5fc6e08de6ad886fca34abf9a59ef633b78a 0xf0b0f99e8478d1960c5103a511777368560fe75e
0xf0d46b618abdaafcf649552138fa0ac8ecfbe0a4 0xf1026c1a67a5243903ffd11cd4e2f7e2a0571ac0 0xf15efe7b1b9a214d6f1f2f4476070fafe9eaca73 0xf18b09a5b358b720f23d736163d328dba0bddf41
0xf1f75a77c992b442c223b3a234699dd2792f484c 0xf253bb6d4b92232e6f45eea108ba16ffb89f0584 0xf2580cf96f3909a96ea36b19815bdadeb5e09ae4 0xf2be09eb43c1ed2791d0324baa0649e62cda4bbf
0xf2c77ea9da57f010936f542422d9c77a92508ee4 0xf2da3942616880e52e841e5c504b5a9fba23fff0 0xf330cb1d41052dbc74d3325376cb82e99454e501 0xf3b9569f82b18aef890de263b84189bd33ebe452
0xf3f2662a066c4bf94824d72fcac4fb2679b18f6c 0xf3f7301adee9d32486e86b6992d04e0e8ba7d139 0xf4234139fd67a4fa986910465062ab7ee62643d4 0xf462a6fc4069d62d851b06d0c68cf5be7999c26e
0xf49c5dd8f51f36f609e4c87e20bcc7aadc51aefb 0xf4c3fb4a2d763c0fc3326c91d4fa94016593b56e 0xf520404cf4fa5b633626333775b05f5df94e1a9c 0xf5644d3a0aa516066d5da9c1a67603ed47a81757
0xf6054db128a229cf25353cd5fd39997da0305bd1 0xf616eb5f92c94d72567907537f85ed07a273e959 0xf62191c931209ac42d7d088dadca15156d8ec13a 0xf632f3c91e80e09f841175addf085567f0240130
0xf646ed2fc7873c7c412bffb07e2e8038f8eb7895 0xf6703dbff070f231eed966d33b1b6d7ef5207d26 0xf682b865dded67aff15276b621b1a4a433590dbb 0xf6c50ffe7efbdee63a92e52a4d5e9aff7fb4a4d7
0xf6d626b64116c206fe580fa76ff62a916c3b7de1 0xf6e286fe1f22d9d0e2fe48b6d3b5506841f51fc4 0xf6f8db0aba00007681f8faf16a0fda1c9b030b11 0xf77c946c18a77b5dda5e839da9818c4d1f087393
0xf794ace4b2f32b3ef5d118c87548afb576190a5c 0xf7af8ee8bacf8c212fbd063f075d9b2786605787 0xf7ebb9bc80fb6395373c6bbdf690fcffb217a691 0xf7ee22918b262f2d09c6b28297779f4ccb193915
0xf7ef7188ca663bab6b7b72ec5df79a048fd8ba25 0xf81e774ba4784593ddcdc4af523dc10028deb71a 0xf82e758fb2a88a77fefda13373c97f423298a78a 0xf83977afca0907b5b06c82271bc6e1b8bea6726e
0xf87ba146011ba99cfd79e0f1104c45ff63353ee9 0xf8ce3c1fba6746837f14d7ec698388590225b59d 0xf8f13b828b290d87b1a33961ad5ff3c00b3a2a27 0xf9405aa1fce6e38fc2aadef2ad14923ac157f314
0xf9bc351eef0f1242953dde097c9e6e57b8ff3a42 0xf9ec3e57f382e69f0af99c4edd5cff4452c2f535 0xfa0e99a543959bc619b8652d3aa818230c812ef9 0xfa4d9c6e012d946853386113acbf166dec5465bb
0xfa9ff85e0df45752df23d65d3b91e2b788c197bf 0xfad0c36121e6fe9a289945bf505bad7e6821b3b1 0xfb39ac1135b91109e56a69448ed2cbef59348974 0xfb52a1d50858f0f65695cfc5dd22be191312ebc1
0xfb7b4564402e5500db5bb6d63ae671302777c75a 0xfbab06d83db377e58fb4d0648ec5a580c9b62b87 0xfbbb7ede4ef543e8744375c5873744b1fad6b23c 0xfbd9d3a0ee6178d0a64362b34cc078c5b1589665
0xfc149c31e435492aee5a871a4dbbb3d4830d85e4 0xfc279fed28c6cbe977b61bc41ae0d7a4c4636309 0xfc5c909d0da4246b84b360436e7d435324131993 0xfc64556faa683e6087f425819c7ca3c558e13ac1
0xfc9a1480ad48e66b76e46585fe676d90a0051e9b 0xfcd17caa8332fa9d2c27093391f253d6933dc2b8 0xfd36f83c76fd63395124285fab02653ac4b9b4c6 0xfd4105af0926c8c940c353c5e41ee50fb1b7b1b7
0xfe33ce21c80d9c17787150c3d599bcd76af967e6 0xfe5f16cfba8ebc0e407b58662a20a144107484dc 0xfe9b99ecc43cb423408b975cc5ff439e5abacb61 0xfef4c6b56e011a684dc2054afd576d83817c2620
0xfef53cff431277451a4a4878505fb29e5e907989 0xff640cbd35a618df1348d861b5e47f7eab05b422 0xff64d076a5d515fffc8b918814d75f08f306e12a
""".split()
_POOLS = """
0x002394c473a54dc1c0e94ae8e68f1e3ac356d1c0:254:321 0x0027c47643a9916c8d760fca7298f3a0b11a0350:738:1138 0x00687df448d0b30cea8c84254e0a850e4ba15bfa:394:462
0x0069ba2f8ddae75dfde616fa338f04dfa4662453:37:711 0x007c35aa058dfa6e7c98ec93958e701fe9f914cc:447:789 0x00864cf8e33ecab8fabc82f1d6ba7070be70e3cd:321:1118
0x009e883d311c88fee2f5ddefbf60a81261f2a7a6:479:717 0x00c856d409c175f2fd1580187156b34d280a4c35:765:1032 0x00cd47113c725a989d7e665c805aafe02e5e18b0:159:602
0x00e8e8faf025290a1fedc26ceee9a40b4d08d64c:604:711 0x00ead8740ff5130b1d23efb1bc6d6519ff2a4a26:2:711 0x00efe4dc1394b6fa8983d4028cbfbf744923a4fa:176:186
0x00f4222b7c33e5bca40be1f1884370df701ee1a8:159:650 0x0113a73133a62dd1381ab2ec7310eda3ded510a5:619:711 0x013535f8ff0c6c9d8655ce4508e0cf5ef0e0d2db:65:508
0x0137dbd12b8fd0ed4e055a0be5fe38b8633c7234:193:264 0x013b59aca937cf0bc1b9108db56f580bfb192f49:711:996 0x0145f4efeede3964f7248b8d3385d2657ac4e58b:155:711
0x0150f2e022ba5db8f2f44f3fd0881406189b84b3:159:463 0x0151677bff8d01361ddf5b75f4e57ef909c63cdf:682:711 0x0152108ee27fb6a52460cd681dd0bb4b8d32592a:225:425
0x015381013b6c2b60b0b3b1ad60975195b47cc116:7:321 0x015761beb94cdbca0045a8e0e19a43a046fbc623:321:530 0x01682179e5630b1f65f57a4f55d1e221bd909e70:657:711
0x017cad0078277f1057d49ae4b949ad564f973fcd:412:1015 0x01b65c161a4424b2299ca1e765ec1438da6889ad:614:1032 0x01c3a2f9293dd6dd5bf51d98be0e27f8b17809ce:455:1004
0x01d638c5e5bc53bd68fa6624819717335a55b7f5:159:479 0x01df8a915665556c7e7574f0a72cfade180195a4:498:560 0x01e90026a759971b1b50b2bf10c04d411ca4b8f1:651:872
0x0204ffd94c98af1b80484b060461f44712390910:207:711 0x02058399e5c3d48674d02dfac373e7aab5c680be:69:711 0x020f07d05ef2371752c538e07d0db5ccf5523d6a:171:967
0x02177cccb475cb4ec92c67cec20a9dc83bc88439:508:579 0x022eb24b5b51ad47cc8a01d0ccff29e6212aac80:642:711 0x02319a4cc92accc13971e8ac8860cb7d1dda86b5:389:711
0x023809011cd01438b3d0f7b2e43108a6221a947a:445:508 0x02430fc7760ea7de6dcfa89b6c30139f0850c779:159:985 0x025186fca30a58040790a0d97c6858c950e188bb:711:989
0x027119aac9ec71474c6e341732e3a12ecfed1d0a:224:918 0x02aaaa9768590b654f20443342e89e8bfbe5f5c3:190:652 0x02af1a947394983a42528d6f6963b0a0029ab675:159:455
0x02b0c460f5ae1c2d9da20bac093cb89e09e3d633:437:711 0x02f65a98de6fb7d82a6d6dac34a7ca8797e067a3:431:508 0x03250e1f707e9fb1cd41b8c2696c0e8eab5b42de:711:876
0x033667e162256235479e8655e34d84b470bf5d31:107:1127 0x0337ec8dc84c5605e103d0c31e578e9050207773:176:756 0x033c0be782b3e02819df4c472ddd0de3e2faefa8:1032:1037
0x033cef91b6ad0c10998bd6107ecf83f0c64d45f3:159:824 0x0358e613df6f565db79cd92666529e803fd3f4c0:711:896 0x0379a62c756e3f0fc1f414fbc4d7036b88a684f6:893:1091
0x037a51d54b708438225a3a37869ba67a220e33ca:711:1077 0x03970d5c024eb74d8566380331d8cfd7800d3635:639:711 0x03a08b8d638cc730fad8eb665df0b492f9fb7553:934:1032
0x03a978e978a5a69e47832e603c29303030031fb4:299:711 0x03bcc7d8fca95310f44c46a50dcaede8442529bd:264:668 0x03cc920bd4c20b5b3965cfc00eded650c129f433:455:696
0x03d38a1f4f331fb552d981d6d374473729edc089:508:1152 0x03d41e72f43b3b6898f6dad7de37de3ec12f2f1e:145:682 0x03dea2118a19b2f30e4ed7d537b4fba23c97501a:159:700
0x03ed28ee09aec9ccffbe8e9fdaeb82e2325c7e44:171:1075 0x03edd576499b70133cf68c20c4e8a9aef1ae746d:818:1123 0x03f1dd4655524cb3d8790a5402b43a4a6aa0b50d:19:711
0x03f8922236ff64a909b079d6e4c4a350ff2ba300:508:643 0x04010a0702d872bf3a33f358b6259876907c3816:473:1105 0x040ede3bf6bafe10bdcbe6cc49a9e0bab32aabe8:544:799
0x04270126039d3317372960fd0eeaff9c45a0ab43:264:1121 0x043e43fbefbc1567f226207cf5767692412ea52c:643:711 0x046321834672a6c059caad91d0828cec7ca83ed4:740:788
0x046e7ea24063a5ac8d01f2c94acb81f40ffff6d6:53:650 0x0499171fd3408eab43553739e0f9e34daf5238b3:366:711 0x04aba0c35d561059d627820369b7f18af262d611:320:711
0x04acc44aa8dee2a0f10609d964f9bad1c5f79e94:785:818 0x04b579844e097b9d7e8d87ba8f28cbfbc50e9b2b:221:711 0x04e8eee2fde74a4f2b89001e6c171bed34d3be0a:508:724
0x04f80ccbd95c48cfd4ed22de6579e2561fa5ed38:264:1048 0x0500039cfcda5d4e9d951e13483dac3a2dd08476:549:974 0x051715052454e907b835209ff613772941b519ea:149:524
0x051a38017a6998e145996c0affd75e3a2aaf0690:35:159 0x0535c7860c9045242f8e4f0df89c91345f355ab8:37:644 0x0542cb5c470118ddb5ae0ecc3cb89383d3bd84b9:165:602
0x054d703fe2f103e78738399fddc27e0ab29d4509:7:1114 0x0550a50c30f7c8b0600af6e46f53067036e3ffa9:727:1049 0x056744bfa312de94bebbf4fdd2f9cd66940c8489:468:682
0x058392a82a8a58fcb367c5a4a8d23d96799440f3:192:692 0x05ae4717682b9f83a50008b0983b58a9973fff78:421:473 0x05c7e890b0445a716fe622ce0ba2c432efd9d783:163:1050
0x05d0c36094a5eeafc776aaabb55851f8cd5b1e5d:908:955 0x05d5b04a306fc457119644c4055fcfd7aebc5a89:711:1021 0x05de827e9e2ad0236390591005c147c8c5ff4e04:533:1032
0x05ebef00636fe50867c593a60dbde89929a6b1c3:159:318 0x05f047c5116a47422858a79feadcb741dd33fff0:168:711 0x0601d982bcbac1c00d45373f49473cbac6dc050c:508:971
0x0608c9a224ad5b021825d4d1ac2b911202fdb375:430:508 0x0611efb7a45adf918f8928dfdc64c36ff5bf6636:818:1027 0x061b44974096b6050c01c1bb2362bf222993564e:229:935
0x0626cc1e48cda36ee597a4da528a8349e7d91cbc:473:996 0x063911e6d74ab57922b088d87be89648964df6c6:321:724 0x064bd79caf0e33027dc1d5a855d10fa001055111:711:882
0x064d6ca12034a7ff303e274ea940db468eba8fbd:544:1133 0x06801a9503d05b45878d610b3e4b6b6f7c2a3e6c:455:527 0x06a70204ff800724cef5fe1a5cdb40a54b97a7b7:823:1043
0x06b28c37c8549296524d2a22600178d23b5ff470:994:1153 0x06e6cfa73e3ea3115cc998676acf7a523e9063b6:171:906 0x06f84dd367f236bba4b2b454b18840220d6f25c8:138:692
0x07031e51f5a3bb5208eabda599a8af55a9da882e:156:711 0x0703462e14bffbd6361d1789050ddee5d9044cf9:798:1032 0x071325f4b0ae53dff30b07de7c1aa73dd4b73221:476:711
0x071a68c712ec2a9d3bcc860c6e764e4b14185b87:199:711 0x072a17681bbf8bef44f73e0218e03fcaea169504:130:159 0x072d7e743fc8d5b9690120539e3dfc411d35c14d:911:1058
0x0736bd532a3eb5c8effdcfb645345a4f35960b8c:137:711 0x07478472983238e49f06fea47b83420670b4e120:478:823 0x074c41b1455329fb665430d7b763e616b0644cc6:7:544
0x075619a0df4721019fb9a197b5ce482503efd417:479:711 0x07569dd21dfd887821c817cec78449cb6e146e91:159:181 0x076f9ae9d2907ff9740aa400bdbe930a5bffe6bc:61:171
0x078510f8ecd87503028a74b24f2b080488bf3991:149:682 0x078e847ed17defc9c2eecdd640fce2bf566adfd1:351:711 0x07988953d949116e0aebebf934185e5fdbf3d77d:37:508
0x079ba3e4b2aff0a2350adfc5faf62c8853c4e835:508:981 0x07c1f8a4a0667d7425bfb6bb9810eb21320c431c:160:508 0x07eabdb7cc924a3b217f8054b34f4b32e4a162df:462:711
0x07eb547191f1da9e5456dc5bea939d652f56c886:321:567 0x07f0cc62972b9fb037e22b768a061e838780d141:185:264 0x07f591d91d32918f321d427a28b037225154ffef:264:278
0x07f7ef907b7ff469a4f16b0ef54f0d5856764793:508:712 0x080262d4d2a28fa988b02bb0cd20c3d81ebbcf21:508:890 0x08239c5f0d03f5db3b4c3e250b708c7bb22ff406:122:473
0x082493336f76310665ccdf355b2b8410f1f4aa2f:508:905 0x08256cd0c1861696e4dd0c63a447b454d0713e5a:130:1012 0x08328e290d6c7eb0ac046cc6e413b7d6f52322a2:390:510
0x08428bd8e21176edf533467f016ae6dce79016c7:39:384 0x08475f90cc3fbf9f69cfc7cace07bdc9c016c130:717:936 0x085c997bbaf344a06a269ddbe061da77b2856344:168:872
0x088ab06cac83db89e53ae37dd5120f15eb37d33e:164:1032 0x089b7fc6ec3b11c70d42c1e5acd92c373f2a4aad:711:946 0x08bddfe79b5c85206251bbff7e3df60f1c4e69c6:130:326
0x08cc9f84b4072bef3bb518da2015d4bf7d5118e6:711:840 0x08ce97ce674b88bd9e27f065c1576281a750a905:128:130 0x08d4737d6025ba088ee2483e2d12dec406715113:711:921
0x08d62ba8633111e7886a61de8fa6d81697fc405f:630:711 0x08e96d02ba29ecad8fe1a1170d95898e6ebc45ab:241:711 0x0916ba74b0326474d9df25d47cf2a568b52e31f4:977:1100
0x0918610e90b039ce2844a19ed55de308c19df216:78:974 0x093d3297456f73845b5aee729a54c6e2ad87a713:171:932 0x0942422669d67ed0db780e9f123ad77f085945e0:176:254
0x094cf6cec752f69d16871aab4d3a82a747761276:602:711 0x0955965e749f15df0cd75fcc1a723115c9b5c038:112:711 0x0958e9101d360f1cc62d344395144b6bb610ce63:264:926
0x0996cfbd17d201bde934dd57cd93b109d6dc75f0:264:993 0x0999ac012908a43d1ee83e064d87d6befd2ff54b:264:767 0x09cac57eb3827574bda63b0726cd2cc942e0dbe4:789:1005
0x09d315b83e20b661290f93dfbba5a125973061f1:643:911 0x09ebe459a880338f79dccea5e6e33e2eb781d6e5:171:517 0x09fe11698ccb7aafc9ee5abad451a341fb2ccc92:80:321
0x0a02778e4089802d19bfc72d699d43961ffa27cc:797:899 0x0a3d97cf0a6eade61a79af74fb359dc97176137a:171:963 0x0a6feaeab1c0ed14610b18a1391beec092393977:264:1005
0x0a756056488a058613c7c7c84ef11406c268994a:533:823 0x0a774b27fe975697184ab9d92e42f2dd4a88aeb6:88:711 0x0a8326e70c53aa3330b5f7cb9ecbcc6820f7fc5e:508:889
0x0a8e0e2a24c57109694add206880a057bd25e5f2:409:717 0x0a9f57363d2f71e1091def7ca202827c5664f027:711:1118 0x0ad407897474f9c268b9bd39d90cd498a6dad23b:176:1104
0x0ade7c81eb1133362f776172823ef714e04a729a:1:176 0x0ae43d6a9caf7c85b73c0ef1a116614694d93a9d:711:836 0x0afb2ce059dbe7fb0c71d2c84fc1f5d2d8133731:264:283
0x0b5eaeb2e91cad0fdf8c908e772abde8d9ce2153:711:722 0x0ba13e6d2828c58c75735a45b1719fe65239ad85:400:795 0x0ba737e3ae3a3124c9383a1385c50637488a8649:139:871
0x0bc457bfefd5ceab2f363f1fcb5b292108a86d09:34:378 0x0bc60aba3e920dc8fcbede32ac95ed1d21232b94:179:935 0x0bd722c7371fa722cac199d1489277102862d2f6:230:412
0x0be2325dd130c98d996dbac4ee90f2c08fd3af6c:711:828 0x0bec347838be20f4cb06285fc34159d7d485e80c:40:818 0x0bf562422541c2ade958db88a7b9566f3053b2c0:338:711
0x0bffa24c112f595c3a76595dc6a72aa666ebf073:455:1073 0x0c032480c06e9abdd24fa8b9e2bf4be5d6614996:818:876 0x0c0a1a2bc7c4e1a1864cf97dfd00781d8bc30f4d:147:711
0x0c1eab209b76ee8fbc1ce712771a36857f510147:159:442 0x0c4463f0af0be38098c30d28880c193b4216efbd:194:264 0x0c571c61ae196ee9a38722fbd403338e6ed310e1:911:1158
0x0c6370a6b6c0528ccefbc6b4dddcd5c44fca9b34:373:508 0x0c8f40d2e2b03452db2345e4397bdfb7602c263b:133:508 0x0cb475827000592f9af949d24542ee7d159bb76f:268:508
0x0cc0bcdad03964f02675618f23a673546e7d4c67:602:1135 0x0ccd26dd0f3613cfa779d498d475ff341e97d741:198:711 0x0cda16ac0822043e86b90207d6dbfb759453582f:57:650
0x0cdf73da98094113403e3be40197cbe1f907000e:608:711 0x0cfe89480a81eb27002a16ec6440ce6bff8f108a:54:159 0x0d0c217b6178b5c3804a25fe400d36b00287806d:159:984
0x0d1cb8aae17da047b76113a6d7eb4afaa515c4cb:352:789 0x0d1dcf918ceda5b4a6b49982a949e87456235b7e:911:998 0x0d1f2bcb0c18db596ff5279235de5a0274ce6327:264:344
0x0d8e0254146a413a4b039b16fc4803d2e48af927:264:1064 0x0dcba381de44ba502e6e42c24b9e1f68a669aeeb:294:508 0x0e134a765e000b8e54e0ce8dce37ad8fa6b94f85:634:711
0x0e174381b8ce93601fcaa26e834125313d44eb86:521:711 0x0e371ca3b9b7011815bd59fdf80cb0f59ad1faa8:692:925 0x0e49c0cc96594e5059b06bd4490aa0adf82bcd39:159:199
0x0e5e8cbcbe75f2f0212e62b2234afcbc2ef06784:594:711 0x0e8fd8215c23481546164716783beb89dbc6914a:28:911 0x0e94171dd0a33b8be23580dae3f6ea12c328b015:455:707
0x0e958956013b09fc0c4a99826f3dbdf4875b0f2c:159:219 0x0ec13c761874d428c263091c8d60fa976435152f:692:893 0x0ec653061dc5a1a36792a95e6ceec70702bfa7ef:666:711
0x0ec9c84d17b383429d3e7e5799fe43650d0d9b63:734:1153 0x0ece358a5b357f782ee2e573fbccbb34415b7f54:298:711 0x0eeb0de10689bcd4eeb25a475d3ae3d055a711ea:606:911
0x0efbb00387855bf21f24f28f49d3c53d6df8cfd4:925:977 0x0f07f151c8237a12890d22641b05006e49e6a515:237:508 0x0f127db7a16bc6cfd9de030f2b3e5811cb68a77b:711:778
0x0f2bad0acd0bd78312d0c02b1c494c95fc27162b:38:935 0x0f2f86d88a580b79fb13f363b74fb4ca9266c34e:711:724 0x0f4e1f13aad32088dffc4f81d65991669018e35e:171:727
0x0f89ecbc4aeeae7f8b842e9ba57c61b706a5d8e8:686:817 0x0f90097d4a36cf8a6eb8fbc84a27b4658a2b21eb:264:989 0x0f91f8382a95c12320b9d32d46e0a38640ecc521:159:527
0x0fa44ed68867e0378957c772ca25de918e84a6c5:508:997 0x0fa58845a5738cc72d2f9176eb4763957509d3fb:189:711 0x0fa8f354b64416da30d6c50cdcee2171bbd4699c:632:711
0x0faa8f31a0c2448b096e0fd380b825ea1323d547:6:711 0x0fc0430c448e19608fe25c1a8cc807128ba7297b:73:711 0x0fc8623fbe423700768dd83f7cb8e6d8f3848c81:412:517
0x0fd1775015da7145590877913585b3076ae4a034:455:955 0x0fda38f2b0de17e54c4c29b33667b8cc3a9171af:711:1002 0x0ff018b9e3b311e8c3aae5f9afc7ae3f46298e48:87:711
0x101d7e33be59359ee034b56cc1f1105325652e62:166:275 0x102c70a49cd9fd90f805b3afdd00ce1af834812a:16:711 0x10395656d4dff677735c5a5462b9c435ac4214aa:711:864
0x1043553c09751341549f68765dad7adbd4b4f01a:429:982 0x10538d0abd774db5ee099a120d19f4c5ca085598:149:731 0x10586f61fc8fa877a0955d8d60ef9cc949cd8ded:610:650
0x10593288484d478dbeedc609412f6681bfb003dc:489:610 0x105e6044e6150ef477d9873f091b7ef28558b6ae:509:711 0x10919dc84d61f2b4332328e6b771190b64745a4c:581:990
0x10944da084d6f90cf874d57340ebed28eb76fc45:262:711 0x10cac0ddf04dbb0d163032e2c8fa4b5e88a23bfe:366:1032 0x10dbabd9ba2bcee48a5c7e1d557700f61faf8665:396:455
0x10e8f2ed8cfc827fa2c6a8c7e935afe3226c62ad:692:1053 0x112262099c30e43e0de3804168c3001ce89704fd:159:969 0x11430805aec43c61609e4d3e4f2438a854ab169f:321:829
0x11659a752ac07452b9f139b897c917338e2dfb16:469:711 0x116964fa09187e5edee69d7a41aca3d66ffc89ca:159:371 0x116b7ee8bd04e052e289d692f633dc343beb144d:159:711
0x1176b55a690a13d25e2b1c064e876d6a5ef63daf:789:912 0x1186914a22f7a3a17d46e8db92b36027148d6193:455:1031 0x11b6e25bde461e6ccfbf98fd7f7212cf629313dc:42:711
0x11bb4659d4b813ac1637ea783a36cd3f589d8044:40:115 0x11f4aa238ac5dc00123b99b6410bdc9edd8101f1:711:894 0x120b19104d01c260b7f6e39d35609c95dc336237:139:1156
0x120b430a6170489027db8838a05fbc5fb5c17a82:171:1155 0x12137950fad05adbd60883f8cd976a71b7e64bfa:451:830 0x12292c47975f3d957bd7343adc04725fccbb70fb:252:711
0x124582a85663d73fcaa2e633dbde64e3f4433324:569:711 0x124f79238eb3f402582dc24d582f64addd29ae27:687:1127 0x12766620f5472c68ec0756639bb0599297cf5205:566:711
0x12990df4d0488764cfb31ef4bb85a9bf4fbb4c87:518:711 0x12b95926e122e308af440e168e1c65bcde97ebbf:397:721 0x12bc30948077512da98a9fbce642c39b0bb7d5c5:138:560
0x12cfcea22d9adc9ae9e990c87c0b7f98b6dcb40b:200:711 0x12d829efdfdc731f26d6e9c1e0127487a62bdde5:390:970 0x12dbecfb7a9bb73037521f26670b804f2a779ed2:412:1052
0x1306d9fe9da6b3542bd6f3f8a65b201b002387c8:508:1079 0x130c006994c62170b911bfaedb9eb36bf8021875:711:1098 0x1314aa452f036dff8565b2ef8ac5e1ccab58a7d7:697:711
0x131d2a9f2b8a368849afd9cdc5f84e79a1ee851f:171:388 0x1321a52975c83ffe7717c3d6663dc9cc5d3ac9fd:171:1140 0x1334b0e3f2788c226fa19069b3ac64f283417fd3:577:711
0x1356792980ce0de0ea927f6ebd620822ae0b039d:489:969 0x1357e7f7462b13bc7aed5e3c26702fc3221d0b50:508:557 0x137a5d285f6f917bd00f12ae9b4bd6b6cd8e327f:409:952
0x137cb2b4f99043cead0ad9f3c42f14c1c82a3ddb:115:1133 0x137d9b7d3e41a0c97e7dda1d8cea49024cfd84b3:711:723 0x138aca85e1e6186f1825ba9d761bcf2fe68ac6f3:436:711
0x138f36fb2491ad8b214f0192a3a1a50cc5398eab:508:989 0x13ad5c29bf198071a81a611297eae19cc5785d32:711:1062 0x13c29cb9205eab3aa7ac509f71540fd2179238d2:420:717
0x13d75905b1fef8c1c9ab00c8c96c841847d9a1fe:159:474 0x14006ba0d26a6a415a1c4410617a78bd91642d8e:321:1108 0x1404596b7667a8bdb302f22f212923168b8eb47a:224:543
0x14090296b97c8f4edaf548877b902e6472070175:272:338 0x141b139d8aacd1b87f7721932ed79e8c814b5db6:578:911 0x1424188987489b2c026d03a88ebae1f7897c701f:801:895
0x1437d0727aaf5ea32ef9fb72d56b5d454fd8e0c3:601:669 0x1439ca6371f727d2acd8b42fcc613245d2d1c5be:466:711 0x14410ecf5df902a15c7ac42a43ebaf3518566fc5:78:1129
0x1446186026f54783ade033a31f8723432e3bb455:264:720 0x145653194caa6d2ecdf068b98cbceb87f5ddf41b:48:171 0x145db0590f5a71e155b1a19b23eddf36040f16e6:935:1047
0x14670df546d791a8c35470f9e9672b6b3dc712c4:130:267 0x148a9e4fd3f8d8bc227289762d7c31e89ea1cfb2:233:321 0x149b2c629e652f2e89e11cd57e5d4d77ee166f9f:667:711
0x14a66e161a9ab3c66d4232e8683e876851768fa5:708:817 0x14c1407c6d7ae9ffbf49d1a9ae082ef44630fabc:711:853 0x14d83acbc1fb62f3682c758f825dd7cf9e6e6974:407:711
0x14dd82e4406b3e3b8db0725f456510b79f022783:57:149 0x14f07e0752192c8ba2e1d92dd71bdb710f46a0ef:159:952 0x14f428bdf6909ebc271624f2a093a1d51a1c2732:711:855
0x14f9d7aa992090f00d007d2bcc179021a59b6d48:925:1032 0x152008a19164a3101bbc66504c85c99752356780:688:731 0x152be7feba982d95f474b9b62689a7218d35d95f:711:865
0x154befd0a611630b808d6aaa43ba646107f72d2e:27:711 0x155172653e94a7e5f0e04126803dcb6896796fbb:159:711 0x155f436b7932b719d558a416968dc13083a203d6:264:745
0x1567fd36d9d707dd237184bb4f49cdab26e5b0db:521:711 0x15db9e45c1333e359c4c6ba982c597f4e94a5b20:321:427 0x15ea365460ece70f8f728fbb2896ea2d0cd325fb:276:711
0x15ee32d0f80e83cf207bf84d3bdf5d94f8e58391:711:1042 0x15f02a9c34f585940c1ec92e1c6f16c8ba1ecd83:935:1052 0x15f093e6b46974401a20f54599a8baa86eedcf0e:159:707
0x1603008c2fdc39a89b145b3453f68fe13945b1ae:711:984 0x1609ddfeb2ce00300cdfab05b76e32d679c2cf13:750:837 0x162abc7d434b1483694639af74415493d314208e:171:1108
0x163088ca79b196bac86295041e69536e9a3d9da4:711:1027 0x1667683746d0db0ff6a0197f8981e9e57063a43a:181:306 0x166e1697bbf254345c985286a1d2d32e58dc1fcf:508:568
0x168fed9531874cf1839a50fae962fb4e6a9ba7f1:473:859 0x1690d821dbc4855236e1cd5ff4b630f0ace1b4f9:500:711 0x169537f66aa217c92a866f4e39b92b2fc6036d50:259:394
0x16a4d916a1d727194560c962752dd838aec8ef2b:159:184 0x16aea546024236a104c968637c1ea28f8410b262:711:1141 0x16bce72020328a435dc6313e756fbb7ef335976e:10:711
0x16c7520639b42890c65fce3ed17186cb328d0597:115:130 0x16d3346647981bbeed0069bedb535fdc7e227fe8:711:765 0x16e3558b3a3512ecca937b6e55b4786a0ece201b:931:1032
0x16ee23829eef99147e6391596f50666e60f366fe:711:1084 0x16ef7f6c8252ea3da43df2c01b5b0ffa80ed07fa:159:908 0x1701b854351129e1f2c866773abc90e8e2b2abf9:176:922
0x1707d45f2078757cd6f542509ec53409c11ef9da:669:984 0x170fdffeaffc48c9b5a09a035e4b72ca8b486f4f:390:720 0x1711677ff222b3044d8da8c7324f1584095a7c39:711:1073
0x172b5674bdbcd2ac3a1c80b90092b06d169e6f33:321:348 0x174676cdd9c627edd78dbf5e2f28bdfadb2f896f:7:98 0x177c669640dbd65fab4a240f275864aa1ab757c8:165:171
0x177f5aa264f4f72612aa9bf7e94b89c73544c8cc:935:1153 0x1784ff969e236a0ed403c7b2ff9196fccb738627:159:961 0x178942706ec272748c94f3818cbc183da14c5453:550:711
0x178a8fab505d6c0c558596f00356d4407956dd18:321:468 0x17a679cff3008d4d8dc540bab52718bfb81a51e2:176:597 0x17bfa5ada5e565589ecc005a6639b1e62d91533d:39:795
0x17d76a970a7dfe5d8cfae68b495e30d2c818c443:159:257 0x17df312a823fcd01e1c1428b3153789abc40d5bb:455:926 0x17fc5c7dd81ca44a956d2643c85279ef6925dfab:711:730
0x183f380af655c35a7b010485f81be9df921b9a7f:202:711 0x1841e093753687fc17af758d54309db8758a991a:569:711 0x185adec7a0b198bb0383bc7abd53e08dabd20b5a:249:429
0x186dbdd8c1bed9245e3755f2003f4b64414a28a1:98:925 0x186ecfe10844c4606a57aaee9077871f70edea1a:356:566 0x187becf0363e58f2c7e2477116678de6f0651038:163:1027
0x188dc4fa22caacffbe352130258d2292310f2529:115:390 0x18a268041fd96628f8d3cf437e80110cf80f0d98:795:1152 0x18b3eb63c7b892663d2678239e3fde34cb2fe4f8:264:363
0x18cec08196cf4a512974f8a45efbe67702a2976b:158:949 0x18dd330e8419a1c9560da508554add509bd09ec7:711:810 0x18e9524b6903e8f6e687ac13960cbeac5419d5f5:711:1004
0x190149eb069a28a270083405ea328559e279c869:263:711 0x190a2439b49f333d77216f4149e0c5932c459e6d:55:508 0x1927693e1e27d2065f30a6e0f74bfdd989bd9597:264:806
0x193f299d20b153d03a9ce77d2799d54800f0f50b:490:711 0x195c2c37bde4ad0bfcdedb2b4949a7b5a1317b27:242:711 0x1967d1dfb3a1040937afc66f4f11c75717159d6c:727:1153
0x196b67bac62a7d3e6cb14f2963458d66aa77d971:166:1020 0x1970ab44c022136cbea50f64a0563b61c40ee41b:40:707 0x19940c41adf68c3015872c6a4840407533fb5dc4:159:178
0x199f04ed8a791a187888bbcba9034f9c911bbcd2:412:501 0x19aa6d2ae91857166d1b92a967897c4d1f0d876b:393:1150 0x19ae45a275d26ddadcc4e077998cc57815ccef1b:89:489
0x19b59d7b4196124aeadf8f95b48dce20ad29c1a3:29:911 0x19b664bdaf2dbc3e020dc6060688f8fd05d921be:711:1049 0x19bb45a7270177e303dee6eaa6f5ad700812ba98:192:711
0x19e531964f874e5aa0bf596ba4fbfad2e1741f66:204:300 0x19fc927fd1e2ed4bcbf4d8839c4d7c4609557975:443:711 0x1a1525b16c4abd03d8352c8ebdc4ad72cf81c114:264:487
0x1a2b07ddc5f1b88713dfa4f1fa58717af317e13a:636:711 0x1a2c0a303ae50174cfc8a39b19653d2e9fb407e2:709:893 0x1a4c56150503ba33e73f64514000492619a3b099:264:1107
0x1a555e085bd087e361d583d7abca1a2c0277bcca:321:394 0x1a55626cdfbf730843c3be3dbb1ec850623fc90a:0:711 0x1a62af21b8e0b0ccc190943eb1e58f19af2bc961:412:810
0x1ab10ffed5c0090b6fa85c60f9489016939f8ff1:176:468 0x1aba9655e953149341afb1f6517949ec59a36906:711:1059 0x1ac271fd138b4b0660e65dea6f49cb2fa87f1f86:399:911
0x1adc3cee25e9c5cc36ff2584743487ea322355c4:24:508 0x1ae4209d5e5992c2080b241275616812771c2a47:711:1000 0x1b10595eb7bd404c343ed7cc864f7c336979a8f4:101:139
0x1b22a305f3ef7e0812f7b2b4489f0310703395de:564:692 0x1b3596d5d88f79807fa55cedc53676d3d2baecd7:795:986 0x1b44097a47599ae24afab8e10ea0fd903cabd3af:195:508
0x1b58f59a145a62f8bb4e1d6a380972c09bba675b:249:711 0x1b62689e912a31fd4ad47d37844461aa84801ae7:192:289 0x1b72c8f22ffcaac69abfa3e7cb9d3f6bbf5d4e14:390:532
0x1b88672b70bb639f13d808816696b8697ffb6271:393:692 0x1bd1d6e9169c5b9112f76ac8c3237ef52e591fed:390:937 0x1be6eed5c664243e84c2a67fbb1a6e52e2c81681:384:386
0x1bf84e0229a752d34c08d78aa6e192c38e3f647a:339:711 0x1c1156d60e652ea8f84667a0b343f2f6129d71f7:496:508 0x1c120724dd04f541bc95b475b1accd2311b519d2:502:830
0x1c16dfa65b16b3ed06cb483838d0deeabb93e9cb:711:798 0x1c1a8188897109bc20fcb9b0c96ba135ee0de747:159:699 0x1c2f664c86632a8105e57aad6456642b8e0ce133:412:877
0x1c6cb8069c21f5dda099bb8d6930b433fd8e1f44:326:1032 0x1c88f7264cd7b52a6c0c5e4f8c37dc6d338c92bc:711:717 0x1c8e7c4bfb6489f05b99bacbd1857dd4e4973aa0:115:818
0x1ca4e01690858390e64e3bc82fa684ca06853a33:614:711 0x1cbc2a8c6b1465fe3f98bb3ada98796ba198a9e3:264:892 0x1ccd60ef1d523b1cffbc1c1e622e8ff377da4c57:506:508
0x1ce0042dfef467483d460a5b38a97824addbfce4:678:727 0x1cf3e2a5dc1554f57a750c72ed4dcb671250cdeb:439:560 0x1cfc38492c0bca411343461027832ed22a60cb49:148:264
0x1d11ac1e213e37ad5f53267a509f3ce002f73e59:711:915 0x1d1448531fe47972dc5d0008210047657635843f:474:711 0x1d1b9d7e01a3c6cb19d16e7916d6bc87b7345435:662:711
0x1d27935c41260ddf8143dedb93bb632b14ee2092:41:872 0x1d2b8b122540bc651e82324f3ddf360da9f581f6:500:560 0x1d2eaa8ab182e88c6969d24a2d32c8a9f5d69fd8:449:711
0x1d375153488a30da224f8588e0d0b5be6fa4d1c7:387:412 0x1d3e8cddceb2e3dec6799e683416cc805fb7d726:521:771 0x1d4b0cef4419f6478c433da6755f44100b57dac0:711:850
0x1d61dfcc63b831d81f233ebb0aae247486e43b40:128:711 0x1d7ebe7362fa6d1ee8b4846747ad5a9c762059dd:264:983 0x1d968756e28474e46016552a5be2312319f299b5:527:949
0x1dafc9214e5890de9b53d28263162693c283093a:159:692 0x1db08c968fced41b867fbfc86b556f7b375d27c3:711:779 0x1db1a47e0a6d13cd36b3ea4387f45dd198407019:159:350
0x1db79234f8da3e870d527dd01f2f2cc30f597911:711:860 0x1dc258ef17bf32ad73c17cb3620cbc0cca0953f8:159:1020 0x1dc7ee4932f9be575243ea12a8bd48714e54ed31:224:1115
0x1dd54cfdcb22d433dea4041ead350833ac6b23f8:858:925 0x1df971012a9ed18d846e364a0adf78b37c291aac:235:543 0x1dfef1894bfc65661fc190994ac30b06bf8a6466:26:727
0x1dff92dddc5086cebee68cd64e54b528262f5a77:699:807 0x1dffa673f0734bc439906c443d797b210306e541:142:264 0x1e12bad307cde9ccce009625f7bb46ac186bacb1:219:925
0x1e28e475cc07a5be377a2946283a13db7d2a70c9:711:720 0x1e38e95fedcf1cd6d20a7d8d2ce475d38c92af59:711:1056 0x1e3e6d6f5190c23d9ed9071c36b39590fe067009:51:412
0x1e46b1ce053deba488e8b1928b4c9296356a54ab:384:396 0x1e77fc0369102e788ce9a08d0b4f49c176ce00a6:8:394 0x1e858bd6dcdf0a495083da5e6f5f471a390ef377:174:711
0x1e8982f88cb8e382c6b4d4e84d6d40bf0c74ec1c:162:560 0x1e9992e11356b6b8f7369da2506942904e865d68:159:725 0x1e9bb47a08d743ea2c146c7cf8a17211084238b2:593:699
0x1ed495db92e3a34189e15087bf120ffa74fdebe6:711:880 0x1ed5a7efdfcca636b2c1bee3674c928fa1d47669:935:1089 0x1ed92cd99b849b2a3f37682c640ff5058e01b3ca:543:1069
0x1ee50c3c254f14ce67ec738ef02b8f2a9f9818b1:264:758 0x1ee5ae5e7ce7a1e56ce6a887897ff3838fc8feae:618:921 0x1ef75b2c855cf6ace7390ca27e685e7da2d04c67:268:711
0x1f04d0c40bc20e394865510de468903b297c4475:159:198 0x1f20fe7d5d91a35264747735dc3b576ba5c26aeb:70:115 0x1f22186dc78a9c3ea6b44fd792171a2c002e1bb7:72:711
0x1f2ec106937c9e0ee9ef39cb6d01e70af8606c79:431:711 0x1f2f34ba65f41381f21989ae3731bd92ab64bacf:561:711 0x1f32f6bddb2231f2c0fb19e052d068636dd642e2:711:1148
0x1f4de8f187e6b63395c5849291cbbe464b33a1e8:264:1065 0x1f4fcb768f6d48c24a8b27d0dbd3d83a3e3aac33:264:1111 0x1f52104f166767d3519baa43745b9c2b7a0e1440:412:498
0x1f6dfda173b25f018ff590e157a5c2f99edf4d4b:217:977 0x1faa1cd7828ee8b65d44d4df71f83ee93be4a963:159:468 0x1fcc466a6da9a39aa44ecf630f54f1a88da673b0:163:370
0x1fcdfc83f62eaa09cbd9ed0a09f4b2c66e791f24:159:835 0x1fdaa2430f0dcb39a2ff8e3f412bfb41f59c789e:576:711 0x1ff00df3c6443268d857c0fa98be199dcc112351:711:766
0x200f9df4eb51e77d7944cc8df189e0609b5aed05:76:897 0x20335bc5edbee6b250f49d9a3e72e065e9fc8ccf:823:1115 0x203b49f591feaf0fc4645b61d15a6d7c19fe21cc:25:911
0x203ba682c764544e826bc5a38929efe520ae60e0:139:711 0x204bb189abcf798287e57849e0cf91cfa24a4b40:436:711 0x2057a910054df5510d54cf8e790d7cd6c36a30d7:600:650
0x2070ba8d27eaa068a9b63ea67318c313afd83e8d:158:159 0x2078668077186c796586a3b9d1e643b70b937284:720:789 0x2078dee5a799907f3a1d3b4a01e4994a07ae93bd:508:970
0x208a94040bb0a8f4599090c68648e251ab7389e7:911:978 0x20b8704b1bdf33394609ba2c665e8ddcefa53b59:318:682 0x20c1ebeb7d509e4e4d4fc61a1e357988d0d74234:711:986
0x20c310f62e9a5dec34b953c8066e4ed762a60044:711:956 0x20c571dd3819b382a559e7d9bad4c61fbe727617:249:935 0x20db28566e1813ec4c02c8111ab34b7efedb17c9:598:711
0x20e9f852c29e463cf9a93b3af74734c099734b28:194:508 0x210323f7e7670d2d594da4bdf9d9d7f515e1f5ed:489:524 0x212d520645d9a2a3745852b86d3b0b3bf42e66ff:176:1103
0x212e55a884223d0ddf9967ecd69f21ae3ea3fd74:223:711 0x212f04b61c3d44607ecd73fa30fe9a519ba4434b:631:711 0x213644ac832065f82183dcf01f2945746731385b:507:508
0x214a1f50f9eb52745b01968b9b0d74301fbf1dd5:789:974 0x214c040b388466afd9b12bcbd310968b18bedfbf:733:1032 0x2157cb707f49cbab4558af977129946ff68f3923:508:510
0x215afcea0524d99950217ed9ff6f37b15ddbc1b6:601:711 0x215c8e6a7406a24f3d7535701418d211495fb1cb:711:1009 0x2165662a555412396ebe92c409f869201995d9dd:196:711
0x216f801b3f38f2d571c8ce432ab396cdb767dce9:506:711 0x217a23fde2c671117e78f8ccf36ca1eb58001a18:176:914 0x21b843890db25ed5baa5dcf2de301a161e4d91e0:502:638
0x21baa81474ef4b0a86f064158003cffcf7fb09bf:529:560 0x21c43859b8841d03eb16be4b66158b422433d61d:711:1043 0x21cd5749fe8006f164c8758c24d00670ba5045c5:191:1014
0x21dc7eb82197462abb6259a4cd3efd7c9bb1350b:396:798 0x21dd3fdad87f14aef84ac4f2c782b4de4610c97e:78:950 0x21df6234fd22baf3685621d7818355255344e380:159:991
0x21e2608263681a1c547aedbf2af3161d5d0d98c7:379:508 0x21e4d9dfb30b097316de38ea49c68776c9735329:48:711 0x21f449ccc122af5d8c8faf45031d575487a8ca20:339:473
0x2202740801dedad8662e83b17042bbb2112203b3:149:602 0x2207e28892255b420aabe7a31ba2cf3404a43813:508:1121 0x221b35dfb6b31270deee691749d6a29d47811e95:692:881
0x221d2f04f029aa6bbd173c08c71837d4c2443bcc:130:622 0x222a1cb055e5d83410e65c94ce85a658f36f1855:711:776 0x222e1cdaed47001f819499b16461eb97efd0f3b2:78:451
0x225cefe44ab6c5345a271ae0b547315fe726f865:1010:1032 0x225d7cc2419015c91a638eac2ba77199cde7b159:170:711 0x22726d8ef7fb2d8bcdb6a5904a873df0739a15e0:171:317
0x227281b57fc779ca7e1a4045b5b13af2c086789a:711:1012 0x2276c838a2c5d0383ecd4c955a7a59d94b8dc6ba:684:911 0x227917edf7e9cc0e7f93b795484f5b92dff3dd1f:344:711
0x2280098951b2d0552034f2da72bdd5557b716f19:172:711 0x22810bcc8c8e7e451baf89cffdf97cffb50cc2a9:176:990 0x22ac7b5924d72bf5c5494d7c25b22c958ac76061:711:833
0x22d04f3d801a2f30fe2874b3b2e5215ffdcb9e9e:838:936 0x22d758c7b95f55eeb3d85053cbb710a1adf28338:130:601 0x22e281c9f1072f3327206c257c62aff0ac86fa92:641:711
0x22f67780e553d5329cf7e07c8b1e6ce6e80909c9:159:891 0x230387c86fd6996cae1acb4a32ac535b1bc46303:601:622 0x231a0ea28eb4a308820c0cdcc0aae6d189fcfed8:542:711
0x234d0bc9810f5dec879bb10fbb0a8de33824b7f6:711:1014 0x235f5c2ba6d96d4fd95f69c0662893aa57633cdb:289:1027 0x23ad5208c5f919c90f079b6ea1e5cc3135eee264:78:267
0x23c987ee8695c4d07b43974c5225e4d07e080546:455:517 0x23dd359f4dbe7c02dc55ce49b835dcf092672d16:301:911 0x240304f36ebfcad2bd661065000b62577d98c5ed:905:1032
0x24060c5929fadc27d0411db0435914c722d25e2e:230:935 0x2413819b50dc15ccc8cc6ff9db95b6f1187b03b6:521:963 0x241aac0e814da639501d53e213f23830bd2d45ae:353:817
0x24327cb002d6e6ca8fc96e77074dd2468c8da3cb:307:711 0x2435113900a31a8e7c91be987632bcc1ee462864:585:711 0x243cff90bd700a07747cc05df25fc9a27f705c8e:176:669
0x2440a58767d705f57ca89475715654ea9736c144:636:711 0x24491f32ed8049d23e124c78e2ac88a06aa747dc:171:883 0x24642af8646dce6e0671be6f0aa28be8a46eaf15:361:817
0x24779305d52b318767e76557d5a736ee705d767b:711:832 0x2491574f78410460ab6b1e9b39b21ce3bcfb69e8:661:711 0x249a1171791269eedd2854f6b860301a95f4a50f:711:1018
0x24a09c1b794d322a1a3e9817b447d0a3b0665fbc:159:347 0x24b091a65acecab453c64343c68454b587bcf491:159:231 0x24d07ec3d1576e6a2c32fa471531780d8d298847:159:246
0x24db05a8ac65561f0838da2ea3851522fbdc4626:364:935 0x24de38da65b92599c4aef3c119866fd95a40db1e:711:849 0x24e1897f41bd01bc8b376c1cfe83fc240038a6e1:508:556
0x24e517d5b07cbe0666bd9a0e532b4cf2b68d3695:159:551 0x24f37b0af8519554933a984c611b7c55d3307004:711:1065 0x24fa1ccefbcd9b3822d926f9acd3f781951ead76:171:539
0x25033b8044ae5e72a153497bfa8047b579e8b05b:711:968 0x2530dd69a9fb9554a6220aa795433a95fddfd158:101:711 0x253abbfc6a217872b0e6e7693d3493bf0ce4cf2b:544:711
0x255545ab5967591f0d92027543d806fff7ce9835:709:711 0x25562d779880f984cc86ed6b383b01882cb40b03:656:935 0x256bfdfe0143ef25d32727821abacaddbe715e5b:166:711
0x2573c8c0f3c803eb61e3b7ead11adc40e54d84ff:711:977 0x25b4a2e1d41868d234ec8db94896d0ea2ffb0009:711:871 0x25b52aa24f571c959400627a25ac6c7f3a2c05cc:809:898
0x25f5f7e6418ebbdca935f906b05a96525553b46f:20:455 0x25fadd01cc2cc4888b7e0ef23f611493a42578cb:159:225 0x26086cbf0fd608b907ba575a1cffefff3ecfaab9:873:1032
0x2609a373b616f303f241b17733b5f06260a6f17f:181:637 0x260dd5ca84920a1ff0ca8ebec4599fa2217f91c1:412:1117 0x260edaffab9a599315574de971092cd78ef6b97f:650:966
0x2622a7e3626fe39293f6ad3a5babe3103435c4f0:434:711 0x262c80da9ed8152541a4d77797ba82869d6a0694:29:264 0x2650d3bf6683b10ee6629e2d99992686adc83cda:96:264
0x2654cb5c5715ed164155225647176964a9e8d1e7:159:777 0x2672a2b05db6eded289b0ef9afc985b3423ab2db:609:692 0x26803bbd7d0a2632b3adba6431e7085705e2e560:144:412
0x26a1b6517ab7c6f81a6d01d9f82772803ce0789e:159:881 0x26af1b55b0b0fe29da1f5a4cef9787de13d5fe16:530:731 0x26d8462061ed866b00db0bb5a4bd5310aa81fa92:321:523
0x26f155af7606c47e04f9f65bd886bdf8210f279a:75:264 0x26f415b8f4f48f15ed3d94816ff2ad169d98c47b:30:264 0x270573704cbf4159e33f55a2b0b9c871e9c52732:652:969
0x270f28021be0757bcc05d752a3e07d4fa1c66b86:394:870 0x27199044496721625688b6eec1b9196165cff786:635:1157 0x271f312c864c155a7f0f7cd411002079dc54732f:158:768
0x272372543b27db73233436864b0e0bc05d98fbf6:711:1037 0x2724a86331286beb8e04bb5eebb8c5d7ee5e4b17:455:1153 0x2729acba801e056d1fff24c5d734a21642d6bed2:711:958
0x272ce967ba021d4bdb80279c485d35d2c8fb7cde:264:265 0x2736f275c4814b6fa9023e09772bbf6e68c63acd:286:711 0x27450adce30a53765b03073baa417fc26de4d2a1:264:268
0x2755b93e019e77b49c4510d784b1b9050bb49e1d:692:1153 0x27650577567c3922a024781de8919ac02e7a6c29:817:868 0x2781c265be2b1d3c79f9eaa05e6ee036151ab648:692:921
0x278c56c8dba48efd1543d6aad114b6251ac316f5:4:711 0x27ab90a9b3d517feacb4da2649164482761a568a:495:1114 0x27e55f47c208a30f05ee0003719ba546a2a16bca:473:893
0x27f6e18ac72447c58641ac899fb28f29b7255a13:402:711 0x28063d0592507645cd733b4b839c6cf52bc29c2f:455:1107 0x28141f3ddb556db5e9a3b9cfea98bf62d383df33:307:508
0x2833afa4f4822e62fce8ee7991830d9a427c1625:878:1057 0x283fefaa52d301ccd6c090b296e7470bb74daee3:575:711 0x284a7654b90d3c2e217b6da9fac010e6c4b54610:427:711
0x2850e1ef52730fa72ccfa1ec50d75a2dd5f97ffc:526:818 0x285d5b3c826700e9c3bb5275bfe757ace935bf94:711:1117 0x2874608bd1fec00d1f82e315be33aa83aecb40a1:139:544
0x287d67731fd2a758dcb18a631af9cdb1be56ac78:898:1127 0x288043269b4e623e43e65e71eb8c2fff561c0f81:321:573 0x28a332f2a7f240402a7a0bb1cb81cf9ab03201cf:500:744
0x28a7cedae5d948a70a6cad9728deb4c9fd373591:508:995 0x28a9563f8b48ef9bc7f1746991bdfa61d5bba5b7:515:711 0x28ab1f0613644e53910044053be3e5170fa380b1:264:736
0x28b5de8b109bd99628f21f1cd1f9033dd0219aa2:727:1027 0x28c2abd9eaaad9e548035c523b00052ce007805d:711:787 0x28d8c183d2e88c6ba9e15ea79391f1161248ca05:264:1000
0x28db5cf3a93283014c61321ad788735c90eb87d3:455:912 0x28fa328fd9f0a20b037c15a94b56438786d2bd06:508:655 0x28fb80e84ad88587f468b3cc8ff27e6a441caa97:130:441
0x291472b823b5b762ad8855909a07375ef4e85d3d:918:1043 0x292adc626701269af1fb4d78de060a09477fab27:590:711 0x29310890914a4b94483205d99189f81c6178cce7:543:711
0x2943254cd1b9afcf96cf26365358d842e83e40cc:78:778 0x295c564057788d6091e48affc2a190105856116c:264:606 0x295d77a29d8bebe7a18ba4709d5a6eaa29f04de3:159:288
0x297620813f4edb1d079864fda72822d6ed12d880:321:657 0x29bdf3f76d93eb4fb01953479a5b9440855309a7:305:711 0x29d23678961b53cebab6d98f3b5393af77eee3e3:711:914
0x29d66d5900eb0d629e1e6946195520065a6c5aee:7:711 0x29dfbcad271f89b4cada69bb0e5f337c4762f947:711:830 0x29fd7f23396c0123a240b27d1e2a756e47120bb2:858:1091
0x2a013e09e5269d9589cd1e2fb81f71b161dcdbf6:650:955 0x2a127c84ba9ada72a5c201b7b97e03445afff2d5:23:711 0x2a12b3c274c6edaca7b1e351c735c8cc88b06d26:490:711
0x2a160e76f3008e7fa2245a02bc358cc6bc01d1d3:522:1032 0x2a23bd51426838d4a55bc276dfe21359adcb3f42:159:805 0x2a40d1c868ba83df00446748e1ec65ad2990ced9:159:828
0x2a8f6137ba7749560bb9e84b36cb2ac9536d9e88:107:711 0x2a90ef0ada420047dba18152b939f803ba4d27cd:511:682 0x2a9532a7d64f21cde5bd11b8104efa8b2d50a928:264:496
0x2a9e3770d4f08b92a00c09b9885fb49e6eb3d94a:665:711 0x2ab8a69353a9460dabf8ac3a51a771cceaa2fb81:144:789 0x2abfd7698d142d1d8699466301f061e1b3fe8967:115:795
0x2adcf714f4ad256d181b4aac68c5edff6e75e2bc:149:830 0x2ade4f9422ac2e793ba85b603fd83fe0afd65fe1:326:893 0x2afac228c72b70fb69b38122feb0cb2e873c2f8d:321:1066
0x2b0074bc68b68057a3b367775556193ef68bd37b:30:508 0x2b36004c8fb856ea74c98a2d8c53f6b01cf05191:264:525 0x2b557b543f47e6ab0aceae3906fb9a8e5f45c4c5:650:949
0x2b5eb8ae1d67504edfface9d2d5f50253e9a7a01:159:596 0x2b615f213769719d233ad8d9e166696daa34883b:692:876 0x2b6591e762fb8ed10571e3494bdb8c6f9bbfec1f:666:731
0x2b6a1fdadd9b1d0b15d05895f537c67fa6d48fd2:9:159 0x2b745f2556bafe2e1ed3e7686d013c4623955bd3:159:176 0x2b74ea12954760cf561743bbb463fb4cc1f28935:789:1023
0x2b9657745836d8ee2b7f3cee52a4fa1c4d38b3a1:949:1009 0x2b969c7f552d12f2e84d1c83808b26845e8c35ac:711:1135 0x2ba767ec413a1b915c8f00dc1f1ec674ff6d1715:949:1027
0x2bafdea16d5072eb75b1594b21d75239fa61320b:265:711 0x2bbe60045fc46a5e1dd8b0b27ce43d65eb0bd893:78:700 0x2bd34244b3402ab4bc47433a72de316e80eca9d6:619:1127
0x2bf25adb1f1c7bf4e6ed95ec162b0c8a49fbf211:541:711 0x2c17dcf5ae5dda2db1495efbdc374828b0204fbe:476:958 0x2c24ec6a39ef59322256336a81b066bfffd6fded:218:711
0x2c2b1c4f0a74fc54d24a7891d994b842a5b8c025:342:789 0x2c307a7b82a1308b242673bcbe64fe929637005d:149:290 0x2c432f51105c9b270238f70951a4c66540334957:171:908
0x2c5d2354bf2c9c1033c5ec9bbae81b83465c20b9:560:711 0x2c81e7b8ba66a869d7ac0a9839558a37aee16a25:80:711 0x2c975cd2a632a43cc058c4d1cd03bd7b9b8a931d:311:711
0x2ca89088cf44009df67f37ac94cd08dcdb180b4c:349:508 0x2cb1bc1ab3ac4211079a701b3f01e488731d7963:162:171 0x2cc3bd5b0fd5cf8d624be39d33db15d5cc491b32:267:390
0x2ccadb84ffdee54b32a07166ed9c0f2aac58bcbe:225:425 0x2cd200d73ae4e8bea7202f307e4dc251215d8d81:46:176 0x2ce9d1c02215a7d365cf02920818d4ee28363061:163:513
0x2cf862ec3d1ac62b0822be4994d8e23161d57231:321:789 0x2cfac4860c6be2a2bfb8a0de7b403463a9b6b0d3:159:1069 0x2d348378fa2e5c581652b5dc711211dfea796fd7:394:469
0x2d3574bc9fbe438c27751963eed7aa1c9ce12428:662:739 0x2d4e35dd7b2dd7356f9c63679b63762d629f660c:455:704 0x2d56dc2dbd4bfe83cb986d73701a859c22c46d9b:795:1107
0x2d5c73b6d5278a0ca9d56214b7fbf6a5b26f4851:650:711 0x2d60f788dcd068d2c15a5e1d15057ad2d99215ea:550:727 0x2d67f311037cdd0a767945a650bb32f2758fe831:54:711
0x2d75966ca6db6680916782b773b100c6c7deb791:625:711 0x2d771f886c7ce51353a5e43bdbf5258aeb82d7f5:429:1117 0x2daab0dff460773e8590d1c191fdfb96643cf1af:711:1148
0x2db59cf030be533900678b1c8a16961068c3dc98:39:1032 0x2db98c28d13f87fbaf222926f8cf14ae7445b073:893:955 0x2dbd87a8a1d969b74c5bdf49d66d3224ea9254d5:81:717
0x2dc721da0fa39b59fa7e6e73d9229987ff6f207b:429:1015 0x2dcf7d837a94e356aec3986eaeefca9b6f47867d:210:412 0x2ddc5054b45381ab07090b4504e7b6512c4313f9:711:823
0x2de4d07a9b10f6473c68a32a5eef9e94920f77f3:711:728 0x2debd1959de5e2000153fc78f3a30edd3e835ed7:935:1124 0x2e004fef607ea4ad240a40109af8f3e79c1e13ee:935:972
0x2e2a603a35bff3c3e6a21a289dfd5144d921d3a0:626:711 0x2e2a7986a7e1bb5887894f230769b120870e8053:617:894 0x2e3850c4ac2d82d287e771e67bca36db9818383b:71:795
0x2e3eaab4b7a8c4ac018b3e9fdc49c8e3bacd8e25:388:711 0x2e53441e60844622be2ec6c3f666f5df5c6ab087:171:692 0x2e694dda84c839ec872a20c273ddc0980061e000:710:1032
0x2e9dc65665c453ea7d5f5439d126560ca2862677:711:1011 0x2ea60f0985cb7742d0e8762e721da4e4d3a08466:711:1040 0x2eac29f2c8b038b8cb82cabbaf87c637eba90da6:711:1043
0x2ebac05d30a24196ec427855cb8c03fd9a48cfe4:176:692 0x2ec083021a10bab5d8ad012dde0bb7dbe7bc4825:57:192 0x2ed3a4f62e6587a0b603e4b86caf48ebfed1aae5:163:386
0x2edc4894baba6ba6cbce0368255b308d983f3106:58:711 0x2f24f9724baabf2caadd7fc01399e6876ad8b97f:225:1091 0x2f30704275c38669aa5109f34d4e09dfa407430f:159:682
0x2f600c69c4e35011b94b518192413201ae41c4be:711:714 0x2f71990208633721c6e575cb68007018ece9f48a:471:543 0x2f79812b881af3f3cfb2139292bc80ff72e94fab:412:694
0x2f7d878cdadbdd39fd2f4b6f857e82c9bcbc0251:412:976 0x2f819ae179a9f095bafd9bfbbe1a753ef5a09da8:632:717 0x2f91b4bedf7d8eec57e4cdf33eb122690be08f21:692:1119
0x2f9f2cfe90d17681bdd37b9d4164f68de59f4beb:1006:1032 0x2fa39cd4cfb41880187f12d4062767f5a35d41d6:255:711 0x2fca850db734704083947e4475545e3b189b1f7d:171:869
0x2fd8ef5257f134d81eb858b8bd4f9d77db7d9a59:479:711 0x2fdec17bf7e4c63ea83d436bc52db89a7cd33017:711:712 0x30175b67b3951d689e7156c5d60a4a59f99c313d:337:695
0x3044669294f09d9dd65d7d918640089668ca73f5:455:624 0x30468509bc6dead90127c1887ad55c1ddc6ca223:818:1025 0x305356dec54ca0eef1716a56eca27e6ec8453d62:448:455
0x306fd93fe532426f4e810365832c0eaccf232f80:393:605 0x3088b6178385805c41113e9b0573a426da621be1:731:768 0x30a3ab6093a942deece0eee52bde4e0fa1fb3879:593:711
0x3120e3e7f6ac452c51a9513f778a8d3fce32c0bd:118:727 0x3137b85fd2784c198ca975f118459032d822fa68:692:974 0x316f46297a4c5b4f534413b8a7efbdd2534ae3db:412:566
0x31875e5a5c545bf08a7d1177f78876e2165057b4:711:837 0x318935a103624ec1fa2fccd5a4556111bbd64729:394:711 0x318e45fbb0218e442db9d6732ca5209f7d671095:138:659
0x31980f6b1c772569a5d1e2b328856e34c9a1cfc2:189:473 0x31b14321ad4ab62d0d1fbe120f9a0f4b91df3ad8:358:980 0x31b5b50cb7836af46b35248dbf2a3741288d5556:579:711
0x31ef9a41500e6bd18524404ac9c5b88d04aa924e:711:974 0x31f08cc85bdb5fe65458e8801b60cf89e9e04285:455:1027 0x31f90c66b0b4421a35eb8811e1981c9615a92998:171:534
0x32020eb2eb436851a02363147168b781468d5cd8:176:800 0x322df7921f28f1146cdf62afdac0d6bc0ab80711:48:711 0x32463bee0e368e2899e2917688daf5ca2126fcc2:264:495
0x325142e404719c9c858785f4f97c1ee41c16a6fc:186:711 0x325cf87169a335bc17e8f083c84e0cbc1b3f8a1f:264:1142 0x32844a351062ab7581d5fc705e5ecd1df4551570:471:711
0x329475bfcb0b788c36f50b081c44400e0f47f4f6:574:692 0x329786fb105dff65e6e675d660cbb05fb4522bda:700:893 0x32c84f0a07388161411b8c10cc58eed3f2c0c49a:468:881
0x32dc3e74e23dd3f3249901219658be38525039a0:225:1091 0x32dd116e2513287aa8c4667aec3bf834b4213709:744:950 0x32e9d057dc44928845a8be6d3ba3d3422390955c:471:911
0x32ff2566cf773b82527fb0003ad2ab2979a19b74:711:755 0x33025d2af0e28540a5dd885417566bfa1925e051:911:1051 0x33055b5f54ef76f9412535c1bf3d900cafe0dfce:247:711
0x3306ee29811edd1765f63e048a45d08161c7adb5:629:731 0x331c56bf4fc5294907e8cc368b0e3beba28eae2e:106:264 0x332c7754a2bbc862fedea49afcb0bead46b33af3:711:937
0x333502d557a40fec45350bef9c07f9c53244559a:115:711 0x3346a06422fcd80963cc3d588712e1570372209c:214:264 0x334868582cc6e105ff66766096e0fc94cb3f0382:176:833
0x335b589809a0ff608017ce5c55d699626296d824:711:1048 0x335f70d92d0acad44412ea46c743992fc4b0e743:94:650 0x336892885b6d6850901bfd33aa2dfb602825a2fd:149:560
0x3369e09241a15c6c98ccf23351af49398bbac1c7:271:935 0x33835cb4e39c18dcfdf266b20a005055afe810bd:881:990 0x3388eba90ec298f19612386284a5d9697746ade9:159:923
0x3393530b68d3218a0de95cd361eefa2477087ba4:487:711 0x33a0855b5c6f3c7c4ce996c478dd7e4448921442:163:711 0x33b44f93c335ee166e80d2829b5e125603cdd1a8:650:725
0x33b4c90b3592216f33075a5d0104efa2a7a63171:188:1138 0x33f29518db44363c86e47e6a3b0929d29576b279:711:973 0x3407509b67f769383618420824b94563268b2beb:705:711
0x341f9535cfa3a4585ef70be430d1b22e2f2003fa:159:599 0x34243b6878cb49530b2b647f38aa26623dab2509:711:792 0x342a8612db2bd4e06bf9015db242a76cdec8cf0c:457:650
0x343de5a5d3805c9b817fc187742633b880cb2e0c:678:797 0x34404af927c93af2783d86ab6afb2c931fe38aaa:477:711 0x34646f1678bb7ddfb650f25eb9312e661f28de54:176:679
0x3465e8fce08ccb7b7c312bbd53bf8b443c5fa6e2:650:670 0x346a1657fb0eea4b8c1073bdf35dd94f5834f682:591:711 0x348885d9d02767b1f65443b4532ceb54e38c7134:264:491
0x348bbcba50ac59986a15c40dc2104e16ad12e92a:460:711 0x349180e18926a5d16ffedf905e0f7d578b04746d:551:711 0x349ee4c247184942024086da7c32229d3437d6a6:595:731
0x34a5d555570e6dd0530414c1c76eb57e9d9830b3:281:711 0x34a9999cdb6f511bd7d61e7fbbb2651d0a9a98df:325:711 0x34ac84faf7c9ed45aa0276809ab34f44c02a3cce:350:711
0x34af4e7ab3e017e8d9a005bf49f20f5ea1ea9b56:789:1032 0x34c025e82a9d4321960a4e13ca85e7e788c9da24:485:711 0x34d446b001e1d69047b198921516438dd9541d20:711:747
0x34f1d0b963c43cc30ea6b16014bd542ccdfdce7f:778:1043 0x3507e5737e2d8fc28a18dad4ab4d8696bc4f024a:264:537 0x3513ebea7b0687b7e1207cc6a29b67c51c9a3e19:67:711
0x351b6a15718dfa328b676bbc3a9241c985cf9097:500:711 0x352a9920154cb50858c1af576ec0c86c30e7bcc1:176:955 0x3538095decba6f2b2c353e83cf77cfb0999c115b:538:711
0x353f2b6089778bee441d20de595b3dea371ffa06:171:625 0x35411b0f8a92b451fbff406183a712a857d12430:159:1080 0x3559eb552e10405cedb977316e05b19b1fca9b1e:159:473
0x3565793aa821bb8412a2834b26ba43f003b0b552:192:1114 0x3577d4c7115064b05686a3266b1dcd852cf60667:289:513 0x357c10769545b4751c33d18e0ef4a50faef1722b:711:1114
0x357feeb0dfdeb4ef93984392472eba461f7854ad:181:610 0x3586136d1e739e5dffff03cebad6488395c520d1:326:866 0x35bb1b2270c2b663f616f8e243fb55867be94313:264:865
0x35bd6371c072ec6426fd4d51b6e1145bf86ca62c:9:711 0x35dd9bab135591b595bfc99d7fd8a3e2be78c53e:351:711 0x35f5a253af1e7ff4a02f7efe34a1dbb62b61d7ca:157:159
0x35fecef6d79e5b64195480079d2f537ba830fec2:508:720 0x3603e77b8c347a8edc49de5ba171c5019a11bdf3:264:1008 0x3607ae4f3e16c5a8f0381e4f1070a1b7b6c32c94:264:357
0x3622ad3fe571384c82ad7b19e852adeb8e9c9e67:161:321 0x36254ac909c5ce6346325ab2c4dbac3dbfe23d3d:95:415 0x365ef5cc12948cc01232d3e85f927c86dcf3ba8d:192:224
0x3661462aaf450bccf6de86e63f842f5d09b0b5d1:171:461 0x36670afbba905742c195ac09dd88b7d85049fe38:264:366 0x3674155405458cf2f2ff21ea3d50fbf8fdb854b6:733:872
0x3678d1a77a78c068d4358f7a503f6d69ee5241f4:204:711 0x367a9b6a651233bdf34f6f8bfa4484bbadc3511d:109:412 0x369d9f5de40b2f21dbfdc24a9ce5971b6c64cbb6:114:1032
0x36aa4edfde9b604c50dc138657646aed8e0628bc:346:711 0x36c94413ad67b4b2babaee35cab4a65a5848b8e1:321:928 0x36d26c73725c68c3b08ab212c69062ea66db0c63:405:711
0x36ee02b1750028fb9cbf489e77add63dd6d999dd:195:911 0x36f6644d3788b276e3703efc36408e01a5b5f8d4:378:1014 0x370bc676efc7b774df3073151afe98bb8c2519f2:628:911
0x371014f8f5c050bfea2874af1572134d2b1a2d7f:893:1072 0x373b2e5e329b288a373e888ce380c9cd83bf8b89:351:897 0x37438fe6b6578861cd7c71c1cbb884adfaa01049:314:817
0x37558ac44f59549ec718d5157a2ddef400a4637f:249:412 0x3756a6d93311f6510906584a41d5639d30aae5af:159:729 0x377ea715460d81222efdefa5e04c7361e5490903:478:798
0x37843105c37b6940c9431420e8a591f3812e1586:389:1114 0x378a773c155f03be5ef90e8688dc9c62af0a0ac1:27:669 0x37953e8088d52339ad1a148c73c1f27f0a31c6b5:429:539
0x37a2e9da721e915af0364f0f27e0978235823dea:139:532 0x37b183fddba986e329a147cc197a3f2a00eaf985:133:711 0x37bd234e5e19d7f53eccad5d2f19afa760ef8f20:711:899
0x37c34bcca1d75c6c4b921b02384b0439c264f838:159:903 0x37c62cf5952d44a3225671e9bde59e8758a53b42:42:394 0x37c6e563f8810262c577fb6a0f8205845ddbcf39:264:294
0x37d1ceb158d73472bb28564bf9e70ff8f7409025:159:834 0x37d6cf74a103f4510905e142bf63c5906642e58b:508:1129 0x37f1ac48b02d399723cbcfcfa857022e11738025:176:952
0x37fa84b5c62319f37c1f7dbca530916004de868b:258:1032 0x38026443aca926eeb21ef835d6325da6077821c0:409:711 0x382d77dc27128eeb89e4b5215b5423bf607f058d:798:1043
0x382fdab3564a4bf547483eded2cd3667cae91420:159:225 0x383e49cb15e0a1d1dd1e6159bcfeebe4aae3a2a0:512:560 0x384dce822b767e02b4bc8babe0f272320ed07107:154:711
0x3859056f67d5fcf7befe92bc3c9ef525385094e4:257:303 0x3866c9676a4ca902ad94951e07b3e9231b9265d8:543:823 0x3868c9ee0ccda016b740c9ceebd053ae704845dc:394:1093
0x386c6d0b4daa72aae7052e54703c2862ebcd9415:637:650 0x3877540db9d0304e57180a740fb16432da3a23f2:264:909 0x3882759bfc2e4f48ef3cceb7cc050688b28702a2:171:936
0x38d43c87f6d4f326671c17d861b61ea7ad19c09a:264:438 0x38df047a4fdd8c52304f7cf7d7f7da07f212cfce:232:652 0x38f501e61f7243da54dc954fbbc74de5017a887a:479:560
0x3905245bca2efbfd2b94f1138ff0a4f84c6088b9:711:807 0x394038998fca12447a979114308695e421efee65:266:817 0x394e1de55d8d7a273b4a718e2c70f091d44490e5:911:974
0x39651f07ed2f74d16c90140e7cfdb794f8623311:697:911 0x3965a5d7dd1d615f9e51341f63e88626f08b4762:176:296 0x39743a03dcd1c6ed908e59639c1cfa3734967dd5:774:893
0x397e2c751915e1221afdcaf799302881b6ea7001:318:711 0x399ffd3fb63f9caef3807965cd7f9e17056d7735:671:977 0x39ab87d7565c71a4424045ec575c7484acf0a6c9:159:261
0x39af2298aeb1419baf793f092dead38393826e30:711:1055 0x39b5192650a41805b460ca753f27a829bbb389d4:560:1027 0x39bcf65ebef9fe30ecf5fb5e3af452bba7a16d90:119:711
0x39cfec8e674b68e79da5abb76ea9575cc39d5d3b:229:412 0x39d66cf80c22957433ad04d8d27b7578e3b88d71:176:585 0x39da434c76d87917b3e940f374fd841f216682d6:166:642
0x39fd17ba684fcba242c92077eeeff2980b67ba91:181:711 0x3a0296f39f3f18d4be86e693ef95afea6445d516:172:412 0x3a0e60807b68664a6cea0fdf51756b4fcb8d7163:544:1130
0x3a18d5fca13193ce10a40d4e1d42e41e7c58035d:711:942 0x3a1d6d17e12730a6cb4bb1ace1c6e8a7fcba311d:602:897 0x3a1fe54d37138f9a3bda86bc83b045e76e74dea2:386:711
0x3a2c12257ad5c96b58cc8601978af55441faab39:401:727 0x3a3223df51302dd4e816f3bbaacb2371c8792863:171:757 0x3a36d151e0aac4c4735a9627ef8e759d86ce9a89:159:1127
0x3a4514af450c1f0754f42da8b9427120f50e46df:180:711 0x3a477cab7f230746ca4d5bb1d2bc0eb7c5cb6c02:690:711 0x3a4eceae9287e1c7fb41ead0a980b8704fdfd4e4:171:503
0x3a583e9dcdf1f91acc396d1c4f3c0d601c54c1fa:163:1010 0x3a5cf197e8ed5fcc1b65aaae4edbfed6ddc656ac:711:1130 0x3a734b502315443573eb62762ca2fa31ccfa31ae:893:1006
0x3a95bec537c976ae4059eb86d3fda254ec50e1a7:349:911 0x3aa98588c37a5871a2a1e9d91db560c8926b8586:1032:1074 0x3ab2020179b877c068b0cfb52ffec3c3719574a3:502:711
0x3abd00c6dd0406c9166cbf1d4de1049fe2365a9d:62:711 0x3ac61096e91701844db1e6fa531645314eee5799:830:997 0x3af872acf3138a5d42c8cc5beb864c201d970414:304:711
0x3af933cb953627cefacc5cf81d3d6e92e8912420:159:544 0x3b330e60d467c9c4466de42b24f0250ec0810989:580:949 0x3b3e871aae028b535b6ccc521c1e377fc453ffaf:99:264
0x3b4ffe458c0a0a92f5550cb8c8329aafa9331887:159:797 0x3b58de804fda121b0e0951420d9ba974381b3f4d:159:838 0x3b5b365d99724c4a3b62ac1d86858b4b91ac760b:711:990
0x3b5bca1ec9c0ca56ab9dd7e412350d59b3e96e0f:82:711 0x3b5cfedb8494290fe822f94bda274e70443c0ff8:171:424 0x3b65d4feb134a966a231f15ec5be59bf6ef3615d:317:818
0x3b9ba033d7ff2f93c6fa7c1bc93d4503f9150d43:159:581 0x3bc055f6c9dff51073a6a89b57c99af950679a14:433:711 0x3bd3b8f9907be1621c7cac9fb50c7a24d10fae21:195:711
0x3bd557f30f283321fb31b251eb382e992accfe8c:146:412 0x3bd9177cfe8e5c6857eba9fb244a3aa7d0eacbfd:318:1114 0x3bebf6de8b67fac329bdb940acf61e97884c0dbc:711:858
0x3bed5f83826715eb4b3f6271129d72e5500dd75d:588:711 0x3c17d68a56c3bed7fdfe613185bedefce8775dce:37:911 0x3c1f803aea0df8cea78e64379d9e43f2dfc9b2bb:711:1116
0x3c27401704200a6bda77ab2a272a562719d8aeaa:313:984 0x3c307c9baed6b6ae48216278fd02761d2ad19335:469:817 0x3c5ea8be67baa292890125b7fd88eeb9611bc059:78:885
0x3c67b37bf2527ee7b20cdce1a41b7fd5236f172f:35:711 0x3c8117164e6c3abdfed6cb9f91654666705bf9fa:798:823 0x3c843280694bb7532568f1d7f11f211e3c8008fa:255:264
0x3c8b3f8a9f0298e108a251a5df96eec14ee07b4e:171:273 0x3c8bed715ebe1165863766946918e917b247377f:467:617 0x3cc615ea252555a416392c4677c6a8cbf8b512ac:711:736
0x3cd12fe9135285d633273e39873568b52c2b17c0:668:898 0x3cee0498e2002d18e62769dc5d6605e6e5b34b19:159:612 0x3cf0485c7714ff35791097339b2b6aeea71e0ebc:146:711
0x3cfb5ee2468f4306348cd703d806517499e8cb0a:492:711 0x3d00db1c0a47c1ebff9ad455aeff5d1e2987a9cb:711:768 0x3d39bdce54b3f0fff4347ebe314354e5bf50bbc6:597:711
0x3d40c9fd1e6439968b0723509bbd56633c9151f5:711:903 0x3d5785e164316739ed5a21b118bc0d710726b50d:159:1120 0x3d584920d15b2c1ac5445114f271171669634d2f:711:1134
0x3d5a8d6b6ffeb24d6e9416ba8099cee9c4fb1568:318:858 0x3d652a5fb30d56c55a9b3409ee7e6701a7416353:418:711 0x3d8745c038a799fad87975e24557e494b4ddc12f:402:727
0x3d8f64a2c0b994ca017cab67112c46a36514054f:14:264 0x3da5a7d4f868f56fba1a56ea995eead16dd1afc3:711:874 0x3dbd83f1206bb9215b05e861b83c166527a948c7:102:818
0x3dc40b92b43721ae94934b10d9f1b09f56403915:324:711 0x3dc796250760c845c4c724cf4a39e591139017a2:121:711 0x3ddcfecf32c4cce8eeabe7cee300700911c405f0:264:1060
0x3e04dfc6026bbc2878c49164e3fbe5dbd226158a:855:955 0x3e0d63bd38f3810a6bf47ba5236409454b736a16:314:711 0x3e12619dc3e4d49b2606e697421c8d0587f23342:36:727
0x3e1ea8da9b790e09d48034440ca9f4809021e242:159:443 0x3e3223237ddd33bcef6b147a4391e5502a8e9408:366:508 0x3e333d62f329e6d299bd819dad67e5308db53e70:409:859
0x3e36f163ffcaf5b2c35df53b977c5a4b2aa0c889:963:1103 0x3e38a084d3a596927ed8cb9fb279e9da8ede2981:686:711 0x3e47be3408dc3c6f2643ca92b22db8066faed2e6:696:977
0x3e60621b3d1dfbcd6e3d4a4efce420b21050ce1b:264:1158 0x3e69722190f0c7e0f73c3a963fa65babf24e4131:63:166 0x3e7d76c6bff30d1e98e541237bf4b1f7b83c92ab:858:974
0x3e8ac3f66ba7be51520ed791650ff1b8cb271a1f:1:159 0x3e8e52c215428fbcf4b01a01c6b1bff2df57160f:543:1043 0x3e960031a43e668fe15e49d1e794d26ba27e94ae:159:546
0x3e9dda89b626977f68ed7167ed5fc50939f151cd:598:711 0x3ea72513800aa7a7dc0b82f7515035df0808da3a:468:1057 0x3ebaa3844c0b59318442f1a8c2e41b6ba94d355e:264:769
0x3ee34df1955e8913cead26934cd9a12783739360:695:711 0x3efef3776592e9deef8b2a1723aa69799589c3db:291:711 0x3f06b183ada0a8eaeec56db24bdadb03bf94ed65:711:893
0x3f0d5ed3b337ae34b7ddec1728a7044b215dc8f3:711:902 0x3f152e3c94bbd4889cc348a49d24e8c5646c0f4b:812:875 0x3f66977a6cb836331b3f086aecb7badc037dc2bb:711:793
0x3f74906db740dd5dc4dd4120350106f0ca3049f4:711:954 0x3f75dd22a39ea61861040757be583499268ace59:130:1072 0x3f7b66ab6bf16d3bce37feb949bc6f648818a980:264:360
0x3f8cb174cb3c87937cdc3aa17b7f5267af064f77:394:1061 0x3fa42cd986faf41675c675ece8f1e0235ada117b:700:770 0x3fb527706ad637c556fd103df527f7eb2cfc3f92:672:876
0x3fb6ad4181233f53e05df9168ad1186bdd447ea4:176:271 0x3fbdeabfcc54ca3c13084247c6ac26daef86497b:711:1155 0x3fc43f53dca330d200ed902dc7195b0312845dbc:321:623
0x3fceea1035befcc6223adffc92b0116d8a46b0fc:171:942 0x3fe7974e441ceeacfb3e4c8cf41cb3eb0a07a972:711:952 0x3ffd5db1cefc8d247a1d0562b3063e855004f581:681:711
0x4012809a1daa8de48703dcb097d1ef85b4ecad2b:704:711 0x401372197401046d327dd4373ccb9dced2b57360:289:925 0x402761893f0a79e5c32c9bee0344f1c91793e717:676:711
0x4035a5bbf77acd1a88c562104da3c568767b1fcb:711:1063 0x403e2c1e882d235c26a52e9616951d54594fbb49:152:236 0x4053a4d8ca8defc76358b111d177cd7af90a6149:92:711
0x405a04199479ac613c2556f4d57965a35ebfb87f:159:1090 0x405a06070adc5025deaba787902144ae7434be03:159:652 0x406dd8f8538b1f206f1c657ae3d0777dff954642:159:820
0x406f027e4483c2424371b53d722ba50692ce38f6:711:886 0x407a96b3512250338ca4e518fe026dc89f4f3958:264:541 0x4096fd42a8ebca11f2825e6b65dafd5e15461d42:264:431
0x40aa6f0d8b57173bc71e2ed1733a84f7ca3ea064:321:956 0x40aeee60d42ad44f0302f94d9ea9c45df93a4726:179:711 0x40b54d22ce5055f4de50af8044c6adcfcc197e8d:130:1115
0x40d537bb180f9bf84591f3bbd64dd6f80cdb5576:159:869 0x40d5e449b5e93a6483185314507ed742ef88f8fb:199:711 0x40ea4a53276d362215cb67f609235a3f9d296a99:220:711
0x40f1094a43884c262201de499bd7df09e531d8f1:171:585 0x4133d2181fdc5b33b167dcd3c8241c6f3d5bbd54:678:949 0x4139a8add565074637f0bcefbdc6609e98404b88:711:1081
0x413e061da1b67013eaf66d28bf145b8d783ec393:711:970 0x41823fd35e86f73e40065279022ea3035e46d0ae:409:650 0x418e848159267f54cadf267e758620f3c383c705:764:998
0x41a8ddae0eb3ace65c8d19b6dcc4ad1e65cc0923:508:705 0x41b09ad874ec4977a8154d826966e2228099805c:139:415 0x41b697284df834342ce50c3db152a95eb96efb68:560:691
0x41c6c814c2b8afd2919ecdc8ba1c9463a65143c6:289:711 0x42012559fc8e1163a306ac93075fc0e743e866b5:149:1035 0x4238ac8c83f3a2fb5c2959120488c21dc17c071f:159:352
0x424125879037a2e5929ccd6d1df5f17defcd50f5:181:524 0x4242dadcb259da17b407453481f649a8ba553bfa:473:975 0x425359ceb47ff79907a1323652367cfb5b8efdb4:264:270
0x42721f5573fa22406b4a31e740f5c90504b7cb55:105:171 0x427bd6e88cb878924a496c8fbcd9b89b0e246415:167:711 0x42abdfdb63f3282033c766e72cc4810738571609:7:711
0x42cd823976c68aa0b35e429bbc9306d6f5b5d071:682:1091 0x42d1b32cde5da777455f379cb97d5fe69f633b23:87:711 0x42ddafffe52489927a84b429920dc8c392c3f70b:396:711
0x42e89b9f4b56ff05f8ce7ae5e3761e0c520bfc20:711:749 0x42ec5b332c7aa9b5ba45d89a8cdbffd51de9577c:203:508 0x42f4e09aed0ba608cc1f40d3cef246a7f6962ac7:317:795
0x43030909429a0edf7beb0977124e5bb494974132:264:373 0x430a3dc87ba94190037a59bdeb42b654659bc1c0:403:455 0x4327e52727cc0d0515aa1052da036fb400faadcb:266:711
0x432e92ebebf87d5059257b78e7159f062d96a2ef:649:717 0x43392267701808a75ba66c8755fe7d28e1f01607:711:1129 0x434896d68cf2af820d05088a45ca6e80d3be28c7:589:1127
0x4365baf756bd6482e81f3f52ae668b6aba5ad554:211:321 0x436e03d2794d8fc0e17aa93e9c19ba1c785c4c8e:711:1125 0x436e4ddb7babbd072b063d81e9f3ac5ff96872e7:711:997
0x436ee89fbfc00e38843ca416357fa6a11dcfcee2:53:159 0x437b32b99ef32567ba2e1ed22adc1e5104f9251f:746:818 0x4384a378a1c84281ed5f5777814415f23610eefd:428:711
0x438664d73aa33dfa85fc6affe5019bbf6a906be0:777:925 0x4388f4ee4b58acfe15841f8b858931ef3ba543fb:473:700 0x43915deedb14b12502af0cfd4e3f1f0fdfd0e643:711:1096
0x43aafd1e7a082c5be6535c9838e3e125dc1fb347:653:935 0x43c25b3f6f6a4c1dc621b24e269430ca00559a5d:158:803 0x43c2f3a4b6888d34637b128aae3bd02ffda21786:410:711
0x43cf527eacc4ca04c89a05611fdc09409ec0ca92:171:468 0x43d024a334e10aaf6bed24571ecafe85761237b1:138:692 0x43f629920feb524dfe71f65be5a8ab9606de90fe:727:1081
0x44023f05589aabd04b86e6ec3b1598039a5b1b16:699:700 0x4417efcff04b82cf0f6a77b4347efe112a1c755e:156:911 0x441da3eb677b23e498a3ea9fb11af15030b14d09:367:711
0x4474f034b2fd184507cd23b1e14942bfee791f5b:704:817 0x449ba67fa1bcf9e125fda6812745d07c7c1b04f4:412:1047 0x44ab08f31494ae7134529fd69ae2c84c718cc56a:789:1116
0x44bd0b9f0bd6a6b58443de63ad9b6ca408f21ba5:711:1054 0x44c0cdf73721fdaa8ac0899044c2b54d44c2afca:787:949 0x44cd3baa97e70bc0ac71f8faadec05a74358fb41:537:711
0x44f446a338fb19e6e32766eedb9e287e2076f5a8:19:390 0x452462db2e1075625c8925e9e686187d6d557124:57:711 0x45366b3bff12c7ca832c50adae8ca25ff42376f2:321:390
0x45656cfe4dff154cea535c71e318c1446b7413bc:171:590 0x456ad720ce01923bf1683e30487d4680a1f287ca:414:699 0x457ca7e5cffc57a36cb32ed010c31539b7b05e6e:321:800
0x458fecd6a0eeef7c6d4f2fedbd28b91ecf9d813a:650:682 0x4593455dc56fa5c301d31ddce8b3facf26745710:181:969 0x459cd64557795000604504fdd41febd6b557008e:133:264
0x45ea20e1076d7cf9671f33e8d11ee2b79be059bd:727:1070 0x45f43d147b73c6e9d3883b9c5061b6f262c9be87:899:935 0x460325065d73cbbf20c798cd04628ab77257250e:566:1032
0x4615499a852396708aeb430b67daf3f378c6d040:159:1075 0x462c4570fe214c8b93d0a7cc27b40dc4cc34d81f:192:289 0x463661621541acf0f88ac85c0718699587ee9398:153:911
0x46553b42b4d9bd4a79660ce8ac11e5f4c48ebba3:711:819 0x465567aaf89fca6fa66a38b38e6c41e6763e3b40:854:1138 0x4670fa095820f0732c4139598e63a0cea5acb126:209:711
0x4672e7a8b759ae110b6fbd696d782cf9754d12c6:711:1112 0x46772c7f7880e5876338987137f8e7e583464abf:468:835 0x46814b3f18d90625b6e166bc2917bb64a635d797:536:711
0x468926ad617f5bc5e8ae3b5f500c5b618cf1fee6:171:403 0x46caf23cd9e495902475d2ebb839268940bcd230:375:1032 0x46cdaca14120b137ea69fa37c715946888756574:560:692
0x46ce995d4b428288761b09cb094c64f5c3b60627:669:884 0x46e27ea3a035ffc9e6d6d56702ce3d208ff1e58c:149:711 0x470d1cbd954ba1e55c35837f81750ce9ddd1ff8e:321:1026
0x473a09bf6e98cc87da632357d22f9c20e2de3528:151:429 0x47572ff1e6407346e10d96c45cb65361f78db364:692:717 0x47611d6240926777d79269d933e22d1d57bc76da:711:988
0x476295902b9359d7e75c6aaf7a64ea12e8684193:102:711 0x477158894837d7832fc99151b3b07302ba4b0396:767:911 0x47a0aa8277fea12b24663e6c613e401f098178e2:130:919
0x47a2de2dc9c15634869717e9bf9af386fb6e9128:262:911 0x47c276dcac5d50e324f2168334ccab2621963365:159:465 0x47c564456e62fce8667cf3aa0b566c2ae019c7c2:557:711
0x47df87c29e863b7af0dd3bd0fd73fd0453829757:176:731 0x47e4976df82ab761e261c956c04915e3c42b6727:711:789 0x47f543e26f164c13ade051b387dc1421e4b51cfa:139:949
0x47f5ac433a2213bd915267b3a5ff513f512a59cf:301:711 0x480352a44489a6a2db3c3035c15ac19eba961033:294:711 0x48080462487a40959a3c96319688d700110f93bc:300:443
0x48105eed2942105e37e4069a58b7586de5498158:563:818 0x481a6d4618fb2507002d8bfc8d89750e69eace87:39:171 0x4827b72a98f666420073d697b3281b56fff6b560:394:1140
0x4841edeeb0582d55801166cbf400ff399351ab75:40:711 0x4872888abfb9c9dcf2d703b2a1ee4ec145e79c1d:656:711 0x488171d955a82b9c23ac7588ebe27ee582187f04:412:1153
0x4881edbcf2466c8b8439ecc6d859b59bb3ec0837:135:176 0x4899112bee4a3977f133bbc63a833ef40d4ea3ea:660:711 0x489f96d1a833750f605eb26c997d006964e047ac:682:711
0x48a2948525abcf82660ff1576a0884e708c7cd5d:911:1000 0x48cdade0abbe781eaf8dd0ebf0ec7a64ad354f62:259:711 0x48cf5b216900aac16e94e545cff1459c7a545bf8:711:1094
0x48cfcae18e32713ac656e358de9f87da8835ef71:711:965 0x48df4f1e939da38afd1b78b29e1c2c7bb05a73a6:304:898 0x48f2a37edd55601531c2537fab85b9d1949a5c92:711:987
0x48f2a75edf0c2af586a21aeabcec8d5f3196328b:299:321 0x490b68a4e66830f104c17d73268e3ab0b8ba1ddf:911:997 0x491194142f39ba88ca0493ee92e4285181fbb5b0:163:927
0x492b23b7625ca360b2501fb3e3ef77082cf29e09:326:711 0x492dea6af3cb4800cc9747f82dd599f3e88bc40a:3:1032 0x492e653e19a2c1bb998a92ccfadb32b56c335b09:75:508
0x492eddcc562d0e68ea43d6f5d91b215422e3813b:79:264 0x492fdbf7085a80f36f8af9a3ce38992e0e504b30:711:1051 0x494791134fd6bf2fb26063703dae0d9b0a3471ea:264:538
0x494dfe1f9b3a04691217a03971f6949b2956258f:93:789 0x4955981e7ffd94fb658e8f2849fb4e4d8b8947ed:519:711 0x49572dfe330527e6792886921ab75b25794aa9ba:711:895
0x49ac1b99dd7098bb71fa2f9a589c4468623d0070:45:420 0x49b0120030762aaefb2ffaf4b19e9f7b75f64586:711:870 0x49cd948722e8133aad59a3cde4dc7af7176ae092:700:985
0x49e9ef516e5abfc45ae1791a4cef6b95c6c3b19e:808:830 0x4a06b2055d8b486a307cb46f1e3b8594245d3454:471:508 0x4a0e4f16a00dc33bc0cd039f00f326a33943fa8c:711:1142
0x4a15efe2494f44917bd46bfe8faf9a1073d4b20f:139:1059 0x4a24bdb571e77eca85505d37517ab27e25869ea0:429:1052 0x4a25b1cc0a1e4ae9dd78a3c3aee95bf749df5514:399:711
0x4a7d7838816c3e61c962a30a52295b44c2d00497:343:711 0x4a9833b6548b65c9ebbbc2115f172ad1f67c3040:778:1115 0x4a9aaf90f295b7ac663c3d9c2642a30d1087af78:727:950
0x4aa838d3a9aa530f04edcdbbb01117072618b082:573:711 0x4aae5dababceb9f1bb661d8d02a02ce5d07f5939:508:533 0x4ac78611c1f694f2b957265271f3354756c2ab79:412:1089
0x4ad07c808278cebe646aef7f61ee2456e2edf31e:527:1027 0x4adcb5ffca5e51068e0dd5d29369579639094e21:48:384 0x4afa8bc2e534378c8591107d4459c8405608a794:711:1079
0x4afbe61038a6c2231dcf38abc786943570e0b6b2:680:949 0x4b02b817f1258a52c623f44c01f8d069df583e5c:171:409 0x4b138aa852d7eec80f1c6ca5671e11a8290dcfc4:12:264
0x4b14ce57a02e7c9a0397ac36571e04a90f2c0e81:115:441 0x4b20617c8e7e589985d4904386d8ae2029d4731e:90:711 0x4b27e4c106ee94dd58727df6c45951e262ed1283:593:711
0x4b28447822bc23726074cd484f0164d3fe77d585:711:1110 0x4b3ede69d1c25d76743999af1fb408fc01c3bcb2:175:473 0x4b5ed43872dedfc73ed67f6c3fef39db785c6e71:18:139
0x4b84676b5963b88b5eeb9b5c14a3c2c85cf5bbf6:365:394 0x4b95457f40b5470662b29da7306d0177082cf5c9:455:649 0x4bcccd6c0bb47948b9d952b78b050443b3f44de4:681:911
0x4bcf9c830729ce6fee61943066014c9cd6a85c8d:891:1063 0x4c102ebb78ba073dad00dfae806947405e288146:242:429 0x4c1a1c62a1d67047c065d746faa89ea3fda8742e:264:354
0x4c2cf53bf1345737b2f0f6da14b3f49d451c7a67:711:1017 0x4c42a144343ad2b0869aa5a5d904950ab295083b:159:955 0x4c43ff41b425161dc4a5f0572a6b0c7f96c0dacc:159:837
0x4c4f7e35d58ea5c4ab5e5976c2d3905c2833b7fd:12:508 0x4c5b750e16da66a220732a24ba97c80fdf91d0ae:55:711 0x4c75579d28ecf9e075ee1b45f9e8bb083ec5e6c0:224:935
0x4c7970363b40118423dd6a7c7a2647bfe4aa16c6:299:727 0x4c951ee4621873be00f3b4f2e650325e0a9dd328:162:881 0x4c9e4248d7456ebbffa583f96e9011bad6fe417b:446:711
0x4ca174e4a95dfdce582f5e4cb3a04cb63b06c2c0:723:740 0x4cb712a34d6fb5239331dd632db7af27ba93f1b2:139:171 0x4d14cc850352197732210969c9e17422f847f3a8:390:658
0x4d63086225b170ff63f4d4fa6d3c4023e6714812:285:1032 0x4d7633b368daac7224d2d22ddcb7b983e89143c8:183:264 0x4d7d4e887a30ef210f1461e9114f3c31ef3785eb:253:711
0x4d7e732ce36f97d492de76dfc732ac1e8000eae5:467:711 0x4d8513e6b2ed6365c2518505793e2b829ef40838:176:490 0x4d99a80deadae292c020a10a09fa134b0258cd84:124:711
0x4da3bd9897643d7cc0bf4166b5e84c5c0a0fa586:965:1032 0x4da588e5a425be4bffc5bb73a24464b946ecd71a:412:691 0x4dc740283bc341f789f9622708dff24e9e851959:318:911
0x4ddfe7b73a0c182175c22746f2a4aa1b9de82b36:159:521 0x4df14414fb4ef57df498e6b7cf1d94cbd241ac41:264:897 0x4df20f1cc097c4a893eba62abaaa5315e4d912d0:455:893
0x4e04b63cc2e45ee3885174241ef2eac5c2240e11:346:711 0x4e0b18568acecaa5b7c307a30c04c8645140ff66:31:159 0x4e11599cfe1ea80718c21190e508d3abdeeb88f8:512:711
0x4e32254bb60ff58b77d341c61b9c144787dfe685:355:911 0x4e4bd700a8c4021f615f7545c75b9090d579a778:911:1016 0x4e4cd9b9db8a344bfeac2445bf5e9a1958355f18:364:711
0x4e4e7720e244f3b87dee14e44d21082c416be760:264:471 0x4e77cafb79525982dc72c03f56091b4e8510d26a:381:1127 0x4e974f2d564179e19a4dc0b5a6e59268ad3e8401:159:1096
0x4ea1027b2b89d1d6179c7fca4426d45f978480fd:501:711 0x4ea2069ab8426d2890f753bfcd001dfb6c2971c3:711:891 0x4eae50d12ae4859f16a39fd2b65478c22dc5b7fe:156:264
0x4eaf0f287fe14307d11d55a8ca76e034efdb0ab7:159:310 0x4eb902c73861a04cadf330009115e6dcb6cc64e2:118:711 0x4ec1ef3990d02640e3b488fb78566b898f98cff5:895:925
0x4ecc5bea357b23cee11309ba2ea522ffe049a448:735:911 0x4ede558d9e3e57eba1efaa40d6cee4cfe770acb6:711:813 0x4edfbe12f5280362f31ab86f3a934a5c6715a1a0:115:219
0x4ef4d4bf3ac741e17f1c6c984d224c73139ed2ed:650:969 0x4efa1685f39c83a24dfe51259ad3727df503433e:171:365 0x4f1ca43c1df43833214814b70c84dfc54ae29228:429:653
0x4f23853f8c22eb9140b02244c826c757c5826241:264:905 0x4f2f1d702fad905253addc0d1a34c27365b0d029:415:711 0x4f612018ae4dc45a1a215b164592448f95247bbe:264:319
0x4f656c830e006037811f1b6a7a4d2bd3241a123e:8:711 0x4f6c0cb5bf29d95a5df8c45a8ba9366a85d097c7:711:835 0x4f716047465120063082794b3eccf1ff07002976:540:911
0x4f8090c80ce334440605c17d99aca6cd9c96730c:290:925 0x4fad4d1aa58944c2f96c1a8d8eb370af802dc655:277:1032 0x4fcf68f3bdb0265ebd3a666962de576b8870ee64:181:190
0x4fe75601639a2d8feb49b05ef047c18a87a48042:429:501 0x5018bfec960f30f7f9e39e84b064cb8620c36051:321:382 0x50335b2846f2de1d39eba27774ec33aba0e35c74:561:711
0x503b374da33495deb00b79bb46cbac4190c125df:412:505 0x5043c516dc1e35c585cb267f8eb5b6964fbfb67d:231:245 0x504a2ce80d06387d9ec2faa1cb05a8444c737242:647:711
0x5071bd4d807b44c225858cadde2f952aca3959d3:68:711 0x507a2fcc135a8cc7fd7e3072b415ea36f9e714f0:605:876 0x507c42ea97bfccd1c61ef5daa4e16b88513d112d:33:490
0x5087bfbeac7c7a1038c7a3c437652b1a40e6b877:711:842 0x509d5b9d2604daf72df5451bf3083850d59c15c6:318:384 0x50a87bf2797f529df45b77463c26391c405224e9:350:958
0x50c7e832fbb12d5c6e8a8fb0acb153db929949b1:424:881 0x50ca9221d3f7cde62d51259ef8a4033ad56ddc98:264:477 0x50cb2060f00ebd936a91692183c0cea2582af40e:991:1027
0x50d445c0cf68c9469b7fa717c40e1d82881abf82:468:602 0x50e399cc052798c5514224cabc590c702c680587:232:711 0x51127d82099347fd7d83e9faf123f7f6a533b1fb:68:176
0x51194744b9b6dc543307ce701caa530eac6e7775:43:711 0x5129b64d29465e8399d16714a7d0dd05947a1929:179:429 0x51312fdd092296e8a3bd54939f827ae4a333c611:234:937
0x5137a308dbf822aae9fb34467633baaa516ed099:404:711 0x515c62f9367abc1acf9cfbaae1988d6fe45aaaa2:476:1032 0x515ef27bb3c4f25d0d38428ae0e9a8f6645f3a54:159:1072
0x5185ebe79ca21c7cdd54fab7c723141a852cfccd:251:264 0x518f6f4bd86236a6e74f04f257674d4b1fc34691:711:985 0x51b018d30993c60ed2b672657b801c792465743a:403:711
0x51c58f25eaa4a759fdbcb695b5cddc4e34bb9a42:539:921 0x51d614c877d627ef086944c1920306b99bc9fc63:159:818 0x51d93bb43fc2492aaa72dbe7de56703c6b42cb31:237:426
0x51db29dd6ed3528508496f83dbacc0cf7c2f1048:264:607 0x5202554328f7445fe1abd36ce0036d51e7646fd4:369:711 0x52036c053d34530fc70d39510bd98849cf071bae:132:711
0x520bb105ce60f4eed47dfc130d5dfb7b7a538e6c:361:711 0x5216555d1e8f82b6f24d336c188cadc86e61b2b5:698:711 0x5223fd496ba71b55a365d73f975889463aa20f19:159:647
0x524494b9b6722d473eaf1e7ed769e8fcd68be935:549:1052 0x5245fbf61de249083956d77ea6de4d687bf7799b:321:503 0x526cef5c386c1ee45fdd5532d7f7b40174c7b28b:132:711
0x527f763c1e0861aa268183e823e886ef152c647e:711:1026 0x52873845d6ffebc839534b85624676445d0fc292:952:977 0x5294272c6f35936ed3e92519716a4f05774038ca:948:1027
0x5295570e6583c5f2f41fd04c8905bfbeaefee294:159:275 0x52978ccd189bd465de8cbde9639a22c1ea1c27e6:81:473 0x52c1f3e616fdca7da9a650952c9b20fc2286c59f:711:1086
0x52d85492838241b2b3b22c634e58a7b2648e25e2:716:1114 0x531bbe217b95ef8f26f40b6393f1eaeb2486126b:1138:1153 0x531ce3c84ef47633f0d80b4cf7e4fc605080b17c:57:159
0x53264c3ee2e1b1f470c9884e7f9ae03613868a96:711:821 0x5345dd035f4db59029870a26a88192aaf6a897d8:264:510 0x5356c614c33bccf25b3481160c7e64357a61cf4f:329:711
0x5363b1485666a00af58c06557bdd24e1ea7596cc:711:1090 0x537999b3f6ad3492e145e3ef06f8bf72dc4d845b:678:711 0x538d30f731887df0a9b98870e8c87268f738878b:425:594
0x538d5bf45c285faf7e02841a95c866ae04cd3e6d:177:711 0x53a50d20e6eda6a55e662b8313b31c7661176c87:711:879 0x53a698e04f19364f84317588e1e544dc407d4d2a:368:711
0x53caa5c2c8035c78b8e76941a4a6a031fb42e7de:161:727 0x53cdb8ecada27d2e1af381a64ff8ea45037d0edf:711:1081 0x53ce49ae83b5738d9dae2030145ae5ad828d3a99:577:996
0x53dd72cbcb714bf93129e2ce086a4808c7ac4038:711:1058 0x53dfb48985d4da0fff007635794b66147b24acec:717:738 0x54117c64b92bbd63af0740f2b3097385b0b6b7c0:429:691
0x541ea998f9bb7a53a7bf569688597bbcad13a0c9:159:600 0x543c4d8f4b75e8d2695ddfb061a1404331df97b6:160:264 0x5442bd94a74a69ec9f356d737e6cbdd0495987de:489:702
0x5466fd40d03558fb4cccc45a2931ba7f3ecf9999:264:697 0x546d1fa8be96e6f906f21aae9b738f267b6cda8f:711:1006 0x549efb23a0532a6b6626efc6836229a01bbd4edb:264:773
0x54a5137150d4eae2f99739f2d12e2c1a4749426f:802:1032 0x54a5bb1e8dc6526aa751ca9be0e121dee4ad3883:711:1156 0x54b50760c33be5093af8319110c61180df9a7c2b:677:711
0x54c037ac3edb31d11c4e636436368df08f4b2a08:242:412 0x54ce1b1e06cd1598fba07589a7f5425fef758625:164:711 0x54d0368bf28d502b7dcf267202d548a656418999:543:918
0x54e4246d2b1b55eb58378a58b7c67d4c31dec650:603:711 0x54e462cba723a6a6adf94517c0f2191d5c326804:711:1106 0x54ed0b164f49eb8f393ee6611eaa9ef9dc24d182:171:959
0x550a71ace0e334da3d0af4145b753fc35e1029d4:394:630 0x5516563b38d3f9374a8ffc6352087c68d77bd157:321:897 0x55385de922d1cb8106c5d775813408fa8797c3d1:970:1032
0x555ff14e7e78b41e0a58cb12f32de3992bc843ad:162:711 0x5572b89e619d75b87077881276ba63dcd4034239:602:1027 0x55801ba5502637624d385a690ec9417cab1f6f40:390:891
0x5583b4bd0e299a89647fe8d5501ca63b5de6680e:37:830 0x5596b1cd2357e4b0fea1d1245feef159279ba237:162:711 0x55b45476bf55eda6fa4a2c1a04ed2561ba3a0449:508:1041
0x55c0d71c58ba0d6d3ffd7c15defe0306959c62c6:163:1112 0x55d43d1d47c6ac050156af6a26b2f722434b49f5:264:267 0x55e14b126572787d4cd469ce2f5f270229d66a39:655:711
0x55e8ecc233c8259af481d3da9a9d0a23b528b89f:264:1125 0x561bf9bfc380653be9037cbe2bfc057ec89f8c75:574:817 0x561c2c2ea29773d7527bdbdfe18b5c378681e186:224:711
0x562c5e2425342f61802ac3fa9b5ab878d16bb896:711:955 0x5630ba49a58453172bb389f942a20650a0ef90a4:78:884 0x564d049b09258e3ac1794e2bc90228ceb59313d7:159:920
0x5650d6216a9d28d27fc87b8f95194900e1524c8e:791:818 0x565b3565ce862117630f183b23c6ee436e01d709:727:946 0x568692ec88e2f2e5bb52a328c1845829c780fcd4:130:566
0x56901caf11e13997f1e53340d365729b2d59bed7:711:1060 0x569a701635e731cd0d034fd075599b6e5546d448:471:1032 0x569da429d6b17be042285ce36fb11789dd896eef:134:390
0x56a1a9747f3d115f6b3cbcce8166a14898486bb4:636:1138 0x56be67702579bf3a561a50e5cf009b29b0a90bb4:420:632 0x56c8b11dd33370a57bcb77bb3707e12b971df10e:692:1027
0x56c94a13ff22f3abc2b2584b58c35c2d38c992ca:110:321 0x56ce7361ee64cc11288fea34cf54a2d7556e9cb3:234:711 0x56d23a0383489bef7ab05b9412180514f74bf107:277:711
0x5712db3bde0a6f9835aedde53704b5e41b5b06c9:711:796 0x57251492b7f9b8ecd8a7209c9eef555501c268bb:711:870 0x573e7d5d39ce1b7c450318d6aeafaac5846df202:258:711
0x573ef6fd3c32421bf5bde142ccdecb76db4aeb62:159:424 0x574bdb53a0702921b61224da606bea23bc29e937:711:1111 0x57535dc1d06fa072e8bc516e11a356e72e2c6e0e:711:1140
0x575e3df91fba6eed8af92c0eb83bd6e2fc43861e:711:787 0x576976b835520cb0f6bdee34149b05e083144d8f:711:1036 0x576e0c25ec5869b132350575a88636da788fd493:357:911
0x577f874128ae00319a1b60aa02f3702faee512e0:572:711 0x579bc8d461c8f3131dc9a19b7d3485ccb0ee43fb:609:711 0x57dac4129fb395624564f92a050b163336228b41:59:711
0x57dc5c0e0ab920bb0ee6132c156841345dc9c374:412:1032 0x57e59e12a2c1c5039a6375a24b814bed34af7ecd:302:394 0x57fda33208838a560b281fb5c9a9f4a5dca9b327:456:711
0x58199ce7f863f794abe74066a27b17fe7dc9e789:483:508 0x582549420a37b757ad1ce085b60871efb633c431:370:711 0x5834fd61295e00e887a59578172440cc26e39195:110:176
0x583ae75af391b19e620ffa675b3594d7aca462ae:455:823 0x585a357f4d42040b2a8a70104149e7faffa69402:400:711 0x585a76de330be1748b8cfd86fcf1b643d983ba0c:264:379
0x5861d751242ee95b21878f2115b00a680b4be6c1:711:1083 0x5884c66b3c112105587c62e959ff0c9addd81e5d:338:539 0x5895a1ee951b9fa48a32c3f7090a8ceab84590c1:2:264
0x5896b24680c85ee875f42101dd270029083480dd:549:711 0x58b8fe2929e73ef74f85ed0e9933c3a91588e38b:514:711 0x58cbcae5442ae7bb2e51b9597d8c24b090a39e4d:673:727
0x58ce9f72be187bb0cb44f4f0b05465d170ac4c86:629:711 0x58df1c96dc1e023edc90cf140f5918d1f0ea2a14:78:968 0x58e51d1060d2d4aa5115665b36a03a6f8264f190:284:711
0x58eb0870475f50d4717649c4aa7f1290152ff946:176:801 0x58f02ea8fefdcdb4591a416c6e4874b21f872263:171:361 0x59104b617425de6d8d2166269f82dcf2dc6ef3e4:192:818
0x5927695dd1659a0079e860b88f2682f3ee322041:149:605 0x592de7095488e522a91dda424546d3f1fd2faf2b:371:711 0x592ff8bc763fe5772ee4087a36032058caa99bd1:340:911
0x5942cd43335db572afdabdc71c7100644faeb03f:176:711 0x596276ae98be385148a4fa40a3d95c714c0cdc39:386:711 0x596300582971037f884908cfef2b870a3bb96e30:218:264
0x596c1f798a08104f4921506f7c41f3577320501d:727:829 0x596d3604dca8328a7622376c456b4fff7eafa4f0:711:1047 0x59a71cfa6a8f7a32c7aa3fcc4823dfe221cbf1be:76:650
0x59acf74194f4b36de405801e2d356d1ffae4d5d2:889:1032 0x59b22f8fd7cd9d440cf128f8282b199b5d12074c:176:636 0x59ca9f7fbe31c2ffb6794f70805b5d7a6832f025:130:705
0x59ce101f603f2ae754e34f67288fd49bd4c64766:39:789 0x59cee15b2ce27058d3e082d6d73285e27545895f:176:602 0x59d2777ed07c928f3f00e89c141119f8a23477fe:508:607
0x59f3374736b4705479f9ce070f846f6773682055:365:711 0x5a1515a54ba57db84b44a6b96ff69378698d98e4:727:1094 0x5a302fac40b1fa676aee1a835fe3cc3d1ec41cc8:711:806
0x5a462e445c9a2f0273d229abea787b6fb1d10a4a:354:508 0x5a4ca2c832607c8529cb0954b4ee2a6bf6605f46:176:338 0x5a5cb12b99792f886d95b74b771d35eced0d6176:266:711
0x5a79b7d3bc6c3917bfc7c12fb7c97462f8612edb:281:1032 0x5a90f7875cf876d96c03f98302770de5f65ad85b:159:979 0x5a928046b39e51f8882f8164ab0aba59089dbbda:881:1103
0x5aa479676f7d6082a79eaeae541ca2ca6b7a0f0b:37:264 0x5ab1ec44eb1d5c7683ad7b432ac322eedad09a4d:309:711 0x5ab29443396adb79ed00f39b1480b413b5d61688:605:711
0x5ac5ec49142ae17b6721c7774e2fd36dfdd36509:171:277 0x5ad77f644c6302f770b2798a9e97d39fd1d60267:78:577 0x5ada00f9eb21755e9b5ffa28fbeef85360895eea:654:711
0x5af4913beb5aa1d297953af872291339b5495051:711:847 0x5afc6b81fb2a6d177ac4e89e89727ae2a111c3a1:159:732 0x5b56da234ef349a2559a622eb61f00c3c9c0738f:692:844
0x5b57d37d3327ce259e546c8192a9a07be31a1353:394:1032 0x5b59a3eaa08897589bc4e4a53d9ab9754ce05b59:508:1065 0x5b61b3d94afcb953b7417c47ebb25131f8c4b444:395:711
0x5b69c6718b2b570fda3ab0e221e83bd07c2557c5:264:472 0x5b6cffea9999621658e7ce94be2663a320063ab6:508:772 0x5b73a07f27d49041afcd1ac7245013df014a7297:711:825
0x5b79ec3a3a979fa2fbd9fef7f7b7a96c25c73698:159:289 0x5b8393ed9c59b7b5f8b942daadf62d4a25637841:57:171 0x5bc3187862d2273c9d53ab29a60ddc9186a6fe61:149:159
0x5be6ca5c07ddde420c09d8b46dc53080155634ed:321:938 0x5bec8028bf8336aa207f9081ff1d07858808435a:20:264 0x5c03fade6825c83b5b7b1516ea3785de497a9a02:393:817
0x5c144cdf8f514e153ee94566a6e9c35cbc0a6513:721:996 0x5c2d4ce6a7cdb3cc329fd774d05ecabb6e9ed0c1:893:1138 0x5c3df59b98d178a981b369e38f02a2468eeb7888:711:896
0x5c518d91e00ad27da051cade6cd1ebcf816ab7dd:78:648 0x5c6c6b6fe6dcc6998bffd28201714db2a30fd2d9:95:893 0x5c9f5a0a791e4ac0a2bc27c81ef50d73e58c2cfe:163:318
0x5ca58a1630c8de20f866641ab311c2e129f8559e:390:799 0x5cad78d8fd3076190470f50dc7dd915d8b8cc6b9:274:711 0x5cafffe40eb9066d394a1e7d09b4b4ea4f845925:159:345
0x5cb4a55edcb2588205b38b50420d72558da3bb84:264:437 0x5cb92f50f42aa527e604bc0b83a15f4d034182d7:14:508 0x5cbb21d2407438cc024819a337a9f8b6fdb854ef:711:774
0x5cbe662de4598eb91836805e6280b7bebac74ca6:264:995 0x5cedca8e92932961986895a69abb750c94dc130f:159:163 0x5cf629120a5939a30b8ce2df1036db23a2a91b92:544:707
0x5d0e4d5a2e7861c787a04686e23151a9cd8d3ed2:7:699 0x5d1c3a1b2842362aa1d9583f0ed01842f34e284e:171:410 0x5d3d3da6d172bbf3c1be98275d914c76dadff813:159:580
0x5d4edcea05eb2ac0f913d7da33b41841df81ff90:711:998 0x5d69bcc080269221ef93e892d681a1560f426728:382:711 0x5d80667e4c588434cc937f775e02c6f4fc2ac981:675:711
0x5d90515de6c9dc9a1cf1d67c446cebf3a226e5a0:692:1027 0x5dab5189a8cee11cf58bc5c906439c57afdc4f06:431:911 0x5dbafcd31d3cb88f18f34700ff8035b63a92f48c:189:1127
0x5dde699457fea711ea854be0fb2b9413af777ad2:600:711 0x5df1e11ee8cf60b15afce73fc7e2d799f3d12f26:442:711 0x5e1862fdb2817b3c71d5451acda1afd4b235577c:149:457
0x5e1921b68ba2f14cf851f295ff67811abcc61b42:115:269 0x5e1a9185623380eefdc28b8e92e622136e38858e:455:711 0x5e1ebfcec7da7a76ff824b7b32edd26645d33b37:520:711
0x5e1f66576a3bfd51269c85a4e13b356e7b303751:78:438 0x5e27b317dac171855eb6b5aff49107952e438e67:692:711 0x5e4213bf522f09965020bf0bff6cd103bd67b9ac:171:666
0x5e4462a1c4ecd06d4e73bedd1398c6394a2f68a5:792:817 0x5e60c61f4a7f9b0c1b4b379fb8a3bfe7947228e8:711:931 0x5e6b4d2870e2ae086771f1504284531c9d937497:911:931
0x5e7da9977f50379c673a19eb92a95455a8330fe5:711:926 0x5e8a4c19b9f387b5456415d1cf0bcef12632354f:322:717 0x5e978afefa3c7a41991cbf083c553f9e2989eb7d:442:1144
0x5eae09b804349f430c53025ff9e38cb4cf54ee0f:797:1150 0x5eb1404a0795a8267dfc058c8028e7b8a8b07133:455:650 0x5eb22c938d0d12f5206fe4b6e41b11816e0a38c7:576:727
0x5ec18519a133ae4c42fcfd13609127ab1bbd7fa7:222:711 0x5ecea4d22380e6d75ed89c5282dc61205567f455:88:264 0x5ed89269a4f4f7a2b143e7dca890230a1ad0d213:96:911
0x5f06165661937d709dcfd93e3120eac3b443e339:387:711 0x5f08322967fa5d4eb56eb8020fd16fc5019c5b2c:589:711 0x5f1d087ab92a59ca0e159672c781e1f0d010932a:159:499
0x5f30ce9136e31c0da7a7372c2aabaf9cb9543075:86:159 0x5f445cd298318bbe33eb2ab060f483327eee25a3:365:711 0x5f458fa6ae6e57ad15930a150e9029ea78509a61:544:990
0x5f5c5c424390ff4bed7f74fff79f98bd3aba89b2:455:646 0x5f5fc240d5e448290990462664fa253db8e24bb8:644:778 0x5f67688c5716cd751d207d1c8fc283fc05709226:727:760
0x5f838ad5d614d06ec96d458105435f0d35451d2d:711:1113 0x5f9ddd306f884eb183856c0552143bfe47ea3fbe:49:264 0x5faa743fabb8cb0533e223d578ef8ae64de39f81:370:455
0x5fc9cdc697ea7ccfdfbf58cba24fc9295a15c848:57:963 0x5fcd612efbfdb5d174807ff1a8d0375ced8f2505:596:711 0x5ff4edcd5549aee0464672195e10a562b8921011:439:711
0x5ff9f334b514d741d3a3e87cd5327f51f31430b5:1032:1112 0x5ffb14f6fff151cd30424ad4672e6182293dc307:731:852 0x60199ac2a55fcfb9a7679a800bc8a92422c179e2:512:797
0x6026b24fd774afbddafec36ad34d254b9a40588c:555:711 0x602e268ec3fc96f7079a9581b31325c1d6450d70:525:711 0x6046db57451175acc757804571512818b7685c0c:159:295
0x6057e98c078e41ac001bb89f73eb98ea1f0fe843:605:925 0x6063e92f02c66b4a3f8713c400a0cf300bdab46c:161:711 0x6077a64cfb207a2ecf4bbd9372d4c39353acc24e:34:711
0x608295d28d7e969040b42e22b23ebdec7699f109:292:711 0x60a11b086b0143ba8ce32891552372c0f16cb999:605:974 0x60a8c7ada4ef15b2f4a8f6af7adda13f72796255:159:332
0x60b4e6e95fce47268e62f1fa66c74a56b130ffd4:727:782 0x60d1d99f98ebe3e636fcc2ffc1c623cdc5e4d044:711:856 0x60e2722d3b8e8a14dfa4d28686c2918ca7f33def:650:777
0x60ee5c41a00344688d083fd8e6e3a00e2a162ab4:495:1032 0x60fbd291a86aa951d10a249c43a6a57e9f935936:433:711 0x60fd6d1b2e91f79a29fc31ba81c77babdff5f095:711:1135
0x6107317835db24969ddb55d2cc403383ffd50dce:508:1044 0x6130048f93d5d0fe25cb2f4304a5c33263240eb0:455:614 0x6137cccf366223d10159fe847a1b7418e7affab7:505:711
0x616138124ffb922906baa4ae10de45c6b848b4a3:390:1018 0x617aae10940f3aa807a3e8769a16b9ccc471b674:321:658 0x6181ee58293fdef2b4aa27c145ae1696273a8a45:95:711
0x6184c6a56b21e47ce17145df4e91063586ed8986:508:926 0x61a43c1176344701084069926fdf06f7edc3e15d:508:681 0x61d94048d6ec0375bb434f45861a52cc080b7b94:159:692
0x61e2634fbd199a69f73671f2328788d44255dcf5:159:949 0x61ed0f1ec61ce0c4943d7c5318b7a7b173d981ca:468:911 0x61f3537ddbeb8034037cbd99d2b5688431ce097b:711:873
0x61f5d3a6d548ff7129a874e4d12cda8d181a036d:883:937 0x61fb22e06244e9a8ef735132bc8482862589971a:401:711 0x6203003630dfaf2a58d49fabea017d5e54731b6f:744:855
0x621675c03854701475b9b059d8e9e9d1107a5c5e:727:949 0x62370d39c1b6992c0a21bffbb0acf59f59ae34dc:364:429 0x6237bbb8309cc9cea62c1267f352ec655a441e3c:711:881
0x623f31bdc869511b248c0919b6d82d1f3e427fb1:130:525 0x6247d7ea56740fd9439c99bff60efda9014140c3:508:726 0x6252a705af30144666dd161052dfddda4d087978:264:1017
0x62549a9f09b93078c37c21842f995a92d851bb51:159:803 0x6276283c0dc75c1bc852e8f0e31ab7f45eda267d:560:1027 0x628e8b1f672364234b66f313b5daa4c58ba7ffa3:106:711
0x62901703f84321e68204956769b203927bcd11f0:369:1032 0x62a0d16bc48e237d66422fd8ae60112247758a40:176:179 0x62a65bbe5185eedfd538afa1caef3f3584ab0709:622:711
0x62bcffec1698700db58d74101e48ab33fb75f0fe:642:1012 0x62e6af028a41fb12641c77b2e3dd06cf7832de58:508:1000 0x62f319e159791bf6d2ba4400a1cc2acff3b30035:117:711
0x62f7d076c92db76cf84223b6309801ea461d7afe:711:1118 0x6301fdfdb4e941db6264ad346365d0bf95a17bc0:711:851 0x6302b118d005601d7a80ef6761fffcde9b4184f8:225:594
0x630718541a40662899d73db79cdcd6f0721e7118:935:1043 0x630aa946dbaf680c12a89c78ca1dfe3291412b62:560:936 0x631782fd3e9714105fc4c40cbe5ffb637cca9389:394:1099
0x6334acb4eeb2735dcd6838e684d170c292cf40f0:508:983 0x63366af118bc94362cbf984a0993b73e999ceaad:78:811 0x63678a668eedc8728a2d08b801af1d8c5bf83ad5:390:790
0x639435fd301677078f5ff68bb0cc238978fb5ea9:510:711 0x63bdec2672ccefbacb15d05b9288e05f6a6ba84e:711:1080 0x63eebf6ac85a50dc33fbdc199e612bda9f473b84:7:41
0x63f0ea90edd46c457596f8c8a98470925b965814:911:971 0x6405cf198719f53fcd13ad5012156bb7c80d6d5a:451:1032 0x641806cbf2352168f49bb35cf0c5bbe5aa8d129c:247:1032
0x641990e14ab8236304125b4e23bce4bfd43a987a:293:711 0x641edc8d660acada05a408892904af14ee252327:692:1077 0x6444456960c3f95b5b408f4d9e00220643f06f94:707:711
0x644cea360901d9aa1fc961a7bedd402f50a8f74f:321:342 0x6450e0aec637f979b58e33bc5c4e38685e2b48cf:429:972 0x646387f600e5561f92ce7fe1c7bc5ba16831ae7b:321:819
0x646b2156af866275e3e9d67989008a8977231504:716:955 0x6478f8b843bdd370e443899d81e82f34bdf90e85:524:652 0x647e7d4b958a92016c2767335df6ff669430fbb3:15:692
0x64840432c4a1d6585292f492d1b79378ae624fbb:244:711 0x649795f56cdb9fa8767ea8d998b78561df6e17f8:445:911 0x64a403dc8d69d3296c9c7e3e7d5eca438034e460:222:429
0x64d51f852859bf90845e0542fd074cdbdf0ec488:226:711 0x64dae467b9c1717d95d0e84b0f46490b9f9d365c:766:817 0x64e3cb006181389a37d97b46ebc756fc735b1e17:46:711
0x64f229bee407c99bf7c8d0fefb2b86e7f94c1b8c:455:1023 0x64f528917bdc37a072cdd4f66c7a828736f2f6cf:552:897 0x6512aba916487fc892936a3a520753debccb6f60:353:711
0x651913487ab4188dd02d9f24c7af2176fdcc8a65:264:799 0x651f9b42bde1c660e7edbd1df0adcb62f6ef8660:1068:1127 0x6533bd7ee622d39cd42ea8d7a076f04ede5b0697:264:398
0x653eb1ea3b2c388a98f47dc3aec740dabb324f28:272:602 0x65445f225ee9d0927eac42b23726f4f60fa28c69:711:977 0x6555189454ba165ed776bffc8b7147fd405d707a:67:159
0x656f2eba4b2fdd7eaec1294dfc2ffb7651b15837:711:929 0x65838e20c3b9c6b2979762c70595ae44cd64d74e:171:347 0x6588d308fb2b0bc22e93635cfa35c0d479d8fdd4:300:897
0x65903cc457e6a3f733907e2befde94cff911eed9:555:1032 0x65bb409af7ae390ed8ba7defff69957c31e34632:159:432 0x65be4662721f4aca51bd9be0115f361303531b35:20:1032
0x65dcf5ae3de575750a8b3b90eb88a7370f0e912d:206:711 0x65f2ccf3de94bbb941a8ee0f32fa9581d96a73e8:473:1011 0x65f31684748c692284927a85f9451e15b7afaa1f:952:955
0x65f7400eee36357562a2e669f91b01e0217a03f5:634:727 0x660118d2829c55859b8ed4e21401526c9f396787:711:991 0x66326911cd80bf5d0dc05359e66e02aa35e042ac:19:1032
0x66438396f24bc2c2665402714515ddc0aef31cb4:51:429 0x6645de9931201cb2daedd36e59b4651e1c6321ad:692:1002 0x664687e2305b77b0cdb3f0f96c649a4fae10a79d:108:711
0x665acac3ef2efd072f906c87b84ba7a35d93c94a:20:508 0x6663ebd39e4f7c4983aeae6ee90a02d938726cc5:692:1140 0x6676018c47e78ac657facd7e25de7de92cac20fa:508:701
0x667955ae544a5851e8d424dc5e89af9b62667e0d:513:711 0x667b405157fee4d4204e85468f3c29ba6177c85e:33:1059 0x667f7c4cf3d58b83c5ecb90bde5a7b3e65ee7b8f:508:1021
0x6683896680aad7e7b34e978675704d4d5379f847:378:888 0x6699aaa3ab9cf7e3a40f9f57d1b564ba27db2827:264:772 0x669fc8abeff916fc46f33bc8838b79a0f1c2be55:41:897
0x66a5999aee46b2ed8da8143843763f7695a16c0a:264:1116 0x66a71a12e3ee2c67b8ca4bbd5969caf03e6db023:935:982 0x66e97379973c91eb4cc07a5cf5dd7ad4f732c89e:171:955
0x66e9d6f130116aea2a97f4b1343e30478cae7216:159:408 0x66fbb7de48a11457380111647b837bd4400795cc:480:711 0x671ba183a7c90fdaa0091a33f948cb9b58becb47:380:711
0x672c766f5d3668f25ab75a01afef945cd4aef301:455:671 0x6732b71951b6de941cea130b5987a2ee6f46f779:678:711 0x6745c60a3f6e048ee117a5e7a13af44ca4165115:435:711
0x6753560538eca67617a9ce605178f788be7e524e:85:711 0x6759cf05c3fbf9ffefb9ee44e0567a41791d8069:176:1122 0x67770dcf1c5bbef28baa6f95d40b1d5844442210:172:429
0x67792c06471d232e3caab7014778cbc4900e127f:159:882 0x67866b026a27dc7a48a4464bf0f15d74931e8101:711:763 0x67925c1abe5dcdfa5fd184bad19cf4b64d419966:775:922
0x67ae71ff2d9b9b9a1ebb15e76aeafecc1d4e8f94:171:850 0x67b34afcd82f849b580ae37a478b771a32c62633:674:711 0x67cd6530885a6de8a564fe8052c979d0aa9060d6:711:1154
0x67dbf1217d7b9c94235a8a445fb8abaa0c487589:420:620 0x67e36428650ee7bc313b2b32bc4333435685266d:504:711 0x67e4ef0f7e10cdb0544872680b9d2847a06ed701:711:1105
0x67f7473ca3919095f03b7b9eaad9d358d7514dc6:711:762 0x67f8256333ba48b245d390eaac10b3647d042e00:159:611 0x6818cfb0ee4c155bc9e4732494e4423a17b70135:447:955
0x683f405f31bd57ef18970a5d9e86bef1b6c809ef:218:508 0x6845547eb1573a71c0bfff7ddc826fe97310359a:159:521 0x6857a60a13c2f92e135785522fd33ee45cf7bf84:795:1006
0x686c2a31893760a6ac9de133354c5bd667b6db95:430:711 0x688954c0012b7d65b567170d149c7110bde55dea:711:887 0x688d9b961ba5a99241226f46cfc1e16dc265874a:303:711
0x689d4b7ad02544c8b5e7d657375085cc4d68c2f9:103:692 0x689f577b2b6321423e1fdd85d0a819c469f2abef:300:711 0x68a671cae32d7eece45f5faf7fba05aa98168ddf:321:1128
0x68bf72aa2b612ccec943371ede32b126d3fb677b:461:711 0x68e8367cf54b50df9aa86e976182ee8b352c8ce8:795:897 0x6906586d873f31f8a0ebd531b0f9ca09b15b0fe2:717:1138
0x691c01b487672244089180d252402d41847c6ccd:411:711 0x6921545b77c0e3eef508eb97b55d0a185dee3c36:110:711 0x693c3e32083441fae8180249cd882fe45b7180b5:458:911
0x694afd7444373f5ba8afd8f8a128698790ce9f13:176:1027 0x695796ed2409ab4d5652d7f6e5150677739b9002:779:823 0x6957f64b2092d3ae1ace784c2472232c3e147e79:33:897
0x6972e0b08871938cc2deb21cbbe6bf8e4906f6d4:159:330 0x697d419070b4ff3c9e1c0ee42e6b70e8761c2000:159:817 0x69994a6560b81a973002f093b9c88eeca11da687:711:867
0x69a3b93c0b11337c47670536ad5046cf786003b4:344:1032 0x69a986ec609c8044ad993951ae656da42b568c95:51:711 0x69bd5ad6c63eb683a9299601ff01116ce1e5bbe2:569:1032
0x69be6e64dee573ec16abe8aef517a1e618147abd:949:1086 0x69f0916b278dc28fa0672ce40f0f505999965ff3:1032:1119 0x6a112bce7a73674904d0f7e315bee2dc71ab31e7:202:727
0x6a42cbf6662c0c512d3e13075b8f8b5f522ad779:334:711 0x6a435d99511fe5a4369365db31d7fa6f16423738:289:974 0x6a6b02528ffcc94f42913763e665e80795018c3a:711:886
0x6a785d1e64b35718efa6316d5b9bda19a0aa42dc:261:711 0x6a8572ed215fec7fe6603a1a76d8c3a201b05595:7:412 0x6aa73580daf0de8f6cb3deca10b85b314257fea0:607:711
0x6aac0bb269e876e8b36b85f3e4b594b840b997fe:823:893 0x6ab14349585495f65cc553e1d7415da8f00ecfb5:798:918 0x6ab7aed8190728769cdf9c446e2a4b60a175c72e:508:1149
0x6ac9ac4c3c4d02c9d5019884b370cbe6ded75f49:159:651 0x6ad1c9dc6a7e077dcff8094a508cc22ba7cf7ed6:608:893 0x6af4a10d3e63016ef0a22eefa0dc15323a846715:326:711
0x6b27939fcc0fbd14c98bd246021221a7901962cf:491:1032 0x6b29ca6606a6f6875c50b356d688144e0232fa6d:27:955 0x6b3959feda172dd9da43f7b4e1605ad670df8cc8:432:711
0x6b43df782ddf69e108b8c68440a8a9dba832046e:159:796 0x6b44b92ef5aca32405e3a9d5660b49a92e756445:150:711 0x6b469b1fe9f43f73ccde085aa83d75143d1ca48f:711:726
0x6b5dd578cb8c7d1bfde16539c6051d180c15483d:711:733 0x6b6a7af43d490e8216667ff24b6c5c068cfbda43:533:711 0x6b8d65cb302cbb7224b5a49d90d73bd3e1f49d69:142:711
0x6bb7fcb5fa5481c331bd1e9885712186b6c2526a:158:669 0x6bc29fd73fb93406ffbd477f65ecf8e951f1aa94:171:592 0x6bcd591872525ea02af2679694b103033f5b7294:131:711
0x6bd80d055859c5c51c4dd2f57bf38c4daf3c0942:711:1024 0x6bdcbb913ad6c8b30b5be5e9cc4733e5bd724376:438:830 0x6be2e396e7bb7499f2799da4fa583ac82c834ab9:455:697
0x6bef46b738ddc25cb5d68a0bdc21683dfa3c3627:139:196 0x6bef7cce92eb4497ef65fcc0b7356f4c5a1a722b:405:817 0x6befd36d32490699658457619d878b6dbdd67703:176:544
0x6c0fd731dfd5b6ec9608b543a7bd2e5e026f64f0:300:792 0x6c1f4ac29cbb933dea6386de93bfb85638cbfb28:158:893 0x6c20359de6a5bd9a56e2426f82b7b3bbad1acb27:736:1032
0x6c265f4f2be09c9481fce7f1709f0353e66081e1:711:1027 0x6c2a117998628e4965c56bc7000d41f3030d0fae:171:878 0x6c31385052a58b8c2926dc024905e58920329796:1004:1126
0x6c392042ffb773035d3e97f9e774a542b49bbf62:252:711 0x6c3e49eb40b9237fe7eb37c348bdb566a9b0ae72:171:929 0x6c4435c16c4e8fc250b0cdac7cd7228d36d787b5:103:711
0x6c6cdbb3e3eaa080709138ff61b3c723913ebe3e:711:950 0x6c7b9ec2c004d9296e872ca375ee27d400dc488a:159:1095 0x6cc6cd019f8dd362dee5c3f02618615d3ae33247:711:1158
0x6d1577789ce295faeae9cbea7f9e62f8f45c3236:624:711 0x6d15da2f288005088099f0972a0bdc690c6847e6:7:285 0x6d1e3929563e56b0f37176a2ca89b3504f01f78b:318:390
0x6d21a03c8ea8a2e78125ec0413ae76d6aad4872c:412:492 0x6d39f79071adbf5d30a270696dc305baf40690ac:911:1044 0x6d69654390c70d9e8814b04c69a542632dc93161:646:711
0x6d7c1441168210b13912188532e836247dd9477f:115:544 0x6d81c9d2801f1a2812e40a6fdbc70ad985bb4a23:450:911 0x6da1f3ddffcdfa8e1b44e60469e05a80e92ae1cb:61:711
0x6da78a2087bad60d48372ad3e703ca35c9e896d9:259:711 0x6dc1f4bf9acad5b15c78a98e7eefd7ba97530564:321:325 0x6de66e527639c2b13a4b630a70937ee48bfd3141:335:893
0x6de824b1a421baf4f8964a5b26f985bfd871e371:473:990 0x6df6faba19f62cc5c530493f948c8d99c79fb7cc:412:558 0x6df70b8160f26c69023ca8bf021c6378df446378:571:711
0x6e341e33da8752e8dd95608812aa709ee047749f:672:711 0x6e4383762a7c37d39f55a91f583cdb3945575255:226:692 0x6e594b186768a6d62b0728c072f66feb198956b9:489:651
0x6e59b81132d23fdd982c92fdb9c712cf7da065a4:789:1054 0x6e61b3005fd3cba2fb0d082b5642d91f07f668a2:164:508 0x6e7d6d564141c01e7f87273cb45259511a6cfe11:15:711
0x6e827785f0f7ffef9594b347cd1372e13ee5f1d7:264:790 0x6eacc8a7a2711f3f1b99b11bd760ff7955630acc:711:992 0x6ead916a1f6d975170737ca9f6db946bfd13ce3f:163:797
0x6ebdb65244326d1ba5b24709a2a3f5965036741d:159:723 0x6ebf3b1f279317599ab54813cb302010cebcc396:68:321 0x6ed0462d038bc42adb2aa67c5767e343b42ee82d:131:429
0x6ef0cc1cba26a9fdfcdb0f46730360aadd570e7e:275:1063 0x6ef405208fab7b427c6e2e4eba3dab16e4d51b08:711:1072 0x6f1566048bc09ef35d64d77d9762261a00221739:176:1010
0x6f3268957e0ab25a49e4c11eb1e5cbe874bb4e79:469:560 0x6f411d7549709d5358456cd18f1c2d6326b7ec69:468:881 0x6f474b28a6b3c680c92fb91a05d5f9b11ebc323d:241:935
0x6f4abd7d60e92eba67abad7f11c1e147d915c196:508:939 0x6f5512a9ec05cc7ca1c878aaea51028c792152a7:166:891 0x6f5ff73f7a2c2e144ee9da665b60d3518012171f:201:711
0x6f91aaa1ee88d99120e7d6d071236a83991bdaeb:578:711 0x6fa64451d80725b5cfc5bbe00e0dbc5f35677f9a:57:176 0x6fb65b3ddc52f5d7380577e5502efecbddd93aee:264:718
0x6fb8213ec82a3f9f817e242a2d4957275a7009e4:574:692 0x6fb86e06c57bfdbbdb9fffa14e7c00c2b38448d4:321:1032 0x6fc118fe3c9ff9ac3199bdcb23bce871c8eef7cd:640:711
0x6fca704aad65705ddc70c9f8fc5eda76d006b136:192:337 0x6fe066172b6f9ebb9952ed07255d1951560f1575:176:1050 0x7019a6474ec5a9007d1fd5ce3cb0489910da9a44:949:984
0x70260cb77fc813eb501b12c3feceebca89155cac:159:654 0x7027814d13060b23b3b34126c912a852b83a0dbd:711:1023 0x70281d71548462d664eca55490a4875ff18544be:285:614
0x703a5bd50826e530ab94f1ab384789809b5d74fa:455:892 0x704ce8b08bdaaefa17d93da4dbf765cdc6f8e314:157:711 0x704d882ece0e1741baf9f1e419745bacd29567d4:812:987
0x706969d63a24172a6e00b62edc61ad8b334f4a6b:413:711 0x7073239e7c9240cbdcae995a163c5c7c608a50d6:264:430 0x70aa01c8c9056fc24db644e8792b5798f3ec3305:139:300
0x70b11422d1ba4016b15e139f25f146408eff9cf3:132:163 0x70c86f91110fbc4e2788eb99db37601436168f72:544:650 0x70cb8e01470434d9687c34c13ecfd618961711ae:159:1103
0x70e8dc901e59f1704e4dcea506071029e38fe8c3:426:1134 0x70f4df4fe0898753803ea88a0a726010e91c0d3c:711:909 0x70fd0e67298ff81b42fdea201f72de40006f4277:159:1024
0x7110c215be15eef68c81a9dd5206fd4704373f4e:159:547 0x711392b2f8b828be09c443e23dd77c5ac0a81b17:159:451 0x711904a96e70dfa77103539e4dd02bc2afe38e5b:473:668
0x71287b0ba6317857e528b5b5f26b87118f8a7e89:711:1121 0x7164b04f50dce51a37e5d4fd68347dee4e8365a6:264:476 0x716b2359476f63c3e6a5f8f5dde85f793594ec00:360:911
0x7170d234f4d76ca78773ab3a54eb989a0a7cd8ec:148:711 0x7197f4ef9228d6a5c382093a417f3b8c4ca4cb19:711:905 0x71a971429e45e64e0ac49946fee55d3506cf8077:163:548
0x71aa5ac49c886df4d34d7d0e7b2fcdf83ea75b82:40:159 0x71bb5fe17b0818f0154d8237f2b08735cac0bacc:159:267 0x71cdae730cb9098c2998b8c6beacf449def75efb:241:429
0x71de360d245f54f2fca6823fbad1be6b00635ac3:711:967 0x71e0bfbf9703e3fcc8108f6a866ce6aefaa57d02:390:478 0x71eb0ef149f23a14707d432190cb2b23d327f4d9:711:1149
0x7231ac92dcbc172a7182e9f7a01761b9bbf2bcba:290:308 0x724089eafa3d465d3a656cddf14a58d48210a150:287:711 0x7247f1d743706909fa846abaa3dbd29ec1dba524:355:535
0x7254a39813279068705d51d717ee1dd47a7a531e:711:1147 0x726902a44e2c6a44e5344dbbe2e4ef2c26e013c5:224:396 0x727a4936cf10aa4a53780812cd2349f154f7338a:231:711
0x7285fd94508843214f5651e672fb6b5b116d39df:264:934 0x72a9d38b11a87a44f2dd30a2fffec9a7c1765cec:225:901 0x72b7653853837f36edd985bc943369f05d138cfb:568:711
0x72c5466f87a1d2bfcd1b832bf1e6f887d249cbe5:341:711 0x72c98ecf7630ccb850cb4ca9cd674b9976811901:183:711 0x72ee1a247ffb847ef3d5a7998ddcc29b832cab59:159:974
0x72efef48ad1d07e247e6b8a477f7b7c97c76541a:510:1032 0x72f38e3b202121af55ece6576f4883503795bb78:321:393 0x730708ff04563aeb8cc508fe79d7d938c2e9eea0:159:1055
0x731c4d4d44cb0323e7dc932d32b38fc4d27f3d64:711:790 0x732c635753368603ef6a7450f59fcc0bab499edc:952:991 0x733bff024c5bcc85f4d661edcb94817644811aa1:160:711
0x7365e56c11fa0105deadde73335349280b126b7e:806:830 0x7376886da5e892d0e7b649b9b8c8c357945534cd:344:508 0x73966837f9ac9882b301fcb781fd4acb491ab891:711:1006
0x7399038fb910e2a0daeec282841a1f97088315f3:795:1002 0x73b27a9ff6dfe6cba99ca22cd307046d42f2c2c9:678:935 0x73dec648225f748b95120c9e16f96fc079119957:652:711
0x73e21dad961c38a56b7aafbca5de94e4d5a26ef0:159:514 0x7404d9a7a023ce631dd4fdcbe856c41984e72d2a:476:508 0x740a40dd94826fe9dd8940c1ea0210e9252a6eae:394:689
0x7411cfc0bc3bda1c379ed5735a5916f4803e335a:319:508 0x742c89c0744ad768abc9a3645a5ed33dfea92bbf:264:543 0x742d617e3bc36c51026f3e08796759d8dccd8970:405:711
0x743e294f5b71248633a64058e7a9aa5190e9dee7:711:1016 0x7441482215f3afeaf7a5a326fb333be21702ff0b:115:159 0x74540183d56f1d9eb897781555febb8f7dee27f6:27:326
0x745f1faa758f81f02c4408c02689bd1e758ad77d:192:893 0x74b8329933349468937f8f90caa0c677388b36e2:806:911 0x74ba5c5033a497c6ec52456db41b4341c4e51c93:174:925
0x74c3a0dfd816957846182a53e385774218336fc9:252:508 0x74ec91ac409cbed721ecffcca968bee604a90198:532:711 0x74f8353503a79f725993a0d3bca71858e9147ec1:1032:1106
0x74fc29b88ee75e64d8855e4ba0c27979aa8993db:727:897 0x74fcb01db02c9c0d4cf1484b340e148600a829d8:692:707 0x7516ce8a3d0776f22ddefbd4707f6bfb146c8790:507:711
0x751b60efa5a9fd1dfa8bca38aa268046b2406934:272:711 0x7532dcda8c953cad0df23575a611f455a79f7fbf:676:935 0x753e798a55c6a606fcb2a75b3aeb182095e42c5c:250:711
0x754829878ccad9a010616a023ea513b35617dd06:823:918 0x754a4c10b75d14bb5000e41deba86d4401ef01f3:68:412 0x755c8d172df2a6173a9f40621b9f3e93b59134ed:612:711
0x756be9b0946bb68d60a7eafd8124ef487365e825:158:951 0x7574892e1aa4c313bf6199cd34163abbf8e95f1c:441:622 0x758034a6ac37361e93e571397c66f1e9ae4cca37:149:473
0x75bbd728a8eca38b722882f9deb347358a7a6ff9:615:711 0x75d2f9682c3600e1f76c682975a0d6a41e2eb81b:486:711 0x75d3ca9657cf1a2777dbd3019e029f59d4e3839e:893:925
0x7604ffcaffdc27bcabca71e0aeae005ee1990df1:308:711 0x760e472c1db71cf9a969983f6432c8a2ce01b637:390:795 0x760e83fe16595c506780bad4c84306696cb6e914:789:1060
0x7646120bf13dc141de1ea7c112457851a21930cb:436:1032 0x7695941c78a261c19febe7eb7c783904070f2092:557:911 0x7697159145e8db3f13a311e740342f20de72aec8:330:711
0x76b82fa892395679bf0027afbab014e66e6bb92f:473:751 0x76cabead4b9cdcd9947f6216271688d4c7d0cc5b:531:711 0x76d665134c991376104cc96d7744952890a895ea:134:711
0x76d90ab668a70fa78eb9f5a675ee5d916ed39ab5:264:887 0x770eb9d161e260fd36170ed19fe9a7f2d44b8a54:390:846 0x77260d005707e59985a9750a22a5e6e67030048d:264:1149
0x7730f3200cafa163ef8c14434d435c79b4df055e:176:1047 0x77373d4d1e40c944a7756ca3c5ce1afa2c1165df:295:711 0x7749b0584aa0610e93b7f3425f803ce4dc059a84:404:1085
0x775040db1624b1ee6cc088f80809d4c34b4982e8:159:260 0x7762846795773d56eef26f4e5beb030ca973ea2b:455:1059 0x77754c7f674b7b8adb7a5524b169a5b7dc3f5b44:208:897
0x778b23459e7e0bd98032f6e08d741763a4281148:244:1127 0x778ef547349bb339e59d924ea424f2d837c39f1e:355:711 0x77a78afe137d5f03d8c0b8cc9ee5363706d3900b:95:149
0x77cd04712e6b807c84e36231a814cc2971c67b79:492:935 0x77ddb71a1f17f03248d379f2ca4f4918458b8666:727:1091 0x77e4e36e9ab013e6d48b34836b61441c328b1738:711:868
0x77eafed2f2d7d77db190c4f6dcc9c2e1c2e78e88:342:544 0x78039aae72c8809d5e75662712df8a820c12b379:577:911 0x782cc7711e988e17b472502b4f5353a9123bb0bd:52:895
0x783bad3955cace2a4c878499103ea1bb9211d307:359:711 0x78541dc29074a05d2e0a32a49b3550236bbef755:280:508 0x786e03f12f1110864d64b339b23d7962920ed3a0:176:893
0x788303b49d4378e2f012cca0b2ba6ec833900188:711:859 0x788c50d8fa390d103c7d89a6122e8ae8c7343344:711:729 0x788d3ebcdfcc0c114197bb5fe458a6ed81bc59fb:124:264
0x7897bec5070fb1c422b1a07d73a420441095ddda:139:920 0x78acba74caf1605c67ca2b19e6dc356ce808388e:159:895 0x78b685215763b292669f5c7bb485be81c527c7c2:95:847
0x78c9cff8992bb5a329e80b3ca107213c77a48817:556:711 0x78d1669d9f3e38cbf2ec89d7c2f247d2d11bb9a7:78:1008 0x78e4731e37ec7329ad4c948d9789ac95b8a35a42:445:1004
0x78e6df0d858fa338d34bc2f51b5fe712ef511cb3:711:1126 0x78f4bb1e60778a79c1584512edd8bc3b61105cf2:230:711 0x79045190e102ebbee5b5e61d8549fab220a8861b:444:711
0x79146db4cc35533d1defacfe841075b800e6543d:394:860 0x7922188d0943082c8c301ed354b4522f792e112a:264:890 0x7923f47f7d3fb7ef59e4ac6ad1b627ff5dba0f15:711:824
0x79332f07e1223e62255f74b409cca9e76adcb42f:289:318 0x79358dfd4001d6de6903d21356cf4cbe4102a6f1:412:653 0x793ae68cfc81d1e393095a7e8aa0d8900c3eda32:717:897
0x794443f7b986b59d87d0a30d6bf74b8a3e63b089:238:390 0x7947b57de23eea50d075e8075b3fe5bd44d9bf33:429:664 0x79510002ac6a1aebe6e0d500017d72c335e5d7ab:577:944
0x79532246a12beb2793dbe5b6bf6247a63997cbc5:182:711 0x79564df39c2e330d91ccefbe4c3a83e4d0b2e7b9:711:841 0x7960899fba194ce7313ee4fcb1567cc9c1fc25b3:56:711
0x796d052528249c834f26087c2c807b9185238d67:305:508 0x7976d833c78c34860ab00b047cd191a16cf4487c:176:886 0x7994d526a127979bcb9ec7c98509bb5c7ebd78fd:711:872
0x79a48fb67f95403ad41ad2b39baaf0723f68c387:474:955 0x79aabba3827036478b0038aae53e606dc41d2a15:543:949 0x79b03bcf250810359c120d6b52009bf3e173c678:130:504
0x79c363f62f483842045e218d9d4e9dbc9e67b21f:63:1063 0x79c5176aed80b66e23a8abd0fb0aa3885f3aff05:650:652 0x79db7514beeab1320226ecdf66669925e0246716:159:1071
0x7a0b9916d620d54fadfd4139180deea7e3fb4119:9:711 0x7a1ac9ac7d1143f19304aa35516802678f1ed38d:685:830 0x7a1fdb1d12b4bea7ed65fe725df2d22a0ff9a2ee:352:711
0x7a2068d06345f6247ffa52b0b0dd46b1337b5e47:393:473 0x7a274c765cd4a4201cd01cb1bc0bbadf7638f5c3:711:1139 0x7a42a9c84130ffd0cb5c928f0f999f399606bf56:248:711
0x7a590fcb06b56127f10516fd88b4c86435e2dd18:560:1153 0x7a65c9a126aea643d4d07348e1f04957c927ede3:257:711 0x7a8ce387b6e2c672c1a54397e1773b2ed23200bd:711:1066
0x7ab8f31751cfedc3987ff52d01afb9e3307d9f87:186:955 0x7ac480f0725989b7eaa9b7e75adef2bafd1faa37:438:1032 0x7acf21e5441e29ae933600a20b08865c87f89d65:186:711
0x7ae5996989dfc4d7cae3c8896397f3046a21518b:711:1093 0x7aeef3714f120e4ec7724dd0173cec064ac88c5d:7:717 0x7af44199b1fdd3ca2b0e4156192c508af7aabc91:545:711
0x7b0180260a8a64e9fae89b8b0dfe83e94e9e2003:544:1012 0x7b147cffda08240ee7ae2878b1f39714ae103103:176:325 0x7b1bc910813756ebf0ca375c7a4c0fc99747d945:477:508
0x7b2b6a5789bffceb7d65ef93d834cfffc877e702:508:1042 0x7b3cff0f2ffb41f4b2d51ba40d1cb46c9f2327d1:464:508 0x7b3f0c1e90bc6c67255e05a5a45f80ab249ac486:243:911
0x7b437584e27271403699eeb21b1107d343719306:438:711 0x7b437e45ad6218fc5c7db9f28075f490ad3ce405:384:393 0x7b4994735fda6849199a2fafafba130527e607a0:711:794
0x7b4c927ec0594dcb6bc57c648496661a7ea35d34:33:711 0x7b5bf8f1c16ad5d664890c8f57e3f4cb40acbc79:711:1086 0x7b5f8401ce11f9ecca18f1baf532839900f6ed4e:181:651
0x7b6fa1ffedb73ed2a3f0bc5c9e34b98be2f7ba3a:159:632 0x7b724769450dea4f97e8955ad2f8ff5dcd643ad9:372:394 0x7b904b9b9904867f561385ee5bd02a1b62960625:91:711
0x7b96c6d55c0d6f2dc21c7e686cbbf204cda59cf0:200:911 0x7b988e671ccaef702b6bccac9ad0d441900231fd:711:1022 0x7b9f07c9517ffb24f7125b3ce24a904e5a2c889b:159:171
0x7ba2161b6fbe51ea4cdf61881b6c853ff88ba34c:264:660 0x7ba802c973459593b9b7870ddfa089ebef18697b:159:494 0x7bca1c997c475eac9c61417e88bed158aca757f0:452:711
0x7be5570706eece243c77bdf9561e277b8af5bf08:188:955 0x7be5bb0eef37d1bc3f53a1b6d9d9560aefe3ad38:911:1125 0x7bfeab25cfab90ee3f0e5d6f85a321e99d79be39:711:1104
0x7c176b69daa13dea285ae34011ed998a8ac16bcb:508:786 0x7c3cd83514f10929f12633d14f91562375de8120:497:711 0x7c439cee2188a255e634e68472ae1fe5ab2cbda6:711:846
0x7c470bbf3d4454c8bde3ede37972fee5f79fd272:321:391 0x7c69b191990891392ea6909e5c8679e16ae9efd5:461:711 0x7c6d04ee2aec9359367b068893490ba20acb329d:611:711
0x7ca1e46be7d2cdccccfb532c834201cc29da54b0:711:971 0x7cbd8cc10a9dc21eebdc0e28314561f81732e2fb:423:711 0x7cc0c67380696f5b1e6d4ceab325a1b67acc871b:711:1143
0x7cc19b3e61e0b240fa727156e66d3296b43c496a:817:836 0x7cc6c66b6debd6f1f04317478a8a11185c0fa429:394:789 0x7ccd90f3e865cbf5c29df5dda643a191487bb76a:936:999
0x7ce938f0d7d6dc01ee3f07f3271da479bed4cb65:594:711 0x7d16e3ab5a1a47c249ef4ddce6dc0aad651fa594:159:898 0x7d29de7194e2e171688f956cfebeead9705b7e75:700:727
0x7d39200ad1fda1662c1cf5cc76597af5a5c3298c:711:759 0x7d52a084db5c8a0f51b3b1828a12eaee8c25985f:711:900 0x7d535554d5e424d1351182de6977670b9ab45161:528:711
0x7d53d62af750459614c152e4d730e0bb5eb1fff2:159:744 0x7dbddb5260c250103a49e0ee3f75df9497373a33:176:406 0x7dc4c5604f3fe394b4a1d6ff0bee892739e30c0d:283:1032
0x7dcc9c6a682e4857f2fc76a82b0dbc900e047707:403:727 0x7e0def98476347a827de4d2a546f500263db69ae:340:711 0x7e13d40c172262258e9b583fd4f0cc0917b54f08:949:955
0x7e437a8347bf1aecaf4f6b3a9ee8225b0d739fad:731:793 0x7e5ef6f8a13c2de58b653afcef8c5b2c7ef18987:409:711 0x7e663f0e282f3dd00295d2c909edae01c1500a65:24:264
0x7e66a3d800b3a446e93aff1a875b54c3012ab425:114:711 0x7e712c033cff1171ef56b6b451a6a81cfbfc98e1:159:1034 0x7e8195ee649b0c2a74bf8f09ce8b270cefbf40ee:70:650
0x7e8a458eee647c95b98f8e8e0b9b75cf570fdfce:159:618 0x7eb24a076fd9de8c75a0b90566334fdd7665b006:711:716 0x7eb74455065328544e1bf3e5005a4dcc1c81ecc5:429:1028
0x7ec7c3a5110dec7adfe656002091486dee5e969b:895:1153 0x7ef8758f0befcf44e6309f6cfbf79ec97e3461b4:424:473 0x7eff0286f3cef671d2f72f6c89f608a54054b93b:86:159
0x7f0170c879b196844f0e77109bac7352e2f95cd0:598:727 0x7f0bd35e4b1187b9c29c116d62b985dbdeedbdfc:700:711 0x7f224fd91190c5f4a88330fa7c14d73492ec36be:264:889
0x7f4fd60d2fc069ead3202339b9fe0162c3337618:75:1032 0x7f609ce182709a732d2f134ba95b29593efd0d5f:318:455 0x7f6448e470994e8487464e836cc8dd01119b946b:372:711
0x7f6ce98830f79d9c4e62014a73545bbccc99b504:692:814 0x7f6fbd1500eb5c9326729aa84bcd41fcdec54611:159:187 0x7f70bf75d9cadad6f9c7465999fd55fd36156e01:610:652
0x7f71cf07aec1f30a76b2141e491498387158da69:335:692 0x7f90d6c93f1b7d59a6ba59c04586ccbd8fb15b95:543:798 0x7f9f29423fb821ae8ba9a9d840401ba2534907dd:257:994
0x7fa09deac03b7116e586fa5e2800a880370142c8:384:716 0x7fa7354a202c4d97d6d1d88676f66dde4ec53710:994:1027 0x7fc86a04b82bc30b1cb1b76aa7ff48e11d2b4e35:711:1008
0x7fd11702642ff19ae3d5c40bb1f7ec20f52a1d4d:429:1153 0x7fdb15c89fbfa539b0fee11e92f763ee619a3032:711:1155 0x7fe3e9c49799483879b5925f30d689c613629b91:711:860
0x7fee93613f0a4739daea54c6efd0871a2caa8b7e:521:979 0x7ff056136df206db0c623f82a58d9c6c022ebd97:13:893 0x7ff1eff2c1479b27649c06a4dbbe677aa5794079:469:858
0x7ffaf5fbc158df61a15f80051782bf9be3fad0ab:579:911 0x801277dc773fb005083b67ec04808ab88423c3bb:19:264 0x8018ecd23e3c937d5c0e403178aae138ca9e88d5:171:254
0x802637b247d2901107a94365152f855b8fc038e6:390:789 0x803ff1f08b6e0df8940e35452ab18e2b821a4980:412:640 0x805cf3152fcf94eaba2b4ac3399a70bd64155be7:171:636
0x807255655dd2e2a9ad315a0aec8febd9ca078d79:562:711 0x8075c754f612087aa85e7f5cced2b82fafaed9dd:711:927 0x8080bfcde0b12c97834f70d6f7c5ca876c3c7052:478:1032
0x80aebf8b7278a4a992099ab5b5c3fa95bd1415f1:159:994 0x80c3c8eba5751c4b59eb28dc0e37f95db1bd1070:264:1021 0x80c52d9bb7054f0547d73f7bfa88010f3984499b:692:949
0x80c96734dba975d3555c7ec2c9da9e3c0bcec083:264:683 0x80d4e490a69ca54d167dd13e33450da39cbd6058:197:711 0x80e686b513f52e0cc6ef71e7f44e247629719f65:6:174
0x80f9542838c4473b169158b45ee9b0022b851a5c:342:602 0x8102ed03617d573ac3af9d2d8aea2166ac97603d:98:692 0x811561b9af34e6a14392d2a98aa28b7969df90a7:44:711
0x81190798b09aece1d05c348acf8007b7c044e123:484:711 0x8119c5d5d5587efdc43f37c175e4145de39d7352:592:711 0x81318556b9fcdbee620a2a7475de4f540af95583:711:1099
0x813b8dd53e282609e79d7c38c10922f754313ee2:384:1138 0x81a51ab581052c6d8b375bf29dbfbafee42faa53:216:770 0x81a58f413e2af5a47ce2edbc549b47d15d256a49:39:711
0x81aa101869d10ae852e21898b1fef37bbc79509a:102:159 0x81eae7205d29c1db12d29eb0df0876e41d8c06b8:711:936 0x8200a40af24465f1d499e2300ba1281edd6d06c3:890:1004
0x820249b0aa5715574a79550dfd8cfa85151dbfb0:711:820 0x820cf4123f3cfe4ded3bcc7167b2c583d44ac970:159:228 0x821c33d438dc4e12812cacaafbf4084d77c6faff:27:158
0x822318880a69e8cc8229f092e4d043bbe6e7a6e6:264:562 0x822db39fa1d7e51aa54a7d0d9a6b5e8d6a7c3e11:711:980 0x822fc707abfe2b4fb2e8bb8629e4732f8cc26eef:171:671
0x824c5b51888a63d61ed24ed3503614d0c25e0ec2:31:711 0x827fb7a64086ee2ec9ddf5c3fa70b8c48d0f7bd0:711:939 0x82b43fff9c9a6f277771c20cb414bc7c59bdfc95:671:991
0x82ca821f0dd45db0d329321ae3a4e8ad22307818:755:1032 0x82d0d9ba9aeb1792074218b70eeba3dfc0a40563:444:473 0x82d171b16e567ff263759b6722434dc7ac7a93ed:159:627
0x82e0cdf09ac941c06dd38309f780ef915368e1b3:584:817 0x82f80c2b876a4dc6ca159f38bf34e5d5eff6d48c:130:711 0x831fcc6738a5c14f5739d84db2724b92f8e92246:105:711
0x832f82d212f01cf66c8cf34b93a7ab8c07a286d8:974:1078 0x834fbaec0084e84ccd1e077bd71a706bcdad484d:78:326 0x837cdc6d35aab9f29cd7e387115187de0395a69d:264:703
0x838c6bb8c41b17c18f37eef03fc67f59c9ec9824:508:758 0x839316ec65f99bbb1fbf16fd152a29bdce03d38e:315:412 0x83a859f330f095717536d205b60c95f8212b9608:419:711
0x83aef6284f7c3c9e6b8e92114011eaba63636ed4:412:664 0x83c0699f55ea224e81b972fcaba8cc8abad23ba5:159:857 0x83d9087968c46596e2cb588d10c683ecfb8c9e9a:911:1152
0x842840482cd73ba404d3a5cf02056c71cb3538d9:171:977 0x8429c0b89fd9e94cdb5f1ef183f288e9689f9d51:711:848 0x844184c868681c7a512cd34beb125e7cdb8195a1:394:930
0x844f02577dcc0cac07659df8886f28a8d3f730ac:692:984 0x845ccf27fd7b088a5188ad9bdb7c3e806b5c3e6e:508:537 0x8460972fa5043a982ca6813d3808b7e93eec1b6d:130:132
0x84698bd5caf7d11afd04b4691c76f1d5271553e9:264:916 0x847fd88afd74652598eedd7173a76ad7d9df03a7:17:711 0x848c0c63f3026a236318580a20f098913702070d:33:159
0x848c49b871c11e7e78b8f8204324844d0e0c855a:711:918 0x848d6c79f9e99ae88d22f08d80cb9acb581d8380:797:972 0x84aedaa5334d06b94200a1d9c46c450814e43f6f:159:524
0x84c0ef94ecc2aafcad776e0c99711492d9cb73c3:207:716 0x84c424e8cbb6a06903ecd8eaa2bb8b69b71651c0:0:692 0x84cbbccb4418d49a6c3809da486e0d4526da00cb:473:1027
0x84f9529c4c97a9f58b98fba06de2603d8dec8cd4:115:1114 0x8507ff4dd23868f31e0c3e04253d8b8c27f9ef8e:334:1127 0x85091b00059e679bf4c74c666cc003f5a88b3100:633:727
0x8512c64c689e85e26262c64ac69de609d6a7f216:727:1103 0x8520e64b8da9093866b6dbeb3b0b03541df3be69:711:1053 0x8525383c587856b7037146011c9000c0698ba1d4:189:898
0x852e4738ee9561dfa87accede3372222b2ebeb3e:337:650 0x85558acb57e5236e39c087c2c2ad5e795c0ba8e9:469:977 0x856dae0c6d94eb13b5321b0f0847c9bacd7afd23:159:543
0x856e442c0748de6d0585a4f600ee9db511e17fd9:159:509 0x857bcff9a20044a4fba5966b65529603b6a927e1:285:555 0x858126dcebea41a81795cc22412717abbd115a80:239:711
0x85a5457851c994357a953403795072c87bc1120a:78:943 0x85a5ff7ebd3221372a7a7c0d92c6f6fd7f43155c:159:601 0x85a7a23250875b9644447484f29b350d76835792:171:1148
0x85b34027a57a682d98c349c22a5cf1e2e41083e3:711:820 0x85bb4bffeb6e56bb81354d6dcaf4c05f34990666:48:994 0x85c69d119a583cb9a8054934dba15f0ba6c19b8d:690:711
0x85dd49ca655d68ec4f1429c83b21c09a9e63adba:171:253 0x85e50a95fd6ee04fc6aa6587c4d9121a01b9f08c:974:1032 0x85e918049aee6f4db9785a7d74466bc9da227a32:149:455
0x860d25c621dbf42d698a2c988b96be4389b579e4:159:702 0x863e53768d905d2b8d62190835e90b594e2f86bd:33:115 0x864ca4a213a247942d06dcc9f5c87ad18096faf0:279:711
0x86635caf29780c20bfdcc5a3a65cca1c5b81a3aa:393:893 0x8671fbff84d9944dc6ce5c593cebd04b37c8ad57:691:935 0x86777ac5e84bf39f07540fcee6679a39434f43a4:711:750
0x868e95c6cf28557327ee881c904c7665e4235c35:727:780 0x86977db2122ac6387ca6d0710c8153cb9dfe31d3:711:773 0x8699c9986a244eb8326f0c08ae5b12490fc54924:711:878
0x86ae2f21985541af38819e193fd6d71adee447f8:527:692 0x86b4f4a82223bb0c89d9408cb6a9554cf63eb94b:636:692 0x86bd67fee6b7c91d6965b9131cec522e188b576f:711:715
0x86bfa40e2089aaf9ff04f448cc086c3daa3260d1:273:473 0x86c25dec29bc2e25e8bd088389efdcb4b7fe16f6:795:801 0x86c8bd0819e4dbd2fb98bf7dbabe74f4674e15de:393:858
0x86ca2c151235d45212af0d4e97d775afd84f44b5:350:711 0x86e57402f6268dc720a857d578c1df94b0bba8e3:711:938 0x86ed5934e81484d70db849aae20ecc77dba0ab8d:176:272
0x86fb1c8a11a7eb00013eab366706b4a927d252f9:59:264 0x870b64f5ccbaa5de0bd818d14bc54fc7271d4d2f:429:711 0x870b9e04d201054d1524bdd49c29be670e965743:616:711
0x87232de8b92de857dcaa1a9e78067def4718ee06:390:1139 0x873459a220ded77c48132580b8f86307a6f04889:409:560 0x87362194e813b9e561362c34a8c2d76912d469df:200:264
0x873d030451401c0fc3795d6b4b02c857035e0e32:437:473 0x874fd5a658383c891c0d7a0ce6273ddd81b10cce:409:963 0x87634cd8e0c1da066c25de8bd45c15aebc9279be:264:755
0x876cb9ab20c5efc069d78e977f86d2899a27c19c:18:473 0x876dcc93a819c6d3676875a0f39891b98cc25771:78:1036 0x8789e349469027a4bce6c770a6c4b738a2bfec78:264:778
0x87b20af0366ec1a390562af739cb535725c0c376:516:711 0x87bc28294f1cb0cf291cf674abd103762b34ac1f:246:754 0x87c0cc3c7120751765fbd400d00cfc01d34a2f98:679:711
0x87d7a8ca44eff8c74971ad83eac239cb3a17bdaa:165:744 0x87e3172a6f5b0231408e658a1136f24620c93525:92:1032 0x87ee5521dee78e3adda404e4a9106532b41fad76:727:1131
0x881200b8c0bb2a0622f4d6c7f990e4573c5ae4aa:135:171 0x88371eada5e15b5cee1b192f24e85ee91ac2ddd8:69:711 0x883723247c2b00814c90d6ee23ea6946825b52d2:711:803
0x88385ca4ebbb4175c6671cc33459ababa4ac726c:592:711 0x884fb57a14c6e8d5b820c404af8cde070a9bc21a:264:591 0x885cd448aab814a7237cb5a8acba593262599876:582:711
0x888067bc9e05c0d8626f62507df9b3b913745a6a:126:711 0x8894ff279f97f50f7c69c889267dc6319ad462fa:570:711 0x88b1957d4b1ad308511ac6e132b153cf747e72aa:711:963
0x88e01887f22bf053285b36eea9b256c8523e8d5a:711:995 0x88ed1d1e2867b0e2b4fcd59ed7a00485cf7d612b:911:1054 0x88f9a3b11e47f45454c468031525537b698ab59c:720:1032
0x88fdadc342402d996d895b0f69684e9ca40e99c8:201:264 0x89063d6ea300dba2a63f034363e4f6320169f0eb:711:1039 0x890c45c77ed2e4ed26d2347633be780acfef02fb:594:901
0x8949fd137f208837fb73fb4a59f074817b44ec68:138:711 0x895089501f3a76fb35bf1f707d527f4f85c01a8b:159:480 0x896e5f1741d7d1efbfb501167b0bbc6aa2398354:663:711
0x8979cfdf636ca5f68e3d33a89463b533fdc0e8e5:501:935 0x897d9896b2579304e0e75dc36f0091b3e93311f0:711:759 0x899e231c3e7d3d8a8a2eb611e94937377fd666c3:264:879
0x89a1e09832840c29f882ec632a1f32478901124b:318:728 0x89a34f6ef3df75233a3e37dd20f4b2310ed04925:789:937 0x89b2e4c9ad70b4f0d39b754053cb5d3b64d1727d:711:934
0x89b5ab44e94f87282574c2126e6be923a808f11a:131:935 0x89b7079698c66a0e5c70c2c0b2f54e702c69af40:897:977 0x89b85aa5bde825e7d4af93920030040de575beb2:700:1127
0x8a41dcd8cfd5f34f9ba9731fbdbf34b45b1b41aa:334:711 0x8a6eb6cc997fdd6431ba942b840bc0ee09fa61c2:529:1127 0x8a75eca2e6928d027f976aa0b956fb6004a531fc:711:804
0x8a7c1d0345a1569218b6895d570cf84e45e0c5af:264:1012 0x8a910a491bce05e0d16285672b439499ea713309:252:264 0x8a9be0dcf3167cfa7ffc9f55322296052903eeb0:225:711
0x8acb51003e881e8149639eb24e92869202d3564b:17:711 0x8accef3669fcc7a39e95ea7f2a3dad67f0c1ab30:192:770 0x8afb35da94f1abc23c1689d06ca205263a888df3:573:711
0x8afcc39404531cc6f4edeaefd58e45c185deb071:245:711 0x8afe95168d3afb2813c2bc7457cef48079102e5e:319:1032 0x8b09fa947ee92f325899e39bd7b31910483be780:394:1062
0x8b16ee87693174d255d1eefecba35a146f539389:682:933 0x8b4aa3070eba55f897519f441e4de09b3a20408a:169:711 0x8b54bea3c21e994d112620bbbf4ff84de8a7e982:159:560
0x8b7b4f6f76c3e511e623366f947a38aa6bc07b0c:711:760 0x8b7d653a7bea00243338b98342491a6c418ce037:159:893 0x8ba38153ecf8de3e3b694d3bb211772597a4797b:508:1037
0x8ba42da127c53c97d47e71e31b461e751ecc8835:539:711 0x8bad44c7d6ffd95ed92b4693f234b8ae0c545942:192:858 0x8bb3d5fc6d3e14f1c614f577c7d9868ca89f20db:343:1138
0x8c09630b8665e37a3df1bea7c1236fbfaf7c650c:711:1088 0x8c39d2896669267bf1d3c6181b930d5cea8347a8:628:711 0x8c4c5dbdf6998b6f2fe90283f3b17b8d62603f37:136:711
0x8c52470a05eeb2fce4905688ec59bfdd32e71d07:711:801 0x8c66b7e00eabda8191ea2cadbe23b53fa552f757:143:711 0x8c6f67bbddd6a434e43a23f41a21c2948f17e07c:711:1041
0x8c7699d5d18a660ab1d2c6b93919ee82191b30b8:55:1032 0x8c7f926fc721b369583d6631d6c540001321566a:250:358 0x8c80024d70b2d00c28ebeed0f2beb90554359fc1:159:490
0x8c83939fbbd337d2160d1ce8939af68430579922:408:711 0x8ca86c614f73d5ff802bb82ff6973ec93972e93b:130:974 0x8ccf9dc6154e054284201db9405435d45b59a96b:176:1101
0x8cd179d760f171c3c6d2f54accf39a5da7a02959:159:306 0x8ce1b5d50b24909e5caffa77c55a10c7a0609ca9:508:606 0x8cf47ff538948c7027fed9b953cb88017948d54c:711:959
0x8cf7c05788b86db29d31c5f2c0d48053d56207c4:159:754 0x8cfa11d5864b31110510635fcce1814591742229:171:921 0x8cfb4778cd19c57538c2a77f13ef9443f00e29ea:711:1137
0x8d00e8c3b4a383fb9a5073bcabe50f62a93a1c4f:159:637 0x8d2153bac92be1de68662972ecf6005ace1719fe:711:725 0x8d33697caa16dca46697c413879c7c41e590d898:1032:1121
0x8d504a83d7ceac4d4bbfc62cec720ed7a33d580e:159:566 0x8d6220a29ab1e3efb0cba503e61573ad031251cd:711:756 0x8d6ed2cd449926f04f055bbfd6b2d838d5948b75:893:1136
0x8db3afa29f1b4dc7d8118a8ff2666fb744ec5b98:711:1075 0x8dbf08fc611130ae6f3f756e4c228a12e5e1be41:224:1043 0x8dda366e41183f704a2f3cd08015047f473269d0:710:711
0x8e0030ac3fc83a7a5d6e09173bf03c9f248952b4:688:711 0x8e00a2fa87ddecee8713a670b225313f0620eaf7:229:711 0x8e00afe30de9140a8ce8bf6d2c41646b30312775:711:919
0x8e0ec6e9aa1be57e18e581be38b4b1ee75db1e11:711:1010 0x8e141612df1a343526a6b2c7c78ae77aaa1b6b92:508:683 0x8e2187804353e85be87074a8e59d10a0c6790851:711:982
0x8e390224fc7f1a01f945eb72d7d1766e25dfae90:290:821 0x8e6d99c8ca10c9bfa453e52c533e42f76a1471f3:390:925 0x8e7ebac41a289250286603af6421f262c0189fbb:114:508
0x8e8f580b7bf681644ea07ca8128f087c709033a6:817:902 0x8ebe62d5e9d26b637673d91f56900233d6a4910d:85:711 0x8ed83c6bafe55b666e61030d8fe376a153a692e4:521:761
0x8eda982f12f3402a566ed324e4bffad89eade076:813:937 0x8ede540d1714dbfabf299314677d848b24fa1c59:130:543 0x8ee22587a1602c66f7079419b0adcf7a1974e300:437:508
0x8ef028a3c81d3c57c468470173623c4afdec3a1d:420:1027 0x8ef340bfcf5e51f383160bbb79731b52a1613635:171:413 0x8f0fe99859c12f0ae39392bebe1b9f431d00a801:10:473
0x8f212e762fe93360210bd5a1d9c3e8922342bb24:683:711 0x8f27dbdc128abd0dc38969a1b3ee9e17023bc993:264:287 0x8f6dfb2fa2f7ccf9d7106e96207d8b947a89998a:707:711
0x8f947e947179c97611b7728ecbebad381493b51e:394:518 0x8f949d8d776258e61bb57ec82ae77216f72eb842:835:1095 0x8f966b0ca8598366b9b9b08192f44a1272ec6909:711:890
0x8f9eb9cc660cce7c18cd39c7efa7f49279705a08:12:390 0x8fa831094cddc9ac1a999dafbb3d44a3ff7a0b00:192:1150 0x8fb5b62f0c538cafcae4b3c39740418338523dbf:508:1023
0x8fc875e78305e85cfc30315c090122607a74d1a2:711:888 0x8fdae190a79d488c361a52531509f87258b1b5f1:558:711 0x901b940b84e9d386252cc506192138e86fe3c1ad:633:711
0x902dd4cce416d9591acf2f02ac11f503109f19a5:321:367 0x902f42803f56a848a114e025526754d4a62a8f59:413:560 0x9044bdb6bf9733738bd6b745f34fe3421ee5d578:939:1032
0x905f8174f2b634ae8b977ceee1222ac07096aadc:271:711 0x906808192a9ff00979544272658c3eb5bd006736:159:433 0x906f5df05c63621d33fc6a0aed92c47a4841dd67:321:872
0x90751cce4511c6a7f882a6aff14888085171e952:241:390 0x907914591a3370ba400291d9e89db821510f70e6:711:1140 0x9079a7e62d5b68cddf6d1a31e744068df94c466e:7:731
0x908b5490414518981ce5c473ff120a6b338fef67:711:1025 0x90902bb18435fb08e984f8ee0b9b2eb46c8ebfc9:158:984 0x90b482ae5623a35bbe3f341f238642356332b9bc:317:394
0x90c7e279e1460c845976d1be6730b2b61d105ae7:714:795 0x90d63badf2ca72013c9e73516ead91a4b7308ca4:552:650 0x90e271be33c65c7a6c3f511058ebe54ac82895ab:320:692
0x90eaa880e2b7a9b242b9fc36b33816ec53b937f0:139:192 0x910a71b0000aa8bc3701046be2d41d13311fc7c4:149:955 0x91404e0aeca85a4a7d5b0c0c3655a129a7e0a19f:264:701
0x914799b40c5e94ad3c5ea1c624ef03fa16a1e28f:711:976 0x915c3d30444bc77222782dcf960826053796b8f7:469:1127 0x9166cb34c01e64abcc1889487935a614929bbe9d:584:711
0x9171aa4eacef36faf2c6863ebce5f103146881da:455:974 0x9175b2e9beaaf8d58e9bd17c68b0d80f58c13e15:241:560 0x9194a23168c53aaaba2b80d455ea0c29867dc732:256:1032
0x91a632fc484d226d1f08f24c8b6144b3ab12bf6d:429:558 0x91ae66b78c7c5fd8ddd8a196cd24960b213f17be:108:1032 0x91de9fa4f55f27ad9eb61975231cd00cc711ea3c:606:711
0x920f629de5c2848c5be4605a113f9ee7168a5301:696:893 0x92150f21278713003eb537de16b12b5682e9950a:455:991 0x9231e5de61aad2cff621678c0c1e37a76515559a:711:1136
0x923237393f6edd0c848f80f2003f59e0ebf1bc4b:64:711 0x923db5a6f122f35b3b700137ff3f52b2b3e89e1f:176:539 0x924171f530cd6c289f79c350ff933a1f2bd108c5:212:955
0x924792ce5aa682a10a5eef1ffa984a37e43d47ef:692:711 0x926268ba06934126504e8c511bb559530f5b9bf3:412:468 0x926a9d4d368a42ae93a04bd135c254b5bbb49eee:692:791
0x928caf63d17c66c2e2cf43a344ed12d8a34e26cc:362:682 0x92a0e5651a9fc892b06de88809a149e2e15c1aee:316:682 0x92be606e8fac761846da1bdaf816d98425058418:711:961
0x92e6edf7a26daf5093441a1b188658ed5b5b4d7f:470:711 0x92ec8d8757c2f55b224ad9465f4aaab8a7d682c0:543:984 0x92ef6fdd9577b711db607de76ca342a328b70b73:692:704
0x92fc2f3b2dc6d1b790c6a489b4d25d871dd1c340:408:739 0x93069e11dd5cdd4e84d84086327fea23fd7b75f0:495:508 0x930d87e7854947bacdac02afa0d9caaa1fa816b3:711:745
0x9324e91234f960fa9c96f96715409c42feeab357:711:948 0x932c0c774fc57f3528b8805e6b7cdddc42e2754a:159:1027 0x9335b850d6c9e2cea89f23ed185b913b3373a890:711:1003
0x934d41dca3d6a4039d36af0bd271080f73c8ec5f:560:1124 0x93753f18e90a1d13961ee6ddb7de70e4d1359435:264:481 0x938792a035111eaf8dd7fc3c479871a7516eef56:96:711
0x938854d8127e3b0495c30ff3eabc0c60ffd1c7db:165:727 0x93af7e300d09d40e17c14a116918797fa069cd85:1032:1110 0x93d9bdb29e8b2809a58feb4cb7d7d31325d82a81:711:809
0x93dc8b8ecba1a5b4af7079210db27cec159367f7:264:839 0x93e823ac7b46e1b5bdba04f1d3a8d378cdd112af:711:1031 0x9421c0f4197092f32d59e1b16e66a7b72eaef00f:197:264
0x945b8ccf78d1cd3caf75fbc10e9a30818a320df0:176:984 0x9461a16eb5566e0875e44a01be4cc00ed1c3a492:692:707 0x94671fddd27310c13ff2c1677eb7e7e6b96b8829:428:727
0x9478a6eb4fe80cbe7bffec8492e6b73897d9874c:508:765 0x9488520da407f7ec1d82c94844c1c0f05fe170c5:711:1032 0x948a10188d628a5695710ad6c1915ac12c291c5b:122:711
0x948e01164d8a2380664f0212ba450846883ba566:100:415 0x949108808090e8368698e819728e5def1c24c305:75:711 0x94a3043232a266aa0e56e7205b49aa3a5e9f0a0b:424:711
0x94ceb33183c834740bae40caa375be31f9f1e702:210:711 0x94d3d699ede1af29540a82d551cdfdb4694a374d:412:937 0x95039e494ab4205a236e52baeece9333d16ff3cb:115:777
0x951df73489ce01d1215d91e5014990bd4254c352:159:395 0x952b13778135f8a1de0ce1777dbe9e959a19048e:264:280 0x953aef0f007d094d2d75cf518929b3b2b219308f:711:1109
0x953b16ccd3ab1b342fcd71922934d7376e2ec231:508:711 0x953cef5d6a536a3de46a46a3305a24e7f5f1ed1b:159:220 0x954ca081ba850adcdeb6e71e4b6ee62147e293b2:445:549
0x95604267d1213a8e20942df696fe666be24878e4:649:652 0x956418bec5ce2f6fc626edc088c98d1642931afc:441:601 0x956dbf23960c9ab313da20552ff91d5cba7df90a:711:822
0x9579e63629ef2af149bdc33ec21f64c7b46ef123:159:750 0x95a35bcf87c77b968b586015e09b5de7d6ee7558:384:1118 0x95b4cfe903588894fd977012f030cbdf0b99fde5:650:714
0x95b8568356d8d2abaf4ba6a85586dd46e9574d5c:445:711 0x95bfc4857e4a9b9dbd2fb26cb5ebe81394e03709:739:1038 0x95e1246e72585b84d22d2c206abba4ac3c743bc1:184:711
0x95e6e92c5cfdfd29b18320ce7c83eff1ee873bed:502:642 0x95eb0b4efba23d1ffcdec777d3c607fb995af99e:55:911 0x95ed6b3494a4ea968708232eefd545f1ba1c1d3b:151:711
0x95fddd1e4837d7831a5ebb3dddbfad101b517455:837:974 0x96014493c994807f74f40ccc4ec927cac095f306:159:167 0x960682b26b9a0a5468710572469a8332a56a4004:149:531
0x96173533cd9a850b11aa16a4beb8f73a4b267b57:7:176 0x96182db00cdd7d093e73f517a77f2e06a9981aea:321:428 0x9625bb35c58b7af4aa17fefe75cd884ba6e62215:429:1089
0x963189305d8a80131a35c4295a5d9fda4f7e030f:483:711 0x96790fcd84db1389eab2baf7ae857a8d280af168:390:1143 0x967a256c1f170b13f56ab451d98a874f8aa63da2:315:711
0x968d11337c514a6ce6f7877d7693780da3582271:711:1150 0x96c99e86af624503af584877b70b329e9cb95ddd:711:785 0x96ccad34cee95d49a24f77f0bb5b8f374aa46747:159:977
0x96d284bb7fbbe42ec293d581eb12f1dcaab18cda:455:972 0x96fefb743b1d180363404747bf09bd32657d8b78:711:1067 0x97280929166f6f724b8f8a6c666468c8d718084c:286:711
0x9739ac4b890d9e53b866e78ef43f2eac74a3653a:688:835 0x9747dc180104defd5f2906862ae8c6837565d4d6:468:1138 0x97677b2134f6b3c1edafd74497a2082d672d2c4d:668:711
0x977d9dc88a728d1ea357a5ffdd431861d80bf84c:935:976 0x97830d94751d542bc8de22b2ad6d2fafe89f369e:150:508 0x9786192f51bf7e286d535dc947d157bef1624d17:248:935
0x978906f3d118213d34e663c0fd9b0f2993a5ddca:76:149 0x9792b54b826b4c7f231e176c252a3969fd2ac848:711:754 0x97946a52c78effc09774d6dccd098982105d6449:494:711
0x979e7f37c06d0953aed4409c2de7201a5e45a100:278:508 0x97a22994505d477d860a7c5e9d4460be23ebc5d1:767:1032 0x97ab0c43ae42a071d9d5bb5e273f164c9c3f3d3f:338:897
0x97bcc303ccfb5c9318d3bf2f90e714fb7cc5a7a1:264:851 0x97c93719a1b94adca6359e552c75f9fb8908745e:400:817 0x97ca57595ed4f8afc382e4d757cc3dda73c59031:159:822
0x97d32cfcb8188f88c9d40d781df7e9945dee88d3:711:888 0x97d4b24b5231b3b41b20852d21dc48069c647560:508:697 0x97e3d4e4d032d6ef6b4092b5ffd63e86372d9459:363:711
0x982388f692b93092582902b98812b141605c99f0:632:893 0x9823f5aa477817767dd5f3fb4d92d9b346246c08:309:508 0x982ded3496c2da193732bcd608ce86d4c3ee231b:129:508
0x983415ea682225d9e5f082e640f2779738734580:725:952 0x9841efbc7fc18170c64a45de16452c6e8fa49395:128:264 0x9843696b43dedc4e42e926a0be3674a543ea2372:711:981
0x984c1bf5fe6b99bd05c5105f4880039807c64081:302:711 0x9890126748ab93e8f28c7a7b0c2eb24bda26e19b:414:711 0x98975506c6126db5607bd5350ed77751e72abf73:564:711
0x98c72ca1f2157c50ce3896b5184f802fff5033f3:517:711 0x98c9beacbf1834400815fdabdb8a645a72ccd135:394:468 0x98d6a5e480ca79af662b909102a849f20724c0e6:711:788
0x98dedc6d2f3852dd090eb753c538d623bcb49bd2:264:971 0x990994fa99aa8f5ba1a67fabf6a4ca936f74bf59:315:935 0x9914f7fe969b4df58379c453024a4d116a0486b1:455:743
0x99191d2eaf07b7c5e29b4a7bb6e1716aea4ec529:100:650 0x991bc60f994f9ec028783e0ee92df71e1ed72e59:74:925 0x991ffa0e0ca43c1288f4362d77b576db18917ec2:277:420
0x992cd853b0cd8a63c17ab03d1236dd7b6fbc9968:711:1034 0x992dde1500e02300a90904e11302b3a794023578:3:711 0x993bdaba6ef21e67a5db6f2d728cb96a7e2a977e:173:711
0x994c579a3c7414130190cf5465280f5828607a6e:121:159 0x99508d37ca18b3cc9367b805db24d8c1a4156325:321:516 0x9957173d3dbcb7e2feca9136bdbc0602e89eda20:192:306
0x99738187e52c2be4eee070b43bac922ee97749ef:237:264 0x9977e87ee3ea88d8f1fd41e64beb4f059c149991:121:711 0x9994bcc1cdeac5cc345454e08d80d4c92be712c1:925:1114
0x99b53d273bf051150cff504f33cc68fb78a46780:650:711 0x99b9742b24bd03306dc1cf77943bc0b1291d4cfb:321:602 0x99be94e24c6a0d086b6e6e27779288c226503498:143:412
0x99ce0980f8df5ce32ced11dbed3ea02d40e0d572:711:1095 0x99cefe6d1e9da6f8faed4fe410da1733f45d39a3:719:881 0x99e4f4b99ebb3407c9fa656d7650232ec9a4c65c:572:711
0x99e5293d08ed66859e377979134a31f9b66570f8:523:711 0x99ef416dab3800f47e232aae7798bea61bd22558:171:393 0x9a113940751200cfa2cca9e1e57ee1b376f9d7a9:139:650
0x9a6bbd264d7a65a37b7a95c042f2b688c3858c5d:390:681 0x9a78542f0f3a11b96e5707435efedc4cf1f1ffb6:264:1110 0x9aabf404258b546d993292c28b3ebbdd8e7dcef7:911:981
0x9aade0bd2323f766a06b2f460432dea06cd7dc0a:139:1022 0x9aadf7e390478ae7d544addeecb4c83aa69e2d3f:627:711 0x9ab44421c718d93740f5a7869ac467a877dc88fb:63:159
0x9ac376b8df1bc6aeddf235358fb11f92dc66f9bf:797:1027 0x9ad47fb7a1b43a19334d72534e75740bc481bcce:264:970 0x9ad9e1dff6983fdd1208b6d1d80c6e81e3220b31:138:1032
0x9adeb60fa63eda6a988d1c126e8486aa26145e31:80:390 0x9b01317e976776c98c6a3002738080528040e882:711:781 0x9b1c27eb4a2f0c8530721187a8a6591a3a3e6dc2:498:935
0x9b378ebde3502c2b249ead56c9ca2fc263b93c66:1043:1115 0x9b4d95da2a4061b4c3664fdc01b09498fdf33eec:711:795 0x9b64ca0fefeea058c298799d4f7f37896b16f2f5:322:711
0x9b791401563394a8aedcdd080b2d9d4c1fe7236c:553:731 0x9b7d4d13da7972b3f6c61980690f8dda141d25d7:264:1152 0x9b7db1cb12d3ef5280fbacd81271d4399a0565bc:176:517
0x9b8fdead3c82aceddd797709f870f0f88d0a2957:130:451 0x9b94eac17559b8cd8fc778f17d87564331566c67:717:727 0x9b99c522ee60443566280738a34c1ea11fb2ecd8:560:1007
0x9ba3e3ed6a70bbc1737aec176624ece99417d42f:113:1127 0x9bac14b26bf66a6c77f611b5714a2ac66dd3d621:159:996 0x9bb04014215adc39f37d60b4c842cbdb55bcf987:99:711
0x9bd4e4d3efecb10a6da0a7311107a1664b5df6fb:115:289 0x9be6e6e253dc5a21220c46e22780026081f64b42:560:650 0x9bf1a20a99645a4f65f7d31ced24bf6ac1b24392:450:455
0x9bf82ce5b71b41a85f3fb77a69bc7036b46d5c77:444:711 0x9bffd41ea8745a6b4590679470647d5fdb559efa:49:711 0x9c07a49cb43a08384c1302ad4b806cf3c65362ec:171:1027
0x9c23c901fe3457bc5b3040456e48c4fcc6f6d7e1:830:1016 0x9c41cdf7068efb7f9e51450f431477cbf292dcb8:465:711 0x9c48ad476996679ad82f84a9fa6b552330fe6cee:390:765
0x9c60321752d115280cf2cd1bcc9fa1ad4572e92a:410:711 0x9c7739f6f56b5ef58292af1a06f4ac9b11e23598:264:1023 0x9c7ade432bbfb9d39bfbaf936a8d8edbdb0c0bf5:789:1017
0x9c7d25ab40b3f0e3f12dafd0d3b7b1af896afca2:872:1114 0x9c9643f58c6216e56a927ad410aa7a80e25f135d:560:974 0x9cad33fdf26869a16adbcd72510bd9b52178e401:659:925
0x9cc7e7d58ea2887bb0c04aae6e861235051c063c:696:711 0x9ce45ee8a1e953473c02cef712d80c519ce56cd6:171:1095 0x9cf93b0624fa3164170eb7218904fb41f570ed63:412:874
0x9d039dc4ba9e8ce1b73e3aede2ccb8346f537a09:376:823 0x9d5dec2ba91bc04bf5d96652126267403b306c4b:159:348 0x9d8af7203e7a8a648e5ba1e49308ba8bec630bb1:149:977
0x9d8fd34161a05fe90e04c5d2e6e2fd8bcdaf80c0:711:826 0x9da2e925ac03fb62ae8b657e60d0883546696ad4:264:578 0x9dc0adde8bfe7a1a089a0e0013c30fb9fda6bd2d:159:166
0x9dc200603860ef1ce33943920796139b470c6018:22:711 0x9dd1f1bb0b0c315b3bc6c7a00adf8204300163a2:41:711 0x9e04c9a8a71fb218f23956a6b8ab85816fb3ea53:711:993
0x9e0d90fe4c778d4e353b977b2535a1f05beff593:171:295 0x9e1b5fa81ea5322c2e5fb868c327d8854e656466:308:1032 0x9e1febed967492c580fb71ed3cca912611526838:711:932
0x9e2138b2f6a3c4a70205362a8d93c56bdca94052:789:1100 0x9e2b90700702b108bc5b7024d9f03a4a214b6cf5:348:711 0x9e35965c5bf4be186eabb8d60060f26cbcbd075d:394:523
0x9e43557f7564c38448f0efbddf920116f44f23f5:11:711 0x9e494ed96750b2d76fa440eda9604745984500fa:454:711 0x9e7978a4b23ded133c494900909d28efc3970470:149:725
0x9e7bb36066289028346a0822290a63cd83d7c2d1:685:911 0x9e86c6d58be085b3f9b9901e18d6c99e9bdec21a:129:711 0x9e8c674633d01b995c894ccc8c292a52645f3c0d:71:711
0x9ea99a419ba1fadd8225b4edb8e28671aa5fbe39:159:1029 0x9ec08066cc1db82d16fa2417dd4f35ade2307b71:173:1127 0x9eedecf16d1703cebd15ba49da737879db3382be:264:305
0x9ef19f3edc67914c7f143ba22f0ed1dcd8f8470b:682:897 0x9f0a829a5b5d22195d4bb92d5d408d302235b037:711:1120 0x9f0c0151385c98502d7e3a559bf04b255acdd0d3:171:446
0x9f48d57d0e913c77b5e71347478179b0cb373393:711:827 0x9f5560343682c209a50d3855e80b272747449407:50:949 0x9f56a99b83d9c2f703d299f6c9a7deeec5bf48ac:711:1015
0x9f63985ef33462a409ed1107f541f7fdbb361a54:276:508 0x9f9223f829750f65d70d32e578576f9a91115509:125:508 0x9faad8c283a06d55c8144d22c644802a656a884c:159:355
0x9fc745e6ca61aa2915605f36ff6d91c75b2eff93:354:1032 0x9fd6196f42ea8d18dc7923c3e41b9f3ed32fdd06:586:692 0x9fd8a8fae22113110a38476f3dc64733e51a6dc2:617:711
0x9fee6efa9d8110363aad226f45acb6e2d88f992c:264:753 0x9ff7d4f430e11e501cd824ad1185dbc84c7599d0:711:862 0xa003cb630894d9eaf0f0812d61185909288e758c:479:795
0xa0083d821d70b92907066a6aaa8e6ffceab013d6:338:543 0xa0089402aaaed2e9bfbc9937454ef9f428ba2a7e:694:711 0xa00efc68509585a1055aee83897c2bf223f18206:711:783
0xa01a817c90f98ca3d0fb7c92dc7a4dd3cc1f4a8f:171:893 0xa01ab7bdf443d96bae01f6f89a447d93c8e2e3fd:144:711 0xa0328ea0ee50feddd6961f9102a20c415e25e1af:264:417
0xa03a557d292f054dea42ff9354b9ffdee3d3cc0c:163:616 0xa041d7df0e70530c01ab2df22746a8048606b4c1:711:1053 0xa069af07d74031c15a5e8f9d4494ab5d0f8823d5:248:412
0xa082c793cce94f64c4e667c36a63817ad15a5f82:412:539 0xa0a27d68e5fdd63845b092aa05136bf88c0763f4:159:341 0xa0b914ef62a128d139c117a8de81a50961b6179c:38:711
0xa0c8fc3e8bf8c5c7afb37a9c77bf4769c9ab1495:716:727 0xa0d14c50d7fc4afa145ef29279c8a8b08e1e1084:5:159 0xa0da26dd917021036e9361d6546507c3fe63f1a4:784:789
0xa0df210f81255fcde71a952d64abde8a47ddd955:13:711 0xa0e5d5887de0226e382f0184835ef5ee86e3661d:441:669 0xa134096b2f668832e95c365e9b1fe3aca9504334:711:979
0xa13f9d760dce6515604d5c78e5994158673f71b1:321:412 0xa14041df784bd954d5894e7a0517ff29f0d57dfd:463:711 0xa15669f919f3b4c4f2588ad1896731310de68fdb:530:617
0xa15972a34e67f1d14f6876e01763faac69f173ab:893:1027 0xa165b1e4b0d55ab754f6d222dff1fe41d08bdc5c:159:213 0xa1848739313c6cb0e22ca4583cb441d09a5e7e90:502:508
0xa187356f91d5425f2565a030517e30b369889f34:711:911 0xa18ef4a30129e1141aca85ec6a5192a4c39d2a2e:57:527 0xa1a334fed5b0f50793563f2dbdd81e3de08e3f41:617:925
0xa1aa0414ef994dd3c0c51939f0ca3676ef6eada9:38:797 0xa1add55f81352524267fefefb2ceeb8a53feb0c1:214:1032 0xa1b96c5ecba68219648b2715ed4c176efc044e9d:711:804
0xa1c640c7da46df30d3e5aca13ddc50567d59fe0b:66:818 0xa1c736932dff6ef33fcd59071f7193c3ef671916:420:738 0xa1d009bc315a7391aa655c42dbd45a9ab375e1b2:915:1074
0xa1d2965c2117fb3829fc5ed05109af9137c10f32:711:814 0xa1f4b8baf7cbf278bff3c8f9cb91213e5784b5d9:130:823 0xa1fd78f6a922562ff9c317ed98fa70a047a04aae:1032:1041
0xa216ae3374940137a06552eda3f75dcf62a8f4a0:560:711 0xa2285ebf4d0b63ec41001dca737ebd64e571538d:458:711 0xa2741d5c26a49ef25dd65c011e38dee0b37d7423:390:502
0xa29b99b6641e7675adda2fac53eec9a5a088ca3c:318:937 0xa2a7a2153136b6ee075335b979fb6ac033412e4d:115:452 0xa2b4cf8018e3292a5ade1506c3d49100fadaedea:897:966
0xa2c119d19306fd2c68dfb585fe5bf2438aab3318:156:508 0xa2ccc625c2dcfadff9737127d2c96fd9e9a63eb4:773:1032 0xa2f48fbb467355c740baffc82451190a10c788f2:708:711
0xa2fc7c8a24260c92f92dc660931749a85c3c1060:32:711 0xa30f4468291e840b7216e28c523d36b516ee1a30:360:711 0xa324000fbc83c99d2bd2f5073bb0ed75dee969eb:327:711
0xa329f07ab4c6c1b73040e3739f4c90c1193a5cb5:665:727 0xa33ccb76d870270cb6582ec30d4786baf743fcd2:384:711 0xa33d6752315ffbab9eb5b8681a902bf7f7098260:56:420
0xa356d0e448b0de204295367194f1c4496eb7c0e7:711:793 0xa37420aa9fd758867c733df023a080edd72ef4c5:306:489 0xa3745d64013a0fe382dde46d8ad57c7b0d2443ee:679:711
0xa386b79ffa1e9e00f37a12d79bd2e8a19206e5c2:711:754 0xa3895d6e9e477ef801e8d9be47cc7eec313bfe3c:711:1092 0xa39947a06a5e1e8a58a89b2ca0dfaf6f2b7ad841:149:587
0xa3bae353f3634bff2b511229a9939132c45922b0:770:974 0xa3c63b74592198e905c79aa36b158c9946ff5eb5:455:1100 0xa4021fb2ce1155340942e70fa2f9ba8ae29662c0:171:367
0xa406ae080f4f3bd357e54aae5428cfdda33663df:171:780 0xa42a701f3892a55cf59450f2b409e31aa4a81142:321:970 0xa4323f45592d677b5efd99f06420070c2a8898a1:893:974
0xa44777341a1ffa9595ea40d7b2401f0f09495623:78:1113 0xa4482254a392081915320cb0d983ae19ee4e7ad4:692:955 0xa460cf3a4d703c4531fca5570a478452ed258467:411:984
0xa464e61c46c577415901bfc330752d67c5e28623:149:858 0xa46d215f81c8fd04e0ade401d8c80e9807999176:390:897 0xa49a41c38d7c0b71592ce73ec6d177c1e854d01b:473:809
0xa4ae0958a98090cd090102d66aca439727eab2a2:543:1115 0xa4bf9a78cc7a018440c5b04142e3fcf2eaf674bf:254:711 0xa4c02d026b97fe742648739d1af8a22c63a85e1a:711:1005
0xa4c6d935e5d31acff14f6ec51207ed5478bbfdcf:277:560 0xa4d2e2fb0572625e0fcf6b2e9d1e04d0e8129fb7:936:949 0xa4d3595d66731dd7d37b36da6a93c390984864c1:212:711
0xa4e0b24bc949d6c4445569558fd367eb03104628:546:711 0xa4e5c406b72b9ac4d429be0740fbb6ba5842200c:508:1054 0xa4fa2987c71357b8bfa0917769020d25d5e8bff4:159:716
0xa5086d19199f613dcf3a0fb2ed4349188de7dd93:711:935 0xa50ded3e62ae42e1d90b458e847cb4e56ef4e57d:139:717 0xa51e75dda4c080ca35d49b0a4e77857425123da3:264:765
0xa51f8f911c564641517da17a68c40d1cf913d0a8:711:729 0xa52676b61c512741b4d1a973323f4def25951ad3:711:964 0xa549e97a84a344badbd258c2988ac77b9157d502:412:656
0xa553f0b31f055911204319aeb5aee0e7939db6f2:865:911 0xa55898a7159f3f0f592e8ea77ccacc5ba4dde9d7:543:711 0xa568de73bcb719254f30a27d99b21107d2a63056:113:711
0xa57185f03f441498c055441333e77acf77506015:711:737 0xa57b4f133b972b9034120bcf21f4a70c7f5d9130:1075:1103 0xa59266ae704c1037ed47c964d27be3f45f42d5e3:235:711
0xa5b22f59311e63248fdd8e63a98adeffa28191e0:711:906 0xa5b6ded049bad944e133fb5c413fc19cc31e952a:711:958 0xa5c5b1c8d9e25acc47e426c7a0ff62c5e6582f5e:25:711
0xa5cf5bde2939f77daf35dfd27818433eb3800e4e:85:171 0xa5e0518bdc57a3dc0a4b509fe0b58b55f52c6076:139:159 0xa5f5fdaadb6245adf66ceef19118979c5909cc4f:283:508
0xa5f7e9993cf835893e2ff49b8b216cb79f2013e3:711:928 0xa61f352c2808e4c92358304084832cc6093417f5:711:945 0xa632a087eb62bb66b1b1ea2f13c5adceedcff2e3:711:1136
0xa63f1c5d9af02519ed2a1c70cebaf4ed478b36fc:521:1013 0xa6440b4896bd1bef89484140e2f4e564ca6475ba:192:384 0xa647278d9c58697706811e223ebcb9bc42af41db:974:1004
0xa64c167882a5cc3bff653e5cb83ff36725149bc5:159:921 0xa68110d78b1310be425fc397a09d448684ddcbe7:963:1050 0xa68a7c219bc12cb31ff4747c7efb75a5c37e2fe4:711:1098
0xa6aaa3c47bb85c916db9e9c448260d764b65a8eb:935:963 0xa6afa04f9b6ec1ec632712285e915f182db9c6f5:149:176 0xa6b53564e4aae6d927e33d4da610fad8ffd72acc:508:912
0xa6d7000c7e9b43aeae09ac81ba97d828d038f3ba:758:1032 0xa6f21d66b69c13bd538534dda277df3caaf10307:441:711 0xa7019aed91d9f764c4b688ac143a727b935652d6:212:473
0xa70978ee2fb3bc5a43d0ed597643bb66d95b2e9e:264:986 0xa72d68c3eef357a20a7a605e8d2cbd263d78f3ac:342:412 0xa73b751b6c8cf527ecc303e9993d88d973990b27:440:711
0xa740ed93222595a8aa044e3a6f2c43443788c4bd:434:508 0xa743956793eb22ff66dedf8e6429268da1735206:87:397 0xa74f6d1cbaa67e2db3ffcf9e79b7ce8f0dfe8d09:273:543
0xa76434ab348ede09bd0073ed991dc46b0e0ec0eb:455:787 0xa76a3894853c0e4b63851755104211733d3e53fe:264:981 0xa7705fe06370050511ed78e2d9de87eb997761ad:711:1101
0xa771a5b7261a4f53a907299252cd2a903ed4c3e2:563:711 0xa779e8c4d70b025388f8503b8f0a91335d66ab09:27:716 0xa78637291afaa84933443f2ca3be9fad1360329d:491:508
0xa793ad25baf1fdfb75c73452e5e11fc697ffbdef:264:1100 0xa7b06a33c1d7caca9bc534acaf5890a6784c8b4f:317:602 0xa7c2dc99eb8394b3b5469fdd4a936e4fd15d9eb9:394:832
0xa7c2fb37e39f206a4c089494615e6baaa70db6ba:191:1137 0xa7cef8d6b43b819cc93982978e1ff2a22f0f73d6:159:1011 0xa7d4d795eb318e42e40d73884b1e74631e4d13de:264:453
0xa8044dcd451bf44ca1544ee06f0a461369a74d0c:321:846 0xa80d02044abf39e189371479f6ece42a9b4a618a:96:508 0xa80f093620e58ad19c83f10e137574c7123fbdf0:183:692
0xa81851acf8ba34015e458d3786b593af0c90e937:470:893 0xa819fda1e8fda29abc59eded398dd5cc5d1b3041:537:911 0xa81b2a55236efb6d30493946b4f9a11b92db4e02:95:455
0xa821c5319fa15b354f36f6cdfd89c39dc42aba97:750:893 0xa829fb85401726c9905ee932f10ba0cf39187728:144:1032 0xa834f8f19180c41d286b1441adb3f9353fa2ec46:703:711
0xa83ffd0655d2b01c58202f886cdc8b0dd44d30cd:508:799 0xa845afdc87f115ca917b64c6008ca1fcb97ce513:264:931 0xa85ba2ae5a083187298711eae027d4509085ee58:417:711
0xa867057e105000e93f78b98ae0f489faccf5aa50:375:711 0xa874a89ddaa6786e32d0e78ef991acffc1cb6e20:711:1089 0xa88ca474055a826bec4ef4d42c9806574c80198b:176:198
0xa898c5fe49b38a9176698956b58fefb889ea7e33:264:705 0xa89c8447db39e92c328f8e266bfdc7bc719b5541:293:789 0xa89dcc02ca79ba12046090903c2fded0f70d60a2:390:603
0xa8d131a0ca6e5c0719e90db0a5e4f893cf28946e:264:575 0xa8e5a95572f8752fa65ff84e69ab1d0f24fa286e:176:1119 0xa8fc75ec617e189da7e956f64fc0d243345061d4:508:1116
0xa9077523c6ea751229aba170421eb6bdf7584e61:424:949 0xa910fa41b194435f5dc3461f5705028f45c4ae6e:975:1127 0xa922c592e9e965ccafd588a0178ff744ca9c50d5:925:1004
0xa95b7b4f30de378798773078acddeacf5198a66a:318:893 0xa96b328a723000e2c503a3dc6542d34f8201246c:159:459 0xa9713e9d567df8939778d824a6272fb0ce7ddf9b:455:963
0xa9889269c6d42d91303539b6588637d42677e716:135:711 0xa98a07e3baf157b8b6c991777b47fdcdfdaf483b:264:1041 0xa98d4a494fe5b406b7b63460d30c6354bd1caa43:264:685
0xa9aec6ae5bf027d1e4d6636adedc66969f5c158d:164:264 0xa9c85da7d99f4a49bfe36ce69659e928e84c9e8f:935:1028 0xa9efb77762086c14974cc6cb9ecc4aeaaa8ce2e3:149:312
0xaa01d6a19515379366421768f159f8a9a2255c10:74:711 0xaa09588b98f2aa6f2800a637d1e527cff0bf199b:711:930 0xaa1ea17e7499f892ab9e45e139d843049942fb7a:393:711
0xaa3e7cc6b94d30a4377026787033296ec44ea69e:818:990 0xaa4e0d21461adc087a0ac5e59436e961410b41f0:711:823 0xaa9dbbbfcd47f063396d8f4b75f78fff1dd5f01c:159:239
0xaaa00aa3a55fd7a911ba70a8d7fa5842ef264963:176:396 0xaad23b3c640e4d25ece477b2ba2641b6218b6772:159:634 0xaad30b4a5d534c1eaa997ab8ffe4c486a830b92d:352:355
0xaaf7f93b77b62d048106f8b6791d9a705affadcf:711:854 0xaaf94af2ac85945b7f9ee85ec20b358d0d760ec5:711:1071 0xab149382b733f3c50fb886997383f3878732a836:375:711
0xab21b400a062abf139607b208039e6a423aae1f9:159:727 0xab38e87e553e0be5e59f8518865fb9b30e8c808f:326:454 0xab57820a689f6ef3f91e9c0fdc120af90692d81b:744:749
0xab65c87f5110eef7702f0a913496cd9060bbbc09:392:711 0xab7d13f4887486d284c2dbc27a3956ffbc564349:319:711 0xab7d9964b1dacbb6ca32fa9558ed4dfcfcc1a838:159:424
0xab82f4411b85b590a73b7142efd6c8e503b55a3f:159:925 0xab98d8baed6c6e465f899a195820533b42793be4:621:711 0xaba23e92d67a25f8f6e8530bac3a057608539dbb:618:711
0xaba383b353555acdf305f5df9ea3ac6c9ab779e1:267:1032 0xaba84ee5c3d5fe272f74390d3565ee480f203298:711:897 0xabbde6b76a5b473695d3445b32153d7f6131d5cf:240:937
0xabd1b59c8ac8a03e7accab58cf28691e125d350e:631:985 0xabd4b3b3f37f01e018e55f63a6fbbdc44e56894c:181:702 0xabdb2a6a993b17ed28f137aeacc400a6a8670b59:176:664
0xabe2d1a6f558d214d2bc504224f7e8b3abef19bb:60:130 0xabe902e0e0d3b6e232d7a6aab51d6c569f7b9ab5:1032:1122 0xabfd424ee2f3007a409a8748febc353541d05e11:473:906
0xac027d32023d0011c3f57493085440422ce1ea1f:149:394 0xac17262d731efa2523325b3220fb381fa8299c4f:187:711 0xac1cec2d5eb99dee698a51949ed5556358c7ce11:109:935
0xac2d8161663d761eb42ea682a348643dae50107a:360:508 0xac3a0f5ccf194c5ecc70d6642d5d1824e8ac5100:105:711 0xac3b0d732687b3959d6b5cc2cfc4ef4513b542f8:711:948
0xac4904b726824732fe2c8833556b2501dd687a76:472:711 0xac5b0a991c556a8bacd6d4fed1bc0233a3c1535a:21:264 0xac6b2fb54a7d2450689b423997c77e5d5502b09e:974:1050
0xac77acc55b66472c25fb42ffae690b990a82f79c:130:1005 0xac7babed9fd63fdaf3eac7aa63355a9e0a172b04:711:910 0xac8bb55ceb9e5d8d9ef271313318d017bd118293:130:438
0xac90d1b769249be4e8dd0c9d19d54b37bfaee409:19:508 0xacdb02ab5962279cd6dd31d6f08318232c0011b1:394:395 0xad111c1cd414b2ca20b37de7d6e573030cf7f73b:373:711
0xad26729e432d38900c3ca32e12bcdefc4c2e1950:778:911 0xad4e0454801a4ecb5c441af1bfb2cc6c1d3dffa6:247:937 0xad53e3b11ab5b4b7539b7fdb44c9889e9da05e5b:125:264
0xad5f49e89ec7cc7ac9cb4bba3705d1163af7c87b:65:711 0xad6370a32c3bddf6d5427b35fdb90cc1a4942269:171:952 0xad674a6e13ca529fb565557669074ba51b28a941:881:955
0xad752b53b742871d193a08fecfe36c33ae2ee5b1:192:913 0xad85f2c01690cebdc77b9c123c5a73b315720400:447:711 0xad897f22e3cc98175d3531c66ea39ab7c7415e47:115:224
0xadb8595af8864ef284be556cd2afe7887212540c:171:974 0xadb9b63d1f8b3403f98ece6802bc33089d9f31d8:451:711 0xadc522035cf6282000c0c7be65df7d54d95c8562:692:932
0xadd89cdcff0eb15633aadc502998a6fe4089703f:803:985 0xadd8ad5ac45e274d56b8e268985b58c7f9930b60:429:1047 0xade043d6a3c3b2ad16b92bb27a6de22f7c1fddf1:7:795
0xade4707231fbaf18f141d55794862721fb392059:379:711 0xae0439df76b03633c7c37aceba6c440c7a248b44:717:1045 0xae1412610030e6150af004e7caf927e29fba25cf:176:488
0xae2c934ceef7e0a9e5fae20acee6a8bce62beb63:321:762 0xae4428ecf1f7bd6c71a244dca7c50e41a8f0a431:519:727 0xae5c28932a855ae2a65ba9a5e0fb084e68638d3a:181:652
0xae8440996f3aa1b90666c36afc4a61fe00e87419:52:711 0xae8f07b1fa70f530b119f916cca30d18495e70ea:406:711 0xaead6d19391e55cd33a31ab0bfdfed210e1dfbd4:500:1127
0xaeb22184c21037b7779887faa6b7dea218923d6c:93:911 0xaeb490a32db72817bb199d6751ee10a280bf9019:321:395 0xaeb6bb1190ffa1bed083c76f1f271161a8339d83:320:692
0xaeb7cd36edce73c22b1d303adfe9947aef2d5ba1:171:1091 0xaeb8c8ba56472e23f4604177c99866dccee2dd40:95:409 0xaec4dc601fcd360fe25e32c43c0cf7904350d720:432:711
0xaecdfc86741c6aec5d760aa1c9d3bb754fb287b5:626:682 0xaedd9f3995536c85322c8f35cc34d1b0a9b1b7da:402:711 0xaeeac2029e4dc3c267359b678424aa94adf279b6:171:1010
0xaefcc8f89b7427d10e9a54016ddb77e9956d75cf:159:1039 0xaefda45b081bd4f400079b504a8227e68bfe9173:362:711 0xaf02e4ceda15b0db1f62a3992941ac10d8266315:711:884
0xaf317ec1bd48fd9745dc461590487ef3c583c32c:95:977 0xaf341671b660cd5270ea0ee09bee42e3f8bebcf2:448:711 0xaf454371be29638e5c3a95db47d4f6aa0d6501a4:241:412
0xaf57d9ea8207cedd84b03c2ae2c4cac90831bf98:423:508 0xaf6dfdc26e097ce007160873cdaf4544bce2afbe:190:489 0xaf6e8eb7266161ecb2f279fc2a0efed275187753:636:818
0xaf8ab114c714fd2d65999cd448353d1f632b900a:136:159 0xaf8dce23311c6f3538e3bc990895cb7098e122ec:264:284 0xafab18095911cda620834bd6f7fa1e917a18adc7:159:1059
0xafb8e7c7f76563474ccdfd790133c88aa6480b52:63:711 0xafd8aa4f487073edcbb5ee3bb171becf94f1af00:711:949 0xafe1fe8411e43dba8f4b230b87f575ac7b542c6e:171:1119
0xafe45e8f4fd92b371a753ef3413a980cb0b628a6:508:591 0xafed0110691cc813bb90306fd9787c0c567d7192:270:508 0xaff32531f7a96233f8166f6fdf7fcb4e3e2deb59:246:468
0xb00610e95a6857dc1d8ebdce7b73041d3f7cc998:391:711 0xb012d55308d6465e6f6737607366dfd063c9fb80:455:469 0xb0197b6451281f9d67eba4709d11a06c375e994e:306:650
0xb01a22ba70df5739d757dc01541238811818a056:400:692 0xb01b34d67f0a2dc90f5dc9cd49e7a616eb4a6011:224:823 0xb0227e586764090a45ba2b881f2f7e69eaf7024c:390:1042
0xb03df6973fedeb5920103eab66ea810a030b70e1:797:1050 0xb053427c994d9ab52bf027e5905d5cb445149a8c:109:429 0xb05fede21371a5ac87e4e7961d78db46f19dcee1:159:1040
0xb06f2cb754f6965933c768d3a94ccef0a784ee94:489:711 0xb06fb18aa92a3ac07d3fcb01a6b47e6436ba5392:116:711 0xb074055099981c777d759b7c508a774a0df090b6:458:473
0xb097c29d403af9b60dc864cca15c0ca6eddae32c:231:468 0xb098d29a91c3c026e817c8953f5f0e24cf2107c8:744:791 0xb0a1edafe14a1498704caa28cb41d205f97fb40c:711:1025
0xb0b549c706b646db302872785ffde511b6a45cc1:618:669 0xb0bd94702dbc016b6c428da01711d25fdb67f849:915:949 0xb0d25da71c47cb6c8d8622492bc5a1591e703b6e:134:264
0xb0e03ea5ce2f4d1a82009f5e1edf7107aae37555:508:839 0xb0f13062ed7c8668a3f4a7ec25fed50443b66092:138:711 0xb0f4e1b164adf9eda0bcb7459bc17d87e005b776:669:711
0xb0f79da6f66b71f889a20a8e57646cf82f2f5a82:741:818 0xb10a60aa2aa458e94f5adea7b3b183a5b4508f80:711:974 0xb11c910451be27fbedd28ea0ecf723a3263ccd48:44:711
0xb137c1f5676f5441e01ce66c3d6eb071b2e222d4:93:264 0xb13f7a34a4572624119c50e13dbf5b6a39abc13a:711:1102 0xb14f82a797d2e724ec2ae677dce2929bb81fe562:342:711
0xb1513b6e664863001f9a7dd274a26aeaf6cac65a:798:1115 0xb15377f26172dec95c4fca8d84d1a419f2266c04:508:960 0xb1553cd08914312cfe8d684399dea1944742ee73:711:857
0xb159f764edf6e89c269e8f9c6677c9bd42b50581:159:322 0xb162b20a57fb9782d5252411017d47b2e5ef874b:877:935 0xb189d0fe72a311442e52dda187725223aa4e53d8:3:508
0xb1a9f7600fc81f665ce5e0eed83d7df51b87373d:57:475 0xb1d2e17f50c43e10bbdac557d7e1d91458521db5:171:1099 0xb1f22ad8bb2fc3f85ccc68a3ba5cdcde41d4ef75:264:786
0xb1fc845d4a43b78ead616286b6f7b85a363ae947:537:830 0xb2045a428b6661e7e16fa1aecd77ec03912828c7:468:711 0xb20744f62699d4252248fe127665a37f2800f8b8:470:1150
0xb260b081d71077f3d81940d4c7c46dd9204a7c27:139:849 0xb29a82460fd2acb204aa7a1dc289675f7b5db4b6:508:1008 0xb2b82f9398bd5ce2371f52e26dd73fe2e21937ba:429:513
0xb2ca59917a508d680901eb009ce8a376b85c8c5c:171:204 0xb2cbca94568cd19249e6d87b234e7b3adcac6981:711:797 0xb2df6647084dc4bc276cf7a4ffbe396d2655a4a9:650:1138
0xb2e0a636bfb9102767c9d3b0fb0655f7e0776337:744:963 0xb2fc37c6e81549f4856bb7218774218ca0aab7cc:110:171 0xb323e74e4e08438271c6ffa6c7ec3cd6abe26ab2:159:924
0xb32ebcda491fd2b1eaef5c11dabc5e8778d6dc8d:711:940 0xb34666a0828c37ac21089ad3d46ca6182d34dcc1:692:932 0xb34c4fa10db9d144c72860cd9f6ffa7494ee06a6:711:1007
0xb355e413caced529e77d14656e2464e21be6bf13:711:1100 0xb35e58c8005252c63c340260dbc5cbbd00f52f12:711:923 0xb365955a00702227d95f8a296c1fe2ff0092ddf9:171:1112
0xb37522d79552812ceae84600f12c2a591cc94baa:91:321 0xb394f10e0b8c26951505a9a1e94e5efaffc7db17:488:711 0xb3a0ca674890cc2fe6210c0fefd5f9f258874cf8:685:711
0xb3aa233de3f420c8ac62e1cf959f8933449a8d79:176:650 0xb3e1b25595fc205c0a7fc8b2629ca427e12876f5:318:711 0xb3ed95b7c4bb0f532745873fe4a8fdaf4a4b7dae:706:711
0xb40c830e60bda64e5c38e0624e71b175f1f921b7:159:669 0xb41ad309e92a52ad84c59551f4164b4ce227abb2:508:1142 0xb439abb83a6344cdc0d6f7c05e52ced96bc3cb59:81:711
0xb4523dc2a7f4bca1eb58864199008e6daa7785d1:233:711 0xb46f0fbc8dff13c6c64b802c7294a5a4deacc44f:1012:1032 0xb4746f2dcdb3132f1489f1b393551efeb4c2ac9a:159:1027
0xb4776fc45a9ae163fba6ebaa5b83b0d0992979e7:550:711 0xb47fa3ef873ebc37800d5b776c8a9708b88deaac:711:1115 0xb487536c2e8b573cdb39a27feb203cf5d1470402:159:816
0xb4a718359b75ee6118a2ef9496117b18cb2f2765:911:1036 0xb4ab7f598d34b4661434ec415891606006091042:453:711 0xb4adc507ab89f94521a28250efd733a486709d58:508:1016
0xb4c839d80bcee3eb7676686c32bc336b44d9c9cc:694:935 0xb5131502ee00584b9225fb93af5c5271cb209df2:264:681 0xb5218ce1156b51fb67035877b4131aadb3148109:176:727
0xb533fd7e1566291c174457f3e2c70d96cae45653:159:406 0xb537b2861691d20a666dd12c9742ad6220ac844d:383:711 0xb53f2aad9a7e413c504cc0c318cf9a6e38c5c55e:611:955
0xb552a747ecf05c189d6fd613f01c53e20a3acad1:326:984 0xb5537502e29a8b8a00f5a4f991ca2f0330d2b5d1:139:409 0xb56cf8bbd071ce6f2baba134b168c561b7aaff78:727:936
0xb570011562ca1f1625341fcdb21bac236cf62ee6:159:1098 0xb58e212b4e69108d57437ec7c652754df505579f:911:1027 0xb59408731c546af73d305e429329ac2df1f988d0:711:818
0xb5b6150d450856303c12ba6a1db38018461c7cc6:164:830 0xb5bfe6b9f04c2cd7334df6667efbd49af671566a:473:849 0xb5c1025265b277b01ed94f52cf1d185fca3bc547:429:455
0xb5c8236927095b186a50d40087016d10b7377ae0:7:171 0xb5cad32c2afe7c49feb4bfdf7ce737a59b9757ca:169:176 0xb5e0e616f569c836d96c1ec92d1d72c8fbe1530b:159:235
0xb6043507962ac91e6987e6e7929523eb7a42bbc4:264:1016 0xb62c59afb88896c00157ff5c24d0093764948eff:27:176 0xb637d095e6b373ea6799270bbcbcff3ad835f959:560:955
0xb6392e24063c153c95b6d0683fb20eb83e61fff5:249:560 0xb64f4ef9569e9afb831966560e6bbff8af6a841e:159:565 0xb65182ef834983fa6b8ac8ab9b145d0d412845f1:73:264
0xb6641cdfdbf759dae362a27d13e4215b3c7098a4:264:392 0xb6789e3314bdf0b13e41f7f3cc4d550997433f1f:243:711 0xb6916bbffa9fb4b6a5e640e607b67641a45a6b51:321:801
0xb692e89fc2f5bb5b5591a7bcb1ab8991bafd3c66:648:711 0xb6977f97d1bc3e6248f75af08a50e0dfefd983b7:711:751 0xb6995d06c49791e9c08f0bffd93ace51d1366983:711:1134
0xb6a9ff3a0a6c2051ae73ef96b61d907fca1fac49:608:817 0xb6adbb0d2aef22a681a781481a38e41628cab5f2:271:412 0xb6c585cc611d8aeba24f99b138a73a037b666998:422:711
0xb6df7ce55dfdf5f9081e1905e52a666eabfa52b0:28:264 0xb6f54788932c1cef09ac60df4585677038cdb868:711:1002 0xb6f8c9b629ab33d3ae8db85ca4467736ae8a76b7:390:711
0xb6fc650d50985515cd068ed2ba7e4f3ccc9033fb:390:479 0xb7012627b17ce46001f6f1e99d9fe25e1c3b1bcc:742:1032 0xb70ed5d72e7fcf39d32763e0cd4f806351d8353b:530:711
0xb71a8519ba9e87ef9735d00992924bd9dda2999c:159:1097 0xb71e0b7fb93d258190a5b2ff05682c341a2a6f6f:159:1150 0xb71f3eb774913ae39b1841653969e382256a1cc5:949:1153
0xb72e1adda95bd92ecddf360b8b7fb7a492730175:195:264 0xb740cd994169a26842d8a9a8b7cfd7ede27b199f:508:562 0xb7484de396cac0483db20c26bb3846f1cf50ab87:815:872
0xb766774a244473ccf4e63c743197d94c6eeacb8f:352:566 0xb7812732749d248f669764300081585ba019bc06:264:939 0xb7853a09a077bf64288e2d6ed20cc12489c53646:159:823
0xb7913d0c47a6da009a37b118cf117a1038da51ac:830:931 0xb7950aeabbbd8182441e3715f1cba45998312e23:650:1030 0xb7aa7d3be92fb01a7e9e4af3cb917b82720d89df:692:1050
0xb7e8afb308b36b455c419354a3ef2e433d5850e2:394:953 0xb7ed028740bfe0e237183942eab9830eab0a5cf9:73:508 0xb7f91fcb67e6c2a3fec87a1d4bd615a980a7914f:482:711
0xb806f72511d33f128e759eb43531dd3764a4df8d:711:791 0xb81f6638ecc606aef14519cf31fb5314f5c01562:255:455 0xb826a2996be4bb5e56104487a9db5a14e47a2317:778:795
0xb8367206570b059bc95a20ac14aae567be812e5a:812:1014 0xb864f17179d723e7e48f977fed9560a924494b62:352:1032 0xb87430e2eefc23ac43301f9b4bbfde3f173cec5d:949:1138
0xb882f50b350328b1f5980a84ab79e44cce7645b2:412:982 0xb8970df7aa1b03532d72a97edeb92eb233f59340:264:752 0xb8a753dab62f8350b9500e1caf39718ebf1cb7ee:40:1091
0xb8b4c477f7c5c6c21080d7d2fe5c537ee2d32d8f:120:817 0xb8b56fd27aaa1e25519adb4c1aaee2b0840e0337:65:911 0xb8e3ff48d89129d34a87f8643fb5784efe9ee2fb:321:1073
0xb8fffc172d6009c2c2bd3c3fc7b7033ebf422543:613:711 0xb919c94ff15dc927224d210a4d62402df2890ec1:159:731 0xb923f3976aa61484e89024a5620b948549fefd1b:711:908
0xb92ba7108ac8d9fccb4b902986dbe66aea6533ce:496:711 0xb956a03d6695e0cd09c6b3825e7e31091ab3ec58:394:900 0xb960767ab9a0e4834682e850a6c48861fbc27eaf:692:1002
0xb982ab7c8665252e15e9e073a233beb07eb140f8:223:817 0xb98ca3d0f9198423e0de7d9d47a3cb655d861dfb:804:817 0xb999a5631eb4cca4641c333791243661cb688cdd:865:1032
0xb9a7314b4304e85b20302a41d4d8cbe0a6e67a4a:711:1044 0xb9ab5a718e0129f70a82a9e24c2c03c4485ebc57:264:737 0xb9c0b22f6848905c9b2afdaff8f16b85c053e4b0:129:264
0xb9c88412acac91043fe46078d029113445cde8d3:264:556 0xb9e40568fe00904c8a3e1b1a6e7f525f43072624:176:455 0xb9f28e8b436773f7e41d021c619d2a2ac2b12e04:493:711
0xba24436d6f887555aaf1ad4a52959ce1b4db6676:390:993 0xba3639cecde491aa710b1bbbea9c113d537e5164:78:876 0xba3e5609b26861f838c678acfa8248629d145e7a:264:960
0xba491bd76e6828e6dbe039e97713c3bbc9b48bd3:20:711 0xba5b4899d2824e1d1a01e6ef345b90ef7249e305:412:755 0xba72a1f1ffe59c643c45958d00502ac9cd2c67af:115:837
0xba8234809548e1aa5638f89acbfa19f0e1b525e8:743:1032 0xba956fc63d9c61c9fc4d4613bcf1385605a97e6b:11:264 0xbb065f260370cd78b42ecb7ccee9f0469aba1780:95:711
0xbb0a186c685977478c5d592676e8b075a436f20d:237:711 0xbb15c72455ee606d4091a41b6cab38268daddc47:321:479 0xbb3789f647098fe8b1d6770dfd35eace510a75db:470:682
0xbb3a064dd20781726be4f61e320ad5c1d8ba4e56:171:474 0xbb474671af7d3eb7ba5b52ef16d20dfc04478b2b:1032:1044 0xbb5108be6fb5fca6373d6c4fd3d5de4269d7c68e:508:578
0xbb66957bb858074f73ed6c019db1d32bfb4fc367:830:911 0xbb72e8cf7a24b36abfe60db1452f568bfa1f4350:321:388 0xbba678ea16729c9ebfa12255fad96766f314868e:222:935
0xbba6e06954e506b348dceaab75f1474306884c50:664:711 0xbbbe5b2ef4644976a6da57d97bb9d59f0302a20a:86:711 0xbbc3e76168708069a2889a1c179b14d56522102a:711:836
0xbbd8fae563778bc7da5399e641e1fc531900b6da:159:698 0xbbe62726e18231036cf8ce0b9901d3fabf91957f:876:907 0xbc092d0e077501d4b7483f70c9f6cf67b06d7f8b:149:1114
0xbc14de2c19c1843c1ae770b1de4419d2a64b3c7b:130:778 0xbc1e5d7538975dc0785ae537dd56177d16053b0c:711:967 0xbc29f4cfb504a1e2582e8faac691851e39bf9ff6:223:711
0xbc3279cc28ce7ba526cb32ce13bb3dac7fb3afcc:264:445 0xbc34940bd1a9be8a057fcf1e6789519f6f6a4492:264:873 0xbc37da929d7490d863ee10b1addcff93e4b488dd:22:692
0xbc38a1c29027f70ff980ab78d815ebf8ffbcdc26:650:702 0xbc390959403a06ecacad35ac9cae1164d091ae47:412:1028 0xbc3b840f5fac8dfdaa9fe2eaab970a0536ecd6b9:159:1043
0xbc4fed560e0c2f1ccffc8482e9ad608888b16ce0:468:789 0xbc53a480fc3321197d18b1c0ccfe1be8c02632d5:260:711 0xbc5b627c5a9589b830f93c6f2eb81f3c54ea145d:692:936
0xbc6e28fcf9afee181b3e166cad81e9c6d15a2ef0:711:898 0xbc6f1be38e9b8d738f54b68f7e0aea50fba0bd18:665:692 0xbc7c93480dbbe1708137543cfba0af6c99fb505f:631:1127
0xbcbd9535f6dc40968873b6a5508fd0747d77c829:192:390 0xbcda3a76c2aac376a59fedea8beb9936524e2c54:264:968 0xbcf07c7bd21da4cbce7402ccde123bf0c747d56a:316:711
0xbcfff3e91ac7ff3363d3e4850c6e3e4096049388:409:863 0xbd132fbe460f92302574c27dd6877138b8e3d6d4:424:711 0xbd32dcb762ee03fe2a11532c81dd9ea8be457381:264:1079
0xbd5ee6fbe21caf8ce7668158c04589de5ba3f379:264:368 0xbd79bc1519a5c72500c91ab272c4940d2a7bb1e4:311:906 0xbd9037deda3effc060056e0e0dda56fdfd88a0ea:78:998
0xbd9296ba4cda89d76b7d4e320f6986373b841b0d:264:507 0xbdbdfc14f8a13d62615b135b84042e103eecfeea:159:351 0xbdc60d411c0e57b40c24b260b3c8166385fe5d4a:711:1076
0xbdd7f72b48926986afcacbe14a8724af79f4fe27:500:817 0xbdf7d3690fb66795e38201cd56dc308ec27af0e5:508:575 0xbe05255246c76e199b3f69f27f163c22a755b001:711:960
0xbe084808f71af63717d0af469b7dcf56a95641a5:159:962 0xbe1031f5ebcc18d4d9889d09a6556d5d599373e8:332:711 0xbe10b06695fcf606d625d416f19053d13f998266:171:836
0xbe152e734b76ce329a314fe7f34e197cf9b7a8b3:321:1131 0xbe25d16875e59a6927b9a5f54caa282b62d099cd:342:390 0xbe46a12d303e31ff504868a731351d53e53863fa:711:975
0xbe55b0b9ff00cd1e929ae71a56a08bb0f16d6e83:183:911 0xbe60836ecc43bf03661922916403fb075f499536:895:949 0xbe6573ac350a7a5179992b22a5372e5ac56998af:57:116
0xbe7ff4e5e610c411e3cdaad6df0e205242c30e36:139:629 0xbea0e55b82eb975280041f3b49c4d0bd937b72d5:316:711 0xbea7f7c997c822a2f2a946d18dcbfb2ad4fba702:97:321
0xbeac0a29bf58dac1e96d2f9d51f5a200a91a85e7:429:505 0xbec5e4ab5f1b25c5c53aac320a7154bcae66de39:1032:1060 0xbece3d7f9baedf4151ee52e84d0d9b075899f301:139:421
0xbeced81cb562cf5359959bc064dcda5485076ce9:245:1032 0xbed1adbfe56f74b7ce2f70cdfa6a659b129e8706:650:838 0xbee6bc6e3f690ff4125c373a3156db54e9296dfc:803:921
0xbeeba09ca77812c761f16ad6905417dc80bb5460:321:346 0xbf11a23a62c409114444a42c17e7c883d3591841:548:711 0xbf521e99617361a9d0c1e130c0b76cf21323a93c:711:933
0xbf55fe16182cf809bc4b5b69d7bc54c3bd48ce95:61:937 0xbf7b1704eddfc0404307d875943d919f7da066d8:394:500 0xbf8e78c7101572a005d259623ca8c8b6fa394d50:711:953
0xbfb8038de640dfd457b9cc1afea687c67ccd18db:669:921 0xbfccdb058c4d600afa7bba49281ee696b2ec1df3:154:159 0xbfdee6a82b5500f1754a4b59b9579eec8bf03e78:264:726
0xbfe0084e83dc3116c528baa9832b6909c16e2282:711:757 0xbfea32ac916eb7a59cb5ecb2453fabe29606c7e9:455:598 0xbff1a061e31b64eaf20ba9a1e601e6117f119b63:270:711
0xbff9e136b6dc035a00c013641b41eea8f0c956ec:171:872 0xc007c43ff6fe47a69cf3cc394961def29ed29d78:754:1032 0xc0164394ebeda9236ba5f0665ebff31ee467fc57:711:875
0xc01ebed885ff9d705c4fe97b74af28980f2e6fa8:393:731 0xc035b74615ce212e2e3010e3742dfc03202ad0b2:450:711 0xc03f0e6efdd50b6bf8005c5fe461e5c9ab860a3a:653:711
0xc07bdea52bf0750f2bb3710ed3f25ae8fa8f0327:711:731 0xc07cb81014bae9e34706cd2d33e4690ac58fbb9c:817:925 0xc08e7c3f76e9faa23aaf22f983524fa693bd6122:176:632
0xc0963d0758e034342408f31b3d59937e919290ce:561:935 0xc0aff24ff8250e19a0a1fda382df97f5ffa998ca:455:1036 0xc0b9e18713196e0c73082221a6e58eb949e45ab4:1032:1152
0xc0cfa5eeb65df58b5ab0d4ef97cea94e294819e4:85:321 0xc0d2627d28f9f7ebcf0132d9a678db8e67b44196:78:711 0xc0d2daf0cd8383540102494d4f7fe10df8fdd4fe:818:1118
0xc0f97e77f612c5035e5db162fce4246f72787d97:517:935 0xc10f60b82b81d47d97ee0971017660c1e539ed6d:468:958 0xc1230e43073a27b2c0c8c8871a40f163fff349d5:558:935
0xc14b212be467c8ad70a41032c2f1c58ea183ed11:711:732 0xc1713cdb3c6207357b85b93d9a894d28f3d79afd:665:711 0xc19338c7a92dabbd27ff79d5f76f2d7f7a353201:479:830
0xc1ab591fde55934f422ab22b634eaf0e561a272b:974:1114 0xc1aeec0078cbfd7d782780be9a19711e5ca77bc1:139:1027 0xc1bb16e3f134e59f2ae96a523befda66d491404f:508:873
0xc1ccf5dcd2af0ca5a6feb0d1a16ef8898e31acef:264:557 0xc1d1b63c4b98179b58688d4865ae3c6e43052b08:409:433 0xc20cc06e250a7f1f74443d35a8e03545591d5c1b:384:925
0xc234dd4b93dadbe927f1b40ff0f18e06f477b745:15:711 0xc23cf482d90131f003c43966b7624e40a59bf483:711:838 0xc253ba03a74c853147107a3cb585104904d20250:85:290
0xc25c1fe6ded45e1ea88437d2c05ed0a96779b926:264:615 0xc2614eb3332bbc51ff25990ad7202f618be7d1ac:711:1113 0xc26e8f2696a0d2fe9684ecade84294592aef2104:429:976
0xc273f0a563e4e2086e2435574e46d974caf40d4e:711:1001 0xc277813f77dbd4b1e721a5bc1db3c12d1af20fc1:1032:1158 0xc2778830cb1936073e08ac1f2ed0ff21c4809c23:409:1039
0xc28dbd31c99537652fe66f1ee765c4ce63ae3cbb:418:692 0xc2ab73faa5dc4931389e448ca13d23f44848ad6c:159:719 0xc2b68db34ff203029a78a281af916a41d9ebcedb:539:795
0xc2baae777ddedbe0d2dc7bc1083284767d1af27f:416:711 0xc2d06fa462cf2228c6d645989cbd170048cb7c81:508:1100 0xc2d55554fb5adbebb46a4462222685c293153901:85:583
0xc30835f1c8703937045a83d9a6f8810defa13c1f:264:776 0xc31f63ee75ba8e63b4b547b8590caad8eeccb3fa:86:711 0xc334bacfad8d1d4aff30ec867d2d16521863eace:560:1132
0xc34e69e5cb127a68b97c2c67e59c62f7c741a4d6:607:830 0xc35b5f3f39627972c1bfab090dff8942a39c6e6d:85:412 0xc36781ffd0261e945bb36ddceb92f89bb3d5cfa4:264:464
0xc36b3c85bbed9ae2c7aeb1784ae71d36e9afb696:768:835 0xc38bd17c1198e92cb3fbfb81b077fec312b892b7:711:721 0xc3967be6f6c90ff64faddbfdb8a1d08cc7bf63c9:130:538
0xc3b86dfd630063bc3a0a13df805336afa5cad08d:839:911 0xc3c23e2202310ab808751893dcc157a78118a1a5:711:1010 0xc3c6c45f9f20ca6acc22e1da37d060af820bf90d:473:711
0xc3d721893dc8f6f25c5ca0fc55ab0f8b1def572b:214:711 0xc3d8b6a0714ae3e7c2afe187e0a0a731a249f9f3:617:742 0xc3d9e30751208c524568fd4925d1ed9d9669ff94:171:611
0xc408079d5b1c02b0fdd6223cadde6138f509981d:146:300 0xc412d6950d10428baf155118082c1b3bfe94e8f4:671:711 0xc4172f86e798514f768a130c155f63965f6ff4c2:508:736
0xc4258311b33e7be0b5a14682b5c4e93e9214cfb0:481:711 0xc425b41eadca8ac3cc8347001a475e427063cb9c:520:727 0xc42898b73292a9eee28f2340e1fccf4a25eb139c:159:896
0xc43596da82494bb80709ae61e7aa83fb3be09789:68:795 0xc43b02b6c41153d659c58d35dce589c18896ed9c:264:309 0xc449c1d3c095d742bebece74ad47f2561efc0d29:78:862
0xc44c5850bac5d05e45436d09809d3bff9cb2ca3a:264:483 0xc456798ffd0daea6caad0c2b6773202c8d02204e:78:111 0xc457686559eebfe1a5c412f018a3865ca19fa4db:264:645
0xc45a4074aa01602bc2a12b8faf1c7967e995bf36:470:728 0xc46e55c8b71faf01ddc2ff2468aab88d298bf788:145:711 0xc47578a13e20c95f174c0cb4d0b8de5a0226c9b5:937:1032
0xc47de57b03cde28c0b202855050baa6c827e8b9e:213:711 0xc47f3385ff8d5c742615a8bb79ba0fd653488bec:527:893 0xc4b0eb35d714707e43a6bf566f499f076590f3f8:508:1110
0xc4ded61a7f50bf1b38a290dc830a55098e5571ab:147:264 0xc4ede65678bba31cf3f0ad1e0dda42ed2b820001:623:711 0xc50652046f60433688745a8cede60446cee9f0c3:255:508
0xc5334795e7fe6ce9dd2a507f3142aa62ec8e8579:508:1107 0xc54df84c5aa326c899688ca687f4b75ff2f9b229:130:506 0xc5540568a8ad6eeedc7c9b0bcf91b0037765852f:644:830
0xc55e2f565b2837b0b5a87046b3594c15a4759853:511:711 0xc564b5fdfb729c636132b966fb33138290300383:164:390 0xc56f93e33af8c980b57e13f431eff05182394e0c:65:264
0xc576513de91a4498f1a30e7d27f778751e1e7c60:47:717 0xc57736d67d9ee021f7039a83900da6ea5b63cf4e:696:858 0xc59b331229d4634bcd1b11e0a023426ba6472e55:78:435
0xc59f6eff4a043aeafa4130888a465472c2f3fbb3:317:711 0xc5c0f370d746b972c3630df9dfa5f19b4e151666:130:149 0xc5f97410d3e9b9ddbb0c729b24284597665bce4c:727:974
0xc5fd7f0e33f3fc18e1322b7db232adc8a1e0b9f5:317:1150 0xc60fe6e236ad72e214fd01545f3dba2293e36636:711:784 0xc614c70082755493a3c38612ac7bdf4c2b0f4ba2:413:711
0xc62ac1ed19dead0e67242c83ee2df4560ad521e7:176:713 0xc635f5d8a864b7937ddac15b1f207a288a676e45:711:1068 0xc64f265d494c959aaad60b4a0ea4b4c81121efeb:634:711
0xc6582ff99776efc131656f65cf6870b254dfc379:159:886 0xc678015769c4bac0f00c580c763347228fcac5c3:890:911 0xc6874ddf1d22c1e22cf20e32b80a17b1d002cc0d:26:711
0xc6b22402bf79c7125f65e6d66ebd75bcc1d47232:321:988 0xc6c39f696acadd539557deb79498c4d6526c7b9a:170:1032 0xc6de514120e2553cab2f0102ce18e0ba9988c24c:125:711
0xc7233e2791d8719b20f0c6c7f74e1f596167b3bb:159:209 0xc729242ce5f9aaae62d9607608b145a78a2ce026:264:997 0xc7883aaea4964143a45bfbbccc3e2b54d7666f22:115:171
0xc792bb19e72a00905ca97294f6ef4ff8170320c1:559:893 0xc794531e50b7cdfa5fc5ca6e6932433f65314d08:543:837 0xc7ab7c36b6a9cc8d03d92788be634759cd3f1958:264:383
0xc7b5aeb72340f6f40d2c5c811e382eded2ecfc1a:264:434 0xc7c16efbf600ffa345b2ed8da77835724f00bf0c:390:1109 0xc7c59293b12a8e35ca508af8c8730edce27db225:459:711
0xc7d337124d6517e43a48fcf2cfed493427286db5:911:970 0xc7e9f825029f2185cd9917dcc7ba30d5ea92b6be:264:1143 0xc7ff6daad1bd649138e89068ec933a693d8314d4:508:773
0xc80be77d466eaf068e76c10acbeb7a6b34343015:635:711 0xc828f0490c68861ac74d44ae259ce8789540c224:324:508 0xc83d0901fd01a7a7d59bdffd3687417270d6f2c9:692:1067
0xc887c813dbd771bd1ee7f1ca5bf253e15e004119:412:841 0xc8a063b6ccf46af5b242d0696a5f115eea23dbda:158:711 0xc8adcd854dc5efa48154c95749934c72858fd3c3:264:349
0xc8b312463c2f5a2e05d7c1385cdc757aed906073:429:1124 0xc8b8ff241512f5e8f1701e7951f74339df789f2f:711:742 0xc8c6bd26821c76bf1467e339426c378ebbbbb25e:455:580
0xc8e97266fc0f40ff250b1417571f3315a6fb1722:135:817 0xc8f81d42820a955b9926037ecd002be6bd1bf468:192:455 0xc901a0c49ffc72391a87f64350faffdf3c0e862a:727:955
0xc93bd7670c0bd18ea11c2ef0216ceaff5fbb31ee:449:1085 0xc94cc0d9244317101618d2f51e621c21815d99da:140:911 0xc955712525198404dd3db5c650cdce77052ea257:880:911
0xc9565bd4eab2d3fe1c1a6fd568b6a68e45c008fa:159:289 0xc95f094686bd2246b982767d61a987ac78977c00:711:892 0xc967e67a9e431a931dde469e7f7f81adf994063e:78:1023
0xc96fd4714d9607575f4347388eb12e728e419b51:264:1044 0xc98063ae080ae7db25af8485b261a0a1bb69d42f:289:616 0xc99fe33a89d2a85161109b14b1413428f359ae44:861:978
0xc9af151af29cef2673afd7950301d0dd15a68bee:99:390 0xc9b12e09b818e833799f4d5fec735487b4aab587:489:652 0xc9c0b8d6e4215c2cef915a6699f146431a0fed7f:258:321
0xc9c3c2b2695cfb7dd5e3632c1461c82fa5d9ab62:473:825 0xc9ca200fc3f5e41a7a60902863f0595486bd0aef:602:827 0xc9f1d59539f4c1fa710b7967556a8c8d7bbf7007:211:711
0xca068090819d424affb9f51b35c96c949523367e:145:711 0xca1104af2072b64db81a30a8b75ecbd2e2e947c9:586:711 0xca1ce4031059a7573cb3504d49cba958d27e1075:393:818
0xca253c51cb96e105c17777464eb6d8b2cc81d5f8:43:682 0xca25a350b57c532f53f36183d31ebe224a64ea09:159:1003 0xca5ae7d2401b5a3cac661c0e00360b19fb1d7956:704:711
0xca6c7a5c0735adf54ce69800971c980d4807270a:28:508 0xca735b0db8d16275b0598fafbfa0459ef2355691:60:163 0xca9de6abda074794ec252400a3b3b8f0f0742cb1:508:710
0xcadbbac35d13c78ad7784102ec5a981918ef87ad:441:711 0xcaf0e967324c4651fbacecf56ade0abaf9e8e84d:150:264 0xcafefd65641215d834c2437ae8104e57cff74f9a:185:508
0xcb0914dd6db3b9e21913ad55537db88a4ca67bf5:513:893 0xcb1b168835ba38b5141c9907c692f7b24effa274:321:853 0xcb1be0e395eda3b4fcad3e6c4d7c844cf5769507:711:897
0xcb22400709fa477d1b52ea8cdd64257735ffd139:540:711 0xcb2fd7c5536f06bce18edeea1b4de3b550407922:692:984 0xcb300c8ac8251e3ea6bdb157a19992d3882b7e65:711:866
0xcb73f1d4c11d5d0d59dfbf04316518ca52bd15ef:269:650 0xcb916e4635117497ad809339ae51e4ca4b0a17ba:711:1028 0xcb99800b71b7fb0696d19c3aaaa20c03d2d7e449:711:876
0xcba0f27684feb8dad87938596ca3898829c68a27:692:951 0xcbaad7c822a6b6ed6d131ad35eb5f995818c8b61:711:900 0xcbb0b07edfb6752f30521bb773f523b16707fb66:418:711
0xcbbad671ca3a46a565551335c10144e75554b367:711:925 0xcbce184c7da6540318af64f452f63db5defe7fbc:711:802 0xcbd8eff35eb6663fe83379b6a6cc3437a65bda29:159:297
0xcbe7bedc0fb509bd530b34c32770d043ec70d1ff:849:996 0xcbf41a686172a3552e94c80962a542dd036a6727:711:782 0xcbf6c8a33bc3a7e7a6c73fe709665736e6ebf128:359:727
0xcc16c38d2f122f89624f8781c6c1b110287f25da:711:1157 0xcc1a62d835ef924508118a8c46df491f090195da:24:711 0xcc256abca9ee6f273cdd41053f87d86884858f57:159:441
0xcc33afdad0b61c84ce9f0798c5bf5ae61997f8c2:649:711 0xcc3763134b9bc4c9e297d4a8a5cefb953f869062:789:1107 0xcc3b7988ad1e194d3be4532f0f23fd20aadb6ee6:172:935
0xcc4b43a4f17483ecdea4c93621c095c10bf7bf19:227:711 0xcc5129747fbdb1c297f6394a7ae0784e7b874e90:473:704 0xcc5ef4faf5e385c537eff55c031c13b6315a843b:264:867
0xcc6aa58f03ae907576fc2f22951f7ad4b5f7ee24:171:831 0xcc6c942cb94b01df494c6b0f5655cfd1144c5051:203:911 0xcc8b7037c323262b057e02c7f9a17cbda854e3f8:580:893
0xcc9504195f1225a220a5310aaa97a9c11d777cda:515:711 0xccdfd441e6c788e2ac84abd2a4465bfe9e378ec3:139:893 0xcce0afbc3d7191f641b87f363565beab52d09756:818:974
0xcce539376f961c38b4060223c15ba01f771c6afc:711:1107 0xcce726b72352d5215bcfcee9f9ee3bdea5ad814d:97:711 0xccf30ecc483b73dad5d41919d7ed96564de80496:711:953
0xccfdeb95c89662a4acf4a5f81105739b99551bf6:711:1108 0xcd06e2680f184fb789ecc37e3aca4847e4436c89:176:422 0xcd2eb69a1249b25e7e30a62ae3a67a2970694cdf:141:159
0xcd3f5f9853244375b996b94077ff8694c5e7fc5a:544:1052 0xcd50e3665833a9a254014d63a681823d699e81e2:356:711 0xcd57361d28be6f7ce63a0512d9f6ad8e9a16e07e:549:1102
0xcd57d8f93631770db60b0a1385d4627231a43021:149:1103 0xcd57f27a865f18b61eceb3d5bca359bbbca7a60c:409:473 0xcd584935749dc597f0d88616e6ace8d474f4c255:264:1042
0xcd77dc1a72ae48a33340dd458b5d8e1bc4a19594:354:412 0xcd802a53c24d4d862106211d6214e4bdc9308833:717:922 0xcdb9ca494720678a58e26c0def8357ee9af6b45a:711:766
0xcdc0100057f722bf1a722a7bfe507469dfaca48f:566:789 0xcdd3eaefd9d4889f0da233b3f53d9456110c333a:650:727 0xcde31e337cccfbb46892cfc634299c0bb0385379:717:854
0xcdea24d2cdc16ba249005e5037c56a5562fde88f:192:727 0xcdedb3f373318595a4cb1b703b2d8b264f5876e9:692:842 0xce1e9b9eafea6f0d97b01ea524c15b13ce5a21bc:159:577
0xce38e4fdb1538030a9d43d2c81e09ac4c2f33d4b:291:858 0xce3aa51c1888a6637f2800932d496055e6a5cf36:30:711 0xce3e569e787c3283c1afa817bb43a1b5187c3212:521:763
0xce60a3a7f9f5b0e1b6ff7966f01dec38aabc92a9:264:919 0xce87c36041f7d1488432690781b45aac9d17a63a:711:1066 0xce88cc7241ed5990e5f4ba65fdd0d40a0dd47571:690:817
0xcea23139fca900cd4895430505c0b150a8b56f5e:508:986 0xcea6acfa4d6327c1825cdb443b76e1269ec89f77:321:954 0xceaf0b1b851a543cfbf62b1096b0725fbfa739cb:79:711
0xceb14bdada2c2eb74caaa940c47ac41481a76348:574:711 0xceb60396484864e6ae113befc6d68fca937f109b:94:176 0xcec0cfc863263b903ae7693d86d58767015cea75:159:522
0xcec3b591fbd50d7e8ff46ce40e4ef763e9016090:711:1114 0xcef0a0c62095fdb83bd7ba26c772d373d0c74391:406:711 0xcf0a47a2eca394e9603229249431818ffadffa8f:171:650
0xcf0b2293cf3cef69fa25f040477eaec413640e62:225:901 0xcf101c96dac20b2a23a8824ff363e72f2c9ecf0a:264:324 0xcf124e812f2848515929ec05b429e7200bb43ce0:112:159
0xcf297dbc8b85362c019ae9ade44bc7c9c82c9b67:264:945 0xcf2baeb2ff4bf867fde1f0cc47e3b545440c9af7:484:580 0xcf2d1171321a2dabe83f649effcbb59296e244af:149:692
0xcf3be20ad9a3a4d848a9d10800b4477af6db8e68:90:727 0xcf6cf4b4a60c5807116f8235a7d15719640301bf:701:711 0xcf6d7b98b8d8d5455684e4a1effdc959969d7496:711:752
0xcf7ae8eb702caa06a0dff3f5596babf41dcbebbf:179:412 0xcf8837c3b31a1ebdeec63d1ad757a760d90660b7:159:716 0xcf8e93e6f9bd76a6beb30ac1ac8c4f44e51589cf:423:455
0xcff401beb80e0805961df5e024aa26cf3e144015:508:745 0xd0055ad91b42102a857989623a2f2bef619dab4f:264:307 0xd00991f5ce54d72bc9973e7a76d6f484eaa79b68:366:911
0xd0196aa982c0ec544ffc68439b4ecbe09db4daf7:711:829 0xd03df0dd87c5b67de90a0936fcc7afe0c22d8bd0:542:818 0xd046de4f2b82430f4e924decc6eb80c7997fbec5:335:711
0xd04d1e6436c4cf76a641cb50dbfca5df1a34e80b:171:864 0xd05afa53592c75a74980d14945bd6b3b97ee4d14:473:898 0xd0656ed429d9559c8dd71534d446ea2c2be30c63:289:792
0xd06bebd87c254c953c2051552c7673b97c231167:296:711 0xd07321ae781c9e2fd68b00d5378841ef894db8d3:264:1056 0xd078bbb2075d0863ebf583feb86ea383b158e004:727:1112
0xd08efa8abbd23bb3e606449065a0d6d57cecb739:285:711 0xd0a00bd232b9fe008dbe34fba34aa13ae16b924d:641:727 0xd0b87877df6dca50d4279f5077c96c063d15dbb0:192:917
0xd0b91a0d48f457a558f64d3052b5d67857675e60:390:982 0xd0c7141e4f1169fdfe6681a689a443939e7e077c:574:711 0xd0cb0613d1ff06dcf9f76b94840f30c38b58fb3f:711:883
0xd0d92a8c8bd065259103b61ded8099d22af92707:711:1153 0xd0dec4467d717044cc1a5348992603c7facc7b28:205:300 0xd0f470459aba5df7bb0e24f4610d9b5ff2a1a15f:255:911
0xd0f76ca4ac32f5328f1067e7ab266855bb12abe6:152:711 0xd10774fb60aec7ea3220dd04a248d3a810c1f3c3:225:594 0xd109094b0abe7e6fd536519d95847dc46085319f:139:727
0xd110be5ccd82aca349a31663819802fc9e5f7e6d:429:841 0xd11813b94ce64886c1cf7dbe3f46e5db952c9482:455:897 0xd129883675fcdc2bae076c95fa0f550231f6407b:232:651
0xd13b5055b7806cfe109924a65558cc23bf8c37ef:171:1077 0xd15ccbba890320b22c08d39f44f18884889ccdf8:727:930 0xd15f391465f818283cb9439546d5983d731df355:711:904
0xd1621a9433f63169cb2dac6ec279e036ccc97ee9:171:263 0xd16276c344ab3b0d64ec3dd4baeb02cebf166c89:493:692 0xd1687340e568dbed094ccdd116585de3c41695c1:935:1117
0xd17c8388ca8fe021d8bcfe1e0ed83b9ab5ebf054:711:972 0xd1938e86556b6be13d008097d5813540194df7c3:40:700 0xd1a2518754796016f177e1759f4ae50a4dcda333:529:711
0xd1c252863d0620e5e389934f0c978c3eb9542219:711:799 0xd1ca21f49926f64898f29bc66c0b1091ff9e5502:159:440 0xd1d1c4f7b5ab6ca0d9dd88dd6832d72c639fbc77:267:711
0xd1d6dcbc82c89095a54a2c25265c9a9d74115b64:134:1032 0xd1e3991109b1b687f3546da723d7ca72616307f3:508:755 0xd1e566a9dbf837c7698d8bfeab944b24c8a0987b:95:715
0xd1e8774d8c568ba077e873967bdab9970d2004f0:1032:1107 0xd1e988f4aff893b59d6b3a3e9ac14035f923ddc2:57:893 0xd1ec7f524f1720793f18769518eab89e177bd8db:412:711
0xd1f11feb9681c4584e83ae09c1a3fd78ff592130:858:1010 0xd2046d3f7be942dac0a0c29a8de613a50271d762:711:741 0xd2100996cdef0d422a5e9f642fc2003fa3ae8d07:264:1037
0xd225b010730b50cafb2c9330cb89224b2031ef47:394:405 0xd2460da06b1742e26519299ba87cbaaaca669866:1032:1154 0xd24aead73c49e67b21191c539d9868623fe28b32:139:468
0xd256337274a82c31525f45454e52da6f21ffda1d:153:206 0xd26234673860660fe4e536ffebc1605757a7be85:159:677 0xd27119a21eb22a5c0cb352bf71facee6fcab21f5:711:1001
0xd27b0b39f9019c602d947c5b81bfc3a78f7f7249:159:582 0xd27be2bcba8169b7af0bdfc9f7900c003af386e8:789:890 0xd2c4e37798e7c034d6e7db9b821aa508d4279b95:215:711
0xd2c93d4fcda0c046fb1d51da85ee79d2f742c8ad:159:610 0xd315c68e463f12ac23e324204af75425332c14a6:466:911 0xd32114292cafacc5651b5e35cfdaf904295f44e3:23:935
0xd3228240453ebbb83f75a7f12c629c73a3278b1b:468:544 0xd345186ed5e2b60243c097666728093664cc99b3:400:711 0xd34d86306222cc82072c9f794566910ddbe01c3c:727:990
0xd3818908965409759d2c9028b1db0f2e88c9d46d:159:788 0xd382bbce066c033404a41879b74a974b2be44669:841:935 0xd38885884c31e3ec672da5a889d038b642264981:711:719
0xd38fd65e8bd89980b768108ce5a336fd3b98f28a:114:264 0xd39478f41b087d42a514160ea0364eb7f14cdf27:711:916 0xd3affd4b3d3af5b11f3113fa6e53622fe085bc66:921:936
0xd4126e82a55eee693ab1bdf70ce41aa0205b374f:398:711 0xd4225be9ec59eca4c9a050d84c5ddb5a47ebd230:7:895 0xd42a4b1056d0aecff3534d3e2bee66d42be54a00:716:795
0xd43e2a7016910aec1162a6790b21360c243c17b0:34:711 0xd43f2956aea59073ba2fdfd7734dcb5650e5b9b1:27:159 0xd44242cc6e4ff9e36dc1fe3682d72fb2296077fb:372:817
0xd46420701b71dd9527080d2252a71de6b3472735:376:711 0xd479cf704f9cbe86c0400863f06a2641f5558c52:692:704 0xd48203caddbbd18cb690d0fd99851cc9c8e76efe:323:911
0xd48629cb22a7162b4b80204ed18b1b5b0b5dfb4d:159:870 0xd487c3eb94ac4a5409bfb9acf93927f5be2556ce:264:276 0xd4aa170a1234702534c1bb0714fca931d2e36953:57:617
0xd4ac0eb49b88f57b7f0c2bb1014e6a93f61dff55:711:746 0xd4bb7caab9c7854852d0267477246627b2df47cd:420:711 0xd4cd86996d37a3c19889de06edf46d50b08c1acc:468:692
0xd4d367116a5ee0de7f7a79cf170c12f1d687cd2a:139:393 0xd4da4049d93df1bd2d93f74d1c43209ac6895158:159:1141 0xd4df20226577d1aa1fddadf09634fff49ec35e5b:171:1070
0xd51845e429a172516485d7b46fcdab7d69d398e4:159:845 0xd52fe930449f93b10ce72d4460f52fcfeffa69ce:176:1077 0xd52ff8d97b9889dd1c2d179ca1ff17e056c5653f:117:264
0xd541bbea09a1ea536eda40fcffd7c85e147daf6e:111:711 0xd5433a4eaa170b18cf439c951da7ba611cd186a9:373:1032 0xd5549212b1d860101195abe879f84712d761a0e0:727:762
0xd55cf0207ce6a49e2c913956767ca3372ea1f8aa:262:617 0xd5678e8e1438ffa252e04e9144b7128bb5b22170:650:717 0xd58c636cd3a40c427a154c5734cf794b95aefc36:238:711
0xd5997cd46e5d6ccc170739d584919ebd454ae995:711:821 0xd59cb0ee10064d654b8d1a5c23ad8bfd70dc43ee:353:711 0xd5b789da68f245779a204c40b1cc1f4270260bb6:1004:1031
0xd5bb5cc054af13d668f070392f649a990e2fa7a4:653:795 0xd5c086ec1e78feccdb71457370634629a5d47fbd:246:661 0xd5c5fa8737a6faa8812f9ce4d39ebb300b1c425b:192:692
0xd5cb818cc3a193215cb790260b296c0d1b98a5ca:149:289 0xd5dac7062ea4462b0f3b11071b0277cdad51a84c:171:296 0xd5f3a0605ebc64e01e66af742b9f6223144b349c:264:1129
0xd60ec72ed8185b285888528c95eb551eff612777:200:508 0xd61b48a8271dfa563b62414c74582abf46b98d42:952:1103 0xd636fcca105873edc109804a2d6a2bfd0204492d:684:711
0xd6395bfc645a9927d8ec7206a74c538e74c16ed9:711:718 0xd63fb1a00bf70e7f95852bfb4c8772888335caa7:711:1103 0xd641f9fe5659cf2cbe5f20792de063401b2f84d9:171:800
0xd664b71a09094799f5e93372dcd35b4da696503b:650:672 0xd69184eca63d48a7b91bd14a556a974332d8c5b6:93:711 0xd699c7baa8a0fc13ba12ca6b3d5c48c44ad896ee:711:885
0xd6a60947300dffea966297295368c205c523a3a3:159:1146 0xd6a9e1b1607ee7194e2f53520dd4c6ff66d07f6b:264:712 0xd6c89136bb8d3872be0f4cebe02709c9263f0be7:264:579
0xd6e2c3b3b3c0f14e1e41361160d9a33f03908d50:911:1008 0xd6ea50149d3978b1128385d230979a244d40d5d5:14:711 0xd6f169463ea2783ff72fbe5011f9533a94f21d5b:711:1156
0xd6f943a2e44bbd1a98b1485595272a355b07a5fc:711:902 0xd70616dd72f6d8cd4b698708c6325a4e798c7742:78:1095 0xd72019b25244b26f353666039e2af7aaaa3ef5a2:522:711
0xd74b65a8216fc5fe9a04ed8dde96663ad43b7b7f:176:963 0xd769f5b1abb62bb58619277ed54115380944efdb:131:412 0xd78f746c579688b1fbc8041e1d34be0bcd5a17a2:31:176
0xd78ff4e3750f712b0a6c54c1463c7ee1c564544a:711:1146 0xd795db19f2db4b06aaf63f8518cd7924e4bea432:159:992 0xd796339e6bc1c9df6b36492a57a1d31cc8822e21:159:162
0xd7a722ee6d1753e53c2c44d49fceb394af39e1bc:310:711 0xd7cd2210c44f5daa9b7da3f4a21b6262b63091bd:60:711 0xd7ce210543f6ed2df5105dc060bfa9c98f1dffa8:159:290
0xd7db213cfd3e0c80ffcbfb6e88f33ab804d0e627:288:711 0xd7f8b0ed8e06782b2dde967bc9ec572bb4b5a8c2:711:770 0xd7fb4870b3f38d2820175f7d3bab99727c3caec8:307:789
0xd81203e59bfab919beeddc109c539c2032f716eb:264:533 0xd81594441e4823697a2ad100d04383de2dc8d009:898:1011 0xd82abb03f6e9630c8d6ecab2046c0248e89b4a9f:949:1140
0xd82ebb5f64be0359bcaa5ab2188e19ae17fb7229:171:949 0xd82f152ff27c49e4150aac348be8964f07f91ead:1020:1063 0xd84373ae918bd759005baadcff93584b24270306:222:412
0xd8500406a57bcca5e071c0fb3ed33f64ef7938dd:300:941 0xd86bab53b776db0ba8ec655e8acb9b81ad8e2ecf:921:1112 0xd86f6d2869501eb1c7fd91a2da277f92e79fcfb5:549:642
0xd87797661e00f6bc378b9caf924f7430d1c0fe5a:326:618 0xd877f782bf0b8406bf79b49a17acc106614a5304:89:181 0xd889adc6f08f6e3cd6d5890bd1f5fac307ee413e:557:830
0xd8c7ad9062d5d979ba0fbb47ec21de6a6b672901:130:669 0xd8e31ca36672e64b7697ed8aec13cd33314ebf0d:282:711 0xd8f12346fbcea1772956b644424257e8aff5bd54:650:1004
0xd927c1eab6cbf872aa900fdcd18a455e0a8a319c:192:351 0xd93382f91a3b4353f5954d55a4e6b4380b7c93ce:823:837 0xd94cd59b90ce0b1f7bc507f7ec760fca40663962:898:996
0xd96e1175ab414afdf2ebc0f3b78ff62f6e1afb1b:571:911 0xd96e32f6de8ec5e973143d6fa4182c6b78736fbb:68:711 0xd970ad7a413c5c765bc230ea0f4ff051af7ad74a:711:1138
0xd9913cae18e45dfe2be240d68356b422cb223127:342:1032 0xd9956778b07f09af8a1b31a0df727d052325d252:1010:1088 0xd9a25ba1e680ed7720d369c591c9428c2c082430:711:877
0xd9a6b4385a11ec4fa1df70f164a4f18e9d6c02c3:290:974 0xd9ac1ff978fc8f0872ae3f61cf775a8b4c663b74:289:536 0xd9c787ad8b7fa44955a282ce41491cfea82c574e:130:884
0xda10ef5d4c1f2038d2b3d419d0b6d19be367d20d:731:963 0xda253aab14dea35a6ed767ae7219ca07feb9b03c:607:1032 0xda33c3996a8afc371e37e9024863144cc8c21d42:354:711
0xda54a8fef96f5d83b050b10717efbf262d7bc9f7:711:1099 0xda5c0479c4c834544f328e1529061c696943f28a:632:1138 0xda7a59ede15b3d1861f03220cfb873fd2043756d:264:380
0xda87f18b6cc83e56acb11c81fac8733fd8968098:264:1139 0xdad4d9b601a289145ce10f0335a29f5e7df31b24:134:508 0xdae1bdfff9cefb9f4e1c3c2bd749c95cc162d572:686:711
0xdae806a62e593383d51c2a3bc99556abc023d429:570:711 0xdaf2e329b7b40582526a8dd28efeaaecc9da2d4a:429:963 0xdb0162b6cc00b09aaaaa500639a8cb2fcbd1fd5c:526:711
0xdb03ca655ee0ab69d93aeaf48495f76063411ae0:55:264 0xdb0ebfe6134bc34894949faec41d3be943a675eb:53:711 0xdb4422928ed9b96369d107f04af55b0ba25a1be8:192:1103
0xdb4618206f5f5a4aad840fd9e56fcd56ae206dbf:570:692 0xdb512c5c32b8975d1971bc24e4f389dbd0e05f65:711:872 0xdb74540bfe56f0756437f107706061812cbe57b3:188:420
0xdb7484c32ae745314db15cfb798b58db27c76694:171:176 0xdb82b0919584124a0eb176ab136a0cc9f148b2d1:711:801 0xdb879e666f162a7fedba8de7775b309f3d393117:128:508
0xdb8e31442bd8f68d90c5dac2818442a748ad15c8:472:508 0xdb9f78125d0ea23acf40aa5557dc6847428dd406:57:530 0xdbac61982bef4abce783800a9502642aa04d2de8:628:1115
0xdbbff8273d952c3301f59498235362a72f58b6ef:139:696 0xdbecd3c7a969838976b4f71f583e35d93fa43992:522:711 0xdbf4bd6f0d738a6b837cac4976fbd48d0424aaf0:159:177
0xdc075a158567a8b49e3bad40e89de4d8479cffab:711:869 0xdc09a69bba10212044b28e8ec93248c4a2774129:62:159 0xdc18c459479d339d8c1b6db622e980354b8e43d8:17:409
0xdc4a160079e3bc93ab62026c054d448add0e3985:422:818 0xdc7f36485ea99e6831135bb1df9473b4b8932a4a:390:778 0xdc8bc6b0d523ecc4816444617b439f5553e5a050:455:711
0xdc9bed065edeb6dc2ab6025cb7cced4092108837:711:1087 0xdcba7428ca028c7014e87602ba8808f2e479ac08:78:1091 0xdcd6d4737491c9f9eb56ce9fecc72c644cc7e57b:171:205
0xdce03a1fc1425c4c980de1d02fc787a44a9c9b05:723:925 0xdce60c913abc86c37a237b05307605d7a4ddb957:155:321 0xdceecb52ee7e6f6adba7fc2f3863296700c8f1a4:650:977
0xdcf00905117727475dc94554584b0db5dc66093e:159:478 0xdcfdaa222da7cbd7f7e62c45355d73462ad6ac4a:508:1139 0xdd0941f87f02f736d8f549dfafb57b0d58fc0ffb:560:716
0xdd0eef27ad7776dd2c6ddbcdccfdb1f72db1e979:264:655 0xdd2cce93b521989c0041c22ef1feb24b1e843b32:711:833 0xdd3ccd969cf4359da28b2b0bfad0cca2c3884f49:34:999
0xdd415c1d1b2e2e00d386b698e31020898ba3a94d:638:711 0xdd4ddfda25100839f5b99dc4d3fc56c7d89a2cc1:264:419 0xdd545fc626757b2facadbc1e6d00a6d31e158e1c:711:815
0xdd5b7d906bee119c414ebc422a636d4a2c5a05cb:711:1122 0xdd6ce11d10ee8954ffb15fd0d646ac68feca60f5:412:1124 0xdd6f911110c7836b9cdff9a9a69a401d1549fd42:264:545
0xdd88a76f547b5140ed3a06bec7e965e59bcc1d54:429:678 0xdd9429e589531188d0a5cbdbf997c379143a1919:711:1130 0xdd98479b159c6bfd599306ba1c4dcc62457b7190:508:525
0xdd9b06c9c999553bfe5b429aa240b2cf65d7e4d7:363:508 0xddaa0f4bf2eaee8e13b2045d03075c1822856dc6:469:711 0xddbe8cc02573aec1a3668d370d35e8ebf5e84803:711:713
0xddc1c98fc2688a42a93160a93045d50bc1b7f9f2:227:412 0xddd5f7b74dbdf184c7e729288fe1c9bea04ec83b:333:711 0xde0029749b7edcd9aa273937ec4747faf8d1425a:711:1131
0xde1d7d3dca09f61fb159573550bf6a8d522cf788:247:508 0xde1eaa8ed6dbb9abdbcae92b8b4960c0cf45c19e:264:1036 0xde4d8f81d1df6d9803c24a956e5a96787fde6824:27:479
0xde5ad3c20bdf9e963f48416a25fa11850c1f18b5:224:798 0xde8ddb63b16a4020d47547009daad83ddfdd2226:770:925 0xdea20bd78ca45c5587c952b2f79c7a8a12f8b934:151:412
0xdea80209bf443fd4d14f43f98778a73da76c3439:360:789 0xdeaa5e47052033a6bc36efd29e42f87e992789e0:361:711 0xdeac72c3b18427ea0ed1bdb6781f6a5ef9a2e111:159:326
0xdeafccbdf6364c2dba459e5dbb9b72b969f2580b:495:711 0xdee603cfd3944df04a08676a346b8dadb9236aeb:264:639 0xdef0987447aa7350330a9dcb856da974a4660815:818:973
0xdefe99339929e30fc92367aa76d2f8528a4e37b0:77:711 0xdf02d606daee5ce458b90b76e35a837fad5d2462:264:1092 0xdf111e2b7d616bcb57534c076f7886e9461f3a41:711:946
0xdf19132b246f2df75fdb114bb89b190b84e95fc4:1114:1152 0xdf1ebab9eeec56fdba0e368347890444feb12847:711:839 0xdf2cb5e320ca28de47278c070160435a2751aa90:159:415
0xdf4c22c6fda90fa4801a5d6a5a970f983fae8663:159:730 0xdf57b0b98bf283ef0cf25e596879ea3cc604e774:149:337 0xdf64eba3bc8b912f52fa4ab4f89707a3c17f8cec:1011:1127
0xdf783343a45d681d30dda60900a82995ae51bbf6:95:139 0xdf83195dd197e1dcacaeef360b1e294e401d7275:10:711 0xdf8f81942fc92b1911de9734b5cee21eadeff23b:711:1052
0xdf9574901366281838de56b742eadde538e45c58:411:949 0xdfa05549bd7a473ca99c0d589b6618c86022cf1d:146:163 0xdfa856333bbe3e9c3f2c0b6e0f034c6d1fd31dc9:554:711
0xdfaf40212325a8380bba4b7af3f17c52bb2655e7:711:912 0xdffaf428a4eb9acf40b8ad77216521391de55908:554:817 0xe011f9717068bd00c3b4a96d8eec8895ec992ab6:390:710
0xe017f8897d7703818790119dc6bca8ac045e1d81:50:711 0xe03166d5fd2e3dfb751e31e977b8b9807114398a:321:711 0xe0474191e496a31535d5c1436b5d43eaeb5950d2:138:384
0xe047ab46ec7fd6c296f7ac15bfe57487c2484bd3:321:856 0xe05e3c68c8e185b6f9627860219b589684620a4a:159:1050 0xe05e8490a63935340e895a2c172dfb49fe5f87f9:918:1115
0xe071ecdd35f854d44814f0aea233b9ad375b92e0:45:711 0xe095503cc96582f83681208f2e2ffc9ddddb172e:455:833 0xe09768c331944c7a8e5fc052ad4306096a6bfb1f:711:744
0xe0a09d8d8425750275c7563fd16a186a588cfd72:508:865 0xe0a16d9fa4cb9de1017df4917607b41baeef99a0:192:290 0xe0a6a2dda07b729bd3169cb41fabb66aa4df4b8e:711:762
0xe0aa429ce6660b9294083e19d578818e18dc60b3:412:899 0xe0bb98b08c9dbbf189a1300bb7bcc78ab22926fd:490:692 0xe0c999d8b12e1825e6102e338607b3d5f7d24c5c:725:1027
0xe0d1f0830786a41a92b0a2edfe5c2949467d2661:194:1032 0xe0de75500dcce0b861003f19f439b8b1144eb00c:257:1070 0xe0e1f83a1c64cf65c1a86d7f3445fc4f58f7dcbf:149:711
0xe0fb8307e118c1a84141e4dd946bf8092d4814b8:412:479 0xe0ff53e731f78ee7520bd839b236e26502fa4ef2:159:876 0xe1161835ea33e8f295402020cbc8970310091c96:858:1001
0xe11ae46aa5200984d59ff54f3b2c7ff6ac6ef749:666:711 0xe1257c9a8c5b19969f6867c165f9b249fd7e321d:171:725 0xe131885bc4cf1d3e89457757fc97bb183f6df765:508:998
0xe135535d396ba73f1a0a25af7b98d2ab5120d8be:858:1118 0xe142f54a9e071d13170a0d8608299b047e51db99:577:711 0xe149f247123b77e0ed23cb0e4ffa9b9f27cc45c5:356:412
0xe151c21e24ff61f8c7e3663434f07998900c8da7:357:711 0xe15303b0836a16b98617de6ddd2a8db8a35efd0f:669:949 0xe15546e8ab39061d94a6c0e2aed09967e7c65ba9:727:957
0xe18016d146733e0b5408e10428f3322604340411:393:1114 0xe185766e7d346b1f6d8be1ba2a10b1abb22ec0be:23:412 0xe199a7aa0000c738b5fae7fa8b3a3b4af88a8e03:300:711
0xe1b3034a2d540019f49501a8f93c037286df164b:158:618 0xe1c3b497b03ca6ef915fbda360d46e1fa34e1084:711:994 0xe1c42257ac634fafb35742ad862901e68a676653:251:508
0xe1cb5e071bb3d5d3826b99f7868cfe231c58e39f:159:282 0xe1d9aef8f4e4ef7ed2c47bca96880d401b270a04:325:711 0xe1ec2428f0dbba36d531256ff5db86dfb2727fe7:692:1103
0xe1ef5aade21aab7360f9fa01c1a55274730b5153:88:508 0xe20c0b45df31d8b7b295310d99a2f13be8e72425:354:390 0xe2110c88c8dd834720762d639abe5128b84012ac:130:891
0xe219112ce63abd0173796e8833444bc11752b9cd:36:711 0xe219aa3cbeebea014451114b219c23197004be0f:671:725 0xe236802e430d88cc385ab8ea705db563abe87886:317:711
0xe26e789be0d4c871be0f7b787b135e52f6640798:711:816 0xe2726f0ac4249baad0ca302867c41ccc88acc4d3:321:621 0xe2a827ac7229b2213a67723102f73fc6c1483e13:149:351
0xe2b1111d31be069510937b9fad08fb605330299d:711:786 0xe2f3317b37510c7fce7673b6e1cd58e4c176f394:264:603 0xe2f83143036b63ce84373b1621c065051810479f:176:479
0xe2fc2c307122d5b37f46e103715d7b002d874d56:711:854 0xe3266cb803144e5685a9d4934fa8dcc3ab7460b5:264:643 0xe345ffe7213a5a9ba0969d7105aa629bdc08ebfb:78:255
0xe356cdd0f885000d176001a98b980f40acfff1ec:528:991 0xe36de005150fe3842e036f64a06b8320eef01dd5:711:941 0xe375d424039d2e81ba14b0c74cde96c2764d2d2d:497:978
0xe3761effc1c300dd2d96ece9e1a37ad0111cd870:692:1145 0xe37e3474dba860bcdc85073e9364b69bf5cde672:521:849 0xe38026015c8e735b71f9696f242fe4cd530f7bef:194:711
0xe38273d418b104e1089424e35ac35c9528dc2374:176:949 0xe3928fc1c316ee5d8a2a182156a6a30092d8e814:1:711 0xe3a68065f374d0bb66e6d2bf9a0ba33109546284:508:703
0xe3dd988b65cc632ff200036d9d88598c78d5f049:508:615 0xe42ce8b22a01acc03431da03cb55553556d7ad0e:394:872 0xe42feb4c61ae0897291e8fe25b0607e91c9bb155:264:399
0xe438ca9a9b89f4e4f9a36a97c2e87d724e888880:240:711 0xe4486c66ed0833778f908a15b287040585770a11:49:911 0xe44b14c6e1af40725b22d6bf1286236e39ea2b40:44:817
0xe45b03eaa467126a350744104d461856bc318a98:137:937 0xe48476645462b7f7ddc0e4d20ec5dd1ad56203de:263:711 0xe4940945e21344ec36d6f5a5b4861d30acd3ac64:130:352
0xe4a250dce8363bc63491c148dfcf200b58029efc:321:759 0xe4afdd3e3e4849d9c41efb891160689fc0dd97b7:264:450 0xe507b63448c80653ba05716f0384c277e1ed9242:171:675
0xe514447fc8436da59f993d9ac324778734ab4a0c:623:727 0xe55830c023113fce7af7d6368bb71d53e5fa4d5a:584:858 0xe56043671df55de5cdf8459710433c10324de0ae:711:1082
0xe5674341ccd6effdad5b7e144ed6135119d314eb:649:727 0xe56ab49290c995524a20bdff62dbebf7ece98885:130:923 0xe5756f7fa33a78e3631bf7387bb78ad9c3861c9d:711:1152
0xe57a2804a521c4330e20f7134fe5d1abe3c037cf:711:852 0xe57efe1a2faf5f0e380157ce7718d9586e31eec1:391:858 0xe58376900d7b2449382c2795852e4c62a5f36fc8:911:1091
0xe58472638b0f3d0731bc651c4d0ba53eb1c72954:140:711 0xe5940450cff160777ba3b3b466ac5c5812a00506:468:711 0xe5b30dbd3033e529215c52f15b7a2989d837fc72:180:264
0xe5c507287fa72cfeb8ae1f2b0fc87790e736b904:72:412 0xe5f668e247f094d1def146176569e06846f260ec:321:673 0xe621426605fa2260534484d580ae3581c0b5e3b8:560:877
0xe6214f459ab2624e9359085feb7ca64fc28cab41:77:727 0xe62fe137a38738a50c9f74ed534cc752880e2b86:159:605 0xe63a6ec88d612965cf9474bea7ebd69e3de29d61:612:711
0xe63b9735e0b183cb912377e08eac4562d9b70ff5:711:769 0xe649a25d92c0d4f364cd3273a06bf72d2e10b428:711:743 0xe650c10d1175d26e63224bf8ec3e9a7f943cb039:175:711
0xe651a0e500e39ecf71cf32ea55d9d05c718f675f:77:711 0xe6659c086651c3dbb3657d8aea432fc5ca1be033:143:935 0xe6846be7a71030e25f1df645ae9da2b11523ad96:692:722
0xe6995ff25a2f89789a41c4274b6b3bf8f853b3d7:478:711 0xe6a645f02a427aacd933c3ada4e466cbee1fc7a7:43:711 0xe6a7c539a370a856af03ddfc1ff089d1ae5e02a5:176:838
0xe6b8674ab81f4c1b2c195c7dbef3f8da0c0f0497:687:711 0xe6c04bf857513678825926499031ab31a198c3ff:711:980 0xe6c09a0c02e46bf7826593169e1b30de4e5b32a4:161:692
0xe6c8702bcf452d3103182140a4374b081c0f1dd7:830:839 0xe6dc8e3c661c232b718a2e3ede617052ad105980:139:707 0xe6f90dc82592a9ea815b77d12924e40d62e6d880:130:502
0xe7137ec16858dc82b51fc8d0f0509fa974230e63:669:893 0xe72c0d716f8fa651df7f0a7d35566af0f39267fa:646:711 0xe745613939adb2d3c1f3963a03969dbe2fdb5c53:95:1118
0xe7516d990cfe539ea56c58c42fa580452ca1ba9d:390:1037 0xe76735f33d60fc4baa3960dfaac89a5a5c4b0fb6:711:941 0xe77210b1e4c3a574d26e0f1dea8d4808bafcb052:176:666
0xe77b1ae65716678c003e730467179905c7f08d39:156:789 0xe78d5d4548311bc47a2c44d1919ab5841523b57d:693:952 0xe7acd0ef6cb25fcc3e4cf8270f7410f176646be0:963:1151
0xe7af294edf109b8b63b33bf631ddb02dec723264:185:711 0xe7cf54e2753408e1e9c867e03136249dff0b2d14:879:1032 0xe808d2982142ca3b40ed1935fc0a27044f069b02:159:662
0xe847ae021a9b4524f9904fdf9523c23f6218fcaf:602:1106 0xe848beb3d10076dcef906067425be962bf849cec:69:817 0xe84a572cbfcf74af1093f0ae624cf991bf792ac9:485:911
0xe84b336a7d0db1cb713bf7a5d484cc7974084e5c:481:508 0xe84dfff3c308a31dba2b88d82b5f7a196ac82792:246:711 0xe85b81e7dc01e06dac0f75fe657dea1e4efe6e0b:795:1052
0xe867fce041a3ca37162293ea30b48d6df192296c:711:1064 0xe8777177babd2681f2fc9ac0ac455fc08228a033:182:1032 0xe8803386c0efd9dba2619643c66320703f9e3d3f:159:338
0xe88c162a66812ef8bd6e637c360854884d032415:711:957 0xe88d1d586cafecd26c78a150f231fba23675d5c1:711:811 0xe8a74ddcd756390c59260cdf3014d29e0b70833e:658:711
0xe8b3eb8d580c153f9ed9c16f9f4085b20d5b8335:159:911 0xe8b491d661f6c0425e5dfbae7d3afbe0ffbc1838:171:897 0xe8d7c50afa923c20b9f84cdd333a8a691a8e82d6:711:1091
0xe8dae10963da6de64c3c4a4ef95c9cb000bc82e6:602:649 0xe9007b28b0cfd72ace31677eec326cf9937d4c5c:114:911 0xe9016a065494f08ff2150e7f5dbbbd6bd0b14a0d:264:710
0xe90173d8751584161fcc33200643ff9a69760018:264:451 0xe925d453ec2d8f01313c5ed9994cbb547c6c2b6b:369:711 0xe92abda2081e413764151021cb0fbf3389780916:420:897
0xe936e5e3ed4bf9d471bd85e680c473ed9df1fdba:104:818 0xe943985184e9269a7e9c5ae71f21239a053120f5:508:806 0xe94a633dba2eb6f709f622f39f83e62ecb5fd1cb:864:949
0xe95451b003b66dd5deb3bc18a73b90dd82fe2dde:125:1032 0xe957159cd51deb8523a17df9615e3aa2452d0f8f:468:994 0xe9589bd7ca3672ae28041c4cdd0b9c254f7e91b0:28:711
0xe9608b86a363373fd6ab7714262f54cb129cfc8a:594:901 0xe9635787cd6f7249fefb47c0f6f78edc669714c0:602:650 0xe970710c3b14fe8b62d0ae838431893eb5e216af:711:727
0xe97504ca3721cf2bef1c4abf7887aed45b2b178e:83:711 0xe987432d429a6e79aa98d19a7beac44ccddcdd4d:149:385 0xe98a380b4e35a7225d69efb7a3b68dd485b0d468:264:724
0xe9a2b6750049e7fa4c075b92214c946ed0958c18:264:747 0xe9b2827387f98301263af2858526d053b06a6e0c:100:711 0xe9b4055ebd196dddc915eeefa815ccd8318c1f06:127:264
0xe9c77f73fc02365df66c55e4441f7394ef642eb1:412:724 0xe9ddb194a0975de09c795d840a4ba3a2763ad480:935:1115 0xe9df66910317e157ddf4a3a57cc4d84a53fb1cac:264:684
0xe9fda15752ddaf614c824438560f7cf696f6e743:159:932 0xea0b33485eb24b1b098723353b9adeba7f71de93:354:394 0xea2a49576f0912b3cea3307476396883dd9b9b4c:390:916
0xea55593d1bd691054665e39cb6f5e835f0f57766:203:264 0xea5b92cf8dc4ba33bff4bb16643e516e238d6ccc:727:1140 0xea8e7b44a58a95b7b40d5f949a2c5361ef64e5a7:717:801
0xea97cdac47c17e68868858f15c1e1a5307dd168c:171:292 0xea9a0db94643a8faa3a20fdd7ac16982eb81468a:711:767 0xeab5c4878cce1f1be2e04c2b576fc79a166f9731:393:949
0xeabef506ae041eb1b7d6d06e027af3d28c9a76fd:508:1158 0xeac1094bc0e9efd1d09465040f286091d76cbca3:711:847 0xeacf07273846e77d36e66e557a48fcc764336f9a:40:746
0xeb03694dd032f0f2711a259c200593ae9b120fd9:455:952 0xeb048b51d38033e49ed8be638785029c16042370:63:1032 0xeb10de8858c0b77c46b7f59581d5ddae8025ae76:711:1128
0xeb318f52b54193f47d970206d6ed131b6ca3ab61:264:711 0xeb3a40dba1e8994df2a9a8aef93c6e23a8a00e76:711:824 0xeb4f2017c6ba61cc346d5cb254f953734657da3b:711:1070
0xeb6bea8af1466617854d260eb3b3ed25b1a90cac:645:711 0xeb70c18808a33d15f2d3279eac693fd20aa5edf7:321:333 0xeb8d73a9f89b9cf09314251119f88fbf81b7c2f2:711:1038
0xeb977fa492132d146667aa23dc653984511ec1da:543:1043 0xeb9bf74fbf601ce7d269c35d7c95fd4b4ab94bbf:711:922 0xebb11c68868362e77fccb261f1a85228b262b0cb:141:711
0xebb879b675232a2df089192fad3d9a5945bcb22f:84:711 0xebc086618d3d7a1d7a3208fd53ad18442d921045:159:714 0xebd2634765f26f6adffd5d14f5eef8b0b4a0f360:176:1131
0xebd9d47f05e28c32a63d590eab925d176b4dc5e8:176:774 0xebda8d31fd2ced8b38d869b9dc9ecc7a9886212d:123:711 0xebea84b9abda4e572629d68dc03a0863b83c11c5:455:1147
0xebf58a9bf5f18b6f8d0a2e0316f1ac11baed90a8:818:964 0xebfe706ccf3fee433d222fb1129aeecdf786efc1:166:1115 0xec03edb8845db907f821052ad231c5637962f4fc:286:321
0xec0fb1813c7d6c09be2b40f44b23f35c76e7562c:905:911 0xec25be5d48b628a34173aceb78ce1ae630531d55:254:711 0xec271d959add6f755d859c269dd61f0aa6196598:132:171
0xec2ea275178289ba3cacee957dffabae705efd3f:638:956 0xec39fae092a2174638c67182432009dfc216064f:787:858 0xec3a673d609f344de472394eba5ff0404fc1cc61:264:532
0xec432ef7d1b0c9ca687f1dfb493ad4f867faea00:349:711 0xec48e5c665569c009fd7ef92e2c180da50b17512:620:711 0xec561c45978872fe3a06dbf7577888efc845365a:176:1140
0xec6430ae650172deb0adda1a7f616cf622b5212b:264:1087 0xec782e70da34bf56d8ea8650b597251ca80d1b59:505:935 0xec930fdaf6175ebc8337622b4e9d55edc550f92c:412:963
0xeca74c2473c3505daae381f1ae19ca577c89f6fa:731:1027 0xecb478c043f6c3d34d57ad57f26083b9d29cd0ec:280:711 0xecc50c9616a8935c9c826a4725a94be3436dd7d8:565:711
0xecc5876aeff6c4f10a573be12ca35434f8321058:304:473 0xecd9cb698f8662578b31eb69a4c0ccb9ffc53ea1:171:1153 0xed15552508e5200f0a2a693b05ddd3edef59e624:711:1097
0xed1ea5a09ff05a0a5b2a2959994f4f37514c50d7:171:613 0xed1f603f1451067421aa39e01bd6efa78bf50df3:673:711 0xed23c18d831bce2bedd4fff0887064570398e660:39:711
0xed2459406cd1ea6ecb26a4436d09eab40059cdec:455:765 0xed44721b986b60e9f2f747b07360e8a37247c867:544:1118 0xed479c4ed0b322031e12667a08e4e64726fb2b40:459:711
0xed4bf33274b56c26b87660842b3bdc23c7fa7634:830:876 0xed4d834a2edf6b5b8c65d6b85b8c9ae9e88764ca:711:842 0xed627237c1d9720f1c7ce4e33498baeb7c395e69:692:925
0xed687d7d09e955f379164339e95a30c0f5bd9707:290:711 0xeda634aab8dd0323f4f14468ee781057c0f06625:649:711 0xedaf81f2f71af401b448be0bf2b76826ba556100:688:711
0xedb860cbeba953612c5a3c96639a195b67f2638d:115:682 0xedba3ef6d95cc50930a570fdc0a08a324f4a5f82:818:1083 0xeddd28ad75ae32dc2772894dfd582dbf741873b3:396:1032
0xedeb08b8b2001554f9244e4c3ce60025046620f6:159:734 0xee14428bcff73b280d5825c61cf0abbcea4407f8:149:231 0xee1c907dd857819c3d358abd620cb1d667a28d42:308:426
0xee319a521e3d15231fe35f2eaf8d9b5f97641677:560:791 0xee3729e6eafc93f0a17c551d556a546c3058b5ee:127:830 0xee3d38b3e7d98ab3c3e21194f80ea958ea0dad75:242:935
0xee483bbefa374519982ea5b951e9ba12017cf807:163:342 0xee5425f67d95323740ad522b84fee04379a3c238:159:843 0xee635382b6ec6e06aa806e339df906c790a75836:264:486
0xee75392f665f59dc73ab5a6ffcc34e64381d3408:711:889 0xee89847cd5948f055d28a0afb5f5ede3e27b082a:264:568 0xeea8e00dbdd40fa24f72fd59f99d89a9f4a3c083:455:1099
0xeec093f7114ba1eaa0db6910ca8a6952e85aa3a0:521:849 0xeec8873150828492d59fc300a2a24b33b2354db6:748:800 0xeede75ab6f8841de965878c220dcd7ed1b2e60b9:264:604
0xeeec53a7dfc050f145ef6ed49e5913b46c309398:381:711 0xef1dfc8731674dfe40ad43bdfab7be28d4d63cd9:264:802 0xef4194d5a3dbb4af631929d00e9f112721ebb2c0:130:1043
0xef5f433978dbfd2a3fa8e00f2471548c0ae695b1:345:711 0xef61ef142c2574e0859426ac213a0f21834958fa:78:298 0xef6807a154c9f114f16590e506d82985c83fe3d1:691:711
0xef79185e1fb5bab7d03446559b290d8813a40c9e:130:773 0xef8265e71ef0871d2d7c68cf685361446739bad9:711:1069 0xef9b4d967ff5d6811b47d797eebd023d980bd9b4:711:952
0xefbe20225b132d78ab1bfefe79303c7c381c59ca:475:669 0xefc61bdc0b6db55faf256b9c549a7cc75fd79851:197:508 0xefd19aa95669827f27368eee7ecd48df090e605b:595:711
0xefd8ee7d780620b6e405032e7ab08bd75e931b06:508:802 0xefe14ed5fc8fa9c3bd87cd3e0017235bcccf763e:711:792 0xf00befb2c5582f6d080387b969813627e5474c6a:711:1061
0xf01e5f5450734b91d9e7153e192b97de3c0a7a15:336:955 0xf0263074b573d79991dfe396a2e3ccf7a8622b7a:159:460 0xf0276237c4f55d1d9310350605cf9a19d03706bf:283:711
0xf02fc43451037749224496b9e0560d1755569088:159:1004 0xf03b61f951d0a80556b80871b92a02bf7334c219:897:994 0xf04d2bab4453cf22d6385b302797c74f27650fa5:508:685
0xf05915dc215ae328c928986f4fe8d624f87786a2:383:1032 0xf06331e23cc9ca345fe9c3255f8eaff31dc78e81:689:711 0xf068eea62d1c502f7bd3f47f6ab2829842071d87:159:943
0xf06bcb37753a26c0fdb8f92bc02505f55d63af06:390:1121 0xf06cf6d8242d234d618d7551a461b265496398cf:23:429 0xf06e7517cb4cbae5d5a619bca2ad65c9b9e45ee8:692:1118
0xf07f714996d33eaeb601dd0cfde3f57ecea2bfdb:82:682 0xf080fba221fbc2f4b73cbf264b52b513bb6f8794:464:711 0xf0911ae86d32b3f19c52c7239faf8d356c62d593:711:1073
0xf09561aa4c5821928d0446e493a663040c941100:421:711 0xf09d770c49c94408429997a9b82760d9aed7e903:264:502 0xf0b0fd45c00ddacdef8e5c48f69d6af7249cc22e:711:772
0xf0b4b839567fd37a35f8e5fc166131fc0b0c4c10:618:692 0xf0c2425db1e1792a7bb8af020f4eca37d783d468:7:224 0xf0c2e42f5a2d4789ec1532219f540763bb9c8e1d:508:1125
0xf0c55daf2c4cdb0ac257145deb9f75f874b7704d:106:508 0xf0ca9d5546a1f7de055bf028c15d42f651846287:21:711 0xf0cd4b23ae95cef629918512b85ac1c207f26c86:264:506
0xf0d2baac4a657a708ea02e2a9768c1ac35ca4b28:149:692 0xf0d803b408e2880edc169a2f675ff0ba78666cb3:205:711 0xf0ea3efe42c11c8819948ec2d3179f4084863d3f:393:711
0xf0eaec0102e0a66e928705445aa6a79883d1f135:93:977 0xf0ece5539a5ebc788c5ecba73a1b87a5d3ddad66:534:711 0xf10f57580591316e1cef72ccca267bb3ba081b8e:711:775
0xf119fbe2eb3eedf90459701990cfd439c0ee5447:445:789 0xf12194eb49a585cfada4802f1da8f4290b04d8f4:264:826 0xf12f61064f83e0dc422e160b4aaf009bd13e5905:711:753
0xf13d50902674b5f049d4ce1b1da3d078bf5ff369:264:998 0xf13e9cc4019ece575ab06d5527e1ebdac929627e:264:1018 0xf1400408be8bff8329efd80da06b1fd83d30406a:247:264
0xf14fd2c46bba440ed60d3dd1683f073c94727331:497:764 0xf14fee198158ec0dd987a56349141b123406a2ea:445:644 0xf15a65bda9595adbe698d2e2ab1c526993723823:706:817
0xf1687232357f85311112081ccca61e19aae0e27f:515:858 0xf177602356dc844ade0e4a222171ba9fbe4c9644:588:711 0xf1a94650dc5abdf57125cc8bdb6ac819dc02511f:669:768
0xf1b5357cac51d91e253e0fb9b46719bb74ad846e:731:792 0xf1b5e0e9ad17455c769b56450268e769d7f1092f:711:738 0xf1ba40bcac716b55d71e1cd8cd43a103bb4f2a18:159:781
0xf1ca140258279e30f5c05b1ffd10462a389dc69d:171:1073 0xf1e5da0d167e4f5e976b6ef0624ca5a08cd9d2cc:473:1127 0xf1f4ee610b2babb05c635f726ef8b0c568c8dc65:192:711
0xf229b678ee6138280b1db64f59827e08a7e0f997:585:893 0xf22c62e62a605b158152189d936fbbace67a4464:393:744 0xf24b963e9d55a517ea13ec1aa981e97e189b4f07:401:711
0xf2779bb6fd8a172d155c4e628175369409ad2f2f:569:692 0xf28e5df4d8a0b2cf50bc75fdeb62cc7c269b9e26:559:711 0xf297baadc9cdfd2adb46f7ed806c0aaccd8aedcc:711:1124
0xf29d13fdddf1644d4d6fac22c97d8cc02b6e42be:159:966 0xf2b848de308390039a1cd0b2fbbe69959e0de2e0:176:192 0xf2cb66fa4476c7883162abe00a5a9d775dc70102:393:692
0xf2de27063c66246c76edb2b5cf18bd5f374b1c4f:139:1053 0xf2ef3f63bf67e5a9450262184eb1d9a9ad14c7b1:66:711 0xf2f04274dcfd7e45eadd6d8b1bf185ee60da0d36:996:1127
0xf2fcee499cade74c219c80bc93dc15277832d783:711:1050 0xf30e8626767884800138f8b886f13feb7563db8a:92:264 0xf30ff8e9ed628a793aa57fa7f5f9ded87b17f21c:420:1138
0xf3159116e9361a029bdc4d7637fbf48d6401e190:176:1153 0xf31918e4d8323eb9479c777429bd8e5cefaef948:321:923 0xf3295bf9b2b0e32e40cdd8b232628e28f39893cb:257:723
0xf3326cb38cead48ab6992bd182432b41f71bb110:251:711 0xf352d88b94367c85dae824926463292a837ee66f:159:416 0xf354b8e2c90456259ae163761e84a24eccb5ee3f:3:264
0xf356ca9113fde55d70d7cf3624b1998b516a65b5:49:830 0xf36ba78f9044d1d5a80b6aef0799d5955ba41bf4:264:423 0xf36ebcd4e44cb92f869f801b275fe2dad5dc1a6a:191:663
0xf3878261762f8f3cac995958d0a8152d1eb82f9d:182:711 0xf39f8c66b9135633757d1f668eef084d61150380:364:412 0xf3a5482ce6cd5ea99fca8753c86b89cdb4760c07:327:817
0xf3a8541894e4d789e6257a63440094d698d82bad:18:711 0xf3e99d901b49755ce7415ad7a826c76f45923371:254:384 0xf3f12734eefb686fcf0423c20154a2d4a870c663:40:906
0xf40be1afd9b8bc59eee039e35ba1dc0f8646fb16:711:844 0xf40c9bd800699754b3647ab71a8c13453130a9f0:468:1032 0xf4215ae9b631cc49f17c948459b08406e93f8a4d:297:711
0xf42f490b6a65f48d12a57614b0a5335945a5722f:1027:1050 0xf44fbeae0012359151c7c1d02bfe4cae0a818a40:864:911 0xf452d715e5d00412493db758cecd0c888bc2c916:711:1123
0xf45707789d04639552b7cb192e51c92b17a9d9df:711:983 0xf462b29ae78c06c90dcafb3589f43c68a9491487:731:897 0xf46973ceb4dea682d2566d2963340c451adc0bc1:404:711
0xf47138293667707b357fa42c88e5aac737258820:93:508 0xf476e2eaa3ff9df1469735753857451af82d2376:176:277 0xf49c2336206fec0cb5a43b816db43ee040d39be6:176:897
0xf4a0309e1d986ea831601efc6aa53a404849817e:159:858 0xf4b05082945ca8edc04311270b2f0de491ca1ffc:475:650 0xf4b2b585323230aa49093448d6c9ad865cfd249f:455:925
0xf4bc0ba5c90b33b87c0b7546eb37fffa78c562b9:162:384 0xf4bf564d0c50e9014fd6c386081f9a5ac6f2cb4e:46:171 0xf4c1a09a134e6c63a6af4bb34d94c0bb160d9caa:409:848
0xf4c4c1346eff028f19ee9f15b9c9fbdc4ee5b360:33:700 0xf4e5369ecb7870ec1ef1903668cfe05e0eb13c82:706:711 0xf4f7e8e6d32ab905382807c2f42d33610c7e2a7a:692:974
0xf4fdfc82bf8991c04245742f713b7173eb94b625:472:1032 0xf5009c8cc3f7ac3d5de00dd7c123ae1512b40261:595:711 0xf52a12354712d02d9d732865803c96e5aaed3d4b:201:830
0xf5310927cf4447e87b70c4f58dfa385cb6c38b0b:371:711 0xf54661ecba07862dffbe5a946005282759588b1c:165:711 0xf5536ba2592396d84364123e281621b161d3634b:176:1138
0xf5655d344bd34c6ee2e6492cfff1484415a6cd89:723:962 0xf5704e6ca93eb6a39aa12ffca58ebe55eec37730:711:1045 0xf573be158683d8e58bfd28ef93589b6a50eab56d:263:321
0xf585f6552aad80e287169fe6c6b150c811c853c7:564:711 0xf5a1caf6ec7a27c1847831849d7f792163027c39:508:867 0xf5a44e6cb753ecc536509ab56d1ed9fe0896e09f:203:711
0xf5a89a6487d62df5308cdda89c566c5b5ef94c11:661:711 0xf5b9c14bf591c35db51052853ee5812ce266aec2:711:758 0xf5c760e9cbf8fee688f06a2385a59cd040a100b7:171:961
0xf5c92edcc1f8061cbf06247379866b90b7356246:130:214 0xf5c94c9d82b7971b3de22a3342a1b0ae7eb9cb15:711:1132 0xf5e12c7c7ccb4d3d43ced1a6ae7ccc9b1bd0b221:126:321
0xf5e42e18d57180bef6b7a62fb8279df03aefa66c:394:967 0xf5fc595cfdfd1c35c64a57670e3fffa37dcd5ae0:409:1033 0xf6243cdc06a0577def506e0f9954191ee47d10a8:115:731
0xf6407e2ec82d7531f31321314ad448d1d475315d:46:412 0xf6429e23e9975df3a6f45bcdc7f80293c325bf8c:1151:1153 0xf645bf895af6cebde1c04138445e90b8769d5e1f:159:585
0xf66724a8ee6818634e96a7fe1cd8cc36f415ce7e:119:830 0xf6804de2507de044d0b882e0fbc8d52ba48a2215:610:707 0xf685688e2ec58c85c3d7cd1000ecf3c1fe79bc7e:7:789
0xf6857e40f005e7878bd730488ff9c2252e8612c8:711:791 0xf68d3977c15803a628b1f19dcce9af9190b62254:377:911 0xf691d9cfff7dba2862aabc19c56090a5c13abb87:373:911
0xf699a873d666a47cf06d37b506545f4a8a43f10a:429:711 0xf6c3d62a6f66da2306f65c1f55024b12f3cfb3d9:52:692 0xf6d488d097bacb6c8ada6a113bc09905fb1fe487:46:429
0xf6da23f69c78725730bfa2f9df799ac7d20e7dac:875:1127 0xf6dfb00b8288c23dcca2ce7147c44b90cd9f176c:699:711 0xf6ee1499c9c5b090dbace211bde73eed6957d246:425:594
0xf724c188e277b816bce1e0349723b15010675176:264:912 0xf726c0e03ab93410c4703307e0ace68dfea0766d:115:456 0xf72cda85b88f2bcbb6fea7972046c6b6d2a29f8b:285:925
0xf74b647040b44d0f65bacf8422ba751d896f22d6:367:711 0xf757a926f98ce03b9236bb9e270202c8cf00e0e8:544:711 0xf7b37c07597da8b4cd206a5b0a2ce3914f14458a:394:461
0xf7c00e27ddd0271d33ed3cb056da7189b9b31e14:529:711 0xf7dd5cab228ed71c1783450b15466ba95d2fd70b:443:711 0xf7e2146e799ea548907116150a6e425a6192f26b:711:978
0xf7e60af3ff7245035b49a4ce38afcec97954742d:83:1138 0xf7ec4f7cea748e8c1875f145ff3ba43c74922aeb:420:1019 0xf83ecbdf0cfd5bba2e833637ff124a5b53415076:672:893
0xf84931ef931b025d0588e13d2123b980f1a481c7:508:668 0xf85242255723a7eb664ea1c4611d46f58c987d39:159:951 0xf85c3ab5db5e6a0bf4975a414e7e21e8195d40de:273:711
0xf86445e6ab03ec830f43cd585bedd5291fa06c5d:48:321 0xf87eab490c741389df943ab4640001907c3c9849:104:711 0xf892d93199b4de0ab1cdf35799ccf9d5a425581b:711:925
0xf8998bd006f1906d1e038f6e52573cec39e18891:473:750 0xf8a0537dab31cec94615169e3e17a4174d440281:412:516 0xf8a1a7d38265d8486261e69cf285f53a2ce4cb16:606:830
0xf8d0e5e5405eb8456422d22940f3c96e8f2965db:300:1075 0xf8d137ab54d392875ce72f74fbb1024d6bc490c0:711:1074 0xf8d858b56f78be9839511ee88d031ef3189de9a9:491:711
0xf8efa47f449ba7dd1bde5fd699c1cccfa5e30b13:524:650 0xf915db03290a5eefc7c0cfcb85f4f4e7a54790c4:600:731 0xf927b3f13a9783bb100ecaf48ebfeaf1d416da5e:171:677
0xf92eebfb94da9a08ac3e8cece582883888466c35:650:731 0xf93d18a59c7e0308955b0eff236b3431d20752d4:139:940 0xf94a15d88dd2c43ee4fee88ab7344e049d85508c:219:650
0xf9508df995d036969184b54b1164150891f9d25d:711:863 0xf96f0e9cfd15d18f05f1fa3d2d4087dccfacfff5:893:1050 0xf97ce0c57becf5180ed9402f88edd2cda2e37b09:394:584
0xf97d5329c8d967ef293a266d529996d45d57ec42:281:390 0xf9b0b64473c1f620624481804cbe8b0d428088c5:120:711 0xf9b10aee5f47d2d27fa66b249a1814bc3fac37ec:18:711
0xf9c6627b9bd9e2fe05a16872366fba5044b10be2:264:555 0xf9ce01868e264acd318ef211b20d6c4bb60fba4b:650:651 0xf9e7aef97eff72246bfdeaa77dbd2ba901c88c79:711:1142
0xf9eea8e37176225ceb28b21d7872ff0818e0bd09:653:744 0xf9f40ccba96e0b97176c887d62471351c1b92ea5:395:412 0xf9fa3e4538a462db623ee1831faa92922a0a4917:795:872
0xfa19412f69acc6fb12012b29cfae2bd2edfa7220:711:1046 0xfa1e79d57b46899a917320e8c93730343227a467:372:711 0xfa1fbae321ad0444925df84037cd9b6f980ecbe7:438:644
0xfa541aef71f0de617d8d64ef58932b33adf705fa:599:711 0xfa687b3ea2c9ab2d3d45b2a7dc1be7c3e4bc073c:692:727 0xfa7436fbb30828062898ba483fcd3b30f7fee9a8:711:780
0xfa8231b3c35b230ddb195419b1653c68809c7dca:139:455 0xfa86287ec00b439b793ca54eed145946e11e8a33:64:321 0xfaa22e7c1b8e3a03689ba15a0199040ba55b93e9:242:455
0xfab3d552aeb1230f4f0bdc7cf29e08c9f76c8175:794:911 0xfac311ad06530d21d75a9b9cb112fc1f8e26e1f3:508:1060 0xfac8886c2f8b51a071600312c6471ab81a94d64e:149:384
0xfadb371f25bca264902ccbee664a854138e7e091:539:727 0xfadc475639131c1eac3655c37eda430851d53716:711:990 0xfb0479393fb39913132921e1c794d89cb85bdfd3:843:1084
0xfb07699dbd63846c669d09eae070d6c73bbb6193:171:704 0xfb0b10fef0764b9bfcc00f0903fd80c10e98b3fe:115:727 0xfb1021498ec1e634f80cc9299e069bd3c9d7bdc1:711:924
0xfb1081acef87c5eb20d9d6c9e9166b00ced03506:115:911 0xfb1d2358d4cec327f5b4d36696afe2d2ead49b8b:489:637 0xfb28dfa3dc4b07536ee9b83d41550edfa0487ad7:123:858
0xfb607cec0746db4236e4b5346eb5a8f36f713314:171:801 0xfb62660bee0a3c0fd1951e46f134517d8aee3cbf:188:711 0xfb6ce0075105128fffebe312f6640b0c1a0bd8cf:535:711
0xfb6e758f126ce8200bd0dc4c2772ad832c52fe58:176:420 0xfb6f1e2cc14be42094fa7121e47c9383484d4204:154:947 0xfb8f3770df6299ad263daa60af1373fcda022ea7:711:1019
0xfbb7aa3a04cd06040c24e5d97c748facb3b38b7f:547:711 0xfbea1ded09d50fc3c5b2c692a92827bb5422c5e7:817:990 0xfbec4726b8bfe4f6742e16b064bb38d24e5f7b33:109:711
0xfbee91c061da0df0f0c9d9c804636187c64ede95:650:1050 0xfbf9040ac8f0b7ea8f7c89786f3eeff0865ca2b3:717:1052 0xfc1c3795b85d5d2edf4514efef59eb97f4f78183:256:711
0xfc269ce2dbbf54dd67d9f1ef95e17b1340345457:278:711 0xfc295a757bc7622d05816bce57065bbb553deaa3:98:974 0xfc50ab8f96339d504de25cb8a6f6708b1230e60b:672:1145
0xfc523a304842f350058f5981ddbf204bdd2597c8:567:711 0xfc58e1d78c39e9b01145ef9f6956018ab48b52f0:159:948 0xfc64273ee7de097b49d1370adb95028df1d189ea:47:955
0xfc685d4e21f675f11ec4da69041b66e9f61db7a1:567:711 0xfc7fa7d5d044f4a01f6d59b92d8fea96c59249b7:412:789 0xfc809f9ff458b04393dcbfa213aba27dcdc95c6f:228:1027
0xfca0fcb798367de506c7801774c18c2932b8fae1:817:1027 0xfca8927496b63e04b4c4b647e08e7de3a97084fc:109:390 0xfcae58dba97dff6daa4c65f44798a65b3951a92f:554:711
0xfcb3ccd1a8ebf87fe1eb53b0aacbbf50be1b8bc0:102:171 0xfcceddf0b372f5ca5a05e85ff1727ecf65b6a361:789:971 0xfcdffef627bf99c030637b345c12fea03ebdc3b3:221:789
0xfce51b091b80d1424e54584434928509e09f1a37:225:711 0xfcf50d8056b7f9efbc64d41a501af6a16dd81851:498:711 0xfd010e6d998e3f3add4e526d77b6df0789927ebe:285:873
0xfd1f1f9af1c35cd3bf04077306b06b35aa9e0300:503:711 0xfd23995e0f63a8f06c190658f737545190ae1d5a:159:1076 0xfd3d779788e43d2733ce1cf35b74f3ac5287f590:26:711
0xfd41255af3b7f336b7dbeae71a3682888312d78f:817:900 0xfd4d4847b42cd3854ee18cf7210a55a8f79b80f9:264:910 0xfd5402ca49b4ac2a9f4d1a7892d1deee22c54389:331:711
0xfd60f815d52d164927d6b1126744897215b2a19b:171:1069 0xfd712573941dd3828e6779b1e5d1043b62558fac:609:711 0xfd832df27bcc58d6060131e580b2dd1358066a57:328:711
0xfd85cfac59a62c3c6dbd40b50fdd1397b15d7e27:171:588 0xfda1d8a2d86b2a8f6c1e589170ce7530391650b0:479:1032 0xfdb84570f3fdaeb3b178435554eba4f21a3e5112:159:188
0xfdef79e8bd70fd01521f36429f4f910e5cc584aa:12:711 0xfdfdc924b44ff2a6c69c7496865dc878a007abec:608:711 0xfe1a70144a86d8880dc2f316e1b1bcd39923f338:264:1054
0xfe39ed9bc24cad63acacf475e987269a12290ee0:96:1032 0xfe4409ecbe5138351f010302f76a71e8ec0ce460:711:1106 0xfe45d2b748ca95113e912be1d476b8372ab18d1f:135:711
0xfe588d87e3d003c11091a431409cf3a79372616f:161:692 0xfe613e3cf7c92d9c5eb423c6ec2bae98a7c4dc11:193:711 0xfe61a8579cbbc675af3fe7d50e4f53cb315be545:215:264
0xfe6cf76256fc095bce843095f27f530f2d38e797:700:858 0xfe76a07537884c5de46683503257e6af5798cf7e:235:711 0xfe7ecc24bd46785816f63720256bdec1ebc454cc:171:711
0xfe8dfe84660150a6a32f6ae7a018e8c1a834d9a8:159:269 0xfe9153629e72c4062af58d526963bdb0831b3efe:696:711 0xfeb644c153e380067529014aa3882c035ff6713e:650:948
0xfed588df992889a624093455edeafb0be49bb175:245:711 0xfedbf0a622ebc4337d51c3068791b355b877f94a:711:1119 0xfefb4c907b322f830d214065ca1465350385e2d0:818:1091
0xfefc1d2f396321f74fc26661f0066def7fc56734:171:572 0xff1b7f45510f525bc21106bb3ed339c280f6cc29:304:893 0xff2c499836c8c241a5d4c53957daae88e15fed6e:692:774
0xff42f6b8e26636c7d7172465fd02b94c9a2b9a7f:468:727 0xff5139c623253f564c66fea0c13db7d449f69d92:127:711 0xff5ac4fd1445d912e8a25ba3b592dc675ba7711b:374:984
0xff61e7909d339e1f4d1ba6d560faf5196e23de72:72:935 0xff7945d09490e88c07ce7767d5df10540efde204:57:1059 0xff7abe2ae4a1239215d04eb1e900bf9046e2da54:711:800
0xff9819ea3d1529e7f7548692dc58848fb9c4fc62:424:805 0xffb9e8f2919876614dd9a4928cc8d9b9ac266ce7:33:650 0xffba7e22b614593058b332f99ccf68639a26033f:210:935
0xffcf299cce181f66b9667cb82cea0bf89e64ff67:711:831 0xffe1347292ead10a6c229299b35075395fe3ab90:29:711 0xffeee1b28905983f6d51f4f2be4f4370ea3f7cd8:188:717
0xfff65850fbbb558b822f6d913d3efa4e39277fb1:170:711 0xfff6dabeb54f655876658c032e1872c060929637:379:1032 0xfff92614f6370477a010a5a823397106ad81d4a8:711:740
0xfffdee3219e59d2edc806e7e4f015445271037bf:911:986
""".split()
POOLS = {p: (_TOKS[int(a)], _TOKS[int(b)]) for p, a, b in (x.split(":") for x in _POOLS)}

# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。テストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
