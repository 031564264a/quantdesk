"""fb_liq_capyfi_eth：Ethereum の CapyFi（Compound v2 型。ドルの担保でアルゼンチンペソ連動の wARS を借りる人が多い）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol に手順を渡す）。
まねた相手：契約 0x255f5640c45edd611db6145a7638ad15e845be6b（送り主 0x24e263d804efaa51ad533408fb25bac2f80d30f3）
  取引 0x164389e0c7814bdadbe439949d710d7b3df0037937ebe48122ca48801bd9fa75（ブロック 26,695,468）：250,372 wARS（144.63 USDC で買う）を返し、161.58 USDT の担保を取って +0.01107 WETH（約 16.8 ドル）、ガス 0.00009 ETH。
  同じ人の残りを 0xcb794305595cd1e91eaf3c375f3a35d45af0109d（2 件）と上の契約（1 件）が 3 時間のうちに取った。notes/earners/2026-12-25-ethereum-capyfi-wars-liquidation.md
期待値：1 件 数ドル〜20 ドル（上の 1 件は、うちの手順を同じ状態で試算して +16.75 USDC、ガスの前。未実現）。直近 14 日に 6 件、うち残りが大きかったのは 1 件＝1 日 約 1 ドルの桁。ペソが急に上がった日は、ペソ建ての借金 約 11.8 万ドルの人がまとめて割れる。
うまくいっている印：shortfall_accounts が 1 以上の回に sim_positive_step が出る。stale_short（契約の保存値では健全、利息を足すと割れ）が出る。
だめな印：last_takes に清算が出たのに、その前に sim_positive が無い（race_lost）＝割れた次のブロックで大手に取られている。
待っている出来事：ペソの値上がり（値段の係の更新）と利息（wARS の借り年利 約 24%）。最後に起きたのは 2026-12-24 08:40 JST ごろ（ブロック 26,696,368）。12-25 05:54 の時点で、いちばん近い wARS の借り手は余裕 3.8%（借金 約 1.38 万ドル）。
一度きり：いいえ。
しくみ：借りた額が担保 × 担保率を超えた口座は、だれでも借金の半分まで返し、返した額 × 1.08（うち 2.8% は市場の取り分）の担保を受け取れる。
  1 取引：Morpho から USDC を借りる → Uniswap v4 の wARS/USDC の池で要る分だけ買う（Universal Router）→ liquidateBorrow → cToken を redeem → 担保を USDC に売る → 返す → 残りは USDC。
  借金が USDC・USDT などの時は、その通貨を直に借りて返す。
足した工夫：健全度は、同じ eth_call の中で全市場の accrueInterest() を先に呼んでから読む（契約の答えは、最後にだれかが触った時の古い借金のまま）。
扱わないもの：LAC を担保にした大口（0x677f6990…、借金 約 69 万ドル・余裕 0.11%）。LAC は売れない。ETH そのものの市場（caETH）は共有の契約が ETH を受け取れないので外れる。
割り込みはしない。未確定の取引は見ない。自己完結。元の形は bots/fb_liq_comp2_small_arb。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30                 # runner の最短。大手は割れた次のブロック（12 秒）で取るので、取り残しと利息の反映漏れを狙う
ENABLED = True
NAME = "fb_liq_capyfi_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
# Comptroller（市場の一覧・値段の係・上限・報奨はここから読む）
COMPTROLLERS = ("0x0b9af1fd73885ad52680a1aeaa7a3f17ac702afa",)
# caLAC：LAC は値段の係が 0.009995 ドルに固定（30 日で 1 度も動かず）、v2・v3 の池は 0・直近 7 日の移動 0 ＝ 売れない（閉じ込め）ので、清算の相手にしない
SKIP_MARKETS = ("0x0568f6cb5a0e84faca107d02f81ddeb1803f3b50",)
WNATIVE = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
WARS = "0x0dc4f92879b7670e5f4e4e6e3c801d229129d90d"          # ペソに連動する通貨。売り場は Uniswap v4 の 1 つだけ
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
# 利益を残してよいお金 → (桁, 1 ドルなら 1・値段の係で読むなら 0)。ETH の値段は ETH_FEED（Chainlink）
CASH = {USDC: (6, 1), USDT: (6, 1), WNATIVE: (18, 0)}
ETH_FEED = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"
USD_REF = None
NATIVE_USD = 0
MIDS = (USDC, WNATIVE, USDT)
FACTORIES = (
    ("v3", "0x1f98431c8ad98523631ae4a59f267346ea31f984", "uint24", (100, 500, 3000)),
)
FLASH = (("morpho", "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", 0, None),)
# 貸し手がいない通貨（wARS）は、USDC を借りて v4 の池で要る分だけ買ってから返す。
# v4 の池の鍵 (currency0, currency1, fee, tickSpacing, hooks)。PositionManager の poolKeys で読んだ（フック無し）
UROUTER = "0x66a9893cc07d91d95644aedd05d03f95e1dba8af"       # Uniswap の Universal Router（v4 に対応した版）
V4_KEYS = {WARS: (WARS, USDC, 500, 5, "0x" + "0" * 40)}
BUY_PAD = 1.3                                                # 買うために借りる USDC の余裕（使わなかった分は戻り、手数料は 0）
# True＝PaperExecutor（paper の試算だけ）、False＝共有の実行契約そのもの
EXT = False
# 依頼（intents）を出すか
LIVE = True
# L1 に載せる分の見積もり
L1_USD = 0.0
LOG_CHUNK = 5_000
FWD_CHUNKS = 3
BACK_CHUNKS = 4
# 借り手をさかのぼって集める下限のブロック
BACK_FLOOR = 25_500_000
# 余りがこれ未満の口座は毎回見る（値段の係の単位）
HOT_LIQ = 100
# 最初から見る借り手（12-25 05:54 に、借金 20 ドル以上で担保が caLAC でない 135 人。頭の 0x は省く）
SEEDS = tuple("0x" + a for a in """
    9fb13a7df5d66698bc47e719578f923d853f0ee3 e1d390fca95017b4d0d70f123804dd4ebd3c5ecb 40cc9c285863e8b3a6b0be29e603926dcf405f58 30ebf4553cc95bee0a1a8063197d0c12b35f8a45
    7aa8cbf739e946797f8cce4d7f6f4aa6b316bb55 064836e83a7a33e994728dfec8a998a07e5fe658 6cfbf90a27d0cae2d476b857fda6b187672195a7 a8dae81a81e0a674898cc23ed8b76b907afd7359
    ab4e34cce2da66d5f46df48a0f8cd5a0fe16fbd2 3254482825fbb2e9295e316112c62b89dd6b575d d7c7ab926ccd872bf7120eb0b5e93fb759fa7941 95cbbda273e74ec190b93a629412c204614ecaa4
    865b81c0c605059caacf4c32094eab8647a7a8ec bf04a32b026eda720bc08e1325e765d3e7d7b9dc 260d0f8a3ab8d086d9e6f654036f707b9c24aee3 12669c561314ac1b374195ad40eee3f6e036b4be
    c2745fd91ff1b28404f87c4b2128dc5421061acf 45a575a666ba6ae77a8404d035bb6ac14f42c353 e93cdbf14a1368d6b12d2358d569fb8834af51a9 518dc570ed4f2275231a63a2ea678ff89e6c8386
    abcf4caf683783ebf144583402383c1bde1542de a1930acfc2d57a7f03af55fd2c798756c35bac71 ed8b3c0697c86e1ff3062ace41557bef7e3fa73b 24cad0d3e9c027f6f284e768fcd0fae7c20680e5
    7fa5c90b42c6679ee35e4ca2d3ec4a1271474098 d759f67a34c1a410bc1ce40e2f2710ba975ab4e7 63b45ac7b4fc023f7d07393127d4241277e75d22 3b112b1b79b892fe2112fb7947956d763033d141
    85e0dd401185d3f1793d7ebeb0e6b8b8d3f482b4 42ae5b08acf32eb96b9698e6c80c18706d396e7f 6658d8f3e9143ca710455f9e1d89d7c5a0f8c4eb 0a9871d3d908bd6df616852759cc8efd80273734
    fb3d91654bc0f25eb931b40c973ac452b4105b8e d8526df6ed3718442f12b25776ca8bed65accef2 2c8a2874e64929780a5f5d0dfce01e79d4af9548 e1cba7d2909ab1a61a07a5188d4e12ac7f427467
    b70fbe2a8781afba03710fd46591a95c3970595f 625790213dba4b1a5af3267760bb9e96974b52bb b8dde99342ffa636bc5fc330487df79238ffe8a7 9ce7feae3c859a6cafc2fad17b774861db0bbbac
    8459ce3c2c5c339aec4b924eb8d1513f1d06eac6 07486f217f33e3995cbbd149831aaf7f1e9bb3a3 496ba22c20e6637c1a58f386fab6d94994369633 6b906e56991bdca1a713f4366636436f195a4c6a
    90ac000bc215f04acf4d9a855d88224ba6e7bc57 25b4a76cb54ff624c61f2adcbebf56db8bd525ab d7d67d448ad9f607184124f7c94c3c3d4ca0e96b c247c9d299f6aabcdc6e640519e2aecee659db8c
    dd7913a26745da03f115549e2123d998ea7f2183 03831e3e3c8b7b0f0b359c896b0017cb7fc2bd67 73be0e82199fdc8e48ab3fa3e43e6e802eb1d87a 7220df25a88efa058a286c8924f8e3e5e9127442
    9a1e902bf18f68b4d0059471658d94a4fc158728 1f5c4ef0c96de9cbd84bd2fb1461e04705c752be 52167425504f4291edb856be5d3f653d73965dd6 bb1dd1c28b81c0404ccc34fa92e0c7dbd8bf0745
    e9d86cd49df5f982165390d801e348dfcc9e7b48 60c9f47064fbaf3eb118c973d7333fe5c1508cc0 2a3a28f5d0f93caa43f0d5547b4b5b8d8382e6d3 7bd6cb5ce64d3349c8d6a8f9e27b7a60c32eb02d
    0b1d0ac0c359edef2c23416a9c331ff48cae7ef2 7280226a77a29f0ddee7f44a49cc40b3ed473c52 930d5cdce35dd1ab3efd3f71b2c12524a5446d68 ec227ac92f7a8c28c344752a85da87dd4965203d
    4acf964a99573f3c1916f839baff8bd4e1a88a5c 875b22d764b16763f83b3b89ca4bee2bfe4b4305 b82b223840b7e9d0c31eff08ef6e75f07ee7903f b317f2a0e64e69eefc742a2f7e042855c3388342
    711137d4c6d10389b673dd847993752306b1cc82 9b3e7292cdf30f371865d61ed079feb4ea2fb721 edbccd4d54f6a8b334341d0ec7b16d03d06e1164 a2ea0d7b199c5920957a5a622366602c7fd50f9a
    6fbed0ce00f54d29ea727cedec6b3674db510b44 599eeb2e41bb20e90ffdf8a01f1220fc53ca19ee 63cba631f9f150e940afb406030872af30fcc401 eaa95664043af26e81ac59dcd1ea552846b5cfc1
    8434d0bdd029339ad3c0d60189959f3f59e56bf6 af51086ffe17d431d0b046a66bf5a4888fdb4dcc 789c0334a77099c4a249b3f98814c4afe3e4a0ba 18545da2ad76b258e5ac21de811663344c6745e6
    ef2ef68f16c27c3fd6874a155f811278578520ec ca7250bfcc4e590d39e7294b0c50d9eafbbf0799 3e0cf96711f1a47e0f61664158e3885d23a4e96d 098112e208014598d2c12f06d7a7f35dfaebe22b
    6bf17b1c05bce1f3985ecfccdba02f02956ae217 dc6198fc2f500c010baa574713dff15285ccc12c 17e19d76c8a50f8ce80a7dc2e616671e67d7da06 ae64819e1dd93d03c7682b44fac30cc2c57278fb
    881fcf4d75a5905673bf2f917d708f642d3fe091 b44cf911d6ba7740bb7bbcca5bb7cd625fb0d742 7ab5fcafeeb8fb3e7c2fd4c70a42c3665270e152 a4447584de8e38b68167d1b1bf5e876225f2efd6
    3135f737a9e79819b57077025ba96edef148259e 071f33ea2db7f4aef3f7213f95835cc81cf20ce0 dc2959137b7ef0ca40f209beeb213b76682fe032 978fda94ac57868eed1fae9d36a53b6cc503f377
    82a908aa8c0238336ea301aa95c57c34fae12172 2041c932ec44247c10bd8d98c809283d03cf23f0 c4b6928d8b80b621a04e7cb79de0ff314b283404 e4ccc5400f9dbdbcea5e9d3f79382cda60193fe6
    33b12d75ca7225149e20cdd01d16d2cf3a551750 8cfb2eafd6a16c567226c1a1c63a7affd9ec5fd3 05548c65a61d7092ac3f008fed22f614c1d88de2 4c509ad3d474e085ecb9310611ea857c235924a0
    41f1487fa3b3bbd94c16cfad7abb607daaae3d60 51ea0f32a9cf16af2f1a349c2c425415af1ccbe6 d02e503e483e8bef1c228e470d215f5bb74ef20f ab6b9cc149abefb4d5cde91e5da6fc2a00fb8084
    5cc30ad277014b4183a6d3d6dfc8654e96141730 286f696f42be7c630a45834e70f675c450846d94 8a019c9df3cc9136b7fdc55889381092d6d6a839 1aa6050868dfc62baabd4f5af2c3105ed4223530
    56bc377d3dda45a9b129809c73f72af690a560f1 3f3363cd744f6ddf90b8ad6465b47dce878cf2c7 beffada5ae7ca2fc4359eeaa74383484ec6f6065 53009fb7e2082f9287af73320942811a78f674b8
    37b78e45fa57746cb4792bccbbadde9997b325fd 4aff8359d80e55f1c57c1bf8a2f0c514f556efab f767fb2a81a328c506bc25d60d40856fc4758892 9b61e4f37273dee8534feec348405c6df7e2bd43
    1a64f74bdc2116a95f3810bdb9b1e3ea3f68ab29 c0308ce08ad340bacb94891ab5274edb7e265a62 e151c7712d0282405e60bad146cc2b0d8fd6d45e 670eea9d1ff878e51bfe7b0e22f33358582d3ddf
    56eaeb4694617892f5318aa09c33bcadbb1fc36d 6b41157f37ee2393ff7bb46737e34965385e1ba6 d63e6a63706ee25587dab2f173abdc80f97be391 4396b4337d7d62791a552449f9f6c5f24c539eea
    5d0aeebe41fc85c04ca891d842590039fb665b19 ce7aaea9bc04083dcf12a4a7169d0f62305fc776 58a332f200f0288154196c913d8bc74b9d7205a5 02b8a887a919f262ebac8400288936e3e8ac7a13
    766c28ca67e001822299bc24d2a7bc01aeb552c7 0d4fb0237ca4d1934186dbfbc429747d06756537 b65d4e9529e6e27c00b1789b9053c128b0eb7f83
