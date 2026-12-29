"""fb_liq_aave3_megaeth：MegaETH（chainId 4326）の Aave v3（Pool 0x7e324abc5de01d112afc03a584966ff199741c28）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：稼ぎ手 earner-pc（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
earner.md の優先順 0e：型 × チェーンの表の「Aave V3｜MegaETH｜185 万ドル｜無し」を埋めた。

期待値：ほぼ 0（月に 0〜数ドル）。1 件 0.05〜約 10 ドルで、12-04〜12-05 の約 2 日に 19 件（ブロック 33,679,118〜35,300,000 の約 19 日は 0 件）。ただし**大口は割れた次のブロックで取られていて、30 秒ごとの見張りでは勝てない見込み**（下の「速さ」）。取れるのは取り残しだけ。
うまくいっている印：reserves が 9、accounts_known が増え、hot・nearest・debt_total_usd が出る。清算が出た日に sim_positive_step が 1 以上。
だめな印：fail_kind に market_config_bad・rpc_range・rpc_denied が毎回。割れた人が居るのに sim_revert_route・sim_revert_swap だけ。race_cum が lost_race だけ。
待っている出来事：WETH・wstETH・BTC.b の値下がり。最後に起きた清算：2026-12-05 22:08 JST ごろ、ブロック 33,679,117（取引 0xa7cace26…）。次は値下がりの日。一度きり：いいえ。

まねた相手（LiquidationCall のログ 33,300,000〜35,300,000 と受領書を 12-24 19:35 に公開ノードで読んだ）：
  契約 0x6e0628add8f34f06795472d6f4ba9b8f42f09204（19 件のうち 9 件。関数 0xa17922e2）
    0x85dee278680400386695836115cc09ec44d581162254f7ac13c9b0b90caab05e（ブロック 33627405。391.34 USDm を返済 → 0.28682 WETH を受け取る → Uniswap v3 の WETH/USDm 0.3% のプール 0x587f6eea に 0.28123 を売って返す → 残り 0.005583 WETH、ガス 0.0000317 ETH）
    0x89e0811677ea3dcff0b1b527e28d1668ef865e7334dcfa2fc41af40066d220da（33627345、残り 0.006572 WETH）、0x0027812a4a3fc27b1ceae6a9f00c99d8072decb1c1f8d100203075326126910f（33503052、残り 0.005268 WETH）
  契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（1 ドル級の小口 5 件。0xa7cace266b18a2b3b01b00b1287b12930b9cbd4c86d9c5daaa927ad93670c38f は残り 0.049 USDm）
  契約 0x91203beca298378f6c4892bff3441314371ecbb7（33676984、残り 4.05 USDm）
**速さ**（12-24 19:50 までに、健全度を 1 ブロックずつ読んだ）：借り手 0x6c423f52… の 33627345・405・435・525・33676984 の 5 件は、どれも 2 つ前のブロックでは健全、1 つ前で割れ、次のブロック（約 1 秒後）で取られた。33503052 は 1 つ前でも健全（同じブロックで取られた）。
**再現**（この単位の simulate を 1 つ前のブロックで流した。ガスの前・未実現・取り合いは入っていない）：33627404 で +8.08 ドル（229.4 USDm を返す。相手は 391.3 を返して約 7.6 ドル）、33627344 で +9.56 ドル（262.6 USDm）。
**取り残しの例**：同じ借り手は 33678400 ごろ〜33681000（40 分以上）割れたままだった。借金がちょうど 1,000 ドルで、一部だけ返すと残りが 1,000 ドル未満になり断られる（0xb629b0e4 ＝ MustNotLeaveDust）。全部返すと売り場が浅くて返す額に届かず、この単位の試算も取り消し＝だれも取れなかった。
12-24 19:33 に読んだ中身：借入 約 184 万ドル（USDm 168 万・WETH 8.3 万・USDe 7.5 万）。担保になるのは WETH・wstETH・BTC.b（ドルの担保は E-Mode だけ）。
売り場（残高）：WETH/USDm 0.3%（0x587f6eea：11.7 WETH・8,084 USDm）、別の工場の WETH/USDm 0.3%（1.1 WETH・444 USDm）と 0.05%（0.15・228）、USDT0/USDm 0.01%（3.2 万・2.6 万）。wstETH・BTC.b の売り場はほぼ無い＝1 回に数百〜数千ドルまで。
借り先は清算する Pool 自身のフラッシュ（手数料 0.05%）。利益は USDm のままだと送る係の「換金できるお金」に無いので、同じ取引で WETH に替える。

**本番は共有の実行契約**（live/shared/Executor.sol、審査済み）を使う。自分の契約は置かない。この単位が作るのは手順だけ（run_data）：
  借りる → liquidationCall → 担保を Uniswap v3 型のプールで売る → 返す → 残り（利益）を送る係の「換金できるお金」に替える。利益が minProfit に届かなければ全部取り消し。
やること（1 回 = 30 秒ごと）：資産・オラクルを読む → Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側＋古い側へさかのぼる）→ 全員は順に、割れそうな人は毎回
  getUserAccountData で読む → 割れていれば本番と同じ取引を eth_call（最低利益をわざと大きくし、NoProfit に出る額を読む）→ ガスを引いてプラスなら数え、依頼を 1 回出す →
  他人の清算と見比べて won_race / lost_race / unknown を数える。
土台は bots/fb_liq_aave3_plasma（借り手の読み・道探し・見比べは同じ）。割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。
未確認：サーバーの中継（paper/megaeth）が通るか・ログの幅・1 回の時間、MegaETH の送る口座に ETH があるか（共有の契約を置くのに要る。入金はオーナーだけ）。測ったものは notes/fb/2026-12-24-1955-neverland-megaeth.md。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_megaeth"
CHAIN = "megaeth"
RELAY = "http://127.0.0.1:8545/paper/megaeth"

# ---------- 市場ごとの設定（2026-12-24 19:32〜19:50 に tools/rpc_quick.py で読んで確かめた。起動のたびにオンチェーンでも確かめる） ----------
POOL = "0x7e324abc5de01d112afc03a584966ff199741c28"       # Aave v3（MegaETH）の Pool。getReservesList() が 9 資産、provider 0x46dcd5f4…、FLASHLOAN_PREMIUM_TOTAL ＝ 5
EARNERS = ("0x6e0628add8f34f06795472d6f4ba9b8f42f09204", "0xa8fcef0f8959befccd10060df57e51fad3fb44cc", "0x91203beca298378f6c4892bff3441314371ecbb7",
           "0xe50a01fc2d5cfd2ceb9cce11993fdec4848aa0a0", "0x429b6057c76da68c7d6e6143dad7fb1dfa992ec9", "0x4d2fc167aba95e2e66d97ce66cd7cc13bd3c112f")   # この Pool の LiquidationCall の liquidator（12-04〜12-05 の 19 件）
EVIDENCE_TX = "0x85dee278680400386695836115cc09ec44d581162254f7ac13c9b0b90caab05e"
WNATIVE = "0x4200000000000000000000000000000000000006"    # WETH（18 桁。ガスの通貨の ETH と同じ値段）
WETH = WNATIVE
USDC = "0xfafddbb3fc7688494971a79cc65dca3ef82079e7"       # USDm（MegaUSD、18 桁）。この市場の中心の安定通貨なので、型の「USDC」の役に置く
USDT = "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"       # USDT0（6 桁）
EVIDENCE_ASSETS = (WETH, USDC)                            # 相手の例の担保・借入（WETH・USDm）
SEED_USERS = ("0x6c423f52fc9003e50e5b51667dacd0799bf1f2f8",)   # 12-04〜12-05 に 9 回清算された借り手
ZERO = "0x" + "0" * 40
MORPHO = ZERO                                             # 使わない（Pool 自身のフラッシュが 0.05% で足りる）
POOL_LENDS = True                                         # 清算する Pool から借りられるか（Aave v3 型は flashLoanSimple がある）
EVIDENCE_POOLS = ("0x587f6eeafc7ad567e96ed1b62775fa6402164b22",      # 相手が売ったプール：WETH/USDm 0.3%
                  "0x4b183a49963f98b3c8ffb4a7e9248defc278cd95",      # 別の工場の WETH/USDm 0.05%（0xa8fcef0f が売った）
                  "0x6c8e5d463a2473b1a8bcd87e1cea2724203a1d8f")      # USDT0/USDm 0.01%
EVIDENCE_V2_POOLS = ()
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS
CASH_OUT = WETH                                           # 利益を受け取る通貨。借入がこれ以外なら、同じ取引の中でこれに替える
CASH_DEC = 18
NO_EXIT = (WETH,)                                         # 借入がこれなら替えない
MAX_EXITS = 3
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
MIDS = (WETH, USDC, USDT)                                 # 2 段の道の中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ("0x68b34591f662508076927803c567cc8006988a09", "0x1201eb5081eabc99b23dd952c1bfa5ea090d8779")   # 上のプールの factory()（どちらも getPool(a,b,uint24)）
V3_FEES = (100, 500, 3000, 10000)
CL_FACTORY = ZERO
SYNC_FACTORY = ZERO
CL_TICKS = ()
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0
NATIVE_MIN_USD = 100         # ETH がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.001           # 受領書の費用は gasUsed × ガス価格（約 0.04 ドル）。別の欄は見えなかったが念のため 0.001 ドルを引く
LOG_CHUNK = 50_000           # 公開ノードは 10 万ブロックを 1 回で返した。中継では未確認（断られたら半分にする）
BACK_MAX = 36_000_000        # さかのぼる上限（チェーンの始まりまで）

SIM_GAS = 10_000_000         # 試算のガス上限（相手の清算は 105 万〜131 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2ae"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（eth_call の from に使うだけ。RUNTIME の owner と同じ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 500
CHUNK_UP_OK = 40          # 古い側がこの回数続けて読めたら、縮んだ幅を 2 倍に戻す（12-25：fb_liq_aave3_main_eth で断り 3 回のあと 2,000 → 250 に縮んだまま、さかのぼりが 8 分の 1 の速さだった。P139 の写し）
SLOW_UP_OK = 4            # 時間切れで縮んだ時は、この回数で 2 倍に戻す（12-25：混雑の時間切れでも 40 回待つと、Ethereum で 2,000 → 500 に縮んだまま戻れなかった）
BACK_TIMEOUT = 10         # さかのぼりの 1 回の待ち（30 秒の時間切れの間、割れた人を見られない。時間切れでも幅を縮める）
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 3
BACK_CHUNKS = 8           # 古い側：1 回に最大 40 万ブロック（公開ノードなら 1 時間ほどで始まりまで読める見込み）
FWD_START = 20_000
FWD_MAX_LAG = 200_000     # 新しい側がこれより遅れたら先頭近くへ飛ばす
MAX_BORROWERS = 12000     # 毎回読むのは割れそうな人（hot）だけ。全員は少しずつ順に読む
MC_CHUNK = 100
SWEEP_CHUNKS = 6           # 1 回に順に読む人数 ÷ MC_CHUNK（12,000 人なら約 10 分で 1 周）
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 400
HOT_MIN_USD = 50.0         # これより小さい借金の人は毎回の枠に入れない
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 8
# 返済額（借入に対する割合）。相手のプール（USDC 約 13 万ドル）は浅く、12-05 の最適は借金の 1〜5% が多い（小さい借金は全部）
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80), (1, 160))
REFINE = ((3, 2), (3, 4))  # いちばん良い大きさの前後
PROBE = (1, 20)            # 道を比べるときの大きさ
PROBE2 = (1, 160)
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（相手の例は返済 2〜9.4 ドルで +0.02〜0.40 ドル）
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の重い回に回す
# 前もって集めた借り手は無い（0 人）。単位が自分でさかのぼる。SEED_FROM〜SEED_TO は「読み終わっている範囲」で、0 は「無し」
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = ""
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 25         # 売り場の値段が戻った瞬間に利益が出るので、次の回にはもう一度試す
STUCK_AFTER, STUCK_SKIP_SEC, STUCK_SMALL_USD = 3, 1800, 10      # 同じ理由だけで続けて断られた回数 → 機会に数えない。借金がこの額（ドル）未満なら、この秒だけ試算も休む
GAS_FALLBACK = 1_200_000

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
STEP = "(address,address,address,uint256,bytes)[]"      # 共有の実行契約の手順：(呼ぶ先, 呼び返す相手, 残高に置き換える通貨, 位置, 中身)
S_RUN = sel("run(" + STEP + ",address,uint256,address[])")
S_FLASH = sel("flashLoanSimple(address,address,uint256,bytes,uint16)")
S_MFLASH = sel("flashLoan(address,uint256,bytes)")
S_LIQCALL = sel("liquidationCall(address,address,address,uint256,bool)")
S_APPROVE = sel("approve(address,uint256)")
S_SWAP = sel("swap(address,bool,int256,uint160,bytes)")
E_STEP, E_NOPROFIT = sel("StepFailed(uint256,bytes)"), sel("NoProfit(uint256,uint256)")
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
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
S_CLPOOL = sel("getPool(address,address,int24)")
S_PAIR = sel("getPair(address,address)")
S_SYNCPOOL, S_RESERVES2 = sel("getPool(address,address)"), sel("getReserves()")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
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


# ---------- 12-25：1 回の読み取りと試算を同じブロックに固定し、待ちを残り時間までにする（notes/fb/2026-12-25-mantle-agni-feedback.md の直しの写し） ----------
PIN = {"block": None, "until": None, "read": set(), "lost": 0}      # 1 回の間だけ：読むブロック・待ってよい時刻・健全度を読めた借り手
NO_STATE = ("no available upstreams", "header not found", "missing trie", "state not available", "state is not available", "unknown block", "block not found",
            "historical state", "latest consensus block", "beyond current head", "greater than latest", "after last accepted", "unfinalized",
            "block does not exist", "could not find block", "block is out of range", "future block")      # 固定したブロックをまだ（もう）持っていないノードの返事
PIN_GRACE_SEC = 24           # STEP_BUDGET_SEC を過ぎても待つのはここまで（試算の 14 秒と、重い回の読み取りの分）


def rpc(method, params, timeout=20):
    if PIN["until"] is not None:
        left = PIN["until"] - time.time()
        if left <= 0.2:
            raise requests.exceptions.ReadTimeout("timed out: この回の持ち時間が終わった")
        timeout = min(timeout, left)
    if PIN["block"] and method in ("eth_call", "eth_estimateGas") and len(params) > 1 and params[1] == "latest":
        for again in (0, 1):
            try:
                return _rpc_send(method, [params[0], PIN["block"], *params[2:]], timeout)
            except RpcError as e:
                if not any(x in str(e).lower() for x in NO_STATE):
                    raise
                if not again:
                    time.sleep(0.3)
        PIN["block"], PIN["lost"] = None, PIN["lost"] + 1      # そのブロックの状態を持つノードが無い → この回の残りは今までどおり最新で読む
    return _rpc_send(method, params, timeout)


def _rpc_send(method, params, timeout=20):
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


def call(to, data, frm=None, override=None, block="latest"):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx.update({"from": frm, "gas": hex(SIM_GAS)})
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []))[2:])


def _mc_part(part, block):
    try:
        return list(decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), block=block))[0])
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m):      # 重すぎたら半分に割る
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
    """試算の取り消し → (理由コード, 細かい名前)。手順：外 0 ＝ 借りる（中 0 承認・1 清算・2 から売る）、外 1 から ＝ 利益を替える。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d:
        path, inner = unwrap(bytes.fromhex(d[2:]))
        name = "0x" + inner[:4].hex() if len(inner) >= 4 else "revert_no_data"
        if not path:
            return "sim_revert_protocol", name
        if len(path) == 1 and path[0] == 0:
            return "sim_revert_swap", "repay_short:" + name       # 売った額が返す額に足りない（貸し手が引き落とせない）
        if len(path) == 1 or path[1] >= 2:
            return "sim_revert_swap", name
        return "sim_revert_protocol", name
    if "revert" in str(e).lower():
        return "sim_revert_protocol", "revert_no_data"
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """共有の実行契約（live/shared/Executor.sol）を仮のアドレスに置く state override。"""
    return {DRY_ADDR: {"code": RUNTIME}}


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def swap_step(me, pool, tin, tout):
    """Uniswap v3 型のプールで、契約が今持つ tin を全部 tout に替える手順（量は契約が残高に書き換える。pos 68 ＝ 3 つ目の引数）。"""
    zf = int(tin, 16) < int(tout, 16)
    return (pool, pool, tin, 68, S_SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, zf, 0, SQRT_MIN if zf else SQRT_MAX, b""]))


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（受け取る通貨の量。利益の道があれば USDC、無ければ借りた通貨）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def run_data(me, lender, coll, debt, user, amount, route, min_profit=1, exit=()):
    """本番で送るのと同じ calldata（共有の実行契約の run）。route は [(pool, 種類, tokenOut), ...]（担保 → 借入）、exit は利益の道（借入 → CASH_OUT）。
    借りる → 承認 → liquidationCall → 担保を全部売る → 貸し手が元本と手数料を引き落とす → 残りを CASH_OUT に替える。
    途中の通貨は全部 sweep に書く：残れば送る係の閉じ込めの確認に見える（契約の中に黙って残さない）。"""
    inner, cur, seen = [(debt, ZERO, ZERO, 0, S_APPROVE + encode(["address", "uint256"], [POOL, amount])),
                        (POOL, ZERO, ZERO, 0, S_LIQCALL + encode(["address", "address", "address", "uint256", "bool"], [coll, debt, user, amount, False]))], coll, [coll]
    for pool, _k, out in route:
        inner.append(swap_step(me, pool, cur, out))
        cur = out
        seen.append(out)
    if lender == POOL:
        steps = [(POOL, POOL, ZERO, 0, S_FLASH + encode(["address", "address", "uint256", "bytes", "uint16"], [me, debt, amount, encode([STEP], [inner]), 0]))]
    else:
        steps = [(lender, lender, ZERO, 0, S_MFLASH + encode(["address", "uint256", "bytes"], [debt, amount, encode(["address", STEP], [debt, inner])]))]
    cur = debt
    for pool, _k, out in exit:
        steps.append(swap_step(me, pool, cur, out))
        cur = out
        seen.append(out)
    sweep = [t for t in dict.fromkeys(x.lower() for x in seen + [debt]) if t != cur.lower()]
    return S_RUN + encode([STEP, "address", "uint256", "address[]"], [steps, cur, max(1, min_profit), sweep])


