"""fb_keeper_enosys_flr：Enosys Loans（Flare、Liquity v2 と同じ作り）の割れた Trove の清算を呼ぶと出る報酬（担保の 0.5% ＋ 固定の 0.1 WFLR）。元手なし。paper。

作り手：builder-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：TroveManager.batchLiquidateTroves(ids) は誰でも呼べる。借入は Stability Pool が払うので、呼ぶ人は元手を出さない。値段・下限・利息はプロトコルが自分で計算する。
まねた相手（調査役のノート notes/earners/2026-12-23-flare-enosys-trove-liquidation.md。148 日で 112 件・全員で約 9,170 ドル）：
  0x6d5c06041043e31487bfa86f05bf5b6ddf652ff4：0xf1db4a480c24373b5622dea62b78297286266bd0d1ea7deefc800251ebf65c77（ブロック 74,495,101、FXRP 1,000 枚 ＋ 0.1 WFLR が届いた）
  ほか：0xb7080c5727a6c9cb15627a30f5288f78ba9b7f29deb033db9c24238cb253a193（FXRP 486）、0x2775e7d22ad431443ae5055efebc1258a72c7470ac7aa7cb137809d7fceb72b5（WFLR 20,395）
正直な限界：10-12 から後は、ほとんどが値段の更新と同じブロックで取られている。1 ブロック（約 1.2 秒）前から開いていたのは額で約 1 割だけで、それも次のブロックには無い。
  30 秒おきのこの単位は、大半を取り逃すのが普通。くわしい数字は notes/fb の同じ名前のノート。
やること（30 秒ごと）：
  1. 4 つの市場の全部の Trove（12-23 に 84・34・27・24 個）を、1 回の eth_call の中で batchLiquidateTroves に渡し、そのあとの状態（清算済みか）を読む。＝ どれが割れているかが 1 回で分かる。
  2. 割れた Trove があれば、その id だけで本番と同じ取引（live/Contract.sol の liquidate）を試算する。FXRP の売り道は 2 つ試して多い方。利益は owner に届く WFLR − ガス代。
  3. TroveManager のログから、だれがどのブロックで取ったか、先に試算でプラスを出していたか（won / lost / unknown）、割れてから取られるまでのブロック数を残す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_enosys_flr"
CHAIN = "flr"
RELAY = "http://127.0.0.1:8545/paper/flr"

WFLR = "0x1d80c49bbbcd1c0911346656b529df9e5c2f783d"
FXRP = "0xad552a648c74d49e10027ab8a618a3ad4901c5be"        # 6 桁
STXRP = "0x4c18ff3c89632c3dd62e796c0afa5c07c4c1b2b3"       # 6 桁
SFLR = "0x12e605bc104e93b45e1ad99f9e555f659051c2bb"        # 18 桁
USDT0 = "0xe7cd86e13ac4309349f30b3435a9d337750fc82d"       # 6 桁
# 市場：（名前, TroveManager, PriceFeed, 清算の境目 %）。番地は調査役のノートと 12-23 の eth_call
MARKETS = [
    ("FXRP", "0xc46e7d0538494feb82b460b9723daba0508c8fb1", "0xfc35d431ce1445b9c79ff38594ef454618d2ec49", 110),
    ("WFLR", "0xb6cb0c5301d4e6e227ba490cee7b92eb954ac06d", "0xbcb5420d7f6346db739a7c49fc90ab37553b68dc", 120),
    ("stXRP", "0x3866d5ea3c04a1371d8c6f75529064455eb43220", "0x030cfe7bed11e0cba106b4c5fff8edae793653a7", 160),
    ("sFLR", "0xb7997ecdce5db9036c54e128d9efbcdcdc7c9303", "0x051699d88ab204c4c848e89a1b439d4d9887460e", 125),
]
PRICE_POOL = "0x19228319d394d871e78e428286418c5df3b9d857"  # WFLR/USDT0（Algebra 型なので globalState）。ドル換算にも使う
# 売るプール：stXRP/FXRP・WFLR/FXRP・FXRP/USDT0・WFLR/USDT0・sFLR/WFLR。どれも Algebra 型（工場 0x805488da…）。token0・token1・工場・残高を 12-23 に読んだ
POOLS = ["0x2a91d9296ee2fe4139b49c7071b2f29f59a9f9ae", "0x9f6c46f190351275e47d7ad8d3f2c9487569211e", "0x927485d88a66253c63af9163dca5f21c25a57393",
         PRICE_POOL, "0x019b44755d79df3f75611c1c98a60ceba3632fc0"]
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
DRY_ADDR = "0x00000000000000000000000000000000000fb1d8"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MIN_NET_USD = 0.1
SIM_GAS = 30_000_000
GAS_FIXED, GAS_TROVE = 1_500_000, 700_000                   # eth_estimateGas が使えないときの目安
MAX_BATCH = 12                                             # 1 取引に入れる Trove の数
MAX_INTENTS = 3                                            # 送る係が 1 回に読む依頼の数
IDS_TTL = 600                                              # Trove の一覧と余裕の読み直し
RESEND_SEC = 60                                            # 同じ中身の依頼は、この秒数たつか、ガス価格が 2 割下がるまで出し直さない
STUDY_SEC = 120
LOG_CHUNK = 900
WATCH_BLOCKS = 60                                          # この幅の中に見た回があれば「見ていた」とする（30 秒 ≒ 25 ブロック）
BACK = (1, 2, 5, 10, 30, 60)                                     # 取られた Trove が、何ブロック前から割れていたかを試すブロック
LIQUIDATED = 3                                             # getTroveStatus：closedByLiquidation
OP_LIQUIDATE = 5                                           # TroveOperation の 1 語目

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"Liquidation(uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
T_OP = "0x" + kec(b"TroveOperation(uint256,uint8,uint256,uint256,uint256,int256,uint256,int256)").hex()
S_BATCH = sel("batchLiquidateTroves(uint256[])")
S_COUNT = sel("getTroveIdsCount()")
S_ID_AT = sel("getTroveFromTroveIdsArray(uint256)")
S_STATUS = sel("getTroveStatus(uint256)")
S_ICR = sel("getCurrentICR(uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_STATE = sel("globalState()")
S_FEED = sel("fetchPrice()")
S_LIQ = sel("liquidate(uint256,uint256[],bool,uint256)")
NOTHING = sel("NothingToLiquidate()")
REVERT_KIND = {
    "0x" + NOTHING.hex(): ("no_opportunity", "NothingToLiquidate"),
    "0x" + sel("NotEnough(uint256,uint256)").hex(): ("sim_negative", "NotEnough"),
    "0x" + sel("NotAllSold(uint256)").hex(): ("sim_revert_route", "NotAllSold"),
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

def eth_call(tx, block="latest", override=None):
    return bytes.fromhex(rpc("eth_call", [tx, block] + ([override] if override else []), 30)[2:])


def multicall(calls, block="latest"):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    ret = eth_call({"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, block)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], ret)[0]]


def num(b):
    return int.from_bytes(b[:32], "big")


def u256(*xs):
    return b"".join(int(x).to_bytes(32, "big") for x in xs)


def flr_usd():
    p = num(eth_call({"to": PRICE_POOL, "data": "0x" + S_STATE.hex()}))
    p = (p / 2 ** 96) ** 2 * 1e12
    return p if 1e-4 < p < 10 else 0.0


def load_ids(state, now, block="latest"):
    """全部の Trove の id（文字列）を市場ごとに読み、いちばん割れに近い Trove の担保の割合も残す。→ 件数が読めなかった市場の名前"""
    if state.get("ids") and now - state.get("ids_t", 0) < IDS_TTL:
        return
    head = multicall([(m[1], S_COUNT) for m in MARKETS] + [(m[2], S_FEED) for m in MARKETS], block)
    counts = [num(b) if ok and len(b) >= 32 else None for ok, b in head[:len(MARKETS)]]
    if not any(counts) or max(n or 0 for n in counts) > 5000:
        raise ValueError("market_config_bad")
    got = multicall([(m[1], S_ID_AT + u256(i)) for m, n in zip(MARKETS, counts) for i in range(n or 0)], block)
    if not all(ok for ok, _ in got):
        raise ValueError("market_config_bad")
    old, ids, k = state.get("ids") or [[] for _ in MARKETS], [], 0
    for i, n in enumerate(counts):                         # 12-27：件数が読めない市場は 0 件とみなさず、前の一覧のまま見続け、1 分後に読み直す
        ids.append([str(num(b)) for _, b in got[k:k + n]] if n is not None else old[i])
        k += n or 0
    state["ids"], state["ids_t"] = ids, now if None not in counts else now - IDS_TTL + 60
    try:                                                   # 見るだけの目安。清算できるかの判定には使わない
        price = [num(b) if ok else 0 for ok, b in head[len(MARKETS):]]
        icr = multicall([(m[1], S_ICR + u256(t, p)) for m, p, part in zip(MARKETS, price, ids) for t in part], block)
        near, k = {}, 0
        for m, part in zip(MARKETS, ids):
            vals = [num(b) / 1e16 for ok, b in icr[k:k + len(part)] if ok and len(b) >= 32]
            k += len(part)
            near[m[0]] = {"lowest_icr_pct": round(min(vals), 1) if vals else None, "liquidated_below_pct": m[3]}
        state["nearest"] = near
    except Exception:  # noqa: BLE001
        state["nearest"] = None
    return [m[0] for m, n in zip(MARKETS, counts) if n is None]


def find_broken(ids, block="latest"):
    """全部の id を各市場の batchLiquidateTroves に渡し、同じ eth_call の中で状態を読み直す。→ ([市場ごとの割れた id], [市場ごとの取り消しの名前])"""
    calls, dead = [], lambda r: r[0] and len(r[1]) >= 32 and num(r[1]) == LIQUIDATED
    for m, part in zip(MARKETS, ids):
        calls += [(m[1], S_BATCH + encode(["uint256[]"], [[int(t) for t in part]]))] + [(m[1], S_STATUS + u256(t)) for t in part]
    ret, k, broken, why = multicall(calls, block), 0, [], []
    for part in ids:
        ok, b = ret[k]
        rows = ret[k + 1:k + 1 + len(part)]
        k += 1 + len(part)
        broken.append([t for t, r in zip(part, rows) if dead(r)] if ok else [])
        why.append("" if ok or not part or b[:4] == NOTHING else ("0x" + b[:4].hex() if len(b) >= 4 else "revert_no_data"))
    if any(broken):                                        # 12-27：一覧が古いと、前から清算済みの Trove が混ざる。いまの状態も読み、いま割れたものだけ残す
        was = iter(multicall([(m[1], S_STATUS + u256(t)) for m, part in zip(MARKETS, broken) for t in part], block))
        broken = [[t for t, r in zip(part, was) if not dead(r)] for part in broken]
    return broken, why


# ---------- 試算 ----------

def liq_data(market, ids, via, min_out):
    """本番で送るのと同じ calldata。via は FXRP を USDT0 を通して売るか。"""
    return S_LIQ + encode(["uint256", "uint256[]", "bool", "uint256"], [market, [int(t) for t in ids], bool(via), min_out])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slots = [DRY_OWNER, WFLR] + [m[1] for m in MARKETS] + POOLS + [STXRP, FXRP, USDT0, SFLR]
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate(slots)}}}


def simulate(market, ids, block="latest"):
    """本番と同じ取引を試す。→ (owner に届く WFLR（wei）, USDT0 を通すか)。FXRP・stXRP の市場は 2 つの売り道の多い方。両方だめなら最後の取り消しを投げる。"""
    best, err = None, None
    for via in ((False, True) if market in (0, 2) else (False,)):
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(market, ids, via, 1).hex(), "gas": hex(SIM_GAS)}
        try:
            got = num(eth_call(tx, block, dry_override()))
        except RpcError as e:
            err = e
            continue
        if best is None or got > best[0]:
            best = (got, via)
    if best is None:
        raise err
    return best


def gas_of(market, ids, via):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(market, ids, via, 1).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16), 0
    except Exception:  # noqa: BLE001
        return GAS_FIXED + GAS_TROVE * len(ids), 1


def min_out_for(got, cost):
    """本番の下限：試算の半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に試算が届かないときは None（依頼を出さない）。"""
    return None if got < cost * 3 // 2 else max(1, got // 2, cost * 3 // 2)


# ---------- 相手 ----------

def liquidations(logs):
    """TroveManager のログ → [(ブロック, 位置, tx, [清算された id])]。"""
    by = {}
    for lg in logs:
        k = (int(lg["blockNumber"], 16), int(lg["transactionIndex"], 16), lg["transactionHash"])
        x = by.setdefault(k, {"liq": 0, "ids": []})
        if lg["topics"][0] == T_LIQ:
            x["liq"] = 1
        elif lg["topics"][0] == T_OP and int(lg["data"][2:66], 16) == OP_LIQUIDATE:
            x["ids"].append(str(int(lg["topics"][1], 16)))
    return [(*k, x["ids"]) for k, x in sorted(by.items()) if x["liq"]]


def open_since(market, ids, blk):
    """取られた Trove のうち、何ブロック前に清算できたか（相手の分。自分の成績には数えない）。→ {何ブロック前: [数, WFLR]}"""
    out = {}
    for n in BACK:
        try:
            part = [ids if i == market else [] for i in range(len(MARKETS))]
            broken = find_broken(part, hex(blk - n))[0][market]
            out[str(n)] = [len(broken), round(simulate(market, broken, hex(blk - n))[0] / 1e18, 3) if broken else 0]
        except Exception as e:  # noqa: BLE001
            out[str(n)] = ["unreadable", classify_revert(e)[1]]
            break
        if not broken:
            break
    return out


def study(state, head, res):
    """だれがいつ取ったか。先に試算でプラスを出していた → won_race、見ていたのに割れが見えないうちに取られた → lost_race、その間を見ていなかった → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    fwd = state.setdefault("fwd", [max(0, head - LOG_CHUNK)] * len(MARKETS))
    for i, m in enumerate(MARKETS):
        to = min(head, fwd[i] + LOG_CHUNK - 1)
        if fwd[i] > to:
            continue
        try:
            taken = liquidations(rpc("eth_getLogs", [{"address": m[1], "fromBlock": hex(fwd[i]), "toBlock": hex(to)}], 30) or [])
        except Exception as e:  # noqa: BLE001             # 12-27：中身まで読めてから先へ進める（壊れたログのときは、次の回に同じ所を読み直す）
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            continue
        fwd[i] = to + 1
        for blk, idx, tx, ids in taken:
            state["ids_t"] = 0                             # 一覧が変わった
            row = {"market": m[0], "block": blk, "index": idx, "tx": tx, "n": len(ids), "won_race": 0, "lost_race": 0, "unknown": 0, "blocks_open": []}
            watched = any(blk - WATCH_BLOCKS <= h < blk for h in state.get("heads") or [])
            for t in ids:
                ep = state.setdefault("open", {}).pop(f"{i}:{t}", None)
                k = "won_race" if ep and ep["block"] < blk else "lost_race" if watched else "unknown"
                row[k] += 1
                cum[k] += 1
                row["blocks_open"].append(blk - ep["block"] if ep and ep["block"] < blk else None)
                if k == "lost_race":
                    fail(res, "race_lost")
            try:
                row["by"] = (rpc("eth_getTransactionByHash", [tx]) or {}).get("from")
            except Exception:  # noqa: BLE001
                pass
            row["open_before"] = open_since(i, ids, blk)
            state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def ask(state, res, market, ids, row, now, gas_price):
    """送る係への依頼。同じ中身は、時間がたつかガス価格が下がるまで出し直さない。"""
    mo = min_out_for(row["got"], row["cost"])
    key = f"{market}:" + ",".join(sorted(ids))
    old = (state.get("asked") or {}).get(key)
    if mo is None or len(res.get("intents") or []) >= MAX_INTENTS or (old and now - old["t"] < RESEND_SEC and gas_price > old["g"] * 0.8):
        return
    state["asked"] = {**{k: v for k, v in (state.get("asked") or {}).items() if now - v["t"] < 3600}, key: {"t": now, "g": gas_price}}
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Enosys Loans {MARKETS[market][0]} の Trove {len(ids)} 個の清算 純益 {row['net_usd']:.2f} ドル",
                                          "data": "0x" + liq_data(market, ids, row["via_usdt"], mo).hex()})


