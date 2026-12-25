"""fb_redeem_fxb_eth：Frax の満期つきの券 FXB_20261231（Ethereum）を、満期の後に Curve の池で額面より安く買い、同じ取引で額面の FRAX に焼いて戻す。元手なし・1 取引。paper。

作り手：earner-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
まねた相手（notes/earners/2026-12-25-ethereum-frax-fxb-maturity.md。前の券 FXB_20241231 の満期 2025-01-01 00:00 UTC ＝ ブロック 21525891）：
  0x000000e28faa823d5b53ff6c2922c28335840375（自分の元手 約 23,238 FRAX で 2 往復）：
    0xd87268259d7024b00b37ddfaa5ebef4600abf6225897054a873b9d9f841582db（満期 +13 ブロック。FRAX 23,238.51 → 券 23,274.48）
    0x738760e2f217bd8cf834aeca61ac72309a98345abbc230a87f70af9185c9df41（+28 ブロック。焼いて +35.97 FRAX）
    0x22773410377dd8991524d655e350df157e45b9edf1cd93137aa3df94ffba1888（+35）→ 0xd02a16165d573c497dc275e24206177e668bac0424eeb965d78562ab4a4e7f46（+148。+15.31 FRAX）
  相手は自分のお金で買って焼いた。こちらは同じ「池で買う → burn」を、Uniswap v3 の FRAX/USDC の池の flash か Morpho の flashLoan で借りて 1 取引に閉じる（借りる所は相手と違う）。
期待値：1 回きり。満期の時に池の差が今のまま残っていれば 約 160〜175 ドル（12-25 の池で、借り賃の後。ガスは 1 ドル未満の見込み）。差は 1 年かけて少しずつ縮んでいる。
  取れる見込みは中くらい：前回は差が 12 ブロック（約 2 分半）誰にも触られなかったが、今回は差が約 4 倍あり、ほかの bot が来ないとは言えない。
うまくいっている印：rehearsal（時刻だけ満期の後に進めた、本番と同じ取引の予行）の result が sim_ok・usdc がプラス。満期の後に sim_positive_now と依頼が出る。
だめな印：rehearsal が rpc_denied（中継が時刻の上書きを通さない）や sim_revert。edge_frax が 0 に近づく（差が消えた）。満期の後に依頼が 0 のまま gone が lost_race。
待っている出来事：券の満期 MATURITY_TIMESTAMP ＝ 1798761600（2027-01-01 00:00:00 UTC ＝ 09:00 JST）。Ethereum の最初の対象のブロックの時刻は 1798761611 の見込み。
  最後に起きた日時とブロック：前の券の満期 2025-01-01 00:00 UTC、ブロック 21525891。次に起きうる時刻：上の 1 回だけ（この池の次の券は無い）。
一度きり：はい。期限（2027-01-01 09:00 JST）が paper の判定より先に来うるので、判定役に先に審査を頼む（notes/judge/review_queue.md）。
正直な限界：
  - 満期の最初のブロックに入れるには、開く前に送る必要がある。80 秒前から opens_at つきの依頼も出すが、送る係の許可の表（live/ai_live.py の PRE_OPEN）に
    この単位は無いので、今は断られる（足すかはオーナーの判断。notes/proposals/2026-12-25-fxb-pre-open.md）。足されなければ、早くて満期 +1〜2 ブロック。
  - 公開の口に出すと、同じ差を狙うほかの bot と取り合いになる。run は owner だけなので、取引の写しは通らない。
  - 満期の前に池の流動性が抜ける・差が埋まると 0 になる。券の契約が持つ FRAX が発行枚数より少なければ焼けない（毎回読む：backing_ok）。
  - 池の get_dy は時刻で変わる（満期に向けて券の値段が上がる）。予行は読み取りも試算も時刻を進めて行う。
  - 中継が eth_call の時刻の上書き（4 番目の引数）を通すかは未確認。通らなければ予行は rpc_denied になるが、満期の後の試算はふつうの eth_call なので動く。
やること（30 秒ごと）：
  1. 最新のブロックの時刻を読む。満期の前は、30 分に 1 回だけ池を読んで大きさを決め、時刻を満期の後に進めた予行をする（依頼は出さない・成績に数えない）。
  2. 満期の後は、池の get_dy で借りる額の候補を並べ、上位 2 つの額を、借り方 2 つ（flash・morpho）ずつ本番と同じ取引で試算する。
     手順（flash）：v3 の池の flash で FRAX を借りる →（中で）Curve の池で券を買う → burn で額面の FRAX → 借りた分＋手数料を返す → 残りの FRAX を Curve で USDC に。
     手順（morpho）：Morpho から USDC を借りる（手数料なし）→ Curve で FRAX に → 券を買う → burn → FRAX を全部 USDC に → 返す。どちらも USDC の増分が足りなければ取り消し。
  3. ガス後プラスなら依頼を出す。差が消えた時、先にプラスを見ていたか（won_race / lost_race）を残す。
割り込みはしない。未確定の取引は見ない。burn は券の公開の関数で、値段や他人の取引に触らない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_redeem_fxb_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

FXB = "0x76237bcfdbe8e06fb774663add96216961df4ff3"          # FXB_20261231。burn(address,uint256) で額面の FRAX に替わる（満期の後）
MATURITY = 1798761600                                      # FXB.MATURITY_TIMESTAMP()（12-25 に読んだ）＝ 2027-01-01 00:00:00 UTC
FRAX = "0x853d955acef822db058eb8505911ed77f175b99e"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
PROFIT = USDC                                              # 利益を数える通貨（送る係の「換金できるお金」。FRAX は表に無い）
CURVE_FXB = "0xe035e27a8ed6842b478933820f90093d205f7098"    # Curve：coins(0)=FRAX、coins(1)=FXB_20261231
CURVE_FRAX_USDC = "0xdcef968d416a41cdac0ed8702fac8128a64241a2"   # Curve：coins(0)=FRAX、coins(1)=USDC
V3_FRAX = "0xc63b0708e2f7e69cb8a1df0e1389a98c35a76d52"      # Uniswap v3 FRAX/USDC 0.05%（token0=FRAX）。flash の手数料 0.05%
V3_FEE_PPM = 500                                           # 0.01% の池 0x9a834b70… は範囲内の流動性が 0 で flash が "L" で断られる（12-25 に確認）ので使わない
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue。flashLoan は手数料なし（USDC を借りる道）
KINDS = ("flash", "morpho")                                # 借り方：v3 の池から FRAX ／ Morpho から USDC（Curve で FRAX に替える）。多い方を使う
V3_USDC_WETH = "0xe0554a476a092703abdb3ef35c80e0d76d32939f"   # Uniswap v3 0.01%：token0=USDC（ETH のドルの値段を読むだけ）
SWEEP = sorted((FRAX, FXB))                                # 残りうるトークンは owner に戻す（契約に残さない）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MODELS = ("0x000000e28faa823d5b53ff6c2922c28335840375",)    # まねた相手

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"   # 仮の置き場所（試算はいつもここ。本番の番地は依頼を作る時だけ使う）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"  # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

E18 = 10 ** 18
GRID = tuple(range(5_000, 100_001, 5_000))   # 借りる額の候補（FRAX。Morpho の道は同じ数の USDC）
LEAVE_PCT = 98                # 貸し手の残高のうち借りてよい割合
TOP = 2                       # 試算する額の数（借り方 2 つずつ）
REHEARSE_EVERY_SEC = 1800
REHEARSE_AT = MATURITY + 11   # 予行の時刻（満期の後の最初のブロックの見込み）
PRE_SEC = 80                  # 満期のこの秒数前から、開く前の依頼（opens_at つき）も出す
IDLE_QUOTE_SEC = 60           # 満期の後、差が無い間の読み直しの間
INTENT_AGAIN_SEC = 12         # 同じ機会の依頼を出し直すまでの間（1 ブロック）
GAS_FALLBACK = 800_000        # 12-25 の時刻を進めた見積もり：morpho 732,153・flash 596,618
SIM_GAS = 5_000_000
MIN_NET_USD = 0.5
MIN_EDGE_FRAX = 1.0           # get_dy の見込みがこれ未満なら「差なし」

SESSION = requests.Session()
_SEL = {}


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    if sig not in _SEL:
        _SEL[sig] = kec(sig.encode())[:4]
    return _SEL[sig]


def cd(sig, *a):
    t = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(t.split(","), list(a)) if t else b"")


STEP_T = "(address,address,address,uint256,bytes)[]"
S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
RUN_TYPES = [STEP_T, "address", "uint256", "address[]"]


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


def read_many(calls, at=None):
    """まとめて読む。at を渡すと時刻だけ進めて読む（予行）。→ [bytes か None]"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, "latest"] + ([{}, {"time": hex(at)}] if at else []))
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    m = str(e).lower()
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。借りる・買う・焼くの取り消しは protocol、USDC への換金の取り消しは route。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] == "0x" + E_STEP.hex():
        try:
            i, _ = decode(["uint256", "bytes"], bytes.fromhex(d[10:]))
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "StepFailed:?"
        return ("sim_revert_protocol" if i == 0 else "sim_revert_route"), f"step{i}"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def flash_fee(amount):
    """Uniswap v3 の flash の手数料（切り上げ）。"""
    return -(-amount * V3_FEE_PPM // 10 ** 6)


def buy_and_burn(me, total=None):
    """FRAX で券を買い、全部を額面で焼く。total を渡すとその額（買えた券が払った FRAX より少なければ池が取り消す）、無ければ今の FRAX の残高を全部使う。"""
    if total is None:
        buy = [(FRAX, ZERO, FRAX, 36, cd("approve(address,uint256)", CURVE_FXB, 0)),
               (CURVE_FXB, ZERO, FRAX, 68, cd("exchange(int128,int128,uint256,uint256)", 0, 1, 0, 0))]
    else:
        buy = [(FRAX, ZERO, ZERO, 0, cd("approve(address,uint256)", CURVE_FXB, total)),
               (CURVE_FXB, ZERO, ZERO, 0, cd("exchange(int128,int128,uint256,uint256)", 0, 1, total, total))]
    return buy + [(FXB, ZERO, FXB, 36, cd("burn(address,uint256)", me, 0))]


def frax_to_usdc():
    """今の FRAX の残高を全部 USDC に（Curve）。"""
    return [(FRAX, ZERO, FRAX, 36, cd("approve(address,uint256)", CURVE_FRAX_USDC, 0)),
            (CURVE_FRAX_USDC, ZERO, FRAX, 68, cd("exchange(int128,int128,uint256,uint256)", 0, 1, 0, 0))]


def steps_for(plan, me):
    """plan＝(借り方, 額)。額は FRAX の枚数（18 桁の最小単位）。借りた分を返すのは共有の契約（flash は元本＋手数料を送る・Morpho は承認する）。
    flash ：v3 の池から FRAX を借りる →（中で）買って焼く → 返す → 残りの FRAX を USDC に。
    morpho：Morpho から USDC を借りる →（中で）USDC を FRAX に → 買って焼く → FRAX を全部 USDC に → 返す。残りの USDC が利益。"""
    kind, total = plan
    if kind == "flash":
        data = encode(["uint256", "uint256", STEP_T], [total, 0, buy_and_burn(me, total)])      # FRAX は token0
        return [(V3_FRAX, V3_FRAX, ZERO, 0, cd("flash(address,uint256,uint256,bytes)", me, total, 0, data))] + frax_to_usdc()
    usdc = total // 10 ** 12
    inner = [(USDC, ZERO, ZERO, 0, cd("approve(address,uint256)", CURVE_FRAX_USDC, usdc)),
             (CURVE_FRAX_USDC, ZERO, ZERO, 0, cd("exchange(int128,int128,uint256,uint256)", 1, 0, usdc, 0))] + buy_and_burn(me) + frax_to_usdc()
    return [(MORPHO, MORPHO, ZERO, 0, cd("flashLoan(address,uint256,bytes)", USDC, usdc, encode(["address", STEP_T], [USDC, inner])))]


def run_data(plan, min_profit, me=DRY_ADDR):
    """本番で送るのと同じ calldata（共有の実行契約の run）。"""
    return S_RUN + encode(RUN_TYPES, [steps_for(plan, me), PROFIT, min_profit, SWEEP])


def dry_override():
    """共有の契約を仮の番地に置く state override。"""
    return {DRY_ADDR: {"code": RUNTIME}}


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に届かなければ None（依頼を出さない）。"""
    low = cost * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def plan_view(plan):
    return {"kind": plan[0], "amount": plan[1] // E18}


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 読む ----------

def head():
    b = rpc("eth_getBlockByNumber", ["latest", False])
    return int(b["number"], 16), int(b["timestamp"], 16)


def quote(at=None):
    """池と券の今の状態と、借りる額の候補ごとの見込み（get_dy。借り賃の前）。→ (状態, [(見込みの FRAX の残り, 額)] 良い順, 借りられる額)
    at を渡すと時刻だけ進めて読む：この池の get_dy は時刻で変わる（12-25：50,000 FRAX で今は +225.12、満期の 11 秒後は +190.96。満期に向けて券の値段が上がる作り）。"""
    calls = [(FXB, cd("isRedeemable()")), (FXB, cd("totalSupply()")), (FRAX, cd("balanceOf(address)", FXB)),
             (CURVE_FXB, cd("balances(uint256)", 0)), (CURVE_FXB, cd("balances(uint256)", 1)),
             (FRAX, cd("balanceOf(address)", V3_FRAX)), (V3_FRAX, cd("liquidity()")), (USDC, cd("balanceOf(address)", MORPHO))]
    calls += [(CURVE_FXB, cd("get_dy(int128,int128,uint256)", 0, 1, g * E18)) for g in GRID]
    r = read_many(calls, at)
    n = 8
    if any(x is None for x in r[:n]):
        raise RpcError({"message": "池か券が読めない"})
    supply, backing = word_int(r[1]), word_int(r[2])
    avail = {"flash": word_int(r[5]) * LEAVE_PCT // 100 if word_int(r[6]) else 0,      # 範囲内の流動性が 0 の池は flash を断る
             "morpho": word_int(r[7]) * 10 ** 12 * LEAVE_PCT // 100}
    st = {"redeemable": bool(word_int(r[0])), "backing_ok": backing >= supply, "supply": round(supply / E18), "pool_frax": round(word_int(r[3]) / E18),
          "pool_fxb": round(word_int(r[4]) / E18), "lend": {k: a // E18 for k, a in avail.items()}}
    ranked = sorted(((word_int(x) - g * E18, g * E18) for g, x in zip(GRID, r[n:]) if x is not None), key=lambda x: -x[0])
    st["edge_frax"] = round(ranked[0][0] / E18, 2) if ranked else 0.0
    return st, ranked, avail


def simulate(plan, at=None):
    """本番と同じ手順を仮の番地で動かす。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。at を渡すと時刻だけ進める（予行）。→ USDC の最小単位。取り消しは例外。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(plan, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, "latest", dry_override()] + ([{"time": hex(at)}] if at else []), 30)
    except RpcError as e:
        if e.data[:10] == "0x" + E_NOPROFIT.hex():
            return int(e.data[10:74], 16)
        raise
    raise RpcError({"message": "execution reverted", "data": "0x"})      # 通るはずが無い（最低利益が大きすぎる）


