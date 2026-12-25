"""fb_liq_aave3_copy_pls：PulseChain に写った Aave v3（Pool 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2）で、WETH の借金が利息で増えて割れる人の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：builder-pc（Claude Opus 5.6、2026-12-25。候補を見つけて測ったのは earner-pc）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
しくみ：係（オラクル）の値段は写した時のまま止まっている（WETH 1,839 ドル）。写しの WETH の中身は PLS なので 1 枚 ＝ 1 PLS。だから割れた人の WETH を 1 枚返すと、池で 約 11,600 PLS の cbETH（または 約 264 PLS の wstETH）を 約 0.98 枚受け取れる。
  値段が動かないので、割れるのは利息だけが理由で、割れる日を前もって計算できる。

期待値：約 29.8 ドル × 1 回（2027-03-12 ごろ）。予行（下）の額で、いまの池と PLS の値段のまま・誰にも先を越されない場合。勝率は未測定・未実現。
  その先は小さい（同じ予行の額）：約 104 日後 0x2a8b9ebc 約 0.98 ドル、117 日後 0x94da5d8d 約 0.23 ドル、259 日後 0x46d8ec0d 約 0.66 ドル、319 日後 0x087e29aa 約 2.40 ドル、389 日後 0x008f9cf2 約 0.57 ドル。次に大きい cbETH の人は 2.9 年より先。1 回清算すると健全度は 約 1.06 に戻るので、同じ人は二度は取れない。
うまくいっている印：nearest の先頭の days が毎日 1 ずつ減る。rehearsal.result が ok で profit_pls が 500 万前後。割れた日に sim_positive_step が 1。
だめな印：rehearsal.result が ok でなくなる（池が抜かれた・貸し手が空・担保が引き出せない）。割れた人が居るのに sim_revert_* だけ。with_debt が減る（借り手が返した）。race_cum が lost_race。
待っている出来事：0xb4ab9ccc51d5e8532da753aa71aa0bdede948e63（emode 1、cbETH 1,428.04・借金 1,368.24 WETH）の健全度が 1 を割ること。いま 1.0029348、77.4 日後＝2027-03-12 ごろ。この Pool で最後に見た清算はブロック 28368164（12-24 の調査）。
一度きり：はい（大きいのは 1 人だけ。2 人目からは小さい）。割れるまで 77 日は 0 件が正しい。0 件を理由に止めない。

まねた相手：0x953c1ba7029c92741a1739dcd18a8a462109b618（同じ Pool で、1 取引で 20 回の清算、橋の USDC +3.995147）。証拠の取引：0x5a69e2a71e22cf50dde34cb93efbbdcf7c63c3ad01cc7dae13c7737081442eaa（notes/earners/2026-12-24-pls-forkcopy-sweep.md）。
  写しの Balancer から写しの WETH を手数料 0 で借りる所は、0x6f34c062ec97f1ee6b4d4e004e2f0a521d06f0c3371af1bdd639f8f281b5a9e0 の形（notes/earners/2026-12-25-pls-forkcopy-firm-silo-sweep.md）。
手順（共有の実行契約）：写しの Balancer v2 から WETH を借りる（手数料 0）→ liquidationCall（借金の半分）→ 担保を最大 3 本の道に分けて WPLS に売る → 返す額ちょうどの WETH を WPLS で買う → 返す → 残りの WPLS が利益。
  返す WETH は PulseX v2 の WETH/WPLS（約 61 億枚ずつ）で買えるので、value つきの包む手順は要らない＝共有の契約で足りる。
予行（12-25 16:47〜16:48、ブロック 28395523・28395527、公開ノード。時刻だけ割れた後まで進めた eth_call。取引は送っていない）：
  0xb4ab9ccc：686.153 WETH を返し cbETH 670.04 を受け取り、3 本に分けて売って、残り 5,874,367 WPLS（約 29.80 ドル）。ガスの見積もり 1,471,171 ＝ 約 1,136 PLS（約 0.006 ドル）。
    最低利益にこの額を渡した取引も通り、WETH・cbETH・写しの DAI の残りは 0。時刻を進めなければ "45"（まだ健全）で断られる。
  ブロック 28395567：0x2a8b9ebc は 818.38 WETH を返し残り 192,452 WPLS、0x94da5d8d は 193.29 → 45,505、0x46d8ec0d は 554.43 → 130,429、0x087e29aa は 42.73 → 472,468、0x008f9cf2 は 478.76 → 112,640（担保は 0x087e29aa だけ cbETH）。
この単位も 1 日 1 回、同じ予行を動かして rehearsal に出す（機会・純益には数えない）。
未確認：中継（paper/pls）が時刻の上書きに答えるか（答えなければ clock が rate になり、日数は利率から見積もる）。取り合いになった時の勝率。名簿の残り 約 3%（WETH の借金の枚数で）。担保が cbETH・wstETH でない人・借金が WETH でない人は unsupported_asset と数えるだけ。
割り込みはしない（未確定の取引は見ない）。係の値段には触らない（だれでも呼べる清算だけ）。自己完結。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30             # runner が呼ぶ間隔。割れる日まで遠い間は、中で WAIT_FAR 秒ごとにしか読まない
ENABLED = True
NAME = "fb_liq_aave3_copy_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

# ---------- 市場の設定（12-25 16:45 に tools/rpc_quick.py で読んで確かめた） ----------
POOL = "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2"       # 写しの Aave v3。emode 1 は清算の線 93%・上乗せ 1%
ORACLE = "0x54586be62e3c3580375ae3723c145253060ca0c2"     # 止まっている。WETH 1,839.36・cbETH 1,900.55・wstETH 2,064.76 ドル
VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"      # Balancer v2 の写し。写しの WETH が 約 1.83 億枚、手数料 0
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"       # 写しの WETH ＝ 1 PLS（PulseX v2 の WETH/WPLS は 約 61 億枚ずつ）
CBETH = "0xbe9895146f7af43049ca1c1ae358b0541ea49704"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
CDAI = "0x6b175474e89094c44da98b954eedeac495271d0f"       # 写しの DAI（橋の DAI ではない）。売る途中で通るだけ
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"       # 利益を受け取る通貨（送る係の CASH にある）
BDAI = "0xefd766ccb38eaf1dfd701853bfce31359239f305"       # 橋の DAI。PLS のドルの値段を読むだけ
ROUTERS = ("0x98bf93ebf5c380c0e6ae8e192a7e2ae08edacc02",  # PulseX v1
           "0x165c3410fc91ef562c50559f7d2289febed552d9")  # PulseX v2
FACTORIES = ("0x1715a3e4a142d8b698131108995174f37aeba10d", "0x29ea7545def87022badc76323f373ea1e707c523")   # ROUTERS と同じ順
# 担保 → WPLS の売る道（ルーターの番号, 道）。量は池の中身から式で分ける
ROUTES = {CBETH: ((0, (CBETH, WPLS)), (1, (CBETH, WPLS)), (1, (CBETH, CDAI, WPLS))),
          WSTETH: ((1, (WSTETH, WPLS)), (0, (WSTETH, WPLS)), (1, (WSTETH, WETH, WPLS)))}
BUY = (1, (WPLS, WETH))                                   # 返す WETH をちょうど買う道
USD_PAIR = (0, (WPLS, BDAI))
EARNERS = ("0x953c1ba7029c92741a1739dcd18a8a462109b618",)
# 借り手の名簿（12-25。WETH の借金の 96.9% を読んだ earner-pc の表 notes/earners/2026-12-25-pls-aave3-copy-eth-loops.md の近い人と、その先の大きい人。健全度の低い順）。足すときは 1 行足すだけでよい
BORROWERS = (
    "0xb4ab9ccc51d5e8532da753aa71aa0bdede948e63", "0x2a8b9ebc6b62e09f3b2b896bb004533bb4bfcb40", "0x94da5d8d94d45dcd9a8f5b50eb8c3e7246d9c620",
    "0x3ab2b63d7edc734da546d2c60434494dadcd8d96", "0xd76b04bc7ce6f63379de6595e4b68f08f524916c", "0x46d8ec0d2a79c456c47dc6b85bf477aa547481a3",
    "0xc38d57e5e4e74ea1cb8b6cd93791ddd5493affe5", "0x805bcd80cb4b6453e09313b372a7b62d1261af49", "0x892967da69959db748f89d3b6f7764b0ce47baed",
    "0x21e9f6af91bd687a4856a7dbe4d7f59e9be275f2", "0x087e29aa6286aa6258d876b54a00bd3e94a89f89", "0x008f9cf207a5b0f69c759f5eb0548db102a8cdac",
    "0x6d855d3292d28c33e303eea52e31b906dd572ca9", "0x6c9c50c5ca694a9a519d178cc1f5332468e76e14", "0x93faded0f26e5a2ca6d6b1470b4684d541ecf79b",
    "0x01500631c4de4c68584ee08eb4beda10030b2e55", "0x17b3d57cd6c07459c1eda20a12c476a19aa8f775", "0x8403066eaceb27cddbdede9fb23c089267992c3b",
    "0x80927ad841a9b64a0957a23d7b55ecec1e5ee20d", "0x74b3691ebc3fb083e36065a1986d6c490b13e95a", "0x7c16a80eca351c6617958cf3227dcc0f6350aa20",
    "0x69e0ec9d56dba752f6712c487321471d7c65a2d7", "0x3d9c8f2daf3ff486166f9bf4a48ab9f919a1d000", "0xaa2781c77246875b9bf40315bbef62da49f83250",
    "0x168c1667849b713484a280b88d9ec6309a9674c4", "0x1029f353d60461f508d1f41ffe617829f316f547", "0xb62d0656f4032cd26a68474bd776111b5dacfa3b",
    "0xe8e1c13aa9989edaf78fc5746c9329b775ffc659", "0x25644cb1df3ff89c96af87f93ce3eb6780b9e2e8", "0x9f4f18ac9cc9de7c1441ac39ab2dbd7174fa1561",
    "0xd56e9f604ba364d5df09730afcf946845ace6683", "0xf48aeffdb19be3753c3185088c869a95db5a3edc", "0xc4f1e164713aed18546fdde94c04712de3bce690",
    "0x4b441cd7c5085d0c255eff3db7ec3417cca1a1a0", "0xdb6b2dd29bec8ae08ef918c553e3235afa0208a2", "0xcde43769f216a1618d0cdfbf748fdd90969f29d8",
    "0x9cbf099ff424979439dfba03f00b5961784c06ce", "0xaf06acfd1bd492b913d5807d562e4fc3a6343c4e", "0x9600a48ed0f931d0c422d574e3275a90d8b22745",
    "0xd7cd13d8f86c7c580491b4cdadf849267475a965", "0xccfa0530b9d52f970d1a2daea670ce58e4176389",
)
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
ZERO = "0x" + "0" * 40
DRY_ADDR = "0x00000000000000000000000000000000000fb2c6"    # 仮の置き場所（共有の実行契約をここに置いて試す）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（RUNTIME の owner と同じ。鍵は無い）
E18, DAY = 10 ** 18, 86_400
SIM_GAS, GAS_FALLBACK = 10_000_000, 1_500_000
MARKET_TTL = DAY
SEED_TO = 28_395_500                                       # 清算・借り入れのログを読み始めるブロック
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 5_000, 500, 2, 6
FWD_START, FWD_MAX_LAG = 5_000, 90_000
MAX_BORROWERS = 500
MIN_DEBT = 10 * 10 ** 8                                    # 係の値段で 10 ドル未満（0.005 WETH）は塵
FULL_CLOSE_HF = 0.95                                       # Aave v3 は健全度 0.95 未満なら全額、それより上は半分まで返せる
SPLITS = 60                                                # 売る量をいくつに刻んで道に割り当てるか
WAIT_FAR, WAIT_DAY, NEAR_SEC = 300, 60, 180                # 割れるまで 1 日より遠い → 300 秒ごと、1 日以内 → 60 秒ごと、180 秒以内 → 新しいブロックを待って読む
PROBE_DT = 30 * DAY                                        # 何日先まで時刻を進めて、健全度の下がる速さを測るか
REHEARSE_EVERY = DAY
POLL_SEC, POLL_FOR, STEP_BUDGET_SEC = 3, 20, 24
ASK_GAP, ASK_MAX = 90, 10                                  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限
MAX_CANDIDATES = 3

SESSION = requests.Session()


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


def topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


T_LIQ = topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
T_BORROW = topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)")         # topics[2] = 借り手
STEP = "(address,address,address,uint256,bytes)[]"      # 共有の実行契約の手順：(呼ぶ先, 呼び返す相手, 残高に置き換える通貨, 位置, 中身)
S_RUN = sel("run(" + STEP + ",address,uint256,address[])")
S_FLASH = sel("flashLoan(address,address[],uint256[],bytes)")
S_LIQCALL = sel("liquidationCall(address,address,address,uint256,bool)")
S_APPROVE, S_BALANCE = sel("approve(address,uint256)"), sel("balanceOf(address)")
S_SELL = sel("swapExactTokensForTokensSupportingFeeOnTransferTokens(uint256,uint256,address[],address,uint256)")
S_BUY = sel("swapTokensForExactTokens(uint256,uint256,address[],address,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PAIR, S_RESERVES = sel("getPair(address,address)"), sel("getReserves()")
S_RDATA, S_USERCONF, S_ACCOUNT = sel("getReserveData(address)"), sel("getUserConfiguration(address)"), sel("getUserAccountData(address)")
S_EMODE, S_EMODECAT = sel("getUserEMode(address)"), sel("getEModeCategoryData(uint8)")
S_PRICE, S_NOW = sel("getAssetPrice(address)"), sel("getCurrentBlockTimestamp()")
E_STEP, E_NOPROFIT = sel("StepFailed(uint256,bytes)"), sel("NoProfit(uint256,uint256)")
DEADLINE = 2 ** 40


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


def _extra(override, at):
    """eth_call の 3 つ目・4 つ目の引数。at はブロックの時刻（秒）の上書き（予行と、割れる日の見積もりだけに使う）。"""
    return [override or {}, {"time": hex(at)}] if at else [override] if override else []


def call(to, data, frm=None, override=None, at=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx.update({"from": frm, "gas": hex(SIM_GAS)})
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + _extra(override, at))[2:])


def multicall(calls, at=None):
    """→ [(通ったか, 答え)]。at を渡したら、時刻の上書きが効いたかも確かめる。"""
    body = [(c[0], bytes(c[1])) for c in calls] + ([(MULTICALL3, S_NOW)] if at else [])
    got = list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, body]), at=at))[0])
    if at and (not got[-1][0] or word_int(got[-1][1]) != at):
        raise ValueError("time_override_ignored")
    return got[:len(calls)]


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def unwrap(data):
    """StepFailed(番号, 中身) を内側までほどく → (番号の並び, いちばん内側のバイト列)"""
    path = []
    while data[:4] == E_STEP and len(path) < 6:
        try:
            i, data = decode(["uint256", "bytes"], data[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(i)
    return path, data


def classify_revert(e):
    """試算の取り消し → (理由コード, 細かい名前)。手順：外 0 ＝ Balancer から借りる（中 0 承認・1 清算・2 から売り買い）。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d:
        path, inner = unwrap(bytes.fromhex(d[2:]))
        name = "0x" + inner[:4].hex() if len(inner) >= 4 else "revert_no_data"
        if inner[:4] == bytes.fromhex("08c379a0"):
            try:
                name = decode(["string"], inner[4:])[0][:60]
            except Exception:  # noqa: BLE001
                pass
        if len(path) < 2:
            return "sim_revert_swap", "flash:" + name
        return ("sim_revert_protocol" if path[1] < 2 else "sim_revert_swap"), name
    if "revert" in str(e).lower():
        return "sim_revert_protocol", "revert_no_data"
    return rpc_kind(e), "rpc"


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 取引を作る ----------

