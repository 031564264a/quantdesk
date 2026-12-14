"""ds_scout_forensics_sonic（scout / bot-tx-forensics 型）

notes/earners の sonic の稼ぎ手3アドレスについて、証拠 tx と直近 600 ブロックの Transfer ログから
receipt を取り、送信者のトークン収支を時系列で分解する。片側だけ（入金・報酬受け取り）を除き、
両側の取引で 1 件 0.05 ドル以上・2 回以上の相手だけを earner として返す。自己完結。
"""
import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "sonic"
CALLER = "ds_scout_forensics_sonic"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CHUNK = 200
WINDOW = 600          # Sonic は約 1 秒ブロックなので約 10 分
MAX_TX = 20
MIN_PROFIT_USD = 0.05
MIN_COUNT = 2

# notes/earners の sonic の稼ぎ手（address -> 呼び出し先コントラクト）
TARGETS = {
    "0x7d306f6acaf1fc95918239dc58d4ee72cb9ca2a7": "0x6131b5fae19ea4f9d964eac0408e4408b66337b5",
    "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3": "0xe4ba08712c404042b8eefc3fdf3b603c977500df",
    "0x86de987cc388c402b27ab4a1169f76a7dca79649": "0x9282a6c62932431b127753c1cd2ac4f6cc4cfd49",
}
SEED_TXS = [
    "0xe5e4fec7ce26a65caf43fff7bce9f1c47d5c0116d27b07a11bcbb87e784195c6",
    "0xa012ddc123469b3fa824a5428ac3f3ee23cbaa4851ff071e7abd9a2d101272c7",
    "0xc96d31e725000d3a33d18c9e14009ad04126e14be2c0b426035a79a573796f31",
    "0x376d5a82284f838eea37943bd7ec7c2f0729c6fde6b99032b3dcfe4b4018ac75",
    "0x4e05a49ce8e50a980f552063b531bfb0b279fa6ba070fbd94943e9993df38020",
    "0x53eebe16c8cca50bfa16ee2482aebdb0a0359f7d4e58d8ae8d3d3612ec693501",
]
# Sonic のラップドネイティブ（wS）。ガス代のネイティブ価格に使う
NATIVE_WRAPPED = "0x039e2fb66102314ce7b64ce5ce409bc18104757b"

_price_cache = {}
_dec_cache = {}


def pad(addr):
    return "0x" + "0" * 24 + addr[2:].lower()


