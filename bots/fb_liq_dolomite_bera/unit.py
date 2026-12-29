"""fb_liq_dolomite_bera：Dolomite（Berachain）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。bots/fb_liq_dolomite_arb を写して、代行と売り方を替えた。
まねた相手（12-23 に公開ノードのログ・依頼の中身・受領書で確かめた）：
  0x8defac3f807375bc078748f0c2d18d580e333b89（普通の口座、10 件）：0x9d7986f9ce30a21bbc3a8d30e38333e4890dd7f7053f1daf2e80a14166de80a6
    （ブロック 29730996、WETH を受け取り 5,076.32 BUSD で売り 4,886.53 を返す ＝ +189.8）、0xce101d817f98db916d4e63fdb7673f10f01d031182503a948901b95563c1cc47（29725991）
  0x51e4adfeb977fda36487ac8559808ccf4bddc5ce（5 件）：0x3fccfe50b5f66f60543232e0ee7c72429574f982ffc36e33ac4192ebed2520bc（29730779）
  12-05 前後の約 20 日で 113 件・返した額 約 15.9 万ドル。1 人（0xef532911…）が 42 回に分けて清算された。
速さを競わない見込みの理由：深く割れた口座の清算は、取られる 20 ブロック（約 40 秒）前から無関係の番地でも通った。同じ人の清算が何百ブロックも続いた（売り場が浅く、一度に売れないため）。
しくみ：代行 0x8564f36e… の清算（0x507a5249）。浅く割れた口座の部分清算は、許された人だけ（Invalid partial liquidator）。深く割れると誰でもできる。
  相手は外の経路計算の API で売る。この単位は、自分の契約が売り手の役もして、Kodiak v3 のプールへ直接売る（API 不要）。同じ証拠のブロックで +189.05 USDC.e になった。
BUSD と返る 0xfcbd14dc… は HONEY（18 桁）。利益は同じ取引で USDC.e に替える（HONEY・USD₮0 は送る係の換金の表に無い）。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_dolomite_bera"
CHAIN = "berachain"
RELAY = "http://127.0.0.1:8545/paper/berachain"

MARGIN = "0x003ca23fd5f0ca87d01f6ec6cd14a8ae60c2b97d"      # DolomiteMargin
PROXY = "0x8564f36e53ac4f16a2c0b8449cf98d51c3438efd"       # 清算の代行
QUOTER = "0x644c8d6e501f7c994b74f5cea96abe65d0ba662b"      # Kodiak v3 の QuoterV2
FACTORY = "0xd84cbf0b02636e7f53db9e5e45a616e05d710990"     # Kodiak v3
PRICE_POOL = "0x1127f801cb3ab7bdf8923272949aa7dba94b5805"  # WBERA/HONEY 0.3%（token0 = WBERA、どちらも 18 桁）。ガス代の換算だけ
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
WBERA = "0x6969696969696969696969696969696969696969"
WETH = "0x2f6f07cdcf3588944bf4c42ac74ff24bf56e7590"
USDCE = "0x549943e04f40284185054145c6e4e9568c1d3241"
HONEY = "0xfcbd14dc51f0a4d49d5e53c2e0950e0bc26d0dce"
USDT0 = "0x779ded0c9e1022225f8e0630b35a9b54be713736"
ZERO = "0x" + "0" * 40
EVIDENCE = ("0x9d7986f9ce30a21bbc3a8d30e38333e4890dd7f7053f1daf2e80a14166de80a6", "0x3fccfe50b5f66f60543232e0ee7c72429574f982ffc36e33ac4192ebed2520bc")
CASH = {WBERA, WETH, USDCE}                                # 送る係（live/ai_live.py の CASH）が換金できると認める通貨
EXIT = {HONEY: "0xb16ffd445d3c785476f87017b79423ec9057406b", USDT0: "0xcd1929ee788b25581a2b3ac55a138a14347d3304"}   # 最後に USDC.e へ替えるプール（0.01%）
MIDS = (WETH, USDCE, HONEY, USDT0, WBERA)
FEES = (100, 500, 3000, 10000)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c6"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0
HOT_RATIO, WARM_SEC, HOT_MAX = 1.5, 120, 100
# 12-24（1 分 約 371 回で Berachain の大半だった）：毎ブロック試すのはこの比より低い口座だけ。上の口座は 1 回（約 20 秒）の最初のブロックだけ。
# 割れるのは約 1.15 から。1.25 から割れるには 2 分の読み直しの間に約 8% 動く必要がある
EACH_RATIO = 1.25
# 12-25 meta（P226。1 分 約 264 回のまま）：同じ回の 2 ブロック目からは、近い口座の市場の値段（代行と同じ DolomiteMargin の getMarketPrice、1 回の呼び出し）が
# 前に全部試した時からこの割合より動いていなければ、いま割れている口座だけを試す。割れるのは値段が動いた時か利息の分だけで、利息は毎回（約 20 秒）の最初のブロックで見る
PX_MOVE = 2e-4
GRID, TOP_K, MAX_HELD_USD = 16, 5, 40_000.0                # 返す量を GRID 等分し、上位 TOP_K の売り場に配る。1 回に試す担保の上限（ドル）
SHRINK, FINE = 8, 4                                        # 最良の量が FINE 目盛り以下なら、そのまわり（1 目盛りなら 1/SHRINK）を細かくしてもう 1 回
RAKE = 0.9                                                 # 清算の割引のうち、手元に来る分（証拠の取引では 1 割が手数料）。見積もりだけに使い、決めるのは試しの実行
GAS_FALLBACK, SIM_GAS = 3_000_000, 15_000_000
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数（1 ブロック 2 秒）
FWD_CHUNK, BACK_CHUNK, MIN_CHUNK, BACK_PER_RUN = 10_000, 50_000, 500, 8
BACK_MAX = 100_000
STUDY_CHUNK = 3_000                                         # 中継は Berachain のこのログを 1 回 4,000 ブロックまでしか読まない（12-23 サーバーの断り）
FIRST_BLOCK = 1
SESSION = requests.Session()
POOL = ThreadPoolExecutor(max_workers=8)                    # 互いに待たなくてよい読み取りを同時に聞く。中で別の枠を待つものは、枠を分ける
GAS_POOL, SIM_POOL = ThreadPoolExecutor(max_workers=3), ThreadPoolExecutor(max_workers=4)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


ACC = "(address,uint256)"
WEI = "((bool,uint256),(bool,uint128))"
LEGS = "(uint256,address[])[]"
S_TAKE = sel(f"liquidate({ACC},uint256,uint256,uint256,uint256,{LEGS},address,uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
S_POOL = sel("getPool(address,address,uint24)")
S_VALUES, S_BALS = sel(f"getAdjustedAccountValues({ACC})"), sel(f"getAccountBalances({ACC})")
S_PRICE, S_SPREAD = sel("getMarketPrice(uint256)"), sel("getLiquidationSpreadForPair(uint256,uint256)")
ERR = bytes.fromhex("08c379a0")
E_PROFIT = sel("NotEnoughProfit(uint256,uint256)")
T_WITHDRAW = "0x" + kec(f"LogWithdraw(address,uint256,uint256,{WEI},address)".encode()).hex()
T_TRANSFER = "0x" + kec(f"LogTransfer(address,uint256,address,uint256,uint256,{WEI},{WEI})".encode()).hex()
T_LIQ = "0x1b9e65b359b871d74b1af1fc8b13b11635bfb097c4631b091eb762fda7e67dc7"   # LogLiquidate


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
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def reason(b):
    """取り消しの中身 → 読める文。"""
    if b[:4] == ERR:
        try:
            return decode(["string"], b[4:])[0]
        except Exception:  # noqa: BLE001
            return "?"
    return "0x" + b[:4].hex() if b else ""


def classify(e):
    """試算の取り消し → 理由コード。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    m = reason(d) + str(e)
    if d[:4] == E_PROFIT:
        return "sim_revert_swap"                           # 売っても借金に足りない
    if "Invalid partial" in m:
        return "permissioned"                              # 健全か、まだ浅い（浅いうちは許された人だけ）
    return "sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def tag(b):
    return b if isinstance(b, str) else hex(b)