def sell_steps(me, legs):
    """legs ＝ [(ルーターの番号, 道, 量)]。最後の 1 つは、残っている全部を売る（量は契約が残高に書き換える）。"""
    out = []
    for i, (r, path, amt) in enumerate(legs):
        last, tok = i == len(legs) - 1, path[0]
        bal = tok if last else ZERO
        out += [(tok, ZERO, bal, 36 if last else 0, S_APPROVE + encode(["address", "uint256"], [ROUTERS[r], amt])),
                (ROUTERS[r], ZERO, bal, 4 if last else 0, S_SELL + encode(["uint256", "uint256", "address[]", "address", "uint256"], [amt, 0, list(path), me, DEADLINE]))]
    return out


def run_data(me, coll, user, amount, legs, min_profit=1):
    """本番で送るのと同じ calldata（共有の実行契約の run）。amount は返す WETH ＝ 借りる額。利益は WPLS。
    途中の通貨は全部 sweep に書く：残れば送る係の閉じ込めの確認に見える（契約の中に黙って残さない）。"""
    r, path = ROUTERS[BUY[0]], list(BUY[1])
    inner = [(WETH, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [POOL, amount])),
             (POOL, ZERO, ZERO, 0, S_LIQCALL + encode(["address", "address", "address", "uint256", "bool"], [coll, WETH, user, amount, False]))]
    inner += sell_steps(me, legs)
    inner += [(WPLS, ZERO, WPLS, 36, S_APPROVE + encode(["address", "uint256"], [r, 0])),
              (r, ZERO, WPLS, 36, S_BUY + encode(["uint256", "uint256", "address[]", "address", "uint256"], [amount, 0, path, me, DEADLINE])),
              (WPLS, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [r, 0]))]
    steps = [(VAULT, VAULT, ZERO, 0, S_FLASH + encode(["address", "address[]", "uint256[]", "bytes"], [me, [WETH], [amount], encode([STEP], [inner])]))]
    sweep = list(dict.fromkeys([coll, WETH] + [t for _r, p, _a in legs for t in p if t != WPLS]))
    return S_RUN + encode([STEP, "address", "uint256", "address[]"], [steps, WPLS, max(1, min_profit), sweep])


