"""fb_liq_venus_zksync（zkSync Era の Venus Core の清算）のテスト。

前半はネットワークなし。後半は anvil に Venus 型のまね（contracts/test/Mocks.sol）を置き、unit.py に埋め込んだ実行後バイトコードを
state override で試算し、契約を本当に置いて送り、単位の step() を丸ごと動かす（anvil・solc が無ければ飛ばす）。
"""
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

UNIT = "fb_liq_venus_zksync"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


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
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18
RATE = 2 * 10 ** 17            # 1 vToken = 0.2 個の原資産
P_DEBT, P_COLL = 10 ** 30, 2000 * E18   # 6 桁の 1 ドル、18 桁の 2,000 ドル


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "/live/" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false"):
        assert key in man
    head = src.split('"""')[1]
    assert all(e in man and e in head for e in (u.EARNERS[0], u.EVIDENCE_TX, u.EVIDENCE_TX2, u.COMPTROLLER))
    # 本番用の契約：calldata の関数が entry と同じ。静的検査に残るのは、プールが必ず呼び返す名前（pancakeV3FlashCallback）が
    # live/ai_live.py の CALLBACKS に無いことだけ（足すのは判定役。足された後は 0 件になる）
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == [u.CHAIN]
    probs = ai_live.static_check(sol, cfg["entry"])
    assert all("pancakeV3FlashCallback" in p for p in probs) and len(probs) <= 1, probs
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.COMPTROLLER]
    assert "payable" not in ai_live.strip_comments(sol)
    for cb in ("pancakeV3FlashCallback", "uniswapV3FlashCallback", "uniswapV3SwapCallback", "pancakeV3SwapCallback"):
        body = sol.split("function " + cb)[1].split("}")[0]
        assert "msg.sender !=" in body and "active != 1" in body          # 呼び返しは、いま呼んでいる相手からだけ
    assert u.STEP_BUDGET_SEC < u.INTERVAL_SEC == 30 and u.POLL_UNTIL_SEC < u.STEP_BUDGET_SEC
    assert ai_live.NATIVE_CG["zksync"] == "ethereum"
    cash = {k.lower() for k in ai_live.CASH["zksync"]}
    assert {u.USDCE, u.USDT, u.USDC} <= cash == cash | set(u.FLASH_POOLS)   # 利益が残る通貨は、どれも換金できるお金
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1
    assert r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_money_math():
    assert u.usd(561_338_434, 10 ** 30) == pytest.approx(561.338434)
    assert u.usd(E18, 2000 * E18) == pytest.approx(2000)
    cost, net = u.net_usd(10.0, 1_150_000, 45_250_000, 3000.0)      # 相手の受領書：115 万ガス × 0.04525 gwei
    assert cost == pytest.approx(0.156, abs=0.001) and net == pytest.approx(9.844, abs=0.001)
    # 返せる上限：借金の半分。担保が少なければ、担保 ÷ 1.1 の 98%
    assert u.max_repay(1_124_000_000, 10 ** 30, 5000.0) == 562_000_000
    assert u.max_repay(1_124_000_000, 10 ** 30, 110.0) in (97_999_999, 98_000_000)
    assert u.max_repay(1, 0, 100.0) == 0
    # minProfit：半分と、ガス代の 1.5 倍の大きい方。利益は超えない
    assert u.min_profit_floor(100_000_000, 100.0, 0.2) == 50_000_000
    assert u.min_profit_floor(1_000_000, 1.0, 0.5) == 750_001
    assert u.min_profit_floor(1_000_000, 1.0, 5.0) == 1_000_000


def test_parse_logs_real_shapes():
    """12-23 に zkSync で読んだ実際のログの形（Borrow は topics[1] が借り手。LiquidateBorrow は清算者・借り手・担保の vToken が indexed）。"""
    assert u.T_BORROW == "0x13ed6866d4e1ee6da46f845c46d7e54120883d75c5ea9a2dacc1c4ca8984ab80"
    assert u.T_LIQ.startswith("0x298637f6")
    pad = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    borrower, liq = "0xe3666187c7fbd30ea514a00747f27bef2df27d69", u.EARNERS[0]
    logs = [{"address": "0x84064c058f2efea4ab648bb6bd7e40f83ffde39a", "topics": [u.T_BORROW, pad("0x1793a56baead04dc16e6df74075049c7562bd65e")],
             "blockNumber": "0x45b67df", "data": "0x"},
            {"address": "0x69cDA960E3b20DFD480866fFfd377Ebe40bd0A46", "topics": [u.T_LIQ, pad(liq), pad(borrower), pad("0xaf8fd83cfcbe963211faaf1847f0f217f80b4719")],
             "blockNumber": hex(73229570), "transactionHash": u.EVIDENCE_TX2, "data": "0x"},
            {"address": "0x00", "topics": ["0x" + "11" * 32], "blockNumber": "0x1"}]
    users, liqs = u.parse_logs(logs)
    assert users == {"0x1793a56baead04dc16e6df74075049c7562bd65e", borrower}
    assert liqs == [{"block": 73229570, "tx": u.EVIDENCE_TX2, "liquidator": liq, "user": borrower,
                     "v_debt": "0x69cda960e3b20dfd480866fffd377ebe40bd0a46", "v_coll": "0xaf8fd83cfcbe963211faaf1847f0f217f80b4719"}]


