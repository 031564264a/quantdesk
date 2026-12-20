"""12-20 meta P122：runner は CPU の優先度を下げて本番 bot に先を譲る。"""
import importlib.util
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("runner_nice_t", ROOT / "runner" / "runner.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_lower_priority_calls_nice(monkeypatch):
    m = load()
    calls = []
    monkeypatch.setattr(m.os, "nice", lambda n: calls.append(n) or n, raising=False)
    assert m.lower_priority(10) == 10
    assert calls == [10]


def test_lower_priority_zero_or_error_is_noop(monkeypatch):
    m = load()
    calls = []
    monkeypatch.setattr(m.os, "nice", lambda n: calls.append(n), raising=False)
    assert m.lower_priority(0) == 0
    assert calls == []

    def boom(n):
        raise PermissionError

    monkeypatch.setattr(m.os, "nice", boom, raising=False)
    assert m.lower_priority(5) == 0


def test_default_is_positive():
    assert load().RUNNER_NICE > 0
