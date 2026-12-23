"""12-23 オーナー許可：Polygon の Aave v2 の「値段の更新の後ろに並ぶ清算」（計測だけ）と、paper の利益の数え方。ネットに出ない。"""
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / "live" / "bots" / "liq_flash_l2"
A, C, D = "0x" + "aa" * 20, "0x" + "cc" * 20, "0x" + "dd" * 20
U = "0x" + "11" * 20


def _mod(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
def v2(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(BOT))
    monkeypatch.delitem(sys.modules, "follow", raising=False)
    bot = _mod("bot_v2t", BOT / "bot.py")
    monkeypatch.setattr(bot, "MODE", "send")            # 本番のプロセスの中で動いても
    f2 = _mod("follow_v2t", BOT / "follow_v2.py")
    main = SimpleNamespace(n="polygon", c=dict(bot.CHAINS["polygon"]), s={}, limits={}, ledger=None,
                           balance_quote=lambda: 7, native_usd=lambda: 0.05)
    yield f2, bot, f2.FollowV2(main, bot), main
    sys.modules.pop("follow", None)


def test_it_only_measures_even_inside_the_live_process(v2, monkeypatch):
    f2, bot, fx, main = v2
    assert fx.api.MODE == "measure" and fx.ch.signer is None and main.s["v2"]["follow"]["send"] is False
    ov = fx.api.dry_override(fx.ch.c)
    assert list(ov) == [f2.DRY_ADDR] == [fx.ch.contract] and ov[f2.DRY_ADDR]["stateDiff"]["0x" + "0" * 63 + "1"].endswith(f2.POOL[2:].lower())
    monkeypatch.setattr(fx, "guarded_send", lambda *a, **k: pytest.fail("送ってはいけない"))
    monkeypatch.setattr(fx, "_later", lambda ev, sent: None)
    monkeypatch.setattr(bot, "preflight", lambda *a: None)
    usdt = "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"
    ev = fx.decide({"hash": "0x1"}, 325 * 10 ** 9, {"user": U, "collateral": C, "debt": usdt, "amount": 1, "fee": "same", "path": (0, []),
                                                    "gas_used": 600_000, "profit": 8 * 10 ** 6, "profit_usd": 8.0, "debt_price": 10 ** 8, "debt_dec": 6}, {})
    assert ev["profit_usd"] == 8.0 and "skip" not in ev and fx.s["ready"] == 1 and fx.s["sent"] == 0


def test_contract_code_and_call_are_the_reviewed_unit(v2):
    f2, bot, fx, _ = v2
    src = (ROOT / "bots/fb_liq_aave2_poly_3f4a/unit.py").read_text(encoding="utf-8")
    assert f2.RUNTIME == re.search(r'^RUNTIME = "(0x[0-9a-f]+)"', src, re.M)[1]
    unit = _mod("unit_a2", ROOT / "bots/fb_liq_aave2_poly_3f4a/unit.py")
    hops = [(D, 0, A)]
    assert fx.api.liq_data(C, A, U, 123, (1, hops), 5) == unit.liq_data(1, C, A, U, 123, [list(h) for h in hops], 5)


def test_half_only_and_route_becomes_pools(v2):
    f2, bot, fx, _ = v2
    assert fx.amounts(1000_000, 1.0, 1.0) == [500_000 + 500 + 1] and bot is fx.api.bot
    asked = []
    fx.ch.one = lambda to, data: asked.append(to) or encode(["address"], [D])
    p = {"collateral": C, "debt": A, "path": bot.v3_path([C, U, A], [500, 3000])}
    assert fx.hops(p) == [(D, 0, U), (D, 0, A)] and fx.hops(p) and len(asked) == 2          # 2 回目は聞き直さない
    assert fx.hops({"collateral": A, "debt": A, "path": b""}) == []
    fx.pools, fx.ch.one = {}, lambda to, data: b"\0" * 32
    assert fx.hops(p) is None                                                              # プールが無い道は使わない


def test_positions_are_in_dollars_and_include_stable_debt(v2):
    f2, bot, fx, _ = v2
    ch, w = fx.ch, lambda x: (True, x.to_bytes(32, "big"))
    ch.oracle, ch.reserves = "0x" + "0e" * 20, {A: (0, "0x" + "a1" * 20, "0x" + "a2" * 20, "0x" + "a3" * 20, 6), C: (3, "0x" + "c1" * 20, "0x" + "c2" * 20, "0x" + "c3" * 20, 18)}
    cfg = 1 << 0 | 1 << 7                           # A を借り、C を担保
    usdc = 5 * 10 ** 14                             # 1 ドル = 0.0005 ETH
    vals = {ch.oracle + f2.USDCE[2:]: usdc, ch.oracle + A[2:]: usdc, ch.oracle + C[2:]: 10 ** 18, "0x" + "a2" * 20: 40 * 10 ** 6, "0x" + "a3" * 20: 60 * 10 ** 6, "0x" + "c1" * 20: 10 ** 17}

    def mc(chain, calls, par=False):
        out = []
        for to, data in calls:
            if to == f2.POOL:
                out.append(w(cfg))
            else:
                out.append(w(vals[to + data[-20:].hex()] if to == ch.oracle else vals[to]))
        return out
    fx.api.multicall = mc
    debts, cols = ch.positions(U)
    assert debts == [(A, 100 * 10 ** 6, 6, 10 ** 8, 100.0)] and cols == [(C, 10 ** 17, 18, 2000 * 10 ** 8, 200.0)]


def test_borrowers_come_from_the_paper_unit(v2, tmp_path, monkeypatch):
    f2, _, fx, _ = v2
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    monkeypatch.setattr(f2, "BOARDS", [a, b])
    assert fx.ch.watch == [] and "watch_error" in fx.ch.s
    b.write_text(json.dumps({"board": {f2.UNIT: {"latest": {"watch": [U, "bad", 3]}}}}))
    fx.ch._watch_at = 0
    assert fx.ch.watch == [U] and "watch_error" not in fx.ch.s and fx.ch.s["watching"] == 1


def test_reads_are_split_when_gas_runs_out(v2, monkeypatch):
    f2, bot, fx, _ = v2
    sizes = []

    def rpc(chain, m, p, timeout=8, bulk=False):
        assert bulk                                     # 準備の読みは本番の枠を使わない
        part = decode(["bool", "(address,bytes)[]"], bytes.fromhex(p[0]["data"][10:]))[1]
        sizes.append(len(part))
        if len(part) > 10:
            raise RuntimeError("out of gas")
        return "0x" + encode(["(bool,bytes)[]"], [[(True, x[1]) for x in part]]).hex()
    monkeypatch.setattr(bot, "rpc", rpc)
    got = fx.api.multicall("polygon", [(A, bytes([i])) for i in range(30)])
    assert [r[1] for r in got] == [bytes([i]) for i in range(30)] and sizes[0] == 25


# ---- paper の利益の数え方 ----
def run(rn, *steps):
    sb = {"totals": {}, "latest": {}}
    for head, new, now, usd in steps:
        rn.merge(sb, {"head": head, "sim_positive_step": new, "sim_positive_now": now, "est_net_usd": usd})
    return sb["totals"]


def test_only_profit_still_there_in_a_later_block_is_kept():
    rn = _mod("runner_1223", ROOT / "runner" / "runner.py")
    t = run(rn, (10, 1, 1, 0.3), (11, 0, 0, 0))                                      # 次のブロックで消えた
    assert t["est_net_usd"] == 0.3 and t["gone_verified"] == 1 and "est_net_kept_usd" not in t
    t = run(rn, (10, 1, 1, 0.3), (11, 0, 1, 0), (12, 0, 1, 0))                       # 残っていた：1 回だけ数える
    assert t["est_net_kept_usd"] == 0.3 and t["kept_verified"] == 1
    t = run(rn, (10, 1, 1, 0.3), (11, 1, 1, 0.2), (12, 0, 0, 0))                     # 別の新しい機会は、前の機会が残った証拠にしない
    assert t["gone_verified"] == 2 and "kept_verified" not in t
    t = run(rn, (10, 2, 2, 0.4), (11, 0, 1, 0))                                      # 2 つのうち 1 つ残った
    assert t["est_net_kept_usd"] == pytest.approx(0.2) and t["gone_verified"] == 1
    t = run(rn, (10, 1, 1, 0.3), (10, 0, 1, 0))                                      # 同じブロックを 2 回見ただけ：まだ決めない
    assert "kept_verified" not in t and "gone_verified" not in t
    sb = {"totals": {}, "latest": {}}
    rn.merge(sb, {"opportunities": 1, "est_net_usd": 5.0, "positive": 1})             # 試し実行をしない単位
    assert "seen_gain" not in sb


def test_a_changed_limit_restarts_the_live_bots():
    """上限の表を変えたら、本番 bot が読み直す（12-23：2 → 10 ドルが 19 分効いていなかった）。"""
    sh = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")
    live = sh[sh.index("for s in $(systemctl list-units 'qd-live-*'"):]
    assert 'git ls-files -z -- "$dir" live/limits.yaml |' in live[:live.index("done")]
    assert sh.index("[ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ]") < sh.index("live/limits.yaml |")