def amount_out(x, hops):
    """v2 型の池を順に通したときの受け取り（手数料 0.29%）。hops ＝ [(入れる側の残高, 出る側の残高)]"""
    for a, b in hops:
        x = x * 9_971 * b // (a * 10_000 + x * 9_971) if a and b else 0
    return x


def split(amount, routes):
    """amount を SPLITS に刻み、いちばん多くもらえる道に 1 つずつ割り当てる。routes ＝ [(ルーターの番号, 道, hops)] → [(番号, 道, 量)]（多い順）と見込み"""
    n = min(SPLITS, amount)
    if not n or not routes:
        return [], 0
    alloc, unit = [0] * len(routes), amount // n
    for _ in range(n):
        gain = [amount_out(alloc[i] + unit, r[2]) - amount_out(alloc[i], r[2]) for i, r in enumerate(routes)]
        alloc[gain.index(max(gain))] += unit
    alloc[alloc.index(max(alloc))] += amount - unit * n
    out = sum(amount_out(a, r[2]) for a, r in zip(alloc, routes) if a)
    return sorted([(r[0], r[1], a) for a, r in zip(alloc, routes) if a], key=lambda g: -g[2]), out


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（WPLS の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない（12-18 P69）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


# ---------- 市場と借り手 ----------

def load_market(state, now):
    if state.get("market") and now - state.get("market_t", 0) < MARKET_TTL:
        return
    toks = (WETH, CBETH, WSTETH)
    hops = sorted({(r, *sorted(h)) for rs in list(ROUTES.values()) + [(BUY, USD_PAIR)] for r, p in rs for h in zip(p, p[1:])})
    got = multicall([(POOL, S_RDATA + addr_word(t)) for t in toks] + [(FACTORIES[r], S_PAIR + encode(["address", "address"], [a, b])) for r, a, b in hops]
                    + [(POOL, S_EMODECAT + encode(["uint8"], [1]))])
    res = {}
    for t, (ok, r) in zip(toks, got):
        if not ok or len(r) < 32 * 12:
            if state.get("market"):
                return               # 読み直しだけの失敗なら、前に読んだもので続ける
            raise ValueError("market_config_bad")
        c = word_int(r)
        res[t] = {"a": word_addr(r[256:288]), "s": word_addr(r[288:320]), "v": word_addr(r[320:352]), "id": word_int(r, 7), "rate": word_int(r, 4) / 1e27,
                  "lb": c >> 32 & 0xFFFF, "cat": c >> 168 & 0xFF, "fee": c >> 152 & 0xFFFF, "active": c >> 56 & 1, "paused": c >> 60 & 1}
    pairs = {f"{r}:{a}:{b}": word_addr(x[:32]) for (r, a, b), (ok, x) in zip(hops, got[3:-1]) if ok and len(x) >= 32 and word_addr(x[:32]) != ZERO}
    ok, r = got[-1]
    state.update({"market": res, "pairs": pairs, "emode_lb": word_int(r, 3) if ok and len(r) >= 128 else 0, "market_t": now})


