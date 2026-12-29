"""fb_liq_morpho_yv_katana：Katana の Morpho（0xd50f2dff…8abc）の、担保が ERC-4626 の金庫の株（Yearn の yvvbUSDC・yvvbETH・yUSD・yvvbUSDT・yvvbWBTC・yvAUSD）の 6 市場の清算を、元手なし・同じ取引の中で「金庫に払い戻す（redeem）→ 要ればプール 1 つで替える → 返す」形で試算する paper の単位。

純益は paper（試算）だけ。本番の送信は 0 回。作り手：earner-fable-pc（2026-12-25）。この単位は鍵を持たず送信もしない。土台は bots/fb_liq_morpho_sp_xlayer（写し。import はしない）。
期待値：ふだんは 0。値下がりの日に yvvbETH・yvvbWBTC の市場で 1 件 0.5〜数十ドル（清算のおまけ 4.4〜7.4% × 返済。12-03〜12-05 ごろの値下がりでは 5 件・返済 計 約 5,720 ドル）。大口が割れた時は 1 件 約 1,100 ドル（下の 0x6badd159…）。全期間 126 件。
うまくいっている印：nearest に借り手が並ぶ・vault_cash_usd が 6 市場とも出る・割れた人が居る回に sim_ok と模擬の依頼が出る・race_cum の won_race が 1 以上。
だめな印：割れた人が居るのに no_route・vault_no_cash・sim_revert_redeem だけが続く。errors が続く。lost_race だけが増える。
待っている出来事：(1) ETH・BTC の値下がり（yvvbETH・yvvbWBTC の市場。最後は 12-05 ごろのブロック 49,733,357）、(2) 利息で割れる小口（最後はブロック 50,821,625＝12-18 ごろ、yvAUSD の 9.6 ドル）、
  (3) yvvbUSDC の市場の 0x55a65149…（借金 約 25,670 ドル・健全度 1.0076。vbUSDT の利息と金庫の利回りの差で少しずつ近づく。時刻の見込みは成績表の next_cross_sec）。一度きり：いいえ。
なぜ：fb_liq_morpho_katana はこの 6 市場の借り手を見張っているが、担保（金庫の株）に DEX の売り場が無く no_route になる（12-25 10:19 の成績表で no_route 206 回。
  yvAUSD の 0x0f3192e3…は健全度 0.9989・借金 106 ドルで割れたまま）。6 市場の借金は合計 約 89 万ドル（12-25、market() で読んだ）で、候補を出せる単位は 0 だった。
まねた相手（12-25、公開ノード rpc.katana.network の受領書。金庫の株は取引の中で燃やされ＝払い戻され、中身を Uniswap v3 型のプールで替えて返している）：
  契約 0x5725fa5c46d5109f5fe5654c84d0ea1d37b227be（関数 0x4d05c245、送り主 0x0e8407125e4f56c88d755d8d49a4da87559b3eaf。この 6 市場で 25 件）：
    0x6badd159438c8c371d46faf4dcbe5ec34ff78f53edb39792f4649c451dd94701（ブロック 25,688,252、yvvbUSDT の市場）：25,272.20 vbUSDC を返済 → 担保 26,012.608 株を払い戻して 26,377.25 vbUSDT
    → プール 0x5f88eeb3…（vbUSDC/vbUSDT 0.01%）で 26,376.73 vbUSDC → 余り 1,104.53 vbUSDC を 0.559 vbETH に替えた。ガス 0.0722 ETH（高い優先手数料で競っている）。
  契約 0x285d0eabef1c8910f93f32bb88cbae0f6932f703（関数 0x452c3a99、送り主 0x6b80b3b4b6104ab67e9a828055e0571f2f3f75ac）：
    0x17d97ea4fa4aaa545662c102d44a8b5db8082bfda554743bbc9ec090c1ffb001（ブロック 50,110,126、yvvbUSDC の市場）：10.777949 vbUSDT を返済 → 担保 10.911540 株 → 11.246869 vbUSDC → 同じプールで 11.253003 vbUSDT
    → 残り +0.475054 vbUSDT（0x30baccd6…へ）。ガス 943,261・0.0000722 ETH（約 0.11 ドル）。
  ほかの呼び手（Liquidate の印、全期間 126 件）：0x24373cca…（19 件）・0xfed6096f…（18 件）・0xb4970704…（yUSD の 20 件）・0xecace9cf…（7 件。fb_liq_morpho_katana がまねた相手と同じ）ほか。
確かめた（12-25、公開ノード）：yvvbUSDC は asset() = vbUSDC、手元の現金 0 でも maxRedeem(Morpho) = Morpho の持つ株の全部（840,949 株）、from = Morpho の redeem(1e10 株) の eth_call が通り 1.0309 倍の vbUSDC が出る（手数料なし）。
  値段の係の値は 1.03158（払い戻しの率 1.03095 より 0.06% 高い＝おまけ 4.4% の中に収まる）。vbUSDC/vbUSDT のプールは手数料 0.01%・0.3%・1% の 3 つが工場にある。
確かめた 2（12-25 10:51、公開ノード。値段の係だけを「その人が 0.5% 割れる値を返す」コードに置き換えた state override で、この単位の試算を本物の Morpho・金庫・プールに通した。道が通るかの確かめで、額は値段を下げた分だけ大きく出るので利益の見積もりには使わない）：
  yvvbUSDC の 0x55a65149…は借金 25,670 ドルを全部返せた（払い戻し → vbUSDC/vbUSDT 0.01% のプール 0x5f88eeb3…）。yvvbETH の 0xdb6c1808…は 2 万ドルの刻みが通り全部（39,814 ドル）は取り消し（プール 0x2a2c512b…）。
  yvvbWBTC の 0x863d22e9…（149 ドル、プール 0x744676b3…）・yvvbUSDT の 0xe910fe62…（12.7 ドル）も通った。yvAUSD（プール 0x02cdd2dd…）だけは売ると返済に届かず取り消し（sim_revert_swap）。
未確認：この単位の試算で相手の 1 つ前のブロックを再現していない（Katana の過去の状態は公開ノードで未確認）。勝てるか（相手は高い優先手数料で競る）。yUSD の払い戻し（払い戻せる量が 0.56 しか無い。借り手も知らないので試せていない）。借り手の全員（SEEDS は 6 人。scan・scan_back が足す）。
  Katana は live/ai_live.py の CASH に無い（送る直前の確認が中継で通るかは依頼 earner-fable-pc-20261225-1032-guard-katana の答え待ち）。足されるまで、審査が通っても送られない。
払い戻せる量：maxWithdraw(Morpho)・maxRedeem(Morpho) を毎回読み、返済の大きさをそこで頭打ちにする。成績表の cash_usd・vault_cash_usd は金庫の中身の枚数（中身が vbETH・vbWBTC の金庫ではドルではない）。
一部だけ清算すると借り手は健全に戻ることがある。返済を小さい方から刻んで、利益（借入の通貨の増分）がいちばん大きい形を選ぶ。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import math
import re
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_yv_katana"
CHAIN = "katana"
RELAY = "http://127.0.0.1:8545/paper/katana"

MORPHO = "0xd50f2dfffd62f94ee4aed9ca05c61d0753268abc"
VBUSDC = "0x203a662b0bd271a6ed5a60edfbd04bfce608fd36"      # 6 桁（symbol()・decimals() で確かめた）
VBUSDT = "0x2dca96907fde857dd3d816880a0df407eeb2d2f2"      # 6 桁
VBETH = "0xee7d8bcfb72bc1880d0cf19822eb0a2e6577ab62"       # ラップしたガスの通貨（18 桁）
VBWBTC = "0x0913da6da4b42f538b445599b46bb4622342cf52"      # 8 桁
AUSD = "0x00000000efe302beaa2b3e6e1b18d08d69a9012a"        # 6 桁
ASSET_DEC = {VBUSDC: 6, VBUSDT: 6, AUSD: 6, VBETH: 18, VBWBTC: 8}      # 金庫の中身（asset）の桁（decimals() で確かめた）。ここに無い asset の市場は見ない
DECIMALS = {VBUSDC: 6, VBUSDT: 6}                          # 利益（借入の通貨）を残してよい通貨。どちらも 1 ドルとして数える
FACTORY = "0x203e8740894c8955cb8950759876d7e7e45e04c1"     # Katana の相手が売ったプールの工場（Uniswap v3 型。uniswapV3SwapCallback で払いを求める。fb_liq_morpho_katana と同じ）
FEES = (100, 500, 3000, 10000)
PRICE_POOL = "0x2a2c512beaa8eb15495726c235472d82effb7a6b"  # vbUSDC/vbETH 0.05%（token0 = vbUSDC）。ガス代のドル換算に使う
GAS_USD_FALLBACK = 10_000.0                                # 値段が読めないときの ETH 1 枚のドル（高めに置く＝純益を大きく見せない）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 見る市場はこの 6 つだけ（ログも topic1 で絞る）。12-25 に Morpho の CreateMarket の全 116 市場を読み、借入が vbUSDC・vbUSDT で担保が ERC-4626 の金庫の株のものを選んだ
# （avKAT＝中身が KAT の 2 市場は、払い戻しても換金できるお金にならないので入れない）。借り手は fb_liq_morpho_katana の成績表（12-25 10:19）と SEEDS から。残りは scan・scan_back が覚える
SEEDS = {
    "0x6691cdcadd5d23ac68d2c1cf54dc97ab8242d2a888230de411094480252c2ed3": ("0x27b1db60adfc0e2633fd0522c6208d6b0359603b", "0x55a6514978e8f72691454617ad187065f729d07e"),   # vbUSDT ← yvvbUSDC（借金 約 70.0 万ドル）
    "0x08f67ef41398456dbc5ff72d43c8b6f7917abfd01498a9fc6c89dabe6eb78b8c": (),                                                                                             # vbUSDC ← yvvbETH（約 9.5 万）
    "0x16ded80178992b02f7c467c373cfc9f4eee7f0356df672f6a768ec92b2ffdeff": (),                                                                                             # vbUSDC ← yUSD（約 5.8 万）
    "0xcdaf57d98c2f75bffb8f0d3f7aa79bbacda4a479c47e316aab14af1ca6d85ffc": ("0xe910fe62727f667ae3f63ba2c9abef196f8970be",),                                                # vbUSDC ← yvvbUSDT（約 1.9 万）
    "0x3a22063bd258f3f75e3135cac4ec53435dfa5b47b3d5173bb8fd5278e6c1b305": ("0x863d22e9114d7b0fc9998fc8d3091bbac6fd4efa",),                                                # vbUSDC ← yvvbWBTC（約 1.7 万）
    "0xcfac40b9f06194a33d9526f73642f6849b908c2b6d8669ad9d2d4a3e7dcb017a": ("0x0f3192e35a9f2a8b7d04d7578cc9fc3e4c1b8f73", "0xaabfb4e8e17202c8b4365524941ffc717b28f9e9"),   # vbUSDC ← yvAUSD（約 442 ドル）
}
SEEDED_TO = 51_419_000         # ここから先を新しい側として読む（12-25 の先頭 51,419,767）。ここより前は scan_back が読む

DRY_ADDR = "0x00000000000000000000000000000000000fb0e4"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 20.0            # これより小さい借金は見張らない（塵）
NEAR_HF = 1.003                # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 0.5        # 1 ブロック 1 秒
HOT_HF, FULL_EVERY_SEC = 1.1, 300      # 健全度がこれ未満の人だけ毎回読む。全員は 5 分に 1 回
SIM_GAS, GAS_FALLBACK = 6_000_000, 700_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 3, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
BACK_CHUNK, BACK_MIN, BACK_FLOOR = 500_000, 1_000, 1     # 古い側の Borrow のさかのぼり（rpc.katana.network は 0〜先頭を 1 回で返した。fb_liq_morpho_katana と同じ幅）
MC_CHUNK = 200
LADDER_USD = (1_000, 20_000, 200_000, 1_000_000, 2_000_000, 4_000_000)   # 1 回の返済の大きさ。小さい方から試し、利益が増えなくなったら止める（プールの深さで頭打ち）。借金が小さい人は「全部」だけを試す
CASH_KEEP = 0.995              # 金庫の手元の現金のうち使う割合（読んでから送るまでに減る分の余裕）
MAX_CANDIDATES = 4
RESEND_SEC = 300               # 同じ借り手・同じ状況の依頼は、この秒数は出し直さない

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256,address,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_POOL, S_BAL, S_ASSET = sel("getPool(address,address,uint24)"), sel("balanceOf(address)"), sel("asset()")
S_MAXR, S_MAXW = sel("maxRedeem(address)"), sel("maxWithdraw(address)")
# Borrow(id, caller, onBehalf, receiver, …) は id・onBehalf・receiver が indexed、Liquidate(id, caller, borrower, …) は id・caller・borrower が indexed（12-23 に公開ノードのログで確かめた）
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("BadRoute()", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"),
                                               ("RedeemFailed()", "sim_revert_redeem"), ("Leftover(address,uint256)", "sim_revert_swap"))}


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
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "does not exist" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


# ---------- Morpho の計算 ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest・wTaylorCompounded と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * E18)
    return total + total * (a + b + b * a // (3 * E18)) // E18


def debt_of(shares, total, total_shares):
    """Morpho の toAssetsUp。"""
    return (shares * (total + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def limit_of(coll, price, lltv):
    """借りてよい上限（借入の通貨）。借金がこれを超えると清算できる。"""
    return coll * price // E36 * lltv // E18


GROW_MIN_SEC, GROW_MAX_SEC = 6 * 3600, 7 * 86400


def price_growth(state, m, ts, price):
    """担保（金庫の株）の値段の伸び（1 秒あたりの割合）。6 時間ぶんの記録がたまるまでは None。
    12-24：値段は動かないと置いた見込みは「約 21 日で割れる」だったが、過去 14 日は株が年 約 3.7%・借金が年 約 3.3% で、健全度は下がっていなかった。"""
    a = state.setdefault("px_anchor", {}).setdefault(m, {"t0": ts, "p0": price})
    if ts - a["t0"] >= GROW_MAX_SEC // 2 and "t1" not in a:
        a["t1"], a["p1"] = ts, price                         # 古い方を捨てるときの次の起点
    if ts - a["t0"] >= GROW_MAX_SEC and "t1" in a:
        a["t0"], a["p0"] = a.pop("t1"), a.pop("p1")
    if ts - a["t0"] < GROW_MIN_SEC or not a["p0"]:
        return None
    return (price / a["p0"] - 1) / (ts - a["t0"])


def cross_in(p, ts, horizon=90 * 86400):
    """あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。
    担保の値段の伸び p["grow"]（1 秒あたり）があれば上限も同じ速さで伸ばす。無ければ値段は動かないと置く（割れる時刻は早めに出る）。"""
    g = p.get("grow") or 0.0

    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"] * math.exp(g * t)   # 借金は複利で増えるので、担保も複利で伸ばす
    if over(0):
        return 0
    if not over(horizon):
        return None
    lo, hi = 0, horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if over(mid) else (mid, hi)
    return hi


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


def lif_of(lltv):
    """Morpho の清算のおまけ（1e18 倍）：min(1.15, 1 / (1 − 0.3 × (1 − lltv)))。"""
    return min(115 * E18 // 100, E36 // (E18 - 3 * (E18 - lltv) // 10))


def ladder(p, cash):
    """試す大きさ（seizedAssets, repaidShares）を小さい順に。cash は金庫の手元の現金（asset の最小単位）。
    受け取る担保の値打ち（返済 × おまけ）が cash × CASH_KEEP を超える大きさは試さない（redeem が断られる）。
    刻み（LADDER_USD）→ 借金を全部（現金が足りる人）か、現金で頭打ちの大きさ。"""
    loan = p["mp"][0]
    unit = 10 ** DECIMALS[loan]
    if p.get("max_shares") is not None and p.get("px"):
        # 払い戻せる株の上限 × 値段の係の値（株 → 借入の通貨、1e36 倍）÷ おまけ。中身が ETH・BTC の金庫でも同じ式で足りる
        cap = int(p["max_shares"] * CASH_KEEP) * p["px"] // E36 * E18 // lif_of(p["mp"][4])
    else:
        cap = int(cash * CASH_KEEP) * unit // 10 ** ASSET_DEC[p["asset"]] * E18 // lif_of(p["mp"][4])     # 手元の現金だけが分かる金庫。asset 1 = 借入の通貨 1 と置く
    if cap <= 0:
        return []
    out = [(0, p["shares"] * t * unit // p["debt"]) for t in LADDER_USD if t * unit * 10 < p["debt"] * 9 and t * unit <= cap]
    last = (0, p["shares"]) if p["debt"] <= cap else (0, p["shares"] * cap // p["debt"])
    return [s for s in out if s[1]] + [last]


# ---------- 読む ----------

def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(json.dumps({m: sorted(xs) for m, xs in sorted(SEEDS.items())}).encode()).hex()[:16]


def known(state):
    n = seed_id()
    if state.get("seed_n") != n:                            # 種を足した版が動き始めたら、前から覚えている人に足す
        us = state.setdefault("users", {})
        for m, xs in SEEDS.items():
            us[m] = sorted(set(us.get(m, ())) | set(xs))
        state["seed_n"] = n
    return state["users"]


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    av = state.setdefault("assets", {})
    need = [m for m in ps if m not in av]
    for m, b in zip(need, multicall([(ps[m][1], S_ASSET) for m in need]) if need else []):
        if b:
            av[m] = "0x" + b[12:32].hex()                    # 金庫の中身（担保の asset()）
    return ps


def vault_cash(state, ps):
    """金庫から今払い戻せる額（asset の最小単位）。→ {市場: 最小単位}
    Yearn の金庫は手元の現金が 0 でも運用先から引き出して払う（12-25：yvvbUSDC は asset.balanceOf(金庫) = 0・maxRedeem(Morpho) = Morpho の持つ株の全部）。
    なので maxWithdraw(Morpho)・maxRedeem(Morpho) を先に使い、読めない金庫だけ手元の現金（asset.balanceOf(金庫)）を使う。株の上限は state["max_shares"] に置く。"""
    av = state.get("assets", {})
    ms = [m for m in ps if av.get(m) in ASSET_DEC]
    if not ms:
        return {}
    r = multicall([c for m in ms for c in ((av[m], S_BAL + pad(ps[m][1])), (ps[m][1], S_MAXW + pad(MORPHO)), (ps[m][1], S_MAXR + pad(MORPHO)))])
    out, sh = {}, state.setdefault("max_shares", {})
    for k, m in enumerate(ms):
        bal, mw, mr = r[3 * k:3 * k + 3]
        sh.pop(m, None)
        if mw and mr and len(mw) == 32 and len(mr) == 32:
            out[m], sh[m] = word(mw), word(mr)
        elif bal and word(bal):                             # 12-27：手元 0 はこの金庫のふつうの姿。払い戻せる量が読めないときは「0」でなく「読めない」（一覧に入れない）
            out[m] = word(bal)
    return out


def usd(token, amount):
    return amount / 10 ** DECIMALS[token]


def pairs_of(state, ps, hot_only):
    """読む相手。hot_only なら、前に読んだ健全度が HOT_HF 未満の人と、まだ読んだことの無い人だけ。"""
    hf = state.setdefault("hf", {})
    av = state.get("assets", {})
    return [(m, x) for m in known(state) if m in ps and ps[m][0] in DECIMALS and av.get(m) in ASSET_DEC for x in known(state)[m] if not hot_only or hf.get(x + m, 0) < HOT_HF]


def read(state, ps, pairs):
    """pairs の借り手を読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    ms = sorted({m for m, _ in pairs})
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    kept = state.setdefault("rate", {})                      # 12-27：金利が読めない回は 0 でなく前に読めた値を使う（0 だと、利息で割れた人を見落とす）
    kept.update(rate)
    out, hf = [], state.setdefault("hf", {})
    grow = {m: price_growth(state, m, ts, px[m]) if px.get(m) else None for m in ms}
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            hf[x + m] = 99.0                                  # 借金なし（次に全員を読むときまで外す）
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "asset": state["assets"][m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": kept.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4]), "grow": grow[m], "px": px[m], "max_shares": state.get("max_shares", {}).get(m)}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        hf[p["key"]] = round(min(p["hf"], 99.0), 4)
        out.append(p)
    return ts, out


def pool_for(state, now, asset, loan):
    """金庫の中身 → 借入の通貨のプール。同じ通貨なら ZERO（替えない）。工場が返すプールのうち、借入の通貨の残高がいちばん多いもの。無ければ None。"""
    if asset == loan:
        return ZERO
    memo = state.setdefault("pools", {})
    c = memo.get(asset + loan)
    if c and now - c["t"] < POOL_TTL:
        return c["p"]
    raw = multicall([(FACTORY, S_POOL + encode(["address", "address", "uint24"], [asset, loan, f])) for f in FEES])
    got = [("0x" + x[12:32].hex()) if x else ZERO for x in raw]
    real = [p for p in got if p != ZERO]
    bals = multicall([(loan, S_BAL + pad(p)) for p in real]) if real else []
    bal = [word(b) if b else 0 for b in bals]
    best = max(zip(bal, real), default=(0, None))
    pool = best[1] if best[0] else None
    short = None in raw or None in bals                     # 12-27：読めなかったプールがある回は、前のプールがあればそれを使い、6 時間でなく 1 分だけ覚える
    if short and c and c["p"]:
        pool = c["p"]
    memo[asset + loan] = {"t": now - POOL_TTL + 60 if short else now, "p": pool}
    return pool


def eth_usd(state, now):
    """ETH 1 枚のドル（vbUSDC/vbETH のプールの slot0）。10 分に 1 回読む。読めない・おかしい値なら高めの値。"""
    c = state.get("eth")
    if c and now - c["t"] < 600:
        return c["v"]
    try:
        x = int(rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, "latest"])[2:66], 16)
        raw = (x / 2 ** 96) ** 2                            # token1 / token0（最小単位）
        v = raw ** (-1 if VBUSDC < VBETH else 1) * 10 ** 12
        if not 100 < v < 50_000:
            raise ValueError(v)
    except Exception:  # noqa: BLE001
        return GAS_USD_FALLBACK
    state["eth"] = {"t": now, "v": v}
    return v


