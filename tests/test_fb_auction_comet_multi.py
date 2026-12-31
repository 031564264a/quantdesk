"""bots/fb_auction_comet_multi のテスト。前半はネットワークなし。後半は anvil に偽の Comet・貸し手・プールを置き、
単位（step）と契約の利益・返済・最低利益に届かないときの取り消しを、本物の取引で確かめる。"""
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

UNIT = "fb_auction_comet_multi"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.CHAINS.update(m.MOVED)      # 12-31 に fb_sweep_comet へ移した Base の分も、戻した時に動くように確かめておく
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    import yaml
    from agents_ds.builder import check_code
    from live.ai_live import CASH, NATIVE_CG, static_check
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    # 6 チェーンを同時に見るための 1 つだけ例外（fb_keeper_ripcord と同じ使い方）
    assert check_code(src) == ["使えない import: concurrent.futures"] and "8545/live" not in src and "8545/paper/" in src and "@@" not in src
    m = yaml.safe_load((UNITDIR / "manifest.yaml").read_text(encoding="utf-8"))
    y = yaml.safe_load((UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8"))
    assert m["name"] == UNIT == u.NAME and m["interval_sec"] == u.INTERVAL_SEC and m["guarantor"] == y["guarantor"] == "atomic_revert"
    assert y["entry"] == "buy" and y["contract"] == "CometBuyer" and set(y["chains"]) == set(u.CHAINS)
    for ch, cfg in u.CHAINS.items():
        args = ["0x%040x" % a if isinstance(a, int) else a.lower() for a in y[f"args_{ch}"]]
        assert args == [cfg["lender"], cfg["weth"]], ch
        assert {cfg["weth"], cfg["usdc"]} <= set(CASH[ch]), ch
        assert all(a == a.lower() for a in cfg["comets"]) and cfg["native_src"][0] in cfg["comets"]
    assert static_check((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "buy") == []
    assert set(u.CHAINS) - set(NATIVE_CG) <= {"ethereum", "base", "arbitrum", "optimism"}


def test_event_matches_the_chain():
    assert u.T_BUY == "0xf891b2a411b0e66a5f0a6ff1368670fefa287a13f541eb633a386a1a9cc7046b"      # 12-05 の本物のログ 1,201 件の印


def test_amounts_and_floor():
    lot = {"need": 50_000 * 10 ** 6, "usd": 50_000.0, "base_usd": 1.0, "scale": 10 ** 6}
    xs = u.amounts_of(lot)
    assert xs == sorted(xs, reverse=True) and xs[0] == lot["need"] and xs[-1] == 300 * 10 ** 6 and max(xs) <= lot["need"]
    assert u.amounts_of({**lot, "need": 100 * 10 ** 6, "usd": 100.0})[0] == 100 * 10 ** 6
    assert u.min_profit_floor(1000, 1.0, 0.1) == 500 and u.min_profit_floor(1000, 1.0, 0.5) == 751 and u.min_profit_floor(1000, 1.0, 5) == 1000


def test_send_cost_is_the_senders_formula(monkeypatch):
    """単位の見込みが、送る係（live/ai_live.py の fees → fit_fee → 費用）と同じ数になること。上限の写しが本物より高くないこと。"""
    import yaml
    from live import ai_live
    lim = yaml.safe_load((ROOT / "live" / "limits.yaml").read_text(encoding="utf-8"))
    assert u.TX_LIMIT_USD <= lim["x_per_tx_usd"]
    for ch in u.CHAINS:
        real = ai_live.chain_cap(lim, ch)
        assert (u.GAS_CAP_GWEI.get(ch) is None) == (real is None) and (real is None or u.GAS_CAP_GWEI[ch] <= real), ch
    for ch, base, tip, px in (("arbitrum", 1_137_000_000, 0, 1335.8), ("arbitrum", 1_700_000_000, 0, 1335.8), ("arbitrum", 20_000_000, 0, 1335.8),
                              ("base", 350_000_000, 1_000_000, 1335.8), ("polygon", 300 * 10 ** 9, 30 * 10 ** 9, 0.1), ("linea", 1_137_000_000, 10 ** 7, 1335.8)):
        cap = u.GAS_CAP_GWEI.get(ch)
        limits = {"max_gas_gwei": {} if cap is None else {ch: cap}}
        monkeypatch.setattr(ai_live, "rpc", lambda c, m, p: {"baseFeePerGas": hex(base)} if m == "eth_getBlockByNumber" else hex(tip))
        for est in (650_000, 900_000, 1_434_971):
            mf, t, top = ai_live.fees(ch, limits)
            gas = int(est * 1.2)
            if mf < top:
                mf = ai_live.fit_fee(mf, (mf - t) * 9 // 16 + t, gas, px, u.TX_LIMIT_USD * 0.999)
            assert u.send_cost(est, (base, tip, None if cap is None else int(cap * 1e9)), px) == pytest.approx(gas * mf / 1e18 * px, rel=1e-9), (ch, est)


def _choose(monkeypatch, base_gwei, gas, profits, fail=()):
    lot = {"comet": u.ZERO, "asset": u.ZERO, "scale": 10 ** 6, "base_usd": 1.0}
    got = [{"route": [[u.ZERO, 0, u.ZERO]] * h, "amount": x, "profit": int(p * 1e6)} for (x, h), p in profits.items()]
    size = {u.buy_data(lot, g["amount"], g["route"]): (g["amount"], len(g["route"])) for g in got}
    asked = []

    def gas_of(ch, data, block="latest"):
        asked.append(size[data])
        return (u.GAS_FALLBACK, "fallback") if size[data] in fail else (gas[size[data]], "estimate")
    monkeypatch.setattr(u, "gas_of", gas_of)
    monkeypatch.setattr(u, "confirm", lambda ch, data, block="latest": int(profits[size[data]] * 1e6))
    pick, profit = u.choose("x", lot, got, (int(base_gwei * 1e9), 0, 3 * 10 ** 9), 1335.8)
    return pick, profit, asked


def test_choose_the_best_that_fits_the_limit(monkeypatch):
    monkeypatch.setattr(u, "TX_LIMIT_USD", 2.0)
    # 12-05 の Arbitrum、ブロック 530253487 の本物の値（1 段）
    gas = {(100000, 1): 1434971, (70000, 1): 1157663, (50000, 1): 987398, (40000, 1): 939944, (30000, 1): 856315, (20000, 1): 784749, (10000, 1): 712249}
    usd = {(100000, 1): 2742.72, (70000, 1): 2299.4, (50000, 1): 1815.18, (40000, 1): 1520.57, (30000, 1): 1191.12, (20000, 1): 826.81, (10000, 1): 428.31}
    pick, profit, asked = _choose(monkeypatch, 0.02, gas, usd)                 # ふだんの基本料金：前と同じものを、見積もり 1 回で選ぶ
    assert (pick["amount"], pick["over"], asked) == (100000, False, [(100000, 1)]) and profit == 2742720000
    pick, profit, _ = _choose(monkeypatch, 1.137 / u.FEE_HEADROOM, gas, usd)
    assert (pick["amount"], pick["over"], profit) == (40000, False, 1520570000)
    assert _choose(monkeypatch, 1.137, gas, usd)[0]["amount"] == 20000            # 基本料金が 1.15 倍に上がっても収まるもの
    pick, _, _ = _choose(monkeypatch, 1.45, gas, usd)                          # 余りまでは無理でも、いまの値段なら収まるもの
    assert (pick["amount"], pick["over"]) == (10000, False)
    pick, profit, _ = _choose(monkeypatch, 2.0, gas, usd)                      # どれも収まらない：前と同じものを選び、印を付ける
    assert (pick["amount"], pick["over"], profit) == (100000, True, 2742720000)
    # 段の少ない道は、利益が少し小さくても収まれば選ばれる
    pick, _, _ = _choose(monkeypatch, 1.137, {(9, 3): 1_200_000, (9, 1): 700_000}, {(9, 3): 100, (9, 1): 90})
    assert len(pick["route"]) == 1 and not pick["over"]
    # 見積もりが読めないものは、収まるとは言わない。1 つも読めなければ前と同じもの
    assert _choose(monkeypatch, 1.137, gas, usd, fail={(20000, 1)})[0]["amount"] == 10000
    pick = _choose(monkeypatch, 1.137, gas, usd, fail=set(gas))[0]
    assert pick["amount"] == 100000 and pick["gas"][1] == "fallback" and not pick["over"]


def test_spread_keeps_both_ends():
    assert u.spread([1, 2, 3], 12) == [1, 2, 3] and u.spread(list(range(30)), 12)[0] == 0 and u.spread(list(range(30)), 12)[-1] == 29
    assert len(set(u.spread(list(range(30)), 12))) == 12


def test_routes_have_the_earners_paths(monkeypatch):
    monkeypatch.setattr(u, "direct_pools", lambda ch, a, b: [(a[:6] + b[2:6], 0), (a[:6] + b[2:6] + "x", 0)])
    c = u.CHAINS["optimism"]
    wst, usdt = c["pools"][0][2], "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58"
    r = u.find_routes("optimism", wst, usdt)
    assert [h[2] for h in r[2]] == [c["weth"], usdt] and [h[2] for h in r[-1]] == [c["weth"], c["usdc"], usdt] and len(r) <= u.MAX_ROUTES
    assert all(len(x) <= 2 and x[-1][2] == c["weth"] for x in u.find_routes("optimism", wst, c["weth"]))
    b = u.CHAINS["base"]                       # 12-05 の相手の売り場：cbETH は Curve で WETH に、tBTC は Curve で cbBTC にしてから USDC に
    r = u.find_routes("base", b["pools"][1][2], b["usdc"])
    assert any(x[0] == ["0xfac15a759d0f887bc7f5ab874491258cf6ec8ace", 5, b["pools"][1][3]] and x[-1][2] == b["usdc"] for x in r) and len(r) <= u.MAX_ROUTES
    assert u.find_routes("optimism", c["weth"], c["usdc"]) == [[[c["weth"][:6] + c["usdc"][2:6] + s, 0, c["usdc"]]] for s in ("", "x")]


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("down")))
    r = u.step({})
    assert all(k in r for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"))
    assert r["errors"] == len(u.CHAINS) and r["positive"] == 0 and "intents" not in r and "offers" not in r
    json.dumps(r)


def test_a_slow_chain_rests_and_does_not_slow_the_others(monkeypatch):
    seen = []

    def one(state, chain, t0, res):
        seen.append(chain)
        if chain == "polygon":                # 枠が無いという返事が遅い（本物は約 20 秒）
            u.time.sleep(0.15)
            raise u.RpcError({"message": "no capacity for lane paper"})
        if chain == "optimism":               # 遅いが読めた
            u.time.sleep(0.15)
            res["chains"][chain] = {"lots": 0}
        if chain == "base":                   # すぐ返った断り
            raise u.RpcError({"message": "no capacity for lane paper"})
    monkeypatch.setattr(u, "one_chain", one)
    monkeypatch.setattr(u, "SLOW_SEC", 0.1)
    st = {}
    assert u.step(st)["errors"] == 2 and sorted(seen) == sorted(u.CHAINS)
    seen.clear()
    r = u.step(st)
    assert sorted(seen) == sorted(set(u.CHAINS) - {"polygon"}) and r["chains"]["polygon"] == {"rest": True}       # 遅くても読めた所と、すぐ返った所は休ませない
    st["rest"]["polygon"] = 0
    seen.clear()
    u.step(st)
    assert "polygon" in seen


def test_warm_finds_routes_before_the_stock_appears(monkeypatch):
    m = {"comets": {"0xc1": {"base": "0xb", "assets": {"0xa1": {}, "0xa2": {}}}, "0xc2": {"base": "0xb", "assets": {"0xa1": {}}}}}
    asked = []
    monkeypatch.setattr(u, "find_routes", lambda ch, a, b: asked.append((a, b)) or [["r" + a]])
    st, lot = {}, {"asset": "0xa1", "base": "0xb"}
    assert u.warm(st, "x", m, 10 ** 9) == (1, 2)
    assert u.warm(st, "x", m, 10 ** 9 + 1) == (1, 2) and len(asked) == 1            # 続けては聞かない
    assert u.warm(st, "x", m, 10 ** 9 + 20) == (2, 2) and asked == [("0xa1", "0xb"), ("0xa2", "0xb")]
    assert u.warm(st, "x", m, 10 ** 9 + 60) == (2, 2) and len(asked) == 2            # 全部そろえば、古くなるまで聞かない
    assert u.routes_for(st, "x", lot, 10 ** 9 + 10 * u.ROUTES_TTL) == [["r0xa1"]] and len(asked) == 2      # 在庫があるときは古くてもすぐ使う
    monkeypatch.setattr(u, "find_routes", lambda *a: [])
    u.warm(st, "x", m, 10 ** 9 + 2 * u.ROUTES_TTL)
    assert st["routes"]["x|0xa1|0xb"]["r"] == [["r0xa1"]]                             # 読めなかった回に、前の道を消さない


def test_probe_stops_at_the_deadline(monkeypatch):
    monkeypatch.setattr(u, "call", lambda *a, **k: pytest.fail("時間切れの後に呼んだ"))
    rev, lot = [], {"comet": u.ZERO, "asset": u.ZERO}
    assert u.probe("base", lot, [([[u.ZERO, 0, u.ZERO]], 1)], rev, deadline=1) == [] and rev == [("budget_cut", "budget_cut")]


# ---------- anvil ----------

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


@pytest.fixture()
def env(monkeypatch):
    arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(UNITDIR / "live" / "Contract.sol")}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        admin, other = _rpc(url, "eth_accounts", [])[:2]

        def send(to, data, frm=admin, value=0):
            return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "data": data, "gas": hex(8_000_000), "value": hex(value), **({"to": to} if to else {})}]))

        def d(name, types=(), args=(), value=0):
            r = send(None, "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex(), value=value)
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, args=(), frm=admin):
            types = sig[sig.index("(") + 1:-1]
            return send(to, "0x" + (u.sel(sig) + encode(types.split(",") if types else [], list(args))).hex(), frm)

        usd, weth, lst = d("Token"), d("Token"), d("Token")
        comet, lender, mc = d("MockComet", ["address"], [usd]), d("MockLender"), d("MockMulticall")
        t(comet, "add(address,uint256)", [weth, 2000 * 10 ** 8])
        t(comet, "add(address,uint256)", [lst, 2400 * 10 ** 8])
        P = ["address", "address", "uint256", "uint256", "uint8"]
        deep = d("MockCLPool", P, [weth, usd, 1990 * 10 ** 6, 10 ** 24, 0])
        bad = d("MockCLPool", P, [weth, usd, 1000 * 10 ** 6, 10 ** 24, 0])
        shallow = d("MockCLPool", P, [weth, usd, 2000 * 10 ** 6, E18, 1])          # WETH 1 個までしか値が付かない（Algebra の呼び戻し）
        cake = d("MockCLPool", P, [weth, usd, 1980 * 10 ** 6, 10 ** 24, 2])
        part = d("MockCLPool", P, [weth, usd, 4000 * 10 ** 6, E18 // 2, 3])          # 半分だけ高く引き取り、残りは返す
        curve = d("MockCurveEth", ["address", "uint256"], [lst, 12 * E18 // 10], value=1000 * E18)
        for x in (lender, deep, bad, shallow, cake, part):
            t(usd, "mint(address,uint256)", [x, 10 ** 13])
        cfg = {"comets": (comet,), "lender": lender, "weth": weth, "usdc": usd, "native_src": (comet, weth), "v3": (), "cl": (), "alg": (), "pools": (),
               "l1_usd": 0.0, "min_usd": 5.0}
        monkeypatch.setattr(u, "RELAY", url + "?chain=")      # 手元のチェーンは道の名前を受けないので、後ろに付くだけの形にする
        monkeypatch.setattr(u, "CHAINS", {"x": cfg})
        monkeypatch.setattr(u, "MULTICALL3", mc)
        yield {"url": url, "usd": usd, "weth": weth, "lst": lst, "comet": comet, "lender": lender, "deep": deep, "bad": bad, "shallow": shallow, "cake": cake, "part": part,
               "curve": curve, "admin": admin, "other": other, "send": send, "t": t, "d": d}
    finally:
        p.terminate()


def _bal(tok, who):
    return decode(["uint256"], u.call("x", tok, u.S_BALANCE + u.words(who)))[0]


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["CometBuyer"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_contract_as_real_transactions(env):
    c = env["d"]("CometBuyer", ["address"] * 3, [env["admin"], env["lender"], env["weth"]])
    lot, usd = {"comet": env["comet"], "asset": env["weth"]}, env["usd"]
    env["t"](env["weth"], "mint(address,uint256)", [env["comet"], 2 * E18])
    go = lambda amt, rt, need, frm=env["admin"], lt=lot: env["send"](c, "0x" + u.buy_data(lt, amt, rt, need).hex(), frm)["status"]  # noqa: E731
    r, lender0 = [[env["deep"], 0, usd]], _bal(usd, env["lender"])
    # 1,900 で WETH を 1 個（値引き 5%）→ 1,990 で売る → 90 − 手数料 0.95
    want = 90 * 10 ** 6 - 950_000
    amt = 1900 * 10 ** 6
    assert go(amt, r, want + 1) == "0x0"                                   # 最低利益に 1 足りない
    assert go(amt, [[env["bad"], 0, usd]], 0) == "0x0"                       # 安く売る道では返せない
    assert go(amt, [[env["part"], 0, usd]], 0) == "0x0"                      # 黒字でも、担保が売れ残るなら取り消し
    rev = []
    plot = {**lot, "scale": 10 ** 6}
    assert u.probe("x", plot, [([[env["part"], 0, usd]], amt)], rev) == [] and rev == [("sim_revert_swap", "Unsold")]
    assert go(3 * amt, r, 0) == "0x0"                                       # 在庫より多い
    assert go(amt, r, 0, env["other"]) == "0x0"                             # owner 以外
    assert go(amt, [], 0) == "0x0" and go(amt, r * 4, 0) == "0x0" and go(amt, [[env["deep"], 0, env["lst"]]], 0) == "0x0"      # 道が正しくない
    env["t"](env["comet"], "setClosed(bool)", [True])
    assert go(amt, r, 0) == "0x0"                                           # 売り止め
    env["t"](env["comet"], "setClosed(bool)", [False])
    assert _bal(usd, env["admin"]) == 0 and _bal(usd, env["lender"]) == lender0
    assert go(amt, r, want) == "0x1"
    assert _bal(usd, env["admin"]) == want and _bal(usd, env["lender"]) == lender0 + 950_000
    # ほかの呼び戻しの名前でも売れる
    assert go(amt // 2, [[env["cake"], 0, usd]], 1) == "0x1"
    # native で払う Curve：ETH を WETH に包んで次の段へ。何も残らない
    env["t"](env["lst"], "mint(address,uint256)", [env["comet"], E18])
    before = _bal(usd, env["admin"])
    assert go(2280 * 10 ** 6, [[env["curve"], 5, env["weth"]], [env["deep"], 0, usd]], 1, lt={**lot, "asset": env["lst"]}) == "0x1"
    assert _bal(usd, env["admin"]) - before == 1990 * 12 * 10 ** 5 - 2280 * 10 ** 6 - 1_140_000
    env["t"](env["lst"], "mint(address,uint256)", [env["comet"], E18])                      # 番号が uint256 の型の Curve（Base の cbETH）
    assert go(2280 * 10 ** 6, [[env["curve"], 7, env["weth"]], [env["deep"], 0, usd]], 1, lt={**lot, "asset": env["lst"]}) == "0x1"
    assert [_bal(env[k], c) for k in ("usd", "weth", "lst")] == [0, 0, 0] and int(_rpc(env["url"], "eth_getBalance", [c, "latest"]), 16) == 0
    # 外からの呼び戻しと、他人が始めたフラッシュローンは断る
    for cb in ("uniswapV3SwapCallback", "algebraSwapCallback", "pancakeV3SwapCallback"):
        assert env["t"](c, cb + "(int256,int256,bytes)", [1, 0, b""])["status"] == "0x0"
    assert env["t"](c, "executeOperation(address,uint256,uint256,address,bytes)", [usd, 1, 0, c, b""])["status"] == "0x0"
    assert env["t"](env["lender"], "poke(address,address)", [c, usd])["status"] == "0x0"
    # 取り残しを戻せるのは owner だけ
    env["t"](env["lst"], "mint(address,uint256)", [c, 7])
    assert env["t"](c, "rescue(address,uint256)", [env["lst"], 7], env["other"])["status"] == "0x0"
    assert env["t"](c, "rescue(address,uint256)", [env["lst"], 7])["status"] == "0x1" and _bal(env["lst"], env["admin"]) == 7


@need_evm
@pytest.mark.parametrize("l1_number", [False, True])
def test_step_on_chain(env, monkeypatch, l1_number):
    """単位を通しで：在庫なし → 在庫が出る → 良い道と額を選んで依頼 → 他人が買う → won_race。"""
    usd, weth = env["usd"], env["weth"]
    if l1_number:                 # Arbitrum の形：まとめ読みのブロック番号は別のチェーンの番号。勝ち負けのログの範囲に使ってはいけない
        monkeypatch.setitem(u.CHAINS["x"], "l1_number", True)
        monkeypatch.setattr(u, "S_BLOCK", u.sel("tenTimesBlockNumber()"))
        _rpc(env["url"], "anvil_setCode", [u.ARBSYS, "0x4360005260206000f3"])      # 本物の番号を返す窓口（ArbSys）。12-30：同じまとめ読みの中で聞く
    key = f"x|{weth}|{usd}"
    st = {"routes": {key: {"t": time.time(), "r": [[[env[k], 0, usd]] for k in ("bad", "shallow", "deep")]}}}
    st["warm_t"] = {"x": time.time() + 999}       # 偽の売り場には取引所の一覧が無いので、先の下調べは止めておく
    _rpc(env["url"], "anvil_setBalance", [u.SENDER, hex(E18)])
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1}, r
    env["t"](weth, "mint(address,uint256)", [env["comet"], 10 * E18])            # 引き取りで在庫が 10 個（割引の値段で 19,000 ドル）
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == 1 and r["opportunities"] == 1 and len(r["intents"]) == 1, r
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["stock_usd"] == pytest.approx(19_000, rel=1e-6)
    assert c["profit_usd"] == pytest.approx(10 * 90 - 19_000 * 0.0005, rel=1e-3)      # 深い道で在庫を全部
    raw = bytes.fromhex(r["intents"][0]["data"][2:])
    co, a, amt, hops, minp = decode(["address", "address", "uint256", u.HOP, "uint256"], raw[4:])
    assert raw[:4] == u.S_BUY and (co, a) == (env["comet"], weth) and hops == ((env["deep"], 0, usd),) and str(amt) == c["amount"]
    assert 0 < minp <= c["profit_usd"] * 10 ** 6 and "to" not in r["intents"][0]
    assert c["over_limit"] is False and 0 < c["send_usd"] <= u.TX_LIMIT_USD and r["over_limit_now"] == 0
    json.dumps(st), json.dumps(r)
    # 2 回目：同じ機会は数え直さず、すぐには依頼も出し直さない
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["opportunities"] == 0 and "intents" not in r and r["sim_positive_now"] == 1
    st["asked"][f"x|{env['comet']}|{weth}"] -= u.INTENT_REPEAT_SEC
    assert len(u.step(st)["intents"]) == 1
    # 他人が一部を買った → 先に試算でプラスを見ていたので won_race
    env["t"](usd, "mint(address,uint256)", [env["other"], 10 ** 10])
    env["t"](usd, "approve(address,uint256)", [env["comet"], 10 ** 10], env["other"])
    assert env["t"](env["comet"], "buyCollateral(address,uint256,uint256,address)", [weth, 0, 1900 * 10 ** 6, env["other"]], env["other"])["status"] == "0x1"
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["races_last"][-1]["who"] == env["other"].lower()
    # 上限に収まるものが無い → 前と同じものを選び、成績に「上限を超える」と出す
    with monkeypatch.context() as mp:
        mp.setattr(u, "TX_LIMIT_USD", 1e-9)
        r = u.step(st)
        assert r["over_limit_now"] == 1 and r["candidates"][0]["over_limit"] is True and r["candidates"][0]["result"] == "sim_ok"
    # 送る財布のガスの残高が足りない → 同じく「上限を超える」
    _rpc(env["url"], "anvil_setBalance", [u.SENDER, hex(10 ** 9)])
    r = u.step(st)
    assert r["over_limit_now"] == 1 and r["candidates"][0]["over_limit"] is True
    _rpc(env["url"], "anvil_setBalance", [u.SENDER, hex(E18)])
    # 浅い売り場だけなら、全部ではなく黒字になる額を選ぶ
    st["routes"][key]["r"] = [[[env["shallow"], 0, usd]]]
    c = u.step(st)["candidates"][0]
    assert c["result"] == "sim_ok" and int(c["amount"]) <= 1900 * 10 ** 6
    # 売り止めなら機会にしない
    env["t"](env["comet"], "setClosed(bool)", [True])
    r = u.step(st)
    assert r["candidates"][0]["result"] == "sim_revert_protocol" and set(r["revert_detail"]) == {"NotForSale"} and not st["episodes"]
