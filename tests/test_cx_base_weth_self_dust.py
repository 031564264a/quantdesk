"""cx_base_weth_self_dust：埋め込んだ実行後バイトコードが live/Contract.sol と一致すること（solc が無ければ一致の確認は飛ばす）。"""
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "bots/cx_base_weth_self_dust/unit.py"


def load():
    spec = importlib.util.spec_from_file_location("cx_base_weth_self_dust", UNIT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_runtime_embedded():
    m = load()
    assert m.RUNTIME.startswith("0x") and len(m.RUNTIME) > 1000
    bytes.fromhex(m.RUNTIME[2:])
    assert "run(address,uint256,uint256)" in UNIT.read_text()


@pytest.mark.skipif(not shutil.which("solc"), reason="solc が無い")
def test_runtime_matches_source():
    src = (ROOT / "bots/cx_base_weth_self_dust/live/Contract.sol").read_text()
    inp = {"language": "Solidity", "sources": {"C.sol": {"content": src}},
           "settings": {"optimizer": {"enabled": True, "runs": 200},
                        "outputSelection": {"*": {"*": ["evm.deployedBytecode.object"]}}}}
    out = json.loads(subprocess.run(["solc", "--standard-json"], input=json.dumps(inp), capture_output=True, text=True).stdout)
    got = "0x" + out["contracts"]["C.sol"]["WethSelfDust"]["evm"]["deployedBytecode"]["object"]
    assert got[:-110] == load().RUNTIME[:-110]   # 末尾のメタデータのハッシュは除く