""".split())
CHUNK = 100

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（実行契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
ZERO = "0x" + "0" * 40
E18, MAX = 10 ** 18, 2 ** 256 - 1
MIN_NET_USD = 0.05
MIN_REPAY_USD = 0.5                                          # これ未満の返済は見ない（取り分が数セント）
GAS_FALLBACK, SIM_GAS = 1_300_000, 8_000_000
SIZES = (100, 50, 20, 5)                                     # 返済額：上限に対する %。薄い池では小口だけが黒字になる
MAX_USERS, MAX_TRY, MAX_ROUTES, STEP_BUDGET_SEC = 6, 24, 5, 100
MARKETS_TTL, ROUTES_TTL, FULL_EVERY_SEC = 6 * 3600, 3 * 3600, 300
SKIP_DUST_SEC, SKIP_FAIL_SEC, RESEND_SEC = 6 * 3600, 900, 30
MAX_BORROWERS, MIN_CHUNK, ADDR_PER_CALL = 4000, 50, 10
UNREAD_SEC, NEW_N, FEED_MAX_SEC = 60, 60, 7200                # 12-27：値段か建玉が読めなかっただけの人の休み（続くたびに倍）、ログで見つけたばかりの人を 1 回に読む人数、ETH の値段の古さの上限（Chainlink の更新は 1 時間ごと）
ACC_CHUNK, CHUNK_UP_OK = 60, 20                               # 口座の健全度は 1 人が重いので少しずつ。ログの幅は、続けて読めた回数がこれに届いたら倍に戻す
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")
E_TEXT, WHY = sel("Error(string)"), {}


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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m or "distance" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def wa(b):
    return "0x" + bytes(b)[12:32].hex()


def enc(sig, *args):
    """関数の書き方と引数 → calldata。"""
    types, depth, cur = [], 0, ""
    for ch in sig[sig.index("(") + 1:-1]:
        depth += (ch == "(") - (ch == ")")
        if ch == "," and not depth:
            types, cur = types + [cur], ""
        else:
            cur += ch
    return sel(sig) + encode(types + ([cur] if cur else []), list(args))


def over():
    return {DRY_ADDR: {"code": RUNTIME}}


def multi(calls, size=0, pre=()):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。Multicall3 の無いチェーンでは、仮の置き場所に置いた実行契約の同じ関数で読む。
    ノードの 1 回のガスの上限（BOB は 1,000 万）を超えたら、半分ずつに分けて読み直す。
    pre＝同じ eth_call の頭で先に呼ぶもの（利息を足すなど。答えには入れない）。12-27：分けた時も全部の片に付ける。"""
    out, size, pre = [], size or CHUNK, list(pre)
    to = MULTICALL3 or DRY_ADDR
    for k in range(0, len(calls), size):
        part = calls[k:k + size]
        data = enc("tryAggregate(bool,(address,bytes)[])", False, [(a, bytes(d)) for a, d in pre + part])
        try:
            raw = rpc("eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"] + ([] if MULTICALL3 else [over()]), 30)
        except RpcError as e:
            if "out of gas" not in str(e).lower() or len(part) < 2:
                raise
            out += multi(part, (len(part) + 1) // 2, pre)
            continue
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0][len(pre):]]
    return out


