"""合成1分足データ。配管（パイプライン・執行・リスク）の検証専用。
ここでの損益は実際のエッジを一切意味しない。"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _ou(n, theta, sigma, rng, x0=0.0):
    x = np.empty(n)
    x[0] = x0
    eps = rng.standard_normal(n) * sigma
    a = 1 - theta
    for i in range(1, n):
        x[i] = a * x[i - 1] + eps[i]
    return x


def _bars_from_close(close, vol, rng, spread_bps, depth, buy_bias=None):
    n = len(close)
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, vol * 0.1, n))
    wig = np.abs(rng.normal(0, vol * 0.6, n))
    high = np.maximum(open_, close) * (1 + wig)
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol * 0.6, n)))
    ret = np.r_[0, np.diff(np.log(close))]
    volume = rng.lognormal(0, 0.5, n) * (1 + 40 * np.abs(ret) / max(vol, 1e-9) * vol)
    volume = volume * 10
    share = 0.5 + 0.35 * np.tanh(ret / max(vol, 1e-9)) + rng.normal(0, 0.08, n)
    if buy_bias is not None:
        share = share + buy_bias
    share = np.clip(share, 0.03, 0.97)
    half = close * spread_bps / 2e4
    return {
        "open": open_, "high": high, "low": low, "close": close, "volume": volume,
        "buy_vol": volume * share, "sell_vol": volume * (1 - share),
        "bid": close - half, "ask": close + half, "depth": depth,
    }


def generate(days: int = 120, seed: int = 7, start: str = "2026-01-01") -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    n = days * 1440
    idx = pd.date_range(start, periods=n, freq="1min", tz="UTC")

    # --- hourly regime (0 balanced, 1 directional, 2 dislocated)
    hours = days * 24
    P = np.array([[0.96, 0.035, 0.005], [0.06, 0.93, 0.01], [0.25, 0.05, 0.70]])
    reg_h = np.zeros(hours, dtype=int)
    for h in range(1, hours):
        reg_h[h] = rng.choice(3, p=P[reg_h[h - 1]])
    reg = np.repeat(reg_h, 60)
    drift_sign_h = np.repeat(np.sign(rng.standard_normal(hours // 12 + 1)), 12)[:hours]
    drift = np.where(reg == 1, np.repeat(drift_sign_h, 60) * 6e-5, 0.0)
    vol = np.choose(reg, [4e-4, 6e-4, 1.4e-3])

    # --- BTC: trend random walk + intraday OU (mean reversion in balanced periods)
    trend = np.cumsum(drift + vol * 0.6 * rng.standard_normal(n))
    theta = np.where(reg == 0, 0.03, 0.005)
    ou = np.empty(n)
    ou[0] = 0
    e = rng.standard_normal(n) * vol * 0.8
    for i in range(1, n):
        ou[i] = (1 - theta[i]) * ou[i - 1] + e[i]

    # --- liquidation flushes (~ every 1.5 days)
    flush = np.zeros(n)
    liq = rng.lognormal(0, 1.0, n) * 2.0
    depth_mult = np.ones(n)
    n_events = int(days / 1.5)
    starts = rng.choice(np.arange(2000, n - 100), size=n_events, replace=False)
    for s in starts:
        size = rng.uniform(0.012, 0.03)
        down = np.linspace(0, -size, 4)[1:]
        rec = -size * (1 - np.linspace(0, rng.uniform(0.4, 0.8), 20)[1:])
        shape = np.r_[down, rec]
        end = min(n, s + len(shape))
        flush[s:end] += shape[: end - s]
        flush[end:] += shape[-1]  # unrecovered remainder persists as a level shift
        liq[s:s + 3] += rng.uniform(150, 400, 3)
        depth_mult[s:s + 12] = np.linspace(0.2, 1.0, 12)
    log_btc = np.log(42000) + trend + ou + flush
    btc = np.exp(log_btc)

    spread_btc = rng.lognormal(np.log(1.5), 0.3, n) * np.choose(reg, [1.0, 1.3, 3.5])
    spread_btc = spread_btc * np.where(depth_mult < 0.9, 3, 1)
    depth_btc = rng.lognormal(np.log(50), 0.2, n) * depth_mult

    spot = _bars_from_close(btc, 5e-4, rng, spread_btc, depth_btc)

    # --- perp = spot * (1 + basis); basis OU with spikes in directional regime
    spike = np.where(reg == 1, 5e-3 * np.repeat(drift_sign_h, 60).clip(0), 0.0)
    spike = pd.Series(spike).rolling(360, min_periods=1).mean().to_numpy()  # プレミアムは数時間かけて膨らみ/縮む
    basis = 3e-4 + _ou(n, 0.002, 2.5e-5, rng) + spike
    perp_close = btc * (1 + basis) * (1 + rng.normal(0, 3e-5, n))
    perp = _bars_from_close(perp_close, 5e-4, rng, spread_btc * 0.8, depth_btc * 1.5)
    perp["liq_vol"] = liq
    funding = np.full(n, np.nan)
    fmask = (idx.hour % 8 == 0) & (idx.minute == 0)
    roll_basis = pd.Series(basis).rolling(480, min_periods=1).mean().to_numpy()
    funding[fmask] = np.clip(roll_basis[fmask] * 0.35, -7.5e-4, 7.5e-4)
    perp["funding_rate"] = funding

    # --- ETH cointegrated with BTC
    resid = _ou(n, np.log(2) / 600, 0.01 * np.sqrt(2 * np.log(2) / 600), rng)
    log_eth = np.log(2300) + 1.1 * (log_btc - np.log(42000)) + resid
    eth = np.exp(log_eth)
    spread_eth = rng.lognormal(np.log(2.0), 0.3, n) * np.choose(reg, [1.0, 1.3, 3.0])
    eth_b = _bars_from_close(eth, 6e-4, rng, spread_eth, rng.lognormal(np.log(600), 0.2, n))

    out = {}
    for sym, d in {"BTC-SPOT": spot, "BTC-PERP": perp, "ETH-SPOT": eth_b}.items():
        out[sym] = pd.DataFrame(d, index=idx)
    return out
