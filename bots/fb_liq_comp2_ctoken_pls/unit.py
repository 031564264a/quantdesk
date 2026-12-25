"""fb_liq_comp2_ctoken_pls：PulseChain に写った Compound v2 の清算を、池で安く売られた cDAI を「返した DAI の引き出し券」に使って回す paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。実資金なし・送信なし・鍵なし。元手なし（池から cDAI を先に受け取り、Balancer v2 の写しから DAI を手数料 0 で借りる）。
まねた相手（調べたのは scout-pc、notes/earners/2026-12-25-pls-compound2-cdai-liquidation.md）：
  名簿の契約 0x3a452f057b78b1f27c11fd63ce2577040b789bf2（呼び先 0xee736a6b1e5089c89dc5dac53909d9f26c5a7e3b・0x31018029997542ba037af7e4b0dc6e92426650e0）：
  131 取引・4,861 回の清算で、担保 − cDAI の代金 ＝ 約 527 万 PLS（約 27 ドル、ガスの前、約 40 分）。もう 1 人は 0x1af2333c4cd32ace5725a330504b15e78e46731a。
  証拠の取引：0x9e6bf1912a3e8f45bbaec6b44abd11baf426e82d7d24ba070fc1f99feffb090e、0x1ed093ec4957ebc4512f118d7943dc2e29f3a5c491d95e624ff176c317d97a02。
しくみ：cDAI の市場は現金が 0 なので、cDAI は引き出せず、池で安く売られる。清算で DAI を返すとその分だけ現金が入り、cDAI で引き出せる。
  だから「DAI を借りる → 返済して cETH を受け取る → 入った DAI を cDAI で引き出す」をくり返すと、cDAI を 1 枚 約 0.0000562 PLS で使える。池の値段がこれより安いと差が残る。
期待値：差が開いた日に 1 取引 約 0.13〜1.1 ドル（ガスの前。過去 3 か所の状態で自分の契約を動かした値：ブロック 28394000 で 63 周 +104,573 PLS、28301560 で +220,010、28355100 で +26,744）。
  過去 約 11 日（28300112〜28395355）は、ほとんどの間 差が開いたままで、最大は 2,049 万 PLS（約 104 ドル）だった。**12-25 の約 40 分で 2 組が取り切り、いまは閉じている。次からは取り合いになる**（勝率は未測定）。
うまくいっている印：gap_pct がプラスになった回に sim_positive_step が出る。race_cum の won_race。
だめな印：gap_pct がプラスなのに sim_revert_* だけが続く。LiquidateBorrow の印が出ているのに依頼が 0。
待っている出来事：cDAI がまとまって売られ、池の値段が清算で戻る額を 1% ほど下回ること。最後に大きく開いていたのはブロック 28394424（12-25）まで。その前に大きく下がったのは 28355000 台。一度きり：いいえ。
  次の時刻は分からない（cDAI を持つ人が売った時）。
弱いところ：1 周で返せる DAI は Balancer の写しの残高（約 1,629 万枚）まで。1 周 約 20 万ガスなので、大きな差は何本にも分けて取る。Maker の写しのフラッシュミントは止まっている（vat-not-live。試した）。
割り込みはしない（未確定の取引は見ない）。係の値段・契約の誤りは使わない（だれでも呼べる清算と引き出しだけ）。自己完結（ほかの bot を import しない）。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_comp2_ctoken_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

EARNERS = ("0x3a452f057b78b1f27c11fd63ce2577040b789bf2", "0x1af2333c4cd32ace5725a330504b15e78e46731a")
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
COMPTROLLER = "0x3d9819210a31b4961b30ef54be2aed79b9c9cd3b"
CDAI = "0x5d3a536e4d6dbd6114cc1ead35777bab948e3643"
CETH = "0x4ddc2d193948926d02f9b1fe9e1daa0718270ed5"
DAI = "0x6b175474e89094c44da98b954eedeac495271d0f"
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"
PAIR = "0xf45362408bcd023a4fb874588b5914a1c6db0b71"        # PulseX v2。token0 = cDAI、token1 = WPLS
VAULT = "0xba12222222228d8ba445958a75a0704d566bf2c8"       # Balancer v2 の写し（flashLoan の手数料 0）
USD_PAIR = "0xe56043671df55de5cdf8459710433c10324de0ae"    # PulseX の WPLS/DAI（token0 = WPLS）。ドルへの換算だけ
BORROWERS = ("0xecb1acfc9d4a32ec26a771eea210c7e0725f6137",)  # 担保 cETH 約 12.6 億 PLS 分。係の値段が止まっていて、ずっと不足のまま
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # RUNTIME に埋めた owner（鍵は無い。eth_call の from に使うだけ）
DRY_ADDR = "0x00000000000000000000000000000000000fb2f2"    # 仮の置き場所（契約は未デプロイ）

E18 = 10 ** 18
FEE_NUM, FEE_DEN = 9971, 10000                             # PulseX v2 の手数料 0.29%（契約と同じ）
GAS_FIXED, GAS_LOOP = 760_000, 205_000                     # 過去の状態での eth_estimateGas：1 周 962,798・約 11 周 2,970,720・約 60 周 13,035,733
MAX_LOOPS = 80                                             # 1 本 約 1,700 万ガス（1 ブロックの上限は 4,500 万）
SIM_GAS = 30_000_000
RESEND_SEC = 90                                            # 同じ池の状態に、依頼を出し直すまで
LOG_CHUNK = 2_000
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def cd(sig, *args):
    ty = [t for t in sig[sig.index("(") + 1:-1].split(",") if t]
    return kec(sig.encode())[:4] + encode(ty, list(args))


RUN = "run(address,uint256,uint256,uint256,uint256)"
S_TRY = kec(b"tryAggregate(bool,(address,bytes)[])")[:4]
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()   # indexed なし（data から読む）
ERRORS = {"0x" + kec(s.encode())[:4].hex(): k for s, k in (
    ("TooDear(uint256,uint256)", "race_lost"), ("NoProfit(uint256,uint256)", "sim_negative"), ("StepFailed(uint256,uint256)", "sim_revert_protocol"))}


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


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def read():
    """1 回の eth_call で全部読む（同じブロックの値にそろえる）。"""
    b = BORROWERS[0]
    calls = [(MULTICALL3, cd("getBlockNumber()")), (PAIR, cd("getReserves()")), (PAIR, cd("token0()")), (PAIR, cd("token1()")),
             (CDAI, cd("exchangeRateStored()")), (CETH, cd("exchangeRateStored()")),
             (COMPTROLLER, cd("liquidateCalculateSeizeTokens(address,address,uint256)", CDAI, CETH, 10 ** 24)),
             (DAI, cd("balanceOf(address)", VAULT)), (USD_PAIR, cd("getReserves()")), (MULTICALL3, cd("getEthBalance(address)", CETH)),
             (COMPTROLLER, cd("getAccountLiquidity(address)", b)), (CETH, cd("balanceOf(address)", b)), (CDAI, cd("borrowBalanceStored(address)", b))]
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])
    out = decode(["(bool,bytes)[]"], bytes.fromhex(rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(5_000_000)}, "latest"])[2:]))[0]
    if len(out) != len(calls) or not all(ok and len(x) >= 32 for ok, x in out):
        raise ValueError("読めない値がある：" + ",".join(str(i) for i, (ok, x) in enumerate(out) if not ok or len(x) < 32))
    w = [[int.from_bytes(x[i:i + 32], "big") for i in range(0, len(x) - 31, 32)] for _, x in out]
    if [w[2][0], w[3][0]] != [int(CDAI, 16), int(WPLS, 16)]:
        raise ValueError("池の通貨の順が違う")
    if w[6][0]:
        raise ValueError(f"清算の額が読めない（番号 {w[6][0]}）")
    return {"head": w[0][0], "r0": w[1][0], "r1": w[1][1], "rate": w[4][0], "value": seize_value(w[4][0], w[5][0], w[6][1]), "dai": w[7][0],
            "usd": w[8][1] / w[8][0] if w[8][0] else 0.0, "ceth_cash": w[9][0], "short": w[10][2],
            "coll": w[11][0] * w[5][0] // E18, "debt": w[12][0]}


def seize_value(rate_debt, rate_coll, seize):
    """cDAI 1（10^-8 枚）で引き出せる DAI を返したとき、受け取れる native（wei）。seize は 10^24 wei の DAI を返したときの cETH。"""
    return rate_debt / E18 * seize * rate_coll / E18 / 10 ** 24


def pay_for(r0, r1, buy):
    """池に払う WPLS。契約と同じ式。"""
    return r1 * buy * FEE_DEN // ((r0 - buy) * FEE_NUM) + 1


def plan(s, gas_price, cap=True):
    """差がいちばん大きく残る買い方。→ (買う cDAI, 1 周の DAI, 周の数, 見込み（ガスの前）, ガスの見積もり)。差が無ければ None。"""
    per = s["dai"]
    if not (per and s["r0"] and s["r1"] and s["rate"]):
        return None
    worth = s["rate"] / E18                                  # cDAI 1 で引き出せる DAI（wei）
    v = s["value"] - GAS_LOOP * gas_price * worth / per      # ガス代を引いた、cDAI 1 の値打ち
    if v <= 0:
        return None
    buy = int(s["r0"] - math.sqrt(s["r0"] * s["r1"] * FEE_DEN / FEE_NUM / v))
    top = [min(s["coll"], s["ceth_cash"]) * 0.95 / s["value"], s["debt"] * 0.45 / worth]   # 担保・市場の残高・1 回に返せる半分まで
    if cap:
        top.append(MAX_LOOPS * per / worth)
    buy = min(buy, int(min(top)))
    if buy <= 0:
        return None
    loops = math.ceil(buy * worth / per)
    return buy, per, loops, int(buy * s["value"]) - pay_for(s["r0"], s["r1"], buy), GAS_FIXED + GAS_LOOP * loops


# ---------- 試算と依頼 ----------

def run_data(buy, per, max_pay, min_profit):
    return cd(RUN, BORROWERS[0], buy, per, max_pay, min_profit)


def simulate(buy, per, max_pay):
    """本番と同じ run を、契約を仮の番地に置いて流す。→ (残る WPLS, 失敗の種類)"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(buy, per, max_pay, 1).hex(), "gas": hex(SIM_GAS)}
    try:
        out = rpc("eth_call", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}], 30)
    except RpcError as e:
        if e.data:
            return None, ERRORS.get(e.data[:10], "sim_revert_protocol")
        return None, "sim_revert_protocol" if "revert" in str(e).lower() else "rpc_denied"
    if len(out) != 66:                                       # 書き換えを無視する提供元は空を返す
        return None, "rpc_denied"
    return int(out, 16), None


