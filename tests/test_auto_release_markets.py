"""P91：auto_release の市場は bot.CHAINS と targets.json だけ（CASH_TOKENS などの表のキーを市場にしない）。"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("auto_release_t", ROOT / "live" / "auto_release.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_markets_are_chains_and_targets_only():
    ar = _load()
    import re
    src = (ROOT / "live/bots/liq_flash_l2/bot.py").read_text(encoding="utf-8")
    blk = re.search(r'^CHAINS = \{\n(.*?)^\}', src, re.M | re.S)
    assert blk, "bot.py に CHAINS = { … } が無い"
    chains = set(re.findall(r'^\s{4}"([a-z0-9@_-]+)":\s*\{', blk.group(1), re.M))
    targets = set(json.loads((ROOT / "live/bots/liq_flash_l2/targets.json").read_text(encoding="utf-8")))
    got = set(ar.markets())
    assert got == chains | targets
    assert {"polygon", "arbitrum", "base"} <= got
    if "gnosis" not in chains and "gnosis" not in targets:
        assert "gnosis" not in got
