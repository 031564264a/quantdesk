"""fb_liq_aavefork_vena_fluent：Fluent の Vena Finance（Aave v3 型）の清算を、共有の実行契約で試算する paper の単位

作り手：tbc-2（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。
earner.md 0e（まねた型を同じ仕組みのある全部のチェーンに当てる）の 1 行：notes/coverage/type_by_chain.md「Vena Finance｜Fluent｜630,056 ドル｜無し」。
まねた相手：元の型の勝者（Linea の Aave v3）：0x7eaa6066b53bfc82ac878d414379759d42853888・0x4a289f0d20c9ffa3313643045de5bf9badeaf885（bots/fb_liq_aave3_linea の先頭）。
Celo の勝者：0x6c341e1e5eb87ba8616ed2ef6f5f8c88bd75c3e6（取引 0x398d2a468ebd10d89bf7befd634b3e79cb5b55634c9daead616ede7be1356445、+292.70 ドル。bots/fb_liq_aave3_celo）。
この市場の清算は 12-04〜12-06 に 0 件（RPC の依頼 tbc2-20261224-liqs-fluent の答え）＝この市場の勝者はまだいない。**純益は未確認。**
市場：Pool 0xd6e69976c8aea2a4075bc637fe8881672ff14013（3 資産）。借入 629,618 ドル（ほぼ USDnr）、担保は sUSDnr 543 万ドル・USDnr。おまけ 15%。

期待値：ふだんは 0（12-04〜12-06 の値下がりでも清算 0 件）。割れたら 1 回 約 380 ドルが上限の目安（下の作り物の試算。売り場 約 5,000 ドルの深さで決まる）。売り場が戻れば、同じ人からまた取れる。
うまくいっている印：reserves 3、debt_usd が 約 63 万ドルに近づく、nearest に大口が出る。
だめな印：market_config_bad・rpc_range・rpc_denied が毎回。割れた人が居るのに sim_revert_route か sim_revert_protocol だけが続く。清算（takes）が出たのに opportunities が 0。
待っている出来事：(1) sUSDnr の値段が 約 3.4% 下がる：0x4dc02147…（借金 22.9 万ドル・健全度 1.0351）と 0x29f82d09…（4.9 万ドル・1.0386）が割れる。(2) 借入の利息が上がり続ける：いまは年 6.44% で、sUSDnr の伸び（7 日で 0.14% ＝ 年 約 7.4%）とつり合い、健全度は 7 日で 1.0352 → 1.0351。30 日前の年 16% に戻れば 数か月で割れる（計算）。最後に起きた清算：読めた範囲（12-04〜12-06 の全 10 区間と 12-24 までの 95,000 ブロック）では 0 件。
一度きり：いいえ。
売り場：FluxFlow v3 の sUSDnr/USDnr 0.05%（0x2f91934cf0dc79603e0ebe3a298921856e53e89c、両側 約 5,000 ドル）と WETH/USDnr 0.3%（0x61ffc3daf0534ad6e06411478c880e5249e0ca06、約 1.2 万・7,500 ドル）。1 回に取れるのは数千ドルまで。
**本番の形は付けていない**：ai_live.py の CASH と NATIVE_CG に fluent が無い。足すもの：CASH の WETH 0x927c469e58daab257ea60b2d8c37bedd2a203a54（price）、NATIVE_CG の fluent（ガスは ETH）。
**作り物での確かめ**（12-25、公開ノード。オラクルの読みだけを eth_call の中で変えた。プール・借り手・売り場は本物）：sUSDnr を 5% 下げると 2 人が割れ、0x4dc02147… で +383.45 USDnr 相当（ガス 123 万 ＝ 0.003 ドル、取り合いなし・未実現）。

仕組み（自分の契約は置かない。共有の実行契約 live の shared/Executor.sol に手順を渡す）：
  1. Borrow・Repay・LiquidationCall のログで借り手を集める（新しい側へ進む＋古い側へさかのぼる）。
  2. getUserAccountData で健全度を読む（割れそうな人は毎回、全員は少しずつ順に）。
  3. 割れた人について、借り方（v3 のプールから先に受け取る・v2 の flash swap・flashLoanSimple・Morpho）× 売り方の候補を作り、
     本番と同じ calldata（run(手順, 利益の通貨, 最低利益, 残りを送る通貨)）を eth_call する。契約が無い間は state override で置く。
     最低利益をとても大きくして動かし、取り消しの中身 NoProfit(増えた額, 最低額) から儲けを読む。
  4. ガスの後プラスなら sim_positive_step（同じ機会は 1 回だけ）。共有の実行契約が置かれていれば依頼（intents）を出す（割れたままの間、間隔をあけて出し直す）。
  5. 他人の清算と見比べて won_race / lost_race / unknown を数える。
利益は必ず CASH の通貨で残す（minProfit 未満なら契約が全部取り消す＝失うのはガス代だけ）。元手なし。
est_net_usd は「先を越されなければ」の額で、勝率は入っていない。割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_aavefork_vena_fluent"
CHAIN = "fluent"                                              # 中継のチェーンの名前
RELAY = "http://127.0.0.1:8545/paper/fluent"

# ---------- 市場の設定（2026-12-24 に tools/rpc_quick.py で読んで確かめた） ----------
ZERO = "0x" + "0" * 40
POOLS = (
    ("main", "0xd6e69976c8aea2a4075bc637fe8881672ff14013"),               # DataProvider 0xb6eEF266… から
)
WNATIVE = "0x927c469e58daab257ea60b2d8c37bedd2a203a54"        # ラップした native（ガス代の計算に使う）
CASH = {
    "0x927c469e58daab257ea60b2d8c37bedd2a203a54": 18,  # WETH
}
MIDS = ('0xd48e565561416de59da1050ed70b8d75e8ef28f9', '0x927c469e58daab257ea60b2d8c37bedd2a203a54',)  # 2 段の道の中継に使う通貨
V3_FACTORIES = (
    ("0x69be606be7fd2d27c8f9821329c748c77d24ff4f", "uint24", (100, 500, 3000, 10000)),  # FluxFlow v3（DefiLlama の fluxflow-v3）
)
V2_FACTORIES = ()
V2_FEE_BPS = 30
MORPHO = ""                                                   # Morpho は使わない
AAVE_LENDERS = ()
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
SKIP_ASSETS = ()
SEED_USERS = {
    "main": (
        "0x4dc0214795c2880b593de3d95dd5644f5cea0adb "
        "0xbdfa4f4492dd7b7cf211209c4791af8d52bf5c50 "
        "0x645e0dbdb5fc2594b8913d7d7c627afe250ab550 "
        "0x29f82d09c2afd12f3c10ee49cd713331f4a7228e "
        "0x66c0d9152209b51977047b9dc3b0b5bf2339b67c "
        "0x2a5dd302393b78f3f48df2058bfee57e7607e825 "
        "0x93535deac73917cd1867004c20929d41f5cf5561 "
        "0x8bf7865de9c806a1a63f66d3a421024e3cc5878a "
        "0x1bab12dd29e89455752613055ec6036ed6c17ccf "
        "0x20574c8e055b21f0fd18b7d9bd49ebb0c9734722 "
        "0x35a690a69fd77f4fcb1cae776aec7823b3c23ae2 "
        "0x3e9da4dfc0dbb3909a149f6617b601c672727e95 "
        "0xcbdc53d424d5a2e5fef1776997352f10212c9883 "
        "0x1af30f9dbc1431eeb8f926781b0912444c30988b "
    ),
}  # 借入トークンの持ち主の一覧（fluentscan.xyz、12-25）。この時点の借り手の全員
BACK_FLOOR = 0                                                # さかのぼる下限のブロック
LOG_CHUNK = 5000                                              # 1 回の eth_getLogs の幅（断られたら半分にする）
FWD_CHUNKS, BACK_CHUNKS = 3, 4
L1_FEE_USD = 0.001                                            # L2 の L1 手数料の見込み（この市場の受領書では未確認）
MIN_DEBT_USD = 1.0                                            # これより小さい借金・担保は見ない
SIM_GAS = 8000000
GAS_FALLBACK = 1100000                                        # eth_estimateGas が使えないときのガス（清算＋1〜2 回の交換の見込み）
DRY_ADDR = "0x00000000000000000000000000000000000fb2ae"          # 共有の実行契約がまだ無い間の仮の番地
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"         # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL, POOLS_TTL, LACK_SEC = 6 * 3600, 6 * 3600, 300      # LACK_SEC：市場の一部が読めなかったときに聞き直すまで
MIN_CHUNK, LOG_LAG, FWD_START, SCAN_BUDGET_SEC = 90, 2, 20000, 8
MC_CHUNK = 100
MAX_USERS, SWEEP_N = 12000, 400          # 全員は 1 回に 400 人ずつ順に読む
HOT_HF, HOT_N = 1.10, 300                # 割れそうな人は毎回読む
MAX_CANDIDATES, MAX_PLANS, SIM_BUDGET_SEC = 4, 10, 8
PROBES = ((1, 2), (1, 20), (1, 1))       # 道を比べるときの大きさ（儲けが出るまで順に。1 つ目が浅い売り場で負ける・新しい版は一部だけの返済を断る（MustNotLeaveDust）ため）
SIZES = ((1, 1), (3, 4), (1, 2), (1, 4), (1, 10), (1, 40))
SKIP_DUST_SEC, SKIP_FAIL_SEC = 6 * 3600, 25
ASK_GAP, ASK_MAX = 30, 10                # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限
LOG_TIMEOUT = 10


SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


def cd(sig, *args):
    """関数の形と引数 → calldata。"""
    types = sig[sig.index("(") + 1:-1]
    return sel(sig) + encode(types.split(",") if types else [], list(args))


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_REPAY = "0x" + kec(b"Repay(address,address,address,uint256,bool)").hex()
STEP_T = "(address,address,address,uint256,bytes)[]"
S_RUN = sel("run(" + STEP_T + ",address,uint256,address[])")          # 共有の実行契約（live の shared/Executor.sol）の入口
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
E_STEP = sel("StepFailed(uint256,bytes)")
E_TOKEN = sel("TokenFailed(address)")
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341       # 値段の下限・上限の 1 つ内側
MAX_U = 2 ** 256 - 1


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
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and ("log" in m or "limit" in m)):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def multicall(calls, block="latest"):
    """[(宛先, calldata)] → [戻り値か None]。Multicall3 が無いチェーンでは 1 つずつ読む。"""
    out = []
    if not MULTICALL3:
        for to, data in calls:
            try:
                r = bytes.fromhex(rpc("eth_call", [{"to": to, "data": "0x" + bytes(data).hex()}, block])[2:])
            except RpcError as e:
                if not (e.data or "revert" in str(e).lower()):
                    raise
                r = b""
            out.append(r or None)
        return out
    for i in range(0, len(calls), MC_CHUNK):
        part = [(t, bytes(d)) for t, d in calls[i:i + MC_CHUNK]]
        ret = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, part])).hex()}, block])
        out += [(d if ok and d else None) for ok, d in decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]]
    return out


def num(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big") if b and len(b) >= 32 * (i + 1) else 0


def addr(b, i=0):
    return "0x" + bytes(b)[32 * i + 12:32 * i + 32].hex() if b and len(b) >= 32 * (i + 1) else ZERO


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 市場（1 つの単位で複数のプールを見る） ----------

def load_market(m, pool, now):
    """プールから資産・オラクル・aToken・借入トークン・設定を読む。"""
    if m.get("reserves") and now - m.get("t", 0) < MARKET_TTL:
        return
    head = multicall([(pool, cd("getReservesList()")), (pool, cd("ADDRESSES_PROVIDER()"))])
    if not head[0] or addr(head[1]) == ZERO:
        raise ValueError("market_config_bad")
    assets = [a.lower() for a in decode(["address[]"], head[0])[0] if a.lower() not in SKIP_ASSETS]
    oracle = addr(multicall([(addr(head[1]), cd("getPriceOracle()"))])[0])
    res = multicall([(oracle, cd("BASE_CURRENCY_UNIT()")), (pool, cd("FLASHLOAN_PREMIUM_TOTAL()"))]
                    + [c for a in assets for c in ((pool, cd("getReserveData(address)", a)), (a, cd("decimals()")))])
    rs, old, lack = {}, m.get("reserves") or {}, 0
    for i, a in enumerate(assets):
        d, dec = res[2 + 2 * i], res[3 + 2 * i]
        if not d or len(d) < 32 * 11 or not dec:
            lack += 1                    # 12-27：この資産だけ読めなかった。前の設定があれば残し、6 時間待たずに聞き直す（下の t）
            if a in old:
                rs[a] = old[a]
            continue
        c = num(d)
        rs[a] = {"id": num(d, 7), "a": addr(d, 8), "s": addr(d, 9), "v": addr(d, 10), "dec": num(dec),
                 "bonus": (c >> 32) & 0xFFFF, "paused": c >> 60 & 1, "flash": c >> 63 & 1}
    if oracle == ZERO or not rs:
        raise ValueError("market_config_bad")
    m.update({"reserves": rs, "oracle": oracle, "unit": num(res[0]) or 10 ** 8, "premium": num(res[1]), "lack": lack,
              "t": now - (MARKET_TTL - LACK_SEC if lack else 0)})


def read_prices(m, block="latest"):
    """資産 → 1 枚のドル（このオラクルはどれもドル建て）。読めない資産は 0。"""
    al = list(dict.fromkeys(list(m["reserves"]) + [WNATIVE] + list(CASH)))
    return {a: num(r) / m["unit"] for a, r in zip(al, multicall([(m["oracle"], cd("getAssetPrice(address)", a)) for a in al], block))}


def usd(m, px, a, amount):
    return amount / 10 ** (m["reserves"][a]["dec"] if a in m["reserves"] else CASH[a]) * px.get(a, 0)


# ---------- 借り手 ----------

def parse_logs(logs):
    """→ (借り手, 清算の一覧)"""
    users, liqs = set(), []
    for lg in logs:
        t = lg.get("topics") or [""]
        if t[0] in (T_BORROW, T_REPAY) and len(t) >= 3:
            users.add("0x" + t[2][-40:].lower())
        elif t[0] == T_LIQ and len(t) >= 4:
            d = bytes.fromhex(lg["data"][2:])
            u = "0x" + t[3][-40:].lower()
            users.add(u)
            liqs.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "user": u, "by": addr(d, 2),
                         "coll": "0x" + t[1][-40:].lower(), "debt": "0x" + t[2][-40:].lower(), "amount": num(d)})
    return users, liqs


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べ）と古い側（借り手を増やす）。全部のプールを 1 回で読む。→ [(プール, 清算)]"""
    tip = max(0, head - LOG_LAG)
    state.setdefault("fwd", max(0, tip - FWD_START))
    state.setdefault("back", state["fwd"])
    floor = max(BACK_FLOOR, 0)
    fresh, t0 = [], time.time()
    jobs = ["fwd"] * FWD_CHUNKS + ["back"] * BACK_CHUNKS
    for side in jobs:
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        if side == "fwd":
            frm, to = state["fwd"], min(tip, state["fwd"] + chunk - 1)
        else:
            to = state["back"] - 1
            frm = max(floor, to - chunk + 1)
            if time.time() - t0 > SCAN_BUDGET_SEC:
                break
        if frm > to:
            continue
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": [p for _, p in POOLS]}], LOG_TIMEOUT) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs_" + side + ":" + str(e)[:110])
            if k == "rpc_range" or "timed out" in str(e).lower():
                state["chunk"], state["log_ok"] = max(MIN_CHUNK, chunk // 2), 0
            break
        state["log_ok"] = state.get("log_ok", 0) + 1
        if state["log_ok"] >= 20 and state.get("chunk", LOG_CHUNK) < LOG_CHUNK:      # 続けて読めたら幅を戻す
            state["chunk"], state["log_ok"] = min(LOG_CHUNK, state["chunk"] * 2), 0
        by = {}
        for lg in logs:
            by.setdefault(lg["address"].lower(), []).append(lg)
        for name, p in POOLS:
            users, liqs = parse_logs(by.get(p, []))
            known = state["m"][name]["users"]
            known.update({u: 1 for u in users if u not in known and len(known) < MAX_USERS})
            if side == "fwd":
                fresh += [(name, x) for x in liqs]
        if side == "fwd":
            state["fwd"] = to + 1
        else:
            state["back"] = frm
    return fresh


def read_accounts(m, pool, us, res):
    """getUserAccountData → {人: [借金（ドル）, 健全度]}。値段が読めない（取り消される）ときは acct_unreadable に数える。→ この回に読めた人"""
    ok = set()
    for u, r in zip(us, multicall([(pool, cd("getUserAccountData(address)", u)) for u in us])):
        if r and len(r) >= 192:
            m["acct"][u] = [num(r, 1) / m["unit"], min(num(r, 5) / 1e18, 1e6)] if num(r, 1) else None
            ok.add(u)
        else:
            res["acct_unreadable"] = res.get("acct_unreadable", 0) + 1
    return ok


def unhealthy(m, pool, res):
    """割れている人 [(人, 借金のドル, 健全度)]。割れそうな人は毎回、全員は少しずつ順に読む。"""
    known, seen = m["users"], m["acct"]
    hot = sorted((u for u, v in seen.items() if v and v[1] < HOT_HF and v[0] >= MIN_DEBT_USD), key=lambda u: seen[u][1])[:HOT_N]
    todo = [u for u in known if u not in seen][:SWEEP_N]
    if len(todo) < SWEEP_N and seen:
        ks, at = list(seen), m.get("at", 0) % len(seen)
        more = ks[at:at + SWEEP_N - len(todo)]
        m["at"] = at + len(more)
        todo += more
    look = list(dict.fromkeys(hot + todo))
    ok = read_accounts(m, pool, look, res)      # 12-27：読めなかった人を、前の健全度で「割れている」としない
    return sorted(((u, seen[u][0], seen[u][1]) for u in look if u in ok and seen.get(u) and seen[u][1] < 1 and seen[u][0] >= MIN_DEBT_USD), key=lambda x: -x[1])


def positions(m, pool, user, block="latest"):
    """→ ([(担保, 量)], [(借入, 量)])。担保として使われていない預け入れは除く。残高が読めなかったものは量 0 で入れる（12-27：「持っていない」と区別する）。"""
    rs = m["reserves"]
    calls = [(pool, cd("getUserConfiguration(address)", user))]
    for r in rs.values():
        calls += [(r[k], cd("balanceOf(address)", user)) for k in ("a", "v")]
    got = multicall(calls, block)
    conf = num(got[0]) if got[0] else None
    coll, debt = [], []
    for i, (a, r) in enumerate(rs.items()):
        c, v = got[1 + 2 * i], got[2 + 2 * i]
        if (c is None or num(c)) and not r["paused"] and (conf is None or conf >> (2 * r["id"] + 1) & 1):
            coll.append((a, num(c)))
        if (num(v) or v is None and (conf is None or conf >> (2 * r["id"]) & 1)) and not r["paused"]:
            debt.append((a, num(v)))
    return coll, debt


# ---------- 売り場と道 ----------

def pools_between(state, a, b, now):
    """a → b のプール [[番地, 種類, ルーター, 先に受け取れるか]]（b の残高が多い順）。種類：v3＝Uniswap v3 と同じ呼び方（Pancake v3・Slipstream・Algebra も）、v2＝ルーターで売る。"""
    key = "|".join(sorted((a, b)))
    c = state.setdefault("pools", {}).get(key)
    if not c or now - c["t"] > POOLS_TTL:
        q = []
        for fac, how, ps in V3_FACTORIES:
            q += [(fac, cd("poolByPair(address,address)", a, b), "v3", None, 1)] if how == "algebra" else \
                 [(fac, cd("getPool(address,address," + how + ")", a, b, p), "v3", None, 1) for p in ps]
        q += [(fac, cd("getPair(address,address)", a, b), "v2", router, flash) for fac, router, flash in V2_FACTORIES]
        hits = {addr(r): [addr(r), k, ro, fl] for (_, _, k, ro, fl), r in zip(q, multicall([(x[0], x[1]) for x in q])) if r and addr(r) != ZERO}
        c = {"t": now, "p": list(hits.values()), "bal": {}}
        got = multicall([(t, cd("balanceOf(address)", p[0])) for p in c["p"] for t in (a, b)])
        for i, p in enumerate(c["p"]):
            c["bal"][p[0]] = {a: num(got[2 * i]), b: num(got[2 * i + 1])}
        state["pools"][key] = c
    return sorted((p for p in c["p"] if c["bal"][p[0]][a] and c["bal"][p[0]][b]), key=lambda p: -c["bal"][p[0]][b])


def refresh_pools(state, res):
    """12-27：プールの残高だけを読み直す（番地は POOLS_TTL のまま。6 時間前の残高で、借りられる上限と払い戻しの量を決めない）。読めなかった分は前の値。"""
    want = [(c["bal"][p[0]], t, p[0]) for key, c in state.get("pools", {}).items() for p in c["p"] for t in key.split("|")]
    try:
        got = multicall([(t, cd("balanceOf(address)", p)) for _, t, p in want])
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "pools:" + str(e)[:120])
        return
    for (bal, t, _), r in zip(want, got):
        if r:
            bal[t] = num(r)


