"""12-24 18:50 判定役：共有の実行契約（live/shared/Executor.sol）の審査。
呼び返し 12 個を全部動かし、名指しの無い相手・run の外・ほかの人が始めた貸し出し・中からの呼び直しを断ることを確かめる。"""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "live" / "shared"
FORGE = shutil.which("forge")


def test_review_names_the_current_version():
    src = (SHARED / "Executor.sol").read_text(encoding="utf-8").replace("\r\n", "\n")
    rev = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    assert "sha256:" + hashlib.sha256(src.encode()).hexdigest() in rev["_shared_executor"]


@pytest.mark.skipif(not FORGE, reason="forge が無い")
def test_all_callbacks_with_forge(tmp_path):
    (tmp_path / "test").mkdir()
    shutil.copy(SHARED / "Executor.sol", tmp_path / "Executor.sol")
    shutil.copy(SHARED / "test" / "Callbacks.t.sol", tmp_path / "test" / "Callbacks.t.sol")
    (tmp_path / "foundry.toml").write_text('[profile.default]\nsrc = "."\ntest = "test"\nsolc = "0.8.24"\noptimizer = true\n', encoding="utf-8")
    r = subprocess.run([FORGE, "test", "--root", str(tmp_path)], capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert r.returncode == 0 and "8 passed; 0 failed" in r.stdout, r.stdout[-1500:] + r.stderr[-500:]
