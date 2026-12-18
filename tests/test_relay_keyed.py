"""12-18 16:30：鍵付きの無料枠を対応している全チェーンに広げる（providers_from_keys・probe_keyed）"""
from quantdesk.agentdesk import rpc_relay as rr


def test_keyed_providers_added_for_all_chains_and_probed(monkeypatch):
    monkeypatch.setenv("ALCHEMY_TEMPLATE", "https://{net}.g.alchemy.example/v2/K")
    monkeypatch.setenv("INFURA_TEMPLATE", "https://{net}.infura.example/v3/K")
    monkeypatch.delenv("ANKR_TEMPLATE", raising=False)
    monkeypatch.delenv("DRPC_TEMPLATE", raising=False)
    existing = [rr.Provider("alchemy", ["arbitrum"], "x", 1, 1, ["live"]), rr.Provider("infura_base", ["base"], "x", 1, 1, ["paper"])]
    ps = rr.providers_from_keys(existing)
    names = {p.name for p in ps}
    assert "alchemy_polygon" in names and "alchemy_hyperevm" in names and "infura_unichain" in names
    assert "alchemy_arbitrum" not in names and "infura_base" not in names     # すでにあるものは足さない
    assert not any(n.startswith(("ankr_", "drpc_")) for n in names)           # 鍵の無い提供元は足さない
    assert all("research" in p.lanes and "live" not in p.lanes for p in ps)
    poly = next(p for p in ps if p.name == "alchemy_polygon")
    assert poly.resolved_url() == "https://polygon-mainnet.g.alchemy.example/v2/K"

    def send(url):          # Polygon だけ正しい chainId、HyperEVM は違う番号、ほかは答えない
        if "polygon-mainnet.g.alchemy" in url:
            return {"result": hex(137)}
        if "hyperliquid" in url:
            return {"result": hex(1)}
        raise TimeoutError
    kept = rr.probe_keyed(ps, send=send)
    assert [p.name for p in kept] == ["alchemy_polygon"]


def test_probe_records_reason_without_url(monkeypatch):
    """失敗の理由に鍵入りの URL を残さない（relay_stats.json は公開）"""
    monkeypatch.setenv("ALCHEMY_TEMPLATE", "https://{net}.g.alchemy.example/v2/SECRETKEY")
    for k in ("INFURA_TEMPLATE", "ANKR_TEMPLATE", "DRPC_TEMPLATE"):
        monkeypatch.delenv(k, raising=False)
    ps = [p for p in rr.providers_from_keys([]) if p.name in ("alchemy_polygon", "alchemy_base", "alchemy_zora")]

    def send(url):
        if "polygon" in url:
            raise ConnectionError(f"failed to reach {url}")
        if "base" in url:
            return {"error": {"code": 403, "message": f"bad key at {url}"}}
        return {"result": hex(7777777)}
    kept = rr.probe_keyed(ps, send=send)
    assert [p.name for p in kept] == ["alchemy_zora"]
    assert "SECRETKEY" not in str(rr.KEYED_PROBE) and rr.KEYED_PROBE["failed"] == {"alchemy_polygon": "ConnectionError", "alchemy_base": "rpc_error 403"}