def multi(calls, block="latest", override=None):
    """[(番地, bytes)] → [(通ったか, 戻り値)]。取り消しの中身も読める。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)] + ([override] if override else []), 30)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def words(b, k=1):
    return [int.from_bytes(b[32 * i:32 * i + 32], "big") for i in range(k)] if len(b) >= 32 * k else None


def multi_split(calls, block="latest"):
    """multi と同じ。中継の先のガスの上限を超えたら、半分ずつに分けて聞き直す（12-23：重い口座が混ざると、小さく分けても超えた）。"""
    try:
        return multi(calls, block)
    except RpcError as e:
        if "out of gas" not in str(e).lower():
            raise
        if len(calls) == 1:
            return [(False, b"")]                          # 1 つでも超える口座は、読めないものとして飛ばす
        k = len(calls) // 2
        return multi_split(calls[:k], block) + multi_split(calls[k:], block)


def spread_calls(calls, size, block="latest"):
    """重い読み取りを分けて同時に聞く。"""
    parts = list(POOL.map(lambda i: multi_split(calls[i:i + size], block), range(0, len(calls), size)))
    return [r for p in parts for r in p]


def acc(a):
    return encode([ACC], [(a[0], int(a[1]))])


def values(accts, block="latest"):
    """口座ごとの (割引の後の担保ドル, 借金ドル)。読めなければ None。"""
    out = []
    for ok, b in spread_calls([(MARGIN, S_VALUES + acc(a)) for a in accts], 25, block):        # 60 では中継の先で out of gas（12-23）
        w = words(b, 2) if ok else None
        out.append((w[0] / E36, w[1] / E36) if w else None)
    return out


def positions(accts, block="latest"):
    """口座ごとの [(市場, 通貨, 正か, 量)]。"""
    out = []
    for ok, b in spread_calls([(MARGIN, S_BALS + acc(a)) for a in accts], 20, block):
        if not ok or not b:
            out.append([])
            continue
        ms, toks, _, weis = decode(["uint256[]", "address[]", "(bool,uint128)[]", "(bool,uint256)[]"], b)
        out.append([(m, t.lower(), s, v) for m, t, (s, v) in zip(ms, toks, weis) if v])
    return out


def pick_pairs(pos, px):
    """いちばん大きい借金（換金できる通貨か、USDC.e に替えられる通貨）と担保の組 → [(借金の市場, 担保の市場, 借金の量)]。"""
    owed = sorted((x for x in pos if not x[2] and (x[1] in CASH or x[1] in EXIT)), key=lambda x: -x[3] * px.get(x[0], 0))
    held = sorted((x for x in pos if x[2]), key=lambda x: -x[3] * px.get(x[0], 0))
    return [(o[0], h[0], str(o[3])) for o in owed[:1] for h in held[:2]]


def prices(markets, block="latest"):
    ms = sorted(set(markets))
    return {m: (words(b) or [0])[0] for m, (ok, b) in zip(ms, multi([(MARGIN, S_PRICE + encode(["uint256"], [m])) for m in ms], block)) if ok} if ms else {}


def probe(items, block="latest"):
    """[(口座, 借金の市場, 担保の市場, 借金の量)] のうち、いま誰でも清算できるもの。
    売り方が空の清算を自分の契約（仮置き）で試し、売りの段まで進んだ（NotEnoughProfit）ものだけ残す。→ (清算できる組, 断られた数)。
    断り文句 Invalid partial liquidator は、健全な口座でも、割れたがまだ浅い口座でも同じ（12-23 サーバー：健全な 38 口座がこれ）"""
    calls = [(DRY_ADDR, take_data((a[0], a[1]), o, h, max(1, int(debt) // 8), [], ZERO, 0)) for a, o, h, debt in items]
    parts = list(POOL.map(lambda i: multi(calls[i:i + 6], block, dry_override(MULTICALL3)), range(0, len(calls), 6)))
    out, barred = [], 0
    for it, (_, b) in zip(items, [r for p in parts for r in p]):
        if b[:4] == E_PROFIT:
            out.append(it)
        elif "Invalid partial" in reason(b):
            barred += 1
    return out, barred


def eth_price(block="latest"):
    """BERA のドルの値段（名前は写した元のまま）。"""
    raw = rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, tag(block)])
    return (int(raw[2:66], 16) / 2 ** 96) ** 2


# ---------- 売り方 ----------

PAIRS = {}                                                 # (通貨, 通貨, 手数料) → プール（無ければ 0 番地）。あるプールは変わらないので覚えておく
ASKED, ZERO_TTL = {}, 3600                                 # 無かった組を最後に聞いた時刻。後から作られることがあるので 1 時間ごとに聞き直す（12-27。前は再起動まで候補に入らなかった）


def pools_for(a, b):
    """a → b の道の候補 → [((通貨, 手数料, 通貨, …), (プール, …))]。3 段まで。"""
    mids = [m for m in MIDS if m not in (a, b)]
    hops = {(x, y) for x, y in [(a, b)] + [(a, m) for m in mids] + [(m, b) for m in mids] + [(m, n) for m in (WETH, WBERA, USDT0, USDCE) for n in (USDCE, HONEY) if m != n]
            if x != y}
    need = [(min(h), max(h), f) for h in hops for f in FEES]
    now = time.time()
    need = [k for k in dict.fromkeys(need) if k not in PAIRS or (PAIRS[k] == ZERO and now - ASKED.get(k, 0) > ZERO_TTL)]
    if need:
        got = spread_calls([(FACTORY, S_POOL + encode(["address", "address", "uint24"], k)) for k in need], 80)
        for k, (ok, d) in zip(need, got):
            if ok and len(d) >= 32:
                PAIRS[k], ASKED[k] = "0x" + d[12:32].hex(), now
    at = lambda x, y, f: PAIRS.get((min(x, y), max(x, y), f), ZERO)  # noqa: E731
    out = []

    def add(*p):
        ps = tuple(at(p[i], p[i + 2], p[i + 1]) for i in range(0, len(p) - 2, 2))
        if ZERO not in ps:
            out.append((p, ps))
    for f in FEES:
        add(a, f, b)
        for m in mids:
            for g in (100, 500, 3000):
                add(a, f, m, g, b)
            if m in (WETH, WBERA, USDT0):                  # 証拠の取引と同じ：WETH → USDC.e → HONEY
                for n in (USDCE, HONEY):
                    if n not in (a, b, m):
                        add(a, f, m, 500 if m != USDT0 else 100, n, 100, b)
                        if m == WBERA:
                            add(a, f, m, 3000, n, 100, b)
    return out


def packed(p):
    return b"".join(x.to_bytes(3, "big") if isinstance(x, int) else bytes.fromhex(x[2:]) for x in p)


def quotes(asks, block):
    """[(道, 量)] → 受け取る量（読めなければ 0）。"""
    raw = spread_calls([(QUOTER, S_QUOTE + encode(["bytes", "uint256"], [packed(r[0]), x])) for r, x in asks], 10, block)
    return [int.from_bytes(d[:32], "big") if ok and len(d) >= 32 else 0 for ok, d in raw]


def best_plans(a, b, unit, worth, block="latest"):
    """担保 unit × 1〜GRID を売るときの、いちばん良い配り方。worth は担保 1 目盛り分の借金の量。→ [(見込みの利益, 目盛り, [(道, 目盛り)])]（良い順）"""
    rs = pools_for(a, b)
    first = {}
    for r, x in zip(rs, quotes([(r, unit) for r in rs], block)):
        if x > first.get(r[1][0], (0, None))[0]:           # 最初のプールが同じ道は、良い方だけ
            first[r[1][0]] = (x, r)
    top = [r for _, r in sorted(first.values(), key=lambda x: -x[0])[:TOP_K]]
    q = quotes([(r, unit * i) for r in top for i in range(1, GRID + 1)], block)
    dp = {0: (0, [])}
    for j, r in enumerate(top):
        new = dict(dp)
        for used, (got, plan) in dp.items():
            for i in range(1, GRID + 1 - used):
                x = q[j * GRID + i - 1]
                if x and got + x > new.get(used + i, (0, None))[0]:
                    new[used + i] = (got + x, plan + [(r, i)])
        dp = new
    return sorted(((got - worth * n, n, plan) for n, (got, plan) in dp.items() if n), key=lambda x: -x[0])


def legs_of(plan):
    n = sum(i for _, i in plan)
    return [(10_000 * i // n, list(r[1])) for r, i in plan]


def take_data(a, owed, held, repay, legs, exit_pool, min_profit):
    """本番で送るのと同じ calldata。受け取る担保の量は代行に任せる（最大値）。"""
    return S_TAKE + encode([ACC, "uint256", "uint256", "uint256", "uint256", LEGS, "address", "uint256"],
                           [(a[0], int(a[1])), owed, held, 2 ** 256 - 1, repay, legs, exit_pool, min_profit])


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮の番地に置く（owner・margin・proxy は slot 0〜2）。"""
    w = lambda x: "0x" + x[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w("0x0"): w(owner), w("0x1"): w(MARGIN), w("0x2"): w(PROXY)}}}


