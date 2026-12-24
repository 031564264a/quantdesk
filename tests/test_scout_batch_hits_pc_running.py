"""tools/scout_batch_hits.py の pc_running：同じ PC の 2 人が同じ分に始めても、流し見の続きを 2 回仕分けない。"""
import importlib.util, os

spec = importlib.util.spec_from_file_location(
    "hits", os.path.join(os.path.dirname(__file__), "..", "tools", "scout_batch_hits.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_first_takes_second_skips(tmp_path):
    d = str(tmp_path)
    assert m.pc_running("scout-pc", d, now=1000) is None            # 先に来た方は進む
    assert m.pc_running("scout-fable-pc", d, now=1030) == "scout-pc"  # 後から来た方は任せる
    assert m.pc_running("scout-pc", d, now=1100) is None            # 自分の印では止まらない


def test_stale_mark_is_replaced(tmp_path):
    d = str(tmp_path)
    assert m.pc_running("scout-pc", d, now=1000) is None
    assert m.pc_running("scout-fable-pc", d, now=1000 + m.RUNNING_SEC + 1) is None   # 15 分より古い印は無いものとする
    assert m.pc_running("scout-pc", d, now=1000 + m.RUNNING_SEC + 60) == "scout-fable-pc"


def test_no_folder_is_noop(tmp_path):
    assert m.pc_running("scout-pc", str(tmp_path / "none"), now=1) is None
    assert m.pc_running("scout-pc", "", now=1) is None


def test_main_skips_when_other_is_running(tmp_path, monkeypatch, capsys):
    import sys, time
    d = tmp_path / "pc"
    d.mkdir()
    (d / "hits-running.txt").write_text("scout-pc %d\n" % time.time(), encoding="utf-8")
    monkeypatch.setattr(m, "PC_CLAIMS", str(d))
    monkeypatch.setattr(m, "git", lambda *a: (_ for _ in ()).throw(AssertionError("飛ばす回は wiki を読まない")))
    monkeypatch.setattr(sys, "argv", ["x", "--claim", "scout-fable-pc"])
    monkeypatch.chdir(tmp_path)
    m.main()
    assert "scout-pc" in capsys.readouterr().out and not (tmp_path / "notes").exists()
