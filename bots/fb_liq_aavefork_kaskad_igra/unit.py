"""fb_liq_aavefork_kaskad_igra：Igra（chainId 38833、ガスの通貨 iKAS）の Kaskad（Aave v3 型、Pool 0x1fc4f91e99efdc90c4b2b8f69fe0b4bfd819a330）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-25）。鍵なし・送信なし。paper のみ（live/ は付けていない。理由は下の「本番に要る残り」）。
earner.md の優先順 0e：型 × チェーンの表の「Kaskad｜Igra｜無し」を埋めた。

期待値：静かな日は 0。WiKAS の値下がりの日だけ、1 件 4〜7 ドル（相手の受領書の残り 170〜306 WiKAS、ガスの後）× 数件〜十数件。12-04〜12-06 は 16 件・借り手 2 人・清算者 3。市場が小さい（いま借金があるのは 1 人・2,108 ドル）ので、多くても 1 回の値下がりで数十ドル。
うまくいっている印：reserves が 5、with_debt が 1 以上、nearest に 0xd2cfcdcd…（12-25 00:30 に健全度 1.199）が出る。値下がりの日に sim_positive_step が 1 以上。
だめな印：fail_kind に rpc_denied が毎回（中継に igra の道が無い）・market_config_bad。割れた人が居るのに sim_revert_swap（売り場の形が変わった）か sim_revert_protocol だけ。race_cum が lost_race だけ。
待っている出来事：WiKAS の約 17% の値下がり（0xd2cfcdcd… の担保は WiKAS、清算の線 55%）。最後に起きた清算：2026-12-04〜12-06（ブロック 23,388,121〜23,465,332。最初の 1 件は 12-04、ブロック 23,388,121）。一度きり：いいえ。

まねた相手（依頼 tbc2-20261224-liqs-igra の答えの LiquidationCall 16 件と、公開ノードで読んだ受領書）：
  清算者の契約 0xe40e7404df8eccc84a83fe0efb6a0c107c9b9500（8 件）・0x2840ddba8adfde19a137c3918235dca20ad219d1（6 件）・0x9e6032d47634471700d9fb01d201c45393ef6eb6（2 件）。送り主は 0xdabe38180f2c1720e19fb29a1273a0b59b3f4b57。
    0x8c232f6c60393bd034a06413a0e8c338701d25940372c50f25e3c74be790e1cb（ブロック 23388121、関数 0x012ab851。借り手 0xf3465b83… の USDC の借金 109.03 を返し、担保 5,037 WiKAS を受け取り、
      売り場 0x7826f542…（WiKAS/USDC）に 4,731.55 WiKAS を払って USDC 109.03 を受け取り、残り 305.73 WiKAS。ガス 3,089,535 × 1,000 gwei ＝ 3.09 iKAS）
    0x9c84110894bda30e13426f900f429bb88c6a5153c42f64b674963fbc08b775fd・0x7aaa8979f9619607d122f64168ad9a4184aac7449e518368b2e1b19c2527e18a（earner-pc の読みで残り 170・244 WiKAS）
  元手は要らない：売り場の swap で USDC を先に受け取り、呼び返し zealousSwapCall(address,uint256,uint256,bytes)（0x8b0b6818）の中で approve → Pool.liquidationCall → 担保を売り場に払う
    （debug_traceTransaction で読んだ呼び出しの順）。1 ブロック前の借り手の健全度は 0.9937（借金 2,398 ドル）。
**手順**（run_data ＝ contracts/Liquidator.sol の run）：相手と同じ。売り場（ZealousSwap の組。Uniswap v2 型・手数料 0.3%）の swap(uint256,uint256,address,bytes,address)（0x6e1fdd7f。5 つ目は 0）で
  借金の通貨を先に受け取る → 呼び返しの中で清算 → 受け取った担保のうち要る分（getAmountIn の式）だけを売り場に払う → 残った担保（WiKAS）が利益。minProfit に届かなければ全部取り消し。
  Pool のフラッシュローンは止まっている（flashLoanSimple は "91"）ので、借りる先は売り場だけ。共有の実行契約（live/shared/Executor.sol）には zealousSwapCall が無いので、自分の契約が要る。
**再現**（この単位の simulate を相手の 1 つ前のブロック 23388120 で流した。公開ノード・state override）：返済 149.93 USDC で残り 330.11 WiKAS（7.86 ドル。ガスの前・未実現・取り合いは入っていない）。
  相手は同じブロックの次で 109.03 USDC を返して 305.73 WiKAS。同じ額 109.03 で流すと 305.27 WiKAS（差は払う量の余裕 0.01%）。1/2・1/4・1/8 の額は売り場が浅くて赤字。
**本番に要る残り**（だから live/ を付けていない。contracts/Liquidator.sol は試算用で、まだどこにも置いていない）：
  (1) live/ai_live.py の CASH・NATIVE_CG に igra が無い（WiKAS 0x17ec7e17…＝18 桁・deposit/withdraw あり、を CASH に、iKAS の値段の取り方を NATIVE_CG に足す）。
  (2) 中継に igra の live の道があるか・送る係の閉じ込めの確認が通るかは未確認（公開ノード rpc.igralabs.com:8545 は eth_call の state override・過去の状態・debug_traceCall が通った）。
  (3) 契約を置くガス（iKAS。入金はオーナーだけ）と、判定役の審査。そろったら contracts/Liquidator.sol を live/Contract.sol に移し、live.yaml（guarantor: atomic_revert、entry: run）を付け、SEND_INTENTS を True にする。
割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。土台は bots/fb_liq_aavefork_sake_soneium（借り手の読み・見比べは同じ。売り場・手順・契約を替えた）。
未確認：サーバーの中継（paper/igra）での動作と 1 回の時間、eth_estimateGas の state override、相手より先に出せるか。測ったものは notes/fb/2026-12-25-0045-fb_liq_aavefork_kaskad_igra.md。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_aavefork_kaskad_igra"
CHAIN = "igra"
RELAY = "http://127.0.0.1:8545/paper/igra"

# ---------- 市場ごとの設定（2026-12-25 00:30〜00:50 に tools/rpc_quick.py igra で読んで確かめた。起動のたびにオンチェーンでも確かめる） ----------
POOL = "0x1fc4f91e99efdc90c4b2b8f69fe0b4bfd819a330"       # Kaskad（Igra、Aave v3 型）の Pool。getReservesList() が 5 資産、provider 0x4e718714…、オラクル 0xcf5c2e25…（8 桁のドル建て）。フラッシュローンは止まっている
EARNERS = ("0xe40e7404df8eccc84a83fe0efb6a0c107c9b9500", "0x2840ddba8adfde19a137c3918235dca20ad219d1", "0x9e6032d47634471700d9fb01d201c45393ef6eb6")   # 12-04〜12-06 の 16 件の liquidator
EVIDENCE_TX = "0x8c232f6c60393bd034a06413a0e8c338701d25940372c50f25e3c74be790e1cb"
WNATIVE = "0x17ec7e1768c813e2a3a9b0f94a35605ca520c242"    # WiKAS（18 桁。deposit()・withdraw() あり＝ガスの通貨 iKAS を包んだもの）
USDC = "0xa5b8bf902b2844da17d4506cc827f7f1681735e7"       # USDC（6 桁）
USDT = "0x46346f49b4fe8c640c5fcdbed2d6741056feb959"       # USDT（6 桁）
WETH = "0x69790024d44504f05973e127197e6df17e283859"       # WETH（18 桁）
CBBTC = "0xf2b48b6e560af8834622203a8eeff6960d6172de"      # cbBTC（8 桁）
ZERO = "0x" + "0" * 40
EVIDENCE_ASSETS = (WNATIVE, USDC)                         # 相手の例の担保・借入
SEED_USERS = ("0xd2cfcdcdbcddfbdfb6e5818982eb208c898bfe75",    # 12-25 00:30：担保 4,594.8 ドル・借金 2,108.1 ドル・健全度 1.1987（清算の線 55%）
              "0xf3465b83e95d0a2d0ecb66322be9107b1403f117")    # 12-04〜12-06 に清算された人（いまは借金 0）
# 売り場：ZealousSwap（name() ＝ "ZealousSwap LPs"。Uniswap v2 型・getReserves あり・getFees() ＝ (30, 20)）。swap は 5 つ目に番地を取る形（0x6e1fdd7f）。工場の getPair(a,b) で組を探す（allPairsLength ＝ 45）
V2_FACTORY = "0x98bb580a77ee329796a79abd05c6d2f2b3d5e1bd"
EVIDENCE_PAIR = "0x7826f5421c324590b1c21d22231c48ad059cbe45"   # WiKAS/USDC（token0 ＝ WiKAS）。12-25 00:30 の残高 58,007 WiKAS・1,369.8 USDC ＝ 浅い（片側 約 1,370 ドル）
FEE_NUM, FEE_DEN = 997, 1000                               # 0x8c232f6c… の 1 ブロック前の残高（130,188.82 WiKAS・3,117.99 USDC）と出入りから逆算して 0.300000%
PAY_MARGIN_BPS = 1                                         # 払う担保に足す余裕（丸めの違いで K の確認に落ちないように。100 ドルの清算で 0.01 ドル）
SWAP_REF = ZERO                                            # swap の 5 つ目の番地（相手も 0 を渡している。再現でも 0 で通った）
CASH_OK = (WNATIVE, USDC, USDT, WETH)                      # 利益（＝残った担保）がこのどれかなら送れる形。cbBTC の担保は試算だけ（数えない）
CLOSE_HF = 0.95                                           # この健全度より上は、借金の半分までしか返せない（Aave v3 の決まり）
STABLES = (USDC, USDT)                                    # 基準通貨の見分け用
NATIVE_USD_FALLBACK = 0.0
NATIVE_MIN_USD = 0.0005      # iKAS がこれ以下なら読み違いとして数えない（12-25 のオラクルは 0.0238 ドル）
L1_FEE_USD = 0.0             # L1 の分は無い（受領書のガス代は gas × 1,000 gwei だけ）
LOG_CHUNK = 5_000            # 依頼 tbc2-20261224-liqs-igra は 5,000 ブロックずつで答えが返った
BACK_MAX = 26_000_000        # さかのぼる上限（チェーンの始まりまで。1 ブロック 約 1.07 秒）

SIM_GAS = 12_000_000         # 試算のガス上限（相手の清算は 309 万）
DRY_ADDR = "0x00000000000000000000000000000000000fb2c5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（eth_call の from に使うだけ。RUNTIME の owner と同じ）

MARKET_TTL = 6 * 3600
PAIRS_TTL = 6 * 3600
EMPTY_TTL = 600           # 売り場が無いという答えを覚えておく時間（12-27：前は 6 時間で、新しくできた組・読み違いに気づけなかった）
MIN_CHUNK = 500
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 6
BACK_CHUNKS = 30          # 古い側：1 回に最大 15 万ブロック（HEAVY_BUDGET_SEC の中で）
FWD_START = 5_000
FWD_MAX_LAG = 200_000     # 新しい側がこれより遅れたら先頭近くへ飛ばす
MAX_BORROWERS = 2000
MC_CHUNK = 12             # Igra には Multicall3 が無い（0xcA11… の eth_getCode が空）ので 1 件ずつ読む。1 回に読む人数を小さくする
SWEEP_CHUNKS = 1
HOT_HF = 1.10              # これより低い人を毎回読む
HOT_N = 12
HOT_MIN_USD = 5.0          # これより小さい借金の人は毎回の枠に入れない
MAX_CANDIDATES = 3        # 1 回に試算する借り手の数
# 返済額（借入に対する割合）。売り場が浅い（片側 約 1,370 ドル）ので、小さく割った額がいちばん良いことが多い（相手は 1 回 41〜129 ドル）
SIZES = ((1, 2), (1, 4), (1, 8), (1, 16), (1, 32), (1, 64), (1, 128))
REFINE = ((3, 2), (3, 4))  # いちばん良い大きさの前後
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない
HEAVY_BUDGET_SEC = 5      # さかのぼりに使う時間の上限（1 回）。越えたら残りは次の回に回す
SEED_FROM, SEED_TO = 0, 0
SEED_HEX = ""
STEP_BUDGET_SEC = 24
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 25         # 売り場の値段が戻った瞬間に利益が出るので、次の回にはもう一度試す
GAS_FALLBACK = 3_500_000    # 相手の清算は 3,089,535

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
S_RUN = sel("run(address,address,address,address,address,uint256,uint256,uint256,address)")      # contracts/Liquidator.sol
E_NOPROFIT, E_TOKEN, E_STRING = sel("NoProfit(uint256,uint256)"), sel("TokenFailed(address)"), sel("Error(string)")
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
S_PAIR = sel("getPair(address,address)")
S_RESERVES2 = sel("getReserves()")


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


def is_revert(e):
    return isinstance(e, RpcError) and (e.err.get("code") == 3 or "revert" in str(e.err.get("message", "")).lower())


def multicall(calls, block="latest"):
    """[(to, data)] → [(ok, bytes)]。Igra には Multicall3 が無いので 1 件ずつ eth_call する（取り消しは ok ＝ False、通信の失敗はそのまま上げる）。"""
    out = []
    for to, data in calls:
        try:
            out.append((True, call(to, bytes(data), block=block)))
        except RpcError as e:
            if not is_revert(e):
                raise
            out.append((False, b""))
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


def classify_revert(e, coll=None):
    """試算の取り消し → (理由コード, 細かい名前)。
    TokenFailed(担保) ＝ 受け取った担保が売り場に払う量に足りない（＝赤字）。数字だけの文字列は Aave の断り（45 ＝ 健全度が 1 以上、など）。ほかの文字列は売り場の断り（K など）。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d:
        raw = bytes.fromhex(d[2:])
        if raw[:4] == E_TOKEN and len(raw) >= 36:
            return ("sim_negative", "coll_short") if coll and word_addr(raw[4:36]) == coll.lower() else ("sim_revert_swap", "token_failed")
        if raw[:4] == E_STRING:
            try:
                s = decode(["string"], raw[4:])[0]
            except Exception:  # noqa: BLE001
                s = "?"
            return ("sim_revert_protocol", "aave_" + s) if s.isdigit() else ("sim_revert_swap", s[:24])
        return "sim_revert_protocol", ("0x" + raw[:4].hex() if len(raw) >= 4 else "revert_no_data")
    if "revert" in str(e).lower():
        return "sim_revert_protocol", "revert_no_data"
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """清算の契約（contracts/Liquidator.sol）を仮のアドレスに置く state override。"""
    return {DRY_ADDR: {"code": RUNTIME}}


