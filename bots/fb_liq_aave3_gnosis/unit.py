"""fb_liq_aave3_gnosis：Gnosis（chainId 100）の Aave v3（Pool 0xb50201558b00496a145fe76f7424749556e326d8）の清算を、本番と同じ取引の eth_call で試算する。
作り手：earner-fable-pc（Claude Fable 5.2、2026-12-25）。bots/fb_liq_aave3_soneium の写しで、設定だけを変えた（共有の実行契約 live/shared/Executor.sol で送る形）。
型 × チェーンの表（notes/coverage/type_by_chain.md）の「Aave v3 型の清算」の Aave V3 ＠ xDai（借入 約 891 万ドル）。表では「止めた単位だけ」で、
  前に見ていた古い paper の bot（liq_paper_aave の gnosis）は 12-14 17:26 から数字が動いていない＝この市場を試算する単位が無かった。

期待値：1 回 50〜500 ドル × 値下がりの日に 0〜数回（勝率は入れていない）。12-04〜12-06 の値下がりでは 3 日で 74 件・清算者は 8 人以上。
  大きい順に EURe 28,837 枚・WXDAI 27,779 枚・EURe 22,200 枚の返済。ふだんの日は無い（12-13〜12-25 で読めた範囲は 0.01 WXDAI の 1 件だけ）。
  **速さ：見た 3 件とも、値段が動いたのと同じブロックで取られていた**（0xf74ae7ea…・0x48e43ad1…・0x67edac34… を 1 つ前のブロックの状態でこの単位の取引に通すと、
  3 件とも HealthFactorNotBelowThreshold＝まだ割れていない。37 人のうち 28 人は 1 ブロックの中だけで清算が終わった）。30 秒おきの見張りでは、ほぼ負ける見込み。
  この単位は「Gnosis で先に出せる清算が 1 件でもあるか」を race_cum で数えるためのもの。won_race が出るまで、本番に置く理由は無い。
うまくいっている印：with_debt が増え、debt_total_usd が数百万ドルに近づく（12-25 11:46 の直しの前は accounts_known 3,000・with_debt 0。借りて同じ取引で返す人が枠を埋めていた）。値下がりの日に sim_positive_step が 1 以上。
だめな印：fail_kind に rpc_range・rpc_denied が毎回。sim_revert_swap だけ（売り場が浅い）。race_cum が lost_race だけ（清算者が 8 人以上いるので、まずこれを見る）。
待っている出来事：WETH・wstETH・GNO の値下がり。最後に起きたのは 2026-12-05（ブロック 49,622,043〜49,632,250。この 3 日で 74 件）。次は値段しだい。

まねた相手（12-25 に公開 RPC で LiquidationCall のログと受領書を読んだ）：
  0xb9e6b544e4c23ed667377223d4d0e50e18321650（送り主 0xc9b5add6db9f8739b04ce9a0fa7c92fcda133902、関数 0x724e52a5。この 3 日で 14 件）
    0xf74ae7eadd232bc4f2df351cadb7896565de876ab43540372f5f1cb3c2716237（ブロック 49,622,066）：12,225.01 WXDAI を返済 → 7.1933 wstETH。契約に +542.72 WXDAI、ガス 0.01504 xDAI。
  0x26206eddb243072d6c9c8cc9452098d09fc36ed6（送り主 0xa1af117686be73e7c54de1643097ef24bad58f29、関数 0x01f4dbfb。13 件）
    0x48e43ad1ef8a4f031be22cedbd5be9b1eeaf88838e2f4011e421344f62225174（ブロック 49,622,089）：1,158.54 WXDAI を返済 → 0.8965 WETH。契約に +59.88 WXDAI、ガス 0.0176 xDAI。
  どちらも 1 取引で WXDAI に戻して閉じている（元手なし）。

やること（1 回 = 30 秒ごと）：
  1. 資産・オラクル・aToken／借入トークンを読む。2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へさかのぼる）。
  3. 全員は 600 人ずつ順に、健全度 1.10 未満で借金 20 ドル以上の人は毎回読む。
  4. 1 を割った人を、本番で送るのと同じ calldata（共有の実行契約 live/shared/Executor.sol の run(...)）を eth_call で動かして試算する：
     借りる → liquidationCall → 担保を全部売る → 返す → 残りを換金できるお金に換える。最低利益を大きくして呼び、NoProfit に出る額を利益として読む。
  5. ガス代の後がプラスなら数える（同じ借り手の同じ機会は 1 回だけ）。担保が売れ残る取引は数えず、依頼も出さない。
     共有の契約がこのチェーンに置かれるまで依頼は出ない（wait_executor に数える）。
  6. 他人の清算と見比べて won_race / lost_race / unknown を数える。
**est_net_usd は誰にも先を越されなければの額で、勝率は入っていない。** 実資金なし・送信なし・鍵なし。割り込みはしない。自己完結（他の bot を import しない）。
確かめた（12-25、公開 RPC、過去のブロック 49,622,065・49,622,088・49,632,098）：資産 9 つ・オラクルの単位 1e8・借り手の持ち高・売る道（wstETH→WETH→WXDAI、WETH→EURe の直のプール 3 本）は読めた。
未確認：純益（清算が通った試算はまだ 0 回。上の 3 件は 1 つ前のブロックでは健全だった）、中継（paper/gnosis）でのログの幅、借り手の一覧（単位が自分で約 4〜5 時間かけてさかのぼる）、
  売り場の深さ（Balancer・Curve は使わず、Uniswap v3 と SushiSwap v3 のプールだけ。EURe の出口は Uniswap v3 の EURe/WXDAI 0.05% の 1 本）、Spark（Gnosis）の Pool 0x2dae5307… は別の単位にする。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aave3_gnosis"
CHAIN = "gnosis"
RELAY = "http://127.0.0.1:8545/paper/gnosis"
ZERO = "0x" + "0" * 40

# ---------- 市場ごとの設定（番地はどれも 12-25 に公開ノードの eth_call で確かめた） ----------
POOL = "0xb50201558b00496a145fe76f7424749556e326d8"       # Aave v3（Gnosis）の Pool。getReservesList() は 9 資産（WETH・wstETH・GNO・USDC・WXDAI・EURe・sDAI・USDC.e・0xfc421ad3…）
EARNERS = ("0xb9e6b544e4c23ed667377223d4d0e50e18321650", "0x26206eddb243072d6c9c8cc9452098d09fc36ed6")
WNATIVE = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"    # WXDAI（18 桁）。ガスの通貨 xDAI を包んだもの。オラクルに値段がある
WETH = "0x6a023ccd1ff6f2045c3309768ead9e68f978f6e1"       # WETH（18 桁）
USDC = "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83"       # USDC（6 桁。古い橋の方）
USDCE = "0x2a22f9c3b484c3629090feed35f17ff8f88f76f0"      # USDC.e（6 桁）
SDAI = "0xaf204776c7245bf4147c2612bf6e5972ee483701"       # sDAI（18 桁）
CASH_OUT, CASH_DEC = WNATIVE, 18                           # 利益を受け取る通貨（送る係の CASH の gnosis は WXDAI と USDC）
NO_EXIT = (WNATIVE, USDC)                                  # 借入がこの 2 つなら換えない。EURe・USDC.e・WETH などは同じ取引で WXDAI に換える
STABLES = (USDC, WNATIVE, USDCE)
MIDS = (WNATIVE, WETH, USDC, SDAI)
FLASH = (("simple", POOL), ("v3", ""))                     # 清算するプール自身（手数料 0.05%。FLASHLOAN_PREMIUM_TOTAL = 5）。在庫が無い通貨は Uniswap v3 のプールの flash で借りる
FLASH_PARTNERS = ()
V3_FACTORIES = ("0xe32f7dd7e3f098d518ff19a22d5f028e076489b1",        # Uniswap v3（WETH/WXDAI 0.05% 0x4a562e48…・wstETH/WETH 0.05% 0xbeb0a58e…・GNO/WXDAI 0.3% 0xb689d439…・EURe/WXDAI 0.05% 0x283680d9… が getPool で返った）
                "0xf78031cbca409f2fb6876bdfdbc1b2df24cf9bef")        # SushiSwap v3（sDAI/WXDAI 0.05% 0x891f88fa… の factory()）
CL_FACTORIES = ()
ALG_FACTORIES = ()
V2_ROUTERS = ()
EDGES = ()
FIXED = {}
NATIVE_USD_FALLBACK, NATIVE_MIN_USD = 1.0, 0.5             # xDAI はドルに連動（オラクルの WXDAI の値段が読めないときだけ 1.0）
L1_FEE_USD = 0.0             # Gnosis は L1 の手数料が無い
LOG_CHUNK = 2000
SEED_TO, BACK_FLOOR = 0, 30000000                          # 12-25：ブロック 30,000,000 の eth_getCode は空（Pool はそれより後にできた）
SEED = ()
# ---------- ここから下は、tests/test_fb_liq_aavefork_shared_1224.py の UNITS の単位で同じ（片方だけ直さない） ----------
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FEES = (100, 500, 2500, 3000, 10000)
CL_TICKS = (1, 50, 100, 200, 2000)
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
SIM_GAS = 6_000_000
DRY_ADDR = "0x00000000000000000000000000000000000fb1e7"    # 仮の置き場所（共有の契約がこのチェーンに未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e7"   # 仮の owner（eth_call の from に使うだけ）
BIG = 2 ** 200               # 試算の minProfit。必ず足りないので NoProfit(got, need) で取り消され、got が利益

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
MIN_CHUNK = 125
LOG_LAG = 2                  # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 6
BACK_CHUNKS = 20
FWD_START = 2000
MAX_BORROWERS = 12000
MC_CHUNK = 100
SWEEP_CHUNKS = 6
HOT_HF = 1.10
HOT_N = 400
HOT_MIN_USD = 20.0
MAX_CANDIDATES = 4
MAX_ROUTES = 8
SIZES = ((1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 40), (1, 80))      # 返済額（借入に対する割合）
REFINE = ((3, 2), (3, 4))
PROBE = (1, 10)
PROBE2 = (1, 1)              # 小さい借金は一部だけ返せない（残りが塵になる）ので、全部返す額でも比べる
TOP_ROUTES = 2
MIN_DEBT_USD = 0.5
HEAVY_BUDGET_SEC = 6
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 25
GAS_FALLBACK = 1_500_000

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
STEP = "(address,address,address,uint256,bytes)"      # 共有の実行契約の手順：to・cb・balToken・pos・data（live/shared/README.md）
S_RUN = sel("run(" + STEP + "[],address,uint256,address[])")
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
S_ALGPOOL = sel("poolByPair(address,address)")
S_PAIR = sel("getPair(address,address)")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
E_PAY = sel("TokenFailed(address)")
E_ERROR = sel("Error(string)")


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


def unwrap(d):
    """取り消しの中身から、いちばん奥の理由を取り出す → (手順の番号の列, 奥のデータ)。StepFailed は入れ子になる（フラッシュの中の手順）。"""
    path = []
    while d[:4] == E_STEP and len(path) < 6:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            break
        path.append(i)
    return path, d


def classify_revert(e):
    """試算の取り消し → (理由コード, 細かい名前)。利益が読めた時は ("profit", 額)。"""
    raw = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    path, d = unwrap(raw)
    if not path and d[:4] == E_NOPROFIT and len(d) >= 68:
        return "profit", word_int(d[4:])
    if not raw:
        return ("sim_revert_protocol", "revert_no_data") if "revert" in str(e).lower() else (rpc_kind(e), "rpc")
    name = "0x" + d[:4].hex() if d else "no_data"
    if d[:4] == E_ERROR:
        try:
            name = decode(["string"], d[4:])[0][:40]
        except Exception:  # noqa: BLE001
            pass
    name = ".".join(map(str, path)) + ":" + name
    # 中の手順は 0＝承認・1＝清算・2＝承認を 0 に戻す・3 から＝売る。外の手順は 0＝借りる・1 から＝利益を換える
    swap = (len(path) >= 2 and path[1] >= 3) or (len(path) == 1 and path[0] >= 1)
    return ("sim_revert_swap" if swap else "sim_revert_protocol"), name


# ---------- 試算する取引 ----------

def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def dry_override():
    """共有の実行契約（owner だけ仮のもの）を仮の番地に置く state override。"""
    return {DRY_ADDR: {"code": RUNTIME}}


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（受け取る通貨の量。利益の道があれば USDC、無ければ借りた通貨）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def fn(sig, *args):
    types = sig[sig.index("(") + 1:-1]
    return sel(sig) + encode(types.split(","), list(args))


def swap_steps(tok, route, me):
    """tok を持っている分だけ全部、route の順に売る手順。hop = [呼ぶ先, 種類, 受け取る通貨, 補足]。
    種類：0＝Uniswap v3 型・Algebra 型（払うのは呼び返しの中）、3＝v2 のルーター、5＝Curve（補足 = 番号 [i, j]）、6＝ERC-4626 の引き出し。"""
    st = []
    for to, kind, out, aux in route:
        if kind == 0:
            z = int(tok, 16) < int(out, 16)
            st.append((to, to, tok, 68, fn("swap(address,bool,int256,uint160,bytes)", me, z, 0, SQRT_MIN if z else SQRT_MAX, b"")))
        elif kind == 6:
            st.append((to, ZERO, tok, 4, fn("redeem(uint256,address,address)", 0, me, me)))
        else:
            st.append((tok, ZERO, tok, 36, fn("approve(address,uint256)", to, 0)))
            if kind == 3:
                st.append((to, ZERO, tok, 4, sel("swapExactTokensForTokens(uint256,uint256,address[],address,uint256)")
                           + encode(["uint256", "uint256", "address[]", "address", "uint256"], [0, 0, [tok, out], me, 2 ** 60])))
            else:
                st.append((to, ZERO, tok, 68, fn("exchange(int128,int128,uint256,uint256)", aux[0], aux[1], 0, 0)))
        tok = out
    return st


def flash_step(flash, debt, amount, inner, me):
    """借りる手順。flash = [種類, 貸し手]。種類：simple＝Aave v3 の flashLoanSimple、v2＝Aave v2 の flashLoan、3156＝通貨自身の発行、
    v3＝Uniswap v3 のプールの flash（貸し借りの側でフラッシュローンが閉じている市場で使う。補足 = 借りる通貨が token0 か）。"""
    kind, lender = flash[0], flash[1]
    body = encode([STEP + "[]"], [inner])
    if kind == "simple":
        d = fn("flashLoanSimple(address,address,uint256,bytes,uint16)", me, debt, amount, body, 0)
    elif kind == "v2":
        d = fn("flashLoan(address,address[],uint256[],uint256[],address,bytes,uint16)", me, [debt], [amount], [0], me, body, 0)
    elif kind == "3156":
        d = fn("flashLoan(address,address,uint256,bytes)", me, debt, amount, body)
    else:
        a0, a1 = (amount, 0) if flash[2] else (0, amount)
        d = fn("flash(address,uint256,uint256,bytes)", me, a0, a1, encode(["uint256", "uint256", STEP + "[]"], [a0, a1, inner]))
    return (lender, lender, ZERO, 0, d)


def run_data(flash, coll, debt, user, amount, route, exit_, min_profit, me=DRY_ADDR, count=None):
    """共有の実行契約の run(...) の calldata（本番で送るのと同じ形）。me = 実行契約の番地。
    借りる → 返済して担保を受け取る（liquidationCall）→ 担保を全部売る → 借りた分を返す → 残り（利益）を換金できるお金に換える。
    count を渡すと、その通貨の残りを数える（担保の売れ残りの確認）。"""
    inner = [(debt, ZERO, ZERO, 0, fn("approve(address,uint256)", POOL, amount)),
             (POOL, ZERO, ZERO, 0, fn("liquidationCall(address,address,address,uint256,bool)", coll, debt, user, amount, False)),
             (debt, ZERO, ZERO, 0, fn("approve(address,uint256)", POOL, 0))] + swap_steps(coll, route, me)
    steps = [flash_step(flash, debt, amount, inner, me)] + swap_steps(debt, exit_, me)
    paid = count or (exit_[-1][2] if exit_ else debt)
    sweep = [t for t in dict.fromkeys([coll, debt] + [h[2] for h in route] + [h[2] for h in exit_]) if t != paid]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [steps, paid, min_profit, sweep])


def exits_for(state, debt, now):
    """利益の道の候補（借入の資産 → CASH_OUT）。借入がそのまま換金できるお金なら [[]]（換えない）。見つからなければ []。"""
    if debt in NO_EXIT:
        return [[]]
    return [r for r in routes_for(state, debt, CASH_OUT, now) if r][:2]


def paid_usd(profit, best, pair, prices, unit, base_usd):
    """試算の利益をドルにする。USDC で受け取るときはオラクルの USDC の値段（無ければ 1 ドル）、替えないときは借入の通貨の値段。"""
    if best["paid"] == pair["debt"]:
        return value_usd(profit, pair["debt_dec"], prices.get(pair["debt"], 0), unit, base_usd)
    px = prices.get(CASH_OUT, 0)
    return value_usd(profit, CASH_DEC, px, unit, base_usd) if px > 0 else profit / 10 ** CASH_DEC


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

def pool_queries(a, b):
    ab = encode(["address", "address"], [a, b])
    out = [(f, S_V3POOL + ab + encode(["uint24"], [x]), 0, None) for f in V3_FACTORIES for x in V3_FEES]
    out += [(f, S_CLPOOL + ab + encode(["int24"], [x]), 0, None) for f in CL_FACTORIES for x in CL_TICKS]
    out += [(f, S_ALGPOOL + ab, 0, None) for f in ALG_FACTORIES]
    return out + [(f, S_PAIR + ab, 3, router) for f, router in V2_ROUTERS]


def direct_pools(a, b):
    """a → b の直の売り場 [[呼ぶ先, 種類, 補足, プール]]。決め打ちの売り場（EDGES）が先、あとは b の残高が多い順（深いプールから試す）。"""
    a, b = a.lower(), b.lower()
    fixed = [[to, kind, aux, to] for x, y, to, kind, aux in EDGES if (x, y) == (a, b)]
    qs = pool_queries(a, b)
    res = multicall([(f, d) for f, d, _, _ in qs]) if qs else []
    out = []
    for (_, _, kind, router), (ok, ret) in zip(qs, res):
        p = word_addr(ret[:32]) if ok and len(ret) >= 32 else ZERO
        if p != ZERO and p not in [o[3] for o in out]:
            out.append([router or p, kind, None, p])
    if out:
        bal = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in multicall([(b, S_BALANCE + addr_word(o[3])) for o in out])]
        out = [o for d, o in sorted(zip(bal, out), key=lambda x: -x[0]) if d > 0]
    return fixed + out


def find_routes(coll, debt):
    """担保の資産 → 借入の資産のルート候補。直の売り場、中継の通貨 1 つ、無ければ 2 つ。"""
    coll, debt = coll.lower(), debt.lower()
    if coll == debt:
        return [[]]
    fixed = [[list(h) for h in r] for r in FIXED.get((coll, debt), ())]
    memo = {}

    def best(a, b):
        if (a, b) not in memo:
            memo[a, b] = direct_pools(a, b)
        return memo[a, b]

    hop = lambda p, out: [p[0], p[1], out, p[2]]  # noqa: E731
    routes = [[hop(p, debt)] for p in best(coll, debt)[:4]]
    mids = [m for m in MIDS if m not in (coll, debt)]
    for m in mids:
        if best(coll, m) and best(m, debt):
            routes.append([hop(best(coll, m)[0], m), hop(best(m, debt)[0], debt)])
    if len(routes) < 3:
        for m in mids:
            for n in mids:
                if m != n and best(coll, m) and best(m, n) and best(n, debt):
                    routes.append([hop(best(coll, m)[0], m), hop(best(m, n)[0], n), hop(best(n, debt)[0], debt)])
    return (fixed + routes)[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = find_routes(coll, debt)
    state["routes"][key] = {"t": now, "r": r}
    return r


def v3_lenders(state, debt, now):
    """debt を貸せる Uniswap v3 のプール（flash）[["v3", プール, token0 か]]。残高の多い順。"""
    c = state.setdefault("lenders", {}).get(debt)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    ps = []
    for m in dict.fromkeys(MIDS + FLASH_PARTNERS):
        if m != debt and V3_FACTORIES:
            qs = [q for q in pool_queries(debt, m) if q[0] in V3_FACTORIES]
            ps += [(word_addr(r[:32]), int(debt, 16) < int(m, 16)) for ok, r in multicall([(q[0], q[1]) for q in qs]) if ok and len(r) >= 32]
    ps = [p for p in dict.fromkeys(ps) if p[0] != ZERO]
    bal = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in multicall([(debt, S_BALANCE + addr_word(p)) for p, _ in ps])] if ps else []
    r = [["v3", p, t0, d] for d, (p, t0) in sorted(zip(bal, ps), reverse=True) if d > 0][:6]
    state["lenders"][debt] = {"t": now, "r": r}
    return r


def flashes_for(state, debt, amount, route, exit_, now):
    """借り先の候補。売る道で使うプールからは借りられない（同じプールは 1 つの呼び返しの間、鍵が掛かる）。
    12-27：換金の道（exit_）は返し終わって鍵が外れてから通るので（run_data の外側の手順）、そのプールからは借りてよい。"""
    used = {h[0] for h in route}
    out = [list(f) for f in FLASH if f[0] != "v3" and (f[0] != "3156" or f[1] == debt)]
    if any(f[0] == "v3" for f in FLASH):
        out += [f for f in v3_lenders(state, debt, now) if f[1] not in used and f[3] > amount]      # 何本試すかは simulate が決める
    return out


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
    # gnosis-only ここから
    # 12-25：Gnosis では「借りて同じ取引で返す」人が 1,000 ブロックに 1,925 組いて（公開 RPC で数えた。Borrow 1,925・Repay 1,925・全部が同じ取引・同じ人）、
    # 12,000 人の枠を埋めていた（サーバーの 4 回目：accounts_known 3,000・with_debt 0）。同じ取引で Borrow と Repay が同じ数の人は、借金が残らないので入れない。
    # 12-27：件数だけでなく、通貨ごとの額も同じ（端数 2 まで）ときだけ外す（前は、100 借りて 10 だけ返した人・別の通貨の借金を返した人まで外していた）
    pair = {}
    for lg in logs:
        t = lg.get("topics") or [""]
        if t[0] in USER_TOPICS and len(t) >= 3:
            d, lent = bytes.fromhex((lg.get("data") or "0x")[2:]), t[0] in (T_BORROW_V3, T_BORROW_V2)
            c = pair.setdefault((lg.get("transactionHash"), t[2][-40:].lower()), [0, 0, {}])
            c[0 if lent else 1] += 1
            c[2][t[1]] = c[2].get(t[1], 0) + (word_int(d, 1) if lent else -word_int(d))      # この取引の後に残る借入
    # gnosis-only ここまで
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        if t[0] in USER_TOPICS and len(t) >= 3:
            # gnosis-only ここから
            c = pair[(lg.get("transactionHash"), t[2][-40:].lower())]
            if lg.get("transactionHash") and c[0] > 0 and c[0] == c[1] and all(abs(x) <= 2 for x in c[2].values()):
                continue
            # gnosis-only ここまで
            b = "0x" + t[2][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t[0] == T_LIQ and len(t) >= 4 and len(d) >= 96:
            b = "0x" + t[3][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": b,
                         "coll": "0x" + t[1][-40:].lower(), "debt": "0x" + t[2][-40:].lower(), "amount": word_int(d)})
    return borrowers, liqs


def apply_seed(state, known):
    """12-24 に数えた借り手（SEED）を 1 回だけ入れる。SEED_TO までは読み終わっているので、さかのぼらない。
    12-27：入れ終わった印は中身の指紋で持つ（前は人数だけで、同じ人数のまま入れ替えた一覧が入らなかった）。"""
    sig = kec((",".join(SEED) + "|" + str(SEED_TO)).encode()).hex()[:16]
    if state.get("seed_sig") == sig:
        return
    for u in SEED:
        known.setdefault(u, 0)
    if SEED_TO > 0:
        state["back_floor"] = max(state["back_floor"], min(SEED_TO, state["back"]))
    state["seed_sig"] = sig


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = state["back"] = max(0, tip - FWD_START)
        state["back_floor"] = max(0, BACK_FLOOR)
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
        seen.update(read_accounts(state, list(dict.fromkeys(hot + todo))))
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "accounts:" + str(e)[:120])
        seen.update(read_accounts(state, hot[:MC_CHUNK]))       # 重いときも、いちばん割れそうな人だけは読む
    # gnosis-only ここから
    # 借金が 0 と読めた人は枠から外す（もう一度借りれば、前向きのログでまた入る）。前は 0 の人が枠に残り、本当の借り手が入れなかった
    gone = [b for b, v in seen.items() if v is None]
    for b in gone:
        seen.pop(b)
        known.pop(b, None)
    state["dropped_zero"] = state.get("dropped_zero", 0) + len(gone)
    # gnosis-only ここまで
    live = {b: v for b, v in seen.items() if v}
    near = sorted((v[1], b) for b, v in live.items() if v[0] >= HOT_MIN_USD and v[1] >= 1)[:3]
    res.update({"hot": len(hot), "accounts_known": len(seen), "with_debt": len(live), "dropped_zero": state["dropped_zero"], "debt_total_usd": round(sum(v[0] for v in live.values())),
                "nearest": [{"user": b, "hf": round(h, 5), "debt_usd": round(live[b][0], 2)} for h, b in near]})
    fresh = set(hot) | set(todo)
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


def try_run(data, override, block):
    """本番と同じ calldata を eth_call → ("profit", 額) か (理由コード, 名前)。"""
    try:
        call(DRY_ADDR, data, frm=DRY_OWNER, override=override, block=block)
        return "sim_revert_protocol", "no_revert"        # minProfit が BIG なので、ここには来ない
    except Exception as e:  # noqa: BLE001
        return classify_revert(e)


def simulate(state, user, pair, now, deadline, reverts, block="latest", extra=None):
    """本番と同じ取引を eth_call。→ 最良の {flash, route, amount, profit, exit}（全部取り消しなら None）。extra は下見用の追加の state override。"""
    coll, debt = pair["coll"].lower(), pair["debt"].lower()
    routes = routes_for(state, coll, debt, now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = {**dry_override(), **(extra or {})}
    exits = exits_for(state, debt, now)              # 利益の道。無ければ換えずに試算する（その機会の依頼は出さない）
    refused, late = {}, []                           # 貸すのを断ったプール → 断られた額、換金の手順まで進んで落ちた道

    def attempt(route, num, den, ex=None):
        amount = pair["amount"] * num // den
        ex = (exits[0] if exits else []) if ex is None else ex
        best = None
        flashes = flashes_for(state, debt, amount, route, ex, now) if amount > 0 else []
        if amount > 0 and not flashes:
            reverts.append(("sim_revert_route", "no_flash"))
        lent = 0
        for fl in flashes:
            if time.time() > deadline or lent >= 2:      # v3 のプールは、貸してくれた 2 本まで。12-27：断られた分は数えず次に深いプールへ（前は上位 2 本が断ると、3 本目を試さなかった）
                break
            if amount >= refused.get(fl[1], amount + 1):
                continue
            kind, got = try_run(run_data(fl, coll, debt, user, amount, route, ex, BIG), override, block)
            if fl[0] == "v3" and kind != "profit" and got.startswith("0:") and got != "0:0x" + E_PAY.hex():      # 0: ＝貸し手の所で落ちた（E_PAY は返す額が足りない方）
                refused[fl[1]] = amount
            else:
                lent += fl[0] == "v3"
            if ex and (got == 0 if kind == "profit" else kind == "sim_revert_swap" and not got.startswith("0.")):
                late.append(route)
            if kind != "profit":
                reverts.append((kind, got))
            elif got == 0:
                reverts.append(("sim_negative", "NoProfit"))
            elif best is None or got > best["profit"]:
                best = {"flash": fl, "route": route, "amount": amount, "profit": got, "exit": ex,
                        "paid": ex[-1][2] if ex else debt, "sendable": bool(exits)}
        return best

    # 先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える（全部の組を試すと時間が足りない）
    probe = lambda rs: [g for g in (attempt(rt, *PROBE) for rt in rs) if g] or [g for g in (attempt(rt, *PROBE2) for rt in rs) if g]  # noqa: E731
    got = probe(routes)
    if not got and late and len(exits) > 1:          # 12-27：換金の 1 本目の道だけが通らない → 担保は売れた道を、2 本目の換金の道で試し直す
        exits, routes = exits[1:], [rt for rt in routes if rt in late]
        got = probe(routes)
    for rt in [g["route"] for g in sorted(got, key=lambda g: -g["profit"])[:TOP_ROUTES]] or routes[:1]:
        got += [g for g in (attempt(rt, *sz) for sz in SIZES if sz != PROBE) if g]
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    for num, den in REFINE:
        g = attempt(top["route"], num * top["amount"], den * pair["amount"]) if num * top["amount"] <= den * pair["amount"] else None
        got += [g] if g else []
    top = max(got, key=lambda g: g["profit"])
    for ex in exits[1:]:
        g = attempt(top["route"], top["amount"], pair["amount"], ex)
        got += [g] if g else []
    short = []                                           # 担保が残った（道, 額）
    for top in sorted(got, key=lambda g: -g["profit"]):  # 12-27：利益の大きい順に確かめ、残らない案を選ぶ（前は首位だけを見て、次の案も捨てていた）
        if coll in (top["paid"], debt):
            return top
        if short and time.time() > deadline:
            break
        if any(rt == top["route"] and top["amount"] >= a for rt, a in short):      # もっと小さい額で残った道
            continue
        # プールの売り切れで担保が残る取引は送らない（換金できないトークンを手元に残さない）
        kind, left = try_run(run_data(top["flash"], coll, debt, user, top["amount"], top["route"], top["exit"], BIG, count=coll), override, block)
        if kind != "profit":                             # 残りを読めなかった：売れ残りとは数えない。確かめられないので、この回は出さない
            reverts.append((kind, left))
            return None
        if left == 0:
            return top
        reverts.append(("sim_revert_swap", "leftover_collateral"))
        short.append((top["route"], top["amount"]))
    return None


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """担保がいちばん大きい資産と 2 番目の担保の両方で試し、利益の大きい方を選ぶ（12-05 の 0x67ca4970… は 2 番目の WETH の方が売り場が深かった）。→ (pair, best)"""
    pair = pick_pair(positions, prices, state["unit"], base_usd)
    best = simulate(state, user, pair, now, deadline, reverts)
    alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"])
    if alt and alt["coll_usd"] >= 0.1 * pair["coll_usd"]:
        b2 = simulate(state, user, alt, now, deadline, reverts)
        if b2 and (best is None or b2["profit"] > best["profit"]):      # 借入の通貨は同じなので、そのまま比べられる
            return alt, b2
    return pair, best


def gas_of(best, pair, user):
    data = run_data(best["flash"], pair["coll"].lower(), pair["debt"].lower(), user, best["amount"], best["route"], best["exit"], 1)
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
        gas_price = int(rpc("eth_gasPrice", []), 16) or 10 ** 9      # 12-29：Gnosis は 500 wei 未満の回がある。0 と返ったら 1 gwei とみなす（ただとは数えず、止まりもしない）
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    tried = {b: t for b, t in state.get("tried", {}).items() if b in bad_set}
    state["tried"] = tried
    # 12-27：前に試したのが古い人から（通らない 4 人がずっと枠を占めない）。12-29：いちばん大きい人（借入 × 健全度＝担保のおよその額）は毎回試し、残りの枠は
    # HOT_MIN_USD 以上の人を先にする（試した控えはその回に読まない人の分が消えるので、小口が「まだ試していない人」として毎回前に出て、大きい人が後回しになっていた）
    ready = sorted((x for x in bad if x[0] not in skip), key=lambda x: -x[1] * x[2])
    todo = ready[:1] + sorted(ready[1:], key=lambda x: (x[1] * x[2] / 1e18 < HOT_MIN_USD, tried.get(x[0], 0)))[:MAX_CANDIDATES - 1]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0 or gas_price <= 0:      # 12-27：ガス単価 0（読み違い）を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "基準通貨かネイティブの価格かガス単価が取れない")
            continue
        try:
            positions = positions_of(state, user)
            pair = pick_pair(positions, prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:      # 割れているのに担保か借入が見えない＝値段か残高が欠けた。12-27：6 時間休ませず、次の回に読み直す
            fail(res, "price_unreliable")
            skip[user], tried[user] = t0 + SKIP_FAIL_SEC, t0
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
            blind = any(prices.get(p["asset"], 0) <= 0 for p in positions)      # 大きい方の値段だけが欠けて、小さく見えているかもしれない
            fail(res, "price_unreliable" if blind else "dust_skipped")
            skip[user], tried[user] = t0 + (SKIP_FAIL_SEC if blind else SKIP_DUST_SEC), t0
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            pair, best = best_of(state, user, positions, prices, base_usd, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        if best or any(not k.startswith("rpc_") for k, _ in reverts):      # 通信の失敗だけの回は「試した」に数えない
            tried[user] = t0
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
            continue
        gas, gas_src = gas_of(best, pair, user)
        p_usd = paid_usd(best["profit"], best, pair, prices, state["unit"], base_usd)      # 受け取る通貨（USDC）で数える
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "flash": best["flash"][0], "amount": best["amount"], "hops": len(best["route"]), "paid": best["paid"], "exit_hops": len(best["exit"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if not best["sendable"]:      # 利益を USDC に替える道が無い → 借入の通貨が手元に残る取引になるので、依頼を出さず数えもしない
            fail(res, "sim_revert_route")
            revert_detail["no_cash_exit"] = revert_detail.get("no_cash_exit", 0) + 1
            c["result"] = "no_cash_exit"
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。手順の中に実行契約の番地が要るので、共有の契約がこのチェーンに置かれるまでは出さない（wait_executor に数える）。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す）
        me = executor()
        if me is None:
            res["wait_executor"] = res.get("wait_executor", 0) + 1
        ep = eps.get(user)
        if me and not (ep and ep.get("sent")):      # 同じ機会の依頼は 1 回だけ出す
            data = run_data(best["flash"], pair["coll"].lower(), pair["debt"].lower(), user, best["amount"], best["route"], best["exit"],
                            min_profit_floor(best["profit"], p_usd, cost), me)
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル", "data": "0x" + data.hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if me:
            eps[user]["sent"] = 1
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "routes_known": len(state.get("routes", {})), "executor": executor(),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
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


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e781565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e71614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e7906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e716146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e783610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e783610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
