"""fb_keeper_curve_fees_eth：Curve の手数料の回収（FeeCollector.collect）を進めた人に出る報酬。Ethereum。毎週月曜（UTC）の 24 時間だけ。paper。

作り手：稼ぎ手（earner-pc、2026-12-22）。実資金なし・送信なし・鍵なし。
しくみ（12-22 に公開 RPC で確かめた）：FeeCollector 0xa2bcd1a4…ce00 の collect(address[],address) は誰でも呼べて、
  集めた額の一部が、呼んだ人の指定した宛先に届く。割合は 0 から始まり、24 時間で 2% まで真っすぐ増える（max_fee(2) = 0.02。実測：4.04 時間で 0.337%、20.0 時間で 1.673%）。
  プールの withdraw_admin_fees() も誰でも呼べて、行き先は FeeCollector。同じ取引で続けて呼べば、溜まった手数料の分の報酬がその場で出る。
まねた相手：
  0xc5c586fbc8c54860fefb7d7e1be14a3d0e655b59：0x96ed3137a8a47eea598967c6570ae87017738b9f913d746b0d67fc58d45fedfd（ブロック 26,679,600、+0.8028 USDC、ガス 0.200 ドル）、
    0x3950d441620706391a562bb7b54161ed694b248752ccaa7e18cad58370980f81（26,679,705、+0.6807 USDC、ガス 0.134 ドル）。
  0xa2cba7c4fb7f87c93632b86a47a502fd5218ddfc（12-21 に 154 件）：0x36bbf8cd925a0dab33051b06e08ddc8689d7a01e31ab8a7ec0694907aec606b8（26,676,240、+0.0385 USDC）。
    この単位の契約を 1 つ前のブロックで試算すると 0.03851 USDC（相手は 0.03854。割合が時間で増える分の差）。
使わないもの：古いプール（3pool など）の手数料は運営の窓口 0xecb456ea… を通り、その burn は契約からの呼び出しを断る。運営の制限なので回り込まない
  （12-21 の現金の報酬 約 53 ドルのうち 約 42 ドルはこちら。残りの約 11 ドルだけを狙う）。
速さ：大きい分（1 回 0.4〜0.8 ドル）は、大口の交換で手数料が溜まった次のブロック（12 秒後）に取られることが多い（9 件中 7 件。2 件は 2〜3 ブロック残った）。
やること：
  1. 1 回の eth_call で、時期・割合・FeeCollector の残高・プールごとの溜まった手数料・ETH の値段を読む。月曜以外は溜まり具合だけを残して終わる。
  2. 報酬がガス代を上回るプールとコインだけを選び、本番で送るのと同じ取引（CurveFeeKeeper.collect、未デプロイ）を state override で eth_call する。
  3. ガス後の純益が MIN_NET_USD 以上なら positive に数え（同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  4. FeeCollector から出た報酬のログを読み、こちらが先に見ていたか（won_race / lost_race / unknown）を記録する。
報酬は DAI・USDC・WETH・USDT だけを受け取る（換金できないものを手元に残さない）。割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_curve_fees_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

COLLECTOR = "0xa2bcd1a4efbd04b63cd03f5aff2561106ebcce00"
BURNER = "0xc014a92c76709d6c7f7c7841823b7164d6d2abd4"      # 集めた手数料の残りの行き先（報酬ではない）
OLD_PROXY = "0xecb456ea5365865ebab8a2661b0c503410e9b347"   # 古いプールの窓口。使わない（相手の記録を分けるためだけ）
PRICE_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"  # Uniswap v3 USDC/WETH 0.05%（ガス代と WETH の換算だけ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
DAI = "0x6b175474e89094c44da98b954eedeac495271d0f"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
COINS = (DAI, USDC, WETH, USDT)                            # 番地の小さい順（collect の決まり）。live/ai_live.py の換金できるお金と同じ
DECIMALS = {DAI: 18, USDC: 6, WETH: 18, USDT: 6}
# 12-21 に手数料を FeeCollector へ直接送ったプールのうち、現金の額が大きい順：(プール, {現金のコイン: 番号})。coins() と admin_balances() で確かめた
POOLS = (
    ("0xd001ae433f254283fece51d4acce8c53263aa186", {USDC: 0}),
    ("0x6f63deedc9870d6c16fc644c6654748352cdc87c", {USDC: 1}),
    ("0xc061caa073f3d95f80f8e5428d32d2d76f5e1622", {USDC: 1}),
    ("0x4dece678ceceb27446b35c672dc7d61f30bad69e", {USDC: 0}),
    ("0x5b03cccab7ba3010fa5cad23746cbf0794938e96", {USDT: 0}),
    ("0x390f3595bca2df7d23783dfd126427cceb997bf4", {USDT: 0}),
    ("0xc2921134073151490193ac7369313c8e0b08e1e7", {USDC: 0}),
    ("0x4f493b7de8aac7d55f71853688b1f7c8f0243c85", {USDC: 0, USDT: 1}),
    ("0xdb74dfdd3bb46be8ce6c33dc9d82777bcfc3ded5", {WETH: 0}),
    ("0xe521ba88837b2726e5343cca91ada6f19f356c45", {USDT: 1}),
    ("0xe47e8ced9d94aa43c922627782e29b41a93202af", {USDC: 1}),
    ("0x02950460e2b9529d0e00284a5fa2d7bdf3fa4d72", {USDC: 1}),
    ("0x8273cb2cf9af3228fd14af25b5b1de2a9676c372", {USDT: 1}),
    ("0xefc6516323fbd28e80b85a497b65a86243a54b3e", {USDC: 1}),
    ("0x97ba10115da528c113462ede9c20d7adc806d93f", {USDC: 0}),
    ("0x5018be882dcce5e3f2f3b0913ae2096b9b3fb61f", {USDC: 0}),
    ("0xafec61e7a604f8f81f7cab64ec75bfa07c542630", {USDC: 1}),
    ("0xf4d0cf32908b2c7f1021339c43df0f77f06896d7", {USDC: 0}),
    ("0x383e6b4437b59fff47b619cba855ca29342a8559", {USDC: 1}),
    ("0x1edd809bc939dc80630cd9f7aea2247a83440fe5", {USDC: 1}),
    ("0x9c3b46c0ceb5b9e304fcd6d88fc50f7dd24b31bc", {WETH: 0}),
    ("0xd6937ea8d33b0c21348f36f7895fde3054ba4927", {USDT: 1}),
)
EPOCH_COLLECT = 2
E18 = 10 ** 18
WEEK = 7 * 86400
MONDAY = 4 * 86400                                         # 1970-01-01 は木曜。月曜 00:00 UTC までの秒

DRY_ADDR = "0x00000000000000000000000000000000000fb1c3"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
MIN_NET_USD = 0.02
GAS_BASE, GAS_POOL, GAS_COIN = 100_000, 75_000, 65_000     # 選ぶときの目安だけ（純益は eth_estimateGas で数える）
GAS_FALLBACK = 450_000
SIM_GAS = 5_000_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 1000, 100, 1, 3
STUDY_EVERY_SEC = 300
MAX_BACK = 7300                                            # 初回にさかのぼる幅（約 24 時間）

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
S_COLLECT = sel("collect(address[],address[],uint256[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_BAL, S_ADMIN, S_SLOT0 = sel("balanceOf(address)"), sel("admin_balances(uint256)"), sel("slot0()")
S_EPOCH, S_FEE = sel("epoch()"), sel("fee(uint256)")
REVERT_KIND = {
    "0x" + sel("RewardShort(uint256,uint256,uint256)").hex(): ("sim_negative", "RewardShort"),
    "0x" + sel("BadArgs()").hex(): ("sim_revert_route", "BadArgs"),
    "0x" + sel("NotOwner()").hex(): ("sim_revert_route", "NotOwner"),
}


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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if d[:10] == "0x08c379a0":
        try:
            return "sim_revert_protocol", "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "req:?"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def u256(n):
    return int(n).to_bytes(32, "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def state_calls():
    calls = [(COLLECTOR, S_EPOCH), (COLLECTOR, S_FEE + u256(EPOCH_COLLECT)), (PRICE_POOL, S_SLOT0)]
    calls += [(c, S_BAL + pad(COLLECTOR)) for c in COINS]
    return calls + [(p, S_ADMIN + u256(i)) for p, idx in POOLS for i in idx.values()]


def read_state():
    """1 回の eth_call で全部読む。時期・値段・（集める時期の）割合が読めなければ None。読めないプールは 0 とみなす（数を unread、番地を lost に残す）。"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in state_calls()]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
    r = [int.from_bytes(bytes(b)[:32], "big") if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    if r[0] is None or not r[2] or (r[0] == EPOCH_COLLECT and r[1] is None):
        return None
    rest = iter(r[3 + len(COINS):])
    pools = {p: {c: next(rest) for c in idx} for p, idx in POOLS}
    lost = [c for c, x in zip(COINS, r[3:]) if x is None] + [p for p, m in pools.items() if None in m.values()]
    return {"epoch": r[0], "fee": r[1] or 0, "eth_usd": 1e12 / (r[2] / 2 ** 96) ** 2, "held": dict(zip(COINS, [x or 0 for x in r[3:3 + len(COINS)]])),
            "unread": sum(v is None for m in pools.values() for v in m.values()), "lost": lost, "pools": {p: {c: v or 0 for c, v in m.items()} for p, m in pools.items()}}


def usd(coin, amount, eth_usd):
    return amount / 10 ** DECIMALS[coin] * (eth_usd if coin == WETH else 1.0)


def next_open(now):
    """次（または今）の月曜 00:00 UTC。"""
    start = (int(now) - MONDAY) // WEEK * WEEK + MONDAY
    return start if now < start + 86400 else start + WEEK


# ---------- 選ぶ ----------

def choose(s, gas_usd):
    """報酬がガス代を上回るプールとコインだけを選ぶ。gas_usd は 1 ガスのドル。→ (プール, コイン, 見込みの純益)"""
    rate = s["fee"] / E18
    held = {c: usd(c, a, s["eth_usd"]) * rate for c, a in s["held"].items()}
    gain = {p: {c: usd(c, a, s["eth_usd"]) * rate for c, a in m.items()} for p, m in s["pools"].items()}
    pools = [p for p, _ in POOLS if sum(gain[p].values()) > GAS_POOL * gas_usd]
    while True:
        by_coin = {c: held[c] + sum(gain[p].get(c, 0.0) for p in pools) for c in COINS}
        coins = [c for c in COINS if by_coin[c] > GAS_COIN * gas_usd]
        keep = [p for p in pools if sum(v for c, v in gain[p].items() if c in coins) > GAS_POOL * gas_usd]
        if keep == pools:
            break
        pools = keep
    if not coins:
        return [], [], -GAS_BASE * gas_usd
    return pools, coins, sum(by_coin[c] for c in coins) - (GAS_BASE + GAS_POOL * len(pools) + GAS_COIN * len(coins)) * gas_usd


def collect_data(pools, coins, mins=None):
    """本番で送るのと同じ calldata。"""
    return S_COLLECT + encode(["address[]", "address[]", "uint256[]"], [pools, coins, mins or [1] * len(coins)])


def mins_for(got, reward_usd, cost_usd):
    """本番の下限：コインごとに、試算の報酬の半分か、合計がガス代の 1.5 倍になる割合の大きい方。試算の額は超えない。"""
    share = min(1.0, max(0.5, 1.5 * cost_usd / reward_usd if reward_usd > 0 else 1.0))
    return [max(1, min(g, int(g * share))) for g in got]


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner・collector は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word("0x0"): word(owner), word("0x1"): word(COLLECTOR)}}}


