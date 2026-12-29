"""fb_liq_midnight_bid_eth：fb_liq_midnight_eth の写しに、「利益の一部をブロックの作り手へ直接払う」段を足したもの（12-23 19:00、会話の Opus の指示）。Ethereum の Morpho Midnight（期限つきの貸し借り、0x471686c42792f93528b000bef54bc10e3aa2045f）で、期限を過ぎた借り手を
清算する paper の単位（速さを競わない型。bots/fb_liq_midnight_base の Ethereum 版だが、市場を自分で見つける・一部だけ返す・大きさを探す点が違う）。

作り手：builder（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-base-morpho-midnight-maturity.md。2026-11-27 15:00 UTC の期限の後。関数 0x9e580092）：
  0x844124693a429cb9ed04472a23d6aebfd1395dfe
    取引 0x218fcc25820b341939e6bd23d0cd47ae0b04674d18c0a424cb0b2997d7b65ee9（期限の 347 秒後、WBTC、残り 0.000022 USDC）
    取引 0x4d229d94ba163be94a7c7af3683dc2cc12108fea244f10a99ab38910a3ef6753（1,955 秒後、PT-USDat、残り 0.084 USDC＋0.076 USDat）
    取引 0x403ebec1664a3183f795c86fcfe5f446d9f50deb266b814e46bb8e5c99a06c90（2,615 秒後、残り 0.0014 USDC）
  0xf1d1aba8bd488c0f0b1ea4d2085b243091f9d410
    取引 0xd314f7f395c36496585415ad5e93ccae15b30dee940a1bfecd744f6d99aa9ddc（7,007 秒後、100.34 USDC を返済、残り 0.606 USDC）
  （残りはガス代の前。取引のブロックの Transfer のログを足し引きした値）
作り手への直接払いの証拠（勝った人が利益から払った割合。debug_traceTransaction で読んだ値）：
  notes/2026-12-23-1650-eth-fresh-interest.md のブロック 26687531 26%・26689266 29%・26689719 40%・26691088 51%・26690018 94%・26689920 98%・26688311 103%、
  fxUSD の取引 0x2a9287faf6291073793b6b15019e6333a88179328cb5ac59423f18a9dfec7be3 67%（1.5708 ETH 中 1.0563）、
  0x2408c88a867580d1f4269d9f936063019584bbeaf57182fab7d170139407b6be 96%（0.5734 中 0.5513）。
  9 例のうち、払いの割合が 7 割以下で勝ったのは 5 例。そこで 70% を払う（「勝てる割合 × 残る割合」は 7 割で 5/9×0.3、9 割で 5/9×0.1）。
  どれも Midnight の清算ではない（同じ Ethereum の別の手口）。Midnight の期限の直後の相場は未確認。
元の単位との違い：契約が、minProfit を通った後の利益の 70% を WETH に替えて block.coinbase に払う（owner にガス代の 1.5 倍が残るように減らす。取り消しなら 0）。
  KMS の残高（約 0.0029 ETH）に縛られずに払える。成績の est_net_usd は、払った後に owner に残る見込み − ガス代。払う前の利益は gross_usd・best_usd。
正直な見通し：11 月の Ethereum で清算されたのは 4 件・約 115 USDC だけで、全部足しても 1 ドル未満。借り手の大半は期限までに返した。
  12-25 15:00 UTC の期限は、確かめた 3 つの市場の合計が 約 8,366 万 USDC（totalUnits）と大きいが、返されずに残る額は分からない。
確かめたこと（公開ノード、2026-12-23 01:17〜01:25、ブロック 26,687,087〜26,687,123。いまの状態のまま時刻だけ期限の後に進めた eth_call。
  「もし返されなかったら」の数字で、見込みの収入ではない。ガス代の前）：
  WBTC の 1 人（借金 307,100 USDC）：120 秒後は 10,000 だけ返すと +11.50（18 ブロック後には 2,000 で +1.50。値段の動きで変わる）、
  600 秒後は 100,000 で +271.16、全部は赤字。1,800 秒後は全部で +2,972.66。＝早い時間は「一部だけ返す」ことが要るので、小さい額から順に試す。
  cbBTC の市場は 120 秒後 +1.84・300 秒後 +50.04、wstETH の市場は 120 秒後は赤字・300 秒後 +6.11〜22.59。
  ガスは 1 人で 64〜72 万（eth_estimateGas）、約 0.35 gwei・ETH 1,467 ドルで 約 0.31〜0.35 ドル。
対象から外したもの（同じ取引の中で USDC に戻せない）：Tenor strUSD/USDC の金庫 0xef6955d8…（受け取れる相手が決まっていて、うちの契約への送りは
  0x861a96d6 で断られる）、PT-USDat（Pendle の専用の売り場が要る）。売り道が見つからない担保は no_route に数えるだけ。

やること：ふだんは借り手と市場を集め、30 分に 1 回、時刻を進めた試し（rehearsal。成績には数えない）をする。
  期限の 36 秒後から 10 分は 12 秒おき、約 2 時間後まで 30 秒おき、その後 3 日は 10 分おきに試算する。
他人の利益は est_net_usd に数えない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_midnight_bid_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

EARNERS = ("0x844124693a429cb9ed04472a23d6aebfd1395dfe", "0xf1d1aba8bd488c0f0b1ea4d2085b243091f9d410")
EVIDENCE_TXS = ("0x218fcc25820b341939e6bd23d0cd47ae0b04674d18c0a424cb0b2997d7b65ee9", "0x4d229d94ba163be94a7c7af3683dc2cc12108fea244f10a99ab38910a3ef6753",
                "0x403ebec1664a3183f795c86fcfe5f446d9f50deb266b814e46bb8e5c99a06c90", "0xd314f7f395c36496585415ad5e93ccae15b30dee940a1bfecd744f6d99aa9ddc")
MIDNIGHT = "0x471686c42792f93528b000bef54bc10e3aa2045f"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"       # Morpho Blue（Ethereum。コードあり・この住所からの flashLoan が通ることを確かめた）
# 12-23 に見つけた市場（toMarket で中身を確かめた）。ほかの市場は SupplyCollateral のログから自分で足す
MARKET_IDS = (
    "0x3323abf2d2a3ec804f46552db920d900bb9c7ffd3f48143ab879a918fd6c0977",      # WBTC → USDC、12-25、614.8 万
    "0xcf447db8cff164867b02edbf7ee7af06d241d4f3a44b34d6e3a3ea872ddea5d6",      # cbBTC → USDC、12-25、5,335.6 万
    "0x20db6336fa557dab4d29e3d6c3eaca63d99911b8d9106c4642c165b054ce4f03",      # wstETH → USDC、12-25、2,415.3 万
    "0x54a722a6dbaa237cfe088afd295417091bfb792fe3fac96999af41635977b2b0",      # WBTC → USDC、2027-03-26、116.9 万
)
# symbol()・decimals() で確かめた住所
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
BID_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"      # Uniswap v3 の USDC/WETH 0.05%（12-23 19:20 に token0・token1・fee を読んだ）
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
# 12-23 に担保を入れたログから拾い、debt() で借金を確かめた人（古いログが中継で読めないときの備え）
SEED_USERS = {
    MARKET_IDS[0]: {"0x19cf0dbf3a68bdc82f553fee607c349d7e2e3c1a": WBTC, "0x44cef90678495c9748b048765d330e976bf65c78": WBTC},      # 307,100・0.02 USDC
    MARKET_IDS[1]: {"0x28355886a65848488cf0a3646fca395db0a762b1": CBBTC, "0x1fc158d19409e4df4a7fefc90253d2b5d210bc61": CBBTC},      # 15,969,619・784,191
    MARKET_IDS[2]: {"0x1b36972588d214aea7b8f5322f349246bf571cd6": WSTETH},      # 9,850,030
    MARKET_IDS[3]: {"0x24b89d942f4b0c8f1380247187c63a9d0fc16e60": WBTC},      # 819,975
}
MID_MIN = {USDC: 50_000 * 10 ** 6, WETH: 20 * 10 ** 18, WBTC: 10 ** 8, USDT: 50_000 * 10 ** 6}      # 売る先のプールに要る最低の残高
UNI_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"     # Uniswap v3（getPool が証拠の取引のプール 0xe0554a47… を返す）
UNI_FEES = (100, 500, 3000)
ETH_FEED = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"        # Chainlink。description() = "ETH / USD"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

DRY_ADDR = "0x00000000000000000000000000000000000fb1a7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（鍵は無い。eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

ROUTES_TTL = 6 * 3600
ROUTES_V = 2              # find_routes を変えたら 1 つ上げる（12-23 16:10：3 段の道を足しても、覚えてある前の一覧を最大 6 時間使い続けていた）
LOG_CHUNK, MIN_CHUNK = 2_000, 100
FWD_CHUNKS, BACK_CHUNKS = 5, 6
BACK_MAX = 700_000        # さかのぼる上限（約 97 日）
HOLE_AFTER = 8            # 同じ所で続けてこの回数読めなければ、穴として記録して先へ進む
MC_CHUNK = 100
WATCH_FROM = 1            # 期限の何秒後から見るか。12-23 15:10 に 36 → 1：値段の窓口と市場のずれしだいで、期限の直後に黒字になりうる（Base の 11-27 の測定。notes/fb/2026-12-23-1510-midnight-open-early.md）
FAST_TO = 660             # ここまでは 1 回の中で 12 秒（1 ブロック）おき
WATCH_TO = 7_500          # ここまでは毎回
TAIL_TO, TAIL_GAP = 3 * 86_400, 600
HOT_BEFORE = 120          # 期限のこの秒数前から、さかのぼりを止める
WATCH_SEC = 22
REHEARSE_BUDGET = 40      # 予行に使う時間（予行の始めから数える。前は回の始めから 22 秒で、集める時間だけで過ぎて 0 行になっていた）
WATCH_GAP = 12
AMOUNTS = tuple(n * 10 ** 6 for n in (2_000, 5_000, 10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000, 2_000_000))
# 期限からの秒数ごとの、試す額の上限。12-25：予行の記録（36 時間から 44 版）で、いちばん良い額の最大は 120 秒後 20 万・600 秒後 50 万・1,800 秒後 50 万。
# 大きい額（と全員を一度に返す重い試算）は早い時間には毎回「足りない」で、1 市場の試算が 2 回の読み取りに分かれて 6〜36 秒かかっていた
EARLY_CAPS = ((180, 500_000 * 10 ** 6), (900, 1_000_000 * 10 ** 6))
SMALL = 5_000 * 10 ** 6   # これより小さい人だけをまとめた組も試す（大きい人を先に取られたあと）
MAX_USERS = 25
SPARES = 8                # 依頼の後ろに足す予備の借り手（12-25。下の with_spares。1 人 約 6,300 ガス）
SIM_GAS = 25_000_000
BATCH_GAS = 40_000_000    # 1 回の eth_call にまとめる試算のガスの合計（多くのノードの上限 5,000 万より下）
GAS_FIRST, GAS_NEXT = 700_000, 300_000      # 順位づけだけに使う見積もり（1 人の実測は 53〜75 万）。選んだものは eth_estimateGas で測る
GAS_BID = 170_000         # 作り手に払う段（WETH を買う・ほどく・払う・送る）の見積もり。eth_estimateGas が使えないときだけ足す
BID_SHARE, POOL_FEE, GAS_ALLOW = 0.7, 0.0005, 900_000      # 契約の BID_BPS・BID_POOL の手数料・GAS_ALLOW と同じ
FLOOR_X = 1.5             # 利益がガス代の何倍なら依頼を出すか（minProfit の下限も同じ）
RESEND_SEC = 12           # 同じ組の依頼を出し直すまで（12-25：60 → 12＝1 ブロック。送る係は非公開の口に 10 秒ごとに出し直せて、入らなければ損 0。取り分は毎秒増えるので、古い利益のままのチップで 60 秒待たない）。さらに、借金が減ったか純益が 1.2 倍になったときだけ
REHEARSE_SEC = 1_800
REHEARSE_AT = (120, 600, 1_800)
REHEARSE_DAYS = 10

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_SUPPLY = "0x968f3d07613cff19e0b1a7b034a330cfc3c90e73c1112e14495b79f436a4a074"      # 担保を入れた（topic は 市場・担保・借り手）
T_LIQ = "0xb137b989b9fd54b984273db8f16364f52f383aaca56076a320c1896e9fc2dad9"         # 清算（topic は 市場・担保・借り手、data は 呼んだ人・担保・返済 …）
LIQ_TYPES = ["bytes32", "uint256", "address[]", "uint256", "(address,address)[]", "uint256"]
S_LIQUIDATE = sel("liquidate(bytes32,uint256,address[],uint256,(address,address)[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_MARKET = sel("toMarket(bytes32)")
S_DEBT = sel("debt(bytes32,address)")
S_UNITS = sel("totalUnits(bytes32)")
S_WITHDRAWABLE = sel("withdrawable(bytes32)")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_ANSWER = sel("latestAnswer()")
MARKET_ABI = "(uint256,address,address,(address,uint256,uint256,address)[],uint256,uint256,address,address)"
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NothingLiquidated()").hex(): ("sim_revert_protocol", "NothingLiquidated"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("PayFailed()").hex(): ("sim_revert_protocol", "PayFailed"),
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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけ新しい接続でやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None, gas=None, block="latest", at=None):
    """at：ブロックの時刻だけを進めて試すとき（試しの rehearsal だけが使う）。"""
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    extra = [override or {}, {"time": hex(int(at))}] if at else ([override] if override else [])
    return bytes.fromhex(rpc("eth_call", [tx, block] + extra)[2:])


def try_aggregate(part, block="latest"):
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block)
    return list(decode(["(bool,bytes)[]"], ret)[0])


def too_heavy(e):
    m = str(e).lower()
    return "out of gas" in m or "gas required exceeds" in m


def _mc_part(part, block="latest"):
    try:
        return try_aggregate(part, block)
    except RpcError as e:
        if len(part) > 1 and too_heavy(e):       # 重すぎたら半分に割って読み直す
            h = len(part) // 2
            return _mc_part(part[:h], block) + _mc_part(part[h:], block)
        raise


def multicall(calls, block="latest"):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += _mc_part([(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]], block)
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if too_heavy(e):
        return "sim_too_heavy", "out_of_gas"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def dry_override(owner=None):
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・midnight・weth・bidPool は slot 0〜4）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(owner or DRY_OWNER), slot(1): word(MORPHO), slot(2): word(MIDNIGHT),
                                                   slot(3): word(WETH), slot(4): word(BID_POOL)}}}


def split_profit(gross, eth_usd, gas_price):
    """契約の _bid と同じ分け方（ドル）。→ (作り手に払う額, owner に残る額。ガス代の前)"""
    got = gross * BID_SHARE * (1 - POOL_FEE)
    keep = got * (1 - BID_SHARE) / BID_SHARE
    need = gas_price * GAS_ALLOW * 1.5 / 1e18 * eth_usd
    pay = max(0.0, got - max(0.0, need - keep))
    return pay, gross * (1 - BID_SHARE) + got - pay


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（USDC の量）。試算の利益の半分と、ガス代の 1.5 倍の大きい方（試算の利益は超えない）。"""
    if p_usd <= 0:
        return max(1, profit)
    return max(1, min(profit, max(profit // 2, int(profit * FLOOR_X * cost_usd / p_usd) + 1)))


def id_bytes(i):
    return bytes.fromhex(i[2:])


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def liq_data(mid, index, users, borrow, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, tokenOut), ...]（担保 → USDC。担保が USDC なら空）。"""
    return S_LIQUIDATE + encode(LIQ_TYPES, [id_bytes(mid), index, users, borrow, [tuple(h) for h in route], min_profit])


def parse_market(raw):
    m = decode([MARKET_ABI], raw)[0]
    return {"loan": m[2].lower(), "colls": [c[0].lower() for c in m[3]], "maturity": m[4]}


def load_markets(state):
    """まだ中身を読んでいない市場だけ読む（中身は変わらない）。"""
    mk = state.setdefault("markets", {})
    want = [i for i in dict.fromkeys((*MARKET_IDS, *state.setdefault("users", {}))) if i not in mk]
    for i, (ok, r) in zip(want, multicall([(MIDNIGHT, S_MARKET + id_bytes(i)) for i in want])):
        if ok and len(r) > 256:
            mk[i] = parse_market(r)
    if not any(m["loan"] == USDC for m in mk.values()):
        raise ValueError("market_config_bad")


def best_pool(a, b, need):
    """a を売って b を受け取るプール。b の残高がいちばん多いプールの 2 割以上を持つものの中で、手数料がいちばん安いもの
    （残高だけで選ぶと 0.3% ばかりになり、上乗せの小さい早い時間に負ける）。"""
    qs = [(UNI_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [a, b, f])) for f in UNI_FEES]
    ps = [word_addr(r[:32]) for ok, r in multicall(qs) if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO]      # 手数料の安い順
    if not ps:
        return None
    bal = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in multicall([(b, S_BALANCE + addr_word(p)) for p in ps])]
    return next((p for p, n in zip(ps, bal) if n >= max(need, max(bal) // 5)), None)


def find_routes(coll):
    """担保 → USDC の道：直接と、WETH・WBTC・USDT を 1 回はさむもの。"""
    if coll == USDC:
        return [[]]
    out = []
    p = best_pool(coll, USDC, MID_MIN[USDC])
    if p:
        out.append([[p, USDC]])
    for mid in (WETH, WBTC, USDT):
        if mid == coll:
            continue
        p1 = best_pool(coll, mid, MID_MIN[mid])
        p2 = best_pool(mid, USDC, MID_MIN[USDC]) if p1 else None
        if p1 and p2:
            out.append([[p1, mid], [p2, USDC]])
    # 12-23 15:35：3 段（契約の上限）。BTC の仲間は WBTC → USDC の直が 0.3% のプールしか深くなく、USDT か WETH をはさむ方が約 0.45% 高く売れる
    for m1, m2 in ((WBTC, USDT), (WBTC, WETH), (WETH, USDT)):
        if coll in (m1, m2):
            continue
        ps = [best_pool(coll, m1, MID_MIN[m1])]
        for a, b in ((m1, m2), (m2, USDC)):
            ps.append(best_pool(a, b, MID_MIN[b]) if ps[-1] else None)
        if ps[-1]:
            out.append([[ps[0], m1], [ps[1], m2], [ps[2], USDC]])
    return out


def routes_of(state, coll, now):
    r = state.setdefault("routes", {}).get(coll)
    if not r or ((now - r["t"] > ROUTES_TTL or r.get("v") != ROUTES_V) and not state.get("hot")):      # 期限の前後は読み直さない（最初のブロックに遅れる）
        r = state["routes"][coll] = {"t": now, "v": ROUTES_V, "r": find_routes(coll)}
    return r["r"]


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"address": MIDNIGHT, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_SUPPLY, T_LIQ]]}], 30) or []


def add_user(state, mid, user, coll):
    cs = state["users"].setdefault(mid, {}).setdefault(user, [])
    if coll not in cs:
        cs.append(coll)
        state.setdefault("dead", {}).pop(mid + user, None)


def scan(state, head, res, back=True):
    """担保を入れた人（全部の市場）を集める。新しい側と、古い側（back）。→ 新しい側で見えた清算"""
    state.setdefault("users", {})
    for mid, us in SEED_USERS.items():
        for u, c in us.items():
            add_user(state, mid, u, c)
    if "fwd" not in state:
        state["fwd"] = state["back"] = head
        state["back_floor"] = max(0, head - BACK_MAX)
    fresh = []

    def take(lo, hi, new):
        for lg in get_logs(lo, hi):
            t = lg["topics"]
            mid, coll, user = t[1].lower(), "0x" + t[2][-40:].lower(), "0x" + t[3][-40:].lower()
            if t[0] == T_SUPPLY:
                add_user(state, mid, user, coll)
                if new:
                    state.setdefault("dead", {}).pop(mid + user, None)      # また借りるかもしれない人は読み直す
            elif new:
                d = bytes.fromhex(lg["data"][2:])
                fresh.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "by": word_addr(d[:32]),
                              "mid": mid, "user": user, "repaid": word_int(d, 2) / 1e6})

    def shrink(e):
        state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2) if rpc_kind(e) == "rpc_range" else state.get("chunk", LOG_CHUNK)
    try:
        for _ in range(FWD_CHUNKS):
            if state["fwd"] > head:
                break
            hi = min(state["fwd"] + state.get("chunk", LOG_CHUNK) - 1, head)
            take(state["fwd"], hi, True)
            state["fwd"] = hi + 1
    except Exception as e:  # noqa: BLE001
        shrink(e)
        fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])
    if not back:
        return fresh
    try:
        for _ in range(BACK_CHUNKS):
            hi = state["back"] - 1
            lo = max(state["back_floor"], hi - state.get("chunk", LOG_CHUNK) + 1)
            if hi < lo:
                break
            take(lo, hi, False)
            state["back"], state["back_fail"] = lo, 0
    except Exception as e:  # noqa: BLE001
        shrink(e)
        state["back_fail"] = state.get("back_fail", 0) + 1
        res["back_error"] = str(e)[:120]             # 古い側は後で読み直すので errors には数えない
        if state["back_fail"] >= HOLE_AFTER:
            hi = state["back"] - 1
            lo = max(state["back_floor"], hi - state.get("chunk", LOG_CHUNK) + 1)
            state["holes"] = (state.get("holes", []) + [[lo, hi]])[-200:]
            state["back"], state["back_fail"] = lo, 0
    if state["back"] <= state["back_floor"] and state.get("holes"):      # 一周したら穴を 1 つずつ読み直す
        lo, hi = state["holes"][0]
        try:
            take(lo, hi, False)
            state["holes"].pop(0)
        except Exception:  # noqa: BLE001
            state["holes"].append(state["holes"].pop(0))
    return fresh


def read_debts(state, mid, everyone=False):
    dead = state.setdefault("dead", {})
    us = [u for u in state["users"].get(mid, {}) if everyone or mid + u not in dead]
    out = {}
    for u, (ok, r) in zip(us, multicall([(MIDNIGHT, S_DEBT + id_bytes(mid) + addr_word(u)) for u in us])):
        if ok and len(r) >= 32:
            out[u] = word_int(r)
            if out[u]:
                dead.pop(mid + u, None)
            else:
                dead[mid + u] = 1
    return out


def with_spares(best, debts, users, coll):
    """依頼に載せる借り手の並び：選んだ組の後ろに、次に借金の大きい人を予備として足す。
    契約は、もう取られた人を飛ばして次の人へ進み、借りた額を使い切ったら残りは見るだけで終わる。誰も取っていなければ利益は同じで、
    先に取られていても同じ取引が次の人で成り立つ（Base の 11-27 の再現は notes/fb/2026-12-25-1500-midnight-spares.md）。"""
    have = set(best["users"])
    order = sorted((u for u, d in debts.items() if d > 0 and coll in users.get(u, []) and u not in have), key=lambda u: -debts[u])
    return best["users"] + order[:SPARES]


def early_cap(m, t):
    """期限からの時刻 t で試す額の上限（USDC の最小単位）。None＝上限なし。"""
    after = t - m.get("maturity", 0)
    return next((cap for sec, cap in EARLY_CAPS if 0 <= after <= sec), None)


def plans(debts, users, coll, cap=None):
    """(借り手の並び, 返す額) の列を 2 種類：大きい人から小さい額で順に／小さい人だけをまとめて。額は小さい順。"""
    order = sorted((u for u, d in debts.items() if d > 0 and coll in users.get(u, [])), key=lambda u: -debts[u])
    out = []
    for us in (order, [u for u in order if debts[u] < SMALL]):
        us = us[:MAX_USERS]
        total = sum(debts[u] for u in us)
        if not us:
            continue
        rows = []
        for a in [x for x in [y for y in AMOUNTS if y < total] + [total + 1] if cap is None or x <= cap]:
            n, s = 0, 0
            while n < len(us) and s < a - 1:
                s += debts[us[n]]
                n += 1
            rows.append((us[:n], a))
        if rows not in out:
            out.append(rows)
    return out


def sim_batch(mid, jobs, at=None):
    """[(index, 借り手, 額, 道)] を 1 回の eth_call でまとめて試す。最低利益をわざと届かない値にすると、契約は NotEnoughProfit(利益, 最低) で取り消して
    状態が元に戻るので、互いに影響しない（Multicall3 を仮の owner にする）。→ [利益 か 理由の名前]"""
    calls = [(DRY_ADDR, liq_data(mid, i, us, borrow, route, 2 ** 255)) for i, us, borrow, route in jobs]
    raw = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls]), override=dry_override(MULTICALL3), gas=min(BATCH_GAS, sum(job_gas(j) for j in jobs)) + 2_000_000, at=at)
    out = []
    for ok, b in decode(["(bool,bytes)[]"], raw)[0]:
        key = "0x" + bytes(b[:4]).hex()
        name = REVERT_KIND.get(key, ("", key if b else "revert_no_data"))[1]
        out.append(word_int(b[4:]) if not ok and name == "NotEnoughProfit" and len(b) >= 68 else "ok?" if ok else name)
    if len(out) != len(jobs):
        raise ValueError("batch_size")
    return out


def job_gas(j):
    """試算 1 つに見込むガス（1.4 倍の余裕つき）。"""
    return int(1.4 * (GAS_FIRST + GAS_NEXT * (len(j[1]) - 1)))


def sim_split(mid, jobs, at=None):
    """sim_batch。まとめた試算のガスが多すぎると断られたら（提供元で上限が違う。12-23 02:20 に WBTC で out of gas）、半分ずつに分けて試す。"""
    try:
        return sim_batch(mid, jobs, at)
    except Exception as e:  # noqa: BLE001
        if len(jobs) < 2 or "gas" not in str(e).lower():
            raise
        h = len(jobs) // 2
        return sim_split(mid, jobs[:h], at) + sim_split(mid, jobs[h:], at)


def batches(jobs):
    out, used = [], BATCH_GAS + 1
    for j in jobs:
        g = job_gas(j)
        if used + g > BATCH_GAS:
            out.append([])
            used = 0
        out[-1].append(j)
        used += g
    return out


def search(state, mid, m, debts, now, eth_usd, gas_price, at=None):
    """全部の道と額を、まとめて試す（12-23：1 つずつだと 1 市場に 10 秒以上かかり、期限の直後に間に合わない）。
    まとめて試せないときは search_slow（前からの 1 つずつ）に落とす。→ (いちばん残る案 or None, 失敗の名前の数)"""
    users, jobs, whys = state["users"].get(mid, {}), [], {}
    for index, coll in enumerate(m["colls"]):
        rowsets = plans(debts, users, coll, early_cap(m, at or now))
        routes = routes_of(state, coll, now) if rowsets else []
        if rowsets and not routes:
            whys["no_route"] = whys.get("no_route", 0) + 1
        jobs += [(index, us, borrow, route) for rows in rowsets for route in routes for us, borrow in rows]
    if not jobs:
        return None, whys
    parts, errs = batches(jobs), []

    def one(part):
        try:
            return sim_split(mid, part, at)
        except Exception as e:  # noqa: BLE001
            errs.append(str(e)[:60])
            return ["part_failed"] * len(part)
    done = [one(p) for p in parts]
    if len(errs) == len(parts):      # 1 つも読めないときだけ、1 つずつの試しに落とす（前は 1 つの失敗で全部を遅い方にやり直していた）
        best, whys = search_slow(state, mid, m, debts, now, eth_usd, gas_price, at)
        whys["batch_failed:" + errs[0]] = 1
        return best, whys
    got = [x for d in done for x in d]
    best = None
    for (index, us, borrow, route), p in zip(jobs, got):
        if isinstance(p, str):
            whys[p] = whys.get(p, 0) + 1
            continue
        # 12-27：作り手に 7 割払った後に残る分（送る係がガス代に使えるのはその 95%。look の sender_ok と同じ）で比べる。前は払う前の粗利で、
        # 増えた分の 7 割が出ていく、人数の多い案を選んでいた
        net = 0.95 * (1 - BID_SHARE) * p / 1e6 - (GAS_FIRST + GAS_NEXT * (len(us) - 1)) * gas_price / 1e18 * eth_usd
        if best is None or net > best["rank"]:
            best = {"rank": net, "profit": p, "route": route, "users": us, "borrow": borrow, "index": index, "mid": mid}
    return best, whys


def search_slow(state, mid, m, debts, now, eth_usd, gas_price, at=None):
    """道ごとに、返す額を小さい方から増やし、利益が減り始めたら止める。→ (いちばん残る案 or None, 失敗の名前の数)"""
    users, best, whys = state["users"].get(mid, {}), None, {}

    def note(name):
        whys[name] = whys.get(name, 0) + 1
    for index, coll in enumerate(m["colls"]):
        rowsets = plans(debts, users, coll, early_cap(m, at or now))
        if not rowsets:
            continue
        routes = routes_of(state, coll, now)
        if not routes:
            note("no_route")
        for rows in rowsets:
            for route in routes:
                last = None
                for us, borrow in rows:
                    try:
                        p = word_int(call(DRY_ADDR, liq_data(mid, index, us, borrow, route), frm=DRY_OWNER, override=dry_override(), gas=SIM_GAS, at=at))
                    except Exception as e:  # noqa: BLE001
                        kind, name = classify_revert(e)
                        note(name if not kind.startswith("rpc_") else kind)
                        break
                    net = 0.95 * (1 - BID_SHARE) * p / 1e6 - (GAS_FIRST + GAS_NEXT * (len(us) - 1)) * gas_price / 1e18 * eth_usd
                    if best is None or net > best["rank"]:
                        best = {"rank": net, "profit": p, "route": route, "users": us, "borrow": borrow, "index": index, "mid": mid}
                    if last is not None and p <= last:
                        break
                    last = p
    return best, whys


def gas_usd(best, eth_usd, gas_price):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(best["mid"], best["index"], best["users"], best["borrow"], best["route"]).hex(),
          "gasPrice": hex(gas_price)}      # 契約は tx.gasprice で払いを決めるので、本番に近い値段で見積もる
    try:
        over = {**dry_override(), DRY_OWNER: {"balance": hex(10 ** 24)}}
        gas, src = int(rpc("eth_estimateGas", [tx, "latest", over]), 16), "estimate"
        if gas < 21_000:                  # 12-26 判定役：提供元が 0 を返すことがあった（00:26、ガス代 0 で偽のプラス +0.02 ドル）。取引の最低より小さい答えは使わない
            raise ValueError("estimate_too_small")
    except Exception:  # noqa: BLE001
        gas, src = GAS_FIRST + GAS_NEXT * (best.get("n", len(best["users"])) - 1) + GAS_BID, "fallback"
    return gas * gas_price / 1e18 * eth_usd, gas, src


def prices():
    """ETH のドル価格と、いまのガス価格（eth_gasPrice。最新のブロックの base fee より下にはしない）。"""
    eth = word_int(call(ETH_FEED, S_ANSWER)) / 1e8
    base = int((rpc("eth_getBlockByNumber", ["latest", False]) or {}).get("baseFeePerGas") or "0x0", 16)
    return eth, max(base, int(rpc("eth_gasPrice", []), 16))


def look(state, mid, m, now, res):
    """期限の後の 1 回分：残っている借金を読み、返す額を探し、いちばん良いものを数える。"""
    eth, gp = prices()
    debts = read_debts(state, mid)
    row = {"mid": mid[:10], "after_sec": round(now - m["maturity"], 1), "left_users": sum(1 for d in debts.values() if d > 0),
           "left_usd": round(sum(debts.values()) / 1e6, 2), "best_usd": None}
    if not 100 < eth < 100_000 or not gp:      # 12-27：ガス単価が 0 と返ったときも、費用 0 の黒字にしない
        fail(res, "price_unreliable", "ETH の価格かガス単価が読めない")
        return row
    if not row["left_users"]:
        return row
    best, row["why"] = search(state, mid, m, debts, now, eth, gp)
    for k, n in row["why"].items():
        if k.startswith("rpc_"):
            fail(res, k)
    if not best:
        return row
    line = with_spares(best, debts, state["users"].get(mid, {}), m["colls"][best["index"]])
    cost, gas, src = gas_usd({**best, "users": line, "n": len(best["users"])}, eth, gp)
    p = best["profit"] / 1e6
    pay, kept = split_profit(p, eth, gp)
    net, gross_net = kept - cost, p - cost
    row.update({"best_usd": round(p, 4), "gross_usd": round(p, 4), "pay_usd": round(pay, 4), "kept_usd": round(kept, 4),
                # 送る係は手数料 0 で試した「残る額」（利益の 3 割）の 95% までしかガス代に使わない。これが False の小さい機会は、この単位では送られない
                "sender_ok": 0.95 * (1 - BID_SHARE) * p > cost, "gas_usd": round(cost, 4), "gas": gas, "gas_src": src, "net_usd": round(net, 4),
                "n": len(best["users"]), "spares": len(line) - len(best["users"]), "borrow_usd": round(best["borrow"] / 1e6, 2), "hops": len(best["route"])})
    res["opportunities"] += 1
    if p < FLOOR_X * cost or net <= 0:
        fail(res, "sim_negative")
        return row
    res["sim_positive_now"] = 1
    key = kec((mid + str(best["index"]) + ",".join(best["users"])).encode()).hex()[:16]      # 12-27：全員で見分ける（前は先頭の約 5 人だけで、後ろだけ違う組も「依頼済み」にしていた）
    sent = state.setdefault("sent", {})
    old = sent.get(key)
    owed = sum(debts[u] for u in best["users"])
    if old and (now - old[0] < RESEND_SEC or (owed == old[2] and gross_net < 1.2 * old[1])):
        return row
    if row["sender_ok"]:      # 12-27：送る係が断る見込みのうちは、依頼も「依頼済み」の印も付けない（前は印が残り、採算に届いた次の回も 1.2 倍に増えるまで待っていた）
        sent[key] = [now, gross_net, owed]
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"期限切れ {len(best['users'])} 人 {best['borrow'] / 1e6:.0f} USDC 払う前 {p:.4f} 作り手へ {pay:.4f} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(mid, best["index"], line, best["borrow"], best["route"], min_profit_floor(best["profit"], p, cost)).hex()})
    seen = state.setdefault("seen", {})
    if not any(mid + u in seen for u in best["users"]):      # 同じ借り手は 1 回だけ数える
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        res["gross_usd"] = round(res.get("gross_usd", 0.0) + p, 6)
    at = block_now(res) if any(mid + u not in seen for u in best["users"]) else None
    for u in best["users"]:
        seen.setdefault(mid + u, {"block": at, "net": round(net, 4), "race": "unknown"})
    return row


def block_now(res):
    """試算が終わった時点のブロック（12-27。前は回の始めの番号で、12 秒待った後の試算まで、実際より早く見えたことにしていた）。読めなければ None＝勝敗を決めない。"""
    try:
        return max(res["head"], int(rpc("eth_blockNumber", []), 16))
    except Exception:  # noqa: BLE001
        return None


def judge_race(state, fresh):
    """うちが黒字と見たブロックの次より後に他人が取っていれば won_race（先に出せていた）、そうでなければ lost_race。"""
    for x in fresh:
        if state["markets"].get(x["mid"], {}).get("maturity", 1 << 60) > time.time():
            continue                      # 期限の前の清算（値下がりによるもの）はこの単位の相手ではない
        s = state.get("seen", {}).get(x["mid"] + x["user"])
        if s and s["race"] == "unknown" and s["block"] is not None:
            s.update({"race": "won_race" if x["block"] > s["block"] + 1 else "lost_race", "taken": x["block"], "by": x["by"], "tx": x["tx"]})
        elif s is None and x["repaid"] > 0:
            state.setdefault("seen", {})[x["mid"] + x["user"]] = {"block": None, "race": "lost_race", "taken": x["block"], "by": x["by"], "tx": x["tx"]}


def rehearse(state, t0):
    """期限の前の試し：いまの借金が期限の後も残っていたら、を時刻だけ進めて試す。成績には数えない。"""
    began = time.time()
    eth, gp = prices()
    out, done = [], state.setdefault("rehearsed", {})      # done：市場＋秒 → 最後に予行した時刻。12-25：前は毎回 1 つ目の市場から始め、中継が混むと後ろの市場が時間切れになっていた
    todo = [(mid, m, sec) for mid, m in sorted(state["markets"].items(), key=lambda kv: kv[1]["maturity"])
            if m["loan"] == USDC and t0 < m["maturity"] < t0 + REHEARSE_DAYS * 86_400 for sec in REHEARSE_AT]
    todo.sort(key=lambda x: done.get(f"{x[0][:10]}:{x[2]}", 0))      # 長く試していないものから（同じなら期限の近い順のまま）
    seen_debts = {}
    for mid, m, sec in todo:
        if mid not in seen_debts:
            seen_debts[mid] = read_debts(state, mid)
        debts = seen_debts[mid]
        if any(debts.values()):
            s0 = time.time()
            if s0 > began + REHEARSE_BUDGET:
                out.append({"mid": mid[:10], "sec": sec, "why": {"out_of_time": 1}})      # 黙って 0 行にしない
                return out
            best, why = search(state, mid, m, debts, t0, eth, gp, at=m["maturity"] + sec)
            done[f"{mid[:10]}:{sec}"] = int(began)
            out.append({"mid": mid[:10], "sec": sec, "rank_usd": round(best["rank"], 2) if best else None,
                        "kept_usd": round(split_profit(best["profit"] / 1e6, eth, gp)[1], 2) if best else None, "n": len(best["users"]) if best else 0,
                        "borrow_usd": round(best["borrow"] / 1e6) if best else None, "why": why, "took": round(time.time() - s0, 2)})
    return out


def leftovers(state, ids):
    """市場ごとの残り：全体（totalUnits − withdrawable）と、見つけた借り手の分。差が大きければ借り手を集め切れていない。"""
    got = multicall([(MIDNIGHT, s + id_bytes(i)) for i in ids for s in (S_UNITS, S_WITHDRAWABLE)])
    out = {}
    for k, i in enumerate(ids):
        a, b = got[2 * k], got[2 * k + 1]
        v = sorted((d / 1e6 for d in read_debts(state, i, True).values() if d > 0), reverse=True)
        out[i[:10]] = {"all_usd": round((word_int(a[1]) - word_int(b[1])) / 1e6) if a[0] and b[0] else None,
                       "known_usd": round(sum(v), 2), "n": len(v), "top": [round(x, 2) for x in v[:5]]}
    return out


def due_now(state, t0):
    """いま見る市場。期限の少し前から、約 2 時間後まで毎回、その後は 10 分おき。"""
    out = []
    for i, m in state["markets"].items():
        after = t0 - m["maturity"]
        if m["loan"] != USDC or not WATCH_FROM - WATCH_SEC <= after <= TAIL_TO:
            continue
        if after > WATCH_TO and t0 - state.setdefault("tail_t", {}).get(i, 0) < TAIL_GAP:
            continue
        out.append(i)
    return out


def _step(state, res):
    t0 = time.time()
    head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    # 12-23：期限の前後は古い側を読まない（1 回 12.88 秒のうち多くがさかのぼりで、期限の直後に見る時間が無くなる）
    hot = any(-HOT_BEFORE <= t0 - m["maturity"] <= WATCH_TO for m in state.get("markets", {}).values() if m["loan"] == USDC)
    state["hot"] = hot
    fresh = scan(state, head, res, back=not hot)
    try:
        load_markets(state)
    except ValueError:
        fail(res, "market_config_bad", "Midnight の市場が読めない")
        res["errors"] += 1
        return
    judge_race(state, fresh)
    mk = state["markets"]
    due = due_now(state, t0)
    log = state.setdefault("watch_log", [])
    while due:
        now = time.time()
        looked = state.setdefault("tail_t", {})
        for i in sorted(due, key=lambda x: looked.get(x, 0)):      # 12-25：いちばん長く見ていない市場から
            if now < mk[i]["maturity"] + WATCH_FROM:
                continue
            log.append(look(state, i, mk[i], now, res))
            looked[i] = now
            now = time.time()
            if res.get("intents"):      # 12-25：残りの市場を待たずに送る係へ渡す（前は全部の市場を試し終わるまで渡さず、cbBTC の市場だけで 13〜24 秒遅れた）
                break
        fast = any(now < mk[i]["maturity"] + FAST_TO for i in due)
        if res.get("intents") or not fast or time.time() + WATCH_GAP > t0 + WATCH_SEC:      # 依頼が出たら早く終えて送る係に渡す
            break
        time.sleep(WATCH_GAP)
    state["watch_log"] = log = log[-600:]
    if not due:
        fail(res, "no_opportunity")
        if t0 - state.get("rehearse_t", 0) > REHEARSE_SEC:
            state["rehearse_t"] = t0
            near = sorted((i for i, m in mk.items() if m["loan"] == USDC and m["maturity"] > t0 - TAIL_TO), key=lambda i: mk[i]["maturity"])[:12]
            state["left"] = leftovers(state, near)
            try:
                state["rehearsal"] = {"t": int(t0), "rows": rehearse(state, t0)}
            except Exception as e:  # noqa: BLE001
                state["rehearsal"] = {"t": int(t0), "error": str(e)[:160]}
    state["takes"] = takes = (state.get("takes", []) + fresh)[-300:]
    good = [r for r in log if (r.get("net_usd") or 0) > 0]
    races = [s["race"] for s in state.get("seen", {}).values()]
    res.setdefault("sim_positive_now", 0)
    res.update({
        "markets": len(mk), "users": sum(len(v) for v in state["users"].values()), "left": state.get("left"), "rehearsal": state.get("rehearsal"),
        "next": sorted(({"market": i[:10], "in_sec": int(m["maturity"] - t0)} for i, m in mk.items() if m["maturity"] > t0), key=lambda x: x["in_sec"])[:6],
        "scan": {k: state.get(k) for k in ("fwd", "back", "back_floor", "chunk")}, "holes": len(state.get("holes", [])),
        "no_route": [c for c, r in state.get("routes", {}).items() if not r["r"]],
        "third_party_liqs": len(fresh), "takes_n": len(takes), "takes_usd": round(sum(x["repaid"] for x in takes), 2),
        "earner_seen": sum(1 for x in takes if x["by"] in EARNERS), "last_take": takes[-1] if takes else None,
        "won_race": races.count("won_race"), "lost_race": races.count("lost_race"), "unknown": races.count("unknown"),
        "first_positive": good[0] if good else None, "best_positive": max(good, key=lambda r: r["net_usd"]) if good else None,
        "watch_n": len(log), "watch_last": log[-3:], "sec": round(time.time() - t0, 2),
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


# MidnightBidLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/test_fb_liq_midnight_bid_eth.py が、作り直した結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80637a4e4ecf116100575780637a4e4ecf1461012d5780638da5cb5b1461014c5780639120cb4e1461016a578063d8fbc83314610197578063fa461e33146101b6575f80fd5b806331f57072146100925780633fc8cef3146100b357806366fe1add146100ef5780637372014e1461010e575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac36600461147f565b6101d5565b005b3480156100be575f80fd5b506003546100d2906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100fa575f80fd5b506004546100d2906001600160a01b031681565b348015610119575f80fd5b506002546100d2906001600160a01b031681565b348015610138575f80fd5b506100b16101473660046114de565b610537565b348015610157575f80fd5b505f546100d2906001600160a01b031681565b348015610175575f80fd5b50610189610184366004611549565b61057c565b6040519081526020016100e6565b3480156101a2575f80fd5b506001546100d2906001600160a01b031681565b3480156101c1575f80fd5b506100b16101d0366004611604565b6108f0565b6001546001600160a01b0316331415806101f25750600554600114155b1561021057604051630d84beff60e31b815260040160405180910390fd5b5f808080610220858701876117c7565b600254604051633f08041b60e21b81526004810186905294985092965090945092505f916001600160a01b039091169063fc20106c906024015f60405180830381865afa158015610273573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f1916820160405261029a9190810190611947565b60408101516002549192506102b8916001600160a01b03168a610969565b5f805b8451811015610304576102e98388888885815181106102dc576102dc611a12565b6020026020010151610a5e565b156102fc57816102f881611a3a565b9250505b6001016102bb565b50805f0361032557604051636e902f5b60e11b815260040160405180910390fd5b5f8260600151868151811061033c5761033c611a12565b60200260200101515f0151905083515f14801561036f575082604001516001600160a01b0316816001600160a01b031614155b1561038d5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156103d1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103f59190611a52565b90505f5b85518110156104525761042686828151811061041757610417611a12565b60200260200101518484610c2d565b915085818151811061043a5761043a611a12565b602090810291909101810151015192506001016103f9565b5060408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561049b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104bf9190611a52565b90508b8110156104f15760405163ba0e3cc360e01b815260048101829052602481018d90526044015b60405180910390fd5b604085015160025461050d91906001600160a01b03165f610969565b604085015160015461052991906001600160a01b03168e610969565b505050505050505050505050565b5f546001600160a01b03163314610561576040516330cd747160e01b815260040160405180910390fd5b5f546105789083906001600160a01b031683610f7a565b5050565b5f80546001600160a01b031633146105a7576040516330cd747160e01b815260040160405180910390fd5b600554156105c857604051633ef3337560e01b815260040160405180910390fd5b600254604051633f08041b60e21b8152600481018b90525f916001600160a01b03169063fc20106c906024015f60405180830381865afa15801561060e573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f191682016040526106359190810190611947565b60400151905060038411806106995750831580159061069957506001600160a01b0381168585610666600182611a69565b81811061067557610675611a12565b905060400201602001602081019061068d9190611a7c565b6001600160a01b031614155b156106b75760405163c4c321d160e01b815260040160405180910390fd5b60016005556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610700573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107249190611a52565b905060015f9054906101000a90046001600160a01b03166001600160a01b031663e0232b4283898e8e8e8e8d8d60405160200161076696959493929190611a9e565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161079393929190611ba7565b5f604051808303815f87803b1580156107aa575f80fd5b505af11580156107bc573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b03851691506370a0823190602401602060405180830381865afa158015610804573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108289190611a52565b9050818111610837575f610841565b6108418282611a69565b93508484101561086e5760405163c7cdcdad60e01b815260048101859052602481018690526044016104e8565b5f6108798486610fa9565b5f6005559050610888846112e5565b60035461089d906001600160a01b03166112e5565b604080518b8152602081018790529081018290528d907f122414e2bc72a16c0260ce6a64d527cbb9601af154dece49f7202c3f80cf9bdb9060600160405180910390a25050505098975050505050505050565b6006546001600160a01b03163314158061091357506006546001600160a01b0316155b806109215750600554600114155b1561093f57604051630d84beff60e31b815260040160405180910390fd5b600754610963906001600160a01b0316335f871361095d5785610f7a565b86610f7a565b50505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506040516109cd9190611bd6565b5f604051808303815f865af19150503d805f8114610a06576040519150601f19603f3d011682016040523d82523d5f602084013e610a0b565b606091505b5091509150811580610a395750805115801590610a39575080806020019051810190610a379190611bf1565b155b15610a5757604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6002546040516349d7a8e160e11b8152600481018590526001600160a01b0383811660248301525f9283929116906393af51c290604401602060405180830381865afa158015610ab0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ad49190611a52565b60408088015190516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610b21573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b459190611a52565b9050811580610b52575080155b15610b61575f92505050610c25565b610b7c87865f848610610b745784610b76565b855b8861136c565b92508215610b8f57600192505050610c25565b60025460405163ecdcc72d60e01b8152600481018890526001600160a01b038681166024830152604482018890525f92169063ecdcc72d90606401602060405180830381865afa158015610be5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c099190611a52565b90508015610c2157610c1e8887835f8961136c565b93505b5050505b949350505050565b5f811580610c505750826001600160a01b031684602001516001600160a01b0316145b15610c6e5760405163c4c321d160e01b815260040160405180910390fd5b60208401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cb6573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cda9190611a52565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610d21573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d459190611a52565b60208701518751600680546001600160a01b03199081166001600160a01b03938416908117909255600780548b851692168217905593945091169091109063128acb0830838881610daa5773fffd8963efd1fc6a506488495d951d5263988d25610db1565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610e18573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e3c9190611c10565b5050600680546001600160a01b03199081169091556007805490911690556040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610e9e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ec29190611a52565b610ecc9084611a69565b9050858114610ef85760405163ba0e3cc360e01b815260048101829052602481018790526044016104e8565b60208801516040516370a0823160e01b815230600482015285916001600160a01b0316906370a0823190602401602060405180830381865afa158015610f40573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f649190611a52565b610f6e9190611a69565b98975050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610994565b6003546004805460408051630dfe168160e01b815290515f946001600160a01b0390811694931692859283928592630dfe1681928082019260209290918290030181865afa158015610ffd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110219190611c32565b836001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa15801561105d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110819190611c32565b91509150836001600160a01b0316876001600160a01b0316148061110c5750866001600160a01b0316826001600160a01b03161480156110d25750836001600160a01b0316816001600160a01b0316145b8061110a5750836001600160a01b0316826001600160a01b031614801561110a5750866001600160a01b0316816001600160a01b0316145b155b1561111d575f9450505050506112df565b5f61271061112d611b5889611c4d565b6111379190611c64565b9050805f0361114d575f955050505050506112df565b5f61117f6040518060400160405280876001600160a01b03168152602001886001600160a01b03168152508a84610c2d565b90505f6002611191620dbba03a611c4d565b61119c906003611c4d565b6111a69190611c64565b90505f611b586111b881612710611a69565b6111c29085611c4d565b6111cc9190611c64565b90505f8183116111dc575f6111e6565b6111e68284611a69565b90508084116111f5575f6111ff565b6111ff8185611a69565b9950895f03611219575f99505050505050505050506112df565b604051632e1a7d4d60e01b8152600481018b90526001600160a01b038a1690632e1a7d4d906024015f604051808303815f87803b158015611258575f80fd5b505af115801561126a573d5f803e3d5ffd5b50506040515f92504191508c908381818185875af1925050503d805f81146112ad576040519150601f19603f3d011682016040523d82523d5f602084013e6112b2565b606091505b50509050806112d45760405163197121f560e01b815260040160405180910390fd5b505050505050505050505b92915050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015611329573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061134d9190611a52565b90508015610578575f546105789083906001600160a01b031683610f7a565b600254604080516020810182525f808252915191926001600160a01b031691634f2c004960e11b916113b1918a918a918a918a918a9160019130918c91602401611ce9565b60408051601f198184030181529181526020820180516001600160e01b03166001600160e01b03199094169390931790925290516113ef9190611bd6565b5f604051808303815f865af19150503d805f8114611428576040519150601f19603f3d011682016040523d82523d5f602084013e61142d565b606091505b5090979650505050505050565b5f8083601f84011261144a575f80fd5b50813567ffffffffffffffff811115611461575f80fd5b602083019150836020828501011115611478575f80fd5b9250929050565b5f805f60408486031215611491575f80fd5b83359250602084013567ffffffffffffffff8111156114ae575f80fd5b6114ba8682870161143a565b9497909650939450505050565b6001600160a01b03811681146114db575f80fd5b50565b5f80604083850312156114ef575f80fd5b82356114fa816114c7565b946020939093013593505050565b5f8083601f840112611518575f80fd5b50813567ffffffffffffffff81111561152f575f80fd5b6020830191508360208260061b8501011115611478575f80fd5b5f805f805f805f8060c0898b031215611560575f80fd5b8835975060208901359650604089013567ffffffffffffffff80821115611585575f80fd5b818b0191508b601f830112611598575f80fd5b8135818111156115a6575f80fd5b8c60208260051b85010111156115ba575f80fd5b6020830198508097505060608b0135955060808b01359150808211156115de575f80fd5b506115eb8b828c01611508565b999c989b50969995989497949560a00135949350505050565b5f805f8060608587031215611617575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561163b575f80fd5b6116478782880161143a565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff8111828210171561168a5761168a611653565b60405290565b6040516080810167ffffffffffffffff8111828210171561168a5761168a611653565b604051610100810167ffffffffffffffff8111828210171561168a5761168a611653565b604051601f8201601f1916810167ffffffffffffffff8111828210171561170057611700611653565b604052919050565b5f67ffffffffffffffff82111561172157611721611653565b5060051b60200190565b5f82601f83011261173a575f80fd5b8135602061174f61174a83611708565b6116d7565b82815260069290921b8401810191818101908684111561176d575f80fd5b8286015b848110156117bc5760408189031215611788575f80fd5b611790611667565b813561179b816114c7565b8152818501356117aa816114c7565b81860152835291830191604001611771565b509695505050505050565b5f805f80608085870312156117da575f80fd5b843593506020808601359350604086013567ffffffffffffffff80821115611800575f80fd5b818801915088601f830112611813575f80fd5b813561182161174a82611708565b81815260059190911b8301840190848101908b83111561183f575f80fd5b938501935b82851015611866578435611857816114c7565b82529385019390850190611844565b96505050606088013592508083111561187d575f80fd5b505061188b8782880161172b565b91505092959194509250565b80516118a2816114c7565b919050565b5f82601f8301126118b6575f80fd5b815160206118c661174a83611708565b82815260079290921b840181019181810190868411156118e4575f80fd5b8286015b848110156117bc57608081890312156118ff575f80fd5b611907611690565b8151611912816114c7565b8152818501518582015260408083015190820152606080830151611935816114c7565b908201528352918301916080016118e8565b5f60208284031215611957575f80fd5b815167ffffffffffffffff8082111561196e575f80fd5b908301906101008286031215611982575f80fd5b61198a6116b3565b8251815261199a60208401611897565b60208201526119ab60408401611897565b60408201526060830151828111156119c1575f80fd5b6119cd878286016118a7565b6060830152506080830151608082015260a083015160a08201526119f360c08401611897565b60c0820152611a0460e08401611897565b60e082015295945050505050565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b5f60018201611a4b57611a4b611a26565b5060010190565b5f60208284031215611a62575f80fd5b5051919050565b818103818111156112df576112df611a26565b5f60208284031215611a8c575f80fd5b8135611a97816114c7565b9392505050565b5f60808201888352602088818501526040608060408601528288845260a0860190508993505f5b89811015611af3578435611ad8816114c7565b6001600160a01b031682529383019390830190600101611ac5565b50858103606087015286815282019250865f5b87811015611b49578135611b19816114c7565b6001600160a01b0390811686528285013590611b34826114c7565b16858501529382019390820190600101611b06565b50929b9a5050505050505050505050565b5f5b83811015611b74578181015183820152602001611b5c565b50505f910152565b5f8151808452611b93816020860160208601611b5a565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f611bcd6060830184611b7c565b95945050505050565b5f8251611be7818460208701611b5a565b9190910192915050565b5f60208284031215611c01575f80fd5b81518015158114611a97575f80fd5b5f8060408385031215611c21575f80fd5b505080516020909101519092909150565b5f60208284031215611c42575f80fd5b8151611a97816114c7565b80820281158282048414176112df576112df611a26565b5f82611c7e57634e487b7160e01b5f52601260045260245ffd5b500490565b5f815180845260208085019450602084015f5b83811015611cde57815180516001600160a01b03908116895284820151858a0152604080830151908a0152606091820151169088015260809096019590820190600101611c96565b509495945050505050565b6101208082528a519082015260208a01516001600160a01b0390811661014083015260408b01511661016082015260608a015161010061018083018190525f9190611d38610220850183611c83565b915060808d01516101a085015260a08d01516101c085015260c08d0151611d6b6101e08601826001600160a01b03169052565b5060e08d01516001600160a01b038116610200860152508b60208501528a6040850152896060850152611da9608085018a6001600160a01b03169052565b87151560a08501526001600160a01b03871660c08501526001600160a01b03861660e085015283820390840152611de08185611b7c565b9c9b50505050505050505050505056fea26469706673582212200484718793bed6e5af35d4d5b85fdee6232fb21bd00781c8de7f2de06c9597a964736f6c63430008180033"