SEND_INTENTS = False      # paper のみ。live/ を付けるとき（先頭の「本番に要る残り」がそろった後）に True にする。宛先は送る係が置いた契約に決まる


def deployed():
    """依頼を出してよいか（契約が本番にあるか）。いまは無い → None。"""
    return DRY_ADDR if SEND_INTENTS else None


def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（受け取る通貨の量。利益の道があれば USDC、無ければ借りた通貨）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))


def amount_in(out, r_in, r_out):
    """v2 型の売り場で out を受け取るのに払う量（手数料 0.3%。Uniswap v2 の getAmountIn と同じ式）に、余裕 PAY_MARGIN_BPS を足す。"""
    if out <= 0 or r_in <= 0 or out >= r_out:
        return None
    n = r_in * out * FEE_DEN // ((r_out - out) * FEE_NUM) + 1
    return n + n * PAY_MARGIN_BPS // 10000 + 1


def run_data(coll, debt, user, amount, venue, pay_in, min_profit=1):
    """本番で送るのと同じ calldata（contracts/Liquidator.sol の run）。
    売り場から debt を amount だけ先に受け取る → 呼び返しの中で 承認 → liquidationCall → 担保 pay_in を売り場に払う。残った担保が利益（minProfit に届かなければ全部取り消し）。"""
    return S_RUN + encode(["address", "address", "address", "address", "address", "uint256", "uint256", "uint256", "address"],
                          [POOL, venue, coll, debt, user, amount, pay_in, max(1, min_profit), SWAP_REF])


