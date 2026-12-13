"""定数積AMM（Uniswap V2型）。V3は「現在ティック内の仮想リザーブ」で近似できる
（ティックをまたぐ大口では過大評価になるので、実運用前にティック単位の計算へ置き換えること）。"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Pool:
    pid: str
    t0: str
    t1: str
    r0: float
    r1: float
    fee: float = 0.003   # 0.3%

    def other(self, token: str) -> str:
        return self.t1 if token == self.t0 else self.t0

    def reserves(self, token_in: str) -> tuple[float, float]:
        return (self.r0, self.r1) if token_in == self.t0 else (self.r1, self.r0)

    def amount_out(self, token_in: str, amount_in: float) -> float:
        rin, rout = self.reserves(token_in)
        x = amount_in * (1 - self.fee)
        return x * rout / (rin + x)

    def swap(self, token_in: str, amount_in: float) -> float:
        """状態を更新するスワップ（ユーザー取引の再現に使う）。"""
        out = self.amount_out(token_in, amount_in)
        if token_in == self.t0:
            self.r0 += amount_in
            self.r1 -= out
        else:
            self.r1 += amount_in
            self.r0 -= out
        return out

    def price(self, base: str) -> float:
        """base 1単位あたりの相手トークン量。"""
        rb, rq = self.reserves(base)
        return rq / rb


def v3_virtual_pool(pid, t0, t1, liquidity: float, sqrt_price: float, fee: float) -> Pool:
    """Uniswap V3 の現在ティック内を V2 と同じ式で扱うための仮想リザーブ。
    x = L / sqrtP, y = L * sqrtP（ティック境界を越えない範囲でのみ正確）"""
    return Pool(pid, t0, t1, liquidity / sqrt_price, liquidity * sqrt_price, fee)
