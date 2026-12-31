"""12-31：署名の係（KMS）の口は、使わない接続を 約 6 秒で切る。15 秒ごとに温めていたので、署名の時の 6 割ほどはつなぎ直していた見込み。
切れる前に温める・署名の v を公開鍵の表から決める・練習の数字を入れ直しても残す、を確かめる。ネットワークなし・本物の鍵なし（誰でも作れる試験用の値だけ）。"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import test_ai_live as T

ROOT = Path(__file__).resolve().parents[1]
keys = pytest.importorskip("eth_keys").keys
KEY, OTHER = keys.PrivateKey(b"\x11" * 32), keys.PrivateKey(b"\x22" * 32)
PING = ("GET", "https://kms.us-east-1.amazonaws.com/ping")


def soon(f, sec=5.0):
    end = time.time() + sec
    while time.time() < end:
        if f():
            return True
        time.sleep(0.01)
    return False


def der(r, s):
    def n(x):
        b = x.to_bytes((x.bit_length() + 8) // 8, "big")
        return b"\x02" + bytes([len(b)]) + b
    body = n(r) + n(s)
    return b"\x30" + bytes([len(body)]) + body


class Kms:
    """署名の係のまね。署名は試験用の値で、s は大きい方（KMS はどちらも返す）も混ぜる。"""
    meta = type("M", (), {"endpoint_url": "https://kms.us-east-1.amazonaws.com"})

    def __init__(self, key=KEY, pub=KEY, n=None):
        self.key, self.pub, self.n, self.log = key, pub, n, []
        kms = self

        class Http:
            def send(self, r):
                assert r.stream_output                       # 読み終えるまで接続を返さない形（続けて出すと、別々の接続になる）
                kms.log.append((r.method, r.url))
                return type("R", (), {"content": property(lambda _: kms.log.append("read"))})()
        self._endpoint = type("E", (), {"http_session": Http()})()

    def get_public_key(self, KeyId):
        self.log.append("pub")
        if self.pub is None:
            raise PermissionError("AccessDenied")
        return {"PublicKey": b"\x30" * 23 + b"\x04" + self.pub.public_key.to_bytes()}

    def sign(self, KeyId, Message, MessageType, SigningAlgorithm):
        self.log.append("sign")
        g = self.key.sign_msg_hash(Message)
        return {"Signature": der(g.r, self.n - g.s if Message[0] & 1 else g.s)}


@pytest.fixture
def m(tmp_path, monkeypatch):
    m = T._load(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "OWNER", KEY.public_key.to_checksum_address())
    monkeypatch.setattr(m, "LEARN_WAIT_SEC", 0.01)
    return m


def signer(m, **k):
    sg = m.KmsSigner.__new__(m.KmsSigner)
    sg.kms, sg.key_id = Kms(n=m.SECP_N, **k), "k"
    return sg


def clock(m, monkeypatch, nap):
    """この部品の中の sleep だけを替える（時計ごと替えると、ほかの糸の sleep も数えてしまう）。"""
    monkeypatch.setattr(m, "time", type("Clock", (), {"time": staticmethod(time.time), "sleep": staticmethod(nap)}))


def right(m, d, got):
    v, r, s = got
    g = KEY.sign_msg_hash(d)
    return (v, r, s) == (g.v, g.r, g.s) and s <= m.SECP_N // 2


def test_the_table_gives_the_same_answer_as_before(m, monkeypatch):
    slow, sg = signer(m), signer(m)
    sg.learn()
    assert sg.fast and slow.fast is None and not isinstance(sg.fast, type(None))
    monkeypatch.setattr(slow, "learn", lambda *a: None)      # 比べる相手は、ずっと今までの方法
    n = 0
    for i in range(80):
        d = m.kec(b"%d" % i)
        a = sg.sign_digest(d)
        assert right(m, d, a)
        if i < 12:
            assert a == slow.sign_digest(d)
        n += a[0]
    assert 20 < n < 60                                       # v は 0 と 1 の両方が出ている


def test_the_table_is_quick(m):
    sg = signer(m)
    sg.learn()
    ds = [m.kec(b"q%d" % i) for i in range(40)]
    gs = [KEY.sign_msg_hash(d) for d in ds]
    best = 1e9
    for _ in range(3):
        t = time.perf_counter()
        assert [sg.parity(d, g.r, g.s) for d, g in zip(ds, gs)] == [g.v for g in gs]
        best = min(best, (time.perf_counter() - t) / 40)
    assert best < 0.005                                      # PC では 0.7 ms。サーバーの今までの方法は 1 回 12.9 ms で、最大 2 回


def test_without_the_right_to_read_the_public_key_it_learns_from_the_first_signature(m):
    sg, d = signer(m, pub=None), m.kec(b"a")
    sg.learn()
    assert sg.fast is None and sg.asked
    assert right(m, d, sg.sign_digest(d)) and soon(lambda: sg.fast is not None)
    d = m.kec(b"b")
    assert right(m, d, sg.sign_digest(d)) and sg.kms.log.count("pub") == 1


def test_a_key_that_is_not_ours_is_never_used(m):
    sg = signer(m, pub=OTHER)
    sg.learn()
    assert sg.fast is None                                   # 番地が合わない公開鍵からは作らない
    bad = signer(m, key=OTHER)
    for learned in (False, True):
        if learned:
            bad.learn()
            assert bad.fast is not None
        with pytest.raises(ValueError, match="KMS のアドレスと合わない"):
            bad.sign_digest(m.kec(b"c"))                     # 別の鍵の署名は、表があっても無くても送らない


def test_a_broken_table_falls_back_to_the_old_way(m):
    sg, d = signer(m), m.kec(b"d")
    sg.fast = m.FastV(OTHER.public_key.to_bytes())
    assert right(m, d, sg.sign_digest(d))


def test_the_door_is_kept_open_before_it_is_shut(m, monkeypatch):
    """KMS は 5.5 秒あけは使い回せ、6 秒で切れていた。それより短い間隔で、/ping だけを使う（署名はしない）。公開鍵を聞くのは 1 回だけ。"""
    assert m.KMS_PING_SEC <= 5
    sg, naps = signer(m), []
    monkeypatch.setitem(m._SIGNERS, "k", sg)

    def nap(sec):
        naps.append(sec)
        if len(naps) >= 4:
            raise KeyboardInterrupt
    clock(m, monkeypatch, nap)
    with pytest.raises(KeyboardInterrupt):
        m._kms_loop()
    assert sg.kms.log == ["pub"] + ([PING] * m.KMS_LINES + ["read"] * m.KMS_LINES) * 4      # 同時に署名する数だけ、別々の接続を開けておく
    assert m.KMS_LINES >= 8 and naps == [m.KMS_PING_SEC] * 4 and len(m._KMS_MS) == 4


def test_lines_are_given_back_when_one_ping_fails(m):
    sg, n = signer(m), []
    send = sg.kms._endpoint.http_session.send
    sg.kms._endpoint.http_session.send = lambda r: n.append(1) or (1 / 0 if len(n) == 3 else send(r))
    with pytest.raises(ZeroDivisionError):
        sg.warm(8)
    assert sg.kms.log == [PING, PING, "read", "read"]


def test_one_bad_signer_does_not_keep_the_next_one_cold(m, monkeypatch):
    bad, good = signer(m), signer(m)
    bad.warm = lambda n=1: 1 / 0
    monkeypatch.setitem(m._SIGNERS, "a", bad)
    monkeypatch.setitem(m._SIGNERS, "b", good)
    m.warm_kms()
    assert good.kms.log.count(PING) == m.KMS_LINES and len(m._KMS_MS) == 1


def test_the_switch_puts_back_the_old_way(m, monkeypatch):
    monkeypatch.setattr(m, "USE_FAST_V", False)
    sg, d = signer(m), m.kec(b"s")
    monkeypatch.setitem(m._SIGNERS, "k", sg)
    m.warm_kms()
    assert right(m, d, sg.sign_digest(d)) and not soon(lambda: sg.fast is not None, 0.3) and "pub" not in sg.kms.log


def test_many_signatures_at_once_make_only_one_table(m, monkeypatch):
    made, real = [], m.FastV

    def slow(pub):
        made.append(1)
        time.sleep(0.2)
        return real(pub)
    monkeypatch.setattr(m, "FastV", slow)
    sg, ds = signer(m, pub=None), [m.kec(b"m%d" % i) for i in range(12)]
    with ThreadPoolExecutor(12) as ex:
        got = list(ex.map(sg.sign_digest, ds))
    assert all(right(m, d, g) for d, g in zip(ds, got)) and soon(lambda: sg.fast is not None)
    time.sleep(0.3)
    assert len(made) == 1


def test_it_shows_outside_whether_the_table_is_in_use(m, tmp_path, monkeypatch):
    seen = lambda: json.loads((tmp_path / "ai_live_practice.json").read_text(encoding="utf-8"))["fast_v"]  # noqa: E731
    sg = signer(m)
    m.practice_save()
    assert seen() is False                                   # 署名の係がまだ無い
    monkeypatch.setitem(m._SIGNERS, "k", sg)
    m.practice_save()
    assert seen() is False
    m.warm_kms()
    m.practice_save()
    assert seen() is True


def test_a_dead_door_does_not_stop_the_loop(m, monkeypatch):
    sg, n = signer(m), []
    sg.warm = lambda lines=1: n.append(1) or 1 / 0
    monkeypatch.setitem(m._SIGNERS, "k", sg)

    def nap(sec):
        if len(n) >= 3:
            raise KeyboardInterrupt
    clock(m, monkeypatch, nap)
    with pytest.raises(KeyboardInterrupt):
        m._kms_loop()
    assert len(n) == 3


def test_the_loop_runs_apart_from_the_prices_and_starts_with_the_sender():
    src = (ROOT / "live" / "ai_live.py").read_text(encoding="utf-8")
    main = src[src.index('if __name__ == "__main__":'):]
    assert main.index('elif cmd == "execute":') < main.index("target=_kms_loop") < main.index("while True:")
    warm = src[src.index("def _warm_loop():"):src.index("def warm_kms():")]
    assert ".warm()" not in warm                             # 値段のサイトが遅い時に、署名の口が一緒に待たない


def test_practice_numbers_survive_a_restart(m, tmp_path, monkeypatch):
    key = "fb_auction_comet_multi@arbitrum"
    for i in range(m.PRACTICE_KEEP + 5):
        m._PRACTICE.setdefault(key, []).append({"total_ms": i}) if i < m.PRACTICE_KEEP + 3 else m.practice_keep(key, {"total_ms": i, "safe": True, "why": "日本語"})
    m.practice_keep("fb_liq_moonwell_base", {"total_ms": 1})
    saved = json.loads((tmp_path / "ai_practice.json").read_text())
    assert set(saved["rows"]) == {key} and len(saved["rows"][key]) == m.PRACTICE_KEEP and saved["ver"] == m.PRACTICE_VER
    (tmp_path / "again").mkdir()
    again = T._load(tmp_path / "again", monkeypatch)
    monkeypatch.setattr(again, "REG", tmp_path / "reg.json")
    again.practice_load()
    assert again._PRACTICE == {key: m._PRACTICE[key]} and again._PRACTICE[key][-1]["why"] == "日本語"
    again.practice_save()
    assert json.loads((tmp_path / "again" / "ai_live_practice.json").read_text(encoding="utf-8"))["units"][key]["n"] == m.PRACTICE_KEEP


@pytest.mark.parametrize("text", ["", "{", "[]", '{"ver": "old", "rows": {"a@b": [{"total_ms": 1}]}}', '{"ver": "VER", "rows": [1]}', '{"ver": "VER", "rows": {"a@b": [1], "c@d": [], "e@f": 3}}'])
def test_numbers_of_an_old_road_or_a_broken_file_are_not_used(m, tmp_path, text):
    (tmp_path / "ai_practice.json").write_text(text.replace("VER", m.PRACTICE_VER))
    m.practice_load()
    assert m._PRACTICE == {}


def test_practice_goes_on_when_it_cannot_be_saved(m, tmp_path, monkeypatch):
    monkeypatch.setattr(m, "REG", tmp_path / "nowhere" / "reg.json")
    m.practice_keep("a@b", {"total_ms": 1})
    assert m._PRACTICE == {"a@b": [{"total_ms": 1}]}


def test_the_record_stays_on_the_server():
    assert "live/ai_practice.json" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()


def test_the_new_discount_unit_waits_one_second_after_a_success(m):
    assert m.SEND_GAP_OK["fb_sweep_comet"] == m.SEND_GAP_OK["fb_sweep_comet_arb"] == 1 and m.SEND_GAP_OK["fb_auction_comet_multi"] == 3
