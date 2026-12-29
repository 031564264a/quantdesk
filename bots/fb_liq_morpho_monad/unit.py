"""fb_liq_morpho_monad：Monad の Morpho Blue（0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee）の清算。借り手の健全度を数え、割れた人は
本番で送るのと同じ取引（live/Contract.sol の liquidate）を eth_call で試算する paper の単位。売る道のある担保（WMON・WETH・WBTC、貸す通貨 USDC
0x754704bc059f8c67012fed69bc8a327a5aafb603）だけ試算し、
ほかの市場（PT-USDat・strUSD・XAUt0・AUSD 建て）は数えるだけ（**その市場の純益は未確認**）。

作り手：Fable（2026-12-24 builder-fable-api が数える版、同日 builder-fable-pc が契約と試算を足した）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-23-monad-morpho-liquidation.md。受領書は 12-24 に公開ノードで読み直した。notes/fb/2026-12-24-1215-fb_liq_morpho_monad.md）：
  取り手 0xce6b76eb09571147bfc033ae97f895874f53f510、証拠の取引 0x1096d07374eecd705c464ad7f0bf97598e5a4aafcbe411837a1dbe0fd1e7d8ea
  （ブロック 127,986,596、市場 0x409f2824…311d・担保 WETH、借り手 0x4e97b5517ca6e53c7ba681a96d654f7f8b527034）。関数は Morpho の
  liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes)。Morpho から USDC 6,334.98 を借り（FlashLoan）、6,316.60 USDC を返して WETH 4.4979 を受け取り、
  3 つの売り場（0x264123a9…670e に 3.311 WETH → 4,848.43 USDC、Uniswap v4 の 0x188d586d…ea8e で 1.015 WETH → 1,480.25 USDC、0.172 WETH → MON → Uniswap v3 の
  WMON/USDC 0x659bd0bc4167ba25c62e05656f78043e7ed4a9da で 250.84 USDC）で売り、残り 262.92 USDC（返済の 4.16%）を 0x7f21763b…1c62 へ。ガス 0.296 MON。
  優先手数料は 3.67 gwei（基本 100 gwei）× 2,856,007 ガス = 0.0105 MON ＝ 利益の 0.01% 未満（手数料の競りではない。値段の更新と同じブロックに入る速さの勝負）。
  WMON の市場 0xcaa68590…aa13 の 2 件：0x043f71f983c7d3e1d9d1ef39438bb3e8081228996ecd22b167976e806b5f6743（取り手 0xc30bfff3e2d4d94e9b06e6a34baf9a0d59d4a62c、
  返済 1,975.95 USDC、残り 95.96 USDC）と 0x465ce4902b58306f21b216967d5394b9f8cd1601cf5e67373ea6b389eafd3d04（取り手 0x6164bf89…bd00、返済 520.19、残り 41.85 USDC）は、
  どちらも WMON を同じ Uniswap v3 のプール 0x659bd0bc…a9da と Uniswap v4 で売っている＝この単位の道（そのプール 1 つ）は相手と同じ売り場。
道を確かめた市場（12-24、公開ノードの最新のブロックで、Morpho の借り手の持分を state override で書き足して本番と同じ liquidate を eth_call）：
  WMON（0xcaa68590、LLTV 77%）：返済 364.56 USDC → 残り 24.93 USDC（6.84%）、ガス 618,345 × 102 gwei = 0.063 MON（約 0.0005 ドル）。健全な人は「position is healthy」で取り消し。
  WBTC（0xe35c5abc、86%）：Uniswap v3 の 0xb0b083e0…0373 は浅い（USDC 974 枚）。返済 355 → 残り 7.96、106 → 3.84、1,065 以上は SwapShort で取り消し。
  WETH（0x409f2824、86%）：0x25ef1a21…5bf1 も浅い（USDC 464 枚）。返済 34 → 残り 0.63、136 以上は取り消し。＝ WBTC・WETH の大きい清算は相手の売り場（0x264123a9・v4）が要る（残ったこと）。
速さ：大きい 5 件は 4 件が割れたのと同じブロック、1 件が 1 ブロック（約 0.3 秒）後。この単位は 60 秒おきなので、値段で割れる清算はほぼ取れない見込み（won_race／lost_race で測る）。
  取れる見込みがあるのは、利息だけで割れる人・相手が残した小口。
やること（1 回 = 60 秒ごと）：
  1. Morpho のログを読む：Borrow・Liquidate・CreateMarket（印の形は Liquidate を research レーンの受領書で確かめた：
     topics = [印, id, 呼び手, 借り手]、data = uint256×5）。中継の monad は 1 回 100 ブロックまで。新しい側は追いつくまで、古い側は 1 回 40 区間ずつさかのぼる。
     中継の先に遅れたノードが混じる（先頭が 127,544,189 と答えた回があった）ので、先頭のブロックの時刻が 10 分より古い回は読まずに rpc_lag に数え、
     状態は確かめた先頭の 1 つ前のブロックを名指しして読む（写し元 fb_liq_euler_monad と同じ守り）。
  2. 知った市場は idToMarketParams(id) で 貸す通貨・担保・オラクル・LLTV を読む。
  3. market(id)・oracle.price()・position(id, 借り手) から hf = 担保 × 値段 ÷ 1e36 × LLTV ÷ 借金。借金は株から直す（前回の利息の更新からの利息は足していない
     ＝ hf をわずかに高く見る。未確認の所）。借金のドルは貸す通貨が USDC の市場だけ 1 USDC = 1 ドルで数える（数えるためだけ。利益には使わない）。
  4. hf < 1 の借り手は opportunities に数える（同じ借り手の同じ機会は 1 回）。担保に道（ROUTES）があれば、仮の番地に契約のコードを置いて（state override）
     返済の大きさを 6 通り（全部・1/2・1/4・1/10・1/30・1/100）試し、残り（USDC）がいちばん多いものを選ぶ。ガス代（MON の値段は WMON/USDC のプールの slot0）を引いて
     0.05 ドル以上なら positive に数え、依頼（intents）を出す。minProfit は試算の半分とガス代の 1.5 倍の大きい方。同じ借り手・同じ状況は 300 秒出し直さない。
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
WMON = "0x3bd359c1119da7da1d913d1c4d2b7c461115433a"    # 12-24 公開ノードで symbol()＝WMON・18 桁
WETH = "0xee8c0e9f1bffb4eb878d8f15f368a02a35481242"    # WETH・18 桁
WBTC = "0x0555e30da8f98308edb960aa94c0db47230d2b9c"    # WBTC・8 桁
# Uniswap v3（工場 0x204faca1764b154221e35c0d20abb3c525710498 の getPool で確かめた。手数料はどれも 0.3%）。払いは uniswapV3SwapCallback
MON_POOL = "0x659bd0bc4167ba25c62e05656f78043e7ed4a9da"  # WMON/USDC（token0 = WMON）。12-24：USDC 175,502 枚・WMON 3,629 万枚。MON の値段にも使う
# 担保 → 売る道 [(プール, 種類 0 = 集中流動性, 受け取る通貨)]。貸す通貨が USDC の市場だけ
ROUTES = {WMON: [(MON_POOL, 0, USDC)],
          WETH: [("0x25ef1a210ff55bcee9f8fee979aaff6bd1be5bf1", 0, USDC)],
          WBTC: [("0xb0b083e0353f7df4d5ee1c812ea8c6960c080373", 0, USDC)]}
DRY_ADDR = "0x00000000000000000000000000000000000d0d01"   # 試算のとき契約のコードを置く仮の番地
DRY_OWNER = "0x00000000000000000000000000000000000a0a01"
SIM_GAS, GAS_FALLBACK = 3_000_000, 700_000
MIN_NET_USD = 0.05
PARTS = (1, 2, 4, 10, 30, 100)   # 返済の大きさ：持分の 1/1・1/2・…（浅いプールは小さい方しか通らない）
MAX_CANDIDATES = 4
RESEND_SEC = 300
MP, HOP = "(address,address,address,address,uint256)", "(address,uint8,address)"

LOG_CHUNK = 100           # 中継の monad の上限
LOG_LAG = 2
FWD_CHUNKS = 12           # 60 秒で約 200 ブロック進む。遅れても取り戻せる数
FWD_START = 300
FWD_MAX_LAG = 20000       # これより遅れたら新しい側を先頭近くへ飛ばす（飛ばした回数は scan.jumped）
BACK_CHUNKS = 120         # 12-24 12:20：40 → 120（借り手のさかのぼりを 3 倍に。持ち時間 STEP_BUDGET_SEC で切れる）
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
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")
S_SLOT0 = sel("slot0()")
# 取り消しの理由（契約の error の印と Morpho の文字列）
REVERTS = {"0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): "sim_not_enough_profit", "0x" + sel("SwapShort(uint256,uint256)").hex(): "sim_swap_short",
           "0x" + sel("BadRoute()").hex(): "sim_bad_route", "0x" + sel("TokenCallFailed()").hex(): "sim_token_failed"}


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
    for m in [m for m, x in mk.items() if "irm" not in x]:   # 12-24 より前の state：irm を持っていない市場は読み直す
        mk.pop(m)
        if m not in want:
            want.append(m)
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
                fresh[m] = {"loan": word_addr(r[0:32]), "coll": word_addr(r[32:64]), "oracle": word_addr(r[64:96]), "irm": word_addr(r[96:128]), "lltv": word_int(r, 4)}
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
    RAW.clear()
    for (k, m, user), (ok, r) in zip(rows, rets):
        if not ok or len(r) < 96:
            continue
        RAW[k] = (word_int(r, 1), word_int(r, 2))
        total, tshares, price = live[m]
        debt = debt_of(word_int(r, 1), total, tshares) if word_int(r, 1) else 0
        units = debt / 10 ** markets[m]["dec"]
        if debt <= 0 or units < (MIN_DEBT_USD if markets[m]["loan"] in STABLE_DEC else 0):
            hfs[k] = [99.0, 0.0, 0]
            continue
        priced = 1 if markets[m]["loan"] in STABLE_DEC else 0
        coll, lltv = word_int(r, 2), markets[m]["lltv"]
        hf = round(min(hf_of(coll, price, lltv, debt), 99.0), 5)
        # 12-27：割れたかどうかは、丸めた hf でなく整数の上限と借金で決める（前は 0.999999 が 1.0 に丸まって漏れた）。表示の hf も 1 をまたがない値にそろえる
        hf = min(hf, 0.99999) if debt > coll * price // ORACLE_SCALE * lltv // WAD else max(hf, 1.0)
        hfs[k] = [hf, round(units, 2), priced]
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


RAW = {}   # その回に読んだ {key: (借りの持分, 担保)}。試算の大きさを決めるのに使う（state には残さない）


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


def liq_data(mp, user, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(mp), user, seized, shares, [tuple(h) for h in route], min_profit])


def dry_override():
    """仮の番地に本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + addr_word(DRY_OWNER).hex(), slot(1): "0x" + addr_word(MORPHO).hex()}}}


