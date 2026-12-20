"""fb_hold_aavefork_gnosis：Gnosis の Aave 型フォーク（プール 0xfb9b4965…fdb3）で「自己資金で返済して、担保をそのまま受け取って持つ」清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-17、定期の bot 作り）。実資金なし・送信なし・鍵なし。本番用の契約は無い（paper のみ。依頼も出さない）。
まねた相手（notes/earners/2026-12-17-gnosis-0x10497611.md、wiki status/markets.json の aave_auto_gnosis_0xfb9b49、12-17 の 24 時間。
u_earner_verify の plausible_evented に入っている相手。数字はサーバーの u_liq_missed が受領書から出したもので、私はこの作業場からチェーンを読めていない）：
  清算者の契約 0x10497611ee6524d75fc45e3739f472f83e282ad5（呼び出し先 0x781388759eacb9892f60d77d9a99c9be2f7f4ada・関数 0x710a9f68、
  送信者 0x5c5baf14d3f210e2cd1ff159ce74ce58d714fa01）。プールの liquidationCall を、フラッシュ無し・スワップ無しで呼ぶ（返済は自分の USDC）。
  証拠の取引 0xbd46fe904b5fce22fb0cccd6c32c3916342e7cd5cbb5609cdd7cf03d52f0820f（ブロック 49818885）：1 つの取引で清算 2 回。
  返済 227 USDC（借り手 0x5c7e96e9…6594）で +22.70 ドル、返済 40 USDC（借り手 0x064e9dd1…6630）で +4.00 ドル。
  担保は 0xd3dff217818b4f33eb38a243158fbed2bbb029d3、借入は USDC 0xddafbb505ad214d7b80b1f830fccc89b60fb7a83。
  どちらも清算できる状態になってから 300 秒より後。市場の行：清算 3 件・清算者 2 人・遅くても取れた額 26.69 ドル。
重複なし：このプールを試算する単位は無い（liq_flash_l2 の targets に gnosis は無い。liq_paper_aave の gnosis は Aave v3 本家 0xb5020155… と Spark）。
やること（1 回 = 60 秒ごと。相手は 5 分より後に取っているので、ブロック単位の速さは要らない）：
  1. プールの getReservesList()・オラクル・各資産の aToken／借入トークンを読む（v2 型・v3 型のどちらの並びでも読む。読めなければ market_config_bad）。
  2. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へ少しずつさかのぼる。相手が清算した借り手は最初から入れておく）。
  3. getUserAccountData で healthFactor < 1 の借り手を見つけ、借入が最大の資産・担保が大きい順に 2 つまでを選ぶ。
  4. プールの liquidationCall(担保, 借入, 借り手, 返済額, false) を仮の送り主から eth_call する。仮の送り主には state override で
     借入の資産の残高とプールへの承認だけを置く（＝ 自己資金を持っている場合と同じ取引）。リバートしなければ先へ進む。
  5. 受け取る量は推定しない：同じ liquidationCall を Multicall3 から呼ぶ形（Multicall3 に残高と承認を置く）で、前後の残高の差
     （払った借入の資産・受け取った担保）を 1 回の eth_call の中で測る。担保そのものが引き出せないときは aToken で受け取る形も測る。
  6. 受け取りと支払いをフォークのオラクル価格でドルにし、ガス代（見積もり × gasPrice。xDAI は 1 ドルと置く）を引く ＝ 純益。
  7. 2 通りを試算する：元手の上限（CAPITAL_USD）までの返済と、借入の全部（プールが上限で切る）。est_net_usd・sim_positive_step に数えるのは
     元手の上限までの分で、担保そのもの（aToken でなく）を受け取れ、かつ受け取る担保が「売れると分かっている資産」（USDC・WXDAI・WETH・
     借入と同じ資産）のものだけ。それ以外の担保は not_sellable として数えず、額だけ unsold_hold_usd_now に出す
     （12-17 17:45 の P59 と同じ考え：売り先の無い担保をオラクル価格でプラスに数えない。Gnosis の DEX のアドレスがリポジトリに無いので、
     見積もりの呼び出しはまだ入れていない）。
  8. 他人の清算（LiquidationCall）と見比べて、先に見つけていたか（won_race / lost_race / unknown）を記録する。
正直な限界：純益は「担保をフォークのオラクル価格で持てる」前提の値（売値ではない）。担保 0xd3dff217… が何のトークンか・売れるか・
  送金に制限があるかは未確認（受け取りの eth_call が通るかどうかだけがここで分かる）。プールが何のプロトコルかも未確認。
  相手の例の担保（0xd3dff217…）は「売れると分かっている資産」に入れていないので、同じ形の機会は not_sellable に出る（プラスには数えない）。
  本番にするには自己資金と、持った担保をどうするかの決めが要る（オーナーの判断）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して試算するだけ。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_hold_aavefork_gnosis"
CHAIN = "gnosis"
RELAY = "http://127.0.0.1:8545/paper/gnosis"

# ---------- 市場ごとの設定（このクラウドの作業場からはチェーンを読めないので、起動のたびにオンチェーンで確かめる） ----------
POOL = "0xfb9b496519fca8473fba1af0850b6b8f476bfdb3"       # 貸し出しプール（markets.json の addr）
EARNER = "0x10497611ee6524d75fc45e3739f472f83e282ad5"
EARNERS = (EARNER,)
EVIDENCE_TX = "0xbd46fe904b5fce22fb0cccd6c32c3916342e7cd5cbb5609cdd7cf03d52f0820f"
EVIDENCE_COLL = "0xd3dff217818b4f33eb38a243158fbed2bbb029d3"      # 相手が受け取った担保
USDC = "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83"               # 相手が返済した資産
WXDAI = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"
EVIDENCE_ASSETS = (EVIDENCE_COLL, USDC)                           # プールの資産の一覧に入っているかを毎回出す
SEED_USERS = ("0x5c7e96e9bccaeec2b9fab1754ccf7461e2a26594", "0x064e9dd19e02c6bddf471f0db6f50ce3625d6630",
              "0x97e7634be705079ad6769904b1babd82960df851")       # 12-17 に清算された借り手（markets.json の証拠）
WETH = "0x6a023ccd1ff6f2045c3309768ead9e68f978f6e1"               # Gnosis の WETH（liq_paper_aave/markets.json と同じ）
STABLES = (USDC, WXDAI)                                           # 基準通貨（ドルか別の通貨か）を見分けるのに使う
LIQUID = (USDC, WXDAI, WETH)                                      # 売れると分かっている資産。これ以外の担保はプラスに数えない（P59）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
NATIVE_USD = 1.0             # ガスは xDAI で払う。1 ドルと置く（ガス代の換算だけに使う）

CAPITAL_USD = 10.0           # 元手の上限（fb_morpho_hold_base と同じ。これを超える返済は est_net_usd に入れない）
MAX_BONUS = 1.5              # 受け取り ÷ 支払いがこれを超えたら価格の読み違いとして数えない
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の送り主（eth_call の from に使うだけ）
BIG = 10 ** 30               # 仮に置く残高・承認
SLOTS = tuple(range(0, 13)) + (51, 52, 101, 102)            # ERC20 の残高・承認の mapping がありそうな slot
ZERO = "0x" + "0" * 40

MARKET_TTL = 6 * 3600
LOG_CHUNK = 10000            # 1 回の eth_getLogs の幅（断られたら半分にする）
MIN_CHUNK = 500
LOG_LAG = 2                  # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 4
BACK_CHUNKS = 3
FWD_START = 20000
BACK_MAX = 1_600_000         # さかのぼる上限（約 90 日。Gnosis は 5 秒に 1 ブロック）
MAX_BORROWERS = 4000
MC_CHUNK = 150
MAX_CANDIDATES = 6           # 1 回に試算する借り手の数
MAX_COLLS = 2                # 1 人の借り手で試す担保の数
MIN_DEBT_USD = 0.5           # これ未満の借入は塵として試算しない
STEP_BUDGET_SEC = 40
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 600_000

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
S_LIQCALL = sel("liquidationCall(address,address,address,uint256,bool)")           # プールの清算の関数（0x00a718a9）
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_PROVIDER_V3 = sel("ADDRESSES_PROVIDER()")
S_PROVIDER_V2 = sel("getAddressesProvider()")
S_ORACLE = sel("getPriceOracle()")
S_UNIT = sel("BASE_CURRENCY_UNIT()")
S_RDATA = sel("getReserveData(address)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_PRICE = sel("getAssetPrice(address)")
S_DECIMALS = sel("decimals()")
S_BALANCE, S_ALLOWANCE = sel("balanceOf(address)"), sel("allowance(address,address)")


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


def try_aggregate(calls, override=None):
    """12-20：中継の既定のガス上限を超えると「out of gas」で回ごと落ちていた（成績表の last_error、
    errors 476/955）。そのときは半分に割って読み直す（1 件まで割っても重いならそのまま失敗を上げる）。"""
    part = [(c[0], bytes(c[1])) for c in calls]
    try:
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), override=override)
        return decode(["(bool,bytes)[]"], ret)[0]
    except RpcError as e:
        m = str(e).lower()
        if len(part) > 1 and ("out of gas" in m or "gas required exceeds" in m):
            h = len(part) // 2
            return list(try_aggregate(calls[:h], override)) + list(try_aggregate(calls[h:], override))
        raise


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        out += try_aggregate(calls[i:i + MC_CHUNK])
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


# ---------- 計算 ----------

def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei):
    """(ガス代のドル, 純益)。Gnosis は L1 に載せる分が無い。"""
    cost = gas * gas_price_wei / 1e18 * NATIVE_USD
    return cost, profit_usd - cost


def base_usd_of(prices, unit):
    """基準通貨のドル。ステーブル（USDC・WXDAI）のオラクル価格が 1 前後ならドル建て、違えばその逆数。分からなければ 0。"""
    for s in STABLES:
        p = prices.get(s.lower(), 0) / unit
        if p > 0:
            base = 1.0 if 0.9 < p < 1.1 else 1.0 / p
            return base if 0 < base < 100000 else 0.0
    return 1.0 if unit == 10 ** 8 else 0.0       # Aave v3 型の既定（ドル建て・8 桁）


def pick_pairs(positions, prices, unit, base_usd):
    """借り手の建玉から（借入の資産, 担保の資産）の組を選ぶ。借入はドルで最大、担保はドルで大きい順に MAX_COLLS 個まで。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
    if not debts or not colls:
        return []
    d = max(debts, key=lambda p: val(p, "debt"))
    out = []
    for c in sorted(colls, key=lambda p: -val(p, "coll"))[:MAX_COLLS]:
        out.append({"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"], "coll_dec": c["dec"],
                    "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)})
    return out


def capped(amount, decimals, price, unit, base_usd, cap_usd):
    """返済額を元手の上限（ドル）までに切る。"""
    one = value_usd(10 ** decimals, decimals, price, unit, base_usd)
    if one <= 0:
        return 0
    return min(amount, int(cap_usd / one * 10 ** decimals))


# ---------- 試算する取引 ----------

def liq_data(coll, debt, user, amount, receive_atoken=False):
    """本番で送るのと同じ calldata（プールの liquidationCall。返済は送り主から引き取られる）。"""
    return S_LIQCALL + encode(["address", "address", "address", "uint256", "bool"], [coll, debt, user, amount, receive_atoken])


def funds_override(token, owner, spender):
    """owner に、借入の資産の残高と spender への承認を置く state override（mapping の slot を一通り）。"""
    diff, big = {}, "0x" + BIG.to_bytes(32, "big").hex()
    for i in SLOTS:
        inner = kec(encode(["address", "uint256"], [owner, i]))
        diff["0x" + inner.hex()] = big
        diff["0x" + kec(encode(["address", "bytes32"], [spender, inner])).hex()] = big
    return {token: {"stateDiff": diff}}


def funded(state, token, owner):
    """override で残高と承認が本当に置けたか（置けないトークンは試算しない）。結果は覚えておく。"""
    memo = state.setdefault("funded", {})
    key = token + "|" + owner.lower()
    if key not in memo:
        ov = funds_override(token, owner, POOL)
        try:
            bal = word_int(call(token, S_BALANCE + addr_word(owner), override=ov))
            alw = word_int(call(token, S_ALLOWANCE + addr_word(owner) + addr_word(POOL), override=ov))
            memo[key] = bool(bal >= BIG and alw >= BIG)
        except RpcError:
            memo[key] = False
    return memo[key]


def simulate(pair, user, amount):
    """本番と同じ取引（仮の送り主 → プール.liquidationCall、担保そのものを受け取る）。リバートなら RpcError。→ calldata"""
    data = liq_data(pair["coll"], pair["debt"], user, amount, False)
    call(POOL, data, frm=DRY_OWNER, override=funds_override(pair["debt"], DRY_OWNER, POOL))
    return data


def measure(pair, user, amount, recv_token, receive_atoken):
    """同じ liquidationCall を Multicall3 から呼び、前後の残高の差を 1 回の eth_call の中で測る。
    → (払った借入の資産, 受け取った recv_token)。清算がリバートしたら RpcError（中の理由を data に入れる）。"""
    me = addr_word(MULTICALL3)
    data = liq_data(pair["coll"], pair["debt"], user, amount, receive_atoken)
    bal = [(pair["debt"], S_BALANCE + me), (recv_token, S_BALANCE + me)]
    res = try_aggregate(bal + [(POOL, data)] + bal, override=funds_override(pair["debt"], MULTICALL3, POOL))
    ok_l, ret_l = res[2]
    if not ok_l:
        raise RpcError({"code": 3, "message": "execution reverted", "data": "0x" + bytes(ret_l).hex()})
    if not all(ok and len(r) >= 32 for ok, r in (res[0], res[1], res[3], res[4])):
        raise RpcError({"code": 3, "message": "execution reverted: balanceOf", "data": "0x"})
    d0, c0, d1, c1 = word_int(res[0][1]), word_int(res[1][1]), word_int(res[3][1]), word_int(res[4][1])
    if recv_token.lower() == pair["debt"].lower():       # 担保と借入が同じ資産：差し引きしか見えない。支払いは頼んだ額と置く
        return amount, amount + (d1 - d0)
    return d0 - d1, c1 - c0


def gas_of(pair, data):
    tx = {"from": DRY_OWNER, "to": POOL, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", funds_override(pair["debt"], DRY_OWNER, POOL)]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


# ---------- 市場・借り手（fb_liq_aavefork_poly_15ec から写した） ----------

def reserve_tokens(ret):
    """getReserveData の戻り値 → (aToken, stableDebt, variableDebt)。v3 は 8 番目の語が id（小さい数）、v2 は aToken。"""
    if len(ret) < 32 * 11:
        return None
    i = 8 if word_int(ret, 7) < 2 ** 16 else 7
    return word_addr(ret[32 * i:32 * i + 32]), word_addr(ret[32 * (i + 1):32 * (i + 2)]), word_addr(ret[32 * (i + 2):32 * (i + 3)])


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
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
    unit = word_int(res[0][1]) if res[0][0] and len(res[0][1]) >= 32 else 10 ** 18
    n = len(assets)
    reserves = {}
    for i, a in enumerate(assets):
        okr, rr = res[1 + i]
        okd, rd = res[1 + n + i]
        toks = reserve_tokens(rr) if okr else None
        if not toks or not okd or len(rd) < 32 or toks[0] == ZERO:
            continue
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "market_t": now})


