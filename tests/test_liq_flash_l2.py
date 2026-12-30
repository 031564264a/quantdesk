"""live/bots/liq_flash_l2 のテスト。

- 署名：自作の EIP-1559 署名が eth_account と同じバイト列になる／KMS の DER 署名を正しく読む
- 上限：live/limits.yaml を読み、停止スイッチ・1 回の上限・1 日の上限・ガス価格の上限で送信を止める
- anvil（ローカルの EVM）：まねのプール・ルーターを置き、
    (1) デプロイ前の試し打ち（state override で契約を仮のアドレスに置く eth_call）が利益を返す
    (2) 自作の署名で送ったトランザクションで実際に清算が通り、利益が owner に届く
    (3) 利益が足りないときは NotEnoughProfit でリバートし、失うのはガス代だけ
anvil と forge が無い環境（サーバー）では (anvil) の 3 つは飛ばす。
"""
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
BOTDIR = ROOT / "live" / "bots" / "liq_flash_l2"
TOOLS = [Path("/opt/tools"), Path.home() / ".foundry" / "bin"]


def tool(name):
    for d in TOOLS:
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load_bot():
    spec = importlib.util.spec_from_file_location("liq_flash_l2_bot", BOTDIR / "bot.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


bot = load_bot()


class LocalSigner:
    """テスト専用：実行のたびに作る使い捨ての鍵（ファイルには書かない）。"""

    def __init__(self):
        from eth_keys import keys
        self.key = keys.PrivateKey(os.urandom(32))
        self.address = self.key.public_key.to_checksum_address()

    def sign_digest(self, digest):
        sig = self.key.sign_msg_hash(digest)
        return sig.v, sig.r, sig.s


def test_sign_tx_matches_eth_account():
    from eth_account import Account
    s = LocalSigner()
    tx = {"chainId": 137, "nonce": 7, "maxPriorityFeePerGas": 30 * 10 ** 9, "maxFeePerGas": 200 * 10 ** 9,
          "gas": 900_000, "to": "0x00000000000000000000000000000000000f1a54", "value": 0, "data": "0x1234abcd"}
    ours = bot.sign_tx(tx, s)
    from eth_utils import to_checksum_address
    ref = Account.sign_transaction({**tx, "to": to_checksum_address(tx["to"]), "type": 2, "accessList": []}, s.key.to_bytes())
    raw = getattr(ref, "raw_transaction", None) or ref.rawTransaction
    assert ours == "0x" + bytes(raw).hex()


def _der(r, s):
    def i(x):
        b = x.to_bytes((x.bit_length() + 7) // 8 or 1, "big")
        if b[0] & 0x80:
            b = b"\x00" + b
        return b"\x02" + bytes([len(b)]) + b
    body = i(r) + i(s)
    return b"\x30" + bytes([len(body)]) + body


def test_der_to_rs_and_recover_v():
    s = LocalSigner()
    digest = os.urandom(32)
    v, r, ss = s.sign_digest(digest)
    # KMS は s が大きい側の署名を返すこともある → 小さい側にそろうこと
    r2, s2 = bot.der_to_rs(_der(r, bot.SECP_N - ss))
    assert (r2, s2) == (r, ss)
    assert bot.recover_v(digest, r2, s2, s.address) == v
    with pytest.raises(ValueError):
        bot.recover_v(digest, r2, s2, "0x" + "11" * 20)


def test_load_limits_reads_owner_file():
    lim = bot.load_limits()
    assert lim["x_per_tx_usd"] == 5 and lim["n_daily_loss_usd"] == 20      # 12-23 オーナー指示で 2 → 20
    # 12-19：ethereum の値はオーナーが変える（23:11 に 0 → 0.3）。値そのものは決め打ちしない
    assert lim["max_gas_gwei"]["polygon"] == 3000 and lim["max_gas_gwei"]["ethereum"] >= 0


def test_preflight_blocks(tmp_path, monkeypatch):
    lim = {"x_per_tx_usd": 0.5, "n_daily_loss_usd": 2.0, "max_gas_gwei": {"polygon": 500, "ethereum": 0}}
    led = bot.Ledger(tmp_path / "ledger.json")
    monkeypatch.setattr(bot, "KILL", tmp_path / "KILL")
    assert bot.preflight(0.05, lim, led, "polygon", 100e9, 50e9) is None
    assert bot.preflight(0.6, lim, led, "polygon", 100e9, 50e9) == "gas_cost_over_per_tx_limit"
    assert bot.preflight(0.05, lim, led, "ethereum", 1e9, 1e9) == "chain_not_allowed"
    assert bot.preflight(0.05, lim, led, "polygon", 600e9, 50e9) == "gas_price_over_cap"
    led.add(loss_usd=1.99)
    assert bot.preflight(0.05, lim, led, "polygon", 100e9, 50e9) == "daily_loss_limit"
    (tmp_path / "KILL").touch()
    assert bot.preflight(0.0, lim, bot.Ledger(tmp_path / "x.json"), "polygon", 1e9, 1e9) == "kill_switch"


def test_preflight_market_with_at(tmp_path, monkeypatch):
    """12-18：auto_release が足す「base@aave_auto_base_0x8f44fd」も、ガスの上限は @ の前のチェーン名で引く（前は 0 扱いで送れなかった）"""
    lim = {"x_per_tx_usd": 0.5, "n_daily_loss_usd": 2.0, "max_gas_gwei": {"base": 0.5, "ethereum": 0}}
    monkeypatch.setattr(bot, "KILL", tmp_path / "KILL")
    led = bot.Ledger(tmp_path / "ledger.json")
    assert bot.preflight(0.01, lim, led, "base@aave_auto_base_0x8f44fd", 0.1e9, 0.01e9) is None
    assert bot.preflight(0.01, lim, led, "base@aave_auto_base_0x8f44fd", 1e9, 0.01e9) == "gas_price_over_cap"
    assert bot.preflight(0.01, lim, led, "ethereum@spark_ethereum", 0.1e9, 0.01e9) == "chain_not_allowed"


# ---------------- anvil ----------------
ANVIL, FORGE = tool("anvil"), tool("forge")
need_evm = pytest.mark.skipif(not (ANVIL and FORGE), reason="anvil/forge が無い")


@pytest.fixture(scope="module")
def evm():
    subprocess.run([FORGE, "build", "-q"], cwd=BOTDIR / "contracts", check=True)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--chain-id", "137", "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}, timeout=1)
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield url
    p.terminate()


def _rpc(url, method, params):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(100):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError(h)


def _art(name, file="FlashLiquidator.t.sol"):
    return json.loads((BOTDIR / "contracts" / "out" / file / f"{name}.json").read_text())


