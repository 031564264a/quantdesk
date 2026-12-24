"""tools/scout_batch_research.py の --who：同じ PC の 2 人が research の同じ取引を 2 回読まない。"""
import importlib.util, os, sys, time

spec = importlib.util.spec_from_file_location(
    "research", os.path.join(os.path.dirname(__file__), "..", "tools", "scout_batch_research.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_first_takes_second_skips_and_stale_is_replaced(tmp_path):
    d = str(tmp_path)
    assert m.pc_running("scout-pc", d, now=1000) is None
    assert m.pc_running("scout-fable-pc", d, now=1100) == "scout-pc"
    assert m.pc_running("scout-pc", d, now=1200) is None
    assert m.pc_running("scout-fable-pc", d, now=1200 + m.RUNNING_SEC + 1) is None
    assert m.pc_running("x", str(tmp_path / "none"), now=1) is None


def test_main_skips_without_reading_wiki(tmp_path, monkeypatch, capsys):
    d = tmp_path / "pc"
    d.mkdir()
    (d / "research-running.txt").write_text("scout-pc %d\n" % time.time(), encoding="utf-8")
    monkeypatch.setattr(m, "PC_CLAIMS", str(d))
    monkeypatch.setattr(m, "wiki", lambda p: (_ for _ in ()).throw(AssertionError("飛ばす回は wiki を読まない")))
    monkeypatch.setattr(sys, "argv", ["x", "--prefix", "p", "--who", "scout-fable-pc"])
    monkeypatch.chdir(tmp_path)
    m.main()
    assert "scout-pc" in capsys.readouterr().out and not (tmp_path / "requests").exists()