def lender_for(debt, amount, cash):
    """借り先：Morpho に足りる残高があればそちら（手数料 0）、無ければ清算するプール自身。"""
    return MORPHO if MORPHO != ZERO and cash >= amount else POOL


def exits_for(state, debt, now):
    """利益の道の候補（借入の資産 → CASH_OUT、2 段まで）。借入が NO_EXIT なら [[]]（替えない）。見つからなければ []。"""
    if debt.lower() in NO_EXIT:
        return [[]]
    return [r for r in routes_for(state, debt, CASH_OUT, now) if 1 <= len(r) <= 2][:MAX_EXITS]


def paid_usd(profit, best, pair, prices, unit, base_usd):
    """試算の利益をドルにする。CASH_OUT で受け取るときはその値段、替えないときは借入の通貨の値段。"""
    if best["paid"] == pair["debt"]:
        return value_usd(profit, pair["debt_dec"], prices.get(pair["debt"], 0), unit, base_usd)
    return value_usd(profit, CASH_DEC, prices.get(CASH_OUT, 0), unit, base_usd)      # 値段が読めなければ 0（プラスに数えない）


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd, exclude=None):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0 and p["asset"] != exclude]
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
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 4) for p in EVIDENCE_V2_POOLS]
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
    for t in CL_TICKS if CL_FACTORY != ZERO else ():
        out.append((CL_FACTORY, S_CLPOOL + ab + encode(["int24"], [t]), 0))
    if SYNC_FACTORY != ZERO:
        out.append((SYNC_FACTORY, S_SYNCPOOL + ab, 4))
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
        # SyncSwap の通貨は共通の Vault にあるので、プールの残高でなく getReserves() で深さを見る
        bal = multicall([(p, S_RESERVES2) if k == 4 else (b, S_BALANCE + addr_word(p)) for p, k in out])
        at = [int(k == 4 and b.lower() > a.lower()) for _, k in out]
        depth = [word_int(r, i) if ok and len(r) >= 32 * (i + 1) else 0 for (ok, r), i in zip(bal, at)]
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
    if coll.lower() != WNATIVE and debt.lower() not in (WNATIVE, USDC):      # 3 段（担保 → WNATIVE → USDC の役 → 借入）
        a1, a2, a3 = direct_pools(coll, WNATIVE, venues), direct_pools(WNATIVE, USDC, venues), direct_pools(USDC, debt, venues)
        if a1 and a2 and a3:
            routes.insert(0, [[*a1[0], WNATIVE], [*a2[0], USDC], [*a3[0], debt]])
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


