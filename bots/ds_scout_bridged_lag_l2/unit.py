"""ds_scout_bridged_lag_l2（scout）：ブリッジ mint の直後に薄いプールで売買する主体を探す。

修正（2026-12-14 22:40 JST、判定役 notes/judge/latest.md の指示）:
1. 0x0 からの Transfer（mint）だけで「ブリッジ由来」と確定しない。その取引の to（呼び出し先）が
   チェーンの正規ブリッジ（L2 ゲートウェイ）のときだけ bridge_confirmed とし、それ以外は
   unknown_mint に分けて評価しない。
2. decimals を eth_call（decimals()）で確かめ、価格は dexscreener の「そのチェーン」のペアから、
   トークンが base か quote か（プールの向き）を確かめて取る（quote なら 1/priceUsd）。
3. 異常価格の取引は隔離する：受け取り評価額 / 支払い評価額 が 1.5 倍超（または 0.5 未満）の取引は
   価格の読み違いとみなし、純益に数えず isolated に記録する。既知のステーブルコインの価格が
   0.9〜1.1 ドルの外ならその取引は評価しない。
4. 純益は mint を own_funds として除いた送信者のトークン純増 × 実価格 − 実測ガス
   （gasUsed × effectiveGasPrice × ネイティブ実価格）。価格・ガスが取れない取引は unpriced /
   gas_unpriced に分け、純益に数えない。
5. scroll は eth_getLogs が API キーを要求するため対象から外した（取れなかった記録）。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
HEADERS = {"X-QD-Caller": "ds_scout_bridged_lag_l2"}

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO_TOPIC = "0x" + "0" * 64
ZERO_ADDR = "0x" + "0" * 40

CHAINS = ["base", "arbitrum", "optimism"]
DROPPED_CHAINS = {"scroll": "eth_getLogs requires an API key（中継の research レーンで取得不能）"}

# 各チェーンの正規ブリッジの L2 側ゲートウェイ（この addr が to の mint だけをブリッジ由来とみなす）
BRIDGES = {
    "base": {"0x4200000000000000000000000000000000000010"},
    "optimism": {"0x4200000000000000000000000000000000000010"},
    "arbitrum": {"0x096760f208390250649e3e8763348e783aef6662"},
}

DS_CHAIN = {"base": "base", "arbitrum": "arbitrum", "optimism": "optimism"}

STABLES = {
    "0x833589fcd6edb6e08f4c7c32d4f71b54bdA02913".lower(),  # USDC base
    "0xd9aaeC86B65D86f6A7B5B1b0c42FFA531710b6CA".lower(),  # USDbC base
    "0xaf88d065e77c8cC2239327C5EDb3A432268e5831".lower(),  # USDC arbitrum
    "0xFF970A61A04b1cA14834A43f5dE4533eBDDB5CC8".lower(),  # USDC.e arbitrum
    "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85".lower(),  # USDC optimism
    "0x7F5c764cBc14f9669B88837ca1490cCa17c31607".lower(),  # USDC.e optimism
}

WINDOW = 80          # 一度に見るブロック数（直近）
CHUNK = 20           # eth_getLogs の範囲
MAX_TXS = 25         # 1 チェーンで receipt を読む mint 取引の上限
MAX_PRICE_CALLS = 40 # dexscreener の呼び出し上限（1 step あたり）

_decimal_cache = {}
_price_cache = {}
_price_calls = 0


def _rpc(chain, method, params, timeout=20):
    r = requests.post(f"{RELAY}/research/{chain}", headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _int(x):
    if isinstance(x, int):
        return x
    if isinstance(x, str):
        return int(x, 16) if x.startswith("0x") else int(x)
    return 0


def token_decimals(chain, token):
    key = (chain, token.lower())
    if key in _decimal_cache:
        return _decimal_cache[key]
    d = None
    try:
        res = _rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=10)
        v = _int(res)
        if 0 <= v <= 36:
            d = v
    except Exception:  # noqa: BLE001
        d = None
    _decimal_cache[key] = d
    return d


def token_price_usd(chain, token):
    """dexscreener のそのチェーンのペアから USD 価格を取る。向き（base/quote）を確かめる。"""
    global _price_calls
    key = (chain, token.lower())
    if key in _price_cache:
        return _price_cache[key]
    if _price_calls >= MAX_PRICE_CALLS:
        return (None, None, None)
    _price_calls += 1
    out = (None, None, None)
    try:
        j = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{token}", timeout=15).json()
        best = None
        for p in (j.get("pairs") or []):
            if str(p.get("chainId", "")).lower() != DS_CHAIN.get(chain, chain):
                continue
            try:
                px = float(p.get("priceUsd") or 0)
            except Exception:  # noqa: BLE001
                continue
            if px <= 0:
                continue
            base = str((p.get("baseToken") or {}).get("address", "")).lower()
            quote = str((p.get("quoteToken") or {}).get("address", "")).lower()
            if base == token.lower():
                price, side = px, "base"
            elif quote == token.lower():
                price, side = 1.0 / px, "quote"
            else:
                continue
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
            if best is None or liq > best[0]:
                best = (liq, price, p.get("pairAddress"), side)
        if best is not None:
            out = (best[1], best[2], best[3])
    except Exception:  # noqa: BLE001
        out = (None, None, None)
    _price_cache[key] = out
    return out


def native_price_usd():
    key = "native_eth"
    if key in _price_cache:
        return _price_cache[key][0]
    px = None
    try:
        j = requests.get(
            "https://coins.llama.fi/prices/current/ethereum:0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
            timeout=15).json()
        for v in (j.get("coins") or {}).values():
            px = float(v.get("price"))
            break
    except Exception:  # noqa: BLE001
        px = None
    _price_cache[key] = (px, "llama:ethereum:weth", "base")
    return px


def step(state):
    global _price_calls
    _price_calls = 0
    t0 = time.time()

    errors = 0
    errors_detail = []
    chains_ok, chains_err = 0, 0
    blocks_scanned = 0
    mints_seen = 0
    mint_tokens = set()
    bridge_confirmed = 0
    unknown_mint = 0
    candidates = 0
    priced_swaps = 0
    unpriced = 0
    gas_unpriced = 0
    isolated = 0
    positive = 0
    total_net = 0.0
    pairs = set()
    earners = {}
    diag_isolated, diag_unknown, diag_unpriced = [], [], []
    last = state.setdefault("last_block", {})
    eth_usd = native_price_usd()

    for chain in CHAINS:
        try:
            head = _int(_rpc(chain, "eth_blockNumber", [], timeout=15))
        except Exception as e:  # noqa: BLE001
            errors += 1
            chains_err += 1
            errors_detail.append(f"{chain}:eth_blockNumber:{str(e)[:120]}")
            continue

        prev = int(last.get(chain, 0))
        start = head - WINDOW + 1
        if prev and prev + 1 > start:
            start = prev + 1
        if start > head:
            start = head - WINDOW + 1
        if start < 1:
            start = 1
        last[chain] = head

        logs = []
        chain_failed = False
        scanned = 0
        b = start
        while b <= head:
            end = min(b + CHUNK - 1, head)
            try:
                got = _rpc(chain, "eth_getLogs", [{
                    "fromBlock": hex(b), "toBlock": hex(end),
                    "topics": [TRANSFER_TOPIC, ZERO_TOPIC]}], timeout=25) or []
                logs.extend(got)
                scanned += end - b + 1
            except Exception as e:  # noqa: BLE001
                errors += 1
                chain_failed = True
                errors_detail.append(f"{chain}:eth_getLogs:{b}-{end}:{str(e)[:120]}")
                break
            b = end + 1
        blocks_scanned += scanned
        if chain_failed and scanned == 0:
            chains_err += 1
            continue
        chains_ok += 1

        by_tx = {}
        for lg in logs:
            topics = lg.get("topics") or []
            if len(topics) < 3:
                continue
            try:
                amt = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            if amt <= 0:
                continue
            token = str(lg.get("address", "")).lower()
            txh = str(lg.get("transactionHash", "")).lower()
            if not txh:
                continue
            mint_tokens.add((chain, token))
            mints_seen += 1
            by_tx.setdefault(txh, []).append(token)

        for txh in list(by_tx.keys())[-MAX_TXS:]:
            candidates += 1
            try:
                receipt = _rpc(chain, "eth_getTransactionReceipt", [txh], timeout=20)
                tx = _rpc(chain, "eth_getTransactionByHash", [txh], timeout=20)
            except Exception as e:  # noqa: BLE001
                errors += 1
                errors_detail.append(f"{chain}:receipt:{txh[:12]}:{str(e)[:100]}")
                continue
            if not receipt or not tx:
                continue
            sender = str(tx.get("from", "")).lower()
            to_contract = str(tx.get("to") or "").lower()
            if not sender or sender == ZERO_ADDR:
                continue

            # ブリッジ確認：取引の呼び出し先が正規ブリッジ（L2 ゲートウェイ）のときだけ採用
            if to_contract not in BRIDGES.get(chain, set()):
                unknown_mint += 1
                if len(diag_unknown) < 8:
                    diag_unknown.append({"chain": chain, "tx": txh, "to": to_contract, "sender": sender})
                continue
            bridge_confirmed += 1

            # 送信者のトークン純増（mint は own_funds として除く）
            deltas = {}
            for lg in (receipt.get("logs") or []):
                topics = lg.get("topics") or []
                if len(topics) < 3 or str(topics[0]).lower() != TRANSFER_TOPIC:
                    continue
                frm = ("0x" + str(topics[1])[-40:]).lower()
                to = ("0x" + str(topics[2])[-40:]).lower()
                try:
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    continue
                if val <= 0 or frm == ZERO_ADDR:
                    continue
                token = str(lg.get("address", "")).lower()
                d = deltas.setdefault(token, [0, 0])
                if to == sender:
                    d[0] += val
                if frm == sender:
                    d[1] += val
            if not deltas:
                continue

            net_usd = 0.0
            recv_usd = 0.0
            spent_usd = 0.0
            missing = False
            token_details = []
            for token, (inn, out) in deltas.items():
                net_raw = inn - out
                if net_raw == 0:
                    continue
                dec = token_decimals(chain, token)
                price, pair, side = token_price_usd(chain, token)
                if dec is None or price is None:
                    missing = True
                    break
                if token in STABLES and not (0.9 <= price <= 1.1):
                    missing = True
                    if len(diag_isolated) < 10:
                        diag_isolated.append({"chain": chain, "tx": txh, "why": "stable_price_off",
                                              "token": token, "price_usd": price, "pair": pair})
                    break
                amt = net_raw / (10 ** dec)
                v = amt * price
                net_usd += v
                if v > 0:
                    recv_usd += v
                else:
                    spent_usd += -v
                if pair:
                    pairs.add(pair)
                token_details.append({"token": token, "decimals": dec, "amount": round(amt, 6),
                                      "price_usd": price, "pair": pair, "side": side,
                                      "value_usd": round(v, 6)})
            if missing:
                unpriced += 1
                if len(diag_unpriced) < 8:
                    diag_unpriced.append({"chain": chain, "tx": txh, "sender": sender, "why": "price_missing"})
                continue

            gas_used = _int(receipt.get("gasUsed"))
            egs = receipt.get("effectiveGasPrice")
            gas_usd = None
            if egs is not None and gas_used > 0 and eth_usd:
                gas_usd = gas_used * _int(egs) / 1e18 * eth_usd
            if gas_usd is None:
                gas_unpriced += 1
                if len(diag_unpriced) < 8:
                    diag_unpriced.append({"chain": chain, "tx": txh, "sender": sender, "why": "gas_unpriced"})
                continue

            priced_swaps += 1
            ratio = (recv_usd / spent_usd) if spent_usd > 0 else None
            if ratio is not None and (ratio > 1.5 or ratio < 0.5):
                isolated += 1
                if len(diag_isolated) < 10:
                    diag_isolated.append({"chain": chain, "tx": txh, "why": "price_deviation",
                                          "recv_usd": round(recv_usd, 4), "spent_usd": round(spent_usd, 4),
                                          "ratio": round(ratio, 4), "sender": sender})
                    diag_isolated[-1]["tx"] = txh
                continue

            net = net_usd - gas_usd
            total_net += net
            if net > 0:
                positive += 1
                key = (chain, sender)
                e = earners.setdefault(key, {"chain": chain, "address": sender, "contract": to_contract,
                                             "count": 0, "profit": 0.0, "gas": [], "txs": [],
                                             "tokens": []})
                e["count"] += 1
                e["profit"] += net
                e["gas"].append(gas_usd)
                if len(e["txs"]) < 5:
                    e["txs"].append(txh)
                for td in token_details:
                    if td["amount"] < 0 and td["token"] not in e["tokens"]:
                        e["tokens"].append(td["token"])

    ranked = sorted(earners.values(), key=lambda x: -x["profit"])[:10]
    earners_out = []
    for e in ranked:
        avg_gas = sum(e["gas"]) / len(e["gas"]) if e["gas"] else 0.0
        tok = e["tokens"][0] if e["tokens"] else "unknown"
        earners_out.append({
            "chain": e["chain"],
            "address": e["address"],
            "contract": e["contract"],
            "method": (f"bridged thin-pool swap: 0x0 から mint された {tok} を thin pool で売買"
                       f"（bridge_confirmed、mint を除いた送信者の純増×dexscreener 実価格−実測ガス）"),
            "count_24h": e["count"],
            "est_profit_usd_24h": round(e["profit"], 4),
            "gas_usd_avg": round(avg_gas, 6),
            "speed_race": "unknown",
            "evidence_tx": e["txs"][:5],
        })

    return {
        "errors": errors,
        "errors_detail": errors_detail[:15],
        "opportunities": priced_swaps,
        "est_net_usd": round(total_net, 4),
        "positive": positive,
        "earners": earners_out,
        "earners_count": len(earners_out),
        "chains_ok": chains_ok,
        "chains_err": chains_err,
        "dropped_chains": DROPPED_CHAINS,
        "blocks_scanned": blocks_scanned,
        "mints_seen": mints_seen,
        "mint_tokens": len(mint_tokens),
        "candidates": candidates,
        "bridge_confirmed": bridge_confirmed,
        "unknown_mint": unknown_mint,
        "priced_swaps": priced_swaps,
        "unpriced": unpriced,
        "gas_unpriced": gas_unpriced,
        "isolated_abnormal": isolated,
        "pairs": len(pairs),
        "eth_usd": eth_usd,
        "diagnostics": {"isolated": diag_isolated, "unknown_mints": diag_unknown, "unpriced": diag_unpriced},
        "sec": round(time.time() - t0, 2),
    }
