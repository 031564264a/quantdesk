"""fb_liq_amply_zkcro：Cronos zkEVM の Aave v3 型の貸し借り（Amply Finance とみられる。本体 0x4643aca4…）の清算を、見るだけで試算する paper の単位。

作り手：builder（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし・live/ なし。
まねた相手：契約 0x3fda0ad815cbab489ee74d81c1723c6a20b1b52a（送り主 0x1dca3952…、関数 0x522481e7）。
  V2 のプールから借りて返済 → 担保を受け取る → V2 のプール 2〜3 段で売る → 返す → 残りを送り主へ。元手なし・1 取引。
証拠の取引（受領書と、1 つ前のブロックでの eth_call の再現を tools/rpc_quick.py で確かめた）：
  0x0c808b3381cfef7697d9328c0fd1bc16f19d877fa7ae0128cac59a19f298fb67（12-05、ブロック 2701544、4,566 wzkCRO を返済、残り 441.87 wzkCRO）
  0x7109622b290d9b2fc94c2dfd1fc5bb729a73455e818f56acd36a938f1ce501cf（11-16、206.58 USDC を返済し 5,220 wzkCRO を受け取った。自分の元手）
数字と、取れる額の上限（161 日で 約 690 ドル、上位 2 件で 377 ドル）：notes/fb/2026-12-23-0755-fb_liq_amply_zkcro.md。

live/ を付けない理由：このチェーンの ContractDeployer（0x8006）の allowedBytecodeTypesToDeploy() は 0（EraVM だけ）で、solc の普通の
バイトコードはデプロイできない。しかも eth_call の state override では普通のバイトコードも動くので、試算だけ通って本番で失敗する。

やること（1 回 = 60 秒ごと）：
  1. Borrow・LiquidationCall のログで借り手を足す（12-23 までの 626 人は SEED）。Multicall3 が無いので 1 人ずつ読む。
  2. 健全度が 1 に近い人・長く読んでいない人から順に getUserAccountData を読む。
  3. 割れて担保が残る人は、担保と借金の全部の組・大きさを、オラクルと V2 のプールの残高から計算する（本体の flashLoanSimple で借りる想定）。
  4. いちばん良い案の liquidationCall を、仮の住所に残高と許可を置いた eth_call で本当に通るか確かめる（売る所は計算だけ）。
  5. 起動後に過去の実例（ブロック 2701543）を同じ道で計算し、replay に出す。機会 0 が「無い」のか「読めていない」のかを区別するため。
他人の利益は est_net_usd に数えない。割り込みはしない。自己完結。勝率は入っていない。
集中流動性のプール（ETH/vETH など）は使わないので、ETH の組は少なめに出る。
"""
import json
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_amply_zkcro"
CHAIN = "zkcro"
RELAY = "http://127.0.0.1:8545/paper/zkcro"

POOL = "0x4643aca481f5c9843cb73cd9ed274a1b247f3d2b"
ORACLE = "0xf43e78e5f1204c5cab40dd2825f1bee9451e267e"
EARNER = "0x3fda0ad815cbab489ee74d81c1723c6a20b1b52a"
DUMMY = "0x00000000000000000000000000000000000d1337"      # 試算の from（だれの物でもない）
WZKCRO, VUSD = "0xc1bf55ee54e16229d9b369a5502bfe5fc9f20b6d", "0x5b91e29ae5a71d9052620acb813d5ac25ec7a4a2"
VETH, CRO = "0x271602a97027ee1dd03b1e6e5db153eb659a80b1", "0xbcaa34ff9d5bfd0d948b18cf6bf39a882f4a1cbd"
ETH, USDC = "0x898b3560affd6d955b1574d87ee09e46669c60ea", "0xaa5b845f8c9c047779bedf64829601d8b264076c"
# 記号, 桁, 残高の slot, 許可の slot（slot は stateDiff を置いて balanceOf・allowance が変わることで確かめた）
TOKENS = {WZKCRO: ("wzkCRO", 18, 0, 1), VUSD: ("vUSD", 18, 51, 52), VETH: ("vETH", 18, 51, 52),
          CRO: ("CRO", 8, 51, 52), ETH: ("ETH", 18, 51, 52), USDC: ("USDC", 6, 51, 52)}
# V2 のプール（手数料 0.3%。受領書の売買 17 件から逆算して 0.997 と一致）: 番地 -> (token0, token1)
PAIRS = {"0xa61947027cadbe9505d2a40e73eb21cb957e2dad": (VUSD, WZKCRO),
         "0x006022eb9de7869e84f021605ae23be6c7d2d952": (VUSD, USDC),
         "0xfce6b991aa373769f8ce627cd6e1c4d31e46347f": (VETH, WZKCRO),
         "0x45e149b212b1c4c2618527de767a5844079f9fde": (CRO, WZKCRO),
         "0xbc425fdb0b5de3d81862ef8fc93287a40b4991d8": (VETH, VUSD),
         "0x113f8df95b93893c0fc20e9411d6e78f32d5a9da": (VETH, ETH)}
MAX_HOPS = 3
BONUS_BP = 11000            # 6 資産とも 10%（getConfiguration。MARKET_TTL ごとに読み直す）
PROTO_FEE_BP = 1000         # 上乗せ分のうち本体が取る割合
FLASH_BP = 5                # FLASHLOAN_PREMIUM_TOTAL() = 5
CLOSE_ALL_HF = 0.95         # これより下は全部、上は半分まで返済できる
GAS_UNITS = 1_000_000       # 証拠の取引は 39 万〜103 万
SIM_GAS = 20_000_000
MARKET_TTL = 6 * 3600

READS_PER_STEP = 36         # 1 回に読む人数（中継の公開ノードは 1 秒 4 回）
STEP_BUDGET_SEC = 40
MIN_COLL_USD = 1.0          # 担保がこれ以下の割れた人は不良債権（取れるものが無い）
MAX_CANDIDATES = 2
LOG_CHUNK, LOG_CHUNKS, LOG_LAG = 5000, 4, 1
SEED_TO = 2710633           # 下の借り手は、ここまでの全部の Borrow のログ 13,073 件から集めた

# 過去の実例。相手の残り 441.87 wzkCRO（12-05 01:17 UTC）。1 つ前のブロックを同じ道で計算する
REPLAY = {"user": "0x2b87ef6567a9dc667f1938b8df071ffdeb3d6985", "block": 2701543, "coll": USDC, "debt": WZKCRO, "their_debt": 4566397522747709194240,
          "their_net": 441871734267061700000}
REPLAY_TRIES, REPLAY_GAP = 5, 1800

SESSION = requests.Session()


def kec(b):
    return keccak.new(digest_bits=256, data=b).digest()


def sel(sig):
    return kec(sig.encode()).hex()[:8]


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
S_ACCOUNT, S_BAL, S_RESERVES = sel("getUserAccountData(address)"), sel("balanceOf(address)"), sel("getReserves()")
S_PRICES, S_RDATA, S_CONF = sel("getAssetsPrices(address[])"), sel("getReserveData(address)"), sel("getConfiguration(address)")
S_LIQ = sel("liquidationCall(address,address,address,uint256,bool)")


class RpcError(RuntimeError):
    pass


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if j.get("error") is not None:
        raise RpcError(json.dumps(j["error"])[:300])
    return j["result"]


def u256(n):
    return "%064x" % n


def aw(a):
    return a[2:].lower().rjust(64, "0")


def tag(block):
    return block if isinstance(block, str) else hex(block)


def words(to, data, block="latest"):
    """eth_call の戻りを 32 バイトごとの整数にする。空の答えは失敗として扱う（0 と取り違えない）。"""
    h = (rpc("eth_call", [{"to": to, "data": "0x" + data}, tag(block)]) or "0x")[2:]
    if len(h) < 64:
        raise RpcError("empty_result")
    return [int(h[i:i + 64], 16) for i in range(0, len(h), 64)]


def rpc_kind(e):
    m = str(e).lower()
    if "revert" in m:
        return "sim_revert_protocol"
    if "range" in m or "too many results" in m:
        return "rpc_range"
    if "empty_result" in m:
        return "rpc_empty"
    return "rpc_denied"


