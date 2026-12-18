"""12-18：本番の依頼（intents）は出した回だけ latest に残す（古い依頼を送る係に見せない）。start_relay.sh のテンプレートが壊れていないこと。"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _runner():
    try:
        s = importlib.util.spec_from_file_location("qd_runner_t", ROOT / "runner" / "runner.py")
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        return m
    except ImportError as e:      # Windows には fcntl が無い
        pytest.skip(str(e))


def test_stale_intents_are_dropped():
    rn = _runner()
    sb = {"totals": {}, "latest": {}}
    rn.merge(sb, {"opportunities": 1, "intents": [{"chain": "base", "data": "0x01"}], "head": 1})
    assert sb["latest"]["intents"]
    rn.merge(sb, {"opportunities": 0, "head": 2})          # この回は依頼なし
    assert "intents" not in sb["latest"] and sb["latest"]["head"] == 2


@pytest.mark.skipif(sys.platform == "win32" and not Path("C:/Program Files/Git/bin/bash.exe").exists(), reason="bash が無い")
def test_relay_templates_keep_net_placeholder():
    src = (ROOT / "start_relay.sh").read_text(encoding="utf-8")
    assert "/{net}}" not in src.replace("# ", "").split("NET_MARK='{net}'")[1]      # 壊れる書き方が残っていない
    out = subprocess.run(["bash", "-c", "A='https://arb-mainnet.g.alchemy.example/v2/K'; NET_MARK='{net}'; echo \"${A/arb-mainnet/$NET_MARK}\""],
                         capture_output=True, text=True).stdout.strip()
    assert out == "https://{net}.g.alchemy.example/v2/K"
