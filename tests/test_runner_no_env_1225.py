"""runner（P227）：requests が呼び出しごとに netrc・プロキシの設定を探し直すのをやめる。設定があるときは何も変えない。"""
import importlib.util
import pathlib

import pytest

requests = pytest.importorskip("requests")
ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runner_no_env", ROOT / "runner" / "runner.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


@pytest.fixture(autouse=True)
def restore(monkeypatch):
    monkeypatch.setattr(requests.Session, "__init__", requests.Session.__init__)


def prepare():
    with requests.Session() as s:
        return s.prepare_request(requests.Request("POST", "http://127.0.0.1:8545/paper/base", json={"a": 1}))


def test_lookup_stops_and_body_is_unchanged(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(requests.sessions, "get_netrc_auth", lambda *a, **k: seen.append(1))
    before = prepare()
    assert seen == [1]
    assert r.skip_env_lookup({}, tmp_path) is True
    once = requests.Session.__init__
    assert r.skip_env_lookup({}, tmp_path) is True and requests.Session.__init__ is once      # 2 回呼んでも重ねない
    after = prepare()
    assert seen == [1]
    assert (before.url, before.body, dict(before.headers)) == (after.url, after.body, dict(after.headers))


@pytest.mark.parametrize("env", [{"HTTPS_PROXY": "http://p:1"}, {"http_proxy": "http://p:1"}, {"REQUESTS_CA_BUNDLE": "/x"}, {"NETRC": "/x"}])
def test_settings_are_respected(env, tmp_path):
    assert r.skip_env_lookup(env, tmp_path) is False
    assert requests.Session().trust_env is True


def test_netrc_file_is_respected(tmp_path):
    (tmp_path / ".netrc").write_text("")
    assert r.skip_env_lookup({}, tmp_path) is False
    assert requests.Session().trust_env is True