def load_markets(state, now):
    """Comptroller ごとの市場・値段の係・上限・報奨。underlying() の無い市場（native そのもの）は、EXT の契約でだけ扱う。"""
    if state.get("comps") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    comps, skipped, native = {}, 0, 0
    head = multi([(c, sel(f)) for c in COMPTROLLERS for f in ("getAllMarkets()", "oracle()", "closeFactorMantissa()", "liquidationIncentiveMantissa()")])
    for i, c in enumerate(COMPTROLLERS):
        h = head[4 * i:4 * i + 4]
        if len(h[0]) < 64 or any(len(x) < 32 for x in h[1:]):
            continue
        ms = [m.lower() for m in decode(["address[]"], h[0])[0]]
        r = multi([(m, sel(f)) for m in ms for f in ("comptroller()", "underlying()")])
        mk = {}
        for j, m in enumerate(ms):
            co, un = r[2 * j], r[2 * j + 1]
            if len(co) < 32 or wa(co) != c or m in SKIP_MARKETS:
                skipped += 1
                continue
            u = wa(un) if len(un) >= 32 else ZERO
            nat = u in (ZERO, "0x" + "e" * 40)
            native += nat
            if nat and not EXT:
                skipped += 1
                continue
            mk[m] = [WNATIVE if nat else u, int(nat)]
        comps[c] = {"m": mk, "oracle": wa(h[1]), "cf": num(h[2]), "inc": num(h[3])}
    if not any(c["m"] for c in comps.values()):
        raise ValueError("market_config_bad")
    state.update({"comps": comps, "markets_t": now, "markets_skipped": skipped, "native_markets": native})


