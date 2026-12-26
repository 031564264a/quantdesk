"""12-26 オーナー指示「ブロックに入るまでを0.4にして」：新しいブロックの知らせで見張りを起こす。"""
import importlib.util
import json
import threading
import time
from pathlib import Path

import pytest
import yaml

from quantdesk.agentdesk import pending_feed as pf

ROOT = Path(__file__).resolve().parents[1]
UNITS = ("fb_liq_moonwell_base", "fb_liq_moonwell_split_base", "fb_liq_moonwell_early_base")
msg = lambda n: json.dumps({"params": {"result": {"number": hex(n)}}})      # noqa: E731


def load(u):
    s = importlib.util.spec_from_file_location("nh_" + u, ROOT / "bots" / u / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_heads_wake_the_waiter_and_ignore_old_blocks():
    f = pf.Heads("base", ["wss://a", "wss://b"])
    f.on_message(msg(100), "wss://a")
    f.on_message(msg(99), "wss://b")
    f.on_message(json.dumps({"id": 1, "result": "0x1"}))
    assert f.head(0, 0)["n"] == 100
    threading.Timer(0.05, lambda: f.on_message(msg(101), "wss://b")).start()
    t = time.monotonic()
    assert f.head(100, 2000)["n"] == 101 and time.monotonic() - t < 1.0
    t = time.monotonic()
    assert f.head(101, 50)["n"] == 101 and time.monotonic() - t >= 0.04      # 来なければ時間まで待つ
    assert f.stats()["matched"] == 2


def test_answer_keeps_the_two_kinds_apart():
    feeds = {"base": pf.Heads("base", "wss://a"), "bsc": pf.Feed("bsc", "wss://b", ["0x6fadcf72"])}
    assert pf.answer(feeds, "base", "qd_newHead", [1, 0])["result"]["n"] == 0
    assert "error" in pf.answer(feeds, "base", "qd_pendingTx", [0, 0])
    assert "error" in pf.answer(feeds, "bsc", "qd_newHead", [0, 0])
    assert pf.answer(feeds, "bsc", "qd_pendingTx", [0, 0])["result"]["txs"] == []


def test_config_has_base_heads():
    c = [x for x in yaml.safe_load((ROOT / "config" / "agentdesk.yaml").read_text(encoding="utf-8"))["rpc"]["pending_feeds"] if x["chain"] == "base"]
    assert len(c) == 1 and c[0]["heads"] is True


class _S:
    def __init__(self, f):
        self.f, self.asked = f, 0

    def post(self, url, json, headers, timeout):
        self.asked += 1
        r = self.f(*json["params"])
        return type("R", (), {"json": lambda self: r})()


@pytest.mark.parametrize("name", UNITS)
def test_unit_wakes_on_the_head_and_falls_back_to_the_gap(name, monkeypatch):
    u = load(name)
    s = _S(lambda n, ms: {"result": {"n": 7}})
    monkeypatch.setattr(u, "HEAD_SESSION", s)
    t = time.monotonic()
    u.wait_head(3)                                                # 新しいブロック：すぐ戻る
    assert time.monotonic() - t < 1.0 and u.HEAD["n"] == 7
    t = time.monotonic()
    u.wait_head(0.05)                                             # 同じ番号：間隔まで待つ
    assert 0.04 <= time.monotonic() - t < 0.5
    u.HEAD["at"] -= 5                                            # 知らせが途切れている：間隔を過ぎていれば、聞かずに戻る
    u.wait_head(-1)
    assert s.asked == 2
    s.f = lambda n, ms: {"error": {"code": -32601}}
    t = time.monotonic()
    u.wait_head(0.05)
    u.wait_head(0.05)                                             # 聞けない：しばらく聞かずに、今までどおりの間隔で読む
    assert 0.08 <= time.monotonic() - t < 1.0 and s.asked == 3
