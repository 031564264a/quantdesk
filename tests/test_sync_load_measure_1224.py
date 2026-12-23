"""12-24：qd-sync.sh に足した負荷の計測は読むだけ（止める・変える操作が無い）ことと、awk の読み取りが合っていること。"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SH = (Path(__file__).resolve().parents[1] / "deploy" / "qd-sync.sh").read_text(encoding="utf-8")
BLOCK = SH[SH.index("# 12-24（notes/2026-12-24-0300-load-cause.md）"):SH.index('echo "bots_running')]


def test_block_only_reads():
    for k in ("io_pressure", "mem_pressure", "vmstat", "swap", "ctxt", "disk ", "cg $s", "runnable "):
        assert k in BLOCK
    assert not re.search(r"set-property|systemctl (re)?start|systemctl stop|kill |rm |>\s*/(proc|sys)|tee ", BLOCK)
    assert "/etc/quantdesk" not in BLOCK and "secretsmanager" not in BLOCK and "kms" not in BLOCK.lower()


@pytest.mark.skipif(not shutil.which("awk"), reason="awk が無い")
def test_awk_reads(tmp_path):
    io = tmp_path / "io.stat"
    io.write_text("259:0 rbytes=100 wbytes=20 rios=1 wios=2 dbytes=0 dios=0\n259:1 rbytes=5 wbytes=7 rios=1 wios=1 dbytes=0 dios=0\n", newline="\n")
    prog = re.search(r"\$\(awk '(\{for.*?)' \$g/io\.stat", BLOCK).group(1)
    assert subprocess.run(["awk", prog, str(io)], capture_output=True, text=True).stdout == "rbytes=105 wbytes=27"
    pr = tmp_path / "cpu.pressure"
    pr.write_text("some avg10=1.00 avg60=2.00 avg300=3.00 total=12345\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=9\n", newline="\n")
    prog = re.search(r"cpu_wait_usec=\$\(awk '(.*?)' \$g/cpu\.pressure", BLOCK).group(1)
    assert subprocess.run(["awk", prog, str(pr)], capture_output=True, text=True).stdout.strip() == "12345"
    ds = tmp_path / "diskstats"
    ds.write_text(" 259 0 nvme0n1 10 0 200 5 30 0 400 9 0 77 14\n 259 1 nvme0n1p1 9 0 190 5 29 0 390 9 0 70 14\n 7 0 loop0 1 0 2 0 0 0 0 0 0 0 0\n", newline="\n")
    prog = re.search(r"awk '(\$3 ~ .*?)' /proc/diskstats", BLOCK).group(1)
    assert subprocess.run(["awk", prog, str(ds)], capture_output=True, text=True).stdout.strip() == "disk nvme0n1 reads=10 read_sectors=200 writes=30 write_sectors=400 io_ms=77"
