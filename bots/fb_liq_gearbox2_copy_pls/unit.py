"""fb_liq_gearbox2_copy_pls：PulseChain に写った Gearbox v2 で、利息だけで割れていく口座の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
しくみ：係（オラクル）の値段は写した時のまま止まっている（WETH 1,839 ドル・FRAX 1 ドル）。写しの WETH は 1 枚 ＝ 1 PLS、写しの FRAX は 1 枚 約 124.5 PLS。
  清算する人は、係の値段で数えた口座の中身の 96% を借りた通貨で払い、中身を全部受け取る。WETH を借りて FRAX を持つ口座なら、数百 PLS を払って 数千万 PLS 分の FRAX が手に入る。
  値段が動かないので、割れるのは利息だけが理由で、割れる日を前もって計算できる。

期待値：1 回 14〜132 ドル × 4 回（予行の額。いまの池と PLS の値段のまま・誰にも先を越されない場合。勝率は未測定・未実現）。
  約 37 日後（2027-02-01 ごろ）0x43faf3f8… 14.35 ドル、約 262 日後（2027-09-13 ごろ）0x3decf4f1… 132.13 ドル、約 287 日後（2027-10-08 ごろ）0xc4b37f3a… 76.70 ドル、約 552 日後（2028-06-29 ごろ）0x3ec781a1… 約 119 ドル。
  ほかの stETH だけの口座は 1 回 0.1〜0.5 ドル前後（いちばん近いのは 約 69 日後の 0x5db2d2a0…、0.48 ドル）。利率が変わると日付は動く（貸し手が WETH を引き出すと早まる）。
うまくいっている印：nearest の先頭の days が毎日 1 ずつ減る。rehearsal の result が ok。割れた日に sim_positive_step が 1。
だめな印：rehearsal の result が ok でなくなる（池が抜かれた・貸し手が空）。割れた口座が居るのに sim_revert_* だけ。race_cum が lost_race。
待っている出来事：口座の借金（利息と手数料つき）が、担保の割り引いた値（twv）を超えること。この市場で最後に見た清算はブロック 28255240（約 16 日前、FRAX の市場）。
一度きり：はい（1 口座 1 回。清算すると口座は閉じる）。割れるまでは 0 件が正しい。0 件を理由に止めない。

まねた相手（受領書を 12-25 に読んだ）：
  0x953c1ba7029c92741a1739dcd18a8a462109b618：FRAX の市場で 1 口座。取引 0x8dfdfb2be9210f3c294b1c8fe522fd7b332c221daa142e681c3becc744e43e00（ブロック 28255240）、受け取り 6,150,220 PLS − ガス 1,886 PLS（約 31 ドル）。
    口座の中で Convex から引き出し → Curve で FRAX に替えて返し、残りを USDC → WPLS に売る形。この単位の FRAX の市場の手順と同じ。
    この口座は割れてから 約 4 万ブロック（約 4.7 日）残っていた（過去のブロックで割り引いた値と借金を読んだ）＝速さの勝負ではなかった。
  0x547a396e22f06735aad0e54820ae10137e5ae792：USDC の市場で まとめて。取引 0x2fb971f0021fd967dfe911f99b264ff00640454513d7cdb7379d49ce9d26f7a4（ブロック 27887132）、受け取り 68,163,520 WPLS − ガス 416,196 PLS（約 344 ドル）。
  0x95bccaf546c7ada978ed14e97c9329e493bb6991：WETH の市場で 5 口座。取引 0xb1c060b5602ec908ae991f59dab626860a7c294ff5604b86a5b2b3b69cdc5fc6（ブロック 27890674）。
手順（共有の実行契約）：
  FRAX の市場：liquidateCreditAccount（口座の中で Convex の引き出し → Curve で全部 FRAX に）→ 余った FRAX を受け取る → Curve で USDC → PulseX で WPLS。元手も借り入れも要らない。
  WETH の市場：写しの Balancer から WETH を借りる（手数料 0）→ liquidateCreditAccount → 受け取った FRAX・stETH を WPLS に売る → WETH を買って返す → 残りの WPLS が利益。
予行（12-25 20:29、公開ノード。この単位そのものを動かした。時刻だけ割れた後まで進めた eth_call。取引は送っていない）：近い順に 2,801,476 PLS（ガスの見積もり 728.8 万 ＝ 3,872 PLS）、94,388、25,794,835（ガス 196.1 万 ＝ 960 PLS）、14,973,265、29,809。
  0x3ec781a1… は 20:25 に別の試しで 560 日後 23,553,837 PLS。
見ない口座：DAI の市場の 15 口座（割れているが、DAI は 1 枚 約 297 PLS で、担保の売値より高い＝赤字）、FRAX の市場の 0xa6c9b30b… と 0x9d6949cf…（担保の yvDAI が引き出せない。前の方はもう割れている）、
  USDC の市場の 2 口座（係の値段が 0 で計算が取り消される）、WBTC の 1 口座（返す WBTC の方が高い）、WETH の市場の steCRV 担保の 2 口座（手順に無い）。
未確認：中継（paper/pls）が時刻の上書きに答えるか（答えなければ日数を出さず clock が none）。取り合いになった時の勝率。写された後に開いた口座（名簿は写される前のログ、ブロック 1,570 万〜1,730 万から）。
割り込みはしない（未確定の取引は見ない）。係の値段には触らない（だれでも呼べる清算だけ）。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30             # runner が呼ぶ間隔。割れる日まで遠い間は、中で WAIT_FAR 秒ごとにしか読まない
ENABLED = True
NAME = "fb_liq_gearbox2_copy_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

# ---------- 市場の設定（12-25 20:20 に tools/rpc_quick.py で読んで確かめた） ----------
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"       # 写しの WETH ＝ 1 PLS
FRAX = "0x853d955acef822db058eb8505911ed77f175b99e"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"       # 写しの USDC。PulseX v1 の USDC/WPLS は 約 3,103 万枚・39 億 WPLS
STETH = "0xae7ab96520de3a18e5e111b5eaab095312d7fe84"
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"       # 利益を受け取る通貨（送る係の CASH にある）
BDAI = "0xefd766ccb38eaf1dfd701853bfce31359239f305"       # 橋の DAI。PLS のドルの値段を読むだけ
# 口座の中身の通貨の印（CreditManager.collateralTokens の番号）。ここに無い通貨（CRV・CVX・LDO など）は受け取らずに口座に残す
MARKETS = {
    "FRAX": {"facade": "0xba5b2c3b259f0cea02cfc6da86f0fc4f4f2c1ae3", "cm": "0xa3e1e0d58fe8dd8c9dd48204699a1178f1b274d8", "under": FRAX, "bits": {FRAX: 0, STETH: 2, USDC: 4}},
    "WETH": {"facade": "0xc59135f449bb623501145443c70a30ee648fa304", "cm": "0x5887ad4cb2352e7f01527035faa3ae0ef2ce2b9b", "under": WETH, "bits": {WETH: 0, STETH: 1, FRAX: 7}},
}
CVX_POOL = "0xb900ef131301b307db5efcbed9dbb50a3e209b2e"   # Convex の FRAX3CRV の BaseRewardPool（口座の stkcvxFRAX3CRV-f の中身）
CURVE = "0xd632f22692fac7611d2aa1c0d552930d43caed3b"      # Curve の FRAX/3Crv（番号 0 FRAX・1 DAI・2 USDC・3 USDT）
VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"      # Balancer v2 の写し。写しの WETH が 約 1.83 億枚、手数料 0
ROUTERS = ("0x98bf93ebf5c380c0e6ae8e192a7e2ae08edacc02",  # PulseX v1
           "0x165c3410fc91ef562c50559f7d2289febed552d9")  # PulseX v2
FACTORY1 = "0x1715a3e4a142d8b698131108995174f37aeba10d"   # PulseX v1 の工場（WPLS／橋の DAI の池）
SELL_VIA = {USDC: 0, STETH: 1, WETH: 1}                   # 通貨 → WPLS に売るルーターの番号
EARNERS = ("0x953c1ba7029c92741a1739dcd18a8a462109b618", "0x547a396e22f06735aad0e54820ae10137e5ae792", "0x95bccaf546c7ada978ed14e97c9329e493bb6991")
# (市場, 借り手, 口座の中で Convex をほどくか)。12-25 に OpenCreditAccount のログから作り、中身を読んで選んだ
ACCOUNTS = (
    ("FRAX", "0x43faf3f8bef053d901c572edc32f055c20efb764", True), ("FRAX", "0x915188a790dcdd06447244196694c9f8a7d2b4c0", True),
    ("WETH", "0x5db2d2a055466e0c5d4cf09869cf2e2cfc47b157", False), ("WETH", "0x3decf4f183fdfc93f5b273a1cefb4ef55532a38c", False),
    ("WETH", "0xc4b37f3a3007c9b3faccab4c77776c0fb63cad92", False), ("WETH", "0x7fbba6d804e1c10b4644496496cb70701642da9a", False),
    ("WETH", "0xbb94454697af498c3b1fdce3de65bbadf821cf0f", False), ("WETH", "0x3ec781a1eb9dc378e7b13c9b259f6efb6ed95cd1", False),
    ("WETH", "0x51a125f89cbe0bfbfd62fee8a750aaec8fabc441", False), ("WETH", "0x29754d7a9f9f344327158e2d01508efa415bd558", False),
    ("WETH", "0x9fcb35710dba03aac96058fba8e98e96baba9588", False), ("WETH", "0x7429dadb3df9feb1e2a47f0e2c3f1a509390afe7", False),
    ("WETH", "0x12478d1a60a910c9cbffb90648766a2bdd5918f5", False), ("WETH", "0xe5508496e06583da360670ce4aa4024a01e9861b", False),
    ("WETH", "0xd72a8306d8a3ac1e9751a0b8ceb481b87b90576e", False), ("WETH", "0xeff3453d06dd4ac4e9c02c13687485df5f526532", False),
    ("WETH", "0xa1a676bfc120a256c0e0ee29103f5cc8a6586721", False), ("WETH", "0xd1b670e5413a4d08c02a561f57259817199d586a", False),
    ("WETH", "0x4347dd04a5a83228e65894c4f476612e66d90585", False), ("WETH", "0xe129ca4f92167c315d38f80a301b8d78eb16292c", False),
)
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
ZERO = "0x" + "0" * 40
DRY_ADDR = "0x00000000000000000000000000000000000fb2c6"    # 仮の置き場所（共有の実行契約をここに置いて試す）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（RUNTIME の owner と同じ。鍵は無い）
E18, DAY = 10 ** 18, 86_400
SIM_GAS, GAS_FALLBACK = 12_000_000, 8_000_000
MARKET_TTL = DAY
SEED_TO = 28_396_700                                       # 清算のログを読み始めるブロック
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 5_000, 500, 2, 6
FWD_START, FWD_MAX_LAG = 5_000, 90_000
DUST = E18 // 10                                           # 受け取る通貨がこれ未満（USDC は 1 枚未満）なら、受け取らずに口座に残す
WAIT_FAR, WAIT_DAY, NEAR_SEC = 300, 60, 180                # 割れるまで 1 日より遠い → 300 秒ごと、1 日以内 → 60 秒ごと、180 秒以内 → 新しいブロックを待って読む
PROBE_DT = 30 * DAY                                        # 何日先まで時刻を進めて、借金の増える速さを測るか
REHEARSE_EVERY, REHEARSE_N = DAY, 5                        # 近い順に 5 口座を、1 日 1 回ずつ予行する
POLL_SEC, POLL_FOR, STEP_BUDGET_SEC = 3, 20, 24
ASK_GAP, ASK_MAX = 90, 10                                  # 割れたままの口座の依頼を出し直す間隔（秒）と、同じ機会の回数の上限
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


T_LIQ = topic("LiquidateCreditAccount(address,address,address,uint256)")          # topics[1] = 借り手、[2] = 清算した人
STEP = "(address,address,address,uint256,bytes)[]"      # 共有の実行契約の手順：(呼ぶ先, 呼び返す相手, 残高に置き換える通貨, 位置, 中身)
S_RUN = sel("run(" + STEP + ",address,uint256,address[])")
S_FLASH = sel("flashLoan(address,address[],uint256[],bytes)")
S_LIQ = sel("liquidateCreditAccount(address,address,uint256,bool,(address,bytes)[])")
S_UNWRAP, S_ONE = sel("withdrawAllAndUnwrap(bool)"), sel("remove_all_liquidity_one_coin(int128,uint256)")
S_UNDER = sel("exchange_underlying(int128,int128,uint256,uint256)")
S_APPROVE, S_BALANCE = sel("approve(address,uint256)"), sel("balanceOf(address)")
S_SELL = sel("swapExactTokensForTokensSupportingFeeOnTransferTokens(uint256,uint256,address[],address,uint256)")
S_BUY = sel("swapTokensForExactTokens(uint256,uint256,address[],address,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PAIR, S_NOW = sel("getPair(address,address)"), sel("getCurrentBlockTimestamp()")
S_ACCT, S_ADAPTER, S_FEES = sel("creditAccounts(address)"), sel("contractToAdapter(address)"), sel("fees()")
S_VALUE, S_DEBT = sel("calcTotalValue(address)"), sel("calcCreditAccountAccruedInterest(address)")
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
    """試算の取り消し → (理由コード, 細かい名前)。清算そのもの（Gearbox の決まり）で断られたか、売り買いで断られたかは、いちばん内側の名前で見る。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d:
        path, inner = unwrap(bytes.fromhex(d[2:]))
        name = "0x" + inner[:4].hex() if len(inner) >= 4 else "revert_no_data"
        if inner[:4] == bytes.fromhex("08c379a0"):
            try:
                name = decode(["string"], inner[4:])[0][:60]
            except Exception:  # noqa: BLE001
                pass
        name = "/".join(map(str, path)) + ":" + name
        return ("sim_revert_protocol" if path in ([0], [0, 1]) else "sim_revert_swap"), name
    if "revert" in str(e).lower():
        return "sim_revert_protocol", "revert_no_data"
    return rpc_kind(e), "rpc"


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 取引を作る ----------

