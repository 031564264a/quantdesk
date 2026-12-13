"""イベント駆動エンジン（1分クロック）。リプレイ・ペーパー・ライブで同じ step を使う。

各1分足 i（開始時刻 t, 判断時刻 d = t+1分）の処理順:
  A. 始値で保留中の注文を約定（エントリー/決済）
  B. 足内で逆指値・利確指値をチェック
  C. 終値で funding 計上 → 評価替え → リスク状態更新 → 戦略の決済判定 → 新規シグナル
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import release_id
from .execution import PaperBroker
from .features import regime_series
from .risk import RiskManager
from .strategies import build

ONE_MIN = pd.Timedelta("1min")


@dataclass
class Leg:
    sym: str
    qty: float
    entry_px: float = math.nan
    exit_px: float = math.nan
    filled: bool = False


@dataclass
class Position:
    pid: int
    bot: str
    trace_id: str
    side: int
    legs: list
    stop: float
    target: float
    expire_at: pd.Timestamp
    risk: float
    signal_ts: pd.Timestamp
    expected_px: float
    regime: str
    limit_px: float | None = None
    limit_expire: int | None = None
    status: str = "pending"
    fill_ts: pd.Timestamp | None = None
    fill_i: int = -1
    fees: float = 0.0
    funding: float = 0.0
    exit_reason: str | None = None
    exit_ts: pd.Timestamp | None = None
    broken: bool = False
    exec_issue: bool = False
    regime_off_seen: bool = False
    peak_heat: float = 0.0
    modeled_bps: float = 0.0
    exit_pending: bool = False

    def unrealized(self, px: dict) -> float:
        return sum(l.qty * (px[l.sym] - l.entry_px) for l in self.legs if l.filled)

    def notional(self, px: dict) -> float:
        return sum(abs(l.qty) * px[l.sym] for l in self.legs if l.filled or self.status == "pending")


class Engine:
    def __init__(self, cfg: dict, data: dict[str, pd.DataFrame], bots: list[str] | None = None,
                 mode: str = "research", trade_start=None, trade_end=None,
                 cost_mult: float = 1.0, alloc_mult: dict | None = None,
                 strategies: list | None = None, signal_override: dict | None = None, seed: int | None = None,
                 enforce_stops: bool = True):
        self.cfg = cfg
        self.mode = mode
        self.cost_mult = cost_mult
        self.cfg["execution"]["cost_mult"] = cost_mult
        self.strategies = strategies if strategies is not None else build(cfg, bots)
        self.alloc_mult = alloc_mult or {}
        self.signal_override = signal_override or {}
        self.rng = np.random.default_rng(cfg["execution"]["seed"] if seed is None else seed)
        self.data = data
        self.enforce_stops = enforce_stops
        self.trade_start = pd.Timestamp(trade_start) if trade_start is not None else None
        self.trade_end = pd.Timestamp(trade_end) if trade_end is not None else None
        self.decisions: list[dict] = []
        self.episodes: list[dict] = []
        self.equity_curve: list[tuple] = []
        self.positions: dict[int, Position] = {}
        self.realized = 0.0
        self.bot_realized = defaultdict(float)
        self._pid = 0
        self._trace_n = defaultdict(int)

    # ------------------------------------------------------------------ setup
    def _log(self, ts, bot, action, reason="", trace_id="", **detail):
        self.decisions.append({"ts": ts, "bot": bot, "action": action, "reason": reason,
                               "trace_id": trace_id, **detail})

    def prepare(self):
        cfg = self.cfg
        end = self.trade_end
        data = {s: (df[df.index < end] if end is not None else df) for s, df in self.data.items()}
        self.active = []
        self.sig_map, self.exit_map = {}, {}
        for st in self.strategies:
            missing = st.coverage(data)
            if missing:
                self._log(None, st.name, "disabled", "incomplete_data", missing=",".join(missing))
                continue
            sig, ex = st.compute(data)
            if st.name in self.signal_override:
                sig = self.signal_override[st.name]
            if self.trade_start is not None:
                sig = sig[sig.index > self.trade_start]
            self.sig_map[st.name] = {ts: row for ts, row in zip(sig.index, sig.to_dict("records"))}
            self.exit_map[st.name] = {ts: (bool(a), bool(b)) for ts, a, b in
                                      zip(ex.index, ex["exit_long"].to_numpy(), ex["exit_short"].to_numpy())}
            self.active.append(st)
        self.by_name = {s.name: s for s in self.active}
        self.release = {s.name: release_id(cfg, s.name) for s in self.active}

        syms = sorted({sym for st in self.active for sym in st.symbols()} | {cfg["regime"]["symbol"]})
        syms = [s for s in syms if s in data]
        idx = None
        for s in syms:
            idx = data[s].index if idx is None else idx.union(data[s].index)
        if idx is None:
            idx = pd.DatetimeIndex([], tz="UTC")
        if self.trade_start is not None:
            idx = idx[idx >= self.trade_start]
        self.index = idx
        self.arrays = {}
        for s in syms:
            df = data[s].reindex(idx)
            self.arrays[s] = {c: (df[c].to_numpy(dtype=float) if c in df else np.full(len(idx), np.nan))
                              for c in ("open", "high", "low", "close", "bid", "ask", "funding_rate")}
        self.broker = PaperBroker(cfg, self.arrays, self.cost_mult)
        self.risk = RiskManager(cfg, [s.name for s in self.active], self.enforce_stops)
        reg_sym = cfg["regime"]["symbol"]
        self.regime = regime_series(data[reg_sym], cfg) if reg_sym in data else pd.Series(dtype=object)
        self.last_px = {s: math.nan for s in syms}
        self.equity = float(cfg["desk"]["initial_equity"])
        return self

    def regime_at(self, d) -> str:
        if self.regime.empty:
            return "balanced"
        pos = self.regime.index.searchsorted(d, side="right") - 1
        return self.regime.iloc[pos] if pos >= 0 else "stale"

    def switch(self, regime: str, bot: str) -> str:
        return self.cfg["regime"]["switchboard"].get(regime, {}).get(bot, "OFF")

    # ------------------------------------------------------------------ helpers
    def _new_trace(self, bot, ts):
        self._trace_n[bot] += 1
        return f"{bot}-{ts:%Y%m%d%H%M}-{self._trace_n[bot]}"

    def _reserved(self):
        total, by = 0.0, defaultdict(float)
        for p in self.positions.values():
            total += p.risk
            for l in p.legs:
                by[(l.sym, 1 if l.qty > 0 else -1)] += p.risk
        return total, by

    def _gross(self, px, bot=None):
        g = 0.0
        for p in self.positions.values():
            if bot is None or p.bot == bot:
                g += sum(abs(l.qty) * px[l.sym] for l in p.legs)
        return g

    def _round_lot(self, sym, q):
        lot = float(self.cfg["instruments"][sym]["lot"])
        return math.copysign(math.floor(abs(q) / lot + 1e-9) * lot, q)

    # ------------------------------------------------------------------ main loop
    def run(self):
        self.prepare()
        n = len(self.index)
        idx = self.index
        decision_minutes = set()
        for name in self.sig_map:
            decision_minutes.update(self.sig_map[name].keys())
            decision_minutes.update(self.exit_map[name].keys())
        has_fund = {s: np.isfinite(a["funding_rate"]) for s, a in self.arrays.items()}
        for i in range(n):
            t = idx[i]
            d = t + ONE_MIN
            for s, a in self.arrays.items():
                c = a["close"][i]
                if c == c:
                    self.last_px[s] = c
            busy = bool(self.positions)
            if not busy and d not in decision_minutes:
                if t.minute == 0:
                    self.equity_curve.append((d, self.equity))
                continue
            if busy:
                self._fill_pending(i, t)
                self._intrabar(i, t)
                for s, mask in has_fund.items():
                    if mask[i]:
                        self._funding(s, i, d)
            self._mark(i, d)
            if busy:
                self._paired_limits(d)
            if d in decision_minutes:
                for st in self.active:
                    self._strategy_exits(st, d)
                    self._strategy_entries(st, i, d)
            if t.minute == 0:
                self.equity_curve.append((d, self.equity))
        if n:
            self._close_all(n - 1, idx[-1] + ONE_MIN)
        return self.result()

    # A. fills at open
    def _fill_pending(self, i, t):
        for p in list(self.positions.values()):
            if p.status == "pending":
                if any(not np.isfinite(self.arrays[l.sym]["open"][i]) for l in p.legs):
                    self._release(p, t, "stale_at_fill")
                    continue
                if p.limit_px is not None:
                    l0 = p.legs[0]
                    got = self.broker.limit(l0.sym, l0.qty, p.limit_px, i)
                    if got is None:
                        if i >= p.limit_expire:
                            self._release(p, t, "limit_unfilled")
                        continue
                    l0.entry_px, fee = got
                    l0.filled = True
                    p.fees += fee
                else:
                    for k, l in enumerate(p.legs):
                        if k > 0 and self.rng.random() < self.cfg["execution"]["leg_fail_prob"]:
                            p.broken = True
                            continue
                        l.entry_px, fee = self.broker.market(l.sym, l.qty, i)
                        l.filled = True
                        p.fees += fee
                p.status, p.fill_ts, p.fill_i = "open", t, i
                p.modeled_bps = self.broker.modeled_cost_bps(p.legs[0].sym, i, p.legs[0].entry_px)
                self._log(t, p.bot, "fill", trace_id=p.trace_id, px=p.legs[0].entry_px)
                if p.broken:
                    p.exec_issue = True
                    p.exit_pending = True
                    p.exit_reason = "hedge_failed"
                    self._log(t, p.bot, "incident", "hedge_failed", p.trace_id)
            elif p.status == "open" and p.exit_pending:
                if all(np.isfinite(self.arrays[l.sym]["open"][i]) for l in p.legs if l.filled):
                    for l in p.legs:
                        if l.filled:
                            l.exit_px, fee = self.broker.market(l.sym, -l.qty, i)
                            p.fees += fee
                    self._finalize(p, t)

    def _release(self, p, t, reason):
        self._log(t, p.bot, "cancel", reason, p.trace_id)
        del self.positions[p.pid]

    # B. intrabar stop / target for single-leg
    def _intrabar(self, i, t):
        for p in list(self.positions.values()):
            if p.status != "open" or p.exit_pending or len(p.legs) != 1:
                continue
            if p.limit_px is not None and p.fill_i == i:
                continue
            l = p.legs[0]
            a = self.arrays[l.sym]
            lo, hi = a["low"][i], a["high"][i]
            if not (lo == lo):
                continue
            long_ = l.qty > 0
            hit_stop = np.isfinite(p.stop) and (lo <= p.stop if long_ else hi >= p.stop)
            hit_tgt = np.isfinite(p.target) and (hi >= p.target if long_ else lo <= p.target)
            if hit_stop:
                l.exit_px, fee = self.broker.stop(l.sym, -l.qty, p.stop, i)
                slip_bps = abs(l.exit_px - p.stop) / p.stop * 1e4
                if slip_bps > 2 * max(p.modeled_bps, 1e-9) + 1e-9:
                    p.exec_issue = True
                p.exit_reason = "stop"
            elif hit_tgt:
                got = self.broker.limit(l.sym, -l.qty, p.target, i)
                l.exit_px, fee = got
                p.exit_reason = "target"
            else:
                continue
            p.fees += fee
            self._finalize(p, t)

    def _funding(self, sym, i, d):
        rate = self.arrays[sym]["funding_rate"][i]
        px = self.arrays[sym]["close"][i]
        for p in self.positions.values():
            if p.status != "open":
                continue
            for l in p.legs:
                if l.filled and l.sym == sym:
                    p.funding += -l.qty * px * rate

    # C. mark & risk
    def _mark(self, i, d):
        unreal = defaultdict(float)
        for p in self.positions.values():
            if p.status == "open":
                unreal[p.bot] += p.unrealized(self.last_px) - p.fees + p.funding
        self.equity = float(self.cfg["desk"]["initial_equity"]) + self.realized + sum(unreal.values())
        bot_pnl = {s.name: self.bot_realized[s.name] + unreal.get(s.name, 0.0) for s in self.active}
        for who, ev in self.risk.on_mark(d, self.equity, bot_pnl):
            self._log(d, who, "risk_event", ev, equity=self.equity)
        reserved, _ = self._reserved()
        heat = reserved / self.equity if self.equity > 0 else 0
        reg = self.regime_at(d)
        for p in self.positions.values():
            p.peak_heat = max(p.peak_heat, heat)
            if self.switch(reg, p.bot) == "OFF":
                p.regime_off_seen = True

    def _paired_limits(self, d):
        for p in list(self.positions.values()):
            if p.status == "open" and len(p.legs) > 1 and not p.exit_pending:
                net = p.unrealized(self.last_px) - p.fees + p.funding
                if net <= -p.risk:
                    p.exit_pending, p.exit_reason = True, "paired_loss_limit"

    def _strategy_exits(self, st, d):
        flags = self.exit_map[st.name].get(d)
        for p in self.positions.values():
            if p.bot != st.name or p.status != "open" or p.exit_pending:
                continue
            if d >= p.expire_at:
                p.exit_pending, p.exit_reason = True, "expiry"
            elif flags and (flags[0] if p.side > 0 else flags[1]):
                p.exit_pending, p.exit_reason = True, "rule_exit"

    def _strategy_entries(self, st, i, d):
        row = self.sig_map[st.name].get(d)
        if row is None:
            return
        bot = st.name
        trace = self._new_trace(bot, d)
        reg = self.regime_at(d)
        sw = self.switch(reg, bot)
        if sw == "OFF":
            return self._log(d, bot, "reject", f"regime_{reg}", trace)
        for sym, _, _ in row["legs"]:
            if not np.isfinite(self.arrays[sym]["close"][i]):
                return self._log(d, bot, "reject", "stale", trace)
        mult = (self.cfg["regime"]["half_mult"] if sw == "HALF" else 1.0) * self.alloc_mult.get(bot, 1.0)
        budget = st.cfg["risk_frac"] * self.equity * mult
        rpu = float(row["risk_per_unit"])
        if not (rpu > 0) or budget <= 0:
            return self._log(d, bot, "reject", "bad_signal", trace)
        px = self.last_px
        # 取引予算には想定往復コスト（スプレッド・スリッページ・手数料）を含める（第11節 Trade budget）
        # 判断は基準コスト(cost_mult=1)で行う → コスト×2ストレスは「同じ判断・悪い約定」を測る
        cost_pu = 0.0
        for sym, _, w in row["legs"]:
            ref = px[sym]
            taker = self.cfg["instruments"][sym]["taker_bps"]
            cost_pu += abs(w) * ref * 2 * (self.broker.modeled_cost_bps(sym, i + 1, ref) / self.cost_mult + taker) / 1e4
        if cost_pu > self.cfg["execution"]["max_cost_to_risk"] * rpu:
            return self._log(d, bot, "reject", "stop_too_tight_vs_cost", trace, rpu=rpu, cost_pu=cost_pu)
        rpu = rpu + cost_pu
        q0 = budget / rpu
        unit_notional = sum(abs(w) * px[sym] for sym, _, w in row["legs"])
        room = self.risk.notional_room(self.equity, self._gross(px), self._gross(px, bot))
        if q0 * unit_notional > room:
            q0 = room / unit_notional
        legs = [Leg(sym, self._round_lot(sym, row["side"] * m * w * q0)) for sym, m, w in row["legs"]]
        for l in legs:
            if l.qty == 0 or abs(l.qty) * px[l.sym] < float(self.cfg["instruments"][l.sym]["min_notional"]):
                return self._log(d, bot, "reject", "min_notional_or_leverage", trace)
        risk = abs(legs[0].qty) * rpu
        reserved, by = self._reserved()
        open_count = sum(1 for p in self.positions.values() if p.bot == bot)
        keys = [(l.sym, 1 if l.qty > 0 else -1) for l in legs]
        why = self.risk.check(d, bot, keys, risk, self.equity, reserved, by, open_count, int(st.cfg["max_positions"]))
        if why:
            return self._log(d, bot, "reject", why, trace)
        self._pid += 1
        limit = bool(row.get("limit")) and len(legs) == 1
        p = Position(
            pid=self._pid, bot=bot, trace_id=trace, side=int(row["side"]), legs=legs,
            stop=float(row["stop"]) if row["stop"] == row["stop"] else math.nan,
            target=float(row["target"]) if row["target"] == row["target"] else math.nan,
            expire_at=d + st.frame * int(row["expire_bars"]), risk=risk, signal_ts=d,
            expected_px=float(row["entry_ref"]), regime=reg,
            limit_px=float(row["entry_ref"]) if limit else None,
            limit_expire=i + int(self.cfg["execution"]["limit_ttl_min"]) if limit else None,
        )
        self.positions[p.pid] = p  # 送信前に永続化（ライブでは台帳に書いてから送信）
        self._log(d, bot, "enter", f"regime_{reg}_{sw}", trace, risk=risk, qty=legs[0].qty)

    def _close_all(self, i, ts):
        for p in list(self.positions.values()):
            if p.status == "pending":
                self._release(p, ts, "end_of_data")
                continue
            for l in p.legs:
                if l.filled:
                    l.exit_px, fee = self.broker.at_close(l.sym, -l.qty, i)
                    p.fees += fee
            p.exit_reason = p.exit_reason or "end_of_data"
            self._finalize(p, ts)

    def _finalize(self, p: Position, t):
        gross = sum(l.qty * (l.exit_px - l.entry_px) for l in p.legs if l.filled)
        net = gross - p.fees + p.funding
        self.realized += net
        self.bot_realized[p.bot] += net
        p.exit_ts = t
        p.status = "closed"
        R = net / p.risk if p.risk else math.nan
        if net >= 0:
            lc = ""
        elif p.broken or p.exec_issue:
            lc = "B"
        elif p.regime_off_seen:
            lc = "C"
        elif net < -1.5 * p.risk:
            lc = "D"
        else:
            lc = "A"
        l0 = p.legs[0]
        hedge_delta = abs(sum(l.qty * l.entry_px for l in p.legs if l.filled)) if len(p.legs) > 1 else 0.0
        self.episodes.append({
            "episode_id": f"{p.trace_id}", "bot": p.bot, "release": self.release[p.bot], "mode": self.mode,
            "venue": self.cfg["instruments"][l0.sym]["venue"], "market": "/".join(l.sym for l in p.legs),
            "signal_ts": p.signal_ts, "submit_ts": p.signal_ts, "ack_ts": p.signal_ts,
            "first_fill_ts": p.fill_ts, "exit_ts": p.exit_ts,
            "side": p.side, "expected_px": p.expected_px, "fill_px": l0.entry_px, "exit_px": l0.exit_px,
            "quantity": l0.qty, "gross_pnl": gross, "fee": p.fees, "funding": p.funding,
            "net_pnl": net, "risk": p.risk, "R": R, "hedge_delta": hedge_delta,
            "peak_heat": p.peak_heat, "regime": p.regime, "exit_reason": p.exit_reason, "loss_class": lc,
        })
        self._log(t, p.bot, "exit", p.exit_reason, p.trace_id, net=net, loss_class=lc)
        if lc in ("B", "C", "D"):
            self._log(t, p.bot, "incident", f"loss_class_{lc}", p.trace_id, net=net)
        del self.positions[p.pid]

    # ------------------------------------------------------------------ output
    def result(self) -> "RunResult":
        ep = pd.DataFrame(self.episodes)
        dec = pd.DataFrame(self.decisions)
        eq = pd.Series({t: v for t, v in self.equity_curve}, name="equity", dtype=float)
        return RunResult(ep, dec, eq, self.cfg, [s.name for s in self.active], self.risk)


@dataclass
class RunResult:
    episodes: pd.DataFrame
    decisions: pd.DataFrame
    equity: pd.Series
    cfg: dict
    bots: list
    risk: RiskManager = field(repr=False, default=None)

    def summary(self) -> dict:
        out = {"initial_equity": self.cfg["desk"]["initial_equity"], "bots": {}}
        eq = self.equity
        if len(eq):
            out["final_equity"] = float(eq.iloc[-1])
            dd = (eq.cummax() - eq) / eq.cummax()
            out["max_drawdown"] = float(dd.max())
        ep = self.episodes
        for bot in self.bots:
            e = ep[ep["bot"] == bot] if len(ep) else ep
            n = len(e)
            out["bots"][bot] = {
                "episodes": n,
                "net_pnl": float(e["net_pnl"].sum()) if n else 0.0,
                "gross_pnl": float(e["gross_pnl"].sum()) if n else 0.0,
                "fees": float(e["fee"].sum()) if n else 0.0,
                "funding": float(e["funding"].sum()) if n else 0.0,
                "expectancy_R": float(e["R"].mean()) if n else None,
                "win_rate": float((e["net_pnl"] > 0).mean()) if n else None,
                "worst_R": float(e["R"].min()) if n else None,
                "loss_classes": e["loss_class"].value_counts().to_dict() if n else {},
            }
        if len(self.decisions):
            rej = self.decisions[self.decisions["action"] == "reject"]
            out["rejections"] = rej.groupby(["bot", "reason"]).size().to_dict() if len(rej) else {}
            out["rejections"] = {f"{k[0]}:{k[1]}": int(v) for k, v in out["rejections"].items()}
            dis = self.decisions[self.decisions["action"] == "disabled"]
            out["disabled"] = {r["bot"]: r.get("missing", "") for _, r in dis.iterrows()}
        if self.risk is not None:
            out["paused_sleeves"] = self.risk.paused
            out["desk_halted"] = self.risk.halted
        return out