def venue_for(state, coll, debt, now):
    """担保と借金の通貨の組の売り場（工場の getPair）。無ければ None。相手が使った組は聞かずに使う。"""
    key = "|".join(sorted((coll.lower(), debt.lower())))
    if key == "|".join(sorted((WNATIVE, USDC))):
        return EVIDENCE_PAIR
    c = state.setdefault("pairs", {}).get(key)
    if c and now - c["t"] < (PAIRS_TTL if c["p"] else EMPTY_TTL):
        return c["p"]
    p = word_addr(call(V2_FACTORY, S_PAIR + encode(["address", "address"], [coll, debt]))[:32])
    p = None if p in (ZERO, "0x") else p      # "0x" ＝ 空の返事
    state["pairs"][key] = {"t": now, "p": p}
    return p


def paid_usd(profit, pair, state, prices, base_usd):
    """試算の利益（残った担保の量）をドルにする。値段が読めなければ 0（プラスに数えない）。"""
    return value_usd(profit, state["reserves"][pair["coll"]]["dec"], prices.get(pair["coll"], 0), state["unit"], base_usd)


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


def get_logs(frm, to):
    """topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。"""
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL}], 30) or []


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


def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(f"{SEED_FROM}|{SEED_TO}|{SEED_HEX}".encode()).hex()[:16]