def rpc(method, params):
    r = requests.post(f"{RELAY}/research/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=25)
    j = r.json()
    if "result" not in j or j["result"] is None:
        raise RuntimeError(str(j.get("error", "no result"))[:200])
    return j["result"]


def token_price(addr):
    """Dexscreener の実価格（chainId=sonic のみ）。取れなければ None。"""
    a = addr.lower()
    if a in _price_cache:
        return _price_cache[a]
    p = None
    try:
        r = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{a}", timeout=20)
        for pr in (r.json().get("pairs") or []):
            if pr.get("chainId") != "sonic":
                continue
            try:
                v = float(pr.get("priceUsd"))
            except (TypeError, ValueError):
                continue
            if v > 0:
                p = v
                break
    except Exception:  # noqa: BLE001
        p = None
    _price_cache[a] = p
    return p


def token_decimals(addr):
    a = addr.lower()
    if a in _dec_cache:
        return _dec_cache[a]
    d = None
    try:
        res = rpc("eth_call", [{"to": a, "data": "0x313ce567"}, "latest"])
        val = int(res, 16)
        if 0 <= val <= 36:
            d = val
    except Exception:  # noqa: BLE001
        d = None
    _dec_cache[a] = d
    return d


def gas_usd(receipt, native_price):
    try:
        used = int(receipt.get("gasUsed", "0x0"), 16)
        price = int(receipt.get("effectiveGasPrice") or "0x0", 16)
        if price == 0:
            tx = rpc("eth_getTransactionByHash", [receipt.get("transactionHash")])
            price = int(tx.get("gasPrice") or "0x0", 16)
        if native_price is None or used == 0 or price == 0:
            return None
        return used * price / 1e18 * native_price
    except Exception:  # noqa: BLE001
        return None


def parse_receipt(sender, receipt, native_price):
    """送信者視点で Transfer ログを分解する。
    注意：WETH/wS の unwrap でネイティブを受け取る場合、ネイティブ残高はログに出ないため
    流入が過小評価される（落とし穴）。
    """
    inflow, outflow = {}, {}
    order = []
    for lg in receipt.get("logs", []):
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER_TOPIC:
            continue
        try:
            frm = "0x" + topics[1][-40:].lower()
            to = "0x" + topics[2][-40:].lower()
            val = int(lg.get("data", "0x0"), 16)
        except Exception:  # noqa: BLE001
            continue
        if val == 0:
            continue
        tok = (lg.get("address") or "").lower()
        if to == sender:
            inflow[tok] = inflow.get(tok, 0) + val
            order.append("in:" + tok)
        if frm == sender:
            outflow[tok] = outflow.get(tok, 0) + val
            order.append("out:" + tok)

    inflow_usd = 0.0
    outflow_usd = 0.0
    unpriced = 0
    flows = []
    for tok, raw in inflow.items():
        dec = token_decimals(tok)
        px = token_price(tok)
        if dec is None or px is None:
            unpriced += 1
            continue
        usd = raw / (10 ** dec) * px
        inflow_usd += usd
        flows.append({"dir": "in", "token": tok, "usd": round(usd, 4)})
    for tok, raw in outflow.items():
        dec = token_decimals(tok)
        px = token_price(tok)
        if dec is None or px is None:
            unpriced += 1
            continue
        usd = raw / (10 ** dec) * px
        outflow_usd += usd
        flows.append({"dir": "out", "token": tok, "usd": round(usd, 4)})

    base = {"unpriced": unpriced, "inflow_usd": round(inflow_usd, 4),
            "outflow_usd": round(outflow_usd, 4), "first_flow": order[:4]}
    if unpriced > 0 or inflow_usd <= 0 or outflow_usd <= 0:
        base["bidirectional"] = False
        return base
    g = gas_usd(receipt, native_price)
    if g is None:
        base["bidirectional"] = True
        base["gas_usd"] = None
        base["net_usd"] = None
        return base
    net = inflow_usd - outflow_usd - g
    base["bidirectional"] = True
    base["gas_usd"] = round(g, 6)
    base["net_usd"] = round(net, 4)
    base["flows"] = flows[:12]
    return base


def step(state):
    _price_cache.clear()
    errors = 0
    errors_detail = []
    native_price = token_price(NATIVE_WRAPPED)

    head = None
    blocks_scanned = 0
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        errors += 1
        errors_detail.append("head:" + str(e)[:120])

    tx_hashes = list(dict.fromkeys(SEED_TXS))
    if head is not None:
        frm_topics = [pad(a) for a in TARGETS]
        start = max(0, head - WINDOW + 1)
        b = start
        while b <= head and len(tx_hashes) < MAX_TX:
            tb = min(head, b + CHUNK - 1)
            try:
                logs = rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(tb),
                                            "topics": [TRANSFER_TOPIC, frm_topics]}])
                blocks_scanned += tb - b + 1
                for lg in logs:
                    h = lg.get("transactionHash")
                    if h and h not in tx_hashes and len(tx_hashes) < MAX_TX:
                        tx_hashes.append(h)
            except Exception as e:  # noqa: BLE001
                errors += 1
                if len(errors_detail) < 10:
                    errors_detail.append(f"getLogs:{b}-{tb}:" + str(e)[:100])
            b = tb + 1

    tx_hashes = tx_hashes[:MAX_TX]
    per_target = {a.lower(): {"contract": c, "count": 0, "profit": 0.0, "txs": [],
                              "one_sided": 0, "unpriced": 0, "gas_sum": 0.0}
                  for a, c in TARGETS.items()}
    analyzed = 0
    positive = 0
    total_net = 0.0

    for h in tx_hashes:
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
            if not rc or int(rc.get("status", "0x0"), 16) != 1:
                continue
            sender = (rc.get("from") or "").lower()
            if not sender:
                tx = rpc("eth_getTransactionByHash", [h])
                sender = (tx.get("from") or "").lower()
            if sender not in per_target:
                continue
            pt = per_target[sender]
            analyzed += 1
            res = parse_receipt(sender, rc, native_price)
            entry = {"chain": CHAIN, "tx": h, "sender": sender, "contract": pt["contract"],
                     "block": int(rc.get("blockNumber", "0x0"), 16),
                     "tx_index": int(rc.get("transactionIndex", "0x0"), 16),
                     "inflow_usd": res.get("inflow_usd"), "outflow_usd": res.get("outflow_usd"),
                     "bidirectional": res.get("bidirectional"), "unpriced": res.get("unpriced", 0),
                     "first_flow": res.get("first_flow")}
            if res.get("bidirectional") and res.get("net_usd") is not None:
                entry["gas_usd"] = res["gas_usd"]
                entry["net_usd"] = res["net_usd"]
                entry["flows"] = res.get("flows", [])
                if res["net_usd"] > 0:
                    positive += 1
                total_net += res["net_usd"]
                pt["gas_sum"] += res["gas_usd"] or 0.0
                pt["txs"].append(entry)
                if res["net_usd"] >= MIN_PROFIT_USD:
                    pt["count"] += 1
                    pt["profit"] += res["net_usd"]
            elif res.get("bidirectional") and res.get("net_usd") is None:
                pt["unpriced"] += 1
                pt["txs"].append(entry)
            elif res.get("unpriced", 0) > 0:
                pt["unpriced"] += 1
                pt["txs"].append(entry)
            else:
                pt["one_sided"] += 1
                pt["txs"].append(entry)
        except Exception as e:  # noqa: BLE001
            errors += 1
            if len(errors_detail) < 10:
                errors_detail.append(f"receipt:{h[:14]}:" + str(e)[:100])

    earners = []
    detail = []
    for addr, pt in per_target.items():
        detail.append({"address": addr, "contract": pt["contract"], "analyzed": len(pt["txs"]),
                       "count_ge_005": pt["count"], "profit_ge_005": round(pt["profit"], 4),
                       "one_sided": pt["one_sided"], "unpriced": pt["unpriced"],
                       "txs": pt["txs"][:6]})
        if pt["count"] >= MIN_COUNT:
            earners.append({
                "chain": CHAIN,
                "address": addr,
                "contract": pt["contract"],
                "method": "tx-forensics: receipt の Transfer を送信者視点で両側分解（受取×Dexscreener実価格−支払×同実価格−実測ガス）。観測窓 " + str(WINDOW) + " ブロック",
                "count_24h": pt["count"],
                "est_profit_usd_24h": round(pt["profit"], 4),
                "gas_usd_avg": round(pt["gas_sum"] / max(1, len([t for t in pt["txs"] if t.get("net_usd") is not None])), 6),
                "speed_race": "unknown",
                "evidence_tx": [t["tx"] for t in pt["txs"] if t.get("net_usd") is not None][:3],
            })
    earners = sorted(earners, key=lambda x: x["est_profit_usd_24h"], reverse=True)[:10]

    return {
        "opportunities": analyzed,
        "est_net_usd": round(total_net, 4),
        "positive": positive,
        "errors": errors,
        "errors_detail": errors_detail[:10],
        "earners": earners,
        "earners_count": len(earners),
        "forensics": detail,
        "txs_seen": len(tx_hashes),
        "blocks_scanned": blocks_scanned,
        "native_price_usd": native_price,
        "window_blocks": WINDOW,
    }