def paths(state, a, b, skip, now, n=2):
    """a を b に替える道（1 段か 2 段）。skip のプール（もう使っている＝鍵がかかっている）は通らない。"""
    if a == b:
        return [[]]
    ok = lambda x, y: [p for p in pools_between(state, x, y, now) if p[0] not in skip and (p[1] == "v3" or p[2])]  # noqa: E731
    out = [[[*p[:3], a, b]] for p in ok(a, b)[:n]]
    for mid in MIDS:
        if mid in (a, b):
            continue
        p1 = ok(a, mid)
        p2 = ok(mid, b) if p1 else []
        if p2:
            out.append([[*p1[0][:3], a, mid], [*p2[0][:3], mid, b]])
    return out


def plans(state, m, pool, coll, debt, now):
    """借り方 × 売り方の候補。
      swap ：v3 のプールから借入の資産を先に受け取り、代金（担保か中継の通貨）を後で払う（フラッシュの手数料が要らない）
      v2   ：Uniswap v2 型の flash swap（uniswapV2Call）。代金は手順の中で送る
      flash：v3 のプールの flash（担保と借入が同じ通貨のとき） / simple：flashLoanSimple（清算するプール自身か別の Aave 型） / morpho：Morpho の flashLoan（手数料なし）
    残った通貨が CASH でなければ、最後に CASH へ替える。"""
    out = []

    def add(how, lender, pay, inner, skip):
        """pay：借りた後に払う通貨＝残る通貨。"""
        if pay in CASH:
            out.append({"how": how, "lender": lender, "pay": pay, "inner": inner, "post": [], "cash": pay})
            return
        for c in CASH:
            for post in paths(state, pay, c, (), now, 1)[:1]:
                out.append({"how": how, "lender": lender, "pay": pay, "inner": inner, "post": post, "cash": c})
                return

    for x in dict.fromkeys((coll,) + tuple(MIDS)):
        if x == debt:
            continue
        for p in [p for p in pools_between(state, x, debt, now) if p[3]][:2]:      # 12-27：先に受け取れるプールに絞ってから 2 つ選ぶ
            for inner in paths(state, coll, x, (p[0],), now, 1)[:2]:
                add("swap" if p[1] == "v3" else "v2", p[0], x, inner, (p[0],))
    if coll == debt:                           # 同じ通貨どうし（利息だけで割れた人）：v3 のプールの flash で借りて、受け取った分で返す
        for x in dict.fromkeys(tuple(MIDS) + tuple(CASH)):
            for p in [p for p in (pools_between(state, x, debt, now) if x != debt else []) if p[1] == "v3"][:1]:      # 12-27：v3 に絞ってから 1 つ選ぶ（残高の首位が v2 だと、借り先が無くなっていた）
                add("flash", p[0], debt, [], (p[0],))
                out[-1:] = [{**o, "other": x} for o in out[-1:]]
    lenders = [("morpho", MORPHO)] if MORPHO else []
    if m["reserves"][debt]["flash"]:
        lenders.append(("simple", pool))
    lenders += [("simple", a) for a in AAVE_LENDERS]
    for how, who in lenders[:2]:
        for inner in paths(state, coll, debt, (), now)[:3]:
            add(how, who, debt, inner, ())
    return out[:MAX_PLANS]


