"""fb_auction_comet_multi：Compound v3（Comet）が引き取った担保の割引売りを、6 チェーンで見て、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-comet-buycollateral-crash-day.md）：
  0xf000042d2b48921c234f15d167e7874f594f303e（Optimism・Arbitrum・Polygon で同じ番地。Comet.buyCollateral で買い、同じ取引で売る）
    取引 0x8b1d76797711b31942e9b3b56b62f8c1d00f2c89e7ad1f5a0f435ed46781aca7（Optimism、4,719 USDT で wstETH を買い +0.0735 WETH。引き取りから 1,351 ブロック＝約 45 分 後）
    取引 0xa5d2b2076b3b3abd6d21f5326f9011914cf27954980ae2c37a9599eb7df13139（Arbitrum、31,999 USDT、+0.624 WETH。引き取りから 1,911 ブロック 後）
前の単位 auction_paper_comet は、静かな日の 1,819 回で機会 0 として止めたもの。引き取りは値下がりの日にまとまって出る（12-05 の約 10 時間に 4 チェーンで買い取り 1,198 件）。

しくみ：割れた口座は absorb で Comet に引き取られ、担保は Comet の在庫になる。準備金が目標より少ない間、誰でも buyCollateral で割引の値段で買える。
やること（1 回）：チェーンごとに在庫を 1 回のまとめ読みで見る → 在庫があれば CometBuyer.buy(...)（live/Contract.sol：Aave v3 のフラッシュローン → 買う → 売る → 返す）を
  道 × 額でまとめて試す → 送る係が見込む費用が 1 回の上限に収まるものから、いちばん残るものを選ぶ（12-23 P174）→ ガス後プラスなら依頼（intents）を出す → 在庫が減ったら、他人の買い取りと見比べて won_race / lost_race を数える。
自分では引き取り（absorb）を起こさない（引き取りと同じ取引で買う速さ勝負には入らない）。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_auction_comet_multi"
RELAY = "http://127.0.0.1:8545/paper/"
EARNERS = ("0xf000042d2b48921c234f15d167e7874f594f303e",)

ZERO = "0x" + "0" * 40
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
UNI = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
PANCAKE = "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865"
# comets：base が換金できるお金（USDC・USDT・WETH）のものだけ。native_src：native の値段を読む (Comet, 資産)
# v3＝getPool(a,b,uint24)、cl＝getPool(a,b,int24)、alg＝poolByPair(a,b)。pools：相手の受領書にあった売り場 (番地, 種類, 渡すもの, 受け取るもの)
CHAINS = {
    "optimism": {
        "comets": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x995e394b8b2437ac8ce61ee0bc610d617962b214", "0xe36a30d249f7761327fd973001a32010b521b6fd"),
        "lender": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "weth": "0x4200000000000000000000000000000000000006",
        "usdc": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
        "native_src": ("0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "0x4200000000000000000000000000000000000006"),
        "v3": (UNI, "0x9c6522117e2ed1fe5bdb72bb0ed5e3f2bde7dbe0"), "cl": ("0xcc0bddb707055e04e497ab22a59c2af4391cd12f", "0xfeab42d90055db3a0616249f76b6002d72266778"), "alg": (),
        "pools": (("0xb90b9b1f91a01ea22a182cd84c1e22222e39b415", 5, "0x1f32b1c2345538c0c6f582fcb022739c4a194ebb", "0x4200000000000000000000000000000000000006"),),
        "l1_usd": 0.01, "min_usd": 5.0},
    "arbitrum": {
        "comets": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0xa5edbdd9646f8dff606d7448e414884c7d905dca",
                   "0x6f7d514bbd4aff3bcd1140b7344b32f063dee486", "0xd98be00b5d27fc98112bde293e487f8d4ca57d07"),
        "lender": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "weth": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
        "usdc": "0xaf88d065e77c8cc2239327c5edb3a432268e5831",
        "native_src": ("0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"),
        "v3": (UNI, PANCAKE), "cl": ("0x88a60ee77392577c355c0acb2a8d476d5a4ec03a",), "alg": ("0x1a3c9b1d2f0529d97f2afc5136cc23e58f1fd35b",),
        "pools": (("0x6eb2dc694eb516b16dc9fbc678c60052bbdd7d80", 5, "0x5979d7b546e38e414f7e9822514be443a4800529", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"),),
        "l1_usd": 0.0, "min_usd": 5.0,
        "l1_number": True},
    "base": {
        "comets": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x46e6b214b524310239732d51387075e0e70970bf"),
        "lender": "0xa238dd80c259a72e81d7e4664a9801593f98d1c5", "weth": "0x4200000000000000000000000000000000000006",
        "usdc": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
        "native_src": ("0xb125e6687d4313864e53df431d5425969c15eb2f", "0x4200000000000000000000000000000000000006"),
        "v3": ("0x33128a8fc17869897dce68ed026d694621f6fdfd", PANCAKE), "cl": ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", "0x9cb220581b91b0c83223012fe69688b92ad07a76"), "alg": (),
        "pools": (("0x11c1fbd4b3de66bc0565779b35171a6cf3e71f59", 7, "0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22", "0x4200000000000000000000000000000000000006"),
                  ("0xfac15a759d0f887bc7f5ab874491258cf6ec8ace", 5, "0x236aa50979d5f3de3bd1eeb40e81137f22ab794b", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf")),
        "l1_usd": 0.01, "min_usd": 5.0},
    "polygon": {
        "comets": ("0xf25212e676d1f7f89cd72ffee66158f541246445", "0xaeb318360f27748acb200ce616e389a6c9409a07"),
        "lender": "0x794a61358d6845594f94dc1db02a252b5b4814ad", "weth": "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619",
        "usdc": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
        "native_src": ("0xaeb318360f27748acb200ce616e389a6c9409a07", "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"),
        "v3": (UNI, "0x917933899c6a5f8e37f31e19f92cdbff7e8ff0e2", "0x91e1b99072f238352f59e58de875691e20dc19c1"), "cl": (), "alg": ("0x411b0facc3489691f28ad58c47006af5e3ab3a28",), "pools": (), "l1_usd": 0.0, "min_usd": 5.0},
    "ethereum": {
        "comets": ("0xc3d688b66703497daa19211eedff47f25384cdc3", "0xa17581a9e3356d9a858b789d68b4d866e593ae94", "0x3afdc9bca9213a35503b077a6072f3d0d5ab0840"),
        "lender": "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2", "weth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
        "usdc": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
        "native_src": ("0xc3d688b66703497daa19211eedff47f25384cdc3", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"),
        "v3": (UNI, PANCAKE), "cl": (), "alg": (), "pools": (), "l1_usd": 0.0, "min_usd": 100.0},
    # 12-23：12-05 の買い取り 3 件（0xa571bb54…・0x0b7a2547…）は全部小さい（合わせて 約 27 ドル）。相手の売り場 0x586733…・0x903753… は PancakeSwap の工場から見つかる
    "linea": {
        "comets": ("0x8d38a3d6b3c3b7d96d6536da7eef94a9d7dbc991",),
        "lender": "0xc47b8c00b0f69a36fa203ffeac0334874574a8ac", "weth": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
        "usdc": "0x176211869ca2b568f2a7d4ee941e073a821ee1ff",
        "native_src": ("0x8d38a3d6b3c3b7d96d6536da7eef94a9d7dbc991", "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f"),
        "v3": ("0x31fafd4889fa1269f7a13a66ee0fb458f27d72a9", PANCAKE), "cl": ("0xae334f70a7fc44fcc2df9e6a37bc032497cf80f1",), "alg": (), "pools": (), "l1_usd": 0.0, "min_usd": 5.0},
}
V3_FEES = (100, 500, 2500, 3000, 10000)
CL_TICKS = (1, 10, 50, 100, 200)

DRY_ADDR = "0x00000000000000000000000000000000000fc0e7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
MARKET_TTL, ROUTES_TTL = 6 * 3600, 6 * 3600
WARM_SEC = 20                                   # 静かな間に、1 チェーンにつきこの秒数ごとに 1 組ずつ道を調べておく（在庫が出てから探すと最初の数秒を失う）
MAX_ROUTES, TOP_ROUTES = 20, 3
FRACS = ((1, 1), (1, 2), (1, 5), (1, 20))      # 在庫のうち買う割合
ABS_USD = (300.0, 1000.0, 3000.0, 10000.0, 15000.0, 20000.0, 25000.0, 30000.0, 40000.0, 50000.0, 70000.0, 100000.0, 300000.0)      # 割合のほかに試す額（ドル）。売り場が浅いときは小さい額だけ黒字になる
NO_PROFIT = 2 ** 255                            # 届かない最低利益（まとめて試すとき）
PROBE_BATCH, PROBE_GAS, SIM_GAS = 8, 30_000_000, 8_000_000
GAS_FALLBACK = 1_200_000
# 送る係（live/ai_live.py の execute・fees・fit_fee）が 1 回の費用をどう見込むか。値は live/limits.yaml の写し（12-23）。上げ下げはここではしない
TX_LIMIT_USD = 5.0                              # x_per_tx_usd（12-23 オーナー許可で 2 → 5、P174）。これを超える見込みの取引は送られない
TX_ROOM = 0.999                                 # 送る係が上限に掛ける余り
# live/limits.yaml の max_gas_gwei の写し。無いチェーンは価格の上限なし。12-24：表が 12-22〜23 に上がったのに古いままだった（ethereum 0.7・arbitrum 3・base 0.85・polygon 500・optimism 0.5）
GAS_CAP_GWEI = {"ethereum": 2.0, "arbitrum": 5.0, "base": 2.0, "polygon": 3000.0, "optimism": 2.0}
FEE_HEADROOM = 1.15                             # 見てから送るまでに基本料金が上がる分（12-05 の Arbitrum は 1 秒で 約 7%、送るまで 0.6〜3.4 秒）
ONE_GAS, MAX_GAS_ASKS = 1_600_000, 16           # このガスまで払えるなら、いちばん良い 1 つだけ見積もる。払えないときに 1 度に見積もる候補の数
MAX_LOTS = 3                                    # 1 回に 1 チェーンで試算する在庫の数（大きい順）
STEP_BUDGET_SEC = 24
SLOW_SEC = 3                                    # これより長くかかって、しかも読めなかったチェーンは、REST_SEC 休ませる。読めたなら遅くても休ませない（在庫を見落とす）（12-23 14:20：Polygon の「枠が無い」の返事が約 20 秒かかり、1 回が 20.3 秒だった）
REST_SEC = 30                                   # 返事をしないチェーンは、この秒数だけ休ませる（1 つの遅いチェーンが、ほかの依頼を待たせない）
INTENT_REPEAT_SEC = 45                          # 同じ在庫がまだ黒字なら、この秒数ごとに依頼を出し直す
MAX_INTENTS = 3
RACE_BLOCKS = 5000                              # 在庫が減ったときに買い取りのログを見る幅の上限

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


HOP = "(address,uint8,address)[]"
S_BUY = sel("buy(address,address,uint256," + HOP + ",uint256)")
S_NEP = sel("NotEnoughProfit(uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_BLOCK = sel("getBlockNumber()")
S_BASE, S_SCALE, S_NUM, S_INFO = sel("baseToken()"), sel("baseScale()"), sel("numAssets()"), sel("getAssetInfo(uint8)")
S_STOCK, S_QUOTE, S_PRICE = sel("getCollateralReserves(address)"), sel("quoteCollateral(address,uint256)"), sel("getPrice(address)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL, S_CLPOOL, S_ALGPOOL = sel("getPool(address,address,uint24)"), sel("getPool(address,address,int24)"), sel("poolByPair(address,address)")
T_BUY = "0x" + kec(b"BuyCollateral(address,address,uint256,uint256)").hex()
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("Unsold(address,uint256)").hex(): ("sim_revert_swap", "Unsold"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NotForSale()").hex(): ("sim_revert_protocol", "NotForSale"),
    "0x" + sel("InsufficientReserves()").hex(): ("sim_revert_protocol", "InsufficientReserves"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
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


def rpc(chain, method, params, timeout=5):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(chain, to, data, frm=None, override=None, block="latest", gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if gas:
        tx["gas"] = hex(gas)
    if frm:
        tx["from"] = frm
    # まとめて試すとき（ガスの上限つき）だけ長く待つ
    return bytes.fromhex(rpc(chain, "eth_call", [tx, block] + ([override] if override else []), timeout=12 if gas else 5)[2:])


def multicall(chain, calls, block="latest"):
    out = []
    for i in range(0, len(calls), 120):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + 120]]
        out += list(decode(["(bool,bytes)[]"], call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block))[0])
    return out


def words(*a):
    return b"".join(encode(["address" if isinstance(x, str) else "uint256"], [x]) for x in a)


def word_addr(b, i=0):
    return "0x" + bytes(b)[32 * i + 12:32 * i + 32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def good(x):
    return x[0] and len(x[1]) >= 32


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


# ---------- 市場・在庫 ----------

def load_market(state, chain, now):
    """Comet ごとの base と、売り物になりうる資産（値段の窓口つき）を読む。"""
    m = state.setdefault("market", {}).get(chain)
    if m and now - m["t"] < MARKET_TTL:
        return m
    comets, calls = CHAINS[chain]["comets"], []
    for c in comets:
        calls += [(c, S_BASE), (c, S_SCALE), (c, S_NUM)]
    head = multicall(chain, calls)
    if not all(good(x) for x in head):
        raise ValueError("market_config_bad")
    out, todo = {}, []
    for k, c in enumerate(comets):
        out[c] = {"base": word_addr(head[3 * k][1]), "scale": word_int(head[3 * k + 1][1]), "assets": {}}
        todo += [(c, i) for i in range(min(word_int(head[3 * k + 2][1]), 30))]
    for (c, _), x in zip(todo, multicall(chain, [(c, S_INFO + words(i)) for c, i in todo])):
        if x[0] and len(x[1]) >= 128:                    # (番号, 資産, 値段の窓口, 桁, …)
            out[c]["assets"][word_addr(x[1], 1)] = {"feed": word_addr(x[1], 2), "scale": word_int(x[1], 3)}
    src, tok = CHAINS[chain]["native_src"]
    if tok not in out[src]["assets"]:
        raise ValueError("market_config_bad")
    m = {"t": now, "comets": out}
    state["market"][chain] = m
    return m


def quote_unit(chain, v):
    """値段を聞くときの base の量と、そのドル（WETH 建ては None＝WETH の値段）。"""
    return (v["scale"], None) if v["base"] == CHAINS[chain]["weth"] else (v["scale"] * 1000, 1000.0)


def read_stock(chain, m, block="latest"):
    """→ (ブロック, native のドル, WETH のドル, {"comet|資産": 在庫}, {"comet|資産": 値段の答え}, {在庫が読めなかった "comet|資産"})。1 回のまとめ読み。"""
    src, tok = CHAINS[chain]["native_src"]
    keys = [(c, a) for c, v in m["comets"].items() for a in v["assets"]]
    # WETH の値段：その資産を持つ Comet のうち、ドル建て（base が WETH でない）ものから読む
    weth = CHAINS[chain]["weth"]
    wsrc = next((c for c, v in m["comets"].items() if v["base"] != weth and weth in v["assets"]), None)
    calls = [(MULTICALL3, S_BLOCK), (src, S_PRICE + words(m["comets"][src]["assets"][tok]["feed"]))]
    calls.append((wsrc, S_PRICE + words(m["comets"][wsrc]["assets"][weth]["feed"])) if wsrc else calls[1])
    r = multicall(chain, calls + [(c, S_STOCK + words(a)) for c, a in keys]
                  + [(c, S_QUOTE + words(a, quote_unit(chain, m["comets"][c])[0])) for c, a in keys], block)
    if not all(good(x) for x in r[:3]):
        raise RpcError({"message": "stock unreadable"})
    head = word_int(r[0][1])
    if CHAINS[chain].get("l1_number"):       # Arbitrum は契約の中の block.number が Ethereum の番号になる（12-23 に 26,690,938 と返った）
        head = int(rpc(chain, "eth_blockNumber", []), 16)
    return (head, word_int(r[1][1]) / 1e8, word_int(r[2][1]) / 1e8,
            {f"{c}|{a}": word_int(x[1]) for (c, a), x in zip(keys, r[3:]) if good(x) and word_int(x[1]) > 0},
            {f"{c}|{a}": word_int(x[1]) for (c, a), x in zip(keys, r[3 + len(keys):]) if good(x)},
            {f"{c}|{a}" for (c, a), x in zip(keys, r[3:]) if not good(x)})


def lots_of(chain, m, stock, weth_usd, quotes):
    """在庫を base の額とドルにする（Comet が今つける割引の値段で割る）。大きい順。"""
    out = []
    for k, have in stock.items():
        c, a = k.split("|")
        v, q = m["comets"][c], quotes.get(k, 0)
        if q:
            unit, usd = quote_unit(chain, v)
            n = have / q
            out.append({"key": k, "comet": c, "asset": a, "base": v["base"], "scale": v["scale"], "stock": have,
                        "need": int(unit * n * 0.9999), "usd": (usd or weth_usd) * n, "base_usd": 1.0 if usd else weth_usd})
    return sorted(out, key=lambda x: -x["usd"])


# ---------- 道 ----------

def direct_pools(chain, a, b):
    """a → b の直のプール [(pool, 種類)]。b の残高が多い順。相手が使ったものは必ず入れる。"""
    cfg, qs = CHAINS[chain], []
    fixed = [(p, k) for p, k, x, y in cfg["pools"] if (x, y) == (a, b)]
    for f in cfg["v3"]:
        qs += [(f, S_V3POOL + words(a, b, x)) for x in V3_FEES]
    for f in cfg["cl"]:
        qs += [(f, S_CLPOOL + words(a, b, x)) for x in CL_TICKS]
    qs += [(f, S_ALGPOOL + words(a, b)) for f in cfg["alg"]]
    out, seen = [], {p for p, _ in fixed}
    for x in multicall(chain, qs):
        p = word_addr(x[1]) if good(x) else ZERO
        if p != ZERO and p not in seen:
            seen.add(p)
            out.append((p, 0))
    if len(out) > 1:
        bal = [word_int(x[1]) if good(x) else 0 for x in multicall(chain, [(b, S_BALANCE + words(p)) for p, _ in out])]
        out = [pk for _, pk in sorted(zip(bal, out), key=lambda x: -x[0])]
    return fixed + out


def find_routes(chain, asset, base):
    """担保 → base の道。直、中継 1 つ（WETH・USDC）、3 段（→ WETH → USDC → base）。組ごとに深い方から 2 つずつ。"""
    cfg, seen = CHAINS[chain], {}
    weth, usdc = cfg["weth"], cfg["usdc"]

    def pools(a, b):
        if (a, b) not in seen:
            seen[a, b] = direct_pools(chain, a, b)
        return seen[a, b]

    routes = [[[p, k, base]] for p, k in pools(asset, base)[:3]]
    for p, k, x, y in cfg["pools"]:           # 相手の売り場が別の担保に替えるもの（Base の tBTC → cbBTC）は、そこから先へ
        if x == asset and y not in (weth, usdc, base):
            routes += [[[p, k, y], [*q, base]] for q in pools(y, base)[:3]]
            routes += [[[p, k, y], [*q, weth], [*r, base]] for q in pools(y, weth)[:2] for r in pools(weth, base)[:1] if base != weth]
    for mid in (weth, usdc):
        if mid not in (asset, base):
            routes += [[[*x, mid], [*y, base]] for x in pools(asset, mid)[:3] for y in pools(mid, base)[:2]]
    if asset != weth and asset != usdc and base not in (weth, usdc):
        routes += [[[*x, weth], [*y, usdc], [*z, base]] for x in pools(asset, weth)[:2] for y in pools(weth, usdc)[:1] for z in pools(usdc, base)[:2]]
    return routes[:MAX_ROUTES]


def routes_for(state, chain, lot, now):
    key = f"{chain}|{lot['asset']}|{lot['base']}"
    c = state.setdefault("routes", {}).get(key)
    if c and (c["r"] or now - c["t"] < 600):    # 古くても、在庫があるときは調べ直さずに使う（調べ直しは warm が静かな間にやる）
        return c["r"]
    r = find_routes(chain, lot["asset"], lot["base"])
    state["routes"][key] = {"t": now, "r": r}
    return r


def warm(state, chain, m, now):
    """静かな間に、まだ調べていない（か、いちばん古い）組の道を 1 つ調べる。→ (調べた組, 全部の組)"""
    rs = state.setdefault("routes", {})
    keys = list(dict.fromkeys(f"{chain}|{a}|{v['base']}" for v in m["comets"].values() for a in v["assets"]))
    old = min(keys, key=lambda k: rs.get(k, {}).get("t", 0), default=None)
    t = state.setdefault("warm_t", {})
    if old and now - rs.get(old, {}).get("t", 0) >= ROUTES_TTL and now - t.get(chain, 0) >= WARM_SEC:
        t[chain] = now
        _, a, b = old.split("|")
        r = find_routes(chain, a, b)
        rs[old] = {"t": now, "r": r or rs.get(old, {}).get("r", [])}
    return sum(k in rs for k in keys), len(keys)


# ---------- 試算 ----------

def dry_override(chain, owner=None):
    """未デプロイの契約を仮のアドレスに置く state override（owner・lender・weth は slot 0〜2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    vals = (owner or DRY_OWNER, CHAINS[chain]["lender"], CHAINS[chain]["weth"])
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate(vals)}}}


