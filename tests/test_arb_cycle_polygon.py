"""live/bots/arb_cycle_polygon のテスト（ローカル EVM：偽の Aave・v3 プール・v2 ペア・Multicall3 を置いて試算を確かめる）。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]
BOTDIR = ROOT / "live" / "bots" / "arb_cycle_polygon"


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


spec = importlib.util.spec_from_file_location("arb_cycle_polygon_bot", BOTDIR / "bot.py")
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)
ANVIL, FORGE = tool("anvil"), tool("forge")
need_evm = pytest.mark.skipif(not (ANVIL and FORGE), reason="anvil/forge が無い")


def test_selector_override_routes():
    assert bot.S_EXEC == bot.sel("execute(address,uint256,(address,uint8,address)[],uint256)")
    o = bot.sim_override(bot.MULTICALL3)[bot.DRY_ADDR]
    assert o["code"] == bot.RUNTIME and len(o["stateDiff"]) == 2
    pools = {"WPOL": [("0x" + "01" * 20, 0, "uni_v3_500"), ("0x" + "02" * 20, 3, "quickswap_v2")], "WETH": []}
    r = bot.build_routes(pools)
    assert [x["name"] for x in r] == ["WPOL:uni_v3_500>quickswap_v2", "WPOL:quickswap_v2>uni_v3_500"]
    assert r[0]["hops"] == [("0x" + "01" * 20, 0, bot.WPOL), ("0x" + "02" * 20, 3, bot.USDC)]


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(100):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


def _art(name):
    return json.loads((BOTDIR / "contracts" / "out" / "CycleArb.t.sol" / f"{name}.json").read_text())


def _deploy(url, frm, name, types=(), args=()):
    code = _art(name)["bytecode"]["object"] + encode(list(types), list(args)).hex()
    return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "data": code, "gas": hex(8_000_000)}]))["contractAddress"]


def _tx(url, frm, to, sig, types, args):
    data = "0x" + (bot.sel(sig) + encode(types, args)).hex()
    assert _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(2_000_000)}]))["status"] == "0x1"


@need_evm
def test_scan_finds_profit_and_logs(monkeypatch, tmp_path):
    subprocess.run([FORGE, "build", "-q"], cwd=BOTDIR / "contracts", check=True)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--chain-id", "137", "--silent"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(50):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        admin = _rpc(url, "eth_accounts", [])[0]
        usdc = _deploy(url, admin, "Token", ["bool"], [False])
        wpol = _deploy(url, admin, "Token", ["bool"], [False])
        aave = _deploy(url, admin, "MockAave")
        _tx(url, admin, usdc, "mint(address,uint256)", ["address", "uint256"], [aave, 10 ** 30])
        clp = _deploy(url, admin, "MockCLPool", ["address", "address", "uint256", "uint256"], [usdc, wpol, 1, 1])
        for t in (usdc, wpol):
            _tx(url, admin, t, "mint(address,uint256)", ["address", "uint256"], [clp, 10 ** 30])
        pair = _deploy(url, admin, "MockPair", ["address", "address"], [usdc, wpol])
        _tx(url, admin, usdc, "mint(address,uint256)", ["address", "uint256"], [pair, 12 * 10 ** 9])   # 12,000 USDC
        _tx(url, admin, wpol, "mint(address,uint256)", ["address", "uint256"], [pair, 10 * 10 ** 9])   # 10,000 WPOL（6 桁扱い）
        _tx(url, admin, pair, "sync()", [], [])
        mc = _deploy(url, admin, "MiniMulticall")
        _rpc(url, "anvil_setCode", [bot.MULTICALL3, _rpc(url, "eth_getCode", [mc, "latest"])])
        monkeypatch.setattr(bot, "RELAY", url)
        monkeypatch.setattr(bot, "USDC", usdc)
        monkeypatch.setattr(bot, "AAVE_POOL", aave)
        monkeypatch.setattr(bot, "HERE", tmp_path)
        b = bot.Bot({}, bot.Ledger(tmp_path / "l.json"), None)
        b.pol_usd = 0.25
        b.routes = bot.build_routes({"WPOL": [(clp, 0, "uni_v3"), (pair, 3, "v2")]})
        monkeypatch.setattr(bot, "TOKENS", {"WPOL": wpol})
        b.routes = [{"name": r["name"], "hops": [(h[0], h[1], wpol if i == 0 else usdc) for i, h in enumerate(r["hops"])]}
                    for r in b.routes]
        b.scan(1)
        assert b.s["sim_ok"] >= 1 and b.s["sim_positive"] == 1
        ev = [json.loads(x) for x in (tmp_path / "dryrun.jsonl").read_text().splitlines()]
        assert ev[-1]["event"] == "dryrun" and ev[-1]["route"] == "WPOL:uni_v3>v2" and ev[-1]["net_usd"] > 1
        # 逆向き（v2 で買って v3 で売る）は返済できずリバート → 成功は片方向だけ
        assert b.s["sim_ok"] == len(bot.SIZES_USDC)
    finally:
        p.terminate()