def apply_seed(state, known):
    """一覧を 1 回だけ入れ、読み終わっている範囲（SEED_TO まで）はさかのぼらない。"""
    n = seed_id()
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
    """本番と同じ取引を eth_call。→ 最良の {venue, amount, pay_in, profit, data, sendable}（全部リバートなら None）"""
    coll, debt = pair["coll"].lower(), pair["debt"].lower()
    if coll == debt:            # 同じ通貨の組は売り場が無い（Pool のフラッシュローンは止まっている）
        reverts.append(("sim_revert_route", "same_asset"))
        return None
    venue = venue_for(state, coll, debt, now)
    if not venue:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    r = call(venue, S_RESERVES2, block=block)
    if len(r) < 64:
        reverts.append(("sim_revert_route", "no_reserves"))
        return None
    r_in, r_out = (word_int(r, 0), word_int(r, 1)) if int(coll, 16) < int(debt, 16) else (word_int(r, 1), word_int(r, 0))
    override = dry_override()

    def attempt(num, den):
        amount = pair["amount"] * num // den
        if amount <= 0 or time.time() > deadline:
            return None
        pay = amount_in(amount, r_in, r_out)
        if pay is None:
            reverts.append(("sim_revert_swap", "pool_too_shallow"))
            return None
        # 最低利益をわざと大きくして呼び、NoProfit に出る額を儲けとして読む（取り消しなので状態は変わらない）
        try:
            call(DRY_ADDR, run_data(coll, debt, user, amount, venue, pay, 2 ** 200), frm=DRY_OWNER, override=override, block=block)
            return None
        except Exception as e:  # noqa: BLE001
            d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
            if d[:4] != E_NOPROFIT:
                reverts.append(classify_revert(e, coll))
                return None
            profit = word_int(d[4:])
        if profit <= 0:
            reverts.append(("sim_negative", "no_profit"))
            return None
        return {"venue": venue, "amount": amount, "pay_in": pay, "profit": profit, "sendable": coll in CASH_OK,
                "data": run_data(coll, debt, user, amount, venue, pay, 1)}

    got = [g for g in (attempt(*sz) for sz in SIZES) if g]
    if not got:
        return None
    top = max(got, key=lambda g: g["profit"])
    for num, den in REFINE:
        g = attempt(num * top["amount"], den * pair["amount"]) if 2 * num * top["amount"] <= den * pair["amount"] else None
        got += [g] if g else []
    return max(got, key=lambda g: g["profit"])