# ---------- 相手と見比べる ----------

def scan(state, head, res):
    """FeeCollector から現金が出たログを新しい側へ読む。→ {(ブロック, 順番, 取引): {コイン: [報酬, 合計]}}"""
    tip = head - LOG_LAG
    state.setdefault("fwd", max(0, tip - MAX_BACK))
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    got = {}
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": list(COINS),
                                        "topics": [T_TRANSFER, "0x" + pad(COLLECTOR).hex()]}], 30) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range" or "timed out" in str(e).lower():
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for lg in logs:
            m = got.setdefault((int(lg["blockNumber"], 16), int(lg["transactionIndex"], 16), lg["transactionHash"]), {})
            x = m.setdefault(lg["address"].lower(), [0, 0])
            a = int(lg["data"], 16)
            x[0] += 0 if lg["topics"][2][-40:].lower() == BURNER[2:] else a
            x[1] += a
        state["fwd"] = to + 1
    return got


def moved_pools(tx):
    """相手の取引で、手数料を FeeCollector へ移したプール（受領書の Transfer の出どころ）。先に移してあった分だけを集めた取引なら空。"""
    return {"0x" + lg["topics"][1][-40:].lower() for lg in rpc("eth_getTransactionReceipt", [tx])["logs"]
            if len(lg["topics"]) == 3 and lg["topics"][0] == T_TRANSFER and lg["topics"][2][-40:].lower() == COLLECTOR[2:]}


