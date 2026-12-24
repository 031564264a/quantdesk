"""fb_liq_morpho_monad：Monad の Morpho Blue（0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee）の借り手の健全度と借金の大きさを数え、
他人の清算と見比べる paper の単位。**数えるだけ。純益は未確認**（換金までの試算は作っていない。positive・est_net_usd は出さない。依頼も出さない）。

作り手：Fable（2026-12-24、builder-fable-api）。実資金なし・送信なし・鍵なし。本番用の契約は付けない。
まねた相手（notes/earners/2026-12-23-monad-morpho-liquidation.md。受領書は調査役が公開ノードで読み、作るときに中継の research レーンで 2 件を読み直した）：
  12-05 の約 2.5 時間（ブロック 127,973,503〜128,003,502）に Morpho の Liquidate が 117 件。貸す通貨は USDC 0x754704bc059f8c67012fed69bc8a327a5aafb603（6 桁）。
  大きい例 0x1096d07374eecd705c464ad7f0bf97598e5a4aafcbe411837a1dbe0fd1e7d8ea（ブロック 127,986,596、市場 0x409f2824…311d、
  取り手 0xce6b76eb09571147bfc033ae97f895874f53f510、借り手 0x4e97b5517ca6e53c7ba681a96d654f7f8b527034、返済 6,316.60 USDC）。関数は Morpho の
  liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes)（コールバックの中で担保を売って返す 1 取引）。
  別の例 0x043f71f983c7d3e1d9d1ef39438bb3e8081228996ecd22b167976e806b5f6743（ブロック 127,987,381、市場 0xcaa68590…aa13（担保 0x3bd359c1…433a）、
  取り手 0xc30bfff3e2d4d94e9b06e6a34baf9a0d59d4a62c、借り手 0x7f8be7268802585fc796a07218d6ade59caf24a2、返済 1,975.95 USDC）。
  大きい 5 件は 4 件が割れたのと同じブロック、1 件が 1 ブロック（約 0.3 秒）後＝速さ勝負。この単位の目的は
  「値下がりの日にいくら開くか・相手より先に見えるか（won_race／lost_race）」を数えること。
やること（1 回 = 60 秒ごと）：
  1. Morpho のログを読む：Borrow・Liquidate・CreateMarket（印の形は Liquidate を research レーンの受領書で確かめた：
     topics = [印, id, 呼び手, 借り手]、data = uint256×5）。中継の monad は 1 回 100 ブロックまで。新しい側は追いつくまで、古い側は 1 回 40 区間ずつさかのぼる。
     中継の先に遅れたノードが混じる（先頭が 127,544,189 と答えた回があった）ので、先頭のブロックの時刻が 10 分より古い回は読まずに rpc_lag に数え、
     状態は確かめた先頭の 1 つ前のブロックを名指しして読む（写し元 fb_liq_euler_monad と同じ守り）。
  2. 知った市場は idToMarketParams(id) で 貸す通貨・担保・オラクル・LLTV を読む。
  3. market(id)・oracle.price()・position(id, 借り手) から hf = 担保 × 値段 ÷ 1e36 × LLTV ÷ 借金。借金は株から直す（前回の利息の更新からの利息は足していない
     ＝ hf をわずかに高く見る。未確認の所）。借金のドルは貸す通貨が USDC の市場だけ 1 USDC = 1 ドルで数える（数えるためだけ。利益には使わない）。
  4. hf < 1 の借り手は opportunities に数える（同じ借り手の同じ機会は 1 回。**純益の試算は無い**）。
  5. 他人の清算と見比べる：先に「開いている」と見ていた → won_race（先に見つけていただけ）、借り手は知っていたが開いたのを見ていなかった → lost_race、
     借り手を知らなかった → unknown。
割り込み（サンドイッチ・フロントラン）はしない。読むのは確定したログといまの状態だけ。自己完結。写し元は fb_liq_morpho_katana（Morpho の読み方）と fb_liq_euler_monad（Monad の中継の守り）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_morpho_monad"
CHAIN = "monad"
RELAY = "http://127.0.0.1:8545/paper/monad"

# ---------- 市場の設定（12-24、中継の research レーンで確かめた：idToMarketParams が下の 2 市場で USDC・担保・オラクル・LLTV を返す） ----------
MORPHO = "0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee"
USDC = "0x754704bc059f8c67012fed69bc8a327a5aafb603"
AUSD = "0x00000000efe302beaa2b3e6e1b18d08d69a9012a"   # Agora のドル（12-24 12:07、公開ノードで symbol()＝AUSD・decimals()＝6 を確かめた）
STABLE_DEC = {USDC: 6, AUSD: 6}   # 借金を 1 枚 = 1 ドルで数えてよい貸す通貨。ほかの通貨の市場は hf だけ見て、借金のドルには数えない
# 12-24 12:07：AUSD を足した。前は AUSD 建ての 2 市場（借金 8,621,777＋2,322,794 枚）がドルに数えられず、借り手 6 人のうち 5 人が unpriced だった
EVIDENCE_TX = "0x1096d07374eecd705c464ad7f0bf97598e5a4aafcbe411837a1dbe0fd1e7d8ea"
EARNER = "0xce6b76eb09571147bfc033ae97f895874f53f510"
# 種：12-05 に清算があった市場（id の全体は受領書の Liquidate の印）と、その借り手
SEED_MARKETS = ("0x409f2824aee2d8391d4a5924935e13312e157055e262b923b60c9dcb47e6311d",   # 担保 0xee8c0e9f…1242、LLTV 86%
                "0xcaa68590c9fd1815f5f2e9f61c2001061813f6e346f07505b9e9b3d228b4aa13")   # 担保 0x3bd359c1…433a、LLTV 77%
SEED_POSITIONS = (("0x409f2824aee2d8391d4a5924935e13312e157055e262b923b60c9dcb47e6311d", "0x4e97b5517ca6e53c7ba681a96d654f7f8b527034"),
                  ("0xcaa68590c9fd1815f5f2e9f61c2001061813f6e346f07505b9e9b3d228b4aa13", "0x7f8be7268802585fc796a07218d6ade59caf24a2"))
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

LOG_CHUNK = 100           # 中継の monad の上限
LOG_LAG = 2
FWD_CHUNKS = 12           # 60 秒で約 200 ブロック進む。遅れても取り戻せる数
FWD_START = 300
FWD_MAX_LAG = 20000       # これより遅れたら新しい側を先頭近くへ飛ばす（飛ばした回数は scan.jumped）
BACK_CHUNKS = 40
BACK_TRIES = 3            # 古いブロックは中継の先のノードによって断られる。同じ区間を 3 回まで聞く
HEAD_MAX_AGE_SEC = 600    # 先頭のブロックの時刻がこれより古ければ、遅れたノードの答えとみてその回は読まない
BACK_MAX = 20_000_000     # さかのぼる上限（Morpho が置かれたブロックは未確認）
BACK_REST_SEC = 600
MARKETS_TTL = 1800
MAX_MARKETS = 300
MAX_POSITIONS = 5000
MC_CHUNK = 150
MIN_DEBT_USD = 1.0        # これ未満の借金は塵
NEAR_HF = 1.1
FAR_HF = 1.3              # これより遠い借り手は 10 回に 1 回だけ読み直す
STEP_BUDGET_SEC = 40
WAD, ORACLE_SCALE, VSHARES = 10 ** 18, 10 ** 36, 10 ** 6

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]



T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
T_CREATE = "0x" + kec(b"CreateMarket(bytes32,(address,address,address,address,uint256))").hex()
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MARKET, S_POSITION, S_PRICE = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)"), sel("price()")
S_DECIMALS = sel("decimals()")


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


PIN = {"block": "latest"}  # _step が「新しい」と確かめた先頭のブロック。latest で聞くと、遅れたノードが 20 日前の状態を黙って返す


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


# ---------- 市場 ----------

def idb(mid):
    return bytes.fromhex(mid[2:])


def load_markets(state, res, now):
    """知った id の 貸す通貨・担保・オラクル・LLTV（変わらないので 1 回だけ読む）。→ {id: {loan, coll, oracle, lltv, dec}}"""
    mk = state.setdefault("markets", {})
    want = state.setdefault("want", [])
    for m in SEED_MARKETS:
        if m not in mk and m not in want:
            want.append(m)
    todo = [m for m in want if m not in mk][:60]
    if not todo or len(mk) >= MAX_MARKETS:
        return mk
    try:
        rets = multicall([(MORPHO, S_PARAMS + idb(m)) for m in todo])
        fresh = {}
        for m, (ok, r) in zip(todo, rets):
            if ok and len(r) >= 160 and word_int(r, 0) and word_int(r, 4):
                fresh[m] = {"loan": word_addr(r[0:32]), "coll": word_addr(r[32:64]), "oracle": word_addr(r[64:96]), "lltv": word_int(r, 4)}
        odd = sorted({x["loan"] for x in fresh.values() if x["loan"] not in STABLE_DEC})
        decs = dict(STABLE_DEC)
        if odd:
            for t, (ok, r) in zip(odd, multicall([(t, S_DECIMALS) for t in odd])):
                decs[t] = word_int(r) if ok and len(r) >= 32 and word_int(r) <= 36 else 18
        for m, x in fresh.items():
            x["dec"] = decs[x["loan"]]
            mk[m] = x
        state["want"] = [m for m in want if m not in mk and m not in todo]   # 読めなかった id（担保なしの市場など）は捨てる
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "markets:" + str(e)[:120])
    return mk


# ---------- ログ ----------

def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": MORPHO,
                                "topics": [[T_BORROW, T_LIQ, T_CREATE]]}], 30) or []


def parse_logs(logs):
    """→ (借り手 [(id, user, block)], 清算 [{block, tx, id, liquidator, user, repay, seized}], 新しい市場の id)"""
    borrows, liqs, created = [], [], []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if (lg.get("address") or "").lower() != MORPHO or len(t) < 2:
            continue
        blk = int(lg["blockNumber"], 16)
        mid = t[1].lower()
        if t[0] == T_BORROW and len(t) >= 3:          # Borrow(id, caller（data）, onBehalf, receiver, assets, shares)
            borrows.append((mid, "0x" + t[2][-40:].lower(), blk))
        elif t[0] == T_LIQ and len(t) >= 4 and len(d) >= 160:   # Liquidate(id, caller, borrower, repaid, repaidShares, seized, badDebt, badDebtShares)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "id": mid, "liquidator": "0x" + t[2][-40:].lower(),
                         "user": "0x" + t[3][-40:].lower(), "repay": word_int(d, 0), "seized": word_int(d, 2)})
        elif t[0] == T_CREATE:
            created.append(mid)
    return borrows, liqs, created


def key(mid, user):
    return mid + "|" + user


def absorb(state, borrows, liqs, created):
    pos = state.setdefault("positions", {})
    want = state.setdefault("want", [])
    mk = state.get("markets", {})
    for mid in created + [b[0] for b in borrows] + [q["id"] for q in liqs]:
        if mid not in mk and mid not in want and len(want) < 500:
            want.append(mid)
    for mid, user, blk in borrows:
        k = key(mid, user)
        pos[k] = max(blk, pos.get(k, 0))
    for q in liqs:
        pos.setdefault(key(q["id"], q["user"]), q["block"])
    return liqs


def scan(state, head, res, now, deadline):
    """新しい側（清算の見比べ）と古い側（借り手を増やす）を読む。→ 新しい側の清算の一覧"""
    pos = state.setdefault("positions", {})
    for mid, user in SEED_POSITIONS:
        pos.setdefault(key(mid, user), 0)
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
            parsed = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs_fwd:" + str(e)[:120])
            break
        fresh += absorb(state, *parsed)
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
                    parsed = parse_logs(get_logs(frm, to))
                    err = None
                    break
                except Exception as e:  # noqa: BLE001
                    err = e
            if err is not None:
                sc["refused"] += 1          # 古いログの断りはエラーに数えず、休む
                sc["rest"] = now + BACK_REST_SEC
                res["fail_kind"]["back_refused"] = res["fail_kind"].get("back_refused", 0) + 1
                res.setdefault("error_detail", []).append("logs_back:" + str(err)[:120])
                break
            sc["old_liqs"] += len(absorb(state, *parsed))
            sc["back"] = frm
    if len(pos) > MAX_POSITIONS:
        state["positions"] = dict(sorted(pos.items(), key=lambda kv: -kv[1])[:MAX_POSITIONS])
    return fresh


# ---------- 借り手 ----------

def hf_of(coll, price, lltv, debt):
    """Morpho の式：担保 × 値段 ÷ 1e36 × LLTV ÷ 1e18 が借りられる上限。hf = 上限 ÷ 借金。"""
    return (coll * price // ORACLE_SCALE) * lltv / WAD / debt if debt > 0 else float("inf")


def debt_of(shares, total, total_shares):
    """株 → 借金（切り上げ。Morpho の toAssetsUp）。"""
    return -(-shares * (total + 1) // (total_shares + VSHARES))


def health(state, markets):
    """→ (割れている人 [(key, 借金ドル, hf)]、読んだ人数)。遠い借り手（hf > FAR_HF）は 10 回に 1 回だけ読み直す。"""
    n = state["round"] = state.get("round", 0) + 1
    hfs = state.setdefault("hf", {})
    ids = list(markets)
    mrets = multicall([c for m in ids for c in ((MORPHO, S_MARKET + idb(m)), (markets[m]["oracle"], S_PRICE))]) if ids else []
    live, mdebt = {}, {}
    for i, m in enumerate(ids):
        (ok1, r1), (ok2, r2) = mrets[2 * i], mrets[2 * i + 1]
        if ok1 and len(r1) >= 192:
            mdebt[m] = word_int(r1, 2) / 10 ** markets[m]["dec"]
            if ok2 and len(r2) >= 32 and word_int(r2) > 0:
                live[m] = (word_int(r1, 2), word_int(r1, 3), word_int(r2))
    state["no_price"] = len(ids) - len(live)
    state["market_debt"] = {m: round(v, 2) for m, v in mdebt.items()}
    rows = []
    for k in state.get("positions", {}):
        m, user = k.split("|")
        if m in live and (n % 10 == 0 or hfs.get(k, [0])[0] <= FAR_HF):
            rows.append((k, m, user))
    rets = multicall([(MORPHO, S_POSITION + idb(m) + addr_word(user)) for _, m, user in rows]) if rows else []
    for (k, m, user), (ok, r) in zip(rows, rets):
        if not ok or len(r) < 96:
            continue
        total, tshares, price = live[m]
        debt = debt_of(word_int(r, 1), total, tshares) if word_int(r, 1) else 0
        units = debt / 10 ** markets[m]["dec"]
        if debt <= 0 or units < (MIN_DEBT_USD if markets[m]["loan"] in STABLE_DEC else 0):
            hfs[k] = [99.0, 0.0, 0]
            continue
        priced = 1 if markets[m]["loan"] in STABLE_DEC else 0
        hfs[k] = [round(min(hf_of(word_int(r, 2), price, markets[m]["lltv"], debt), 99.0), 5), round(units, 2), priced]
    for k in [k for k in hfs if k not in state.get("positions", {})]:
        hfs.pop(k)
    have = [(k, v[1], v[0]) for k, v in hfs.items() if v[1] > 0 and v[2]]
    near = sorted(have, key=lambda x: x[2])
    state["near"] = [{"user": k.split("|")[1], "market": k[:10], "hf": hf, "debt_usd": usd} for k, usd, hf in near[:12]]
    state["near_count"] = sum(1 for x in near if x[2] <= NEAR_HF)
    state["near_debt_usd"] = round(sum(x[1] for x in near if x[2] <= NEAR_HF), 2)
    state["debt_usd_seen"] = round(sum(x[1] for x in have), 2)
    state["borrowers"] = len(have)
    state["unpriced_borrowers"] = sum(1 for v in hfs.values() if v[1] > 0 and not v[2])
    return sorted([x for x in have if x[2] < 1], key=lambda x: -x[1]), len(rows)


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる。won_race ＝ その借り手が「開いている」のを相手より前のブロックで見ていた（純益の試算は無い）。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        k = key(lq["id"], lq["user"])
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(k)
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"]})
            state["won"] = state["won"][-10:]
            eps.pop(k, None)
        elif k in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
        state.setdefault("seen_liqs", []).append({"block": lq["block"], "tx": lq["tx"], "market": lq["id"][:10],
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
    known_before = set(state.get("positions", {}))
    fresh = scan(state, head, res, t0, deadline)
    markets = load_markets(state, res, t0)
    if not markets:
        fail(res, "market_config_bad", "idToMarketParams が 1 市場も返さない")
        return
    race = judge_races(state, fresh, known_before, res)
    bad, watched = health(state, markets)
    eps = state.setdefault("episodes", {})
    bad_set = {b[0] for b in bad}
    for k in [k for k in eps if k not in bad_set]:
        eps.pop(k)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    cands = []
    for k, usd, hf in bad:
        if k not in eps:    # 同じ借り手の同じ機会は 1 回だけ数える。純益は試算していないので positive には数えない
            eps[k] = {"block": head, "t": int(t0)}
            res["opportunities"] += 1
        cands.append({"user": k.split("|")[1], "market": k[:10], "hf": hf, "debt_usd": usd, "block": head, "result": "open_unpriced"})
    if not bad:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    sc = state.get("scan", {})
    md = state.get("market_debt", {})
    res.update({
        "head": head, "markets": len(markets), "markets_no_price": state.get("no_price", 0),
        "market_debt": {m[:10]: [v, markets[m]["loan"][:10], markets[m]["coll"][:10], round(markets[m]["lltv"] / 1e16, 1)]
                        for m, v in sorted(md.items(), key=lambda kv: -kv[1])[:8] if m in markets},
        "market_debt_usd": round(sum(v for m, v in md.items() if m in markets and markets[m]["loan"] in STABLE_DEC), 2),
        "positions": len(state.get("positions", {})), "watched_positions": watched, "borrowers": state.get("borrowers", 0),
        "unpriced_borrowers": state.get("unpriced_borrowers", 0),
        "debt_usd_seen": state.get("debt_usd_seen", 0.0), "nearest": state.get("near", [])[:8],
        "near_count": state.get("near_count", 0), "near_debt_usd": state.get("near_debt_usd", 0.0),
        "unhealthy": len(bad), "open_episodes": len(eps), "candidates": cands[:5],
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