def best_of(state, user, positions, prices, base_usd, now, deadline, reverts):
    """担保がいちばん大きい資産で試す。2 番目の担保でも試し、ドルで比べて良い方を選ぶ。→ (pair, best)
    12-27：残る担保が換金できない案（cbBTC）は、換金できる案があれば選ばない（前は利益の大きい cbBTC を選び、後で WiKAS の黒字ごと捨てていた）。"""
    pair = pick_pair(positions, prices, state["unit"], base_usd)
    best = simulate(state, user, pair, now, deadline, reverts)
    alt = pick_pair(positions, prices, state["unit"], base_usd, exclude=pair["coll"])
    worth = lambda b, p: (b["sendable"], paid_usd(b["profit"], p, state, prices, base_usd))  # noqa: E731
    if alt and alt["coll_usd"] >= (0.1 * pair["coll_usd"] if pair["coll"] in CASH_OK else MIN_DEBT_USD):
        b2 = simulate(state, user, alt, now, deadline, reverts)
        if b2 and (best is None or worth(b2, alt) > worth(best, pair)):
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
    """その清算はうちの取引か（from がうちの送信者）。読めなければ False。"""
    try:
        return ((rpc("eth_getTransactionByHash", [tx]) or {}).get("from") or "").lower() == OUR_SENDER
    except Exception:  # noqa: BLE001
        return False