def simulate(a, owed, held, repay, legs, exit_pool, out_usd, eth_usd, gas_price, block):
    """本番と同じ形で 1 回動かし、ガスの後の純益を出す。out_usd は受け取る通貨 1 単位（最小単位）のドル。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(a, owed, held, repay, legs, exit_pool, 0).hex()}
    est = GAS_POOL.submit(rpc, "eth_estimateGas", [tx, tag(block), dry_override()], 30)
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    out = {}
    try:
        gas = int(est.result(), 16)
    except Exception:  # noqa: BLE001
        gas, out["gas_guess"] = GAS_FALLBACK, 1
    usd, cost = profit * out_usd, gas * gas_price / E18 * eth_usd
    return dict(out, profit_raw=profit, profit_usd=round(usd, 4), gas=gas, gas_usd=round(cost, 4), net_usd=round(usd - cost, 4))


def attempt(a, owed, held, eth_usd, gas_price, block="latest"):
    """清算 1 つ：返す量と売り方を選び、本番と同じ形で動かす → 記録の行（calldata の材料つき）。取り消しは例外のまま。"""
    two = POOL.submit(prices, [owed, held], block)
    spr = POOL.submit(multi, [(MARGIN, S_SPREAD + encode(["uint256", "uint256"], [held, owed]))], block)
    pos = {m: (t, v) for m, t, _, v in positions([a], block)[0]}
    px, (ok, b) = two.result(), spr.result()[0]
    spread = (words(b) or [0])[0] if ok else 0             # 12-27：取り消しの断り文句を数字として読まない
    if not spread:
        raise RpcError({"message": "割引率が読めない"})
    if owed not in pos or held not in pos or not px.get(held) or not px.get(owed):
        raise RpcError({"message": "execution reverted: 残高が変わった"})
    (tow, vow), (thd, vhd) = pos[owed], pos[held]
    gain = 1 + RAKE * spread / E18
    cap = min(vhd * 0.98, vow * px[owed] / px[held] * gain, MAX_HELD_USD * E36 / px[held])      # 1 回に売る担保の上限
    row = {"account": a[0], "number": str(a[1]), "owed": owed, "held": held, "debt_usd": round(vow * px[owed] / E36, 2), "spread": spread / E18}
    if tow not in CASH and tow not in EXIT:      # 12-23 監査 c：前はここで KeyError になり、通信の失敗（rpc_denied）と数えていた。BYUSD など
        return dict(row, why="no_route")         # 借りた通貨の残り（利益）を、送る係が認める通貨へ替えるプールが無い
    exit_pool = ZERO if tow in CASH else EXIT[tow]
    out_usd = px[owed] / E36 if exit_pool == ZERO else 1e-6                                      # USDC.e は 6 桁
    plans, worth = [], 0
    for _ in range(2):
        unit = max(1, int(cap / GRID))
        each = unit * px[held] / px[owed] / gain                                                 # 1 目盛りで返す借金の量
        try:
            found = best_plans(thd, tow, unit, each, block)
        except Exception:  # noqa: BLE001
            if not plans:
                raise
            found = []
        if not found:                                                                            # 12-27：細かい方の探し直しが空か失敗なら、1 回目の案で試す（前は捨てていた）
            break
        plans, worth = found, each
        best = plans[0][1]
        if best > FINE or cap * px[held] / E36 < 100:
            break
        cap = cap / SHRINK if best == 1 else unit * best * 2                                     # 売り場が浅い：最良の量のまわりを細かく
    if not plans:
        return dict(row, why="no_route")
    runs = []
    for _, n, plan in plans[:3]:
        repay = min(vow, int(worth * n))
        legs = legs_of(plan)
        runs.append((repay, legs, plan, SIM_POOL.submit(simulate, a, owed, held, repay, legs, exit_pool, out_usd, eth_usd, gas_price, block)))
    good, err = [], None
    for repay, legs, plan, f in runs:
        try:
            good.append((f.result(), repay, legs, plan))
        except RpcError as e:
            err = err or e
    if not good:
        raise err
    top, repay, legs, plan = max(good, key=lambda x: x[0]["net_usd"])
    row.update(top, repay_usd=round(repay * px[owed] / E36, 2), legs=[[len(r[1]), i] for r, i in plan])
    return dict(row, data=(repay, legs, exit_pool))


# ---------- 口座の一覧 ----------

KEPT = {"tag": None, "accts": None}      # 前の回の口座の一覧（このプロセスの中だけ）。tag が状態と同じときだけ使う


def open_accts(state):
    """口座の一覧を状態から取り出す。12-25 meta（P232）：一覧は 1 本の文字列（accts_pack）で持つ。
    前は辞書のまま毎回 JSON で読み書きし、その間は同じプロセスの本番の単位が全部止まっていた。"""
    kept, KEPT["tag"] = dict(KEPT), None               # 途中で落ちたら、次は状態から読み直す
    if "accts" in state or "accts_pack" not in state:  # 前の版の状態・初めての回
        state["accts"] = {k: int(t) for k, t in state.get("accts", {a + ":" + n: 0 for a, n in SEED}).items()}
        state["accts_new"] = 1
    elif kept["tag"] is not None and kept["tag"] == state.get("accts_tag"):
        state["accts"] = kept["accts"]
    else:
        state["accts"] = {k: int(t) for k, t in (x.split(" ") for x in state["accts_pack"].split("\n") if x)}


def close_accts(state):
    """一覧が変わった回だけ文字列を作り直す（accts_new の印）。"""
    accts = state.pop("accts")
    if state.pop("accts_new", None) or "accts_pack" not in state:
        state["accts_pack"], state["accts_tag"] = "\n".join(f"{k} {int(t)}" for k, t in accts.items()), f"{time.time_ns()}-{time.perf_counter_ns()}"
    KEPT.update({"tag": state["accts_tag"], "accts": accts})


def absorb_logs(state, logs, fresh=False):
    """引き出し・振替に出た口座を足す。口座の番号は 256 ビットなので文字列で持つ。
    fresh（新しい側のログ）は、知っている口座もすぐ読み直す。12-25 meta（P232）：前は、借金が無いと分かった口座がその後に借りても、最長 6 時間読まなかった。"""
    known, woken = state["accts"], 0
    for lg in logs:
        d = lg["data"][2:]
        keys = ["0x" + lg["topics"][1][-40:].lower() + ":" + str(int(d[:64], 16))]
        if lg["topics"][0].lower() == T_TRANSFER:
            keys.append("0x" + lg["topics"][2][-40:].lower() + ":" + str(int(d[64:128], 16)))
        for k in keys:
            if k not in known or (fresh and known[k]):
                woken += k in known
                known[k], state["accts_new"] = 0, 1
    return woken


def get_logs(frm, to, topics):
    return rpc("eth_getLogs", [{"address": MARGIN, "fromBlock": hex(frm), "toBlock": hex(to), "topics": topics}], 40) or []


def scan(state, res, head):
    """新しい側と、さかのぼる側を読む。断られたら幅を半分にする。"""
    acts = [[T_WITHDRAW, T_TRANSFER]]
    state.setdefault("fwd", SEED_HEAD + 1)
    for _ in range(3):
        frm, to = state["fwd"], min(head, state["fwd"] + state.get("fchunk", FWD_CHUNK) - 1)
        if frm > to:
            break
        try:
            res["woken"] = res.get("woken", 0) + absorb_logs(state, get_logs(frm, to, acts), fresh=True)
            state["fwd"] = to + 1
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            state["fchunk"] = max(MIN_CHUNK, state.get("fchunk", FWD_CHUNK) // 2)
            break
    state.setdefault("back", SEED_FROM - 1)
    for _ in range(BACK_PER_RUN):
        to, frm = state["back"], max(FIRST_BLOCK, state["back"] - state.get("bchunk", BACK_CHUNK) + 1)
        if to <= FIRST_BLOCK:
            break
        try:
            absorb_logs(state, get_logs(frm, to, acts))
            state["back"] = frm - 1
            state["bchunk"] = min(BACK_MAX, state.get("bchunk", BACK_CHUNK) * 2)   # 通るうちは広げる
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_back", None)
            state["bchunk"] = max(MIN_CHUNK, state.get("bchunk", BACK_CHUNK) // 2)
            state["back_err"] = str(e)[:120]
            break


def split(k):
    a, n = k.split(":")
    return a, n


def warm(state, res):
    """借金のある口座を全部読み直し、近いもの（hot）と、その借金・担保の組を選ぶ。"""
    now = time.time()
    keys = [k for k, t in state["accts"].items() if t <= now]                     # 借金の無い口座は 6 時間に 1 回だけ
    lows, total = [], 0.0
    for k, v in zip(keys, values([split(k) for k in keys])):
        if v is None:
            continue
        if v[1] < MIN_DEBT_USD:
            state["accts"][k], state["accts_new"] = int(now) + 6 * 3600, 1
            continue
        total += v[1]
        if v[0] / v[1] < HOT_RATIO:
            lows.append((v[0] / v[1], k, v[1]))
    lows.sort()
    picked = [split(k) for _, k, _ in lows[:HOT_MAX]]
    ratio = {k: round(r, 4) for r, k, _ in lows[:HOT_MAX]}
    pos = positions(picked)
    px = prices([m for p in pos for m, *_ in p])
    state["hot"] = [[list(a), o, h, d, ratio[a[0] + ":" + a[1]]] for a, p in zip(picked, pos) for o, h, d in pick_pairs(p, px)]
    state["warm_t"] = now
    res.update({"debt_usd": round(total), "borrowers": sum(1 for t in state["accts"].values() if t <= now), "low": len(lows),
                "nearest": [{"account": k[:10], "ratio": round(r, 4), "debt_usd": round(d, 1)} for r, k, d in lows[:4]]})


# ---------- 相手と見比べる ----------

def study(state, res, head, eth_usd):
    """取られた清算を読む。1・20 ブロック前の状態で再現し、先に見えていたかを残す。"""
    state.setdefault("sfwd", max(0, head - 5000))
    frm, to = state["sfwd"], min(head - 1, state["sfwd"] + STUDY_CHUNK - 1)
    if frm > to:
        return
    try:
        logs = get_logs(frm, to, [T_LIQ])
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "liqs:" + str(e)[:120])
        return
    state["sfwd"] = to + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for n, lg in enumerate(logs):                          # 12-27：勝ち負けは全部数える（前は 7 件目から記録ごと消えた）。重い再現だけ 6 件まで
        d, blk = lg["data"][2:], int(lg["blockNumber"], 16)
        a = ("0x" + lg["topics"][2][-40:].lower(), str(int(d[64:128], 16)))
        held, owed = int(d[128:192], 16), int(d[192:256], 16)
        key = a[0] + ":" + a[1]
        seen = [e for e in state.get("episodes", []) if e["key"] == key and e["block"] < blk <= e.get("gone_block", blk) + 4]
        k = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        row = {"block": blk, "tx": lg["transactionHash"], "account": a[0][:10], "by": "0x" + lg["topics"][1][-40:][:8], "race": k, "known": key in state["accts"]}
        for back in (1, 20) if n < 6 else ():
            try:
                base = int((rpc("eth_getBlockByNumber", [hex(blk), False]) or {}).get("baseFeePerGas") or "0x0", 16)
                r = attempt(a, owed, held, eth_usd, base, blk - back)
                got = r.get("why") or ("positive" if r["net_usd"] > 0 else "negative")
                row[f"net_back{back}"] = r.get("net_usd")
            except RpcError as e:
                got = classify(e)
            except Exception as e:  # noqa: BLE001
                got = rpc_kind(e)
            row[f"back{back}"] = got
            rep[f"{got}_back{back}"] = rep.get(f"{got}_back{back}", 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def due_now(hot, live, full):
    """このブロックで試す組。full（回の最初のブロック）は全部、ほかは割れそうな口座と、いま割れている口座（live）だけ。"""
    return [(tuple(r[0]), r[1], r[2], r[3]) for r in hot
            if full or len(r) < 5 or r[4] < EACH_RATIO or r[0][0] + ":" + r[0][1] in live]


def moved(state, hot):
    """近い口座の市場の値段が、前に全部試した時から動いたか。値段は試す前に読む（読んだ後に動いた分は次のブロックで必ず気づく）。
    読めない市場があれば「動いた」として試す。前の値は、試すと決めた時だけ置き換える（少しずつのずれも積もれば気づく）。"""
    ms = {m for r in hot for m in (r[1], r[2])}
    try:
        px = prices(ms)
    except Exception:  # noqa: BLE001  読めなければ、前と同じように全部試す
        px = {}
    old = state.get("px") or {}
    if all(px.get(m) and old.get(str(m)) and abs(px[m] / int(old[str(m)]) - 1) <= PX_MOVE for m in ms):
        return False
    state["px"] = {str(m): str(p) for m, p in px.items()}
    return True


def once(state, res, head, full=True):
    """1 ブロック分：近い口座を試し、清算できるものを本番と同じ形で動かす。"""
    t0 = time.time()
    live = {e["key"] for e in state.get("episodes", []) if "gone_block" not in e} | set(state.get("open_keys", []))
    hot = due_now(state.get("hot", []), live, full)
    if hot and not moved(state, hot) and not full:
        hot = [r for r in hot if r[0][0] + ":" + r[0][1] in live]
        res["px_still"] = res.get("px_still", 0) + 1
    ask_gas = GAS_POOL.submit(rpc, "eth_gasPrice", []) if hot else None
    opens, barred = probe(hot) if hot else ([], 0)
    eps = state.setdefault("episodes", [])
    now = {a[0] + ":" + a[1] for a, *_ in opens}
    state["open_keys"] = sorted(now)
    for e in eps:
        if "gone_block" not in e and e["key"] not in now:
            e["gone_block"] = head
    res.update({"head": head, "hot": len(hot), "open_now": len(now), "sim_positive_now": 0})
    if hot:
        res["barred_now"] = barred
    gas_price, best = int(ask_gas.result(), 16) if ask_gas else 0, {}
    runs = [(it, POOL_TOP.submit(attempt, it[0], it[1], it[2], res["eth_usd"], gas_price)) for it in opens[:8]]
    for (a, *_), f in runs:
        res["opportunities"] += 1
        try:
            row = f.result()
        except RpcError as e:
            fail(res, classify(e), str(e)[:120])
            continue
        if "why" in row:
            fail(res, row["why"])
            continue
        key = a[0] + ":" + a[1]
        if key not in best or row["net_usd"] > best[key]["net_usd"]:             # 同じ口座の担保違いは、良い方だけ
            best[key] = row
    for key, row in best.items():
        data = row.pop("data")
        res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        res["sim_positive_now"] += 1
        repay, legs, exit_pool = data
        floor = min(row["profit_raw"], max(row["profit_raw"] // 2, int(1.2 * row["gas_usd"] / row["profit_usd"] * row["profit_raw"])))
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Dolomite の清算 {key[:10]} 返済 {row['repay_usd']:.0f} ドル 純益 {row['net_usd']:.2f} ドル",
                                              "data": "0x" + take_data(split(key), row["owed"], row["held"], repay, legs, exit_pool, floor).hex()})
        if not any(e["key"] == key and "gone_block" not in e for e in eps):      # 続いている同じ機会は 1 回だけ数える
            eps.append({"key": key, "block": head, "net_usd": row["net_usd"]})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not opens:
        fail(res, "no_opportunity")
    state["episodes"] = eps[-40:]
    res["decide_sec"] = round(time.time() - t0, 2)


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    res.update({"eth_usd": round(eth_price(), 2), "looks": 0})
    if t0 - state.get("warm_t", 0) > WARM_SEC:
        warm(state, res)
        state["last_warm"] = {k: res[k] for k in ("debt_usd", "borrowers", "low", "nearest")}
    # 12-25 meta（P237）：runner が「6〜12 秒おきでよい」と決めた単位も、1 回（約 20 秒）の中では毎ブロック見ていて、間隔が空いていなかった。この回の間は、見始めから gap 秒は次を見ない（0 なら前と同じ）
    gap = (globals().get("RUNNER_CTX") or {}).get("gap") or 0
    while True:
        look_t = time.time()
        once(state, res, head, full=res["looks"] == 0)
        res["probed"] = res.get("probed", 0) + res["hot"]        # この回で試した組の数（前は hot × looks）
        res["looks"] += 1
        if res.get("intents"):
            break                                          # 依頼が出たら、すぐ送る係に渡す
        if gap:
            time.sleep(max(0.0, min(look_t + gap, t0 + WATCH_SEC) - time.time()))
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(0.5)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        scan(state, res, head)
        study(state, res, head, res["eth_usd"])
    res.update(state.get("last_warm") or {})
    res.update({"accounts": len(state["accts"]), "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_err": state.get("back_err")},
                "race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


POOL_TOP = ThreadPoolExecutor(max_workers=4)                # 外側（清算 1 つずつ）。中の読み取りとは別の枠にして、待ち合いで止まらないようにする


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    open_accts(state)
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    close_accts(state)
    return res


# 12-23 に公開ノードのログで集めた、直近約 20 日に清算された口座（多い順）。残りの借り手は scan がさかのぼって足す
SEED_FROM, SEED_HEAD = 30484556, 30484555
SEED = (
    ("0xef532911656c39c6bc23fbabd05f816055949cf7", "99199633337540134136813068698603343125113726175132729200069421478031813171161"),
    ("0x2bebf2bbe1ea66676ff1c090ebf2cfdf9ddf2db5", "44624756161845397237269952748616943294874929104618865466190628933049524980032"),
    ("0x62dfa6eba6a34e55c454894dd9b3e688f88cb09b", "61032373061431691425036428394828679425086407257500450543639491940414361415850"),
    ("0xd53ca15dbad9a786792f4fb254dd8e6a459b31c4", "53264728946041675624665188112861118176063183317252371300286908573460773974677"),
    ("0x90d339bf4610c995a3db2eedae9decd52d59b678", "110222486537906087796539545132610279533976373189163537440557585968068659979715"),
    ("0x4dbddf8869a708b0884d535c05ef0cf904488c55", "22493215710172772274520837911384807787668411057983048693616961957096470867750"),
    ("0x2a4d5acc0be9db66d074bf7bf9433a12ecfca6b6", "64936770856136556374252034822599945162014906099917803803197371845860503292180"),
    ("0x2dfddc72b4a0b6027282539ed22e6239268c1cfb", "33261630039902768125148776705951229754059954908266239921563330250916555306011"),
    ("0xab862c72f80fc1fe7df1a3f125d52c6f5ffb17be", "14982085034871947069879908438613982023415453077399495427136748460607176254506"),
    ("0x557aab37cee8e1e7e6f88c53ea6bf67f3912976a", "56783806951720670059204788674201086887801149618457437204401610032890663653845"),
    ("0x1cbc3125b7763c548b1af9b0fc3b13064745b1f6", "6956247863482712940869016812197887266064020120247970821509306337985451627569"),
    ("0xf50bc4876f7aeeee59d7f4a0fabdcf09136de795", "114653037831716389514392743378892310214712701142128615590121665984100230754402"),
    ("0x03f7e8b18af7da4af7dba541ffd9df6ee7864dd0", "96334779948660338836759774659907366973579541327414888304629771879540860504480"),
    ("0x86e6d1c67a69282e8232c5f58e1dee9b12252577", "53264314485594303364615198299813594095216357216932747054901029977115780968557"),
    ("0x9b5697a4c360a3f5f5cfc22a4b7bdf8d3d52a4e2", "5326411292182043861944621151418037812357308128142276657477711152518970649955"),
    ("0x36ad4f5dab23795c69f162cd1c3cd62cea64b06c", "94110168551381303437054602323054417881476758712630792116242922871265473214725"),
    ("0x04456c709f8056c8b24a59a603f35232c39ae12b", "37059592821463924015336187090417992670667370598980548388087151276266057692986"),
    ("0x3dcff756276454cf150e5f7bc9679085742f61bf", "94110827860527943447298016397240052460403076347551528226600345617032220315994"),
    ("0xc235bc60a3e29016c15f7afeff2061872647d5a7", "89548723243264749538258325382536424998157698245213978904773123706871332083379"),
    ("0x7aede4dd5f51f7c8eb2f1e0c3c25cb509e166e21", "3463584609371339321535103440768366665365215204468982132649043138683141830742"),
    ("0x60540071b9d49749993c269cefcc46e1eeb43d8a", "72104329077564784014993270937747031071935749074704422762696271921337649932558"),
    ("0xff0c9ab27ee4bb684f5dbe47a80c0adda1eb4c8a", "20882141445065764886586429216480244615650765480851407044607733235971381746474"),
    ("0x2719e4c5f93224f02d7b0ca9f86894a98f49e21b", "106663997925524074568247728895817072473174883145453549355138470257473109948353"),
    ("0xa9801239dc59a8f2e74b3ef16f44b592f911820f", "24529565400532097307832412563482751487548813607455799465883230991700710104773"),
    ("0x9a349970eb1d7890a8c29a1828e17594f768e34d", "94109406372854837374350846009155945439398207191021049154969207176012058089886"),
    ("0x7c70f79ddb67ec23ed8d18ba964e204508d8f96c", "74052124222890393786339959501977654725504383230571453263013006657921778085117"),
    ("0x4ef3f62f6c68e95d1a1f69ff39c590c4bf517368", "112788165072516159321830301450348300884388530243440755842515629133668126901205"),
    ("0x8ab5e9cac74846f5adb9d36041c498a43419c961", "103815472762942095897707077926975149289781451172357454394149298653881090181454"),
    ("0x8ed7c8465a009ba15f751ee53682257f263a6c80", "114467631418156463004607160325294484512716423460211237579322141858025999929981"),
    ("0xbb12281712441c57dcfb3e8a8999dcf40fd5ee0a", "56890262788827164675615995576675671587195760858736521162869846757833614877323"),
    ("0x52256ef863a713ef349ae6e97a7e8f35785145de", "90840631330302835967583964477566959681985615013773477606218025698502920222793"),
    ("0xf96e80117d01a6031e71a20ad423060f2841d38f", "94110721262475427885454020274844711819885893479327361707516651315880056155075"),
    ("0xdd4ebe4d904ce97b90eb8d90e7c47f3c0b45b883", "94110628531728578296793989272459313634375473423884359703772187421660251612736"),
    ("0xb0e6686645136185390426b4a5c4083b2363337d", "72945846724804939268076747343668477435589523625269959740261674878088232909790"),
    ("0xf4cae903dc1698bb309c650685f69cd84b45bc3c", "20885993321685676928834565785747444975154908636419745966280238502893390174717"),
    ("0x454cbbb338479492f8b678bbbf0f376bff4ad3a8", "46453712778927617811891893906894592150454286748412056482797635663890786509996"),
    ("0xbc4ff71f3278c125950382bce1aafba1238af288", "78277386008399708590299875297994094233658684815654802482437283256831945880144"),
    ("0x400f439cfaa60e138201e9d0603df1cadb16e371", "98319358825434068483221016408953999267867441452323294948750329638563050643322"),
    ("0x71003e485e0203e5a7a3ee4abcc9629dcbb4c3c5", "113893386896510777606884695079204073001069530837932765608905542640590228867194"),
    ("0x47cd48b937a348550994ad440fc43d973a56ce6b", "53264482876557973857828482762383800661328664010367979301701045563772686012468"),
    ("0x4a4f0bf61a08e379d23031f6f7ff8271eb7ccee3", "5326417453865189722263090399224449939374324396794090335566770170013084081878"),
    ("0xebe7e229783dc3fadfa4dd8b2e3c42e5e9180337", "58169906692095246660008665629647120092736167940673641494834074398394072655500"),
    ("0x7aede4dd5f51f7c8eb2f1e0c3c25cb509e166e21", "5326416718349810845840339222488389264703009275716832769540424409014569162846"),
    ("0x44cddd49c6098b77108336fc5f10a4cc9037d764", "53264804604842481422732208214383861577314955049646648344583852897420263130479"),
    ("0x282c935ea86c3a9630e56fbbbaa727bc849f5bb5", "483869334171593982371287111872868596741509801667667805367357811490447152433"),
)

# DolomiteSelfTrader の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。tests/ が一致を確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100cc5780638f76691a146100f6578063ec55688914610109578063fa461e331461011c575f80fd5b806342d0ceb71461007e5780637a4e4ecf146100a45780637d98ebac146100b9575b5f80fd5b61009161008c366004610e94565b61012f565b6040519081526020015b60405180910390f35b6100b76100b2366004610f59565b6103cd565b005b6100916100c7366004610fc8565b610412565b5f546100de906001600160a01b031681565b6040516001600160a01b03909116815260200161009b565b6001546100de906001600160a01b031681565b6002546100de906001600160a01b031681565b6100b761012a36600461105a565b610641565b5f80546001600160a01b0316331461015a576040516330cd747160e01b815260040160405180910390fd5b6003805460ff60a01b1916600160a01b1790556040516101a2908b908b908b908b908b9061018e908c908c906020016110a9565b604051602081830303815290604052610695565b6003805460ff60a01b191690556040805180820182523081525f60208201818152600154935163306430bb60e21b815283516001600160a01b03908116600483015291516024820152604481018d90529293919291169063c190c2ec906064016040805180830381865afa15801561021c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610240919061121a565b905080602001515f1461028257805160208201516040516305b1b04d60e01b8152600481018d9052911515602483015260448201526064015b60405180910390fd5b5f61028d838d6108a4565b6040516370a0823160e01b81523060048201529091506001600160a01b038216906370a0823190602401602060405180830381865afa1580156102d2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f69190611251565b93506001600160a01b0386161561031757610312868286610aff565b945090505b84841080610323575083155b1561034b5760405163c7cdcdad60e01b81526004810185905260248101869052604401610279565b5f546103629082906001600160a01b031686610d24565b61036f60208e018e611268565b604080518e8152602081018e90529081018690526001600160a01b0391909116907f5b139eba78ea635d9730fabca1ca3904a0984d47bc5a7dd5366083847d0875ef9060600160405180910390a25050509998505050505050505050565b5f546001600160a01b031633146103f7576040516330cd747160e01b815260040160405180910390fd5b5f5461040e9083906001600160a01b031683610d24565b5050565b6001545f906001600160a01b0316331415806104385750600354600160a01b900460ff16155b1561045657604051631eb49d6d60e11b815260040160405180910390fd5b5f806104648486018661128a565b915091505f8180602001905181019061047d9190611346565b9050865f5b82518110156105a85782515f9061049a8360016114a2565b146104d9576127108483815181106104b4576104b46114bb565b60200260200101515f01518b6104ca91906114cf565b6104d491906114e6565b6104db565b825b90506104e78184611505565b92508a5f5b8584815181106104fe576104fe6114bb565b6020026020010151602001515181101561055f57610553868581518110610527576105276114bb565b6020026020010151602001518281518110610544576105446114bb565b60200260200101518385610aff565b935091506001016104ec565b508c6001600160a01b0316816001600160a01b03161461059257604051631eb49d6d60e11b815260040160405180910390fd5b61059c82896114a2565b97505050600101610482565b50838510156105d45760405163c7cdcdad60e01b81526004810186905260248101859052604401610279565b6001546040516001600160a01b03909116602482015260448101869052610632908b9063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610d56565b50505050979650505050505050565b6003546001600160a01b0316331461066c57604051631eb49d6d60e11b815260040160405180910390fd5b61068f61067b82840184611268565b335f87136106895785610d24565b86610d24565b50505050565b61069d610dfa565b604080518082019091523081525f602082015281526106c136889003880188611518565b602082015260408051600280825260608201909252908160200160208202803683375050506040820181905280518691905f90610700576107006114bb565b602002602001018181525050858160400151600181518110610724576107246114bb565b6020908102919091010152606081018490526080810183905260408051600180825281830190925290816020015b604080516080810182525f80825260208083018290529282015260608082015282525f1990920191018161075257505060a0820181905280513091905f9061079c5761079c6114bb565b6020026020010151604001906001600160a01b031690816001600160a01b031681525050818160a001515f815181106107d7576107d76114bb565b6020908102919091010151606001526002546040515f9182916001600160a01b039091169063507a5249906108109086906024016116c4565b6040516020818303038152906040529060e01b6020820180516001600160e01b03838183161783525050505060405161084991906117a2565b5f604051808303815f865af19150503d805f8114610882576040519150601f19603f3d011682016040523d82523d5f602084013e610887565b606091505b50915091508161089957805160208201fd5b505050505050505050565b60015460405163062bd3e960e01b8152600481018390525f916001600160a01b03169063062bd3e990602401602060405180830381865afa1580156108eb573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061090f91906117bd565b6040805160018082528183019092529192505f9190816020015b604080518082019091525f808252602082015281526020019060019003908161092957905050905083815f81518110610964576109646114bb565b60209081029190910101526040805160018082528183019092525f91816020015b60408051610100810182525f8082526020808301829052835160808082018652838252918101839052808501839052606080820184905294840152838301829052820181905260a0820181905260c082015260e08101919091528152602001906001900390816109855790505090506001815f81518110610a0857610a086114bb565b60200260200101515f019060ff16908160ff16815250506001815f81518110610a3357610a336114bb565b6020026020010151604001516040019060ff16908160ff168152505083815f81518110610a6257610a626114bb565b6020026020010151606001818152505030815f81518110610a8557610a856114bb565b60209081029190910101516001600160a01b0391821660a09091015260015460405163a67a6a4560e01b815291169063a67a6a4590610aca90859085906004016117d8565b5f604051808303815f87803b158015610ae1575f80fd5b505af1158015610af3573d5f803e3d5ffd5b50505050505092915050565b5f805f856001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610b3e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b6291906117bd565b90506001600160a01b038581169082161480610b7e5781610bde565b866001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610bba573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bde91906117bd565b600380546001600160a01b0319166001600160a01b038a169081179091559094505f90819063128acb0830858a81610c2a5773fffd8963efd1fc6a506488495d951d5263988d25610c31565b6401000276a45b8d604051602001610c5191906001600160a01b0391909116815260200190565b6040516020818303038152906040526040518663ffffffff1660e01b8152600401610c8095949392919061192b565b60408051808303815f875af1158015610c9b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cbf9190611970565b600380546001600160a01b031916905590925090508683610ce05781610ce2565b825b14610d0057604051631fa04fcd60e11b815260040160405180910390fd5b82610d0b5781610d0d565b805b610d1690611992565b945050505050935093915050565b6040516001600160a01b038316602482015260448101829052610d5190849063a9059cbb90606401610601565b505050565b5f80836001600160a01b031683604051610d7091906117a2565b5f604051808303815f865af19150503d805f8114610da9576040519150601f19603f3d011682016040523d82523d5f602084013e610dae565b606091505b5091509150811580610ddc5750805115801590610ddc575080806020019051810190610dda91906119ac565b155b1561068f57604051631fa04fcd60e11b815260040160405180910390fd5b6040805161016081019091525f610120820181815261014083019190915281908152602001610e38604080518082019091525f808252602082015290565b8152602001606081526020015f81526020015f815260200160608152602001606081526020015f81526020015f151581525090565b6001600160a01b0381168114610e81575f80fd5b50565b8035610e8f81610e6d565b919050565b5f805f805f805f805f898b03610120811215610eae575f80fd5b6040811215610ebb575f80fd5b5089985060408a0135975060608a0135965060808a0135955060a08a0135945060c08a013567ffffffffffffffff80821115610ef5575f80fd5b818c0191508c601f830112610f08575f80fd5b813581811115610f16575f80fd5b8d60208260051b8501011115610f2a575f80fd5b602083019650809550505050610f4260e08b01610e84565b91506101008a013590509295985092959850929598565b5f8060408385031215610f6a575f80fd5b8235610f7581610e6d565b946020939093013593505050565b5f8083601f840112610f93575f80fd5b50813567ffffffffffffffff811115610faa575f80fd5b602083019150836020828501011115610fc1575f80fd5b9250929050565b5f805f805f805f60c0888a031215610fde575f80fd5b8735610fe981610e6d565b96506020880135610ff981610e6d565b9550604088013561100981610e6d565b9450606088013561101981610e6d565b93506080880135925060a088013567ffffffffffffffff81111561103b575f80fd5b6110478a828b01610f83565b989b979a50959850939692959293505050565b5f805f806060858703121561106d575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611091575f80fd5b61109d87828801610f83565b95989497509550505050565b60208082528181018390525f906040808401600586811b8601830188865b8981101561118e57888303603f190185528135368c9003603e190181126110ec575f80fd5b8b01803584528387018882013536839003601e1901811261110b575f80fd5b90910188810191903567ffffffffffffffff811115611128575f80fd5b80871b3603831315611138575f80fd5b858a01899052908190525f90606086015b8183101561117957833561115c81610e6d565b6001600160a01b03168152928a0192600192909201918a01611149565b978a01979550505091870191506001016110c7565b50909998505050505050505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff811182821017156111d4576111d461119d565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156112035761120361119d565b604052919050565b80518015158114610e8f575f80fd5b5f6040828403121561122a575f80fd5b6112326111b1565b61123b8361120b565b8152602083015160208201528091505092915050565b5f60208284031215611261575f80fd5b5051919050565b5f60208284031215611278575f80fd5b813561128381610e6d565b9392505050565b5f806040838503121561129b575f80fd5b8235915060208084013567ffffffffffffffff808211156112ba575f80fd5b818601915086601f8301126112cd575f80fd5b8135818111156112df576112df61119d565b6112f1601f8201601f191685016111da565b91508082528784828501011115611306575f80fd5b80848401858401375f848284010152508093505050509250929050565b5f67ffffffffffffffff82111561133c5761133c61119d565b5060051b60200190565b5f6020808385031215611357575f80fd5b825167ffffffffffffffff8082111561136e575f80fd5b818501915085601f830112611381575f80fd5b815161139461138f82611323565b6111da565b81815260059190911b830184019084810190888311156113b2575f80fd5b8585015b83811015611481578051858111156113cc575f80fd5b86016040818c03601f19018113156113e2575f80fd5b6113ea6111b1565b8983015181528183015188811115611400575f80fd5b8084019350508c603f840112611414575f80fd5b8983015161142461138f82611323565b81815260059190911b84018301908b8101908f831115611442575f80fd5b948401945b8286101561146c578551945061145c85610e6d565b848252948c0194908c0190611447565b838d01525050855250509186019186016113b6565b5098975050505050505050565b634e487b7160e01b5f52601160045260245ffd5b808201808211156114b5576114b561148e565b92915050565b634e487b7160e01b5f52603260045260245ffd5b80820281158282048414176114b5576114b561148e565b5f8261150057634e487b7160e01b5f52601260045260245ffd5b500490565b818103818111156114b5576114b561148e565b5f60408284031215611528575f80fd5b6115306111b1565b823561153b81610e6d565b81526020928301359281019290925250919050565b5f815180845260208085019450602084015f5b8381101561157f57815187529582019590820190600101611563565b509495945050505050565b5f5b838110156115a457818101518382015260200161158c565b50505f910152565b5f81518084526115c381602086016020860161158a565b601f01601f19169290920160200192915050565b5f82825180855260208086019550808260051b8401018186015f5b8481101561165657858303601f190189528151805160ff16845284810151858501526040808201516001600160a01b031690850152606090810151608091850182905290611642818601836115ac565b9a86019a94505050908301906001016115f2565b5090979650505050505050565b5f815180845260208085019450602084015f5b8381101561157f57815180516001600160a01b03168852838101518489015260408082015160ff908116918a0191909152606091820151169088015260809096019590820190600101611676565b6020808252825180516001600160a01b031683830152015160408201525f6020830151611707606084018280516001600160a01b03168252602090810151910152565b5060408301516101608060a0850152611724610180850183611550565b9150606085015160c0850152608085015160e085015260a0850151601f1961010081878603018188015261175885846115d7565b945060c0880151925081878603016101208801526117768584611663565b945060e088015161014088015280880151925050506117988286018215159052565b5090949350505050565b5f82516117b381846020870161158a565b9190910192915050565b5f602082840312156117cd575f80fd5b815161128381610e6d565b604080825283518282018190525f9190606090818501906020808901865b8381101561182c5761181c85835180516001600160a01b03168252602090810151910152565b93860193908201906001016117f6565b50508683038188015287518084528184019250600581901b840182018983015f5b8381101561191a57601f19878403018652815161016060ff825116855286820151878601528a8201516118ab8c87018280511515825260ff602082015116602083015260ff6040820151166040830152606081015160608301525050565b508982015160c081818801526080840151915060e0828189015260a085015192506118e26101008901846001600160a01b03169052565b908401516101208801529092015161014086018290529150611906818601836115ac565b97870197945050509084019060010161184d565b50909b9a5050505050505050505050565b6001600160a01b0386811682528515156020830152604082018590528316606082015260a0608082018190525f90611965908301846115ac565b979650505050505050565b5f8060408385031215611981575f80fd5b505080516020909101519092909150565b5f600160ff1b82016119a6576119a661148e565b505f0390565b5f602082840312156119bc575f80fd5b6112838261120b56fea264697066735822122089fb9defc3276e6c420297000275c12e27e502357f74a79719aa40e461dbdf7364736f6c63430008180033"