def read_prices(state, block="latest"):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra], block)
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets + extra, res)}


def get_logs(frm, to, timeout=30):
    """topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。"""
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL}], timeout) or []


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


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（SEED_TO まで）はさかのぼらない。"""
    n = len(SEED_HEX)
    if state.get("seed_n") == n:
        return
    for u in SEED_HEX.split():
        known.setdefault("0x" + u, 0)
    if 0 < SEED_FROM <= state["back_floor"] <= SEED_TO:
        state["back_floor"] = SEED_TO
    state["seed_n"] = n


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
    if tip - state["fwd"] > FWD_MAX_LAG:
        state["scan_jumped"] = state.get("scan_jumped", 0) + 1
        state["fwd"] = tip - FWD_START
    apply_seed(state, known)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)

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
    back_t = time.time()
    for _ in range(BACK_CHUNKS):
        if time.time() - back_t > HEAVY_BUDGET_SEC:
            break
        to = state["back"] - 1
        width = max(MIN_CHUNK, min(LOG_CHUNK, state.get("back_chunk", LOG_CHUNK)))
        frm = max(state["back_floor"], to - width + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to, BACK_TIMEOUT))
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs_back:" + str(e)[:120])
            if k == "rpc_range" or "timed out" in str(e).lower():
                state["back_chunk"], state["back_ok"], state["back_up"] = max(MIN_CHUNK, width // 2), 0, CHUNK_UP_OK if k == "rpc_range" else SLOW_UP_OK
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        state["back_ok"] = state.get("back_ok", 0) + 1
        if state["back_ok"] >= state.get("back_up", SLOW_UP_OK) and width < LOG_CHUNK:
            state["back_chunk"], state["back_ok"] = min(LOG_CHUNK, width * 2), 0
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def read_accounts(state, bs):
    """getUserAccountData → {addr: (借金（ドル・8 桁の目盛りで割った値）, hf)}。借金が無い人は None。"""
    out = {}
    for b, (ok, ret) in zip(bs, multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            out[b] = (debt / state["unit"], hf / 1e18) if debt > 0 else None
    return out


def _read(got):
    """この回に健全度を読めた借り手を覚える（読めなかった人の古い値を、今の値として使わないため）。"""
    PIN["read"].update(got)
    return got


def unhealthy(state, res):
    """healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。
    全員は順に少しずつ読み、割れそうな人（hot）だけを毎回読む（借り手が多いので、全員を毎回は読めない）。"""
    known, seen = state.setdefault("borrowers", {}), state.setdefault("acct", {})
    for b in [b for b in seen if b not in known]:
        seen.pop(b)
    n = SWEEP_CHUNKS * MC_CHUNK
    todo = [b for b in known if b not in seen][:n]              # まだ読んでいない人が先
    if len(todo) < n and seen:
        ks, at = list(seen), state.get("sweep_at", 0) % len(seen)
        more = ks[at:at + n - len(todo)]
        state["sweep_at"] = at + len(more)
        todo += more
    hot = sorted((b for b, v in seen.items() if v and v[0] >= HOT_MIN_USD and v[1] < HOT_HF), key=lambda b: seen[b][1])[:HOT_N]
    try:
        seen.update(_read(read_accounts(state, list(dict.fromkeys(hot + todo)))))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        seen.update(_read(read_accounts(state, hot[:MC_CHUNK])))       # 重いときも、いちばん割れそうな人だけは読む
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "debt_total_usd": round(sum(v[0] for v in live.values())),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near]})
    fresh = PIN["read"]             # この回に読めた人だけ（読めなかった人の古い健全度は使わない）
    return sorted(((b, v[0], int(v[1] * 1e18)) for b, v in live.items() if b in fresh and 0 < v[1] < 1), key=lambda x: -x[1])


def positions_of(state, user, block="latest"):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    calls.append((POOL, S_USERCONF + addr_word(user)))
    res = multicall(calls, block)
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


def simulate(state, user, pair, now, deadline, reverts, block="latest"):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = dry_override()
    exits = exits_for(state, pair["debt"], now)      # 利益の道。無ければ替えずに試算する（その機会の依頼は出さない）
    paid = CASH_OUT if exits and exits[0] else pair["debt"]
    cash = 0
    if MORPHO != ZERO:
        for _ in range(2):     # 12-27：読めない回をそのまま残高 0 とみなしていた。1 回だけ聞き直す
            (ok, r), = multicall([(pair["debt"], S_BALANCE + addr_word(MORPHO))], block)
            if ok and len(r) >= 32:
                cash = word_int(r)
                break
        else:
            if not POOL_LENDS:         # ほかに借り先が無い：残高が分からないまま「貸し手なし」と決めず、この人は次の回
                raise RpcError({"message": "lender balance unreadable"})
    bad = []                   # 利益を替える所だけが落ちた道

    def attempt(route, num, den, only=None):
        amount = pair["amount"] * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        ex = next((x for x in exits if x not in bad), exits[0] if exits else []) if only is None else only
        lender = lender_for(pair["debt"], amount, cash)
        if lender == POOL and MORPHO != ZERO and not POOL_LENDS:
            reverts.append(("sim_revert_route", "no_lender"))
            return None
        # 最低利益をわざと大きくして呼び、NoProfit に出る額を儲けとして読む（取り消しなので状態は変わらない）
        try:
            call(DRY_ADDR, run_data(DRY_ADDR, lender, pair["coll"], pair["debt"], user, amount, route, 2 ** 200, ex), frm=DRY_OWNER, override=override, block=block)
            return None
        except Exception as e:  # noqa: BLE001
            d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
            if d[:4] != E_NOPROFIT or len(d) < 68:       # NoProfit は引数 2 つ（12-27：途中で切れた返事を儲け 0 と読まない）
                reverts.append(("rpc_denied", "no_profit_cut") if d[:4] == E_NOPROFIT else classify_revert(e))
                if only is None and any(unwrap(d)[0][:1]) and ex not in bad:      # 12-27：清算と返済は通り、替える所だけが落ちた → 次の利益の道で同じ組をもう一度（前は 1 本目が落ちると、2 本目を試さずに終わった）
                    bad.append(ex)
                    return attempt(route, num, den) if len(bad) < len(exits) else None
                return None
            profit = word_int(d[4:])
        return {"src": "morpho" if lender != POOL else "pool", "lender": lender, "route": route, "amount": amount, "profit": profit,
                "data": run_data(DRY_ADDR, lender, pair["coll"], pair["debt"], user, amount, route, 1, ex), "exit": ex, "paid": paid, "sendable": bool(exits)}

    def compare():
        # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（全部の組を試すと時間が足りない）
        got = [g for g in (attempt(rt, *PROBE) for rt in routes) if g]
        if not got:                # 値下がりの底ではプールが浅い → 小さい額でもう一度だけ比べる
            got = [g for g in (attempt(rt, *PROBE2) for rt in routes) if g]
        if not got and any("b629b0e4" in str(d) for _, d in reverts):      # 小さい借金は一部だけ返せない（残りが塵になる＝MustNotLeaveDust）→ 全部返す額で道を比べる
            got = [g for g in (attempt(rt, 1, 1) for rt in routes) if g]
        for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
            got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz not in (PROBE, PROBE2)) if g]
        return got

    n0, small = len(reverts), pair["amount"] * PROBE2[0] // PROBE2[1]
    got = compare()
    # 12-27：Morpho から借りた試算が全部、貸し手の所で落ちたら（残高はあるのに貸さない）、Pool から借りる形で小さい額を 2 本だけ試し、通れば比べ直す
    if not got and POOL_LENDS and lender_for(pair["debt"], small, cash) != POOL and {n.split(":")[0] for _, n in reverts[n0:]} == {"repay_short"}:
        cash = 0
        if any(attempt(rt, *PROBE2) for rt in routes[:TOP_ROUTES]):
            got = compare()
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    for num, den in REFINE:
        g = attempt(top["route"], num * top["amount"], den * pair["amount"]) if num * top["amount"] <= den * pair["amount"] else None
        got += [g] if g else []
    top = max(got, key=lambda g: g["profit"])
    for ex in [x for x in exits if x != top["exit"] and x not in bad]:       # ほかの利益の道も、決まった道・大きさで比べる（どれも USDC の量なのでそのまま比べられる）
        g = attempt(top["route"], top["amount"], pair["amount"], ex)
        got += [g] if g else []
    return max(got, key=lambda g: g["profit"])


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """担保がいちばん大きい資産と 2 番目の担保の両方で試し、利益の大きい方を選ぶ（12-05 の 0x67ca4970… は 2 番目の WETH の方が売り場が深かった）。→ (pair, best)"""
    pair = pick_pair(positions, prices, state["unit"], base_usd)
    best = simulate(state, user, pair, now, deadline, reverts)
    alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"])
    if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"]:
        try:
            b2 = simulate(state, user, alt, now, deadline, reverts)
        except Exception as e:  # noqa: BLE001  12-27：2 番目の担保の読み取りだけが落ちたら、1 番目の試算は捨てない
            if best is None:
                raise
            b2 = reverts.append((rpc_kind(e), "second_collateral"))
        if b2 and (best is None or b2["profit"] > best["profit"]):      # 借入の通貨は同じなので、そのまま比べられる
            return alt, b2
    return pair, best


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


OUR_SENDER = "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3"    # うちの送信者（公開の番地）。清算の取引の from がこれなら、本当に着地して勝った


def ours(tx):
    """その清算はうちの取引か（from がうちの送信者）。読めなければ None（12-27：前は False で、ほかの人に負けたと数えていた）。"""
    try:
        return rpc("eth_getTransactionByHash", [tx])["from"].lower() == OUR_SENDER
    except Exception:  # noqa: BLE001
        return None


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人・送信者を読めなかった清算）。
    sim_first は、清算より前のブロックで試算がプラスだった数。先に試算できただけでは勝ちと数えない（12-25 まではこれを won_race と数えていた）。
    12-27：試算の記録が無くても、知っていた人なら送信者を調べる（自分の着地も、ログが届く前に「直った」と読めて記録が閉じている）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0, "sim_first": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    others = state.setdefault("others", [])      # うちの取引ではないと確かめた清算の契約（同じ相手は 1 回だけ調べる）
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        simmed = bool(ep and lq["block"] > ep["block"])
        race["sim_first"] += simmed
        out = "unknown"
        if simmed or lq["user"] in known_before:
            mine = lq["liquidator"] not in others and ours(lq["tx"])
            if mine is False and lq["liquidator"] not in others:
                others.append(lq["liquidator"])
            out = {True: "won_race", False: "lost_race"}.get(mine, "unknown")
        if out == "lost_race":
            fail(res, "race_lost")
        race[out] += 1
        if simmed:
            state["races"] = ((state.get("races") or []) + [{"user": lq["user"], "out": out, "our_block": ep["block"], "their_block": lq["block"],
                                                            "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]}])[-10:]
            eps.pop(lq["user"], None)
    del others[:-200]
    state.pop("won", None)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。12-25：前は同じ機会に 1 回だけだった。送る係は 1 本送ると、同じチェーンの結果待ちと 60 秒の間隔で
    残りの依頼を捨てるので、同時に割れた 2 人目からは二度と送られなかった（一時的な読み取りの失敗で捨てられた依頼も同じ）。
    割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで出し直す。送る直前の試算・閉じ込めの確認・間隔・金額の上限は送る係が今までどおり守る。"""
    asked = state.setdefault("asked", {})
    for u in [u for u in asked if u not in eps]:      # 終わった機会（と、初めて見る機会）は数え直す
        asked.pop(u)
    t, n = asked.get(user, (0, 0))
    if n >= ASK_MAX or now - t < ASK_GAP:
        return False
    asked[user] = [int(now), n + 1]
    return True


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    PIN["block"] = hex(head)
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
    gone = PIN["read"] | (set(eps) - set(state.get("borrowers", {})))      # 読めて健全だった人だけ「終わった機会」とする（読めなかっただけの人を消すと、同じ利益を 2 回数える）
    for b in [b for b in eps if b not in bad_set and b in gone]:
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
    asked = state.get("asked", {})
    for u in [u for u in asked if u not in eps]:
        asked.pop(u)        # 12-27：終わった機会の回数はここでも消す（前は次に誰かの依頼を出す時まで残り、また割れた人が後ろに回された）
    stuck = state["stuck"] = {b: k if isinstance(k, list) else [k, ""] for b, k in state.get("stuck", {}).items() if b in bad_set}      # {借り手: [続いた回数, 理由]}
    # まだ頼んでいない人・頼んでから長い人が先。取れないと分かっている人（stuck）は最後。12-27：ASK_MAX 回頼み終わった人はその手前（前は、もう頼めない人が枠と時間を使い続けた）
    todo = sorted((x for x in bad if x[0] not in skip),
                  key=lambda x: (lambda v: (stuck.get(x[0], [0])[0] >= STUCK_AFTER, v[1] >= ASK_MAX, v[0]))(asked.get(x[0], (0, 0))))[:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "基準通貨かネイティブの価格かガス単価が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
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
            pair, best = best_of(state, user, positions, prices, base_usd, t0, deadline, reverts)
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
            skip[user] = t0 + SKIP_FAIL_SEC
            # 12-25 paper-judge：清算そのものが同じ理由で断られる・担保の売り場が 1 つも無い、が STUCK_AFTER 回続いた人は機会に数えない（居座りがチェーンの警報を出し続けていた。P234）。
            # 試算は今までどおり続ける（池の一時停止が解けた時に遅れないため）。休むのは借金の小さい人だけ。売り場の値段が理由の取り消し（sim_revert_swap）は対象にしない
            if len(set(reverts)) == 1 and (top == "sim_revert_protocol" or reverts[0] == ("sim_revert_route", "no_pool")):
                why = "|".join(reverts[0])      # 12-27：理由も覚え、変わったら数え直す（前は、毎回違う理由でも「同じ理由が続いた」と数えていた）
                n, was = stuck.get(user, (0, ""))
                stuck[user] = [n + 1 if was == why else 1, why]
                if stuck[user][0] >= STUCK_AFTER:
                    res["opportunities"] -= 1
                    c["stuck"] = stuck[user][0]
                    if pair["debt_usd"] < STUCK_SMALL_USD:
                        skip[user] = t0 + STUCK_SKIP_SEC
            else:
                stuck.pop(user, None)
            continue
        stuck.pop(user, None)
        gas, gas_src = gas_of(best["data"])
        p_usd = paid_usd(best["profit"], best, pair, prices, state["unit"], base_usd)      # 受け取る通貨で数える
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "paid": best["paid"], "exit_hops": len(best["exit"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if not best["sendable"]:      # 利益を CASH_OUT に替える道が無い → 借入の通貨が手元に残る取引になるので、依頼を出さず数えもしない
            fail(res, "sim_revert_route")
            revert_detail["no_cash_exit"] = revert_detail.get("no_cash_exit", 0) + 1
            c["result"] = "no_cash_exit"
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        me = executor()
        if me is None:           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
            res["no_executor"] = 1
        elif ask_ok(state, eps, user, t0):
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + run_data(me, best["lender"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                        min_profit_floor(best["profit"], p_usd, cost), best["exit"]).hex()})
            if user in eps:
                eps[user]["sent"] = 1
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6), "sent": int(me is not None)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if res.get("intents"):      # 12-25：残りの人の試算を待たずに送る係へ渡す（残りは次の回が先に見る）
            break
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK), "back_chunk": state.get("back_chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    PIN.update(block=None, until=time.time() + STEP_BUDGET_SEC + PIN_GRACE_SEC, read=set(), lost=0)
    try:
        res = _step_run(state)
        if PIN["lost"]:
            res["pin_lost"] = PIN["lost"]
        return res
    finally:
        PIN.update(block=None, until=None, read=set())


def _step_run(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