def prices(state):
    """{市場: 値段（1 単位 → ドル × 1e36 の目盛り）}。値段の係がドル建てでないチェーンでは、USD_REF の市場（ドルの通貨）で割ってドルに直す。"""
    ask = [(c["oracle"], enc("getUnderlyingPrice(address)", m), m) for c in state["comps"].values() for m in c["m"]]
    raw = {m: num(b) if len(b) >= 32 else 0 for (_, _, m), b in zip(ask, multi([a[:2] for a in ask]))}
    k = 1.0
    if USD_REF:
        ref = raw.get(USD_REF[0], 0)
        if not ref:
            return {}
        k = 10 ** (36 - USD_REF[1]) / ref
    return {m: int(p * k) for m, p in raw.items() if p}


def price_of(token, state, px):
    """CASH の通貨 1 単位 → ドル。ドルの通貨は 1、ほかは値段の係（同じ通貨の市場）。"""
    dec, usd = CASH[token]
    if usd:
        return usd / 10 ** dec
    if token == WNATIVE:
        return (state.get("eth_usd") or 0) / 1e18
    return next((px[m] / 1e36 for c in state["comps"].values() for m, (u, _) in c["m"].items() if u == token and px.get(m)), 0)


def native_usd(state, px):
    return state.get("eth_usd") or 0


# ---------- 池と道 ----------

def pools_of(state, a, b, now):
    """2 つの通貨の池 [[番地, 型, 手数料 bps, a の残高, b の残高]]（b の多い順）。"""
    x, y = sorted((a, b))
    key = x + "|" + y
    c = state.setdefault("pools", {}).get(key)
    if not c or now - c["t"] > ROUTES_TTL:
        ask = []
        for kind, fac, how, args in FACTORIES:
            if kind == "v2":
                ask.append((fac, enc("getPair(address,address)", x, y), kind, how))
            else:
                ask += [(fac, enc(f"getPool(address,address,{how})", x, y, v), kind, 0) for v in args]
        got = {}
        for (_, _, kind, fee), r in zip(ask, multi([z[:2] for z in ask])):
            if len(r) >= 32 and num(r):
                got.setdefault(wa(r), [kind, fee])
        bal = multi([(t, enc("balanceOf(address)", p)) for p in got for t in (x, y)])
        rows = [[p, k, f] + [num(z) if len(z) >= 32 else 0 for z in bal[2 * i:2 * i + 2]] for i, (p, (k, f)) in enumerate(got.items())]
        c = state["pools"][key] = {"t": now, "r": [r for r in rows if r[3] and r[4]]}
    rows = c["r"] if (a, b) == (x, y) else [r[:3] + [r[4], r[3]] for r in c["r"]]
    return sorted(rows, key=lambda r: -r[4])


