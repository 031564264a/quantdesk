"""12-30：Scroll は L1 に書き込む分の費用が別に引かれる（混んだ日は 1 件 約 0.2 ドル）。送る直前の計算に入れる。
費用が受け取りを超えるとき・読めないときは送らない。ほかのチェーンは、読み取りも計算も前と同じ。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("t_send_path", ROOT / "tests" / "test_send_path_1224.py")
T = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T)
ORACLE = "0x5300000000000000000000000000000000000002"


def _go(tmp_path, monkeypatch, fee_wei, chain="scroll"):
    """受け取り 1 USDC の依頼。fee_wei：L1 の費用の答え（例外なら読めない）。"""
    m, now, sent, _ = T._setup(tmp_path, monkeypatch, units=(("cx_a", chain, T.CTR),))
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {base: 0.5}\n")
    real, asked = m.rpc, []

    def rpc(c, method, params, timeout=15):
        if method == "eth_call" and params[0].get("to") == ORACLE:
            asked.append(params[0]["data"])
            if isinstance(fee_wei, Exception):
                raise fee_wei
            return hex(fee_wei)
        return real(c, method, params, timeout)
    monkeypatch.setattr(m, "rpc", rpc)
    r = T._run(m, now)
    return m, r, sent, asked


def test_scroll_sends_when_l1_fee_is_small(tmp_path, monkeypatch):
    m, r, sent, asked = _go(tmp_path, monkeypatch, 10 ** 12)      # 0.003 ドル
    assert len(sent) == 1 and len(asked) == 1 and asked[0].startswith("0x49948e0e")
    assert m.l1_cost_usd("scroll", "0x" + "ab" * 10, 3000.0) == 10 ** 12 / 1e18 * 3000 * m.L1_ROOM


def test_scroll_does_not_send_when_l1_fee_eats_the_profit(tmp_path, monkeypatch):
    _, r, sent, _ = _go(tmp_path, monkeypatch, 4 * 10 ** 14)      # 1.2 ドル × 1.2 > 受け取り 1 ドル
    assert not sent and "ガス代以下" in r["skipped"]["cx_a@scroll"]


def test_scroll_does_not_send_when_l1_fee_is_over_the_cap(tmp_path, monkeypatch):
    _, r, sent, _ = _go(tmp_path, monkeypatch, 2 * 10 ** 15)      # 7.2 ドル > 1 回の上限 5 ドル
    assert not sent and "上限" in r["skipped"]["cx_a@scroll"]


def test_scroll_does_not_send_when_l1_fee_is_unreadable(tmp_path, monkeypatch):
    for k, bad in enumerate((RuntimeError("timeout"), 0)):
        d = tmp_path / str(k)
        d.mkdir()
        _, _, sent, _ = _go(d, monkeypatch, bad)
        assert not sent


def test_other_chains_do_not_ask(tmp_path, monkeypatch):
    m, _, sent, asked = _go(tmp_path, monkeypatch, RuntimeError("聞かないはず"), chain="base")
    assert len(sent) == 1 and not asked and m.l1_cost_usd("base", "0x12", 3000.0) == 0.0


def test_zero_runs_are_counted_short(tmp_path, monkeypatch):
    m = T.B._load(tmp_path, monkeypatch)
    size = {}
    monkeypatch.setattr(m, "rpc", lambda c, me, p, timeout=15: size.update(n=int(p[0]["data"][10 + 64:10 + 128], 16)) or hex(1))
    m.l1_cost_usd("scroll", "0x" + "ab" * 4 + "00" * 100 + "cd", 1.0)
    assert size["n"] == m.L1_HEAD + 4 + 3 + 1


def _deploy(tmp_path, monkeypatch, fee_wei, bal_wei):
    """Scroll だけの審査済みの単位を置く回。残高と L1 の費用を決めて、出したか・何と記録したかを返す。"""
    m = T.B._load(tmp_path, monkeypatch)
    sent = []

    def rpc(c, method, params, timeout=15):
        if method == "eth_call" and params[0].get("to") == ORACLE:
            if isinstance(fee_wei, Exception):
                raise fee_wei
            return hex(fee_wei)
        return hex(1_800_000) if method == "eth_estimateGas" else hex(bal_wei)
    for k, v in {"ready": lambda r: "k", "load_limits": lambda: {}, "board": lambda: {"cx_a": {"totals": {"positive_verified": 1}}}, "finish": lambda r: r,
                 "native_usd": lambda c: 3000.0, "gate": lambda u, b: (True, [], {"chains": ["scroll"], "src": ""}), "fees": lambda c, lim: (10 ** 5, 0, 10 ** 9),
                 "rpc": rpc, "send_tx": lambda c, *a: sent.append(c) or "0xh", "wait_receipt": lambda c, h: {"status": "0x1", "contractAddress": "0x" + "22" * 20}}.items():
        monkeypatch.setattr(m, k, v)
    return sent, m.deploy(compile_fn=lambda *a: ("60" * 8000, []), signer_cls=lambda k: "s")["units"]["cx_a"]["scroll"], m


def test_scroll_deploy_counts_the_l1_fee(tmp_path, monkeypatch):
    """12-30 の実際の値：費用 0.000121 ETH・残高 0.00004 ETH。前は「足りる」と見て出し、口に断られて「設置に失敗」とだけ残った。"""
    for name, fee, bal, n, said in (("a", 121 * 10 ** 12, 4 * 10 ** 13, 0, "deposit_needed"), ("b", 121 * 10 ** 12, 2 * 10 ** 14, 1, "deployed"), ("c", RuntimeError("no"), 10 ** 18, 0, "error")):
        d = tmp_path / name
        d.mkdir()
        sent, rep, m = _deploy(d, monkeypatch, fee, bal)
        assert len(sent) == n and rep.startswith(said), (name, rep)
        assert not (m.ledger()[1].get("deploy_failed") or [])      # 足りない・読めない回は「失敗した契約」に数えない（入金の後、その日のうちに置ける）