def approve(tok, to, amt=0, all_of=False):
    """承認の手順。all_of なら、量は契約が今の残高に書き換える。"""
    return tok, ZERO, tok if all_of else ZERO, 36 if all_of else 0, S_APPROVE + encode(["address", "uint256"], [to, amt])


def sell_all(me, tok):
    """手元の tok を全部 WPLS に。FRAX は先に Curve で USDC にする（FRAX/WPLS の池は浅い）。"""
    if tok == FRAX:
        return [approve(FRAX, CURVE, all_of=True), (CURVE, ZERO, FRAX, 68, S_UNDER + encode(["int128", "int128", "uint256", "uint256"], [0, 2, 0, 0]))]
    r = ROUTERS[SELL_VIA[tok]]
    return [approve(tok, r, all_of=True), (r, ZERO, tok, 4, S_SELL + encode(["uint256", "uint256", "address[]", "address", "uint256"], [0, 0, [tok, WPLS], me, DEADLINE]))]


def run_data(me, plan, min_profit=1):
    """本番で送るのと同じ calldata（共有の実行契約の run）。plan ＝ {market, user, take（受け取る通貨）, calls（口座の中の手順）, pay（借りる WETH）}。利益は WPLS。"""
    m = MARKETS[plan["market"]]
    take = list(plan["take"])
    skip = (2 ** 256 - 1) ^ sum(1 << m["bits"][t] for t in {*take, m["under"]})          # 受け取らない通貨の印
    liq = (m["facade"], ZERO, ZERO, 0, S_LIQ + encode(["address", "address", "uint256", "bool", "(address,bytes)[]"], [plan["user"], me, skip, False, plan["calls"]]))
    sells = [t for t in take if t != USDC]
    if FRAX in take or USDC in take:
        sells = [t for t in sells if t != FRAX] + [t for t in (FRAX,) if t in take] + [USDC]       # FRAX → USDC のあとに USDC をまとめて売る
    out = [s for t in sells for s in sell_all(me, t)]
    if plan["market"] == "WETH":
        r = ROUTERS[SELL_VIA[WETH]]
        inner = [approve(WETH, m["cm"], plan["pay"]), liq, approve(WETH, m["cm"])] + out
        inner += [approve(WPLS, r, all_of=True),
                  (r, ZERO, WPLS, 36, S_BUY + encode(["uint256", "uint256", "address[]", "address", "uint256"], [plan["pay"], 0, [WPLS, WETH], me, DEADLINE])), approve(WPLS, r)]
        # 多めに買った WETH（借りた額 − 払った額）は、返した後に売って残さない
        steps = [(VAULT, VAULT, ZERO, 0, S_FLASH + encode(["address", "address[]", "uint256[]", "bytes"], [me, [WETH], [plan["pay"]], encode([STEP], [inner])]))] + sell_all(me, WETH)
    else:
        steps = [liq] + out
    return S_RUN + encode([STEP, "address", "uint256", "address[]"], [steps, WPLS, max(1, min_profit), list(dict.fromkeys([m["under"], *take, USDC]))])


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（WPLS の量）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない（12-18 P69）。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


