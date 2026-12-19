"""fb_liq_morpho_hyperevm：HyperEVM の Morpho Blue の清算を「元手なし・同じ取引の中で担保を売って返す」形（Morpho のコールバック）で、
本番と同じ契約のコードを置いた eth_call で試算する paper の単位。fb_liq_morpho_arb の写し（チェーンの設定・工場の引き方・HYPE の価格だけ変えた）。

作り手：Fable（2026-12-19 14:15 JST、builder-pc）。実資金なし・送信なし・鍵なし。依頼（intents）は出さない。本番用の契約（live/）はこの単位には付けない：
  試算に置くコードは本番の live/bots/liq_morpho_base の契約 MorphoLiquidator（MorphoLiquidator.json の deployedBytecode の写し）。
  送る係（live/ai_live.py）の静的検査は onMorphoLiquidate をコールバックとして知らないので ai_live の道では出せない。HyperEVM は live/limits.yaml にも無い。
  この単位は「HyperEVM の Morpho を本番にする価値があるか」（純益・競争・ガスの入札）を測る材料。
まねた相手（数字はサーバーの u_liq_missed ＝ 中継 RPC の測定。wiki status/markets.json の morpho_auto_hyperevm_0x68e37d、12-19 14:01 JST 版：
  24 時間で清算 7 件・清算者 4 人・60 秒より後が半分。Morpho Blue（HyperEVM）0x68e37de8d93d3496ae143f2e900490f6280c57cd）：
  1. 清算者の契約 0x0c5b347d78db9453c715e4953c6921cdf42368e3（関数 0xd1555555）。フラッシュローン無し・同じ取引の中で担保 0x94e8396e…cf38 を
     集中流動性のプール 0xff0a1d682e614b8f913751ac97fe2086a40c476a で WHYPE に売り（1.304096 個 → 1.354723 WHYPE）、WHYPE 0.038672 が残る。
     証拠の取引 0xb7650aaf20ced96aa5fadd527d03c9f060f9a86067735a2925da2d6489efc1d4。サーバーの測定ではガス後 −0.2191 ドル
     （残った WHYPE より多くをガス代に払っている＝ガスの入札の疑い。未確認：RPC の依頼 fb-20261219-1415-morpho-hyperevm-shape の答え待ち）。
     この単位が試算するのはこの形（同じ取引で売り切る）。
  2. 清算者 0xd7055c0fb84d6ef180ab15e257caa34ab4773d2b：Morpho を直接（関数 0xd8eabcb8）、自己資金で返して担保 0xe6829d9a…e8fa を持つ形。
     証拠の取引 0xcddd66e92602b5a4ef34f371194f7850be57481b6b3ddd143e08fd483eeeba64（block 54256715、借り手 0x3e02519a…e767、返済 0.031483 個（借入 0xbe6727b5…7907）、
     +1.2327 ドル、清算できる状態から 300 秒より後）。＋1.23 ドルは持ったままの担保をオラクルの値段で数えた額（Arbitrum の相手 0xb1c7571c と同じ読み方。売り先は未確認）。
  3. 清算者 0xa3f50477afa601c771874260a3b34b40e244fa0e（24 時間の件数 1 位。手口は未確認）。
  4. 同じ形（Morpho のコールバックの中で担保をプールで売る）で Base で動いている本番の liq_morpho_base（契約はその写し）。
なぜ：60 秒より後に取られる清算が半分ある（slow_catchable 1.23 ドル）。相手 1 と同じ「売り切る」形を、ふだんのガス単価で出したら残るかを、プールを実際に通した 1 取引で測る。
やること（1 回 = 60 秒ごと）：
  1. Morpho の API（chainId 999）から healthFactor ≤ 1.02 の借り手 → オンチェーンの position・market・オラクルの price() で清算できるかを確かめる。
  2. 取引所（工場）のアドレスは書かない：相手 1 のプール 0xff0a1d68…・fb_liq_euler_hyperevm_f9bb が RPC の答えで確かめたプール 0xd727866e…・0x6c9a33e3… の
     factory()・token0()・token1()・fee() を読み、工場の getPool(token0, token1, fee) が同じプールを返す工場だけを使う（Uniswap v3 と同じ形の取引所）。
     一致した工場は全部使う（相手 1 と Euler の相手で取引所が違っても両方）。担保 → 借入の資産のルートは、その工場の直のプール、WHYPE か USDC を挟む 2 段（受け取る側の残高が多い順）。
  3. 仮の契約アドレスに本番と同じコードを state override で置き（slot 0 = 仮の owner、slot 1 = Morpho）、
     liquidate(市場, 借り手, 取る担保, 返す持分, ルート, 最低利益 1) を仮の owner から eth_call する（ガス上限 SIM_GAS）。戻り値 ＝ 借入の資産で数えた利益。
     大きすぎてプールで売り切れない（SwapShort）ときは、担保の 1/4・1/16 だけ取る形でも試す。
  4. 利益（借入の資産）× API の価格 − ガス代（eth_estimateGas × gasPrice × HYPE の価格。HYPE の価格は DefiLlama の coingecko:hyperliquid）がプラスなら est_net_usd に 1 回だけ数える。
  5. 他人の清算（Liquidate）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
確かめた（12-19 14:21 JST、この PC から単位と同じ問い合わせを 1 回）：Morpho の API は chainId 999 の借り手を返す（先頭は healthFactor 1.0101・借入 4,200.7 WHYPE＝約 27.7 万ドル・
  担保 0xfD739d4e…296D、市場 0x64e7db7f…fddc、LLTV 86%）。
正直な限界（未確認）：プールのコールバックの名前が uniswapV3SwapCallback か
  （違えば sim_revert_swap ばかりになる）。ガス代はふだんの eth_gasPrice で数える（相手 1 の例のように入札で上がる分は入らない。lost_race で出る）。
  ルートは 1 つの形の取引所だけ。利益は借入の資産で数え、ドルへの換算（ガス代との比較）にだけ API の価格を使う。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_morpho_hyperevm"
CHAIN = "hyperevm"
CHAIN_ID = 999
RELAY = "http://127.0.0.1:8545/paper/hyperevm"
API = "https://api.morpho.org/graphql"

# ---------- 市場ごとの設定 ----------
MORPHO = "0x68e37de8d93d3496ae143f2e900490f6280c57cd"       # Morpho Blue（HyperEVM。wiki status/markets.json の morpho_auto_hyperevm_0x68e37d、fb_liq_euler_hyperevm_f9bb の貸し手と同じ）
EARNERS = ("0x0c5b347d78db9453c715e4953c6921cdf42368e3", "0xd7055c0fb84d6ef180ab15e257caa34ab4773d2b",
           "0xa3f50477afa601c771874260a3b34b40e244fa0e")
EARNER_CONTRACT = "0x0c5b347d78db9453c715e4953c6921cdf42368e3"   # 相手 1（同じ取引で売り切る形）
EVIDENCE_TX = "0xb7650aaf20ced96aa5fadd527d03c9f060f9a86067735a2925da2d6489efc1d4"
EVIDENCE_TX_HOLD = "0xcddd66e92602b5a4ef34f371194f7850be57481b6b3ddd143e08fd483eeeba64"   # 相手 2（持つ形、+1.23 ドル）
# 相手が換金に使ったプール。工場（取引所）はここから読む（load_factory）。1 つ目が相手 1、残りは fb_liq_euler_hyperevm_f9bb が確かめたもの
EVIDENCE_POOLS = ("0xff0a1d682e614b8f913751ac97fe2086a40c476a", "0xd727866efc12da4b80ab3c3f9aef90eb80026364",
                  "0x6c9a33e3b592c0d65b3ba59355d5be0d38259285")
WNATIVE = "0x5555555555555555555555555555555555555555"     # WHYPE（ネイティブを包んだ通貨）
USDC = "0xb88339cb7199b77e23db6e890353e22632ba630f"        # USDC（HyperEVM。fb_liq_euler_hyperevm_f9bb の借入の資産）
FACTORY_TTL = 6 * 3600
MAX_FACTORIES = 3         # 相手のプールから読めた取引所（工場）をいくつまで使うか
PRICE_KEY = "coingecko:hyperliquid"
PRICE_URL = "https://coins.llama.fi/prices/current/" + PRICE_KEY
V3_FEES = (100, 500, 3000, 10000)
MIDS = (WNATIVE, USDC)    # 2 段のルートで挟む通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
L1_FEE_USD = 0.0          # HyperEVM は L1 に載せる分が無い
LOG_CHUNK = 10000
LOG_CHUNK_MIN = 100       # 中継の提供元でいちばん狭い幅（logs_range_too_large の上限）
FWD_START = 20000

WATCH_HF = 1.02
WATCH_PAGES = 2
MIN_POTENTIAL_USD = 0.02  # 清算報酬の見込み（返済できる額 ×（倍率 − 1））がこれ未満は塵として試算しない
MAX_CANDIDATES = 6
MAX_ROUTES = 4            # 1 つの借り手で試すルートの数
SIZE_DIVS = (4, 16)       # 売り切れないとき、担保のこの分の 1 だけ取る形でも試す
ROUTE_TTL = 3600
MC_CHUNK = 150
LOG_LAG = 2
FWD_CHUNKS = 5
STEP_BUDGET_SEC = 40
SKIP_FAIL_SEC = 900
COLL_BLOCK_AFTER = 5      # 12-19 17:50：同じ担保が 5 人続けて売り切れなければ、その担保の残りの借り手も 2 時間試算しない
SKIP_LONG_SEC = {"dust_skipped": 21600, "no_route": 21600, "sim_revert_swap": 7200}   # 変わりにくい理由は長く飛ばす（売り先の無い担保が数百あり、同じ上位だけを見直し続けないため）
GAS_FALLBACK = 600_000
SIM_GAS = 3_000_000      # 試算 1 回のガス上限（無いと中継に断られて revert_no_data に化ける）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の契約アドレス（state override で本番と同じコードを置く）
ZERO = "0x" + "0" * 40

Q = """query($c:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { healthFactor user{address}
  market{marketId lltv loanAsset{address decimals} collateralAsset{address decimals}}
  state{borrowAssets borrowAssetsUsd collateralUsd} } } }""" % WATCH_HF

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
S_LIQUIDATE = sel("liquidate(" + MP + ",address,uint256,uint256,bytes)")     # 相手が呼んだ関数（0xd8eabcb8）
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS = sel("idToMarketParams(bytes32)")
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_BALANCE, S_ALLOWANCE = sel("balanceOf(address)"), sel("allowance(address,address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
HOP = "(address,uint8,address)"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")     # 契約 MorphoLiquidator の入口
REVERTS = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): "sim_revert_swap",
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): "sim_negative",
    "0x" + sel("BadRoute()").hex(): "sim_revert_swap",
    "0x" + sel("TokenCallFailed()").hex(): "sim_revert_swap",
}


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
    except requests.ConnectionError:      # 中継の接続切れは 1 回だけやり直す
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def api(query, variables):
    r = SESSION.post(API, json={"query": query, "variables": variables}, timeout=30).json()
    if r.get("errors"):
        raise RuntimeError("api: " + json.dumps(r["errors"])[:200])
    return r.get("data") or {}


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        out += decode(["(bool,bytes)[]"], ret)[0]
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC・API の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "execution aborted" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


# ---------- Morpho の計算（live/bots/liq_morpho_base から写した） ----------

def to_assets_up(shares, total_assets, total_shares):
    """Morpho の toAssetsUp（借入）と同じ丸め。"""
    return (shares * (total_assets + 1) + (total_shares + 10 ** 6) - 1) // (total_shares + 10 ** 6)


def lif_of(lltv):
    """Morpho の清算報酬の倍率：min(1.15, 1 / (0.3 × LLTV + 0.7))。"""
    return min(1.15, 1 / (0.3 * lltv / 1e18 + 0.7))


def liquidatable(borrowed, collateral, price, lltv):
    """Morpho：借入 > 担保 × 価格 / 1e36 × lltv / 1e18 なら清算できる。"""
    return borrowed > collateral * price // 10 ** 36 * lltv // 10 ** 18


def min_profit_for(profit, cost_usd, px, decimals):
    """本番の minProfit（借入の資産の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    gas_units = int(cost_usd * 1.5 / px * 10 ** decimals) if px > 0 else 0
    return max(1, min(profit, max(profit // 2, gas_units)))


def plan(borrowed, shares, collateral, price, lltv, cap_loan):
    """試算する 2 通り → {"cap": (seized, repaidShares), "full": (...)}。どちらか一方だけを 0 でなくする（Morpho の決まり）。
    full：担保で返済を賄えるなら借入の全部（shares）、足りなければ担保の全部。cap：返済が cap_loan（借入の資産の量）を超えない担保の量。"""
    lif = lif_of(lltv)
    coll_in_loan = collateral * price // 10 ** 36
    full = (0, shares) if coll_in_loan / lif >= borrowed else (collateral, 0)
    full_repay = borrowed if full[0] == 0 else int(coll_in_loan / lif)
    if cap_loan >= full_repay:
        return {"cap": full, "full": full, "full_repay": full_repay}
    seized = min(collateral, int(cap_loan * lif * 10 ** 36 / max(price, 1)))
    return {"cap": (seized, 0) if seized > 0 else None, "full": full, "full_repay": full_repay}


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


# ---------- ルート ----------

def load_factory(state, now):
    """相手が換金に使ったプールから工場（取引所）を読む。工場の getPool(token0, token1, fee) が同じプールを返すときだけ信じる
    （＝ Uniswap v3 と同じ形の取引所）。一致した工場を全部（多い順、MAX_FACTORIES まで）6 時間覚える。読めなければ "" を 5 分覚える。
    戻り値は 1 番目の工場（無ければ ""）。全部は state["factory"]["all"]。"""
    c = state.get("factory")
    if c and now - c["t"] < (FACTORY_TTL if c["a"] else 300):
        return c["a"]
    res = multicall([(p, s) for p in EVIDENCE_POOLS for s in (S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE)])
    rows = []
    for i, p in enumerate(EVIDENCE_POOLS):
        quad = res[4 * i:4 * i + 4]
        if len(quad) < 4 or not all(ok and len(r) >= 32 for ok, r in quad):
            continue
        fac, t0, t1, fee = word_addr(quad[0][1][:32]), word_addr(quad[1][1][:32]), word_addr(quad[2][1][:32]), word_int(quad[3][1])
        if ZERO in (fac, t0, t1) or t0 == t1 or not 0 < fee < 1_000_000:
            continue
        rows.append((p.lower(), fac, t0, t1, fee))
    votes, fees, pools = {}, [], []
    if rows:
        chk = multicall([(fac, S_V3POOL + encode(["address", "address", "uint24"], [t0, t1, fee])) for _, fac, t0, t1, fee in rows])
        for (p, fac, _t0, _t1, fee), (ok, ret) in zip(rows, chk):
            if ok and len(ret) >= 32 and word_addr(ret[:32]) == p:
                votes[fac] = votes.get(fac, 0) + 1
                pools.append(p)
                if fee not in fees:
                    fees.append(fee)
    facs = sorted(votes, key=lambda k: -votes[k])[:MAX_FACTORIES]
    fac = facs[0] if facs else ""
    state["factory"] = {"t": now, "a": fac, "all": facs, "pools": pools, "fees": fees[:4]}
    return fac


def fees_of(state):
    """手数料の段：ふつうの 4 つ ＋ 相手のプールの fee()（4 つに無いもの）。いつも 4 の倍数の数にはしない（呼ぶ側が長さで割る）。"""
    extra = [f for f in (state.get("factory") or {}).get("fees", []) if f not in V3_FEES]
    return tuple(V3_FEES) + tuple(extra[:2])


def find_routes(state, coll, loan, now):
    """担保 → 借入の資産のルート候補 [[(pool, 0, tokenOut), ...], ...]。直のプール、そのあと WHYPE・USDC を挟む 2 段。
    プールは相手のプールと同じ工場の getPool が返すものだけ、受け取る側の通貨の残高が多い順。1 時間覚える。工場が読めなければルートなし。"""
    coll, loan = coll.lower(), loan.lower()
    if coll == loan:
        return [[]]
    memo = state.setdefault("routes", {})
    c = memo.get(coll + ":" + loan)
    if c and now - c["t"] < ROUTE_TTL:
        return c["r"]
    fac = load_factory(state, now)
    if not fac:
        return []
    fees = fees_of(state)
    facs = (state.get("factory") or {}).get("all") or [fac]
    k = len(fees) * len(facs)
    legs = [(coll, loan)] + [x for m in MIDS if m.lower() not in (coll, loan) for x in ((coll, m.lower()), (m.lower(), loan))]
    res = multicall([(fc, S_V3POOL + encode(["address", "address", "uint24"], [a, b, f])) for a, b in legs for fc in facs for f in fees])
    pools = {}
    for n, (a, b) in enumerate(legs):
        got = [word_addr(r[:32]) for ok, r in res[k * n:k * n + k] if ok and len(r) >= 32]
        pools[(a, b)] = [p for p in dict.fromkeys(got) if p != ZERO]
    flat = [(leg, p) for leg, ps in pools.items() for p in ps]
    bal = multicall([(leg[1], S_BALANCE + addr_word(p)) for leg, p in flat]) if flat else []
    depth = {(leg, p): (word_int(r) if ok and len(r) >= 32 else 0) for (leg, p), (ok, r) in zip(flat, bal)}
    best = {leg: sorted([p for p in ps if depth[(leg, p)] > 0], key=lambda p: -depth[(leg, p)]) for leg, ps in pools.items()}
    routes = [[(p, 0, loan)] for p in best[(coll, loan)][:2]]
    for m in MIDS:
        m = m.lower()
        if m in (coll, loan) or not best.get((coll, m)) or not best.get((m, loan)):
            continue
        routes.append([(best[(coll, m)][0], 0, m), (best[(m, loan)][0], 0, loan)])
    routes = routes[:MAX_ROUTES]
    memo[coll + ":" + loan] = {"t": now, "r": routes}
    if len(memo) > 300:
        state["routes"] = dict(sorted(memo.items(), key=lambda kv: -kv[1]["t"])[:150])
    return routes


# ---------- 試算する取引 ----------

def liq_data(mp, borrower, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（契約 MorphoLiquidator.liquidate。route は担保 → 借入の資産）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(mp), borrower, seized, shares, [tuple(h) for h in route], min_profit])


def sim_override():
    """仮の契約アドレスに本番と同じコードを置く。slot 0 = owner（仮の送り主）、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(MORPHO)}}}


def simulate(mp, borrower, seized, shares, route):
    """→ (借入の資産で数えた利益, calldata)。リバートなら RpcError。"""
    data = liq_data(mp, borrower, seized, shares, route, 1)
    ret = call(DRY_ADDR, data, frm=DRY_OWNER, override=sim_override(), gas=SIM_GAS)
    return word_int(ret), data


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", sim_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def revert_kind(e):
    """試算のリバート → 理由コード（契約のエラーの番号から）。"""
    return REVERTS.get(e.data[:10], "sim_revert_protocol")


def best_sim(p, routes):
    """清算できる最大の分から試し、売り切れなければ担保の一部だけ取る形で試す。
    → ({"profit", "data", "route", "seized", "shares", "size"} か None, リバートの理由の数)"""
    full = plan(p["borrowed"], p["shares"], p["collateral"], p["price"], p["lltv"], 10 ** 60)["full"]
    sizes = [("full", full)] + [("1/%d" % d, (p["collateral"] // d, 0)) for d in SIZE_DIVS if p["collateral"] // d > 0]
    kinds = {}
    for label, (seized, shares) in sizes:
        best = None
        for route in routes:
            try:
                profit, data = simulate(p["mp"], p["user"], seized, shares, route)
            except RpcError as e:
                if not (e.data or "revert" in str(e).lower()):
                    raise
                k = revert_kind(e)
                kinds[k] = kinds.get(k, 0) + 1
                continue
            if best is None or profit > best["profit"]:
                best = {"profit": profit, "data": data, "route": route, "seized": seized, "shares": shares, "size": label}
        if best:
            return best, kinds
    return None, kinds


def price_fetch():
    """HYPE のドル価格（DefiLlama）。"""
    return float(SESSION.get(PRICE_URL, timeout=10).json()["coins"][PRICE_KEY]["price"])


def native_price(state, now):
    """HYPE のドル価格。ガス代の換算にだけ使う。5 分覚える。取れなければ前の値、それも無ければ 0。"""
    c = state.get("native")
    if c and now - c["t"] < 300 and c["p"] > 0:
        return c["p"]
    p = 0.0
    try:
        p = price_fetch()
    except Exception:  # noqa: BLE001
        p = 0.0
    if not 0.5 < p < 100000:
        p = float((c or {}).get("p") or 0.0)
    state["native"] = {"t": now, "p": p}
    return p


# ---------- 見張り・ログ ----------

def refresh_watch(state):
    """API から healthFactor ≤ WATCH_HF の借り手。→ {user:market: {...}}"""
    items = []
    for page in range(WATCH_PAGES):
        q = Q if page == 0 else Q.replace("marketPositions(first:1000,", f"marketPositions(first:1000, skip:{page * 1000},")
        got = (api(q, {"c": [CHAIN_ID]}).get("marketPositions") or {}).get("items", [])
        items += got
        if len(got) < 1000:
            break
    w = {}
    for it in items:
        m = it.get("market") or {}
        la, ca = m.get("loanAsset") or {}, m.get("collateralAsset") or {}
        stt = it.get("state") or {}
        if not la.get("address") or not ca.get("address") or not m.get("marketId"):
            continue
        ldec = int(la.get("decimals") or 18)
        bamt = float(stt.get("borrowAssets") or 0) / 10 ** ldec
        if bamt <= 0:
            continue
        user, mid = it["user"]["address"].lower(), m["marketId"].lower()
        w[user + ":" + mid] = {"market": mid, "user": user, "ldec": ldec, "lpx": float(stt.get("borrowAssetsUsd") or 0) / bamt}
    state["watch"] = w
    return w


def parse_liqs(logs):
    out = []
    for lg in logs:
        t = lg.get("topics") or []
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if len(t) >= 4 and t[0] == T_LIQ and len(d) >= 96:
            out.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "market": t[1].lower(),
                        "liquidator": "0x" + t[2][-40:].lower(), "user": "0x" + t[3][-40:].lower(),
                        "repaid": word_int(d, 0), "seized": word_int(d, 2)})
    return out


def scan(state, head, res):
    """他人の清算（Liquidate）のログを新しい側へ読む。"""
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
    # 12-19 13:45：Arbitrum の中継には eth_getLogs の幅が 100 ブロックまでの提供元がある（logs_range_too_large。RPC の答え
    # fb-20261219-1255-silo1-arb-dryrun で確認）。幅 10000 のままだと毎回断られて他人の清算を読めない（rpc_range）。
    # 断られたら幅を 1/4 にして覚え（下限 LOG_CHUNK_MIN）、その幅では追いつけない古い分は読み飛ばす（飛ばした数を log_skipped に出す）。
    chunk = max(LOG_CHUNK_MIN, min(LOG_CHUNK, int(state.get("log_chunk") or LOG_CHUNK)))
    if tip - state["fwd"] > chunk * FWD_CHUNKS * 4:
        state["log_skipped"] = state.get("log_skipped", 0) + (tip - chunk * FWD_CHUNKS) - state["fwd"]
        state["fwd"] = tip - chunk * FWD_CHUNKS
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": MORPHO, "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            kind = rpc_kind(e)
            fail(res, kind, "logs:" + str(e)[:120])
            if kind == "rpc_range" and chunk > LOG_CHUNK_MIN:
                state["log_chunk"] = max(LOG_CHUNK_MIN, chunk // 4)
            break
        fresh += parse_liqs(logs)
        state["fwd"] = to + 1
    return fresh


def read_positions(state, watch):
    """見張りの借り手を multicall で読む。→ [{key, user, market, mp, borrowed, shares, collateral, price, lltv, ldec, lpx}]（清算できるものだけ）"""
    params = state.setdefault("params", {})
    need = sorted({w["market"] for w in watch.values()} - set(params))
    if need:
        for m, (ok, b) in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need])):
            if ok and len(b) >= 160:
                loan, coll, oracle, irm, lltv = decode(["address", "address", "address", "address", "uint256"], b[:160])
                params[m] = [loan.lower(), coll.lower(), oracle.lower(), irm.lower(), lltv]
    keys = [k for k, w in watch.items() if w["market"] in params]
    mids = sorted({watch[k]["market"] for k in keys})
    oracles = sorted({params[m][2] for m in mids})
    res = multicall([(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids] + [(o, S_PRICE) for o in oracles]
                    + [(MORPHO, S_POS + bytes.fromhex(watch[k]["market"][2:]) + addr_word(watch[k]["user"])) for k in keys])
    mkt = {m: r for m, (ok, r) in zip(mids, res[:len(mids)]) if ok and len(r) >= 128}
    px = {o: word_int(r) for o, (ok, r) in zip(oracles, res[len(mids):len(mids) + len(oracles)]) if ok and len(r) >= 32}
    out = []
    for k, (ok, r) in zip(keys, res[len(mids) + len(oracles):]):
        w = watch[k]
        mp = params[w["market"]]
        if not ok or len(r) < 96 or w["market"] not in mkt or not px.get(mp[2]):
            continue
        shares, collateral = word_int(r, 1), word_int(r, 2)
        borrowed = to_assets_up(shares, word_int(mkt[w["market"]], 2), word_int(mkt[w["market"]], 3))
        if shares > 0 and collateral > 0 and liquidatable(borrowed, collateral, px[mp[2]], mp[4]):
            out.append({"key": k, "user": w["user"], "market": w["market"], "mp": mp, "borrowed": borrowed, "shares": shares,
                        "collateral": collateral, "price": px[mp[2]], "lltv": mp[4], "ldec": w["ldec"], "lpx": w["lpx"]})
    return out


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, fresh, watched_before, res):
    """他人の清算と見比べる：先にプラスの試算ができていた → won_race、見張っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        key = lq["user"] + ":" + lq["market"]
        ep = eps.get(key)
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(key, None)
        elif key in watched_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    watched_before = set(state.get("watch", {}))
    try:
        watch = refresh_watch(state)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied", str(e)[:140])
        watch = state.get("watch", {})
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, watched_before, res)
    liq = read_positions(state, watch) if watch else []
    eps = state.setdefault("episodes", {})
    live_keys = {p["key"] for p in liq}
    for k in [k for k in eps if k not in live_keys]:
        eps.pop(k)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    native_usd = native_price(state, t0) if liq else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if liq else 0
    skip = {k: u for k, u in state.get("skip", {}).items() if u > t0 and k in live_keys}
    state["skip"] = skip
    liq.sort(key=lambda p: -p["borrowed"] / 10 ** p["ldec"] * p["lpx"])
    # 12-19 17:50：売れない担保 1 つ（0xd0ee0cf3、借り手 216 人が全員 sim_revert_swap）に試算の枠を使い切り、ほかの市場まで回らなかった。
    # 担保ごとに止める（止めた人数は coll_blocked_positions に出す）
    cb = {c: t for c, t in state.get("coll_block", {}).items() if t > t0}
    state["coll_block"] = cb
    res["coll_blocked_positions"] = sum(1 for p in liq if p["mp"][1].lower() in cb and p["key"] not in skip)
    todo = [p for p in liq if p["key"] not in skip and p["mp"][1].lower() not in cb][:MAX_CANDIDATES]
    cands, reverts, positive_now = [], {}, 0
    read_sec = time.time() - t0
    # 12-19 13:50：試算の時間は、読み終わったここから数える（前は step の始めから。読みに 40 秒近くかかる回は 1 件しか試算できなかった）
    deadline = time.time() + STEP_BUDGET_SEC
    for p in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        mp, user, lpx, ldec = p["mp"], p["user"], p["lpx"], p["ldec"]
        if lpx <= 0 or native_usd <= 0:
            fail(res, "price_unreliable")
            continue
        pl = plan(p["borrowed"], p["shares"], p["collateral"], p["price"], p["lltv"], 10 ** 60)
        potential = pl["full_repay"] * (lif_of(p["lltv"]) - 1) / 10 ** ldec * lpx
        if potential < MIN_POTENTIAL_USD:
            fail(res, "dust_skipped")
            skip[p["key"]] = t0 + SKIP_LONG_SEC["dust_skipped"]
            continue
        c = {"user": user, "market": p["market"][:18], "loan": mp[0], "coll": mp[1], "block": head,
             "debt_usd": round(p["borrowed"] / 10 ** ldec * lpx, 4), "potential_usd": round(potential, 4)}
        try:
            routes = find_routes(state, mp[1], mp[0], t0)
            if not routes and not (state.get("factory") or {}).get("a"):
                fail(res, "market_config_bad", "相手のプールから工場を読めない（Uniswap v3 と同じ形でない）")
            if not routes:
                fail(res, "no_route")
                c["result"] = "no_route"
                note_unsold(state, mp[1], "no_route", c["debt_usd"], c["potential_usd"])
                cands.append(c)
                skip[p["key"]] = t0 + SKIP_LONG_SEC["no_route"]
                continue
            res["opportunities"] += 1
            best, kinds = best_sim(p, routes)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for k, n in kinds.items():
            reverts[k] = reverts.get(k, 0) + n
        if not best:
            top = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
            fail(res, top)
            c["result"] = top
            if top == "sim_revert_swap":
                note_unsold(state, mp[1], top, c["debt_usd"], c["potential_usd"])
                if state["unsold"].get(mp[1].lower(), {}).get("n", 0) % COLL_BLOCK_AFTER == 0:
                    state["coll_block"][mp[1].lower()] = t0 + SKIP_LONG_SEC["sim_revert_swap"]
            cands.append(c)
            skip[p["key"]] = t0 + SKIP_LONG_SEC.get(top, SKIP_FAIL_SEC)
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = best["profit"] / 10 ** ldec * lpx          # 借入の資産で数えた利益（オラクルの評価ではない）をドルに直す
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        final = liq_data(mp, user, best["seized"], best["shares"], best["route"], min_profit_for(best["profit"], cost, lpx, ldec))
        c.update({"result": "sim_ok", "size": best["size"], "hops": len(best["route"]), "profit_loan": str(best["profit"]),
                  "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "calldata": {"to": "MorphoLiquidator（未デプロイ）", "selector": "0x" + final[:4].hex(), "bytes": len(final)}})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[p["key"]] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        if p["key"] not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[p["key"]] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "log_chunk": state.get("log_chunk", LOG_CHUNK), "log_skipped": state.get("log_skipped", 0),
        "watching": len(watch), "liquidatable": len(liq), "skipped_positions": len(liq) - len(todo),
        "factory": (state.get("factory") or {}).get("a"), "factories": (state.get("factory") or {}).get("all", []), "venue_pools_ok": (state.get("factory") or {}).get("pools", []),
        "mark": "callback_atomic（元手なし。本番の liq_morpho_base と同じ契約のコードで、清算 → プールで売る → 返す の 1 取引を eth_call。利益は借入の資産の増分）",
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": reverts,
        "native_usd": round(native_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2), "read_sec": round(read_sec, 2),
        "unsold_colls": [[k, v["kind"], v["n"], v["debt_usd"], v["potential_usd"]]
                         for k, v in sorted(state.get("unsold", {}).items(), key=lambda kv: -kv[1]["potential_usd"])[:8]],
    })


def note_unsold(state, coll, kind, debt_usd, potential_usd):
    """Uniswap v3 で売れなかった担保を覚える（12-19 13:58：長く飛ばすと candidates から消えるので、どの担保に売り場が要るかを成績に残す）。"""
    m = state.setdefault("unsold", {})
    e = m.setdefault(coll.lower(), {"n": 0, "kind": kind, "debt_usd": 0.0, "potential_usd": 0.0})
    e["n"] += 1
    e["kind"] = kind
    e["debt_usd"] = max(e["debt_usd"], round(debt_usd, 2))
    e["potential_usd"] = max(e["potential_usd"], round(potential_usd, 4))
    if len(m) > 200:
        state["unsold"] = dict(sorted(m.items(), key=lambda kv: -kv[1]["potential_usd"])[:100])


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 本番の契約 MorphoLiquidator の実行後のコード（live/bots/liq_morpho_base/MorphoLiquidator.json の deployedBytecode の写し。solc 0.8.24）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063b8dde51b146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b610077610072366004610eda565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b6366004610f04565b610147565b60405190815260200161009f565b6100776100d7366004611000565b6104f8565b60015461008b906001600160a01b031681565b6100776100fd366004611048565b6106c8565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b031683610748565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610215576101c86020890189611097565b6001600160a01b031684846101de6001826110cd565b8181106101ed576101ed6110e6565b90506060020160400160208101906102059190611097565b6001600160a01b03161415610247565b6102226020890189611097565b6001600160a01b031661023b60408a0160208b01611097565b6001600160a01b031614155b156102655760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61027860208a018a611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e091906110fa565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103086040850160208601611097565b8b8b60405160200161031c93929190611126565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161034b9594939291906111f7565b60408051808303815f875af1158015610366573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038a919061129a565b505f905061039b60208b018b611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156103df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061040391906110fa565b9050818111610412575f61041c565b61041c82826110cd565b92508383101561044e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104795761047961046860208c018c611097565b5f546001600160a01b031683610748565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104b160208d018d611097565b6104c160408e0160208f01611097565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105155750600254600114155b1561053357604051630d84beff60e31b815260040160405180910390fd5b5f806105418385018561132a565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae91906110fa565b9050825f5b8351811015610610576105e08482815181106105d1576105d16110e6565b6020026020010151868561082d565b92508381815181106105f4576105f46110e6565b60209081029190910101516040015194508491506001016105b3565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610655573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067991906110fa565b9050878110156106a65760405163ba0e3cc360e01b81526004810182905260248101899052604401610445565b6001546106be9083906001600160a01b03168a610d10565b5050505050505050565b6003546001600160a01b0316331415806106eb57506003546001600160a01b0316155b806106f95750600254600114155b1561071757604051630d84beff60e31b815260040160405180910390fd5b5f8085136107255783610727565b845b600454909150610741906001600160a01b03163383610748565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107a39190611425565b5f604051808303815f865af19150503d805f81146107dc576040519150601f19603f3d011682016040523d82523d5f602084013e6107e1565b606091505b509150915081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b155b1561074157604051631fa04fcd60e11b815260040160405180910390fd5b5f8115806108505750826001600160a01b031684604001516001600160a01b0316145b1561086e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108da91906110fa565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a16578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb08308387816109615773fffd8963efd1fc6a506488495d951d5263988d25610968565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f3919061129a565b5050600380546001600160a01b0319908116909155600480549091169055610c90565b856020015160ff16600103610a9f5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a74573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9891906110fa565b9250610bf8565b856020015160ff16600203610ae6578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a59565b856020015160ff16600303610bdf575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b5a9190611475565b50915091505f8084610b7f57826001600160701b0316846001600160701b0316610b94565b836001600160701b0316836001600160701b03165b90925090505f610ba6896103e56114c1565b905080610bb5846103e86114c1565b610bbf91906114d8565b610bc983836114c1565b610bd391906114eb565b97505050505050610bf8565b60405163c4c321d160e01b815260040160405180910390fd5b610c0685875f015186610748565b5f8082610c1457845f610c17565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c77575f80fd5b505af1158015610c89573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cd8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfc91906110fa565b610d0691906110cd565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d6991611425565b5f604051808303815f865af19150503d805f8114610da2576040519150601f19603f3d011682016040523d82523d5f602084013e610da7565b606091505b5091509150811580610dd55750805115801590610dd5575080806020019051810190610dd39190611440565b155b15610df357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e01575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e589190611425565b5f604051808303815f865af19150503d805f8114610e91576040519150601f19603f3d011682016040523d82523d5f602084013e610e96565b606091505b50909250905081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b6001600160a01b0381168114610ed7575f80fd5b50565b5f8060408385031215610eeb575f80fd5b8235610ef681610ec3565b946020939093013593505050565b5f805f805f805f878903610140811215610f1c575f80fd5b60a0811215610f29575f80fd5b5087965060a0880135610f3b81610ec3565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115610f66575f80fd5b818a0191508a601f830112610f79575f80fd5b813581811115610f87575f80fd5b8b6020606083028501011115610f9b575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f8083601f840112610fcb575f80fd5b50813567ffffffffffffffff811115610fe2575f80fd5b602083019150836020828501011115610ff9575f80fd5b9250929050565b5f805f60408486031215611012575f80fd5b83359250602084013567ffffffffffffffff81111561102f575f80fd5b61103b86828701610fbb565b9497909650939450505050565b5f805f806060858703121561105b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561107f575f80fd5b61108b87828801610fbb565b95989497509550505050565b5f602082840312156110a7575f80fd5b81356110b281610ec3565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110e0576110e06110b9565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561110a575f80fd5b5051919050565b803560ff81168114611121575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b8981101561119a57813561116181610ec3565b8516835260ff611172838601611111565b16848401528682013561118481610ec3565b851683880152918501919085019060010161114e565b50909a9950505050505050505050565b5f5b838110156111c45781810151838201526020016111ac565b50505f910152565b5f81518084526111e38160208601602086016111aa565b601f01601f19169290920160200192915050565b5f610120873561120681610ec3565b6001600160a01b03908116845260208901359061122282610ec3565b908116602085015260408901359061123982610ec3565b908116604085015260608901359061125082610ec3565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e08401528061010084015261128e818401856111cc565b98975050505050505050565b5f80604083850312156112ab575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156112f3576112f36112bc565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611322576113226112bc565b604052919050565b5f80604080848603121561133c575f80fd5b833561134781610ec3565b925060208481013567ffffffffffffffff80821115611364575f80fd5b818701915087601f830112611377575f80fd5b813581811115611389576113896112bc565b611397848260051b016112f9565b8181528481019250606091820284018501918a8311156113b5575f80fd5b938501935b828510156114145780858c0312156113d0575f80fd5b6113d86112d0565b85356113e381610ec3565b81526113f0868801611111565b878201528786013561140181610ec3565b81890152845293840193928501926113ba565b508096505050505050509250929050565b5f82516114368184602087016111aa565b9190910192915050565b5f60208284031215611450575f80fd5b815180151581146110b2575f80fd5b80516001600160701b0381168114611121575f80fd5b5f805f60608486031215611487575f80fd5b6114908461145f565b925061149e6020850161145f565b9150604084015163ffffffff811681146114b6575f80fd5b809150509250925092565b80820281158282048414176110e0576110e06110b9565b808201808211156110e0576110e06110b9565b5f8261150557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220c3657adaff18f9d345c7ad44ad23e60772dead1f357f025060b5f6b8f1c4725f64736f6c63430008180033"
