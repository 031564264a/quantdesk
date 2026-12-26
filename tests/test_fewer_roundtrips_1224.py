"""12-24：送る前の確認の往復を減らす（chainId を覚える・手数料の 2 つを同時に・番号と試しの実行を先に出す）。
守りは同じ：判断は全部の答えがそろってから。試しの実行が取り消し・CASH 以外が残る・ガス代以下なら送らない。"""
from concurrent.futures import Future

import pytest

import test_ai_live as T


class Sig:
    def sign_digest(self, d):
        return 0, 1, 1


def _fut(v=None, err=None):
    f = Future()
    f.set_exception(err) if err else f.set_result(v)
    return f


def _m(tmp_path, monkeypatch, ans):
    m = T._load(tmp_path, monkeypatch)
    calls = []

    def rpc(chain, method, params, timeout=15):
        calls.append(method)
        v = ans[method]
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "burst_quiet", lambda chain, now=None: False)
    m._CID.clear()
    return m, calls


def test_chain_id_is_asked_once_and_again_after_a_failed_send(tmp_path, monkeypatch):
    ans = {"eth_chainId": "0x2105", "eth_getTransactionCount": "0x7", "eth_sendRawTransaction": "0xabc"}
    m, calls = _m(tmp_path, monkeypatch, ans)
    to = "0x" + "11" * 20
    assert m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1) == "0xabc"
    assert m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1) == "0xabc"
    assert calls.count("eth_chainId") == 1 and calls.count("eth_getTransactionCount") == 2      # 番号は毎回読む
    ans["eth_sendRawTransaction"] = RuntimeError("invalid chain id")
    with pytest.raises(RuntimeError):
        m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1)
    ans["eth_sendRawTransaction"] = "0xabc"
    m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1)
    assert calls.count("eth_chainId") == 2                                                         # 失敗の後は聞き直す


def test_send_uses_the_early_nonce_and_falls_back_when_it_failed(tmp_path, monkeypatch):
    import rlp
    ans = {"eth_chainId": "0x2105", "eth_getTransactionCount": "0x7", "eth_sendRawTransaction": "0xabc"}
    m, calls = _m(tmp_path, monkeypatch, ans)
    sent = []
    monkeypatch.setattr(m, "rpc", lambda c, method, p, timeout=15: (calls.append(method), sent.append(p) if method == "eth_sendRawTransaction" else None, ans[method])[2])
    to = "0x" + "11" * 20
    m._EARLY_NONCE["base"] = _fut("0x9")
    m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1)
    assert "eth_getTransactionCount" not in calls and m._EARLY_NONCE == {}                                                 # 先に読んだ番号を使う
    assert rlp.decode(bytes.fromhex(sent[-1][0][4:]))[1] == b"\x09"
    m._NONCE.clear()      # 12-24：直前に出した番号の覚え（nonce_pick）を消して、読んだ番号をそのまま使う形で確かめる
    for f in m.nonce_dir().glob("*.json"):      # ファイルで知らせ合う分（案 C）も消す
        f.unlink()
    m._EARLY_NONCE["base"] = _fut(err=RuntimeError("timeout"))
    m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1)
    assert calls.count("eth_getTransactionCount") == 1                                             # 読めていなければ、今までどおりここで読む
    assert rlp.decode(bytes.fromhex(sent[-1][0][4:]))[1] == b"\x07"
    m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1)                                             # 先の番号は 1 回きり。次の送信は自分で読む
    assert calls.count("eth_getTransactionCount") == 2


def test_quiet_window_still_blocks_before_anything_is_read(tmp_path, monkeypatch):
    m, calls = _m(tmp_path, monkeypatch, {})
    monkeypatch.setattr(m, "burst_quiet", lambda chain, now=None: True)
    with pytest.raises(RuntimeError):
        m._EARLY_NONCE["polygon"] = _fut("0x9")
        m.send_tx("polygon", Sig(), "0x" + "11" * 20, "0x12", 21000, 10, 1)
    assert calls == [] and m._EARLY_NONCE == {}                                                    # 断ったときも、古い番号を残さない


def test_fees_reads_both_and_keeps_the_old_answers(tmp_path, monkeypatch):
    ans = {"eth_getBlockByNumber": {"baseFeePerGas": hex(100)}, "eth_maxPriorityFeePerGas": hex(7)}
    m, calls = _m(tmp_path, monkeypatch, ans)
    monkeypatch.setattr(m, "chain_cap", lambda limits, chain: None)
    assert m.fees("base", {}) == (207, 7, 207)
    ans["eth_maxPriorityFeePerGas"] = RuntimeError("method not found")                             # チップが聞けないチェーンは 0（前と同じ）
    assert m.fees("base", {}) == (200, 0, 200)
    monkeypatch.setattr(m, "chain_cap", lambda limits, chain: 1e-7)                                # 上限 100 wei で切る（前と同じ）
    ans["eth_maxPriorityFeePerGas"] = hex(7)
    assert m.fees("base", {}) == (100, 7, 100)
    ans["eth_getBlockByNumber"] = RuntimeError("down")                                             # ブロックが読めなければ今までどおり例外＝送らない
    with pytest.raises(RuntimeError):
        m.fees("base", {})


