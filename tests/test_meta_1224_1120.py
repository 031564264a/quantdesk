"""12-24 11:20 meta：見る範囲の測定が止まった件（P201）と、休みに入る時に最後の報告が消えた件（P202）。"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SYNC = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")
RUN = (ROOT / "agents_fable/run_earner.sh").read_text(encoding="utf-8")


def test_transient_units_do_not_share_a_name_with_a_unit_file():
    """deploy/*.service は /etc/systemd/system に写される。同じ名前では systemd-run が起動できない。"""
    names = set(re.findall(r"--unit=(qd-[a-z0-9-]+)", SYNC))
    assert "qd-coverage-view" in names
    assert not names & {p.stem for d in ("deploy", "live") for p in (ROOT / d).glob("*.service")}


def test_coverage_start_failure_is_visible():
    assert "tools/coverage.py $R >$R/data/coverage_start.txt 2>&1" in SYNC
    assert "cat $R/data/coverage_start.txt" in SYNC and "journalctl -u qd-coverage-view" in SYNC


@pytest.mark.skipif(not shutil.which("bash"), reason="bash が無い")
def test_pause_keeps_the_last_report(tmp_path):
    line = next(x for x in RUN.splitlines() if x.strip().startswith("OLD=$(sed"))
    (tmp_path / "summary.md").write_bytes(
        "# 引き継ぎ\n\n## 最後の報告\n調べた 12 件\n次は A\n\n## main に出せなかったコミット（held）\nSubject: x\n".encode())
    (tmp_path / "t.sh").write_bytes(("HO=.\n" + line.strip() + "\nprintf '%s' \"$OLD\"\n").encode())
    out = subprocess.run(["bash", "t.sh"], cwd=tmp_path, capture_output=True).stdout.decode()
    assert out == "調べた 12 件\n次は A"
    i = RUN.index("if [ -f agents_fable/EARNER_PAUSE ]; then")
    assert 'handover done "$OLD"' in RUN[i:RUN.index("\nfi\n", i)]