def _deploy(url, frm, name, types=(), args=(), file="FlashLiquidator.t.sol"):
    code = _art(name, file)["bytecode"]["object"] + encode(list(types), list(args)).hex()
    h = _rpc(url, "eth_sendTransaction", [{"from": frm, "data": code, "gas": hex(8_000_000)}])
    return _receipt(url, h)["contractAddress"]


def _tx(url, frm, to, sig, types, args):
    data = "0x" + (bot.sel(sig) + encode(types, args)).hex()
    h = _rpc(url, "eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(2_000_000)}])
    assert _receipt(url, h)["status"] == "0x1"


@pytest.fixture(scope="module")
def market(evm):
    admin = _rpc(evm, "eth_accounts", [])[0]
    debt = _deploy(evm, admin, "Token", ["bool"], [False])
    coll = _deploy(evm, admin, "Token", ["bool"], [False])
    pool = _deploy(evm, admin, "MockPool", ["address", "uint256", "uint256", "uint256", "uint256"],
                   [coll, 500, 1, 1, 10 ** 24])
    router = _deploy(evm, admin, "MockRouter", ["uint256", "uint256"], [1, 1])
    for tok, to in ((debt, pool), (coll, pool), (debt, router)):
        _tx(evm, admin, tok, "mint(address,uint256)", ["address", "uint256"], [to, 10 ** 24])
    return {"url": evm, "admin": admin, "debt": debt, "coll": coll, "pool": pool, "router": router}


def _use(monkeypatch, url):
    monkeypatch.setattr(bot, "RELAY", url + "/")


@need_evm
def test_dryrun_state_override_returns_profit(market, monkeypatch):
    """デプロイしていない契約を state override で置き、同じ取引を eth_call で試算する（本番の条件 1A の測り方）。"""
    _use(monkeypatch, market["url"])
    c = {"pool": market["pool"], "router": market["router"]}
    data = bot.liq_data(market["coll"], market["debt"], "0x000000000000000000000000000000000000BEEF", 100 * 10 ** 18, bot.v3_path([market["coll"], market["debt"]], [500]), 0)
    assert _rpc(market["url"], "eth_getCode", [bot.DRY_ADDR, "latest"]) == "0x"
    ret = bot.call("", bot.DRY_ADDR, data, frm=bot.OWNER, override=bot.dry_override(c))
    assert decode(["uint256"], ret)[0] == 495 * 10 ** 16  # 4.95（ボーナス 5% − フラッシュローン手数料 0.05%）
    # owner 以外からは試算でも NotOwner
    with pytest.raises(RuntimeError):
        bot.call("", bot.DRY_ADDR, data, frm="0x000000000000000000000000000000000000dEaD", override=bot.dry_override(c))


@need_evm
def test_signed_send_liquidates_and_pays_owner(market, monkeypatch):
    """自作の署名（KMS の代わりに使い捨ての鍵）で送ったトランザクションで清算が通り、利益が owner に届く。"""
    url = market["url"]
    s = LocalSigner()
    _rpc(url, "anvil_setBalance", [s.address, hex(10 ** 18)])
    liq = _deploy(url, market["admin"], "FlashLiquidator", ["address", "address", "address"],
                  [s.address, market["pool"], market["router"]], file="FlashLiquidator.sol")
    _use(monkeypatch, url)
    data = bot.liq_data(market["coll"], market["debt"], "0x000000000000000000000000000000000000BEEF", 100 * 10 ** 18, bot.v3_path([market["coll"], market["debt"]], [500]), 10 ** 18)
    nonce = int(_rpc(url, "eth_getTransactionCount", [s.address, "pending"]), 16)
    base = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    tx = {"chainId": 137, "nonce": nonce, "maxPriorityFeePerGas": 10 ** 9, "maxFeePerGas": base * 2 + 10 ** 9,
          "gas": 1_000_000, "to": liq, "value": 0, "data": "0x" + data.hex()}
    h = _rpc(url, "eth_sendRawTransaction", [bot.sign_tx(tx, s)])
    rec = _receipt(url, h)
    assert rec["status"] == "0x1"
    bal = decode(["uint256"], bot.call("", market["debt"], bot.S_BAL + encode(["address"], [s.address])))[0]
    assert bal == 495 * 10 ** 16


@need_evm
def test_not_enough_profit_reverts_gas_only(market, monkeypatch):
    """利益が minProfit に届かなければリバート（トークンは動かず、失うのはガス代だけ）。"""
    url = market["url"]
    s = LocalSigner()
    _rpc(url, "anvil_setBalance", [s.address, hex(10 ** 18)])
    liq = _deploy(url, market["admin"], "FlashLiquidator", ["address", "address", "address"],
                  [s.address, market["pool"], market["router"]], file="FlashLiquidator.sol")
    _use(monkeypatch, url)
    data = bot.liq_data(market["coll"], market["debt"], "0x000000000000000000000000000000000000BEEF", 100 * 10 ** 18, bot.v3_path([market["coll"], market["debt"]], [500]), 5 * 10 ** 18)
    base = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    tx = {"chainId": 137, "nonce": 0, "maxPriorityFeePerGas": 10 ** 9, "maxFeePerGas": base * 2 + 10 ** 9,
          "gas": 1_000_000, "to": liq, "value": 0, "data": "0x" + data.hex()}
    h = _rpc(url, "eth_sendRawTransaction", [bot.sign_tx(tx, s)])
    rec = _receipt(url, h)
    assert rec["status"] == "0x0"
    bal = decode(["uint256"], bot.call("", market["debt"], bot.S_BAL + encode(["address"], [s.address])))[0]
    assert bal == 0
    spent = 10 ** 18 - int(_rpc(url, "eth_getBalance", [s.address, "latest"]), 16)
    assert 0 < spent <= 1_000_000 * tx["maxFeePerGas"]


@need_evm
def test_signed_contract_creation(market, monkeypatch):
    """deploy_contract.py と同じ形（to なし）の作成トランザクションを自作の署名で送り、owner が正しく入る。"""
    url = market["url"]
    s = LocalSigner()
    _rpc(url, "anvil_setBalance", [s.address, hex(10 ** 18)])
    code = bot.ART["bytecode"] + encode(["address", "address", "address"], [s.address, market["pool"], market["router"]]).hex()
    code = code if code.startswith("0x") else "0x" + code
    base = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    tx = {"chainId": 137, "nonce": 0, "maxPriorityFeePerGas": 10 ** 9, "maxFeePerGas": base * 2 + 10 ** 9,
          "gas": 2_000_000, "to": None, "value": 0, "data": code}
    rec = _receipt(url, _rpc(url, "eth_sendRawTransaction", [bot.sign_tx(tx, s)]))
    assert rec["status"] == "0x1"
    _use(monkeypatch, url)
    owner = decode(["address"], bot.call("", rec["contractAddress"], bot.sel("owner()")))[0]
    assert owner.lower() == s.address.lower()


def _load_bridge():
    sys.path.insert(0, str(BOTDIR))
    try:
        spec = importlib.util.spec_from_file_location("bridge_eth_to_base", BOTDIR / "bridge_eth_to_base.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.path.remove(str(BOTDIR))


def test_bridge_build_tx_limits():
    br = _load_bridge()
    one = 10 ** 18
    tx, why = br.build_tx(0, one // 200, 2 * 10 ** 9, 10 ** 9)   # 0.005 ETH、base 2 gwei
    assert why is None and tx["to"] == br.L1_STANDARD_BRIDGE and tx["chainId"] == 1
    assert tx["data"].startswith("0xb1a1a882")                    # depositETH(uint32,bytes)
    assert tx["value"] + tx["gas"] * tx["maxFeePerGas"] < one // 200   # ガス代を残す
    assert br.build_tx(0, one // 200, 40 * 10 ** 9, 0)[1]          # 混雑時は送らない
    assert br.build_tx(0, 10 ** 12, 2 * 10 ** 9, 0)[1]             # 残高不足
    assert br.build_tx(0, one // 200, 2 * 10 ** 9, 0, amount_wei=one)[1]   # 残高より多い額


@need_evm
def test_bridge_tx_signs_and_sends(evm):
    """ブリッジの取引も自作の署名で送れる（anvil、chainId 1 の別ノード）。"""
    br = _load_bridge()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--chain-id", "1", "--silent"])
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        s = LocalSigner()
        _rpc(url, "anvil_setBalance", [s.address, hex(10 ** 16)])
        base = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
        tx, why = br.build_tx(0, 10 ** 16, base, 10 ** 9)
        assert why is None
        rec = _receipt(url, _rpc(url, "eth_sendRawTransaction", [bot.sign_tx(tx, s)]))
        assert rec["status"] == "0x1"
        assert int(_rpc(url, "eth_getBalance", [br.L1_STANDARD_BRIDGE, "latest"]), 16) == tx["value"]
    finally:
        p.terminate()


def test_graph_backfill_adds_borrowers(monkeypatch):
    bot = load_bot()
    monkeypatch.setattr(bot, "GRAPH_API_KEY", "k")
    pages = [{"data": {"users": [{"id": "0x%040x" % i} for i in range(1000)]}},
             {"data": {"users": [{"id": "0xAB" + "0" * 38}]}}]

    class R:
        def __init__(self, j):
            self.j = j

        def json(self):
            return self.j
    monkeypatch.setattr(bot.requests, "post", lambda *a, **k: R(pages.pop(0)))
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    c = bot.Chain("base", bot.CHAINS["base"], {}, {}, None, None)
    c.graph_backfill()
    assert len(c.users) == 1001 and "0xab" + "0" * 38 in c.users
    assert c.s["graph"] == "done"
    c.graph_backfill()   # 取り切ったら二度と問い合わせない（pages が空でも例外にならない）
    assert "graph_error" not in c.s


def test_graph_backfill_without_key_is_noop():
    bot = load_bot()
    c = bot.Chain("base", bot.CHAINS["base"], {}, {}, None, None)
    if not bot.GRAPH_API_KEY:
        c.graph_backfill()
        assert c.users == set() and c.s["graph"].startswith("no_key")


def test_routes_direct_then_two_hop():
    c = bot.CHAINS["arbitrum"]
    r = bot.routes("0x" + "11" * 20, "0x" + "22" * 20, c, "arbitrum")
    assert [x[0] for x in r[:4]] == ["direct:500", "direct:3000", "direct:100", "direct:10000"]
    assert any(n.startswith("hop:" + c["wnative"][:6]) for n, _ in r) and any(n.startswith("hop:" + bot.USDC["arbitrum"][:6]) for n, _ in r)
    p = r[4][1]
    assert len(p) == 20 + 3 + 20 + 3 + 20 and p[:20] == bytes.fromhex("11" * 20) and p[-20:] == bytes.fromhex("22" * 20)
    # 担保・借入が中継の通貨そのものなら、その中継は使わない
    r2 = bot.routes(c["wnative"], "0x" + "22" * 20, c, "arbitrum")
    assert not any(n.startswith("hop:" + c["wnative"][:6]) for n, _ in r2)


def test_fork_market_collects_repay_and_liquidation_users_and_resumes(monkeypatch, tmp_path):
    """12-18 16:00：Seamless（サブグラフの無いフォーク）で借り手 0 人だった。Borrow に加えて Repay・LiquidationCall の相手も集め、
    さかのぼった位置と借り手をファイルに残して再起動後も続きから読む。失敗しても位置を捨てない。"""
    b = load_bot()
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "graph_backfill", lambda *a: None, raising=False)
    cfg = {"pool": "0x" + "8f" * 20, "block_sec": 0.2, "log_chunk": 10000, "chain_id": 8453,
           "router": "0x" + "26" * 20, "wnative": "0x" + "42" * 20}
    u_b, u_r, u_l = "0x" + "b1" * 20, "0x" + "c2" * 20, "0x" + "d3" * 20
    calls = []

    def get_logs(chain, addr, topic, lo, hi, depth=0):
        calls.append((topic, lo, hi))
        pad = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
        if topic == b.T_BORROW and lo <= 900_000 <= hi:
            return [{"topics": [topic, pad("0x" + "11" * 20), pad(u_b)]}]
        if topic == b.T_REPAY and lo <= 950_000 <= hi:
            return [{"topics": [topic, pad("0x" + "11" * 20), pad(u_r), pad("0x" + "99" * 20)]}]
        if topic == b.T_LIQCALL and lo <= 990_000 <= hi:
            return [{"topics": [topic, pad("0x" + "11" * 20), pad("0x" + "22" * 20), pad(u_l)]}]
        return []
    monkeypatch.setattr(b, "get_logs", get_logs)
    c = b.Chain("base@x", cfg, {}, {}, None, None)
    c.graph_backfill = lambda: None
    c.collect_borrowers(1_000_000)          # 1 回 20 チャンク × 1 万 = 20 万ブロックさかのぼる
    assert {u_b, u_r, u_l} <= c.users and c.s["borrowers"] == 3
    assert c.back == 800_001 and max(hi for _, _, hi in calls) == 1_000_000      # 12-27：起点のブロックも読む（前は抜けていた）
    assert {t for t, _, _ in calls} == {b.T_BORROW, b.T_REPAY, b.T_LIQCALL}
    # 再起動：ファイルから借り手と位置を読み、続き（80 万より前）から
    c2 = b.Chain("base@x", cfg, {}, {}, None, None)
    c2.graph_backfill = lambda: None
    calls.clear()
    c2.collect_borrowers(1_000_000)
    assert {u_b, u_r, u_l} <= c2.users and c2.back == 600_001
    assert min(lo for _, lo, _ in calls) == 600_001
    # サブグラフのある市場（本体）は Borrow だけ（呼び出しを増やさない）
    c3 = b.Chain("base", {**cfg, "graph_id": "x"}, {}, {}, None, None)
    c3.graph_backfill = lambda: None
    calls.clear()
    c3.collect_borrowers(1_000_000)
    assert {t for t, _, _ in calls} == {b.T_BORROW}


def test_send_refuses_when_profit_would_stay_in_uncashable_debt_token(monkeypatch):
    """12-18 16:55 オーナー指示：sUSDX のような閉じ込めは絶対に起こさない。利益が残る借入の資産が換金できるお金でなければ送らない。"""
    b = load_bot()
    monkeypatch.setattr(b, "rpc", lambda *a, **k: (_ for _ in ()).throw(AssertionError("RPC を呼ばずに見送る")))
    monkeypatch.setattr(b, "log_event", lambda e: None)
    c = b.Chain("base", {"pool": "0x" + "8f" * 20, "block_sec": 2, "log_chunk": 1000, "chain_id": 8453,
                         "router": "0x" + "26" * 20, "wnative": "0x4200000000000000000000000000000000000006", "l1_fee_usd": 0},
                {}, {}, None, None)
    best = {"collateral": "0x" + "aa" * 20, "debt": "0xeb6d2c72" + "00" * 16, "amount": 1, "path": "00", "profit_usd": 5.0}
    c.send(best, {"user": "0x" + "bb" * 20}, 1, 0, 3000.0)
    assert c.s.get("skip_not_cash") == 1
    assert "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913" in b.CASH_TOKENS["base"]


def _big_chain(b, monkeypatch, positions, profit, name="polygon"):
    """借り手の持ち物と「担保・額・経路 → 利益（借入の通貨。None は取り消し）」を決めた偽の市場。"""
    c = b.Chain(name, {"pool": "0x" + "79" * 20, "block_sec": 2, "log_chunk": 1000, "chain_id": 137, "router": "0x" + "68" * 20,
                       "wnative": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270", "l1_fee_usd": 0}, {}, {}, None, None)
    c.reserves = {}
    asked = []
    monkeypatch.setattr(c, "positions", lambda u: positions)

    def fake(data, override):
        coll, debt, user, amount, path, _ = b.decode(["address", "address", "address", "uint256", "bytes", "uint256"], data[4:])
        asked.append((coll, debt, amount, path))
        p = profit(coll, amount, path)
        return (b.encode(["uint256"], [p]), None) if p is not None else (None, RuntimeError("execution reverted"))
    monkeypatch.setattr(c, "_try", fake)
    return c, asked


USDT_P, WBTC_P, WETH_P = "0xc2132d05d31c914a87c6611c10748aeb04b58e8f", "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"


def test_big_debt_repays_the_size_that_earns_most(monkeypatch):
    """12-23：借金が大きい借り手は、全額・半分では値が滑って赤字でも、一部だけ返せば黒字になる（12-05 の Polygon・Optimism の 12 件中 11 件）。"""
    b = load_bot()
    debts, cols = [(USDT_P, 988_650 * 10 ** 6, 6, 10 ** 8, 988_650.0)], [(WBTC_P, 30 * 10 ** 8, 8, 43_000 * 10 ** 8, 1_297_143.0)]
    good = b.v3_path([WBTC_P, WETH_P, USDT_P], [500, 500])

    def profit(coll, amount, path):      # 5% の上乗せ − 額の 2 乗の滑り。3,000 ドル付近がいちばん良い。通るのは WETH を挟む道だけ
        usd = amount / 1e6
        got = usd * 0.05 - usd * usd * 8e-6
        return int(got * 1e6) if path == good and got > 0 else None
    c, asked = _big_chain(b, monkeypatch, (debts, cols), profit)
    best = c.simulate("0x" + "bb" * 20)
    assert best["fee"] == "hop:weth:500/500" and best["size"] == "part" and abs(best["amount"] - 3000 * 10 ** 6) <= 1
    assert abs(best["profit_usd"] - 78.0) < 0.01 and bytes.fromhex(best["path"]) == good and best["debt"] == USDT_P
    assert len(asked) == len(b.routes(WBTC_P, USDT_P, c.c, "polygon")) + len(b.HOP_FEES) + 7      # 道の全部 ＋ 通った 1 本 × 7 つの額
    assert len({a[3] for a in asked if a[2] > 1001 * 10 ** 6}) == 1


def test_big_debt_gives_up_after_the_small_probe_and_retries_soon(monkeypatch):
    """小さい額で 1 本も通らなければ、大きい額は試さない。待ちは最大 2 分（小口は今までどおり 1 時間まで）。"""
    b = load_bot()
    debts, cols = [(USDT_P, 50_000 * 10 ** 6, 6, 10 ** 8, 50_000.0)], [(WBTC_P, 2 * 10 ** 8, 8, 43_000 * 10 ** 8, 60_000.0)]
    c, asked = _big_chain(b, monkeypatch, (debts, cols), lambda *a: None)
    monkeypatch.setattr(c, "ask_quotes", lambda h: None)
    u = "0x" + "bb" * 20
    for _ in range(9):
        c.handle(u, 1)
    assert all(a[2] <= 1000 * 10 ** 6 for a in asked) and c.wait[u] == b.PARTIAL_WAIT_MAX and c.s["sim_ok"] == 0
    small = ([(USDT_P, 600 * 10 ** 6, 6, 10 ** 8, 600.0)], [(WBTC_P, 2 * 10 ** 6, 8, 43_000 * 10 ** 8, 860.0)])
    monkeypatch.setattr(c, "positions", lambda x: small)
    asked.clear()
    for _ in range(9):
        c.handle(u, 1)
    assert {a[2] for a in asked} == {600 * 10 ** 6 + 600 * 10 ** 3 + 1} and c.wait[u] == 3600      # 小口は全額だけ


def test_big_debt_prefers_cashable_debt_and_skips_tiny_collateral(monkeypatch):
    """いちばん大きい借金が換金できない通貨なら、換金できる借金（5,000 ドル以上）の方を返す。担保が 1,200 ドル未満なら試さない。"""
    b = load_bot()
    odd = "0x" + "ee" * 20
    debts = [(odd, 90_000 * 10 ** 18, 18, 10 ** 8, 90_000.0), (USDT_P, 20_000 * 10 ** 6, 6, 10 ** 8, 20_000.0)]
    cols = [(WBTC_P, 3 * 10 ** 8, 8, 43_000 * 10 ** 8, 129_000.0), (odd, 10 ** 18, 18, 10 ** 8, 1.0)]
    c, asked = _big_chain(b, monkeypatch, (debts, cols), lambda coll, amount, path: amount // 100)
    best = c.simulate("0x" + "bb" * 20)
    assert best["debt"] == USDT_P and {a[1] for a in asked} == {USDT_P} and {a[0] for a in asked} == {WBTC_P} and best["size"] == "full"
    c, asked = _big_chain(b, monkeypatch, (debts, [(WBTC_P, 10 ** 5, 8, 43_000 * 10 ** 8, 43.0)]), lambda *a: 1)
    assert c.simulate("0x" + "bb" * 20) is None and asked == [] and c.s["skip_no_coll"] == 1


def test_backfill_goes_past_30_days_and_reports_what_it_saw(monkeypatch, tmp_path):
    """12-23：30 日で止まっていた一覧の続きから、さらに古い側へ進む。ログが返った所と、見えている借金の額を成績に出す。"""
    b = load_bot()
    monkeypatch.setattr(b, "HERE", tmp_path)
    c = b.Chain("optimism", {"pool": "0x" + "79" * 20, "block_sec": 2, "log_chunk": 2000, "chain_id": 10, "router": "0x" + "68" * 20,
                             "wnative": "0x" + "42" * 20, "l1_fee_usd": 0}, {}, {}, None, None)
    head = 160_000_000
    old = head - 30 * 86400 // 2                 # 前の版が止まっていた所
    c.fwd, c.back, c._loaded = head, old, True
    user = "0x" + "ab" * 20

    def logs(chain, addr, topic, lo, hi, depth=0):
        return [{"topics": [topic, "0x0", "0x" + user[2:].rjust(64, "0"), "0x" + user[2:].rjust(64, "0")]}] if lo == old - 4000 else []
    monkeypatch.setattr(b, "get_logs", logs)
    c.collect_borrowers(head)
    assert c.back == old - 20 * 2000 and c.s["backfill_seen"] == old - 4000 and user in c.users
    acct = b.encode(["uint256"] * 6, [2000 * 10 ** 8, 1500 * 10 ** 8, 0, 8000, 7500, 103 * 10 ** 16])
    monkeypatch.setattr(b, "multicall", lambda n, calls, par=False: [(True, acct) for _ in calls])
    c.full_scan()
    assert c.s["debt_seen_usd"] == 1500 and c.watch == [user]


def test_big_debt_goes_on_after_a_landing_and_backs_off_otherwise(monkeypatch):
    """12-23：一部を取れたら待たずに次の分へ。見送り・取り消しなら 4 → 8 → … → 120 秒。小口は今までどおり 30 秒から。"""
    b = load_bot()
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    u, small = "0x" + "bb" * 20, "0x" + "cc" * 20
    c.big.add(u)
    assert c.wait_of(u) == b.PARTIAL_WAIT and c.wait_of(small) == 30
    waits = []
    monkeypatch.setattr(c, "_handle", lambda x, h: c.wait.pop(x, None))       # 試算は通ったが、送らなかった
    for _ in range(8):
        c.tried[u] = 1.0
        c.handle(u, 1)
        waits.append(c.wait_of(u))
    assert waits == [4, 8, 16, 32, 64, 120, 120, 120] and c.tried[u] == 1.0

    def land(x, h):                         # 送った後の続きは、結果を待つ側（_finish）がする
        c.wait.pop(x, None)
        c._cur["sent"] = True
        c._after(x, True, c._cur["before"])
    monkeypatch.setattr(c, "_handle", land)
    c.handle(u, 1)
    assert c.wait_of(u) == b.PARTIAL_WAIT and u not in c.tried
    c.tried[small] = 5.0
    c.handle(small, 1)
    assert c.tried[small] == 5.0 and c.wait_of(small) == 30

    def boom(x, h):
        raise RuntimeError("rpc")
    monkeypatch.setattr(c, "_handle", boom)
    try:
        c.handle(u, 1)
    except RuntimeError:
        pass
    assert c.wait_of(u) == 4


def test_send_counts_the_real_gas_when_the_cap_would_break_the_per_tx_limit(monkeypatch):
    """12-23：上限のガスで数えた費用が 1 回の上限を超えるときだけ、見積もり（eth_estimateGas）で数え直す。それでも超えるなら送らない。"""
    b = load_bot()
    asked, events = [], []
    est = {"v": 900_000}

    def rpc(chain, method, params, *a, **k):
        asked.append(method)
        if method == "eth_estimateGas":
            return hex(est["v"])
        if method == "eth_getTransactionCount":
            raise RuntimeError("ここまで来たら送る直前")
        raise AssertionError(method)
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b, "log_event", events.append)

    class L:
        def loss_today(self):
            return 0.0
    c = b.Chain("arbitrum", dict(b.CHAINS["arbitrum"]), {}, {"x_per_tx_usd": 1, "n_daily_loss_usd": 2, "max_gas_gwei": {"arbitrum": 0.5}}, L(), None)
    best = {"collateral": "0x" + "aa" * 20, "debt": "0xaf88d065e77c8cc2239327c5edb3a432268e5831", "amount": 10 ** 9, "path": "00", "profit_usd": 460.0,
            "profit": 460 * 10 ** 6, "debt_price": 10 ** 8, "debt_dec": 6}
    fee = 400_000_000      # 0.4 gwei
    ev = {"user": "0x" + "bb" * 20, "net_usd_worst": 458.0, "gas_cost_cap_usd": 1.5, "cap_gas": 2_500_000, "t_detect": 0}
    try:
        c.send(best, ev, fee, 0, 1457.0)          # 900,000 × 1.3 × 0.4 gwei × 1,457 ＝ 約 0.68 ドル
        raise AssertionError("送る直前まで進まない")
    except RuntimeError:
        pass
    assert asked == ["eth_estimateGas", "eth_getTransactionCount"]
    asked.clear()
    est["v"] = 2_000_000                          # 約 1.5 ドル：1 回の上限を超えるので送らない
    c.send(best, ev, fee, 0, 1457.0)
    assert asked == ["eth_estimateGas"] and events[-1]["event"] == "skip_gas_cost_over_per_tx_limit"
    asked.clear()
    try:
        c.send(best, {**ev, "gas_cost_cap_usd": 0.9}, fee, 0, 1457.0)      # 上限のガスでも収まるなら、前と同じく見積もりを待たない
    except RuntimeError:
        pass
    assert asked == ["eth_getTransactionCount"]


# ---- 12-23：受領書を裏で待つ ----
def _sender(b, monkeypatch, tmp_path, name="polygon", cap=2.0, receipt=None, send=None):
    """送れる借り手だけの市場。receipt(h) が受領書（None は待ち）、send(tx) が送信の返事。"""
    limits = {"x_per_tx_usd": 1, "n_daily_loss_usd": cap, "max_gas_gwei": {"polygon": 500}}
    c = b.Chain(name, dict(b.CHAINS["polygon"]), {}, limits, b.Ledger(tmp_path / "l.json"), None)
    c.contract, c.reserves = "0x" + "cc" * 20, {}
    sent = []

    def rpc(chain, method, params, *a, **k):
        if method == "eth_getTransactionCount":
            return "0x7"                      # 提供元の pending には、まだ出ていない
        if method == "eth_sendRawTransaction":
            sent.append(params[0])
            return send(params[0]) if send else "0xh%d" % params[0]["nonce"]
        if method == "eth_getTransactionReceipt":
            return receipt(params[0]) if receipt else None
        raise AssertionError(method)
    monkeypatch.setattr(b, "MODE", "send")
    monkeypatch.setattr(b, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(b, "log_event", lambda e: None)
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: tx)
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(c, "ask_quotes", lambda h: None)
    monkeypatch.setattr(c, "quotes", lambda h: (0.05, (100 * 10 ** 9, 230 * 10 ** 9, 30 * 10 ** 9)))
    monkeypatch.setattr(c, "simulate", lambda u: {"collateral": "0x" + "aa" * 20, "debt": "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359", "amount": 1,
                                                  "path": "00", "profit": 20_000_000, "profit_usd": 20.0, "debt_price": 10 ** 8, "debt_dec": 6})
    return c, sent


def _settled(c):
    import time
    for _ in range(300):
        if not c.inflight:
            return
        time.sleep(0.01)
    raise AssertionError("結果の待ちが終わらない")


# 12-27：受け取った額は受領書のログ（契約 → owner の USDC 20 ドル分）から数える
OKAY = {"status": "0x1", "gasUsed": hex(900_000), "effectiveGasPrice": hex(130 * 10 ** 9),
        "logs": [{"address": "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359", "data": "0x" + format(20_000_000, "064x"),
                  "topics": ["0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef", "0x" + "cc" * 20,
                             "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3"]}]}


def test_next_borrower_is_sent_while_the_first_receipt_is_pending(monkeypatch, tmp_path):
    import threading
    b, go = load_bot(), threading.Event()
    c, sent = _sender(b, monkeypatch, tmp_path, receipt=lambda h: OKAY if go.is_set() else None)
    for i in range(3):
        c.handle("0x%040x" % (i + 1), 1)
    assert [t["nonce"] for t in sent] == [7, 8, 9] and len(c.inflight) == 3 and c.s["landed"] == 0
    held = c.ledger.held
    assert held > 0 and c.ledger.loss_today() == held and b.outbox("polygon").wei == sum(t["gas"] * t["maxFeePerGas"] for t in sent)
    go.set()
    _settled(c)
    assert c.s["landed"] == 3 and c.ledger.loss_today() == 0 and c.ledger.held == 0 and b.outbox("polygon").wei == 0


def test_waiting_txs_count_toward_the_daily_cap(monkeypatch, tmp_path):
    """並べて送っても、全部が最悪に終わったときの合計が 1 日の上限を超えない（12-30：見込み 20 ドルの人が使ってよいのは、上限の 4 分の 1 まで）。結果が出れば実際の損だけが残る。"""
    import threading
    b, go = load_bot(), threading.Event()
    c, sent = _sender(b, monkeypatch, tmp_path, cap=0.4, receipt=lambda h: {**OKAY, "status": "0x0"} if go.is_set() else None)
    for i in range(20):
        c.handle("0x%040x" % (i + 1), 1)
        assert c.ledger.loss_today() <= 0.1
    n = len(sent)
    assert 0 < n < 20
    go.set()
    _settled(c)
    want = n * 900_000 * 130e9 / 1e18 * 0.05
    assert c.s["reverted"] == n and abs(c.ledger.loss_today() - want) < 1e-4 and c.ledger.held == 0


def test_rejected_send_frees_the_hold_and_lost_answer_is_followed_by_hash(monkeypatch, tmp_path):
    b = load_bot()

    def refused(tx):
        raise RuntimeError("insufficient funds")
    c, _ = _sender(b, monkeypatch, tmp_path, send=refused)
    try:
        c.handle("0x" + "01" * 20, 1)
        raise AssertionError("断られたことが見えない")
    except RuntimeError:
        pass
    assert c.ledger.held == 0 and not c.inflight and b.outbox("polygon").wei == 0 and c.s["sent"] == 0

    def lost(tx):
        raise TimeoutError("no answer")
    seen = []
    c, _ = _sender(b, monkeypatch, tmp_path, send=lost, receipt=lambda h: seen.append(h) or OKAY)
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: "0x02aa")
    c.handle("0x" + "01" * 20, 1)
    _settled(c)
    assert seen == ["0x" + b.kec(bytes.fromhex("02aa")).hex()] and c.s["landed"] == 1 and c.ledger.held == 0


def test_no_receipt_is_a_full_loss_and_frees_the_borrower(monkeypatch, tmp_path):
    import time
    b = load_bot()
    c, _ = _sender(b, monkeypatch, tmp_path)
    real = time.sleep
    monkeypatch.setattr(b.time, "sleep", lambda s: real(0))
    u = "0x" + "01" * 20
    c.big.add(u)
    c.handle(u, 1)
    held = c.ledger.held
    for _ in range(1000):
        if not c.inflight:
            break
        real(0.005)
    assert not c.inflight and c.ledger.held == 0 and c.wait_of(u) > b.PARTIAL_WAIT
    assert held == 0 or abs(c.ledger.loss_today() - held) < 1e-5


def test_tick_skips_waiting_borrowers_and_keeps_the_number_in_flight_small(monkeypatch, tmp_path):
    b = load_bot()
    c, _ = _sender(b, monkeypatch, tmp_path)
    c.watch = ["0x%040x" % (i + 1) for i in range(12)]
    c.last_full, b.TAG.v = 1e12, "latest"
    row = b.encode(["uint256"] * 6, [2000 * 10 ** 8, 1500 * 10 ** 8, 0, 8000, 0, 99 * 10 ** 16])
    monkeypatch.setattr(b, "live_twin", lambda n: False)
    monkeypatch.setattr(b, "head_of", lambda n: 5)
    monkeypatch.setattr(c, "read_watch", lambda w: [(True, row)] * len(w))
    got = []
    monkeypatch.setattr(c, "handle", lambda u, h: got.append(u) or c.inflight.update({u: None}))
    c.inflight[c.watch[0]] = None
    c.tick(None)
    # 12-30：同時に出しておく数を 4 → 8 にした（値下がりの日は同じブロックで何人も割れる）。8 本で止まることは変わらない
    assert got == c.watch[1:8] and len(c.inflight) == b.MAX_INFLIGHT == 8 and c.watch[9] not in c.tried


def test_two_markets_on_one_chain_share_the_nonce(monkeypatch, tmp_path):
    b = load_bot()
    c, sent = _sender(b, monkeypatch, tmp_path)
    c.handle("0x" + "01" * 20, 1)
    c2, sent2 = _sender(b, monkeypatch, tmp_path, name="polygon@other")
    c2.handle("0x" + "02" * 20, 1)
    assert [t["nonce"] for t in sent + sent2] == [7, 8]


def test_borrowers_between_scans_are_promoted_to_the_watch_list(monkeypatch, tmp_path):
    """12-23：全体の見直し（10 分おき）の間に HF が 1.05 まで下がった人を見張りに入れる。値段が動いている間は短い間隔で読む。"""
    import time
    b = load_bot()
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "MODE", "dryrun")
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    us = ["0x%040x" % (i + 1) for i in range(6)]
    hf = dict(zip(us, (1.01, 1.08, 1.12, 1.40, 1.10, 1.09)))
    debt = dict(zip(us, (100, 5000, 9000, 9000, 50, 700)))       # 5 人目は借金が小さい、4 人目は遠い
    row = lambda u: (True, b.encode(["uint256"] * 6, [int(debt[u] * 2e8), int(debt[u] * 1e8), 0, 8000, 0, int(hf[u] * 1e18)]))  # noqa: E731
    monkeypatch.setattr(b, "multicall", lambda n, calls, par=False: [row(b.decode(["address"], d[4:])[0]) for _, d in calls])
    c.users = set(us)
    c.full_scan()
    assert c.watch == [us[0]] and c.warm == [us[1], us[5], us[2]]
    j = b.json.loads((tmp_path / "watch_polygon.json").read_text())
    assert j["users"] == c.watch and j["warm"] == c.warm          # 試し打ちから本番へ渡す
    c.read_warm()
    assert c.watch == [us[0]] and c.warm_gap == b.WARM_SEC
    for u in us:
        hf[u] *= 0.96
    c.read_warm()
    assert c.watch == [us[1], us[5], us[0]] and c.warm == [us[2]] and c.warm_gap == b.WARM_FAST_SEC and c.s["warm_promoted"] == 2
    # 見張りの上限は超えない。12-27：入らなかった人は予備に残る（前は消えて、次の全体の見直しまで誰も見ていなかった）
    monkeypatch.setattr(b, "WATCH_MAX", 2)
    hf[us[2]] = 1.0
    c.hf = {u: hf[u] for u in us}
    c.read_warm()
    assert c.watch == [us[2], us[0]] and c.warm == [us[1], us[5]] and c.s["warm_promoted"] == 3
    # tick：間隔が来たときだけ裏で読む。本番が見ている市場の試し打ちは読まない
    ran = []
    b.TAG.v, c.warm, c.watch, c.last_full, c.warm_at = "latest", [us[3]], [], 1e12, 0.0
    monkeypatch.setattr(b, "head_of", lambda n: 5)
    monkeypatch.setattr(c, "read_warm", lambda: ran.append(1))
    for twin, n in ((True, 0), (False, 1), (False, 1)):
        monkeypatch.setattr(b, "live_twin", lambda n, t=twin: t)
        c.tick(None)
        time.sleep(0.05)
        assert len(ran) == n


def test_live_takes_the_warm_list_from_the_dryrun(monkeypatch, tmp_path):
    import time
    b = load_bot()
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "MODE", "send")
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    (tmp_path / "watch_polygon.json").write_text(b.json.dumps({"t": time.time(), "users": ["0xAA"], "warm": ["0xBB"]}))
    monkeypatch.setattr(b, "get_logs", lambda *a, **k: [])
    c.collect_borrowers(1000)
    assert {"0xaa", "0xbb"} <= c.users
    (tmp_path / "watch_polygon.json").write_text(b.json.dumps({"t": time.time(), "users": ["0xCC"]}))      # 前の版のファイルでも読める
    c.collect_borrowers(1001)
    assert "0xcc" in c.users


def test_same_asset_borrowers_get_a_due_time_from_interest(monkeypatch):
    """12-23：担保と借入が同じ通貨の人は利息だけで割れる。時刻を進めた読み取りから割れる時刻を出す（数えるだけ）。"""
    import time
    b = load_bot()
    monkeypatch.setattr(b, "MODE", "dryrun")
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    us = ["0x%040x" % (i + 1) for i in range(5)]
    c.reserves = {"0xusdt": (3, "0xa", "0xv", 6), "0xusdc": (5, "0xa", "0xv", 6)}
    conf = dict(zip(us, (0b11 << 6, 0b01 << 6 | 0b10 << 10, 0b11 << 6 | 0b10 << 10, 0b11 << 10, 0b11 << 6)))    # 同じ／別／担保 2 つ／同じ／同じ
    hf = {us[0]: (1.0007, 1.0000), us[3]: (1.04, 1.0399), us[4]: (1.0014, 1.0000)}       # 7 日後に 1.0 ちょうど／90 日では割れない／7 日後
    monkeypatch.setattr(b, "multicall", lambda n, calls, par=False: [(True, conf[b.decode(["address"], d[4:])[0]].to_bytes(32, "big")) for _, d in calls])
    seen = []

    def rpc(chain, method, params, *a, **k):
        assert method == "eth_call"
        later = len(params) > 2
        seen.append(params[3]["time"] if later else None)
        _, sub = b.decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))
        rows = [(True, b.encode(["uint256"] * 6, [2000 * 10 ** 8, 1163 * 10 ** 8, 0, 0, 0, int((hf[b.decode(["address"], d[4:])[0]][later]) * 1e18)])) for _, d in sub]
        return "0x" + b.encode(["(bool,bytes)[]"], [rows]).hex()
    monkeypatch.setattr(b, "rpc", rpc)
    c.watch = us
    c.due_by_interest()
    d = c.s["interest_due"]
    assert c.s["interest_same"] == 3 and [x["user"] for x in d] == [us[0], us[4]] and d[0]["asset"] == "0xusdt" and d[0]["debt_usd"] == 1163
    assert all(abs(x["due_at"] - time.time() - 7 * 86400) < 100 for x in d) and seen[0] is None and int(seen[1], 16) > time.time() + 6.9 * 86400
    # 時刻を進められない提供元（同じ HF が返る）なら、何も出さない
    for u in hf:
        hf[u] = (1.0007, 1.0007)
    c.due_by_interest()
    assert c.s["interest_due"] == [] and not c.inflight and c.s["sent"] == 0


def test_small_far_borrowers_leave_the_full_watch_list_first(monkeypatch):
    """12-23：見張りが 200 人で頭打ちのとき、借金 200 ドル未満で HF 1.01 超の人から外す。枠が足りるときは順番も中身も前と同じ。"""
    b = load_bot()
    monkeypatch.setattr(b, "MODE", "send")
    c = b.Chain("arbitrum", dict(b.CHAINS["arbitrum"]), {}, {}, None, None)
    us = ["0x%040x" % (i + 1) for i in range(5)]
    acct = dict(zip(us, ((50, 1.002), (50, 1.02), (9000, 1.03), (90, 1.04), (300, 1.045))))
    row = lambda u: (True, b.encode(["uint256"] * 6, [int(acct[u][0] * 2e8), int(acct[u][0] * 1e8), 0, 8000, 0, int(acct[u][1] * 1e18)]))  # noqa: E731
    monkeypatch.setattr(b, "multicall", lambda n, calls, par=False: [row(b.decode(["address"], d[4:])[0]) for _, d in calls])
    c.users = set(us)
    c.full_scan()
    assert c.watch == us and c.s["watch_over"] == 0 and c.s["watch_small"] == 2
    monkeypatch.setattr(b, "WATCH_MAX", 3)
    c.full_scan()
    assert c.watch == [us[0], us[2], us[4]] and c.s["watch_over"] == 2       # 1 にごく近い小さい人は残す


def test_watching_starts_before_the_slow_log_collection(monkeypatch, tmp_path):
    """12-23：再起動の直後、ログの取り込みが終わらなくても（失敗しても）、手元の一覧で見張りを始める。"""
    import time
    b = load_bot()
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "MODE", "send")
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    c.reserves = {}
    near, saved = "0x" + "aa" * 20, "0x" + "bb" * 20
    (tmp_path / "watch_polygon.json").write_text(b.json.dumps({"t": time.time(), "users": [near]}))
    c._saved_path().write_text(b.json.dumps({"back": 5, "fwd": 9, "users": [saved]}))
    row = b.encode(["uint256"] * 6, [2000 * 10 ** 8, 1500 * 10 ** 8, 0, 8000, 0, 102 * 10 ** 16])
    monkeypatch.setattr(b, "multicall", lambda n, calls, par=False: [(True, row) for _ in calls])
    seen = []

    def logs(*a, **k):
        seen.append(set(c.watch))           # ログを読み始めた時には、もう見張っている
        raise RuntimeError("slow provider")
    monkeypatch.setattr(b, "get_logs", logs)
    c.scan(100)
    assert seen == [{near, saved}] and set(c.watch) == {near, saved} and "first_watch_sec" in c.s and c.s["backfill_error"] == "slow provider"
    # 2 回目からは余分に読まない
    n = []
    monkeypatch.setattr(c, "full_scan", lambda: n.append(1))
    c.scan(101)
    assert n == [1]


