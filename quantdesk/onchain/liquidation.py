"""Aave v3 型レンディングの清算。
借り手の担保価値 × 清算閾値 < 借入価値（ヘルスファクター HF < 1）になったら、
誰でも借入の一部を肩代わり返済し、担保をボーナス付きで受け取れる。
フラッシュローンで返済資金を借りれば、手元資金はガス代だけで済む。

パラメータは市場ごとに異なり、ガバナンスで変わるので、実運用前にオンチェーンの値で必ず上書きすること。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Asset:
    symbol: str
    price: float                 # USD
    liq_threshold: float         # 例 0.83
    liq_bonus: float             # 例 0.05（5%）
    protocol_fee: float = 0.10   # ボーナスのうちプロトコルが取る割合


@dataclass
class Position:
    user: str
    collateral: dict[str, float] = field(default_factory=dict)  # symbol -> 数量
    debt: dict[str, float] = field(default_factory=dict)


@dataclass
class LiqParams:
    close_factor: float = 0.5
    full_close_hf: float = 0.95        # これ未満は全額清算可
    small_position_usd: float = 2000   # 担保・借入がこれ未満なら全額清算可
    flashloan_fee: float = 0.0005
    swap_cost_bps: float = 10.0        # 受け取った担保を借入資産に戻すコスト
    gas_usd: float = 0.5


@dataclass
class LiqOpportunity:
    user: str
    hf: float
    debt_asset: str
    coll_asset: str
    repay_usd: float
    gross_usd: float     # ボーナス（プロトコル取り分控除後）
    cost_usd: float      # フラッシュローン + スワップ + ガス
    net_before_bid: float


def health_factor(pos: Position, assets: dict[str, Asset]) -> float:
    debt = sum(q * assets[s].price for s, q in pos.debt.items())
    if debt <= 0:
        return float("inf")
    adj = sum(q * assets[s].price * assets[s].liq_threshold for s, q in pos.collateral.items())
    return adj / debt


def best_liquidation(pos: Position, assets: dict[str, Asset], p: LiqParams) -> LiqOpportunity | None:
    hf = health_factor(pos, assets)
    if hf >= 1:
        return None
    coll_usd = sum(q * assets[s].price for s, q in pos.collateral.items())
    debt_usd = sum(q * assets[s].price for s, q in pos.debt.items())
    full = hf < p.full_close_hf or coll_usd < p.small_position_usd or debt_usd < p.small_position_usd
    cf = 1.0 if full else p.close_factor
    best = None
    for d, dq in pos.debt.items():
        for c, cq in pos.collateral.items():
            a = assets[c]
            max_repay = dq * assets[d].price * cf
            # 担保が足りなければ返済額は担保で受け取れる分まで
            repay = min(max_repay, cq * a.price / (1 + a.liq_bonus))
            bonus = repay * a.liq_bonus * (1 - a.protocol_fee)
            cost = repay * p.flashloan_fee + (repay + bonus) * p.swap_cost_bps / 1e4 + p.gas_usd
            net = bonus - cost
            if best is None or net > best.net_before_bid:
                best = LiqOpportunity(pos.user, hf, d, c, repay, bonus, cost, net)
    return best if best and best.net_before_bid > 0 else None


def scan(positions: list[Position], assets: dict[str, Asset], p: LiqParams) -> list[LiqOpportunity]:
    out = [o for pos in positions if (o := best_liquidation(pos, assets, p))]
    out.sort(key=lambda o: -o.net_before_bid)
    return out
