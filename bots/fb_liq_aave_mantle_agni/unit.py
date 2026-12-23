"""fb_liq_aave_mantle_agni：Mantle の Aave v3 型の貸し出し（プール 0x458F2934…1422）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-18 01:30 JST、定期の bot 作り）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/markets.json の aave_mantle。12-18 00:15 JST の版の 24 時間で清算 4 件・清算者 2 人・プラス 5.12 ドル・
遅くても取れた分 0.57 ドル。数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  契約 0xb17ac94078cc90b9a0571b43945e2c279d264054（送信者 0xf22646d6afec57f10c7aafbd4998322e4f5a254d、関数 0x3afce94c）。
  プール自身のフラッシュローン（貸し手 0x458f2934…1422）→ liquidationCall（担保 WMNT 0x78c1b0c9…4cb8、借入 0x09bc4e0d…0df9 を 70.081971 枚、
  借り手 0xe51f220d…ae44）→ 集中流動性のプール 2 段で換金（0x8fb12e95…9a71 で WMNT → 0x779ded0c…3736、0x36f66548…13ef で → 借入の資産）→ 返す。
  残り 6.058254 枚（借入の資産）。純益 +3.9882 ドル、機会が見えてから数秒後（0s+）。
  証拠の取引 0x9f04e1fc43098f48aba205fac8d5fa12f60fdcf8c942f0a2562b82c9b9832dbb（ブロック 104656018）。
  同じ形でもう 1 件：0xfb82c1ca8106351b53b0c9cb1e383a99dc074418cc9ab9f03b46472346b983f9（残り 0.897865 枚、+0.56 ドル）。
  稼ぎ手のノート：notes/earners/2026-12-17-mantle-aave-0xb17ac940-0x9efe2255.md（Opus 調査）。
まねない相手（数えるだけ）：0x9efe22553c33844cf5d40787845acd62d371d324（関数 0x89637572、自己資金・換金なし・300 秒より後、+0.48・+0.09 ドル。
  証拠 0x09ede339…8108・0x132e2611…e10f）。元手が要る形なので、この単位（取引ごと取り消せるフラッシュの形）ではまねない。
重複なし：このプールを試算する fb_・cx_・ds_ の単位も本番（リポジトリ直下の live の bots）も無い。古い liq_paper_aave・fast_aave_small は Aave 型をまとめて見る
  片側の見積もりで、本番と同じ取引の試算ではない。u_liq_missed は取られた清算を数えるだけ。機会カード liq_aave_fork:aave_mantle は blocked
  （型がルーターのアドレスを要るが、Mantle は登録が無い）。この単位はルーターを使わず、相手のプールを直に呼ぶ。
やること（1 回 = 60 秒ごと）：
  1. プールの getReservesList()・オラクル・各資産の aToken／借入トークンを読む（v2 型・v3 型のどちらの並びでも読む。読めなければ market_config_bad で止まる）。
  2. Mantle で相手たちが換金に使った集中流動性のプール（この市場の 2 つと、隣の市場の清算者のもの）の factory()・token0()・token1()・fee() を読み、
     同じ取引所（工場）と同じプールをルート探しに使う（取引所のアドレスを私は確かめられないので、証拠のプールからオンチェーンで引く）。
  3. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  4. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が最大の資産を選ぶ。
  5. AaveForkLiquidator（この単位の live の Contract.sol、未デプロイ。fb_liq_aavefork_arb の写しに、売り場の呼び戻しの名前を 3 つ足したもの）の実行後バイトコードを
     state override で仮のアドレスに置き、liquidate(...) を eth_call する。
     ＝ 借りる（相手と同じ：プール自身の flashLoanSimple。Morpho・Balancer は置かない）→ liquidationCall → プール直で換金 → 返す。
     戻り値（借入の資産で数えた利益）をプールのオラクル価格でドルにし、ガス代（eth_estimateGas × gasPrice。MNT 建て）を引く。
     ガスが見積もれなかった回はプラスに数えない（Mantle はガスの数え方がほかのチェーンと違い、決め打ちの数字を使えない）。
  6. ガス後プラスなら sim_positive_step に数え（同じ借り手の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。失敗は理由コード（fail_kind）で返す。
  7. 他人の清算（LiquidationCall）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
片側だけの見積もりは est_net_usd に入れない（入れるのは 5 の試算がガス後プラスだったものだけ）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。
自己完結（他の bot を import しない）。コードは fb_liq_aave_mantle（12-23 03:20 の版）の写し。違いは次の 2 つだけ。
12-23 03:40 JST 作り直し（earner-pc、notes/fb/2026-12-23-0345-mantle-callbacks.md）：
  1. 契約に agniSwapCallback・fusionXV3SwapCallback・butterSwapCallback を足した。元の単位の証拠の売り場 10 本（EVIDENCE_POOLS）のコードを eth_getCode で
     読むと、全部がこの 3 つのどれかを呼び、uniswapV3SwapCallback を呼ぶものは 1 本も無い＝元の契約では担保を必ず売れない。
  2. 大きい借金（PROBE_MIN_USD 以上）は 10・30・100・300 ドルだけ返す形も試す。12-05 の大口 6 件の再現（builder-pc、2026-12-23-0320-partial-aave-units）では、
     黒字になったのは 10〜30 ドルだけで、100 ドル以上は全部 換金不足だった。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_aave_mantle_agni"
CHAIN = "mantle"
RELAY = "http://127.0.0.1:8545/paper/mantle"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0x458F293454fE0d67EC0655f3672301301DD51422"       # Aave v3 型の貸し出しプール（markets.json の aave_mantle の addr）
EARNER = "0xb17ac94078cc90b9a0571b43945e2c279d264054"     # まねた相手（清算人＝契約。プール自身のフラッシュ＋集中流動性 2 段）
EARNER_SENDER = "0xf22646d6afec57f10c7aafbd4998322e4f5a254d"
EARNER_OWNFUNDS = "0x9efe22553c33844cf5d40787845acd62d371d324"   # まねない相手（自己資金・換金なし・300 秒より後）。清算の回数だけ数える
EARNERS = (EARNER, EARNER_OWNFUNDS)
EVIDENCE_TX = "0x9f04e1fc43098f48aba205fac8d5fa12f60fdcf8c942f0a2562b82c9b9832dbb"
EVIDENCE_TX2 = "0xfb82c1ca8106351b53b0c9cb1e383a99dc074418cc9ab9f03b46472346b983f9"
WNATIVE = "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8"    # WMNT（markets.json の native）。ガス代は MNT で払う
USDC = "0x09bc4e0d864854c6afb6eb9a9cdf58ac190d0df9"       # 相手の例の借入（6 桁。USDC という名前は私の推定で、オンチェーンでは確かめていない）
USDT = "0x201eba5cc46d216ce6dc03f6a759e8e766e956ae"       # 隣の市場の清算者が残した 6 桁の通貨（USDT という名前は推定）
MID_EVIDENCE = "0x779ded0c9e1022225f8e0630b35a9b54be713736"   # 相手が換金の中継に使った 6 桁の通貨（WMNT → これ → 借入の資産）
WETH = "0xdeaddeaddeaddeaddeaddeaddeaddeaddead1111"       # 自己資金の相手の例の担保（WETH という名前は推定）
DEBT2 = "0xfc421ad3c883bf9e7c4f42de845c4e4405799e73"      # 自己資金の相手の例の借入（18 桁。名前は未確認）
EVIDENCE_ASSETS = (WNATIVE, USDC, WETH, DEBT2)            # 相手たちの例の担保・借入。プールの資産の一覧に入っているかを出す
SEED_USERS = ("0xe51f220d3bd2d78d0525a000a76fe7aa2afcae44", "0x54dc6782d6fc5fc05f8486d365186ff25cc44ba7",
              "0x23e5b26142464de8d2debe40ff5a812a5ef1c034")          # 相手たちが清算した借り手
SRCS = (2,)                                               # 相手と同じ：プール自身の flashLoanSimple だけ（手数料はプールが決める。Aave v3 の既定は 0.05%）
# 相手たちが Mantle の清算の換金に使った集中流動性のプール（wiki status/markets.json の証拠）。先頭の 2 つがこの市場の相手のもの、
# 残りは隣の市場（aave_auto_mantle_0xcfa5ae）の清算者のもの。取引所（工場）のアドレスは書かず、ここから factory()・token0()・token1()・fee() を読む。
EVIDENCE_POOLS = ("0x8fb12e957edbefd0105857fef675d621c8629a71", "0x36f66548cda219c6fc037037cee063b9f28b13ef",
                  "0xa125af1a4704044501fe12ca9567ef1550e430e8", "0x262255f4770aebe2d0c8b97a46287dcecc2a0aff",
                  "0x651c9d1f9da787688225f49d63ad1623ba89a8d5", "0x2b5cb88e1480f4ccb69e85436084a0cd36686179",
                  "0xf449ad0367829534f68161efef8d1c3b9e26f782", "0x0d290c8e7f3ffa5267de4b1f9f6f6d8d578624ac",
                  "0x9608fecddbeea59cff57f61353f6654962500566", "0xb11d56e78076df5b4fea0f3f9f1febdb043fabf3")     # 集中流動性（種類 0）
EVIDENCE_V2_POOLS = ()                                    # v2 型のペアは Mantle の証拠に無い
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # Mantle に Morpho Blue があるかは確かめられない（置かない。src 0 は使わない）
VAULT = ZERO                                              # Balancer の Vault も確かめられない（置かない。src 1 は使わない）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用（中継の通貨は名前を確かめていないので入れない）
MIDS = (MID_EVIDENCE, WNATIVE, USDC, USDT, WETH)          # 2 段のルートの中継に使う通貨（最初は相手が使ったもの）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.01        # ネイティブ（MNT）の価格がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Mantle の eth_estimateGas は L1 に載せる分を含んだ数を返す前提（未確認。だから見積もれない回は数えない）
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
# さかのぼる上限。12-23：1,300,000 → 15,000,000（1 ブロック 2 秒で約 347 日）。前は約 30 日で止まり、昔に借りたままの人が見えなかった
# （Aave v3 Mantle：プールの借金 約 768 万ドルに対し、見えていた借り手は 70 人）
BACK_MAX = 15_000_000

DRY_ADDR = "0x00000000000000000000000000000000000fb3a9"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 30 ブロック進む（1 ブロック 2 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 10          # 古い側：重い回（20 秒に 1 回）に最大 20,000 ブロック。HEAVY_BUDGET_SEC で切る
FWD_START = 2000
MAX_BORROWERS = 12000     # 12-23：毎回読むのは割れそうな人だけにしたので広げた（fb_liq_aavefork_bsc_cb06 と同じ形）
HEAVY_SEC = 20            # さかのぼりと、順ぐりの読み直しは 20 秒に 1 回
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）
SWEEP_CHUNKS = 4          # 重い回に順に読む人数 ÷ MC_CHUNK
HOT_HF = 1.10             # これより低い人を毎回読む
HOT_N = 450
CHUNK_UP_OK = 40          # 続けて 40 回読めたら、縮んだ幅を倍に戻す
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・1 割
PROBE_MIN_USD = 1500      # これ以上の借入は、下の小さい額から試す（残る借入が 1,000 ドルを超える＝MustNotLeaveDust にならない）
PROBE_USD = (30, 10)      # 全部の道をこの額で試し、良い PROBE_KEEP 本だけ額を増やす
PROBE_MORE_USD = (100, 300)
PROBE_KEEP = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の小さい方の例は返済 約 10 ドルで +0.56 ドル）
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 0          # ガスが見積もれないときは数えない（Mantle のガスの数はほかのチェーンと桁が違い、決め打ちできない）

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW_V3 = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_BORROW_V2 = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint16)").hex()
T_REPAY_V2 = "0x" + kec(b"Repay(address,address,address,uint256)").hex()          # topics[2] = 借り手
T_REPAY_V3 = "0x" + kec(b"Repay(address,address,address,uint256,bool)").hex()     # topics[2] = 借り手
USER_TOPICS = (T_BORROW_V3, T_BORROW_V2, T_REPAY_V2, T_REPAY_V3)                   # どれも topics[2] が借り手
LOG_TOPICS = list(USER_TOPICS) + [T_LIQ]
HOP = "(address,uint8,address)[]"
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_PROVIDER_V3 = sel("ADDRESSES_PROVIDER()")
S_PROVIDER_V2 = sel("getAddressesProvider()")
S_ORACLE = sel("getPriceOracle()")
S_UNIT = sel("BASE_CURRENCY_UNIT()")
S_RDATA = sel("getReserveData(address)")
S_USERCONF = sel("getUserConfiguration(address)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_PRICE = sel("getAssetPrice(address)")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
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


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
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
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "only the latest" in m and "blocks are served" in m:
        # 12-19 judge：中継の BSC の提供元の一つは最新 250 ブロックの logs しか出さない（さかのぼりで断られ、rpc_denied 1237/2511 runs）。
        # 単位の誤りではなく提供元の窓なので errors に数えない（rpc_ で始めない）。中継は提供元を回すので次の回にまた読む。
        return "provider_window"
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "beyond current head" in m:        # 範囲が広いのではなく、提供元が遅れているだけ（hyperlend と同じ直し）
        return "rpc_lag"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, coll, debt, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, coll, debt, user, amount, [tuple(h) for h in route], min_profit])


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: val(p, "debt"))
    c = max(colls, key=lambda p: val(p, "coll"))
    return {"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"],
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)}


def base_and_native(prices, unit):
    """(基準通貨のドル, ネイティブのドル)。基準がドルかネイティブかは、ステーブルの価格で見分ける。分からなければ 0。"""
    base = 0.0
    for s in STABLES:
        p = prices.get(s.lower(), 0) / unit
        if p > 0:
            base = 1.0 if 0.9 < p < 1.1 else 1.0 / p
            break
    if base == 0.0 and unit == 10 ** 8:
        base = 1.0           # Aave v3 型の既定（ドル建て・8 桁）
    native = prices.get(WNATIVE.lower(), 0) / unit * base
    if native <= 0:
        native = NATIVE_USD_FALLBACK
    if not (NATIVE_MIN_USD < native < 100000):
        native = 0.0
    if not (0 < base < 100000):
        base = 0.0
    return base, native


# ---------- プール探し ----------

def load_venues(state, now):
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。
    → {"factories"（集中流動性）, "factories_v2"（v2 型）, "fees", "pools": {"a|b": [[pool, 種類]]}}
    読めなかったプールは飛ばす（何も読めなければルートは見つからず sim_revert_route になる）。"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 3) for p in EVIDENCE_V2_POOLS]
    calls = []
    for p, _ in known:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, facs2, fees, pools = [], [], list(V3_FEES), {}
    for i, (p, kind) in enumerate(known):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append([p, kind])
        fac = word_addr(rf[:32]) if okf and len(rf) >= 32 else ZERO
        bucket = facs if kind == 0 else facs2
        if fac != ZERO and fac not in bucket:
            bucket.append(fac)
        if kind == 0 and oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "factories_v2": facs2[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
    if pools:                 # 何も読めなかったときは覚えない（次の回に読み直す）
        state["venues"] = v
    return v


def pair_key(a, b):
    return "|".join(sorted((a.lower(), b.lower())))


def pool_queries(a, b, venues=None):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in tuple(V3_FACTORIES) + tuple((venues or {}).get("factories", ())):
        for f in (venues or {}).get("fees", V3_FEES):
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in tuple(V2_FACTORIES) + tuple((venues or {}).get("factories_v2", ())):
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p, kind in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, kind))
    qs = pool_queries(a, b, venues)
    res = multicall([(f, d) for f, d, _ in qs]) if qs else []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    if len(out) > 1:
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_routes(coll, debt, venues=None):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt, venues)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid, venues)
        second = direct_pools(mid, debt, venues) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    same = coll.lower() == debt.lower()      # 同じ資産なら換金なし（プールを読まない）
    r = find_routes(coll, debt, None if same else load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def reserve_tokens(ret):
    """getReserveData の戻り値 → (aToken, stableDebt, variableDebt)。v3 は 8 番目の語が id（小さい数）、v2 は aToken。"""
    if len(ret) < 32 * 11:
        return None
    i = 8 if word_int(ret, 7) < 2 ** 16 else 7
    return word_addr(ret[32 * i:32 * i + 32]), word_addr(ret[32 * (i + 1):32 * (i + 2)]), word_addr(ret[32 * (i + 2):32 * (i + 3)])


def reserve_use(ret):
    """getReserveData の戻り値 → {"id": 資産の番号, "off": 担保として清算できない資産か}。
    12-23 13:00 paper-judge：v2 は清算の線（設定の 16〜31 ビット）が 0 の資産を担保に選ぶと Error 43 で必ず取り消される（Polygon の USDT）。
    v3 は eMode だけの担保があるので、線では決めず、借り手の設定だけで見る。"""
    if word_int(ret, 7) < 2 ** 16:
        return {"id": word_int(ret, 7), "off": False}
    return {"id": word_int(ret, 11) if len(ret) >= 32 * 12 else None, "off": (word_int(ret, 0) >> 16) & 0xFFFF == 0}


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    rs = state.get("reserves")      # 12-23 15:00 paper-judge：前の版が覚えた一覧（担保に使えるかの印 off が無い）は読み直す（P171）
    if rs and now - state.get("market_t", 0) < MARKET_TTL and all("off" in r for r in rs.values()):
        return
    try:
        assets = [a.lower() for a in decode(["address[]"], call(POOL, S_RESERVES))[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    head = multicall([(POOL, S_PROVIDER_V3), (POOL, S_PROVIDER_V2)])
    prov = next((word_addr(r[:32]) for ok, r in head if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO), None)
    if not assets or not prov:
        raise ValueError("market_config_bad")
    try:
        oracle = word_addr(call(prov, S_ORACLE)[:32])
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(oracle, S_UNIT)] + [(POOL, S_RDATA + addr_word(a)) for a in assets] + [(a, S_DECIMALS) for a in assets])
    unit_ok = res[0][0] and len(res[0][1]) >= 32 and word_int(res[0][1]) > 0
    unit = word_int(res[0][1]) if unit_ok else 10 ** 18
    n = len(assets)
    reserves = {}
    for i, a in enumerate(assets):
        okr, rr = res[1 + i]
        okd, rd = res[1 + n + i]
        toks = reserve_tokens(rr) if okr else None
        if not toks or not okd or len(rd) < 32 or toks[0] == ZERO:
            continue
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd), **reserve_use(rr)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "unit_src": "oracle" if unit_ok else "default", "market_t": now})


def fix_unit(state, prices):
    """オラクルに BASE_CURRENCY_UNIT() が無く（目盛りを 18 桁と仮に置いた）、ステーブルの価格が 8 桁の 1 ドル前後なら、
    目盛りを 8 桁（ドル建て）に直す。ネイティブ建て（18 桁）なら、ステーブルの価格は 1e8 よりずっと大きいので当たらない。"""
    if state.get("unit_src") != "default":
        return
    for s in STABLES:
        if 5 * 10 ** 7 < prices.get(s.lower(), 0) < 2 * 10 ** 8:
            state["unit"], state["unit_src"] = 10 ** 8, "guess_usd8"
            return


def read_prices(state):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra])
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets + extra, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL,
                                "topics": [LOG_TOPICS]}], 30) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt, amount}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        if t[0] in USER_TOPICS and len(t) >= 3:
            b = "0x" + t[2][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t[0] == T_LIQ and len(t) >= 4 and len(d) >= 96:
            b = "0x" + t[3][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": b,
                         "coll": "0x" + t[1][-40:].lower(), "debt": "0x" + t[2][-40:].lower(), "amount": word_int(d)})
    return borrowers, liqs


def heavy_due(state):
    """重い読み取り（さかのぼり・順ぐりの読み直し）をしてよい回か。1 回の step に 1 度だけ呼ぶ。"""
    now = time.time()
    state["heavy"] = now - state.get("heavy_t", 0) >= HEAVY_SEC
    if state["heavy"]:
        state["heavy_t"] = now
    return state["heavy"]


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
        state["back_max"] = BACK_MAX
    if state.get("back_max") != BACK_MAX:      # 上限を広げたら、動いている単位の記憶の下限も下げて続きから読む
        state["back_floor"] = min(state["back_floor"], max(0, tip - BACK_MAX))
        state["back_max"] = BACK_MAX
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)
            state["chunk_ok"] = 0

    def grow(n):
        if n < chunk:           # 新しい側の数ブロックだけの読みは、広い幅が通る証拠にならない
            return
        state["chunk_ok"] = state.get("chunk_ok", 0) + 1
        if state["chunk_ok"] >= CHUNK_UP_OK:      # 次の回から効く
            state["chunk"], state["chunk_ok"] = min(LOG_CHUNK, chunk * 2), 0

    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_fwd")
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
        grow(to - frm + 1)
    back_t = time.time()
    for _ in range(BACK_CHUNKS if heavy_due(state) else 0):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        grow(to - frm + 1)
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def read_accounts(bs):
    """getUserAccountData → {addr: (借入の合計（基準通貨）, hf（1e18 倍）) か、借入が無ければ None}。読めなかった人は入れない。"""
    out = {}
    for b, (ok, ret) in zip(bs, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            out[b] = (debt, hf) if debt > 0 else None
    return out


def unhealthy(state, res):
    """healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    まだ読んでいない人と割れそうな人（HOT_HF 未満）は毎回、ほかの人は重い回に順ぐりで読む。"""
    known, seen = state.get("borrowers", {}), state.setdefault("acct", {})
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    n = SWEEP_CHUNKS * MC_CHUNK
    todo = [b for b in known if b not in seen][:n]
    if state.get("heavy", True) and len(todo) < n and seen:
        ks, at = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[at:at + n - len(todo)]
        state["sweep_at"] = at + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v and v[1] < HOT_HF * 1e18), key=lambda b: (v_debt_small(state, seen[b]), seen[b][1]))[:HOT_N]
    bs = list(dict.fromkeys(hot + todo))
    seen.update(read_accounts(bs))
    live = [v for v in seen.values() if v]
    unit = state.get("unit") or 1
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live) / unit),
                "heavy": state.get("heavy", True)})
    return sorted(((b, seen[b][0], seen[b][1]) for b in bs if seen.get(b) and 0 < seen[b][1] < 10 ** 18), key=lambda x: -x[1])


def v_debt_small(state, v):
    """塵の借入（MIN_DEBT_USD 未満）は後ろに並べる。枠を塵で埋めないため。"""
    return v[0] < MIN_DEBT_USD * (state.get("unit") or 1)


def positions_of(state, user):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    calls.append((POOL, S_USERCONF + addr_word(user)))
    res = multicall(calls)
    okc, conf = res[-1] if len(res) == len(calls) else (False, b"")
    conf = word_int(conf) if okc and len(conf) >= 32 else None      # 読めなければ今までどおり（残高だけで決める）
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
        if k == "a" and (rs[a].get("off") or (conf is not None and rs[a].get("id") is not None and not conf >> (2 * rs[a]["id"] + 1) & 1)):
            v = 0           # 担保として使われていない預け入れは清算できない（Error 43）
        p["coll" if k == "a" else "debt"] += v
    return [p for p in pos.values() if p["coll"] or p["debt"]]


def simulate(state, user, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    if pair.get("debt_usd", 0) >= PROBE_MIN_USD:
        return simulate_small(user, pair, routes, deadline, reverts)
    best = None
    override = dry_override()
    for src in SRCS:
        for route in routes:
            for num, den in SIZES:
                if time.time() > deadline:
                    return best
                amount = pair["amount"] * num // den
                if amount <= 0:
                    continue
                data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
                try:
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
                except Exception as e:  # noqa: BLE001
                    reverts.append(classify_revert(e))
                    continue
                if best is None or profit > best["profit"]:
                    best = {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}
        if best is not None:
            break
    return best


def simulate_small(user, pair, routes, deadline, reverts):
    """大きい借金：小さい額で全部の道を試し、良い道だけ額を増やす（利益が減ったら止める）。小さい額で 1 本も通らなければ、大きい額も試さない。"""
    override = dry_override()

    def one(src, route, amount):
        data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}

    def part(usd):
        return int(pair["amount"] * usd / pair["debt_usd"])
    ok = []
    for src in SRCS:
        for route in routes:
            for usd in PROBE_USD:
                if time.time() > deadline:
                    break
                got = one(src, route, part(usd))
                if got:
                    ok.append(got)
        if ok:
            break
    if not ok:
        return None
    ok.sort(key=lambda x: -x["profit"])
    keep = []
    for x in ok:
        if x["route"] not in [k["route"] for k in keep]:
            keep.append(x)
    best = ok[0]
    for x in keep[:PROBE_KEEP]:
        last = x["profit"]
        for amount in [part(v) for v in PROBE_MORE_USD if v <= pair["debt_usd"] - 1000] + [pair["amount"] // 2, pair["amount"]]:
            if time.time() > deadline:
                return best
            got = one(x["src"], x["route"], amount)
            if not got or got["profit"] <= last:
                break
            last = got["profit"]
            if last > best["profit"]:
                best = got
    return best


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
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
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "プールの資産・オラクルが読めない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    bad = unhealthy(state, res)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad}
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad:
        prices = read_prices(state)
        fix_unit(state, prices)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            # 12-23 11:00 paper-judge：機会 6 回が全部取り消しで、次の回に消えてどの通貨か分からなかった。直近 8 件を残す
            state["misses"] = ((state.get("misses") or []) + [{**c, "reverts": sorted({n for _, n in reverts})[:6]}])[-8:]
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        if gas_src != "estimate" or gas <= 0:
            # ガス代が分からない試算はプラスに数えない（依頼も出さない）
            c.update({"result": "gas_unknown", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6)})
            cands.append(c)
            fail(res, "price_unreliable", "ガスが見積もれない")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                    min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail, "misses": state.get("misses", []),
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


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


# AaveForkLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100cb575f3560e01c8063ae067e0f11610088578063e5f6c0f811610063578063e5f6c0f814610137578063f04f2707146101a3578063fa461e3314610137578063fbfa77cf146101b6575f80fd5b8063ae067e0f14610137578063c5f40d4d1461016f578063d8fbc83314610190575f80fd5b806316f0115b146100cf5780631b11d0ff146100ff57806331f57072146101225780635bee97a3146101375780637a4e4ecf1461014a5780638da5cb5b1461015d575b5f80fd5b6001546100e2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b61011261010d366004611375565b6101c9565b60405190151581526020016100f6565b6101356101303660046113ec565b6102c7565b005b610135610145366004611434565b610364565b610135610158366004611483565b6103e4565b5f546100e2906001600160a01b031681565b61018261017d3660046114bb565b610429565b6040519081526020016100f6565b6002546100e2906001600160a01b031681565b6101356101b13660046116ee565b610918565b6003546100e2906001600160a01b031681565b6001545f906001600160a01b0316331415806101ee57506001600160a01b0384163014155b806101fc5750600454600114155b1561021a57604051630d84beff60e31b815260040160405180910390fd5b5f610264876102298882611804565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a3392505050565b9050876001600160a01b0316816001600160a01b03161461029857604051630d84beff60e31b815260040160405180910390fd5b6001546102b99089906001600160a01b03166102b4898b611804565b610c6f565b506001979650505050505050565b6002546001600160a01b0316331415806102e45750600454600114155b1561030257604051630d84beff60e31b815260040160405180910390fd5b5f610343848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a3392505050565b60025490915061035e9082906001600160a01b031686610c6f565b50505050565b6005546001600160a01b03163314158061038757506005546001600160a01b0316155b806103955750600454600114155b156103b357604051630d84beff60e31b815260040160405180910390fd5b5f8085136103c157836103c3565b845b6006549091506103dd906001600160a01b03163383610e42565b5050505050565b5f546001600160a01b0316331461040e576040516330cd747160e01b815260040160405180910390fd5b5f546104259083906001600160a01b031683610e42565b5050565b5f80546001600160a01b03163314610454576040516330cd747160e01b815260040160405180910390fd5b6004541561047557604051633ef3337560e01b815260040160405180910390fd5b60038311156104975760405163c4c321d160e01b815260040160405180910390fd5b82156104eb576001600160a01b03871684846104b460018261181d565b8181106104c3576104c3611830565b90506060020160400160208101906104db9190611844565b6001600160a01b03161415610502565b866001600160a01b0316886001600160a01b031614155b156105205760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa15801561056d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105919190611866565b90505f89898988886040516020016105ad95949392919061187d565b60405160208183030381529060405290508a60ff165f03610657576002546001600160a01b03166105f157604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610625908c908b908690600401611966565b5f604051808303815f87803b15801561063c575f80fd5b505af115801561064e573d5f803e3d5ffd5b505050506107e5565b8a60ff16600103610789576003546001600160a01b031661068b57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f815181106106e1576106e1611830565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061071457610714611830565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e90610755903090869086908990600401611995565b5f604051808303815f87803b15801561076c575f80fd5b505af115801561077e573d5f803e3d5ffd5b5050505050506107e5565b8a60ff166002036107cc576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c906106259030908d908c9087905f90600401611a3a565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610829573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061084d9190611866565b905082811161085c575f610866565b610866838261181d565b9350848410156108985760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f60045580156108b9575f546108b9908b906001600160a01b031683610e42565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109355750600454600114155b8061094257508351600114155b1561096057604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061097357610973611830565b6020026020010151845f8151811061098d5761098d611830565b602002602001015161099f9190611804565b90505f6109c6855f815181106109b7576109b7611830565b60200260200101518385610a33565b9050855f815181106109da576109da611830565b60200260200101516001600160a01b0316816001600160a01b031614610a1357604051630d84beff60e31b815260040160405180910390fd5b600354610a2b9082906001600160a01b031684610e42565b505050505050565b5f805f606084806020019051810190610a4c9190611a82565b6001549297509295509350909150610a6f9085906001600160a01b031689610c6f565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610ace575f80fd5b505af1158015610ae0573d5f803e3d5ffd5b5050600154610afc92508691506001600160a01b03165f610c6f565b805115610bcf576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b49573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b6d9190611866565b90505f5b8351811015610bcb57610b9e848281518110610b8f57610b8f611830565b60200260200101518484610f07565b9150838181518110610bb257610bb2611830565b6020908102919091010151604001519250600101610b71565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c13573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c379190611866565b905086811015610c645760405163ba0e3cc360e01b8152600481018290526024810188905260440161088f565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610cc891611b91565b5f604051808303815f865af19150503d805f8114610d01576040519150601f19603f3d011682016040523d82523d5f602084013e610d06565b606091505b5091509150811580610d345750805115801590610d34575080806020019051810190610d329190611bac565b155b15610d5257604051631fa04fcd60e11b815260040160405180910390fd5b825f03610d60575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610db79190611b91565b5f604051808303815f865af19150503d805f8114610df0576040519150601f19603f3d011682016040523d82523d5f602084013e610df5565b606091505b509092509050811580610e245750805115801590610e24575080806020019051810190610e229190611bac565b155b156103dd57604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610e9d9190611b91565b5f604051808303815f865af19150503d805f8114610ed6576040519150601f19603f3d011682016040523d82523d5f602084013e610edb565b606091505b5091509150811580610e245750805115801590610e24575080806020019051810190610e229190611bac565b5f811580610f2a5750826001600160a01b031684604001516001600160a01b0316145b15610f485760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f90573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fb49190611866565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036110f0578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161103b5773fffd8963efd1fc6a506488495d951d5263988d25611042565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156110a9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110cd9190611bcb565b5050600580546001600160a01b0319908116909155600680549091169055611299565b856020015160ff16600303611280575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611140573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111649190611c08565b50915091505f808461118957826001600160701b0316846001600160701b031661119e565b836001600160701b0316836001600160701b03165b90925090505f6111b0896103e5611c54565b9050806111bf846103e8611c54565b6111c99190611804565b6111d38383611c54565b6111dd9190611c6b565b97506111ed8a8c5f01518b610e42565b5f80876111fb57895f6111fe565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561125e575f80fd5b505af1158015611270573d5f803e3d5ffd5b5050505050505050505050611299565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156112e1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113059190611866565b61130f919061181d565b9695505050505050565b6001600160a01b038116811461132d575f80fd5b50565b5f8083601f840112611340575f80fd5b50813567ffffffffffffffff811115611357575f80fd5b60208301915083602082850101111561136e575f80fd5b9250929050565b5f805f805f8060a0878903121561138a575f80fd5b863561139581611319565b9550602087013594506040870135935060608701356113b381611319565b9250608087013567ffffffffffffffff8111156113ce575f80fd5b6113da89828a01611330565b979a9699509497509295939492505050565b5f805f604084860312156113fe575f80fd5b83359250602084013567ffffffffffffffff81111561141b575f80fd5b61142786828701611330565b9497909650939450505050565b5f805f8060608587031215611447575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561146b575f80fd5b61147787828801611330565b95989497509550505050565b5f8060408385031215611494575f80fd5b823561149f81611319565b946020939093013593505050565b60ff8116811461132d575f80fd5b5f805f805f805f8060e0898b0312156114d2575f80fd5b88356114dd816114ad565b975060208901356114ed81611319565b965060408901356114fd81611319565b9550606089013561150d81611319565b94506080890135935060a089013567ffffffffffffffff80821115611530575f80fd5b818b0191508b601f830112611543575f80fd5b813581811115611551575f80fd5b8c6020606083028501011115611565575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156115bc576115bc611585565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156115eb576115eb611585565b604052919050565b5f67ffffffffffffffff82111561160c5761160c611585565b5060051b60200190565b5f82601f830112611625575f80fd5b8135602061163a611635836115f3565b6115c2565b8083825260208201915060208460051b87010193508684111561165b575f80fd5b602086015b848110156116775780358352918301918301611660565b509695505050505050565b5f82601f830112611691575f80fd5b813567ffffffffffffffff8111156116ab576116ab611585565b6116be601f8201601f19166020016115c2565b8181528460208386010111156116d2575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611701575f80fd5b843567ffffffffffffffff80821115611718575f80fd5b818701915087601f83011261172b575f80fd5b8135602061173b611635836115f3565b82815260059290921b8401810191818101908b841115611759575f80fd5b948201945b8386101561178057853561177181611319565b8252948201949082019061175e565b98505088013592505080821115611795575f80fd5b6117a188838901611616565b945060408701359150808211156117b6575f80fd5b6117c288838901611616565b935060608701359150808211156117d7575f80fd5b506117e487828801611682565b91505092959194509250565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611817576118176117f0565b92915050565b81810381811115611817576118176117f0565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611854575f80fd5b813561185f81611319565b9392505050565b5f60208284031215611876575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b898110156119085786356118cd81611319565b86168252868501356118de816114ad565b60ff1682860152868401356118f281611319565b86168285015295820195908201906001016118ba565b509c9b505050505050505050505050565b5f5b8381101561193357818101518382015260200161191b565b50505f910152565b5f8151808452611952816020860160208601611919565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61198c606083018461193b565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156119e25785518516835294830194918301916001016119c4565b505085810360408701528751808252908201935091508087015f5b83811015611a19578151855293820193908201906001016119fd565b505050508281036060840152611a2f818561193b565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611a6c9083018561193b565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611a95575f80fd5b8451611aa081611319565b80945050602080860151611ab381611319565b80945050604080870151611ac681611319565b8094505060608088015167ffffffffffffffff811115611ae4575f80fd5b8801601f81018a13611af4575f80fd5b8051611b02611635826115f3565b81815260609091028201850190858101908c831115611b1f575f80fd5b928601925b82841015611b805784848e031215611b3a575f80fd5b611b42611599565b8451611b4d81611319565b815284880151611b5c816114ad565b8189015284870151611b6d81611319565b8188015282529284019290860190611b24565b999c989b5096995050505050505050565b5f8251611ba2818460208701611919565b9190910192915050565b5f60208284031215611bbc575f80fd5b8151801515811461185f575f80fd5b5f8060408385031215611bdc575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611c03575f80fd5b919050565b5f805f60608486031215611c1a575f80fd5b611c2384611bed565b9250611c3160208501611bed565b9150604084015163ffffffff81168114611c49575f80fd5b809150509250925092565b8082028115828204841417611817576118176117f0565b5f82611c8557634e487b7160e01b5f52601260045260245ffd5b50049056fea264697066735822122066a4cde7e9512c1aa533cd721c98a1edc019c8aebd4d8554876f992974dc341164736f6c63430008180033"