def try_sim(mp, user, seized, shares, route, kinds):
    """→ 残り（貸す通貨の最小単位）。契約・Morpho の取り消しは None（理由を kinds に数える）。中継の失敗はそのまま上げる。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(mp, user, seized, shares, route, 1).hex(), "gas": hex(SIM_GAS)}
    try:
        return int(rpc("eth_call", [tx, PIN["block"], dry_override()]), 16)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        k = REVERTS.get(e.data[:10], "sim_healthy" if "healthy" in str(e) or "6865616c746879" in e.data else "sim_revert_protocol")
        kinds[k] = kinds.get(k, 0) + 1
        return None


def best_size(mp, user, shares, coll, route, kinds):
    """返済を大きい方から試す（全部 → 1/2 → …）。→ (残り, seized, shares, 試した回数) か None。
    通った後で残りが減ったら止める。全部が取り消しで担保が足りない人のために、最後に「担保を全部取る」形も 1 回試す。"""
    best, n = None, 0
    for d in PARTS:
        sh = shares // d
        if sh <= 0:
            break
        n += 1
        profit = try_sim(mp, user, 0, sh, route, kinds)
        if profit is None:
            if best:
                break
            continue
        if best and profit <= best[0]:
            break
        best = (profit, 0, sh)
        if d == 1:
            break                  # 全部返して通るなら、それより小さい形は残りも小さい
    if best is None and coll > 0:
        n += 1
        profit = try_sim(mp, user, coll, 0, route, kinds)
        if profit is not None:
            best = (profit, coll, 0)
    return best + (n,) if best else None


def mon_usd():
    """MON の値段（ドル）。WMON/USDC のプールの slot0（token0 = WMON 18 桁・token1 = USDC 6 桁）。ガス代を数えるためだけに使う。"""
    sq = word_int(call(MON_POOL, S_SLOT0), 0)
    return sq * sq * 10 ** 12 / 2 ** 192


def evaluate(state, res, row, k, mkt, head, now):
    """割れた借り手 1 人を試算する。row（candidates の 1 行）に結果を書く。"""
    mid, user = k.split("|")
    route = ROUTES.get(mkt["coll"]) if mkt["loan"] == USDC else None
    raw = RAW.get(k)
    if not route:
        row["result"] = "open_unpriced"     # 売る道の無い市場：数えるだけ（純益は未確認）
        return fail(res, "no_route")
    if not raw:
        row["result"] = "unread"            # 12-27：この回は市場・値段・残高が読めなかった人（hf は前の回の値）。道が無いのとは分けて数える
        return fail(res, "price_unreliable")
    mp = (mkt["loan"], mkt["coll"], mkt["oracle"], mkt["irm"], mkt["lltv"])
    kinds = {}
    best = best_size(mp, user, raw[0], raw[1], route, kinds)
    if not best:
        row["result"] = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
        return fail(res, row["result"])
    profit, seized, shares, row["sims"] = best
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(mp, user, seized, shares, route, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, PIN["block"], dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gas_price, usd = int(rpc("eth_gasPrice", []), 16), mon_usd()
    if gas_price <= 0 or usd <= 0:          # 12-27：ガス代が分からない回を、費用 0 の黒字にしない
        row["result"] = "price_unreliable"
        return fail(res, "price_unreliable")
    cost = gas * gas_price / WAD * usd
    net = profit / 1e6 - cost
    row.update({"result": "sim_ok", "profit": profit, "gas": gas, "gas_usd": round(cost, 6), "net_usd": round(net, 5),
                "part": round(shares / raw[0], 3) if shares else 0})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] = res.get("sim_positive_now", 0) + 1
    sent = state.setdefault("sent", {})
    last = sent.get(k)
    same = last and last["shares"] == raw[0] and last["coll"] == raw[1] and abs(profit - last["profit"]) * 5 <= last["profit"] and now - last["t"] < RESEND_SEC
    if not same:
        sent[k] = {"shares": raw[0], "coll": raw[1], "profit": profit, "t": int(now)}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": "Monad の Morpho の清算 %s 純益 %.3f ドル" % (user[:10], net),
                                              "data": "0x" + liq_data(mp, user, seized, shares, route, min_profit_for(profit, int(cost * 1e6))).hex()})
    ep = state.setdefault("episodes", {}).get(k)
    if ep is not None and not ep.get("pos"):      # 同じ機会は 1 回だけ数える
        ep["pos"], ep["net_usd"] = 1, round(net, 5)
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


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
        state.get("sent", {}).pop(k, None)
    cands, slots = [], {True: 0, False: 0}
    for k, usd, hf in bad:
        if k not in eps:    # 同じ借り手の同じ機会は 1 回だけ数える
            eps[k] = {"block": head, "t": int(t0)}
            res["opportunities"] += 1
        row = {"user": k.split("|")[1], "market": k[:10], "hf": hf, "debt_usd": usd, "block": head, "result": "open_unpriced"}
        cands.append(row)
        mkt = markets.get(k.split("|")[0], {})
        # 12-27：試算の枠は、売る道があって今回の残高も読めた人だけで数える（前は道の無い大口 4 人で埋まり、その下の試せる人が試されなかった）
        can = mkt.get("loan") == USDC and mkt.get("coll") in ROUTES and k in RAW
        slots[can] += 1
        if slots[can] <= MAX_CANDIDATES and time.time() < deadline + 10 and "irm" in mkt:
            try:
                evaluate(state, res, row, k, mkt, head, t0)
            except Exception as e:  # noqa: BLE001
                row["result"] = "sim_rpc_failed"
                fail(res, rpc_kind(e), "sim:" + str(e)[:120])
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
        "unhealthy": len(bad), "open_episodes": len(eps), "candidates": sorted(cands, key=lambda c: c["result"] == "open_unpriced")[:5],     # 試した人を先に出す
        "scan": {k: sc.get(k) for k in ("fwd", "back", "back_floor", "refused", "jumped", "old_liqs")},
        "fwd_lag": max(0, head - LOG_LAG - sc.get("fwd", head)), "back_done": sc.get("fwd", 0) - sc.get("back", 0),
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:], "seen_liqs": state.get("seen_liqs", [])[-5:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5], "earner_seen": by.get(EARNER, 0),
        "sim_positive_now": res.get("sim_positive_now", 0),
        "debt_seen_ratio": round(state.get("debt_usd_seen", 0.0) / max(1.0, sum(v for m, v in md.items() if m in markets and markets[m]["loan"] in STABLE_DEC)), 4),
        "net": "WMON・WETH・WBTC の市場は試算（残り − ガス代）。ほかの市場は未確認", "sec": round(time.time() - t0, 2),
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


# live/Contract.sol（MorphoLiquidator、solc 0.8.24・optimize 200）の実行コード。試算のとき仮の番地に置く。テストがソースと同じことを確かめる
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063b8dde51b146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b610077610072366004610eda565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b6366004610f04565b610147565b60405190815260200161009f565b6100776100d7366004611000565b6104f8565b60015461008b906001600160a01b031681565b6100776100fd366004611048565b6106c8565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b031683610748565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610215576101c86020890189611097565b6001600160a01b031684846101de6001826110cd565b8181106101ed576101ed6110e6565b90506060020160400160208101906102059190611097565b6001600160a01b03161415610247565b6102226020890189611097565b6001600160a01b031661023b60408a0160208b01611097565b6001600160a01b031614155b156102655760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61027860208a018a611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e091906110fa565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103086040850160208601611097565b8b8b60405160200161031c93929190611126565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161034b9594939291906111f7565b60408051808303815f875af1158015610366573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038a919061129a565b505f905061039b60208b018b611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156103df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061040391906110fa565b9050818111610412575f61041c565b61041c82826110cd565b92508383101561044e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104795761047961046860208c018c611097565b5f546001600160a01b031683610748565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104b160208d018d611097565b6104c160408e0160208f01611097565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105155750600254600114155b1561053357604051630d84beff60e31b815260040160405180910390fd5b5f806105418385018561132a565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae91906110fa565b9050825f5b8351811015610610576105e08482815181106105d1576105d16110e6565b6020026020010151868561082d565b92508381815181106105f4576105f46110e6565b60209081029190910101516040015194508491506001016105b3565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610655573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067991906110fa565b9050878110156106a65760405163ba0e3cc360e01b81526004810182905260248101899052604401610445565b6001546106be9083906001600160a01b03168a610d10565b5050505050505050565b6003546001600160a01b0316331415806106eb57506003546001600160a01b0316155b806106f95750600254600114155b1561071757604051630d84beff60e31b815260040160405180910390fd5b5f8085136107255783610727565b845b600454909150610741906001600160a01b03163383610748565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107a39190611425565b5f604051808303815f865af19150503d805f81146107dc576040519150601f19603f3d011682016040523d82523d5f602084013e6107e1565b606091505b509150915081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b155b1561074157604051631fa04fcd60e11b815260040160405180910390fd5b5f8115806108505750826001600160a01b031684604001516001600160a01b0316145b1561086e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108da91906110fa565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a16578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb08308387816109615773fffd8963efd1fc6a506488495d951d5263988d25610968565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f3919061129a565b5050600380546001600160a01b0319908116909155600480549091169055610c90565b856020015160ff16600103610a9f5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a74573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9891906110fa565b9250610bf8565b856020015160ff16600203610ae6578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a59565b856020015160ff16600303610bdf575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b5a9190611475565b50915091505f8084610b7f57826001600160701b0316846001600160701b0316610b94565b836001600160701b0316836001600160701b03165b90925090505f610ba6896103e56114c1565b905080610bb5846103e86114c1565b610bbf91906114d8565b610bc983836114c1565b610bd391906114eb565b97505050505050610bf8565b60405163c4c321d160e01b815260040160405180910390fd5b610c0685875f015186610748565b5f8082610c1457845f610c17565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c77575f80fd5b505af1158015610c89573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cd8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfc91906110fa565b610d0691906110cd565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d6991611425565b5f604051808303815f865af19150503d805f8114610da2576040519150601f19603f3d011682016040523d82523d5f602084013e610da7565b606091505b5091509150811580610dd55750805115801590610dd5575080806020019051810190610dd39190611440565b155b15610df357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e01575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e589190611425565b5f604051808303815f865af19150503d805f8114610e91576040519150601f19603f3d011682016040523d82523d5f602084013e610e96565b606091505b50909250905081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b6001600160a01b0381168114610ed7575f80fd5b50565b5f8060408385031215610eeb575f80fd5b8235610ef681610ec3565b946020939093013593505050565b5f805f805f805f878903610140811215610f1c575f80fd5b60a0811215610f29575f80fd5b5087965060a0880135610f3b81610ec3565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115610f66575f80fd5b818a0191508a601f830112610f79575f80fd5b813581811115610f87575f80fd5b8b6020606083028501011115610f9b575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f8083601f840112610fcb575f80fd5b50813567ffffffffffffffff811115610fe2575f80fd5b602083019150836020828501011115610ff9575f80fd5b9250929050565b5f805f60408486031215611012575f80fd5b83359250602084013567ffffffffffffffff81111561102f575f80fd5b61103b86828701610fbb565b9497909650939450505050565b5f805f806060858703121561105b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561107f575f80fd5b61108b87828801610fbb565b95989497509550505050565b5f602082840312156110a7575f80fd5b81356110b281610ec3565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110e0576110e06110b9565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561110a575f80fd5b5051919050565b803560ff81168114611121575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b8981101561119a57813561116181610ec3565b8516835260ff611172838601611111565b16848401528682013561118481610ec3565b851683880152918501919085019060010161114e565b50909a9950505050505050505050565b5f5b838110156111c45781810151838201526020016111ac565b50505f910152565b5f81518084526111e38160208601602086016111aa565b601f01601f19169290920160200192915050565b5f610120873561120681610ec3565b6001600160a01b03908116845260208901359061122282610ec3565b908116602085015260408901359061123982610ec3565b908116604085015260608901359061125082610ec3565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e08401528061010084015261128e818401856111cc565b98975050505050505050565b5f80604083850312156112ab575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156112f3576112f36112bc565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611322576113226112bc565b604052919050565b5f80604080848603121561133c575f80fd5b833561134781610ec3565b925060208481013567ffffffffffffffff80821115611364575f80fd5b818701915087601f830112611377575f80fd5b813581811115611389576113896112bc565b611397848260051b016112f9565b8181528481019250606091820284018501918a8311156113b5575f80fd5b938501935b828510156114145780858c0312156113d0575f80fd5b6113d86112d0565b85356113e381610ec3565b81526113f0868801611111565b878201528786013561140181610ec3565b81890152845293840193928501926113ba565b508096505050505050509250929050565b5f82516114368184602087016111aa565b9190910192915050565b5f60208284031215611450575f80fd5b815180151581146110b2575f80fd5b80516001600160701b0381168114611121575f80fd5b5f805f60608486031215611487575f80fd5b6114908461145f565b925061149e6020850161145f565b9150604084015163ffffffff811681146114b6575f80fd5b809150509250925092565b80820281158282048414176110e0576110e06110b9565b808201808211156110e0576110e06110b9565b5f8261150557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220900aea9ad1a7b686b2de1b7bf6e9dcf2c67f5b38680bb0adda9f65a1a2b0b9ac64736f6c63430008180033"