# ---------- 試算 ----------

def liq_data(p, seized, shares, pool, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", "address", "uint256"], [tuple(p["mp"]), p["user"], seized, shares, pool, min_profit])


def dry_override():
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(DRY_OWNER).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares, pool):
    """→ 利益（借入の通貨）。取り消しは RpcError。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, pool, 1).hex(), "gas": hex(SIM_GAS)}
    return int(rpc("eth_call", [tx, "latest", dry_override()]), 16)


def try_sim(p, seized, shares, pool, kinds):
    """→ 利益。契約の取り消しは None（理由を kinds に数える）。中継の失敗はそのまま上げる。"""
    try:
        return simulate(p, seized, shares, pool)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        k = REVERTS.get(e.data[:10], "sim_revert_protocol")
        kinds[k] = kinds.get(k, 0) + 1
        return None


def best_size(p, pool, cash, kinds):
    """返済を小さい方から刻んで試す。→ (利益, seized, shares, 試した回数) か None。利益が増えなくなるか取り消されたら止める（現金・プールの深さで頭打ちになる）。"""
    best, n = None, 0
    for seized, shares in ladder(p, cash):
        n += 1
        profit = try_sim(p, seized, shares, pool, kinds)
        if profit is None or (best and profit <= best[0]):
            if best:
                break
            continue
        best = (profit, seized, shares)
    return best + (n,) if best else None


def evaluate(state, res, p, head, now, cash):
    loan = p["mp"][0]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"]), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    have = cash.get(p["market"])
    if have is None:                                        # 12-27：現金が読めなかった回を「手元の現金 0」とみなさない。1 度だけ読み直し、だめなら別の理由で数える
        row["result"] = "cash_unread"
        have = vault_cash(state, {p["market"]: p["mp"]}).get(p["market"])
        if have is None:
            return fail(res, "rpc_denied", "cash:" + p["market"][:10])
    p["max_shares"] = state.get("max_shares", {}).get(p["market"])      # 12-27：払い戻せる株の上限は、今読んだ値に入れ替える（read のときは 1 つ前の回の値。0 から戻った回や初回に、返済を小さくしすぎた）
    row["cash_usd"] = round(have / 10 ** ASSET_DEC[p["asset"]], 2)
    r = pool_for(state, now, p["asset"], loan)
    if r is None:
        row["result"] = "no_route"
        return fail(res, "no_route")
    if not ladder(p, have):
        row["result"] = "vault_no_cash"                      # 金庫の手元の現金が無い（払い戻せない）
        return fail(res, "vault_no_cash")
    kinds = {}
    best = best_size(p, r, have, kinds)
    if not best:
        k = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
        row["result"] = k
        return fail(res, k)
    profit, seized, shares, row["sims"] = best
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * int(rpc("eth_gasPrice", []), 16) / E18 * eth_usd(state, now)
    net = usd(loan, profit) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": loan[:8], "hops": int(r != ZERO), "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5),
                "part": round(shares / p["shares"], 3) if shares else 0})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    # 同じ借り手・同じ状況（持分・担保・利益がほぼ同じ）の依頼は RESEND_SEC の間は出し直さない
    sent, last = state.setdefault("sent", {}), state.setdefault("sent", {}).get(p["key"])
    same = last and last["shares"] == p["shares"] and last["coll"] == p["coll"] and abs(profit - last["profit"]) * 5 <= last["profit"] and now - last["t"] < RESEND_SEC
    if not same:
        units = int(cost * 10 ** DECIMALS[loan])
        sent[p["key"]] = {"shares": p["shares"], "coll": p["coll"], "profit": profit, "t": now}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Katana の Morpho（金庫の株の担保）の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + liq_data(p, seized, shares, r, min_profit_for(profit, units)).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


# ---------- 他人の清算と新しい借り手 ----------

def scan(state, head, res):
    """新しい側の Borrow・Liquidate を読む。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手 + 市場)]"""
    users, tip, liqs = known(state), head - LOG_LAG, []
    state.setdefault("fwd", SEEDED_TO)
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ], list(SEEDS)]}]) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
        for lg in logs:
            t, m = lg["topics"], lg["topics"][1].lower()
            who = "0x" + (t[2] if t[0] == T_BORROW else t[3])[-40:].lower()
            if who not in users.setdefault(m, []):
                users[m].append(who)
            if t[0] == T_LIQ:
                liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[2][-40:].lower(), who + m))
        state["fwd"] = to + 1
    return liqs


BACK_LIMIT_RE = re.compile(r"more than (\d+) chunks of (\d+)")
BACK_NO_ARCHIVE = ("Archive requests", "missing trie node", "pruned")
BACK_PAUSE_SEC = 1800
BACK_STEPS, BACK_SEC = 12, 8     # 1 回のログ読みで続けてさかのぼる区間の数と、その上限の秒（借金の約 8 割の借り手をまだ知らないので、早く終わらせる）


def scan_back(state, res):
    """古い側の Borrow を 1 区間だけさかのぼって、借り手を覚える（SEEDS は標本から作ったので、借金の約 2 割の人しか入っていない）。断られたら幅を 4 分の 1 にして次の回に。"""
    top = state.setdefault("back", SEEDED_TO - 1)
    if top < BACK_FLOOR:
        return
    if time.time() < state.get("back_pause_until", 0):       # 提供元に古いログが無い間は、さかのぼりだけ休む（エラーに数えない）
        return
    cap = min(BACK_CHUNK, state.get("back_cap") or BACK_CHUNK)   # 中継が教えた 1 回の幅の上限（12-23：Katana は 100×40、Unichain は 1000×40）
    chunk = max(BACK_MIN, min(cap, state.get("back_chunk", cap)))
    frm = max(BACK_FLOOR, top - chunk + 1)
    try:
        logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(top), "topics": [T_BORROW, list(SEEDS)]}], 40) or []
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        lim = BACK_LIMIT_RE.search(msg)
        if lim:                                              # 「needs more than 40 chunks of 100」＝上限は 40×100。次からその幅で読む（広げて断られるのを繰り返さない）
            state["back_cap"] = state["back_chunk"] = max(BACK_MIN, int(lim.group(1)) * int(lim.group(2)))
            res["back_cap"] = state["back_cap"]
            return
        if any(k in msg for k in BACK_NO_ARCHIVE):           # 古いログを持たない提供元。30 分休む
            state["back_pause_until"] = time.time() + BACK_PAUSE_SEC
            res["back_paused"] = msg[:80]
            return
        kind = rpc_kind(e)
        fail(res, kind, "back:" + msg[:110])
        if kind == "rpc_range" and chunk > BACK_MIN:         # 数字の無い「広すぎる」：断られた幅の半分を上限として覚える（12-23：Arc は倍に広げては断られ、成功 2 回に 1 回が無駄だった）
            state["back_cap"] = res["back_cap"] = max(BACK_MIN, chunk // 2)
        state["back_chunk"] = max(BACK_MIN, chunk // 4)
        return
    users = known(state)
    for lg in logs:
        m, who = lg["topics"][1].lower(), "0x" + lg["topics"][2][-40:].lower()
        if who not in users.setdefault(m, []):
            users[m].append(who)
    state["back"], state["back_chunk"] = frm - 1, min(cap, chunk * 2)


def judge(state, liqs, res):
    """先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、見張りの外 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, by, key in liqs:
        e = eps.get(key)
        if e and e["block"] < b:
            r = "won_race"
        elif key in state.get("watched", []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        eps.pop(key, None)
        state.get("sent", {}).pop(key, None)                # 状況が変わった：次に黒字なら依頼を出し直してよい
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def worth_usd(p):
    """清算で動かせる額（ドル）＝借金と担保の値段の小さい方。担保の値段は、借りてよい上限（limit）を lltv で割り戻す。
    担保がほぼ 0 の貸し倒れは、借金が大きくても取るものが無い（12-23 paper-judge。Katana で 4 人が試算の枠を毎回ふさぎ、割れる寸前の 1 秒ごとの読み直しも止めていた）。"""
    return usd(p["mp"][0], min(p["debt"], p["limit"] * E18 // max(p["mp"][4], 1)))


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
        for _ in range(BACK_STEPS):
            at = state.get("back")
            scan_back(state, res)
            if state.get("back") == at or time.time() - now > BACK_SEC:      # 進まなかった（断られた・休み・終わり）か、時間切れ
                break
    ps = load_markets(state, now)
    full = now - state.get("full_t", 0) >= FULL_EVERY_SEC
    looks, n_read = 0, 0
    while True:
        pairs = pairs_of(state, ps, not full or looks > 0)
        ts, rows = read(state, ps, pairs) if pairs else (int(now), [])
        looks += 1
        n_read = n_read or len(pairs)
        rows = [p for p in rows if worth_usd(p) >= MIN_DEBT_USD]
        if full and looks == 1:
            state["full_t"], state["watched"] = now, [p["key"] for p in rows]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -worth_usd(p))
        near = min((p["hf"] for p in rows), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに 1 秒ごとに読み直す
        if bad or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1 or bad:                                     # 12-27：割れた人が居る回は試算の直前に読む（ログを読む間に進んだ分だけ、黒字を見つけた高さが早く記録されていた）
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    cash = {}
    try:
        cash = vault_cash(state, ps)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "cash:" + str(e)[:110])
    for p in bad[:MAX_CANDIDATES]:
        try:
            evaluate(state, res, p, head, now, cash)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
    if not bad:
        fail(res, "no_opportunity")
    eps, keys = state.setdefault("episodes", {}), {p["key"] for p in bad}
    for k in list(eps):
        if k in keys:
            eps[k].pop("gone_block", None)
        elif "gone_block" not in eps[k]:
            eps[k]["gone_block"] = head                     # 健全に戻った・取られた（取られた分は次のログ読みで数える）
        elif head - eps[k]["gone_block"] > 5000:
            del eps[k]
    for k in [k for k, v in state.get("sent", {}).items() if now - v["t"] > 6 * RESEND_SEC]:
        del state["sent"][k]
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(state.get("watched", [])), "read": n_read, "full": int(full), "liquidatable": len(bad), "looks": looks,
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]),
                "vault_cash_usd": {m[:10]: round(v / 10 ** ASSET_DEC[state["assets"][m]], 2) for m, v in cash.items()},
                "n_known": sum(len(x) for x in known(state).values()), "n_markets": len([m for m in known(state) if m in ps and ps[m][0] in DECIMALS and state.get("assets", {}).get(m) in ASSET_DEC]),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"]), 2),
                             "next_cross_sec": cross_in(p, ts), "cross_basis": "price_fixed" if p.get("grow") is None else "price_growth",
                             "coll_growth_apr": None if p.get("grow") is None else round(p["grow"] * 365 * 86400, 5)} for p in close],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk"), "back": state.get("back"), "back_chunk": state.get("back_chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:160])[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063c36cf300146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b610077610072366004610f6b565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b6366004610f95565b610147565b60405190815260200161009f565b6100776100d7366004611045565b6104dd565b60015461008b906001600160a01b031681565b6100776100fd36600461108d565b610972565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b0316836109f2565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b5f6101a46040890160208a016110dc565b6001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156101df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061020391906110fe565b905061021260208901896110dc565b6001600160a01b039081168282161490851615146102435760405163c4c321d160e01b815260040160405180910390fd5b6001600255610250610f36565b61025d60208a018a6110dc565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102a1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102c59190611119565b81526102d760408a0160208b016110dc565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa15801561031b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061033f9190611119565b60208201526040516370a0823160e01b81523060048201526001600160a01b038316906370a0823190602401602060405180830381865afa158015610386573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103aa9190611119565b816002602002018181525050610435898989898d60200160208101906103d091906110dc565b878f5f0160208101906103e391906110dc565b6020808a0151604080516001600160a01b0396871693810193909352938516938201939093529083166060820152918c16608083015260a082015260c001604051602081830303815290604052610ad7565b61045d61044560208b018b6110dc565b61045560408c0160208d016110dc565b848488610b57565b92506001600160a01b0388167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b361049760208c018c6110dc565b6104a760408d0160208e016110dc565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a250509695505050505050565b6001546001600160a01b0316331415806104fa5750600254600114155b1561051857604051630d84beff60e31b815260040160405180910390fd5b5f8080808061052986880188611130565b6040516370a0823160e01b8152306004820152949950929750909550935091505f9082906001600160a01b038816906370a0823190602401602060405180830381865afa15801561057c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105a09190611119565b6105aa9190611190565b9050805f036105cc5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038716906370a0823190602401602060405180830381865afa158015610610573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106349190611119565b6040805160248101859052306044820181905260648083019190915282518083039091018152608490910182526020810180516001600160e01b0316635d043b2960e11b17905290519192505f916001600160a01b038a1691610696916111d7565b5f604051808303815f865af19150503d805f81146106cf576040519150601f19603f3d011682016040523d82523d5f602084013e6106d4565b606091505b50509050806106f657604051635d8902e160e11b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9083906001600160a01b038a16906370a0823190602401602060405180830381865afa15801561073c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107609190611119565b61076a9190611190565b9050805f0361078c57604051635d8902e160e11b815260040160405180910390fd5b866001600160a01b0316886001600160a01b0316146108b157600380546001600160a01b03199081166001600160a01b03898116918217909355600480548c8516931683179055918916119063128acb08308385816107ff5773fffd8963efd1fc6a506488495d951d5263988d25610806565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561086d573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061089191906111f2565b5050600380546001600160a01b0319908116909155600480549091169055505b6040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156108f5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109199190611119565b90508c81101561094b5760405163ba0e3cc360e01b815260048101829052602481018e90526044015b60405180910390fd5b6001546109639089906001600160a01b03168f610d83565b50505050505050505050505050565b6003546001600160a01b03163314158061099557506003546001600160a01b0316155b806109a35750600254600114155b156109c157604051630d84beff60e31b815260040160405180910390fd5b5f8085136109cf57836109d1565b845b6004549091506109eb906001600160a01b031633836109f2565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610a4d91906111d7565b5f604051808303815f865af19150503d805f8114610a86576040519150601f19603f3d011682016040523d82523d5f602084013e610a8b565b606091505b5091509150811580610ab95750805115801590610ab9575080806020019051810190610ab79190611214565b155b156109eb57604051631fa04fcd60e11b815260040160405180910390fd5b600154604051631b1d579760e31b81526001600160a01b039091169063d8eabcb890610b0f908890889088908890889060040161125e565b60408051808303815f875af1158015610b2a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b4e91906111f2565b50505050505050565b6040516370a0823160e01b81523060048201525f9081906001600160a01b038816906370a0823190602401602060405180830381865afa158015610b9d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bc19190611119565b84519091508111610bd2575f610bde565b8351610bde9082611190565b915082821015610c0b5760405163c7cdcdad60e01b81526004810183905260248101849052604401610942565b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610c4f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c739190611119565b6020860151909150811115610cc057868560015b6020020151610c969083611190565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610942565b876001600160a01b0316866001600160a01b031614610d57576040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa158015610d1b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d3f9190611119565b6040860151909150811115610d575785856002610c87565b5f6002558115610d78575f54610d789089906001600160a01b0316846109f2565b505095945050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610ddc916111d7565b5f604051808303815f865af19150503d805f8114610e15576040519150601f19603f3d011682016040523d82523d5f602084013e610e1a565b606091505b5091509150811580610e485750805115801590610e48575080806020019051810190610e469190611214565b155b15610e6657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e74575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610ecb91906111d7565b5f604051808303815f865af19150503d805f8114610f04576040519150601f19603f3d011682016040523d82523d5f602084013e610f09565b606091505b509092509050811580610ab95750805115801590610ab9575080806020019051810190610ab79190611214565b60405180606001604052806003906020820280368337509192915050565b6001600160a01b0381168114610f68575f80fd5b50565b5f8060408385031215610f7c575f80fd5b8235610f8781610f54565b946020939093013593505050565b5f805f805f80868803610140811215610fac575f80fd5b60a0811215610fb9575f80fd5b5086955060a0870135610fcb81610f54565b945060c0870135935060e08701359250610100870135610fea81610f54565b8092505061012087013590509295509295509295565b5f8083601f840112611010575f80fd5b50813567ffffffffffffffff811115611027575f80fd5b60208301915083602082850101111561103e575f80fd5b9250929050565b5f805f60408486031215611057575f80fd5b83359250602084013567ffffffffffffffff811115611074575f80fd5b61108086828701611000565b9497909650939450505050565b5f805f80606085870312156110a0575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110c4575f80fd5b6110d087828801611000565b95989497509550505050565b5f602082840312156110ec575f80fd5b81356110f781610f54565b9392505050565b5f6020828403121561110e575f80fd5b81516110f781610f54565b5f60208284031215611129575f80fd5b5051919050565b5f805f805f60a08688031215611144575f80fd5b853561114f81610f54565b9450602086013561115f81610f54565b9350604086013561116f81610f54565b9250606086013561117f81610f54565b949793965091946080013592915050565b818103818111156111af57634e487b7160e01b5f52601160045260245ffd5b92915050565b5f5b838110156111cf5781810151838201526020016111b7565b50505f910152565b5f82516111e88184602087016111b5565b9190910192915050565b5f8060408385031215611203575f80fd5b505080516020909101519092909150565b5f60208284031215611224575f80fd5b815180151581146110f7575f80fd5b5f815180845261124a8160208601602086016111b5565b601f01601f19169290920160200192915050565b5f610120873561126d81610f54565b6001600160a01b03908116845260208901359061128982610f54565b90811660208501526040890135906112a082610f54565b90811660408501526060890135906112b782610f54565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e0840152806101008401526112f581840185611233565b9897505050505050505056fea264697066735822122009ff3f1fb1af251fa24b04db9f0aa7e3bea2748fb3ff8c790beaafe21b9e15aa64736f6c63430008180033"
