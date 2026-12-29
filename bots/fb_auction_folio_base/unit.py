"""fb_auction_folio_base：Base の Reserve の指数トークン（Folio）の入れ替えの競売を、元手なしの 1 取引で落札する。paper。

作り手：稼ぎ手（earner-pc、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-base-reserve-folio-auction.md。落札 47 件の受領書を公開 RPC で読んだ）：
  0x99b3724fdb3d1af2490bd72d389126a9b629bb27（契約 0xfeff3ab1e820e19a48611ed000b52d3b40ab507b、関数 0xb1ba557c）
    0xb25b7f4fee287b5e977496006e7f45db5b100b9c4f27943a4296d493c2126d6a：ABX の競売 146 で TIBBIR 28,195 を受け取り、WETH に売り、
    ALTT 333,427 を Uniswap v4（手数料 0.9%・フック無し）ほかで買って払う。手取り 0.0496 WETH と 4,735 ALTT、ガス 約 0.024 ドル。
  0x35943e19457bf9a4b4d3b6ef9e3d69888de67372（契約 0x042c3595c97de48ddeeb76714c71fb1b4873096f）：WETH だけを残す形（この単位と同じ残し方）。
  0x09beccb2de6517aa10c196e054c8c109a543108f（契約 0xcc4cb3de6f0093695587f8b04ff0287b3248eabc）：LCAP の競売 14。
仕組み：競売は 30 分（LCAP は 15 分）。値段は毎ブロック下がり、開いてから 半分を過ぎたあたりで黒字になる。黒字の線を越えてから 3〜20 秒で取られる。
  bid(…, withCallback=true) は売り物を先に渡してから bidCallback を呼ぶので、元手は要らない。
やること（1 回）：
  0. 競売が開いた印（番地を決めずに読む）から、名簿に無い Folio も拾う。中身の契約が TRUSTED_IMPL（証拠の 2 つと同じ版）でないものは触らない
     （だれでも同じ印を出せるので、にせの Folio にガス代を捨てさせられないため）。
  1. Folio ごとに最後の競売（nextAuctionId() − 1）の時刻を読む。開いていなければ終わる（1 回の eth_call）。
  2. 開いていれば、売れる組を getBid で読み、本番と同じ取引（FolioBidder.take、live/Contract.sol）を state override でまとめて試す。
     売り場は WETH と組の Uniswap v3・Pancake v3・Slipstream・フックの無い v4 から、その場で探す。量は全部・半分・1/4・1/8・1/16。
  3. ガス後の純益が MIN_NET_USD 以上なら positive に数え（同じ競売の同じ組は 1 回）、本番の依頼（intents）を出す。
     黒字の前後は、1 回の中で LOOP_SEC 秒まで読み続ける。
  4. 競売が終わったら落札の記録（AuctionBid）を読み、計算と送信の時間を足しても、こちらが先に届いていたか（won_race / lost_race / unknown）を、組ごとに 1 回残す。
弱い所：開くのは少ない（ABX は 90 日で 6 回、LCAP は 5 回）。利益は WETH そのもので数える。割り込みはしない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_auction_folio_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

FOLIOS = {"ABX": "0xebcda5b80f62dd4dd2a96357b42bb6facbf30267", "LCAP": "0x4da9a0f397db1397902070f93a4d6ddbc0e0e6e8"}
TRUSTED_IMPL = ("0xfd2e67d50ef57721f6777a1a6e648fd734f5bf73", "0x6368e66a38bab5a03c4f1be64b9d890305959a10")     # ABX（6.0.0）・LCAP（5.0.0）の中身
IMPL_SLOT = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
T_OPEN = "0x24c9d9f1ca3e1d57b1fe4445280ced7eb621e75b079f2b23ec634a1072c92e24"      # 競売が開いた印（始まりの 約 30 秒前に出る）
WNATIVE = "0x4200000000000000000000000000000000000006"
V4_MANAGER = "0x498581ff718922c3f8e6a244956af099b2652b2b"
V4_VIEW = "0xa3c0c9b65bad0b08107aa264b0f3db444b867a71"     # StateView（getLiquidity を読むだけ）
USD_POOL = "0xb4cb800910b228ed3d0834cf79d697127bbb00e5"    # WETH/USDC（token0 = WETH）。ドル換算だけ
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
# 売り場を探す工場：(番地, getPool の 3 番目の型, 値の候補)
FACTORIES = (("0x33128a8fc17869897dce68ed026d694621f6fdfd", "uint24", (100, 500, 3000, 10000)),            # Uniswap v3
             ("0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865", "uint24", (100, 500, 2500, 10000)),            # Pancake v3
             ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", "int24", (1, 10, 50, 100, 200, 2000)),         # Slipstream（3 つ）
             ("0x9cb220581b91b0c83223012fe69688b92ad07a76", "int24", (1, 10, 50, 100, 200, 2000)),
             ("0xf8f2eb4940cfe7d13603dddd87f123820fc061ef", "int24", (1, 10, 50, 100, 200, 2000)))
V4_TIERS = ((100, 1), (500, 10), (3000, 60), (9000, 90), (10000, 200))      # (手数料, 刻み)。9000・90 は ALTT の証拠の売り場

DRY_ADDR = "0x00000000000000000000000000000000000fb1f0"    # 試算の時だけの仮の置き場所
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
E18 = 10 ** 18
MIN_NET_USD, MIN_NET_SHARE = 0.02, 0.001                  # 依頼を出す純益の下限：0.02 ドルと、売り物の値打ちの 0.1% の大きい方。
# 早すぎると値段が下がりきる前の薄い分しか取れず、送った後 1 分は次を送れない。勝者の 3 秒前の試算は、大口 5 件で値打ちの 0.08〜0.25% だった（notes/fb のこの単位のノート）
MIN_POOL_WETH = E18 // 50                                  # これより WETH の少ない v3 のプールは見ない
POOLS_PER_TOKEN, FRACTIONS = 3, (1, 2, 4, 8, 16)
PLAN_CHUNK, PLAN_GAS, SIM_GAS = 12, 25_000_000, 6_000_000      # 1 回の eth_call に 12 通りずつ（売り場を分けると 1 通り 約 150 万ガス）。往復を減らすため
SIZE = {"n": PLAN_CHUNK}                                    # いま 1 回に詰めている数（開いている競売が無くなれば元に戻す）
LOOP_SEC, LOOP_GAP = 20, 0.5
# 12-29 オーナー指摘「競争勝率が過大評価」：前は、黒字を見た回の「始めのブロック」が落札より前なら勝ちにしていた（計算と送信の時間が 0 秒の扱い）。
# いまは、依頼ができた時刻に、気づく・送る前の確かめ・署名・ブロックに入るまでの時間を足してから比べる。1.5 秒は、過去の実送信 3 件の 1.2〜1.7 秒から（notes/2026-12-26-moonwell-speed-04.md）
BLOCK_SEC, LAND_SEC = 0.2, 1.5
POOL_TTL = 6 * 3600
LOG_CHUNK, MAX_LOG_CHUNKS = 2000, 8
OPEN_EVERY, OPEN_CHUNK, OPEN_CHUNKS, OPEN_BACK, MAX_FOUND = 20, 1000, 3, 9000, 20      # 開いた印：20 秒ごと、1 回 1,000 ブロック × 3 まで。始めは 30 分前から
HUGE = 2 ** 255

SESSION = requests.Session()
SCREEN_OVER, SCREEN_KEEP = 4, 4                            # 組が 4 つを超えたら、粗い試算で上の 4 つに絞ってから細かく試す


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


LEG = "(uint8,address,uint24,int24,uint16)"
TAKE_TYPES = ["address", "uint256", "address[2]", "uint256[3]", LEG + "[]", LEG + "[]"]
S_TAKE = sel("take(" + ",".join(TAKE_TYPES) + ")")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_NEXT, S_AUCTION, S_ASSETS = sel("nextAuctionId()"), sel("auctions(uint256)"), sel("totalAssets()")
S_BID = sel("getBid(uint256,address,address,uint256)")
S_TIME, S_BAL, S_SLOT0, S_LIQ = sel("getCurrentBlockTimestamp()"), sel("balanceOf(address)"), sel("slot0()"), sel("getLiquidity(bytes32)")
T_BID = "0x" + kec(b"AuctionBid(uint256,address,address,uint256,uint256)").hex()
NOT_ENOUGH = sel("NotEnough(int256,uint256)")
REVERTS = {"0x" + sel(s).hex(): (k, s.split("(")[0]) for s, k in (
    ("NotEnough(int256,uint256)", "sim_negative"), ("Leftover(address,uint256)", "sim_revert_swap"), ("BuyShort(uint256,uint256)", "sim_revert_swap"),
    ("TokenCallFailed()", "sim_revert_swap"), ("BadLegs()", "sim_revert_route"), ("BadCallback()", "sim_revert_route"))}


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


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def why(e):
    """試算の失敗 → (理由コード, 名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERTS:
        return REVERTS[d[:10]]
    if d or "revert" in str(e).lower():
        return "sim_revert_protocol", d[:10] or "revert_no_data"
    return "rpc_denied", (type(e).__name__ + ":" + str(e))[:80]


# ---------- 読む ----------

def aggregate(calls, override=None, gas=None, block="latest"):
    """まとめて呼ぶ。→ [(成功, bytes)]"""
    tx = {"to": MULTICALL3, "data": "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])).hex()}
    if gas:
        tx["gas"] = hex(gas)
    raw = rpc("eth_call", [tx, block] + ([override] if override else []))
    return [(ok, bytes(r)) for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def discover(state, res, head):
    """競売が開いた印から、名簿に無い Folio を足す。"""
    if time.time() - state.get("open_t", 0) < OPEN_EVERY:
        return
    state["open_t"] = time.time()
    frm = max(state.get("open_next", 0), head - OPEN_BACK)
    known = {a.lower() for a in FOLIOS.values()}
    for _ in range(OPEN_CHUNKS):
        if frm > head:
            break
        to = min(frm + OPEN_CHUNK - 1, head)
        try:
            logs = rpc("eth_getLogs", [{"topics": [T_OPEN], "fromBlock": hex(frm), "toBlock": hex(to)}], 30) or []
            for a in dict.fromkeys(lg["address"].lower() for lg in logs):
                if a in known or a in state.get("found", {}):
                    continue
                impl = "0x" + rpc("eth_getStorageAt", [a, IMPL_SLOT, "latest"])[-40:].lower()
                if impl in TRUSTED_IMPL:
                    state["found"] = dict(list(state.get("found", {}).items())[-(MAX_FOUND - 1):] + [(a, head)])
                else:
                    state["untrusted"] = dict(list(state.get("untrusted", {}).items())[-9:] + [(a, impl)])
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_denied", "open:" + str(e)[:120])
            break
        frm = to + 1
    state["open_next"] = frm
    res.update({"found": state.get("found", {}), "untrusted": state.get("untrusted", {})})


def folios(state):
    return {**FOLIOS, **{a[:10]: a for a in state.get("found", {})}}


def read_auctions(fs, block="latest"):
    """→ (ブロックの時刻, {名前: (番号, 開始, 終わり)})。競売が 1 回も無い・読めない Folio は入れない。"""
    names = list(fs)
    r = aggregate([(MULTICALL3, S_TIME), (USD_POOL, S_SLOT0)] + [(fs[n], S_NEXT) for n in names], block=block)
    now, usd = word(r[0][1]), (word(r[1][1]) / 2 ** 96) ** 2 * 1e12
    ids = {n: word(b) - 1 for n, (ok, b) in zip(names, r[2:]) if ok and len(b) == 32 and word(b) > 0}
    q = aggregate([(fs[n], S_AUCTION + encode(["uint256"], [i])) for n, i in ids.items()], block=block) if ids else []
    return now, usd, {n: (i, word(b, 1), word(b, 2)) for (n, i), (ok, b) in zip(ids.items(), q) if ok and len(b) >= 96}


def bids(folio, auction, tokens, block="latest"):
    """いま売れる組。→ [(売り物, 代金のトークン, 売る量, 払う量)]"""
    pairs = [(a, b) for a in tokens for b in tokens if a != b]
    r = aggregate([(folio, S_BID + encode(["uint256", "address", "address", "uint256"], [auction, a, b, HUGE])) for a, b in pairs], block=block)
    return [(a, b, word(x, 0), word(x, 1)) for (a, b), (ok, x) in zip(pairs, r) if ok and len(x) >= 96 and word(x, 0) > 0 and word(x, 1) > 0]


def v4_key(token, fee, spacing, native):
    c = "0x" + "0" * 40 if native else WNATIVE
    a, b = sorted((c, token.lower()))
    return kec(encode(["address", "address", "uint24", "int24", "address"], [a, b, fee, spacing, "0x" + "0" * 40]))


def find_legs(token, block="latest"):
    """そのトークンと WETH の売り場。→ [(種類, プール, 手数料, 刻み)]。v3 は WETH の多い順、v4 は流動性のいちばん大きいもの。"""
    qs = [(f, sel(f"getPool(address,address,{ty})") + encode(["address", "address", ty], [token, WNATIVE, v])) for f, ty, vs in FACTORIES for v in vs]
    pools = list(dict.fromkeys("0x" + b[12:32].hex() for ok, b in aggregate(qs, block=block) if ok and len(b) == 32 and word(b)))
    v4 = [(n, fee, sp) for n in (True, False) for fee, sp in V4_TIERS]
    r = aggregate([(WNATIVE, S_BAL + encode(["address"], [p])) for p in pools] + [(V4_VIEW, S_LIQ + v4_key(token, fee, sp, n)) for n, fee, sp in v4], block=block)
    deep = sorted(((word(b), p) for p, (ok, b) in zip(pools, r) if ok and word(b) >= MIN_POOL_WETH), reverse=True)[:POOLS_PER_TOKEN]
    liq = max(((word(b), k) for k, (ok, b) in zip(v4, r[len(pools):]) if ok and len(b) == 32 and word(b)), default=None)
    out = [(0, p, 0, 0) for _, p in deep]
    if liq:
        n, fee, sp = liq[1]
        out.append((1 if n else 2, "0x" + "0" * 40, fee, sp))
    return out


# ---------- 試算 ----------

def slot_word(a):
    return "0x" + a[2:].lower().rjust(64, "0")


def dry_override(owner, rich):
    """未デプロイの契約を仮の場所に置く。rich のときは仮の WETH も持たせ、赤字の大きさまで読めるようにする（本番の確認では使わない）。"""
    o = {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + i.to_bytes(32, "big").hex(): slot_word(a) for i, a in enumerate((owner, WNATIVE, V4_MANAGER))}}}
    if rich:                    # Base の WETH9 の balanceOf は 3 番目の枠
        o[WNATIVE] = {"stateDiff": {"0x" + kec(encode(["address", "uint256"], [DRY_ADDR, 3])).hex(): "0x" + (10 ** 21).to_bytes(32, "big").hex()}}
    return o


def take_data(folio, auction, sell, buy, amount, max_buy, sells, buys, min_profit):
    """本番で送るのと同じ calldata。"""
    return S_TAKE + encode(TAKE_TYPES, [folio, auction, [sell, buy], [amount, max_buy, min_profit], sells, buys])


def split(legs, bps=10000):
    """売り場の並び → 契約に渡す形。最後の売り場は残り全部、その前の売り場は 1 つずつ bps。"""
    return [(*g, 10000 if i == len(legs) - 1 else bps) for i, g in enumerate(legs)]


def try_plans(plans, block="latest"):
    """[(calldata の材料)] をまとめて試す。→ [WETH の増分（マイナスもある）か None]。最低利益を届かない大きさにして、必ず取り消させて額だけ読む。"""
    ov, out = dry_override(MULTICALL3, True), []
    while len(out) < len(plans):
        part = plans[len(out):len(out) + SIZE["n"]]
        try:
            got = aggregate([(DRY_ADDR, take_data(*p, HUGE)) for p in part], ov, PLAN_GAS, block)
        except RpcError as e:
            if "gas" not in str(e).lower() and why(e)[0] != "sim_revert_protocol":
                raise
            # 12-29：ガスが足りない（まとめて呼ぶ側は、中の失敗では取り消さない）。通る数まで半分ずつ減らす。12 通りのままだと、BGCI の競売で全部止まり 1 件も見えなかった
            if len(part) > 1:
                SIZE["n"] = len(part) // 2
                continue
            got = [(True, b"")]
        out += [int.from_bytes(b[4:36], "big", signed=True) if not ok and b[:4] == NOT_ENOUGH and len(b) >= 68 else None for ok, b in got]
    return out


def best_plans(folio, auction, todo, legs, block="latest"):
    """組ごとに、WETH がいちばん増える売り場と量。→ [(増分, 材料) か None]。
    3 回に分けて、全部の組をまとめて試す：① 売り場 1 つずつの組み合わせ（量は 1/4）→ ② いちばん良い売り場で量を変える → ③ その量で、売り場を分ける。"""
    def cut(bid, n):
        return bid[2] // n, bid[3] // n + 1

    def ask(rows):                                        # [(組の番号, 印, 材料)] → {組の番号: [(増分, 印, 材料)] 良い順}
        out = {}
        for (i, mark, plan), g in zip(rows, try_plans([x[2] for x in rows], block)):
            if g is not None:
                out.setdefault(i, []).append((g, mark, plan))
        return {i: sorted(v, key=lambda t: -t[0]) for i, v in out.items()}

    def options(t):
        return [[]] if t == WNATIVE else [[g] for g in legs.get(t, [])]
    one = ask([(i, None, (folio, auction, b[0], b[1], *cut(b, 4), split(x), split(y))) for i, b in enumerate(todo) if b[2] >= 4 for x in options(b[0]) for y in options(b[1])])
    two = ask([(i, n, (folio, auction, todo[i][0], todo[i][1], *cut(todo[i], n), *got[0][2][6:])) for i, got in one.items() for n in FRACTIONS if todo[i][2] >= n])
    rows = []
    for i, got in two.items():
        n, (x, y) = got[0][1], got[0][2][6:]
        rx = list(dict.fromkeys(tuple(g[:4] for g in t[2][6]) for t in one[i] if t[2][7] == y))      # 良い順の売り場
        ry = list(dict.fromkeys(tuple(g[:4] for g in t[2][7]) for t in one[i] if t[2][6] == x))
        combos = [(a, y) for a in spreads(rx)] + [(x, a) for a in spreads(ry)]
        if len(rx) > 1 and len(ry) > 1:
            combos.append((spreads(rx)[-1], spreads(ry)[1]))
        rows += [(i, m, (folio, auction, todo[i][0], todo[i][1], *cut(todo[i], m), *c)) for m in dict.fromkeys((n, max(1, n // 2))) for c in combos]
    three = ask(rows)
    best = [max(two.get(i, []) + three.get(i, []), key=lambda t: t[0], default=None) for i in range(len(todo))]
    return [t and (t[0], t[2]) for t in best]


def best_plan(folio, auction, bid, legs, block="latest"):
    return best_plans(folio, auction, [bid], legs, block)[0]


def screen(folio, auction, todo, legs, block="latest"):
    """組が多いとき：1 組につき粗い 1〜4 通り（いちばん深い v3 と、最後の売り場。量は 1/4）だけ試し、良い順に SCREEN_KEEP 組を残す。→ (残す組, {外した組: 増分})"""
    if len(todo) <= SCREEN_OVER:
        return todo, {}
    ends = lambda t: [[]] if t == WNATIVE else [[g] for g in dict.fromkeys((legs[t][0], legs[t][-1]))] if legs.get(t) else []  # noqa: E731
    plans, at = [], []
    for i, (sell, buy, amount, pay) in enumerate(todo):
        for s in ends(sell):
            for b in ends(buy):
                plans.append((folio, auction, sell, buy, amount // 4, pay // 4 + 1, split(s), split(b)))
                at.append(i)
    best = {}
    for i, g in zip(at, try_plans(plans, block)):
        if g is not None:
            best[i] = max(g, best.get(i, g))
    keep = sorted(best, key=best.get, reverse=True)[:SCREEN_KEEP]
    return [todo[i] for i in keep], {todo[i][:2]: g for i, g in best.items() if i not in keep}


def spreads(rank):
    """良い順の売り場 → 2 つに 8:2・5:5、3 つあれば等分も。"""
    g = [x[0] for x in rank if x]
    return ([split(g[:2], 8000), split(g[:2], 5000)] if len(g) > 1 else []) + ([split(g[:3], 3333)] if len(g) > 2 else [])


def value_usd(bid, legs, usd):
    """売り物の値打ち（いちばん深い v3 のプールの値段）。読めなければ 0。"""
    if bid[0] == WNATIVE:
        return bid[2] / E18 * usd
    if bid[1] == WNATIVE:
        return bid[3] / E18 * usd
    pool = next((g[1] for g in legs.get(bid[0], []) if g[0] == 0), None)
    if not pool:
        return 0.0
    q = (int(rpc("eth_call", [{"to": pool, "data": "0x" + S_SLOT0.hex()}, "latest"])[2:66], 16) / 2 ** 96) ** 2      # token1 / token0
    return bid[2] * (q if bid[0] < WNATIVE else 1 / q if q else 0) / E18 * usd


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost * 3 // 2)))


def confirm(plan, usd):
    """仮の WETH なしで、本番と同じ取引を試す。→ (増分, ガス, 純益ドル, 本番の calldata)"""
    ov = dry_override(DRY_OWNER, False)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(*plan, 1).hex()}
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", ov]), 16)
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", ov]), 16)
    except Exception:  # noqa: BLE001
        gas = 1_500_000
    cost = gas * int(rpc("eth_gasPrice", []), 16)
    return profit, gas, (profit - cost) / E18 * usd, "0x" + take_data(*plan, min_profit_for(profit, cost)).hex()


# ---------- 1 回 ----------

def legs_for(state, tokens):
    """売り場の一覧（6 時間ごとに探し直す）。"""
    c = state.setdefault("legs", {})
    for t in tokens:
        if t != WNATIVE and time.time() - (c.get(t) or {}).get("t", 0) > POOL_TTL:
            c[t] = {"t": time.time(), "legs": [list(g) for g in find_legs(t)]}
    return {t: [tuple(g) for g in c[t]["legs"]] for t in tokens if t in c}


def look(state, res, name, folio, auction, usd, head, since=None):
    """開いている競売を 1 回見る。head は、この回の始め（時刻 since）に読んだブロック。"""
    t0 = time.time()
    since = t0 if since is None else since
    raw = rpc("eth_call", [{"to": folio, "data": "0x" + S_ASSETS.hex()}, "latest"])
    tokens = [t.lower() for t in decode(["address[]", "uint256[]"], bytes.fromhex(raw[2:]))[0]]
    legs, gaps = legs_for(state, tokens), {}
    todo, rest = screen(folio, auction, bids(folio, auction, tokens), legs)
    gaps.update({f"{name}/{auction}/{a[:8]}/{b[:8]}": round(g / E18 * usd, 4) for (a, b), g in rest.items()})
    for bid, best in zip(todo, best_plans(folio, auction, todo, legs)):
        tag = f"{name}/{auction}/{bid[0][:8]}/{bid[1][:8]}"
        if best is None:
            fail(res, "sim_revert_swap", tag + " 売り場が無いか、どれも通らない")
            continue
        gaps[tag] = round(best[0] / E18 * usd, 4)
        if best[0] <= 0:
            continue
        res["opportunities"] += 1
        try:
            profit, gas, net, data = confirm(best[1], usd)
            floor = max(MIN_NET_USD, MIN_NET_SHARE * value_usd(bid, legs, usd))
        except Exception as e:  # noqa: BLE001
            fail(res, *why(e))
            continue
        if net < floor:
            fail(res, "sim_negative" if net <= 0 else "dust_skipped")
            continue
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{tag} 純益 {net:.4f} ドル", "data": data, "net": net})
        seen = state.setdefault("seen", {})
        if tag not in seen:                 # 同じ競売の同じ組は 1 回だけ数える
            took = time.time() - since          # この回を始めてから、依頼ができるまで（秒）
            seen[tag] = {"block": head, "ready": head + int(-(-took // BLOCK_SEC)), "took_sec": round(took, 2), "net_usd": round(net, 4), "gas": gas, "t": int(time.time())}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        seen[tag]["best_usd"] = round(max(net, seen[tag].get("best_usd", 0)), 4)
    res.setdefault("gaps_usd", {}).update(gaps)
    state["look_sec"] = (state.get("look_sec") or [])[-39:] + [round(time.time() - t0, 2)]      # 競売の間の 1 回の長さ（サーバーでの本当の遅れを知るため）


def judge(mine, late, blocks):
    """1 つの組（売り物・代金）の勝ち負け。blocks はその組の落札のブロック（古い順）。
    won_race：依頼を見た後の最初の落札より前に、こちらの取引が届いていたはず。lost_race：依頼ができる前に取られた。unknown：その間（送っていれば並んだかもしれない）。"""
    if not mine:
        return "unknown" if late else "lost_race"
    after = [b for b in blocks if b > mine["block"]]
    if not after:                       # 見たブロックまでに全部取られていた（残りを見つけただけで、その後はだれも取っていない）
        return "unknown"
    ready = mine.get("ready", mine["block"])
    return "lost_race" if after[0] <= ready else "won_race" if after[0] > ready + LAND_SEC / BLOCK_SEC else "unknown"


def study(state, res, head):
    """終わった競売の落札を読み、先に黒字を見ていたかを残す。"""
    for key, a in list(state.get("open", {}).items()):
        if not a.get("ended"):
            continue
        name, num = key.split("/")
        if name not in folios(state):
            del state["open"][key]
            continue
        logs, frm = [], a["from"]
        try:
            for _ in range(MAX_LOG_CHUNKS):
                if frm > min(head, a["ended"]):
                    break
                to = min(frm + LOG_CHUNK - 1, head, a["ended"])
                logs += rpc("eth_getLogs", [{"address": folios(state)[name], "topics": [T_BID, "0x" + int(num).to_bytes(32, "big").hex()], "fromBlock": hex(frm), "toBlock": hex(to)}], 30) or []
                frm = to + 1
        except Exception as e:  # noqa: BLE001
            a["tries"] = a.get("tries", 0) + 1
            fail(res, "rpc_denied", "logs:" + str(e)[:120])
            if a["tries"] < 5:
                continue
        cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
        pairs = {}
        for lg in logs:
            pairs.setdefault(("0x" + lg["topics"][2][-40:], "0x" + lg["topics"][3][-40:]), []).append((int(lg["blockNumber"], 16), lg["transactionHash"]))
        for (s, y), won in pairs.items():      # 12-29：1 つの組は 1 回だけ数える（前は落札の数だけ「勝ち」が増えた）
            won.sort()
            mine = state.get("seen", {}).get(f"{key}/{s[:8]}/{y[:8]}")
            k = judge(mine, a.get("late"), [b for b, _ in won])
            cum[k] += 1
            b, tx = next((w for w in won if mine and w[0] > mine["block"]), won[0])
            state["bids"] = (state.get("bids") or [])[-39:] + [{"auction": key, "sell": s[:10], "buy": y[:10], "block": b, "tx": tx, "race": k, "n": len(won),
                                                                 "ours": mine and mine["block"], "ready": mine and mine.get("ready"), "our_net_usd": mine and mine["net_usd"]}]
        del state["open"][key]
    state["seen"] = dict(list(state.get("seen", {}).items())[-40:])


def _step(state, res):
    t0 = time.time()
    while True:
        since = time.time()
        head = int(rpc("eth_blockNumber", []), 16)
        discover(state, res, head)
        fs = folios(state)
        now, usd, au = read_auctions(fs)
        res.update({"head": head, "native_usd": round(usd, 2), "auctions": {n: {"id": i, "start": s, "end": e} for n, (i, s, e) in au.items()}})
        op, live = state.setdefault("open", {}), []
        for n, (i, s, e) in au.items():
            key = f"{n}/{i}"
            if s <= now <= e:
                op.setdefault(key, {"from": head, "late": now - s > (e - s) // 3})["end"] = e    # 途中から見た競売は、取れなかった分を unknown にする
                live.append((n, i))
            elif key in op and now > e:
                op[key].setdefault("ended", head)
        for key, a in op.items():                                                      # 次の競売が始まって番号が進んだとき
            n, i = key.split("/")
            # 12-27：一度読めなかっただけの Folio は終わりにしない（名簿から消えたか、終わりの時刻を過ぎたときだけ）
            if au[n][0] > int(i) if n in au else (n not in fs or now > a.get("end", now)):
                a.setdefault("ended", head)
        if not live:
            SIZE["n"] = PLAN_CHUNK
            if not any(s > now for _, s, _ in au.values()):
                fail(res, "no_opportunity")
            break
        for n, i in live:
            look(state, res, n, fs[n], i, usd, head, since)
        if res.get("intents") or time.time() - t0 > LOOP_SEC:
            break
        time.sleep(LOOP_GAP)
    study(state, res, head)
    res.update({"sec": round(time.time() - t0, 2), "seen": state.get("seen", {}), "race_cum": state.get("race_cum"), "bids": (state.get("bids") or [])[-6:],
                "look_sec": (state.get("look_sec") or [])[-10:]})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        kind, name = why(e)
        fail(res, kind, name)
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    if res.get("intents"):                  # 送る係は 1 分に 1 本なので、大きい順。12-27：全部の競売を見た後に 1 回だけ（競売ごとに並べると、2 つ目で net が無くて止まる）
        res["intents"] = [{k: v for k, v in it.items() if k != "net"} for it in sorted(res["intents"], key=lambda i: -i["net"])[:3]]
    return res


# FolioBidder の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c8063710dddce11610057578063710dddce1461013b5780637a4e4ecf1461015a5780638da5cb5b1461017957806391dd734614610197578063fa461e3314610092575f80fd5b806323a69e75146100925780633fc8cef3146100b3578063481c6a75146100ef5780635aad977f1461010e575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac36600461114a565b6101c3565b005b3480156100be575f80fd5b506001546100d2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100fa575f80fd5b506002546100d2906001600160a01b031681565b348015610119575f80fd5b5061012d6101283660046111f1565b61022e565b6040519081526020016100e6565b348015610146575f80fd5b506100b16101553660046112a2565b61056f565b348015610165575f80fd5b506100b16101743660046112e2565b6107ff565b348015610184575f80fd5b505f546100d2906001600160a01b031681565b3480156101a2575f80fd5b506101b66101b136600461130c565b610844565b6040516100e69190611398565b6004546001600160a01b0316331415806101e657506004546001600160a01b0316155b1561020457604051630d84beff60e31b815260040160405180910390fd5b600554610228906001600160a01b0316335f87136102225785610d03565b86610d03565b50505050565b5f80546001600160a01b03163314610259576040516330cd747160e01b815260040160405180910390fd5b6003546001600160a01b03161561028357604051633ef3337560e01b815260040160405180910390fd5b6001546001600160a01b031661029f6040890160208a016113c5565b6001600160a01b03166102b560208a018a6113c5565b6001600160a01b031614806102eb575084156001600160a01b0382166102de60208b018b6113c5565b6001600160a01b03161414155b8061031a575082156001600160a01b03821661030d60408b0160208c016113c5565b6001600160a01b03161414155b156103385760405163335c2d2d60e21b815260040160405180910390fd5b5f61034282610ded565b90505f604051806040016040528061037d8c5f60028110610365576103656113b1565b60200201602081019061037891906113c5565b610ded565b815260200161038d8c6001610365565b9052600380546001600160a01b0319166001600160a01b038f1617905590506103ed8b8b8b6103bf60208301836113c5565b858d8d8d8d6040516020016103d9969594939291906114c4565b604051602081830303815290604052610e55565b600380546001600160a01b03191690555f5b60028110156104ee57836001600160a01b03168b8260028110610424576104246113b1565b60200201602081019061043791906113c5565b6001600160a01b031614158015610478575081816002811061045b5761045b6113b1565b60200201516104758c8360028110610365576103656113b1565b14155b156104e6578a816002811061048f5761048f6113b1565b6020020160208101906104a291906113c5565b6104b78c8360028110610365576103656113b1565b604051634f6f40a360e01b81526001600160a01b03909216600483015260248201526044015b60405180910390fd5b6001016103ff565b505f826104fa85610ded565b6105049190611543565b90505f81131580610518575060408a013581105b156105435760408051632c190a7560e01b815260048101839052908b013560248201526044016104dd565b5f54909450849061055f9085906001600160a01b031683610d03565b5050505098975050505050505050565b6003546001600160a01b03163314158061059257506003546001600160a01b0316155b156105b057604051630d84beff60e31b815260040160405180910390fd5b5f8080806105c0858701876116f6565b81519397509195509350915080156106ab5783515f906105df87610ded565b6105e991906117b3565b90505f5b828110156106a8575f6106016001856117b3565b82146106465761271086838151811061061c5761061c6113b1565b60200260200101516080015161ffff168461063791906117c6565b61064191906117dd565b61065b565b865161065189610ded565b61065b91906117b3565b9050801561069f5761069f868381518110610678576106786113b1565b60209081029190910101516001548a906001600160a01b031661069a856117fc565b610ef5565b506001016105ed565b50505b5080515f5b818110156107815760208501515f906106c88c610ded565b6106d291906117b3565b90505f6106e06001856117b3565b8314610725576127108584815181106106fb576106fb6113b1565b60200260200101516080015161ffff168c61071691906117c6565b61072091906117dd565b61073c565b818b11610732575f61073c565b61073c828c6117b3565b9050801561077757610777858481518110610759576107596113b1565b60209081029190910101516001546001600160a01b03168e84610ef5565b50506001016106b0565b505f811180156107a857506020840151889061079c8b610ded565b6107a691906117b3565b105b156107e95760208401516107bb8a610ded565b6107c591906117b3565b6040516324735ba560e11b81526004810191909152602481018990526044016104dd565b6107f489338a610d03565b505050505050505050565b5f546001600160a01b03163314610829576040516330cd747160e01b815260040160405180910390fd5b5f546108409083906001600160a01b031683610d03565b5050565b6002546060906001600160a01b03163314158061086a57506003546001600160a01b0316155b1561088857604051630d84beff60e31b815260040160405180910390fd5b5f80808061089886880188611816565b60018054855195995093975091955093506001600160a01b03909116915f9160ff9091161480156108da5750816001600160a01b0316856001600160a01b0316145b6108e457846108e6565b5f5b90505f865f015160ff1660011480156109105750826001600160a01b0316856001600160a01b0316145b61091a578461091c565b5f5b90505f816001600160a01b0316836001600160a01b03161090505f336001600160a01b031663f3cd914c6040518060a001604052808561095c578661095e565b875b6001600160a01b03168152602001856109775787610979565b865b6001600160a01b031681526020018c6040015162ffffff1681526020018c6060015160020b81526020015f6001600160a01b0316815250604051806060016040528086151581526020018a8152602001866109e85773fffd8963efd1fc6a506488495d951d5263988d256109ef565b6401000276a45b6001600160a01b03168152506040518363ffffffff1660e01b8152600401610a18929190611864565b6020604051808303815f875af1158015610a34573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a5891906118e8565b9050608081901d815f84610a6c5781610a6e565b825b600f0b610a7a906117fc565b90505f85610a885783610a8a565b825b600f0b90506001600160a01b038816610b5b57604051632e1a7d4d60e01b8152600481018390526001600160a01b038a1690632e1a7d4d906024015f604051808303815f87803b158015610adc575f80fd5b505af1158015610aee573d5f803e3d5ffd5b50505050336001600160a01b03166311da60b4836040518263ffffffff1660e01b815260040160206040518083038185885af1158015610b30573d5f803e3d5ffd5b50505050506040513d601f19601f82011682018060405250810190610b5591906118e8565b50610c1d565b604051632961046560e21b81526001600160a01b0389166004820152339063a5841194906024015f604051808303815f87803b158015610b99575f80fd5b505af1158015610bab573d5f803e3d5ffd5b50505050610bba883384610d03565b336001600160a01b03166311da60b46040518163ffffffff1660e01b81526004016020604051808303815f875af1158015610bf7573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c1b91906118e8565b505b604051630b0d9c0960e01b81526001600160a01b0388166004820152306024820152604481018290523390630b0d9c09906064015f604051808303815f87803b158015610c68575f80fd5b505af1158015610c7a573d5f803e3d5ffd5b5050506001600160a01b0388169050610cde57886001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b158015610cc6575f80fd5b505af1158015610cd8573d5f803e3d5ffd5b50505050505b60405180602001604052805f8152509d50505050505050505050505050505b92915050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610d5c91906118ff565b5f604051808303815f865af19150503d805f8114610d95576040519150601f19603f3d011682016040523d82523d5f602084013e610d9a565b606091505b5091509150811580610dc857505f8151118015610dc8575080806020019051810190610dc6919061191a565b155b15610de657604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610e31573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfd91906118e8565b6003546001600160a01b031663ce92360585610e7460208701876113c5565b610e8460408801602089016113c5565b6040516001600160e01b031960e086901b168152610eb59392919088359060208a0135906001908a90600401611939565b6020604051808303815f875af1158015610ed1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610de691906118e8565b835160ff165f0361101f576020840151600480546001600160a01b03199081166001600160a01b03938416908117909255600580548785169216821790559184169091109063128acb083083610f4a866117fc565b85610f695773fffd8963efd1fc6a506488495d951d5263988d25610f70565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610fd7573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ffb9190611980565b5050600480546001600160a01b031990811690915560058054909116905550610228565b6002805460408051875160ff166020808301919091528801516001600160a01b03908116828401529188015162ffffff1660608083019190915288015190930b60808085019190915287015161ffff1660a084015285811660c084015284811660e0840152610100830184905216906348c8949190610120016040516020818303038152906040526040518263ffffffff1660e01b81526004016110c39190611398565b5f604051808303815f875af11580156110de573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f19168201604052610de691908101906119a2565b5f8083601f840112611115575f80fd5b50813567ffffffffffffffff81111561112c575f80fd5b602083019150836020828501011115611143575f80fd5b9250929050565b5f805f806060858703121561115d575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611181575f80fd5b61118d87828801611105565b95989497509550505050565b6001600160a01b03811681146111ad575f80fd5b50565b5f8083601f8401126111c0575f80fd5b50813567ffffffffffffffff8111156111d7575f80fd5b60208301915083602060a083028501011115611143575f80fd5b5f805f805f805f80610120898b031215611209575f80fd5b883561121481611199565b975060208901359650608089018a81111561122d575f80fd5b60408a01965060e08a018b811115611243575f80fd5b9095503567ffffffffffffffff8082111561125c575f80fd5b6112688c838d016111b0565b90965094506101008b0135915080821115611281575f80fd5b5061128e8b828c016111b0565b999c989b5096995094979396929594505050565b5f805f80606085870312156112b5575f80fd5b84356112c081611199565b935060208501359250604085013567ffffffffffffffff811115611181575f80fd5b5f80604083850312156112f3575f80fd5b82356112fe81611199565b946020939093013593505050565b5f806020838503121561131d575f80fd5b823567ffffffffffffffff811115611333575f80fd5b61133f85828601611105565b90969095509350505050565b5f5b8381101561136557818101518382015260200161134d565b50505f910152565b5f815180845261138481602086016020860161134b565b601f01601f19169290920160200192915050565b602081525f6113aa602083018461136d565b9392505050565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156113d5575f80fd5b81356113aa81611199565b803560ff811681146113f0575f80fd5b919050565b803562ffffff811681146113f0575f80fd5b8035600281900b81146113f0575f80fd5b803561ffff811681146113f0575f80fd5b8183525f60208085019450825f5b858110156114b95760ff61144a836113e0565b1687528282013561145a81611199565b6001600160a01b031687840152604062ffffff6114788483016113f5565b1690880152606061148a838201611407565b60020b90880152608061ffff6114a1848301611418565b169088015260a0968701969190910190600101611437565b509495945050505050565b6001600160a01b03871681525f602080830188835b60028110156114f6578151835291830191908301906001016114d9565b5050505060a0606083015261150f60a083018688611429565b8281036080840152611522818587611429565b9998505050505050505050565b634e487b7160e01b5f52601160045260245ffd5b8181035f8312801583831316838312821617156115625761156261152f565b5092915050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff811182821017156115a0576115a0611569565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156115cf576115cf611569565b604052919050565b5f60a082840312156115e7575f80fd5b60405160a0810181811067ffffffffffffffff8211171561160a5761160a611569565b604052905080611619836113e0565b8152602083013561162981611199565b602082015261163a604084016113f5565b604082015261164b60608401611407565b606082015261165c60808401611418565b60808201525092915050565b5f82601f830112611677575f80fd5b8135602067ffffffffffffffff82111561169357611693611569565b6116a260208360051b016115a6565b8083825260208201915060a0602060a086028801019450878511156116c5575f80fd5b602087015b858110156116e9576116dc89826115d7565b84529284019281016116ca565b5090979650505050505050565b5f805f8060a08587031215611709575f80fd5b843561171481611199565b93506020603f86018713611726575f80fd5b61172e61157d565b80606088018981111561173f575f80fd5b602089015b8181101561175b5780358452928401928401611744565b5090955035915067ffffffffffffffff905080821115611779575f80fd5b61178588838901611668565b9350608087013591508082111561179a575f80fd5b506117a787828801611668565b91505092959194509250565b81810381811115610cfd57610cfd61152f565b8082028115828204841417610cfd57610cfd61152f565b5f826117f757634e487b7160e01b5f52601260045260245ffd5b500490565b5f600160ff1b82016118105761181061152f565b505f0390565b5f805f80610100858703121561182a575f80fd5b61183486866115d7565b935060a085013561184481611199565b925060c085013561185481611199565b9396929550929360e00135925050565b5f61012060018060a01b0380865116845280602087015116602085015262ffffff6040870151166040850152606086015160020b60608501528060808701511660808501528451151560a0850152602085015160c08501528060408601511660e085015250806101008401526118df8184015f815260200190565b95945050505050565b5f602082840312156118f8575f80fd5b5051919050565b5f825161191081846020870161134b565b9190910192915050565b5f6020828403121561192a575f80fd5b815180151581146113aa575f80fd5b8781526001600160a01b03878116602083015286166040820152606081018590526080810184905282151560a082015260e060c082018190525f906115229083018461136d565b5f8060408385031215611991575f80fd5b505080516020909101519092909150565b5f602082840312156119b2575f80fd5b815167ffffffffffffffff808211156119c9575f80fd5b818401915084601f8301126119dc575f80fd5b8151818111156119ee576119ee611569565b611a01601f8201601f19166020016115a6565b9150808252856020828501011115611a17575f80fd5b611a2881602084016020860161134b565b5094935050505056fea2646970667358221220ea011b8f4590acbb92fc6159dfde251a0b244c696f5d4a43536117c469934f4664736f6c63430008180033"
