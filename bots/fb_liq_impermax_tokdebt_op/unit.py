"""fb_liq_impermax_tokdebt_op：Optimism の Tarot（LP を担保にする貸し借り）で、借金が現金でない側（VELO・TAROT・OP）の清算を、
同じ通貨の別の貸し出し口から借りて取る単位。paper。fb_liq_impermax_tokdebt_base（Base）を別のチェーンに当てたもの。

作り手：builder（Claude Fable 5.2、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ（契約は live/Contract.sol。Base の版と同じ手順）。
まねた相手（元のチェーンの勝者、Base）：契約 0x7ea9cc581bd721335c7c51a47bec4f561aa57832（送り主 0x491f37516757a064c1d9f0c7756477dd01e6fc65、関数 0x5bb9b78b）。
  証拠の取引 0x38c271c8b6cabcead7ec5c287848f2b4c2a5161b67e98e41c203026f0e2f6aa0（Base のブロック 74840817）：借金 40,237.895 TAROT を、別の池の TAROT の
  貸し出し口から借りて（呼び返し tarotBorrow、手数料 0.01%）全額返し、LP をほどいて足りない分だけ買って返し、0.002517 WETH（約 3.92 ドル、ガスの後 約 3.38 ドル）。
Optimism で同じ側の借金を取っている相手（やり方は別。受領書に借りた先への手数料が無いので、別の池からは借りていない）：
  0x2935955b1828743513a345e8289d80a7bf8e55a3（送り主 0xadf0519784d73a811f7f5df9a65e1ab73e055553、関数 0x014d44c3）。
  取引 0x2a26ecc2bf928858886a79ab3e048b96f798f01b2dca870ed4f579d588be1a36（ブロック 161058287）：USDC.e/VELO の池の借り手 0xcb658687… の借金 10,448.46 VELO（約 190 ドル）を返し、
  送り主に 0.481 USDC.e、0xc1cab7d0… に 1.893 USDC.e ＋ 53.4 VELO。ガス 0.0000818 ETH（約 0.13 ドル）。送り主だけで数えてガスの後 約 0.35 ドル。
  0xa8fcef0f8959befccd10060df57e51fad3fb44cc（0xe434a8ae2832f074704f3543947a8402f0eab614c253202132e3d0069f076678、160353066）：438.49 TAROT を返して 6.39 TAROT（約 0.07 ドル）。
期待値：1 回 約 0.3〜2 ドル（VELO の借金 約 220 ドルが 1 人。Base の例の残りは借金の 約 0.85%、Optimism の相手は 約 0.25%）× 月に 1〜数回。TAROT の側は 1 回 0.05〜0.45 ドル。
  借りる先がある借金は合計 約 290 ドル（12-25 10:30 JST に読んだ：VELO 12,322 枚＝約 225 ドル、TAROT 4,710＋373 枚＝約 57 ドル、OP 55＋48 枚＝約 7 ドル）。小さい。
  自分の契約の試算（12-25 10:33 JST、Optimism のブロック 161281805 の本物の池に state override で置き、時刻だけ先へ進めて割った。過去の機会の再現ではない）：
  USDC.e/VELO は返済 12,570 VELO・借りる先 0xdeaec1c1… で +2.913 USDC.e、USDC/TAROT は 362.5 TAROT で +0.060 USDC、TAROT/USDC.e は 835 TAROT で +0.073 USDC.e。
うまくいっている印：nearest の 1 番目が 1 を割った回に opportunities が増え、sim_positive_step が出る。rehearsal の net_usd がプラス。
だめな印：last_takes に lost_race だけが並ぶ。opportunities が出たのに fail_kind が sim_revert_protocol ばかり。no_route（借りる先の現金が足りない）が続く。
待っている出来事：借り手 0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1（EOA。VELO 12,072 枚・TAROT 4,685＋362 枚を借りている）が利息か値動きで割れること。
  現金でない側の最後の清算は 161058287（上の取引。12-25 時点で数日前。日時は未確認）。次は利息と値段しだい（nearest の next_cross_sec）。
一度きり：いいえ（同じ借り手が利息で何度も割れる）
しくみ：今の単位 fb_liq_impermax_op は「Morpho で現金を借りる → 同じ組で借金の通貨を買う → 清算 → ほどく → 余りを売る」。この単位は借金の通貨そのものを、
  別の池の貸し出し口から 0.01% で借りる。買うのは「LP をほどいても足りない分」だけなので、組の手数料が掛かる額が半分以下になる。
やること：借金が現金でない側の口座を読む → 割れていたら、借りる先（SOURCES のうち清算する池自身でないもの・現金が多いもの）を選ぶ → 本番と同じ calldata を
  eth_call（契約が無い間は state override）→ ガスの後プラスなら依頼。現金（WETH・USDC・USDC.e）の側の借金は今の単位の仕事なので、ここでは見ない・依頼を出さない。
  借りる先が無い通貨（EXTRA 38,937 枚＝約 75 ドル・BLU 52,891 枚＝約 3 ドル・SONNE・OPP・古い TAROT。12-25 に工場 2 つの 28 池を読んだ）は no_source に名前を出して、試算しない。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_impermax_tokdebt_op"
CHAIN = "optimism"
RELAY = "http://127.0.0.1:8545/paper/optimism"
EARNER = "0x7ea9cc581bd721335c7c51a47bec4f561aa57832"       # 元のチェーン（Base）の勝者
EVIDENCE_TX = "0x38c271c8b6cabcead7ec5c287848f2b4c2a5161b67e98e41c203026f0e2f6aa0"
LOCAL_RIVAL = "0x2935955b1828743513a345e8289d80a7bf8e55a3"  # Optimism で同じ側の借金を取っている相手（0x2a26ecc2…、161058287）

FACTORY = "0xf1046053aa5682b4f9a81b5481394da16be5ff5a"        # Velodrome v2 の工場（組の手数料を読む。12-25 に 7 つの組の factory() で確かめた）
FEED = "0x13e3ee699d1909e989722e753853ae30b17e08c5"          # Chainlink ETH/USD（8 桁）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
WETH = "0x4200000000000000000000000000000000000006"
CASH = {"0x4200000000000000000000000000000000000006": 18, "0x0b2c639c533813f4aa9d7837caf62653d097ff85": 6, "0x7f5c764cbc14f9669b88837ca1490cca17c31607": 6}
CASH_LIKE = ()                                               # USDC・USDC.e はどちらも CASH にある。両側が現金の池は今の単位の仕事
# 池：fb_liq_impermax_op の MARKETS と同じ並び（12-24 に工場の allLendingPools から読んだもの。写し）
# [担保, 貸し出し口 0, 貸し出し口 1, 持ち分（VaultToken）, 組（pair）, 通貨 0, 通貨 1, 桁 0, 桁 1, 安定型か, 現金の側, safetyMargin の平方根, liquidationPenalty, liquidationIncentive, 名前]
MARKETS = (
    ("0xccb52c8c9efb06b9d5534127ba5362f4d8e9c0fe", "0x388a16d05b5eb4bb4c6d6f841544c6138219df53", "0x319193ff130285329cc5fd4a46694f969d23a275", "0x80942a0066f72efff5900cf80c235dd32549b75d", "0x707ba27189e8bf89e43b2198e6b88aac4720124f", "0x0b2c639c533813f4aa9d7837caf62653d097ff85", "0x1f514a61bcde34f94bc39731235690ab9da737f7", 6, 18, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "USDC/TAROT"),
    ("0x48189d99e85b2c50a0bf92cbd86b60d2ca6106ee", "0x6e370804181b2b5f9090c152cc87f687c0f635f3", "0xc70134c6858f3fe09d051f05dcdda215ace5c153", "0x4111a6c15c1d227ed9c1b5de2732ab3115bc1c2d", "0x62191c893df8d26ac295ba1274a00975dc07190c", "0x4200000000000000000000000000000000000006", "0x676f784d19c7f1ac6c6beaeaac78b02a73427852", 18, 18, False, 0, 1581100000000000000, 1120000000000000000, 1040000000000000000, "WETH/OPP"),
    ("0xccb6934345b27370833734f4b62f0b9cf1482c79", "0xf57fcaacb6ac3f9b5a630c315e7fbd638914375c", "0x261a84bb62a1d10006711746dd8a5cb7edc3f41d", "0x354d84b56885aaeccd20ccd20ae1019dcb14657b", "0x0493bf8b6dbb159ce2db2e0e8403e753abd1235b", "0x4200000000000000000000000000000000000006", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", 18, 6, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/USDC"),
    ("0x554197e3593c2262a8ad0bfb22835f28f4bc384d", "0xb842242c26747f46eba2528de19ff12faf576191", "0x68ef7f9b5debce90f654dc988e17c504782ec76d", "0x5b0dce514b4aed993751d2cf7379b75df9860312", "0x8134a2fdc127549480865fb8e5a9e8a8a95a54c5", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", "0x9560e827af36c94d2ac33a39bce1fe78631088db", 6, 18, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "USDC/VELO"),
    ("0x8900cb225992e99749af222095a75c22343bede1", "0xa76ab78453164da65923ffcbe6fa3c171c219459", "0xb6e8c7d12df9e2d6784f661b63466c4d77f57a2e", "0x3cd9f7912b6b04b702232fbb3f12f94145b8a0e4", "0x2e931de1fcb2681dc98601e0b513308da9c5ceae", "0x1f514a61bcde34f94bc39731235690ab9da737f7", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", 18, 6, False, 1, 1414213560000000000, 1030000000000000000, 1020000000000000000, "TAROT/USDC"),
    ("0xdf299440b34d1bceef8610d0b3ce1f4c3e8eb19d", "0xd5f027e18f84c844667feadc5df96cde9866ad54", "0x712c94142b6f89c2ea384e6bea8de41008fc8dcd", "0x13b869ba6188be5068c2803cde9d077e02196e3f", "0x477fa18b063b7728409570d274f7a055e3da0d6e", "0x2dad3a13ef0c6366220f989157009e501e7938f8", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", 18, 6, False, 1, 1414213560000000000, 1030000000000000000, 1020000000000000000, "EXTRA/USDC"),
    ("0xb4cfc88397e4c4dc3c3a69095bf34b9d88a9ae4f", "0x165eec7b43cd346ff502449b6b9a82fe309e56fe", "0x06285108265aebe68edda0fbdf578999ecc07db8", "0xe3641f7ef419fa65ec1cb331c905e5d15e214887", "0x615b9dd61f1f9a80f5bcd33a53eb79c37b20addc", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", "0xa50b23cdfb2ec7c590e84f403256f67ce6dffb84", 6, 18, False, 0, 1414213560000000000, 1080000000000000000, 1040000000000000000, "USDC/BLU"),
    ("0xaab20692f900540aba6e4d817016cc1bd0229997", "0x4cf9c7a195cb9df2063ef73e10c0d65239f957c8", "0x31b422035b86ea6c98de3bf2c05de7fbe22da3e6", "0xbccdd9e6bc7fe6e59bbca6d8475572f2d0c48726", "0x0df083de449f75691fc5a36477a6f3284c269108", "0x4200000000000000000000000000000000000042", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", 18, 6, False, 1, 1414213560000000000, 1030000000000000000, 1020000000000000000, "OP/USDC"),
    ("0xec6e3f756c4e2df15a39aa12e3527edfb05be752", "0x583460f3b6ed8b20ed153b4fd20fd12efa7e3ee1", "0x5f942831bf09f89c11838f35cfc11ada1c9d62cf", "0xcee476ea7e0bdca8f57b8a8822dc3e4eac89d2be", "0xd25711edfbf747efce181442cc1d8f5f8fc8a0d3", "0x4200000000000000000000000000000000000006", "0x4200000000000000000000000000000000000042", 18, 18, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/OP"),
    ("0x0f035716785856f6dc9132f1f2f28b07a6e536cc", "0xb7b224d17b57d892449be394770ca778de05655e", "0x4757b4c5d13c0db2188ab361cde0eeb8db813d03", "0xd9c3e515e95c26cbaa3eeb5403699614728171b6", "0x9c78da24f2843ccdd02085bdec2484106554ca48", "0x375488f097176507e39b9653b88fdc52cde736bf", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", 18, 6, False, 1, 1414213560000000000, 1030000000000000000, 1020000000000000000, "TAROT/USDC"),
    ("0x8a5a6af18532e1d9f314a71513ad294a1b6f6440", "0xbe06c97164d30950b6c2513dd1f402cb6bc03864", "0x7a94d1ffceb9e0ab4bb7c547bcdb4e8e63354383", "0x74bef5ec6c2c2841466ee5a788998e1bb91d7c4a", "0x58e6433a6903886e440ddf519ecc573c4046a6b2", "0x4200000000000000000000000000000000000006", "0x9560e827af36c94d2ac33a39bce1fe78631088db", 18, 18, False, 0, 1414213560000000000, 1030000000000000000, 1020000000000000000, "WETH/VELO"),
    ("0x029f2c7bbf18aba66ccffe594f83c0fdfea87906", "0x3688bc527f59e76be35335bbb303e98a297eddc6", "0xa5df50b477eea8edc5287a8be668ca37bf0badc2", "0xfcf05eacfa3f70df1fcc0248532103c77bb14476", "0x4e60495550071693bc8bdffc40033d278157eac7", "0x1db2466d9f5e10d7090e7152b68d62703a2245f0", "0x7f5c764cbc14f9669b88837ca1490cca17c31607", 18, 6, False, 1, 1414213560000000000, 1030000000000000000, 1020000000000000000, "SONNE/USDC"),
)
# 借りる先：通貨 → 同じ通貨の貸し出し口（Tarot の工場 0xba47316035e6c95b31cb55bfb93458ad41e4da04 のもの。10 個とも eth_getCode（27,600 文字）に
# tarotBorrow の selector 0x6d29e7fc があり、impermaxBorrow 0x876d9d9e は無い。BORROW_FEE は 1e14＝0.01%）。
# 12-25 10:30 JST に工場 2 つ（0xba473160… 19 池・0xa058ba91… 9 池＝Impermax）の全部の貸し出し口の underlying・totalBalance・totalBorrows を読んだ。
# 清算する池自身の口は使わない（pick_source）。EXTRA・BLU・SONNE・OPP・古い TAROT（0x375488f0…）は、自分の池のほかに現金のある口が無いので載せない。
SOURCES = {
    "0x1f514a61bcde34f94bc39731235690ab9da737f7": ("0x319193ff130285329cc5fd4a46694f969d23a275", "0xa76ab78453164da65923ffcbe6fa3c171c219459",
                                                   "0x3bf5e17a8242d5f96e8cb3136750f135f8e889dd"),                       # TAROT（現金 81,513・50,362・32,776 枚）
    "0x9560e827af36c94d2ac33a39bce1fe78631088db": ("0xdeaec1c1766de8bc6f0d04a464c5d914d6a2b96c", "0x68ef7f9b5debce90f654dc988e17c504782ec76d",
                                                   "0xb9d9de899425555355fdb0d3c70901e74b090115"),                       # VELO（41,955・28,719・2,736 枚）
    "0x4200000000000000000000000000000000000042": ("0xfacdd4a72b110be8f193ebdb0ba66196955d919e", "0x85861b726006ec8e2a276781741f25fb813beea4",
                                                   "0x5f942831bf09f89c11838f35cfc11ada1c9d62cf", "0x4cf9c7a195cb9df2063ef73e10c0d65239f957c8"),   # OP（14,208・1,143・792・43 枚）
}
# fb_liq_impermax_op の SEEDS の写し（12-24 に担保の Transfer・借りた印から拾った口座）。後はログで足す
SEEDS = {
    "0xccb52c8c9efb06b9d5534127ba5362f4d8e9c0fe": ("0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0x554197e3593c2262a8ad0bfb22835f28f4bc384d": ("0x0138464181d2bb75cf0460841c0c9505f512198b", "0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0x8900cb225992e99749af222095a75c22343bede1": ("0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0xccb6934345b27370833734f4b62f0b9cf1482c79": ("0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0xdf299440b34d1bceef8610d0b3ce1f4c3e8eb19d": ("0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
    "0x029f2c7bbf18aba66ccffe594f83c0fdfea87906": ("0xcb6586874cc04b01cc4fdb777de502cea7b3d6c1",),
}


DRY_ADDR = "0x00000000000000000000000000000000000fb1e8"      # 仮の置き場所（契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e8"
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
            if lg["topics"][0] != T_LIQ or tok_side(i) != s:      # 現金の側の清算は今の単位（fb_liq_impermax_op）が数える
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
# tests/test_fb_liq_impermax_tokdebt_op.py が、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061004a575f3560e01c806301681a621461004e5780636d29e7fc146100635780638da5cb5b14610076578063bacd39dc146100a5575b5f80fd5b61006161005c366004610bfa565b6100c6565b005b610061610071366004610c1c565b61016b565b5f54610088906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100b86100b3366004610cb3565b610606565b60405190815260200161009c565b5f546001600160a01b031633146100f0576040516330cd747160e01b815260040160405180910390fd5b5f546040516370a0823160e01b81523060048201526101689183916001600160a01b03918216918316906370a08231906024015b602060405180830381865afa15801561013f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101639190610ce2565b610930565b50565b6001546001600160a01b03163314158061018e57506001600160a01b0385163014155b156101ac57604051630d84beff60e31b815260040160405180910390fd5b5f6101b982840184610d2f565b60408101519091506001600160a01b0316156102225780604001516001600160a01b031663a6afed956040518163ffffffff1660e01b81526004015f604051808303815f87803b15801561020b575f80fd5b505af115801561021d573d5f803e3d5ffd5b505050505b61023a8160c001518260200151836101200151610930565b60208101516101008201516040516386b9d81f60e01b81526001600160a01b0391821660048201523060248201529116906386b9d81f906044016020604051808303815f875af1158015610290573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102b49190610ce2565b5060608101516040516370a0823160e01b81523060048201526102ed919081906001600160a01b038216906370a0823190602401610124565b60608101516040516395a2251f60e01b81523060048201526001600160a01b03909116906395a2251f906024016020604051808303815f875af1158015610336573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035a9190610ce2565b5060808101516001600160a01b0316156104155760808101516040516370a0823160e01b81523060048201526103a6919081906001600160a01b038216906370a0823190602401610124565b60808101516040516395a2251f60e01b81523060048201526001600160a01b03909116906395a2251f906024016020604051808303815f875af11580156103ef573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104139190610ce2565b505b60a08101516040516370a0823160e01b815230600482015261044d919081906001600160a01b038216906370a0823190602401610124565b60a081015160405163226bf2d160e21b81523060048201526001600160a01b03909116906389afcb449060240160408051808303815f875af1158015610495573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b99190610e06565b50505f816101400151856104cd9190610e3c565b60c08301516040516370a0823160e01b815230600482015291925082916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561051a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061053e9190610ce2565b10156105ee5760e08201516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561058c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105b09190610ce2565b90506105ec8360a001518460e001518561016001515f14806105d6575083866101600151115b6105e557856101600151610a33565b835b610a33565b505b6105fd8260c001513383610930565b50505050505050565b5f80546001600160a01b03163314610631576040516330cd747160e01b815260040160405180910390fd5b815f0361065f576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b5f610671610100850160e08601610bfa565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156106b5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106d99190610ce2565b90506106e86020850185610bfa565b600180546001600160a01b0319166001600160a01b03929092169190911790556107156020850185610bfa565b6001600160a01b0316631e7dcc0d30308761012001358860405160200161073c9190610e55565b6040516020818303038152906040526040518563ffffffff1660e01b815260040161076a9493929190610f8f565b5f604051808303815f87803b158015610781575f80fd5b505af1158015610793573d5f803e3d5ffd5b5050600180546001600160a01b03191690555061084390506107bb60c0860160a08701610bfa565b6107cb60e0870160c08801610bfa565b6107db60e0880160c08901610bfa565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa15801561081f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105e79190610ce2565b5f610855610100860160e08701610bfa565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610899573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108bd9190610ce2565b90508181116108cc575f6108d6565b6108d68282610fe2565b925083831015610903576040516331708d5960e01b81526004810184905260248101859052604401610656565b610928610917610100870160e08801610bfa565b5f546001600160a01b031683610930565b505092915050565b805f0361093c57505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916109979190610ff5565b5f604051808303815f865af19150503d805f81146109d0576040519150601f19603f3d011682016040523d82523d5f602084013e6109d5565b606091505b5091509150811580610a0357505f8151118015610a03575080806020019051810190610a019190611010565b155b15610a2c576040516339f1c8d960e01b81526001600160a01b0386166004820152602401610656565b5050505050565b805f03610a3f57505050565b6040516378a051ad60e11b8152600481018290526001600160a01b0383811660248301525f919085169063f140a35a90604401602060405180830381865afa158015610a8d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ab19190610ce2565b9050610abe838584610930565b805f03610acb5750505050565b5f836001600160a01b0316856001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610b12573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b36919061102f565b6001600160a01b0316149050846001600160a01b031663022c0d9f82610b5c5783610b5e565b5f5b83610b69575f610b6b565b845b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015610bb9575f80fd5b505af1158015610bcb573d5f803e3d5ffd5b505050505050505050565b6001600160a01b0381168114610168575f80fd5b8035610bf581610bd6565b919050565b5f60208284031215610c0a575f80fd5b8135610c1581610bd6565b9392505050565b5f805f805f60808688031215610c30575f80fd5b8535610c3b81610bd6565b94506020860135610c4b81610bd6565b935060408601359250606086013567ffffffffffffffff80821115610c6e575f80fd5b818801915088601f830112610c81575f80fd5b813581811115610c8f575f80fd5b896020828501011115610ca0575f80fd5b9699959850939650602001949392505050565b5f808284036101a0811215610cc6575f80fd5b61018080821215610cd5575f80fd5b9395938601359450505050565b5f60208284031215610cf2575f80fd5b5051919050565b604051610180810167ffffffffffffffff81118282101715610d2957634e487b7160e01b5f52604160045260245ffd5b60405290565b5f6101808284031215610d40575f80fd5b610d48610cf9565b610d5183610bea565b8152610d5f60208401610bea565b6020820152610d7060408401610bea565b6040820152610d8160608401610bea565b6060820152610d9260808401610bea565b6080820152610da360a08401610bea565b60a0820152610db460c08401610bea565b60c0820152610dc560e08401610bea565b60e0820152610100610dd8818501610bea565b9082015261012083810135908201526101408084013590820152610160928301359281019290925250919050565b5f8060408385031215610e17575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52601160045260245ffd5b80820180821115610e4f57610e4f610e28565b92915050565b6101808101610e7482610e6785610bea565b6001600160a01b03169052565b610e8060208401610bea565b6001600160a01b03166020830152610e9a60408401610bea565b6001600160a01b03166040830152610eb460608401610bea565b6001600160a01b03166060830152610ece60808401610bea565b6001600160a01b03166080830152610ee860a08401610bea565b6001600160a01b031660a0830152610f0260c08401610bea565b6001600160a01b031660c0830152610f1c60e08401610bea565b6001600160a01b031660e0830152610100610f38848201610bea565b6001600160a01b0316908301526101208381013590830152610140808401359083015261016092830135929091019190915290565b5f5b83811015610f87578181015183820152602001610f6f565b50505f910152565b5f60018060a01b038087168352808616602084015250836040830152608060608301528251806080840152610fcb8160a0850160208701610f6d565b601f01601f19169190910160a00195945050505050565b81810381811115610e4f57610e4f610e28565b5f8251611006818460208701610f6d565b9190910192915050565b5f60208284031215611020575f80fd5b81518015158114610c15575f80fd5b5f6020828403121561103f575f80fd5b8151610c1581610bd656fea2646970667358221220307493197cc60e70526aa769b684f32366a075b9c530c8ef8ce459add81ecf9d64736f6c63430008180033"
