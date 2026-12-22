"""bots/fb_liq_moola_celo：Celo の Moola の清算の paper（12-22 オーナー依頼）。後半は anvil でバイトコードそのものを動かす。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "bots/fb_liq_moola_celo"
E18 = 10 ** 18


def load():
    s = importlib.util.spec_from_file_location("moola_unit", D / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


u = load()
tool = lambda n: next((str(p) for p in (Path("/opt/tools") / n, Path.home() / ".foundry/bin" / n) if p.exists()), None) or shutil.which(n)  # noqa: E731
ANVIL, SOLC = tool("anvil"), tool("solc")


def solc(path):
    o = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(o)["contracts"].items()}


def test_gate_and_paper_only():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (D / "unit.py").read_text(encoding="utf-8")
    man = (D / "manifest.yaml").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.NAME == D.name and u.RELAY.endswith("/paper/celo")
    assert u.EARNER in man and u.EVIDENCE_TX in man and u.POOL in man
    assert not (D / "live").exists()                       # paper だけ：自動で本番に出る対象にしない
    sol = (D / "contracts/Contract.sol").read_text(encoding="utf-8")
    assert ai_live.static_check(sol, "liquidateAfterRelay") == []


def test_celo_priced_oracle():
    base, native = u.base_and_native({u.USDM: int(22.4547 * E18), u.WNATIVE: E18}, E18)     # 12-22 の実際の値
    assert abs(base - 0.044534) < 1e-5 and native == pytest.approx(base)
    assert u.value_usd(100 * E18, 18, int(22.4547 * E18), E18, base) == pytest.approx(100)


def run_update(monkeypatch, gap, armed, net, taken):
    B = 1_000_000
    st = {"fwd": B + 5, "feed_last": B - gap}
    monkeypatch.setattr(u, "feed_updates", lambda s, r: [(B, 4469000, 1)])
    monkeypatch.setattr(u, "unhealthy", lambda s, limit=1.0: [("0xaa", 1, 1)] if armed else [])
    monkeypatch.setattr(u, "at_update", lambda *a: [{"user": "0xaa", "net_usd": net}])
    r = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    u.timing(st, [{"block": B, "user": "0xaa"}] if taken else [], B + 5, 0.0, r)
    return r


def test_update_timing_is_kept_out_of_the_verified_profit(monkeypatch):
    r = run_update(monkeypatch, 270, True, 126.5, taken=False)
    assert r["est_net_usd"] == 0 and r["sim_positive_step"] == 0 and r["positive"] == 0 and r["timing"]["free_usd"] == 126.5 and r["timing"]["spray_usd"] > 0
    r = run_update(monkeypatch, 270, True, 126.5, taken=True)              # 同じブロックで他人が取った → 利益に数えない
    assert r["est_net_usd"] == 0 and r["sim_positive_step"] == 0 and r["timing"]["contested_usd"] == 126.5
    for gap, armed in ((150, True), (270, False)):                         # 時刻が外れた・準備できていなかった
        r = run_update(monkeypatch, gap, armed, 126.5, taken=False)
        assert r["est_net_usd"] == 0 and r["timing"]["ready"] == 0 and r["timing"]["liquidatable"] == 1


def test_reads_go_to_the_block_before_and_come_back():
    with u.at(16, {"0x1": {}}):
        assert u.AT == {"block": "0x10", "ov": {"0x1": {}}}
    assert u.AT == {"block": "latest", "ov": {}}


def test_curve_pool_is_used_as_second_hop(monkeypatch):
    ad = lambda a: encode(["address"], [a])  # noqa: E731

    def mc(calls):
        out = []
        for to, d in calls:
            if to == u.EVIDENCE_POOLS[0]:
                out.append((True, {u.S_FACTORY: ad("0x" + "fa" * 20), u.S_TOKEN0: ad(u.WNATIVE), u.S_TOKEN1: ad(u.USDT), u.S_FEE: encode(["uint256"], [100])}[d[:4]]))
            else:
                out.append((False, b""))
        return out
    monkeypatch.setattr(u, "multicall", mc)
    r = u.find_routes(u.WNATIVE, u.USDM, u.load_venues({}, 1.0))
    assert [[u.EVIDENCE_POOLS[0], 0, u.USDT], [next(iter(u.CURVE_POOLS)), 5, u.USDM]] in r


def test_rpc_down_keeps_required_keys(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["sim_positive_step"] == 0 and r["fail_kind"] == {"rpc_denied": 1}


@pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
def test_bytecode_swaps_through_curve_and_reverts_when_short(monkeypatch):
    art = solc(D / "contracts/Contract.sol")["AaveForkLiquidator"]
    assert "0x" + art["bin-runtime"] == u.RUNTIME
    m = solc(D / "contracts/test/Mocks.sol")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"

    def rpc(method, params, timeout=20):
        j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout).json()
        if "error" in j:
            raise u.RpcError(j["error"])
        return j["result"]
    try:
        for _ in range(100):
            try:
                me = rpc("eth_accounts", [])[0]
                break
            except requests.ConnectionError:
                time.sleep(0.1)

        def tx(data, to=None):
            r = None
            h = rpc("eth_sendTransaction", [{"from": me, "data": data, "gas": hex(8_000_000), **({"to": to} if to else {})}])
            while r is None:
                r = rpc("eth_getTransactionReceipt", [h])
            assert r["status"] == "0x1"
            return r["contractAddress"]
        new = lambda n, t=(), v=(): tx("0x" + m[n]["bin"] + encode(list(t), list(v)).hex())  # noqa: E731
        do = lambda to, sig, t, v: tx("0x" + (u.sel(sig) + encode(t, v)).hex(), to)  # noqa: E731
        coll, debt, atok, vtok = (new("Token", ("uint8",), (18,)) for _ in range(4))
        curve, pool = new("MockCurvePool", ("address", "address", "uint256"), (coll, debt, 10)), new("MockPool")
        for t, to in ((debt, curve), (debt, pool), (coll, pool)):
            do(t, "mint(address,uint256)", ["address", "uint256"], [to, 1000 * E18])
        do(vtok, "mint(address,uint256)", ["address", "uint256"], [me, 500 * E18])
        for t in (coll, debt):
            do(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [t, 10 ** 8, atok, vtok])
        do(pool, "setUnhealthy(address,bool)", ["address", "bool"], [me, True])
        monkeypatch.setattr(u, "rpc", rpc)
        monkeypatch.setattr(u, "POOL", pool)
        monkeypatch.setattr(u, "AAVE", pool)
        rpc("anvil_setCode", [u.FEED, u.feed_stub(4469000, 1000)[u.FEED_AGG]["code"]])
        rpc("anvil_setCode", [u.RELAYER, "0x60006000fd"])          # relay() が失敗しても清算に進む
        go = lambda amt, mp=0: decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(3, coll, debt, me, amt, [[curve, 5, debt]], mp), frm=u.DRY_OWNER, override=u.dry_override()))[0]  # noqa: E731
        got = go(100 * E18)
        assert got == 110 * E18 * 9990 // 10000 - 100 * E18 - 100 * E18 * 5 // 10000          # 担保 1.1 倍 − Curve 0.1% − 貸し手 0.05%
        with pytest.raises(u.RpcError) as e:
            go(100 * E18, got + 1)
        assert u.classify_revert(e.value) == ("sim_negative", "NotEnoughProfit")
        with pytest.raises(u.RpcError) as e:                       # 更新がまだなら先頭で取り消す
            u.call(u.DRY_ADDR, u.liq_data(3, coll, debt, me, 100 * E18, [[curve, 5, debt]], 0, 1001), frm=u.DRY_OWNER, override=u.dry_override())
        assert u.classify_revert(e.value)[1] == "NotUpdatedYet"
    finally:
        p.terminate()
        p.wait()
