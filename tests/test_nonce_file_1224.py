"""12-24 オーナー決定（案 C）：同じアドレスから送るプログラムどうしで、最後に出した番号（nonce）をチェーンごとのファイルで知らせ合う。
live/bots/liq_flash_l2（bot.py・follow.py）と live/bots/liq_morpho_base。書けない・読めないときは今までどおり pending だけ。"""
import importlib.util
import json
import re
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"nonce_{name}", ROOT / "live" / "bots" / name / "bot.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


flash, morpho = load("liq_flash_l2"), load("liq_morpho_base")


def read(tmp_path, chain):
    return json.loads((tmp_path / "nonce" / f"{chain}.json").read_text(encoding="utf-8"))


def test_file_place_and_shape(tmp_path):
    assert flash.nonce_share("polygon@some_market", 41) is True and morpho.nonce_share(7) is True
    a, b = read(tmp_path, "polygon"), read(tmp_path, "base")          # チェーン名は中継の名前（@ の前）
    assert set(a) == set(b) == {"nonce", "t", "owner", "by"}
    assert (a["nonce"], a["by"], b["nonce"], b["by"]) == (41, "liq_flash_l2", 7, "liq_morpho_base")
    assert a["owner"] == flash.OWNER.lower() and abs(a["t"] - time.time()) < 5
    assert not list((tmp_path / "nonce").glob(".*"))                   # 書きかけのファイルを残さない
    assert flash.nonce_dir().name == "nonce" and morpho.nonce_dir() == flash.nonce_dir()


def test_default_place_is_live_nonce(monkeypatch):
    monkeypatch.delenv("QD_NONCE_DIR")
    assert flash.nonce_dir() == ROOT / "live" / "nonce" == morpho.nonce_dir()
    assert "live/nonce/" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()


def test_reader_uses_max_of_pending_and_last_plus_one(tmp_path):
    box = flash.Outbox("polygon")
    assert box.next_nonce(7) == 7                                      # 記録が無い：今までどおり pending
    morpho_like = {"nonce": 9, "t": time.time(), "owner": flash.OWNER.lower(), "by": "ai_live"}
    (tmp_path / "nonce").mkdir()
    (tmp_path / "nonce" / "polygon.json").write_text(json.dumps(morpho_like))
    assert box.next_nonce(7) == 10 and box.next_nonce(12) == 12       # ほかのプログラムが 9 を出した直後：10。pending が先ならそれ
    assert flash.Outbox("base").next_nonce(7) == 7                     # 別のチェーンの記録は使わない
    (tmp_path / "nonce" / "base.json").write_text(json.dumps({**morpho_like, "nonce": 30}))
    assert morpho.nonce_shared() == 30 and flash.nonce_shared("base@x") == 30


def test_old_wrong_owner_and_broken_records_are_ignored(tmp_path):
    d = tmp_path / "nonce"
    d.mkdir()
    rec = {"nonce": 9, "t": time.time(), "owner": flash.OWNER.lower(), "by": "x"}
    for bad in ({**rec, "t": time.time() - 10.5}, {**rec, "t": time.time() + 60}, {**rec, "owner": "0x" + "11" * 20}, {"nonce": 9}, {**rec, "nonce": "z"}):
        (d / "polygon.json").write_text(json.dumps(bad))
        (d / "base.json").write_text(json.dumps(bad))
        assert flash.nonce_shared("polygon") == -1 and morpho.nonce_shared() == -1 and flash.Outbox("polygon").next_nonce(7) == 7
    (d / "polygon.json").write_text("{not json")
    assert flash.nonce_shared("polygon") == -1 and flash.Outbox("polygon").next_nonce(7) == 7


def test_note_keeps_own_memory_and_writes_the_file(tmp_path):
    box = flash.Outbox("polygon")
    box.note(8)
    assert (box.last, read(tmp_path, "polygon")["nonce"]) == (8, 8) and box.next_nonce(7) == 9
    box.at -= 11                                                       # 自分の記録もファイルも 10 秒で使わなくなる
    rec = read(tmp_path, "polygon")
    (tmp_path / "nonce" / "polygon.json").write_text(json.dumps({**rec, "t": rec["t"] - 11}))
    assert box.next_nonce(7) == 7


def test_a_lower_nonce_does_not_overwrite_a_fresh_higher_one(tmp_path):
    assert flash.nonce_share("polygon", 12) and not flash.nonce_share("polygon", 10) and read(tmp_path, "polygon")["nonce"] == 12
    assert morpho.nonce_share(5) and not morpho.nonce_share(4) and morpho.nonce_share(5) and read(tmp_path, "base")["nonce"] == 5