# ---------- 市場と口座 ----------

def load_market(state, now):
    if state.get("market") and now - state.get("market_t", 0) < MARKET_TTL:
        return
    cf = MARKETS["FRAX"]["cm"]
    got = multicall([(cf, S_ADAPTER + addr_word(CVX_POOL)), (cf, S_ADAPTER + addr_word(CURVE)), (FACTORY1, S_PAIR + encode(["address", "address"], [WPLS, BDAI]))]
                    + [(MARKETS[k]["cm"], S_FEES) for k in MARKETS] + [(MARKETS[k]["cm"], S_ACCT + addr_word(u)) for k, u, _x in ACCOUNTS])
    adr = [word_addr(r[:32]) if ok and len(r) >= 32 else ZERO for ok, r in got[:3]]
    n = 3 + len(MARKETS)
    pay = {k: word_int(r, 2) if ok and len(r) >= 160 else 0 for k, (ok, r) in zip(MARKETS, got[3:n])}
    if ZERO in adr or not all(5_000 < v < 10_000 for v in pay.values()):
        if state.get("market"):
            return                   # 読み直しだけの失敗なら、前に読んだもので続ける
        raise ValueError("market_config_bad")
    accts = {u: word_addr(r[:32]) for (_k, u, _x), (ok, r) in zip(ACCOUNTS, got[n:]) if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO}      # 閉じた口座は 0 番地
    state.update({"market": {"cvx": adr[0], "curve": adr[1], "usd_pair": adr[2], "pay": pay}, "accts": accts, "market_t": now})


