"""fb_liq_impermax_tokdebt_base：Base の Tarot・Impermax（LP を担保にする貸し借り）で、借金が現金でない側（TAROT・AERO など）の清算を、
同じ通貨の別の貸し出し口から借りて取る単位。paper。

作り手：builder（Claude Fable 5.2、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ（契約は live/Contract.sol）。
まねた相手（Base）：契約 0x7ea9cc581bd721335c7c51a47bec4f561aa57832（送り主 0x491f37516757a064c1d9f0c7756477dd01e6fc65、関数 0x5bb9b78b）。
  証拠の取引 0x38c271c8b6cabcead7ec5c287848f2b4c2a5161b67e98e41c203026f0e2f6aa0（ブロック 74840817）：WETH/TAROT の池の借り手 0x4a4037e5… の借金
  40,237.895 TAROT を、別の池の TAROT の貸し出し口 0xe46b5c98a03b31faaa16562f0a5c3191610e2e6d から借りて（呼び返し tarotBorrow、手数料 0.01%）全額返し、
  担保の LP をほどいて 0.15105 WETH ＋ 20,490 TAROT → WETH で足りない TAROT を買って返し、余りを WETH に替えて 0.002517 WETH（約 3.92 ドル、ガスの後 約 3.38 ドル）。
期待値：1 回 約 3〜4 ドル（借金 約 460 ドルの例。同じ清算を 1 つ前のブロックの状態＋時刻 2 秒で自分の契約に流すと 0.002564 WETH＝約 4.0 ドル、ガス 約 107 万）× 月に数回。
  ただし相手は割れた最初のブロックで取る。見てから送る形では勝率は低い（未測定）。借りる先があるのは TAROT（借金の残り 約 5,250 ドル）と AERO だけ。
うまくいっている印：nearest の 1 番目が 1 を割った回に opportunities が増え、sim_positive_step が出る。rehearsal の net_usd がプラス。
だめな印：last_takes に lost_race だけが並ぶ。opportunities が出たのに fail_kind が sim_revert_protocol ばかり。no_route（借りる先が無い・現金が足りない）が続く。
待っている出来事：借金が現金でない側の口座が割れること。最後に起きた清算は 74840817（12-25 09:28:59 JST、上の取引）。次は利息と値段しだい（nearest の next_cross_sec）。
一度きり：いいえ
しくみ：今の単位 fb_liq_impermax_base は「Morpho で現金を借りる → 同じ組で借金の通貨を買う（1%）→ 清算 → ほどく → 余りを売る（1%）」で、同じ清算の下見は +0.30 ドルだった。
  相手は借金の通貨そのものを、別の池の貸し出し口から 0.01% で借りる。買うのは「LP をほどいても足りない分」だけなので、手数料 1% が掛かる額が半分以下になる。
やること：借金が現金でない側の口座を読む → 割れていたら、借りる先（SOURCES のうち清算する池自身でないもの・現金が多いもの）を選ぶ → 本番と同じ calldata を
  eth_call（契約が無い間は state override）→ ガスの後プラスなら依頼。現金（WETH・USDC）の側の借金は今の単位の仕事なので、ここでは見ない・依頼を出さない。
  借りる先が無い通貨（MET・TKN・OX・ICL。12-25 に工場 2 つの全部の池を読んだ）は no_source に名前を出して、試算しない。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_impermax_tokdebt_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"
EARNER = "0x7ea9cc581bd721335c7c51a47bec4f561aa57832"
EVIDENCE_TX = "0x38c271c8b6cabcead7ec5c287848f2b4c2a5161b67e98e41c203026f0e2f6aa0"

FACTORY = "0x420dd381b31aef6683db6b902084cb0ffece40da"        # Aerodrome の工場（組の手数料を読む）
FEED = "0x71041dddad3595f9ced3dccfbe3d1f4b0a16bb70"          # Chainlink ETH/USD（8 桁）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
WETH = "0x4200000000000000000000000000000000000006"
CASH = {"0x4200000000000000000000000000000000000006": 18, "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": 6}
CASH_LIKE = ("0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca",)    # USDbC。両側が現金の池は今の単位の仕事
# 池：fb_liq_impermax_base の MARKETS と同じ並び（12-24 に工場の allLendingPools から読んだもの。写し）
# [担保, 貸し出し口 0, 貸し出し口 1, 持ち分（VaultToken）, 組（pair）, 通貨 0, 通貨 1, 桁 0, 桁 1, 安定型か, 現金の側, safetyMargin の平方根, liquidationPenalty, liquidationIncentive, 名前]
MARKETS = (
    ("0x801ee9d74d9d3caf5a7b023d1e73c71a291f7392", "0xb72b27daf51d83b238c43f7d7ce6b461a774249b", "0x51f51ccf2f17afec75f79d2a4fb0ac289dcc385b", "0x042c37762d1d126bc61eac2f5ceb7a96318f5db9", "0x6cdcb1c4a4d1c3c6d054b27ac5b77e89eafb971d", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0x940181a94a35a4569e4529a3cdfb74e38fd98631", 6, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "USDC/AERO"),
    ("0xbdd0ad2dc994d362fdea3ed54044caa1817f7f46", "0x271dbacca7b447db75d4751ecb7fc3dab4910916", "0xc7703c21f25251588bb7a6f5d8890b09c0bc469a", "0xb556ee2761f5d2887b8f35a7dda367abd20503bf", "0x2d25e0514f23c6367687de89bd5167dc754d4934", "0x4200000000000000000000000000000000000006", "0xf544251d25f3d243a36b07e7e7962a678f952691", 18, 18, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/TAROT"),
    ("0x384f3e6fdc6262ae0dadbb989cc059295885eef3", "0xe43872854ce04be138a81a383901c8d6f55c5b20", "0x91eda2dd96e6cd4af59f5a743ba75c1554f1e9ea", "0xfa7de3049ad98e7e2735897febd1a58ddd2747e1", "0xf91e0dfe1265b914182de54e08c9ca2068beddde", "0x4200000000000000000000000000000000000006", "0x93dc5cb35627a759848c7a7f0079ea7b49e435a5", 18, 18, False, 0, 1581100000000000000, 1120000000000000000, 1040000000000000000, "WETH/MET"),
    ("0xd2f5cccec564f56bfcc8a61faee9c80afae281db", "0x6b3e5a7e2774c5158d619aa28845d64d90a3926c", "0x5118d6677618973a6f2744db243fd1c7184d1868", "0xfb5d7540faf21a3a0db0da41fd2fe923f93c74ea", "0x1a9f461a371559f82976fa18c46a6a0d29f131d0", "0x4200000000000000000000000000000000000006", "0x78b3c724a2f663d11373c4a1978689271895256f", 18, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "WETH/TKN"),
    ("0x89e3dfc385f74fe941fd4ef7ac994f1bdc9e6c37", "0x686f4f27163750b07085e2e6a87e294e9e6b7218", "0x8fb8e02fce8eb1ade5213564140090df7b5ab1b5", "0x750765780c049c0ade75832cf008916c0ffcab48", "0xcdac0d6c6c59727a65f871236188350531885c43", "0x4200000000000000000000000000000000000006", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", 18, 6, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/USDC"),
    ("0x6735b34963c9a27c764e423f5e101f6725d93bec", "0x74705c3c2e01891044f8654445dccf6e28b51758", "0x8e4d1af9b964cbcf455b38f8dbbf6afd5e47f9ca", "0xc79ccab2f9693725e69f67bf357219e8a794f955", "0xe140c5930889c4064a3d11b17bb04fe7224a5cdc", "0x4200000000000000000000000000000000000006", "0xba0dda8762c24da9487f5fa026a9b64b695a07ea", 18, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "WETH/OX"),
    ("0xe526113ca0f383caa73ad4aebc29e0c0c4bd2c32", "0x0baeddf6e6ab3a4cfc557435bb1dd2cd52fd376f", "0x3c3bd349bbb59d588fac1ce00ca64878ee54ea5e", "0xc63f7699b14bb87cd3e3f7a6fe9a5fdb491d974e", "0xf8128cb2d1e3eb8598bf8c5b4935893f92d9ea28", "0x12c26138b666360ab2b7a1b149df9cf6642cdfbf", "0x4200000000000000000000000000000000000006", 18, 18, False, 1, 1581100000000000000, 1120000000000000000, 1040000000000000000, "ICL/WETH"),
    ("0xd47803f553a3b316f45ada7cf68b4060b933148f", "0x90c957dea917fedaf5a4f317fe61072785c40653", "0x94db4c0bc37e90aedbf6605a3ac8c95a159a7691", "0x8880b9933c349ac7167a1a4111a9d687b796b172", "0xb4885bc63399bf5518b994c1d0c153334ee579d0", "0x4200000000000000000000000000000000000006", "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca", 18, 6, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/USDbC"),
    ("0x70fa27a37681f8b359635d30c45d876f5d326ce4", "0x4dda3ae5576b7d5b42626d671d1ae738716bc459", "0xdde57a17342bb77c730d09733f20ad4358636d08", "0x34fd2afefd64319ebaefcc0d64b8110679488608", "0x6cdcb1c4a4d1c3c6d054b27ac5b77e89eafb971d", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0x940181a94a35a4569e4529a3cdfb74e38fd98631", 6, 18, False, 0, 1581100000000000000, 1120000000000000000, 1040000000000000000, "USDC/AERO"),
    ("0x73c6cce04390534298cc9df192faf362018a6b73", "0xb4ba739ae200d2cbc65930f4589383e9513497c0", "0x4d12d8a31cabb91d5354c657531ab967b5bea835", "0x6c0ee0072ef29d32e9c38c3f8d7c8b7e888230b5", "0x7f670f78b17dec44d5ef68a48740b6f8849cc2e6", "0x4200000000000000000000000000000000000006", "0x940181a94a35a4569e4529a3cdfb74e38fd98631", 18, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "WETH/AERO"),
)
# 借りる先：通貨 → 同じ通貨の貸し出し口（Tarot の工場 0xeb5809eb0f79aab6e53e6374258b29a244dfc12d のもの。eth_getCode に tarotBorrow の selector 0x6d29e7fc がある）。
# 12-25 に工場 2 つ（0xeb5809eb… 11 池・0x66ca66e0… 60 池）の全部の貸し出し口の underlying・totalBalance を読んだ。清算する池自身の口は使わない（pick_source）。
# MET・TKN・OX・ICL は、自分の池のほかに現金のある口が無い（TKN は 70 枚だけ）ので載せない。
SOURCES = {
    "0xf544251d25f3d243a36b07e7e7962a678f952691": ("0xe46b5c98a03b31faaa16562f0a5c3191610e2e6d",),                      # TAROT（現金 273,494 枚）
    "0x940181a94a35a4569e4529a3cdfb74e38fd98631": ("0x1d63c27367dd5a8c86b59934645df46d5486240f", "0x51f51ccf2f17afec75f79d2a4fb0ac289dcc385b",
                                                   "0x4d12d8a31cabb91d5354c657531ab967b5bea835", "0x08383d1f85e1c5f6f1b08f005fb48c93a41ca2c7"),   # AERO（12,049・11,805・2,235・940 枚）
}
# 12-24 に担保の Transfer・借りた印から拾った、最初の口座。後はログで足す
SEEDS = {
    "0x384f3e6fdc6262ae0dadbb989cc059295885eef3": ("0xa3dcdaebc6ec28857fccc6c7d16d5740cd6ffe7d", "0xf3fc9208014ab619fb4b4a9fd00efe5994a6c153",),
    "0xd2f5cccec564f56bfcc8a61faee9c80afae281db": ("0x2278a9463774fc0b538b7d52087a00405ca9e1ac", "0x246d9f7dae566063990d9bf138a8b38c59089310", "0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0xbdd0ad2dc994d362fdea3ed54044caa1817f7f46": ("0x4a4037e53306f284cf214b733e9a54d6a5939818", "0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0x801ee9d74d9d3caf5a7b023d1e73c71a291f7392": ("0xc3f4ecf963e053eb7509642569c81deed2a3be1a", "0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
}

DRY_ADDR = "0x00000000000000000000000000000000000fb1e7"      # 仮の置き場所（契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e7"
E18, MAX = 10 ** 18, 2 ** 256 - 1
MIN_NET_USD = 0.05
MIN_DEBT_USD = 1.0                                           # これより小さい借金は見ない
MAX_FEE = 10 ** 16                                           # 借りる先の手数料が 1% を超えたら使わない（今は 0.01%）
BUY_PAD_BPS = 15                                             # 足りない通貨を買う現金の余裕（0.1483 WETH では足りず 0.1485 で足りた例から）
GAS_FALLBACK, SIM_GAS, L1_USD = 1_100_000, 8_000_000, 0.002  # 相手の受領書は 85 万ガス、自分の契約の見積もりは 107 万
HOT, WATCH_HF, WATCH_SEC = 1.10, 1.0015, 18                  # HOT 未満は毎回読む。WATCH_HF 未満が居れば 1 回の中で新しいブロックを見続ける
FULL_EVERY_SEC, REHEARSE_EVERY_SEC, REHEARSE_AHEAD = 300, 900, 3 * 86400
RESEND_SEC, MAX_TRY = 30, 4
MAX_SOURCES = 2                                              # 1 人につき試す、借りる先の口の数（12-27。2 つ目は 1 つ目の試算が全部取り消しのときだけ）
GONE_SLACK = 10                                              # 「消えた」と書くブロックは、読む前に聞いた番号なので少し小さいことがある（12-27）
LOG_CHUNK, MIN_CHUNK, LOG_ADDRS, LOG_LOOPS = 2000, 100, 10, 4
CHUNK = 120
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


JOB = "(address,address,address,address,address,address,address,address,address,uint256,uint256,uint256)"
S_LIQUIDATE = sel(f"liquidate({JOB},uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
T_LIQ = "0x" + kec(b"Liquidate(address,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
E_NOPROFIT = sel("NoProfit(uint256,uint256)")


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
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m:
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

def tag(b):
    return b if isinstance(b, str) else hex(b)


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def multi(calls, block="latest"):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。"""
    out = []
    for k in range(0, len(calls), CHUNK):
        data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls[k:k + CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


M_FNS = [(0, "exchangeRate()"), (0, "getPrices()"), (0, "totalSupply()"), (1, "borrowRate()"), (1, "accrualTimestamp()"), (2, "borrowRate()"),
         (2, "accrualTimestamp()"), (3, "exchangeRate()"), (4, "getReserves()"), (4, "totalSupply()")]


def markets(idx, block="latest"):
    """池の今の値 → {番号: {...}}、(ブロックの時刻, ETH のドル)。値段が読めない池は抜ける。"""
    q = [(MULTICALL3, sel("getCurrentBlockTimestamp()")), (FEED, sel("latestAnswer()"))]
    for i in idx:
        q += [(MARKETS[i][c], sel(f)) for c, f in M_FNS]
        q.append((FACTORY, sel("getFee(address,bool)") + encode(["address", "bool"], [MARKETS[i][4], MARKETS[i][9]])))
    r = multi(q, block)
    ts, eth = num(r[0]), num(r[1]) / 1e8 if len(r[1]) >= 32 else 0
    if not ts or not 50 < eth < 100000:
        raise RuntimeError("時刻か ETH の値段が読めない")
    out, n = {}, len(M_FNS) + 1
    for j, i in enumerate(idx):
        x = r[2 + n * j:2 + n * (j + 1)]
        if any(len(b) < 32 for b in x[:7]) or len(x[1]) < 64 or len(x[8]) < 64 or len(x[9]) < 32 or not num(x[1]) or not num(x[1], 1):
            continue
        out[i] = {"xr": num(x[0]), "p": (num(x[1]), num(x[1], 1)), "cs": num(x[2]), "rate": (num(x[3]), num(x[5])), "acc": (num(x[4]), num(x[6])),
                  "vxr": num(x[7]) if len(x[7]) >= 32 else E18, "r": (num(x[8]), num(x[8], 1)), "ts": num(x[9]),
                  "fee": num(x[10]) if len(x[10]) >= 32 and num(x[10]) < 1000 else 30}
    return out, ts, eth


def accounts(rows, block="latest"):
    """[(池, 口座)] → [(担保の枚数, 借金 0, 借金 1)]（帳簿の値。利息は後で足す）。読めなければ None。"""
    q = []
    for i, a in rows:
        m, e = MARKETS[i], pad(a)
        q += [(m[0], sel("balanceOf(address)") + e), (m[1], sel("borrowBalance(address)") + e), (m[2], sel("borrowBalance(address)") + e)]
    r = multi(q, block)
    return [tuple(num(b) for b in r[3 * k:3 * k + 3]) if all(len(b) >= 32 for b in r[3 * k:3 * k + 3]) else None for k in range(len(rows))]


# ---------- 健全度（契約の _calculateLiquidity と同じ。利息を時刻 t まで足す） ----------

def debts(k, acc, t):
    return tuple(acc[1 + s] * (E18 + k["rate"][s] * max(0, t - k["acc"][s])) // E18 for s in (0, 1))


def health(i, k, acc, t):
    """担保 ÷ 必要額。1 を割ると清算できる。借金が無ければ None。"""
    d = debts(k, acc, t)
    v = [d[s] * k["p"][s] // E18 for s in (0, 1)]
    if not max(v):
        return None
    sm, pen = MARKETS[i][11], MARKETS[i][12]
    need = (max(v) * sm // E18 + min(v) * E18 // sm) * pen // E18
    return acc[0] * k["xr"] / E18 / need if need else None


def cross_at(i, k, acc, t, horizon=60 * 86400):
    """値段と利率が今のままなら、利息だけでいつ割れるか（時刻）。horizon の中で割れなければ None。"""
    if (health(i, k, acc, t) or 9) < 1:
        return t
    if (health(i, k, acc, t + horizon) or 9) >= 1:
        return None
    lo, hi = t, t + horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if health(i, k, acc, mid) < 1 else (mid, hi)
    return hi


def usd_of(i, raw, eth):
    """現金の側の通貨の額 → ドル。"""
    c = MARKETS[i][5 + MARKETS[i][10]]
    return raw / 10 ** CASH[c] * (eth if c == WETH else 1)


def debt_usd(i, k, acc, t, eth):
    d, s = debts(k, acc, t), MARKETS[i][10]
    return usd_of(i, sum(d[j] * k["p"][j] for j in (0, 1)) // k["p"][s], eth)


# ---------- 借りる先 ----------

def tok_side(i):
    """借金が現金でない側（0 か 1）。両側が現金の池は None。"""
    m = MARKETS[i]
    t = m[6 - m[10]]
    return None if t in CASH or t in CASH_LIKE else 1 - m[10]


def sources(tokens, block="latest"):
    """{通貨: [(現金, 手数料の率（1e18）, 貸し出し口)]}（現金の多い順、同じなら手数料の低い順）。手数料が高すぎる口は現金 0 とし、読めない口だけが抜ける（12-27：lack が見分ける）。"""
    bs = [(t, b) for t in sorted(set(tokens)) for b in SOURCES.get(t, ())]
    r = multi([(b, sel(f)) for _, b in bs for f in ("totalBalance()", "BORROW_FEE()")], block) if bs else []
    out = {}
    for n, (t, b) in enumerate(bs):
        if len(r[2 * n]) >= 32 and len(r[2 * n + 1]) >= 32:
            fee = num(r[2 * n + 1])
            out.setdefault(t, []).append((num(r[2 * n]) if fee <= MAX_FEE else 0, fee, b))
    return {t: sorted(v, key=lambda x: (-x[0], x[1])) for t, v in out.items()}


def usable(i, srcs):
    """清算する池自身でない口のうち、現金があるもの → [(現金, 手数料の率, 番地)]（sources の順）。"""
    m = MARKETS[i]
    return [x for x in srcs.get(m[6 - m[10]], ()) if x[2] not in (m[1], m[2]) and x[0] > 0]


def pick_source(i, srcs):
    """使える口のうち、現金がいちばん多いもの。無ければ None。"""
    return next(iter(usable(i, srcs)), None)


def lack(i, srcs):
    """使える口が無い理由：読めなかった口が残っていれば rpc_denied、全部読めて現金が無ければ no_route（12-27：前はどちらも no_route で、資金不足か読めないだけか分からなかった）。"""
    m = MARKETS[i]
    t = m[6 - m[10]]
    return "rpc_denied" if set(SOURCES.get(t, ())) - {m[1], m[2]} - {b for _, _, b in srcs.get(t, ())} else "no_route"


def no_source():
    """借りる先を知らない通貨の池の名前（試算しない）。"""
    return sorted({m[14] for i, m in enumerate(MARKETS) if tok_side(i) is not None and not SOURCES.get(m[6 - m[10]])})


# ---------- 案 ----------

def swap_out(x, rin, rout, fee):
    x = x * (10000 - fee) // 10000
    return x * rout // (rin + x) if x > 0 else 0


def swap_in(y, rin, rout, fee):
    return None if y >= rout else (y * rin // (rout - y) + 1) * 10000 // (10000 - fee) + 1


def model(i, k, repay, fee_rate):
    """返済 repay の儲けの見込み（現金の側の通貨）→ (儲け, 足りない通貨を買う現金)。x*y=k の目安（本当の額は試算で決まる）。
    LP をほどいた通貨で足りれば買わない。足りない分だけを同じ組で買う。現金が足りなければ (None, 0)。"""
    m, s = MARKETS[i], MARKETS[i][10]
    side = 1 - s
    lp = repay * k["p"][side] // E18 * m[13] // E18 * k["vxr"] // E18
    if lp >= k["ts"] or repay <= 0:
        return None, 0
    c, x = k["r"][s] * lp // k["ts"], k["r"][side] * lp // k["ts"]
    rc, rx = k["r"][s] - c, k["r"][side] - x
    owe = repay + repay * fee_rate // E18 + 1
    if x >= owe:
        return c + swap_out(x - owe, rx, rc, k["fee"]), 0
    need = (owe - x) * (10000 + BUY_PAD_BPS) // 10000 + 1
    pay = swap_in(need, rc, rx, k["fee"])
    if pay is None or pay >= c:
        return None, 0
    return c - pay, pay


def choices(i, k, acc, t, limit, fee_rate):
    """儲けの見込みが大きい順の [(儲け, 返済額, 買う現金)]。limit＝借りる先の現金。大口を全部返すと値崩れで赤字になるので、返済額を刻んで選ぶ。"""
    side = tok_side(i)
    d, out = debts(k, acc, t), []
    col = acc[0] * k["xr"] // E18
    cap = min(d[side], limit, col * E18 // MARKETS[i][12] * E18 // k["p"][side])        # 担保は「返した額 × liquidationPenalty」減る
    best = None
    for n in range(1, 41):
        rep = cap * n // 40
        g, pay = model(i, k, rep, fee_rate)
        if g is not None and (best is None or g > best[0]):
            best = (g, rep, pay)
    if best:
        out.append(best)
        for f in (90, 50):                  # 担保の全部は、端数と値段のずれで受け取れないことがある
            g, pay = model(i, k, best[1] * f // 100, fee_rate)
            if g is not None:
                out.append((g, best[1] * f // 100, pay))
    return sorted(out, key=lambda x: -x[0])


def liq_data(i, user, repay, fee, cash_in, source, min_profit):
    """live/Contract.sol の liquidate(Job, minProfit) の calldata。本番で送るのと同じ形。"""
    m, s = MARKETS[i], MARKETS[i][10]
    side = 1 - s
    job = (source, m[1 + side], m[2 - side], m[0], m[3], m[4], m[5 + side], m[5 + s], user, repay, fee, cash_in)
    return S_LIQUIDATE + encode([JOB, "uint256"], [job, min_profit])


def why_of(e):
    """試算の取り消し → (理由コード, 儲け。NoProfit なら額)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:])
    return ("sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)), None


def over(at=None):
    """未デプロイの契約を仮の番地に置く（owner は slot 0）。at＝進めた時刻。"""
    return [{DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: "0x" + DRY_OWNER[2:].rjust(64, "0")}}}] + ([{"time": hex(at)}] if at else [])


def simulate(i, user, repay, cash_in, src, eth, gas_price, block="latest", at=None):
    """案 1 つを本番と同じ形で動かす → (行, 理由)。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。at＝進めた時刻（下見）。"""
    fee = repay * src[1] // E18 + 1
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(i, user, repay, fee, cash_in, src[2], 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, tag(block)] + over(at), 30)
        return None, "sim_revert_protocol"
    except RpcError as e:
        kind, got = why_of(e)
        if kind != "profit":
            return None, kind if not e.data else kind + ":" + e.data[-136:][:80] if kind == "sim_revert_protocol" and at else kind
    row = {"pool": MARKETS[i][14], "user": user, "side": 1 - MARKETS[i][10], "repay": repay, "fee": fee, "pay": cash_in, "source": src[2],
           "profit_raw": got, "profit_usd": round(usd_of(i, got, eth), 4)}
    gas = GAS_FALLBACK
    if got and not at:
        try:
            t2 = {**tx, "data": "0x" + liq_data(i, user, repay, fee, cash_in, src[2], 1).hex()}
            t2.pop("gas")
            gas = int(rpc("eth_estimateGas", [t2, tag(block)] + over(), 30), 16)
        except Exception:  # noqa: BLE001
            row["gas_guess"] = 1
    cost = gas * gas_price / E18 * eth + L1_USD
    row.update({"gas": gas, "gas_usd": round(cost, 5), "net_usd": round(row["profit_usd"] - cost, 4)})
    return row, None


def best_of(i, k, user, acc, t, eth, gas_price, src, block="latest", at=None):
    best, why = None, "sim_negative"
    for g, repay, pay in choices(i, k, acc, at or t, src[0], src[1])[:MAX_TRY]:
        if g <= 0:
            continue
        for cash_in in (pay, 0) if pay else (0,):          # 買う現金の見込みが足りずに取り消されたら、手元の現金を全部使う形でもう 1 回
            row, w = simulate(i, user, repay, cash_in, src, eth, gas_price, block, at)
            why = w or why
            if row:
                best = row if best is None or row["net_usd"] > best["net_usd"] else best
                break
    return best, why


def try_sources(i, k, user, acc, t, eth, gas_price, srcs, at=None):
    """現金の多い口から順に best_of を試す → (行, 理由)（12-27：いちばん多い口だけが断る状態だと、ほかの口に十分あっても諦めていた）。"""
    row, why = None, "no_route"
    for src in usable(i, srcs)[:MAX_SOURCES]:
        row, why = best_of(i, k, user, acc, t, eth, gas_price, src, at=at)
        if row or not why.startswith("sim_revert"):
            break
    return row, why


def min_profit_for(i, row, eth):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    c = MARKETS[i][5 + MARKETS[i][10]]
    gas_raw = int(row["gas_usd"] * 1.5 / (eth if c == WETH else 1) * 10 ** CASH[c]) + 1
    return max(1, min(max(row["profit_raw"] // 2, gas_raw), row["profit_raw"]))


# ---------- 借り手を足す・相手と見比べる ----------

def follow(state, res, head):
    """借りた印で口座を足し、他人の清算で「先に見えていたか」を残す。1 回に LOG_LOOPS 区切りまで。"""
    tip = head - 1
    state.setdefault("fwd", max(0, head - 20_000))
    if tip - state["fwd"] > 400_000:                     # 長く止まっていた時は、読み飛ばした数を残して先へ
        res["log_skipped"] = state["log_skipped"] = state.get("log_skipped", 0) + tip - 400_000 - state["fwd"]
        state["fwd"] = tip - 400_000
    owner = {m[1 + s]: (i, s) for i, m in enumerate(MARKETS) for s in (0, 1)}
    addrs = list(owner)
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for _ in range(LOG_LOOPS):
        frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
        if frm > to:
            break
        logs = []
        try:
            for j in range(0, len(addrs), LOG_ADDRS):
                logs += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addrs[j:j + LOG_ADDRS], "topics": [[T_LIQ, T_BORROW]]}], 20) or []
        except Exception as e:  # noqa: BLE001
            kind = rpc_kind(e)
            fail(res, kind, "logs:" + str(e)[:120])
            if kind == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
                state["log_ok"] = 0
            break
        state["fwd"], state["log_ok"] = to + 1, state.get("log_ok", 0) + 1
        if state["log_ok"] >= 5 and state.get("chunk", LOG_CHUNK) < LOG_CHUNK:      # 5 回続けて読めたら幅を戻す
            state["chunk"], state["log_ok"] = min(LOG_CHUNK, state["chunk"] * 2), 0
        for lg in logs:
            i, s = owner.get(lg["address"].lower(), (None, 0))
            user = "0x" + lg["topics"][2][-40:].lower()
            if i is None:
                continue
            add(state, i, user)
            if tok_side(i) == s and [i, user] not in state.setdefault("hot", []):      # 12-27：借りたばかりの人・一部だけ清算された人は、次の全員の読み直し（5 分後）を待たずに次の回から見る
                state["hot"].append([i, user])
            if lg["topics"][0] != T_LIQ or tok_side(i) != s:      # 現金の側の清算は今の単位（fb_liq_impermax_base）が数える
                continue
            blk, d = int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
            seen = [e for e in state.get("episodes", []) if e["i"] == i and e["user"] == user and e["block"] < blk <= e.get("gone_block", blk) + GONE_SLACK]      # 12-27：終わった機会は、その後の別の清算の勝ちに数えない
            race = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
            row = {"block": blk, "tx": lg["transactionHash"], "pool": MARKETS[i][14], "user": user, "by": "0x" + lg["topics"][3][-40:],
                   "repay": round(num(d, 1) / 10 ** MARKETS[i][7 + s], 6), "race": race}
            cum[race] += 1
            if race == "lost_race":
                fail(res, "race_lost")
            state["takes"] = (state.get("takes") or [])[-19:] + [row]
    res["log_behind"] = max(0, tip - state["fwd"] + 1)


def add(state, i, user):
    known = state.setdefault("users", {}).setdefault(str(i), [])
    if user not in known and user != "0x" + "0" * 40:
        known.append(user)


# ---------- 1 回 ----------

def look(state, res, rows, head, full):
    """口座を読み、借金が現金でない側が割れていれば試算して依頼を出す。戻り値＝いちばん低い健全度。"""
    ks, ts, eth = markets(sorted({i for i, _ in rows}))
    lost = {r for r in rows if r[0] not in ks}           # 12-27：今回読めなかった口座。返した・直ったとは限らないので、機会を終わりにせず、重点の一覧にも残す
    rows = [r for r in rows if r[0] in ks]
    accs = accounts(rows)
    lost |= {r for r, acc in zip(rows, accs) if acc is None}
    table = []
    for (i, a), acc in zip(rows, accs):
        side = tok_side(i)
        if side is None or acc is None or not acc[1 + side] or not acc[0]:
            continue
        d = debts(ks[i], acc, ts)
        usd = usd_of(i, d[side] * ks[i]["p"][side] // ks[i]["p"][1 - side], eth)       # 現金でない側の借金だけ
        if usd >= MIN_DEBT_USD:
            table.append((health(i, ks[i], acc, ts), i, a, acc, usd))
    table.sort(key=lambda x: x[0])
    if full:
        state["hot"] = [[i, a] for h, i, a, _, _ in table if h < HOT] + [x for x in state.get("hot", []) if tuple(x) in lost]
        state["borrowers"], state["debt_usd"] = len(table), round(sum(x[4] for x in table))
        got = {}
        for (i, a), acc in zip(rows, accs):
            got[i] = got.get(i, 0) + (acc[0] if acc else 0)
        state["seen_share"] = {MARKETS[i][14] + ":" + MARKETS[i][0][:6]: round(got.get(i, 0) / k["cs"], 3) for i, k in ks.items() if k["cs"]}
        near = []
        for h, i, a, acc, usd in table[:8]:
            c = cross_at(i, ks[i], acc, ts)
            near.append({"pool": MARKETS[i][14], "user": a, "hf": round(h, 5), "debt_usd": round(usd, 2), "next_cross_sec": c - ts if c else None,
                         "rate_year": [round(r * 31536000 / E18, 3) for r in ks[i]["rate"]]})
        state["nearest"] = near
    gas_price, srcs = None, None
    want = [MARKETS[i][6 - MARKETS[i][10]] for i in ks]
    if full and time.time() - state.get("reh_t", 0) > REHEARSE_EVERY_SEC:
        state["reh_t"], reh = time.time(), []
        for h, i, a, acc, usd in table[:4]:
            c = cross_at(i, ks[i], acc, ts, REHEARSE_AHEAD)
            if not c or h < 1:
                continue
            srcs = sources(want) if srcs is None else srcs
            if not pick_source(i, srcs):
                reh.append({"pool": MARKETS[i][14], "user": a, "due_at": c, "net_usd": None, "repay": None, "why": lack(i, srcs)})
                continue
            gas_price = gas_price or int(rpc("eth_gasPrice", []), 16)
            row, why = try_sources(i, ks[i], a, acc, ts, eth, gas_price, srcs, at=c + 2)
            reh.append({"pool": MARKETS[i][14], "user": a, "due_at": c, "net_usd": row and row["net_usd"], "repay": row and row["repay"], "why": None if row else why})
        state["rehearsal"] = reh
    eps = state.setdefault("episodes", [])
    open_now = [x for x in table if x[0] < 1]
    now = {(i, a) for _, i, a, _, _ in open_now} | lost
    for e in eps:
        if "gone_block" not in e and (e["i"], e["user"]) not in now:
            e["gone_block"] = head
    res["open_now"] = len(open_now)
    pos = 0
    for h, i, a, acc, usd in sorted(open_now, key=lambda x: -x[4])[:6]:
        res["opportunities"] += 1
        srcs = sources(want) if srcs is None else srcs
        if not pick_source(i, srcs):           # 借りる先が無い通貨は試算しない（今の単位が現金から買う形で見ている）
            fail(res, lack(i, srcs))
            continue
        gas_price = gas_price or int(rpc("eth_gasPrice", []), 16)
        row, why = try_sources(i, ks[i], a, acc, ts, eth, gas_price, srcs)
        if row is None:
            fail(res, why)
            continue
        row["hf"] = round(h, 6)
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        pos += 1
        ep = next((e for e in eps if e["i"] == i and e["user"] == a and "gone_block" not in e), None)
        # 同じ機会は、儲けが 1 割以上増えるか RESEND_SEC たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or ts - ep["sent_ts"] >= RESEND_SEC:
            # 送り先は、送る係（live の固定のプログラム）がデプロイした契約に決まる
            data = liq_data(i, a, row["repay"], row["fee"], row["pay"], row["source"], min_profit_for(i, row, eth))
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"LP 担保の清算（通貨の側）{MARKETS[i][14]} {a[:10]} 純益 {row['net_usd']:.2f} ドル", "data": "0x" + data.hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_ts": ts})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"i": i, "user": a, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_ts": ts})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not open_now:
        fail(res, "no_opportunity")
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 50_000][-60:]
    res["sim_positive_now"] = pos
    return table[0][0] if table else 9


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    for i, m in enumerate(MARKETS):
        for a in SEEDS.get(m[0], ()):
            add(state, i, a)
    everyone = [(int(i), a) for i, us in state["users"].items() for a in us]
    full = t0 - state.get("full_t", 0) > FULL_EVERY_SEC
    if full:
        look(state, res, everyone, head, True)
        state["full_t"] = t0
    looks = 0
    while not res.get("intents"):
        hot = [tuple(x) for x in state.get("hot", [])]
        if not hot:
            if not full:
                fail(res, "no_opportunity")
            break
        low = look(state, res, hot, head, False)
        looks += 1
        new = head
        while not res.get("intents") and low <= WATCH_HF and new == head and time.time() - t0 <= WATCH_SEC:
            time.sleep(0.4)                    # 12-27：新しいブロックになるまで待つ（同じブロックの答えは同じ。前は 0.4 秒ごとに重い試算をやり直していた）
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        follow(state, res, head)
    res.update({"head": head, "looks": looks, "accounts": len(everyone), "hot": len(state.get("hot", []))})
    res["no_source"] = no_source()
    for k in ("borrowers", "debt_usd", "nearest", "rehearsal", "seen_share", "race_cum"):
        res[k] = state.get(k)
    res.update({"last_takes": (state.get("takes") or [])[-5:], "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol（TarotTokenDebtLiquidator）の実行後バイトコード（solc 0.8.24・optimizer 200。owner は slot 0 に state override で置く）。
# tests/test_fb_liq_impermax_tokdebt_base.py が、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061004a575f3560e01c806301681a621461004e5780636d29e7fc146100635780638da5cb5b14610076578063bacd39dc146100a5575b5f80fd5b61006161005c366004610bfa565b6100c6565b005b610061610071366004610c1c565b61016b565b5f54610088906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100b86100b3366004610cb3565b610606565b60405190815260200161009c565b5f546001600160a01b031633146100f0576040516330cd747160e01b815260040160405180910390fd5b5f546040516370a0823160e01b81523060048201526101689183916001600160a01b03918216918316906370a08231906024015b602060405180830381865afa15801561013f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101639190610ce2565b610930565b50565b6001546001600160a01b03163314158061018e57506001600160a01b0385163014155b156101ac57604051630d84beff60e31b815260040160405180910390fd5b5f6101b982840184610d2f565b60408101519091506001600160a01b0316156102225780604001516001600160a01b031663a6afed956040518163ffffffff1660e01b81526004015f604051808303815f87803b15801561020b575f80fd5b505af115801561021d573d5f803e3d5ffd5b505050505b61023a8160c001518260200151836101200151610930565b60208101516101008201516040516386b9d81f60e01b81526001600160a01b0391821660048201523060248201529116906386b9d81f906044016020604051808303815f875af1158015610290573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102b49190610ce2565b5060608101516040516370a0823160e01b81523060048201526102ed919081906001600160a01b038216906370a0823190602401610124565b60608101516040516395a2251f60e01b81523060048201526001600160a01b03909116906395a2251f906024016020604051808303815f875af1158015610336573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035a9190610ce2565b5060808101516001600160a01b0316156104155760808101516040516370a0823160e01b81523060048201526103a6919081906001600160a01b038216906370a0823190602401610124565b60808101516040516395a2251f60e01b81523060048201526001600160a01b03909116906395a2251f906024016020604051808303815f875af11580156103ef573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104139190610ce2565b505b60a08101516040516370a0823160e01b815230600482015261044d919081906001600160a01b038216906370a0823190602401610124565b60a081015160405163226bf2d160e21b81523060048201526001600160a01b03909116906389afcb449060240160408051808303815f875af1158015610495573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b99190610e06565b50505f816101400151856104cd9190610e3c565b60c08301516040516370a0823160e01b815230600482015291925082916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561051a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061053e9190610ce2565b10156105ee5760e08201516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561058c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105b09190610ce2565b90506105ec8360a001518460e001518561016001515f14806105d6575083866101600151115b6105e557856101600151610a33565b835b610a33565b505b6105fd8260c001513383610930565b50505050505050565b5f80546001600160a01b03163314610631576040516330cd747160e01b815260040160405180910390fd5b815f0361065f576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b5f610671610100850160e08601610bfa565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156106b5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106d99190610ce2565b90506106e86020850185610bfa565b600180546001600160a01b0319166001600160a01b03929092169190911790556107156020850185610bfa565b6001600160a01b0316631e7dcc0d30308761012001358860405160200161073c9190610e55565b6040516020818303038152906040526040518563ffffffff1660e01b815260040161076a9493929190610f8f565b5f604051808303815f87803b158015610781575f80fd5b505af1158015610793573d5f803e3d5ffd5b5050600180546001600160a01b03191690555061084390506107bb60c0860160a08701610bfa565b6107cb60e0870160c08801610bfa565b6107db60e0880160c08901610bfa565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa15801561081f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105e79190610ce2565b5f610855610100860160e08701610bfa565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610899573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108bd9190610ce2565b90508181116108cc575f6108d6565b6108d68282610fe2565b925083831015610903576040516331708d5960e01b81526004810184905260248101859052604401610656565b610928610917610100870160e08801610bfa565b5f546001600160a01b031683610930565b505092915050565b805f0361093c57505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916109979190610ff5565b5f604051808303815f865af19150503d805f81146109d0576040519150601f19603f3d011682016040523d82523d5f602084013e6109d5565b606091505b5091509150811580610a0357505f8151118015610a03575080806020019051810190610a019190611010565b155b15610a2c576040516339f1c8d960e01b81526001600160a01b0386166004820152602401610656565b5050505050565b805f03610a3f57505050565b6040516378a051ad60e11b8152600481018290526001600160a01b0383811660248301525f919085169063f140a35a90604401602060405180830381865afa158015610a8d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ab19190610ce2565b9050610abe838584610930565b805f03610acb5750505050565b5f836001600160a01b0316856001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610b12573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b36919061102f565b6001600160a01b0316149050846001600160a01b031663022c0d9f82610b5c5783610b5e565b5f5b83610b69575f610b6b565b845b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015610bb9575f80fd5b505af1158015610bcb573d5f803e3d5ffd5b505050505050505050565b6001600160a01b0381168114610168575f80fd5b8035610bf581610bd6565b919050565b5f60208284031215610c0a575f80fd5b8135610c1581610bd6565b9392505050565b5f805f805f60808688031215610c30575f80fd5b8535610c3b81610bd6565b94506020860135610c4b81610bd6565b935060408601359250606086013567ffffffffffffffff80821115610c6e575f80fd5b818801915088601f830112610c81575f80fd5b813581811115610c8f575f80fd5b896020828501011115610ca0575f80fd5b9699959850939650602001949392505050565b5f808284036101a0811215610cc6575f80fd5b61018080821215610cd5575f80fd5b9395938601359450505050565b5f60208284031215610cf2575f80fd5b5051919050565b604051610180810167ffffffffffffffff81118282101715610d2957634e487b7160e01b5f52604160045260245ffd5b60405290565b5f6101808284031215610d40575f80fd5b610d48610cf9565b610d5183610bea565b8152610d5f60208401610bea565b6020820152610d7060408401610bea565b6040820152610d8160608401610bea565b6060820152610d9260808401610bea565b6080820152610da360a08401610bea565b60a0820152610db460c08401610bea565b60c0820152610dc560e08401610bea565b60e0820152610100610dd8818501610bea565b9082015261012083810135908201526101408084013590820152610160928301359281019290925250919050565b5f8060408385031215610e17575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52601160045260245ffd5b80820180821115610e4f57610e4f610e28565b92915050565b6101808101610e7482610e6785610bea565b6001600160a01b03169052565b610e8060208401610bea565b6001600160a01b03166020830152610e9a60408401610bea565b6001600160a01b03166040830152610eb460608401610bea565b6001600160a01b03166060830152610ece60808401610bea565b6001600160a01b03166080830152610ee860a08401610bea565b6001600160a01b031660a0830152610f0260c08401610bea565b6001600160a01b031660c0830152610f1c60e08401610bea565b6001600160a01b031660e0830152610100610f38848201610bea565b6001600160a01b0316908301526101208381013590830152610140808401359083015261016092830135929091019190915290565b5f5b83811015610f87578181015183820152602001610f6f565b50505f910152565b5f60018060a01b038087168352808616602084015250836040830152608060608301528251806080840152610fcb8160a0850160208701610f6d565b601f01601f19169190910160a00195945050505050565b81810381811115610e4f57610e4f610e28565b5f8251611006818460208701610f6d565b9190910192915050565b5f60208284031215611020575f80fd5b81518015158114610c15575f80fd5b5f6020828403121561103f575f80fd5b8151610c1581610bd656fea2646970667358221220307493197cc60e70526aa769b684f32366a075b9c530c8ef8ce459add81ecf9d64736f6c63430008180033"
