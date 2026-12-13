"""合成ブロックのリプレイで「機会の数 → 粗利 → ガス後 → 競争後」を見積もる。
重要: 結果は competition.win_prob / bid_share の仮定でほぼ決まる。
実チェーンでは過去ブロックの再生（アーカイブノード）で、自分のボットが勝てたはずの件数を数えること。"""
from __future__ import annotations

import copy
import math
import zlib

import numpy as np

from .amm import Pool
from .arb import scan as arb_scan
from .liquidation import Asset, LiqParams, Position, best_liquidation


def competition_ev(net_usd: np.ndarray, cfg: dict) -> dict:
    c, ch = cfg["competition"], cfg["chain"]
    w, b = c["win_prob"], c["bid_share"]
    fail_cost = ch["gas_usd_per_tx"] * c["attempts_per_opp"] if ch["pay_gas_on_fail"] else 0.0
    ev = w * net_usd * (1 - b) - (1 - w) * fail_cost
    return {"opps": int(len(net_usd)), "net_before_bid": float(net_usd.sum()),
            "ev_after_competition": float(ev.sum()), "attempt_gas_lost": float((1 - w) * fail_cost * len(net_usd))}


def _make_pools(acfg) -> list[Pool]:
    px = acfg["prices"]
    pools = []
    for pid, t0, t1, tvl, fee in acfg["pools"]:
        pools.append(Pool(pid, t0, t1, tvl / 2 / px[t0], tvl / 2 / px[t1], fee))
    return pools


def _realign(pool: Pool, px: dict):
    """他の裁定者（CEX-DEX含む）が価格を真値に戻す。k を保存。"""
    k = pool.r0 * pool.r1
    ratio = px[pool.t0] / px[pool.t1]   # t1 per t0
    pool.r0 = math.sqrt(k / ratio)
    pool.r1 = math.sqrt(k * ratio)


def simulate_arb(cfg: dict, seed: int = 0) -> dict:
    a, ch = cfg["arb"], cfg["chain"]
    rng = np.random.default_rng(seed)
    pools = _make_pools(a)
    px = dict(a["prices"])
    blocks = int(a["hours"] * 3600 / ch["block_time_sec"])
    eth_usd = px["WETH"]
    gas_tx = ch["gas_usd_per_tx"] / eth_usd
    gas_hop = ch["gas_usd_per_hop"] / eth_usd
    nets = []
    for _ in range(blocks):
        shock = rng.normal(0, a["eth_vol_per_block"])
        px["WETH"] *= math.exp(shock)
        px["cbBTC"] *= math.exp(rng.normal(0, a["eth_vol_per_block"] * 0.8))
        for _ in range(rng.poisson(a["user_swaps_per_block"])):
            p = pools[rng.integers(len(pools))]
            tok = p.t0 if rng.random() < 0.5 else p.t1
            usd = rng.lognormal(math.log(a["user_swap_usd_median"]), 1.3)
            p.swap(tok, usd / px[tok])
        opps = arb_scan(pools, a["base_token"], gas_tx, gas_hop, a["max_in_frac"], a["max_hops"])
        if opps:
            nets.append(opps[0].net_before_bid * px["WETH"])   # 1ブロックで取れるのは通常1件
        for p in pools:
            _realign(p, px)
    scale = 30 * 24 / a["hours"]
    r = competition_ev(np.array(nets), cfg)
    r.update({"blocks": blocks, "monthly_scale": scale,
              "median_opp_usd": float(np.median(nets)) if nets else 0.0})
    return r