def test_early_sim_is_only_for_chains_that_judge_by_logs(tmp_path, monkeypatch):
    m, calls = _m(tmp_path, monkeypatch, {"eth_simulateV1": [{"calls": [{"status": "0x1", "logs": []}]}]})
    to = "0x" + "11" * 20
    assert m.sim_early("avalanche", to, "0x12") is None and m.sim_early("no_such_chain", to, "0x12") is None
    assert calls == []
    assert m.sim_early("base", to, "0x12").result(5) == []


def test_trap_check_judges_the_early_answer_exactly_like_its_own(tmp_path, monkeypatch):
    m, calls = _m(tmp_path, monkeypatch, {})
    to, me = "0x" + "11" * 20, "0x" + m.OWNER[2:].lower().rjust(64, "0")
    usdc = next(t for t, k in m.CASH["base"].items() if k == "usd")
    monkeypatch.setattr(m, "_DEC", {("base", usdc): 6, ("base", "0x" + "dd" * 20): 18})
    log = lambda tok, amt: {"address": tok, "topics": [m.T_TRANSFER, "0x" + "22" * 32, me], "data": hex(amt)}  # noqa: E731
    monkeypatch.setattr(m, "_probe_net", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("probe も使えない")))
    ok, why, net = m.no_trap_check("base", to, "0x12", 0.5, (21000, 1), _fut([log(usdc, 2_000_000)]))
    assert ok and abs(net - 1.5) < 1e-9 and calls == []                                            # 先の答えを使い、聞き直さない
    ok, why, net = m.no_trap_check("base", to, "0x12", 2.5, (21000, 1), _fut([log(usdc, 2_000_000)]))
    assert not ok and "ガス代以下" in why                                                          # ガス代を引いてプラスでなければ送らない
    ok, why, net = m.no_trap_check("base", to, "0x12", 0.1, (21000, 1), _fut([log(usdc, 2_000_000), log("0x" + "dd" * 20, 5)]))
    assert not ok and "閉じ込め" in why                                                            # CASH 以外が残るなら送らない
    ok, why, net = m.no_trap_check("base", to, "0x12", 0.1, (21000, 1), _fut(err=RuntimeError("試しに動かすと取り消し：x")))
    assert not ok and "取り消し" in why                                                            # 試しの実行が取り消しなら送らない
    ok, why, net = m.no_trap_check("base", to, "0x12", 0.1, (21000, 1), _fut(err=RuntimeError("rate limited")))
    assert not ok and "試しに動かせない" in why                                                    # 確かめられないときも送らない


def test_send_without_an_answer_is_not_treated_as_unsent(tmp_path, monkeypatch):
    """12-26：返事が無いだけの送信は、届いているかもしれない。自分で計算したハッシュを返し（受領書を待つ）、番号は覚えない。"""
    import requests
    ans = {"eth_chainId": "0x2105", "eth_getTransactionCount": "0x7", "eth_sendRawTransaction": requests.exceptions.ReadTimeout("timed out")}
    m, calls = _m(tmp_path, monkeypatch, ans)
    noted, raws, fake = [], [], m.rpc
    monkeypatch.setattr(m, "nonce_note", lambda *a: noted.append(a))
    monkeypatch.setattr(m, "rpc", lambda c, method, params, *a, **k: (raws.append(params[0]) if method == "eth_sendRawTransaction" else None, fake(c, method, params, *a, **k))[1])
    to = "0x" + "11" * 20
    for e in (ans["eth_sendRawTransaction"], RuntimeError('{"code": -32000, "message": "ReadTimeout", "data": "no_answer"}'), ValueError("bad json")):
        ans["eth_sendRawTransaction"] = e
        assert m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1) == "0x" + m.kec(bytes.fromhex(raws[-1][2:])).hex()
    assert not noted and m._SEND_MS["send_unsure"]
    for e in (RuntimeError("nonce too low"), requests.exceptions.ConnectionError("NewConnectionError: refused")):      # はっきり送れていない：今までどおり例外
        ans["eth_sendRawTransaction"] = e
        with pytest.raises(type(e)):
            m.send_tx("base", Sig(), to, "0x12", 21000, 10, 1)
    ans["eth_sendRawTransaction"] = requests.exceptions.ReadTimeout("timed out")
    with pytest.raises(requests.exceptions.ReadTimeout):                                                               # デプロイの道は変えない
        m.send_tx("base", Sig(), None, "0x12", 21000, 10, 1)