# ---------- 共有の実行契約に渡す手順 ----------

def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def st(to, data, cb=ZERO, bal=ZERO, pos=0):
    return (to, cb, bal, pos, data)


def v3_swap(p, tin, tout, amount, me, data=b""):
    """プールの swap。amount がプラスなら払う量、マイナスなら受け取る量。"""
    up = int(tin, 16) < int(tout, 16)
    return cd("swap(address,bool,int256,uint160,bytes)", me, up, amount, SQRT_MIN if up else SQRT_MAX, data)


def path_steps(path, me):
    """持っている分を全部、道のとおりに替える手順。"""
    out = []
    for p, kind, router, tin, tout in path:
        if kind == "v3":
            out.append(st(p, v3_swap(p, tin, tout, 0, me), cb=p, bal=tin, pos=4 + 64))
        else:
            out.append(st(tin, cd("approve(address,uint256)", router, 0), bal=tin, pos=4 + 32))
            out.append(st(router, sel("swapExactTokensForTokens(uint256,uint256,address[],address,uint256)")
                          + encode(["uint256", "uint256", "address[]", "address", "uint256"], [0, 1, [tin, tout], me, 2 ** 40]), bal=tin, pos=4))
    return out


def v2_pay(state, plan, debt, amount):
    """v2 の flash swap で amount を受け取るとき、払う通貨で返す量（手数料と 0.1% の余裕つき）。"""
    b = state["pools"]["|".join(sorted((plan["pay"], debt)))]["bal"][plan["lender"]]
    if amount >= b[debt]:
        return None
    return b[plan["pay"]] * amount * 10000 // ((b[debt] - amount) * (10000 - V2_FEE_BPS)) * 1001 // 1000 + 1