def study(state, head, res, eth_usd):
    """相手が報酬を取った取引ごとに：同じプール（先に移してあった分だけなら同じコイン）の依頼を先に出せていた → won、見張っていたのに出せていなかった → lost、見張る前・受領書が読めない → unknown。
    小さい分（見込みの純益が MIN_NET_USD に届かない報酬）は数えない。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    st = state.setdefault("taker_stats", {"n": 0, "reward_usd": 0.0, "small": 0})
    for (blk, idx, tx), m in sorted(scan(state, head, res).items()):
        reward = sum(usd(c, r, eth_usd) for c, (r, _) in m.items())
        st["n"] += 1
        st["reward_usd"] = round(st["reward_usd"] + reward, 4)
        if reward < 0.1:
            st["small"] += 1
            continue
        eps, src = [e for e in state.get("episodes", []) if e["block"] < blk <= e.get("gone_block", blk)], ()
        k = "lost_race" if 0 < state.get("first_block", 0) < blk else "unknown"
        if any("asked" in e for e in eps):                 # 12-27：同じコインでも、頼んでいない別のプールの分は「先に出せていた」に数えない
            try:
                src = moved_pools(tx) or set(m)
            except Exception:  # noqa: BLE001
                k = "unknown"
        eps = [e for e in eps if (any(e["asked"].get(x, blk) < blk for x in src) if "asked" in e else set(e["coins"]) & set(m))]
        k = "won_race" if eps else k
        cum[k] += 1
        row = {"block": blk, "index": idx, "tx": tx, "reward_usd": round(reward, 4), "race": k}
        if eps:
            row.update({"our_block": eps[-1]["block"], "our_net_usd": eps[-1]["net_usd"]})
        elif k == "lost_race":
            fail(res, "race_lost")
        state["takes"] = (state.get("takes") or [])[-14:] + [row]


# ---------- 1 回 ----------

def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0})
    state.setdefault("first_block", head)
    s = read_state()
    if s is None:
        fail(res, "rpc_denied", "FeeCollector か値段が読めない")      # 12-27：「機会なし」と数えると、見えていないことが分からない
        return
    waiting = {c: usd(c, s["held"][c] + sum(m.get(c, 0) for m in s["pools"].values()), s["eth_usd"]) for c in COINS}
    res.update({"epoch": s["epoch"], "fee_pct": round(s["fee"] / 1e16, 4), "eth_usd": round(s["eth_usd"], 2), "unread": s["unread"],
                "waiting_usd": round(sum(waiting.values()), 2), "opens_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(next_open(t0)))})
    live = False
    if s["epoch"] != EPOCH_COLLECT or not s["fee"]:
        fail(res, "no_opportunity")
    else:
        live = attempt(state, res, s, head)
    eps = state.setdefault("episodes", [])
    if live is False and s["epoch"] == EPOCH_COLLECT and eps and set(s["lost"]) & {*eps[-1]["coins"], *eps[-1].get("asked", ())}:
        live = None                                        # 12-27：続いている機会のプールか残高が読めていない。読めないだけでは終わりにしない（次の成功を新しい機会と数えてしまう）
    if eps and live is False:
        eps[-1].setdefault("gone_block", head)
    state["episodes"] = eps[-30:]
    # 12-27：依頼が出た回は、相手の記録を後に回して先に返す（送る係へ渡るのは回の終わり）。依頼が続くときも、間隔の 2 倍までには読む
    if t0 - state.get("study_t", 0) >= STUDY_EVERY_SEC * (2 if res.get("intents") else 1) and (s["epoch"] in (EPOCH_COLLECT, EPOCH_COLLECT * 2) or "fwd" not in state):
        state["study_t"] = t0
        study(state, head, res, s["eth_usd"])
    if s["epoch"] not in (EPOCH_COLLECT, EPOCH_COLLECT * 2):
        state["fwd"] = head                                # 集める時期の外では報酬のログは出ない。読み残しを作らない
    res.update({"race_cum": state.get("race_cum"), "taker_stats": state.get("taker_stats"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state["episodes"][-3:], "sec": round(time.time() - t0, 2)})


def attempt(state, res, s, head):
    """集める時期：本番と同じ取引を試算する。ガス後の純益が MIN_NET_USD 以上なら True、届かないか取り消しなら False、通信の失敗で分からなければ None。"""
    gas_price = int(rpc("eth_gasPrice", []), 16)
    per_gas = gas_price / E18 * s["eth_usd"]
    pools, coins, est = choose(s, per_gas)
    res["est_net_now"] = round(est, 5)
    if not coins or est <= 0:
        fail(res, "no_opportunity")
        return False
    res["opportunities"] += 1
    row = {"pools": [p[:10] for p in pools], "coins": [c[:10] for c in coins], "est_net_usd": round(est, 5), "gwei": round(gas_price / 1e9, 4)}
    res["candidate"] = row
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + collect_data(pools, coins).hex()}
    try:
        got = list(decode(["uint256[]"], bytes.fromhex(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()])[2:]))[0])
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row["result"] = name
        fail(res, kind, name)
        return None if kind.startswith("rpc_") else False
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    reward, cost = sum(usd(c, g, s["eth_usd"]) for c, g in zip(coins, got)), gas * per_gas
    net = reward - cost
    row.update({"result": "sim_ok", "reward_usd": round(reward, 5), "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return None if "gas_guess" in row else False       # 見積もりが読めず、目安のガスで届かないだけなら分からない
    res["sim_positive_now"] = 1
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。先に誰かが集めていれば下限に届かず取り消し
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Curve の手数料の回収 報酬 {reward:.3f} ドル 純益 {net:.3f} ドル",
                                          "data": "0x" + collect_data(pools, coins, mins_for(got, reward, cost)).hex()})
    eps = state.setdefault("episodes", [])
    if not eps or "gone_block" in eps[-1]:                 # 続いている同じ機会は 1 回だけ数える
        eps.append({"block": head, "net_usd": round(net, 5), "coins": coins})
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    for x in (*pools, *coins):                             # どのプール・コインの依頼を、いつから出していたか（study が相手の取引と見比べる）
        eps[-1].setdefault("asked", {}).setdefault(x, head)
    return True


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# CurveFeeKeeper の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061003f575f3560e01c80633377ad97146100435780638da5cb5b1461006c578063913e77ad14610096575b5f80fd5b610056610051366004610502565b6100a9565b6040516100639190610595565b60405180910390f35b5f5461007e906001600160a01b031681565b6040516001600160a01b039091168152602001610063565b60015461007e906001600160a01b031681565b5f546060906001600160a01b031633146100d6576040516330cd747160e01b815260040160405180910390fd5b838015806100e45750828114155b1561010257604051634e70768d60e01b815260040160405180910390fd5b5f5b8781101561018b5788888281811061011e5761011e6105d8565b90506020020160208101906101339190610607565b6001600160a01b03166330c540856040518163ffffffff1660e01b81526004015f604051808303815f87803b15801561016a575f80fd5b505af115801561017c573d5f803e3d5ffd5b50505050806001019050610104565b508067ffffffffffffffff8111156101a5576101a5610627565b6040519080825280602002602001820160405280156101ce578160200160208202803683370190505b5091505f5b81811015610291578686828181106101ed576101ed6105d8565b90506020020160208101906102029190610607565b5f546040516370a0823160e01b81526001600160a01b0391821660048201529116906370a0823190602401602060405180830381865afa158015610248573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061026c919061063b565b83828151811061027e5761027e6105d8565b60209081029190910101526001016101d3565b506001545f546040516342b1689d60e01b81526001600160a01b03928316926342b1689d926102c8928b928b921690600401610652565b5f604051808303815f87803b1580156102df575f80fd5b505af11580156102f1573d5f803e3d5ffd5b505050505f5b818110156104ae57828181518110610311576103116105d8565b602002602001015187878381811061032b5761032b6105d8565b90506020020160208101906103409190610607565b5f546040516370a0823160e01b81526001600160a01b0391821660048201529116906370a0823190602401602060405180830381865afa158015610386573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103aa919061063b565b6103b491906106b2565b8382815181106103c6576103c66105d8565b6020026020010181815250508484828181106103e4576103e46105d8565b905060200201355f0361040a57604051634e70768d60e01b815260040160405180910390fd5b84848281811061041c5761041c6105d8565b90506020020135838281518110610435576104356105d8565b602002602001015110156104a65780838281518110610456576104566105d8565b6020026020010151868684818110610470576104706105d8565b6040516329fabf3560e21b8152600481019590955260248501939093525060209091020135604482015260640160405180910390fd5b6001016102f7565b50509695505050505050565b5f8083601f8401126104ca575f80fd5b50813567ffffffffffffffff8111156104e1575f80fd5b6020830191508360208260051b85010111156104fb575f80fd5b9250929050565b5f805f805f8060608789031215610517575f80fd5b863567ffffffffffffffff8082111561052e575f80fd5b61053a8a838b016104ba565b90985096506020890135915080821115610552575f80fd5b61055e8a838b016104ba565b90965094506040890135915080821115610576575f80fd5b5061058389828a016104ba565b979a9699509497509295939492505050565b602080825282518282018190525f9190848201906040850190845b818110156105cc578351835292840192918401916001016105b0565b50909695505050505050565b634e487b7160e01b5f52603260045260245ffd5b80356001600160a01b0381168114610602575f80fd5b919050565b5f60208284031215610617575f80fd5b610620826105ec565b9392505050565b634e487b7160e01b5f52604160045260245ffd5b5f6020828403121561064b575f80fd5b5051919050565b604080825281018390525f8460608301825b86811015610692576001600160a01b0361067d846105ec565b16825260209283019290910190600101610664565b506001600160a01b03949094166020939093019290925250909392505050565b818103818111156106d157634e487b7160e01b5f52601160045260245ffd5b9291505056fea2646970667358221220ecad4380f0665fb7093a57970ed7f38059a123b6dae43ebf936a29354d69732b64736f6c63430008180033"
