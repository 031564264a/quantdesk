"""fb_arb_cycle_arb_479b：Arbitrum で、Morpho のフラッシュローンで借りてプールを回って返す裁定（相手 0x479b2d4c…bf84 と同じ輪）を、
本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：Fable（2026-12-18、オーナー指示 12-18 05:13「清算だけでなく裁定など自由に」）。実資金なし・送信なし・鍵なし。
まねた相手（wiki status/event_ledger.json の flash_borrowers、12-18 06:05 JST の版）：
  契約 0x479b2d4c58b9dcc6160bec8a4ace695d356cbf84（Arbitrum）。Morpho Blue の FlashLoan(caller, token, assets) の caller として 24 時間で 68 回。
  証拠の取引 0xfd5e12e3ddedb6cf20b95ecd59a12cd4bd8e049b2b58fdcfd66ac01d67ad7e83。
  送信者 0x86bf65cbfc11dc3a6b96cff3504e59b8e7b2a5b0（notes/earners/arbitrum-0x86bf65cb.md：複数の DEX のプールをまたぐ USDC のスワップ、
  証拠の取引 0x020a25d1…0cad・0xbbd2a79f…072f）。
  ※ この作業場からはチェーンも探索ページも読めず、証拠の取引の中身（関数・プール・利益）は未確認。だから相手の輪を決め打ちで書かず、
    サーバーで相手の受領書を読んで「借りた通貨で始まり同じ通貨で終わる・相手の手取りがプラス」の輪だけを覚える。
    そうでない取引（清算・レバレッジの組み替え・対応していないプール）は数に出して捨てる。
やること（1 回 = 30 秒ごと）：
  1. Morpho の FlashLoan のログ（caller = 相手）を新しい側へ読み、取引を待ち行列に入れる（最初の回は証拠の取引も入れる）。
  2. 受領書のスワップのログ（Uniswap v3 型・Algebra・Pancake v3 ＝ 種類 0、Uniswap v2 型 ＝ 種類 3）を順につなぎ、
     借りた通貨 → … → 借りた通貨 の輪（2〜4 段）になり、相手の戻りが払いより多いものだけ「輪」として覚える。
  3. 覚えた輪（新しい順に 6 つ）を、FlashCycleArb（live/Contract.sol、未デプロイ）の実行後バイトコードを state override で仮のアドレスに置いて
     arb(token, amount, route, 1) で試算する。＝ 借りる → 輪を回る → 返す → 利益が無ければ取り消す、の全部を 1 回で。
     ふるい：大きさ 3 通り × 輪をまとめて 1 回の eth_call（Multicall3 から呼ぶ。足りなければ SwapShort の不足分が返る＝あと何 bps かが分かる）。
     ふるいを通ったものだけ、本番と同じ形（仮の owner から直接）でもう一度 eth_call し、ガスの見積もりを取る。
  4. 利益は借りた通貨そのもの（USDC・USDT・WETH）で数える。ドルにするのはガス代と比べるためだけ（ステーブルは 1 ドル、WETH は ETH の価格）。
     それ以外の通貨を借りる輪は試算だけして数えない（price_unreliable）。
  5. ガス後プラスなら sim_positive_step に数え（同じ輪の同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  6. 相手が同じ輪をまた回したとき、こちらが先にガス後プラスを見ていたか（won_race / lost_race / unknown）を記録する。
割り込み（サンドイッチ・フロントラン）はしない。読むのは確定した取引の受領書といまのプールの状態だけ。未確定の取引は見ない。
自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_arb_cycle_arb_479b"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

# ---------- 相手とチェーンの設定 ----------
BORROWER = "0x479b2d4c58b9dcc6160bec8a4ace695d356cbf84"       # flash_borrowers の borrower（Morpho の FlashLoan の caller）
EARNER_SENDER = "0x86bf65cbfc11dc3a6b96cff3504e59b8e7b2a5b0"  # notes/earners/arbitrum-0x86bf65cb.md の送信者
EVIDENCE_TX = "0xfd5e12e3ddedb6cf20b95ecd59a12cd4bd8e049b2b58fdcfd66ac01d67ad7e83"
MORPHO = "0x6c247b1F6182318877311737BaC0844bAa518F5e"         # Morpho Blue（Arbitrum）。flashLoan は手数料なし
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 利益を数える通貨（借りた通貨がこの中のときだけ数える）：{アドレス: (種類, 桁)}。種類 usd = 1 ドル、eth = ETH の価格
BASE_TOKENS = {
    "0xaf88d065e77c8cc2239327c5edb3a432268e5831": ("usd", 6),    # USDC
    "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": ("usd", 6),    # USDT
    "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": ("usd", 6),    # USDC.e
    "0x82af49447d8a07e3bd95bd0d56f35241523fbab1": ("eth", 18),   # WETH
}
PRICE_URL = "https://coins.llama.fi/prices/current/coingecko:ethereum"
L1_FEE_USD = 0.01            # L1 に載せる分の見積もり
LOG_CHUNK = 10000            # 1 回の eth_getLogs の幅（断られたら半分にする）
FWD_START = 200_000          # 最初にさかのぼる幅（Arbitrum は 1 ブロック約 0.25 秒 ＝ 約 14 時間）

DRY_ADDR = "0x00000000000000000000000000000000000fb3a5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40

MIN_CHUNK = 500
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで
FWD_CHUNKS = 4
MAX_RECEIPTS = 6          # 1 回に読む受領書の数（新しい順）
MAX_QUEUE = 300
MAX_CYCLES = 40           # 覚えておく輪の数
MAX_POOLS = 400
MAX_SIM = 6               # 1 回に試算する輪の数（新しい順）
MAX_HOPS = 4
SIZES = ((1, 1), (1, 4), (1, 16))    # 借りる額：相手が最後に使った額・その 1/4・1/16
EPISODE_GAP_SEC = 600     # 同じ輪のプラスを数え直すまでの間
GAS_FALLBACK = 700_000
PRICE_TTL = 300
FIRST = 10 ** 15             # 待ち行列の先頭に置くための番号

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


def topic(sig):
    return "0x" + kec(sig.encode()).hex()


T_FLASH = topic("FlashLoan(address,address,uint256)")
T_V3 = topic("Swap(address,address,int256,int256,uint160,uint128,int24)")                    # Uniswap v3 型・Algebra
T_PCS3 = topic("Swap(address,address,int256,int256,uint160,uint128,int24,uint128,uint128)")  # Pancake v3
T_V2 = topic("Swap(address,uint256,uint256,uint256,uint256,address)")                        # Uniswap v2 型
# 契約が回れないプール（見えたら、その取引は「対応していないプール」として捨てる）
T_UNSUPPORTED = {
    topic("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)"): "uniswap_v4",
    topic("Swap(bytes32,address,address,uint256,uint256)"): "balancer_v2",
    topic("TokenExchange(address,int128,uint256,int128,uint256)"): "curve",
    topic("TokenExchange(address,uint256,uint256,uint256,uint256)"): "curve",
    topic("Swap(address,address,uint256,uint256,uint256,uint256)"): "solidly_v2",
}
HOP = "(address,uint8,address)[]"
S_ARB = sel("arb(address,uint256," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_TOKEN0 = sel("token0()")
S_TOKEN1 = sel("token1()")
E_SWAPSHORT = "0x" + sel("SwapShort(uint256,uint256)").hex()
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    E_SWAPSHORT: ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
    "0x" + sel("BadCallback()").hex(): ("sim_revert_protocol", "BadCallback"),
}
NAME_KIND = {name: kind for kind, name in REVERT_KIND.values()}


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
        # 中継の接続切れ（Connection reset）は 1 回だけ新しい接続でやり直す（fb_liq_moonwell_base 12-18 05:00 と同じ）
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def try_aggregate(calls, override=None):
    part = [(c[0], bytes(c[1])) for c in calls]
    ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), override=override)
    return decode(["(bool,bytes)[]"], ret)[0]


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0, signed=False):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big", signed=signed)


def addr_topic(a):
    return "0x" + a[2:].lower().rjust(64, "0")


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


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


# ---------- 試算する取引 ----------

def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho は slot 0・1）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(owner), slot(1): word(MORPHO)}}}


def arb_data(token, amount, route, min_profit=1):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（token → … → token）。"""
    return S_ARB + encode(["address", "uint256", HOP, "uint256"], [token, amount, [tuple(h) for h in route], min_profit])