def judge_races(state, fresh, known_before, res):
    """チェーンに載った清算と見比べる：won_race（うちの取引が着地した）・lost_race（知っていた人をほかに取られた）・unknown（知らなかった人）。
    sim_first は、清算より前のブロックで試算がプラスだった数。先に試算できただけでは勝ちと数えない（12-25 まではこれを won_race と数えていた）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0, "sim_first": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    cum = state.setdefault("race_cum", dict(race))
    if "sim_first" not in cum:
        old = cum.get("won_race", 0)
        cum.update({"won_race": 0, "lost_race": cum.get("lost_race", 0) + old, "sim_first": old})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        simmed = bool(ep and lq["block"] > ep["block"])
        race["sim_first"] += simmed
        if simmed and ours(lq["tx"]):
            out = "won_race"
        elif simmed or lq["user"] in known_before:
            out = "lost_race"
            fail(res, "race_lost")
        else:
            out = "unknown"
        race[out] += 1
        if simmed:
            state["races"] = ((state.get("races") or []) + [{"user": lq["user"], "out": out, "our_block": ep["block"], "their_block": lq["block"],
                                                            "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]}])[-10:]
            eps.pop(lq["user"], None)
    state.pop("won", None)
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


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
        blind = any(prices.get(p["asset"], 0) <= 0 for p in positions)      # 12-27：持っている資産の値段が欠けた回は、担保なし・塵と決めて 6 時間休ませない（次の回に読み直す）
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user], tried[user] = t0 + (SKIP_FAIL_SEC if blind else SKIP_DUST_SEC), t0
            continue
        if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:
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
        gas, gas_src = gas_of(best["data"])
        p_usd = paid_usd(best["profit"], pair, state, prices, base_usd)      # 残った担保（受け取る通貨）で数える。オラクルの値段はドルに直すためだけ
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "venue": best["venue"], "repay": str(best["amount"]), "paid": pair["coll"], "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        if not best["sendable"]:      # 残る担保が換金できるお金（CASH_OK）でない → 依頼を出さず数えもしない
            fail(res, "sim_revert_route")
            revert_detail["no_cash_exit"] = revert_detail.get("no_cash_exit", 0) + 1
            c["result"] = "no_cash_exit"
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        me = deployed()
        if me is None:           # 契約がまだ無い間（paper のみ）は、プラスを数えるだけで依頼は出さない
            res["no_contract"] = 1
        elif user not in eps or not eps[user].get("sent"):      # 同じ機会の依頼は 1 回だけ出す
            res.setdefault("intents", []).append({
                "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
                "data": "0x" + run_data(pair["coll"], pair["debt"], user, best["amount"], best["venue"], best["pay_in"],
                                        min_profit_floor(best["profit"], p_usd, cost)).hex()})
            if user in eps:
                eps[user]["sent"] = 1
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6), "sent": int(me is not None)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "race_examples": state.get("races", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "pairs_known": {k: v["p"] for k, v in state.get("pairs", {}).items()},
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


# contracts/Liquidator.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/test_fb_liq_aavefork_kaskad_igra.py が、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061004a575f3560e01c8063839006f21461004e5780638b0b6818146100635780638da5cb5b146100765780639781f85c146100b9575b5f80fd5b61006161005c366004610843565b6100cc565b005b610061610071366004610865565b6101f1565b61009d7f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b03909116815260200160405180910390f35b6100616100c73660046108f3565b610366565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610115576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526101ee9082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa15801561017f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101a3919061098e565b6040516001600160a01b03909216602483015260448201526064015b60408051601f198184030181529190526020810180516001600160e01b031663a9059cbb60e01b17905261077a565b50565b5f546001600160a01b03163314158061021357506001600160a01b0385163014155b156102315760405163379aa0fb60e11b815260040160405180910390fd5b5f8080808080610243878901896109a5565b6040516001600160a01b038716602482015260448101839052959b509399509197509550935091506102a49085906064015b60408051601f198184030181529190526020810180516001600160e01b031663095ea7b360e01b17905261077a565b60405162a718a960e01b81526001600160a01b03868116600483015285811660248301528481166044830152606482018490525f608483015287169062a718a99060a4015f604051808303815f87803b1580156102ff575f80fd5b505af1158015610311573d5f803e3d5ffd5b50506040516001600160a01b03891660248201525f604482015261033b9250869150606401610275565b604051336024820152604481018290526103599086906064016101bf565b5050505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146103af576040516330cd747160e01b815260040160405180910390fd5b815f036103dd576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610421573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610445919061098e565b90505f876001600160a01b03168a6001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa15801561048e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b29190610a0f565b5f80546001600160a01b0319166001600160a01b038e81169182179092559116919091149150636e1fdd7f826104e8575f6104ea565b875b836104f557886104f7565b5f5b308f8e8e8e8e8e604051602001610548969594939291906001600160a01b0396871681529486166020860152928516604085015293166060830152608082019290925260a081019190915260c00190565b604051602081830303815290604052886040518663ffffffff1660e01b8152600401610578959493929190610a4c565b5f604051808303815f87803b15801561058f575f80fd5b505af11580156105a1573d5f803e3d5ffd5b50505f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201529092506001600160a01b038c1691506370a0823190602401602060405180830381865afa1580156105fb573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061061f919061098e565b905061062b8584610ab7565b81101561066d5782811161063f575f610649565b6106498382610ad0565b6040516331708d5960e01b81526004810191909152602481018690526044016103d4565b6040516001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e4166024820152604481018290526106b4908b906064016101bf565b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa1580156106f8573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061071c919061098e565b9050801561076b576040516001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41660248201526044810182905261076b908b906064016101bf565b50505050505050505050505050565b5f80836001600160a01b0316836040516107949190610ae3565b5f604051808303815f865af19150503d805f81146107cd576040519150601f19603f3d011682016040523d82523d5f602084013e6107d2565b606091505b509150915081158061080057505f81511180156108005750808060200190518101906107fe9190610afe565b155b1561082957604051631134d22160e31b81526001600160a01b03851660048201526024016103d4565b50505050565b6001600160a01b03811681146101ee575f80fd5b5f60208284031215610853575f80fd5b813561085e8161082f565b9392505050565b5f805f805f60808688031215610879575f80fd5b85356108848161082f565b94506020860135935060408601359250606086013567ffffffffffffffff808211156108ae575f80fd5b818801915088601f8301126108c1575f80fd5b8135818111156108cf575f80fd5b8960208285010111156108e0575f80fd5b9699959850939650602001949392505050565b5f805f805f805f805f6101208a8c03121561090c575f80fd5b89356109178161082f565b985060208a01356109278161082f565b975060408a01356109378161082f565b965060608a01356109478161082f565b955060808a01356109578161082f565b945060a08a0135935060c08a0135925060e08a013591506101008a013561097d8161082f565b809150509295985092959850929598565b5f6020828403121561099e575f80fd5b5051919050565b5f805f805f8060c087890312156109ba575f80fd5b86356109c58161082f565b955060208701356109d58161082f565b945060408701356109e58161082f565b935060608701356109f58161082f565b9598949750929560808101359460a0909101359350915050565b5f60208284031215610a1f575f80fd5b815161085e8161082f565b5f5b83811015610a44578181015183820152602001610a2c565b50505f910152565b8581528460208201525f60018060a01b03808616604084015260a0606084015284518060a0850152610a858160c0860160208901610a2a565b9316608083015250601f91909101601f19160160c001949350505050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115610aca57610aca610aa3565b92915050565b81810381811115610aca57610aca610aa3565b5f8251610af4818460208701610a2a565b9190910192915050565b5f60208284031215610b0e575f80fd5b8151801515811461085e575f80fdfea264697066735822122010103188798664ca1cf6b14752c9b9f2960bf9adaf0506f03d985c1017b222e464736f6c63430008180033"