def _old_pool_chain(b, monkeypatch, debts, cols, profit, cash=1 << 200, old=True):
    c, asked = _big_chain(b, monkeypatch, (debts, cols), profit)
    c.old_pool = old
    monkeypatch.setattr(c, "lend_cash", lambda a: cash)
    return c, asked


def test_old_pool_small_debt_also_tries_half(monkeypatch):
    """12-25：v3.3 より古い Pool（Extra XLend など）は半分までしか返せない。12-04 の 115.09 USDT（全額は取り消し・半分は 5.79 ドル）の形。"""
    b = load_bot()
    debts, cols = [(USDT_P, 232_870_000, 6, 10 ** 8, 232.87)], [(WETH_P, 14 * 10 ** 16, 18, 1437 * 10 ** 8, 200.5)]

    def profit(coll, amount, path):
        return 5_790_800 if amount <= 232_870_000 // 2 else None
    c, asked = _old_pool_chain(b, monkeypatch, debts, cols, profit)
    best = c.simulate("0x" + "bb" * 20)
    assert best["amount"] == 116_435_000 and abs(best["profit_usd"] - 5.7908) < 1e-6
    c, asked = _old_pool_chain(b, monkeypatch, debts, cols, profit, old=False)      # 新しい Pool は今までどおり全額だけ
    assert c.simulate("0x" + "bb" * 20) is None and {a[2] for a in asked} == {232_870_000 + 232_870 + 1}


