"""Windows の PC でもテストを動かすための準備（12-22）。サーバー（Linux）では何もしない。
fcntl（二重起動を防ぐ鍵）は Linux にしか無い。Windows のテストの間だけ、何もしない代わりを入れる。本番のコードは変えない。"""
import sys
import types

try:
    import fcntl  # noqa: F401
except ImportError:
    m = types.ModuleType("fcntl")
    m.LOCK_SH, m.LOCK_EX, m.LOCK_NB, m.LOCK_UN = 1, 2, 4, 8
    m.flock = lambda fd, op: None
    sys.modules["fcntl"] = m

# foundry.toml はサーバーの solc（/opt/tools/solc）を指す。無い PC では PATH の solc（0.8.24）を forge に渡す。
import os  # noqa: E402
import shutil  # noqa: E402

if not os.path.exists("/opt/tools/solc") and shutil.which("solc"):
    os.environ.setdefault("FOUNDRY_SOLC", shutil.which("solc"))

# 12-23：Windows では、requests.post が毎回つなぎ直して残すポートが約 4 分ふさがり、全部のテストを同時に動かすと約 1.6 万個を使い切る
# （WinError 10048 で 45 件失敗、TIME_WAIT 14,927 個）。手元の anvil への接続だけ使い回す。サーバー（Linux）では何もしない。
if sys.platform == "win32":
    import requests  # noqa: E402

    _new, _keep = requests.post, requests.Session()

    def _post(url, *a, **k):
        return (_keep.post if str(url).startswith("http://127.0.0.1:") else _new)(url, *a, **k)
    requests.post = _post


# 12-24：番号（nonce）の共有のファイル（live/nonce/）を、テストごとに空の場所へ向ける（本物の場所に書かない・テストどうしで混ざらない）。
import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _nonce_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path / "nonce"))