def min_profit_for(profit, gas_wei):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方。届かないなら None（依頼を出さない）。"""
    low = gas_wei * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def study(state, head, res):
    """だれがいつ取ったか。先に試算でプラスを出していた → won_race、見ていたのに先に取られた → lost_race、見ていなかった → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    fwd = max(state.get("fwd", head - LOG_CHUNK), head - 5 * LOG_CHUNK)
    # 12-25 17:55（paper-judge）：ログを答える提供元の先頭が遅れていると「invalid block range」で断られる（40 回のうち 14 回）。その時は 3 つ手前までで読み直す
    for back in (1, 3):
        to = min(head - back, fwd + LOG_CHUNK - 1)
        if to < fwd:
            return
        try:
            logs = rpc("eth_getLogs", [{"address": CDAI, "topics": [T_LIQ], "fromBlock": hex(fwd), "toBlock": hex(to)}], 30) or []
            break
        except Exception as e:  # noqa: BLE001
            if back == 3 or "block range" not in str(e).lower():
                raise
    state["fwd"] = to + 1
    txs = {}
    for lg in logs:
        who, user, repay, coll, _ = decode(["address", "address", "uint256", "address", "uint256"], bytes.fromhex(lg["data"][2:]))
        t = txs.setdefault(lg["transactionHash"], {"tx": lg["transactionHash"], "block": int(lg["blockNumber"], 16), "by": who, "user": user, "loops": 0, "dai": 0})
        t["loops"] += 1
        t["dai"] += repay // E18
    for t in sorted(txs.values(), key=lambda x: x["block"]):
        opened, seen = state.get("open"), state.get("first_head")
        t["race"] = "won_race" if opened and opened < t["block"] else "lost_race" if seen and seen < t["block"] else "unknown"
        cum[t["race"]] += 1
        if t["race"] == "lost_race":
            fail(res, "race_lost")
        res["earner_seen"] += t["by"].lower() in EARNERS
        state["takes"] = (state.get("takes") or [])[-14:] + [t]


