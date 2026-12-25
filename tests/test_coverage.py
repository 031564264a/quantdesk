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


def test_enum_verdict_needs_family_borrow_and_open_permission():
    """列挙の段：「清算ができる」は 系統を読めた＋借入がある＋だれでも呼べる の 3 つがそろったときだけ。"""
    import enum_scan as E
    c = {"name": "x"}

    def m(family, perm, sub):
        r = E.mk("eip155:1", c, "0x" + "ab" * 20, family, "test")
        r["permission"], r["sub_with_borrow"], r["sim"] = perm, sub, "s"
        return E.finish(r)["status"]
    assert m("aave_v3", "open", 3) == "can"
    assert m("aave_v3", "open", 0) == "no_borrow"
    assert m("aave_v3", "denied", 3) == "infeasible"
    assert m("aave_v3", "unclear", 3) == "unexplored"
    assert m("unknown", "open", 3) == "unexplored"


def test_enum_v2_swap_sim_reads_callback():
    """v2 型の池の試算：置いたコードが返す (sender, amount0) を読んで、池が送り出して呼び戻しまで進んだことを確かめる。"""
    import enum_scan as E
    from common import RpcError

    class Fake:
        def __init__(self, msg):
            self.msg = msg

        def call(self, *a, **k):
            raise RpcError(self.msg)
    good = '{"code": 3, "message": "execution reverted", "data": "0x' + E.QUOTER[2:].rjust(64, "0") + hex(1234)[2:].rjust(64, "0") + '"}'
    assert E.quote_v2(Fake(good), "0xpool", True, 1234, "latest") == (True, None)
    assert E.quote_v2(Fake(good), "0xpool", True, 999, "latest")[0] is False
    assert E.quote_v2(Fake('{"code": -32602, "message": "too many arguments"}'), "0xpool", True, 1, "latest")[0] is None
    assert E.quote_v2(Fake('{"code": 3, "message": "execution reverted: LOCKED"}'), "0xpool", True, 1, "latest")[0] is False


def test_nonevm_multi_counts_only_pools_with_liquidity():
    """非 EVM の池の集計：残高のある池だけを数え、同じ組に 2 つ以上ある組を候補にする（組の向きは問わない）。"""
    import nonevm_scan as N
    r = N.multi([("a", "b", True), ("b", "a", True), ("a", "c", True), ("a", "c", False), ("x", None, True)])
    assert r == {"pools": 5, "pools_with_liquidity": 3, "pairs": 2, "pairs_multi_pool": 1}


def test_merge_chain_failed_read_keeps_old_result():
    import enum_scan as E
    arb = {"examined": 2, "can": 1, "pairs": [{"id": "p1"}]}
    old = {"state": "scanned", "liq_markets": [{"contract": "0xA", "status": "can"}], "arb": arb}
    new = {"state": "scanned", "liq_markets": [{"contract": "0xa", "status": "unexplored"}, {"contract": "0xb", "status": "can"}],
           "arb": {"examined": 1, "can": 1, "pairs": [{"id": "p2"}]}}
    r = E.merge_chain(old, new)
    assert sorted(m["status"] for m in r["liq_markets"]) == ["can", "can"]
    assert r["arb"]["can"] == 2 and r["arb"]["examined"] == 2
    assert E.merge_chain(old, {"state": "scan_error"})["liq_markets"] == old["liq_markets"]


def test_empty_success_is_not_open():
    """空の成功（何を呼んでも通る契約）を「清算できる」に数えない。"""
    from liq_scan import classify_sim
    for fam in ("aave", "comp2", "morpho"):
        assert classify_sim(True, "0x", fam)[0] == "unclear"


def test_whitelist_is_denied():
    from liq_scan import classify_sim
    assert classify_sim(False, "execution reverted: not liquidation whitelist", "morpho")[0] == "denied"
    assert classify_sim(False, "execution reverted: position is healthy", "morpho")[0] == "open"