def read_pools(state):
    """→ ({池の印: (小さい番地の側の残高, 大きい側)}, {通貨: 係の値段}, 貸し手の WETH の残高)"""
    ks, ts = list(state["pairs"]), (WETH, CBETH, WSTETH)
    got = multicall([(state["pairs"][k], S_RESERVES) for k in ks] + [(ORACLE, S_PRICE + addr_word(t)) for t in ts] + [(WETH, S_BALANCE + addr_word(VAULT))])
    pools = {k: (word_int(r), word_int(r, 1)) for k, (ok, r) in zip(ks, got) if ok and len(r) >= 64}
    v = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in got[len(ks):]]
    return pools, dict(zip(ts, v)), v[-1]


def hops_of(pools, r, path):
    out = []
    for a, b in zip(path, path[1:]):
        lo, hi = sorted((a, b))
        p = pools.get(f"{r}:{lo}:{hi}")
        if not p or not p[0] or not p[1]:
            return None
        out.append(p if a == lo else p[::-1])
    return out


def pls_usd(pools):
    """PLS のドルの値段：PulseX v1 の WPLS／橋の DAI の池の比。おかしければ 0。"""
    h = hops_of(pools, *USD_PAIR)
    u = h[0][1] / h[0][0] if h else 0.0
    return u if 1e-8 < u < 1 else 0.0