def pls_usd(state):
    """PLS のドルの値段：PulseX v1 の WPLS／橋の DAI の池の残高の比。おかしければ 0。→ (値段, 貸し手の WETH)"""
    p = state["market"]["usd_pair"]
    v = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in multicall([(WPLS, S_BALANCE + addr_word(p)), (BDAI, S_BALANCE + addr_word(p)), (WETH, S_BALANCE + addr_word(VAULT))])]
    u = v[1] / v[0] if v[0] else 0.0
    return (u if 1e-8 < u < 1 else 0.0), v[2]


def scan(state, head, res):
    """新しい清算のログ [{block, tx, liquidator, user}]。"""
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
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": [m["facade"] for m in MARKETS.values()], "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        fresh += [{"block": int(g["blockNumber"], 16), "tx": g.get("transactionHash"), "user": "0x" + g["topics"][1][-40:].lower(), "liquidator": "0x" + g["topics"][2][-40:].lower()}
                  for g in logs if len(g.get("topics") or []) >= 3]
        state["fwd"] = to + 1
    if fresh:
        state["market_t"] = 0            # 口座が閉じたので、番地を読み直す
    return fresh


def read_accounts(state, at=None):
    """→ {借り手: (中身の値, 割り引いた値, 借金と利息と手数料)}（借りた通貨の量）。割り引いた値が借金を下回ったら清算できる。"""
    ks = [(k, u) for k, u, _x in ACCOUNTS if u in state["accts"]]
    got = multicall([c for k, u in ks for c in ((MARKETS[k]["facade"], S_VALUE + addr_word(state["accts"][u])), (MARKETS[k]["cm"], S_DEBT + addr_word(state["accts"][u])))], at)
    out = {}
    for i, (_k, u) in enumerate(ks):
        (a, v), (b, d) = got[2 * i], got[2 * i + 1]
        if a and b and len(v) >= 64 and len(d) >= 96 and word_int(d, 2):
            out[u] = (word_int(v), word_int(v, 1), word_int(d, 2))
    return out


