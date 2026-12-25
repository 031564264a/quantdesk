"""12-25 meta（P230・P227）：止まった単位のチェーンの番号は聞かない。1 回動かすごとのファイルの読み直しを減らす。"""
import json
from types import SimpleNamespace as M

from runner import runner as R


def unit(enabled=True, research=False):
    return {"mod": M(ENABLED=enabled), "research": research}


FAST = {"a": ["arbitrum"], "stopped": ["avalanche"], "off": ["polygon"], "res": ["mantle"], "b": ["base", "arbitrum"]}


def test_only_chains_of_running_units():
    units = {"a": unit(), "off": unit(enabled=False), "res": unit(research=True), "b": unit(), "paper": unit()}
    assert R.watch_chains(FAST, units) == {"arbitrum", "base"}


def test_other_runner_asks_nothing_until_it_takes_over():
    units = {"a": unit(), "b": unit()}
    assert R.watch_chains(FAST, units, lambda n: False) == set()
    assert R.watch_chains(FAST, units, lambda n: n != "b") == {"arbitrum"}
    assert R.watch_chains(FAST, units) == {"arbitrum", "base"}      # qd-runner-fast が止まった：聞き始める
    assert R.watch_chains(FAST, {}) == set()                        # fb_ を受け持たない qd-runner


def test_executors_reread_after_5_sec(tmp_path):
    f = tmp_path / "s.json"
    a, b = "0x" + "1" * 40, "0x" + "2" * 40
    f.write_text(json.dumps({"base": a}))
    e = R.Executors(f)
    got = e.get(100.0)
    got["base"] = "x"                                               # 単位が書き換えても、ほかの単位に漏れない
    f.write_text(json.dumps({"base": b}))
    assert e.get(104.0) == {"base": a}
    assert e.get(105.0) == {"base": b}


def test_sanitize_uses_given_answer(tmp_path):
    (tmp_path / "manifest.yaml").write_text("exploration_only: true")
    assert "observed_positive" in R.sanitize("u", tmp_path, {"positive": 1})
    assert R.sanitize("u", tmp_path, {"positive": 1}, False) == {"positive": 1}
    assert "observed_positive" in R.sanitize("u", tmp_path, {"positive": 1}, True)