def parse_logs(logs):
    """→ (借り手の集合, 清算 [{block, tx, liquidator, user}])"""
    users, liqs = set(), []
    for lg in logs:
        t = lg.get("topics") or [""]
        if t[0] == T_BORROW and len(t) >= 3:
            users.add("0x" + t[2][-40:].lower())
        elif t[0] == T_LIQ and len(t) >= 4:
            d = bytes.fromhex(lg["data"][2:])
            u = "0x" + t[3][-40:].lower()
            users.add(u)
            liqs.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": u})
    return users, liqs


def scan(state, head, res):
    """新しいログを読む。新しい借り手を名簿に足し、清算を返す。"""
    known = state.setdefault("known", {})
    for u in BORROWERS:
        known.setdefault(u, 1)
    tip = max(0, head - LOG_LAG)
    state.setdefault("fwd", SEED_TO)
    if tip - state["fwd"] > FWD_MAX_LAG:
        state["fwd"] = tip - FWD_START
        state["scan_jumped"] = state.get("scan_jumped", 0) + 1
    fresh = []
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            users, liqs = parse_logs(rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL, "topics": [[T_LIQ, T_BORROW]]}], 30) or [])
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for u in users:
            if len(known) < MAX_BORROWERS:
                known.setdefault(u, 1)
        fresh += liqs
        state["fwd"] = to + 1
    return fresh


