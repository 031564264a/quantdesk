import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load():
    s = importlib.util.spec_from_file_location("cx_builder", ROOT / "agents_cx" / "builder.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_context_and_slot():
    m = load()
    assert "0→1" in m.SYSTEM and "cx_" in m.SYSTEM
    assert "notes/earners" in m.context()
    ok, why = m.slot()
    assert isinstance(ok, bool)


def test_not_logged_in_does_nothing(capsys):
    m = load()
    m.main()   # このテスト環境に qdbot・codex は無い
    assert "Codex" in capsys.readouterr().out


def test_runner_prefixes():
    import os
    src = (ROOT / "runner" / "runner.py").read_text()
    assert '"ds_,cx_' in src   # 12-16：fb_（Fable）も qdbot の runner
    assert "ds_,cx_" in (ROOT / "deploy" / "qd-runner-ds.service").read_text()
