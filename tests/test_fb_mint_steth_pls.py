"""bots/fb_mint_steth_pls のテスト。前半はネットワークなし（12-25 に読んだ本物の入札の数字）。後半は anvil の偽の Lido・池で、契約を本当に動かす。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_mint_steth_pls"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
PER_BLOCK = 23_437_500_000_000_000_000


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


@pytest.fixture()
def u():
    s = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def build(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v["bin"] for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/pls" and "8545/live" not in src
    assert not (UNITDIR / "live").exists()                  # 1 件 0.05 ドル未満の市場には live/ を付けない（12-23 オーナー決定）
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "chain: pls", u.EARNERS[0]):
        assert key in man


# ---------- 数え方（ブロック 28395217〜28395258 の本物の入札） ----------
def row(bids, txs=100, base=503_525_414_714_698):
    return {"b": 1, "base": base, "txs": txs, "mints": [{"bid": x, "from": "0x1", "to": "0x2", "n": 23.4} for x in bids]}


def test_outcome(u):
    assert [u.outcome(row([88.38]), k) for k in (10, 30)] == ["lose", "lose"]
    assert [u.outcome(row([8.46]), k) for k in (8.46, 9, 10)] == ["lose", "win", "win"]      # 同じ値段は負けと数える
    assert u.outcome(row([1.0]), 30) == "lose"                                              # 作り手が自分で入れた回
    assert u.outcome(row([1.1]), 10) == "win"
    assert u.outcome(row([], txs=0), 10) == "none" and u.outcome(row([]), 10) == "win"
    assert u.outcome(row([8.0, 125.6]), 30) == "lose"


def test_net_counts_gas_of_wins_and_losses(u):
    base = 503_525_414_714_698
    assert u.net_pls(row([7.7]), 10, 5446.5) == pytest.approx(5446.5 - 285_000 * 10 * base / 1e18)
    assert u.net_pls(row([88.0]), 10, 5446.5) == pytest.approx(-25_000 * 10 * base / 1e18)
    assert u.net_pls(row([], txs=0), 10, 5446.5) == 0
    rows = [[i, [[u.outcome(r, k), u.net_pls(r, k, 5446.5)] for k in u.BIDS]] for i, r in enumerate([row([7.7]), row([88.0]), row([1.0]), row([12.0])])]
    m = u.model(rows, 5e-6)
    assert (m["10"]["wins"], m["10"]["loses"], m["15"]["wins"], m["30"]["wins"]) == (1, 3, 2, 2)
    assert m["15"]["usd_day"] == pytest.approx(m["15"]["net_pls"] / 4 * 8640 * 5e-6, abs=0.01)
    assert u.model([], 5e-6)["10"]["usd_day"] is None


class Chain:
    def __init__(self, u):
        self.u, self.head, self.bids, self.room, self.override, self.order = u, 1000, {}, PER_BLOCK, True, None
        self.calls = []
        u.rpc = self.rpc

    def rpc(self, method, params, timeout=0):
        self.calls.append(method)
        u = self.u
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.LIDO and f["topics"] == [u.T_SUBMITTED]
            return [{"blockNumber": hex(b), "transactionHash": f"0x{b:x}", "data": "0x" + encode(["uint256", "address"], [PER_BLOCK, u.WPLS]).hex()}
                    for b in range(int(f["fromBlock"], 16), int(f["toBlock"], 16) + 1) if b in self.bids]
        if method == "eth_getBlockByNumber":
            return {"number": params[0], "baseFeePerGas": hex(5 * 10 ** 14), "transactions": ["0x1"] * 9}
        if method == "eth_getTransactionByHash":
            return {"from": "0xAA", "to": u.EARNERS[0], "gasPrice": hex(int(self.bids[int(params[0], 16)] * 5 * 10 ** 14))}
        assert method == "eth_call"
        d = bytes.fromhex(params[0]["data"][2:])
        if d[:4] in (u.S_TOKEN0, u.S_TOKEN1):
            t = self.order or (u.WPLS, u.LIDO)
            return "0x" + encode(["address"], [t[d[:4] == u.S_TOKEN1]]).hex()
        if d[:4] == u.S_RESERVES:
            return "0x" + encode(["uint112", "uint112", "uint32"], [10 ** 30, 5 * 10 ** 24, 1]).hex()
        assert d[:4] == u.S_MINT and int(params[3]["number"], 16) == int(params[1], 16) + 1      # 1 つ前の状態で、番号だけ進める
        assert params[2] == {u.DRY_ADDR: {"code": u.RUNTIME}}
        if not self.override:
            return "0x"
        if self.room == 0:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": u.E_NOROOM + "0" * 64})
        return hex(5446 * E18)[2:].rjust(64, "0").join(("0x", ""))


def test_step_counts_each_block_once(u):
    c, st = Chain(u), {}
    c.bids = {999: 7.7, 1000: 88.0, 1001: 1.0, 1002: 8.0}
    r = u.step(st)                                          # 999 まで
    assert (r["errors"], r["observed_blocks"], r["observed_model_wins"], r["race_cum"]) == (0, 1, 1, {"won_race": 1})
    assert r["est_net_usd"] == 0 and r["positive"] == 0 and r["opportunities"] == 0
    assert u.step(st)["fail_kind"] == {"no_opportunity": 1}
    c.head = 1003
    r = u.step(st)                                          # 1000〜1002
    assert r["observed_blocks"] == 3 and r["race_cum"] == {"won_race": 2, "lost_race": 2} and r["blocks"] == 4
    assert r["model"]["10"]["wins"] == 2 and r["pls_usd"] == pytest.approx(5e-6) and r["gross_pls"] == 5446
    assert r["earner_seen"] is True and r["top_minters"] == [("0xaa", 4)]
    json.dumps(st)


def test_far_behind_skips_and_says_so(u):
    c, st = Chain(u), {}
    u.step(st)
    c.head = 1100
    r = u.step(st)
    assert r["observed_blocks"] == u.MAX_BLOCKS and r["skipped_blocks"] == 100 - u.MAX_BLOCKS and st["fwd"] == 1099


def test_unreadable_is_error_not_a_win(u):
    c, st = Chain(u), {}
    c.override = False
    r = u.step(st)
    assert r["errors"] == 1 and r["observed_blocks"] == 0 and "fwd" not in st
    c.override, c.room = True, 0
    r = u.step(st)
    assert r["fail_kind"] == {"sim_negative": 1} and r["observed_blocks"] == 0
    c.order = (u.LIDO, u.WPLS)
    assert u.step({})["fail_kind"] == {"market_config_bad": 1}


# ---------- 契約 ----------
class Evm:
    def __init__(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{s.getsockname()[1]}"
        s.close()
        self.p = subprocess.Popen([ANVIL, "--port", self.url.split(":")[-1], "--silent"])
        for _ in range(100):
            try:
                self.me, self.other = self("eth_accounts", [])[:2]
                return
            except requests.exceptions.ConnectionError:
                time.sleep(0.1)
        raise RuntimeError("anvil が起きない")

    def __call__(self, m, p):
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
        if "error" in j:
            raise RuntimeError(json.dumps(j["error"]))
        return j["result"]

    def send(self, to, data, value=0, frm=None):
        h = self("eth_sendTransaction", [{"from": frm or self.me, **({"to": to} if to else {}), "data": data, "value": hex(value), "gas": hex(3_000_000)}])
        for _ in range(200):                                # 混んでいると、ブロックに入る前に聞いて空が返る
            r = self("eth_getTransactionReceipt", [h])
            if r:
                break
            time.sleep(0.05)
        return r["contractAddress"] if not to else (int(r["status"], 16), int(r["gasUsed"], 16))


@pytest.fixture(scope="module")
def evm():
    e = Evm()
    yield e
    e.p.kill()


def cd(u, sig, *a):
    t = sig[sig.index("(") + 1:-1]
    return "0x" + (u.sel(sig) + (encode(t.split(","), list(a)) if t else b"")).hex()


@pytest.fixture()
def world(u, evm):
    m, c = build(UNITDIR / "contracts" / "test" / "Mocks.sol"), build(UNITDIR / "contracts" / "MintSell.sol")
    wpls, lido = evm.send(None, "0x" + m["MockWPLS"]), evm.send(None, "0x" + m["MockLido"])
    pair = evm.send(None, "0x" + m["MockPair"] + encode(["address"] * 2, [wpls, lido]).hex())
    bot = evm.send(None, "0x" + c["MintSell"] + encode(["address"] * 4, [evm.me, lido, pair, wpls]).hex())
    evm.send(wpls, cd(u, "deposit()"), 2_340 * E18)
    evm.send(wpls, cd(u, "transfer(address,uint256)", pair, 2_340 * E18))
    evm.send(lido, cd(u, "seed(address,uint256)", pair, 100 * E18))      # 1 枚 23.4 PLS の浅い池
    evm.send(pair, cd(u, "sync()"))
    evm("anvil_mine", [hex(1)])
    return {"wpls": wpls, "lido": lido, "pair": pair, "bot": bot, "m": m}


def view(evm, u, to, sig, *a):
    return int(evm("eth_call", [{"to": to, "data": cd(u, sig, *a)}, "latest"]), 16)


SIG = "mintSell(uint256,uint256,uint256,uint256)"


@need_evm
def test_profit_goes_to_owner_and_nothing_is_left(u, evm, world):
    w = world
    b0 = view(evm, u, w["wpls"], "balanceOf(address)", evm.me)
    st, gas = evm.send(w["bot"], cd(u, SIG, E18, 24 * E18, 1, int(evm("eth_getBalance", [w["lido"], "latest"]), 16)))
    got = view(evm, u, w["wpls"], "balanceOf(address)", evm.me) - b0
    x = 24 * E18 * 997
    assert st == 1 and got == pytest.approx(x * 2_340 * E18 // (100 * E18 * 1000 + x) - 24 * E18, rel=1e-6) and gas < u.GAS_WIN
    assert view(evm, u, w["wpls"], "balanceOf(address)", w["bot"]) == 0 and view(evm, u, w["lido"], "sharesOf(address)", w["bot"]) == 0
    assert int(evm("eth_getBalance", [w["bot"], "latest"]), 16) == 0


@need_evm
def test_reverts(u, evm, world):
    w = world

    def reason(data, frm=None, to=None):
        with pytest.raises(RuntimeError) as e:
            evm("eth_call", [{"from": frm or evm.me, "to": to or w["bot"], "data": data}, "latest"])
        return str(e.value)
    assert u.sel("NoProfit(uint256,uint256)").hex() in reason(cd(u, SIG, E18, 24 * E18, 10 ** 30, 0))
    assert u.E_NOROOM[2:] in reason(cd(u, SIG, 10 ** 24, 10 ** 24, 1, 0))               # 枠が足りない（先に取られた）
    assert u.E_NOROOM[2:] in reason(cd(u, SIG, E18, 24 * E18, 0, 0))                    # 下限 0 は受けない
    assert u.sel("NotOwner()").hex() in reason(cd(u, SIG, E18, 24 * E18, 1, 0), frm=evm.other)
    assert u.sel("BadCaller()").hex() in reason(cd(u, "uniswapV2Call(address,uint256,uint256,bytes)", w["bot"], 1, 0, encode(["uint256"], [E18])))
    # 池を直接呼んで、宛先をこの契約にしても動かない
    assert u.sel("BadCaller()").hex() in reason(cd(u, "swap(uint256,uint256,address,bytes)", E18, 0, w["bot"], encode(["uint256"], [E18])), to=w["pair"])
    with pytest.raises(RuntimeError):
        evm("eth_call", [{"from": evm.me, "to": w["bot"], "value": hex(1), "data": "0x"}, "latest"])      # PLS は WPLS からしか受け取らない


@need_evm
def test_loser_stops_early_and_cheaply(u, evm, world):
    """先に発行されて Lido の残高が増えていたら、枠を読む前にやめる。負けた回に払うガスは GAS_LOSE 未満。"""
    w = world
    seen = int(evm("eth_getBalance", [w["lido"], "latest"]), 16)
    assert evm.send(w["lido"], cd(u, "submit(address)", evm.me), 5 * E18)[0] == 1            # だれかが先に取った
    st, gas = evm.send(w["bot"], cd(u, SIG, E18, 24 * E18, 1, seen or 1))
    assert st == 0 and gas < u.GAS_LOSE


@need_evm
def test_embedded_runtime_is_the_source(u, evm):
    a = evm.send(None, "0x" + build(UNITDIR / "contracts" / "MintSell.sol")["MintSell"] + encode(["address"] * 4, [u.DRY_OWNER, u.LIDO, u.PAIR, u.WPLS]).hex())
    assert evm("eth_getCode", [a, "latest"]) == u.RUNTIME
