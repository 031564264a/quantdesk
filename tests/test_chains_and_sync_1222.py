"""12-22 オーナー指示：本番のチェーンを一覧で絞らない／同期は 3 分ごとに更新を確かめる。ネットに出ない。"""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIM = {"x_per_tx_usd": 1, "n_daily_loss_usd": 2, "max_gas_gwei": {"base": 0.5, "ethereum": 0}}


def _mod(rel, name):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_sender_fees_on_unlisted_chain(monkeypatch):
    ai = _mod("live/ai_live.py", "ai_live_nochain")
    monkeypatch.setattr(ai, "rpc", lambda c, m, p, **k: {"baseFeePerGas": hex(10 ** 9)} if "Block" in m else hex(10 ** 8))
    assert ai.fees("linea", LIM) == (21 * 10 ** 8, 10 ** 8, 21 * 10 ** 8)
    assert ai.fees("base", LIM)[0] == 5 * 10 ** 8 and ai.fees("ethereum", LIM)[2] == 0
    monkeypatch.setattr(ai.requests, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("聞かない")))
    assert ai.native_usd("unknown_btc_chain") is None      # 値段の分からない通貨を ETH とみなさない＝送らない
    assert ai.no_trap_check("linea", "0x", "0x", 0.1)[0] is False      # 閉じ込めを確かめられないチェーンには送らない


def test_liq_bot_keeps_money_caps_on_unlisted_chain():
    fl = _mod("live/bots/liq_flash_l2/bot.py", "liq_flash_nochain")
    import inspect

    class L:
        def loss_today(self):
            return 0.0
    names = list(inspect.signature(fl.preflight).parameters)

    def call(chain, cost):
        known = {"chain": chain, "limits": LIM, "ledger": L(), "cost_cap_usd": cost, "max_fee_wei": 10 ** 9, "base_fee_wei": 10 ** 9}
        return fl.preflight(**{n: known[n] for n in names})
    assert call("linea", 0.5) is None and call("ethereum", 0.5) == "chain_not_allowed" and call("base", 0.5) == "gas_price_over_cap"
    assert call("linea", 1.5) == "gas_cost_over_per_tx_limit"
    fee, tip = fl.bid("linea", 10.0, 10 ** 9, 10 ** 8, 200_000, 3000.0, 0.0, LIM, 0.0, balance=10 ** 18)
    assert fee * 200_000 / 1e18 * 3000 <= 1.0 and tip >= 10 ** 8


def test_relay_live_lane_only_off_when_zero(tmp_path):
    from quantdesk.agentdesk.rpc_relay import live_off_chains
    p = tmp_path / "l.yaml"
    p.write_text("max_gas_gwei: {ethereum: 0, base: 0.5}\n", encoding="utf-8")
    assert live_off_chains(p) == {"ethereum"} and live_off_chains() == set()


def test_page_has_no_chain_list():
    assert "許可されたチェーン" not in (ROOT / "index.html").read_text(encoding="utf-8")


def test_sync_checks_every_3_minutes_and_exits_early():
    sh = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")
    assert "OnCalendar=*:0/3" in (ROOT / "deploy/qd-sync.timer").read_text(encoding="utf-8")
    assert sh.index("sync_slot -mmin -14") < sh.index("mkdir -p $R/wiki/status") and sh.count("[ $SLOT = 0 ] ||") == 3   # 12-23 meta（P140）：稼ぎ手のノートの書き出しも 15 分の回だけ
    assert re.search(r'if \[ "\$OLD" != "\$NEW" \]; then\n  touch \$S/sync_again', sh)


def test_sync_rests_around_midnight_utc():
    """vlCVX（木曜 00:00 UTC ちょうど）を動かしている週だけ、その直前に送る係や中継を再起動しない。毎日は休まない（12-31：前は RAIN のために毎日 21 分）。"""
    import pathlib
    sh = (pathlib.Path(__file__).resolve().parents[1] / "deploy" / "qd-sync.sh").read_text(encoding="utf-8")
    i = sh.index("rest '3234.|3235.|40000' && exit 0")
    for risky in ("live/ai_live.py deploy >", "OLD=$($U git rev-parse HEAD)", "systemctl restart $s; echo \"restarted $s (code newer)\"", 'systemctl restart qd-relay; echo'):
        before = sh[:sh.index(risky)].splitlines()
        assert "hold" in before[-25:], risky      # 前の回が長引いても、再起動とデプロイの前で 00:01 まで待つ
    assert sh.index("QD_SYNC_COPY=1 exec") < i < sh.index("systemctl")