def test_partial_when_the_pool_has_not_enough_to_lend(monkeypatch):
    """12-25：Pool の在庫 1,738 ドルに対し、半分が 2,000 ドルを超える借金。在庫の範囲で返す。在庫が足りているときは動きを変えない。"""
    b = load_bot()
    debts, cols = [(USDT_P, 4_400 * 10 ** 6, 6, 10 ** 8, 4400.0)], [(WETH_P, 4 * 10 ** 18, 18, 1437 * 10 ** 8, 5748.0)]
    cash = 1738 * 10 ** 6

    def profit(coll, amount, path):
        return amount // 50 if amount <= cash else None
    c, asked = _old_pool_chain(b, monkeypatch, debts, cols, profit, cash)
    best = c.simulate("0x" + "bb" * 20)
    assert best["amount"] == cash * 99 // 100 and best["size"] == "part"
    c, asked = _old_pool_chain(b, monkeypatch, debts, cols, lambda *a: None)
    assert c.simulate("0x" + "bb" * 20) is None and {a[2] for a in asked} == {4_400 * 10 ** 6 + 4_400_001, 2_200 * 10 ** 6}
    # 5,000 ドル以上（もともと一部だけ返す形）でも、在庫いっぱいの額を足して試す（12-04 の 0x09b7ac9c：22.18 → 37.26 ドル）
    big = [(USDT_P, 8_857_860_000, 6, 10 ** 8, 8857.86)], [(WETH_P, 63 * 10 ** 17, 18, 1437 * 10 ** 8, 9013.35)]
    c, asked = _old_pool_chain(b, monkeypatch, *big, profit, cash)
    assert c.simulate("0x" + "bb" * 20)["amount"] == cash * 99 // 100


def test_pool_revision_is_read_and_unknown_keeps_the_old_way(monkeypatch):
    b = load_bot()
    a = "0x" + "aa" * 20
    for rev, want in ((5, True), (6, False), (None, False)):
        c, _ = _big_chain(b, monkeypatch, ([], []), lambda *x: None)
        c.old_pool = None

        def call(chain, to, data, **k):
            if data[:4] == b.S_REV:
                if rev is None:
                    raise RuntimeError("no answer")
                return b.encode(["uint256"], [rev])
            return b.encode(["address[]"], [[a]]) if data[:4] == b.S_RESERVES else b.encode(["address"], [a])
        monkeypatch.setattr(b, "call", call)
        monkeypatch.setattr(b, "multicall", lambda n, calls, par=False: [(True, b.encode(["uint256"] * 15, [7] * 15)), (True, b.encode(["uint8"], [6]))])
        c.load_reserves()
        assert c.old_pool is want and c.s["old_pool"] is want
