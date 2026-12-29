"""fb_keeper_cooler_eth：Olympus の古い Cooler（貸し手の契約 3 つ）の、期限切れの貸付の没収で呼んだ人に出る報酬。Ethereum。paper。

作り手：builder-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：期限を過ぎた貸付に claimDefaulted(address[] coolers, uint256[] loans)（0x6cab0074、誰でも呼べる規約どおりの関数）を呼ぶと、担保の gOHM は焼かれ、
  呼んだ人に「min(担保の 5%, 0.1 gOHM) × 期限からの時間 ÷ 7 日（7 日で頭打ち）」が届く。元手も値段の読み取りも要らない。gOHM は同じ取引で Uniswap v3 で WETH に替える。
まねた相手（調査役 scout、notes/earners/2026-12-23-ethereum-cooler-claimdefaulted.md）：
  0x665ef515：0x0e5c22f991da59f81af552815c0a4aa49522b444129d77bbe3b287852f2c797a（期限から 112.0 時間、0.0666 gOHM）、
    0x196fef905097e32374c8da9b3ced45773d4027ebd73018fe137255468f79f3f1（2 件まとめて、契約から）
  0xba0c027c：0x8faf55976c70051f79b8247f2cc56334b16b5f34c156b6f5a2f07c546dd629c8（2 件まとめて 0.0291 gOHM）
  0xd345ee37：0xf3efd65d387f236383b8728d276d73bd61aa0f255ae44e72004226fac237ec0b（0.0089 gOHM）
いつ取るか：早すぎると報酬が小さく、待ちすぎると先に取られる。過去 19 件の「取られるまでの時間」に当てはめて、
  「純益 20 ドル」か「その貸付の報酬の上限の 20%（期限から 33.6 時間）」の早い方にした（当てはめで 300 日 約 203 ドル・11 件。すぐ取る 0.5 ドルなら 約 8 ドル・16 件）。
  この契約を過去のブロックで動かすと、12 件で +213.59 ドル（ガスの後。notes/fb/2026-12-23-0905-fb_keeper_cooler_eth.md）。同じ記録から決めた値なので、先の見込みはこれより小さい。
やること：
  1. 初回だけ、工場 2 つの coolersFor から Cooler を全部読み、貸付の表（担保・期限・貸し手）を state に作る（何回かに分ける）。貸し手は 3 つとも新しい貸付を止めている。
  2. 表は 1 日 1 回読み直す（延長・返済）。期限の 10 分前からと期限の後は、その貸付だけ毎回読む。
  3. 取る時が来たら、本番と同じ取引を eth_call で試し、純益（WETH − ガス代）がプラスなら依頼（intents）を出す。
  4. 期限の後に消えた貸付は、だれがいつ取ったか（貸し手 → 相手の gOHM の Transfer）を記録し、先に依頼を出せていたかを数える。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_keeper_cooler_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

GOHM = "0x0ab87046fbb341d058f17cbc4c1133f25a20a52f"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
DAI = "0x6b175474e89094c44da98b954eedeac495271d0f"
USDS = "0xdc035d45d973e3ec169d2276ddab16f1e407384f"
LENDERS = ["0xd6a6e8d9e82534bd65821142fccd91ec9cf31880", "0xe6343ad0675c9b8d3f32679ae6adba0766a2ab4c", "0x1e094fe00e13fd06d64eea4fb3cd912893606fe0"]
SOURCES = [("0xde3e735d37a8498ad2f141f603a6d0f976a6f772", DAI), ("0x30ce56e80aa96ebba1e1a74bc5c0feb5b0db4216", DAI),
           ("0x30ce56e80aa96ebba1e1a74bc5c0feb5b0db4216", USDS)]     # (工場, 借りる通貨)。貸し手の factory() で確かめた
ROUTER = "0xe592427a0aece92de3edee1f18e0157c05861564"      # Uniswap v3 SwapRouter
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"      # Uniswap v3 QuoterV2
FEES = (3000, 10000)                                       # gOHM/WETH の売り場。12-23 に 0.1 gOHM で 0.3% は 0.2332、1% は 0.2365 WETH（0.05% は無い）
PRICE_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"  # Uniswap v3 USDC/WETH 0.05%（ドル換算だけ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"

MAX_REWARD, REWARD_PCT, FULL_SEC = 10 ** 17, 5, 7 * 86400  # 0.1 gOHM・担保の 5%・7 日で満額（契約の MAX_REWARD() と、過去の取引の額で確かめた）
MIN_COLL = 2 * 10 ** 16                                    # 担保 0.02 gOHM 未満は塵（報酬の上限が 約 3.6 ドル未満）なので表に入れない
WAIT_USD, WAIT_SHARE = 20.0, 0.2                           # 取る時：純益がこの額、または報酬の上限のこの割合に届いたとき
MIN_NET_USD = 0.5
GAS_FIXED, GAS_LOAN = 450_000, 90_000                      # 目安（12-23 の試算で要るガスの上限は 1 件 50〜55 万、2 件 55〜60 万。純益は eth_estimateGas で数える）
SIM_GAS = 6_000_000
MAX_LOANS = 8                                              # 1 取引にまとめる件数の上限
CHUNK, SCAN_CALLS = 150, 6                                 # 初回の読み取り：1 回の Multicall の件数・1 回の step の Multicall の数
REFRESH_SEC, RESCAN_SEC = 86400, 30 * 86400
NEAR_SEC = 600                                             # 期限のこの秒数前から毎回読む
RESEND_SEC = 600                                           # 同じ貸付の依頼を出し直す間隔（報酬は増え続けるので、額は毎回変わる）
REHEARSE_SEC = 6 * 3600
LOG_CHUNK, LOG_MAX = 900, 9                                # 取った相手を探すときのログの幅と回数
DRY_ADDR = "0x00000000000000000000000000000000000fb1d6"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e2"   # 仮の owner（eth_call の from に使うだけ）

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
S_CLAIM = sel("claim(address,address[],uint256[],uint24,uint256)")
S_COOLERS = sel("coolersFor(address,address,uint256)")
S_LOAN = sel("getLoan(uint256)")
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_SLOT0 = sel("slot0()")
REVERT_KIND = {
    "0x" + sel("NotExpired()").hex(): ("no_opportunity", "NotExpired"),
    "0x" + sel("NotLender()").hex(): ("no_opportunity", "NotLender"),      # 先に取られた・返された（貸付が消えている）
    "0x" + sel("NoReward()").hex(): ("no_opportunity", "NoReward"),
    "0x" + sel("NotEnough(uint256,uint256)").hex(): ("sim_negative", "NotEnough"),
    "0x" + sel("Leftover(uint256)").hex(): ("sim_revert_route", "Leftover"),
    "0x" + sel("UnknownLender()").hex(): ("sim_revert_route", "UnknownLender"),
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
    if "revert" in str(e).lower() or len(d) >= 10:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def jst(t):
    return time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(int(t) + 9 * 3600))


# ---------- 読む ----------

def eth_call(tx, at=None, override=None):
    """at（秒）があれば、ブロックの時刻だけをそこへ進めて試す。"""
    extra = [override or {}, {"time": hex(int(at))}] if at else ([override] if override else [])
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + extra, 30)[2:])


def multicall(calls):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], eth_call({"to": MULTICALL3, "data": "0x" + data.hex()}))[0]]


def parse_loan(b):
    """getLoan の答え（13 語）→ (担保, 期限, 貸し手)。8 語目＝担保、9 語目＝期限、10 語目＝貸し手。"""
    if len(b) < 13 * 32:
        return None
    w = [int.from_bytes(b[i * 32:i * 32 + 32], "big") for i in range(13)]
    return w[8], w[9], "0x%040x" % w[10]


def loan_calls(keys):
    return [(a, S_LOAN + encode(["uint256"], [i])) for a, i in keys]


def split_key(k):
    a, i = k.split(":")
    return a, int(i)


def eth_usd():
    p = int.from_bytes(eth_call({"to": PRICE_POOL, "data": "0x" + S_SLOT0.hex()})[:32], "big")
    p = 1e12 / (p / 2 ** 96) ** 2 if p else 0.0
    return p if 100 < p < 100_000 else 0.0


def quote(amount):
    """gOHM を売ったときの WETH と、いちばん多い売り場の手数料。→ (WETH, fee)"""
    calls = [(QUOTER, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(GOHM, WETH, amount, f, 0)])) for f in FEES]
    return max(((int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else 0, f) for f, (ok, b) in zip(FEES, multicall(calls))), key=lambda x: x[0])


# ---------- 表 ----------

def scan(state, table):
    """初回の読み取り。工場 → Cooler の一覧 → 貸付 0 番、1 番、… の順に、state に途中を残しながら進む。終わったら True。
    途中で RPC が落ちても、読めたところまでは残る（落ちた Multicall は次の回にやり直す）。"""
    s = state.setdefault("scan", {"src": 0, "i": 0, "queue": [], "next": [], "id": 0, "width": 1, "coolers": 0, "loans": 0, "rows": {}})
    for _ in range(SCAN_CALLS):
        if s["src"] < len(SOURCES):
            f, debt = SOURCES[s["src"]]
            out = multicall([(f, S_COOLERS + encode(["address", "address", "uint256"], [GOHM, debt, s["i"] + k])) for k in range(CHUNK)])
            got = ["0x" + b[12:32].hex() for ok, b in out if ok and len(b) == 32]
            if not got and s["i"] == 0:
                raise RpcError({"message": "工場の一覧が空：読めていない（limit）"})
            s["queue"] += got
            s["coolers"] += len(got)
            s["i"] += CHUNK
            if len(got) < CHUNK:
                s["src"], s["i"] = s["src"] + 1, 0
            continue
        if not s["queue"]:
            if not s["next"]:
                table.clear()
                table.update(s["rows"])
                state["scanned"] = {"t": round(time.time()), "coolers": s["coolers"], "loans": s["loans"], "live": len(table)}
                state["read_t"] = round(time.time())
                del state["scan"]
                return True
            s["queue"], s["next"], s["id"], s["width"] = s["next"], [], s["id"] + s["width"], 1
        if not s["next"] and len(s["queue"]) * 2 <= CHUNK:  # 貸付の多い Cooler だけが残ったら、番号をまとめて聞く
            s["width"] = min(30, CHUNK // len(s["queue"]))
        part = [(a, s["id"] + j) for a in s["queue"][:CHUNK // s["width"]] for j in range(s["width"])]
        for (a, i), (ok, b) in zip(part, multicall(loan_calls(part))):
            v = parse_loan(b) if ok else None
            if v is None:                                  # その番号の貸付は無い＝この Cooler は終わり
                continue
            s["loans"] += 1
            if i == s["id"] + s["width"] - 1:
                s["next"].append(a)
            if v[0] >= MIN_COLL and v[2] in LENDERS:
                s["rows"][f"{a}:{i}"] = [str(v[0]), v[1], LENDERS.index(v[2])]
        del s["queue"][:CHUNK // s["width"]]
    return False


def refresh(table, keys):
    """表の一部を読み直す。→ 消えた貸付 [(key, 前の行)]。読めない行はそのまま残す。"""
    gone = []
    for i in range(0, len(keys), CHUNK):
        part = keys[i:i + CHUNK]
        for k, (ok, b) in zip(part, multicall(loan_calls([split_key(k) for k in part]))):
            v = parse_loan(b) if ok else None
            if v is None:
                continue
            if v[0] < MIN_COLL or v[2] not in LENDERS:
                gone.append((k, table.pop(k)))
            else:
                table[k] = [str(v[0]), v[1], LENDERS.index(v[2])]
    return gone


# ---------- 報酬 ----------

def max_reward(coll):
    return min(coll * REWARD_PCT // 100, MAX_REWARD)


def reward(coll, elapsed):
    """呼んだ人に出る gOHM（契約と同じ整数の計算）。"""
    m = max_reward(coll)
    return 0 if elapsed <= 0 else m if elapsed >= FULL_SEC else m * elapsed // FULL_SEC


def ripe(coll, elapsed, gohm_eth, usd, gas_price):
    """取る時が来たか。1 件だけで取ったときの純益が WAIT_USD、または報酬の上限の WAIT_SHARE に届いたとき（ただし MIN_NET_USD 以上）。"""
    r = reward(coll, elapsed)
    net = (r / 1e18 * gohm_eth - (GAS_FIXED + GAS_LOAN) * gas_price / 1e18) * usd
    return net >= MIN_NET_USD and (net >= WAIT_USD or r >= int(max_reward(coll) * WAIT_SHARE))


def ripe_after(coll, gohm_eth, usd, gas_price):
    """期限から何秒で取る時が来るか（いまの値段とガスで）。来ないなら None。"""
    if not ripe(coll, FULL_SEC, gohm_eth, usd, gas_price):
        return None
    lo, hi = 0, FULL_SEC
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if ripe(coll, mid, gohm_eth, usd, gas_price) else (mid, hi)
    return hi


def claim_data(lender, keys, fee, min_out):
    """本番で送るのと同じ calldata。"""
    ks = [split_key(k) for k in keys]
    return S_CLAIM + encode(["address", "address[]", "uint256[]", "uint24", "uint256"], [lender, [a for a, _ in ks], [i for _, i in ks], fee, min_out])


def min_out_for(got, cost):
    """本番の下限：試算の半分と、ガス代の 1.5 倍の大きい方。試算の額は超えない。"""
    return max(1, min(got, max(got // 2, cost * 3 // 2)))


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate([DRY_OWNER, GOHM, WETH, ROUTER] + LENDERS)}}}


def attempt(table, keys, ts, gas_price, usd, at=None):
    """同じ貸し手の貸付をまとめて、本番と同じ取引を試す。→ 行（net_usd など）。"""
    amount = sum(reward(int(table[k][0]), (at or ts) - table[k][1]) for k in keys)
    want, fee = quote(amount)
    lender = LENDERS[table[keys[0]][2]]
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + claim_data(lender, keys, fee, 1).hex()}
    got = int.from_bytes(eth_call(dict(tx, gas=hex(SIM_GAS)), at, dry_override())[:32], "big")
    gas, guess = GAS_FIXED + GAS_LOAN * len(keys), 1
    if at is None:
        try:
            gas, guess = int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16), 0
        except Exception:  # noqa: BLE001
            pass
    cost = gas * gas_price
    return {"loans": keys, "gohm": round(amount / 1e18, 6), "fee": fee, "quote_weth": round(want / 1e18, 6), "weth": round(got / 1e18, 6), "gas": gas, "gas_guess": guess,
            "gas_usd": round(cost / 1e18 * usd, 4), "net_usd": round((got - cost) / 1e18 * usd, 4), "got": got, "cost": cost, "lender": lender}


def slim(row):
    return {k: v for k, v in row.items() if k not in ("got", "cost", "lender")}


# ---------- 相手 ----------

def who_took(row, head, last_head, others=()):
    """貸し手 → 相手 の gOHM の Transfer（報酬は 0.1 gOHM × 件数まで）。→ (相手, ブロック, tx, gOHM) か None。
    12-27：同じ貸し手の別の貸付の送金を混ぜないよう、額（担保と経過時間で決まる）がこの貸付か、一緒に消えた貸付（others）との合計に合うものを選ぶ。合うものが無いときは、候補が 1 つだけならそれ、2 つ以上なら決めない（None）。"""
    lo, when, maybe = max(last_head, head - LOG_CHUNK * LOG_MAX), {}, []
    topic = "0x" + LENDERS[row[2]][2:].rjust(64, "0")
    while lo <= head:
        hi = min(head, lo + LOG_CHUNK - 1)
        for lg in rpc("eth_getLogs", [{"address": GOHM, "fromBlock": hex(lo), "toBlock": hex(hi), "topics": [T_TRANSFER, topic]}], 30) or []:
            to, amt = "0x" + lg["topics"][2][-40:].lower(), int(lg["data"], 16)
            if int(to, 16) and 0 < amt <= MAX_REWARD * MAX_LOANS:
                b = lg["blockNumber"]
                if b not in when:
                    when[b] = int(rpc("eth_getBlockByNumber", [b, False])["timestamp"], 16)
                sums = {reward(int(row[0]), when[b] - row[1])}
                if not 0 < min(sums) <= amt * 1.001:       # この貸付の報酬より少ない＝別の貸付の分
                    continue
                for r in others[:MAX_LOANS]:
                    sums |= {x + reward(int(r[0]), when[b] - r[1]) for x in sums}
                hit = (to, int(b, 16), lg["transactionHash"], round(amt / 1e18, 6))
                if any(abs(amt - x) <= x * 0.001 for x in sums):
                    return hit
                maybe.append(hit)
        lo = hi + 1
    return maybe[0] if len(maybe) == 1 else None


def study(state, res, gone, ts, head):
    """期限の後に消えた貸付を記録する。先に依頼を出せていたか（won / lost / unknown）。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, row in gone:
        sent = (state.get("sent") or {}).pop(k, None)
        if row[1] > ts:
            state["repaid"] = state.get("repaid", 0) + 1   # 期限の前に返した
            continue
        rec = {"loan": k, "coll": round(int(row[0]) / 1e18, 4), "expiry": jst(row[1])}
        try:
            hit = who_took(row, head, state.get("head") or head, [r for j, r in gone if j != k and r[2] == row[2] and r[1] <= ts])
        except Exception as e:  # noqa: BLE001
            hit, rec["log"] = None, str(e)[:80]
        race = "unknown"
        if hit:
            rec.update(zip(("by", "block", "tx", "gohm"), hit))
            race = "won_race" if sent and sent["block"] < hit[1] else "lost_race"
        cum[race] += 1
        if race == "lost_race":
            res["fail_kind"]["race_lost"] = res["fail_kind"].get("race_lost", 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [{**rec, "race": race}]


# ---------- 1 回 ----------

def due(state, res, table, blk, gas_price):
    """期限を過ぎた貸付：取る時が来たものを貸し手ごとにまとめて試算し、依頼を出す。"""
    ts, head = int(blk["timestamp"], 16), int(blk["number"], 16)
    late = [k for k, r in table.items() if r[1] < ts]
    if not late:
        return
    usd = eth_usd()
    unit_eth = quote(MAX_REWARD)[0] / MAX_REWARD
    if not usd or not unit_eth:
        fail(res, "price_unreliable")
        return
    waiting, groups, small = [], {}, {}
    for k in sorted(late, key=lambda k: table[k][1]):
        coll, el = int(table[k][0]), ts - table[k][1]
        r = reward(coll, el)
        if ripe(coll, el, unit_eth, usd, gas_price):
            groups.setdefault(table[k][2], []).append(k)
        else:
            waiting.append({"loan": k, "coll": round(coll / 1e18, 4), "hours": round(el / 3600, 2), "gohm": round(r / 1e18, 6), "usd": round(r / 1e18 * unit_eth * usd, 3)})
            if r >= int(max_reward(coll) * WAIT_SHARE) and r * unit_eth > GAS_LOAN * gas_price:
                small.setdefault(table[k][2], []).append(k)
    # 12-27：待つ時は終わったが 1 件では GAS_FIXED に届かない貸付は、同じ貸し手の分をまとめて黒字なら取る。取る時が来た組には混ぜない（1 件でも先に取られると全部取り消しになる）
    for ln, keys in small.items():
        keys = sorted(keys, key=lambda k: -reward(int(table[k][0]), ts - table[k][1]))[:MAX_LOANS]
        got = sum(reward(int(table[k][0]), ts - table[k][1]) for k in keys) * unit_eth
        if ln not in groups and (got - (GAS_FIXED + GAS_LOAN * len(keys)) * gas_price) / 1e18 * usd >= MIN_NET_USD:
            groups[ln] = keys
            waiting = [w for w in waiting if w["loan"] not in keys]
    res["waiting"] = waiting[:8]
    sent = state.setdefault("sent", {})
    for keys in groups.values():
        keys = sorted(keys, key=lambda k: -reward(int(table[k][0]), ts - table[k][1]))[:MAX_LOANS]
        res["opportunities"] += 1
        try:
            row = attempt(table, keys, ts, gas_price, usd)
        except Exception as e:  # noqa: BLE001
            kind, name = classify_revert(e)
            fail(res, kind, name)
            continue
        state["last_sim"] = {"block": head, "at": jst(ts), **slim(row)}
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        new = [k for k in keys if k not in sent]
        if not new and ts - max(sent[k]["t"] for k in keys) < RESEND_SEC:
            continue                                       # 同じ貸付の依頼は、しばらく出し直さない
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Cooler の期限切れの没収 {len(keys)} 件 純益 {row['net_usd']:.2f} ドル",
                                              "data": "0x" + claim_data(row["lender"], keys, row["fee"], min_out_for(row["got"], row["cost"])).hex()})
        for k in keys:
            sent[k] = {"t": ts, "block": sent[k]["block"] if k in sent else head}
        if new:                                            # 同じ貸付は 1 回だけ数える
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"] * len(new) / len(keys), 6)