def token_usd(token, eth_usd):
    """借りた通貨 1 個のドル（数える通貨でなければ 0）と桁。"""
    kind, dec = BASE_TOKENS.get(token.lower(), (None, 18))
    if kind == "usd":
        return 1.0, dec
    if kind == "eth":
        return float(eth_usd or 0), dec
    return 0.0, dec


def net_usd(profit_usd, gas, gas_price_wei, eth_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * eth_usd + L1_FEE_USD
    return cost, profit_usd - cost


def min_profit_for(profit, cost_usd, px, dec):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍（借りた通貨の量）の大きい方。試算の利益は超えない。"""
    gas_units = int(cost_usd * 1.5 / px * 10 ** dec) if px > 0 else 0
    return max(1, min(profit, max(profit // 2, gas_units)))


def eth_price(state, now):
    """ETH のドル価格（ガス代用。5 分おきに読み直す）。読めなければ前の値、無ければ 0。"""
    c = state.get("eth_px") or {}
    if c.get("v") and now - c.get("t", 0) < PRICE_TTL:
        return c["v"]
    try:
        v = float(SESSION.get(PRICE_URL, timeout=10).json()["coins"]["coingecko:ethereum"]["price"])
        if 50 < v < 100000:
            state["eth_px"] = {"v": v, "t": now}
            return v
    except Exception:  # noqa: BLE001
        pass
    return float(c.get("v") or 0.0)


# ---------- 相手の取引から輪を覚える ----------

def flash_of(logs):
    """受領書のログから、相手が Morpho で借りた (通貨, 額)。無ければ None。"""
    for lg in logs:
        t = lg.get("topics") or []
        if len(t) >= 3 and t[0] == T_FLASH and lg.get("address", "").lower() == MORPHO.lower() \
                and t[1][-40:].lower() == BORROWER[2:].lower():
            return "0x" + t[2][-40:].lower(), word_int(bytes.fromhex((lg.get("data") or "0x")[2:].ljust(64, "0")))
    return None


def swap_pools(logs):
    """スワップのログを出したプールの一覧（token0・token1 を読むため）。"""
    return sorted({lg["address"].lower() for lg in logs if (lg.get("topics") or [""])[0] in (T_V3, T_PCS3, T_V2)})


def parse_swaps(logs, pool_tokens):
    """受領書のログ → (スワップの一覧 [{pool, kind, tin, tout, ain, aout}], 対応していないプールの名前の一覧)。"""
    swaps, bad = [], []
    for lg in sorted(logs, key=lambda x: int(x.get("logIndex", "0x0"), 16)):
        t0 = (lg.get("topics") or [""])[0]
        if t0 in T_UNSUPPORTED:
            bad.append(T_UNSUPPORTED[t0])
            continue
        if t0 not in (T_V3, T_PCS3, T_V2):
            continue
        pool = lg["address"].lower()
        toks = pool_tokens.get(pool)
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        if not toks or len(d) < (128 if t0 == T_V2 else 64):
            bad.append("unknown_pool")
            continue
        if t0 == T_V2:
            n0, n1 = word_int(d, 0) - word_int(d, 2), word_int(d, 1) - word_int(d, 3)    # プールから見た入り − 出
            kind = 3
        else:
            n0, n1 = word_int(d, 0, True), word_int(d, 1, True)
            kind = 0
        if n0 > 0 > n1:
            swaps.append({"pool": pool, "kind": kind, "tin": toks[0], "tout": toks[1], "ain": n0, "aout": -n1})
        elif n1 > 0 > n0:
            swaps.append({"pool": pool, "kind": kind, "tin": toks[1], "tout": toks[0], "ain": n1, "aout": -n0})
    return swaps, bad


def chain_cycle(swaps, loan):
    """スワップを 借りた通貨 → … → 借りた通貨 の順につなぐ（ログの順が入れ子で逆でもよい）。全部を 1 回ずつ使えなければ None。"""
    if not 2 <= len(swaps) <= MAX_HOPS:
        return None
    left, out, cur = list(swaps), [], loan
    while left:
        nxt = next((s for s in left if s["tin"] == cur), None)
        if nxt is None:
            return None
        left.remove(nxt)
        out.append(nxt)
        cur = nxt["tout"]
    return out if cur == loan else None


def cycle_key(token, route):
    return token + "|" + ",".join(f"{p}:{k}:{o}" for p, k, o in route)


def learn(receipt, pool_tokens):
    """相手の受領書 → (輪 {key, token, route, amount, their_profit}, None) か (None, 捨てた理由)。"""
    logs = receipt.get("logs") or []
    if int(receipt.get("status") or "0x1", 16) != 1:
        return None, "reverted"
    fl = flash_of(logs)
    if not fl:
        return None, "no_flash"
    loan = fl[0]
    swaps, bad = parse_swaps(logs, pool_tokens)
    if bad:
        return None, "unsupported_venue"
    ordered = chain_cycle(swaps, loan)
    if not ordered:
        return None, "not_cycle"          # 清算・レバレッジの組み替え・輪が 2 つ以上、など
    profit = ordered[-1]["aout"] - ordered[0]["ain"]
    if profit <= 0:
        return None, "earner_no_profit"
    route = [[s["pool"], s["kind"], s["tout"]] for s in ordered]
    return {"key": cycle_key(loan, route), "token": loan, "route": route, "amount": ordered[0]["ain"], "their_profit": profit}, None


def get_flash_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": MORPHO,
                                "topics": [T_FLASH, addr_topic(BORROWER)]}], 30) or []


def scan(state, head, res):
    """相手の FlashLoan のログを新しい側へ読み、取引を待ち行列（新しい順に処理する）に入れる。"""
    tip = max(0, head - LOG_LAG)
    q = state.setdefault("queue", [])
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        q.append([EVIDENCE_TX, FIRST])        # 証拠の取引は最初に読む
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    seen = {x[0] for x in q}
    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = get_flash_logs(frm, to)
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in seen and h != EVIDENCE_TX:
                seen.add(h)
                q.append([h, int(lg["blockNumber"], 16)])
        state["fwd"] = to + 1
    q.sort(key=lambda x: -x[1])
    if len(q) > MAX_QUEUE:
        del q[MAX_QUEUE:]


def read_pool_tokens(state, pools):
    """プールの token0・token1 を読んで覚える（読めないプールは入れない）。"""
    known = state.setdefault("pools", {})
    need = [p for p in pools if p not in known]
    if need:
        ret = try_aggregate([(p, s) for p in need for s in (S_TOKEN0, S_TOKEN1)])
        for i, p in enumerate(need):
            (ok0, r0), (ok1, r1) = ret[2 * i], ret[2 * i + 1]
            if ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32:
                known[p] = [word_addr(r0[:32]), word_addr(r1[:32])]
        if len(known) > MAX_POOLS:
            for p in list(known)[:len(known) - MAX_POOLS]:
                known.pop(p)
    return known


def process_queue(state, res, eth_usd):
    """待ち行列の取引の受領書を読み、輪を覚える。→ 相手が輪を回した出来事の一覧（競争の見比べに使う）"""
    q = state.get("queue", [])
    stats = state.setdefault("stats", {"flash_tx": 0, "cycles": 0})
    cycles = state.setdefault("cycles", {})
    events = []
    todo, state["queue"] = q[:MAX_RECEIPTS], q[MAX_RECEIPTS:]
    for h, blk0 in todo:
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
            if not rc:
                stats["no_receipt"] = stats.get("no_receipt", 0) + 1
                continue
            cyc, why = learn(rc, read_pool_tokens(state, swap_pools(rc.get("logs") or [])))
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "receipt:" + str(e)[:120])
            state["queue"].append([h, blk0])      # 次の回にもう一度
            continue
        stats["flash_tx"] += 1
        if cyc is None:
            stats[why] = stats.get(why, 0) + 1
            continue
        blk = int(rc.get("blockNumber") or "0x0", 16)
        stats["cycles"] += 1
        px, dec = token_usd(cyc["token"], eth_usd)
        gas_eth = int(rc.get("gasUsed") or "0x0", 16) * int(rc.get("effectiveGasPrice") or "0x0", 16) / 1e18
        their_net = cyc["their_profit"] / 10 ** dec * px - gas_eth * eth_usd if px > 0 else None
        if their_net is not None:
            stats["earner_net_usd"] = round(stats.get("earner_net_usd", 0.0) + their_net, 6)
        snd = (rc.get("from") or "").lower()
        by = state.setdefault("senders", {})
        by[snd] = by.get(snd, 0) + 1
        if len(by) > 100:
            state["senders"] = by = dict(sorted(by.items(), key=lambda kv: -kv[1])[:50])
        c = cycles.get(cyc["key"])
        events.append({"key": cyc["key"], "block": blk, "tx": h, "index": int(rc.get("transactionIndex") or "0x0", 16),
                       "new": c is None, "their_net_usd": None if their_net is None else round(their_net, 6)})
        if c is None:
            c = cycles[cyc["key"]] = {"token": cyc["token"], "route": cyc["route"], "n": 0, "first_block": blk, "last_block": 0, "sim_block": 0}
        c["n"] += 1
        if blk >= c["last_block"]:
            c["last_block"], c["amount"] = blk, str(cyc["amount"])
    if len(cycles) > MAX_CYCLES:
        for k, _ in sorted(cycles.items(), key=lambda kv: kv[1]["last_block"])[:len(cycles) - MAX_CYCLES]:
            cycles.pop(k)
            state.get("episodes", {}).pop(k, None)
    return events


def judge_races(state, events, res):
    """相手が輪を回した出来事と見比べる：その前にこちらがガス後プラスを見ていた → won_race、
    輪を知っていて試算もしていたのにプラスを見ていなかった → lost_race、初めての輪・試算より前の出来事 → unknown。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    cycles = state.get("cycles", {})
    for ev in sorted(events, key=lambda e: e["block"]):
        ep = eps.get(ev["key"])
        c = cycles.get(ev["key"]) or {}
        # こちらがプラスを見ていた間（最初に見たブロックより後、消えたのを見たブロックまで）に相手が回した → 先に見つけていた
        if ep and ep["block"] < ev["block"] <= ep.get("gone_block", ev["block"]):
            race["won_race"] += 1
            state.setdefault("won", []).append({"cycle": ev["key"][:60], "our_block": ep["block"], "their_block": ev["block"],
                                               "their_index": ev["index"], "their_tx": ev["tx"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(ev["key"], None)
        elif not ev["new"] and 0 < c.get("sim_block", 0) < ev["block"]:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


# ---------- 試算 ----------

def screen(cands):
    """ふるい：輪 × 大きさをまとめて 1 回の eth_call（owner を Multicall3 にした state override）。
    → 輪ごとの {"best": (profit, amount) か None, "gap_bps": 不足が最小のときの bps か None, "reverts": {名前: 回数}}"""
    calls, idx = [], []
    for i, c in enumerate(cands):
        for num, den in SIZES:
            amt = int(c["amount"]) * num // den
            if amt > 0:
                calls.append((DRY_ADDR, arb_data(c["token"], amt, c["route"], 1)))
                idx.append((i, amt))
    out = [{"best": None, "gap_bps": None, "reverts": {}} for _ in cands]
    if not calls:
        return out
    for (i, amt), (ok, ret) in zip(idx, try_aggregate(calls, override=dry_override(MULTICALL3))):
        o = out[i]
        if ok and len(ret) >= 32:
            p = word_int(ret)
            if o["best"] is None or p > o["best"][0]:
                o["best"] = (p, amt)
            continue
        d = "0x" + bytes(ret).hex()
        name = REVERT_KIND.get(d[:10], (None, d[:10] if len(d) >= 10 else "revert_no_data"))[1]
        o["reverts"][name] = o["reverts"].get(name, 0) + 1
        if d[:10] == E_SWAPSHORT and len(ret) >= 68:
            got, need = word_int(ret[4:], 0), word_int(ret[4:], 1)
            gap = round((need - got) * 10000 / amt, 2)
            if o["gap_bps"] is None or gap < o["gap_bps"]:
                o["gap_bps"] = gap
    return out


def confirm(c, amount):
    """本番で送るのと同じ形（仮の owner から直接）でもう一度 eth_call。→ (利益, ガス, ガスの出どころ)。リバートは例外。"""
    data = arb_data(c["token"], amount, c["route"], 1)
    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=dry_override()))[0]
    try:
        gas = int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}, "latest", dry_override()]), 16)
        return profit, gas, "estimate"
    except Exception:  # noqa: BLE001
        return profit, GAS_FALLBACK, "fallback"


