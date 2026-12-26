"""12-16 22:40 オーナー決定 A：AI の本番 bot の関門と送信係。"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

GOOD = """
pragma solidity 0.8.24;
contract Contract {
    address immutable owner; address pool;
    error NotEnoughProfit();
    constructor(address o, address p) { owner = o; pool = p; }
    function liquidate(address u, uint256 a, uint256 minProfit) external {
        require(msg.sender == owner, "owner");
        if (a == 0) revert NotEnoughProfit();
    }
    function onMorphoFlashLoan(uint256 x, bytes calldata d) external { require(msg.sender == pool, "pool"); }
    function rescue(address t) external { require(msg.sender == owner, "owner"); }
}
"""


def _load(tmp, monkeypatch):
    s = importlib.util.spec_from_file_location("ail", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    monkeypatch.setattr(m, "ROOT", tmp)
    monkeypatch.setattr(m, "SWITCH", tmp / "AUTO_RELEASE")
    monkeypatch.setattr(m, "KILL", tmp / "KILL")
    monkeypatch.setattr(m, "KMS_ENV", tmp / "env")
    monkeypatch.setattr(m, "REG", tmp / "reg.json")
    monkeypatch.setattr(m, "LEDGER", tmp / "led.json")
    monkeypatch.setattr(m, "OUT", tmp / "out.json")
    (tmp / "live").mkdir()
    (tmp / "live" / "limits.yaml").write_text("x_per_tx_usd: 0.5\nn_daily_loss_usd: 2\nmax_gas_gwei: {base: 0.5}\n")
    (tmp / "env").write_text("KMS_KEY_ID=k\n")
    u = tmp / "bots" / "cx_a" / "live"
    u.mkdir(parents=True)
    (u / "Contract.sol").write_text(GOOD)
    (u / "live.yaml").write_text("guarantor: flashloan_revert\nentry: liquidate\nchains: [base]\nargs_base: [0x" + "11" * 20 + "]\n")
    return m


def test_static_check_catches_unguarded_and_banned():
    s = importlib.util.spec_from_file_location("ail2", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    assert m.static_check(GOOD, "liquidate") == []
    bad = GOOD.replace('require(msg.sender == owner, "owner");\n        if', "if").replace("function rescue", "function sweep")
    assert any("liquidate を owner 以外" in p for p in m.static_check(bad, "liquidate"))
    assert any("delegatecall" in p for p in m.static_check(GOOD.replace("revert NotEnoughProfit();", "pool.delegatecall(\"\");"), "liquidate"))
    assert any("callback" in p for p in m.static_check(GOOD.replace('require(msg.sender == pool, "pool");', ""), "liquidate"))


def test_gate_needs_paper_positive(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    ok, probs, _ = m.gate("cx_a", {"cx_a": {"totals": {"positive": 0}}})
    assert not ok and any("プラス" in p for p in probs)
    # P68：見積もりだけの positive では通らない
    ok, probs, _ = m.gate("cx_a", {"cx_a": {"totals": {"positive": 5, "positive_verified": 0}}})
    assert not ok and any("見積もりだけ" in p for p in probs)
    ok, probs, cfg = m.gate("cx_a", {"cx_a": {"totals": {"positive_verified": 1}}})
    assert ok and cfg["entry"] == "liquidate"


def test_execute_only_sends_entry_to_own_contract(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    ctr = "0x" + "22" * 20
    m.REG.write_text(json.dumps({"cx_a": {"base": ctr}}))
    sel = m.selector_of(GOOD, "liquidate")
    now = 1_000_000.0
    b = {"cx_a": {"last_ok": now - 10, "totals": {"positive_verified": 1},
                  "latest": {"intents": [{"chain": "base", "data": "0xdeadbeef" + "00" * 32},
                                         {"chain": "base", "data": sel + "00" * 96, "why": "x"},
                                         {"chain": "optimism", "data": sel}]}}}
    monkeypatch.setattr(m, "board", lambda: b)
    sent = []

    def rpc(chain, method, params, timeout=15):
        if method == "eth_call":
            if params[0].get("data") == "0x313ce567":
                return hex(6)
            assert params[0]["to"] == ctr and params[0]["from"] == m.OWNER
            return "0x"
        if method == "eth_simulateV1":   # 12-18：自分の契約に USDC が 1 ドル入る（換金できるお金だけ・ガス代を超える）
            return [{"calls": [{"status": "0x1", "logs": [{"address": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
                     "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + ctr[2:]], "data": hex(10 ** 6)}]}]}]
        return {"eth_estimateGas": "0x5208", "eth_getBlockByNumber": {"baseFeePerGas": "0x1"}, "eth_maxPriorityFeePerGas": "0x0",
                "eth_getTransactionReceipt": {"status": "0x1", "gasUsed": "0x5208", "effectiveGasPrice": "0x1", "logs": [
                    {"address": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "data": hex(3 * 10 ** 6),
                     "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + m.OWNER[2:].lower()]}]}}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "native_usd", lambda c: 3000.0)
    monkeypatch.setattr(m, "send_tx", lambda chain, signer, to, data, gas, mf, tip: sent.append((chain, to, data[:10])) or "0xh")
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    r = m.execute(signer_cls=lambda k: object(), now=now)
    assert sent == [("base", ctr, sel)]
    # 12-22：利益は試算（1 ドル）でなく受領書（3 ドル）で数える
    assert r["sent"][0]["received_usd"] == 3.0 and r["sent"][0]["profit_is"] == "receipt"
    assert m.ledger()[1]["profit_usd"] == 3.0
    assert any("entry" in v for v in r["skipped"].values()) and any("契約が無い" in v for v in r["skipped"].values())


def test_nothing_without_switch(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    r = m.execute(signer_cls=lambda k: 1 / 0)
    assert not r["sent"] and "スイッチ" in r["note"]


def test_moonwell_live_files_pass_gate_and_selector_matches():
    """12-17 00:00 オーナー指示：Moonwell（Base）を送信係につなぐ。関門を通り、依頼の関数が live.yaml の entry と一致する。"""
    s = importlib.util.spec_from_file_location("ail3", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    ok, probs, cfg = m.gate("fb_liq_moonwell_base", {})
    assert ok, probs
    su = importlib.util.spec_from_file_location("fbmw", ROOT / "bots" / "fb_liq_moonwell_base" / "unit.py")
    u = importlib.util.module_from_spec(su)
    su.loader.exec_module(u)
    assert m.selector_of(cfg["src"], cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert cfg["chains"] == ["base"] and len(cfg["args_base"]) == 3


def test_no_trap_check_blocks_uncashable_tokens_and_needs_net_after_gas(tmp_path, monkeypatch):
    """12-18 16:55 オーナー指示：dry run でガス代を引いてプラスなら送ってよい。sUSDX のような閉じ込めは絶対に起こさない。"""
    m = _load(tmp_path, monkeypatch)
    ctr, usdc, susdx = "0x" + "22" * 20, "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0xeb6d2c72" + "00" * 16
    pad = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    state = {}

    def rpc(chain, method, params, timeout=15):
        if method == "eth_simulateV1":
            if state.get("sim") == "fail":
                raise RuntimeError('{"code": -32601, "message": "method not found"}')
            return [{"calls": [{"status": state.get("status", "0x1"), "logs": state["logs"]}]}]
        if method == "debug_traceCall":
            raise RuntimeError("not supported")
        if method == "eth_call":
            return hex(6)
        raise AssertionError(method)
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "native_usd", lambda c: 3000.0)
    usdc_in = {"address": usdc, "topics": [m.T_TRANSFER, pad("0x" + "99" * 20), pad(ctr)], "data": hex(2 * 10 ** 6)}
    state["logs"] = [usdc_in]
    ok, why, net = m.no_trap_check("base", ctr, "0x", 0.05)
    assert ok and abs(net - 1.95) < 1e-9
    # 換金できないトークン（sUSDX）が契約に残る → 送らない
    state["logs"] = [usdc_in, {"address": susdx, "topics": [m.T_TRANSFER, pad("0x" + "99" * 20), pad(ctr)], "data": hex(10 ** 18)}]
    ok, why, _ = m.no_trap_check("base", ctr, "0x", 0.05)
    assert not ok and "閉じ込め" in why
    # いったん受け取っても同じ取引の中で全部売れば残らない → よい
    state["logs"] += [{"address": susdx, "topics": [m.T_TRANSFER, pad(ctr), pad("0x" + "88" * 20)], "data": hex(10 ** 18)}]
    assert m.no_trap_check("base", ctr, "0x", 0.05)[0]
    # 純益がガス代以下 → 送らない
    state["logs"] = [usdc_in]
    ok, why, _ = m.no_trap_check("base", ctr, "0x", 2.5)
    assert not ok and "ガス代以下" in why
    # 試しに動かせない・知らないチェーン → 送らない（確かめられないときは送らない側）
    state["sim"] = "fail"
    assert not m.no_trap_check("base", ctr, "0x", 0.05)[0]
    assert not m.no_trap_check("zora", ctr, "0x", 0.05)[0]


def test_mantle_is_ready_for_live_but_waits_for_owner_limits():
    """12-19 オーナー指示「Mantle を本番に出す」：換金できるお金の表に Mantle があり、確認済みの契約の写しだけを先にデプロイできる。"""
    import json as _j
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    src = (root / "live" / "ai_live.py").read_text(encoding="utf-8")
    assert '"mantle": {"0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8": "price"' in src
    assert "0x779ded0c9e1022225f8e0630b35a9b54be713736" not in src                       # USDT0 は現金に数えない
    rv = _j.loads((root / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    assert "fb_liq_aave_mantle" in rv
    a = (root / "bots" / "fb_liq_aave_mantle" / "live" / "Contract.sol").read_bytes().replace(b"\r\n", b"\n")
    b = (root / "bots" / "fb_liq_aavefork_arb" / "live" / "Contract.sol").read_bytes().replace(b"\r\n", b"\n")
    assert a == b                                                                         # 確認済みの契約と同じ中身


def test_cash_table_covers_every_reviewed_units_chain():
    """12-19：確認済みの一覧に載せた単位のチェーンは、どれも換金できるお金の表にある（無いと全部見送りになる）。"""
    import json as _j
    from pathlib import Path as _P
    from live import ai_live as al
    root = _P(__file__).resolve().parents[1]
    for unit in _j.loads((root / "live" / "ai_reviewed.json").read_text(encoding="utf-8")):
        if unit.startswith("_"):      # _shared_executor（共有の実行契約）は単位ではない
            continue
        cfg = al.load_yaml_flat(root / "bots" / unit / "live" / "live.yaml")
        for ch in cfg["chains"]:
            assert ch in al.CASH and all(t == t.lower() and len(t) == 42 for t in al.CASH[ch]), (unit, ch)


class _Resp:
    def __init__(self, j):
        self.j = j

    def json(self):
        return self.j


def test_price_is_remembered_for_a_minute_but_failures_are_not(tmp_path, monkeypatch):
    """12-23：値段は 60 秒だけ覚える。読めなかったときは覚えず None を返す（費用を計算できないので送らない）。"""
    m = _load(tmp_path, monkeypatch)
    calls, st = [], {"t": 1000.0, "fail": True}

    def get(url, timeout=20):
        calls.append(url)
        if st["fail"]:
            raise OSError("down")
        return _Resp({"coins": {url.rsplit("/", 1)[1]: {"price": 2000.0 + len(calls)}}})
    monkeypatch.setattr(m.requests, "get", get)
    monkeypatch.setattr(m.time, "time", lambda: st["t"])
    assert m.native_usd("base") is None and m.native_usd("base") is None and len(calls) == 2
    st["fail"] = False
    a = m.native_usd("base")
    assert m.native_usd("arbitrum") == a and len(calls) == 3        # 同じ通貨（ETH）は 1 回だけ聞く
    st["t"] += m.PRICE_TTL + 1
    assert m.native_usd("base") != a and len(calls) == 4
    st["t"] += m.PRICE_TTL + 1
    st["fail"] = True
    assert m.native_usd("base") is None                             # 古い値段で代用しない
    assert m.native_usd("no_such_chain") is None


def test_native_price_falls_back_to_the_wrapped_token_only_where_listed(tmp_path, monkeypatch):
    """12-23：pls は CoinGecko の名前で値段が返らなかった。ラップした native の番地で聞き直す。それも無ければ None（送らない）。"""
    m = _load(tmp_path, monkeypatch)
    have = {}
    monkeypatch.setattr(m, "_llama_usd", lambda k: have.get(k))
    assert m.native_usd("pls") is None and m.native_usd("base") is None
    have[m.NATIVE_ALT["pls"]] = 0.00002
    assert m.native_usd("pls") == 0.00002 and m.native_usd("base") is None
    assert m.NATIVE_ALT["pls"].split(":")[1] in m.CASH["pls"]


def _exec_env(m, monkeypatch, ctr, over=None, log=None):
    """execute を動かすための偽の中継。over で method ごとの答え（例外も可）を差し替える。"""
    usdc = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
    lg = {"address": usdc, "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + ctr[2:]], "data": hex(10 ** 6)}
    ans = {"eth_estimateGas": "0x5208", "eth_getBlockByNumber": {"baseFeePerGas": "0x1"}, "eth_maxPriorityFeePerGas": "0x0",
           "eth_simulateV1": [{"calls": [{"status": "0x1", "logs": [lg]}]}],
           "eth_getTransactionReceipt": {"status": "0x1", "blockNumber": "0x10", "gasUsed": "0x5208", "effectiveGasPrice": "0x1", "logs": [lg]}, **(over or {})}

    def rpc(chain, method, params, timeout=15):
        if log is not None:
            log.append(method)
        if method == "eth_call":
            v = ans.get("eth_call", hex(6) if params[0].get("data") == "0x313ce567" else "0x")
        else:
            v = ans[method]
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "native_usd", lambda c: 3000.0)


def _one_intent(m, monkeypatch, tmp_path):
    ctr = "0x" + "22" * 20
    m.SWITCH.write_text("")
    m.REG.write_text(json.dumps({"cx_a": {"base": ctr}}))
    sel = m.selector_of(GOOD, "liquidate")
    now = m.time.time()
    monkeypatch.setattr(m, "board", lambda: {"cx_a": {"last_ok": now - 1, "totals": {"positive_verified": 1},
                                                      "latest": {"intents": [{"chain": "base", "data": sel + "00" * 96, "why": "x"}]}}})
    return ctr, now


def test_parallel_reads_never_send_when_any_check_fails(tmp_path, monkeypatch):
    """12-23：ガス・手数料・値段を同時に聞くようにしても、どれか 1 つでも読めない・取り消しなら送らない。"""
    m = _load(tmp_path, monkeypatch)
    ctr, now = _one_intent(m, monkeypatch, tmp_path)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    sent = []
    monkeypatch.setattr(m, "send_tx", lambda *a: sent.append(a) or "0xh")
    boom = RuntimeError("execution reverted")
    for over in ({"eth_call": boom}, {"eth_estimateGas": boom}, {"eth_getBlockByNumber": boom}, {"eth_simulateV1": boom, "debug_traceCall": boom}):
        _exec_env(m, monkeypatch, ctr, over)
        r = m.execute(signer_cls=lambda k: object(), now=now)
        assert not sent and not r["sent"] and r["skipped"], over
    _exec_env(m, monkeypatch, ctr)
    monkeypatch.setattr(m, "native_usd", lambda c: None)            # 値段が読めない
    m.execute(signer_cls=lambda k: object(), now=now)
    assert not sent
    log = []
    _exec_env(m, monkeypatch, ctr, {"eth_call": boom}, log)         # 12-23 夜：試算もほかの読み取りと同時に聞く（往復 1 回分速い）。取り消しなら送らないのは同じ
    m.execute(signer_cls=lambda k: object(), now=now)
    # 12-24：閉じ込めの確認に使う試しの実行も同時に聞くようにした（往復 1 回分速い）ので、eth_simulateV1 は聞かれてよい。送らないのは同じ
    assert "eth_call" in log and not sent
    _exec_env(m, monkeypatch, ctr)
    r = m.execute(signer_cls=lambda k: object(), now=now)
    assert len(sent) == 1 and r["sent"][0]["block"] == 16
    assert 0 <= r["sent"][0]["check_ms"] <= r["sent"][0]["age_at_send_ms"] <= r["sent"][0]["intent_age_ms"]


def test_signer_is_reused():
    s = importlib.util.spec_from_file_location("ail4", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    made = []

    class S:
        def __init__(self, k):
            made.append(k)
    assert m.cached_signer(S, "k") is m.cached_signer(S, "k") and m.cached_signer(S, "k2") is not m.cached_signer(S, "k") and made == ["k", "k2"]


OPEN = 7 * 86400 * 2973        # 木曜 00:00 UTC（2026-12-24）
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
KICK = "fb_keeper_vlcvx_kick_eth"


def _pre(tmp_path, monkeypatch, head_ts=OPEN - 1, clock=OPEN + 2.0, weth=137 * 10 ** 15, status="0x1", bal=10 ** 15, base=24 * 10 ** 7, token=WETH):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 1\nn_daily_loss_usd: 2\nmax_gas_gwei: {ethereum: 0.7}\n")
    ctr = "0x" + "22" * 20
    m.REG.write_text(json.dumps({"cx_z": {}, KICK: {"ethereum": ctr}}))
    sel = m.selector_of(GOOD, "liquidate")
    it = [{"chain": "ethereum", "data": sel + x * 96, "opens_at": OPEN} for x in ("00", "01")]
    monkeypatch.setattr(m, "board", lambda: {KICK: {"last_ok": clock - 40, "latest": {"intents": it}}})
    monkeypatch.setattr(m, "gate", lambda u, b=None: (True, [], {"src": GOOD, "entry": "liquidate"}))
    monkeypatch.setattr(m, "native_usd", lambda c: 1468.0)
    monkeypatch.setattr(m, "_token_usd", lambda c, t, k: 1468.0)
    monkeypatch.setattr(m.time, "time", lambda: clock)
    monkeypatch.setattr(m, "wait_receipt", lambda *a: None)
    calls, sent = [], []

    def rpc(chain, method, params, timeout=15):
        calls.append(method)
        if method == "eth_simulateV1":
            assert params[0]["blockStateCalls"][0]["blockOverrides"] == {"time": hex(head_ts + 12)}
            return [{"calls": [{"status": status, "gasUsed": hex(750_000), "logs": [{"address": token, "data": hex(weth),
                    "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + m.OWNER[2:].lower()]}]}]}]
        if method == "eth_call" and params[0]["data"] != "0x313ce567":
            raise RuntimeError("今の状態では NothingKicked")
        return {"eth_getBlockByNumber": {"timestamp": hex(head_ts), "baseFeePerGas": hex(base)}, "eth_getBalance": hex(bal), "eth_call": hex(18)}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "send_tx", lambda chain, s, to, data, gas, mf, tip: sent.append((to, gas, mf, tip)) or "0xh")
    return m, m.execute(signer_cls=lambda k: object(), now=clock), sent, calls, ctr


def test_pre_open_sends_once_when_next_block_must_be_open(tmp_path, monkeypatch):
    """12-23 オーナー許可：vlCVX だけ、時刻を進めた試算が通れば、開くブロックの直前に送る。"""
    assert OPEN == 1798070400
    m, r, sent, _, ctr = _pre(tmp_path, monkeypatch)
    assert len(sent) == 1, r                                 # 2 つ目の依頼は同じ機会の小さい版なので出さない
    to, gas, mf, tip = sent[0]
    assert to == ctr and gas == 975_000 and gas * mf / 1e18 * 1468 <= 1.0 and mf <= 0.7e9 and mf - tip >= 24 * 10 ** 7 * 9 // 8
    assert r["sent"][0]["pre_open"] is True and 0 < m.ledger()[1]["loss_usd"] <= 1.0     # 受領書が無ければ最悪の額を損に数える


def test_pre_open_refuses(tmp_path, monkeypatch):
    bad = [({"head_ts": OPEN - 13}, "まだ開かない"),                     # 次のブロックは開く前：入れば取り消される
           ({"clock": OPEN - 60.0, "head_ts": OPEN - 61}, "まだ開かない"),
           ({"clock": OPEN + 10.5}, "間に合わない"),
           ({"status": "0x0"}, "取り消し"),
           ({"token": "0x" + "77" * 20}, "閉じ込め"),
           ({"weth": 10 ** 14}, "純益がガス代以下"),
           ({"base": 65 * 10 ** 7}, "入れない"),
           ({"bal": 10 ** 14}, "入れない")]
    for i, (kw, why) in enumerate(bad):
        d = tmp_path / str(i)
        d.mkdir()
        _, r, sent, _, _ = _pre(d, monkeypatch, **kw)
        assert sent == [] and why in r["skipped"][KICK + "@ethereum"], (kw, r)


def test_pre_open_after_open_uses_the_usual_check(tmp_path, monkeypatch):
    _, r, sent, calls, _ = _pre(tmp_path, monkeypatch, head_ts=OPEN + 11, clock=OPEN + 13.0)
    assert sent == [] and "試算で取り消し" in r["skipped"][KICK + "@ethereum"] 


def test_pre_open_is_only_for_listed_unit(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "rpc", lambda *a, **k: 1 / 0)
    assert list(m.PRE_OPEN) == [KICK]
    for unit, chain, at in (("cx_a", "ethereum", OPEN), (KICK, "base", OPEN), (KICK, "ethereum", OPEN + 5), (KICK, "ethereum", str(OPEN))):
        assert "許していない" in m.pre_open(chain, unit, "0x" + "22" * 20, "0x", at, {})[0]


AAVE4, DUE = "fb_liq_aave4_eth", 1798482836          # 2026-12-29 03:33:56 JST（見込み）


def _once(tmp_path, monkeypatch, user="d185e7fafa5d75c7fcb3ff0844fe4c307d8fd57a", head_ts=DUE - 1, clock=DUE + 2.0, status="0x1", opens_at=DUE, unit=AAVE4):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {ethereum: 2}\n")
    ctr, sel = "0x" + "22" * 20, m.selector_of(GOOD, "liquidate")
    m.REG.write_text(json.dumps({unit: {"ethereum": ctr}}))
    data = sel + "0" * 192 + user.rjust(64, "0") + "00" * 96
    it = [{"chain": "ethereum", "data": data, "opens_at": opens_at}]
    monkeypatch.setattr(m, "board", lambda: {unit: {"last_ok": clock - 40, "latest": {"intents": it}}})
    monkeypatch.setattr(m, "gate", lambda u, b=None: (True, [], {"src": GOOD, "entry": "liquidate"}))
    monkeypatch.setattr(m, "native_usd", lambda c: 1528.0)
    monkeypatch.setattr(m, "_token_usd", lambda c, t, k: 1528.0)
    monkeypatch.setattr(m.time, "time", lambda: clock)
    monkeypatch.setattr(m, "wait_receipt", lambda *a: None)
    private, sent = [], []
    monkeypatch.setattr(m, "private_unit", lambda u, c, s, v, *a: private.append(v["latest"]["intents"]))

    def rpc(chain, method, params, timeout=15):
        if method == "eth_simulateV1":
            assert params[0]["blockStateCalls"][0]["blockOverrides"] == {"time": hex(head_ts + 12)}
            return [{"calls": [{"status": status, "gasUsed": hex(520_000), "logs": [{"address": WETH, "data": hex(8 * 10 ** 17),
                    "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + m.OWNER[2:].lower()]}]}]}]
        return {"eth_getBlockByNumber": {"timestamp": hex(head_ts), "baseFeePerGas": hex(10 ** 8)}, "eth_getBalance": hex(3 * 10 ** 15), "eth_call": hex(18)}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "send_tx", lambda chain, s, to, data, gas, mf, tip: sent.append((to, gas, mf, tip)) or "0xh")
    return m, m.execute(signer_cls=lambda k: object(), now=clock), sent, private, ctr


def test_one_allowed_borrower_is_sent_before_the_opening_block(tmp_path, monkeypatch):
    """12-24 オーナー許可「はい」：Aave V4 の 1 人だけ。時刻は見込みなので、次のブロックの時刻に進めた試算が通ったときだけ送る。"""
    m, r, sent, private, ctr = _once(tmp_path, monkeypatch)
    assert len(sent) == 1 and private == [[]], r
    to, gas, mf, tip = sent[0]
    assert to == ctr and gas == 676_000 and gas * mf / 1e18 * 1528 <= 1.0 and tip > 0 and r["sent"][0]["pre_open"] is True
    for i, kw in enumerate(({"head_ts": DUE - 25, "clock": DUE - 23.0}, {"head_ts": DUE + 300, "clock": DUE + 302.0})):      # 見込みより早くても遅くても、試算が通れば送る
        d = tmp_path / str(i)
        d.mkdir()
        assert len(_once(d, monkeypatch, **kw)[2]) == 1, kw


def test_the_permission_covers_only_that_case(tmp_path, monkeypatch):
    skip = lambda r, u=AAVE4: r["skipped"].get(u + "@ethereum", "")  # noqa: E731
    for i, (kw, why) in enumerate((({"status": "0x0"}, "取り消し"), ({"clock": DUE - 60.0, "head_ts": DUE - 61}, "まだ開かない"),
                                   ({"head_ts": DUE + 901, "clock": DUE + 903.0}, "過ぎた"),
                                   ({"user": "ab" * 20}, ""), ({"opens_at": 1798729200 + 5}, ""), ({"opens_at": str(DUE)}, ""),
                                   ({"clock": 1798729200 + 2.0, "head_ts": 1798729200}, ""), ({"unit": "cx_other"}, "許していない"))):
        d = tmp_path / str(i)
        d.mkdir()
        m, r, sent, private, _ = _once(d, monkeypatch, **kw)
        assert sent == [] and why in skip(r, kw.get("unit", AAVE4)), (kw, r)
        assert all(not x.get("opens_at") for p in private for x in p)              # 時刻つきの依頼は、いつもの道にも渡さない
    assert list(m.PRE_OPEN_ONCE) == [AAVE4] and m.PRE_OPEN_ONCE[AAVE4]["until"] == 1798729200      # 2027-01-01 00:00 JST
    monkeypatch.setattr(m.time, "time", lambda: 1798100000.0)
    assert m.plus_seen(AAVE4, "ethereum", {}) and not m.plus_seen("cx_other", "ethereum", {})
    monkeypatch.setattr(m.time, "time", lambda: 1798729201.0)
    assert not m.plus_seen(AAVE4, "ethereum", {})                                   # 期限の後は、いつもの決まり（試算のプラスが先）に戻る


RAIN, DAY = "fb_keeper_rain_poly", 1797984000          # 2026-12-23 00:00 UTC
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"


def test_opening_block_matches_past_days(tmp_path, monkeypatch):
    """12-09〜12-22 の実際の並び（開く時刻から見たブロックの時刻）と同じ答えになる。"""
    m = _load(tmp_path, monkeypatch)
    for before, want in (([-7, -6, -4, -3, -1], (0.5, 0)), ([-6, -5, -3, -2], (0.0, 0)), ([-7, -5, -4, -2, -1], (1.0, 1))):
        t, at = m.opening_block([DAY + x for x in before], DAY)
        assert (t - DAY, at - DAY) == want
    for bad in ([-8, -6, -4, -2], [-3, -2], [-9, -8, -4, -3]):
        try:
            m.opening_block([DAY + x for x in bad], DAY)
            raise AssertionError(bad)
        except RuntimeError:
            pass


def _burst(tmp_path, monkeypatch, flaky=0, bal=16 * 10 ** 18, status="0x1", token=WPOL, amount=180 * 10 ** 18, kill_at=None, loss=0.0, held=1, dust=0, sign_fail=0, slow_px=0.0, hang_after=None):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    clock, sent = [DAY - 60.0], []
    monkeypatch.setattr(m.time, "time", lambda: clock[0])

    def sleep(s):
        clock[0] += s
        if kill_at is not None and clock[0] >= DAY + kill_at:
            m.KILL.write_text("")
    monkeypatch.setattr(m.time, "sleep", sleep)
    monkeypatch.setattr(m, "_token_usd", lambda c, t, k: 0.0538)
    sf, px = [sign_fail], [slow_px]

    def raw(cid, nonce, s, to, data, gas, mf, tip):
        if sf[0]:
            sf[0] -= 1
            raise RuntimeError("KMS throttled")
        return nonce, gas, mf, tip
    monkeypatch.setattr(m, "raw_tx", raw)

    def native(c):
        clock[0] += px.pop() if px else 0.0      # 値段のサイトが遅いのは最初の 1 回（後は覚えている）
        return 0.0538
    monkeypatch.setattr(m, "native_usd", native)
    if loss:
        monkeypatch.setattr(m, "ledger", lambda: ({}, {"loss_usd": loss, "sent": 0}))
    logs = [{"address": token, "data": hex(amount), "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + m.OWNER[2:].lower()]}]
    last = lambda: int((clock[0] - 0.3 - DAY) // 1.5)  # noqa: E731

    left = [flaky]

    def rpc(chain, method, params, timeout=15):
        if hang_after is not None and method == "eth_blockNumber" and clock[0] >= DAY + hang_after:
            clock[0] += timeout                 # 読み取りが固まる：待ち時間いっぱい待って失敗
            raise RuntimeError("timeout")
        if method == "qd_warm":
            return 4
        if left[0] and method in ("eth_blockNumber", "eth_getBalance", "eth_getTransactionCount"):
            left[0] -= 1
            raise RuntimeError("busy")
        if method == "eth_blockNumber":
            return hex(10_000 + last())
        if method == "eth_getBlockByNumber":
            i = last() if params[0] == "latest" else int(params[0], 16) - 10_000
            return {"timestamp": hex(int(DAY + i * 1.5)), "baseFeePerGas": hex(250 * 10 ** 9)}
        if method == "eth_simulateV1":
            assert params[0]["blockStateCalls"][0]["blockOverrides"] == {"time": hex(DAY)}
            tx = {"status": status, "gasUsed": hex(870_000), "logs": logs}
            bal_ = lambda v: {"status": "0x1", "returnData": hex(v)}  # noqa: E731
            if len(params[0]["blockStateCalls"][0]["calls"]) == 1:
                return [{"calls": [tx]}]
            return [{"calls": [bal_(dust), bal_(0), tx, bal_(dust + held), bal_(0)]}]      # 前の残高 2 つ・取引・後の残高 2 つ
        if method == "eth_sendRawTransaction":
            sent.append((round(clock[0] - DAY, 2), *params[0]))
            return hex(params[0][0])
        if method == "eth_getTransactionReceipt":
            won = params[0] == hex(9)
            return {"status": "0x1" if won else "0x0", "gasUsed": hex(870_000 if won else 30_000), "effectiveGasPrice": hex(2000 * 10 ** 9),
                    "blockNumber": "0x1", "transactionIndex": "0x2", "logs": logs if won else []}
        return {"eth_getBalance": hex(bal), "eth_getTransactionCount": "0x7", "eth_chainId": "0x89", "eth_call": hex(18)}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    lim = {"x_per_tx_usd": 1, "n_daily_loss_usd": 2, "max_gas_gwei": {"polygon": 500}, "burst_max_gwei": {RAIN: 2700}}
    return m, m.burst(RAIN, "0x" + "22" * 20, "0x11", DAY, None, lim), sent


def test_burst_sends_around_the_start_of_the_opening_block(tmp_path, monkeypatch):
    m, row, sent = _burst(tmp_path, monkeypatch)
    assert [t["sent"] for t in row["txs"]] == list(m.BURST[RAIN]["offsets"]) and sorted(s[1] for s in sent) == list(range(7, 15)), row
    assert -1.86 <= sent[0][0] <= -1.2                       # 開くブロック（00:00:00.0）を作り始める 1.5 秒前の前後
    _, _, gas, top, tip = sent[0]
    assert 8 * gas * top <= 14 * 10 ** 18 and top > 1361 * 10 ** 9 and 8 * gas * top / 1e18 * 0.0538 <= 1.0 and top <= 2700 * 10 ** 9 and top - tip >= 250 * 10 ** 9
    t = m.ledger()[1]
    assert t["sent"] == 8 and t["landed"] == 1 and t["reverted"] == 7 and 9 < t["profit_usd"] < 10 and 0.1 < t["loss_usd"] < 0.13


def test_burst_refuses(tmp_path, monkeypatch):
    for i, (kw, why) in enumerate([({"status": "0x0"}, "取り消し"), ({"token": "0x" + "77" * 20}, "閉じ込め"), ({"amount": 10 ** 18}, "純益がガス代以下"),
                                   ({"bal": 2 * 10 ** 18}, "入れない"), ({"loss": 1.9}, "1 日の損失")]):
        d = tmp_path / str(i)
        d.mkdir()
        _, row, sent = _burst(d, monkeypatch, **kw)
        assert sent == [] and why in row["skipped"], (kw, row)
    d = tmp_path / "gone"
    d.mkdir()
    _, row, sent = _burst(d, monkeypatch, token="0x" + "77" * 20, held=0)        # 残高が 0 なら「残る」とは見ない。受け取りにも数えない
    assert sent == [] and "純益がガス代以下" in row["skipped"], row


def test_burst_is_not_blocked_by_dust_sent_to_us(tmp_path, monkeypatch):
    """だれかが OWNER に換金できないトークンを送りつけても、取引で増えていなければ止まらない。増えれば止まる。"""
    other = "0x" + "77" * 20
    for i, (held, why) in enumerate(((0, "純益がガス代以下"), (1, "閉じ込め"))):
        d = tmp_path / str(i)
        d.mkdir()
        assert why in _burst(d, monkeypatch, token=other, held=held, dust=5)[1]["skipped"]


def test_burst_survives_slow_price_and_signing_errors(tmp_path, monkeypatch):
    _, row, sent = _burst(tmp_path, monkeypatch, sign_fail=3, slow_px=20.0)
    assert len(sent) == 8 and "skipped" not in row and row["ready_before_sec"] > 5


def test_burst_uses_the_early_time_when_the_last_read_hangs(tmp_path, monkeypatch):
    m, row, sent = _burst(tmp_path, monkeypatch, hang_after=-4.2)
    assert len(sent) == 8 and "timeout" in row["start_from_early_read"] and [t["sent"] for t in row["txs"]] == list(m.BURST[RAIN]["offsets"])


def test_burst_check_only_simulates_and_reports(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "BURST_OFF", set())
    m.jsave(m.REG, {RAIN: {"polygon": "0x" + "22" * 20}})
    monkeypatch.setattr(m, "load_limits", lambda: {})
    asked = []
    monkeypatch.setattr(m, "burst_plan", lambda u, to, d, at, lim: asked.append((d, at)) or (1, 1600 * 10 ** 9, 1, 8, 9.8, 0.05))
    monkeypatch.setattr(m, "send_tx", lambda *a: (_ for _ in ()).throw(AssertionError("送らない")))
    m.burst_check(DAY - 5000.0)
    monkeypatch.setattr(m, "burst_plan", lambda *a: (_ for _ in ()).throw(RuntimeError("Can't route")))
    m.burst_check(DAY - 3000.0)
    m.burst_check(DAY - 300.0)                  # 本番の直前はじゃまをしない
    d = json.loads(m.OUT.with_name("ai_live_burst_check.json").read_text(encoding="utf-8"))
    assert asked == [(m.BURST[RAIN]["check_data"], DAY)] and (d["ok"], d["of"]) == (1, 2) and "route" in d["rows"][1]["error"]


def test_burst_timing_counts_arrivals_against_the_build_start(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "BURST_OFF", set())
    stamps = {i: 1000 + i // 2 * 3 + i % 2 for i in range(0, 200)}      # 0・1・3・4・6 …（1.5 秒ごと）
    true = lambda i: 1000 + 1.5 * i  # noqa: E731
    seen = {f"{i}-{k}": true(i) - 1.5 + (-0.12 if k == 0 else 0.5) for i in range(200) for k in range(7)}
    head = [100]

    def rpc(chain, method, params, timeout=15):
        if method == "eth_blockNumber":
            return hex(head[0])
        if method == "qd_seenAt":
            return {h: seen[h] for h in params[0] if h in seen}
        i = int(params[0], 16)
        return {"timestamp": hex(stamps[i]), "transactions": [f"{i}-{k}" for k in range(7)]}
    monkeypatch.setattr(m, "rpc", rpc)
    m.burst_timing(20)
    head[0] = 110
    m.burst_timing(20)
    d = json.loads(m.OUT.with_name("ai_live_burst_timing.json").read_text(encoding="utf-8"))["polygon"]
    assert d["blocks"] == 30 and d["bins"] == {"-0.15": [30, 30, 30], "+0.50": [180, 120, 180]}      # 続きから数え、二重に数えない


def test_nobody_else_uses_the_nonce_during_the_burst(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "BURST_OFF", set())
    assert [m.burst_quiet("polygon", DAY + x) for x in (-21, -20, 0, 11, 12)] == [False, True, True, True, False] and not m.burst_quiet("base", DAY)
    monkeypatch.setattr(m, "burst_quiet", lambda c: True)
    monkeypatch.setattr(m, "rpc", lambda *a, **k: (_ for _ in ()).throw(AssertionError("番号も読まない")))
    try:
        m.send_tx("polygon", None, "0x" + "22" * 20, "0x11", 1, 1, 1)
        raise AssertionError("送った")
    except RuntimeError as e:
        assert "譲る" in str(e)


def test_burst_stops_at_kill_switch(tmp_path, monkeypatch):
    _, row, sent = _burst(tmp_path, monkeypatch, kill_at=-1.27)
    assert len(sent) == 2 and len(row["txs"]) == 2


def test_burst_survives_a_few_failed_reads(tmp_path, monkeypatch):
    _, row, sent = _burst(tmp_path, monkeypatch, flaky=4)
    assert len(sent) == 8 and "skipped" not in row


def test_burst_is_armed_once_and_only_for_rain(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "BURST_OFF", set())
    ran = []
    monkeypatch.setattr(m, "burst", lambda *a: ran.append(a[0]))
    assert list(m.BURST) == [RAIN] and RAIN not in m.PRE_OPEN
    it = {"chain": "polygon", "data": "0x11", "opens_at": DAY}
    arm = lambda x, now: m.arm_burst(RAIN, "0x" + "22" * 20, x, lambda k: object(), "k", {}, now)  # noqa: E731
    assert "許していない" in arm({**it, "opens_at": DAY + 60}, DAY - 50) and "許していない" in arm({**it, "chain": "base"}, DAY - 50)
    assert "前でない" in arm(it, DAY - 400) and "前でない" in arm(it, DAY + 1) and ran == []
    arm(it, DAY - 60), arm(it, DAY - 50)
    m._BURSTS[(RAIN, DAY)].join(5)
    assert ran == [RAIN]


def test_rain_is_stopped_by_the_owner(tmp_path, monkeypatch):
    """12-24 オーナー指示「rainやめる」：依頼が来ても送らない・予行もしない・ほかの送信を待たせない・いつもの道にも入らない。"""
    m = _load(tmp_path, monkeypatch)
    m.jsave(m.REG, {RAIN: {"polygon": "0x" + "22" * 20}})
    no = lambda *a, **k: (_ for _ in ()).throw(AssertionError("呼ばない"))  # noqa: E731
    for f in ("burst", "burst_plan", "rpc", "load_limits"):
        monkeypatch.setattr(m, f, no)
    it = {"chain": "polygon", "data": "0x11", "opens_at": DAY}
    assert "止めている" in m.arm_burst(RAIN, "0x" + "22" * 20, it, lambda k: object(), "k", {}, DAY - 60) and not m._BURSTS
    m.burst_check(DAY - 5000.0)
    m.burst_timing()
    assert not m.burst_quiet("polygon", DAY)
    assert RAIN in m.BURST                                              # 消すと、いつもの道で送ってしまう
    assert (m.ROOT / "bots" / RAIN / "DISABLED").exists() or (Path(__file__).resolve().parents[1] / "bots" / RAIN / "DISABLED").exists()


def test_wrap_and_unwrap_are_counted_once(tmp_path, monkeypatch):
    """12-23 オーナー許可：WETH をほどいて払った分を引く（前は Transfer だけを数え、利益が大きく出すぎた）。"""
    m = _load(tmp_path, monkeypatch)
    weth, ctr, pad = "0x4200000000000000000000000000000000000006", "0x" + "22" * 20, lambda a: "0x" + "0" * 24 + a[2:]
    zero, other, E = "0x" + "0" * 64, pad("0x" + "99" * 20), 10 ** 18
    monkeypatch.setattr(m, "rpc", lambda *a, **k: hex(18))
    monkeypatch.setattr(m, "_token_usd", lambda c, t, k: 100.0)
    lg = lambda tok, tp, n: {"address": tok, "topics": tp, "data": hex(n)}  # noqa: E731
    got = lambda logs: round(m.cash_delta("base", ctr, logs, m.CASH["base"])[2], 6)  # noqa: E731
    came, out = lg(weth, [m.T_TRANSFER, other, pad(ctr)], 3 * E), lg(weth, [m.T_WITHDRAWAL, pad(ctr)], 2 * E)
    assert got([came, out]) == 100.0                                               # 受領書：3 受け取り、2 はほどいて払った（前は 300）
    n = m.NATIVE_PSEUDO
    moved = [lg(n, [m.T_TRANSFER, pad(weth), pad(ctr)], 2 * E), lg(n, [m.T_TRANSFER, pad(ctr), other], 2 * E)]
    assert got([came, out] + moved) == 100.0                                       # 試しの実行：native の出入りも見える
    assert got([lg(weth, [m.T_DEPOSIT, pad(ctr)], E)]) == 100.0
    assert got([lg(weth, [m.T_DEPOSIT, pad(ctr)], E), lg(weth, [m.T_TRANSFER, zero, pad(ctr)], E)]) == 100.0      # 両方出すトークンは 1 回
    assert got([lg(weth, [m.T_WITHDRAWAL, other], E), lg("0x" + "77" * 20, [m.T_DEPOSIT, pad(ctr)], E)]) == 0.0   # 他人の分・知らないトークンは数えない


def test_trace_counts_native_out_and_ignores_reverted_and_delegate(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    ctr, x = "0x" + "22" * 20, "0x" + "99" * 20
    call = lambda f, t, v, **k: {"type": "CALL", "from": f, "to": t, "value": hex(v), **k}  # noqa: E731
    tree = call(m.OWNER, ctr, 0, calls=[call(x, ctr, 5), call(ctr, x, 2), call(ctr, x, 9, type="DELEGATECALL"),
                                        call(ctr, x, 7, error="execution reverted", calls=[call(x, ctr, 8)])])

    def rpc(chain, method, params, timeout=15):
        if method == "eth_simulateV1":
            raise RuntimeError("method not found")
        return tree
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "native_usd", lambda c: 1e18)
    assert m.cash_delta("base", ctr, m._sim_logs("base", ctr, "0x"), m.CASH["base"])[2] == 3.0


def test_fee_ceiling_is_lowered_to_fit_the_profit(tmp_path, monkeypatch):
    """12-23：基本料金の 2 倍で数えると赤字でも、払う上限を受け取る額に収めれば黒字なら送る。収まらなければ送らない。"""
    gwei = 10 ** 9
    for i, (base, n) in enumerate(((0.3, 1), (0.5, 0))):      # ガス 120 万・受け取り 1 ドル・ETH 1500 ドル：2 倍だと 1.08・1.8 ドル、1.125 倍だと 0.61・1.01 ドル
        d = tmp_path / str(i)
        d.mkdir()
        m = _load(d, monkeypatch)
        ctr, now = _one_intent(m, monkeypatch, d)
        monkeypatch.setattr(m.time, "sleep", lambda s: None)
        _exec_env(m, monkeypatch, ctr, {"eth_estimateGas": hex(1_000_000), "eth_getBlockByNumber": {"baseFeePerGas": hex(int(base * gwei))}, "eth_getBalance": hex(10 ** 18)})
        monkeypatch.setattr(m, "native_usd", lambda c: 1500.0)
        monkeypatch.setattr(m, "load_limits", lambda: {"x_per_tx_usd": 2, "n_daily_loss_usd": 20, "max_gas_gwei": {"base": 5}})
        sent = []
        monkeypatch.setattr(m, "send_tx", lambda chain, s, to, data, gas, mf, tip: sent.append((gas, mf)) or "0xh")
        r = m.execute(signer_cls=lambda k: object(), now=now)
        assert len(sent) == n, r
        assert all(g * f / 1e18 * 1500 <= 0.95 and f >= base * 1.125 * gwei for g, f in sent)


def test_reason_for_not_sending_is_kept(tmp_path, monkeypatch):
    """12-23 07:00（P156）：送らなかった理由が次の秒の書き換えで消えない。再起動の後も続き、1 単位 SKIPS_PER_UNIT 件を超えない（12-23 17:50 に全体 40 件から変更）。"""
    m = _load(tmp_path, monkeypatch)
    out = tmp_path / "ai_live_exec.json"
    it = {"chain": "base", "why": "償還 純益 0.0827 ドル", "data": "0x"}
    b = {"u": {"last_ok": 100.0, "intent_heads": {"base": 7}, "latest": {"intents": [it]}}, "idle": {"last_ok": 100.0, "latest": {}}}

    def note(why, key="u@base"):
        r = {"updated": "t", "sent": [], "skipped": {key: why}}
        m.note_skips(r, b, out)
        return r["last_skips"]
    assert note("1 つ目")[-1]["why"] == "1 つ目"
    rows = note("2 つ目")                                   # 同じ回は 1 行：最初と最後の理由
    assert len(rows) == 1 and (rows[0]["first"], rows[0]["why"], rows[0]["head"]) == ("1 つ目", "2 つ目", 7)
    assert len(note("送り済みの依頼")) == 1 and rows[0]["why"] == "2 つ目"
    assert len(note("gate: x", "idle")) == 1 and len(note("x", "idle@base")) == 1      # 依頼が無い単位は残さない
    out.write_text(json.dumps({"last_skips": rows}))
    m._SKIP_LOG["rows"] = None                             # 再起動
    b["u"]["last_ok"] = 101.0
    assert len(note("3 つ目")) == 2
    for i in range(60):
        b["u"]["last_ok"] = 200.0 + i
        rows = note("x")
    assert len(rows) == m.SKIPS_PER_UNIT and rows[-1]["run"] == 259.0


def _gap_run(tmp_path, monkeypatch, unit, status):
    tmp_path.mkdir()
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    ctr = "0x" + "22" * 20
    m.REG.write_text(json.dumps({unit: {"base": ctr}}))
    sel = m.selector_of(GOOD, "liquidate")
    clock, sent = [1_000_000.0], []
    monkeypatch.setattr(m, "board", lambda: {unit: {"last_ok": clock[0] - 1, "latest": {"intents": [{"chain": "base", "data": sel + f"{int(clock[0]):064x}"}]}}})
    monkeypatch.setattr(m, "gate", lambda u, b=None: (True, [], {"src": GOOD, "entry": "liquidate"}))

    def rpc(chain, method, params, timeout=15):
        if method == "eth_call":
            return hex(6)
        if method == "eth_simulateV1":
            return [{"calls": [{"status": "0x1", "logs": [{"address": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "data": hex(10 ** 6),
                    "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + ctr[2:]]}]}]}]
        return {"eth_estimateGas": "0x5208", "eth_getBlockByNumber": {"baseFeePerGas": "0x1"}, "eth_maxPriorityFeePerGas": "0x0", "eth_getBalance": hex(10 ** 18),
                "eth_getTransactionReceipt": {"status": status, "gasUsed": "0x5208", "effectiveGasPrice": "0x1", "logs": []}}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "native_usd", lambda c: 3000.0)
    monkeypatch.setattr(m, "send_tx", lambda *a: sent.append(clock[0] - 1_000_000.0) or "0xh")
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    for t in range(0, 126, 1):                       # 1 秒ごとに、中身の違う依頼が来る
        clock[0] = 1_000_000.0 + t
        m.execute(signer_cls=lambda k: object(), now=clock[0])
    return sent


def test_short_gap_only_after_success_and_only_for_the_listed_unit(tmp_path, monkeypatch):
    assert _gap_run(tmp_path / "a", monkeypatch, "fb_liq_midnight_base", "0x1")[:4] == [0, 3, 6, 9]
    assert _gap_run(tmp_path / "b", monkeypatch, "fb_liq_midnight_base", "0x0") == [0, 60, 120]      # 取り消しの後は前と同じ 60 秒
    assert _gap_run(tmp_path / "c", monkeypatch, "cx_a", "0x1") == [0, 60, 120]


def test_wrapped_native_is_priced_as_native(monkeypatch):
    """12-23 22:00 paper-judge：Plume・X Layer のラップした native は native の値段で数える。値段が無ければ None（送らない）。"""
    from live import ai_live as al
    asked = []
    monkeypatch.setattr(al, "_llama_usd", lambda k: asked.append(k) or {"coingecko:plume": 0.008, "coingecko:okb": 50.0}.get(k))
    for ch, px in (("plume-mainnet", 0.008), ("okb", 50.0)):
        w = al.WRAPPED_NATIVE[ch]
        assert al.CASH[ch][w] == "price" and al._token_usd(ch, w, "price") == px
    assert asked == ["coingecko:plume", "coingecko:okb"]
    monkeypatch.setattr(al, "_llama_usd", lambda k: None)
    assert al._token_usd("okb", al.WRAPPED_NATIVE["okb"], "price") is None


def test_expected_value_gate_counts_the_chance_of_a_revert(tmp_path, monkeypatch):
    """12-26 オーナー指示「期待純利益がマイナスの場合は送信しない」。成功の見込み × 受け取り が ガス代 以下なら送らない。"""
    m = _load(tmp_path, monkeypatch)
    u = "fb_liq_moonwell_base"
    assert m.win_rate(u, {}) == 0.9
    led = {}
    job = {"unit": u, "h": "0x1", "now": 1, "gap": 3, "why": "", "hold": None}
    for ok in (True, False, False):
        m.apply_result({"job": job, "used": 0.0, "ok": ok, "got": None, "row": {"status": "0x1" if ok else "0x0"}}, {"loss_usd": 0.0, "sent": 0}, {}, led)
    day = {"loss_usd": 0.0, "sent": 0}
    m.apply_result({"job": job, "used": 0.5, "ok": False, "got": None, "row": {"status": None}}, day, {}, led)
    assert day["loss_usd"] == 0.5                     # 受領書が無い（結果不明）：損には数え、成功の割合には入れない
    assert led["_rate"] == {u + "|ok": 1, u + "|bad": 2} and abs(m.win_rate(u, led) - 10 / 13) < 1e-9
    assert m.ev_ok(1.0, 0.5, 0.9) and not m.ev_ok(1.0, 0.95, 0.9) and not m.ev_ok(1.0, 0.8, 10 / 13)


def test_expected_loss_is_not_sent_and_the_rate_is_saved(tmp_path, monkeypatch):
    """受け取り 1 ドル。基本料金が 0.93 ドル分かかるとき：成功すれば黒字でも、見込み 0.9 では期待値がマイナスなので送らない。安ければ送り、成功を帳簿に残す。"""
    m = _load(tmp_path, monkeypatch)
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {base: 100000}\n")
    ctr, now = _one_intent(m, monkeypatch, tmp_path)
    monkeypatch.setattr(m, "EV_UNITS", frozenset({"cx_a"}))
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    sent = []
    monkeypatch.setattr(m, "send_tx", lambda *a: sent.append(a) or "0xh")
    gas = int(21000 * 1.2)
    base = int(0.93 / 3000 * 1e18 / gas / 9 * 8)              # 下限（基本料金 × 1.125）で 0.93 ドル
    _exec_env(m, monkeypatch, ctr, {"eth_getBlockByNumber": {"baseFeePerGas": hex(base)}})
    r = m.execute(signer_cls=lambda k: object(), now=now)
    assert not sent and "期待純利益がマイナス" in str(r["skipped"])
    _exec_env(m, monkeypatch, ctr, {"eth_getBlockByNumber": {"baseFeePerGas": hex(base // 2)}})
    m.execute(signer_cls=lambda k: object(), now=now)
    assert len(sent) == 1 and gas * sent[0][5] / 1e18 * 3000 < 0.9
    assert json.loads(m.LEDGER.read_text())["_rate"] == {"cx_a|ok": 1}
