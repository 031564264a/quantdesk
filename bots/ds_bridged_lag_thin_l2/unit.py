"""ds_bridged_lag_thin_l2（型: bridged-asset-lag、notes/sources/nomipoyo.md）

1:1 でブリッジされる資産（WETH・USDC.e）の、各チェーンの最厚プール価格が
Ethereum（本拠地）の価格から往復費用を超えてずれる回数を測る。送金・署名はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_bridged_lag_thin_l2"
DEX = "https://api.dexscreener.com"
TIMEOUT = 8
DEADLINE_SEC = 40.0

SIZE_USD = 300.0         # 1体あたりの原資の上限（あいかわさん）
SWAP_FEE_PCT = 0.30      # 片側。往復 0.60%
BRIDGE_FEE_PCT = 0.10    # ブリッジ手数料の下限見積もり
GAS_UNITS_L2 = 250000
GAS_UNITS_L1 = 150000
MIN_LIQUIDITY_USD = 20000.0

WETH_ETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
USDC_ETH = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"

# (key, チェーン, トークン, 基準 eth|usd, ガス代トークンの価格 eth|xdai)
ASSETS = [
    ("optimism-weth", "optimism", "0x4200000000000000000000000000000000000006", "eth", "eth"),
    ("base-weth", "base", "0x4200000000000000000000000000000000000006", "eth", "eth"),
    ("unichain-weth", "unichain", "0x4200000000000000000000000000000000000006", "eth", "eth"),
    ("soneium-weth", "soneium", "0x4200000000000000000000000000000000000006", "eth", "eth"),
    ("ink-weth", "ink", "0x4200000000000000000000000000000000000006", "eth", "eth"),
    ("arbitrum-weth", "arbitrum", "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", "eth", "eth"),
    ("linea-weth", "linea", "0xe5D7C2a44FfDDf6b295A15c148167daaAf5Cf34f", "eth", "eth"),
    ("scroll-weth", "scroll", "0x5300000000000000000000000000000000000004", "eth", "eth"),
    ("zksync-weth", "zksync", "0x5AEa5775959fBC2557Cc8789bC1bf90A239D9a91", "eth", "eth"),
    ("gnosis-weth", "gnosis", "0x6A023CCd1ff6F2045C3309768eAd9E68F978f6e1", "eth", "xdai"),
    ("arbitrum-usdce", "arbitrum", "0xFF970A61A04b1cA14834A43f5dE4533eBDDB5CC8", "usd", "eth"),
    ("optimism-usdce", "optimism", "0x7F5c764cBc14f9669B88837ca1490cCa17c31607", "usd", "eth"),
]


def _get_pairs(chain, token, deadline):
    """そのチェーンのトークンのプール一覧。新しい API → 旧 API の順で試す。"""
    if time.time() > deadline:
        raise TimeoutError("deadline")
    try:
        r = requests.get(f"{DEX}/token-pairs/v1/{chain}/{token}", timeout=TIMEOUT,
                         headers={"User-Agent": CALLER})
        if r.status_code == 200:
            j = r.json()
            if isinstance(j, list) and j:
                return j
            if isinstance(j, dict) and isinstance(j.get("pairs"), list) and j["pairs"]:
                return j["pairs"]
    except Exception:  # noqa: BLE001
        pass
    if time.time() > deadline:
        raise TimeoutError("deadline")
    r = requests.get(f"{DEX}/latest/dex/tokens/{token}", timeout=TIMEOUT,
                     headers={"User-Agent": CALLER})
    r.raise_for_status()
    j = r.json()
    out = []
    for p in (j.get("pairs") or []):
        c = (p.get("chainId") or "").lower()
        if c == chain.lower():
            out.append(p)
    return out


def _price_from_pairs(pairs, chain, token):
    """最厚プール（liquidity 最大）から token の USD 価格と流動性を出す。"""
    want = token.lower()
    best = None
    for p in pairs:
        c = (p.get("chainId") or "").lower()
        if c and c != chain.lower():
            continue
        b = (((p.get("baseToken") or {}).get("address")) or "").lower()
        q = (((p.get("quoteToken") or {}).get("address")) or "").lower()
        if want != b and want != q:
            continue
        try:
            liq = float(((p.get("liquidity") or {}).get("usd")) or 0.0)
        except (TypeError, ValueError):
            liq = 0.0
        if best is None or liq > best[0]:
            best = (liq, p, want == b)
    if best is None:
        return None, 0.0
    liq, p, is_base = best
    try:
        pusd = float(p.get("priceUsd"))
    except (TypeError, ValueError):
        return None, liq
    if not (pusd > 0):
        return None, liq
    if is_base:
        return pusd, liq
    try:
        pnat = float(p.get("priceNative"))
    except (TypeError, ValueError):
        return None, liq
    if not (pnat > 0):
        return None, liq
    return pusd / pnat, liq


def _gas_gwei(chain):
    r = requests.post(
        f"{RELAY}/paper/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice", "params": []},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    j = r.json()
    res = j.get("result")
    if not res:
        raise ValueError("no result")
    return int(res, 16) / 1e9


def step(state):
    t0 = time.time()
    deadline = t0 + DEADLINE_SEC
    errors = 0
    now = int(t0)

    # 基準価格（Ethereum の WETH と USDC）——ローカルと同じ取り方で
    ref = {}
    for key, addr in (("eth", WETH_ETH), ("usdc", USDC_ETH)):
        try:
            ps = _get_pairs("ethereum", addr, deadline)
            p, _ = _price_from_pairs(ps, "ethereum", addr)
            if p and p > 0:
                ref[key] = p
            else:
                errors += 1
        except Exception:  # noqa: BLE001
            errors += 1
    if "usdc" not in ref:
        ref["usdc"] = 1.0

    # 実測ガス（中継 paper レーン）
    gw = {}
    chains = sorted({a[1] for a in ASSETS} | {"ethereum"})
    for c in chains:
        if time.time() > deadline:
            errors += 1
            break
        try:
            gw[c] = _gas_gwei(c)
        except Exception:  # noqa: BLE001
            errors += 1

    eth_price = ref.get("eth")

    def _gas_usd(chain, native):
        g = gw.get(chain)
        if g is None:
            return None
        if native == "eth":
            if not eth_price:
                return None
            units = GAS_UNITS_L1 if chain == "ethereum" else GAS_UNITS_L2
            return g * 1e-9 * units * eth_price
        return g * 1e-9 * GAS_UNITS_L2 * 1.0  # xDAI は 1 USD 扱い

    gas_l1 = _gas_usd("ethereum", "eth")

    cache = {}

    def _local(chain, token):
        k = (chain, token.lower())
        if k not in cache:
            try:
                ps = _get_pairs(chain, token, deadline)
                cache[k] = _price_from_pairs(ps, chain, token)
            except Exception:  # noqa: BLE001
                cache[k] = (None, 0.0)
        return cache[k]

    opps, net_sum, positive = 0, 0.0, 0
    gaps, assets_ok, skipped = {}, 0, 0
    max_abs_gap = 0.0
    min_breakeven = None

    for key, chain, token, kind, native in ASSETS:
        base = ref.get("eth" if kind == "eth" else "usdc")
        if not base or base <= 0:
            skipped += 1
            continue
        if time.time() > deadline:
            skipped += 1
            continue
        try:
            price, liq = _local(chain, token)
        except Exception:  # noqa: BLE001
            price, liq = None, 0.0
            errors += 1
        if price is None or liq <= 0:
            skipped += 1
            continue
        g_local = _gas_usd(chain, native)
        if g_local is None or gas_l1 is None:
            skipped += 1
            continue
        assets_ok += 1
        gap_pct = (price - base) / base * 100.0
        abs_gap = abs(gap_pct)
        if abs_gap > max_abs_gap:
            max_abs_gap = abs_gap
        gas_total = g_local + gas_l1
        impact_pct = 200.0 * SIZE_USD / liq          # 一定積プール近似：取引額/(流動性/2)
        fee_pct = SWAP_FEE_PCT * 2.0 + BRIDGE_FEE_PCT + impact_pct
        breakeven_pct = fee_pct + (gas_total / SIZE_USD) * 100.0
        if min_breakeven is None or breakeven_pct < min_breakeven:
            min_breakeven = breakeven_pct
        net = SIZE_USD * (abs_gap - fee_pct) / 100.0 - gas_total
        entry = {
            "gap_pct": round(gap_pct, 4),
            "liq_usd": round(liq, 0),
            "net_usd": round(net, 4),
            "breakeven_pct": round(breakeven_pct, 4),
            "gas_usd": round(gas_total, 4),
        }
        gaps[key] = entry
        if abs_gap > 50.0:
            entry["suspect"] = True
            continue
        if liq < MIN_LIQUIDITY_USD:
            entry["thin"] = True
            continue
        if net > 0:
            opps += 1
            net_sum += net
            positive += 1

    hist = state.setdefault("hist", {})
    for k, v in gaps.items():
        h = hist.get(k, [])
        h.append([now, v["gap_pct"]])
        hist[k] = h[-96:]

    return {
        "opportunities": opps,
        "est_net_usd": round(net_sum, 4),
        "positive": positive,
        "errors": errors,
        "assets_ok": assets_ok,
        "assets_skipped": skipped,
        "max_abs_gap_pct": round(max_abs_gap, 4),
        "min_breakeven_pct": round(min_breakeven, 4) if min_breakeven is not None else None,
        "size_usd": SIZE_USD,
        "ref_usd": {k: round(v, 6) for k, v in ref.items()},
        "gas_gwei": {k: round(v, 4) for k, v in gw.items()},
        "gaps": gaps,
    }
