"""fb_liq_rmm_gnosis：RealT RMM v3（Gnosis、Aave v3 型）の割れた借り手を、割り引きの預かり証を使って元手なしで清算する単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
根拠：notes/earners/2026-12-23-gnosis-rmm-discount-liquidation.md。
まねた相手（どれも元手なし・1 取引。係の契約 0x10497611ee6524d75fc45e3739f472f83e282ad5 はだれでも呼べる）：
  送り主 0x1e3a7ad5590c50b2d723c9808167bbe2044112fb：0x23a649545c9978aeec50dbfe5a046608c1118babc143bee637d22cd4d130200c（+52.16 USDC）・
    0x947ba72e31e882eac1b93d794ba624f0836b4dcb9d90354954f02c3b1cd89bfe（+14.90 USDC）
  送り主 0xdb913583a13d18ef8a0d6bd3e9a7ebf106c70ffa：0x837c3c1c07d0f639270ba8d65f523ccf9eafd2df05bf6a955938075c5e94ed81（+5.31 WXDAI）・
    0x169a3592c50a0f3c3ca3f203dfb2dc537631df71e0f6fcb9ddd4ad6a9eb4aa3a（+0.70 WXDAI）
しくみ：RMM は貸し出しが尽きていて、預かり証（armmXDAI・armmUSDC）は引き出せず、YAM の板で額面の 1〜2 割で売られている。割れた借り手の借金を返すと、
  その額だけ流動性が戻るので、同じ取引の中で預かり証を額面で引き出せる。受け取った不動産トークン（帳簿の値段の 1〜2 割で売れる）の売値が、
  預かり証の買値 ÷ 1.0998（清算のおまけ）を上回れば残る。不動産トークンは係から DEX のプールへ直接送られ、こちらは 1 度も持たない。
速さ：競わない。12-20 に取られるまでの約 25 日を 8 点で読むと、どの点でも上限 146〜255 ドルの機会が開いていた。だから 1 分ごとに見れば足りる。
やること：プールの残りと売り注文を読む → 借り手に関係ない上限を計算 → プラスなら、割れた借り手の持ち物から売るトークンを選ぶ → 本番と同じ calldata を eth_call
  （契約が無い間は state override）→ ガスを引いてプラスなら依頼を出す。1 回に 1 件だけ（次の回は減った後のプールで計算し直し、続きがあればすぐ出す）。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_rmm_gnosis"
CHAIN = "gnosis"
RELAY = "http://127.0.0.1:8545/paper/gnosis"

HELPER = "0x10497611ee6524d75fc45e3739f472f83e282ad5"        # 清算の係（代理の契約。中身 0x48a8411781b41b2232c6224ead7a1700b32e1880）
POOL = "0xfb9b496519fca8473fba1af0850b6b8f476bfdb3"          # RMM v3 の Pool
ORACLE = "0xb4ae809ad7ceb7e5b579dedd0de7c213ad5ab516"
YAM = "0xc759aa7f9dd9720a1502c104dae4f9852bb17c14"
VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"         # Balancer v2（12-23 に WXDAI 156,443 枚。手数料 0）
CURVE = "0x7f90122bf0700f9e7e1f688fe926940e8839f353"         # 0 番 WXDAI・1 番 USDC
FACTORY = "0x965769c9cea8a7667246058504dcdcdb1e2975a5"       # 不動産トークンの売り場（Uniswap v2 型）の工場。527 組のうち USDC の 431 組だけ使う
WXDAI, USDC = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d", "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83"
A_XDAI, A_USDC = "0x0ca4f5554dd9da6217d62d8df2816c82bba4157b", "0xed56f76e9cbc6a64b821e9c016eafbd3db5436d1"
A_RTW = "0xf3220cd8f66aeb86fc2a82502977eab4bfd2f647"
D_XDAI, D_USDC = "0x9908801df7902675c3fedd6fea0294d18d5d5d34", "0x69c731ae5f5356a779f44c355abb685d84e5e9e6"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DEBTS = {WXDAI: (A_XDAI, D_XDAI, 10 ** 18), USDC: (A_USDC, D_USDC, 10 ** 6)}
EARNERS = ("0x1e3a7ad5590c50b2d723c9808167bbe2044112fb", "0xdb913583a13d18ef8a0d6bd3e9a7ebf106c70ffa")
CASH = {WXDAI: 18}                                            # 利益の通貨

DRY_OWNER = "0x00000000000000000000000000000000000d0e01"
DRY_ADDR = "0x00000000000000000000000000000000000d0e02"
E18 = 10 ** 18
BONUS = 1.1                                                  # 清算のおまけ（受領書の比率 1.099837 ÷ 借金の値段 0.99985）
V2_KEEP = 0.997
MAX_LEGS = 18                                                # 相手は 20 種類で 1,269 万ガス。1 取引の上限 1,677 万より下に収める
MAX_USERS = 25                                               # 持ち物を読む借り手の数（借金の多い順）
TRY_USERS = 6                                                # 1 回に試算する案の数
TRY_AGAIN_SEC = 300                                          # 12-27：だめだった案を列の後ろに置く長さ
MIN_NET_USD, MIN_BOUND_USD = 0.05, 0.10
SIM_GAS, GAS_FALLBACK = 16_000_000, 13_000_000
READ_GAS, READ_GAS_MIN = 30_000_000, 16_000_000      # まとめ読みに付けるガス
CHUNK, ACC_CHUNK = 350, 10                                   # getUserAccountData は 1 人 約 250 万ガス（持ち物の合計を数えるため）
SETUP_SEC, ACC_SEC, BASKET_SEC, OFFER_SEC = 6 * 3600, 1800, 900, 1800
RESEND_BLOCKS = 60                                           # 約 5 分
GAP_TRIES = 5                                                # 12-27：読めなかった注文の番号を聞く回数（消えた注文と区別が付かないので、ここで終わり）
LOG_CHUNK = 2000
MAX_PRICE = 400_000                                          # 額面の 4 割より高い売り注文は見ない
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


JOB = "(address,address,address,uint256,uint256,uint256,(uint256,uint256,uint256)[],(address,uint256,address)[])"
S_TAKE = sel(f"take({JOB},uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_TOKENS, S_PRICE, S_BASKET = bytes.fromhex("4aeff5e2"), bytes.fromhex("c59670d7"), sel("getAllTokenBalancesOfUser(address)")
S_RES, S_SHOW, S_ACC, S_BAL = sel("getReserves()"), sel("showOffer(uint256)"), sel("getUserAccountData(address)"), sel("balanceOf(address)")
T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
ACC_MAX, COVER_PAD = 400, 2e-6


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


REVERTS = {sel("SwapShort(uint256,uint256)"): "sim_revert_swap", sel("NotEnoughProfit(uint256,uint256)"): "sim_negative",
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route"}


def classify(e):
    """試算の取り消し → 理由コード。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] in REVERTS:
        return REVERTS[d[:4]]
    return "sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def tag(b):
    return b if isinstance(b, str) else hex(b)