def build(state, pool, plan, coll, debt, user, amount, min_profit, me):
    """→ run(...) の calldata（本番で送るものと同じ）。"""
    inner = [st(debt, cd("approve(address,uint256)", pool, 0)), st(debt, cd("approve(address,uint256)", pool, amount)),
             st(pool, cd("liquidationCall(address,address,address,uint256,bool)", coll, debt, user, amount, False))] + path_steps(plan["inner"], me)
    who, pay = plan["lender"], plan["pay"]
    if plan["how"] == "swap":
        first = st(who, v3_swap(who, pay, debt, -amount, me, encode([STEP_T], [inner])), cb=who)
    elif plan["how"] == "flash":
        two = (amount, 0) if int(debt, 16) < int(plan["other"], 16) else (0, amount)
        first = st(who, cd("flash(address,uint256,uint256,bytes)", me, *two, encode(["uint256", "uint256", STEP_T], [*two, inner])), cb=who)
    elif plan["how"] == "v2":
        back = v2_pay(state, plan, debt, amount)
        if back is None:
            return None
        inner.append(st(pay, cd("transfer(address,uint256)", who, back)))
        low = int(debt, 16) < int(pay, 16)
        first = st(who, cd("swap(uint256,uint256,address,bytes)", amount if low else 0, 0 if low else amount, me, encode([STEP_T], [inner])), cb=who)
    elif plan["how"] == "morpho":
        first = st(who, cd("flashLoan(address,uint256,bytes)", debt, amount, encode(["address", STEP_T], [debt, inner])), cb=who)
    else:
        first = st(who, cd("flashLoanSimple(address,address,uint256,bytes,uint16)", me, debt, amount, encode([STEP_T], [inner]), 0), cb=who)
    used = [coll, debt, pay] + [h[4] for h in plan["inner"] + plan["post"]]
    sweep = [t for t in dict.fromkeys(used) if t != plan["cash"]]
    return S_RUN + encode([STEP_T, "address", "uint256", "address[]"], [[first] + path_steps(plan["post"], me), plan["cash"], min_profit, sweep])


