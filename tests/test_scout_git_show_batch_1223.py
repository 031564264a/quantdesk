"""tools/scout_batch_classify.git_show：1 つの git cat-file --batch で、git show と同じ中身を返す（12-23）。"""
import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("classify_1223", ROOT / "tools" / "scout_batch_classify.py")
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)


def test_same_bytes_as_git_show_and_missing_raises(tmp_path, monkeypatch):
    def git(*a):
        return subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *a], capture_output=True, check=True).stdout
    git("init", "-q")
    files = {"status/a.json": b'{"x": 1}\n', "status/empty.json": b"", "status/big.bin": bytes(range(256)) * 5000, "status/jp.json": "日本語\n\n".encode()}
    for k, v in files.items():
        (tmp_path / k).parent.mkdir(exist_ok=True)
        (tmp_path / k).write_bytes(v)
    git("add", ".")
    git("commit", "-q", "-m", "x")
    git("update-ref", "refs/remotes/origin/wiki", "HEAD")
    monkeypatch.chdir(tmp_path)
    try:
        for _ in range(2):
            for k, v in files.items():
                assert C.git_show(k) == v == git("show", "origin/wiki:" + k)
        for bad in ("status/none.json", "status"):              # 無いファイルとフォルダは断る。その後も続けて読める
            with pytest.raises(subprocess.CalledProcessError):
                C.git_show(bad)
            assert C.git_show("status/a.json") == files["status/a.json"]
        assert len(C._CAT) == 1
    finally:
        for p in C._CAT.values():
            p.kill()
            p.wait()