def verdict(stats):
    """相手が「輪を回す裁定」かどうか（この単位の前提）を、読んだ受領書の数で言う。"""
    n, c = stats.get("flash_tx", 0), stats.get("cycles", 0)
    if n < 10:
        return "まだ分からない"
    if c == 0:
        return "輪が 1 つも無い（裁定でないか、対応していないプール）"
    return "輪あり" if c * 5 >= n else "輪は少ない"


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    eth_usd = eth_price(state, t0)
    scan(state, head, res)
    events = process_queue(state, res, eth_usd)
    race = judge_races(state, events, res)
    cycles = state.setdefault("cycles", {})
    eps = state.setdefault("episodes", {})
    todo = sorted(cycles.items(), key=lambda kv: -kv[1]["last_block"])[:MAX_SIM]
    cands_out, revert_detail, positive_now, best_gap, gas_price = [], {}, 0, None, 0
    screened = []
    if todo:
        try:
            screened = screen([c for _, c in todo])
        except Exception as e:  # noqa: BLE001
            k, name = classify_revert(e)
            fail(res, k, "screen:" + str(e)[:120])
            revert_detail[name] = revert_detail.get(name, 0) + 1
    else:
        fail(res, "no_opportunity")
    worst, live_keys = {}, set()
    for (key, c), s in zip(todo, screened):
        c["sim_block"] = c.get("sim_block") or head
        for name, n in s["reverts"].items():
            revert_detail[name] = revert_detail.get(name, 0) + n
        if s["gap_bps"] is not None and (best_gap is None or s["gap_bps"] < best_gap):
            best_gap = s["gap_bps"]
        row = {"cycle": key[:60], "token": c["token"], "hops": len(c["route"]), "seen": c["n"], "gap_bps": s["gap_bps"]}
        cands_out.append(row)
        if s["best"] is None:
            top = max(s["reverts"], key=s["reverts"].get) if s["reverts"] else "revert_no_data"
            kind = NAME_KIND.get(top, "sim_revert_protocol")
            row["result"] = top
            worst[kind] = worst.get(kind, 0) + 1
            continue
        res["opportunities"] += 1
        try:
            profit, gas, gas_src = confirm(c, s["best"][1])
        except Exception as e:  # noqa: BLE001
            k, name = classify_revert(e)
            fail(res, k)
            row["result"] = name
            continue
        px, dec = token_usd(c["token"], eth_usd)
        if px <= 0 or eth_usd <= 0:
            fail(res, "price_unreliable", "借りた通貨が数える通貨でない・ETH の価格が無い")
            row.update({"result": "price_unreliable", "profit_raw": str(profit)})
            continue
        if not gas_price:
            gas_price = int(rpc("eth_gasPrice", []), 16)
        p_usd = profit / 10 ** dec * px
        cost, net = net_usd(p_usd, gas, gas_price, eth_usd)
        row.update({"result": "sim_ok", "amount": str(s["best"][1]), "profit_raw": str(profit), "profit_usd": round(p_usd, 6),
                    "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        if net <= 0:
            fail(res, "sim_negative")
            continue
        positive_now += 1
        live_keys.add(key)
        # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"輪 {len(c['route'])} 段 純益 {net:.4f} ドル",
            "data": "0x" + arb_data(c["token"], s["best"][1], c["route"], min_profit_for(profit, cost, px, dec)).hex()})
        if key in eps:
            eps[key].pop("gone_block", None)
        else:                   # 同じ輪の同じ機会は 1 回だけ数える
            eps[key] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    for key in [k for k in eps if k not in live_keys]:
        eps[key].setdefault("gone_block", head)          # プラスでなくなったのを見たブロック
        if t0 - eps[key]["t"] > EPISODE_GAP_SEC:
            eps.pop(key)          # 次に戻ってきたら新しい機会として数える
    if todo and screened and not res["opportunities"]:
        fail(res, max(worst, key=worst.get) if worst else "sim_negative")
    stats = state.get("stats", {})
    by = state.get("senders", {})
    res.update({
        "head": head, "cycles_known": len(cycles), "queue": len(state.get("queue", [])), "earner_stats": stats,
        "earner_verdict": verdict(stats), "earner_seen": stats.get("cycles", 0), "earner_sender_seen": by.get(EARNER_SENDER, 0),
        "top_senders": sorted(by.items(), key=lambda kv: -kv[1])[:3],
        "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk", LOG_CHUNK)},
        "earner_events": len(events), "race": race, "race_cum": state.get("race_cum"), "won_examples": state.get("won", [])[-3:],
        "best_gap_bps": best_gap, "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands_out[:6], "revert_detail": revert_detail,
        "eth_usd": round(eth_usd, 2), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# FlashCycleArb の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c80638da5cb5b116100585780638da5cb5b146100c4578063c961ddfe146100f3578063d8fbc83314610114578063fa461e3314610089575f80fd5b806323a69e75146100895780632c8958f61461008957806331f570721461009e5780637a4e4ecf146100b1575b5f80fd5b61009c610097366004610d5c565b610127565b005b61009c6100ac366004610dab565b6101a0565b61009c6100bf366004610e0a565b610320565b5f546100d6906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b610106610101366004610e34565b610365565b6040519081526020016100ea565b6001546100d6906001600160a01b031681565b6003546001600160a01b03163314158061014a57506003546001600160a01b0316155b806101585750600254600114155b1561017657604051630d84beff60e31b815260040160405180910390fd5b60045461019a906001600160a01b0316335f87136101945785610666565b86610666565b50505050565b6001546001600160a01b0316331415806101bd5750600254600114155b156101db57604051630d84beff60e31b815260040160405180910390fd5b5f80806101ea84860186610f43565b9194509250905082865f5b835181101561024f5761022284828151811061021357610213611047565b60200260200101518484610752565b915083818151811061023657610236611047565b60209081029190910101516040015192506001016101f5565b506040516370a0823160e01b81523060048201525f906001600160a01b038716906370a0823190602401602060405180830381865afa158015610294573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102b8919061105b565b90506102c48986611086565b8110156102fd57806102d68a87611086565b60405163ba0e3cc360e01b8152600481019290925260248201526044015b60405180910390fd5b6001546103159087906001600160a01b03168b610b64565b505050505050505050565b5f546001600160a01b0316331461034a576040516330cd747160e01b815260040160405180910390fd5b5f546103619083906001600160a01b031683610666565b5050565b5f80546001600160a01b03163314610390576040516330cd747160e01b815260040160405180910390fd5b600254156103b157604051633ef3337560e01b815260040160405180910390fd5b8415806103be5750600283105b806103c95750600483115b156103e75760405163c4c321d160e01b815260040160405180910390fd5b6001600160a01b03861684846103fe60018261109f565b81811061040d5761040d611047565b905060600201604001602081019061042591906110b2565b6001600160a01b03161461044c5760405163c4c321d160e01b815260040160405180910390fd5b60016002556040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610495573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b9919061105b565b6001546040519192506001600160a01b03169063e0232b4290899089906104ea90839087908c908c906020016110d4565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161051793929190611184565b5f604051808303815f87803b15801561052e575f80fd5b505af1158015610540573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f92506001600160a01b038a1691506370a0823190602401602060405180830381865afa158015610588573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ac919061105b565b90508181116105bb575f6105c5565b6105c5828261109f565b92508215806105d357508383105b156105fb5760405163c7cdcdad60e01b815260048101849052602481018590526044016102f4565b5f6002819055546106179089906001600160a01b031683610666565b60408051888152602081018590526001600160a01b038a16917f749b57fa449fc66ef67e99bb9b6d38196128c361715ca92251fc57c331dd6dbc910160405180910390a2505095945050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916106c191906111cc565b5f604051808303815f865af19150503d805f81146106fa576040519150601f19603f3d011682016040523d82523d5f602084013e6106ff565b606091505b509150915081158061072d575080511580159061072d57508080602001905181019061072b91906111e7565b155b1561074b57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f8115806107755750826001600160a01b031684604001516001600160a01b0316145b156107935760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156107db573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107ff919061105b565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f0361093b578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb08308387816108865773fffd8963efd1fc6a506488495d951d5263988d2561088d565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156108f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109189190611206565b5050600380546001600160a01b0319908116909155600480549091169055610ae4565b856020015160ff16600303610acb575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa15801561098b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109af919061123e565b50915091505f80846109d457826001600160701b0316846001600160701b03166109e9565b836001600160701b0316836001600160701b03165b90925090505f6109fb896103e561128a565b905080610a0a846103e861128a565b610a149190611086565b610a1e838361128a565b610a2891906112a1565b9750610a388a8c5f01518b610666565b5f8087610a4657895f610a49565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610aa9575f80fd5b505af1158015610abb573d5f803e3d5ffd5b5050505050505050505050610ae4565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610b2c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b50919061105b565b610b5a919061109f565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610bbd916111cc565b5f604051808303815f865af19150503d805f8114610bf6576040519150601f19603f3d011682016040523d82523d5f602084013e610bfb565b606091505b5091509150811580610c295750805115801590610c29575080806020019051810190610c2791906111e7565b155b15610c4757604051631fa04fcd60e11b815260040160405180910390fd5b825f03610c55575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610cac91906111cc565b5f604051808303815f865af19150503d805f8114610ce5576040519150601f19603f3d011682016040523d82523d5f602084013e610cea565b606091505b50909250905081158061072d575080511580159061072d57508080602001905181019061072b91906111e7565b5f8083601f840112610d27575f80fd5b50813567ffffffffffffffff811115610d3e575f80fd5b602083019150836020828501011115610d55575f80fd5b9250929050565b5f805f8060608587031215610d6f575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115610d93575f80fd5b610d9f87828801610d17565b95989497509550505050565b5f805f60408486031215610dbd575f80fd5b83359250602084013567ffffffffffffffff811115610dda575f80fd5b610de686828701610d17565b9497909650939450505050565b6001600160a01b0381168114610e07575f80fd5b50565b5f8060408385031215610e1b575f80fd5b8235610e2681610df3565b946020939093013593505050565b5f805f805f60808688031215610e48575f80fd5b8535610e5381610df3565b945060208601359350604086013567ffffffffffffffff80821115610e76575f80fd5b818801915088601f830112610e89575f80fd5b813581811115610e97575f80fd5b896020606083028501011115610eab575f80fd5b96999598505060200195606001359392505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715610ef757610ef7610ec0565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715610f2657610f26610ec0565b604052919050565b803560ff81168114610f3e575f80fd5b919050565b5f805f6060808587031215610f56575f80fd5b8435610f6181610df3565b9350602085810135935060408087013567ffffffffffffffff80821115610f86575f80fd5b818901915089601f830112610f99575f80fd5b813581811115610fab57610fab610ec0565b610fb9858260051b01610efd565b8181528581019250606090910283018501908b821115610fd7575f80fd5b928501925b818410156110365786848d031215610ff2575f80fd5b610ffa610ed4565b843561100581610df3565b8152611012858801610f2e565b878201528585013561102381610df3565b8187015283529286019291850191610fdc565b809750505050505050509250925092565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561106b575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561109957611099611072565b92915050565b8181038181111561109957611099611072565b5f602082840312156110c2575f80fd5b81356110cd81610df3565b9392505050565b6001600160a01b0385811682526020808301869052606060408085018290528482018690525f93919287929160808701865b8981101561115257853561111981610df3565b8516825260ff61112a878601610f2e565b16848301528286013561113c81610df3565b8516828401529486019490860190600101611106565b509b9a5050505050505050505050565b5f5b8381101561117c578181015183820152602001611164565b50505f910152565b60018060a01b0384168152826020820152606060408201525f82518060608401526111b6816080850160208701611162565b601f01601f191691909101608001949350505050565b5f82516111dd818460208701611162565b9190910192915050565b5f602082840312156111f7575f80fd5b815180151581146110cd575f80fd5b5f8060408385031215611217575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114610f3e575f80fd5b5f805f60608486031215611250575f80fd5b61125984611228565b925061126760208501611228565b9150604084015163ffffffff8116811461127f575f80fd5b809150509250925092565b808202811582820484141761109957611099611072565b5f826112bb57634e487b7160e01b5f52601260045260245ffd5b50049056fea264697066735822122058b9cca1f9e18c8327cacc3dbb1bc03c4210ec350e6f363ece9e4addad853ee264736f6c63430008180033"