def override(me):
    """実行契約の実行後のコードを置く state override（番地はどこでもよい。owner は DRY_OWNER）。"""
    return {me: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: "0x" + "0" * 63 + "1"}}}


def why_of(e):
    """試算の取り消し → (理由コード, 細かい名前, 儲け。NoProfit のときだけ額)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "sim_negative", "NoProfit", num(d[4:])
    if d[:4] == E_STEP:
        i, ret = decode(["uint256", "bytes"], d[4:])
        depth = 0
        while ret[:4] == E_STEP and depth < 4:
            i, ret = decode(["uint256", "bytes"], ret[4:])
            depth += 1
        name = f"step{depth}.{i}:"
        if ret[:4] == sel("Error(string)"):
            return "sim_revert_protocol", name + decode(["string"], ret[4:])[0][:24], None
        return "sim_revert_protocol", name + "0x" + ret[:4].hex(), None
    if d[:4] == E_TOKEN:
        return "sim_revert_swap", "TokenFailed", None
    if d or "revert" in str(e).lower():
        return "sim_revert_protocol", "0x" + d[:4].hex(), None
    return rpc_kind(e), "rpc", None


def ask_profit(data, me, block="latest"):
    """とても大きい最低利益で動かし、取り消しの中身 NoProfit(増えた額, 最低額) から儲けを読む。→ (儲け, 理由)"""
    try:
        rpc("eth_call", [{"from": DRY_OWNER, "to": me, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, block, override(me)])
    except Exception as e:  # noqa: BLE001
        kind, name, got = why_of(e)
        return got, (kind, name)
    return None, ("sim_revert_protocol", "no_revert")


def simulate(state, m, pool, user, coll, debt, px, now, deadline, whys, me, block="latest"):
    """→ いちばん儲かる {plan, amount, profit, usd, data}。先に同じ大きさで道を比べ、良い 2 本だけ大きさを変える。"""
    (ca, cq), (da, dq) = coll, debt
    bonus = max(10000, m["reserves"][ca]["bonus"]) / 10000
    pd, pc = usd(m, px, da, dq), usd(m, px, ca, cq)
    if pd <= 0 or pc <= 0:
        whys.append(("price_unreliable", "no_price"))
        return None
    top = int(dq * min(1.0, pc / bonus * 0.998 / pd))           # 担保が足りないときは、担保で返せる分まで
    ps = plans(state, m, pool, ca, da, now)
    if not ps:
        whys.append(("sim_revert_route", "no_pool"))
        return None

    def attempt(plan, n, d):
        cap = top
        if plan["how"] in ("swap", "v2", "flash"):      # 先に受け取れるのは、そのプールに残っている分まで（大口の借り手で全部の大きさが断られないように）
            cap = min(top, state["pools"]["|".join(sorted((plan.get("other", plan["pay"]), da)))]["bal"][plan["lender"]][da] * 9 // 10)
        amount = top + top // 10 ** 6 + 1 if n == d and cap == dq else cap * n // d       # 全部返すときは、次のブロックまでに増える利息の分だけ多め（余りは owner に戻る）
        if amount <= 0 or time.time() > deadline:
            return None
        data = build(state, pool, plan, ca, da, user, amount, 2 ** 200, me)
        if data is None:
            return None
        got, why = ask_profit(data, me, block)
        if got is None:
            whys.append(why)
            return None
        return {"plan": plan, "amount": amount, "profit": got, "usd": usd(m, px, plan["cash"], got)}

    for probe in PROBES:
        got = [g for g in (attempt(p, *probe) for p in ps) if g]
        if any(g["profit"] > 0 for g in got):
            break
    if not got:
        return None
    for g0 in sorted(got, key=lambda g: -g["usd"])[:2]:
        got += [g for g in (attempt(g0["plan"], *s) for s in SIZES if s != probe) if g]
    return max(got, key=lambda g: g["usd"])


def min_profit(best, gas_usd):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    if best["usd"] <= 0:
        return max(1, best["profit"])
    return max(1, min(best["profit"], max(best["profit"] // 2, int(best["profit"] * min(1.0, 1.5 * gas_usd / best["usd"])) + 1)))


def gas_of(data, me):
    try:
        return int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": me, "data": "0x" + data.hex()}, "latest", override(me)]), 16)
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK


# ---------- 1 回 ----------

def judge(state, fresh, before, res):
    """他人の清算と見比べる：先に試算がプラスだった → won_race、知っていたのに無かった → lost_race、知らない人 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for name, x in fresh:
        ep = state["ep"].get(name + ":" + x["user"])
        r = "won_race" if ep and ep["block"] < x["block"] else "lost_race" if x["user"] in before[name] else "unknown"
        cum[r] += 1
        if r == "lost_race":
            fail(res, "race_lost")
        state["takes"] = (state.get("takes") or [])[-19:] + [{**x, "m": name, "race": r}]


