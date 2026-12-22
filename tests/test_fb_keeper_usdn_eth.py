"""bots/fb_keeper_usdn_eth のテスト。前半はネットワークなし。後半は anvil に偽の本体・ルーター・トークン（contracts/test/Mocks.sol）と身代わりの Pyth を置き、
本物の契約で、報酬・下限・取り消しを確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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

UNIT = "fb_keeper_usdn_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
E18 = 10 ** 18
BY = "0x7cb812e80a1c9ece5abb40fbf963a26003e8fbfa"


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


@pytest.fixture
def u():
    s = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


class Chain:
    """割れる値段 1790 ドル。ETH の値段を動かす。報酬は、割れた所で 0.01 WETH、1% 深いごとに +0.01。"""

    def __init__(self, u):
        self.u, self.head, self.eth, self.gas_price, self.logs, self.revert, self.down = u, 1000, 1500.0, 10 ** 9, [], None, False
        self.now = 1e6
        u.rpc = self.rpc
        u.time = self

    def time(self):
        return self.now

    def rpc(self, method, params, timeout=0):
        u = self.u
        if self.down:
            raise requests.ConnectionError("refused")
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [x for x in self.logs if lo <= int(x["blockNumber"], 16) <= hi]
        d = bytes.fromhex(params[0]["data"][2:])
        if d[:4] == u.S_TOP:
            return "0x" + encode(["int24"], [-73200]).hex()
        if d[:4] == u.S_AGG:
            calls = decode(["(address,bool,bytes)[]"], d[4:])[0]
            assert calls[0][2] == u.S_TICK_PRICE + encode(["int24"], [-73200])
            sqrt = int((1e12 / self.eth) ** 0.5 * 2 ** 96)
            return "0x" + encode(["(bool,bytes)[]"], [[(True, encode(["uint256"], [x])) for x in (1790 * E18, 125 * 10 ** 16, sqrt)]]).hex()
        assert d[:4] == u.S_RUN and params[0]["to"] == u.DRY_ADDR
        if self.revert:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": self.revert})
        if method == "eth_estimateGas":
            return hex(800_000)
        eth = int(params[2][u.PYTH]["stateDiff"][u.word(0)], 16) / 1e8
        return hex(int((0.01 + max(0, 1 - eth * 1.25 / 1790)) * E18))

    def take(self, b, tx="0xaa"):
        self.logs.append({"blockNumber": hex(b), "transactionHash": tx, "topics": [self.u.T_REWARD, "0x" + BY[2:].rjust(64, "0")], "data": hex(5 * 10 ** 15)})


def test_far(u):
    c = Chain(u)
    r = u.step({})
    assert (r["opportunities"], r["positive"], r["errors"]) == (0, 0, 0) and r["drop_pct"] == pytest.approx(4.533, abs=0.01) and c.head == r["head"]


def test_open_counts_smaller_estimate_once(u):
    c, st = Chain(u), {}
    u.step(st)
    c.eth = 1790 / 1.25 * 0.95                                           # 5% 深く割れた
    c.head += 3
    r = u.step(st)
    o = r["open"]
    assert o["weth_market"] == pytest.approx(0.06, abs=1e-3) and o["weth_at_line"] == pytest.approx(0.011, abs=1e-3)
    want = (0.011 - 800_000 * (10 ** 9 + u.TIP) / 1e18) * c.eth
    assert (r["opportunities"], r["positive"]) == (1, 1) and r["est_net_usd"] == pytest.approx(want, rel=1e-2)
    c.head += 3
    r = u.step(st)
    assert (r["opportunities"], r["positive"], r["est_net_usd"]) == (0, 0, 0)
    c.take(1008)
    c.head = 1009
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1} and r["last_takes"][0]["by"] == BY and r["last_takes"][0]["our_net_usd"] == pytest.approx(want, rel=1e-2)
    assert "intents" not in r                                             # 身代わりの値段なので依頼は出さない


def test_taken_before_we_saw(u):
    c, st = Chain(u), {}
    u.step(st)
    c.take(1001)
    c.head = 1003
    r = u.step(st)
    assert r["race_cum"] == {"lost_race": 1} and r["fail_kind"]["race_lost"] == 1


def test_high_gas_is_not_positive(u):
    c = Chain(u)
    c.eth, c.gas_price = 1400, 170 * 10 ** 9
    r = u.step({})
    assert r["positive"] == 0 and r["fail_kind"] == {"sim_negative": 1}


def test_reverts_and_rpc_down(u):
    c = Chain(u)
    c.eth, c.revert = 1400, next(k for k, v in u.REVERT_KIND.items() if v[1] == "NoReward")
    r = u.step({})
    assert r["positive"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and r["open"]["why"] == "NoReward"
    c.revert = "0xe69ffece"
    assert u.step({})["fail_kind"] == {"sim_revert_protocol": 1}
    c.down = True
    r = u.step({})
    assert r["errors"] == 1 and json.dumps(r)


def test_long_stop_says_skipped(u):
    c, st = Chain(u), {}
    u.step(st)
    c.head += 5000
    assert u.step(st)["skipped_blocks"] == 5000 - u.MAX_LOG_RANGE - 1


def test_paper_only():
    from agents_ds.builder import check_code
    t = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(t) == [] and "8545/live" not in t and not (UNITDIR / "live").exists()


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@need_evm
def test_embedded_code_matches_source(u):
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "contracts" / "Contract.sol")["UsdnLiquidator"]["bin-runtime"])
    assert cut(u.FAKE_PYTH[2:]) == cut(solc_json(UNITDIR / "contracts" / "FakePyth.sol")["FakePyth"]["bin-runtime"])


@need_evm
def test_contract_on_anvil(u):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(UNITDIR / "contracts" / "Contract.sol"), **solc_json(UNITDIR / "contracts" / "FakePyth.sol")}
        admin, other = _rpc(url, "eth_accounts", [])[:2]
        from Crypto.Hash import keccak

        def sel(x):
            h = keccak.new(digest_bits=256)
            h.update(x.encode())
            return h.digest()[:4]

        def send(to, data, frm=admin):
            tx = {"from": frm, "data": "0x" + data.hex(), "gas": hex(5_000_000)}
            h = _rpc(url, "eth_sendTransaction", [dict(tx, to=to) if to else tx])
            for _ in range(300):
                r = _rpc(url, "eth_getTransactionReceipt", [h])
                if r:
                    return r
                time.sleep(0.02)
            raise TimeoutError

        def deploy(name, *args):
            r = send(None, bytes.fromhex(arts[name]["bin"]) + encode(["address"] * len(args), list(args)))
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        bal = lambda t, w: int(_rpc(url, "eth_call", [{"to": t, "data": "0x" + (sel("balanceOf(address)") + encode(["address"], [w])).hex()}, "latest"]), 16)  # noqa: E731
        ws, weth, pyth, router = deploy("Token"), deploy("Token"), deploy("FakePyth"), deploy("MockRouter")
        usdn = deploy("MockUsdn", ws, pyth)
        bot = deploy("UsdnLiquidator", admin, usdn, ws, weth, router)
        for t, w in ((ws, usdn), (weth, router)):
            send(t, sel("mint(address,uint256)") + encode(["address", "uint256"], [w, 100 * E18]))
        price = lambda x: _rpc(url, "anvil_setStorageAt", [pyth, u.word(0), u.word(int(x * 1e8))])  # noqa: E731
        put = lambda r: send(usdn, sel("set(int64,uint256)") + encode(["int64", "uint256"], [1400 * 10 ** 8, r]))  # noqa: E731
        run = lambda m, frm=admin: send(bot, bytes.fromhex(u.run_data(m)[2:]), frm)["status"]  # noqa: E731
        put(E18)
        price(1500)
        assert run(1) == "0x0" and bal(ws, usdn) == 100 * E18                 # 割れていない → 報酬なし → 取り消し
        price(1399)
        assert run(1, other) == "0x0"                                        # 持ち主だけ
        assert run(125 * E18 // 100 + 1) == "0x0" and bal(ws, usdn) == 100 * E18   # 下限に 1 足りない → 清算ごと取り消し
        assert run(125 * E18 // 100) == "0x1"
        assert bal(weth, admin) == 125 * E18 // 100 and bal(ws, bot) == bal(weth, bot) == 0   # 換金ずみ・契約に何も残らない
        assert run(1) == "0x0"                                               # 先に取られた後は取り消し
        # 単位の試算（state override）が、デプロイした契約と同じ額を出す
        put(2 * E18)
        for k, v in {"USDN": usdn, "WSTETH": ws, "WETH": weth, "ROUTER": router, "PYTH": pyth}.items():
            setattr(u, k, v)
        u.rpc = lambda m, a, timeout=0: _rpc(url, m, a)
        row = u.attempt_at(1399.0, 3 * 10 ** 9, "latest")
        assert row["weth"] == 2.5 and row["gas_guess"] == 0 and row["net_eth"] == pytest.approx(2.5 - row["gas"] * 3e-9, abs=1e-6)
        assert bal(ws, usdn) == 99 * E18                                     # 試算は何も動かさない
    finally:
        p.terminate()