# ---------- 計算（通信なし） ----------

def out_v2(x, rin, rout):
    return x * 997 * rout // (rin * 1000 + x * 997) if x > 0 and rin > 0 and rout > 0 else 0


def routes(coll, debt):
    """担保 → 借金の通貨の道 [[(プール, 入る側の番号), …]]。同じ通貨なら売らない。"""
    if coll == debt:
        return [[]]
    out = []

    def walk(tok, path, used):
        if tok == debt:
            out.append(path)
            return
        if len(path) >= MAX_HOPS:
            return
        for p, (t0, t1) in PAIRS.items():
            if p not in used and tok in (t0, t1):
                i = 0 if tok == t0 else 1
                walk(t1 if i == 0 else t0, path + [(p, i)], used | {p})
    walk(coll, [], frozenset())
    return out


def sell(amount, route, res):
    for p, i in route:
        amount = out_v2(amount, res[p][i], res[p][1 - i])
    return amount


def seize(repay, coll, debt, prices, coll_bal, bonus):
    """(実際の返済額, 清算する人が受け取る担保)。本体の計算の写し。担保が足りなければ返済を減らす。"""
    pc, pd, dc, dd = prices[coll], prices[debt], 10 ** TOKENS[coll][1], 10 ** TOKENS[debt][1]
    c = repay * pd * dc * bonus // (pc * dd * 10000)
    if c > coll_bal:
        c = coll_bal
        repay = c * pc * dd * 10000 // (pd * dc * bonus)
    return repay, c - (c - c * 10000 // bonus) * PROTO_FEE_BP // 10000


def best_plan(hf, colls, debts, prices, res, bonus, cash):
    """全部の組・道・大きさから、借金の通貨で残る額のドルが最大の案。→ dict か None
    cash：本体に残っている現物。担保の現物が足りないと本体が Panic(0x11) で取り消す（12-03 の USDC の担保で実際にそうだった）。"""
    best = None
    for d, owed in debts.items():
        cap = owed if hf < CLOSE_ALL_HF else owed // 2
        if cap <= 0 or not prices.get(d):
            continue
        for c, bal in colls.items():
            if bal <= 0 or not prices.get(c):
                continue
            for rt in routes(c, d):
                def plan(x):
                    repay, got = seize(x, c, d, prices, bal, bonus.get(c, BONUS_BP))   # noqa: B023
                    if got > cash.get(c, 0) or repay > cash.get(d, 0):   # noqa: B023
                        return 0, 0, 0
                    left = sell(got, rt, res) - repay - (repay * FLASH_BP + 9999) // 10000   # noqa: B023
                    return left, repay, got
                xs = [cap * k // 64 for k in range(1, 65)] + [cap // 128, cap // 256, cap // 512]
                left, repay, got = max((plan(x) for x in xs if x > 0), default=(0, 0, 0))
                usd = left / 10 ** TOKENS[d][1] * prices[d] / 1e8
                if repay > 0 and (best is None or usd > best["usd"]):
                    best = {"coll": c, "debt": d, "repay": repay, "got": got, "profit": left, "usd": usd, "route": [p for p, _ in rt]}
    return best


# ---------- 読む ----------

def load_market(state, now):
    if state.get("market") and now - state["market"]["t"] < MARKET_TTL:
        return state["market"]
    m = {"t": now, "a": {}, "v": {}, "bonus": {}}
    for t in TOKENS:
        w = words(POOL, S_RDATA + aw(t))
        cfg = w[0]
        m["a"][t], m["v"][t] = "0x" + "%040x" % w[7], "0x" + "%040x" % w[8]      # このチェーンの本体は固定金利の欄が無く、13 語
        m["bonus"][t] = cfg >> 32 & 0xffff
        if not m["bonus"][t] or not w[7] or not w[8]:
            raise RpcError("market_config_bad")
    state["market"] = m
    return m


def read_prices(block="latest"):
    ts = list(TOKENS)
    w = words(ORACLE, S_PRICES + u256(32) + u256(len(ts)) + "".join(aw(t) for t in ts), block)
    if len(w) != len(ts) + 2:
        raise RpcError("price_unreliable")
    return dict(zip(ts, w[2:]))


def read_pools(block="latest"):
    return {p: words(p, S_RESERVES, block)[:2] for p in PAIRS}


def read_cash(market, block="latest"):
    return {t: words(t, S_BAL + aw(market["a"][t]), block)[0] for t in TOKENS}


def read_account(user, block="latest"):
    """(担保ドル, 借金ドル, 健全度)"""
    w = words(POOL, S_ACCOUNT + aw(user), block)
    return w[0] / 1e8, w[1] / 1e8, min(w[5] / 1e18, 1e6)


def evaluate(market, user, hf, prices, pools, cash, block="latest"):
    colls = {t: words(market["a"][t], S_BAL + aw(user), block)[0] for t in TOKENS}
    debts = {t: words(market["v"][t], S_BAL + aw(user), block)[0] for t in TOKENS}
    return best_plan(hf, colls, debts, prices, pools, market["bonus"], cash)


def map_slot(key, slot):
    return kec(bytes.fromhex(aw(key)) + (slot if isinstance(slot, bytes) else slot.to_bytes(32, "big")))


def check_liquidation(user, plan, block="latest"):
    """仮の住所に借金の通貨の残高と許可を置き、本物の本体で liquidationCall を流す。通れば True、取り消しは RpcError。"""
    _, _, sb, sa = TOKENS[plan["debt"]]
    big = "0x" + u256(plan["repay"] * 2)
    diff = {"0x" + map_slot(DUMMY, sb).hex(): big, "0x" + map_slot(POOL, map_slot(DUMMY, sa)).hex(): big}
    data = S_LIQ + aw(plan["coll"]) + aw(plan["debt"]) + aw(user) + u256(plan["repay"]) + u256(0)
    rpc("eth_call", [{"from": DUMMY, "to": POOL, "data": "0x" + data, "gas": hex(SIM_GAS)}, tag(block), {plan["debt"]: {"stateDiff": diff}}])
    return True


def show(plan):
    s = lambda t: TOKENS[t][0]  # noqa: E731
    return {"coll": s(plan["coll"]), "debt": s(plan["debt"]), "repay": plan["repay"] / 10 ** TOKENS[plan["debt"]][1],
            "got": plan["got"] / 10 ** TOKENS[plan["coll"]][1], "profit": plan["profit"] / 10 ** TOKENS[plan["debt"]][1],
            "profit_usd": round(plan["usd"], 4), "hops": len(plan["route"])}


def replay(state, market, now):
    """過去の実例を 1 度だけ計算する。過去の状態を返さないノードなら unavailable（機会の有無とは関係ない）。"""
    r = state.setdefault("replay", {"status": "pending", "tries": 0, "t": 0})
    if r["status"] in ("ok", "mismatch") or r["tries"] >= REPLAY_TRIES or now - r["t"] < REPLAY_GAP:
        return
    r["tries"] += 1
    r["t"] = now
    c = REPLAY
    try:
        _, _, hf = read_account(c["user"], c["block"])
        plan = evaluate(market, c["user"], hf, read_prices(c["block"]), read_pools(c["block"]),
                        read_cash(market, c["block"]), c["block"])
        if not plan:
            r.update({"status": "mismatch", "hf": hf, "why": "no_plan"})
            return
        r.update({"hf": round(hf, 5), **show(plan), "their_net": c["their_net"] / 1e18})
        r["liquidation_call"] = check_liquidation(c["user"], plan, c["block"])
        good = hf < 1 and (plan["coll"], plan["debt"]) == (c["coll"], c["debt"]) and plan["profit"] >= 0.9 * c["their_net"]
        r["status"] = "ok" if good else "mismatch"
        r.pop("why", None)
    except Exception as e:  # noqa: BLE001
        r.update({"status": "unavailable", "why": (type(e).__name__ + ": " + str(e))[:160]})


# ---------- 1 回 ----------

def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [str(detail)[:160]])[-4:]


def scan(state, head, res):
    """新しい Borrow・LiquidationCall を読む。→ 清算の一覧。読めなければ進めない（次の回に同じ所から）。"""
    liqs = []
    for _ in range(LOG_CHUNKS):
        frm = state.setdefault("fwd", SEED_TO + 1)
        to = min(head - LOG_LAG, frm + LOG_CHUNK - 1)
        if to < frm:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": POOL, "fromBlock": hex(frm), "toBlock": hex(to)}], 30)
            if logs is None:
                raise RpcError("empty_result")
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e))
            break
        for lg in logs:
            t = lg.get("topics") or [""]
            if t[0] == T_BORROW and len(t) >= 3:
                state["acct"]["0x" + t[2][-40:].lower()] = None      # 新しい借り手・借り増し → 先に読む
            elif t[0] == T_LIQ and len(t) >= 4:
                d = (lg.get("data") or "0x")[2:]
                u = "0x" + t[3][-40:].lower()
                state["acct"][u] = None
                liqs.append({"user": u, "block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"),
                             "liquidator": "0x" + d[2 * 64 + 24:3 * 64].lower()})
        state["fwd"] = to + 1
    return liqs