def test_pick_pair():
    pos = [{"v": "vusdt", "asset": u.USDT, "debt": 500, "price": 10 ** 30, "debt_usd": 500.0, "coll_usd": 0.0, "member": False},
           {"v": "vweth", "asset": u.WNATIVE, "debt": 9, "price": 1, "debt_usd": 900.0, "coll_usd": 700.0, "member": True},
           {"v": "vwbtc", "asset": "0xbb", "debt": 0, "price": 1, "debt_usd": 0.0, "coll_usd": 900.0, "member": False},
           {"v": "vusdce", "asset": u.USDCE, "debt": 100, "price": 10 ** 30, "debt_usd": 100.0, "coll_usd": 50.0, "member": True}]
    old = {k: v for k, v in u.FLASH_POOLS.items() if k != u.WNATIVE}
    p = u.pick_pair(pos, flash=old)
    # 借りる先の無い借金は選ばない（12-24 までの WETH）。担保に入れていない vWBTC は選ばない
    assert (p["v_debt"], p["v_coll"], p["debt_amount"], p["coll_total_usd"]) == ("vusdt", "vweth", 500, 750.0)
    assert u.pick_pair(pos[1:3], flash=old) is None and u.pick_pair([pos[0]]) is None
    # 12-24：WETH にも借りる先を置いた（市場の借金の 52% が WETH）。ドルのいちばん大きい WETH の借金を選ぶ
    p = u.pick_pair(pos)
    assert (p["v_debt"], p["debt"], p["debt_amount"], p["v_coll"]) == ("vweth", u.WNATIVE, 9, "vweth")
    assert len(u.FLASH_POOLS[u.WNATIVE]) == 3 and all(len(a) == 42 and a == a.lower() for a in u.FLASH_POOLS[u.WNATIVE])
    sells = {h for k in ("0x80115c70",) for h in (k,)}                       # 売る道は SyncSwap だけ。借りるプールとは別の番地
    assert not any(a.startswith(tuple(sells)) for v in u.FLASH_POOLS.values() for a in v)