def best_sim(ranked, avail, at=None):
    """借り方ごとに、借りられる額のうち見込みの上位を試算し、いちばん多いものを返す。→ (USDC, plan) か、全部取り消しなら例外。"""
    best, err = None, None
    for kind in KINDS:
        fit = [total for est, total in ranked if est >= int(MIN_EDGE_FRAX * E18) and avail.get(kind, 0) >= total][:TOP]
        for total in fit:
            try:
                got = simulate((kind, total), at)
            except Exception as e:  # noqa: BLE001
                err = err or e
                continue
            if best is None or got > best[0]:
                best = (got, (kind, total))
    if best is None:
        raise err or RpcError({"message": "execution reverted: 借りられる所が無い", "data": "0x"})
    return best


def native_usd():
    """ETH のドルの値段（Uniswap v3 の USDC/WETH）。取れなければ 0。"""
    b = bytes.fromhex(rpc("eth_call", [{"to": V3_USDC_WETH, "data": "0x" + sel("slot0()").hex()}, "latest"])[2:])
    s = word_int(b)
    p = 1e12 / (s / 2 ** 96) ** 2 if s else 0
    return p if 1 < p < 1e6 else 0.0


def rehearse(state, now):
    """満期の前の予行：時刻だけ満期の後に進めて、本番と同じ取引が今の池で通るか・いくら残るかを見る。依頼は出さない・成績に数えない。"""
    row = {"t": int(now), "at": REHEARSE_AT}
    try:
        st, ranked, avail = quote(REHEARSE_AT)
        row.update(st)
        if not ranked or ranked[0][0] < int(MIN_EDGE_FRAX * E18):
            row["result"] = "no_edge"
        else:
            got, plan = best_sim(ranked, avail, REHEARSE_AT)
            row.update({"result": "sim_ok", "usdc": round(got / 1e6, 2), "plan": plan_view(plan)})
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row.update({"result": name, "kind": kind})
    state["rehearsal"] = row
    state["rehearse_t"] = now