def crossing(state, acct, now_ts, res):
    """借金が割り引いた値を超えるまでの日数 [(日数, 借り手)]（近い順）。時刻を PROBE_DT 進めて読んだ値との差から求める。"""
    live = [u for u, (_v, w, d) in acct.items() if 0 < d <= w]
    if not live:
        return []
    try:
        later = read_accounts(state, now_ts + PROBE_DT)
        res["clock"] = "time_override"
    except (ValueError, RpcError):       # 時刻の上書きに答えないノード：日数は出せない。割れたかどうかは今の値で見続ける
        res["clock"] = "none"
        return []
    out = []
    for u in live:
        _v, w, d0 = acct[u]
        d1 = later.get(u, (0, 0, 0))[2]
        if d1 > d0:                      # 貸し借りが動かない間、利息はまっすぐ増える（予行で確かめた。対数でのばすと 260 日後で 1 日ほど早く見積もる）
            out.append(((w - d0) / (d1 - d0) * PROBE_DT / DAY, u))
    return sorted(out)


# ---------- 試算 ----------

def plan_of(state, user, value):
    """口座の中身を読んで、清算の手順の材料を作る。受け取る通貨が無ければ None。"""
    market, _u, unwind = next(a for a in ACCOUNTS if a[1] == user)
    m, ca = MARKETS[market], state["accts"][user]
    toks = [t for t in m["bits"] if t != m["under"]]
    bal = {t: word_int(r) if ok and len(r) >= 32 else 0 for t, (ok, r) in zip(toks, multicall([(t, S_BALANCE + addr_word(ca)) for t in toks]))}
    take = [t for t in toks if bal[t] >= (10 ** 6 if t == USDC else DUST)]
    calls = []
    if unwind:
        calls = [(state["market"]["cvx"], S_UNWRAP + encode(["bool"], [False])), (state["market"]["curve"], S_ONE + encode(["int128", "uint256"], [0, 0]))]
        take = [m["under"]] + take
    if not take:
        return None
    # 払う額は 中身の値 × 96%。組んでから送るまでの利息の分だけ 0.2% 多く借りる（余りは売る）
    return {"market": market, "user": user, "take": take, "calls": calls, "pay": value * state["market"]["pay"][market] // 10_000 * 1_002 // 1_000 + E18 // 100}


def simulate(plan, reverts, at=None):
    """本番と同じ取引を eth_call する。→ {**plan, profit}（WPLS の量）か None。"""
    # 最低利益をわざと大きくして呼び、NoProfit に出る額を利益として読む（取り消しなので状態は変わらない）
    try:
        call(DRY_ADDR, run_data(DRY_ADDR, plan, 2 ** 200), frm=DRY_OWNER, override={DRY_ADDR: {"code": RUNTIME}}, at=at)
    except Exception as e:  # noqa: BLE001
        data = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
        if data[:4] == E_NOPROFIT:
            return {**plan, "profit": word_int(data[4:])}
        reverts.append(classify_revert(e))
    return None


def gas_of(b, at=None):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(DRY_ADDR, b).hex()}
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
        k = "won_race" if ep and ep["block"] < lq["block"] else "lost_race" if ep or lq["user"] in {a[1] for a in ACCOUNTS} else "unknown"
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