def judge(state, liqs, res):
    """他人の清算と見比べる：2 ブロック以上前に試算ができていた → won_race、同じブロック以後か試算なし → lost_race、間が 1 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    now = {"won_race": 0, "lost_race": 0, "unknown": 0}
    for q in liqs:
        ep = state["episodes"].pop(q["user"], None)
        gap = q["block"] - ep["block"] if ep else None
        k = "lost_race" if gap is None or gap <= 0 else "unknown" if gap == 1 else "won_race"
        now[k] += 1
        cum[k] += 1
        state["last_liqs"] = (state.get("last_liqs", []) + [{**q, "race": k, "gap": gap}])[-5:]
    return now


def order(acct, now):
    """読む順：未読 → 健全度が 1 に近くて長く読んでいない人。借金 0 の人は新しい Borrow が出るまで読まない。"""
    new = [u for u, v in acct.items() if v is None]

    def score(v):
        coll, _, hf, t = v
        w = 3.0 if hf < 1 and coll < MIN_COLL_USD else max(0.03, min(hf - 1, 3.0))
        return (now - t) / w
    old = sorted((u for u, v in acct.items() if v and v[1] > 0), key=lambda u: -score(acct[u]))
    return new + old


def _step(state, res):
    t0 = time.time()
    acct = state.setdefault("acct", {u: None for u in seed_users()})
    state.setdefault("episodes", {})
    head = int(rpc("eth_blockNumber", []), 16)
    market = load_market(state, t0)
    liqs = scan(state, head, res)
    race = judge(state, liqs, res)
    reads = bad_reads = 0
    for u in order(acct, t0)[:READS_PER_STEP]:
        if time.time() - t0 > STEP_BUDGET_SEC:
            res["budget_cut"] = 1
            break
        try:
            acct[u] = [*read_account(u), t0]
            reads += 1
        except Exception as e:  # noqa: BLE001
            bad_reads += 1
            fail(res, rpc_kind(e), "account:" + str(e))
            if bad_reads >= 5 and not reads:      # ノードが答えないときは続けない
                break
    under = {u: v for u, v in acct.items() if v and v[1] > 0 and v[2] < 1}
    take = sorted((u for u, v in under.items() if v[0] >= MIN_COLL_USD), key=lambda u: -min(under[u][:2]))
    eps = state["episodes"]
    for u in [u for u in eps if u not in under]:
        eps.pop(u)
    cands = []
    if take:
        prices, pools, cash = read_prices(), read_pools(), read_cash(market)
        gas_usd = GAS_UNITS * int(rpc("eth_gasPrice", []), 16) / 1e18 * prices[WZKCRO] / 1e8
        res["gas_usd"] = round(gas_usd, 5)
        at = state.get("cand_at", 0) % len(take)          # 割れたまま取れない人が前をふさがないよう順に回す
        for u in (take[at:] + take[:at])[:MAX_CANDIDATES]:
            state["cand_at"] = state.get("cand_at", 0) + 1
            res["opportunities"] += 1
            row = {"user": u, "hf": round(under[u][2], 5), "coll_usd": round(under[u][0], 2), "debt_usd": round(under[u][1], 2)}
            cands.append(row)
            try:
                _, _, hf = read_account(u)
                plan = evaluate(market, u, hf, prices, pools, cash) if hf < 1 else None
                if not plan:
                    fail(res, "no_plan")
                    continue
                net = plan["usd"] - gas_usd
                row.update({**show(plan), "net_usd": round(net, 4)})
                if gas_usd <= 0:                           # 12-27：ガス単価か wzkCRO の値段が 0 の回は、費用 0 の黒字を作らない（次の回に見直す）
                    fail(res, "price_unreliable")
                    continue
                if net <= 0:
                    fail(res, "sim_negative")
                    continue
                check_liquidation(u, plan)
            except Exception as e:  # noqa: BLE001
                row["error"] = str(e)[:120]
                fail(res, rpc_kind(e), "candidate:" + str(e))
                continue
            row["liquidation_call"] = True
            fail(res, "model_only")                        # 12-27：確かめたのは清算の 1 手だけ（借りる・売るは計算）。見積もりなので sim_positive_step には数えない
            if u not in eps:                               # 同じ機会は 1 回だけ数える
                eps[u] = {"block": head, "net_usd": round(net, 4)}
                res["positive"] += 1
                res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    else:
        fail(res, "no_opportunity")
    replay(state, market, t0)
    owing = [v for v in acct.values() if v and v[1] > 0]
    live = [v for v in owing if v[2] >= 1]
    unread = sum(v is None for v in acct.values())
    res.update({
        "head": head, "scanned_to": state.get("fwd", 0) - 1, "borrowers": len(acct), "unread": unread, "reads": reads,
        "bad_reads": bad_reads, "with_debt": len(owing), "debt_total_usd": round(sum(v[1] for v in owing), 2),
        "underwater": len(under), "underwater_with_coll": len(take), "nearest_hf": round(min((v[2] for v in live), default=0), 4),
        "debt_hf_below_1_1_usd": round(sum(v[1] for v in live if v[2] < 1.1), 2),
        "oldest_read_sec": round(t0 - min((v[3] for v in owing), default=t0)),
        # 「無い」と言えるのは、全員を読み終え、今回も読めていて、ログも先端まで読めていて（12-27）、過去の実例も再現できたときだけ
        "view": "ok" if not unread and reads and not bad_reads and state.get("fwd", 0) > head - LOG_LAG and state["replay"]["status"] == "ok" else "incomplete",
        "replay": state["replay"], "candidates": cands, "third_party_liqs": len(liqs), "race": race, "race_cum": state["race_cum"],
        "last_liqs": state.get("last_liqs", []), "open_episodes": len(eps), "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "market_config_bad" if "market_config_bad" in str(e) else rpc_kind(e))
        res["errors"] = max(1, res["errors"])
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


def seed_users():
    h = "".join(SEED_HEX.split())
    return ["0x" + h[i:i + 40] for i in range(0, len(h), 40)]


SEED_HEX = """
12d22e66096989897e393c0fa99ec8dc97fa2f4fcaee14d5cd603269f4579d0fcc6dc4e983d50c4700d2c498fb20d91d094b49b134088ef746d09c1f313511ec5a74f10747d6cdb889e4b55ee9f0f42d
38eb9a99ea4d612f7c516368242fb7dabffd1a75ed0598b07faacb711870b58eae40878128928a4b35f448644c86dbda241ecb57f18a15c80f35a0660bd0b724d8803685530fd6cecab24b4eb0814828
2b82c47d8c2f96ba09eb0ba1e556f1e36783e7b79c1116cbe81368ed1811b15a6000603b9c1bad3f5917530b94602b2958f3d7ca4f67b29aaf6fd1850c4b6374f90bdac5bbb01523084be371c32cb318
261268b85afd2ffddcfe8f4311fa1cff1b10de1c9f4f94b5951a683b3211c07eb2f891957f0dc94268050335b5d829f058864f189fc897fd92b877fb0f602f78a148d7d5f42edf93bb0d733ec703bab7
58fb0f9749f363ea8fafd6ef53adfe2742e5e4464712633d145d5c5b5b35b95e1a4fb06bbad4b1ec1809e38dc2863d64bc1ee6db7d45c7837fced2bdc2347ba0880842533f090bd18c5a77c61af5107e
96223e34f5071de807757b7a7fa129d4d5ade20c79a948981a402fdba166420d6deea1be792634a7a0f22f5eb538f7041a3846cd85342089ffd399fda542b8ca57781d4495dce5d71704bb0d4301123f
79c27bc59fdbfa9232368d3d50181023c60e8e060b8fac7f8cae33cabb523ec14260a2a8cbd8c17981ba887b3a6a1ebc2ce377d601ef04cd5778d7a3d7403a4d073ee277951361195818d6ab8b681fa2
024c5e453e199a32d29ac61b9d5d28a9b2f76f8817795c5bcc5843029b42bfe1b271c4b256625f836a04e40000aa06d86a7f7f388572d6516a05fd04a899ab7446b80fa686da48b25ec49bbaa6bb0645
d1db928d0e7700f78acac79fed1b6b8b028eaf8a517fe25decdfb64d2fd205fcba8a945434d9cc7815e1690f4d5dbe4790a3d093af1397d6879f21235a61b66fb81e3db39844a868e993d7a43c62c9ad
3e5b9f0c55ef6adeecfaee40476809e94a276e1281eef79fdc765e88505872a143b54fbe30358762f49d06699fb1a5e485fc88c58c56c2f5eb081684e93df621c14aa2affa10aca0349e55c79a9d31cb
f71d8113eccb104a9dfc30c7f6bd695f5ae2ede1cf066b771e77391e5cf9cc6fe69ceaced15d863dc5df20a043f277088759fb0af21a50b611ac0c1eea393e62116239a98531e37604ef79d229ae9c27
697c5af143a6a36edcdbbc241f22b432cd3a3a725922160c970573663914f8e53644a0615e8fa8d2e1458dbcc67b077afb735734a89c647bc2a7d105290d236004254a3e3c010302251a26f9b71294f0
bb5c16bdb98a648b3fbc17cb9d33ed5f58c629a11b8bdf6114ef2f98c3514a52522a18074b7507dc40855b0364d50203ecdf046575f45f815bec204d1c3c5942cb0d18a3ece158cac75b70d2ac01e917
1a175c09702fd2e1c7c33092c91f77c8be8e7e22bf6eb14f4d885dc2d94049f3d6064617d01b993f668f126b87936df4f9a98f18c44eb73868fffea06730fdf21d24dbfe5733bcb6f635fd5692315f89
9327b59c7c102a558195ec37ecb76c57df9a4ac08df1d950a5d741a4c8b1e16faf9d5957265502020ae9b20a74d03692e612e956e5e99ea7ed830ee71eda14630d709243a11a3b9fce8b19fc76d1f245
6749495467c19441e7d052f14c3e12223795bc7d56e3b8051cd08a67c3e11dcd0b47159be74436b14cabc2cdae160cab4472cac4a3d41d9428979a02adbf525ce598d5d306f347a6f49b3bf08e09cd69
08d21a1c86cccb45a93a0b82205a9355952e4196e46e6d0ef865ae7a8c74a0c733ae0f250b5b6cd43861525aa9b505419d3a7c38e4e620e4c709fb42207ed4f85c0fa213130beaf9a11f20ceb10a8f6f
9d6e06ec5c09b09559d65a3e2906b2b1c2ac0b68b2c79b9c3c80e3fa5b390792f9750cb5e3b7969d43f7112b4324dab55650f9c53c899b8942e656b94cfa3764a94cffa71b7a132975480f593d51ee00
7076adcb6214e4abbfd7ced193612774cb296f069d4805ead426737b677620c834239b0f5e0070ea8710c9371ccce5f493b0b8f1022a538e722bf74362cd39160bdefbbb149166bc667a98a4f9b141da
e1d80a1725ee714295d92d267c9c7c3b5bc3d56e7ed4cc291174448727bb95e3ae0b2d499f49702e4e2a598e2114d595afe78fd3687720d2938b6987690c684ccd1317dfd45f863a1050f068a8ae361f
e867a910b78b08a15b8344e14725e38fe2c2ca063432d7e95444f85fc92d91d9377276e9dd2e770a03849fb9e8f428419cbcaa9f313d39a625679a61dd80b268aec909eb5cdc4d6cffb4fc54f747c4f8
e26a1299e02b8a412720ed6ec627ada5a9995de7f1e4371fe3fcf3e181a6a108f2c4c58bfc23b041d5e485099622cb3b793faacd6aae9454490ad0ced8735ad8dba694f21c0ebc544ef908aeae56d751
87d3627090a40dac583daf99991da53457064e4f0ff664edd699bd85610c2782d9dbbbad704b6fc5c1b54e36d1be4f7dd40ce1704994af355bf15250e8324caa96b78e04721777378868bdd9cf2259b9
c9cc2f2213f518debd7a2faad3da0060c8025d9812260a17d4a2f262b9be1fb39a282940c5ae9b588deccdc7a0e8378c2a0eb65f7961ef67c44ab8fde0efb88e32ec619049d9e7dae37945674a0eeeae
8b020088ce94a5fd091227d8e02a2f57aa107bf350f94d6217f56436bf24151547ab597a79d47933e762d7d3c7c0a5e04f53cc4d513aa687f7280188b7c7cd070876e83f48a7879f8d75c613f2ccd142
3ef33e683c825d3fb536a96a295874a257761d8d8d90da9e6c5c251281b9ffa7cff230326464650f5a926be664d88ed466f53f65f6cbf7bb5b8561c9d285f35921ccde4f66fc19599e9db1554585ba05
9a4501f81a0bf723037f9cb71b0b70756edce3f83d5bc4222549f7e74d1da14745ab34dec8b2c90c6aea5b2f84bdb33379f45cffc55754af5f0ada402b35011b045f428cfc470809e517b5ab8daea0eb
2824e5015c2a55847b661ba0e6aaeb8324dccaeb7678172f49278b2529312f0b0b6f668ae34a3671097629ef215b05cb0b58576fac09921b0d5935d59a1abc22708c1e1b662043ee396c027aea6a7144
3baf1e9937cfd0d66c1ed1409e36db79be82a56e7da8511a49bca0684474e430cf583257aaebc02e6af8b5131acb5cafe34591cd2a6ebf4eb20b636649b087d2f1b0df32e31ffa247ed4709f855d9a26
26c321ee6a28eac319bf764d747c4ad9641f09f97f90769c878a48bd8b055d43de9dcfe053f51f87c4f75bd440ff4f77a14d97f5ca41ee4e2e262754256f44ffb767d3f330f7cc9161eba744a487843d
daeb9c8c4556fd32071c0f0de63505f7973b06a9050b6bb77fa6e694f464e24e0ba4a35966a0e9429e41c550d1ff3913f09b7cfbb9da17d3dd80dd314b11006bc0e8102c1c324ebd977aa8f43bddfc4c
9e28f27bc928cc1898d162516c907a968c1ae21a12a9a90168ae52a248362cee67088f3b0c3951d9f8f60513b852e350f3c67d3e82e98514a3b56e0bf8d12632396ab2a7922393070587d3f0325ef1ee
edd94934b9166d9ce490d27a69c2e7d40799a872b922ef770a59597f25ec5cea71746c029aacb199fb2c380427fb0270d4478f6db450fbd1bb5cad0e77dfaa5062081801e6c60804ea74bd23bcd68602
00c7ecc4187f239e09d4cfea5abe6d3c18f923bce69920c576203554e635ec3db425deafbd5144ea9a54ab5ad0a0cefd429d4441fd6b32911f70fe009ae5ac75d355163f60a1c1973eef0f76a06265f0
9de44d98978bdb32f9cad7ff49b5fc25742efb78a4053201d384d181f9b6b17bc22e65f5924f21c633302f4d403f19416e98c594baa45d45756c19ce1b366290baacdba2869fc96ffb2c77aa16b8cd57
97150e2b168dbeecc30ff5cc195739d9dc65cabf7fc509d54f0647e7511c4d1d8fc5d8f069af691819610fd5779a1661d1f6d63d5095fb115aa4da20666edbcf5789f980f015b5ccddf69052780ab666
f3add7a0dbc447aa1d00591f6a705d8ae3440bd5ccfb8fad678dedfa19ad21fd5fc37fe8885d1f28c12037fb63216c40e2e409b11c53e2c6dfe9f6805292153b4c2264fb14bb48de854a737b4c7ae3e3
aa9fa5d55a44b2cbf9ccbdc7bd8c4716f4e30b9c57c6e092363742a55d1040ec8935f252bf0c2252a1e350ceb70e2041fa2bbd6da0a07de60d22a900511a0c14c3aed7fa83b18849738ef96cc099da67
4b91d03b8cba53520f234eb2ad75bf7955d690a8113b27386c458d9c881c6923ca1e31103026f8abce2674afb65f1fcc0373bac12072f6cdb380cce51a0a4b4bce0f1cc1ad116f3dff3d77847c091002
645f70e3f5b26321f68f88172f42920e0a6bb7e52c2fa8a0b0aa01169d1f7e2dc70829572c263d58920717c644ab57be0e7f23ae42704b8c8ca223f321bf5fb186d790c5727fd462050a8d380f730a49
92055be44c1e53bf7015947ea0bd5dd3f04f0505f8a28952fab99b088ad763b232553856f411f0411aaed7bdc2ad78e7cead28cf52be0982ff7d9ad135a569f2ad032d0d6e72b2f8b9b0ce06316c85ad
2256e25f4a4c121a06aed61981cf311cfa4adec5d27e020276e891dda34f0ab22b1f98c1f2e92d993a1c4a778c15e3781fa7e01a5cbfc3b968dabe020295179a594c36bf2ecbbe774bb7bd81813861ab
989aeab6223bbd047c721255b6baafb3ac587358d6f8cd5333b4ebe32a296bd806ddbb311d00fb4ca06ee19c7436335d3d83b9ff3f857a6b7754643ee5fb2e7bfc0c0360d764f73c435792a8b8b95656
079996c004f6af53be43deca533773bd17f6fbfbfd352ed7bd871cadad5f3e68ae3335d9b519247b8d4323bc1cca9cd02a20fd8ff899a2ac0d92bf17a75d50283c39e94cf5822295f06eb67251e411bb
2dc25eb9bed432987631a3883cd74ae8a0ff199c20820cf8f54f1e7d178efff769ffe50dbe87917247f40d2033bc963ddcd0ea25e1629bd64ca58031f2c4b3493a1ec044a48d18f0d07c69336a2a27fc
ec69ecced248809cd3baefc32edccde3f553a555da9e14d5145426100ac2b7a5d55be63078a6ea6c4306fe639d496413df117543977a7bcfd82cded03e103f543859f52ab56f84cabc0902d55619aeda
c47da7eb49daf2a3b2545160aacf693694dc137a5cf3d880c5ab273debcfbc4f8a5da8ff0e4d9b024115a1ed076811d108c431d3f16e7472d301ab19fe2b92cd26151d29cadc3fee3f098532df65e7f5
559e31033ddce58cae2e14fe38c43a51eca3568d5c1937f6da7fb7814b5ec8694477af5426c0b1b9751a30fa0bac1809824005e38d885824934a5dc31cce30a37bfe82c17d3543384f2f929911a5cfd8
b09479fc6e899f70f7c7fb0f722704877f76355db84803931c8b0a85282a951a0f0609af2f95dff4c01a4f74c116a1684b369c15676aedaae678286d84ff6dad4e8eec818bee387d0b3e66f180d6eb08
8a36874f86c9fd97ff8f8aae38bcbe644e9aad31db02a53ce08979a7df21cc64d3bb0940bc3a47aceb02a7178b1eb0a8d6bd418510ad333fc8f5ca7ab574403b1c2a594bae786a7b31c78a9222a48095
0a6d30af4bf11eb23dfdb62695db955d6933bdd854745717af639dd58a636cef8e2fb75354600910bf3c1b8b1581ada7515f975dc357a221055e988da2b1bccbb9189bde3bd71b4663592fab2ac40bad
8c80c11924052b33d649213f5ca872797dcfeb3ee979bcbaeb4cf513457cbafe9419ade3d33b342653756b079f61e7b2ca340791c903ab99ea3a2f3b4f88ab158f09b2bf1107584edcdb953e1ed7708d
a01c6209dbda55b3909cccd5e17ad2a051ba8ed0cdcbad00a053e68193d0b3e52f24c81a9356d87ce63c9580f032047883eac063e3f0b700033b823a62c2bfe222f74914bea843146cfee87af94986ac
04209f138c7ee3a45f70482d8dbb2a41f13bb713d0eadf30eeafa5002905c9eb284d34bb7b523c59bfbd8ac746b0c7cbfaec99c2144b9e3f6ec49958f9c4520caae52c5774bfedc45b55a784a4662492
e38fd8da8ba6ae40c0844029929304cf879ac32cbaaa54f1db3e3c8c6abfbe530f0209619aef91cd4b42391baa84d0d412c2c89ba78d05304a7d679bd88c98c2230fa8eacb7851c27ed11eb5be0cfcab
21093947278aec469f300a7e451599931688578377721391e61011ce838704137be1a4429049ed384beee88c0d2a511fa9b60226dfc53d8e86fc99f155e3e3600a8d88c434e695d31854dec8d46cdba9
d92db3c3863de1912902a256d7534c776bd65165da9cebf0b8350a9dcc4c80e7e4bbe587fc5ee54f51463af3a0cade962a043c954f70b1e81bffd5ad6eb45dfcc44f0e66574f9c9e245a5497f89b146e
7fdd3a0d8bbe28debef9b794b70d84d251cca3e0983c6f87395b7f5470c85c2273bc4959c8bd37e3dd7ee7e92ff7675965d08385ec7279448f17e80bd7f9f17652c463e3dea2ad6a08f3e11979cfdba4
4753a05c87cf9e51c7f9f9917c9181bb7ebd0e5b6c4a8cdfc2fd9e259bc13741b6d253c204e3e21549cc048d0cd136d28d6ca929a6a55e45fb4ecf84c83e9ebbb9dfb4acc515ceb3e2f694a2f28f5075
2b1e04fb345e6069e3a670e0e8bb581676881321653f59b23855994b0debd17f9aa9ec4570d1330a8dc76109787193a9325b669303bc4c9b12a7365a900b1e59da8e4143b0d05d055a913b2239c82085
ccd724b9af92a3a389150334556330efd3f59487b3b45cbc7b4650035a15c4e858bf7c21667a47417b55f2fcb23b34f2f112f1d359cbcc792e806d845c77372dce657796c3244817a6f681ebf78fcfd2
664fe2accb8096bd612639eb1e05a81121a9ea9a9b6d9b55346e059fc821eeb0d5f7da11a127896010c4d4b3c3b52a69d1d2f87bf7fcd6c66f51cd91b0e6dc2acfbf0ed28d93a02dbcea5f1d0b0b4d39
a3c80d87347fcdf637c0658f46fdc557525653809201c32ca9c224dcb8991e8afd6e7e08272130bd632e4517564ef92ea0a1b129c71804e1751ec56e530227d9f4f506021fff8a25c08f26bd6b77d8c8
14b24a96e55adb12d19551be5837f8262d79dd3ed7f57076269ed9cf110b9d32daf075a04af363fe25320dbb0376f2b24a1b58e467c124d7b1c84f96d41c0ec18df28f6be6942addab960eb25b4232a3
7d82547f740673f3836f9dc18919b8cb7cc9fbc92017e5195ff122d29ab94dd422c50e4b52b7abd706db50b1fc259f0f3caec990673fe33c266d8617454cfaa623a629cc0b4017aeb85d54c42e91479d
c1fdf5d1a80403ea132e306a1336cbe65c034eab417951a2bc16ce79b19e21dfc56170286939608c6a4d7ee3a32d328a3309ad0d9527767da94ce0e59a10586aa206a401ba50a168a847686d1e500dc6
195f357e4c3e015c3ad5ae9f47da2c144f074e2c9ec7461f2488fcc51b048daccafec4a4cdcb953e4f05d3e7a53cd4ef45649ae826e08f42686da5e067ef554f3ae200fc39553101f59ae663a55bab67
5d05055e3d783c1ca7452dd525b8a442214b43d5e7a85df9c54d543cae0e95e54a72c59e0b3bb2ceb3467880204d2a2d5dbff08ee67584cde9035253accb57ae3b7c4c72c6c24dc79da08036a8b27241
216b142b6335f7fd5713a417ac35a4b8e5d699630917c9ed6909fa57df412647a99778b1fe64b8bd68c9d6ec2d686b7a6867e774cd0a3aafe257604d461d39a123c44934e8e48efebe80f911dafac4ef
d93f65a4171e83b9d15f5f28ee3ffd5bf5144ebc35482239c851e352fa6abcb751f38563dc06bf382d4f277252c110604b5a85e3c9dd96443364527b1695c8177628025da48ca76f0fd6cb38e4a014c9
0cc9c228b4f5b901ce0b6fa9b004c28dfc4b096031ba5e24f0a61390d46f21423da45c424bc1db2aaaa2d1923e060176be1853358336630e22d04fa60b7552c38318e01667c6aba9d38e6e6939d4630b
75f05df49358efac50d68955d8d888f73fe8d13a8034d3ab097f83fbc147b7b71c52b6bb1e9eb1df4ca8ad3a20848ac6f5dbb14cc02fce8c037d11dabb32736429374a891fc7524a0d9e769504e8caa6
290d7ad99658d115d21f4e6d77d93e14907b987a4e8d9340d3210ccb805ea973ce3756a9af617378930715929a28f977be9f150bd4181da727a43811b9de8c12caf8547d79b4c8e7cc6a77eff994af4c
ea2fc2ed571daf216cd30fdd71f310109d6bb318e393c2f28a5e7f9e5159caea972213d760ca0fcad86ceccd184c6a66439e6493c9d122211b1a41e72da4795782e0808622d117dd986a749653101624
bbec3e725e49ed4c89e491abc6a78e072e6bfe765a49dc69977fe3fad7a3546c970bbe5231ca63dd52efa4d71338c17665e481f20ae435b9024b2eb45834eb3b7df7c72c0dca1b584698fb667ee6302a
9a49c1cb737e82fc3631f2ca6559896898190bba5ba9811dff37ca8639272d509dcadfe5bec4bff7503a11224611c29e928cf1f89e190fcc8f3d550f664c72b5dd5bd34a349d951e61dadf51a8ccd874
4fe45a3a1b6fb1c0cecbeb4d896adf617ae9d775e5285982e8ec7220d71453c304952cb5d33b0a5019748589bcd7666e21e3459a8e6b9f43ee28df39725142335ba7398e482cf513b602b279c7b81d8a
f16b2da59b8731c0c2176653cad5086f5f1c0220d2f80f2bbda0a2f20ed4b94fc1d10b6d347af6904fc8c0f34f29ec467b9fb5618262efc4e5139dcf725b945611a417a7ad497a902603a5d674f8e50a
6c313f5dc8e29d7fef8f9c81344a6e5d6c3478a3ecc13f32f7dbcd802f65a7eb169e7888b6bd1dab56ffd1bf1aedbb4814fbc69704544736798b605a7ce4250120ff3678cd71df3d106360ac5faf9ac9
497a6f7876974c7163127bfc171b9f578ce5f6899ab1433913c1014e2166b3c7f039d9528b1fc5402719e4c5f93224f02d7b0ca9f86894a98f49e21b800ed249c34ffc7a104fdc01b13f9913e3344cc9
c1359ea7ec3b347177a6a95abd52967ef9f3c952c317b591dfd423c689b509048fe01a90a1920c997bf43582130cc3da12e1b1b73a4be45229920fec15307810c9db57a68c43075aaf3aea81c0190341
b168eb2d0cba59d1f59fb6f74520190ec21c192f0187f79de1081f808279303addc956f8c69337fd1a2f970397683b6ddc1fe97af8f115264f107695f0230d66d017a5ce8c4b64195706f8628f198a60
9cbab11d88ba90056767efba920da01c45df6824beccb3b9600a3b603f6033359b73654dd2913587342c6f6cf5aad4fe88c7b6fc869e324d8c45d5555d8dc7868838e42236229a2b3b47cd0eb1a3b9a6
cda8947badcdacc4feea2d7722b121eb9c176543b0d9c37a2f46d45d6154daf64ee1523556a96abc638a22b3f681370a492f621bbf5e0f54aca7a10d2cadfe87191ad7179a7189761bb9f83d857fc575
62af9c2422ebec43f3634e9e9af8cc83af32e6e9daf399baaf8abfa2f307c73bf498437c4da1109e351ddefded96189d79522da379fccf914c83bb750f40915174ab51a59cf82502bda9d12eca817202
d2e2de0c6b08b3793f481b36b7365926311ced818c57d1fab10d4b78f49ef5c6abaeb76a63710f61fb50579249faca178bb45f453c189f3061c5930a05df8771aa916f4c006ed9b4ac741104694d383f
97219ef57a528c1f28a07a8c028b13c25464aea9ffc597c44e9ecd53b0bcb783c4cff3738aa1c1842af2ad44c5ecde97a6729381a0d54acc86f73690b0fecff8ab2b45778cc022f7f0f98d0a2b0133a0
37eaeff2a52a38f89bf58552d06a6beb43904af9108cc7ed31a17c2c52d6e4aafe0a2db60722829a874779555a7da5be44eace27430fe519f2dac0018b7df0702a220e5ee77635c930baca88e3400456
ac1c321d34663d77e52ddf572d7a068c14b4ee87d67e0a40ef741760eb3b34dc39ff2a9e8b062932a2277d7b24533f9763fca1efaa0f871d304f95f026002f6932bc85f01e12e2bd6616d400270493f6
4b839e33728d03c55f7b8b345cdd28a5fe1782ea0f3a4b9d87d80c9888106220edf5c41717495e58c966fd31d6278c8b1f5e0f1d5f0e4e96efedd6b367afd790133ea65c16a1ac0734345c5151a2a042
c02a84ce429be61eda2a25b79780d3f88c40de8f03ae9258029137ad9585b6b5ba75a6372e5f57ab4c5ce1c8d474eab5c30c6f146503e3138eadb1493b779e4583eaa740fbbc661eecdaaafe92e80c95
962ef13d9b5e7cc96e29df5336393828ed3366f61da29ca4e330f0faa816edb6b55b46f9ee453f7f7da17ffe02a41ac20db39aa394be219963b812e5955f20dd8c9c2c2f94efcdfce1abfb87e6b522b7
7aab8c7e66aeb477a0c9f9d21ab9918cdf77b10b97c1058434143d01c30df9dcae74360ded3f11cef2714187b41410df627ba43e9ddc994e45608563e9f6be54833a1681727bf0fbfedaca7b57f8434f
f0f74277c46ebec6b6c9678c9b3b8637b893918dab2cea52ef28d9259fa1026d44fffff016dfbc61c6bbcc81c329f1a879ff76d25e31cb026bcf42d1c047ac8bf1aa561b2385d39e129aad4c27ea9237
7ff7c8a4b74a5da6e8d1a8d1991d9a8cbd6c4335abaee1f1b3bfd8493e7906e7b6daa78297db69cfb94b4220265419cd8279706b23df25036862d1f87d7e33013d94c20743b309813c528d2352495e34
b89addd0b917871bd4f811c2c3edb460e76e43c94b83c3caf46c82a2c755242732a28fd296a9db4ba0cc04b4356b7b8db816030e8bf1977bbd75ecfd3d460ea466b623e1bb0959733135d38a812286d2
8b36ea942aa14d6696ff5e5393c54d9ae6fbb34234c7d0638dab854c7246623575b7839031b4fef6f7d36a57cbe154fd3d9134cac44ab49019180e12f68cca2acb3c59371c28db60c6cec55119d03c34
8481f52600269f7b32a0855a98ff22880a4262282c32c167ac5205618d831e83517571955f31ead86858a1e8a94d94349ff7d3bdbc15512972b5aaaf27bd053afa71c286c024be7b468921c8672724d8
4f87b32ccf8053b3b3d047a96cc2d20096b427782c284b3b775dedbbcad12a6f0bc54cb928adc2b1daf741eaf9d0b156414662647b54b463ef5e0122231e6b09a4249c9dde585d1d664bb95adc3fc6ae
0a550c894d77693e447dcea8937c9de8e17ba1ce55dd7d8db617e34c37b43db2e1ef154e2558c6df04f004eb2431e8f79fe0c671c807ecb2f5cc71fff468bf71011e692d68622551ffdfd5063840a841
4a13c884d3f4cbc0a2fd62a9b48d8293eb86c2b741477a57a8916237a8ff512ba3d9bf487d9cbb79312f1f29870185a81b3b9d127537475f49a273c6dfc0ddf4a51fcf802c78b861d77b0e5e36552ca0
6fc03c7d90858866dbe7cf3dcfaf0948743e39b13223508f64d6c99d12bbf82330c1e97c38515200b5621158e13134210f0ba2de8c88dc4785da6684af7018949329da2b09a273e1268d9f38615f92a5
6cdf68c9f08e79ec5f8834b183308a7781ce8ef1f46af64b621fd1829ec37f31ba93d3c91c8b7c0bda2bef85c37390534004ed7020eb6ed70567b5c05eede1c45e4401d7d95e55446dad71b511328534
71a61084d15f5471ad396f8648f908eae404a5fe57f676a1f98b544b41476f1b0c1caeef34f2f67ebc8fa485caaf8e4bebe2a2540efe29731835db67783578b0c86fc28b63e455b06153bbbf70e6075d
79bdda65c706cbda69c0ad4c8da1d3e91724f48d83bbe9cfcc205bb8e53cba0b51d6db9386ce58b5a88595dc697b73f23b8c4fdd045ecf377059f1975572905d0c9ae6387c0ebea4f8f3caff501036b1
5e75d8a59bba836bee68b91073b7106a296b3be5268703ed376f7ef210bba3a8c4bc7b75ad63c630d779a7edecdd3841c48933baefe6a29ca52dfa3cc56ca215b42417679ebfe99978215200aa5de8a2
dda2322e04901311eaa7d140ccf9ac251b0bf018c435f8d93dd2070806dc65626dc0e34f3fbc9b007216f5384dbc9e61f37349f3c08fb1bd55e29ea9c406bb4edd8392ae8ee436c085e74501e32ad90a
54b1cf34a20276af6dbdf5159c35860bad75652e34698dd9b5699900d877548704a43fc64f456e40c806ced96a88fd3cc54fa4616fc8e160ba76490a9800d62447457fa8d719f735201daa7900da756e
a925650e051423e3811400a9479d3e8d56f9a4facbd3ce16b0e2b32bdca9650bfcadbafe941c5bab161324631c0fa0af5de534e43beb1de3ba90128af81d024c76eb849e4da0543a7780c260e1135ca7
4a4a9423bdbf211a0ddfd41a8cde7d084a2ff1ee5eb7cc33f11709b4b1ef4dae2f749ce739b1829ab8cb47d82a5e3e84b1c5b7f2cc2a0c7d1afd3028c9ad03ea14899f380806114f18496fa664cd0cfa
09d413c8a85aa1e1cfdeec3ccd6fac19bacdb6bb88794bbf1acf575e72a20c9fcbb2929c1238ef91535613904b3d01edb2b303f36f28ddb9b0aa682283484257af94d2740edcb2f9b034d5b5fa61d2ba
a80fb7d49a7bda617fbb9a91c3ff804519c2bd3f0931cc364b7c858e2c392c98631c1aa3989a90c6e2b97a355f7bbafb265652557fb162d5c2aef099c828206a3c602464ba4dbfafd01118b284493f60
eac8daf0a7c2f06f25611fe5fca732c1670a4883f73b770377bd4d5cbe36dffe4bb52645d264904bf6d457a20fa643240fb65d65fb8c2275d056de92ba227c408a416be55fafb101f7903059096d26ca
18f5c239752d179943290a02b9016141ad3d9748ef14a54d8241edfedeabafd12e4edae2b6c253943e0943a372f6849cd54cd5bf0c1fe899fd0abe4321e255f9544c8e20c16e26c178d387484022dd56
ada6526f0cd1b11608cd99922dc123d60a90f59daf308d1df7463866b53a6904faee21c3b4b77d0e1ef645fda985e1fcfe560d734893cfd7fd1825b9501341f595ae91041a39400cbfde29fb6b744f52
e25ee56be500a744d9dfc666924f059ec5eac2dd93c329189b3f6fef306b98ee88dd0aa5ec1ec15e60fdab1b6be0f825c9600d9333c9361a883d1c55f5aa2ecb8457a5d560e957a4a2b1f378b4feb8f9
e304dc486b85559cd0d462e06ea33c00264eb413997430fb19203f240920bab5bc55c9c3ea2c4e119a9a095989ee7466536adaa9bf4eb8f3a223bf8ae1a27375e1b47dac5c213f9f85dc4b1fba80d88d
25f290c3c43a34c56fedbe16a29fafe3b21a1d0b6b0278d929ba8df01f3ffdb1a598319d477ec8cae43fedb4818c3a3e0e64174734aded16fed9db82e35e430526c39f5c18bf3471f3e1a97f2b65c5b0
0af6d146686d5e0ba98945a35957edce6e885b7d72f85906f75014f7851bc087935aac8aa39bf4b19fb0908c17890ef79b13d1a099c023712475c1feddb3afe3b400b8305ddcc20bb0477adb5bbee6a1
bc6230c05952b65c21603514eac5d7cb7e56ca96bb526a9b29fb83904fc3c1fff5d46a2fcdf1272d972b0f9cde1266e860e546ac92e783741769400fcc6d34bcfbb802b6f516f223c52b823248b2adf4
1791e7a4378d44a5f0aa43095f828c7ef3f88196d871e9ec7e3df063213ef7d2391020c4c2349796ee796c75c3274f3d4cba7f8adcd6b6a4b13a01d6c345535630227f0cc52ca20c9740956f2677e8df
840e96e3087c3ecfb67f013edca8ba3e3683a65df68d4b506ed84e4c9f30652da9c511a32bd1a192dc1c5a3d2173d6bcc0d6a62b7e94c00f88ddbae83295ad80d670f580eadd0483ecd68582d022a733
d21e8e4a6b10f008b75a50ad908b75c71e5f0be2636b264abb7865b5fbf4dbd2e44390c43f400ba0a6e52481903e0e5aee60b2683b6ee77b6b7e7f74e33ccf2e727c1dd2c8fda36e357c3617c1e7448f
9402b2b8a03752436c508a44f9d68eef83680ef05020fd175732d6b85427409393db1134213a82ef94b9147e6805f09c08661a16dd2f67f5e3d8982eed4496fe757c0ec148bb9458611fd875ea8b34a2
f9116827f3ea1725f80bc0b0a625a92f1d4fb5791662bf28be0ba7159f30364e9b102beda5783b6e825f5a7ed42347d56c279aac23b8b664d4a1bff7a63df25428e9e92ff63c32ba8445f0e468d875f3
47b8560935d166d89625bb41b08431e2c670f2c6b36495ed2640005db6f760b64138f7c53414e1d3768e92cf04263dbab3418af9a7166b18b76f305af600e1073b8c7e9609ea7769d7794300580fb9f9
9b833ab244a58dc02d7788c788282dd8cec9708b4b039558bec8cd4394dea0906826fbfc028f16c1db12d3a44d049817f62dc600ff84d18afca01446898c58e0a6e88e29e0913feb39b584ce74447d91
dbfbdd9e40c03a2e488dac1daab4921ec194da7ae4bdaf6c1bfc4097ea1c3623acc6eda80e14190c55ffb9dfd5a9c99b5458489b233830852a1cf34e376e1bb3647d2c16943a44a6ddbd7bf8fcfc6d6b
ac625ce7c99733630fde71a030eff407a4e148f1d950de445501a97f7f15f50135e495c61837775ebb86d5181780ebf2dfb9fec6a57b67515552352700a0847926a77692495774f1c71ba8abef99dd52
21adfe54eadb87c820bf04126ab64483bb796600441cebe24d71b8a548e5dae93e9677a8be16207d7d8467f5a1b1cffd7cb234b424a26ce025eba7612ab1c3a2e3448b227b1bd2e4b937ecf6f8feae0a
f572d207af78a35b0c773684c9c98e5c9b9b0ca9196cebdd8b70aae44bfc976af4b853b97a5204a7f0c6ec640c1fe4456ffb14ffe4afc6553581eb02ce7aec4af78592faaf2723ceb90c28cd1b126d63
20e18e1e9894a79437f3ca683b28b8fa2f2cdbd61d84253b475cc352af9279ecd07b2adb0515bae987664c30cfba8fe860439bbf94e3521686dec0de80a4f176ba34ca9c9f7a124e3005fa8d3141e010
f76bb59da518be636ca3396286010493d7dc25411bd43d4cab82c7f1ed5e488dae87c45f5685a60f5b790d1b68da65c54db53fb92d8d6d47421e7d2744d055cd811530831583641849b8456a4bdcdc02
e656120980084ed0b68f614d1ab87d2d6780e37d02dbe46169fdf6555f2a125eee3dce49703b13f5e18c916de8798d5b4371cfb18541fc81f43efbb09918de712fcabe9c9f0761f03049571159970b56
600dca822983179214fb4b76356111123b7a8cad62e6773a857b86912f4dcc5f0bd3212ccdee5bb2cb515399c429ad8732f4a5af4832b95d5972207faf06b26846216c9f99847b3ce5443d380022971b
eeecdf9946583e1624244df5fc399121dfb4604e2ce8305bf288a16b95b63e877bf897524de559827b41f84a572754c22f1232e55b2cd8e8ca49e3da6308641623fefc1371457c7702a7dd67b04c86f5
38a564a38be5dfb6ef2ab765da1e4397d03c2d62bd807532a452c08a6730587b73c5d23274877ba6b221007ba9651022918c10d4ccedec81a8bc0cf598c7a0c5ec68939d43f30488e673f59b668967ea
053d595644f947dc43e706130defa80ab0e8d4fc784e977a364cb986324849e2278957acb234e1cb5e6d2d8460cef37d109f1ed520d03dabcfbb32b2a09da1d479ed04d69b61ccb6377aa9c5c901d0e7
e0d09fad80c1d4ca41662cdb81e153f1a8287ae816cf87bc2aa170d249bca97b40a95e65fda191d76d1c1a177bc011f0b36c52b7524eaf40239922a70396e181c1413c6f44dfde41ace9e19a2012fc5c
8b81420441ac3933c58d1190c8499c2f89eb1263191dc09def85abf9ab4f9f76d802708229bb2cccc2315631e9dcae4bf6720bd3caa128cf454d4a2b9d46270b0382f5a93b596e37d3584b5e3e4c7c2d
5d6524780943efda41c131f33c8a7a6b3cc9d4fd3ec533c187ff65558eb910c34c0c689b0447943c8a924d104c7edee947924ae51aa82f94edfc573f8fd9ef6212a1b8ab2e4646bb214660c8bedf1cea
5f2af6dbae67639365ceb0dddb8c62dbc8f7998f75737df375f5bde89ce0583cfd33ba952aad056014b561eb87e77be6bf3f03d0f41fe87a95ea26dfa352deaf956d367046aa54a5f09d5c7f7b607585
2cd8b46afd5cf8392d0d4ae54fbbc64dbd66a98058e71210b4ef17c0ffd78cd6c8770b00e9dee097f5fe26d838fc6d3047033252c32d701ff8cc060505c3b89fa2bfa442d6e0a9ab0bc6122095d985df
3cae7bdab74034ae14701aca2adf1b1c49ed06015a7c7b04b19e98ed83732b5dfd31762e94e877aacd7356bd6fc018717c70e11f16e53328beac664f04207d490ff04aec9580b3820413df77775f50ee
4afb3f974c2aee77b9faf3fa47e4c99bb1f8a3354f8c15fc0807ffe51e831b9945c913518dae7a4fbc1713541d31a090da2c75f6e5b92e111c5a8ac77772137ce3c54f9499a2943b1cf9a61caff5c340
cf304722dd1fb77fb685b9728dfe7230877afa0714a470339b14f43ad3df9d81c0abc506f5442917293db4c5805babaa8329e18b7474d2cbdbe1f23e20af7316e7baa5e8fb42fc2f52641a5236c27515
1cfd4773b24afeb97687c6ce7da2e06d96d635d1e92039a937505a5bb53c4af0fde122476aa7629eefbc280afdaf6bad8a9f43d0fa9744aa3dc24f0b23d0199bc3238a6fc666ae191d53b7e831898200
3f28416ac868d4f332c88fa6b2c536f60e7ab600bf34b96d5005bcc9608c7461eaeffe13dd9223107192b7ecd15555666b1b394d8d5bc03bc9c351dec9ebba334607e870ac67a19f7a2e65d4d0e6e041
73b7e354685c0ef327fa51287a2589d6d64daae82785b928f3e0d7283c9aacafed58874a47d82ff147cb6aefee6efcb29e7399ad19bfce53893d9dd70403756dd23c307153755514334effc66771e07e
2385233abb910357e2b97a16d40e0443e53d076959c530055daaf3bc8216570897d0957481319ae41f87868b208842ec7441838180bdd32f4d581cbcff871820adf1a0eedac0b3691d7f9bbe5cf8e96c
0d609736cbe775380b54f5999cd8d065b41c7a838e1c39e1b6d18070a0888d22c6d34cb18354735cb822c3ba989ae43b0733da49114f783c2e08dc9c030462053869121e2c4e65ba9dd31490e94cb8df
1c620f06e17b48bc141173633a5cc48fe1d5682e70e5373d1cbddd9a905be45d8b616b8fddd0e0726d24e11c831a2e8b50796235359e2ec93e47d9a8d9b52b76729757d6e23b4543bcd36c8e75894ec7
fe3a8b14ce02928f1755164aee9bcdead1af49d63d6293d4f4b3db7120b89e883fcfa4717c46bf6333ebdf245f662e60bcb92b941e2159b539136322a3ac6c2d11ad3335c8d41af0a050f02ba6fc54a8
97b02d66899840667d0d9ef6ac2bf86c793250791b5ce7ae9367533af35d3685522115e4c480e22ab768d225b4a7571c775b71c195d455312c280dcad0f3b584c093b535b37d9083b2e685bb38df17ee
918df64fa8bca6a69e72a45c4127f34e004373922e431bac7282040c15cce0983499efc271ccc37c2b87ef6567a9dc667f1938b8df071ffdeb3d69851b8e3b94bc70d5df855d9f7a361c4eb1e97756ed
177adde406cea3457c1823c3b30ceda4657f17e5e62da344872b1a5644ee521001da6677a7ad736d8a85350c5f5ace5f6f070ae266ab9f68791c5def68d5d8bb1124e680f3548d75e3cace85c68ebcf9
ee616fb11683254c77c29ee5d59876f3d119b8d390967e75bd97b5de9a44cc3514bbd22dc8ff03fb
"""