def rehearse(state, table, ts, gas_price):
    """予行：次に期限が来る貸付を、取る時の時刻に進めて試す。成績には数えない。失敗しても errors にしない（時刻の上書きを通さないノードがある）。"""
    k = min((k for k, r in table.items() if r[1] > ts), key=lambda k: table[k][1], default=None)
    state["rehearse_t"] = ts
    if k is None:
        return
    base = {"loan": k, "expiry": jst(table[k][1]), "tested": jst(ts)}
    try:
        usd = eth_usd()
        sec = ripe_after(int(table[k][0]), quote(MAX_REWARD)[0] / MAX_REWARD, usd, gas_price)
        if sec is None:
            state["rehearsal"] = {**base, "result": "too_small"}
            return
        base.update({"at": jst(table[k][1] + sec), "hours_after": round(sec / 3600, 2)})
        state["rehearsal"] = {**base, "result": "sim_ok", **slim(attempt(table, [k], ts, gas_price, usd, table[k][1] + sec))}
    except Exception as e:  # noqa: BLE001
        state["rehearsal"] = {**base, "result": classify_revert(e)[1], "detail": str(e)[:120]}


def upcoming(table, ts, n=6):
    rows = sorted((r[1], k, int(r[0])) for k, r in table.items() if r[1] >= ts)[:n]
    return [{"expiry": jst(t), "days": round((t - ts) / 86400, 2), "loan": k, "coll": round(c / 1e18, 4), "max_gohm": round(max_reward(c) / 1e18, 5)} for t, k, c in rows]