def look(state, res, head, acct, usd, gas_price):
    """割れている口座を試算し、ガスの後がプラスなら数えて依頼を出す。"""
    eps, now = state.setdefault("episodes", {}), time.time()
    bad = sorted((w / d, u) for u, (_v, w, d) in acct.items() if w < d)
    names = {u for _h, u in bad}
    for u in [u for u in eps if u not in names and head - eps[u]["block"] > 200]:
        eps.pop(u)               # 取られた時の見比べに使うので、割れていない状態になっても約 30 分は残す
    res["unhealthy_accounts"] = len(bad)
    for hf, user in bad[:MAX_CANDIDATES]:
        res["opportunities"] += 1
        reverts = []
        try:
            plan = plan_of(state, user, acct[user][0])
            best = simulate(plan, reverts) if plan else None
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            res["revert_detail"][name] = res["revert_detail"].get(name, 0) + 1
        c = {"user": user, "hf": round(hf, 6), "block": head}
        if best is None:
            c["result"] = reverts[0][0] if reverts else "unsupported_asset"
            fail(res, c["result"])
            res["candidates"].append(c)
            continue
        gas, src = gas_of(best)
        cost = gas * gas_price
        net = (best["profit"] - cost) * usd / E18
        c.update({"result": "sim_ok" if net > 0 else "sim_negative", "market": best["market"], "profit_pls": round(best["profit"] / E18),
                  "gas": gas, "gas_src": src, "gas_usd": round(cost * usd / E18, 4), "net_usd": round(net, 4)})
        res["candidates"].append(c)
        if net <= 0:
            fail(res, "sim_negative")
            continue
        me = executor()
        if user not in eps:      # 同じ口座の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "net_usd": round(net, 4)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if me is None:           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
            res["no_executor"] = 1
        elif ask_ok(state, eps, user, now):
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル", "data": "0x" + run_data(
                me, best, min_profit_floor(best["profit"], best["profit"] * usd / E18, cost * usd / E18)).hex()})
    if not bad:
        fail(res, "no_opportunity")