def word(i):
    return i.to_bytes(32, "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def addr(b, k=0):
    return "0x" + b[32 * k + 12:32 * k + 32].hex()


def multi(calls, block="latest", chunk=CHUNK):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。"""
    out = []
    for k in range(0, len(calls), chunk):
        out += _multi_part(calls[k:k + chunk], block, READ_GAS)
    return out


def _multi_part(part, block, gas):
    """12-23：Gnosis の 1 ブロックのガスは 1,700 万。READ_GAS（3,000 万）を「Block gas limit exceeded」で断る提供元に当たると、
    その回の見張りが丸ごと落ちていた（326 回中 5 回）。断られたら半分ずつ、上限の内の READ_GAS_MIN で読み直す（1 件あたりのガスは減らない）。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in part]])
    try:
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(gas)}, tag(block)], 40)
    except RpcError as e:
        if len(part) > 1 and "gas limit" in str(e).lower():
            h = (len(part) + 1) // 2
            return _multi_part(part[:h], block, READ_GAS_MIN) + _multi_part(part[h:], block, READ_GAS_MIN)
        raise
    return [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def setup(state, block="latest"):
    """売れるトークン → [プール, 帳簿の値段（ドル）]。USDC の組だけ。"""
    raw = bytes.fromhex(rpc("eth_call", [{"to": HELPER, "data": "0x" + S_TOKENS.hex()}, tag(block)], 30)[2:])
    toks = [a.lower() for a in decode(["address[]"], raw)[0]]
    r = multi([(HELPER, S_PRICE + pad(t)) for t in toks] + [(FACTORY, sel("getPair(address,address)") + pad(t) + pad(USDC)) for t in toks], block)
    n = len(toks)
    m = {t: [addr(r[n + i]), num(r[i]) / 1e8] for i, t in enumerate(toks) if len(r[i]) >= 32 and len(r[n + i]) >= 32 and num(r[i]) and num(r[n + i])}
    if len(m) < 50:
        raise RuntimeError("トークンの一覧が読めない")
    state.update({"tokens": m, "setup_t": time.time()})


def reserves(state, block="latest"):
    """トークン → (USDC の残り（ドル）, トークンの残り（枚）, 帳簿の値段, プール)。"""
    ts = list(state["tokens"])
    out = {}
    for t, x in zip(ts, multi([(state["tokens"][t][0], S_RES) for t in ts], block)):
        if len(x) >= 64:
            u, k = (num(x), num(x, 1)) if USDC < t else (num(x, 1), num(x))
            if u > 10 ** 6 and k > 10 ** 12:
                out[t] = (u / 1e6, k / 1e18, state["tokens"][t][1], state["tokens"][t][0])
    if not out:
        raise RuntimeError("プールが読めない")
    return out


def offers_now(ids, block="latest"):
    """だれでも買える USDC 建ての売り注文 → {返す通貨: [(値段 6 桁, id, 量 raw)]} 安い順。"""
    out = {WXDAI: [], USDC: []}
    for i, x in zip(ids, multi([(YAM, S_SHOW + word(i)) for i in ids], block)):
        if len(x) < 192 or addr(x, 1) != USDC or num(x, 3):          # 買い手が決まっている注文は外す
            continue
        for d, (atok, _, unit) in DEBTS.items():
            if addr(x) == atok and num(x, 5) > unit // 2 and 0 < num(x, 4) <= MAX_PRICE:
                out[d].append((num(x, 4), i, num(x, 5)))
    return {d: sorted(v) for d, v in out.items()}


def more_offers(state, res, head):
    """新しい売り注文の番号を足す（YAM の番号は 1 つずつ増える）。見つかるまで先を読む。"""
    top = state.setdefault("offer_top", OFFER_TOP)
    gaps = state.get("offer_gaps") or {}                     # 12-27：{読めなかった番号: 回数}。前は最大の番号まで読んだことにして、二度と聞かなかった
    ids = [int(i) for i in gaps] + list(range(top + 1, top + 201))
    r = multi([(YAM, S_SHOW + word(i)) for i in ids])
    live = [i for i, x in zip(ids, r) if len(x) >= 192 and num(x)]
    known = state.setdefault("offers", list(OFFERS))
    for i, x in zip(ids, r):
        if len(x) >= 192 and addr(x) in (A_XDAI, A_USDC) and addr(x, 1) == USDC and i not in known:
            known.append(i)
    if live:
        state["offer_top"] = max(top, *live)
    state["offer_gaps"] = {str(i): gaps.get(str(i), 0) + 1 for i, x in zip(ids, r) if len(x) < 192 and i < state["offer_top"] and gaps.get(str(i), 0) < GAP_TRIES - 1}
    res["offer_top"] = state["offer_top"]


def accounts(state, block="latest"):
    """割れている借り手 [[番地, 借金 WXDAI raw, 借金 USDC raw, 健全度]]。借金の多い順。"""
    d = multi([(t, S_BAL + pad(u)) for t in (D_XDAI, D_USDC) for u in USERS], block)
    n = len(USERS)
    rows = [(u, num(d[i]), num(d[n + i])) for i, u in enumerate(USERS) if d[i] and d[n + i]]
    rows = sorted((r for r in rows if r[1] / 1e18 + r[2] / 1e6 > 50), key=lambda r: -(r[1] / 1e18 + r[2] / 1e6))[:ACC_MAX]
    a = multi([(POOL, S_ACC + pad(r[0])) for r in rows], block, ACC_CHUNK)
    out = [[*r, num(x, 5) / 1e18] for r, x in zip(rows, a) if len(x) >= 192 and num(x, 5) < E18]
    state.update({"unhealthy": out, "acc_t": time.time(), "indebted": len(rows)})


def basket(user, block="latest"):
    raw = bytes.fromhex(rpc("eth_call", [{"to": HELPER, "data": "0x" + (S_BASKET + pad(user)).hex()}, tag(block)], 30)[2:])
    t, a = decode(["address[]", "uint256[]"], raw)
    return {x.lower(): int(n) for x, n in zip(t, a) if n}


# ---------- 案 ----------

def curve_at(m, res_, have=None):
    """売値 ÷ 帳簿の値段 が m に下がるまで各プールで売る → [(トークン, 枚数, 受け取る USDC, 帳簿の額)]。have は借り手の持ち物（raw）。"""
    rows = []
    for t, (u, k, pr, _) in res_.items():
        if have is not None and t not in have:
            continue
        x = (math.sqrt(u * V2_KEEP * k / (m * pr)) - k) / V2_KEEP
        if have is not None:
            x = min(x, have[t] / 1e18 * 0.999)
        if x * pr > 0.5:                                     # 帳簿で 50 セント未満の売りは入れない（ガスの無駄）
            rows.append((t, x, u * V2_KEEP * x / (k + V2_KEEP * x), x * pr))
    return rows


def pay(book, amount):
    """預かり証を amount（ドル）買う → (払う USDC, [(id, 値段, 量ドル)])。足りなければ None。"""
    got, cost = [], 0.0
    for p, i, a in book:
        z = min(a, amount)
        if z > 0:
            got.append((i, p, z))
            cost += z * p / 1e6
            amount -= z
        if amount <= 1e-9:
            return cost, got
    return None


def best_plan(res_, book, debt_price, have=None, cap=1e18, legs=10 ** 9):
    """売る深さ m を変えて、純益（ドル、ガスの前）がいちばん大きい案。book は [(値段, id, 量ドル)]。"""
    best = None
    if not book:
        return None
    for j in range(100):
        m = 0.35 * 0.98 ** j
        if m * BONUS < book[0][0] / 1e6 * 0.98:
            break
        rows = sorted(curve_at(m, res_, have), key=lambda r: -(r[2] - m * r[3]))[:legs]
        rows.sort(key=lambda r: r[0])                        # 係は番地の昇順でないと断る（重なりを見つけるため）
        while have is not None and rows and rows[-1][1] * 1.03 > have[rows[-1][0]] / 1e18:
            rows.pop()                                       # 最後の 1 種類は契約が 2% 多く書く。持ち物に余りが無いものは最後に置けない
        nominal = sum(r[3] for r in rows)
        cover = nominal / (BONUS * debt_price)
        if not rows or cover > cap:
            if rows:
                break
            continue
        p = pay(book, cover)
        if p is None:
            break
        gain = sum(r[2] for r in rows) - p[0]
        if best is None or gain > best["gain"]:
            best = {"gain": gain, "cover": cover, "nominal": nominal, "rows": rows, "cost": p[0], "offers": p[1], "m": m}
    return best


def usd_book(offers, d):
    # 残りを 10 万分の 1 だけ少なく見る：返す額は 100 万分の 2 多めに丸めるので、使い切る計画だと足りなくなる
    return [(p, i, a / DEBTS[d][2] * (1 - 1e-5)) for p, i, a in offers[d]]


def job_of(plan, d, user, res_, offers):
    """案 → 契約に渡す Job。返す額は、受け取る帳簿の額にちょうど届くように 1 粒ずつ上に丸める。"""
    unit = DEBTS[d][2]
    cover = int(plan["cover"] * (1 + COVER_PAD) * unit) + 1
    need, offs = cover - 10, []                              # プールの現金は返した額しか無いことが多い。契約が最大 8 粒増やしても超えないようにする
    left = {i: a - 10 for _, i, a in offers[d]}               # 契約が丸めに合わせて最大 8 粒増やす分を空けておく
    for i, p, _ in plan["offers"]:                           # 安い順に、注文の残りいっぱいまで。丸めの分は最後の注文が受ける
        a = min(need, left[i])
        if a > 0:
            offs.append((i, p, a))
            need -= a
    spend = sum(p * a // unit + 1 for _, p, a in offs)
    usdc = spend + (cover if d == USDC else 0)
    to_usdc = int(usdc * 1.002 + 10 ** 4) * 10 ** 12
    flash = to_usdc + (cover if d == WXDAI else 0) + 10 ** 16
    legs = [(t, int(x * 1e18), res_[t][3]) for t, x, _, _ in plan["rows"]]
    return (d, DEBTS[d][0], user, cover, flash, to_usdc, offs, legs)


def take_data(job, min_profit):
    return S_TAKE + encode([JOB, "uint256"], [job, min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（番地は slot 0〜8）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    slots = (DRY_OWNER, VAULT, HELPER, POOL, YAM, CURVE, WXDAI, USDC, A_RTW)
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(i): w(a) for i, a in enumerate(slots)}}}


def simulate(job, gas_price, block="latest"):
    """本番と同じ形で動かす → 記録の行。取り消しは例外のまま。xDAI は 1 ドルと数える。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(job, 0).hex()}
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 40), 16)
    row = {"user": job[2], "debt": "WXDAI" if job[0] == WXDAI else "USDC", "cover": round(job[3] / DEBTS[job[0]][2], 2), "legs": len(job[7]), "profit_raw": profit}
    try:
        gas = int(rpc("eth_estimateGas", [tx, tag(block), dry_override()], 40), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price
    row.update({"gas": gas, "cost_raw": cost, "gas_usd": round(cost / E18, 5), "net_usd": round((profit - cost) / E18, 4)})
    return row


def min_profit_for(row):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    return min(max(row["profit_raw"] // 2, row["cost_raw"] * 3 // 2), row["profit_raw"])


def cap_of(row, d):
    """1 回に返せる額（ドル）。健全度 0.95 より上は借金の半分まで（Aave v3 の決まり。大きい借金だけ）、下は全部。"""
    debt = row[1] / 1e18 if d == WXDAI else row[2] / 1e6
    return debt * (0.5 if row[3] > 0.95 else 1.0) * 0.99


def plans_for(state, res_, offers, prices, block="latest"):
    """割れた借り手ごとの案 [(見込み, 返す通貨, 借り手, 案)]。見込みの多い順。"""
    out = []
    now = time.time()
    cache = state.setdefault("baskets", {})
    for row in state["unhealthy"][:MAX_USERS]:
        b = cache.get(row[0])
        if not b or now - b["t"] > BASKET_SEC:
            b = cache[row[0]] = {"t": now, "have": {t: str(n) for t, n in basket(row[0], block).items()}}
        have = {t: int(n) for t, n in b["have"].items()}
        for d in DEBTS:
            p = best_plan(res_, usd_book(offers, d), prices[d], have, cap_of(row, d), MAX_LEGS)
            if p and p["gain"] > MIN_NET_USD:
                out.append((p["gain"], d, row[0], p))
    return sorted(out, key=lambda x: -x[0])


# ---------- 相手と見比べる ----------

def study(state, res, head):
    """係を通った清算を読み、先に見えていたか（race）を残す。
    12-27：前は、昔の黒字の記録が 1 件でも残っていれば勝ちにしていた。続いている機会は RESEND_BLOCKS ごとに依頼を出し直すので、その 2 倍より古い記録は終わった機会。
    勝ち＝同じ借り手・同じ借金の通貨の依頼を出していた時だけ。割り引きはどの借り手でも使えるので、別の借り手の依頼だけなら同じ機会か決められない（unknown）。"""
    tip = head - 1
    state.setdefault("fwd", max(0, tip - 700))
    frm, to = state["fwd"], min(tip, state["fwd"] + LOG_CHUNK - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL, "topics": [T_LIQ]}], 30) or []
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "logs:" + str(e)[:120])
        return
    state["fwd"] = to + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for lg in logs:
        d, blk = bytes.fromhex(lg["data"][2:]), int(lg["blockNumber"], 16)
        debt = "0x" + lg["topics"][2][-40:]
        if addr(d, 2) != HELPER or debt not in DEBTS:
            continue
        seen = [e for e in state.get("episodes", []) if e["block"] < blk <= e["block"] + 2 * RESEND_BLOCKS]
        same = any(e["user"] == "0x" + lg["topics"][3][-40:].lower() and e.get("debt", debt) == debt for e in seen)
        race = "won_race" if same else "lost_race" if state["first_block"] < blk and not seen else "unknown"
        cum[race] += 1
        if race == "lost_race":
            fail(res, "race_lost")
        state["takes"] = (state.get("takes") or [])[-19:] + [{"block": blk, "tx": lg["transactionHash"], "user": "0x" + lg["topics"][3][-40:],
                                                             "cover": round(num(d) / DEBTS[debt][2], 2), "race": race}]


# ---------- 1 回 ----------

def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if t0 - state.get("setup_t", 0) > SETUP_SEC:
        setup(state)
    if t0 - state.get("offer_t", 0) > OFFER_SEC:
        more_offers(state, res, head)
        state["offer_t"] = t0
    pools = reserves(state)
    offers = offers_now(state["offers"])
    r = multi([(ORACLE, sel("getAssetPrice(address)") + pad(d)) for d in DEBTS])
    if any(len(x) < 32 or not num(x) for x in r):
        raise RuntimeError("借金の値段が読めない")
    prices = {d: num(x) / 1e8 for d, x in zip(DEBTS, r)}
    # 借り手に関係ない上限。これが小さければ、重い読み取り（健全度・持ち物）をしない
    bound = {d: best_plan(pools, usd_book(offers, d), prices[d]) for d in DEBTS}
    top = max((b["gain"] for b in bound.values() if b), default=0.0)
    ratio = max(u * V2_KEEP / k / pr for u, k, pr, _ in pools.values())
    res.update({"head": head, "pools": len(pools), "offers_live": sum(len(v) for v in offers.values()), "bound_usd": round(top, 3),
                "cheapest": {("WXDAI" if d == WXDAI else "USDC"): [[p / 1e6, i, round(a / DEBTS[d][2], 1)] for p, i, a in v[:2]] for d, v in offers.items()},
                "top_ratio": round(ratio, 4), "offer_needed": round(ratio * BONUS, 4)})
    eps = state.setdefault("episodes", [])
    if top < MIN_BOUND_USD:
        fail(res, "no_opportunity")
        state["episodes"] = [e for e in eps if head - e["block"] < 20000][-40:]
    else:
        if t0 - state.get("acc_t", 0) > ACC_SEC:
            accounts(state)
        ps = plans_for(state, pools, offers, prices)
        gas_price = int(rpc("eth_gasPrice", []), 16)
        res.update({"opportunities": 1, "unhealthy": len(state["unhealthy"]), "plans": len(ps)})
        if not ps:
            fail(res, "no_route")
        # 12-27：だめだった案は 5 分だけ列の後ろへ（上の TRY_USERS 件が取り消され続けると、次の案に順番が来なかった）
        tried = state["tried"] = {k: t for k, t in state.get("tried", {}).items() if t0 - t < TRY_AGAIN_SEC}
        ps.sort(key=lambda p: (tried.get(p[2] + p[1], 0), -p[0]))
        for gain, d, user, plan in ps[:TRY_USERS]:
            job = job_of(plan, d, user, pools, offers)
            try:
                row = simulate(job, gas_price)
            except RpcError as e:
                fail(res, classify(e), f"{user[:10]} {str(e)[:120]}")
                if classify(e).startswith("sim_"):
                    tried[user + d] = t0
                continue
            row["plan_usd"] = round(gain, 3)
            res["candidate"] = row
            if row["net_usd"] < MIN_NET_USD:
                fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
                tried[user + d] = t0
                continue
            res["sim_positive_now"] = 1
            last = eps[-1] if eps else None
            # 上限が 2 割以上減った＝1 件目が通ったか、だれかに取られた。同じ機会の出し直しではないので、待たずに残りを出す
            moved = last is not None and top < 0.8 * last["bound"]
            if last is None or moved or head - last["block"] >= RESEND_BLOCKS or row["net_usd"] > 1.1 * last["net_usd"]:
                res["intents"] = [{"chain": CHAIN, "why": f"RMM の清算 {user[:10]} 純益 {row['net_usd']:.2f} ドル",
                                   "data": "0x" + take_data(job, min_profit_for(row)).hex()}]
                # 開きっぱなしの同じ機会を何度も足さない：前より小さい・同じ額なら数えない
                if last is None or moved or head - last["block"] > 5000 or row["net_usd"] > 1.1 * last["net_usd"]:
                    res.update({"sim_positive_step": 1, "positive": 1, "est_net_usd": row["net_usd"]})
                eps.append({"block": head, "user": user, "debt": d, "net_usd": row["net_usd"], "bound": top})
                del eps[:-40]                                # 12-27：開いたままの間も増え続けないように
            break
    study(state, res, head)
    res.update({"race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "last_episodes": eps[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 借金が 100 ドルより多い借り手（12-23 に Borrow の全記録 32,000,000〜49,934,000 から集めた 3,021 人のうち。新しい借り入れは 44,500,000 より後に 1 件も無い）
_USERS = (
    "309ccbc93c8211c7dabfffb2fa96aaa78f9c79107a3c35f91c472e83dcdae5c81b87cd983345488b4b4759c59d003a126abda7f2e1a16fa7dc4f0b295f7b30c41f68c12018e0ca64bf8a57e3bef454f6"
    "89344efa2d9953accd3e907eab27b33542ed9e25529f288298fe949c9c5c3323554c782db5021ed04a07008d6e66c7d32cecb8fcb433d5e3e9386d951b4c9373eb6d9e06f22152cfb778ec1d419ff6ad"
    "80e73dad726d8df6c22c679b4c09fa74a6bacbf37ca24d4443ff5298d9a1729622a116b712a58a56567776815c06e452f940ade39a129f74f502d4e637225e4b5a830ac8f6829562bbd5e622c063f155"
    "7d284d1950693a8d1f600b2c60e8bf40ab341028a1f0da6d8c3480ad43d6755d2b5f8721f9680fb49d41eccedd6911c60c523d528a326f0dc2b59f4ed7260631eb8751c74ab3d407274dff030d140b10"
    "d325b1dfb97285692b4efbe3fb98f19688cfc3e7397c030249514d52b96eaa9cd9d49877d3ff93705245f9ff617d2c687ac1fb0237d17a576c9ecc42578580f3cc58c3d1121b1079558e44ceb2528287"
    "cbcdca647cfda9283992193604f8718a910b42fc3a662f787168e8d856e801c75449876f4da9208a9356cf2924606b7d46d5460a99944eb825fcd94acf24ea3a6d7cbd4aeaf4fea6447e7071ba7173cc"
    "65f80893c4f177882281f654c386e058f8e10df4bc00346212a9eb88b0348922ce919d0bd4d3f4b2f3ec5e9442ec438892113f98491e0f7317c6f0883f0627532929063da3f60c13e8548fe05f798653"
    "35a5b48d079b48febe6da662b66f5d1c80ef0a456c85cbf6807cbe59830e8270bfd8701c72348585e12a24fc8c091db93eb86538f019386ae6429c47f6426847a83e8f2ee85ba396e121d3f5dd098a7d"
    "02f8b9a2eb2942e3fba992ea9a9fca3b2338b59c3be7f32e568482bd0c5b842c7ddaf6946636fd861754352eacb753327fec2d4f48f0fb36b672c5e014d11ba84fad36daeab5f9460e18c663af383484"
    "393cdc3d341faedfe8ece9f31aa2a7c9e1fcbada7474cfa75e6174495a08874a7d987e1c9fb30467287fa9676a6779d10e1bdbc0a85393826f5e96eb83cfa4979ca7ed7877e46797b5f5b04bef0f7824"
    "1f34fb4e5c7015ddabc68bfaf6447696987f34d981913465f6f82a194078d73858e6ec54a898f4aab44ec16db4edbdc6068fcdd458f66bb90430989f4dd57b2dbfbfadbdff109f3914db377d5add414b"
    "f223e8b4fba1b320f18c0cdb83dea975b4c46507fab6944fad5d03b7afd49dfb192676fd52b858508715ed9c7e21c0f1c897bea94a3b38896d0a0bb523998a294374e654d8517a7f1120d76ebda3c216"
    "2a822eeef109a4986bd096c9d72b19c10fb86fdbe4563f026cf9510e3aee5fe4127a37b348df64deffa9da7cc98f3e99ed6dc560e9f1702514baa26d15ed1e0c61ca2fbb98b0ad2f6ed549fe0ee175c7"
    "582a87a4c6676cb429098451e3080de8d036613d818854b363b90791a9ebc29e2f9c7f1055ee5a4dd3b2656abf824fb402e47bb6d09f42e90f2c5898ef1fa0b5705f68b38582e227d3259ae8d12a8b4a"
    "5e58dda796c8a6ae08a55497b57c68262979ec5e4f7fc849d1f26fdd9ec8fd4a5380348a32a06b3d587fbe613c3cc991455f0ea531ff6006c0b8fd518952bda8446e2cbf79116cc9f244468ddaf1b75e"
    "7b16e50c512fae33e992223c464ad82d8b3680fc3e55a0997fc8e175ee9358764e443c7952b69afa690cb599054c54670522186edc231e9a8da202ac0d8e5fbea504308da0017fb10e53dd546d57e50d"
    "68ab2ebb00757d6e38a8414c69f768c48dcd516a90a1ee87f042d29ea1f74fffd60da0ed7e8904ef3c63f894b4aefce537d1cfa79d77c86e996fe810efbede18f7cb65dd2cdfbda3de8fa6dc3c8aa46a"
    "f5e635fc3c795c11ae6b58e38828cdf962845ac6a3c373757d15563eb97fae18701bc2cea0bfe85524629cea734a84aba57436a4cb2e35d1450b378adeefd2d85292d24e5cb8849f9bac45ac0ea9e5f7"
    "7a0744f7eba675c324f2be9169f9ede23db613ecc28e23e7d7d6cc0c9c6f08146c71e7d168cae45a17108acdccca5cdeda3c27170b8943b716b497a20ecf7674afac3d704444b8a55654e7e8d8df4a2f"
    "0e3085c3ed7b3e7f03780bf4230772e8e0f2e44128f95aef0a7e91928de7e8c45b35a2142f33de2d23e8d8839371f2446f75d2794f221a818df6809e3a847ea5664dd10f274dbec729db421e63effdbf"
    "83b05f16fe69383b31bb98b872ee6bc36fd8a982192cc33005abed10e1a6be7017eafe67e316a497de145f934f7e0f30f412a33a69cd089f57cec3b82c78b7f84fee10ef06d8709fd14dc87c7db92c23"
    "989402c98604dc5c2abd8b09e490982af9ed083b65dd1da49d64896a8315f61a143de97c6e401f5eb22b1413faffa7cc893dcc02769a4678aae5469a762697d463d053ad1f9a28a5f9ef439a7e35202f"
    "412a25d4bc1c30c41d5e1923c6e87b69198efc4905260148aeb62196e07c3dfb82c2d3af85e151a96b17b40421a6a0a02ca167a76b63a890ebfa4c9a0edefa91e99da1eddd1372c1743a63b1595fc413"
    "e04c8646b191097cf0d5d84a96ebc1ee586ac9450c265f581a488e58c090bb64ae8eaf631befd6d36f83e1449939e8acede2d10ec5c3841875ded32d78c3b4957248b4285b76d2ad1deb7ab203b044b8"
    "f3f6bbdde34d3455eecbc18b3ede35bc70741a74e506ac2211455856733b98913bb9605137180eacb25cf54c4d3e8f740832ece7dfeb82967a54a5edcf1d4fcb4a2e7617973c75b414b7498f742a88f3"
    "2b830fee19ca0c224423be23615e2a1f2570518cb3179a80b3a4eff0b04ee12c31ddc9a3557b33c7decfce6476a66bf8cb1a9f3005ce5496363a99de4c0869ee014f9d2856117483e23573538240cdbf"
    "47fa99634053d32e17ca0b58ee6c7299ce2430e74c47418afbbe3d4f671de8c45cea08a9219942dbc738dc8a6db82dcd5385ee50fb60253aa4ce52d23ab7ba39572107d926821d3b4a605fe95f42ab59"
    "ca543f90a221dac783490bfee4a1173ae07547c2debf9819d47f7c87edf0b7306d88f7eb677cd5de1beba25d86fce53c6bdb028d2bf71abdc9b6a9cee6918074016dbc921456b046720c37570138d111"
    "30dad3bd539ad01b0937afdb107b3529aca4a63ac3bded0e690b1da7690c99d252aaa17e6efe56ab9eb799b5f9882c2b4d13e9936189326bc1f7f8cf1c4f553fc8696cdae3cf041053fbcfdfabfba38a"
    "73a7984c3379aeedf004bc21bf2d614a2584b48fd00b55519d1b937e249d3871308de8cc1facd1b797e7634be705079ad6769904b1babd82960df8515f107aef405073fe2f5960106c79528b7f0936b3"
    "2e0a6b4be7b15c2ea0fee76e5522bf58134899049909ed64dab1a1127ec5abad5d58d1014fa8870c9e3e0e63dc0e02420ea0c57af094ac6da424240e22eba6016ddc96af673600f8f3bd26a59fc3d95d"
    "a85205ad0674e691cfc1cf9890da46e86b547f69078641df99b074b85e88ff5710cab584f171a83ac839cbcb7bff9c4e07e98f1c83467a67bde56ae8609940d67ea1b4f904115419c76a6c23f80e558d"
    "46426750dc069953b3d78979fd5743c28d8f75966fa6df919b430d34ccf5fad300176c91b326838cea4ce8dc963a8a7020f2d3d2e871fb206a33f032f5f238648716edcb86d03f5b0fa574c55cb7c50c"
    "b60ede3585a9cbb0294c2dd5c72e5dd46af771393a1d58ec934943c246e49617e0ec3b151e1696383fcd7d814b53cd5e558195ea7da28e500bd6542e540a623c7ed0c09e1b3916a83d93f2f59d44ea89"
    "299499b416473799ba962b83a63738c29ca8da7c513e32cd93293624bcabe0cdc26f6f1e557ab07828aeda0cd55d04c69a15506299dc3d124cf210e15aa8adc3555f43a355c9121580017c2979306982"
    "700993f6d85418edf97e60ae675da6280aae3a4989774212594bd2436eeda801904f74cc2b5e098e49da2e1c7d99624218714edf21a6e6dc51ea7356c747e1bf4933bf8220592b054f8030e5b24c2cf5"
    "9fc3e513ef3d159c8d0fb76f83d90f43d9b14f20fed4e71f92fd8423e485ef9dbb0207e98a9d2461b1cfc8779198275217834c18e7e0b2b3b4c0dbc883f0db1ae769f8bb18c16c4dd65df7f805178a53"
    "1593b1a5c5942aa49af1ae1ccf3d7def33a0d0116b99983b90f71f89274456ec506a0ca5799e2cb1465deb3a85476fe4e8a1e7d0d77a37683457e270aa4909a157497eab2451653d95df7125838f852d"
    "d7d5930138b84e11e0289507b0d727ffe7748dff9c8a7d90155ee178ade1b66e0d6b72c4d252447f49d9da08a95929769d9581ea2857243fc8c0b948283afbb54475c5b6989d3bbbc3fb0bcec4689c18"
    "1e03354c10e96404219c2fbf81a1da6c503f496a686fd5913058933091842ebb505938a18d87021c4d13c400787974aff670f30e29ac3d212a03b4189902bcb8e1e4f621c2744c1dcf7948cad60e2614"
    "a5ff6238d718846a6f5decec9493cd1ac23e9faab999041bbad79e8435286da3a56231e92e98f71a059c9b6797886239a8841411785bfadf8097fa91393c3dbc07dc94f7a65ced7aa4e5a8f16f4bd9f4"
    "3430ca3c8078907ad4688a3a71f8979e948541a90e0dae11e97dd583c64d8916be8fc22fc55dbcdd1b4fd1fd2ee9fbc64bb42d261671baa1d17fe62fa7a6fd4970e83b20650d583ecb793eb3d2b1424a"
    "113cba83ac955d525ba8569f8d16763d37ff1532f31c5f876f92dbccd4906678c07a6f3fdf0516231880ca36c0aa10453e7aa784ae7b9436e56fb4bc76aef1b123af2c587578bb1de95414ce04c7bc78"
    "c73fa64469f65d5de909f571c3ce8912ac65afc498e14e0d410b3c60c471bbdf4419d8a23afbd568296fb7be365498cde47079c302e82a82721953d62c51d23d8891e1d841ae97e2a48fd61f8388cf40"
    "b93d1796f6c0aecb95808c15d52209bdcccd01dfe65fd22fe226932f9cace5c317d2ec48a790efd5e93c39ac12dc5af5bc4f961e48fa5c6c42be70a513f6fa4102d74f40219c026f747af4bda3e13b20"
    "2f72e45ab17d8aa5cf553a17dd2ac04bc47e8c9367acb18841c6dedeed005dcd388f8e663517e1d05d61521648d008f1f4fad05947f9094524f6206d0d4aea37f783f9a178c1abbc9d5874f2ef8d019b"
    "a5111ef840c786360449756aae0221ba75275923c6a82e72156a11a2e1634633af5e4517b451f0d9a0b343ab316cbd95075a8d9797732733de845852731078e20eccc345b4ff7a0cd638258e6c6dcb6f"
    "87a631f9fed2b4d40ce095d1bc70e62cebb517a2da00d216b987358cb167a11ef5304f5ae961bd65f1899eae6ec77749fa9884484f9655d295bbf17adf7d0d3d199706f5b937d6763174a2c73fa75b00"
    "bc68d79a27c74fed9bcd9be2a4972513e690d89045330780349d7d10225450a5cefe9f5bc2d0e2a3671e3e50682234909a3958ac00a3fa0f557522833aa597f32de7c532af0f238da736fb7fe371cc47"
    "b5e0089637f616602530c8f1d92dd7d9e1ac991f6501c208c21efe2291397c5ac4fe6709ce218726109a49601cd83840aaff6a7cb2d852cf7016f166c8e0e41603f2435ab91e4f01153a6d2236c17332"
    "116652732b19f7db6ee3b1d3075e87400ebd981deee6cc586302f2dfbe0a6e419a9d26d1631c1e1214ccd6fb7c6d5693969f38c8ef5c08d77d260ce48d3dc4351bb7a06d60da2cfb7587ac12297ebb02"
    "f444ca29cd4644a9b376009a5ea718e81dc284493677e663e112d041880f723125fd1238cdef5acf6d03cbc95172c140cbcd06d16f6c8c29e322c14e241bdfe2e9ba80101bab8e9bd340611d2ca1989f"
    "1914424f0228a8f6e6d902c86795d2b9b883101a25bd0b0fa0e0b20ac3b4fefc1edb63d2426a48a3436481f90719f176582a00c213f7a5241e386d9fb5f61afc77e4d3a7c89788252e8d4e25bdf0d38c"
    "7960ff2d2ef33b233734007baa0d7d36a7e8aac726450a1cf100f86f56b2228da6f7105907718628744f559ea9bf1f904b578c631fa34b49a9924b2701c51aa0ee555b8f6bb6358f9042ac6fb55c9780"
    "cf4ac8789af3712830904d8975ecb3edddcc0057c75ae506aaa6eeab4618129dce0d4a59688dd0608960e09de818875906353eb024c0be7fb66b9fd324578aae2d117168a8405be8d3d9416d94f2a01d"
    "cb36f26a4448df6e5109948606ca1a276eaff82749f195c0a07d84a38e92aa4f3db978aa4b96d2e5e18e9032bed9e83557a4326b5ba7471b349287061ad8bb75df755f3528917c63b3eb21df1383abf2"
    "dac6ef4aa951dba90d7a2804fff62513b55a293a026b98bdc3740268a2d0d4c5e5d76007faa9d13cc26007ee18a80f6cd4dae5334e3477bd9319a05081396fa062dff8d04ea27ae6b18c81a2b0b98c93"
    "d2d8afbe3825eda9b6a1ae2433423424e6efe8613a72aedc16e9b974101465ad8a22d46430f080cafa81de7a424717e97957299c729ca197e807b93666d765b2942ee17e0fb98dff9b81d0b3175d8a38"
    "15b4a69668b4dbdf3f06ea47533e372692ab8c45aba9a1fcecaba3cc75a6904fe5693116905e86758f89e1d7804a7c680ecb850fe94bfa71034ee63f422656736146dc4042cde0b297f2d5f4477b4355"
    "556e541a384c7d1adc08c5f3c765a0e16f571c54f44646a6660b1cd479b3a2e6d866243e25667731804d432fbd3a0fdf5e7d515cb1057546076af932cf7828bdb7a804f028262d580795883c07d9c5d9"
    "4a0d5319665a5eb094f841af9ce0a34bd38794127378319a4607ffadc23ffe437e1c27838e88ed5a638b96241b1aee6e1c8439408f6d87fef305c33cb576a35bed3132d8844830f1160d57c7f079567c"
    "e14d3f62168c56fa27f2a67c2161c0e53b84d4e49cd435ec62ddf0fae144760fae06167fde3fed2ed02f699407640e4834b084328049c6e0d7c3da676b444ffbe5e193c2dae385238b6383d18bcf085b"
    "c86fd697acede31828ccb48f697b8d21f572003c8cfe5a51984e64a9d9e6860d622ea5aa517d98967969613e975c5c7ea361b3a769f1be6338a2d270aaa516c814e06b8d5c2cf1214be5cba309f7018a"
    "67fa72ad0789bb05ba12e80926674105515085de400f8775ef109434d1c86285b9d402ddec629e1c5fcb6d8a2015aa5ca88af0ed8f10c08018f7793574df48e65a15053a59e18d69cc29c3b47b7a70f7"
    "6414615e1e3de2518dd1ada5c9b0d1015262acce245702b4e131f9625606ab5f6f53db9b9e58acb54d204fdeb7685a214d05223dc6b359ec0000ec2fb35ef466fed1e7e7986bd442e2f362ddce0a2a78"
    "b6a20c7d77a9a4ce1e552256060acc5a9465409fde3927d8fc3919978b7daa838cddd113cc2d45e9b88cf3dcbb1d2a227646020bf74d070c74b6ef7147cf08d8b13285e0efceddbc6914a2048cb0c0a8"
    "027939a7e28873cb74e670efeafe1d40646bc38045821032eae4d961e5f977611e4cee31255efc1cef5668da056ea0a5ef13cde9fb934d42eb0068478f4561b799870bbc39e0c7d3e9938eb039186364"
    "68089dc9b1648b3a5ec487c676dff15eb13363fc6c6d64e35d0503918c225237294b10aff5daca821a7be67d350c8bd2eb1b82eec35b9e14b5d032f66c446906ac551cbb24e8704725ea1dd3552a8feb"
    "47bc127cfa1fba111468c6db2975a2f6ef59e51300213221fa458f995d2131127369694494f49b792f65adb31e66989aa885b313ba0a1f50745a2928f6c42a8b4bcd2a07aebcf127cf8358158740ff91"
    "6a82d3466ed5a7ed765d25bd5c12c945394681e8e6da2b4f4145621de0a9ff832b92a1ff23c2a9beddbd30d5ce5477d460dba9295727f8d9332ad3552ae214e9704f002a3e876ac37027d017cc83a6dc"
    "87e3008a7ab0473c39c3f4ccbbd0b548be6f0964c1f466b79bd98fb0b14a9504eaae0b41acb2ab82b04886a2a998e48691eb7710417282c9b55fc5a632c89a5f2147347eda137472ccc3e439d45c83e6"
    "7dd180f21ed4e95d97ac3ad5a36537a757737cc9e86cd3c133cc32d75d793fa8834a2bac14d4ad3b5806692234b843e13d9f26b2969a3ee8dc523e8cba58de7298847e813d27a2cfa3f2860166eae080"
    "28fec6139912fc3f82a5445ea2d5f42bcbc4e576393b6a3ca1b28db826397888364472c124b9c2d275b67f2edf149272b1455d0b23349e1e429411f1875f0b529958f4164a3d9d19487c6ecf202ca4cd"
    "c481f22e83d649709d37bdcb06292212eca122595d79341fe59b96648255161cf044edd6b6926627fec6c5fb3d42ab3e0255bf1faf9cd9607bfd831108b5171153676e74fb18fc4111963c3b7b7dec72"
    "3909899a6eb22a59890de400241fb74389a680bd3100853912fd80e29f98ffb11dab3b7ee9309bcc4358043cf06c0932d018ce7382aa7098219c4236939ba4ffbc1bde711a0d18c6601cb39a95f1782f"
    "53143d37caa2cf41177b8d66e0125731a1247af783f371045561fb72e0d89b50358ca4ad0ea114e1fcb4d9475d6f67fe9d71623990df96b8422102822ba7f536ff0a4a043c2f3c25163f0384681657e8"
    "78cee9cafe05a719c899e03d546ccf1c02902ca70c3a7a4a898963ca38b12d61c321207f336f9e047574d83fbe377fa576de766f0b69b0c81d6f94665dc26836d20912d78d9374687bc521d902134730"
    "653448aba086eac11e870d7aa5db701021226d2602ada6421935a732bd1c5194f572a5e0882b91710912be808a718a4f354e96e69153c693a38be878fd917189ab75927645f47cfd693709d7f40dff9e"
    "db126a9ce6f0f44e540ae9897ed0b0c81e459b778580bf46b3a3edbd2ba461fb0fb6f61884ea705ea0463d9133f97968f30ef5e761ecbde587ddd918caf36f597cac4f9263cf09518d6163ed661eadb1"
    "89c1c22f57b241bb011af7a5312b8703f1ac09ffccb02e7cbfa20f05391190b219cfdd84a7688d4747ea27a43a9b04e9f2610ccb752364ba07f1de1a0027421f6d7de989d98e3808bf678eb2f7aa4029"
    "a17d72ffa7ffaeae3818ade917794c3f1f7cea9f4a656714c617d75a75c6e0023ac8898bd831d298592ad14d86f4b3f51a95e78032ff01d9e3ed3c8c119149d46d24a85b9fa26857120fa5b27dbad405"
    "e4cd1b289f2e0ee0241d97c198755d95a6c696ab7c08ba4de1a01f6355ab83919beb445df5a8148a17136cfce5a828384067558ecca4e3edce0c19755c77aafb5329d5914187d8996f680a97ba7c0cf0"
    "30d164b246261f99478944ff8f0179681491e82af68f4bb5a245722941303463a63232fe0e2f44ba1c7d54e4372ed552e8e75f4e8bcdda3bc4a6458194ccd7b44629c7a32be8e85646dd673f3e1d8b8a"
    "2b353aa943ac9d73c23666e0dc2207504262460ed0899b73399d4176d997b93fdb2f898a8e84c99023ebc4a0bb8b4606f8e4a6914be0fa64fa5165f61b9a3364c2133bd586191190f8698b950fbba89e"
    "6f8f2f6a93a7fa6c6b7d85ff6cae21ab53ed122d50f4c4e6eb311b5c57a2d38a675bdf3595723954b40b7891b4a58238f0b55b6c37563eec7978ff52a4a22753ecb2f3da4927f94f46e111dcc78c6a66"
    "eee61c89c4e1f2a20afb8df89ca9555c23e83ff4f9273328197e00ee830903d17cc9c6dc55af3986121eda3aff0144d4acdad596236b2f886623ffb30ba1b91a66cb2e95badef87bf29c913b70b1d4dc"
    "bbddb397e813d49738c5f1aa32422ed4b615a7989877d680e76683cf26f9b9623da90d85becf71a63bd047b6bd542e57af986a923a3c5c469ba5e4b94eb5b3ebf7c595dd2c7cb4e1cdd94713b2246512"
    "15630f70b116c0a0ed73e1d7233cedc94e926b496dea4bea7d5d2cf0909af8e6d7daf822a17d2af1680e8a4757d25071a70f894d7f456e9e7698b915c9c67fe2fc121c624fbe6c302028a9e64df30eab"
    "2e5b991dd88474debdafe25ebbb73c541a15702d5a61083e7de417c0485863579e8ee31e3268f43b871a1969886b99edbdd55ee404e9261fc662d84a051aacd36a5455f870607a79495400031b51cabe"
    "aefc078511685445117e0e2aa8248736b46123ebb5dcfecd797ff190cb12062acf66075e641599ad407671679ed359bbc361ac9c8e27599ee65ad7615dd59fc29e30ace2457fb7dca70abb22c1501fae"
    "6bd3ce51869af22822cee386fb9104d0219d60bb88c8618f7f61312652a7674f60dfd3d946aa5686e14d5a4561fe658f09a7172bcc8cc49273e559de137a58b6fff04aac7dd39b39d415619719cfa4d7"
    "740886920db9d8d24d1574d643551ea4266b404e63f692da3871d1a5270169c83094faca4d6f28d795653d567a0972a79542aa6104bf5711a6976fc614b29bc11e778be2564c34e2c79b2ed2cea7869c"
    "51982482c9070b20a30ef3385aaa1a97e6ea45837f0c5940221cd5b16c374e18591172d7fc6048d28aa5cb7981ab42f8864e807811f27a6a6986f0cf49c9e7169a3f69c8121698f451ed9da9121a5f4a"
    "dab9d7d06ca60a4452e990430332371633917b57759e9214c0fef769a8809072d58362496100a9b27d3183818b6844685e6536a15960670e2275b102e72379b527824a8bdf07ec8a162d1e0eeb673ee6"
    "efd44f3afff029516f96eeec70d38151d2eecb4ab96787991afd8447ad00ebca393773cb362e2620b2890ce7c4a3af1616c660c94b35a1bdb5c250d5ba2157f02954ebb778a9ea492365aad67c3eafa7"
    "6a38a2e7272ff8dc75a772d2f267b82919deec1c1f78f44f0b8d32fa723b6be46c16157abbf9949a60658664cb920e46ca4a2e66631f561b83222b6b232eb5eb3424cb49869bb8ee0bbbc3cf1b31045f"
    "5aa060103a4eba3012cc36c990cd9259a20cfc1727ad2d01bf6c99c3537857a1f015259b45eeec41c1df19261f05573e7fa7e7cf4921409a5f1979b6ad7da77c8979007485be1f0f703af3df0ea11ee9"
    "20f9e776b2cbb82b3ecc7a3b7f246f7ceff00c5ece462148c5dc644085667fb4dcf67722b505d320485da8389394a71d73e1773fbd7b72de31e196258f04826edc7a6a4fc60a58b440af155b2ea40856"
    "52a98dd1e8231081d965537dfef8bc469a84ae996d25f21d2b07f7b76dc009295e4f241ec1e2ee640ea77053abbd3a32bd2718c4c69a028734336748610682afc7156f0fd8c6a0c2e6f905a7a2ebef6a"
    "c44766dfd5385fe3dd6e80380f1e586ca6968640621b6599eab921e157b8853df98094d4a1e6823ff2755f45f991b15ad0329e82a7171c795e89b6e2db84d767d81bc5daac4176267b3489d3fc7a67c7"
    "42486783f68ee3fd7b6459ca79bad86233fa02bd4347023ca473e5457afbb5372e6d26397595649e3cb42b30b1fa2afebf05025c934777b9230933c9ae699e2c6e4ac9e4d486a5777f4f4ad0b69c9602"
    "6f87d7a2d782cc3e313db48bc42feb5a5a6ef634980500ad17b25282fbc32804c557d5283f8eb91acf43716d782b676d8afcd60932c6dbf38ca5b29e3f7f547ea4045126e4a5d4be16f0b2b3fda85c73"
    "87c230d76eee112dca848a0773a20bf2806e55c3f1e56aa7772f24b9f405c630fed53c416153f3e993c159763bc90e89808427adbd50077a711afd9cbf562c3ef5e92f91357bd0fa689a3b4a0fa23c91"
    "8767b0a6b4cd0211d6ac60dbd3741a515779f4d8cb5e301c687c4d07b4b8b51bdbe6e12cce3734a8c06cc745796f0665c2d660524b970acb3512301a449cf971e365d2b980efdb9302f76c752221772f"
    "d2efc72ea0ae33a5a6bb98763cca121922350582cfb7ab914c8b93391cb5b2ba95fa7239e1ee2bbcb46625990ce4b33b476584f9a4245f826d69192740e514fe59b344eb8a39e0c5534b0baca6066777"
    "b8f04f0d6ada5b3807f4313493e748aa4b509621044e0020dedaa9efcbdc45c853028c55786bb7ce56f4a265d87d14a1b65680cf6c618012c62d0320eda089739e7110819e680896a1edf752f2532fb0"
    "e7582bbd1373f6b00ea266913a9087b25af6480e1261c92bae3c437851afa3bca25d6471e8520258a9c883ce38a8895f06f4ad4cc61eddc302ad125d70ebab2ccf5db23607bb5c4224b17a5354b1db3f"
    "4badf5bb218c2de027b7a01c66d394766e0a719adfc5752381108973c6c1571da5e70089f7abc3431bca3e8c3e0b452c0d03d6f1fa58f500fc3c66f6b5bbfc9135cc807c070456b90847bbb21d488543"
    "517c1f8397b9eb242aed5e7ebdbbcaa1561c42249cac807a66f0238bcc6e4f2abfeb3a8ee3f928a2c0b86ab7eadc50faaa7e6481fc14f937c0262881cb51a631b72c1a0b0d8d58475afee94080d298a0"
    "becc27d2c6b93a4e62c00dc718a1dfd313c4b2c7ce15923666fe8bfa84e9518b0f4a3512a55ac2debed58fa67bd966a40460b42f065dcccb0fd4fe4f696abcecf3f3201041b91d70ef7efe16a9ab85d6"
    "712b6ece8e488d48f54782a6fe0f59aefdef12c5d286d9952b42db19f9de390ff4d5f90ac12e973c8bda633090984788ab728854fcbafc78f3138ef3ee507ed4c4fa4d85217294898bd0beb97d65be86"
    "12f88fc405c25004802ff792629a6de4dd73955f7bf1615711cc60b6bdebee17bda6a637462018be2cf9010a1a46e492520739a46c8dd384f2ef7d8fcea9840b4a174a4cec71a0915b36c1be7338da64"
    "e65457705a064b54ef7b30ee9ff1017651968060d3c2ddb0e67ddb1864c17dc1176a95bc4a30709c75c7d93716445b52b24397c12937a217e46e51fe719c89b84435dfbaf00b54988cfc3237ae0b258d"
    "ae0eb55205d806950bd6b0c3837e24531fb88fdca22b8d5639de3f8a9dc863dd145ccb4e5fb1c285b3e7e79cea7958c4b05ca6a39acae2d814bc2542010afb8548a5d1a3a3d62f58ca0a5a1329974206"
    "fdbf19846ddcccd60e259bd6676651cc937e9e3bd7bdfde1740a3de8f2ff71e618d2c52e8c2e6a45d8226bcb13aaeb5e21ce1d9b68590c1170f2927a6ec01d7cfaa40b2c41a635e8bd41d4dec41bd8e2"
    "fd7f396f15b98c8572724c92f2be621c6b4919665c7e96e9bccaeec2b9fab1754ccf7461e2a265943a6c0a1c17724cd438c169fa5c0011339990f7909d015d749c900187f81b9adde88872519347bcb6"
    "cef0ab4c6a69c7581b01fc3ab1f594763def27d045ff68490044fbcfe6b0ffc778a242c87241c81b61bd15ac751256dda58f7ab138869969c867da827a043e12a14c1d6d4c394b582aa49391d9d4250c"
    "82d6e598a431f56ad5c016d5a8a4629ddbbed1419b552909d8d09abdc2ee0fd7851e827111786a9fb218db17f8ff5bbd18fc33d6095c08486e4d20f300ccc1effe6b4a80f0e7b59c188564bd8bdf70d2"
    "78fa031984bfc6ee99638dbc2ffb8d57a9ada5255a7563939460fa362830aa28f5c4b10b5bae6a04a614f74de9bf66fc321faeb9ffd04f23bf6fea8e2676e6311cb3b183d989e8a3372d4ee0d3159839"
    "30ec66ebb7f1f6bbe59f4128c9cf5abed981e28fa16f7c0b42473cc873adff90a75af902255c83d0657d416bdb20008a0ee5aacdde543b026ef1f96b2345b31dab3990e3cb4dd9ec1f86e2432248ad10"
    "1f3c751305bfe169d4e734cc3b7e98e67d2fd06a7c0091c8888d5527e9540ef4e0af4dab9e5696c2cb45cc01932bfeb99f0cb2ee68aa94309d5eb19ba4ee5b321a511bb974303a7b6e7c1a9b401d0593"
    "da36640eac2966c78dad1fedaf3ffa339a225e532131461adadaeceae73f44e67327ee012901ccf7b0384c2064afd12355b942460855c6551a81063c1608f144db4c5f398ef4af82a8b03a11f86b7a31"
    "18b33a407af74138b3efd5b84febcd8a7426bde9e3a721cc3ef911830f40b69b6e422aba005e522b4565e1d94c661909a52670f99289b697437416d0785a0c888ba81cca041870c31d29cb73863893ce"
    "a0813edefee70f0c6e48b5327877983232c01cefbe0d68729e0802a4cdab88e0eb2ad80dce1075717132b5edc9ee267c58d3562d3e621384b18da7f39e9424bfddaf402acccb306f4b0ef70489a94982"
    "497df2c02d0122e47bfc95221b4a7d1c93ba9158adaeaf61cd1b79be889785c1f0cc029a546d8002a9d293324dec5ebc3ac56f928d005cf4e0bdeb7ba02670786adfd5242c63808d73c06a7284483d5c"
    "a56a1e5aa28486aa82981019faca5d43b2ad1249a314566ed768dd82355099ca2246e1aee794d6bf66e31cd9638049d600438d0f59f167d1b44ba1db7d1bec06421bb69fcfbd4a9863c0aa08e084cf74"
    "f8f0ddf3a689d43fc1989e7ba764d5e82feec99dc5bad2abafa1293edd2d5bceeb8e2099a46a7001945b72f3de34c8293215103b8d57ba89922ac513f7499bcb71c80595449c90b17b42bc2956c1f785"
    "281abcd601a763ba7c8118af0b99e69c6d969f9250a782f704f952fd12e41f2df1f3fde70efef51e7e36c11fafe1c923a33656a8205bb6170c5c6f82ffe8e91411a8f3c7806cef787aa342280fdd930e"
    "8adf337c456d95b984373999dfd9e52e8d90f3ade7c7c42f624539323144db8022bcebe0a4d0a07bab7eed4971b3637c3df434b34a5a19fcd947e9711015985844503e0a651fa1dcdebe27266bfd034a"
    "bfea6689a81578b0e90b62a9306de7124037e6ed9ea43c07c878afd8d7d24b69ec54b96a0f5d2b6bb6152967dfdea39092f63b39931d2a80ab83ec8aaa7eccb54d0e82523bee084835aa7e241d8be164"
    "882dad8e29922ab48237beb605d70d04fa6488db8552fe19e6bd66ec0e2307f95e87a1a9a86fe49b49fcfec39bcc631c96eb221ca39621da38a8cde7b0b589eea191e6594bbf592dddc046bcb48c3957"
    "ae2e75b74e48eb601144a66311d0e21fd088b10e55712aa1e0d44f5e2017f358480890994c6802706eb89c657d1747c6cc45ee79f87b236a69fab0153c6c0ad57cccde8b4be955d57a63c42ceec529f9"
    "afc7d884a1a575821a9f272ebfc4577485237c611a7ca394e7a3cf4224a88fa9f5b8230ef3027b96cc0ab61bc5448585f0582f4a1cef9b40f19b57684502f28219bdd5e3530ffd12cd4abbe64901c095"
    "607c44c0d50111e2b8b235db1691e4cfef42080e743d7b30661d65b41960bf6b5d1bb93cf7972a737bee385d62a5bef9317c22c24268920842f71b756d0bbda04cf572c95ab2509571ee2f8a3442437f"
    "3634cfcd8be8c30251388c550426ebaffbda703129c63e01ad48728a0768bb575e3e2a5b867bd7de8725d152ee922a4847971ab0c92a0ede549a3fa3309d34937bb9cc5939489e4695ae082ac926ff60"
    "455d6bf31cce88a592b450554878d194d1afb37c3d43d235517f3bc40212e9fbc483b9cc72fb911fc00f812a858ddcae117245954fef8bb21250a5510344c4f9985c85877d284bea8ea3df13498af96c"
    "285381e658491e265c2e3f2113a479c0ba95f004e1d855a5e0cc4f8fd1e367c4a07e315cbc34dbf4e923871018856fce56363b0b1b65294f67776c219e13d85e73f4478bd1e6ef579900fba6005b7e4e"
    "cf62b75d534b3604c5f702d09ee43f1f840b51487228ec19bc2afd373763e6bdbff809cf6962ee3198b14f89e57cce69d8f04d2526b70c6202ae10ee8896fcbd6d57a7114e42a24bb85364eaf66efd47"
    "d32c9ec236919dc018f2545c8ec9c80fa3d9731adfc1256e1dbb03257b18b5448adf43aaf57c5e9bb2736e9cefafc7f3a504511df4140fb592623f8dc46b71831eb7399c3b57880325da911e83500130"
    "4bb3bfc9a9d963c74a54118b1eb6620fd1d2ffcac9478772653fc70f52e60c529aa9de99f4ef95e21fcecb6ca47061803a536b9f966e32424e8a4b5a00783eb176f3ae0148dd0b6d65a006f625ec3861"
    "ab91fbb77fe7fce4557303eb5c4adee7d6e48a664f495517020d0f0997c28e5e9e95a86b252001ab6bce47512f481e7ed22664479cef3094b30f716bcc944bfa22ff162ef856d65edee393da86616359"
    "4742faecc09ae023b742ec97749c808db64d068ebefe9d81dc4e9fac6fa469471e1a5c698a3ca6d1ee428c7ca4ea83ec9832be9027bfe0e5a61d96b6ef667dacf41b2944d9dba35f49dcad93b777a85b"
    "b015aa043166578cde38d92d356974e567c80ac31f4c1dd54665519e75f36d108d50eda3f1157860731355772aeeae3e77d43e7c09fd6768559a15268bef3de973fa2e075142ffd0f1a3818d0b0a150a"
    "45ed358cb13f2aa738bc1cec7d0bd8fd3745945e4dfda245817891f6d461fdd913fe9a49d50281ac662a28008a17b8499e208d9c79ec1c598de5682269c2f4e4cc1e6068e30151ac66a246576b8a17b9"
    "0910bdbe7abb67c409f9ddd87c14667b1b715e8b4b3111909c8b026988ec3dcd4e9ac3bfdf58c58bf26890b1a150050056f06a56b1b68648753450352c9396e9522595ca099913d494ec2abc475a3299"
    "9e441d58d83e31a3d39c244c37958cc0360e2ffec8011398a16b88d21c6964476a8328d419c86e1e3bcdb729082c4a935a06d82ca82d37dee83a5adbbd1d55fd49ef71d7b65c42a24caabbea2ce3318c"
    "c4e3612c2d0b771de615ba16a9af173e18afe4a7e43fffee241ea6bb2ec266fd498d31307ce1e2baa1641b3313f2ea8366bff2d40adf3034a82389d5397f7f0345c968722cb4c126968a7c91ff10dfdb"
    "e03284d32704e06258a53aefb88c7d4ee15eb7f58de4e42973c5b9eff76500253b12ac36c36c524c8dabaf9784bff097de160b1b6f0feea40683a5bd2cf910f3eff50679acc2d0f2638bec969c8cafa7"
    "1ef3b45919ddac8f25eb61c15e97ea7c120c2847840046e04d3cde31cae506e9b8a4b824b3bc336b2be90f5b6bc97e1ff69994f6d05545c9ace64424d7b7e194fffdedc54400262e4dcad60a781c4f21"
    "80149c06b5dfb8b693583607838840536c3baf10847edd116314b47e67570fdb819c1edeefe156decb5ce20fff85dc964c1eb1a2ad035efc8433b73f62fe2662a0c5fd2f764dd96aa52686ee3f601d4b"
    "129379a4eb447eb6e70ab015944258203d7d3e0d5b1c85fd36f02267094cd3af7225f4c9696c518be0ca75b042e125c22692914b7619db8727c2d94968c52828ee7450098986832f007f76ef9fe2d73e"
    "8dc5bbd620703e9e15ddafa882be2d82269326a2da672f6172a3f9c43921351d2f994ff00193db7e9cfb79a0e493aa9f66b45cf270f04717a5abde810a273ce47c4c5fbf3c45e1ca19769d9b47149d69"
    "a8e0cffdc74cff573b143b415585082274d374e7af58b6760539df0b97596640e64f34ab599c6335a59286c2d1ddbaf94ec0f0e55ca502c3aaad7c7070f5ce831030b7bd9283037f40c9aecc1aa21b50"
    "539dfe636d8ea473f093d3dc4881a80cc5fc7dffd6990b05cf40b10c7ccd0d4ad69559e0f0289b4ecdf14ba486d2225f38984d77b468506b9df6e4ac0647e95f515066400a4d8d4a13ac6e51643253c1"
    "ee5c6d660a83e086610f2c9ebb88a1de83a856f5e7c7feb93b49c2851a98d7ea479cf0146d533181b51aef7030e1cb6d9d1b2c7dddf1832592c3291932c01f6efdd6bb88e2b26637954fa0ee01841f2b"
    "95f0f5e9907bbea58bbfd3107b4aa8fefdc5685aa87c4c629035054d85b17c4fdc460286d9f1cf41dcf98e637315a9b05a8782474ee94e3e88393413a396bf8fb240a05bb49ea63e6f3467daae477d94"
    "11f7039ff72fc14e0d94acb8bc9b156834087dbdab152d2566f28b7613cb1cbce60f46a2157bfd27166ed9f7a56053c7c4e77cb0c91a9e46bbc5e8b0eac67300a2de89fa39443160965b146afccdb333"
    "0fcc29d4982a4ec4b1d2b45c381b876159c59729e10ca210ef0fbb2ab2ae1d0231e83d1bd6448e42debdc1a499760b72e70af109d149671d5d9545cbd77c2c6b45b7757432fb3fc17a9548c4bee35ebf"
    "799f5b8c1594de0d7b648a10b743c482919bcdd7fc8aaae35d7915ee9dc797488804f1e47e3f677d15c912b0d279dce4b4ab27ace2f706f49e3b6ef0aff32db6b8872cabe6fdf986f5dd03a3fd75419d"
    "559530a1fd0d0abfe6e7abb0663595ff9ee5513335d72b0e9110e41996c8432e8aba470f50c1ca9bd53a20c5618a9464d5ff92ae05ab6f974e0c7cdf9d2857c6b7fbc3130e31749a09c635993e0d1969"
    "60f8751a756afd68aa766e30a593992d512aa731bd964057f7f4ef55529295c4f9b7fd1aef9c8e05599b3f2298672313bd9117ed039e6733d6103dc438050f0b870dbc9a582cfd7380c05bb23b28bb00"
    "71b87504de580c5709b9c3b383374953086c7ba50ba3d3c8792842d39d65807acc16b2fae56ff80a17e8c0d23f3bf0286a1114ce2b9412d0b1021add4007488a45214bfb22e0f48dcc3dbbc41408698b"
    "4b0b77ab904286030fbd8f5cd784f19ec7f858856c2cecd61bc25f8fe08a6a775356e1d205036e3c7afa4d245fbad1f75a9aac8d87a3afd72e87c5a6d66e507883cdf2e29adf8a3c25cf8120c783de78"
    "b61f95dac661f168df474a9f77f2cf521062eece77f1894552a6336bd0fb2f0e904d30858f67cfa456f0d9828c89d9329fe7e259f8cf0b6a0ccd8f5b50d86ef70ebfe24c248431f9d6e1e30e68243963"
    "b9c1caf3f5c6b67af049315ad37e91feeb9f8c7ea99e123117129212a5f991cc63ecaeb8b57f4d9b58e4b1dc790101307a5dbe6266ba9abcffac1c75ef6d6c5c4a28c799814d6c41149994b1a21c1500"
    "1fe11c5b40c9dc5e4b35b768aedef73cbd4e43842f72fdd6ff5de0d6b9fbc643ed0dbcf8ca146f951fa02e36cb086f2a89adba718c65db7085d16756dd3f3e36947c975ac9bd09a50eeb4530af398f11"
    "3d253fa96fdb9d8482fec5a7e7b705fbc2dc2c807b8c40e0d75c6bca18049b8b4efd724f2d8dd50a5486e46111496aba283ca08a8237922fa068cbed3054334a25b03511652c0bfa180878927574bff2"
    "5dfed08b838534878ff9dfe7923c0f0ac75126c6b501adb1b6c0ea2b999046385e35b7659c04599db2a5e135892b92d8554dab9adc5291ee65a9957ba09c3c83f83cffc20de12534518360321aa90aed"
    "d09a97fb04629e211b42d9fe48d7c669c39e78e23777459a74591c539b7aee27943a78ab9e6e54f513f5f9a8e0d972b7c32935d0d1a9312bde31fed1abd7307d70877330ba052e30207429a63c7896d2"
    "9e0ab796d4774e7936c93aeca72c81a5dbc5e53d77ac83112d5cf8a7c305d56e7bee7eeabb41e12518020d2470278712cc7e29603eaf0612fc31fec5c5f6d9831ee51ce1de23bf8f6bf949c03a274fb4"
    "4a425d143c50b4bcac264807e5a5e1bba2260f0b24de08738fcbec05a5870293a8f21601ff083d1a1425194d64d0815b2092d8075eeb8bce4592830c61a3a6777aa228b7fc76af5bcd9ed39494311d5c"
    "595a69b5c8167bc4bf3ec89161f3f253bf94a7ce5c4a99a2c2e78be5b752752523cc97505b1c5493d462b533ba6e474c1f8a8338333dc48b9a13c16b7c7e492f78cbdc8755d6afae1f3423a84ff39cc8"
    "52a176c8f7412a7a39e8858921d87da1b6f6d6dc7f3031ec9f4557dd35db1e274320ffe07b9b9273b24cb26acd9e60cdcfd055685b9c2397675cf1af9c1d3166fb0e2d3a34cde1509acac9b72d5e79d7"
    "586f6a0b12d23b22baac06a5ab9a29ee3300d3d4cd9092328daaa6a1159ba0cfb468dc9bf44be59a1f696f1807ba17f42da14a28ff4c57748488077b1c9c64b51abbb7b3e7892402e03d030595e5b67d"
    "477796adfef179a50496c441660350819a3d46ca6d74220df2340933a7115a8fb27c3cb17ca24135f302c1bfc90403cd415088527592a55bfc2219b5e83aff61074123e1d86277e7be8ecd793d44f5f3"
    "05b68c1f474c2da6f21a44b7e7f88745af63bb8379051e756acf06c41ad4b6a194fa93f871c4a27027f27c3f391e2ea0a4980d45a26649d5ce46e25638a3f99380546f7827099cd8f0dc5892ba8e2427"
    "948dd6345141cd47d6a0f1dd31ae481ae9884e9f5aff7d7c0283a638818e49c7d81960e69e05bfcb0a788f008c9c920ee08eaf3c4e9a972f4c39a7ba019f750e5769460c2d27c4ba19ba3e6c6afef14d"
    "5c6609ec7baae061db29754b9a2ddebcabe9adf9a331a2e72b75176c36f4e878c99f3e0585f77dc5c432c20250b9c01f7e7b96a521d7b9bfb025c4f5d511d50b989ba9cc878f46356fd1d8d1d204d078"
    "82a76527856cf120461d7c97bd4c094b210979be7f7bd11aa03711964ceca974e70b57d7454795d1ee305d5a3cf6772cd8b619a0e90d539a47d46d6366e916ca9a8971254aae42f9b7d30398c9406849"
    "c00f009b3c232f66c5bef8e0f9823c0d70b1292433fb26cc632b66d8e1bbcb553f35dd227a3bc07b33403b240fe3e8420fc44ba9d9c338d6847c62210e685d9d00031db93b360c629d4d56aaa1f332ae"
    "e127e20cca5c02368a9aeef9baac8083e7c04dc4f79c5c09285535e8f5d0397e5007abf0d3843252d1077b002d1d8d8bffe41eb9d86680d5c32c0fa730e86097436753a687dcc1931e5efbaf114b5a4d"
    "866303fd90f4e78b302e76334f09f8ccbf6ca2bee22e12e56ec253c7b17d3758036d1f2f0ccd96640255c9d3850caca1152aeb20425c264787661692ca004067315bbb12800d9d6a4ca8d9a91d884d95"
    "4158b70c95e1b66c8be4c3a6ef265bfca391084d0f907e100ce1b8dc07b191ca53feb2cf7a477b9f8a38e56a6eb039c4000d0c92c1a1350fff0445ce0b848ba1306f08101f73b1cda84652e4368c556f"
    "3656acfd7eabc33cfe9fe9005093ae38feede5d874fe297bb55362f20416b00884a1f38414a0268ceffdb9d9e923f5075850d0ce1d80ca35beabd9e4e789c7e3f68b50325d2774ccefaa1ab1a5162d9d"
    "57da9dae6b4e87a1ec49c927e3edcff3579f81148ed88a5f4e01979044aac654cdb153ecd8e0b202abe0a0d19daf65f9990dddba63dbef0446133c3005e74a03af1b3c9ea1cd7569bffe2a26ed33b373"
    "f2a3ab3a4c6a87852b6af7ca02309d730b880efaaedbd2a9b7601dcaba42516c0eeb9a6c20dbaf7ce96739caa7cbf0f79a81ae7241d2123c4fa42be3fbbdb2dbd808b40380c929ec30ba6900a05f5364"
    "73266728905263509c4b8ca933fe1b68d808fc571e217bc9cb5393021080d3abc38dece37554ef7f2afe68343f1ce5933b82d783a727c041c119614ac9308110b7782cd23e5ab16bd12b72dd697e0a2e"
    "1041edac673be44e11c31761e035673506068969d9a98e6bde92b8c5f7329906f1692272c6591a907c6621549ba1157983b1c1220c1fe52f6d0f09f606edb5befdb76aee91575b5bf284ba498ed1ae5d"
    "66511c8db26f9d29ff46a34579059cfb54eae00e69bf547212a8e391185cd0a9bed3075ec0cb3d363f9283fd17ce14a2e1b3d138151651fc2660193b6aa2fd00a169e2629543f2d412d09d5c25647153"
    "5fba1070daa44062daf3abcaf2249849c63c47b69d109e3f6889f28d8a559bca9352086bfda03064adb27c7492aaaf737fd7e3c2abbd13b6696ae0b8875094dc0ddf541542da0c88da46f301c80e2295"
    "9bbc2b6cd21c24098fc34463c984f9ff8881f120d16673230895b5ff7f4e7cf488f7544491baa272e56c881e335acbcd66115e9796fd711fa933b96a34f1d87bf9d77c5181fffedde3468ffbbd209999"
    "7f449eb2f6540f206b00c9a2e3eba591dd3ddc39b6565012f957fbd6e7740f9c875f52add6698d5ad3a51090ed3d691cef24f0aca3bb481c8bd68fd189f9d798b485d0ad18a680adb674f1598bcd44c7"
    "162521663d6d8707d381d7af591672ba4d02ae22693b0f4f968464b44b2488777273190d82c3e50a7064f0182d44e3721c18942009fb87d08aba731480b8dc40665a3f00069fb8a40f954a13360cfbcd"
    "66951cdff5642440ff4b83370d43be53ca007e60f30fc383f33e87dd279da8ee2d839cc100c7ef1da295baed522a71e31658f7fb95cca0096fb9055067e24993007f6ecc55fa2a80da51e68f020d1ea6"
    "84498c1d61641b35ed7a64a1697789c3972c9be7d31e4fec942a86745f13f29bbb60154b0172f40e67017bebe2a4b8645b28f83d5d472618b35a1230b28c8dbc1ba680562aca0515ba10e4ba1b6f711a"
    "50d4a8c2ea224ec4d790d8bb385c267d3be0d1ebca7acfe78a7fcf8fc61ad489c8d73e1d8bbc6ad163cbe4ab8df8640ec461b1cad0c0c8247ece27a9c3b5f897f6d9ef46303bb081041c9f3f4268d715"
    "bf1a53e1f37a886c68557ed827889d3aa7ed2589799adc83d1e36b92fd7ec795b2d67896765385fc519a7abe5163aeb5f9e234935d135d38ad4fb473ef77929214b4ea8c8820573a463b54a0540f8d90"
    "e16d320e1b6d5bd3a53152810758fc3cfa1ecf1daddd6531658d82a81a977cc802ccd1656cc2dc633c1652ce17c3c5c68902e1ce1a11571542456205865bb26801cec099b97f2a4a05e2889ed692b7d0"
    "54c7b26238dd4dcb7813dfc2dbaad628244f9ba410ab05176ef2a82f3ade6023dab489f86e769dab790f3aebcf2571c63e4e4fa05beaa98313bfd39e514f4f1a43b4be787a906883b515a598df5532cd"
    "a2c2143faa1820bce552d40f27bd2e84fe4c77c37a1f8f7bef0ff44bb9ebc2e30949822781f5c5f3a678c7cf1330c226ec70799406e141209ada025dd8acbe7697e32bf44a3ecc096c3dbff0fe93a11f"
    "ee630cd2e857189a3c04c5d94593e1e0fbf2bb10250721d9206744f566d850c12a1d285eaf294667c6c336e3f1802a4c79ec850168f220c575a6f436b09e3f75403dcdccc4c7c209d07868fbbb7387ff"
    "2c9139d5ec9206bd779a71ecdb927c8cd42e9639dce89ec250f99297c29805062af2b725278700c1959f5ca312548fdd33ff1e9d620028c4f348de5a926fc21fe6d2bd18c7a25a596702b8be819969f0"
    "03a4360185edc7705d238e176693551d7099ad40017ad7fe3f06f454efb2e18dd5c9a2d96966ee839db0fe251f897f8ddbb9815e72b2ee3759427636fe822b472bcc7d9fc577152ba27ae711f95ffb02"
    "119fff62de2fae99c2db962982273cf07f4434e6daf2d6e79c1eb8efd3e64545ebf74464584263327d467fa305106f5a4859382fa4c778768128e9ad523ff8463990644adf29df6ba4452b6f63bd91a0"
    "abff60d1c03abb2b621bb2ceb0c85f079d383881ae0edf9fda3429409310179a17883a92a3b927fe272c00dcd14375e8b0a56748f5d0ddd996073017505cf7383ccd12a9c879f6a20fce12cb57b07869"
    "7233e0d88eb304ecd1156089e1d39bbdb122346334c8c9490cdab71f63709c81fe6e6c01e63e62b859ffdc0be27291e8141f8f7b0e7e6ce87b703432064e9dd19e02c6bddf471f0db6f50ce3625d6630"
    "bbb1f12f41d5bbe5bb1d71f358ddee520a56fd48a2c4102b48b43fcfb245b8295321327b01486d8f40331d59d754698ecbf744d2eac22885a57d225cf46ac972ef2a43801756cf85bf66ff8b64778e4f"
    "c96435a9de9f874ec0088b5841a33b7712cefdf26d6d136af0576415032e7860ff31d21dde2d5f02e00a973d3c29dd8837ed1bbceb5acd79dc3993382db17c48c72b6335043b89dff5217282a536c961"
    "1dc79eb47a762d96889a777dc06634e4f4a7e3265638860a2e1ea74466cdafc1f33c3595a5e637a3781119758a365fc7c4456ebe1fb9a6d79296a53b7d1fd3dd8e70f54fb753ff38fdbaeb6777a83310"
    "b1a0c2afe78355f6b04fcc295bc765b068dbc0cf4809a2d5dd74998582893a419f8547ac45c120f37a826cb04e88cf5f8edaa164f4f7fce33e1ee77abaa10068b05d87746c78266bdf6fed4cfa279c41"
    "a07dab9273fe521a55eaff0f00a89ba34a6e5811391d3be9a34c826418b17332feb5ae9f622299ce9cd88b42100e81fe49f33c50a8651003fb206d741b984624d1e6336236490a1374f33769e4fdb827"
    "28023b17b4e6fd62ee1118fede002267cf916442221c834fffdce12c5fb5e4a84818a12e0651b800f421514e125d16adf8f85885e52752bd895db5ed63ce9cd35ea9998addbd8209ef3268289aef8110"
    "90f08c663d3dd6e7beed6d7a0bb43780e7895eb525788be5c8d98ee47139d58c9793c1ff893e66d50acbbf418a0988fa06d8e556fd659b6db31a85a484d3517c4470e250aa883b1fb5df8e323ac4aa44"
    "f5dc8bb3fa5e216766ade5547bf22f91d3b16b05c2dde2d58ba13e3178de03f99eaf4fb20a6ab02b1443691efe99eb598710589457cde63b01e7c3367d04008eb4c670983e78f942383a735a132a0b84"
    "85b15c4b219cda9fc20fee30d03033bbace9482416522851034c666a819dbf39786d643304ea2c4c7d3623fde0715feffaf5b015535addfbffeb34eab2bfcc99d78d8f2c1b1a0052a14aebfdd25edce1"
    "7aeb9e932e2eca38bb65f953fa5c9f010c232a33bae1e501561d0d0b45cc2ff59c30f0e5e4749324ba79dbe5560f68da2cc0c5ed68e4ab1b7d95690ce350f5f03dda8275a247bc11d150f71c922146da"
    "c0ac05229893391a6c249077e905049890f91fd4cd06b251eea4cf9daf67d3e0ebcb9f4f4ba911890a4de625aa7624dd72cb09a41a6e52fce1993310dfbcd20078b4346c185dee24d143ad2f98956ac7"
    "cf05d24c452ecb7d3b9893d5db60ee1bf8befdd8d28ce9e3f390e9cf7ec217e195d96d03f127ddf1dbbf755b08e9fab37bb13ea9948873bff79c533d4460d9aa2bb3322acd5145de78c984eb67883f67"
    "45ec4b53730f2182f5ce106aa7f2b3c0086ba8472c8e886efbef71e1f7b5df85feade089742bc0632075f7ee24736f4ac5fe31c5df8f29c389cf6bac4803d65ebe1fe4bd30832dff852278529b63d6e8"
    "bb6b40ce8ae342585926d002f7197c46c1e3012ef52d3f0be52660f9e89287b71d3ffa1fc73c3794bab60b624412f5b35997366d7edb2add96883d77df37acd0bc4246e3913c5d5b9f76040a3a3d0a50"
    "24f8652ecd06eb733e8e801fb8b9657b7cd04dc34245fbf228968ce8813331ccc63c2b96f5805ff6327e5b28e3abb1c1fbf2ad06dfc94dfae726ff40e467bbdcba76c100ff668ac5649b999d665f6aae"
    "dc1c5a3d2173d6bcc0d6a62b7e94c00f88ddbae8ad6d1c6bbdac1f1890cd070a5372781062e267a9f2325289c257139d5ad0e1529a391baac2b91e39f1f7fa789d029e9666d177494f3f7fdc8165ba7c"
    "2844d8eb13c124f9cd29207807e26896fc9638ad44b1df0dbe6253212504ce0bb588bb5c628b6d85e42628ba3442198daf33189d88f703d1409487c4be842d45ef38f10979ff8331608ac4280fb6ab9b"
    "923d97e816e3ee4414465d15f7f7deb443f7d409e06efdbd6675bf43a753b89bfc5533038ef361c9d255fdaf771e900c8d96075342cfc47afd2f9c1324521902825ce358d53e1b778ee115c7082ff5ae"
    "af37e9be72f49cb40bcb2389f08a12f3c9f2cbb56b13783b9a743abe1c3fcae7d74760359352b8fd626399b21b897ddcccb3139f5a09cb5959c3203675a5897405746c0c592f9038357ee7c95bc6ae41"
    "cccd9a8d8ef7e377b2bb6c9399f4960ab125162153fec88ad530a7d8451505d9358651d0381f4f79a62494461dac28f27c80ec42897bd8e042805e15023a7542694132ac5438179aac2f893321e084fe"
    "dc879477c69121faf5b82b80aaad8028ae22a05efe85988bd636b9d3ab8e49d2b65d8583d7f53e71923177d1ae3086b3d62d72257391e7d84f9b5241b73440d04dc62b1a74ab229e6b5f744ba4cb2b9d"
    "39af3c98da81e63dff881754dbc3b8857695163536e52b8daef0d3283c9363d2b1abc9c273cc140cf117037c9e8b8883beaf639e34901a39c2cf709b09b9bd293537a538fbaf90823d518f80bc802423"
    "58c20084c7b26817620e08745aa0c907ecbad2f0855b7f84ac0d9f20a39a5536e7cd4b77ff6693f9e57d6fa6874d44df9d625b2aaf6e20da5aa06f947afce09e0ca96eea565e579e2dc321348cb780ed"
    "ec3a542394aee7dfacf3996caa03d12979b2d9957bd6c425cf7817086be2af22d324387c08ba9bcaae016961846c053938c8d4d67e133ca55d69d8b4a341d57041a5cdfcf27492bc18d5821e0e429ab8"
    "e9b55921c122e74099a433bcf18bc00122c351f183819a4389eda1a872bb67f5e55620b7ff568f3b9f02d30d68aae7afa57153ac402857af0679c0cacb9375d457b19117a70d7d996f6a1430f3b663e3"
    "77908571e4b99c10a242c3ab521ce8005389cabeee4974dd8e631991fcef1e402754d094430661ad73bc95db05cc8279e6b51c783732d8eaa46cb2d4a5ac5445e1e6bb2934db71ffb8a3c5c211c02a60"
    "ab905db9e9bb7ae14c355186f962e735f0da6b0b030df225e4beba45a696a442001d9a5f424d74f63319bf218284f6affdb66fefbc4e8f0940160fc51de6800d6c2d2430edee2b52c49dcf89dfb84374"
    "9566e3e6f55d4378243e55de8e037ee8e6e4de7eb7bb34990baa1197ec70bf8bb9c5cb01b3a315f28627453584da367a663adb51fe69bf3cf40a3fc81c02c317b98d80279d69c5379c9306a3865176f3"
    "2db8ed15bd824382480aefca090b363f418c49758d3cef890c14c91055828f8d644fd82d159c1f30ac0c0108605d445e5fad9e287f2532be8ab3e6b78099f3aae9957904149431e035186cdcd78e5a1c"
    "aff077824bd34036171c5362b0f88d379ece35880622c022a0b658ff0dfdd440e9150ef4a1f898966e9457e48198e24c04f99225a321badcaedf90cec474545a8e747f76599f1ac86cd453051e818d83"
    "8c6d2a0b184c1f4354af7a6ab46cce0ca4e2e0b951abe5f78003ed6d76116e931c14293724535535d134d16ab1439c8cf587ffce8a147d6d1f2df8039311d45341b284900711f9bc155ce2e381248c29"
    "d79726e1d7d1862ec6f91d299d9cbf11eabbccd579f37a3d42b19bca7a67c5a312aef3066619ae67a379e1ab403f4f153f6abe33abe9e6ffd8f32348e6ad6a584d57d786c46d161f7f55d5f3ad88bf90"
    "26167c0fe75367438bc7c1153729bb9068b3bc6553b4cdec7d4a3c14f91cc78579bd5ffe2f0d5d0723241c1edd20524952e742b44e47db1041f2ac6729c8c1ce9966567ad386098ff7d0c40078b249f1"
    "9cb14b501a95ae5aee3703bf88090acef82aca209effad0391081aca59b87ab44d4c6779aaaa8192680800f9e4a4bf3d61856beb12f58f0f62c992576bdc272e8ef3e0061c7bbffbb451256134890931"
    "edef834ab54645ec84c4834e98b92ca82c197c39622631a3e3977406c687702e3f03a524f5f373f7155bc77470af58dd0fd5582b4cb23fcf52e880c30b3a4221e9a282999735ca1c6bc04c315df34daa"
    "8aafdc35de7df70e3a08d279510804f052ec8ec7ea71aec54cdf9b4c59281a706efc8d66343200313d77c4e58c09e4804531c3799f41d887676495735a42ba924354f83f9d8cb1585a1bb0558e86d0df"
    "38ccc5dc85fb3549d0b6a15db7d128e7e7f2255a96825cacfec376962557f4ce97822c42fc98c8427aac2ded578cdf07e9434d67a342596e4a02789a9216a26d1f429940ebef71509353f1d51b268ac0"
    "84249c09150005e54a0afef7e40c3f210868803ecd2a0fec532fc05851fbd4fd39c1d8eb3d9d64c36636c7a69a2455d9827e0468b0e4002f95788e0f8ece2ae582951833ab6bb4f64ae475d849cf9a99"
    "273f84c05201d6e70920e26715c5be34433e7c1035b0f6fbe08a3c7a1e412a514e9e02f85d01c1a45f28acafd6c55d0cbbd870c00614bad60209371e36d02c96e6887353d467f1187507de6c0c39b5e1"
    "f9720d4749a20ae54021f72e400e7997608c566046cc1b14180bf10e76623a52eacee2db4198f3a725e2ec4c168f2abca2c705daa854ddc6873d1364ea6cc2340d16930da964e69e116a8e012fa75994"
    "2dc35877432724cac5653c1de01a8286fbbd7eed9fc2a25c15ac2bb036b9ca91217d08140c4cbf9c14982676c423f9be4f5f8fde68a64a23426af2a8d77a8489f97b65a3afae09b2342ccf7a94a3d431"
    "a2f8b8ced923fc93cfb44b5f4e684c5559fca908b4c8425a6a9ad8efaa355231f4879444aad1b9e40ea16ddcde45f133e94765bd05a33e013a3b67bc3e35856159463163d4062bb5fd07fdec37d73c44"
    "0d7400daf74ce49c30020440035eec1512b425428f832b3d1c844c4db53af3c5beb1c874e1a35bee5c8b70876406ceae7514dca466176e4658262057fe18605c61d7639959fc961531110f026f27efe6"
    "4271680ae172f4ab1e3bd69dfdef1e5666946ca83d39f97f2182870380a01c352cdb717b54d8f25623f7504f2edd95219cf64441cbc08ee624959682440e43f2f52848a182ef8c71afb5f5ad768400c1"
    "7a3b156666129c881a28d4b162f6c61db46989cd17d518736ee9341dcdc0a2498e013d33cfcdd080b92b9626220a5a282e55073f75e8754d08de68680f626ddd69cbc967ccf54921edce8727b8d30446"
    "b9024f8a7b684f1a589696d6b18f2eae59076e0516f14a9b4d551065d0ef19dbfd109cd6e0e5cf42147850ae94d07b1a22bb7ccb791ead3ac61cd68d072a68d6f6564e237475a5f36a35b6c69b03425c"
    "e1dcef6313e9776288cf4baec62daf552e6c1164d7ffdf8f40911b42be22d7932db1895c46b4a6a97135bb1b64d70d041adc6513b82aa727e21446988428ce9baa92b1e77eeb1cc99bbf05141926d005"
    "903d5af2e311d9cc30d57a65b609121404a1df5d55576ca9605a7d911b1eb1099daeb5d2e590cd71aa18ec3ed598ecebd066e8054312201165fd3271a005a9300bbe8110b65f1eed2aa7e01c60760140"
    "9882c42b9dd0981f622bfaab09b723f2ba29cc43f7e936e3b89ea6f2f59ee302bb5dfca2542c68cdd907e147d3095a4405e2adf2e2ba8defd2ba4b5485cde42dc6491dbb3306f783f14697b4fff8d87e"
    "bfbb35a2c47eeed83612f3fc36ff7ed30091f7ab85efd1b524af686789b41deef697516b9868c40ee2260712e61a7832d8b2ae59055d0fd7a28518e3479cf029e73c7c538756453d9f00c64f28a4540f"
    "645bc51d052197e443b4848509f06f8928387fa06235d536ab3293da6e88ac9237e9bc243ffcbd92d1b6c36b9f281fcfac5f6939fad7a13b26788af3b5b937c8ab9153622e25f50072dc323b69876a71"
    "8069217ca4d4da9232141748052fa9a97b883027336fb6e34467da3f24ac4cc10e34ceae506f46ba19cde19c8b1195379b654ef2d28adc880d6a989996c330b47a88eaa98826fef8345f3ffeadf82020"
    "0d1bb54dacbbca3c393cb68d1eb5b0695119a3c21b1ed976669f4b33f436e22cb9cd0e85b26be5a06b5e8a38debb1c02e9fe852c2986d78b52877eabe47263b1e75f798a7d1b46f41ada6f4379647e46"
    "5f69692b73262363331b3b4de784a7304d70f0268f65e14cac9effc38236484f6a5bf444b7e986e88927e8c5183b437426ac7648f73b33e5581bd2734150dd58e04ed3c1e163b06ad82b64c03f2126c3"
    "3f3994bb23c48204ddeb99aa6bf6dd275abf7a3f8c5a0ece9d51e6d65da925a05e31dc39b4631a19885d7ead62c81bf93b50e0c3824db98fbdb29b3eefbb992cee192c3958d4d093355f4a737a7f139e"
    "46b5e64e28835545cd363c9bee7bedcd2f0383cf441b20d6304286bf19827c85ed4999d8fadca930ef5a4561c21a3ef5ff8d9c08d8848fa0d55ae02f6060fb764b2806ad1ddf835a2a8f46b043f6f1c2"
    "a17d9d08b844367277975c6f8b975024c7ffc3fe92d489ac6cb108e8048c6b68c14ce52b721c9a4150122b0be75d133817df64daf690c8cdc40a299ea5ed8da239f400141427800da33b602a039f2254"
    "d74a0c3249ede744c42ba01226eb2c442ff497688ad75a910a5db6d4f1588de0d803b102dee7210034d3c5df548d0de4d2430beaf8e18fcdf576de4b9462660d36812de6228eb701c63b0fb1db045ae7"
    "07fc4720799e013d16e37b12a784f0e0960e6993d9ab0d534715f7846cac5bf2d613893b17a1a2d62a8281be9e49c53e3ea24609698baa6ba2a36a6a63475065f58cc0ffd01ab196bbbe1d51e101d7a6"
    "0c4b1d5e9a0e8b24374da89f7cbc4a25fa9e46cb7f832c4850449a81def11a646630fa689202f56186a1e5b9cfacc53613aee68756943f2ded33f690570edb15caa881b38b2e2ec7b744bcc6fb9ade2a"
    "02ca884e10a36b822c996a3339bdd21417a4d092188d8e7f9149a89d532bc36d1e056d325dbbb27bc08b53990b15467e60b108ac9c52d91eb446d9c4ad0e88b32993d99c1d292a435f83cdba1eff70b2"
    "35f37b3ef311f684edd24901af82311f516c228c6e2bc0e64e9d9133646b770cd16c2ddb352cc92b88223de90446addc7f5000e347df2b1902a820d3012e4b44a367996ad6659e1055a1c21a8fdfa150"
    "0294140ac06f619040257326f7dce71c56c94c27c3778a32fea41b5f4d3261222fbe91fc5199de04d13d0d1dc940f21cc481a5b230fb87ae7c6f5889ab72d3d9bcc4087607afe186ee8da15ecc66a9b8"
    "1aff351a742297513402635b72e252d05fd3fee14ba045f066215e24c91faed61d2460a62200a2fd94ae547efe9d91cb34e15cfbab2aea18ece6e6bc14bf3175c431dbfd7ba542ead4e320934900e4b6"
    "0b662f314237a218bc63c08546d293e00e6644ef1d7cb9968538f7e1e64eff5094d148dfed806f9e546527e6e4eb23bd94a1af68f8db2d8a0a7506f059a9e07303a6370bf6bee1b7c87ba5bced538551"
    "35d1573f4a657e8d78d86bf3ee081d61ace97f5e717b12ea9fcc915f809a6cdc6a81d68f45290ddcdf45d641b93e23ad7dc7d5a7f197c6ed30541610c2de7e2a5cf16549e5669c2407b8e085dedf4620"
    "3aa6b43dc5e1faaeaae6347ad01d0713cf64a9296cffa881460f500d320c540c2b28179bfd91616319ed5070906281da666b0dc3c1ee952b067f77dc2d1b2df650ac7a14ae091ed00930590d007bfc7d"
    "f45011cd95756c9097494c5bad11913e1db09edfc2539cf68de0431d7124782f5c5985cdef5596d81d890d7ce5022121bbfee53b4a6ec70f5d1fce24009e30e39439bce3fc44ee74353bb46657612f98"
    "ba4e769e2ce7e01e72a90b3d928d3520fbea33f11641b1f865487fbac474b690c8be2edb7d23ecbb7d679968190872708c4a5adaf51ca7af31b3a5ef6611d78ffc624a685d3e53932be1183dff9f56dc"
    "7cfb76c84d5b5812a547d78d334bbdbf4e49183ecaa701ab8e6a80de27819b42ec4c791441b5be7987a9c2a5a528381ec8cca57aa2b01ef183c4e1b70531d80ea05911f350d2366726ca4cf8af9c4c8f"
    "8a46e220b67146542e795078089cce51cff28c5d8f763c485e6668bd690b844942a8b576aea7cd7dc2238dea4f203456009fe4e7142fb9399c2860215bf5b01ca4f9c69f2b9977506176f401c93ce602"
    "e092201b1b8457d63bc6f837ac42a2e816d6d6b71bc91ad00c40dde565a055bbe39069b84868738e210dd9f402debc098959c51bc6e17ba66fe45d555e93b4a3dae1c982e0c85ce2024cc21369bc4a80"
    "5cb4db7c9f48a97115e8ada31d0e974f36d8fd495f52c4cc4c6f9126a0609746425624dc8afdecd847d95a0d789682d35a95db1d6dc07d0005e3b291c8e3d1a263830cb3af1717a9d20a12d4cb7bfa13"
    "dc88be83ab6d4a43a1e669bd77f062d19e3ecc1ad53ffa52503dbd720a5d18d83d884c7aa4759976e440a74c9ed1c41cef2a4d96b31b3b87f1a3903533a00a384975d24a2076298be0cd28ef27ce34b8"
    "87fbaf3df934bee74fb7fa6aa884d89c48b9cd27cb1c529dd30eda4ba54052631a42af266348a98355872bf9988297dd50f5b38d33e48691edf5a4c052e646884af227d51c86320b9898b2cd86b992a8"
    "26063d0a5bdba1d8d6c2380009450760519452c8fb96e0c2dcaff9d18cb876c26019040c50c242d37b9613b052fb4a69faa7556588f6474320c3d776fd3b3408ac39166a19af0c8f220d42e5b070adb5"
    "c4c9b7472e3de15f5c14ba3f1f2e5977933699846e5a3e0b57d01581bdfe79069519da398cc48d791af56f38c0011585b80efba1b2342803cf91804b98cff59485e9f28ecad9eb8d88e886abdea5c08d"
    "008277d1c495ad548617014330a86bbf61fd8b3e335b1c665b7d5b20385155bea32d5b6ad7244fc4e79e47e64d2a6245ed0fba7cd77bf56b523f11c05b53b6481a87cabb94567b627d683575217fca8a"
    "e70a320565901cb7353a32941bab2de1e4f285fdde5f0ab2c580cc4420dc0cec5bee19e1619263a3d7dc4f2038ef3529f2354c0d19957947574dfc20d795f515726dc819f857b356f698d259c3324961"
    "95864c38a0ada222efad8a9fd5db437d817585011377483e3be7f743206adbfd014c11e700c4a695f5c42a9f0d648d171c1cb9fb17c8da6eb25dc663ef0026550e8029f447c760b657eb2dc2221811bf"
    "de3da56cd1b70b998e29f6316c535c6f16544b183d3a3742b0a0b4e20bff4a08df59ee955f8a19a3ff3296d42b8091f4031d1a206739338f18c04b84f52250e2fc35b6a2b03b0b05b9832fa46ab20214"
    "cc520b939eef8cc9ef8ca10336a3e304c93e3e714b839e33728d03c55f7b8b345cdd28a5fe1782ea0dc8d2ffec2ab90dea562925fec5dc739ff4e037243da24ec4d943985fee082b39e7556d1cb84d9a"
    "78b1eac5f6804b7017083d5dcec98afeec9de6ed56affa87c32a40401dffa6b3822651d5f01216b6f06a2ec178a90860752fd975d1e25557e51d39adf4a8b9316073a5875dffca7cd535c3915f5dc77f"
    "fe0248c266fc8e2769567da1b3520bdc41832108dad352e44473a9704bdcddabc8bbaf6ffb9457789702c9093666a73287b7660e12b58231dcab922ceffebe67c95a965b2dae9965b606a1f2fe0c46f2"
    "14ad5590505d351d859134da7e3e40acedd8bd4e2c977aa9c3cae5d9cefbbf45bd5c210024721d1b1e1fcfb7b5642a60b7b4e7aa64194344492d0aad5d857676ccc84f88565e736ac8152674a7f972ef"
    "99395a09dfbc697aab745619b883f30d1ccbccc8a0bc5c2cc5bc1d05e920b04f13a2278c804d625f61bb8d8203e95703b00034f400d4a53beb7f8a0380cd11228bf3feae2e24431e6e4964ca74e2b313"
    "c580e81ad49e74d7007cf89f2ff41c8ce1b69c934e0f6b3e736d2498ea514680c7a138f944e200528eb9766c64d17b27d66229898fd21dea38505d867cc162d2619a6afb47e51fa99a924db0536ccfc0"
    "eb39584afe8813878ff024f627a05205b66a08b288c030fbbd804864710a364438cb8e364df06766369237ec452ca56a402d4dde5f808ce8612abc8777c8554363f449f2a0909ba5c8e4dd1bdb511976"
    "339cb2f87cc912e15be8b37a1dfabdcde58edf557f5373c093dfa8b968acf598fcda84dafd1607c7f14c0b756631ee14acc2905cc88145465887c8a090321f0db2eedb928b16dc8eebedae2837023eed"
    "61cd873b881d8ea909e84ebbd05ec6711bfd7c0c4175087a61349062b8ce86de61e9e205037abe0d2bcfb497cbbb1f4d439fe67d37b5c29650ad8a6a58629e0365602c02ba15be956fc3a14a69f4309e"
    "9c643c0ac58fd8eb27527829da07f29ab6e892ae943159c62529ee7c180cbf9b9561d1d5cc981c18cf4ae13784cdfabfdb8fe82e81b7d38b6c5c5b659a8a64d2e456eb9384656ebfc405a4ffb1b3bc79"
    "c65d7a33b4c0cad029685b0a89429acc16f89fe086d61aea486f9acf61f05ee6e10bb161c0ff8d42bbcb7e7143720fa8960dda9a44e6a0e6789030d82aab3c945808f3db1d727d16fb8ac9984a2da797"
    "9764ea0e2131cbde1d46be2e5c3253587a2c537c691e3c832afcf173c909912337ac95fbf56b1ab36e9ae5cfa91896bd0fee39a505768c71c0b735febde548ab15f4309b3e35f9a58e3c3d94d1da2308"
    "f8c7a31d44e16b5a6b699240026ac12a164da8c1ae711c43d0e7378991a2b9e0136adb8492e6fefae377ed5c4e430ce74e9d73b53f32e00cc32802d8186c9c23c695b8422a27e6ac68b21a9ae3a20fb2"
    "b746b1bed4d94e23646b206809838a0737b47392ac76c318b6ebc5cdf3d7f5f4fe411f1b163eae2d6395402cda0ddb650f2eaf3503ae714a8551f50787bf2d2cc55a17cc59cf213517d34b0842bfbf36"
    "31a0d09158a24d95dca983c81c64a957b4bf68740bf842c2d00444e18397bd500a378f26233ebdf69c92e648306ba4fec36e80bc852d5ac4873bec521794413b051084a32c3d7db3a736304151bb4fe9"
    "f4a438d28d12495d7856029f2e6a4fa1163061fb63319354611c0ec46afc9ce1cc6b02a62aaf59f773ec5d6e033639ea5f67664398145d507a6aacec38215a9aeb83fff7c78542a296d61c996b2815d1"
    "f192825c0cc6bf82ce367a021a59de32742e055993ecc2bfa4388f62babadb86fcfaece517d9cc16e6f46b8f8c355a31b7469fc3c9e59ea78dc42bda6d18dd62e55ac1fe4ceac1ff76f5c21a0ecee27a"
    "ebcbb1bcf4c7c15a63de132ce529930455cad1d6654f1a039f9662bec104f36fb07342c3738fe5c7f3efcb78efb8256d1b6d1b13317914ea674ac84fa07abcf6c42e8806c163f52dc731fd1028611b24"
    "54b68f818740bd68aed59fb3a87bffeb6005e688b6dd2499f1eff741f72317c665d7a17bcfb81ccbc9a04f49a6f4c2957d301862fc4b0e7c246d1c3d974a0900cc23285a0305544ba3f74ebda6daf785"
    "bd54241cfc05e529355236cdd398634da909adc9b6833f89408429dd70b31a3fcc5afca72f61ac3ab9365a4b24a904983b88c6597de28c949b4ab7db69a66ef1bdc55145de2c72f3b6a483f2807464c2"
    "0de2c37ef450820f69cf65b65f01c1f38570983c07a0339e15581ea16df76a34c73cd1f088ee27f4095d57062e2d003988a2b33abd245d8320e3fcff81f2d25f4e3950e386697fa6e9629ffc27b4f3da"
    "4e739ce0d7fa1db1a6a00c7b7e82bc62fb5ac451884c3f781ab1c4d1ec8900b2627e0b48e369a9bb7641b8ccb2abddb343228e6a087b67ffbad7a5315a2d6df700d751604ad023d3e454615e140b1411"
    "fa3dbc39136c5217d0787b202d88346f34f4de3668a8fb23e6fe18d29da22929c75be33e43bd81b3c73ca270e6613ce58441a75f3853f0cf1b269b587d4e833a11e07676b9a4bb126a8eb88b1e7a5124"
    "69b70835d144bf7b7266f07e421188740b1fbd81a8d393a42bdbafb607bdce30bb05c361eee363b657180b888a36d753e9990d38bc1040c18f740e0b")
USERS = ["0x" + _USERS[i:i + 40] for i in range(0, len(_USERS), 40)]
# YAM の、預かり証を USDC で売る注文のうち生きているもの（12-23）。値段の変更・補充は同じ番号で見える。新しい番号は OFFER_TOP の先を読む
OFFERS = [220973, 222746, 222758, 222759, 222775, 222798, 222831, 224279, 224851, 224852, 224859, 225090, 225091, 225126, 225127, 225130,
          225540, 225543, 225545, 226869, 226870, 227060, 227070, 227072, 228202, 228203, 228517, 228521, 228523, 228802, 229132, 230134,
          231588, 232181, 233572, 233573, 233631, 234190, 234313, 234390, 234397, 234398, 234875, 234941, 235212, 235218, 235220, 235234,
          235236, 235418, 235436, 235524, 235552, 235728, 235922, 236451, 236458, 236549, 236551, 236619, 236639, 236916, 236918, 236920,
          236934, 236947, 236952, 237688, 237689, 238062, 238507, 238655, 238727, 238862, 238987, 239811, 239982, 240073, 240502, 240886,
          241007, 241218, 241487, 241900, 241933, 241958, 241968, 241971, 242047, 242086, 242150, 242151, 242543, 242709, 242728, 242820,
          242863, 242865, 242866, 242867, 242925, 242945, 242953, 243029, 243034, 243040, 243078, 243108, 243545, 243916, 243943, 243944,
          243954, 243986, 244153, 244236, 244629, 244677, 244678, 244738, 244739, 244841, 244871, 245045, 245056, 245093, 245099, 245100,
          245438, 245580, 245581, 245582, 245661, 245692, 245693, 245699, 245700, 245704, 245709, 245733, 245747, 245750, 245752, 245753,
          245796, 245850, 245872, 245899, 245900, 245924, 245951, 245978, 246012, 246014, 246128, 246151, 246207, 246243, 246250, 246260,
          246262, 246332, 246404, 246416, 246449, 246451, 246506, 246701, 246739, 246740, 246744, 246773, 246780, 246852, 246968, 247160,
          247636, 247912, 247913, 250458, 251284, 251479, 251480]
OFFER_TOP = 251480
# RmmLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。tests/ が作り直した結果と一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100b1575f3560e01c80637a4e4ecf1161006e5780637a4e4ecf146101525780638da5cb5b1461016757806395e97eee14610179578063f04f27071461018c578063fbfa77cf1461019f578063ff5bc34b146101b2575f80fd5b8063071c0332146100b55780632e6a20f2146100e5578063326a4d28146100f85780633e413bee1461011957806363b0e66a1461012c5780637165485d1461013f575b5f80fd5b6004546100c8906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6008546100c8906001600160a01b031681565b61010b61010636600461139d565b6101c5565b6040519081526020016100dc565b6007546100c8906001600160a01b031681565b6002546100c8906001600160a01b031681565b6005546100c8906001600160a01b031681565b6101656101603660046113ff565b6104e3565b005b5f546100c8906001600160a01b031681565b6003546100c8906001600160a01b031681565b61016561019a366004611461565b610528565b6001546100c8906001600160a01b031681565b6006546100c8906001600160a01b031681565b5f80546001600160a01b031633146101f0576040516330cd747160e01b815260040160405180910390fd5b6009541561021157604051633ef3337560e01b815260040160405180910390fd5b6006546001600160a01b031661022a6020850185611546565b6001600160a01b03161415801561026157506007546001600160a01b03166102556020850185611546565b6001600160a01b031614155b1561027f5760405163c4c321d160e01b815260040160405180910390fd5b60016009556006545f9061029b906001600160a01b031661089a565b6040805160018082528183019092529192505f91906020808301908036833750506040805160018082528183019092529293505f92915060208083019080368337505060065484519293506001600160a01b0316916080890135915084905f906103075761030761157a565b60200260200101835f815181106103205761032061157a565b6020908102919091018101929092526001600160a01b039283169052600154604051921691635c38449e9130918691869161035d918d9101611676565b6040516020818303038152906040526040518563ffffffff1660e01b815260040161038b94939291906117f3565b5f604051808303815f87803b1580156103a2575f80fd5b505af11580156103b4573d5f803e3d5ffd5b50506006545f92506103cf91506001600160a01b031661089a565b90508381116103de575f6103e8565b6103e88482611850565b9450858510806103f6575084155b156104235760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b600854610438906001600160a01b0316610908565b61045061044b6040890160208a01611546565b610908565b600754610465906001600160a01b0316610908565b5f60098190556006549054610487916001600160a01b03908116911683610945565b6104976060880160408901611546565b6001600160a01b03167f48345aeccf2365d0390103e35a5a06623d269cb0d4d8474f14a7766653c1d82b866040516104d191815260200190565b60405180910390a25050505092915050565b5f546001600160a01b0316331461050d576040516330cd747160e01b815260040160405180910390fd5b5f546105249083906001600160a01b031683610945565b5050565b6001546001600160a01b0316331415806105455750600954600114155b1561056357604051630d84beff60e31b815260040160405180910390fd5b6001871415806105ab57506006546001600160a01b031688885f8161058a5761058a61157a565b905060200201602081019061059f9190611546565b6001600160a01b031614155b156105c957604051630d84beff60e31b815260040160405180910390fd5b5f84845f8181106105dc576105dc61157a565b9050602002013587875f8181106105f5576105f561157a565b905060200201356106069190611863565b90505f61061583850185611a3b565b905061063c60065f9054906101000a90046001600160a01b03165f60018460a00151610a3a565b60c0810151600354825160405163d15e005360e01b81526001600160a01b0391821660048201526106ba9392919091169063d15e005390602401602060405180830381865afa158015610691573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106b59190611b18565b610ae7565b6106c381610cae565b5f60018260e00151516106d69190611850565b90505f5b81811161077057818103610738576107118360e0015182815181106107015761070161157a565b60200260200101515f0151610f7d565b8360e0015182815181106107275761072761157a565b602002602001015160200181815250505b61075e8360e0015182815181106107515761075161157a565b60200260200101516110cf565b8061076881611b2f565b9150506106da565b5060085460025461078e916001600160a01b0390811691165f61136e565b6003548251604051631a4ca37b60e21b81526001600160a01b0391821660048201525f1960248201523060448201529116906369328dec906064016020604051808303815f875af11580156107e5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108099190611b18565b5060075461082b906001600160a01b031660015f6108268361089a565b610a3a565b6006545f90610842906001600160a01b031661089a565b90508381101561086f5760405163ba0e3cc360e01b8152600481018290526024810185905260440161041a565b60065460015461088c916001600160a01b03908116911686610945565b505050505050505050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156108de573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109029190611b18565b92915050565b5f6109128261089a565b9050801561052457604051634f6f40a360e01b81526001600160a01b03831660048201526024810182905260440161041a565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506040516109a99190611b47565b5f604051808303815f865af19150503d805f81146109e2576040519150601f19603f3d011682016040523d82523d5f602084013e6109e7565b606091505b5091509150811580610a155750805115801590610a15575080806020019051810190610a139190611b62565b155b15610a3357604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b8015610ae157600554610a589085906001600160a01b03168361136e565b600554604051630f7c084960e21b8152600f85810b600483015284900b6024820152604481018390525f60648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b158015610ab3575f80fd5b505af1158015610ac5573d5f803e3d5ffd5b5050600554610ae192508691506001600160a01b03165f61136e565b50505050565b600754600454610b05916001600160a01b0390811691165f1961136e565b5f5b8251811015610c90575f838281518110610b2357610b2361157a565b60200260200101516040015190505f5b600881108015610bae5750816b033b2e3c9fd0803ce8000000610b57600282611b81565b8680610b64600282611b81565b610b7a6b033b2e3c9fd0803ce800000089611ba0565b610b849190611863565b610b8e9190611b81565b610b989190611ba0565b610ba29190611863565b610bac9190611b81565b105b15610bd35781610bbd81611b2f565b9250508080610bcb90611b2f565b915050610b33565b5060045484516001600160a01b03909116906340993b2690869085908110610bfd57610bfd61157a565b60200260200101515f0151868581518110610c1a57610c1a61157a565b602002602001015160200151846040518463ffffffff1660e01b8152600401610c56939291909283526020830191909152604082015260600190565b5f604051808303815f87803b158015610c6d575f80fd5b505af1158015610c7f573d5f803e3d5ffd5b505060019093019250610b07915050565b50600754600454610524916001600160a01b0390811691165f61136e565b60e0810151515f8167ffffffffffffffff811115610cce57610cce611566565b604051908082528060200260200182016040528015610cf7578160200160208202803683370190505b5090505f8267ffffffffffffffff811115610d1457610d14611566565b604051908082528060200260200182016040528015610d3d578160200160208202803683370190505b5090505f5b83811015610ddb578460e001518181518110610d6057610d6061157a565b60200260200101515f01518560e001518281518110610d8157610d8161157a565b602002602001015160200151848381518110610d9f57610d9f61157a565b60200260200101848481518110610db857610db861157a565b60209081029190910101919091526001600160a01b039091169052600101610d42565b50603281610dea600186611850565b81518110610dfa57610dfa61157a565b6020026020010151610e0c9190611b81565b81610e18600186611850565b81518110610e2857610e2861157a565b60200260200101818151610e3c9190611863565b90525083516002546060860151610e5d92916001600160a01b03169061136e565b6002548451604080870151606088015191515f9485946001600160a01b03909116936303bf941d60e31b93610e9d938a938a939092918990602401611bb7565b60408051601f198184030181529181526020820180516001600160e01b03166001600160e01b0319909416939093179092529051610edb9190611b47565b5f604051808303815f865af19150503d805f8114610f14576040519150601f19603f3d011682016040523d82523d5f602084013e610f19565b606091505b509150915081610f3e5780604051635d12e93f60e01b815260040161041a9190611c0c565b8551600254610f5791906001600160a01b03165f61136e565b600854600254610f75916001600160a01b0390811691165f1961136e565b505050505050565b600254604080516001600160a01b0384811660248084019190915283518084039091018152604490920183526020820180516001600160e01b031663c59670d760e01b17905291515f9384938493911691610fd89190611b47565b5f60405180830381855afa9150503d805f8114611010576040519150601f19603f3d011682016040523d82523d5f602084013e611015565b606091505b509150915081158061102957508051602014155b156110475760405163c4c321d160e01b815260040160405180910390fd5b5f8180602001905181019061105c9190611b18565b9050805f0361107e5760405163c4c321d160e01b815260040160405180910390fd5b6008548190600190829061109a906001600160a01b031661089a565b6110a8906305f5e100611ba0565b6110b29190611863565b6110bc9190611850565b6110c69190611b81565b95945050505050565b5f816040015190505f80826001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611115573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111399190611c1e565b5085516007549294509092506001600160a01b039081169116105f8082611161578484611164565b83855b600254895160208b01516040808d01519051631a4ca37b60e21b81526001600160a01b03938416600482015260248101929092528216604482015293955091935016906369328dec906064016020604051808303815f875af11580156111cc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111f09190611b18565b505f6111ff601e612710611850565b88516040808b015190516370a0823160e01b81526001600160a01b039182166004820152869291909116906370a0823190602401602060405180830381865afa15801561124e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112729190611b18565b61127c9190611850565b6112869190611ba0565b90505f8161129685612710611ba0565b6112a09190611863565b6112aa8484611ba0565b6112b49190611b81565b9050805f036112d65760405163c4c321d160e01b815260040160405180910390fd5b876001600160a01b031663022c0d9f866112f0575f6112f2565b825b876112fd57836112ff565b5f5b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b15801561134d575f80fd5b505af115801561135f573d5f803e3d5ffd5b50505050505050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b390606401610970565b5f80604083850312156113ae575f80fd5b823567ffffffffffffffff8111156113c4575f80fd5b830161010081860312156113d6575f80fd5b946020939093013593505050565b80356001600160a01b03811681146113fa575f80fd5b919050565b5f8060408385031215611410575f80fd5b6113d6836113e4565b5f8083601f840112611429575f80fd5b50813567ffffffffffffffff811115611440575f80fd5b6020830191508360208260051b850101111561145a575f80fd5b9250929050565b5f805f805f805f806080898b031215611478575f80fd5b883567ffffffffffffffff8082111561148f575f80fd5b61149b8c838d01611419565b909a50985060208b01359150808211156114b3575f80fd5b6114bf8c838d01611419565b909850965060408b01359150808211156114d7575f80fd5b6114e38c838d01611419565b909650945060608b01359150808211156114fb575f80fd5b818b0191508b601f83011261150e575f80fd5b81358181111561151c575f80fd5b8c602082850101111561152d575f80fd5b6020830194508093505050509295985092959890939650565b5f60208284031215611556575f80fd5b61155f826113e4565b9392505050565b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f808335601e198436030181126115a3575f80fd5b830160208101925035905067ffffffffffffffff8111156115c2575f80fd5b60608102360382131561145a575f80fd5b8183525f60208085019450825f5b858110156116115781358752828201358388015260408083013590880152606096870196909101906001016115e1565b509495945050505050565b8183525f60208085019450825f5b85811015611611576001600160a01b0380611644846113e4565b168852838301358489015260408161165d8286016113e4565b169089015250606096870196919091019060010161162a565b602081526001600160a01b0361168b836113e4565b1660208201525f61169e602084016113e4565b6001600160a01b0381166040840152506116ba604084016113e4565b6001600160a01b03811660608401525060608301356080830152608083013560a083015260a083013560c08301526116f560c084018461158e565b6101008060e086015261170d610120860183856115d3565b925061171c60e087018761158e565b868503601f190183880152925061173484848361161c565b979650505050505050565b5f815180845260208085019450602084015f5b838110156116115781516001600160a01b031687529582019590820190600101611752565b5f815180845260208085019450602084015f5b838110156116115781518752958201959082019060010161178a565b5f5b838110156117c05781810151838201526020016117a8565b50505f910152565b5f81518084526117df8160208601602086016117a6565b601f01601f19169290920160200192915050565b6001600160a01b03851681526080602082018190525f906118169083018661173f565b82810360408401526118288186611777565b9050828103606084015261173481856117c8565b634e487b7160e01b5f52601160045260245ffd5b818103818111156109025761090261183c565b808201808211156109025761090261183c565b6040516060810167ffffffffffffffff8111828210171561189957611899611566565b60405290565b604051610100810167ffffffffffffffff8111828210171561189957611899611566565b604051601f8201601f1916810167ffffffffffffffff811182821017156118ec576118ec611566565b604052919050565b5f67ffffffffffffffff82111561190d5761190d611566565b5060051b60200190565b5f82601f830112611926575f80fd5b8135602061193b611936836118f4565b6118c3565b82815260609283028501820192828201919087851115611959575f80fd5b8387015b8581101561199e5781818a031215611973575f80fd5b61197b611876565b81358152858201358682015260408083013590820152845292840192810161195d565b5090979650505050505050565b5f82601f8301126119ba575f80fd5b813560206119ca611936836118f4565b828152606092830285018201928282019190878511156119e8575f80fd5b8387015b8581101561199e5781818a031215611a02575f80fd5b611a0a611876565b611a13826113e4565b815285820135868201526040611a2a8184016113e4565b9082015284529284019281016119ec565b5f60208284031215611a4b575f80fd5b813567ffffffffffffffff80821115611a62575f80fd5b908301906101008286031215611a76575f80fd5b611a7e61189f565b611a87836113e4565b8152611a95602084016113e4565b6020820152611aa6604084016113e4565b6040820152606083013560608201526080830135608082015260a083013560a082015260c083013582811115611ada575f80fd5b611ae687828601611917565b60c08301525060e083013582811115611afd575f80fd5b611b09878286016119ab565b60e08301525095945050505050565b5f60208284031215611b28575f80fd5b5051919050565b5f60018201611b4057611b4061183c565b5060010190565b5f8251611b588184602087016117a6565b9190910192915050565b5f60208284031215611b72575f80fd5b8151801515811461155f575f80fd5b5f82611b9b57634e487b7160e01b5f52601260045260245ffd5b500490565b80820281158282048414176109025761090261183c565b60c081525f611bc960c083018961173f565b8281036020840152611bdb8189611777565b6001600160a01b039788166040850152959096166060830152506080810192909252151560a0909101529392505050565b602081525f61155f60208301846117c8565b5f805f60608486031215611c30575f80fd5b835192506020840151915060408401519050925092509256fea26469706673582212200abc7c36e09251fc21d34ee4a136169de42174cb61b4d694ec24d658e387dde864736f6c63430008180033"