def pre_intent(res):
    """満期の直前：時刻を進めた試算が通れば、開く時刻（opens_at）を付けた依頼を出す。成績には数えない。
    送ってよいか・いつ送るか・最後の確認は送る係（live/ai_live.py の pre_open）が決める。許可の表に無ければ、送る係が断る。"""
    me = executor()
    if not me:
        return
    try:
        _, ranked, avail = quote(REHEARSE_AT)
        got, plan = best_sim(ranked, avail, REHEARSE_AT)
        usd = native_usd()
        cost = int(GAS_FALLBACK * int(rpc("eth_gasPrice", []), 16) / E18 * usd * 1e6) + 1
        mp = min_profit_for(got, cost)
        net = (got - cost) / 1e6
        res["pre"] = {"usdc": round(got / 1e6, 2), "plan": plan_view(plan), "net_usd": round(net, 2)}
        if usd and mp and net >= MIN_NET_USD:
            res["intents"] = [{"chain": CHAIN, "opens_at": MATURITY, "why": f"FXB_20261231 を池で買って額面で焼く（開く前）純益 {net:.2f} ドル", "data": "0x" + run_data(plan, mp, me).hex()}]
    except Exception as e:  # noqa: BLE001
        res["pre"] = {"result": classify_revert(e)[1]}


