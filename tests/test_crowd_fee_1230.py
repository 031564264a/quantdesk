"""12-30：混んだブロックに入る値段・成功した後の間隔・大きい件から送る（notes/2026-12-30-0345-price-not-speed.md）。上限と守りは変えていないことも確かめる。"""
import importlib.util
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("t_send_path_base", ROOT / "tests" / "test_send_path_1224.py")
S = importlib.util.module_from_spec(_s)
_s.loader.exec_module(S)
ROWS = json.loads((ROOT / "tests" / "data" / "avax_crash_blocks_1230.json").read_text(encoding="utf-8"))["rows"]
G, NPX, GAS = 10 ** 9, 5.93, 1_800_000
CTR = "0x" + "22" * 20


def _c(base=100, ratio=0.99, tips=(10, 20, 30, 40, 50, 60), limit=80_000_000):
    return {"base": int(base * G), "ratio": ratio, "tips": [int(t * G) for t in tips], "limit": limit}


def _usd(max_fee, gas=GAS, npx=NPX):
    return gas * max_fee / 1e18 * npx


def test_tip_is_read_from_the_newest_full_block_only(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    assert m.crowd_tip(_c(ratio=0.5), GAS) == 0                      # 空いている
    assert m.crowd_tip(_c(), GAS) == 10 * G                          # 1.8M ÷ 80M ＝ 2.25%、空きの 1% を引いて 2% の所
    assert m.crowd_tip(_c(limit=8_000_000), GAS) == 50 * G           # 小さいブロックでは 4 分の 1 ほどを押しのける
    assert m.crowd_tip(_c(limit=2_000_000), GAS) == 60 * G           # 半分より上は、読んだいちばん高い値
    assert m.crowd_tip(_c(tips=()), GAS) == 0


def test_price_never_passes_any_cap_and_never_pays_over_half(tmp_path, monkeypatch):
    m, rnd, changed = S.B._load(tmp_path, monkeypatch), random.Random(1230), 0
    for _ in range(4000):
        c = _c(rnd.uniform(1, 600), rnd.choice([0.2, 0.89, 0.9, 0.99, 1.0]), sorted(rnd.uniform(0, 3000) for _ in range(6)), rnd.choice([3_000_000, 15_000_000, 80_000_000]))
        got, room, cap, bal = rnd.uniform(0.01, 3000), rnd.uniform(0.1, 15), rnd.choice([None, 570, 2500]), rnd.choice([None, int(rnd.uniform(0.01, 5) * 1e18)])
        chain, tip0 = rnd.choice(["avalanche", "polygon", "optimism"]), int(rnd.uniform(0, 50) * G)
        max0 = c["base"] * 2 + tip0
        why, mf, tip = m.crowd_fee(chain, c, cap, got, room, GAS, max0, tip0, NPX, bal)
        if why or (mf, tip) == (max0, tip0):
            assert (mf, tip) == (max0, tip0)                         # 断る・変えないときは、元の値段のまま返す
            continue
        changed += 1
        assert _usd(mf) <= min(room, got / 2) * 1.000001 and 0 < tip <= mf - c["base"]
        assert cap is None or mf <= cap * G
        assert bal is None or GAS * mf <= bal
        assert chain == "avalanche" or tip >= tip0 or _usd(c["base"] + tip0) > min(room, got / 2) * 0.99 or (cap and c["base"] + tip0 > cap * G * 0.99) or (bal and GAS * (c["base"] + tip0) > bal * 0.99)
    assert changed > 500


def test_unknown_state_keeps_the_old_price(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    for c, got in ((None, 50.0), (_c(), None), (_c(), 0.0)):
        assert m.crowd_fee("avalanche", c, 570, got, 5, GAS, 201 * G, G, NPX, None) == (None, 201 * G, G)
    why, mf, tip = m.crowd_fee("avalanche", _c(300, tips=[900] * 6), 570, 50.0, 5, GAS, 601 * G, G, NPX, None)
    assert "混んでいて入れない値段" in why and (mf, tip) == (601 * G, G)
    assert m.crowd_fee("optimism", _c(1, 0.4), None, 0.5, 5, GAS, 3 * G, G, 3000.0, None) == (None, 3 * G, G)      # 空いていれば、口のすすめる値のまま


def _enter(m, new, tip0):
    n = 0
    for _, base, ratio, tips, limit, need in ROWS:
        mf, tip = min(base * 2 + tip0, 570 * G), tip0
        room = 5 * 0.999
        mf = m.fit_fee(mf, base * 9 // 8 + tip0, GAS, NPX, room)
        if new:
            why, mf, tip = m.crowd_fee("avalanche", {"base": base, "ratio": ratio, "tips": tips, "limit": limit}, 570, 200.0, room, GAS, mf, tip, NPX, None)
            if why:
                continue
        assert new is False or _usd(mf) <= 5
        n += _usd(mf) <= 5 and min(mf, base + tip) >= need
    return n


def test_real_crash_blocks_are_entered_more_often(tmp_path, monkeypatch):
    """12-03・12-05 の Avalanche の実際のブロック。口のすすめるチップが 0（いまの値）でも 150 gwei でも、前の値段より多く次のブロックに入る。"""
    m = S.B._load(tmp_path, monkeypatch)
    old0, new0, new150 = _enter(m, False, 0), _enter(m, True, 0), _enter(m, True, 150 * G)
    assert abs(new0 - new150) <= 2 and new0 >= old0 + 40 and new0 > len(ROWS) * 0.6      # 12-30 の値：前 78・新 124（193 回中）


# ---- 送る道を通しで ----
def _world(tmp_path, monkeypatch, units, hist, limits="x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {avalanche: 570, polygon: 3000, base: 2}\n", got=100, status="0x1"):
    over = {"eth_feeHistory": hist, "eth_getBlockByNumber": {"baseFeePerGas": hex(100 * G), "gasLimit": hex(80_000_000)}, "eth_estimateGas": hex(1_500_000), "eth_getBalance": hex(10 ** 20)}
    m, now, sent, calls = S._setup(tmp_path, monkeypatch, units=units, over=over)
    (tmp_path / "live" / "limits.yaml").write_text(limits)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", False)
    monkeypatch.setattr(m, "native_usd", lambda c: NPX)
    monkeypatch.setattr(m, "no_trap_check", lambda chain, to, data, cost, fee, logs: (True, "", got - cost))
    return m, now, sent, calls


FULL = {"baseFeePerGas": [hex(90 * G), hex(100 * G)], "gasUsedRatio": [0.99], "reward": [[hex(200 * G)] * 6]}
IDLE = {"baseFeePerGas": [hex(90 * G), hex(100 * G)], "gasUsedRatio": [0.3], "reward": [[hex(200 * G)] * 6]}


def test_full_block_raises_the_tip_on_the_way_out(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, (("fb_liq_t_avax", "avalanche", CTR),), FULL)
    r = S._run(m, now)
    assert len(sent) == 1, r["skipped"]
    gas, max_fee, tip = sent[0][4:7]
    assert gas == 1_800_000 and tip == 240 * G and 340 * G <= max_fee <= 570 * G and _usd(max_fee, gas) <= 5


def test_idle_block_unreadable_state_and_base_keep_the_old_price(tmp_path, monkeypatch):
    for name, unit, chain, hist in (("a", "fb_liq_t_avax", "avalanche", IDLE), ("b", "fb_liq_t_avax", "avalanche", RuntimeError("no")), ("c", "fb_liq_t_base", "base", FULL)):
        d = tmp_path / name
        d.mkdir()
        m, now, sent, calls = _world(d, monkeypatch, ((unit, chain, CTR),), hist, "x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {avalanche: 570, base: 570}\n")
        r = S._run(m, now)
        assert len(sent) == 1, r["skipped"]
        assert sent[0][5:7] == (200 * G, 0)
        assert (chain, "eth_feeHistory") not in calls if chain == "base" else True


def test_price_out_of_reach_is_not_sent(tmp_path, monkeypatch):
    hot = {**FULL, "reward": [[hex(900 * G)] * 6]}
    m, now, sent, _ = _world(tmp_path, monkeypatch, (("fb_liq_t_avax", "avalanche", CTR),), hot)
    r = S._run(m, now)
    assert sent == [] and "混んでいて入れない値段" in r["skipped"]["fb_liq_t_avax@avalanche"]


def _again(m, monkeypatch, unit, chain, now, n, why="純益 0.5 ドル"):
    sel = m.selector_of(S.B.GOOD, "liquidate")
    monkeypatch.setattr(m, "board", lambda: {unit: {"last_ok": now - 0.5, "totals": {"positive_verified": 1},
                        "latest": {"intents": [{"chain": chain, "data": sel + "00" * 31 + f"{n:02x}" + "00" * 64, "why": why}]}}})


def test_liquidation_units_rest_3s_after_success_and_60s_after_revert(tmp_path, monkeypatch):
    for name, unit, ok, waits in (("a", "fb_liq_t_avax", True, 3), ("b", "fb_arb_t_avax", True, 60)):
        d = tmp_path / name
        d.mkdir()
        m, now, sent, _ = _world(d, monkeypatch, ((unit, "avalanche", CTR),), IDLE)
        S._run(m, now)
        assert len(sent) == 1
        for dt, n in ((waits - 1, 1), (waits + 1, 2)):
            _again(m, monkeypatch, unit, "avalanche", now + dt, 77)
            S._run(m, now + dt)
            assert len(sent) == n, (name, dt)
    (tmp_path / "c").mkdir()
    m = S.B._load(tmp_path / "c", monkeypatch)
    state, today = {}, {"loss_usd": 0.0, "sent": 0}
    m.apply_result({"job": {"unit": "fb_liq_t_avax", "now": 1000.0, "gap": m.SEND_GAP_LIQ, "why": "", "hold": None}, "used": 0.1, "ok": False, "got": None, "row": {"status": "0x0"}}, today, state)
    assert state["fb_liq_t_avax"] + m.SEND_GAP_LIQ == 1000.0 + m.SEND_GAP      # 取り消しの後は、今までどおり 60 秒


def test_bigger_one_goes_first_on_the_same_chain(tmp_path, monkeypatch):
    units = tuple((f"fb_liq_{x}_avax", "avalanche", CTR) for x in "abc")
    m, now, sent, _ = _world(tmp_path, monkeypatch, units, IDLE)
    sel = m.selector_of(S.B.GOOD, "liquidate")
    nets = {"a": (1.5, 2.0), "b": (0.3, 30.25), "c": (5.0,)}
    monkeypatch.setattr(m, "board", lambda: {f"fb_liq_{k}_avax": {"last_ok": now - 1, "totals": {"positive_verified": 1}, "latest": {"intents": [
        {"chain": "avalanche", "data": sel + "00" * 30 + f"{ord(k):02x}{i:02x}" + "00" * 64, "why": f"借り手 x、純益 {v} ドル"} for i, v in enumerate(vs)]}} for k, vs in nets.items()})
    S._run(m, now)
    assert sent and sent[0][3].endswith("6201" + "00" * 64)      # b（0x62）の 2 件目＝30.25 ドル
    assert m._said_net({"why": "数字なし"}) == 0.0 and m._said_net(None) == 0.0