def simulate_liquidations(cfg: dict, seed: int = 0) -> dict:
    lc, ch = cfg["liquidation"], cfg["chain"]
    out = {}
    blocks_day = int(86400 / ch["block_time_sec"])
    p = LiqParams(close_factor=lc["close_factor"], flashloan_fee=lc["flashloan_fee"],
                  swap_cost_bps=lc["swap_cost_bps"], gas_usd=ch["gas_usd_per_tx"])
    for name, days, drift, vol in lc["scenarios"]:
        rng = np.random.default_rng(seed + zlib.crc32(name.encode()) % 1000)
        eth0 = ch["eth_usd"]
        n = lc["positions"]
        size = rng.lognormal(math.log(lc["position_usd_median"]), 1.2, n)     # 担保USD
        hf0 = np.exp(rng.normal(math.log(lc["hf_median"]), lc["hf_sigma"], n))
        hf0 = np.maximum(hf0, 1.02)  # 開始時点で清算済みのはずのポジションは除く
        coll_eth = size / eth0
        debt_usd = size * lc["liq_threshold"] / hf0
        # 価格パス（ブロック単位、ドリフト＋ノイズ）。計算量削減のため 30 ブロックごとに評価
        step = 30
        k = blocks_day // step
        path = eth0 * np.exp(np.cumsum(rng.normal(drift / k, vol * math.sqrt(step), k)))
        nets = []
        eth = Asset("WETH", eth0, lc["liq_threshold"], lc["liq_bonus"], lc["protocol_fee"])
        usdc = Asset("USDC", 1.0, 0.0, 0.0)
        for price in path:
            hf = coll_eth * price * lc["liq_threshold"] / np.maximum(debt_usd, 1e-9)
            for i in np.nonzero(hf < 1)[0]:
                eth.price = price
                pos = Position(str(i), {"WETH": coll_eth[i]}, {"USDC": debt_usd[i]})
                o = best_liquidation(pos, {"WETH": eth, "USDC": usdc}, p)
                if o is None:
                    continue
                nets.append(o.net_before_bid * (1 - lc["svr_share"]))
                # 清算を反映（誰が取っても状態は変わる）
                debt_usd[i] -= o.repay_usd
                coll_eth[i] -= o.repay_usd * (1 + lc["liq_bonus"]) / price
        r = competition_ev(np.array(nets), cfg)
        r["days_per_month"] = days
        out[name] = r
    return out


def monthly_report(cfg: dict, seed: int = 0) -> str:
    jpy = cfg["chain"]["usd_jpy"]
    c = cfg["competition"]
    arb = simulate_arb(copy.deepcopy(cfg), seed)
    liq = simulate_liquidations(copy.deepcopy(cfg), seed)
    s = arb["monthly_scale"]
    lines = [
        f"# オンチェーン月次見積もり（合成ブロック・仮定ベース）",
        f"競争の仮定: 勝率 {c['win_prob']:.0%} / 入札で差し出す割合 {c['bid_share']:.0%} / 失敗時ガス負担 {cfg['chain']['pay_gas_on_fail']}",
        "",
        "| 戦略 | 月の機会数 | 機会の総額（入札前） | 自分の手取り期待値 | 円換算 |",
        "|---|---|---|---|---|",
        f"| アトミック裁定 | {arb['opps'] * s:,.0f} | ${arb['net_before_bid'] * s:,.0f} | ${arb['ev_after_competition'] * s:,.0f} | {arb['ev_after_competition'] * s * jpy:,.0f}円 |",
    ]
    tot_o = tot_n = tot_ev = 0.0
    for name, r in liq.items():
        d = r["days_per_month"]
        tot_o += r["opps"] * d
        tot_n += r["net_before_bid"] * d
        tot_ev += r["ev_after_competition"] * d
        lines.append(f"| 清算（{name}×{d}日） | {r['opps'] * d:,.0f} | ${r['net_before_bid'] * d:,.0f} | ${r['ev_after_competition'] * d:,.0f} | {r['ev_after_competition'] * d * jpy:,.0f}円 |")
    lines.append(f"| 清算 合計 | {tot_o:,.0f} | ${tot_n:,.0f} | ${tot_ev:,.0f} | {tot_ev * jpy:,.0f}円 |")
    lines.append("")
    lines.append(f"アトミック裁定の機会1件あたり中央値: ${arb['median_opp_usd']:.2f}（ガス控除後・入札前）")
    return "\n".join(lines)


def sensitivity(cfg: dict, seed: int = 0) -> str:
    """勝率 × 入札割合 の感応度（月・円）。機会の生成は1回だけ行い、期待値の式だけ変える。"""
    jpy = cfg["chain"]["usd_jpy"]
    arb = simulate_arb(copy.deepcopy(cfg), seed)
    s = arb["monthly_scale"]
    liq = simulate_liquidations(copy.deepcopy(cfg), seed)
    liq_net = sum(r["net_before_bid"] * r["days_per_month"] for r in liq.values())
    liq_n = sum(r["opps"] * r["days_per_month"] for r in liq.values())
    arb_net, arb_n = arb["net_before_bid"] * s, arb["opps"] * s
    ch = cfg["chain"]
    fail = ch["gas_usd_per_tx"] if ch["pay_gas_on_fail"] else 0.0
    rows = ["| 勝率 \\ 入札割合 | 50% | 80% | 90% | 97% |", "|---|---|---|---|---|"]
    for w in (0.001, 0.01, 0.05, 0.2):
        cells = []
        for b in (0.5, 0.8, 0.9, 0.97):
            ev = w * (arb_net + liq_net) * (1 - b) - (1 - w) * fail * (arb_n + liq_n)
            cells.append(f"{ev * jpy:,.0f}円")
        rows.append(f"| {w:.1%} | " + " | ".join(cells) + " |")
    return "\n".join(rows)