def read_prices(state):
    assets = list(state["reserves"])
    extra = [x.lower() for x in STABLES if x.lower() not in state["reserves"]]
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
    for _ in range(BACK_CHUNKS):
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


def unhealthy(state):
    """getUserAccountData で healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            if debt > 0 and 0 < hf < 10 ** 18:
                out.append((b, debt, hf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, user):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    res = multicall(calls)
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
        p["coll" if k == "a" else "debt"] += v
    return [p for p in pos.values() if p["coll"] or p["debt"]]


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


def revert_name(e):
    d = e.data
    return d[:10] if len(d) >= 10 else (str(e.err.get("message", ""))[-40:] or "revert")


def try_pair(state, pair, user, prices, base_usd, reverts):
    """1 つの（借入, 担保）の組を試算する。→ 結果の dict（通らなければ None）
    mode：underlying ＝ 担保そのものを受け取れた／atoken ＝ aToken でしか受け取れなかった。"""
    unit, rs = state["unit"], state["reserves"]
    cap_amount = capped(pair["amount"], pair["debt_dec"], prices[pair["debt"]], unit, base_usd, CAPITAL_USD)
    if cap_amount <= 0:
        return None
    usd_d = lambda x: value_usd(x, pair["debt_dec"], prices[pair["debt"]], unit, base_usd)  # noqa: E731
    usd_c = lambda x: value_usd(x, pair["coll_dec"], prices[pair["coll"]], unit, base_usd)  # noqa: E731
    out = None
    for mode, token, flag in (("underlying", pair["coll"], False), ("atoken", rs[pair["coll"]]["a"], True)):
        try:
            paid, got = measure(pair, user, cap_amount, token, flag)
        except RpcError as e:
            if not (e.data or "revert" in str(e).lower()):
                raise
            name = mode + ":" + revert_name(e)
            reverts[name] = reverts.get(name, 0) + 1
            continue
        out = {"mode": mode, "amount": cap_amount, "paid": paid, "got": got,
               "paid_usd": usd_d(paid), "got_usd": usd_c(got), "token": token, "flag": flag}
        break
    if out is None:
        return None
    if pair["amount"] > cap_amount:            # 元手に上限が無い場合の額（観測。est_net_usd には入れない）
        try:
            f_paid, f_got = measure(pair, user, pair["amount"], out["token"], out["flag"])
            out["full"] = {"repay_usd": round(usd_d(f_paid), 4), "hold_usd": round(usd_c(f_got) - usd_d(f_paid), 4)}
        except RpcError as e:
            if not (e.data or "revert" in str(e).lower()):
                raise
            out["full"] = "revert"
    else:
        out["full"] = {"repay_usd": round(out["paid_usd"], 4), "hold_usd": round(out["got_usd"] - out["paid_usd"], 4)}
    return out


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
    bad = unhealthy(state)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad}
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices = read_prices(state) if bad else {}
    base_usd = base_usd_of(prices, state["unit"]) if bad else 0.0
    gas_price = int(rpc("eth_gasPrice", []), 16) if bad else 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    cands, reverts, positive_now, big_usd, big_capital, unsold_usd = [], {}, 0, 0.0, 0.0, 0.0
    modes = state.setdefault("recv_modes", {"underlying": 0, "atoken": 0})
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0:
            fail(res, "price_unreliable", "基準通貨のドルが決まらない")
            break
        try:
            pairs = pick_pairs(positions_of(state, user), prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if not pairs:
            fail(res, "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if pairs[0]["debt_usd"] < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        debt = pairs[0]["debt"]
        if not (funded(state, debt, DRY_OWNER) and funded(state, debt, MULTICALL3)):
            fail(res, "model_only", "残高を仮に置けない借入の資産 " + debt)     # 同じ取引を試算できない → 数えない
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        res["opportunities"] += 1
        c = {"user": user, "hf": round(hf / 1e18, 4), "debt": debt, "debt_usd": pairs[0]["debt_usd"], "block": head}
        got, pair, data = None, None, None
        try:
            for pair in pairs:
                got = try_pair(state, pair, user, prices, base_usd, reverts)
                if got:
                    break
            if got and got["mode"] == "underlying":
                data = simulate(pair, user, got["amount"])       # 本番と同じ送り方（仮の送り主から直接）でも通るか
        except RpcError as e:
            if e.data or "revert" in str(e).lower():
                reverts["direct:" + revert_name(e)] = reverts.get("direct:" + revert_name(e), 0) + 1
                got = None
            else:
                fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
                continue
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        if not got:
            fail(res, "sim_revert_protocol")
            c["result"] = "sim_revert_protocol"
            cands.append(c)
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        modes[got["mode"]] = modes.get(got["mode"], 0) + 1
        c.update({"coll": pair["coll"], "mode": got["mode"], "full": got["full"]})
        if isinstance(got["full"], dict):
            big_usd += max(0.0, got["full"]["hold_usd"])
            big_capital += got["full"]["repay_usd"]
        diff = got["got_usd"] - got["paid_usd"]
        if got["paid_usd"] <= 0 or got["got_usd"] > got["paid_usd"] * MAX_BONUS:
            fail(res, "price_unreliable", "受け取り ÷ 支払いが大きすぎる・支払い 0")
            c["result"] = "price_unreliable"
            cands.append(c)
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if got["mode"] != "underlying":
            fail(res, "model_only", "担保そのものを引き出せない（aToken でしか受け取れない）" + pair["coll"])     # 数えない
            c.update({"result": "atoken_only", "repay_usd": round(got["paid_usd"], 4), "hold_usd": round(diff, 6)})
            cands.append(c)
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if pair["coll"] not in LIQUID and pair["coll"] != pair["debt"]:
            fail(res, "not_sellable", "売り先を確かめていない担保 " + pair["coll"])     # オラクル価格だけのプラスは数えない（P59）
            c.update({"result": "not_sellable", "repay_usd": round(got["paid_usd"], 4), "hold_usd": round(diff, 6)})
            cands.append(c)
            unsold_usd += max(0.0, diff)
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(pair, data)
        cost, net = net_usd(diff, gas, gas_price)
        c.update({"result": "sim_ok", "repay_usd": round(got["paid_usd"], 4), "received": str(got["got"]), "hold_usd": round(diff, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6),
                  "calldata": {"to": POOL, "selector": "0x" + data[:4].hex(), "bytes": len(data)}})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "capital_usd": CAPITAL_USD, "mark": "fork_oracle（受け取った担保をフォークのオラクル価格で持つ前提。売値ではない）",
        "full_hold_usd_now": round(big_usd, 4), "full_capital_usd_now": round(big_capital, 2),
        "unsold_hold_usd_now": round(unsold_usd, 4),
        "recv_modes": modes,
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": reverts,
        "base_usd": round(base_usd, 6), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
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
