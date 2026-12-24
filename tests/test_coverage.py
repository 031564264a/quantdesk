"""coverage（網羅調査）の、ネットワークを使わない部分のテスト：重複排除・判定の決まり・手数料の逆算・取り消しの理由の読み方。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "coverage"))

import arb_scan  # noqa: E402
import common  # noqa: E402
import discover  # noqa: E402
import liq_scan  # noqa: E402


def test_verdict_registry_only_is_never_verified():
    v = common.verdict(common.VERIFIED, "x", [common.ev("registry", "defillama")])
    assert v["status"] == common.UNEXPLORED
    v = common.verdict(common.VERIFIED, "x", [common.ev("registry", "defillama"), common.ev("simulation", "eth_call")])
    assert v["status"] == common.VERIFIED
    assert common.verdict(common.VERIFIED, "x", [])["status"] == common.UNEXPLORED


def test_chain_dedup_by_chain_id_and_alias():
    raw = {
        "ethereum_lists": [{"chainId": 8453, "name": "Base", "shortName": "base", "rpc": ["https://a", "https://k/${KEY}", "wss://w"]},
                           {"chainId": 84532, "name": "Base Sepolia Testnet", "shortName": "basesep", "rpc": []}],
        "chainlist": [{"chainId": 8453, "name": "Base", "rpc": [{"url": "https://a/"}, {"url": "https://b"}], "tvl": 5}],
        "llama_chains": [{"name": "Base", "chainId": 8453, "tvl": 7, "gecko_id": None}, {"name": "Solana", "chainId": None, "tvl": 9}],
        "coingecko_platforms": [{"id": "base", "chain_identifier": 8453, "name": "Base"}, {"id": "solana", "chain_identifier": None, "name": "Solana"}],
        "cosmos_registry": [{"network_type": "mainnet", "chain_id": "osmosis-1", "pretty_name": "Osmosis", "name": "osmosis", "path": "osmosis"}],
        "nonevm_seed": [{"name": "Solana", "kind": "solana", "probe": {"type": "jsonrpc", "url": "https://s", "method": "getSlot"}, "rpc": ["https://s"]}],
        "geckoterminal_networks": [{"id": "base", "attributes": {"name": "Base", "coingecko_asset_platform_id": "base"}},
                                   {"id": "newchain", "attributes": {"name": "Brand New", "coingecko_asset_platform_id": None}}],
        "llama_protocols": [{"chains": ["Base", "Osmosis", "Mystery"]}],
    }
    chains, alias = discover.merge_chains(raw)
    base = chains["eip155:8453"]
    assert set(base["sources"]) >= {"ethereum_lists", "chainlist", "defillama", "coingecko", "geckoterminal"}
    assert base["rpc"] == ["https://a", "https://b"] and base["ws"] == ["wss://w"]      # 鍵つきの URL は外し、同じ URL は 1 つに
    assert chains["eip155:84532"]["testnet"] is True
    sol = [c for c in chains.values() if "solana" in c["aliases"]]
    assert len(sol) == 1 and sol[0]["kind"] == "solana" and "defillama" in sol[0]["sources"]   # 名前だけの行が 1 つに寄る
    assert "cosmos:osmosis-1" in chains and "defillama_protocols" in chains["cosmos:osmosis-1"]["sources"]
    assert chains["name:newchain"]["kind"] == "unknown"      # 寄せ先の無いものは消さずに残す
    assert chains["name:mystery"]["sources"] == ["defillama_protocols"]


def test_v2_fee_measured_from_swap_and_sync():
    r0b, r1b, fee, amt = 10 ** 24, 2 * 10 ** 24, 0.0025, 10 ** 21
    out = int(amt * (1 - fee) * r1b / (r0b + amt * (1 - fee)))
    w = lambda n: hex(n)[2:].rjust(64, "0")  # noqa: E731
    sync = {"address": "0xAA", "topics": [arb_scan.T_SYNC], "data": "0x" + w(r0b + amt) + w(r1b - out)}
    swap = {"address": "0xAA", "topics": [arb_scan.T_V2], "data": "0x" + w(amt) + w(0) + w(0) + w(out)}
    f = arb_scan.measure_v2_fee([[sync, swap]], "0xaa")
    assert abs(f - fee) < 2e-5
    assert arb_scan.measure_v2_fee([[swap]], "0xaa") is None       # Sync が無ければ測れない＝未確定


def test_round_trip_math_no_free_money():
    x = 10 ** 18
    mid = arb_scan.out_cp(x, 10 ** 24, 10 ** 24, 0.003)
    back = arb_scan.out_cp(mid, 10 ** 24, 10 ** 24, 0.003)
    assert back < x      # 値段が同じ 2 つの池の往復は、手数料の分だけ必ず減る


def test_revert_reason_and_permission_class():
    msg = '{"code": 3, "message": "execution reverted: 45", "data": "0x08c379a0' + "20".rjust(64, "0") + "02".rjust(64, "0") + "3435".ljust(64, "0") + '"}'
    assert liq_scan.revert_reason(msg) == "45"
    assert liq_scan.classify_sim(False, msg, "aave")[0] == "open"
    custom = '{"code": 3, "message": "execution reverted", "data": "' + common.sel("HealthFactorNotBelowThreshold()") + '"}'
    assert liq_scan.classify_sim(False, custom, "aave")[0] == "open"
    denied = '{"code": 3, "message": "execution reverted: caller is not whitelisted"}'
    assert liq_scan.classify_sim(False, denied, "aave")[0] == "denied"
    assert liq_scan.classify_sim(False, '{"code": 3, "message": "execution reverted: 23"}', "aave")[0] == "unclear"
    assert liq_scan.classify_sim(None, "timeout", "aave")[0] == "unclear"
    assert liq_scan.classify_sim(False, '{"code": 3, "message": "execution reverted: 25"}', "aave")[0] == "open"      # 権限ではなく金額で止まった
    assert liq_scan.classify_sim(False, '{"code": 3, "message": "execution reverted: 25"}', "comp2")[0] == "unclear"  # Aave 以外では番号を読まない


def test_no_send_or_sign_in_coverage_code():
    """調査のコードは送信も署名もしない（独立した調査基盤で、実資金を使わないことの機械の確認）。"""
    bad = ("eth_sendrawtransaction", "eth_sendtransaction", "kms", "private_key", "secretsmanager", "create_order(")
    for p in (Path(__file__).resolve().parent.parent / "coverage").glob("*.py"):
        s = p.read_text(encoding="utf-8").lower()
        for b in bad:
            assert b not in s, f"{p.name}: {b}"
        if p.name != "common.py":      # common.py は「中継を通さない」と説明に書いているだけ
            assert "127.0.0.1:8545" not in s, p.name