def rehearse(state, near, now_ts, usd, gas_price):
    """予行：割れた 1 時間後まで時刻だけ進め、本番と同じ取引を最後まで動かす。機会にも純益にも数えない。1 回の step で 1 口座だけ。"""
    book = state.setdefault("rehearsal", {})
    for u in [u for u in book if u not in {x for _d, x in near[:REHEARSE_N]}]:
        book.pop(u)
    for days, user in near[:REHEARSE_N]:
        if now_ts - book.get(user, {}).get("t", 0) < REHEARSE_EVERY:
            continue
        at, reverts = int(now_ts + days * DAY * 1.002 + 3600), []
        out = {"t": now_ts, "days": round(days, 2)}
        try:
            v, w, d = read_accounts(state, at)[user]
            out["hf_then"] = round(w / d, 6)
            plan = plan_of(state, user, v)
            b = simulate(plan, reverts, at) if plan else None
            if b:
                gas, src = gas_of(b, at)
                out.update({"result": "ok", "profit_pls": round(b["profit"] / E18), "profit_usd": round(b["profit"] * usd / E18, 4), "gas": gas, "gas_src": src, "gas_pls": round(gas * gas_price / E18)})
            else:
                out["result"] = ":".join(reverts[0]) if reverts else "unsupported_asset"
        except Exception as e:  # noqa: BLE001
            out["result"] = (type(e).__name__ + ": " + str(e))[:120]
        book[user] = out
        return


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
    fresh = scan(state, head, res)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "市場の番地か料率が読めない")
        res["errors"] += 1
        return
    judge_races(state, fresh, res)
    polls, near, usd, cash = 0, [], 0.0, 0
    while True:
        ts = int(rpc("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        acct, (usd, cash), gas_price = read_accounts(state), pls_usd(state), int(rpc("eth_gasPrice", []), 16)
        if usd <= 0:
            fail(res, "price_unreliable", "WPLS／橋の DAI の池が読めない")
            break
        look(state, res, head, acct, usd, gas_price)
        polls += 1
        if res.get("intents"):                       # 依頼が出た回は、測るより先に返す
            break
        near = crossing(state, acct, ts, res)
        if near and polls == 1:
            rehearse(state, near, ts, usd, gas_price)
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
        # 日数が出せないノードのときは、割れた時に遅れないよう 60 秒ごとに読む
        state["next"] = time.time() + (WAIT_DAY if res.get("clock") == "none" and not res.get("unhealthy_accounts") else wait_for(near, res.get("unhealthy_accounts")))
        state["summary"] = {"known": len(ACCOUNTS), "open": len(state["accts"]), "read": len(acct), "pls_usd": usd, "vault_weth": round(cash / E18), "clock": res.get("clock"),
                            "nearest": [{"user": u, "days": round(d, 2), "hf": round(acct[u][1] / acct[u][2], 7)} for d, u in near[:5]], "rehearsal": state.get("rehearsal")}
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
