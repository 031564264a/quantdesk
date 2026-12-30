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


def test_resting_markets_are_not_deployed(tmp_path, monkeypatch):
    """12-30：bot が休ませている市場（rest_chains.json）に、デプロイ代を使わない。表が壊れているときは 1 つも出さない。"""
    ar = _load()
    rest = ar.resting()
    assert "polygon" not in rest and rest < set(ar.markets())
    asked = []
    monkeypatch.setattr(ar, "SPLIT_MARKETS", ())      # 許可ごとに 1 本だけ置く市場は test_interest_and_split_1223.py で見る
    for k in ("SWITCH", "ENV", "STATE", "OUT", "KILL", "MORPHO_ENV"):
        monkeypatch.setattr(ar, k, tmp_path / k)
    (tmp_path / "SWITCH").write_text("")
    (tmp_path / "ENV").write_text("KMS_KEY_ID=x\n")
    no = lambda *a, **k: False  # noqa: E731
    rep = ar.main(deploy=lambda m, k, go: asked.append(m) or (1, "x"), morpho=no, split=no)
    assert set(asked) == set(ar.markets()) - rest and all(rep["markets"][m].startswith("resting") for m in rest)
    monkeypatch.setattr(ar, "BOT_DIR", tmp_path / "none")
    monkeypatch.setattr(ar, "markets", lambda: ["polygon", "base"])
    asked.clear()
    ar.main(deploy=lambda m, k, go: asked.append(m) or (1, "x"), morpho=no, split=no)
    assert not asked
