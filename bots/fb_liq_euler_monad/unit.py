"""fb_liq_euler_monad：Monad の Euler V2（EVC 0x7a9324e8…77cd、工場 0xba4dd672…3f1e の金庫 178）の借り手の健全度と借金の大きさを数え、
他人の清算と見比べる paper の単位。**数えるだけ。純益は未確認**（換金までの試算は作っていない。positive・est_net_usd は出さない。依頼も出さない）。

作り手：Fable（2026-12-24、builder-fable-api）。実資金なし・送信なし・鍵なし。本番用の契約は付けない。
まねた相手（notes/protocols/monad-euler-v2.md・notes/ledger/monad-0xdc3e7a86.md。受領書は調査役が公開ノードで読んだ）：
  清算の契約 0xdc3e7a8663d0f94b9f27d4c04d40063553a3fa65（送り主 0x51972d96…（全体はノートに無く未確認）、関数 0x3ba792fc）。
  証拠の取引 0x23fd8b74f8568a40c9e5ce8d8a2e2aa5aacd630c755cd2041b947458970848a6（ブロック 127,991,408、12-05）：
  金庫 eUSDC-7 0x5792753b66eb5213e416755546abbcc1aef1008a で shMON 担保の借り手を清算。返済 8,200 USDC、担保 717,168 shMON → 1,187,860 WMON、
  うち 1,187,455 WMON を 2 つのプールで売って 8,200 USDC にして返し、残り 約 404.8 WMON（約 2.8 ドル）。ガス 0.506 MON。
  相手の from・to・data を前のブロックで eth_call すると 1 ブロック前だけ通る＝窓は約 0.3 秒（速さ勝負）。
  小さい例 0x5a5224789eb4d5b123be2c6281dcddfa907d351372f80638c6ce398b3b8c7670（返済 91.39 USDC・+0.7296 USDC。金庫 eUSDC-5 0x1e4d67c6…8949 とみられるが未確認）。
  同じ底の別の取り手：契約 0x57015c6b3961a73cf5620b4661aa79839f774ee7（取引 0x167c7d24057a032df0a5f7782bdd631d87af57ba0c41ec6f5a52ecf751fb1d17、
  ブロック 127,991,405、借り手 0xd97eca05…8ad6、返済 15.606428 USDC。この単位を作るときに中継の research レーンの eth_getLogs で印の形を確かめた）。
  Euler の手順は公式の清算 bot と同じ：EVC の ControllerStatus で借り手を集め、vault.accountLiquidity で健全さを見て、
  vault.checkLiquidation(清算者, 借り手, 担保の金庫) → (maxRepay, maxYield)。
やること（1 回 = 60 秒ごと）：
  1. 工場の一覧から借金のある金庫を見つける（30 分おき。totalBorrows・asset・利率・値打ちの単位の桁）。
  2. ログを読む：EVC の ControllerStatus（借り手と借りる金庫）と金庫の Liquidate（他人の清算）。中継の monad は 1 回 100 ブロックまで
     （1,000 は block range too large）。新しい側は追いつくまで、古い側は 1 回 40 区間（4,000 ブロック）ずつさかのぼる。
     中継の先に遅れたノードが混じる（先頭が 127,544,189 と答えた回があった）ので、先頭のブロックの時刻が 10 分より古い回は読まずに rpc_lag に数える。
  3. accountLiquidity(借り手, true) で 担保の値打ち ÷ 借金の値打ち（hf）を読む。値打ちは金庫の窓口の評価（数えるためだけ。利益には使わない）。
  4. hf < 1 の借り手は担保の金庫ごとに checkLiquidation を聞き、開いていれば opportunities に数える（同じ借り手の同じ機会は 1 回）。
  5. 他人の清算と見比べる：先に「開いている」と見ていた → won_race（**先に見つけていただけ。純益の試算は無い**）、
     借り手は知っていたが開いたのを見ていなかった → lost_race、借り手を知らなかった → unknown。
割り込み（サンドイッチ・フロントラン）はしない。読むのは確定したログといまの状態だけ。自己完結。写し元は fb_liq_euler_hyperevm_f9bb。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_euler_monad"
CHAIN = "monad"
RELAY = "http://127.0.0.1:8545/paper/monad"

# ---------- 市場の設定（12-24、中継の research レーンで確かめた：工場の一覧 178、金庫の EVC() はどれも下の EVC） ----------
EVC = "0x7a9324e8f270413fa2e458f5831226d99c7477cd"
FACTORY = "0xba4dd672062de8feedb665dd4410658864483f1e"
VAULT = "0x5792753b66eb5213e416755546abbcc1aef1008a"      # 相手が清算した借りる金庫（eUSDC-7。asset() = USDC 0x754704bc…b603）
EARNER = "0xdc3e7a8663d0f94b9f27d4c04d40063553a3fa65"
EVIDENCE_TX = "0x23fd8b74f8568a40c9e5ce8d8a2e2aa5aacd630c755cd2041b947458970848a6"
EVIDENCE_TX_SMALL = "0x5a5224789eb4d5b123be2c6281dcddfa907d351372f80638c6ce398b3b8c7670"
# 12-05 に清算された借り手（ブロック 127,991,405 の Liquidate の印。借りる金庫は eUSDC-7）。種として入れる
SEED_BORROWERS = {"0xd97eca0566381b62c3d1d7e42a49633d2bb38ad6": VAULT,
                  # ブロック 127,991,408（証拠の取引）で清算された借り手。12-24 の時点で eUSDC-7 に借金 約 34,132 ドル・hf 1.198
                  "0xf3ce4c98df51a67cf12d9fbde9159b051b138083": VAULT,
                  # ブロック 127,991,461 に金庫 0x6e06ce28…351a で清算された借り手
                  "0xbf3b3af3212a24278f0df267e213f35c89e0bbfa": "0x6e06ce28a6c28bffa274ead5cb715992033e351a"}
USD_UNIT = "0x0000000000000000000000000000000000000348"   # 値打ちの単位がドル（18 桁）のときの印。それ以外はその通貨の桁
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
DRY_ADDR = "0x00000000000000000000000000000000000fbe01"    # checkLiquidation に渡す仮の清算者（読むだけ）
ZERO = "0x" + "0" * 40

LOG_CHUNK = 100           # 中継の monad の上限
LOG_LAG = 2
FWD_CHUNKS = 12           # 60 秒で約 150〜200 ブロック進む。遅れても取り戻せる数
FWD_START = 300
FWD_MAX_LAG = 20000       # これより遅れたら新しい側を先頭近くへ飛ばす（飛ばした回数は scan.jumped）
BACK_CHUNKS = 40          # 1 区間 約 0.1〜0.3 秒。毎回読めれば 1 日に約 570 万ブロックさかのぼる
BACK_TRIES = 3            # 古いブロックは中継の先のノードによって断られる（triedb and archive）。同じ区間を 3 回まで聞く
HEAD_MAX_AGE_SEC = 600    # 先頭のブロックの時刻がこれより古ければ、遅れたノードの答えとみてその回は読まない
BACK_MAX = 20_000_000     # さかのぼる上限（金庫が作られたブロックは未確認）
BACK_REST_SEC = 600       # 古い側で断られたら休む
VAULTS_TTL = 1800
MAX_FACTORY_VAULTS = 1000
MAX_ACCOUNTS = 5000
MC_CHUNK = 150
MAX_CANDIDATES = 6
MAX_COLLS = 6
MIN_DEBT_USD = 1.0        # 窓口の値でこれ未満の借金は塵
NEAR_HF = 1.1
STEP_BUDGET_SEC = 40

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_CONTROLLER = "0x" + kec(b"ControllerStatus(address,address,bool)").hex()
T_LIQUIDATE = "0x" + kec(b"Liquidate(address,address,address,uint256,uint256)").hex()
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_ASSET, S_DECIMALS = sel("asset()"), sel("decimals()")
S_LIQUIDITY = sel("accountLiquidity(address,bool)")
S_CHECK = sel("checkLiquidation(address,address,address)")
S_COLLS = sel("getCollaterals(address)")
S_LISTLEN, S_LIST = sel("getProxyListLength()"), sel("getProxyListSlice(uint256,uint256)")
S_BORROWS, S_RATE, S_UOA = sel("totalBorrows()"), sel("interestRate()"), sel("unitOfAccount()")


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        # 中継の接続切れは 1 回だけ新しい接続でやり直す
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


PIN = {"block": "latest", "read": set()}      # read は、この回に健全度を読めた借り手。block は _step が「新しい」と確かめた先頭のブロック。latest で聞くと、遅れたノードが 20 日前の状態を黙って返す


def call(to, data):
    return bytes.fromhex(rpc("eth_call", [{"to": to, "data": "0x" + data.hex()}, PIN["block"]])[2:])


def fresh_head(now):
    """先頭のブロックと、その時刻の差（秒）。遅れたノードの答えなら 4 回まで聞き直す。→ (head, 差)"""
    head, age = 0, 10 ** 9
    for i in range(4):
        h = int(rpc("eth_blockNumber", []), 16)
        if h > head:
            # 12-24 paper-judge：できたばかりのブロックは、少し遅れた提供元に当たると空で返る（時刻 0 → 遅れたノードと取り違えた）。少し前のブロックの時刻で見る
            blk = rpc("eth_getBlockByNumber", [hex(max(0, h - 3 - 20 * i)), False])
            if not blk:
                time.sleep(0.5)
                continue
            ts = int(blk.get("timestamp", "0x0"), 16)
            head, age = h, abs(now - ts)
        if age <= HEAD_MAX_AGE_SEC:
            break
        time.sleep(0.5)
    if age > HEAD_MAX_AGE_SEC and head:
        head, age = seek_head(head, now - age, now)
    return head, age


BLOCK_SEC = 0.30          # 12-24 に測った 1 ブロックの秒数（10 万ブロックで 0.3016、20 日で 0.302）
SEEK_PROBES, SEEK_OK_SEC = 10, 60


def seek_head(n0, ts0, now):
    """遅れた先頭（n0・時刻 ts0）から本当の先頭を探す。→ (head, 時刻の差)。
    12-24：中継の monad は eth_blockNumber と "latest" に遅れたノードの値（127.5M、20 日前）を返し続けることがある（research レーンで 20 回中 20 回、
    成績表では回の半分が rpc_lag）。同じ時に、番号を名指しした eth_getBlockByNumber は新しいブロックを返した（12 回中 12 回）。
    そこで、経過秒 ÷ 1 ブロックの秒数で先を見積もり、実在したブロックの時刻で寄せていく。無い番号（null）なら手前へ戻る。"""
    lo, lo_ts, hi, f = n0, ts0, None, 1.0
    for _ in range(SEEK_PROBES):
        if now - lo_ts <= SEEK_OK_SEC:
            break
        n = lo + max(1, int((now - lo_ts) / BLOCK_SEC * f))
        if hi is not None and n >= hi:
            n = lo + (hi - lo) * 3 // 4
        if n <= lo:
            break
        b = rpc("eth_getBlockByNumber", [hex(n), False]) or {}
        if b.get("timestamp"):
            lo, lo_ts = n, int(b["timestamp"], 16)
        else:
            hi, f = n, f * 0.97          # 行き過ぎた：次からは少し手前を狙う（残りが毎回 約 3% に縮む）
    return lo, abs(now - lo_ts)


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        out += decode(["(bool,bytes)[]"], ret)[0]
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


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- 金庫 ----------

def debt_vaults(state, res, now):
    """工場の一覧から、いま借金のある金庫（30 分おき）。→ {vault: {borrows, asset, dec, rate（1 秒あたり）, uoa_dec}}
    all は工場の全部の金庫（12-27。清算のログを拾うため：最後の借金が清算された金庫は、読み直すと「借金のある金庫」から外れる）。"""
    c = state.get("debt_vaults") or {"t": 0, "v": {}, "n": 0}
    if now - c["t"] < VAULTS_TTL and "all" in c:
        return c["v"]
    try:
        (ok, r), = multicall([(FACTORY, S_LISTLEN)])
        n = min(word_int(r), MAX_FACTORY_VAULTS) if ok and len(r) >= 32 else 0
        vs = []
        for i in range(0, n, 200):
            (ok, r), = multicall([(FACTORY, S_LIST + encode(["uint256", "uint256"], [i, min(n, i + 200)]))])
            vs += [v.lower() for v in decode(["address[]"], r)[0]] if ok else []
        five = multicall([(v, s) for v in vs for s in (S_BORROWS, S_RATE, S_ASSET, S_DECIMALS, S_UOA)]) if vs else []
        found = {}
        for i, v in enumerate(vs):
            q = five[5 * i:5 * i + 5]
            if not all(ok and len(r) >= 32 for ok, r in q[:4]) or word_int(q[0][1]) == 0 or word_int(q[3][1]) > 36:
                continue
            uoa = word_addr(q[4][1][:32]) if q[4][0] and len(q[4][1]) >= 32 else USD_UNIT
            found[v] = {"borrows": word_int(q[0][1]) / 10 ** word_int(q[3][1]), "asset": word_addr(q[2][1][:32]),
                        "dec": word_int(q[3][1]), "rate": word_int(q[1][1]) / 1e27, "uoa": uoa, "uoa_dec": 18}
        odd = [v for v, x in found.items() if x["uoa"] != USD_UNIT]
        if odd:               # 値打ちの単位がドルでない金庫（例：eAUSD-16 は AUSD・6 桁）は、その通貨の桁で読む
            for v, (ok, r) in zip(odd, multicall([(found[v]["uoa"], S_DECIMALS) for v in odd])):
                if ok and len(r) >= 32 and word_int(r) <= 36:
                    found[v]["uoa_dec"] = word_int(r)
        c = {"t": now, "v": found, "n": len(vs), "all": vs} if vs else {"t": now - VAULTS_TTL + 300, "v": c["v"], "n": c.get("n", 0), "all": c.get("all", [])}
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "debt_vaults:" + str(e)[:120])
        c = {"t": now - VAULTS_TTL + 300, "v": c["v"], "n": c.get("n", 0), "all": c.get("all", [])}
    state["debt_vaults"] = c
    return c["v"]


# ---------- ログ ----------

def get_logs(frm, to):
    """EVC の ControllerStatus と、金庫の Liquidate を 1 回で読む（アドレスは絞らず、読んだあとで選ぶ）。"""
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_CONTROLLER, T_LIQUIDATE]]}], 30) or []


def parse_logs(logs):
    """→ (口座の動き [(account, controller, enabled, block)], 清算 [{block, tx, vault, liquidator, user, coll, repay, yield}])"""
    moves, liqs = [], []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        emitter = (lg.get("address") or "").lower()
        if t[0] == T_CONTROLLER and len(t) >= 3 and len(d) >= 32 and emitter == EVC.lower():
            moves.append(("0x" + t[1][-40:].lower(), "0x" + t[2][-40:].lower(), word_int(d) != 0, blk))
        elif t[0] == T_LIQUIDATE and len(t) >= 3 and len(d) >= 96:
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "vault": emitter, "liquidator": "0x" + t[1][-40:].lower(),
                         "user": "0x" + t[2][-40:].lower(), "coll": word_addr(d[:32]), "repay": word_int(d, 1), "yield": word_int(d, 2)})
    return moves, liqs


def absorb(state, moves, liqs, vaults, newer):
    """ログを状態に入れる。Liquidate は工場の一覧にある金庫が出したものだけ残す。→ 残した清算の一覧"""
    accounts = state.setdefault("accounts", {})
    for acct, ctrl, on, blk in moves:
        cur = accounts.get(acct)
        if cur and cur[1] > blk and not newer:
            continue                    # さかのぼりで見つけた古い動きで、新しい状態を上書きしない
        if on:
            accounts[acct] = [ctrl, blk]
        elif cur and cur[0] == ctrl:
            accounts.pop(acct)
    kept = []
    for lq in liqs:
        if lq["vault"] not in vaults:
            continue
        accounts.setdefault(lq["user"], [lq["vault"], lq["block"]])
        kept.append(lq)
    return kept


def scan(state, head, vaults, res, now, deadline):
    """新しい側（清算の見比べ）と古い側（借り手を増やす）を読む。→ 新しい側の清算の一覧"""
    accounts = state.setdefault("accounts", {})
    for a, v in SEED_BORROWERS.items():
        accounts.setdefault(a.lower(), [v.lower(), 0])
    tip = max(0, head - LOG_LAG)
    sc = state.setdefault("scan", {})
    if "fwd" not in sc:
        sc.update({"fwd": max(0, tip - FWD_START), "back": max(0, tip - FWD_START), "back_floor": max(0, tip - BACK_MAX),
                   "rest": 0, "refused": 0, "jumped": 0, "old_liqs": 0})
    if tip - sc["fwd"] > FWD_MAX_LAG:
        sc["fwd"] = tip - FWD_START         # 長く止まっていた：間は読まない（その間の清算は見比べられない）
        sc["jumped"] += 1
    fresh = []
    for _ in range(FWD_CHUNKS):
        frm = sc["fwd"]
        to = min(frm + LOG_CHUNK - 1, tip)
        if frm > to:
            break
        try:
            moves, liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])
            break
        fresh += absorb(state, moves, liqs, vaults, True)
        sc["fwd"] = to + 1
    if now >= sc["rest"]:
        for _ in range(BACK_CHUNKS):
            to = sc["back"] - 1
            frm = max(sc["back_floor"], to - LOG_CHUNK + 1)
            if to < frm or time.time() > deadline:
                break
            err = None
            for _try in range(BACK_TRIES):
                try:
                    moves, liqs = parse_logs(get_logs(frm, to))
                    err = None
                    break
                except Exception as e:  # noqa: BLE001
                    err = e
            if err is not None:
                e = err
                sc["refused"] += 1          # 古いログの断りはエラーに数えず、休む
                sc["rest"] = now + BACK_REST_SEC
                res["fail_kind"]["back_refused"] = res["fail_kind"].get("back_refused", 0) + 1
                res.setdefault("error_detail", []).append("logs_back:" + str(e)[:120])
                break
            sc["old_liqs"] += len(absorb(state, sorted(moves, key=lambda m: -m[3]), liqs, vaults, False))
            sc["back"] = frm
    if len(accounts) > MAX_ACCOUNTS:
        state["accounts"] = dict(sorted(accounts.items(), key=lambda kv: -kv[1][1])[:MAX_ACCOUNTS])
    return fresh


# ---------- 借り手 ----------

def debt_of(vault, amount):
    """借金の額の欄：単位がドルの金庫は debt_usd。ほかの単位は debt と unit（個数と、単位の通貨の番地）。"""
    unit = vault.get("uoa", USD_UNIT)
    return {"debt_usd": round(amount, 2)} if unit == USD_UNIT else {"debt_usd": None, "debt": round(amount, 2), "unit": unit}


def health(state, vaults):
    """借金のある金庫の借り手の 担保の値打ち ÷ 借金の値打ち。→ (割れている人 [(account, vault, 借金ドル, hf)]、読んだ人数)。
    借金のドルは金庫の窓口の評価（数えるためだけ）。単位がドルでない金庫（AUSD など）の額はその単位の個数で、ドルの合計には足さず単位ごとに出す（12-27）。"""
    rows = [(a, v[0]) for a, v in state.get("accounts", {}).items() if v[0] in vaults]
    bad, near, total, other, borrowers = [], [], 0.0, {}, 0
    res = multicall([(v, S_LIQUIDITY + encode(["address", "bool"], [a, True])) for a, v in rows]) if rows else []
    for (a, v), (ok, ret) in zip(rows, res):
        if not ok or len(ret) < 64:
            continue
        PIN["read"].add(a)
        coll, liab = word_int(ret, 0), word_int(ret, 1)
        usd, unit = liab / 10 ** vaults[v].get("uoa_dec", 18), vaults[v].get("uoa", USD_UNIT)
        if liab <= 0 or usd < MIN_DEBT_USD:
            continue
        borrowers += 1
        if unit == USD_UNIT:
            total += usd
        else:
            other[unit] = round(other.get(unit, 0.0) + usd, 2)
        hf = coll / liab
        (bad if hf < 1 else near).append((a, v, usd, hf))
    near.sort(key=lambda x: x[3])
    state["near"] = [{"user": a, "vault": v[:10], "hf": round(hf, 4), **debt_of(vaults[v], usd)} for a, v, usd, hf in near[:12]]
    state["near_count"] = sum(1 for x in near if x[3] <= NEAR_HF)
    state["near_debt_usd"] = round(sum(x[2] for x in near if x[3] <= NEAR_HF and vaults[x[1]].get("uoa", USD_UNIT) == USD_UNIT), 2)
    state["debt_usd_seen"], state["debt_other_seen"] = round(total, 2), other
    state["borrowers"] = borrowers
    return sorted(bad, key=lambda x: -x[2]), len(rows)


def check_open(account, vault):
    """割れている借り手の担保の金庫ごとに checkLiquidation。→ (担保の金庫, maxRepay, maxYield) か None"""
    colls = [c.lower() for c in decode(["address[]"], call(EVC, S_COLLS + addr_word(account)))[0]][:MAX_COLLS]
    if not colls:
        return None
    res = multicall([(vault, S_CHECK + encode(["address", "address", "address"], [DRY_ADDR, account, c])) for c in colls])
    best = None
    for c, (ok, ret) in zip(colls, res):
        if ok and len(ret) >= 64 and word_int(ret, 0) > 0 and word_int(ret, 1) > 0 and (best is None or word_int(ret, 0) > best[1]):
            best = (c, word_int(ret, 0), word_int(ret, 1))
    return best


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる。won_race ＝ その借り手が「開いている」のを相手より前のブロックで見ていた（純益の試算は無い）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
        state.setdefault("seen_liqs", []).append({"block": lq["block"], "tx": lq["tx"], "vault": lq["vault"][:10],
                                                  "liquidator": lq["liquidator"], "repay": str(lq["repay"])})
        state["seen_liqs"] = state["seen_liqs"][-10:]
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head, age = fresh_head(t0)
    if age > HEAD_MAX_AGE_SEC or head < state.get("head_max", 0) - 1000:
        fail(res, "rpc_lag", "遅れたノードの答え：先頭 %d・時刻の差 %d 秒" % (head, int(age)))
        res["head"] = head
        return
    PIN["block"] = hex(max(0, head - 1))      # 状態は確かめた先頭の 1 つ前で読む（遅れたノードは断る＝古い状態を混ぜない）
    state["head_max"] = max(head, state.get("head_max", 0))
    vaults = debt_vaults(state, res, t0)
    if not vaults:
        fail(res, "market_config_bad", "工場の一覧から借金のある金庫が 1 つも読めない")
        return
    every = set(vaults) | set(state["debt_vaults"]["all"])
    known_before = {a for a, v in state.get("accounts", {}).items() if v[0] in every}
    fresh = scan(state, head, every, res, t0, deadline)
    race = judge_races(state, fresh, known_before, res)
    PIN["read"] = set()
    bad, watched = health(state, vaults)
    eps = state.setdefault("episodes", {})
    bad_set = {b[0] for b in bad}
    gone = PIN["read"] | {b for b in eps if state["accounts"].get(b, [""])[0] not in vaults}      # 12-27：読めて健全だった人だけ「終わった機会」とする（読めなかっただけの人を消すと 2 回数える）
    for b in [b for b in eps if b not in bad_set and b in gone]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    cands, open_now = [], 0
    tried = state["tried"] = {a: t for a, t in (state.get("tried") or {}).items() if a in bad_set}      # 12-27：清算できなかった人は後ろへ回す（焦げ付きの大口が枠を埋めると、小さい人に順番が来なかった）
    for account, vault, usd, hf in sorted(bad, key=lambda x: tried.get(x[0], 0))[:MAX_CANDIDATES]:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        c = {"user": account, "vault": vault, "hf": round(hf, 5), **debt_of(vaults[vault], usd), "block": head}
        try:
            best = check_open(account, vault)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "check:" + str(e)[:120])
            continue
        if best is None:
            c["result"] = "not_liquidatable"      # 割れているが checkLiquidation が 0（待ち時間の中・担保なし・焦げ付き）
            fail(res, "sim_revert_protocol")
            tried[account] = t0
        else:
            tried.pop(account, None)
            open_now += 1
            c.update({"result": "open_unpriced", "coll_vault": best[0], "max_repay": str(best[1]), "max_yield": str(best[2])})
            if account not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える。純益は試算していないので positive には数えない
                eps[account] = {"block": head, "t": int(t0)}
                res["opportunities"] += 1
        cands.append(c)
    if not bad:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    sc = state.get("scan", {})
    top = sorted(vaults.items(), key=lambda kv: -kv[1]["borrows"] * (1 if kv[1]["dec"] <= 8 else 0.01))[:8]
    res.update({
        "head": head, "factory_vaults": (state.get("debt_vaults") or {}).get("n", 0), "debt_vault_count": len(vaults),
        "debt_vaults": {v[:10]: [round(x["borrows"], 2), x["asset"][:10], round(x["rate"] * 86400 * 100, 4)] for v, x in top},
        "accounts": len(state.get("accounts", {})), "watched_accounts": watched, "borrowers": state.get("borrowers", 0),
        "debt_usd_seen": state.get("debt_usd_seen", 0.0), "debt_other_seen": state.get("debt_other_seen", {}), "nearest": state.get("near", [])[:8],
        "near_count": state.get("near_count", 0), "near_debt_usd": state.get("near_debt_usd", 0.0),
        "unhealthy_accounts": len(bad), "open_now": open_now, "open_episodes": len(eps), "candidates": cands[:5],
        "scan": {k: sc.get(k) for k in ("fwd", "back", "back_floor", "refused", "jumped", "old_liqs")},
        "fwd_lag": max(0, head - LOG_LAG - sc.get("fwd", head)), "back_done": sc.get("fwd", 0) - sc.get("back", 0),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:], "seen_liqs": state.get("seen_liqs", [])[-5:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5], "earner_seen": by.get(EARNER, 0),
        "net": "未確認（換金までの試算なし）", "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:200])
    return res