def read_accounts(users, at=None):
    """→ {借り手: (担保, 借金, 健全度)}（係の値段、8 桁）"""
    got = multicall([(POOL, S_ACCOUNT + addr_word(u)) for u in users], at)
    return {u: (word_int(r, 0), word_int(r, 1), word_int(r, 5) / 1e18) for u, (ok, r) in zip(users, got) if ok and len(r) >= 192}


def crossing(state, acct, now_ts, res):
    """健全度が 1 を割るまでの日数 [(日数, 借り手)]（近い順）。時刻を PROBE_DT 進めて読んだ健全度との差から求める。"""
    live = [u for u, (_c, d, h) in acct.items() if d >= MIN_DEBT and h >= 1]
    if not live:
        return []
    try:
        later = read_accounts(live, now_ts + PROBE_DT)
        res["clock"] = "time_override"
    except (ValueError, RpcError):                  # 時刻の上書きに答えないノード：利率から見積もる
        rate = state["market"][WETH]["rate"]
        later = {u: (0, 0, acct[u][2] * (1 - rate * PROBE_DT / (365 * DAY))) for u in live}
        res["clock"] = "rate"
    out = []
    for u in live:
        h0, h1 = acct[u][2], later.get(u, (0, 0, 9))[2]
        if 0 < h1 < h0:          # 借金は利息で一定の割合ずつ増えるので、対数でのばす（まっすぐのばすと、遠い人ほど早く見積もる）
            out.append((math.log(h0) / math.log(h0 / h1) * PROBE_DT / DAY, u))
    return sorted(out)


def positions_of(state, user, at=None):
    """→ (担保 {通貨: 量}, WETH の借金, emode)。担保は、使う印のある cbETH・wstETH だけ。"""
    m = state["market"]
    got = multicall([(m[CBETH]["a"], S_BALANCE + addr_word(user)), (m[WSTETH]["a"], S_BALANCE + addr_word(user)), (m[WETH]["v"], S_BALANCE + addr_word(user)),
                     (m[WETH]["s"], S_BALANCE + addr_word(user)), (POOL, S_USERCONF + addr_word(user)), (POOL, S_EMODE + addr_word(user))], at)
    v = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in got]
    colls = {t: b for t, b in ((CBETH, v[0]), (WSTETH, v[1])) if b and v[4] >> (2 * m[t]["id"] + 1) & 1 and m[t]["active"] and not m[t]["paused"]}
    return colls, v[2] + v[3], v[5]


# ---------- 試算 ----------