def test_classify_revert_and_rpc_kind():
    e = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x095bf333"})
    assert u.classify_revert(e) == ("sim_revert_protocol", "InsufficientShortfall")
    e = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "00" * 64})
    assert u.classify_revert(e) == ("sim_revert_swap", "SwapShort")
    assert u.classify_revert(u.RpcError({"message": "execution reverted"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.rpc_kind(RuntimeError("query exceeds max block range")) == "rpc_range"
    assert u.rpc_kind(RuntimeError("Connection refused")) == "rpc_denied"


def test_hot_users_skip_dust_and_put_shortfall_first():
    st = {"borrowers": {"a": {"liq": 100.0, "short": 0, "t": 1}, "b": {"liq": 0.0, "short": 5.0, "t": 1},
                        "c": {"liq": 9000.0, "short": 0, "t": 1}, "d": {"liq": 1.0, "short": 0, "t": 1, "dust": time.time() + 3600},
                        "e": {"liq": None, "short": 0, "t": 0}}}
    assert u.hot_users(st) == ["b", "a"]
    assert u.sweep_users(st)[0] == "e"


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


@pytest.fixture(scope="module")
def env():
    arts = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    try:
        admin = _rpc(url, "eth_accounts", [])[0]

        def d(name, types=(), args=()):
            code = "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "data": code, "gas": hex(6_000_000)}]))
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, types=(), args=()):
            data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "to": to, "data": data, "gas": hex(2_000_000)}]))
            assert r["status"] == "0x1"

        debt, coll, other = d("Token", ["uint8"], [6]), d("Token", ["uint8"], [18]), d("Token", ["uint8"], [6])
        oracle = d("MockOracle")
        comp, comp2 = d("MockComptroller", ["address"], [oracle]), d("MockComptroller", ["address"], [oracle])
        v_debt = d("MockVToken", ["address", "address", "uint256"], [debt, comp, E18])
        v_coll = d("MockVToken", ["address", "address", "uint256"], [coll, comp, RATE])
        v_alien = d("MockVToken", ["address", "address", "uint256"], [coll, comp2, RATE])      # 別の Comptroller の市場
        for v, pr in ((v_debt, P_DEBT), (v_coll, P_COLL)):
            t(comp, "add(address)", ["address"], [v])
            t(oracle, "set(address,uint256)", ["address", "uint256"], [v, pr])
        cake = d("MockFlashPool", ["address", "address", "uint24", "bool"], [debt, other, 100, True])
        uni = d("MockFlashPool", ["address", "address", "uint24", "bool"], [debt, other, 500, False])
        nodebt = d("MockFlashPool", ["address", "address", "uint24", "bool"], [coll, other, 100, True])
        mint = lambda tok, to, amt: t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
        for to in (cake, uni):
            mint(debt, to, 10 ** 12)
        mint(coll, v_coll, 10 ** 24)
        sv = d("MockSyncVault")
        sync = d("MockSyncPool", ["address", "address", "address"], [sv, coll, debt])
        for tok, amt in ((coll, 1000 * E18), (debt, 2_000_000 * 10 ** 6)):
            mint(tok, sv, amt)
            t(sv, "deposit(address,address)", ["address", "address"], [tok, sync])
        t(sync, "sync()")
        cl = d("MockCLPool", ["address", "address", "uint256"], [coll, debt, 2000 * 10 ** 6])
        mint(debt, cl, 10 ** 12)
        factory, mc = d("MockSyncFactory"), d("MockMulticall")
        t(factory, "set(address,address,address)", ["address"] * 3, [coll, debt, sync])
        alice, carol = A(0xA11CE), A(0xCA401)
        for who, borrow, c_under in ((alice, 1800 * 10 ** 6, E18), (carol, 500 * 10 ** 6, 3 * E18 // 10)):
            t(v_debt, "setBorrow(address,uint256)", ["address", "uint256"], [who, borrow])
            t(v_coll, "give(address,uint256)", ["address", "uint256"], [who, c_under * E18 // RATE])
        t(comp, "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [alice, 0, 50 * E18])
        t(comp, "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [carol, 300 * E18, 0])
        for _ in range(3):
            _rpc(url, "evm_mine", [])
        yield {"url": url, "arts": arts, "debt": debt, "coll": coll, "comp": comp, "v_debt": v_debt, "v_coll": v_coll, "v_alien": v_alien,
               "cake": cake, "uni": uni, "nodebt": nodebt, "sync": sync, "sv": sv, "cl": cl, "factory": factory, "mc": mc,
               "alice": alice, "carol": carol, "t": t}
    finally:
        p.terminate()


def _point(monkeypatch, env):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "COMPTROLLER", env["comp"])
    monkeypatch.setattr(u, "MULTICALL3", env["mc"])
    monkeypatch.setattr(u, "SYNC_FACTORY", env["factory"])
    monkeypatch.setattr(u, "FLASH_POOLS", {env["debt"]: (env["cake"],)})
    monkeypatch.setattr(u, "WNATIVE", env["coll"])
    monkeypatch.setattr(u, "MIDS", ())
    monkeypatch.setattr(u, "POLL_UNTIL_SEC", 0)


def expected_profit(repay, fee_ppm, sold_before=0):
    """まねの市場と SyncSwap のまね（0.1%、x*y=k）での、ちょうどの利益。"""
    under = repay * P_DEBT * 11 // 10 // P_COLL
    vt = under * E18 // RATE
    got = (vt - vt * 5 // 110) * RATE // E18                 # 清算者に届く担保（運営の取り分 5/110 を引く）
    r_c, r_d = 1000 * E18 + sold_before, 2_000_000 * 10 ** 6
    x = got * 999 // 1000
    out = r_d * x // (r_c + x)
    return out - repay - (repay * fee_ppm + 999_999) // 10 ** 6, got


def _sim(env, flash, user, amount, route, v_debt=None, v_coll=None, need=0, frm=None):
    data = u.liq_data(flash, v_debt or env["v_debt"], v_coll or env["v_coll"], user, amount, route, need)
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override()))[0]


@need_evm
def test_embedded_bytecode_matches_source():
    """unit.py に埋め込んだ実行後バイトコードが、live/Contract.sol を今コンパイルしたものと同じ（末尾のメタデータは除く）。"""
    now = solc_json(UNITDIR / "live" / "Contract.sol")["VenusFlashLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_exact_profit_for_both_flash_callbacks(env, monkeypatch):
    _point(monkeypatch, env)
    way = [[env["sync"], 4, env["debt"]]]
    want, got_coll = expected_profit(900 * 10 ** 6, 100)
    assert got_coll == 472_500_000_000_000_000 and 43 * 10 ** 6 < want < 44 * 10 ** 6
    assert _sim(env, env["cake"], env["alice"], 900 * 10 ** 6, way) == want                  # pancakeV3FlashCallback、手数料 0.01%
    assert _sim(env, env["uni"], env["alice"], 900 * 10 ** 6, way) == expected_profit(900 * 10 ** 6, 500)[0]   # uniswapV3FlashCallback、0.05%
    assert _sim(env, env["cake"], env["alice"], 450 * 10 ** 6, way) == expected_profit(450 * 10 ** 6, 100)[0]
    # 集中流動性の売り場（種類 0）：1 WETH = 2,000 ちょうどで売れる
    cl = _sim(env, env["cake"], env["alice"], 900 * 10 ** 6, [[env["cl"], 0, env["debt"]]])
    assert cl == got_coll * 2000 * 10 ** 6 // E18 - 900 * 10 ** 6 - 90_000


@need_evm
def test_evm_reverts_are_classified(env, monkeypatch):
    _point(monkeypatch, env)
    way = [[env["sync"], 4, env["debt"]]]

    def err(**kw):
        with pytest.raises(u.RpcError) as e:
            _sim(env, kw.pop("flash", env["cake"]), kw.pop("user", env["alice"]), kw.pop("amount", 900 * 10 ** 6), kw.pop("route", way), **kw)
        return e.value
    want = expected_profit(900 * 10 ** 6, 100)[0]
    assert u.classify_revert(err(need=want + 1)) == ("sim_negative", "NotEnoughProfit")       # 最低利益に 1 足りなければ取り消し
    assert _sim(env, env["cake"], env["alice"], 900 * 10 ** 6, way, need=want) == want
    assert u.classify_revert(err(user=env["carol"], amount=100 * 10 ** 6))[0] == "sim_revert_protocol"      # 割れていない人
    assert u.classify_revert(err(amount=901 * 10 ** 6))[0] == "sim_revert_protocol"            # 借金の半分より多い
    assert u.classify_revert(err(flash=env["nodebt"])) == ("sim_revert_protocol", "BadSource")   # 借入の資産を持たないプール
    assert u.classify_revert(err(v_coll=env["v_alien"])) == ("sim_revert_protocol", "BadMarket")  # 別の Comptroller の vToken
    assert u.classify_revert(err(route=[])) == ("sim_revert_route", "BadRoute")
    assert u.classify_revert(err(route=[[env["sync"], 3, env["debt"]]])) == ("sim_revert_route", "BadRoute")
    assert err(frm=A(0xBAD)).data[:10] == "0x" + u.sel("NotOwner()").hex()
    # 呼び返しを外から直接呼んでも通らない
    for sig in ("pancakeV3FlashCallback(uint256,uint256,bytes)", "uniswapV3FlashCallback(uint256,uint256,bytes)"):
        with pytest.raises(u.RpcError) as e:
            u.call(u.DRY_ADDR, u.sel(sig) + encode(["uint256", "uint256", "bytes"], [0, 0, b""]), frm=A(0xBAD), override=u.dry_override())
        assert e.value.data[:10] == "0x" + u.sel("BadCallback()").hex()
    # Venus が番号で失敗を返したとき（リバートしない失敗）も取り消す
    snap = _rpc(env["url"], "evm_snapshot", [])
    try:
        env["t"](env["v_debt"], "setFailCode(uint256)", ["uint256"], [7])
        assert u.classify_revert(err()) == ("sim_revert_protocol", "LiquidateFailed")
        env["t"](env["v_debt"], "setFailCode(uint256)", ["uint256"], [0])
        env["t"](env["v_coll"], "setFailCode(uint256)", ["uint256"], [9])
        assert u.classify_revert(err()) == ("sim_revert_protocol", "RedeemFailed")
    finally:
        _rpc(env["url"], "evm_revert", [snap])


def _deploy(env, me):
    ref = solc_json(UNITDIR / "live" / "Contract.sol")["VenusFlashLiquidator"]["bin"]
    data = "0x" + ref + encode(["address", "address"], [me, env["comp"]]).hex()
    return _receipt(env["url"], _rpc(env["url"], "eth_sendTransaction", [{"from": me, "data": data, "gas": hex(5_000_000)}]))["contractAddress"]


def _bal(env, tok, who):
    return int(_rpc(env["url"], "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + u.addr_word(who)).hex()}, "latest"]), 16)


@need_evm
def test_real_deploy_and_send(env):
    """契約を本当に置いて送る：利益は owner に届き、契約に借入の資産・担保・vToken が残らない。割れていない人・最低利益に届かないときは取り消し。"""
    url, me = env["url"], _rpc(env["url"], "eth_accounts", [])[1]
    snap = _rpc(url, "evm_snapshot", [])
    try:
        bot, before = _deploy(env, me), _bal(env, env["debt"], me)
        way = [[env["sync"], 4, env["debt"]]]
        want = expected_profit(900 * 10 ** 6, 100)[0]

        def send(user, amount, need):
            d = "0x" + u.liq_data(env["cake"], env["v_debt"], env["v_coll"], user, amount, way, need).hex()
            return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "to": bot, "data": d, "gas": hex(3_000_000)}]))["status"]
        pool0 = _bal(env, env["debt"], env["cake"])
        assert send(env["carol"], 100 * 10 ** 6, 1) == "0x0" and send(env["alice"], 900 * 10 ** 6, want + 1) == "0x0"
        assert _bal(env, env["debt"], me) == before and _bal(env, env["debt"], env["cake"]) == pool0
        assert send(env["alice"], 900 * 10 ** 6, want) == "0x1"
        assert _bal(env, env["debt"], me) - before == want
        assert _bal(env, env["debt"], env["cake"]) == pool0 + 90_000                    # プールには借りた分＋手数料 0.01% が戻る
        assert _bal(env, env["debt"], bot) == _bal(env, env["coll"], bot) == _bal(env, env["v_coll"], bot) == 0
    finally:
        _rpc(url, "evm_revert", [snap])


@need_evm
def test_step_end_to_end_counts_once_then_sim_first(env, monkeypatch):
    """単位を丸ごと動かす：ログから借り手を見つける → 割れた人を試算 → 依頼を 1 回だけ出す → 他人が清算したら sim_first と lost_race。"""
    _point(monkeypatch, env)
    url, me = env["url"], _rpc(env["url"], "eth_accounts", [])[1]
    snap = _rpc(url, "evm_snapshot", [])
    try:
        st = {}
        r = u.step(st)
        assert r["errors"] == 0 and r["borrowers"] == 2 and r["markets"] == 2 and r["unhealthy_accounts"] == 1, r
        assert r["sim_positive_step"] == 1 and r["positive"] == 1 and r["opportunities"] == 1 and len(r["intents"]) == 1
        c = r["candidates"][0]
        want = expected_profit(900 * 10 ** 6, 100)[0]
        assert c["user"] == env["alice"] and c["result"] == "sim_ok" and c["repay"] == str(900 * 10 ** 6) and c["hops"] == 1
        assert c["profit_usd"] == pytest.approx(want / 1e6) and r["est_net_usd"] == pytest.approx(c["profit_usd"] - c["gas_usd"])
        assert r["native_usd"] == 2000 and 0 < c["gas_usd"] < 20
        # 依頼の minProfit は 0 でなく、試算の利益の半分以上。同じ calldata が本物の契約で通る
        intent = r["intents"][0]
        assert intent["chain"] == "zksync" and intent["data"][:10] == "0x" + u.S_LIQUIDATE.hex()
        need = decode(["address", "address", "address", "address", "uint256", u.HOP, "uint256"], bytes.fromhex(intent["data"][10:]))[6]
        assert want // 2 <= need <= want
        r2 = u.step(st)                       # 状況が変わらなければ、数え直さない・依頼も出し直さない
        assert r2["sim_positive_step"] == 0 and "intents" not in r2 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
        bot = _deploy(env, me)
        assert _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": me, "to": bot, "data": intent["data"], "gas": hex(3_000_000)}]))["status"] == "0x1"
        env["t"](env["comp"], "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [env["alice"], 40 * E18, 0])
        for _ in range(3):
            _rpc(url, "evm_mine", [])
        r3 = u.step(st)
        assert r3["third_party_liqs"] == 1 and r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0, "sim_first": 1}, r3
        assert r3["top_liquidators"][0][0] == bot.lower() and r3["sim_positive_step"] == 0 and r3["unhealthy_accounts"] == 0
        assert r3["race_examples"][0]["our_net_usd"] == r["est_net_usd"]            # 自分の試算の額。相手の利益は数えない
        json.dumps(r3)
    finally:
        _rpc(url, "evm_revert", [snap])


@need_evm
def test_poll_catches_account_that_breaks_within_the_step(env, monkeypatch):
    """30 秒の途中で割れた人を、次の回を待たずに試算する（余裕の小さい人だけを数秒おきに読み直す）。"""
    _point(monkeypatch, env)
    monkeypatch.setattr(u, "POLL_UNTIL_SEC", 20)
    url = env["url"]
    snap = _rpc(url, "evm_snapshot", [])
    try:
        env["t"](env["comp"], "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [env["alice"], 9000 * E18, 0])
        st, naps = {}, []

        def nap(sec):
            naps.append(sec)
            if len(naps) == 2:                # 2 回目の待ちの間に値段が動いて carol が割れる
                env["t"](env["comp"], "setHealth(address,uint256,uint256)", ["address", "uint256", "uint256"], [env["carol"], 0, 20 * E18])
            if len(naps) >= 4:
                monkeypatch.setattr(u, "POLL_UNTIL_SEC", 0)
        monkeypatch.setattr(u, "nap", nap)
        r = u.step(st)
        assert r["errors"] == 0 and r["hot"] == 1 and r["polls"] == 2 and naps == [u.POLL_GAP_SEC] * 2, r      # 12-27：依頼が出たら、残りを待たずに返す
        assert r["sim_positive_step"] == 1 and r["candidates"][0]["user"] == env["carol"] and r["candidates"][0]["repay"] == str(250 * 10 ** 6)
        assert len(r["intents"]) == 1
    finally:
        _rpc(url, "evm_revert", [snap])


@need_evm
def test_small_collateral_and_unsupported_debt_are_skipped(env, monkeypatch):
    """担保の合計が 100 ドル未満（liquidateBorrow が断る）と、flash で借りられない借金は試算しない。次の回からは毎回読む枠にも入れない。"""
    _point(monkeypatch, env)
    monkeypatch.setattr(u, "MIN_COLL_USD", 5000.0)
    st = {}
    r = u.step(st)
    assert r["opportunities"] == 0 and r["fail_kind"].get("dust_skipped") == 1 and r["sim_positive_step"] == 0
    assert st["borrowers"][env["alice"]]["dust"] > time.time() + 3600 and env["alice"] not in u.hot_users(st)
    monkeypatch.setattr(u, "MIN_COLL_USD", 100.0)
    monkeypatch.setattr(u, "FLASH_POOLS", {})
    st = {}
    r = u.step(st)
    assert r["opportunities"] == 0 and r["fail_kind"].get("unsupported_debt") == 1


@need_evm
def test_log_range_is_halved_when_refused(env, monkeypatch):
    _point(monkeypatch, env)
    real = u.rpc

    def picky(method, params, timeout=20):
        if method == "eth_getLogs":
            raise u.RpcError({"code": -32000, "message": "query exceeds max block range"})
        return real(method, params, timeout)
    monkeypatch.setattr(u, "rpc", picky)
    st = {}
    r = u.step(st)
    assert r["fail_kind"].get("rpc_range", 0) >= 1 and st["chunk"] < u.LOG_CHUNK and r["borrowers"] == 0


def test_empty_revert_of_a_batch_is_split(monkeypatch):
    """12-23：提供元がガス切れを「execution reverted・data 0x」で返しても、半分に割って全員を読む（前は 1 回分の見張りが丸ごと落ちた）。
    1 人でもだめなとき・理由の付いた取り消しのときは、そのまま例外にする。"""
    calls = []

    def limited(to, data, frm=None, override=None, block="latest"):
        part = decode(["bool", "(address,bytes)[]"], data[4:])[1]
        calls.append(len(part))
        if len(part) > limit:
            raise u.RpcError(err)
        return encode(["(bool,bytes)[]"], [[(True, c[1]) for c in part]])
    monkeypatch.setattr(u, "call", limited)
    want = [("0x" + "11" * 20, bytes([i])) for i in range(100)]
    limit, err = 50, {"code": 3, "message": "execution reverted", "data": "0x"}
    assert [r[1] for r in u.multicall(want)] == [c[1] for c in want] and calls == [100, 50, 50]
    limit = 0
    with pytest.raises(u.RpcError):
        u.multicall(want[:4])
    calls.clear()
    limit, err = 50, {"code": 3, "message": "execution reverted", "data": "0x08c379a0"}
    with pytest.raises(u.RpcError):
        u.multicall(want)
    assert calls == [100]


def test_log_width_comes_back_to_just_under_the_refused_one(monkeypatch):
    """12-23：提供元の上限が 3,800 ブロックのとき、2,500 に下がったきりだった幅が 3,000 台に戻って止まる（古い側のさかのぼりが速くなる）。"""
    seen = []

    def logs(vs, frm, to):
        seen.append(to - frm)
        if to - frm > 3800:
            raise u.RpcError({"code": -32000, "message": "block range limit is 3800"})
        return []
    monkeypatch.setattr(u, "get_logs", logs)
    st = {"market": {"v": []}, "fwd": 40_000_000, "back": 39_000_000, "back_floor": 1}
    for _ in range(12):
        u.scan(st, 40_000_000 + u.LOG_LAG, {"fail_kind": {}, "errors": 0})
    late = seen[-12:]
    assert min(late) > 3000 and max(late) <= 3800 and len(set(late)) == 1


def test_unsupported_debt_rows_are_kept_for_the_scoreboard(monkeypatch):
    """道も借りる先も無い借り手は、だれが何を借りているかを借金の大きい順に 5 人まで残す（ネットワークなし）。"""
    v_eth, v_zk, v_usdc = "0x" + "a1" * 20, "0x" + "a2" * 20, "0x" + "a3" * 20
    zk = "0x" + "b2" * 20
    st = {"market": {"t": 0, "oracle": "0x" + "00" * 20, "v": [v_eth, v_zk, v_usdc], "und": {v_eth: u.WNATIVE, v_zk: zk, v_usdc: u.USDC}},
          "borrowers": {"0x" + "%040x" % i: {} for i in range(1, 8)}}
    monkeypatch.setattr(u, "read_prices", lambda state, block="latest": {v_eth: 1500 * 10 ** 18, v_zk: 10 ** 17, v_usdc: 10 ** 30})
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(45_250_000))
    monkeypatch.setattr(u, "routes_for", lambda state, c, d, now: [])
    monkeypatch.setattr(u, "MAX_CANDIDATES", 10)

    def positions(state, user, prices, block="latest"):
        n = int(user, 16)
        return [{"v": v_zk, "asset": zk, "debt": n * 10 ** 20, "price": 10 ** 17, "debt_usd": 10.0 * n, "coll_usd": 0.0, "member": False},
                {"v": v_usdc, "asset": u.USDC, "debt": 0, "price": 10 ** 30, "debt_usd": 0.0, "coll_usd": 300.0, "member": True},
                {"v": v_eth, "asset": u.WNATIVE, "debt": 0, "price": 1500 * 10 ** 18, "debt_usd": 0.0, "coll_usd": 0.0, "member": True}]
    monkeypatch.setattr(u, "positions_of", positions)
    res = {"opportunities": 0, "errors": 0, "fail_kind": {}, "positive": 0, "est_net_usd": 0.0, "sim_positive_step": 0}
    now = time.time()
    assert u.try_users(st, res, list(st["borrowers"]), 1, now, now + 30, [], {}) == 0
    rows = st["unsupported"]
    assert res["fail_kind"] == {"unsupported_debt": 7} and len(rows) == 5
    assert rows[0] == ["0x" + "%040x" % 7, [[zk, 70.0]], [[u.USDC, 300.0]]] and [r[1][0][1] for r in rows] == [70.0, 60.0, 50.0, 40.0, 30.0]
    json.dumps(st)


def test_routes_add_a_v3_last_hop_for_usdc_debt(monkeypatch):
    """12-24：USDC へ売る道が SyncSwap の浅い 1 本だけだった。USDC.e まで SyncSwap → 最後の 1 段を v3 の 0.01% のプールで（ネットワークなし）。"""
    pools = {(u.WNATIVE, u.USDC): "0x" + "71" * 20, (u.WNATIVE, u.USDCE): "0x" + "72" * 20, (u.WNATIVE, u.USDT): "0x" + "73" * 20,
             (u.USDT, u.USDCE): "0x" + "74" * 20}
    asked = []

    def multicall(calls, block="latest"):
        out = []
        for to, data in calls:
            a, b = (x.lower() for x in decode(["address", "address"], data[4:]))
            asked.append((a, b))
            p = pools.get((a, b))
            out.append((True, bytes(12) + bytes.fromhex(p[2:]) if p else bytes(32)))
        return out
    monkeypatch.setattr(u, "multicall", multicall)
    tail, tail2 = u.V3_TAILS[(u.USDCE, u.USDC)], u.V3_TAILS[(u.USDT, u.USDC)]
    routes = u.routes_for({}, u.WNATIVE, u.USDC, 1000.0)
    assert len(asked) == len(set(asked))                                   # 同じ組を 2 回聞かない
    assert routes[0] == [[pools[(u.WNATIVE, u.USDC)], 4, u.USDC]]          # 前からある道はそのまま先頭
    assert [[pools[(u.WNATIVE, u.USDCE)], 4, u.USDCE], [tail, 0, u.USDC]] in routes
    assert [[pools[(u.WNATIVE, u.USDT)], 4, u.USDT], [pools[(u.USDT, u.USDCE)], 4, u.USDCE], [tail, 0, u.USDC]] in routes
    assert [[pools[(u.WNATIVE, u.USDT)], 4, u.USDT], [tail2, 0, u.USDC]] in routes
    assert all(1 <= len(r) <= 3 and r[-1][2] == u.USDC for r in routes) and len(routes) <= u.MAX_ROUTES   # 契約は 3 段まで
    assert u.routes_for({}, u.USDCE, u.USDC, 1000.0)[-1] == [[tail, 0, u.USDC]]       # 担保が USDC.e なら v3 の 1 段だけ
    # 最後の 1 段に使うプールとは別の借りる先が、USDC・USDT のどちらにもある（同じプールからは借りられない）
    for (a, b), p in u.V3_TAILS.items():
        assert any(fp != p for fp in u.FLASH_POOLS[b]) and p == p.lower()
    assert u.routes_for({}, "0x" + "ee" * 20, "0x" + "dd" * 20, 1000.0) == []        # 表に無い通貨は前と同じ


def test_empty_accounts_are_not_hot_but_stay_in_the_sweep():
    """12-25：余裕も不足も 0 の人（返し終わった口座）は、数秒おきの読み直しに入れない。順番の読み直しには残す。"""
    st = {"borrowers": {"0x" + "a" * 40: {"liq": 0.0, "short": 0, "t": 5}, "0x" + "b" * 40: {"liq": 12.5, "short": 0, "t": 6},
                        "0x" + "c" * 40: {"liq": 0.0, "short": 3.0, "t": 7}, "0x" + "d" * 40: {"liq": None, "short": 0, "t": 0}}}
    assert u.hot_users(st) == ["0x" + "c" * 40, "0x" + "b" * 40]
    assert u.is_empty(st["borrowers"]["0x" + "a" * 40]) and not u.is_empty(st["borrowers"]["0x" + "d" * 40])
    assert "0x" + "a" * 40 in u.sweep_users(st)


def test_small_accounts_leave_the_hot_list_for_six_hours(monkeypatch):
    """12-25：余裕は小さいが借金も担保も小口の人は、大きさを 1 度読んだら 6 時間、数秒おきの読み直しから外す。大きい人は残す。"""
    big, tiny, poor = "0x" + "1" * 40, "0x" + "2" * 40, "0x" + "3" * 40
    st = {"borrowers": {big: {"liq": 3.0, "short": 0, "t": 1}, tiny: {"liq": 0.01, "short": 0, "t": 1}, poor: {"liq": 0.02, "short": 0, "t": 1}}}
    pos = {big: [{"debt_usd": 9000.0, "coll_usd": 12000.0, "member": True}], tiny: [{"debt_usd": 1.0, "coll_usd": 500.0, "member": True}],
           poor: [{"debt_usd": 40.0, "coll_usd": 60.0, "member": True}, {"debt_usd": 0.0, "coll_usd": 900.0, "member": False}]}
    monkeypatch.setattr(u, "read_prices", lambda state: {})
    monkeypatch.setattr(u, "positions_of", lambda state, user, prices, block="latest": pos[user])
    res = {"errors": 0}
    assert u.size_hot(st, res, n=10) == 2
    assert u.hot_users(st) == [big]                                   # 借金 1 ドルの人と、担保（使っている分）60 ドルの人は外れる
    assert st["borrowers"][tiny]["small"] > time.time() + 3600 and "small" not in st["borrowers"][big]
    assert u.size_hot(st, res, n=10) == 0                             # 見た人は 6 時間は読み直さない
    st["borrowers"][tiny]["small"] = 1                                # 期限が切れたら戻る
    assert tiny in u.hot_users(st)


def test_nearest_accounts_skip_empty_dust_and_small():
    """12-25：成績表の「近い人」に、空の口座・dust・小口（small の印が生きている人）を出さない。印が切れた人は戻る。"""
    a, b, c, d, e = ("0x" + ch * 40 for ch in "abcde")
    now = 1_000_000.0
    known = {a: {"liq": 0.01, "short": 0, "small": now + 3600}, b: {"liq": 120.0, "short": 0}, c: {"liq": 0.0, "short": 0},
             d: {"liq": 5.0, "short": 0, "dust": now + 3600}, e: {"liq": 0.02, "short": 0, "small": now - 1}}
    assert u.nearest_accounts(known, now=now) == [(0.02, e), (120.0, b)]

