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
    monkeypatch.setattr(ar, "no_ticket", lambda m: "票が無い")      # 本物の live/prospects/ に頼らない（票の中身は test_a_new_market_needs_a_ticket で見る）
    rep = ar.main(deploy=lambda m, k, go: asked.append(m) or (1, "x"), morpho=no, split=no)
    awake = set(ar.markets()) - rest
    assert not asked and all("no_ticket" in rep["markets"][m] for m in awake) and all(rep["markets"][m].startswith("resting") for m in rest)      # 12-31：票の無い市場にも置かない
    monkeypatch.setattr(ar, "no_ticket", lambda m: None)
    ar.main(deploy=lambda m, k, go: asked.append(m) or (1, "x"), morpho=no, split=no)
    assert set(asked) == awake
    monkeypatch.setattr(ar, "BOT_DIR", tmp_path / "none")
    monkeypatch.setattr(ar, "markets", lambda: ["polygon", "base"])
    asked.clear()
    ar.main(deploy=lambda m, k, go: asked.append(m) or (1, "x"), morpho=no, split=no)
    assert not asked


def test_a_new_market_needs_a_ticket(tmp_path, monkeypatch):
    """12-31 オーナー決定：新しく契約を置くのは、見込みの票（live/prospects/<市場>.json）が tools/prospect.py を通り、decision が build の市場だけ。"""
    import json
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    from test_prospect_gate_1230 import REV, good
    ar = _load()
    monkeypatch.setattr(ar, "ROOT", tmp_path)
    assert "が無い" in ar.no_ticket("base@x")
    d = tmp_path / "live" / "prospects"
    d.mkdir(parents=True)
    put = lambda t: (d / "base@x.json").write_text(t if isinstance(t, str) else json.dumps(t), encoding="utf-8")  # noqa: E731
    put(good(chain="base"))
    assert ar.no_ticket("base@x") is None
    for t, why in ((good(chain="optimism", our_delay_sec=9.0), "チェーン"), (good(chain="base", decision="watch", revisit=REV), "build"), (good(chain="base", evidence_txs=[]), "evidence_txs"), ("{", "確かめられない"), ("[]", "票が JSON")):
        put(t)
        assert why in (ar.no_ticket("base@x") or ""), (why, ar.no_ticket("base@x"))
