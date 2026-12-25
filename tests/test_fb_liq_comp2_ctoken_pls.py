"""bots/fb_liq_comp2_ctoken_pls のテスト。前半はネットワークなし（本物の状態で読んだ数字）。後半は anvil の偽の市場で、本番用の契約を本当に動かす。"""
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

UNIT = "fb_liq_comp2_ctoken_pls"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
RATE_DEBT, RATE_COLL, SEIZE = 956650337259441420423315911, 200862290797002385039056829, 2923461000000     # 12-25 ブロック 28395380 で読んだ値
GAS_PRICE = 509_969 * 10 ** 9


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
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/pls" and "8545/live" not in src
    assert ai_live.static_check((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "run") == []
    y = (UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8")
    assert f"args_pls: [{u.PAIR}, {u.CDAI}, {u.CETH}, {u.WPLS}, {u.VAULT}]" in y and "entry: run" in y      # constructor の並びと同じ
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "chain: pls", u.EARNERS[0]):
        assert key in man


# ---------- 計算と 1 回の流れ ----------
def state_of(u, r0, r1, **kw):
    s = {"head": 28_394_000, "r0": r0, "r1": r1, "rate": RATE_DEBT, "value": u.seize_value(RATE_DEBT, RATE_COLL, SEIZE), "dai": 16_292_898 * E18, "usd": 5.09e-6,
         "ceth_cash": 5 * 10 ** 27, "short": 1, "coll": 1_320_080_000 * E18, "debt": 2_483_865_109_748 * E18}
    return {**s, **kw}


R0 = 338_000_000_000_000_000_000        # 差が 約 23% のときの池（掛け算は 12-25 の値と同じ）
R1 = 300815690992821299509 * 168100106125526080422020030 // R0


def test_value_matches_the_note(u):
    assert u.seize_value(RATE_DEBT, RATE_COLL, SEIZE) * 1e8 / 1e18 == pytest.approx(5.618e-5, rel=1e-3)     # 調査役が読んだ「清算で戻る額 0.00005618」


def test_plan_is_the_best_size(u):
    s = state_of(u, R0, R1)

    def net(q):
        return q * s["value"] - u.pay_for(R0, R1, q) - u.GAS_LOOP * GAS_PRICE * q * (s["rate"] / E18) / s["dai"]
    q = u.plan(s, GAS_PRICE, cap=False)[0]
    assert net(q) > max(net(int(q * 0.97)), net(int(q * 1.03))) > 0
    buy, per, loops, _, gas = u.plan(s, GAS_PRICE)
    assert buy < q and loops == u.MAX_LOOPS and per == s["dai"] and gas == u.GAS_FIXED + u.GAS_LOOP * loops


def test_plan_limits(u):
    s = state_of(u, R0, R1)
    assert u.plan(state_of(u, 300815690992821299509, 168100106125526080422020030), GAS_PRICE) is None      # 12-25 の閉じた池
    assert u.plan({**s, "dai": 0}, GAS_PRICE) is None
    assert u.plan({**s, "coll": 1000 * E18}, GAS_PRICE)[0] * s["value"] <= 950 * E18                       # 担保より多くは取らない
    assert u.plan({**s, "ceth_cash": 1000 * E18}, GAS_PRICE)[0] * s["value"] <= 950 * E18
    assert u.plan({**s, "debt": 10 ** 24}, GAS_PRICE)[0] * RATE_DEBT / E18 <= 0.45 * 10 ** 24


class Fake:
    def __init__(self, u, s):
        self.u, self.s, self.sims, self.logs, self.err, self.log_err = u, s, [], [], None, False

    def rpc(self, method, params, timeout=0):
        u, s = self.u, self.s
        if method == "eth_gasPrice":
            return hex(GAS_PRICE)
        if method == "eth_getLogs":
            if self.log_err:
                raise RuntimeError("logs")
            a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [x for x in self.logs if a <= int(x["blockNumber"], 16) <= b]
        assert method == "eth_call"
        if params[0]["to"] == u.DRY_ADDR:
            assert params[2] == {u.DRY_ADDR: {"code": u.RUNTIME}} and params[0]["from"] == u.DRY_OWNER
            who, buy, per, cap, low = decode(["address"] + ["uint256"] * 4, bytes.fromhex(params[0]["data"][10:]))
            self.sims.append((buy, per, cap))
            if self.err:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": self.err})
            return "0x" + f"{int(buy * s['value']) - u.pay_for(s['r0'], s['r1'], buy):064x}"
        w = [[s["head"]], [s["r0"], s["r1"], 1], [int(u.CDAI, 16)], [int(u.WPLS, 16)], [s["rate"]], [RATE_COLL], [0, SEIZE], [s["dai"]],
             [10 ** 24, int(s["usd"] * 10 ** 24), 1], [s["ceth_cash"]], [0, 0, s["short"]], [s["coll"] * E18 // RATE_COLL], [s["debt"]]]
        return "0x" + encode(["(bool,bytes)[]"], [[(True, b"".join(x.to_bytes(32, "big") for x in r)) for r in w]]).hex()

    def take(self, block, tx, n):
        d = encode(["address", "address", "uint256", "address", "uint256"], [self.u.EARNERS[0], self.u.BORROWERS[0], 16 * 10 ** 24, self.u.CETH, 1])
        self.logs += [{"transactionHash": tx, "blockNumber": hex(block), "data": "0x" + d.hex()}] * n


@pytest.fixture()
def fake(u, monkeypatch):
    f = Fake(u, state_of(u, R0, R1))
    monkeypatch.setattr(u, "rpc", f.rpc)
    return f


def test_open_gap_makes_one_intent(u, fake):
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == r["positive"] == 1 and r["est_net_usd"] > 0.3 and r["gap_pct"] > 20
    who, buy, per, cap, low = decode(["address"] + ["uint256"] * 4, bytes.fromhex(r["intents"][0]["data"][10:]))
    assert who == u.BORROWERS[0] and (buy, per) == fake.sims[0][:2]
    assert u.pay_for(R0, R1, buy) < cap <= u.pay_for(R0, R1, buy) * 1.0021
    assert low >= 1.5 * r["best"]["gas"] * GAS_PRICE
    r2 = u.step(st)                                       # 同じ状態では出し直さない・数え直さない
    assert "intents" not in r2 and r2["sim_positive_step"] == 0 and r2["sim_positive_now"] == 1
    fake.s["r1"] = fake.s["r1"] * 101 // 100              # 池が動いたら、次の 1 本
    assert len(u.step(st)["intents"]) == 1


def test_closed_gap_and_race(u, fake):
    st = {}
    fake.take(28_393_000, "0x01", 3)                      # 見始める前 → unknown
    u.step(st)
    fake.s.update(head=28_394_003, r0=300815690992821299509, r1=168100106125526080422020030)
    fake.take(28_394_002, "0x02", 14)                     # 先に出していた → won
    r = u.step(st)
    assert "intents" not in r and r["gap_all_usd"] == 0 and r["fail_kind"] == {"no_opportunity": 1}
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 1} and r["takes"][-1]["loops"] == 14 and r["open_since"] is None
    fake.s["head"] = 28_394_006
    fake.take(28_394_004, "0x03", 1)                      # 閉じて見えていたのに取られた → lost
    assert u.step(st)["race_cum"]["lost_race"] == 1


def test_lagging_log_provider_is_not_an_error(u, fake, monkeypatch):
    """12-25 17:55（paper-judge）：成績表で 40 回のうち 14 回が「invalid block range params」。3 つ手前まで読み直し、開いた印は残りを数えるまで消さない。"""
    st, real = {}, fake.rpc
    u.step(st)
    fake.s.update(head=28_394_010, r0=300815690992821299509, r1=168100106125526080422020030)
    fake.take(28_394_009, "0x02", 14)

    def lag(method, params, timeout=0):
        if method == "eth_getLogs" and int(params[0]["toBlock"], 16) > 28_394_007:
            raise u.RpcError({"code": -32000, "message": "invalid block range params"})
        return real(method, params, timeout)
    monkeypatch.setattr(u, "rpc", lag)
    r = u.step(st)
    assert r["errors"] == 0 and r["race_cum"]["won_race"] == 0 and r["open_since"] and st["fwd"] == 28_394_008
    monkeypatch.setattr(u, "rpc", real)
    fake.s["head"] = 28_394_013
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["open_since"] is None


def test_no_send_when_unsure(u, fake):
    fake.err = "0x" + u.cd("TooDear(uint256,uint256)", 2, 1).hex()
    r = u.step({})
    assert "intents" not in r and r["fail_kind"].get("race_lost") == 1 and r["positive"] == 0
    fake.err = None
    fake.s["usd"] = 0.0                                    # ドルの値段が読めない
    assert "intents" not in u.step({})
    fake.s.update(usd=5e-6, short=0)                       # 不足でない
    assert "intents" not in u.step({})
    fake.s["short"], fake.log_err = 1, True                # 相手の記録が読めなくても依頼は残る
    r = u.step({})
    assert len(r["intents"]) == 1 and r["errors"] == 1


def test_min_profit(u):
    assert u.min_profit_for(100, 100) is None and u.min_profit_for(1000, 100) == 500 and u.min_profit_for(200, 100) == 151


# ---------- 契約 ----------
class Evm:
    def __init__(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{s.getsockname()[1]}"
        s.close()
        self.p = subprocess.Popen([ANVIL, "--port", self.url.split(":")[-1], "--silent", "--balance", "100000000000"])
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
        h = self("eth_sendTransaction", [{"from": frm or self.me, **({"to": to} if to else {}), "data": data, "value": hex(value), "gas": hex(8_000_000)}])
        for _ in range(200):
            r = self("eth_getTransactionReceipt", [h])
            if r:
                break
            time.sleep(0.05)
        return r["contractAddress"] if not to else int(r["status"], 16)


@pytest.fixture(scope="module")
def evm():
    e = Evm()
    yield e
    e.p.kill()


PER = 10 ** 24                                             # 1 周に借りる DAI
BUY = 35 * 10 ** 14                                        # 引き出せる DAI は 約 3.35 × 10^24 ＝ 4 周


@pytest.fixture()
def world(u, evm):
    m, c = build(UNITDIR / "contracts" / "test" / "Mocks.sol"), build(UNITDIR / "live" / "Contract.sol")
    new = lambda n, ty=(), a=(), v=0: evm.send(None, "0x" + m[n] + encode(list(ty), list(a)).hex(), v)
    w = {"dai": new("MockERC20"), "wn": new("MockWNative"), "ceth": new("MockCNative", v=10_000_000 * E18), "vault": new("MockVault")}
    w["cdai"] = new("MockCDebt", ("address", "address", "uint256"), (w["dai"], w["ceth"], 29_234 * 10 ** 8))
    w["pair"] = new("MockPair", ("address", "address"), (w["cdai"], w["wn"]))
    w["bot"] = evm.send(None, "0x" + c["CTokenRoundTrip"] + encode(["address"] * 6, [evm.me, w["pair"], w["cdai"], w["ceth"], w["wn"], w["vault"]]).hex())
    evm.send(w["dai"], "0x" + u.cd("mint(address,uint256)", w["vault"], PER).hex())
    evm.send(w["cdai"], "0x" + u.cd("mint(address,uint256)", w["pair"], 10 ** 18).hex())        # 1 枚の値打ち 約 5.6e-13 に対して 4.5e-13 の池
    evm.send(w["wn"], "0x" + u.cd("deposit()").hex(), 450_000 * E18)
    evm.send(w["wn"], "0x" + u.cd("transfer(address,uint256)", w["pair"], 450_000 * E18).hex())
    evm.send(w["pair"], "0x" + u.cd("sync()").hex())
    return w


def view(evm, u, to, sig, *a):
    return int(evm("eth_call", [{"to": to, "data": "0x" + u.cd(sig, *a).hex()}, "latest"]), 16)


def run(u, who, buy=BUY, per=PER, cap=2 ** 200, low=1):
    return "0x" + u.cd(u.RUN, who, buy, per, cap, low).hex()


@need_evm
def test_profit_goes_to_owner_and_nothing_is_left(u, evm, world):
    w = world
    pay = u.pay_for(10 ** 18, 450_000 * E18, BUY)
    value = BUY * u.seize_value(RATE_DEBT, 2 * 10 ** 26, 29_234 * 10 ** 8)
    b0 = view(evm, u, w["wn"], "balanceOf(address)", evm.me)
    assert evm.send(w["bot"], run(u, evm.other, cap=pay)) == 1            # 上限ちょうどでも通る＝契約と unit.py の式が同じ
    got = view(evm, u, w["wn"], "balanceOf(address)", evm.me) - b0
    assert got == pytest.approx(value - pay, rel=1e-6) and got > 0
    assert view(evm, u, w["cdai"], "loops()") == 4
    for t in ("dai", "wn", "ceth", "cdai"):
        assert view(evm, u, w[t], "balanceOf(address)", w["bot"]) == 0, t
    assert int(evm("eth_getBalance", [w["bot"], "latest"]), 16) == 0
    assert view(evm, u, w["dai"], "balanceOf(address)", w["vault"]) >= PER
    assert view(evm, u, w["dai"], "allowance(address,address)", w["bot"], w["cdai"]) == 0


@need_evm
def test_reverts(u, evm, world):
    w = world

    def reason(data, frm=None, to=None):
        with pytest.raises(RuntimeError) as e:
            evm("eth_call", [{"from": frm or evm.me, "to": to or w["bot"], "data": data}, "latest"])
        return str(e.value)

    def err(sig):
        return "0x" + u.kec(sig.encode())[:4].hex()
    assert err("NotOwner()") in reason(run(u, evm.other), frm=evm.other)
    assert err("TooDear(uint256,uint256)") in reason(run(u, evm.other, cap=u.pay_for(10 ** 18, 450_000 * E18, BUY) - 1))
    assert err("NoProfit(uint256,uint256)") in reason(run(u, evm.other, low=10 ** 24))
    assert err("NoProfit(uint256,uint256)") in reason(run(u, evm.other, low=0))
    assert err("NoProfit(uint256,uint256)") in reason(run(u, evm.other, buy=3 * 10 ** 17))      # 買いすぎて払いが受け取りを超える
    assert err("BadCaller()") in reason("0x" + u.cd("uniswapV2Call(address,uint256,uint256,bytes)", w["bot"], 1, 0, b"").hex())
    d = u.kec(b"receiveFlashLoan(address[],uint256[],uint256[],bytes)")[:4] + encode(["address[]", "uint256[]", "uint256[]", "bytes"], [[w["dai"]], [1], [0], encode(["address"], [evm.other])])
    assert err("BadCaller()") in reason("0x" + d.hex())
    assert err("BadCaller()") in reason("0x" + d.hex(), frm=w["vault"])                          # 自分が始めていないときの貸し手
    for codes in ((3, 0), (0, 14)):                                                             # 番号で失敗を返す形
        evm.send(w["cdai"], "0x" + u.cd("setCodes(uint256,uint256)", *codes).hex())
        assert err("StepFailed(uint256,uint256)") in reason(run(u, evm.other))


@need_evm
def test_embedded_runtime_is_the_source(u, evm):
    evm("anvil_setCode", [u.CDAI, "0x73" + u.DAI[2:] + "5f5260205ff3"])                         # underlying() に DAI を返すだけ
    a = evm.send(None, "0x" + build(UNITDIR / "live" / "Contract.sol")["CTokenRoundTrip"]
                 + encode(["address"] * 6, [u.DRY_OWNER, u.PAIR, u.CDAI, u.CETH, u.WPLS, u.VAULT]).hex())
    assert evm("eth_getCode", [a, "latest"])[:-106] == u.RUNTIME[:-106]      # 末尾の 53 バイトはソースの置き場所で変わる印（命令ではない）