def buy_data(lot, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。"""
    return S_BUY + encode(["address", "address", "uint256", HOP, "uint256"], [lot["comet"], lot["asset"], amount, [tuple(h) for h in route], min_profit])


def amounts_of(lot):
    xs = {lot["need"] * n // d for n, d in FRACS} | {int(x / lot["base_usd"] * lot["scale"]) for x in ABS_USD if x < lot["usd"]}
    return sorted((x for x in xs if x > 0), reverse=True)


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit。試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    if p_usd <= 0:
        return max(1, profit)
    return max(1, min(profit, max(profit // 2, int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1)))


def probe(chain, lot, jobs, reverts, block="latest", deadline=None):
    """(道, 額) をまとめて試す。届かない最低利益を渡すので、どれも取り消され（互いに影響しない）、取り消しの中身から実際の利益が分かる。
    owner の欄だけ、読み取りの中で Multicall3 に置き換える。→ [{route, amount, profit}]"""
    out, override = [], dry_override(chain, MULTICALL3)

    def part(js):
        if deadline and time.time() > deadline:       # ガス切れの分割で持ち時間を使い切らない
            reverts.append(("budget_cut", "budget_cut"))
            return
        calls = [(DRY_ADDR, buy_data(lot, x, rt, NO_PROFIT)) for rt, x in js]
        try:
            res = decode(["(bool,bytes)[]"], call(chain, MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]),
                                                  override=override, block=block, gas=PROBE_GAS))[0]
        except RpcError as e:
            if len(js) > 1 and ("gas" in str(e).lower() or "timeout" in str(e).lower()):       # 重すぎる → 半分に割る
                part(js[:len(js) // 2])
                part(js[len(js) // 2:])
                return
            reverts.append(classify_revert(e))
            return
        for (rt, x), (_, r) in zip(js, res):
            if bytes(r[:4]) == S_NEP and len(r) >= 68:
                out.append({"route": rt, "amount": x, "profit": word_int(r[4:])})
            else:
                reverts.append(classify_revert(RpcError({"message": "execution reverted", "data": "0x" + bytes(r).hex()})))

    with ThreadPoolExecutor(3) as ex:                   # まとまりどうしは関係ないので同時に聞く
        list(ex.map(part, [jobs[i:i + PROBE_BATCH] for i in range(0, len(jobs), PROBE_BATCH)]))
    return out


def send_cost(gas, fee, px):
    """送る係が見込む 1 回の費用（ドル）。gas は見積もり、fee は (基本料金, チップ, ガス価格の上限か None)（wei）。live/ai_live.py と同じ式：
    ガスは 1.2 倍。1 ガスの値段は 基本料金 × 2 + チップ。上限の額に入らなければ、基本料金 × 1.125 + チップ まで下げてよい。"""
    base, tip, cap = fee
    gas, cap = int(gas * 1.2), base * 2 + tip if cap is None else cap
    top_fee, tip = min(base * 2 + tip, cap), min(tip, cap)
    if top_fee < cap:                               # 上限の表に無いチェーンは、送る係も下げない（基本料金の 2 倍のまま）
        room = int(TX_LIMIT_USD * TX_ROOM / px * 1e18 / gas)
        if room >= (top_fee - tip) * 9 // 16 + tip:
            top_fee = min(top_fee, room)
    return gas * top_fee / 1e18 * px


def fits(gas, fee, px, headroom=FEE_HEADROOM):
    """基本料金が headroom 倍に上がっても、送る係の見込みが 1 回の上限に収まるか。"""
    return send_cost(gas, (int(fee[0] * headroom), fee[1], fee[2]), px) <= TX_LIMIT_USD


def read_fee(chain):
    """→ (ガス価格, (基本料金, チップ, 上限))。基本料金が読めなければ、ガス価格で代える。"""
    def ask(method, params):
        try:
            return rpc(chain, method, params)
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(2) as ex:
        blk, tip = ex.submit(ask, "eth_getBlockByNumber", ["latest", False]), ex.submit(ask, "eth_maxPriorityFeePerGas", [])
        price = int(rpc(chain, "eth_gasPrice", []), 16)
        blk, tip = blk.result(), int(tip.result() or "0x0", 16)
    cap = GAS_CAP_GWEI.get(chain)
    return price, (int((blk or {}).get("baseFeePerGas") or hex(price), 16), tip, None if cap is None else int(cap * 1e9))


def spread(xs, n):
    """順番を保ったまま、端から端まで n 個以内に間引く。"""
    return xs if len(xs) <= n else [xs[i * (len(xs) - 1) // (n - 1)] for i in range(n)]


def choose(chain, lot, got, fee, px, block="latest"):
    """試した (道, 額) から出すものを決める。→ ({route, amount, profit, data, gas, over}, 確認の答え か None)
    送る係の見込みが 1 回の上限に収まるもののうち、ガス代の後にいちばん残るもの。値上がりの余り（FEE_HEADROOM）まで見て無ければ、いまの基本料金で収まるもの。どれも収まらなければ、今までどおり利益が最大のもの（over = True）。"""
    best = {}
    for g in sorted(got, key=lambda g: -g["profit"]):
        if g["profit"] > 0:
            best.setdefault((g["amount"], len(g["route"])), g)      # 段の数が違えばガスも違うので、額と段の数ごとに 1 つ
    cands = [{**g, "data": buy_data(lot, g["amount"], g["route"])} for g in best.values()]
    if not cands:
        return None, None
    usd = lambda g: g["profit"] / lot["scale"] * lot["base_usd"] - g["gas"][0] * (fee[0] + fee[1]) / 1e18 * px  # noqa: E731
    with ThreadPoolExecutor(MAX_GAS_ASKS + 1) as ex:                # 本番と同じ取引の確認と、ガスの見積もりは同時に聞く（窓は数秒しか開かない）
        check = ex.submit(confirm, chain, cands[0]["data"], block)

        def ask(xs):
            for g, gas in zip(xs, ex.map(lambda g: gas_of(chain, g["data"], block), xs)):
                g["gas"] = gas

        def fit(room):
            return [g for g in cands if g.get("gas", (0, ""))[1] == "estimate" and fits(g["gas"][0], fee, px, room)]
        ask(cands[:1] if fits(ONE_GAS, fee, px) else spread(cands, MAX_GAS_ASKS))
        rest = [g for g in cands if "gas" not in g]
        if not fit(FEE_HEADROOM) and rest and cands[0]["gas"][1] == "estimate":
            ask(spread(rest, MAX_GAS_ASKS))
        ok = fit(FEE_HEADROOM) or fit(1)
        pick = max(ok, key=usd) if ok else cands[0]
        pick["over"] = not ok and pick["gas"][1] == "estimate"
        return pick, check.result() if pick is cands[0] else confirm(chain, pick["data"], block)


def confirm(chain, data, block="latest"):
    """本番と同じ取引（最低利益 0）の試算。→ 利益か、読めなかった理由（RpcError）。"""
    try:
        return decode(["uint256"], call(chain, DRY_ADDR, data, frm=DRY_OWNER, override=dry_override(chain), block=block, gas=SIM_GAS))[0]
    except RpcError as e:
        return e


def simulate(state, chain, lot, now, deadline, reverts, fee, px, block="latest"):
    """全部の道を 2 通りの額で比べ、良い道だけ残りの額も試す。最後に、送る係の上限に収まる中でいちばん良いものを本番と同じ取引で確かめる。
    fee は (ガス価格, (基本料金, チップ, 上限)) を返す関数（試している間に読み終わる）。"""
    routes = routes_for(state, chain, lot, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    amounts = amounts_of(lot)
    first = [amounts[len(amounts) // 2]] + ([amounts[-1]] if len(amounts) > 1 else [])
    got = probe(chain, lot, [(rt, x) for x in first for rt in routes], reverts, block, deadline)
    top = []
    for g in sorted(got, key=lambda g: -g["profit"]):
        if g["route"] not in top:
            top.append(g["route"])
    rest = [x for x in amounts if x not in first]
    if rest and top and time.time() < deadline:       # いちばん小さい額でも通らなければ、大きい額は試さない
        got += probe(chain, lot, [(rt, x) for x in rest for rt in top[:TOP_ROUTES]], reverts, block, deadline)
    if not any(g["profit"] > 0 for g in got):
        return None
    pick, profit = choose(chain, lot, got, fee()[1], px, block)
    if isinstance(profit, RpcError):
        reverts.append(classify_revert(profit))
        return None
    return {**pick, "profit": profit}


def gas_of(chain, data, block="latest"):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc(chain, "eth_estimateGas", [tx, block, dry_override(chain)]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


# ---------- 1 回 ----------

def judge_races(state, chain, gone, lo, hi, res):
    """在庫が減った売り物（gone：{鍵: 数え始めるブロック}）を、買い取りのログと見比べる。先にガス後プラスの試算ができていた → won_race、できていなかった → lost_race。"""
    eps = state.setdefault("episodes", {})
    try:
        logs = rpc(chain, "eth_getLogs", [{"address": sorted({k.split("|")[0] for k in gone}), "topics": [T_BUY],
                                           "fromBlock": hex(max(lo, hi - RACE_BLOCKS)), "toBlock": hex(hi)}]) or []
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), f"{chain}:logs:{e}")
        return
    cum, by = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0}), state.setdefault("buyers", {})
    for lg in logs:
        t = lg.get("topics") or []
        if len(t) < 3:
            continue
        who, key, blk = "0x" + t[1][-40:].lower(), f"{lg['address'].lower()}|0x{t[2][-40:].lower()}", int(lg["blockNumber"], 16)
        if key not in gone or blk < gone[key]:
            continue
        by[who] = by.get(who, 0) + 1
        ep = eps.get(f"{chain}|{key}")
        kind = "won_race" if ep and blk > ep["block"] else "lost_race"
        cum[kind] += 1
        base = int((lg.get("data") or "0x0")[2:66] or "0", 16)
        state["races"] = (state.get("races", []) + [{"chain": chain, "key": key[:10] + "|" + key[43:53], "tx": lg.get("transactionHash"), "block": blk, "who": who,
                                                     "base": str(base), "kind": kind, "our_block": ep and ep["block"], "our_net": ep and ep["net_usd"]}])[-20:]
    state["buyers"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:30])


def one_chain(state, chain, t0, res):
    m = load_market(state, chain, t0)
    head, native_usd, weth_usd, stock, quotes, miss = read_stock(chain, m)
    last = state.setdefault("stock", {}).get(chain) or {}
    old, at = last.get("s") or {}, last.get("at") or {}      # 12-27：在庫が読めなかった売り物（miss）は 0 とみなさず、前の値と、最後に読めたブロック（at）を残す
    gone = {k: at.get(k, last["b"]) + 1 for k, v in old.items() if k not in miss and int(v) > stock.get(k, 0)}
    if gone:
        judge_races(state, chain, gone, min(gone.values()), head, res)
    eps, asked, row = state.setdefault("episodes", {}), state.setdefault("asked", {}), {"head": head, "lots": 0, "stock_usd": 0.0}
    state["stock"][chain] = {"b": head, "s": {k: str(v) for k, v in {**{k: old[k] for k in miss if k in old}, **stock}.items()},
                             "at": {k: at.get(k, last["b"]) for k in miss if k in old}}
    lots = lots_of(chain, m, stock, weth_usd, quotes)
    row["stock_usd"] = round(sum(x["usd"] for x in lots), 2)
    res["chains"][chain] = row
    todo = [x for x in lots if x["usd"] >= CHAINS[chain]["min_usd"]]
    row["lots"] = len(todo)
    unread = miss | {k for k in stock if k not in quotes}      # 在庫か値段が読めなかっただけのものは、機会を消さない（次に読めたときに、もう 1 回数えてしまう）
    for k in [k for k in eps if k.startswith(chain + "|") and k.split("|", 1)[1] not in {x["key"] for x in todo} | unread]:
        eps.pop(k)
    if not todo:
        row["routes"] = "%d/%d" % warm(state, chain, m, t0)
        return
    if not (0.01 < native_usd < 100000 and 0.01 < weth_usd < 100000):
        fail(res, "price_unreliable", chain)
        return
    pool = ThreadPoolExecutor(1)
    price = pool.submit(read_fee, chain)      # 試算と同時に聞く
    pool.shutdown(wait=False)
    deadline = t0 + STEP_BUDGET_SEC
    for lot in todo[:MAX_LOTS]:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        ek, reverts = f"{chain}|{lot['key']}", []
        res["opportunities"] += ek not in eps and ek not in state.setdefault("seen_lots", {})
        state.setdefault("seen_lots", {})[ek] = int(t0)
        best = simulate(state, chain, lot, t0, deadline, reverts, price.result, native_usd)
        for _, name in reverts:
            res["revert_detail"][name] = res["revert_detail"].get(name, 0) + 1
        c = {"chain": chain, "comet": lot["comet"], "asset": lot["asset"], "stock_usd": round(lot["usd"], 2), "block": head}
        res["candidates"] = (res["candidates"] + [c])[:8]
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_negative"]
            c["result"] = max(set(kinds), key=kinds.count)
            fail(res, c["result"])
            if not any(k.startswith("rpc_") or k == "budget_cut" for k in kinds):      # 12-27：通信の失敗・時間切れが混ざる回は、黒字でなくなったとは言えない
                eps.pop(ek, None)
            continue
        gas, src = best["gas"]
        gas_price, fee = price.result()
        p_usd = best["profit"] / lot["scale"] * lot["base_usd"]
        cost = gas * gas_price / 1e18 * native_usd + CHAINS[chain]["l1_usd"]
        net = p_usd - cost
        c.update({"result": "sim_ok", "amount": str(best["amount"]), "hops": len(best["route"]), "profit_usd": round(p_usd, 6), "gas": gas, "gas_src": src,
                  "gas_usd": round(cost, 6), "net_usd": round(net, 6), "send_usd": round(send_cost(gas, fee, native_usd), 4), "over_limit": best["over"]})
        if net <= 0:
            fail(res, "sim_negative")
            eps.pop(ek, None)
            continue
        res["sim_positive_now"] += 1
        res["over_limit_now"] += best["over"]           # 1 回の上限（TX_LIMIT_USD）に収まるものが無かった在庫の数。依頼は出すが、送る係が見送る見込み
        if t0 - asked.get(ek, 0) >= INTENT_REPEAT_SEC:
            res["offers"].append((net, ek, {"chain": chain, "why": f"Comet {lot['comet'][:8]} の {lot['asset'][:8]} 純益 {net:.4f} ドル",
                                            "data": "0x" + buy_data(lot, best["amount"], best["route"], min_profit_floor(best["profit"], p_usd, cost)).hex()}))
        if ek not in eps:             # 同じ在庫の同じ機会は 1 回だけ数える
            eps[ek] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "chains": {}, "candidates": [],
           "revert_detail": {}, "sim_positive_now": 0, "over_limit_now": 0, "offers": []}
    state["seen_lots"] = {k: t for k, t in state.get("seen_lots", {}).items() if t0 - t < 3600}      # 1 時間見えなかった在庫は、次に出たら新しい機会
    state["asked"] = {k: t for k, t in state.get("asked", {}).items() if t0 - t < 3600}
    for k in ("market", "stock", "episodes", "routes"):
        state.setdefault(k, {})

    rest = state.setdefault("rest", {})

    def run(chain):
        if t0 < rest.get(chain, 0):
            res["chains"][chain] = {"rest": True}
            return
        ok = False
        try:
            one_chain(state, chain, t0, res)
            ok = True
        except ValueError as e:
            fail(res, "market_config_bad" if "market_config_bad" in str(e) else "rpc_denied", f"{chain}:{e}")
            res["errors"] += "market_config_bad" in str(e)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), f"{chain}:{type(e).__name__}:{e}")
        sec, row = time.time() - t0, res["chains"].setdefault(chain, {})
        row["sec"] = round(sec, 2)
        if sec > SLOW_SEC and not ok:
            rest[chain] = time.time() + REST_SEC

    with ThreadPoolExecutor(max_workers=len(CHAINS)) as ex:      # 遅い 1 つのチェーンが、ほかを待たせない
        list(ex.map(run, list(CHAINS)))
    offers = sorted(res.pop("offers"), key=lambda x: -x[0])[:MAX_INTENTS]
    if offers:                    # 12-27：出した時刻は選んだ分だけに付ける（全部に付けると、枠に入らなかった在庫が、依頼していないのに 45 秒出ない）
        state["asked"].update({ek: int(t0) for _, ek, _ in offers})
        res["intents"] = [x for _, _, x in offers]
    if not res["candidates"]:
        fail(res, "no_opportunity")
    by = state.get("buyers", {})
    res.update({"race_cum": state.get("race_cum"), "races_last": state.get("races", [])[-3:], "open_episodes": len(state["episodes"]),
                "top_buyers": list(by.items())[:5], "earner_seen": sum(by.get(e, 0) for e in EARNERS), "sec": round(time.time() - t0, 2)})
    return res


# CometBuyer の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースとの一致を確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80637a4e4ecf116100575780637a4e4ecf1461011e5780638da5cb5b1461013d578063afcfb72a1461015b578063bcead63e14610188578063fa461e33146100c6575f80fd5b80631b11d0ff1461009257806323a69e75146100c65780632c8958f6146100c65780633fc8cef3146100e7575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac366004611323565b6101a7565b60405190151581526020015b60405180910390f35b3480156100d1575f80fd5b506100e56100e036600461139a565b61043f565b005b3480156100f2575f80fd5b50600254610106906001600160a01b031681565b6040516001600160a01b0390911681526020016100bd565b348015610129575f80fd5b506100e56101383660046113e9565b61049e565b348015610148575f80fd5b505f54610106906001600160a01b031681565b348015610166575f80fd5b5061017a610175366004611413565b6104e3565b6040519081526020016100bd565b348015610193575f80fd5b50600154610106906001600160a01b031681565b6001545f906001600160a01b0316331415806101cc57506001600160a01b0384163014155b806101da5750600354600114155b156101f857604051630d84beff60e31b815260040160405180910390fd5b5f80806102078587018761153b565b9250925092506102188a848b610858565b60405163e4e6e77960e01b81526001600160a01b0383811660048301525f6024830152604482018b905230606483015284169063e4e6e779906084015f604051808303815f87803b15801561026b575f80fd5b505af115801561027d573d5f803e3d5ffd5b5050505061028c8a845f610858565b6040516370a0823160e01b815230600482015282905f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102d2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f69190611648565b90505f5b8351811015610354576103278482815181106103185761031861165f565b60200260200101518484610a32565b915083818151811061033b5761033b61165f565b60209081029190910101516040015192506001016102fa565b506040516370a0823160e01b81523060048201525f906001600160a01b038e16906370a0823190602401602060405180830381865afa158015610399573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103bd9190611648565b90506103c98b8d611687565b81101561040257806103db8c8e611687565b60405163ba0e3cc360e01b8152600481019290925260248201526044015b60405180910390fd5b61042c8d60015f9054906101000a90046001600160a01b03168d8f6104279190611687565b610858565b5060019c9b505050505050505050505050565b6004546001600160a01b03163314158061046257506004546001600160a01b0316155b806104705750600354600114155b1561048e57604051630d84beff60e31b815260040160405180910390fd5b61049884846111d3565b50505050565b5f546001600160a01b031633146104c8576040516330cd747160e01b815260040160405180910390fd5b5f546104df9083906001600160a01b031683611202565b5050565b5f80546001600160a01b0316331461050e576040516330cd747160e01b815260040160405180910390fd5b6003541561052f57604051633ef3337560e01b815260040160405180910390fd5b5f876001600160a01b031663c55dae636040518163ffffffff1660e01b8152600401602060405180830381865afa15801561056c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061059091906116a0565b905083158061059f5750600384115b806105bb5750806001600160a01b0316876001600160a01b0316145b8061060b57506001600160a01b03811685856105d86001826116c2565b8181106105e7576105e761165f565b90506060020160400160208101906105ff91906116d5565b6001600160a01b031614155b156106295760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610672573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106969190611648565b6001546040519192506001600160a01b0316906342b0b77c90309085908b906106c9908f908f908e908e906020016116f0565b6040516020818303038152906040525f6040518663ffffffff1660e01b81526004016106f99594939291906117a2565b5f604051808303815f87803b158015610710575f80fd5b505af1158015610722573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa15801561076a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061078e9190611648565b905081811161079d575f6107a7565b6107a782826116c2565b9350848410156107d45760405163c7cdcdad60e01b815260048101859052602481018690526044016103f9565b5f60035580156107f5575f546107f59084906001600160a01b031683611202565b886001600160a01b03168a6001600160a01b03167fbf77fd13a39d14dc0da779342c14105c38d9a5d0c60f2caa22f5fd1d5525416d8a87604051610843929190918252602082015260400190565b60405180910390a35050509695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916108b191611801565b5f604051808303815f865af19150503d805f81146108ea576040519150601f19603f3d011682016040523d82523d5f602084013e6108ef565b606091505b509150915081158061091d575080511580159061091d57508080602001905181019061091b919061181c565b155b1561093b57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610949575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b1790529151918716916109a09190611801565b5f604051808303815f865af19150503d805f81146109d9576040519150601f19603f3d011682016040523d82523d5f602084013e6109de565b606091505b509092509050811580610a0d5750805115801590610a0d575080806020019051810190610a0b919061181c565b155b15610a2b57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f811580610a555750826001600160a01b031684604001516001600160a01b0316145b15610a735760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610abb573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610adf9190611648565b6040516370a0823160e01b81523060048201529091505f9084906001600160a01b038716906370a0823190602401602060405180830381865afa158015610b28573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b4c9190611648565b610b5691906116c2565b90505f86604001516001600160a01b0316866001600160a01b0316109050866020015160ff165f03610c92578651600480546001600160a01b039283166001600160a01b0319918216811790925560058054938a16939091169290921790915563128acb0830838881610bdd5773fffd8963efd1fc6a506488495d951d5263988d25610be4565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610c4b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c6f919061183b565b5050600480546001600160a01b03199081169091556005805490911690556110a8565b866020015160ff16600303610e22575f80885f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610ce2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d069190611873565b50915091505f8084610d2b57826001600160701b0316846001600160701b0316610d40565b836001600160701b0316836001600160701b03165b90925090505f610d528a6103e56118bf565b905080610d61846103e86118bf565b610d6b9190611687565b610d7583836118bf565b610d7f91906118d6565b9850610d8f8b8d5f01518c611202565b5f8087610d9d578a5f610da0565b5f8b5b8f5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610e00575f80fd5b505af1158015610e12573d5f803e3d5ffd5b50505050505050505050506110a8565b6004876020015160ff1610158015610e4257506007876020015160ff1611155b1561108f57610e5586885f015187610858565b866020015160ff16600403610eea578651604051630f7c084960e21b81525f60048201819052600160248301526044820188905260648201526001600160a01b0390911690633df02124906084015b6020604051808303815f875af1158015610ec0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ee49190611648565b50611011565b866020015160ff16600503610f3d578651604051630f7c084960e21b8152600160048201525f602482018190526044820188905260648201526001600160a01b0390911690633df0212490608401610ea4565b866020015160ff16600603610f90578651604051630b68372160e31b81525f60048201819052600160248301526044820188905260648201526001600160a01b0390911690635b41b90890608401610ea4565b8651604051630b68372160e31b8152600160048201525f602482018190526044820188905260648201526001600160a01b0390911690635b41b908906084016020604051808303815f875af1158015610feb573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061100f9190611648565b505b61101f86885f01515f610858565b471561108a5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015611072575f80fd5b505af1158015611084573d5f803e3d5ffd5b50505050505b6110a8565b60405163c4c321d160e01b815260040160405180910390fd5b60408088015190516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa1580156110f0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111149190611648565b61111e91906116c2565b6040516370a0823160e01b81523060048201529094505f906001600160a01b038816906370a0823190602401602060405180830381865afa158015611165573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111899190611648565b9050828111156111c8578661119e84836116c2565b604051633c85dd3960e11b81526001600160a01b03909216600483015260248201526044016103f9565b505050509392505050565b5f8083136111e157816111e3565b825b6005549091506111fd906001600160a01b03163383611202565b505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f9283929087169161125d9190611801565b5f604051808303815f865af19150503d805f8114611296576040519150601f19603f3d011682016040523d82523d5f602084013e61129b565b606091505b5091509150811580610a0d5750805115801590610a0d575080806020019051810190610a0b919061181c565b6001600160a01b03811681146112db575f80fd5b50565b5f8083601f8401126112ee575f80fd5b50813567ffffffffffffffff811115611305575f80fd5b60208301915083602082850101111561131c575f80fd5b9250929050565b5f805f805f8060a08789031215611338575f80fd5b8635611343816112c7565b955060208701359450604087013593506060870135611361816112c7565b9250608087013567ffffffffffffffff81111561137c575f80fd5b61138889828a016112de565b979a9699509497509295939492505050565b5f805f80606085870312156113ad575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156113d1575f80fd5b6113dd878288016112de565b95989497509550505050565b5f80604083850312156113fa575f80fd5b8235611405816112c7565b946020939093013593505050565b5f805f805f8060a08789031215611428575f80fd5b8635611433816112c7565b95506020870135611443816112c7565b945060408701359350606087013567ffffffffffffffff80821115611466575f80fd5b818901915089601f830112611479575f80fd5b813581811115611487575f80fd5b8a602060608302850101111561149b575f80fd5b602083019550809450505050608087013590509295509295509295565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156114ef576114ef6114b8565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561151e5761151e6114b8565b604052919050565b803560ff81168114611536575f80fd5b919050565b5f805f606080858703121561154e575f80fd5b8435611559816112c7565b935060208581013561156a816112c7565b935060408681013567ffffffffffffffff80821115611587575f80fd5b818901915089601f83011261159a575f80fd5b8135818111156115ac576115ac6114b8565b6115ba858260051b016114f5565b8181528581019250606090910283018501908b8211156115d8575f80fd5b928501925b818410156116375786848d0312156115f3575f80fd5b6115fb6114cc565b8435611606816112c7565b8152611613858801611526565b8782015285850135611624816112c7565b81870152835292860192918501916115dd565b809750505050505050509250925092565b5f60208284031215611658575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b8082018082111561169a5761169a611673565b92915050565b5f602082840312156116b0575f80fd5b81516116bb816112c7565b9392505050565b8181038181111561169a5761169a611673565b5f602082840312156116e5575f80fd5b81356116bb816112c7565b5f606080830160018060a01b03808916855260208189166020870152604060606040880152838885526080880190508994505f5b89811015611770578535611737816112c7565b8516825260ff611748878601611526565b16848301528286013561175a816112c7565b8516828401529486019490860190600101611724565b509b9a5050505050505050505050565b5f5b8381101561179a578181015183820152602001611782565b50505f910152565b5f60018060a01b03808816835280871660208401525084604083015260a0606083015283518060a08401526117de8160c0850160208801611780565b61ffff93909316608083015250601f91909101601f19160160c001949350505050565b5f8251611812818460208701611780565b9190910192915050565b5f6020828403121561182c575f80fd5b815180151581146116bb575f80fd5b5f806040838503121561184c575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611536575f80fd5b5f805f60608486031215611885575f80fd5b61188e8461185d565b925061189c6020850161185d565b9150604084015163ffffffff811681146118b4575f80fd5b809150509250925092565b808202811582820484141761169a5761169a611673565b5f826118f057634e487b7160e01b5f52601260045260245ffd5b50049056fea26469706673582212206909c14151a49e6875ea79c862a1da48a53d1dd89a23cb612ddbd90e5597002764736f6c63430008180033"