def _step(state, res):
    t0 = time.time()
    res["sim_positive_now"] = 0
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        for name in load_ids(state, t0) or []:
            fail(res, "rpc_denied", name + " の Trove の数が読めない（前の一覧で見る）")
    except ValueError as e:
        res["errors"] += 1
        fail(res, str(e), "Trove の一覧が読めない")
        if not state.get("ids"):                           # 12-27：前の一覧があれば、それで見続ける
            return
    broken, why = find_broken(state["ids"])
    state["heads"] = (state.get("heads") or [])[-59:] + [head]
    for m, w in zip(MARKETS, why):
        if w:
            fail(res, "sim_revert_protocol", f"{m[0]}:{w}")
    live = {f"{i}:{t}" for i, part in enumerate(broken) for t in part}
    # もう割れていないものは忘れる。ただし取られて消えたものは、相手の記録（study）が読むまで残す
    state["open"] = {k: v for k, v in (state.get("open") or {}).items() if k in live or head - v["last"] < 600}
    rows = []
    if live:
        usd, gas_price = flr_usd(), int(rpc("eth_gasPrice", []), 16)
        res["gwei"], res["flr_usd"] = round(gas_price / 1e9, 4), round(usd, 6)
        for i, part in enumerate(broken):
            for j in range(0, len(part), MAX_BATCH):
                ids = part[j:j + MAX_BATCH]
                fresh = [t for t in ids if f"{i}:{t}" not in state["open"]]
                res["opportunities"] += len(fresh)
                row = {"market": MARKETS[i][0], "block": head, "n": len(ids), "ids": [hex(int(t))[:12] for t in ids]}
                rows.append(row)
                if not usd:
                    fail(res, "price_unreliable")
                    continue
                try:
                    got, via = simulate(i, ids)
                except Exception as e:  # noqa: BLE001
                    kind, name = classify_revert(e)
                    fail(res, kind, f"{MARKETS[i][0]}:{name}")
                    row["result"] = name
                    continue
                gas, guess = gas_of(i, ids, via)
                cost = gas * gas_price
                net = (got - cost) / 1e18 * usd
                row.update({"wflr": round(got / 1e18, 3), "via_usdt": via, "gas": gas, "gas_guess": guess, "gas_usd": round(cost / 1e18 * usd, 4), "net_usd": round(net, 4), "result": "sim_ok"})
                if net < MIN_NET_USD:
                    fail(res, "sim_negative" if net <= 0 else "dust_skipped")
                    continue
                res["sim_positive_now"] += 1
                ask(state, res, i, ids, {**row, "got": got, "cost": cost}, t0, gas_price)
                for t in ids:
                    state["open"].setdefault(f"{i}:{t}", {"block": head})["last"] = head
                if fresh:                                  # 同じ Trove の機会は 1 回だけ、新しい分の割合で数える
                    res["sim_positive_step"] += 1
                    res["positive"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + net * len(fresh) / len(ids), 6)
        state["seen"] = (state.get("seen") or [])[-19:] + rows
    else:
        fail(res, "no_opportunity")
    if live or t0 - state.get("study_t", 0) >= STUDY_SEC:
        state["study_t"] = t0
        study(state, head, res)
    res.update({"head": head, "troves": {m[0]: len(p) for m, p in zip(MARKETS, state["ids"])}, "broken_now": len(live), "nearest": state.get("nearest"), "candidates": rows,
                "seen": (state.get("seen") or [])[-3:], "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        if not kind.startswith("rpc_"):
            res["errors"] += 1
        fail(res, kind, name)
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# EnosysLiquidator の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100b1575f3560e01c80638ae6e7501161006e5780638ae6e750146100e55780638da5cb5b146101465780639ab83a4114610158578063a9d3c87f1461016b578063ac4afa381461017e578063b2e1c7f714610191575f80fd5b806327663cc2146100b55780632c8958f6146100e55780633d39c260146100fa5780635f90d5321461010d5780637a4e4ecf14610120578063887f93bf14610133575b5f80fd5b600b546100c8906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100f86100f33660046108b9565b6101b2565b005b6100c8610108366004610932565b6102a3565b600c546100c8906001600160a01b031681565b6100f861012e366004610960565b6102c2565b600e546100c8906001600160a01b031681565b5f546100c8906001600160a01b031681565b6001546100c8906001600160a01b031681565b600d546100c8906001600160a01b031681565b6100c861018c366004610932565b610380565b6101a461019f366004610997565b61038f565b6040519081526020016100dc565b600f546001600160a01b0316331415806101d55750600f546001600160a01b0316155b156101f357604051636f61f64160e01b815260040160405180910390fd5b6010546001600160a01b031663a9059cbb335f87136102125785610214565b865b6040516001600160e01b031960e085901b1681526001600160a01b03909216600483015260248201526044016020604051808303815f875af115801561025c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102809190610a29565b61029d57604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b600281600481106102b2575f80fd5b01546001600160a01b0316905081565b5f546001600160a01b031633146102ec576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af115801561033b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061035f9190610a29565b61037c57604051631fa04fcd60e11b815260040160405180910390fd5b5050565b600681600581106102b2575f80fd5b5f80546001600160a01b031633146103ba576040516330cd747160e01b815260040160405180910390fd5b600286600481106103cd576103cd610a4b565b0154604051633bd269ad60e21b81526001600160a01b039091169063ef49a6b4906103fe9088908890600401610a5f565b5f604051808303815f87803b158015610415575f80fd5b505af1158015610427573d5f803e3d5ffd5b505050508560020361044a57600b5461044a905f906001600160a01b031661060f565b8515806104575750856002145b156104af57821561049757600c5461047a906002906001600160a01b031661060f565b600d54610492906003906001600160a01b031661060f565b6104af565b600c546104af906001906001600160a01b031661060f565b856003036104cf57600e546104cf906004906001600160a01b031661060f565b6001546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610515573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105399190610a96565b905081811080610547575080155b1561057457604051638b29af5960e01b815260048101829052602481018390526044015b60405180910390fd5b6001545f5460405163a9059cbb60e01b81526001600160a01b0391821660048201526024810184905291169063a9059cbb906044016020604051808303815f875af11580156105c5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105e99190610a29565b61060657604051631fa04fcd60e11b815260040160405180910390fd5b95945050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610653573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106779190610a96565b9050805f0361068557505050565b5f6006846005811061069957610699610a4b565b015f9054906101000a90046001600160a01b031690505f836001600160a01b0316826001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa1580156106f6573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061071a9190610aad565b601080546001600160a01b038881166001600160a01b031992831617909255600f8054878416921682179055911691909114915063128acb08308386816107755773fffd8963efd1fc6a506488495d951d5263988d2561077c565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156107e3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108079190610ac8565b5050601080546001600160a01b0319908116909155600f805490911690556040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610869573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061088d9190610a96565b905080156108b15760405163214876d360e11b81526004810182905260240161056b565b505050505050565b5f805f80606085870312156108cc575f80fd5b8435935060208501359250604085013567ffffffffffffffff808211156108f1575f80fd5b818701915087601f830112610904575f80fd5b813581811115610912575f80fd5b886020828501011115610923575f80fd5b95989497505060200194505050565b5f60208284031215610942575f80fd5b5035919050565b6001600160a01b038116811461095d575f80fd5b50565b5f8060408385031215610971575f80fd5b823561097c81610949565b946020939093013593505050565b801515811461095d575f80fd5b5f805f805f608086880312156109ab575f80fd5b85359450602086013567ffffffffffffffff808211156109c9575f80fd5b818801915088601f8301126109dc575f80fd5b8135818111156109ea575f80fd5b8960208260051b85010111156109fe575f80fd5b6020830196508095505050506040860135610a188161098a565b949793965091946060013592915050565b5f60208284031215610a39575f80fd5b8151610a448161098a565b9392505050565b634e487b7160e01b5f52603260045260245ffd5b602080825281018290525f6001600160fb1b03831115610a7d575f80fd5b8260051b80856040850137919091016040019392505050565b5f60208284031215610aa6575f80fd5b5051919050565b5f60208284031215610abd575f80fd5b8151610a4481610949565b5f8060408385031215610ad9575f80fd5b50508051602090910151909290915056fea2646970667358221220302690f9295d4f67096e62849861323d2f11fad939911526b9883785b5253d6264736f6c63430008180033"