def look(state, res, name, pool, head, t0, near):
    """1 つのプールを見る。"""
    m = state["m"][name]
    load_market(m, pool, t0)
    bad = unhealthy(m, pool, res)
    debts = [v for v in m["acct"].values() if v]
    near += [{"m": name, "user": u, "hf": round(v[1], 5), "debt_usd": round(v[0], 2)} for u, v in m["acct"].items() if v and v[0] >= MIN_DEBT_USD]
    res["markets"][name] = {"reserves": len(m["reserves"]), "users": len(m["users"]), "with_debt": len(debts),
                            "debt_usd": round(sum(v[0] for v in debts)), "under_1": len(bad)}
    names = {name + ":" + u for u, _, _ in bad}
    for k in [k for k in state["ep"] if k.startswith(name + ":") and k not in names]:
        v = m["acct"].get(k[len(name) + 1:])
        if not (v and v[1] < 1 and v[0] >= MIN_DEBT_USD):      # 12-27：この回に読めなかっただけの人の機会は閉じない（次に読めたときに、同じ機会を 2 回数えない）
            state["ep"].pop(k)          # 割れていない状態に戻った → 次は新しい機会
    if not bad:
        return
    px = read_prices(m)
    native, gwei = px.get(WNATIVE, 0), int(rpc("eth_gasPrice", []), 16)
    if native <= 0 or gwei <= 0:      # 12-27：ガス単価 0（読み違い）を、ガス代 0 の黒字と数えない
        fail(res, "price_unreliable", "ガスの通貨の値段かガス単価が読めない")
        return
    me, live = executor() or DRY_ADDR, executor() is not None
    skip = state["skip"]
    todo = sorted((x for x in bad if skip.get(name + ":" + x[0], 0) < t0),      # 12-27：同じなら、試していない人・前に試したのが古い人から（25 秒の休みは毎回切れるので、通らない 4 人が枠を占めていた）
                  key=lambda x: (state["ep"].get(name + ":" + x[0], {}).get("asked", 0), skip.get(name + ":" + x[0], 0)))
    if todo:
        refresh_pools(state, res)
    for user, _, hf in todo[:MAX_CANDIDATES]:
        key = name + ":" + user
        coll, debt = positions(m, pool, user)
        blank = m.get("lack") or any(not q or px.get(a, 0) <= 0 for a, q in coll + debt)      # 12-27：値段・残高・市場の設定のどれかが読めていない
        coll = sorted(coll, key=lambda x: -usd(m, px, *x))[:2]
        debt = sorted(debt, key=lambda x: -usd(m, px, *x))[:2]
        if not coll or not debt or usd(m, px, *coll[0]) < MIN_DEBT_USD or usd(m, px, *debt[0]) < MIN_DEBT_USD:
            fail(res, "price_unreliable" if blank else "dust_skipped")             # 担保が残っていない焦げつき・塵。読めていないだけなら決めずに、次の回に見る
            skip[key] = t0 + (SKIP_FAIL_SEC if blank else SKIP_DUST_SEC)
            continue
        res["opportunities"] += 1
        whys, best, pair = [], None, None
        for c, d in [(c, d) for c in coll for d in debt if usd(m, px, *c) >= MIN_DEBT_USD and usd(m, px, *d) >= MIN_DEBT_USD][:3]:
            b = simulate(state, m, pool, user, c, d, px, t0, time.time() + SIM_BUDGET_SEC, whys, me)
            if b and (best is None or b["usd"] > best["usd"]):
                best, pair = b, (c[0], d[0])
        cc, dd = pair or (coll[0][0], debt[0][0])      # 12-27：記録するのは選んだ組（前はいつも先頭の担保・借金だった）
        row = {"m": name, "user": user, "hf": round(hf, 5), "coll": cc, "debt": dd, "debt_usd": round(usd(m, px, dd, dict(debt)[dd]), 2)}
        for _, n in whys:
            res["revert_detail"][n] = res["revert_detail"].get(n, 0) + 1
        skip[key] = t0 + SKIP_FAIL_SEC
        if best is None:
            kinds = [k for k, _ in whys] or ["sim_revert_protocol"]
            row["result"] = max(set(kinds), key=kinds.count)
            fail(res, row["result"])
            res["candidates"].append(row)
            continue
        data = build(state, pool, best["plan"], *pair, user, best["amount"], min_profit(best, 0.0), me)      # ガス代を見積もる前なので 0。送る依頼は下で実際のガス代の 1.5 倍も守る
        gas = gas_of(data, me) if best["profit"] > 0 else GAS_FALLBACK
        cost = gas * gwei / 1e18 * native + L1_FEE_USD
        net = best["usd"] - cost
        row.update({"result": "sim_ok", "how": best["plan"]["how"], "profit_usd": round(best["usd"], 6), "gas": gas, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        res["candidates"].append(row)
        if net <= 0:
            fail(res, "sim_negative")
            continue
        skip[key] = t0 - 1                    # 休ませない（次の回も試せる）。順番だけ、まだ試していない人の後にする
        ep = state["ep"].get(key)
        if ep is None:                         # 同じ機会は 1 回だけ数える
            state["ep"][key] = ep = {"block": head, "net_usd": round(net, 6), "sent": 0}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        if live and ep["sent"] < ASK_MAX and t0 - ep.get("asked", 0) >= ASK_GAP:      # 割れたままの間だけ、間隔をあけて出し直す（送る係は結果待ちの間の依頼を捨てる）
            ep["sent"], ep["asked"] = ep["sent"] + 1, int(t0)
            data = build(state, pool, best["plan"], *pair, user, best["amount"], min_profit(best, cost), me)
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{name} {user[:10]} 純益 {net:.4f} ドル", "data": "0x" + data.hex()})
            return                             # 残りの人の試算を待たずに送る係へ渡す（残りは次の回が見る）


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("ep", {})
    state["skip"] = {k: v for k, v in (state.get("skip") or {}).items() if v > t0 - 600}      # 休みが切れても 10 分は残す（look の順番に使う）
    ms = state.setdefault("m", {})
    for name, _ in POOLS:
        ms.setdefault(name, {"users": {}, "acct": {}})
        ms[name]["users"].update({u: 1 for u in SEED_USERS.get(name, "").split()})
    before = {n: set(ms[n]["users"]) for n, _ in POOLS}
    judge(state, scan(state, head, res), before, res)
    near = []
    for name, pool in POOLS:
        if res.get("intents"):
            break
        try:
            look(state, res, name, pool, head, t0, near)
        except ValueError as e:
            fail(res, "market_config_bad", f"{name}:{e}")
            res["errors"] += 1
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), f"{name}:{type(e).__name__}:{e}")
    if not res["opportunities"]:
        fail(res, "no_opportunity")
    res.update({"head": head, "scan": {k: state.get(k) for k in ("fwd", "back", "chunk")}, "scan_done": state["back"] <= BACK_FLOOR,
                "nearest": sorted((x for x in near if x["hf"] >= 1), key=lambda x: x["hf"])[:3], "race_cum": state["race_cum"],
                "takes": (state.get("takes") or [])[-3:], "candidates": res["candidates"][:5], "open_episodes": len(state["ep"]),
                "executor": executor(), "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "revert_detail": {},
           "candidates": [], "markets": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        res["errors"] += 1
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約（SharedExecutor、solc 0.8.24・optimizer 200）の実行後のコード。owner の所には DRY_OWNER を入れてある。
# tests が、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e181565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e11614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e1906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e116146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e183610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e183610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212201973a9eafd1aed90a1caf8b377557c19d1428e926ce8ad4b4e627390b0df029d64736f6c63430008180033"