def routes(state, a, b, now):
    """a → b の道 [[(池, 型, 手数料, 入る通貨, 出る通貨), …]]。直の池と、MIDS を 1 つはさむ道。"""
    if a == b:
        return [[]]
    out = [[(p[0], p[1], p[2], a, b)] for p in pools_of(state, a, b, now)[:3]]
    for mid in MIDS:
        if mid in (a, b):
            continue
        one, two = pools_of(state, a, mid, now)[:1], pools_of(state, mid, b, now)[:1]
        out += [[(p[0], p[1], p[2], a, mid), (r[0], r[1], r[2], mid, b)] for p in one for r in two]
    return out[:MAX_ROUTES]


def lenders(state, token, amount, used, now):
    """借り先 [(型, 番地, 手数料 bps, 相手の通貨)]。決まった貸し手 → 通貨を持つ池の順。道に使う池は、鍵がかかるので借り先にできない。"""
    fixed = [((k, a, f, ZERO), hold.get(token) if hold else a) for k, a, f, hold in FLASH]      # Aave は通貨ごとの置き場（aToken）の残高を見る
    fixed = [x for x in fixed if x[1]]
    out = [x[0] for x, b in zip(fixed, multi([(token, enc("balanceOf(address)", h)) for _, h in fixed])) if len(b) >= 32 and num(b) > amount]
    if out:
        return out
    rows = []
    for o in MIDS + tuple(CASH):
        if o != token:
            rows += [(k, p, f, o, have) for p, k, f, _, have in pools_of(state, o, token, now) if p not in used and have > amount * 101 // 100]
    rows.sort(key=lambda r: -r[4])
    seen = set()
    for r in rows:
        if r[1] not in seen:
            seen.add(r[1])
            out.append(r[:4])
    return out[:2]


# ---------- 手順 ----------

def sell(route, me):
    st = []
    for p, kind, fee, a, b in route:
        if kind == "v3":         # 払うのは呼び返しの中（空の data）。額は持っている分の全部
            st.append((p, p, a, 68, enc("swap(address,bool,int256,uint160,bytes)", me, a < b, 0, SQRT_MIN if a < b else SQRT_MAX, b"")))
        else:
            st.append((me, ZERO, ZERO, 0, enc("swapV2(address,address,uint256)", p, a, fee)))
    return st


def v4_buy(token, amount, pay_max, me):
    """USDC で token をちょうど amount 買う 2 手順。使わなかった USDC は同じ取引で戻す。"""
    key = V4_KEYS[token]
    pay = key[1] if key[0] == token else key[0]
    ps = [encode(["((address,address,uint24,int24,address),bool,uint128,uint128,bytes)"], [(key, key[0] == pay, amount, pay_max, b"")]),
          encode(["address", "uint256", "bool"], [pay, 0, False]),       # SETTLE：router が持つ分で払う
          encode(["address", "address", "uint256"], [token, me, 0])]     # TAKE：買った分を全部受け取る
    inputs = [encode(["bytes", "bytes[]"], [bytes((0x08, 0x0b, 0x0e)), ps]), encode(["address", "address", "uint256"], [pay, me, 0])]
    return [(pay, ZERO, ZERO, 0, enc("transfer(address,uint256)", UROUTER, pay_max)),
            (UROUTER, ZERO, ZERO, 0, enc("execute(bytes,bytes[])", bytes((0x10, 0x04)), inputs))]


def run_data(state, comp, debt, coll, user, repay, lender, route, last, cash, min_profit, me=DRY_ADDR):
    """実行契約の run(...) の calldata。本番で送るのと同じ形。me＝実行契約の番地。
    借りる → 返済 → 担保を引き出す → 売る → 返す →（借りた通貨が換金できるお金でなければ）最後に替える。"""
    mk = state["comps"][comp]["m"]
    (d, dn), (c, cn) = mk[debt], mk[coll]
    plain = lambda to, data: (to, ZERO, ZERO, 0, data)  # noqa: E731
    st, loan, amt_loan = [], d, repay
    if d in V4_KEYS:             # 借りるのは USDC。担保も USDC に売って返す
        loan, amt_loan = USDC, lender[4]
        st += v4_buy(d, repay, amt_loan, me)
    if dn:
        st.append(plain(me, enc("liquidateNative(address,address,uint256,address,address)", debt, user, repay, coll, WNATIVE)))
    else:
        st += [plain(d, enc("approve(address,uint256)", debt, repay)), plain(debt, enc("liquidateBorrow(address,uint256,address)", user, repay, coll))]
    st.append((coll, ZERO, coll, 4, enc("redeem(uint256)", 0)))
    if cn or (EXT and c == WNATIVE):      # 中身がラップした native でも、ほどいて渡す市場がある（Bitlayer の ENZO の eBTC）
        st.append(plain(me, enc("wrapAll(address)", WNATIVE)))
    st += sell(route, me)
    kind, a, fee, other = lender[:4]
    if kind == "morpho":
        out = (a, a, ZERO, 0, enc("flashLoan(address,uint256,bytes)", loan, amt_loan, encode(["address", STEP + "[]"], [loan, st])))
    elif kind == "aave":
        out = (a, a, ZERO, 0, enc("flashLoanSimple(address,address,uint256,bytes,uint16)", me, d, repay, encode([STEP + "[]"], [st]), 0))
    else:
        amt = (repay, 0) if d < other else (0, repay)
        if kind == "v3":
            out = (a, a, ZERO, 0, enc("flash(address,uint256,uint256,bytes)", me, *amt, encode(["uint256", "uint256", STEP + "[]"], [*amt, st])))
        else:
            st.append(plain(d, enc("transfer(address,uint256)", a, repay * 10000 // (10000 - fee) + 1)))
            out = (a, a, ZERO, 0, enc("swap(uint256,uint256,address,bytes)", *amt, me, encode([STEP + "[]"], [st])))
    sweep = sorted({c, d, loan} | {h[4] for h in route + last})
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [[out] + sell(last, me), cash, min_profit, [x for x in sweep if x != cash]])


def why_of(e):
    """試算の取り消し → (理由コード, 儲け。NoProfit なら額)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:])
    where = ""
    while d[:4] == E_STEP:       # どの手順で止まったか（外から順に）と、いちばん中の理由
        i, d = decode(["uint256", "bytes"], d[4:])
        where += f"{i}."
    if where:
        WHY[where + d[:4].hex() + (":" + d[68:100].split(b"\0")[0].decode("latin1") if d[:4] == E_TEXT else "")] = 1
    return ("sim_revert_protocol" if d or where or "revert" in str(e).lower() else rpc_kind(e)), None


def simulate(state, args):
    """本番と同じ形で動かす → (儲け, 理由)。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(state, *args, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, "latest", over()], 30)
        return None, "sim_revert_protocol"
    except RpcError as e:
        kind, got = why_of(e)
        return (got, None) if kind == "profit" else (None, kind)


def gas_of(state, args):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(state, *args, 1).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", over()], 30), 16), 0
    except Exception:  # noqa: BLE001 - state override つきの見積もりを持たないノードがある
        return GAS_FALLBACK, 1


def positions(state, comp, user, px):
    """借り手の建玉 → (借金 [(ドル, 市場, 額)], 担保 [(ドル, 市場, 引き出せるドル)], 建玉か値段の読めない市場の数)。大きい順。担保に入れていない預けも清算では取れるので全部見る。"""
    ms = list(state["comps"][comp]["m"])
    r = multi([x for m in ms for x in ((m, enc("getAccountSnapshot(address)", user)), (m, sel("getCash()")))])
    de, co, lack = [], [], 0
    for j, m in enumerate(ms):
        s, cash = r[2 * j], r[2 * j + 1]
        bad = len(s) < 128 or num(s) or len(cash) < 32
        if bad or not px.get(m):         # 12-27：建玉があるのに値段の無い市場は「読めない」に数える（前は黙って外し、塵と同じ扱いになっていた）
            lack += bool(bad or num(s, 1) or num(s, 2))
            continue
        p = px[m] / 1e36
        if num(s, 2):
            de.append((num(s, 2) * p, m, num(s, 2)))
        if num(s, 1):
            co.append((num(s, 1) * num(s, 3) / 1e18 * p, m, num(cash) * p))
    return sorted(de, reverse=True), sorted(co, reverse=True), lack


def pairs_of(state, comp, de, co, px):
    """(借金の市場, 担保の市場, 返す上限, そのドル)。返す額は closeFactor・担保（報奨込み）・担保の市場の現金の 3 つで頭を切る。"""
    c, out = state["comps"][comp], []
    inc = max(c["inc"], E18) / 1e18
    for du, dm, amt in de[:2]:
        for cu, cm, cash in co[:3]:
            top = min(du * min(c["cf"], E18) / 1e18, cu * 0.98 / inc, cash * 0.98 / inc)
            if top >= MIN_REPAY_USD:
                out.append((top, dm, cm, min(amt * min(c["cf"], E18) // E18, int(top * 1e36 / px[dm])) * 999 // 1000))
    return sorted(out, reverse=True)


def best_of(state, comp, user, pairs, px, gas_price, now, deadline):
    """いちばん残る案。→ (行, 引数, 理由)"""
    best, args_best, why, tries = None, None, "sim_revert_route", 0
    for usd, dm, cm, cap in pairs[:3]:
        d, c = state["comps"][comp]["m"][dm][0], state["comps"][comp]["m"][cm][0]
        back = USDC if d in V4_KEYS else d         # 担保を売って戻す通貨（＝借りた通貨）
        ends = [(back, [])] if back in CASH else [(x, r) for x in CASH for r in routes(state, d, x, now)[:1]][:2]
        for route in routes(state, c, back, now):
            for pct in SIZES:
                repay = cap * pct // 100
                if usd * pct / 100 < MIN_REPAY_USD or tries >= MAX_TRY or time.time() > deadline:
                    break
                pay_max = int(usd * pct / 100 * BUY_PAD * 10 ** CASH[back][0]) if back != d else repay
                for lender in lenders(state, back, pay_max, {h[0] for h in route}, now)[:1]:
                    lender = (*lender, pay_max)
                    for cash, last in ends:
                        tries += 1
                        args = (comp, dm, cm, user, repay, lender, route, last, cash)
                        got, w = simulate(state, args)
                        why = w or why
                        if got is None:
                            continue
                        p = got * price_of(cash, state, px)
                        if best is None or p > best["profit_usd"]:
                            best = {"user": user, "debt": dm, "coll": cm, "repay_usd": round(usd * pct / 100, 4), "lender": lender[:2],
                                    "hops": [h[0] for h in route], "cash": cash, "profit_raw": got, "profit_usd": p}
                            args_best = args
    if best:
        gas, guess = gas_of(state, args_best) if best["profit_raw"] else (GAS_FALLBACK, 1)
        cost = gas * gas_price / 1e18 * native_usd(state, px) + L1_USD
        best.update({"gas": gas, "gas_guess": guess, "gas_usd": round(cost, 6), "net_usd": round(best["profit_usd"] - cost, 6), "profit_usd": round(best["profit_usd"], 6)})
    return best, args_best, why


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(row, unit_usd):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    floor = int(row["gas_usd"] * 1.5 / unit_usd) + 1 if unit_usd else row["profit_raw"]
    return max(1, min(max(row["profit_raw"] // 2, floor), row["profit_raw"]))


# ---------- 借り手を足す・相手と見比べる ----------

def parse_logs(logs):
    """→ (借り手の集まり, 清算)。番地が topics に入る版（Venus の一部）と data に入る版の両方を読む。"""
    users, liqs = set(), []
    for lg in logs:
        w = [bytes.fromhex(t[2:]) for t in lg["topics"][1:]]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        w += [d[k:k + 32] for k in range(0, len(d) - 31, 32)]
        if lg["topics"][0] == T_BORROW and w:
            users.add(wa(w[0]))
        elif lg["topics"][0] == T_LIQ and len(w) >= 5:
            users.add(wa(w[1]))
            nums = w[2:] if len(lg["topics"]) < 4 else w[3:]
            liqs.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "by": wa(w[0]), "user": wa(w[1]),
                         "m_debt": lg["address"].lower(), "repay": num(nums[0])})
    return users, liqs


def get_logs(state, frm, to):
    ms, out = sorted(m for c in state["comps"].values() for m in c["m"]), []
    for i in range(0, len(ms), ADDR_PER_CALL):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + ADDR_PER_CALL], "topics": [[T_BORROW, T_LIQ]]}], 30) or []
    return out


def follow(state, res, head):
    """新しい側（清算の見比べ）と古い側（借り手を増やす）のログを、1 回に数区切りずつ読む。"""
    known = state["users"]
    state.setdefault("fwd", max(0, head - 3000))
    state.setdefault("back", state["fwd"])
    fresh, bad = [], False
    for side, n in (("fwd", FWD_CHUNKS), ("back", BACK_CHUNKS)):
        for _ in range(n):
            w = state.get("chunk", LOG_CHUNK)
            frm = state["fwd"] if side == "fwd" else max(BACK_FLOOR, state["back"] - w)
            to = min(head - 1, frm + w - 1) if side == "fwd" else state["back"] - 1
            if frm > to or bad:
                break
            try:
                us, liqs = parse_logs(get_logs(state, frm, to))
            except Exception as e:  # noqa: BLE001
                bad = True
                fail(res, rpc_kind(e), f"logs_{side}:" + str(e)[:110])
                state["chunk_ok"] = 0
                if rpc_kind(e) == "rpc_range" or "timed out" in str(e).lower():      # 時間切れも、幅が広すぎる印
                    state["chunk"] = max(MIN_CHUNK, w // 2)
                break
            found = sorted(us - set(known))
            known += found
            state["new"] = (found + state.get("new", []) if side == "fwd" else state.get("new", []) + found)[:MAX_BORROWERS]      # 12-27：全員を読む回を待たずに、次の回で読む
            fresh += liqs if side == "fwd" else []
            state[side] = to + 1 if side == "fwd" else frm
            state["chunk_ok"] = state.get("chunk_ok", 0) + 1
            if state["chunk_ok"] >= CHUNK_UP_OK and w < LOG_CHUNK:
                state["chunk"], state["chunk_ok"] = min(LOG_CHUNK, w * 2), 0
    if len(known) > MAX_BORROWERS:
        res["borrowers_cut"] = len(known) - MAX_BORROWERS
        del known[:-MAX_BORROWERS]
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for q in fresh:              # 先にガスの後プラスの試算ができていた → won、できていない → lost、動き始める前 → unknown
        ep = next((e for e in state["episodes"] if e["user"] == q["user"] and e["block"] < q["block"] <= e.get("gone", q["block"] if e["open"] else 0)), None)      # 12-27：治った後の別の清算を勝ちにしない
        q["race"] = "won_race" if ep else "lost_race" if state["first_block"] < q["block"] else "unknown"
        cum[q["race"]] += 1
        if q["race"] == "lost_race":
            fail(res, "race_lost")
        state["takes"] = (state.get("takes") or [])[-19:] + [q]
    res["third_party_liqs"] = len(fresh)
    res["scan"] = {"fwd": state["fwd"], "back": state["back"], "floor": BACK_FLOOR, "chunk": state.get("chunk", LOG_CHUNK)}


def accrued(state, ask):
    """健全度を、全市場の利息を今のブロックまで足した後の値で読む（同じ eth_call の中で accrueInterest() を先に呼ぶ）。
    契約の getAccountLiquidity は最後にだれかが触った時の借金で答えるので、そのままでは割れたことに気づくのが遅れる。"""
    pre = [(m, sel("accrueInterest()")) for c in state["comps"].values() for m in c["m"]]
    return multi([(c, enc("getAccountLiquidity(address)", u)) for c, u in ask], ACC_CHUNK, pre)


# ---------- 1 回 ----------

def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    eps = state.setdefault("episodes", [])
    users = state.setdefault("users", list(SEEDS))
    load_markets(state, t0)
    full = t0 - state.get("full_t", 0) > FULL_EVERY_SEC
    was, new = set(state.get("hot", [])), state.get("new", [])
    near = was | set(new[:NEW_N])
    watch = users if full else [u for u in users if u in near]
    ask = [(c, u) for c in state["comps"] for u in watch]
    short, hot, stale, well = [], set(), [], set()
    old = {u: b for (_, u), b in zip(ask, multi([(c, enc("getAccountLiquidity(address)", u)) for c, u in ask], ACC_CHUNK))}      # 利息を足す前の保存値
    for (c, u), b in zip(ask, accrued(state, ask)):
        if len(b) < 96 or num(b):
            if u in was:                         # 12-27：読めなかった人を健全とみなさない（毎回見る方に残す）
                hot.add(u)
            continue
        if num(b, 2):
            stale += [u] if len(old.get(u, b"")) >= 96 and not num(old[u], 2) else []
            short.append((num(b, 2), c, u))
            hot.add(u)
            continue
        well.add(u)
        if 0 < num(b, 1) / 1e18 < HOT_LIQ:      # 余りが小さい口座は、全員を読む回を待たずに毎回見る
            hot.add(u)
    state["new"] = [] if full else new[NEW_N:]
    state["hot"] = sorted(hot if full else was | hot)
    if full:
        state["full_t"] = t0
    # 割れでなくなった機会は閉じる。また割れたら新しい機会として数える（閉じた分は相手との見比べに残す）。12-27：健全と読めた人だけ（読めなかった・読んでいない、は続き）
    ends = [e for e in eps if e["open"] and e["user"] in well]
    end = int(rpc("eth_blockNumber", []), 16) if ends else head      # 読んだ後の高さ（読む間に入った清算を「治った後」にしない）
    for e in ends:
        e.update({"open": 0, "gone": end})
    skip = state["skip"] = {u: t for u, t in state.get("skip", {}).items() if t > t0}
    todo = [x for x in sorted(short, reverse=True) if x[2] not in skip][:MAX_USERS]
    now_short = {u for _, _, u in short}
    lost = state["unread"] = {u: n for u, n in state.get("unread", {}).items() if u in now_short}
    cands, pos = [], 0
    if todo:
        px, gas_price = prices(state), int(rpc("eth_gasPrice", []), 16)
        f = multi([(ETH_FEED, sel("latestRoundData()"))])[0]
        state["eth_usd"] = num(f, 1) / 1e8 if len(f) >= 160 and num(f, 1) < 2 ** 255 and t0 - num(f, 3) <= FEED_MAX_SEC else 0      # 12-27：負・古い（2 時間より前）値は使わない
        res["gas_price_gwei"], res["native_usd"] = round(gas_price / 1e9, 6), round(native_usd(state, px), 6)
        if gas_price <= 0 or not state["eth_usd"]:      # ガス代をドルで数えられないので、この回は何も決めない。人は休ませず、次の回に見直す
            fail(res, "price_unreliable", "ETH の値段かガス単価が読めない")
            todo = []
    else:
        fail(res, "no_opportunity")
    for _, comp, user in todo:
        if time.time() - t0 > STEP_BUDGET_SEC:
            res["budget_cut"] = 1
            break
        de, co, lack = positions(state, comp, user, px)
        pairs, n = pairs_of(state, comp, de, co, px), lost.pop(user, 0)
        if not pairs:
            fail(res, "dust_skipped" if de and co and not lack else "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            if lack:                             # 12-27：値段か建玉が読めないだけの人は塵と分け、続くたびに 1・2・4… 分だけ休ませる
                lost[user], skip[user] = n + 1, t0 + min(SKIP_DUST_SEC, UNREAD_SEC * 2 ** n)
            continue
        res["opportunities"] += 1
        WHY.clear()
        row, args, why = best_of(state, comp, user, pairs, px, gas_price, t0, t0 + STEP_BUDGET_SEC)
        if row is None or row["net_usd"] < MIN_NET_USD:
            kind = why if row is None else "sim_negative"
            fail(res, kind)
            cands.append({"user": user, "result": kind, "repay_usd": round(pairs[0][0], 3), "debt": pairs[0][1], "coll": pairs[0][2], "reverts": list(WHY)[:4], **(row or {})})
            if not kind.startswith("rpc_"):
                skip[user] = t0 + SKIP_FAIL_SEC
            continue
        pos += 1
        cands.append(row)
        ep = next((e for e in eps if e["user"] == user and e["open"]), None)
        me = LIVE and executor()               # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない（12-27：出した時刻も残さない。番地が来た回にすぐ出す）
        if me and (ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or t0 - ep["sent_ts"] >= RESEND_SEC):
            data = run_data(state, *args, min_profit_for(row, price_of(row["cash"], state, px)), me)
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"清算 {user[:10]} 純益 {row['net_usd']:.2f} ドル", "data": "0x" + data.hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_ts": t0})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"user": user, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_ts": t0 if me else 0, "open": 1})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not res.get("intents"):
        follow(state, res, head)
    del eps[:-60]
    res.update({"head": head, "borrowers": len(users), "hot": len(state.get("hot", [])), "shortfall_accounts": len(short), "stale_short": len(stale), "sim_positive_now": pos,
                "markets": sum(len(c["m"]) for c in state["comps"].values()), "markets_skipped": state["markets_skipped"], "native_markets": state["native_markets"],
                "candidates": cands[:5], "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except ValueError as e:
        fail(res, "market_config_bad", e)
        res["errors"] += 1
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/test_fb_liq_capyfi_eth.py が、今コンパイルした結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea2646970667358221220397233541ee774a73ac8b2e453c1083b02ba0fb3e65e45751e2af7b30b9b53b864736f6c63430008180033"