def plans(state, prices, colls, debt, emode, hf):
    """担保ごとの {coll, amount（返す WETH）, got（受け取る担保の見込み）}。"""
    out = []
    for c, have in colls.items():
        m = state["market"][c]
        lb = state["emode_lb"] if emode == 1 and m["cat"] == 1 and state["emode_lb"] else m["lb"]
        if not prices.get(c) or not prices.get(WETH) or lb < 10_000:
            continue
        amt = debt if hf < FULL_CLOSE_HF else debt // 2
        amt = min(amt, have * 10_000 // lb * prices[c] // prices[WETH] * 999 // 1000)     # 担保で足りる額まで（足りないと、借りた WETH が余って残る）
        base = amt * prices[WETH] // prices[c]
        bonus = base * lb // 10_000 - base
        if amt > 0:
            out.append({"coll": c, "amount": amt, "got": base + bonus - bonus * m["fee"] // 10_000})
    return out


def simulate(state, pools, user, plan, reverts, at=None):
    """本番と同じ取引を eth_call する。→ {…, legs, profit}（WPLS の量）か None。返す WETH は 1 枚 ＝ 1 PLS なので、いつも返せる最大の額で 1 回だけ試す。"""
    routes = [(r, p, h) for r, p in ROUTES[plan["coll"]] for h in [hops_of(pools, r, p)] if h]
    legs, expect = split(plan["got"], routes)
    if not legs or not expect:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    # 最低利益をわざと大きくして呼び、NoProfit に出る額を利益として読む（取り消しなので状態は変わらない）
    try:
        call(DRY_ADDR, run_data(DRY_ADDR, plan["coll"], user, plan["amount"], legs, 2 ** 200), frm=DRY_OWNER, override={DRY_ADDR: {"code": RUNTIME}}, at=at)
    except Exception as e:  # noqa: BLE001
        data = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
        if data[:4] == E_NOPROFIT:
            return {**plan, "legs": legs, "expect": expect, "profit": word_int(data[4:])}
        reverts.append(classify_revert(e))
    return None


def best_of(state, pools, prices, user, hf, reverts, at=None):
    best = None
    for p in plans(state, prices, *positions_of(state, user, at), hf):
        b = simulate(state, pools, user, p, reverts, at)
        if b and (best is None or b["profit"] > best["profit"]):
            best = b
    return best


def gas_of(b, user, at=None):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(DRY_ADDR, b["coll"], user, b["amount"], b["legs"]).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest"] + _extra({DRY_ADDR: {"code": RUNTIME}}, at)), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


def judge_races(state, fresh, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、知っていたのにできていなかった → lost_race。"""
    cum, eps = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0}), state.setdefault("episodes", {})
    for lq in fresh:
        ep = eps.pop(lq["user"], None)
        k = "won_race" if ep and ep["block"] < lq["block"] else "lost_race" if ep or lq["user"] in BORROWERS else "unknown"
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        state["race_last"] = (state.get("race_last", []) + [{**lq, "result": k, "our_block": (ep or {}).get("block"), "our_net_usd": (ep or {}).get("net_usd")}])[-10:]


def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで。"""
    asked = state.setdefault("asked", {})
    for u in [u for u in asked if u not in eps]:
        asked.pop(u)
    t, n = asked.get(user, (0, 0))
    if n >= ASK_MAX or now - t < ASK_GAP:
        return False
    asked[user] = [int(now), n + 1]
    return True


def look(state, res, head, acct, pools, prices, usd, gas_price):
    """割れている人を試算し、ガスの後がプラスなら数えて依頼を出す。"""
    eps, now = state.setdefault("episodes", {}), time.time()
    bad = sorted(((d, u, h) for u, (_c, d, h) in acct.items() if h < 1 and d >= MIN_DEBT), reverse=True)
    names = {u for _d, u, _h in bad}
    for u in [u for u in eps if u not in names and head - eps[u]["block"] > 200]:
        eps.pop(u)               # 取られた時の見比べに使うので、割れていない状態になっても約 30 分は残す
    res["unhealthy_accounts"] = len(bad)
    for _d, user, hf in bad[:MAX_CANDIDATES]:
        res["opportunities"] += 1
        reverts = []
        try:
            best = best_of(state, pools, prices, user, hf, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            res["revert_detail"][name] = res["revert_detail"].get(name, 0) + 1
        c = {"user": user, "hf": round(hf, 6), "block": head}
        if best is None:
            c["result"] = reverts[0][0] if reverts else "unsupported_asset"       # 担保が cbETH・wstETH でない、または借金が WETH でない人
            fail(res, c["result"])
            res["candidates"].append(c)
            continue
        gas, src = gas_of(best, user)
        cost = gas * gas_price
        net = (best["profit"] - cost) * usd / E18
        c.update({"result": "sim_ok" if net > 0 else "sim_negative", "coll": best["coll"], "amount": str(best["amount"]), "profit_pls": round(best["profit"] / E18),
                  "gas": gas, "gas_src": src, "gas_usd": round(cost * usd / E18, 4), "net_usd": round(net, 4)})
        res["candidates"].append(c)
        if net <= 0:
            fail(res, "sim_negative")
            continue
        me = executor()
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "net_usd": round(net, 4)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if me is None:           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
            res["no_executor"] = 1
        elif ask_ok(state, eps, user, now):
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル", "data": "0x" + run_data(
                me, best["coll"], user, best["amount"], best["legs"], min_profit_floor(best["profit"], best["profit"] * usd / E18, cost * usd / E18)).hex()})
    if not bad:
        fail(res, "no_opportunity")


def rehearse(state, near, now_ts, pools, prices, usd, gas_price):
    """予行：いちばん近い人が割れた 1 時間後まで時刻だけ進め、本番と同じ取引を最後まで動かす。機会にも純益にも数えない。"""
    days, user = near[0]
    old = state.get("rehearsal") or {}
    if old.get("user") == user and now_ts - old.get("t", 0) < REHEARSE_EVERY:
        return
    at, reverts = int(now_ts + days * DAY * 1.002 + 3600), []
    out = {"user": user, "t": now_ts, "at": at, "days": round(days, 2)}
    try:
        hf = read_accounts([user], at)[user][2]
        out["hf_then"] = round(hf, 6)
        b = best_of(state, pools, prices, user, hf, reverts, at)
        if b:
            gas, src = gas_of(b, user, at)
            out.update({"result": "ok", "coll": b["coll"], "repay_weth": round(b["amount"] / E18, 4), "profit_pls": round(b["profit"] / E18), "profit_usd": round(b["profit"] * usd / E18, 4),
                        "expect_pls": round(b["expect"] / E18), "gas": gas, "gas_src": src, "gas_pls": round(gas * gas_price / E18), "legs": len(b["legs"])})
        else:
            out["result"] = ":".join(reverts[0]) if reverts else "unsupported_asset"
    except Exception as e:  # noqa: BLE001
        out["result"] = (type(e).__name__ + ": " + str(e))[:120]
    state["rehearsal"] = out


def wait_for(near, bad):
    """次に読むまでの秒数。0 ＝ 毎回読む。"""
    if bad or (near and near[0][0] * DAY < 3600):
        return 0
    return WAIT_DAY if near and near[0][0] < 1 else WAIT_FAR


def _step(state, res):
    t0 = time.time()
    if state.get("next", 0) > t0 + 5:                # 遠い間は読まない。前に読んだまとめだけを返す
        res.update(state.get("summary", {}))
        res["waiting_sec"] = round(state["next"] - t0)
        return
    state["next"] = t0 + WAIT_DAY                    # 途中で失敗したら 60 秒後にやり直す
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "プールの資産が読めない")
        res["errors"] += 1
        return
    judge_races(state, scan(state, head, res), res)
    users = list(state["known"])
    polls, near = 0, []
    while True:
        ts = int(rpc("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        acct, (pools, prices, cash) = read_accounts(users), read_pools(state)
        usd, gas_price = pls_usd(pools), int(rpc("eth_gasPrice", []), 16)
        if usd <= 0:
            fail(res, "price_unreliable", "WPLS／橋の DAI の池が読めない")
            break
        look(state, res, head, acct, pools, prices, usd, gas_price)
        polls += 1
        if res.get("intents"):                       # 依頼が出た回は、測るより先に返す
            break
        near = crossing(state, acct, ts, res)
        if near and polls == 1:
            rehearse(state, near, ts, pools, prices, usd, gas_price)
        if not near or near[0][0] * DAY > NEAR_SEC:
            break
        new = head                                   # もうすぐ割れる：新しいブロックを待って読み直す
        while new <= head and time.time() - t0 < POLL_FOR:
            time.sleep(POLL_SEC)
            new = int(rpc("eth_blockNumber", []), 16)
        if new <= head or time.time() - t0 > STEP_BUDGET_SEC:
            break
        head = new
    if usd > 0:
        state["next"] = time.time() + wait_for(near, res.get("unhealthy_accounts"))
        state["summary"] = {"known": len(users), "read": len(acct), "with_debt": sum(1 for v in acct.values() if v[1] >= MIN_DEBT), "pls_usd": usd, "vault_weth": round(cash / E18),
                            "nearest": [{"user": u, "days": round(d, 2), "hf": round(acct[u][2], 7)} for d, u in near[:5]], "clock": res.get("clock"),
                            "rehearsal": state.get("rehearsal")}
        res.update(state["summary"])
        if not cash:
            fail(res, "lender_empty", "Balancer の写しに WETH が無い")
    res.update({"head": head, "polls": polls, "race_cum": state.get("race_cum"), "race_last": state.get("race_last", [])[-3:],
                "scan": {"fwd": state.get("fwd"), "jumped": state.get("scan_jumped", 0)}, "candidates": res["candidates"][-5:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "revert_detail": {}, "candidates": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e) if isinstance(e, (RpcError, requests.RequestException)) else "internal", (type(e).__name__ + ": " + str(e))[:160])
        res["errors"] += 0 if isinstance(e, (RpcError, requests.RequestException)) else 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。テストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"