def test_unwritable_or_unreadable_place_changes_nothing(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("QD_NONCE_DIR", str(blocker / "sub"))           # フォルダを作れない場所
    box = flash.Outbox("polygon")
    box.note(8)                                                        # 例外を出さない
    assert flash.nonce_share("polygon", 9) is False and morpho.nonce_share(9) is False
    assert box.next_nonce(7) == 9 and flash.Outbox("polygon").next_nonce(7) == 7 and morpho.nonce_shared() == -1


def test_outbox_without_a_chain_never_touches_files(tmp_path):
    box = flash.Outbox()
    box.note(3)
    assert box.next_nonce(1) == 4 and not (tmp_path / "nonce").exists()
    assert flash.outbox("polygon@m").chain == "polygon"


@pytest.mark.parametrize("path,pick,note", [
    # 12-30：pending の番号は 1 ブロックに 1 回、試算の間に聞いておく（_pending_nonce）。鍵の中で番号を押さえ（claim）、送れた後に書く（settle(…, True) → note）。
    # 番号の決め方（max(pending, 最後 + 1)）は同じ
    # 12-30：入れないまま残った自分の取引を置き換えるときだけ、その取引の番号をそのまま使う（old["nonce"]。新しい番号は押さえない・書かない）
    ("live/bots/liq_flash_l2/bot.py", r"pending = self\._pending_nonce\(\)\n(?:.*\n)+?.*nonce = old\[\"nonce\"\] if old else box\.next_nonce\(pending\) if private else box\.claim\(pending\)\n(?:.*\n)+?"
     r".*return int\(rpc\(self\.n, \"eth_getTransactionCount\", \[OWNER, \"pending\"\]\), 16\)",
     r"if sent:\n\s+self\.note\(nonce\)\n(?:.*\n)+?\s+if not private:.*\n(?:.*\n)+?\s+with box\.lock:\n\s+if old:\n(?:.*\n)+?\s+else:\n\s+box\.settle\(tx\[\"nonce\"\], True, raw=raw\)"),
    # 12-30：follow も、鍵の中では 2 つの番号を押さえるだけ（claim）。出した後に settle（→ note）
    ("live/bots/liq_flash_l2/follow.py", r"with self\.box\.lock:.*\n\s+n1, n2 = self\.box\.claim\(nonce\), self\.box\.claim\(nonce\)",
     r"h = self\._pair\(data, gas, price, n1, n2, out\)\n(?:.*\n)+?\s+raise\n\s+self\._free\(\[n1, n2\], out\)"),
    ("live/bots/liq_morpho_base/bot.py", r"nonce = max\(int\(rpc\(\"eth_getTransactionCount\", \[OWNER, \"pending\"\]\), 16\), nonce_shared\(\) \+ 1, self\.last_nonce \+ 1\)",
     r"self\.ledger\.release\(cost\)\s+# 断られた：出ていない\n\s+raise\n(?:.*\n){0,6}?\s+self\.last_nonce = nonce\n\s+nonce_share\(nonce\)"),       # 12-25：受領書を裏で待つ形に変えた
])
def test_send_paths_pick_and_note(path, pick, note):
    """番号を決める所は max(pending, 最後 + 1)、書くのは送った後だけ（断られた送信は例外で抜けるので書かない）。"""
    src = (ROOT / path).read_text(encoding="utf-8")
    assert re.search(pick, src) and re.search(note, src)
    assert "self.box.last, self.box.at =" not in src and "box.last, box.at =" not in src


def test_sender_shares_the_same_file(tmp_path, monkeypatch):
    """送る係（live/ai_live.py）も同じ場所・同じ形で読み書きする（常駐の bot が書いた番号の次を使う）。"""
    import importlib.util
    import json
    import time
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("ai_live_nonce_c", root / "live/ai_live.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    d = tmp_path / "n"
    monkeypatch.setenv("QD_NONCE_DIR", str(d))
    m._NONCE.clear()
    assert m.nonce_pick("polygon", 7) == 7                      # ファイルが無ければ読んだ番号のまま
    d.mkdir()
    (d / "polygon.json").write_text(json.dumps({"nonce": 9, "t": time.time(), "owner": m.OWNER.lower(), "by": "liq_flash_l2"}))
    assert m.nonce_pick("polygon", 7) == 10 and m.nonce_pick("base", 7) == 7
    (d / "polygon.json").write_text(json.dumps({"nonce": 9, "t": time.time() - 11, "owner": m.OWNER.lower(), "by": "x"}))
    assert m.nonce_pick("polygon", 7) == 7                      # 10 秒より古い記録は使わない
    (d / "polygon.json").write_text(json.dumps({"nonce": 9, "t": time.time(), "owner": "0x" + "1" * 40, "by": "x"}))
    assert m.nonce_pick("polygon", 7) == 7                      # 別のアドレスの記録は使わない
    (d / "polygon.json").write_text("{broken")
    assert m.nonce_pick("polygon", 7) == 7                      # 読めなくても止まらない
    m.nonce_note("polygon", 12)
    j = json.loads((d / "polygon.json").read_text())
    assert j["nonce"] == 12 and j["owner"] == m.OWNER.lower() and j["by"] == "ai_live"
    m._NONCE.clear()
    assert m.nonce_pick("polygon", 7) == 13