def _step(state, res):
    s, now = read(), time.time()
    gas_price = int(rpc("eth_gasPrice", []), 16)
    state.setdefault("first_head", s["head"])
    price = s["r1"] / s["r0"] * FEE_DEN / FEE_NUM if s["r0"] else 0.0
    full = plan(s, gas_price, cap=False)
    res.update(head=s["head"], pls_usd=s["usd"], gas_price_gwei=round(gas_price / 1e9), shortfall=bool(s["short"]), flash_dai=s["dai"] // E18,
               coll_pls=s["coll"] // E18, gap_pct=round((s["value"] / price - 1) * 100, 3) if price else None,
               gap_all_usd=round(max(0, full[3]) / 1e18 * s["usd"], 4) if full else 0.0, sim_positive_now=0,
               sim_kind="本番と同じ契約の eth_call（契約はまだ無いので state override）")
    p = plan(s, gas_price) if s["short"] else None
    closed = not p or p[3] <= p[4] * gas_price
    if closed:
        fail(res, "no_opportunity")
    elif not s["usd"]:
        fail(res, "price_unreliable")                         # ガス代をドルに直せない回は依頼を出さない
    else:
        res["opportunities"] += 1
        buy, per, loops, guess, gas = p
        max_pay = pay_for(s["r0"], s["r1"], buy) * 1002 // 1000   # 先に取られて値段が上がっていたら、ここで安くやめる
        profit, why = simulate(buy, per, max_pay)
        if why:
            fail(res, why)
        else:
            gas_wei = gas * gas_price
            net = (profit - gas_wei) / 1e18 * s["usd"]
            res["best"] = {"buy_cdai": buy // 10 ** 8, "loops": loops, "gas": gas, "profit_pls": round(profit / 1e18, 1), "guess_pls": round(guess / 1e18, 1),
                           "gas_usd": round(gas_wei / 1e18 * s["usd"], 5), "net_usd": round(net, 4)}
            mp = min_profit_for(profit, gas_wei)
            if mp is None:
                fail(res, "sim_negative")
            else:
                res["sim_positive_now"] = 1
                if not state.get("open"):                     # 同じ機会は 1 回だけ数える
                    state["open"] = s["head"]
                    res["positive"] += 1
                    res["sim_positive_step"] += 1
                    res["est_net_usd"] = round(net, 6)
                key, old = f"{s['r0']}:{s['r1']}", state.get("asked") or {}
                if old.get("key") != key or now - old.get("t", 0) > RESEND_SEC:
                    state["asked"] = {"key": key, "t": now}
                    res["intents"] = [{"chain": CHAIN, "why": f"cDAI {loops} 周の清算 純益 {net:.4f} ドル",
                                       "data": "0x" + run_data(buy, per, max_pay, mp).hex()}]
    try:
        study(state, s["head"], res)                          # 依頼を決めた後に読む。ここが失敗しても依頼は残す
        if closed and state.get("fwd", 0) >= s["head"]:       # 手前までしか読めなかった回は消さない（次の回に残りを数えてから）
            state["open"] = None                              # 閉じるまでに取られた分を数えてから、開いた印を消す
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied", f"logs:{type(e).__name__}:{e}")
    res.update(race_cum=state.get("race_cum"), takes=(state.get("takes") or [])[-5:], open_since=state.get("open"))


