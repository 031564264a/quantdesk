"""fb_liq_crvusd_mint_eth：Ethereum の crvUSD の発行市場（工場 ControllerFactory、9 市場）の清算を見張り、割れた時に「いくら取れて、勝者はいくら払ったか」を数字で残す。paper のみ。

作り手：builder-fable-pc（Claude Fable 5.2、2026-12-25）。実資金なし・送信なし・鍵なし。本番用の契約は付けていない（下の「正直な限界」）。
まねた相手（notes/earners/2026-12-25-ethereum-crvusd-mint-near-zero-health.md・notes/earners/2026-12-22-ethereum-llamalend-liq-0x5aca530c.md）：
  0x5aca530c36b8f4605786c485796e80a66ef42830 → 契約 0x54579aec48060bfb66646fa5182b0c69bc83f38d：
    0x279ad3c7b98436e469111e757a447580cca302493762f7571d96bc7fdc74cd6a（ブロック 26,659,111・位置 0。担保 226,375 CRV ＋ 21,670 crvUSD を受け取り 41,711 crvUSD を返済。
    ほどいた 6.556 ETH のうち 6.30 ETH を作り手が提案者へ払い、送り主の残りは +0.00007 ETH）。
  0xf2f039a3… → 契約 0x92f10e5c…：12-05 の値下がりの日に元手なしで閉じた 2 件（ブロック 26,558,465・26,564,573。取引の番号はノートに先頭 10 桁だけ）。
  関数：Controller.liquidate(user, min_x)（0xbcbaf487）。開いた印は health(user, true) < 0。清算の印は Liquidate(address indexed liquidator, address indexed user, uint256, uint256, uint256)。
純益は未確認：この単位は本番と同じ取引を試算していない（契約が無い）。出すのは売り場の見積もり（eth_call）からの計算で、positive・est_net_usd には数えない（quote_* に別に出す）。
期待値：ふだんは 0。線のそばの大口 6 口（借金の合計 約 525 万 crvUSD）が割れた時、見積もりの差し引きは 1 口 約 2.6 万〜27.7 万ドル（ノートの「今の値での 担保＋crvUSD − 借金」）。
  ただし取り合いは「利益から作り手に払う額の競り」で、測れた 2 件ではほぼ全額が支払いに消えている（残り 0.001%）。取れる見込みはごく低い。
  この単位の目的は、割れた時の「見積もりの取り分・勝者の順番・作り手が提案者に払った額」を並べて残すこと。
うまくいっている印：watched が 約 100 以上（12-25：110 人・借金の合計 約 2,011 万 crvUSD）、lowest に health が毎回出る、errors が 0。割れた時に candidates に quote_net_crvusd と open が出て、取られた後 gone に taker・tx_index・builder_paid_eth が入る。
だめな印：watched が 0・lowest が空（工場か Controller が読めない）。broken_now が 1 以上なのに candidates の result が not_sellable・quote_failed ばかり。gone の kind が unknown ばかり（ログが読めていない）。
待っている出来事：大口の health(user, true) が 0 を割る（値段が帯に入って AMM の中の売り買いで損が積もる時。値段だけからは時刻を計算できない）。
  最後に起きた日時とブロック：12-05 の値下がり、ブロック 26,558,465〜26,564,573（他人による清算 67 件・取り手 8 者以上）。次に起きうる時刻：不定（sfrxETH の 0xf20317d9… は health 0.13%、係の値段が今より 約 6% 下の 1,690 で帯に入る）。
一度きり：いいえ（借り手は 約 380 人。値下がりのたびに起きる）。
正直な限界：
  - 見積もりは「担保を Uniswap v3（sfrxETH は redeem → Curve の frxETH/WETH）で USDC に売り、Curve の crvUSD/USDC で crvUSD に戻す」道の eth_call の答え。フラッシュの手数料は 0 と置く。ガスは GAS_EST の仮の数字。
  - 見るのは 30 秒おき。相手は割れたブロックの先頭で取るので、割れたのを見る前に取られる（lost_race）のが普通の見込み。
  - tBTC は売り場が浅い（12-25：6.18 tBTC は 301,714 USDC＝係の値段の 98.8% で売れるが、23.97 tBTC は 399,087 USDC＝33.7%。Curve の crvUSD/tBTC/wstETH でも 24 tBTC は 433,516 crvUSD）。売り値が係の値段の 9 割に届かない担保は not_sellable とし、機会に数えない。
  - 借金 1 万 crvUSD 未満の人は見ない（health<0 の端数の人が 66 人・借金の合計 約 57 crvUSD いる）。LBTC の市場は売り道を持たない（借金 1 crvUSD）。
  - 本番用：共有の実行契約で「USDC を借りる → crvUSD に替える → liquidate → 担保を売る → 返す」は組めそうだが、流して確かめていないので付けていない（notes/fb/2026-12-25-1650-fb_liq_crvusd_mint_eth.md）。
やること（30 秒ごと。呼び出しはふだん 2 本、名簿の読み直しの回は 約 10 本）：
  1. 30 分に 1 回、工場の全市場の借り手（loans(i)）と借金を読み、借金 1 万 crvUSD 以上の人の health(user, true) を読む（名簿）。
  2. 毎回、health が 5% 未満の人（多くて 40 人）の health・借金・user_state・tokens_to_liquidate を 1 本で読む。
  3. health < 0 の人が出たら、受け取る担保の売り値を見積もり、「crvUSD に戻した額 ＋ AMM の中の crvUSD − 借金」を出す。liquidate が開いているか（"Not enough rekt" でないか）も 1 回読む。
  4. 見ていた人の借金が消えたら、Liquidate の印から取った取引のブロック・順番・取り手を読み、そのブロックの最後の取引で作り手が提案者に払った額を読む。won_race / lost_race / unknown を付ける。
割り込みはしない。未確定の取引は見ない。清算は公開の関数で、値段や他人の取引に触らない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_crvusd_mint_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

# 12-25 に公開 RPC（tools/rpc_quick.py）で確かめた番地。工場の n_collaterals()＝9・stablecoin()＝CRVUSD、各 Controller の amm()・collateral_token() が工場の表と合う
FACTORY = "0xc9332fdcb1c491dcc683bae86fe3cb70360738bc"
CRVUSD = "0xf939e0a03fb07f59a73314e73794be0e57ac1b4e"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
TBTC = "0x18084fba666a33d37592fa2633fd49a74dd93a88"
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
WEETH = "0xcd5fe23c85820f7b72d0926fc9b05b43e359b7ee"
SFRXETH = "0xac3e018457b222d93114458476f3e3416abbe38f"      # ERC4626。asset()＝frxETH 0x5e8422…。previewRedeem(178 枚)＝209.68 frxETH
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"       # Uniswap v3 QuoterV2。quoteExactInput(bytes,uint256)
CURVE_USDC = "0x4dece678ceceb27446b35c672dc7d61f30bad69e"   # Curve crvUSD/USDC。coins(0)＝USDC・coins(1)＝crvUSD。get_dy(0,1, 200 万 USDC)＝2,001,216 crvUSD
CURVE_FRX = "0x9c3b46c0ceb5b9e304fcd6d88fc50f7dd24b31bc"    # Curve WETH/frxETH。coins(0)＝WETH・coins(1)＝frxETH。get_dy(1,0, 180 frxETH)＝178.94 WETH
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MODEL = "0x5aca530c36b8f4605786c485796e80a66ef42830"        # まねた相手（送り主）
DRY_FROM = "0x00000000000000000000000000000000000fb0e3"     # eth_call の from に使うだけの番地（残高なし）
ZERO = "0x" + "0" * 40

# 担保 → (記号, 桁, USDC までの Uniswap v3 の道の案（トークン, 手数料, トークン…）)。sfrxETH は先に redeem → Curve で WETH にしてから WETH の道。
# 12-25 の見積もり：21 WBTC → 1,019,986 USDC（WETH 経由）・100 WETH → 157,048・100 wstETH → 196,481・3.56 cbBTC → 175,561（WBTC 経由）・50 weETH → 87,285
ROUTES = {
    WBTC: ("WBTC", 8, [(WBTC, 500, WETH, 500, USDC), (WBTC, 3000, USDC)]),
    WETH: ("WETH", 18, [(WETH, 500, USDC)]),
    WSTETH: ("wstETH", 18, [(WSTETH, 100, WETH, 500, USDC)]),
    TBTC: ("tBTC", 18, [(TBTC, 500, WBTC, 3000, USDC), (TBTC, 100, WBTC, 3000, USDC)]),
    CBBTC: ("cbBTC", 8, [(CBBTC, 100, WBTC, 3000, USDC), (CBBTC, 3000, USDC)]),
    WEETH: ("weETH", 18, [(WEETH, 100, WETH, 500, USDC)]),
    SFRXETH: ("sfrxETH", 18, [(WETH, 500, USDC)]),
}

E18 = 10 ** 18
MIN_DEBT = 10_000 * E18        # これより小さい借金の人は見ない
HOT_HEALTH = 5 * 10 ** 16      # health 5% 未満を毎回読む
HOT_MAX = 40
ROSTER_EVERY_SEC = 1800
MARKETS_EVERY_SEC = 86_400
CHUNK = 40                     # health をまとめて読む人数（1 人 約 20〜30 万ガス）
READ_GAS = 45_000_000
SIM_GAS = 3_000_000
GAS_EST = 1_200_000            # 仮の数字（相手の清算の取引は 約 60〜150 万ガス。自分の取引は流していない）
SELLABLE_MIN = 0.90            # 売り値 ÷ 係の値段がこれ未満の担保は機会に数えない
LOG_BACK = 400                 # 取った取引を探すブロックの幅の上限

SESSION = requests.Session()
_SEL = {}


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    if sig not in _SEL:
        _SEL[sig] = kec(sig.encode())[:4]
    return _SEL[sig]


S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_NCOLL, S_CTRL, S_AMM, S_COLL = sel("n_collaterals()"), sel("controllers(uint256)"), sel("amms(uint256)"), sel("collaterals(uint256)")
S_NLOANS, S_LOANS, S_DEBT = sel("n_loans()"), sel("loans(uint256)"), sel("debt(address)")
S_HEALTH, S_STATE, S_TTL = sel("health(address,bool)"), sel("user_state(address)"), sel("tokens_to_liquidate(address)")   # 0x8908ea82・0xec74d0a8・0x1b25cdaf
S_LIQ = sel("liquidate(address,uint256)")                                                                                 # 0xbcbaf487
S_ORACLE = sel("price_oracle()")
S_QUOTE, S_GETDY, S_PREVIEW = sel("quoteExactInput(bytes,uint256)"), sel("get_dy(int128,int128,uint256)"), sel("previewRedeem(uint256)")
T_LIQUIDATE = "0x" + kec(b"Liquidate(address,address,uint256,uint256,uint256)").hex()   # 0x642dd4d3…（12-05 の印 84 件と同じ番号）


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


def rpc(method, params, timeout=25):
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


def read_many(calls):
    """まとめて読む。→ [bytes か None]"""
    if not calls:
        return []
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(READ_GAS)}, "latest"])
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def word_sint(b, i=0):
    v = word_int(b, i)
    return v - (1 << 256) if v >> 255 else v


def word_addr(b, i=0):
    return "0x" + bytes(b)[32 * i + 12:32 * i + 32].hex()


def u256(v):
    return encode(["uint256"], [v])


def addr_arg(a):
    return encode(["address"], [a])


def rpc_kind(e):
    m = str(e).lower()
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def v3_path(hops):
    """(トークン, 手数料, トークン, …) → Uniswap v3 の道のバイト列。"""
    b = b""
    for x in hops:
        b += bytes.fromhex(x[2:]) if isinstance(x, str) else int(x).to_bytes(3, "big")
    return b


def quote_call(hops, amount):
    return (QUOTER, S_QUOTE + encode(["bytes", "uint256"], [v3_path(hops), amount]))


def getdy_call(pool, i, j, amount):
    return (pool, S_GETDY + encode(["int128", "int128", "uint256"], [i, j, amount]))


def quote_profit(crv_out, stable, debt):
    """清算の差し引き（crvUSD、18 桁）：担保を売って戻した crvUSD ＋ AMM の中の crvUSD − 借金。フラッシュの手数料とガスは含まない。"""
    return crv_out + stable - debt


def sell_ratio(usdc_out, coll, dec, oracle):
    """売り値 ÷ 係の値段（1 に近いほど売り場が深い）。"""
    worth = coll * oracle / 10 ** dec / E18
    return usdc_out / 1e6 / worth if worth > 0 else 0.0


def view(key, e):
    mi, user = key.split(":")
    return {"market": int(mi), "user": user, "health_pct": round(e["h"] / 1e16, 4), "debt": round(e["d"] / E18, 2)}


def judge_kind(w, log):
    """消えた人の判定。log：Liquidate の印（無ければ None）。
    印が無い・本人が閉じた → unknown。他人が取った：その前のブロックで見積もりのプラスを見ていた → won_race、そうでなければ lost_race。"""
    if not log or log["liquidator"] == log["user"]:
        return "unknown"
    return "won_race" if w.get("quote_positive_block") and w["quote_positive_block"] < log["block"] else "lost_race"


# ---------- 読む ----------

def read_markets():
    """工場の全市場 → [{i, controller, amm, collateral}]。読めなければ None。"""
    r = read_many([(FACTORY, S_NCOLL)])
    if not r or r[0] is None:
        return None
    n = min(word_int(r[0]), 40)
    q = read_many([(FACTORY, s + u256(i)) for i in range(n) for s in (S_CTRL, S_AMM, S_COLL)])
    out = []
    for i in range(n):
        c, a, t = q[3 * i:3 * i + 3]
        if c is None or a is None or t is None:
            continue
        out.append({"i": i, "controller": word_addr(c), "amm": word_addr(a), "collateral": word_addr(t)})
    return out


def read_roster(markets):
    """全市場の借り手を読み、借金 MIN_DEBT 以上の人の health を読む。→ ({"市場:人": {h, d}}, 全員の数)。"""
    r = read_many([(m["controller"], S_NLOANS) for m in markets])
    q, owner = [], []
    for m, x in zip(markets, r):
        for j in range(min(word_int(x) if x else 0, 400)):
            q.append((m["controller"], S_LOANS + u256(j)))
            owner.append(m)
    users = []
    for k in range(0, len(q), 400):
        for m, x in zip(owner[k:k + 400], read_many(q[k:k + 400])):
            if x is not None and word_addr(x) != ZERO:
                users.append((m, word_addr(x)))
    debts = []
    for k in range(0, len(users), 400):
        debts += read_many([(m["controller"], S_DEBT + addr_arg(a)) for m, a in users[k:k + 400]])
    big = [(m, a, word_int(d)) for (m, a), d in zip(users, debts) if d is not None and word_int(d) >= MIN_DEBT]
    roster = {}
    for k in range(0, len(big), CHUNK):
        part = big[k:k + CHUNK]
        hs = read_many([(m["controller"], S_HEALTH + encode(["address", "bool"], [a, True])) for m, a, _ in part])
        for (m, a, d), h in zip(part, hs):
            if h is not None:
                roster[f"{m['i']}:{a}"] = {"h": word_sint(h), "d": d}
    return roster, len(users)


def read_hot(markets, keys):
    """見張る人の health・借金・user_state・払う crvUSD。→ {key: {h, d, coll, stable, ttl}}（読めない人は入らない）。"""
    by_i = {m["i"]: m for m in markets}
    calls = []
    for key in keys:
        mi, a = key.split(":")
        c = by_i[int(mi)]["controller"]
        calls += [(c, S_HEALTH + encode(["address", "bool"], [a, True])), (c, S_DEBT + addr_arg(a)), (c, S_STATE + addr_arg(a)), (c, S_TTL + addr_arg(a))]
    r = read_many(calls)
    out = {}
    for n, key in enumerate(keys):
        h, d, st, ttl = r[4 * n:4 * n + 4]
        if d is None:
            continue
        debt = word_int(d)
        if debt == 0:
            out[key] = {"h": 0, "d": 0, "coll": 0, "stable": 0, "ttl": 0}
        elif h is not None and st is not None and len(st) >= 128:
            # user_state：(担保, AMM の中の crvUSD, 借金, 帯の数)
            out[key] = {"h": word_sint(h), "d": debt, "coll": word_int(st, 0), "stable": word_int(st, 1), "ttl": word_int(ttl) if ttl else None}
    return out


def quote_sale(m, coll):
    """担保 coll を売って戻る crvUSD の見積もり。→ {usdc, crv, oracle, ratio, eth_usd} か None（道が無い・読めない）。"""
    route = ROUTES.get(m["collateral"])
    if not route or coll <= 0:
        return None
    _, dec, paths = route
    amount = coll
    if m["collateral"] == SFRXETH:      # redeem → frxETH → Curve で WETH
        r = read_many([(SFRXETH, S_PREVIEW + u256(coll))])
        if not r or r[0] is None:
            return None
        r = read_many([getdy_call(CURVE_FRX, 1, 0, word_int(r[0]))])
        if not r or r[0] is None:
            return None
        amount = word_int(r[0])
    r = read_many([quote_call(p, amount) for p in paths] + [quote_call((WETH, 500, USDC), E18), (m["amm"], S_ORACLE)])
    outs = [word_int(x) for x in r[:len(paths)] if x is not None]
    if not outs or r[-1] is None:
        return None
    usdc = max(outs)
    c = read_many([getdy_call(CURVE_USDC, 0, 1, usdc)])
    if not c or c[0] is None:
        return None
    oracle = word_int(r[-1])
    return {"usdc": usdc, "crv": word_int(c[0]), "oracle": oracle, "ratio": sell_ratio(usdc, coll, dec, oracle),
            "eth_usd": word_int(r[-2]) / 1e6 if r[-2] is not None else 0.0}


def liquidate_open(m, user):
    """liquidate(user, 0) を残高の無い番地から試す。"Not enough rekt" なら閉じている。それ以外の取り消し（crvUSD を払えない）は開いている印。"""
    try:
        rpc("eth_call", [{"from": DRY_FROM, "to": m["controller"], "data": "0x" + (S_LIQ + encode(["address", "uint256"], [user, 0])).hex(), "gas": hex(SIM_GAS)}, "latest"])
        return "ok"
    except RpcError as e:
        d, msg = e.data, str(e)
        if d[:10] == "0x08c379a0":
            try:
                msg = decode(["string"], bytes.fromhex(d[10:]))[0]
            except Exception:  # noqa: BLE001
                pass
        if "rekt" in msg.lower():
            return "closed"
        return "open" if ("revert" in msg.lower() or d or e.err.get("code") == 3) else "unread"
    except Exception:  # noqa: BLE001
        return "unread"


def read_taker(m, user, from_block, to_block):
    """この人の Liquidate の印を探し、取った取引とブロックの中身を読む。→ 記録か None（印が無い）。"""
    topic_user = "0x" + "0" * 24 + user[2:]
    logs = rpc("eth_getLogs", [{"address": m["controller"], "topics": [T_LIQUIDATE, None, topic_user],
                                "fromBlock": hex(max(0, from_block)), "toBlock": hex(to_block)}])
    if not logs:
        return None
    lg = logs[-1]
    data = bytes.fromhex(lg["data"][2:])
    out = {"liquidator": "0x" + lg["topics"][1][-40:], "user": user, "block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"],
           "tx_index": int(lg.get("transactionIndex", "0x0"), 16), "collateral_received": word_int(data, 0), "stablecoin_received": word_int(data, 1),
           "debt": round(word_int(data, 2) / E18, 2)}
    try:
        blk = rpc("eth_getBlockByNumber", [lg["blockNumber"], True])
        txs = blk.get("transactions") or []
        mine = next((t for t in txs if t.get("hash") == lg["transactionHash"]), None)
        if mine:
            out.update({"sender": mine.get("from"), "to": mine.get("to")})
        out["block_txs"] = len(txs)
        # 作り手 → 提案者の支払い：ブロックの最後の取引が作り手（miner）からの送金なら、その額
        last = txs[-1] if txs else None
        paid = int(last["value"], 16) if last and (last.get("from") or "").lower() == (blk.get("miner") or "").lower() else 0
        out.update({"builder": blk.get("miner"), "builder_paid_eth": round(paid / E18, 6)})
    except Exception as e:  # noqa: BLE001
        out["block_unread"] = str(e)[:80]
    return out


def judge_gone(state, markets, now_hot, head, res):
    """見ていた人の借金が消えた：印を読んで won_race / lost_race / unknown を付ける。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    by_i = {m["i"]: m for m in markets}
    for key, w in list(state.get("watch", {}).items()):
        cur = now_hot.get(key)
        if cur is None or cur["d"] > 0:
            continue
        mi, user = key.split(":")
        log = None
        try:
            log = read_taker(by_i[int(mi)], user, max(w.get("last_block", head) - 1, head - LOG_BACK), head)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "getLogs: " + str(e)[:100])
        kind = judge_kind(w, log)
        cum[kind] += 1
        if kind == "lost_race":
            fail(res, "race_lost")
        row = {"market": int(mi), "user": user, "kind": kind, "seen_block": w.get("last_block"), "broken_block": w.get("broken_block"),
               "quote_positive_block": w.get("quote_positive_block"), "our_quote_net_crvusd": w.get("quote_net_crvusd"), "last_health_pct": w.get("health_pct")}
        if log:
            row.update({k: log[k] for k in log if k != "user"})
            row["collateral_received"] = str(log["collateral_received"])
            row["stablecoin_received"] = str(log["stablecoin_received"])
        state["gone"] = (state.get("gone") or [])[-19:] + [row]
        state["watch"].pop(key)
        state.get("roster", {}).pop(key, None)


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "broken_now": 0, "quote_positive_now": 0})
    if not state.get("markets") or t0 - state.get("markets_t", 0) >= MARKETS_EVERY_SEC:
        mk = read_markets()
        if not mk:
            fail(res, "no_opportunity", "工場が読めない")
            return
        state["markets"], state["markets_t"] = mk, t0
    markets = state["markets"]
    if "roster" not in state or t0 - state.get("roster_t", 0) >= ROSTER_EVERY_SEC:
        state["roster"], state["n_borrowers"] = read_roster(markets)
        state["roster_t"] = t0
    roster = state["roster"]
    watch = state.setdefault("watch", {})
    hot_keys = sorted((k for k, e in roster.items() if e["h"] < HOT_HEALTH or k in watch), key=lambda k: roster[k]["h"])[:HOT_MAX]
    hot = read_hot(markets, hot_keys)
    for key, cur in hot.items():
        if cur["d"] > 0:
            roster[key] = {"h": cur["h"], "d": cur["d"]}
    judge_gone(state, markets, hot, head, res)
    live_keys = [k for k in hot_keys if k in hot and hot[k]["d"] > 0]
    for key in live_keys:
        w = watch.setdefault(key, {"first_block": head})
        w.update({"last_block": head, "health_pct": round(hot[key]["h"] / 1e16, 4)})
    ranked = sorted(roster.items(), key=lambda kv: kv[1]["h"])
    res.update({"watched": len(roster), "borrowers": state.get("n_borrowers"), "hot": len(live_keys), "markets": len(markets),
                "lowest": [view(k, e) for k, e in ranked[:6]], "watched_debt": round(sum(e["d"] for e in roster.values()) / E18),
                "race_cum": state.get("race_cum"), "gone": (state.get("gone") or [])[-3:]})
    broken = [k for k in live_keys if hot[k]["h"] < 0]
    res["broken_now"] = len(broken)
    if not broken:
        fail(res, "no_opportunity")
        res["sec"] = round(time.time() - t0, 2)
        return
    by_i = {m["i"]: m for m in markets}
    gas_price = None
    for key in broken:
        mi, user = key.split(":")
        m, cur, w = by_i[int(mi)], hot[key], watch[key]
        new = "broken_block" not in w
        w.setdefault("broken_block", head)
        row = {"market": int(mi), "user": user, "health_pct": round(cur["h"] / 1e16, 4), "debt": round(cur["d"] / E18, 2),
               "stable_in_amm": round(cur["stable"] / E18, 2), "pay_crvusd": round(cur["ttl"] / E18, 2) if cur["ttl"] is not None else None}
        res.setdefault("candidates", []).append(row)
        try:
            q = quote_sale(m, cur["coll"])
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "quote: " + str(e)[:100])
            row["result"] = "quote_failed"
            continue
        if q is None:
            row["result"] = "quote_failed"
            fail(res, "sim_revert_route", "売りの見積もりが読めない " + ROUTES.get(m["collateral"], ("?",))[0])
            continue
        row.update({"sell_usdc": round(q["usdc"] / 1e6, 2), "sell_ratio": round(q["ratio"], 4)})
        if q["ratio"] < SELLABLE_MIN:
            row["result"] = "not_sellable"       # 売り場が浅い担保は機会に数えない
            fail(res, "sim_revert_swap", "売り値が係の値段の 9 割未満")
            continue
        if new:
            res["opportunities"] += 1
        if gas_price is None:
            try:
                gas_price = int(rpc("eth_gasPrice", []), 16)
            except Exception:  # noqa: BLE001
                gas_price = 0
        net = quote_profit(q["crv"], cur["stable"], cur["d"])
        gas_usd = GAS_EST * gas_price / E18 * q["eth_usd"]
        row.update({"result": "quoted", "quote_net_crvusd": round(net / E18, 2), "gas_usd_assumed": round(gas_usd, 4), "open": liquidate_open(m, user)})
        w["quote_net_crvusd"] = row["quote_net_crvusd"]
        if net / E18 - gas_usd <= 0:
            fail(res, "sim_negative")
            continue
        res["quote_positive_now"] += 1
        if not w.get("quote_positive_block"):
            # 見積もりのプラスを見たブロック（取り合いの判定に使う）。契約の試算ではないので positive・est_net_usd には数えない
            w["quote_positive_block"] = head
            state["quote_positive_cum"] = state.get("quote_positive_cum", 0) + 1
            state["quote_net_crvusd_cum"] = round(state.get("quote_net_crvusd_cum", 0.0) + net / E18, 2)
    res.update({"quote_positive_cum": state.get("quote_positive_cum", 0), "quote_net_crvusd_cum": state.get("quote_net_crvusd_cum", 0.0)})
    res["sec"] = round(time.time() - t0, 2)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:200])
    return res
