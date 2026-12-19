"""12-19 meta P85：中継の live の公開ノードのチェーンを live/limits.yaml（max_gas_gwei > 0）から読む。"""
from pathlib import Path

import yaml

from quantdesk.agentdesk.rpc_relay import live_chains_from_limits


def test_reads_positive_gas_chains(tmp_path):
    p = tmp_path / "limits.yaml"
    p.write_text("x_per_tx_usd: 0.5\nmax_gas_gwei: {ethereum: 0, base: 0.5, optimism: 0.5, ink: 0.5}\n", encoding="utf-8")
    assert live_chains_from_limits(p) == {"base", "optimism", "ink"}


def test_missing_file_falls_back(tmp_path):
    assert live_chains_from_limits(tmp_path / "none.yaml") == {"base", "arbitrum", "polygon"}


def test_real_limits_chains_have_live_provider():
    root = Path(__file__).resolve().parents[1]
    chains = live_chains_from_limits(root / "live" / "limits.yaml")
    cfg = yaml.safe_load((root / "config" / "agentdesk.yaml").read_text(encoding="utf-8"))
    provs = cfg["rpc"]["providers"]
    live = {c for p in provs if "live" in p.get("lanes", []) for c in p["chains"]}
    assert chains <= live, chains - live