def step(state: dict) -> dict:
    t = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "earner_seen": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except ValueError as e:
        res["errors"] += 1
        fail(res, "market_config_bad", e)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied", f"{type(e).__name__}:{e}")
    res["sec"] = round(time.time() - t, 2)
    return res


# live/Contract.sol を (DRY_OWNER, PAIR, CDAI, CETH, WPLS, VAULT) で置いたときの実行コード（solc 0.8.24、--optimize-runs 200。テストが同じものか確かめる）
RUNTIME = "0x608060405260043610610092575f3560e01c80638da5cb5b116100575780638da5cb5b146101a1578063a8aa1b31146101d4578063bcead63e14610207578063f04f27071461023a578063fea4bc2e14610259575f80fd5b8063014bc1ac1461009d5780630dca59c1146100ed57806310d1e85c146101205780632cebdeb2146101415780634760c7ca14610174575f80fd5b3661009957005b5f80fd5b3480156100a8575f80fd5b506100d07f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e364381565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100f8575f80fd5b506100d07f0000000000000000000000006b175474e89094c44da98b954eedeac495271d0f81565b34801561012b575f80fd5b5061013f61013a366004611254565b61028c565b005b34801561014c575f80fd5b506100d07f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a2781565b34801561017f575f80fd5b5061019361018e3660046112b9565b6106ef565b6040519081526020016100e4565b3480156101ac575f80fd5b506100d07f00000000000000000000000000000000000000000000000000000000000fb0e181565b3480156101df575f80fd5b506100d07f000000000000000000000000f45362408bcd023a4fb874588b5914a1c6db0b7181565b348015610212575f80fd5b506100d07f000000000000000000000000ba12222222228d8ba445958a75a0704d566bf2c881565b348015610245575f80fd5b5061013f61025436600461133a565b610ac3565b348015610264575f80fd5b506100d07f0000000000000000000000004ddc2d193948926d02f9b1fe9e1daa0718270ed581565b336001600160a01b037f000000000000000000000000f45362408bcd023a4fb874588b5914a1c6db0b71161415806102cd57506001600160a01b0385163014155b806102da57505f5460ff16155b156102f85760405163379aa0fb60e11b815260040160405180910390fd5b5f8080610307848601866113f5565b60408051600180825281830190925293965091945092505f91906020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090507f0000000000000000000000006b175474e89094c44da98b954eedeac495271d0f84835f8151811061038757610387611427565b60200260200101835f815181106103a0576103a0611427565b6020026020010182815250826001600160a01b03166001600160a01b031681525050507f000000000000000000000000ba12222222228d8ba445958a75a0704d566bf2c86001600160a01b0316635c38449e3084848960405160200161041591906001600160a01b0391909116815260200190565b6040516020818303038152906040526040518563ffffffff1660e01b8152600401610443949392919061147e565b5f604051808303815f87803b15801561045a575f80fd5b505af115801561046c573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92507f0000000000000000000000004ddc2d193948926d02f9b1fe9e1daa0718270ed56001600160a01b0316915063db006a759082906370a0823190602401602060405180830381865afa1580156104dc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105009190611523565b6040518263ffffffff1660e01b815260040161051e91815260200190565b6020604051808303815f875af115801561053a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061055e9190611523565b9050801561058e5760405163d99b752d60e01b815260036004820152602481018290526044015b60405180910390fd5b478481116105b8576040516331708d5960e01b81525f600482015260248101869052604401610585565b7f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a276001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b158015610611575f80fd5b505af1158015610623573d5f803e3d5ffd5b505060405163a9059cbb60e01b81526001600160a01b037f000000000000000000000000f45362408bcd023a4fb874588b5914a1c6db0b7181166004830152602482018a90527f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a2716935063a9059cbb925060440190506020604051808303815f875af11580156106b5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106d9919061153a565b6106e1575f80fd5b505050505050505050505050565b5f336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e11614610739576040516330cd747160e01b815260040160405180910390fd5b5f807f000000000000000000000000f45362408bcd023a4fb874588b5914a1c6db0b716001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610797573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107bb919061157b565b5091509150865f14806107d75750816001600160701b03168710155b806107e0575085155b806107e9575083155b15610810576040516331708d5960e01b81525f600482015260248101859052604401610585565b5f610824886001600160701b0385166115db565b610830906126f36115f4565b610843896001600160701b0385166115f4565b61084f906127106115f4565b610859919061160b565b61086490600161162a565b90508581111561089157604051637cdfc29f60e11b81526004810182905260248101879052604401610585565b5f805460ff19166001178155604080516001600160a01b038c811660208301528183018b9052606080830186905283518084039091018152608083019384905263022c0d9f60e01b9093527f000000000000000000000000f45362408bcd023a4fb874588b5914a1c6db0b71169263022c0d9f92610916928d9291309160840161163d565b5f604051808303815f87803b15801561092d575f80fd5b505af115801561093f573d5f803e3d5ffd5b50505f805460ff1916905550506040516370a0823160e01b81523060048201527f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a276001600160a01b0316906370a0823190602401602060405180830381865afa1580156109ae573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d29190611523565b9350848410156109ff576040516331708d5960e01b81526004810185905260248101869052604401610585565b60405163a9059cbb60e01b81526001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e181166004830152602482018690527f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a27169063a9059cbb906044016020604051808303815f875af1158015610a8b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aaf919061153a565b610ab7575f80fd5b50505095945050505050565b336001600160a01b037f000000000000000000000000ba12222222228d8ba445958a75a0704d566bf2c816141580610afd57505f5460ff16155b15610b1b5760405163379aa0fb60e11b815260040160405180910390fd5b5f610b2882840184611673565b90505f87875f818110610b3d57610b3d611427565b9050602002013590505f7f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e36436001600160a01b031663bd6d894d6040518163ffffffff1660e01b81526004016020604051808303815f875af1158015610ba4573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bc89190611523565b60405163095ea7b360e01b81526001600160a01b037f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e3643811660048301525f1960248301529192507f0000000000000000000000006b175474e89094c44da98b954eedeac495271d0f9091169063095ea7b3906044016020604051808303815f875af1158015610c59573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c7d919061153a565b506040516370a0823160e01b81523060048201525f90670de0b6b3a76400009083906001600160a01b037f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e364316906370a0823190602401602060405180830381865afa158015610cee573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d129190611523565b610d1c91906115f4565b610d26919061160b565b90505b620f4240811115610f09575f83610d43620f4240846115db565b10610d4e5783610d5b565b610d5b620f4240836115db565b604051637af1e23160e11b81526001600160a01b038781166004830152602482018390527f0000000000000000000000004ddc2d193948926d02f9b1fe9e1daa0718270ed5811660448301529192505f917f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e3643169063f5e3c462906064016020604051808303815f875af1158015610df4573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e189190611523565b90508015610e435760405163d99b752d60e01b81526001600482015260248101829052604401610585565b60405163852a12e360e01b8152600481018390527f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e36436001600160a01b03169063852a12e3906024016020604051808303815f875af1158015610ea7573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ecb9190611523565b90508015610ef65760405163d99b752d60e01b81526002600482015260248101829052604401610585565b610f0082846115db565b92505050610d29565b6040516370a0823160e01b81523060048201525f907f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e36436001600160a01b0316906370a0823190602401602060405180830381865afa158015610f6d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f919190611523565b905080156110515760405163a9059cbb60e01b81526001600160a01b037f000000000000000000000000f45362408bcd023a4fb874588b5914a1c6db0b7181166004830152602482018390527f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e3643169063a9059cbb906044016020604051808303815f875af1158015611025573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611049919061153a565b611051575f80fd5b60405163095ea7b360e01b81526001600160a01b037f0000000000000000000000005d3a536e4d6dbd6114cc1ead35777bab948e3643811660048301525f60248301527f0000000000000000000000006b175474e89094c44da98b954eedeac495271d0f169063095ea7b3906044016020604051808303815f875af11580156110dc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611100919061153a565b507f0000000000000000000000006b175474e89094c44da98b954eedeac495271d0f6001600160a01b031663a9059cbb7f000000000000000000000000ba12222222228d8ba445958a75a0704d566bf2c88b8b5f81811061116357611163611427565b9050602002013587611175919061162a565b6040516001600160e01b031960e085901b1681526001600160a01b03909216600483015260248201526044016020604051808303815f875af11580156111bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111e1919061153a565b6111e9575f80fd5b50505050505050505050505050565b6001600160a01b038116811461120c575f80fd5b50565b5f8083601f84011261121f575f80fd5b50813567ffffffffffffffff811115611236575f80fd5b60208301915083602082850101111561124d575f80fd5b9250929050565b5f805f805f60808688031215611268575f80fd5b8535611273816111f8565b94506020860135935060408601359250606086013567ffffffffffffffff81111561129c575f80fd5b6112a88882890161120f565b969995985093965092949392505050565b5f805f805f60a086880312156112cd575f80fd5b85356112d8816111f8565b97602087013597506040870135966060810135965060800135945092505050565b5f8083601f840112611309575f80fd5b50813567ffffffffffffffff811115611320575f80fd5b6020830191508360208260051b850101111561124d575f80fd5b5f805f805f805f806080898b031215611351575f80fd5b883567ffffffffffffffff80821115611368575f80fd5b6113748c838d016112f9565b909a50985060208b013591508082111561138c575f80fd5b6113988c838d016112f9565b909850965060408b01359150808211156113b0575f80fd5b6113bc8c838d016112f9565b909650945060608b01359150808211156113d4575f80fd5b506113e18b828c0161120f565b999c989b5096995094979396929594505050565b5f805f60608486031215611407575f80fd5b8335611412816111f8565b95602085013595506040909401359392505050565b634e487b7160e01b5f52603260045260245ffd5b5f81518084525f5b8181101561145f57602081850181015186830182015201611443565b505f602082860101526020601f19601f83011685010191505092915050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b818110156114cb5785518516835294830194918301916001016114ad565b505085810360408701528751808252908201935091508087015f5b83811015611502578151855293820193908201906001016114e6565b505050508281036060840152611518818561143b565b979650505050505050565b5f60208284031215611533575f80fd5b5051919050565b5f6020828403121561154a575f80fd5b81518015158114611559575f80fd5b9392505050565b80516001600160701b0381168114611576575f80fd5b919050565b5f805f6060848603121561158d575f80fd5b61159684611560565b92506115a460208501611560565b9150604084015163ffffffff811681146115bc575f80fd5b809150509250925092565b634e487b7160e01b5f52601160045260245ffd5b818103818111156115ee576115ee6115c7565b92915050565b80820281158282048414176115ee576115ee6115c7565b5f8261162557634e487b7160e01b5f52601260045260245ffd5b500490565b808201808211156115ee576115ee6115c7565b84815283602082015260018060a01b0383166040820152608060608201525f611669608083018461143b565b9695505050505050565b5f60208284031215611683575f80fd5b8135611559816111f856fea2646970667358221220a832f12119245d2560e8429f21b5b0bbb651dff5e001773d0bd84b37475c491664736f6c63430008180033"