def settle(state, st, block, res):
    """満期の後に差が消えた：先にプラスを見ていた → won、見ていない → lost（満期の時に差があった場合だけ数える）。1 回だけ。"""
    if state.get("gone") or not state.get("edge_seen_block"):
        return
    k = "won_race" if state.get("positive_block") else "lost_race"
    state["gone"] = {"kind": k, "block": block, "edge_seen_block": state["edge_seen_block"], "positive_block": state.get("positive_block"), "pool_fxb": st["pool_fxb"]}
    if k == "lost_race":
        fail(res, "race_lost")


def _step(state, res):
    t0 = time.time()
    block, ts = head()
    res.update({"head": block, "sim_positive_now": 0, "executor": executor(), "opens_in_sec": max(0, MATURITY - ts)})
    if ts < MATURITY:                                  # 満期の前：待つだけ。30 分に 1 回の予行
        fail(res, "no_opportunity")
        if t0 - state.get("rehearse_t", 0) >= REHEARSE_EVERY_SEC:
            rehearse(state, t0)
        if MATURITY - ts <= PRE_SEC:
            pre_intent(res)
        res["rehearsal"] = state.get("rehearsal")
        res["sec"] = round(time.time() - t0, 2)
        return
    res.update({"rehearsal": state.get("rehearsal"), "gone": state.get("gone")})
    if state.get("idle_until", 0) > t0:                # 差が無いと分かっている間は読まない
        fail(res, "no_opportunity")
        return
    st, ranked, avail = quote()
    res.update(st)
    if not st["redeemable"] or not st["backing_ok"]:
        fail(res, "no_opportunity", "満期を過ぎたが焼けない（isRedeemable が 0 か、券の契約の FRAX が発行枚数より少ない）")
        return
    if not ranked or ranked[0][0] < int(MIN_EDGE_FRAX * E18):
        fail(res, "no_opportunity")
        settle(state, st, block, res)
        res["gone"] = state.get("gone")
        state["idle_until"] = t0 + IDLE_QUOTE_SEC
        return
    if not state.get("edge_seen_block"):
        state["edge_seen_block"] = block
    if not state.get("counted"):                       # 機会は 1 回だけ数える（一度きり）
        state["counted"] = True
        res["opportunities"] += 1
    try:
        got, plan = best_sim(ranked, avail)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        fail(res, kind, name)
        res["candidate"] = {"result": name, "kind": kind, "edge_frax": st["edge_frax"]}
        return
    try:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(plan, 1).hex(), "gas": hex(SIM_GAS)}
        gas, guess = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), 0
    except Exception:  # noqa: BLE001
        gas, guess = GAS_FALLBACK, 1
    usd = native_usd()
    row = {"result": "sim_ok", "plan": plan_view(plan), "usdc_raw": got, "usdc": round(got / 1e6, 2), "gas": gas, "gas_guess": guess}
    res["candidate"] = row
    if not usd:
        fail(res, "price_unreliable")
        return
    cost_usd = gas * int(rpc("eth_gasPrice", []), 16) / E18 * usd
    cost = int(cost_usd * 1e6) + 1                     # ガス代を USDC の最小単位で
    net = (got - cost) / 1e6
    row.update({"gas_usd": round(cost_usd, 4), "net_usd": round(net, 4)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return
    res["sim_positive_now"] += 1
    # 本番の依頼。共有の契約がまだ無い間は、プラスを数えるだけで出さない。minProfit に届かなければ契約が取り消す
    me, mp = executor(), min_profit_for(got, cost)
    if me and mp and t0 - state.get("intent_t", 0) >= INTENT_AGAIN_SEC:
        state["intent_t"] = t0
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"FXB_20261231 を池で買って額面で焼く 純益 {net:.2f} ドル", "data": "0x" + run_data(plan, mp, me).hex()})
    if not state.get("positive_block"):                # 同じ機会は 1 回だけ数える
        state["positive_block"] = block
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    res["sec"] = round(time.time() - t0, 2)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