def _step(state, res):
    t0 = time.time()
    table = state.setdefault("table", {})
    if "scan" in state or t0 - (state.get("scanned") or {}).get("t", 0) > RESCAN_SEC:
        done = scan(state, table)
        if not done:
            s = state["scan"]
            res["scan"] = {"coolers": s["coolers"], "loans": s["loans"], "rows": len(s["rows"]), "loan_id": s["id"], "left": len(s["queue"])}
            if "scanned" not in state:                     # 初回は表ができるまで待つ。30 日ごとの読み直しの間は、前の表で見張りを続ける
                return
    blk = rpc("eth_getBlockByNumber", ["latest", False])
    ts, head = int(blk["timestamp"], 16), int(blk["number"], 16)
    daily = t0 - state.get("read_t", 0) >= REFRESH_SEC
    keys = [k for k, r in table.items() if daily or r[1] <= ts + NEAR_SEC]
    gone = refresh(table, keys)
    if daily:
        state["read_t"] = round(t0)
    study(state, res, gone, ts, head)
    state["head"] = head
    gas_price = int(rpc("eth_gasPrice", []), 16)
    due(state, res, table, blk, gas_price)
    if not res["opportunities"]:
        fail(res, "no_opportunity")
    if ts - state.get("rehearse_t", 0) >= REHEARSE_SEC:
        rehearse(state, table, ts, gas_price)
    res.update({"head": head, "gwei": round(gas_price / 1e9, 4), "scanned": state.get("scanned"), "table": len(table), "next_expiries": upcoming(table, ts),
                "rehearsal": state.get("rehearsal"), "last_sim": state.get("last_sim"), "race_cum": state.get("race_cum"), "repaid": state.get("repaid", 0),
                "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# CoolerKeeper の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610090575f3560e01c8063830c2cac11610063578063830c2cac146100ff5780638da5cb5b14610112578063c32c91eb14610124578063c62a7aa714610145578063f887ea4014610158575f80fd5b80630690b59e146100945780633fc8cef3146100c4578063560dcfa6146100d75780637a4e4ecf146100ea575b5f80fd5b6001546100a7906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6002546100a7906001600160a01b031681565b6006546100a7906001600160a01b031681565b6100fd6100f83660046106dc565b61016b565b005b6004546100a7906001600160a01b031681565b5f546100a7906001600160a01b031681565b61013761013236600461074c565b610229565b6040519081526020016100bb565b6005546100a7906001600160a01b031681565b6003546100a7906001600160a01b031681565b5f546001600160a01b03163314610195576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af11580156101e4573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061020891906107ea565b61022557604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f80546001600160a01b03163314610254576040516330cd747160e01b815260040160405180910390fd5b6004546001600160a01b0389811691161480159061028057506005546001600160a01b03898116911614155b801561029a57506006546001600160a01b03898116911614155b156102b857604051631e4a393d60e31b815260040160405180910390fd5b604051631b2ac01d60e21b81526001600160a01b03891690636cab0074906102ea908a908a908a908a90600401610810565b5f604051808303815f87803b158015610301575f80fd5b505af1158015610313573d5f803e3d5ffd5b50506001546040516370a0823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa15801561035f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610383919061088a565b9050805f036103a55760405163374c934360e11b815260040160405180910390fd5b60015460035460405163095ea7b360e01b81526001600160a01b0391821660048201526024810184905291169063095ea7b3906044016020604051808303815f875af11580156103f7573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061041b91906107ea565b61043857604051631fa04fcd60e11b815260040160405180910390fd5b60035460408051610100810182526001546001600160a01b0390811682526002548116602083015262ffffff88168284015230606083015242608083015260a0820185905260c082018790525f60e0830152915163414bf38960e01b8152919092169163414bf389916104ae91906004016108a1565b6020604051808303815f875af11580156104ca573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104ee919061088a565b506001546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610535573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610559919061088a565b90508015610582576040516302c8148960e21b8152600481018290526024015b60405180910390fd5b6002546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa1580156105c8573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ec919061088a565b9250838310806105fa575082155b1561062257604051638b29af5960e01b81526004810184905260248101859052604401610579565b6002545f5460405163a9059cbb60e01b81526001600160a01b0391821660048201526024810186905291169063a9059cbb906044016020604051808303815f875af1158015610673573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061069791906107ea565b6106b457604051631fa04fcd60e11b815260040160405180910390fd5b5050979650505050505050565b80356001600160a01b03811681146106d7575f80fd5b919050565b5f80604083850312156106ed575f80fd5b6106f6836106c1565b946020939093013593505050565b5f8083601f840112610714575f80fd5b50813567ffffffffffffffff81111561072b575f80fd5b6020830191508360208260051b8501011115610745575f80fd5b9250929050565b5f805f805f805f60a0888a031215610762575f80fd5b61076b886106c1565b9650602088013567ffffffffffffffff80821115610787575f80fd5b6107938b838c01610704565b909850965060408a01359150808211156107ab575f80fd5b506107b88a828b01610704565b909550935050606088013562ffffff811681146107d3575f80fd5b809250506080880135905092959891949750929550565b5f602082840312156107fa575f80fd5b81518015158114610809575f80fd5b9392505050565b604080825281018490525f8560608301825b87811015610850576001600160a01b0361083b846106c1565b16825260209283019290910190600101610822565b5083810360208501528481526001600160fb1b0385111561086f575f80fd5b8460051b915081866020830137016020019695505050505050565b5f6020828403121561089a575f80fd5b5051919050565b5f6101008201905060018060a01b0380845116835280602085015116602084015262ffffff6040850151166040840152806060850151166060840152506080830151608083015260a083015160a083015260c083015160c083015260e083015161091660e08401826001600160a01b03169052565b509291505056fea26469706673582212205b0213de08a508ebe3a327aabdcf3ca3bea20122ef6d7e56357f810d6789ef0564736f6c63430008180033"
