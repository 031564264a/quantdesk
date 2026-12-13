"""アトミック裁定（循環裁定）の探索。
1トランザクション内で base → X (→ Y) → base と回り、最後に base が増えていなければリバートする。
価格方向のリスクはゼロ。リスクは「負けたときのガス代」と「入札で利益を吐き出すこと」。"""
from __future__ import annotations

from dataclasses import dataclass

from .amm import Pool


@dataclass
class ArbOpportunity:
    path: tuple            # (pool_id, ...)
    tokens: tuple          # (base, X, ..., base)
    amount_in: float
    gross: float           # base 建て粗利益
    gas_cost: float        # base 建て
    net_before_bid: float


def route_out(pools: list[Pool], tokens: tuple, amount: float) -> float:
    for p, t in zip(pools, tokens[:-1]):
        amount = p.amount_out(t, amount)
    return amount


def optimal_input(pools, tokens, hi: float, iters: int = 80) -> tuple[float, float]:
    """利益関数 out(x)-x は凹なので三分探索で最大化。"""
    lo = 0.0
    f = lambda x: route_out(pools, tokens, x) - x  # noqa: E731
    for _ in range(iters):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if f(m1) < f(m2):
            lo = m1
        else:
            hi = m2
    x = (lo + hi) / 2
    return x, f(x)


def find_cycles(pools: list[Pool], base: str, max_hops: int = 3):
    """base から始まり base に戻る 2〜3 ホップの経路（同じプールは使わない）。"""
    by_token: dict[str, list[Pool]] = {}
    for p in pools:
        by_token.setdefault(p.t0, []).append(p)
        by_token.setdefault(p.t1, []).append(p)
    out = []
    for p1 in by_token.get(base, []):
        x = p1.other(base)
        for p2 in by_token.get(x, []):
            if p2 is p1:
                continue
            y = p2.other(x)
            if y == base:
                out.append(((p1, p2), (base, x, base)))
            elif max_hops >= 3:
                for p3 in by_token.get(y, []):
                    if p3 in (p1, p2) or p3.other(y) != base:
                        continue
                    out.append(((p1, p2, p3), (base, x, y, base)))
    return out


def scan(pools: list[Pool], base: str, gas_cost_base: float, gas_per_hop_base: float,
         max_in_frac: float = 0.2, max_hops: int = 3) -> list[ArbOpportunity]:
    """全循環を評価し、ガス控除後プラスのものを返す（入札前）。"""
    found = []
    for route, tokens in find_cycles(pools, base, max_hops):
        rin, _ = route[0].reserves(base)
        x, gross = optimal_input(list(route), tokens, rin * max_in_frac)
        gas = gas_cost_base + gas_per_hop_base * len(route)
        if gross > gas:
            found.append(ArbOpportunity(tuple(p.pid for p in route), tokens, x, gross, gas, gross - gas))
    found.sort(key=lambda o: -o.net_before_bid)
    return found
