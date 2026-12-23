"""fb_liq_comp2_manta_033f（Manta Pacific の sbSTONE の清算、paper のみ）のテスト。ネットワークなし。

契約は fb_liq_venus_zksync の live/Contract.sol と同じ実行後バイトコード（そちらのテストが anvil で動かしている）。
ここでは、同じバイトコードであること・calldata・ログの読み方・返済額・見比べ・step() の流れを、偽の RPC で確かめる。
数字は 12-24 に公開 RPC で読んだ本物の値（ブロック 10381798〜10381799）。
"""
import importlib.util
import re
import sys
from pathlib import Path

import pytest
from eth_abi import decode, encode

UNIT = "fb_liq_comp2_manta_033f"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
SRC = (UNITDIR / "unit.py").read_text(encoding="utf-8")
BORROWER = "0xf5a1970a15b8f59f298465f97bd319b825a81a77"
OTHER = "0x" + "11" * 20
DUST = "0x" + "22" * 20
EX = 415334234902412400245105637          # exchangeRateStored（12-24）
PRICE = 2385876605009244181944            # oracle.getUnderlyingPrice(sbSTONE)
ORACLE = "0x2b6647f63cab5cdc6a17d5ea7ca84c9ea6e2c0a8"


# ---------- 形 ----------

def test_shape_and_rules():
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/manta"
    low = SRC.lower()
    for bad in ("private_key", "secret", "mnemonic", "8545/live", "8545/research"):
        assert bad not in low
    assert not re.search(r"^\s*(from|import)\s+(bots|quantdesk|live|runner)\b", SRC, re.M)
    assert not (UNITDIR / "live").exists()          # paper のみ（STONE は換金できるお金の表に無い）
    assert u.EVIDENCE_TX in SRC and u.EARNERS[0] in SRC
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    assert "name: " + UNIT in man and "chain: manta" in man and "interval_sec: 30" in man and u.EVIDENCE_TX in man


def test_dry_addr_is_unique():
    used = []
    for p in (ROOT / "bots").glob("fb_*/unit.py"):
        if p.parent.name == UNIT:
            continue
        m = re.search(r'^DRY_ADDR = "(0x[0-9a-fA-F]{40})"', p.read_text(encoding="utf-8"), re.M)
        if m:
            used.append(m.group(1).lower())
    assert u.DRY_ADDR.lower() not in used


def test_runtime_is_the_tested_contract():
    """実行後バイトコードは fb_liq_venus_zksync のもの（そちらのテストがソースからコンパイルし直して比べ、anvil で動かしている）。"""
    other = (ROOT / "bots" / "fb_liq_venus_zksync" / "unit.py").read_text(encoding="utf-8")
    assert 'RUNTIME = "%s"' % u.RUNTIME in other
    for name in ("uniswapV3FlashCallback(uint256,uint256,bytes)", "liquidate(address,address,address,address,uint256,(address,uint8,address)[],uint256)"):
        assert u.sel(name).hex() in u.RUNTIME


def test_topics_match_real_logs():
    # 12-24 に eth_getLogs で実際に返った topic0
    assert u.T_LIQ == "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"
    assert u.T_REPAY.startswith("0x1a2a22cb03")
    assert u.T_BORROW == "0x13ed6866d4e1ee6da46f845c46d7e54120883d75c5ea9a2dacc1c4ca8984ab80"


def liq_log(liquidator, borrower, repay, block, tx="0x" + "ab" * 32):
    data = encode(["address", "address", "uint256", "address", "uint256"], [liquidator, borrower, repay, u.CTOKEN, 525263707])
    return {"topics": [u.T_LIQ], "data": "0x" + data.hex(), "blockNumber": hex(block), "transactionHash": tx}


def test_parse_log_shapes():
    k, user, liq, repay = u.parse_log(liq_log(u.EARNERS[0], BORROWER, 202 * 10**15, 10381799))
    assert (k, user, liq, repay) == ("liq", BORROWER, u.EARNERS[0], 202 * 10**15)
    rep = encode(["address", "address", "uint256", "uint256", "uint256"], [OTHER, BORROWER, 5, 6, 7])
    assert u.parse_log({"topics": [u.T_REPAY], "data": "0x" + rep.hex()})[:2] == ("repay", BORROWER)
    bor = encode(["address", "uint256", "uint256", "uint256"], [BORROWER, 5, 6, 7])
    assert u.parse_log({"topics": [u.T_BORROW], "data": "0x" + bor.hex()})[:2] == ("borrow", BORROWER)
    idx = {"topics": [u.T_BORROW, "0x" + "0" * 24 + BORROWER[2:]], "data": "0x" + bor[32:].hex()}
    assert u.parse_log(idx)[:2] == ("borrow", BORROWER)
    assert u.parse_log({"topics": [u.T_LIQ], "data": "0x"})[1] is None


def test_liq_data_is_the_live_call():
    d = u.liq_data(BORROWER, 202 * 10**15, 7)
    assert d[:4] == u.S_LIQUIDATE
    pool, c_debt, c_coll, user, amount, route, min_profit = decode(
        ["address", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], d[4:])
    assert (pool, c_debt, c_coll, user) == (u.FLASH_POOL, u.CTOKEN, u.CTOKEN, BORROWER)
    assert amount == 202 * 10**15 and route == () and min_profit == 7
    ov = u.dry_override()[u.DRY_ADDR]
    assert ov["code"] == u.RUNTIME and ov["stateDiff"]["0x" + "0" * 63 + "1"].endswith(u.COMPTROLLER[2:])


def test_max_repay_matches_the_earner():
    # 1 つ前のブロックの借金 0.404148852 STONE・sbSTONE 1,390,103,891。相手は 0.202 を返した（上限 0.202074）
    r = u.max_repay(404148852192970986, 1390103891, EX, 5 * 10**17, 108 * 10**16)
    assert 0.2019e18 < r <= 404148852192970986 // 2
    # 担保が少ない人は、担保で受け取れる分まで
    r2 = u.max_repay(404148852192970986, 100_000_000, EX, 5 * 10**17, 108 * 10**16)
    assert r2 < 100_000_000 * EX // 10**18 * 100 // 108
    assert u.max_repay(0, 1, EX, 5 * 10**17, 108 * 10**16) == 0


def test_usd_net_eta_race():
    assert abs(u.usd(10031320203128173, PRICE) - 23.93) < 0.01          # 再現した利益 0.01003132 STONE
    cost, net = u.net_usd(23.93, 442_111, u.EARNER_BID_WEI, 2385.88)    # 相手と同じ入札なら約半分がガス代
    assert 12.5 < cost < 13.1 and 10.8 < net < 11.5
    cost2, _ = u.net_usd(23.93, 442_111, 1_181_118, 2385.88)
    assert cost2 < 0.02
    assert u.eta_sec(0.000857, 0.0001715) == pytest.approx(5.0, abs=0.01)
    assert u.eta_sec(1.0, 0) is None and u.eta_sec(1.0, None) is None and u.eta_sec(-1.0, 0.5) == 0.0
    assert u.race_verdict(None, 100) == "lost_race" and u.race_verdict(100, 100) == "lost_race"
    assert u.race_verdict(100, 101) == "unknown" and u.race_verdict(100, 102) == "won_race"


def test_classify_revert():
    e = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x1429a2f2" + "0" * 63 + "3"})   # 12-24 の本物の返事（まだ健全）
    assert u.classify_revert(e) == ("sim_revert_protocol", u.NOT_YET)
    assert u.classify_revert(u.RpcError({"message": "execution reverted"}))[0] == "sim_revert_protocol"
    assert u.classify_revert(u.RpcError({"message": "connection reset"}))[0] == "rpc_denied"
    assert u.rpc_kind(u.RpcError({"message": "query exceeds max block range 100000"})) == "rpc_range"
    assert u.sel("LiquidateFailed(uint256)").hex() != "1429a2f2"      # 契約の取り消しとは別物


# ---------- 偽の RPC で step() ----------

class Chain:
    def __init__(self):
        self.block, self.ts = 10_400_000, 1_798_200_000
        self.acct = {}        # 借り手 -> [余裕, 不足, sbSTONE, 借金]
        self.logs = []
        self.profit = {}      # 借り手 -> 今の時刻で通る利益
        self.profit_ahead = {}  # 借り手 -> 時刻を 1 ブロック進めると通る利益
        self.sims, self.calls, self.time_override_ok = [], [], True

    def rpc(self, method, params, timeout=20):
        self.calls.append(method)
        if method == "eth_getBlockByNumber":
            return {"number": hex(self.block), "timestamp": hex(self.ts)}
        if method == "eth_gasPrice":
            return hex(1_181_118)
        if method == "eth_estimateGas":
            return hex(450_000)
        if method == "eth_getTransactionByHash":
            return {"gasPrice": hex(u.EARNER_BID_WEI)}
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.CTOKEN and f["topics"] == [[u.T_BORROW, u.T_REPAY, u.T_LIQ]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi]
        assert method == "eth_call"
        tx = params[0]
        assert "gas" in tx and params[1] == "latest"
        to, data = tx["to"], bytes.fromhex(tx["data"][2:])
        if to == u.COMPTROLLER:
            if data[:4] == u.sel("closeFactorMantissa()"):
                return "0x" + encode(["uint256"], [5 * 10**17]).hex()
            if data[:4] == u.sel("liquidationIncentiveMantissa()"):
                return "0x" + encode(["uint256"], [108 * 10**16]).hex()
            return "0x" + encode(["address"], [ORACLE]).hex()
        if to == ORACLE:
            assert data == u.S_PRICE + encode(["address"], [u.CTOKEN])
            return "0x" + encode(["uint256"], [PRICE]).hex()
        if to == u.MULTICALL3:
            assert data[:4] == u.S_AGG3
            calls = decode(["(address,bool,bytes)[]"], data[4:])[0]
            assert calls[0][0] == u.CTOKEN and calls[0][2] == u.S_ACCRUE      # 先に利息を足す
            out = [(True, encode(["uint256"], [0]))]
            for tgt, _allow, cd in calls[1:]:
                user = "0x" + cd[16:36].hex()
                a = self.acct.get(user, [0, 0, 0, 0])
                if tgt == u.COMPTROLLER:
                    assert cd[:4] == u.S_LIQUIDITY
                    out.append((True, encode(["uint256"] * 3, [0, a[0], a[1]])))
                else:
                    assert tgt == u.CTOKEN and cd[:4] == u.S_SNAPSHOT
                    out.append((True, encode(["uint256"] * 4, [0, a[2], a[3], EX])))
            return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
        assert to == u.DRY_ADDR and tx["from"] == u.DRY_OWNER and data[:4] == u.S_LIQUIDATE
        assert params[2][u.DRY_ADDR]["code"] == u.RUNTIME
        user = decode(["address", "address", "address", "address", "uint256"], data[4:164])[3]
        ahead = len(params) > 3
        if ahead:
            assert int(params[3]["time"], 16) == self.ts + u.BLOCK_SEC
            if not self.time_override_ok:
                raise u.RpcError({"code": -32602, "message": "too many arguments, want at most 3"})
        self.sims.append((user, ahead))
        p = (self.profit_ahead if ahead else self.profit).get(user)
        if p is None:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x1429a2f2" + "0" * 63 + "3"})
        return "0x" + encode(["uint256"], [p]).hex()

    def tick(self, blocks=3):
        self.block += blocks
        self.ts += blocks * u.BLOCK_SEC


@pytest.fixture()
def chain(monkeypatch):
    c = Chain()
    clock = {"t": 1000.0}
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u, "nap", lambda s: clock.__setitem__("t", clock["t"] + s))
    monkeypatch.setattr(u.time, "time", lambda: clock["t"])
    c.clock = clock
    return c


def run(chain, state, blocks=3):
    r = u.step(state)
    chain.tick(blocks)
    chain.clock["t"] += blocks * u.BLOCK_SEC
    return r


def test_step_quiet_market_shows_eta(chain):
    chain.acct[BORROWER] = [117 * 10**18, 0, 864840184, 202150774486946018]
    st = {}
    r = run(chain, st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["borrowers"] == 1 and r["with_debt"] == 1 and r["sized_debt"] == 1
    assert r["stone_usd"] == 2385.88 and r["nearest"] == []
    chain.acct[BORROWER][0] -= 3 * 10**16          # 30 秒で 0.03 ドル減った
    r = run(chain, st)
    assert r["nearest"][0]["user"] == BORROWER and 110_000 < r["nearest"][0]["eta_sec"] < 125_000
    assert r["opportunities"] == 0 and chain.sims == [] and r["fail_kind"] == {}
    assert r["scanned_from"] < 10_400_000 - u.FWD_START          # 古い側へも読み進めている


def test_step_underwater_counts_once_then_won_race(chain):
    chain.acct[BORROWER] = [0, 5 * 10**15, 1390103891, 404148852192970986]
    chain.profit[BORROWER] = 10031320203128173
    st = {}
    r = run(chain, st)
    assert r["errors"] == 0 and r["opportunities"] == 1 and r["positive"] == 1 and r["sim_positive_step"] == 1
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["ahead"] is False and c["gas"] == 450_000 and c["gas_src"] == "estimate"
    assert 23.8 < r["est_net_usd"] < 23.93 and 10.0 < c["net_at_earner_bid_usd"] < 11.5
    assert 0.2019e18 < int(c["repay"]) <= 404148852192970986 // 2
    seen = c["block"]
    r = run(chain, st)                                   # 同じ機会は数え直さない
    assert r["opportunities"] == 0 and r["est_net_usd"] == 0 and r["candidates"][0]["result"] == "already_counted" and r["open"] == 1
    # 別の人が、こちらが見た 4 ブロック後に取った
    chain.logs.append(liq_log(u.EARNERS[0], BORROWER, 202 * 10**15, seen + 4))
    chain.acct[BORROWER] = [117 * 10**18, 0, 864840184, 202150774486946018]
    chain.profit.clear()
    r = run(chain, st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["open"] == 0
    assert r["last_winner"]["verdict"] == "won_race" and r["last_winner"]["earner"] is True and r["last_winner"]["gas_gwei"] == 12.1245
    r = run(chain, st)                                   # 同じログは 2 度数えない
    assert r["race_cum"]["won_race"] == 1


def test_step_ahead_simulation_one_block_before(chain):
    chain.acct[BORROWER] = [10**16, 0, 1390103891, 404148852192970986]
    st = {}
    run(chain, st, blocks=1)
    chain.acct[BORROWER][0] = 857384254677225            # 10 秒で 0.0091 ドル減った → あと 1 秒足らずで割れる
    chain.profit_ahead[BORROWER] = 10031320203128173
    r = run(chain, st, blocks=1)
    assert r["opportunities"] == 1 and r["positive"] == 1
    c = r["candidates"][0]
    assert c["ahead"] is True and c["gas_src"] == "fallback" and c["gas"] == u.GAS_FALLBACK and c["eta_sec"] < 10
    assert (BORROWER, True) in chain.sims
    # 見た次のブロックで取られた＝同じブロックの取り合い（unknown）
    chain.logs.append(liq_log(u.EARNERS[0], BORROWER, 202 * 10**15, c["block"] + 1))
    chain.acct[BORROWER] = [117 * 10**18, 0, 864840184, 202150774486946018]
    run(chain, st)
    r = run(chain, st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 1} and r["open"] == 0


def test_step_not_yet_is_polled_and_not_a_failure(chain):
    chain.acct[BORROWER] = [10**16, 0, 1390103891, 404148852192970986]
    st = {}
    run(chain, st, blocks=1)
    chain.acct[BORROWER][0] = 5 * 10**15                 # 10 秒で 0.005 ドル → あと 10 秒
    r = run(chain, st, blocks=1)
    assert r["opportunities"] == 0 and r["polls"] >= 3 and r["fail_kind"] == {}
    assert r["candidates"][0]["revert"] == u.NOT_YET
    assert len([s for s in chain.sims if s == (BORROWER, True)]) >= 4


def test_step_time_override_refused_is_recorded(chain):
    chain.time_override_ok = False
    chain.acct[BORROWER] = [10**16, 0, 1390103891, 404148852192970986]
    st = {}
    run(chain, st, blocks=1)
    chain.acct[BORROWER][0] = 5 * 10**15
    r = run(chain, st, blocks=1)
    assert r["opportunities"] == 0 and r["errors"] == 0 and r["fail_kind"].get("rpc_denied", 0) >= 1


def test_step_lost_race_and_dust_and_old_logs(chain):
    chain.acct[BORROWER] = [117 * 10**18, 0, 864840184, 202150774486946018]
    chain.acct[DUST] = [0, 10**12, 1404, 528464854556]   # 返済 2.6e-7 STONE（塵）
    chain.logs.append(liq_log(u.EARNERS[0], OTHER, 202 * 10**15, chain.block - 50, tx="0x" + "01" * 32))   # 動き始める前
    chain.logs.append(liq_log(u.EARNERS[1], DUST, 528464854556, chain.block - 40, tx="0x" + "02" * 32))
    st = {}
    r = run(chain, st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0} and r["borrowers"] == 3
    assert r["candidates"][0]["user"] == DUST and r["candidates"][0]["result"] == "dust_skipped" and r["opportunities"] == 0
    chain.logs.append(liq_log(u.EARNERS[0], OTHER, 202 * 10**15, chain.block - 1, tx="0x" + "03" * 32))    # 見る前に取られた
    chain.logs.append(liq_log(u.EARNERS[1], DUST, 264232427278, chain.block - 1, tx="0x" + "04" * 32))     # 塵は数えない
    chain.tick(2)
    r = run(chain, st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["dust_liq_seen"] == 1
    assert r["last_winner"]["verdict"] == "lost_race" and r["est_net_usd"] == 0 and r["positive"] == 0


def test_step_rpc_error_is_counted(chain, monkeypatch):
    def boom(method, params, timeout=20):
        raise u.RpcError({"message": "connection refused"})
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["opportunities"] == 0


def test_market_config_bad(chain, monkeypatch):
    real = chain.rpc

    def zero_price(method, params, timeout=20):
        if method == "eth_call" and params[0]["to"] == ORACLE:
            return "0x" + "0" * 64
        return real(method, params, timeout)
    monkeypatch.setattr(u, "rpc", zero_price)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"market_config_bad": 1}


# ---------- 12-24：読み取りの 1 回の人数（3,000,000 ガスを超えて 28 回中 26 回断られた） ----------

def _fake_multicall(monkeypatch, limit):
    """limit 人より多い読み取りを「out of gas」で断る偽の call。読んだ人数の列を返す。"""
    sizes = []

    def fake(to, data, frm=None, override=None, block_override=None):
        calls = decode(["(address,bool,bytes)[]"], bytes(data)[4:])[0]
        n = (len(calls) - 1) // 2
        sizes.append(n)
        assert calls[0][2] == u.S_ACCRUE                       # どの回も先に利息を足す
        if n > limit:
            raise u.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 3000000"})
        rows = [(True, b"")]
        for _ in range(n):
            rows.append((True, encode(["uint256", "uint256", "uint256"], [0, 5, 0])))
            rows.append((True, encode(["uint256", "uint256", "uint256", "uint256"], [0, 7, 9, EX])))
        return encode(["(bool,bytes)[]"], [rows])
    monkeypatch.setattr(u, "call", fake)
    return sizes


def test_read_accounts_chunk_is_small(monkeypatch):
    sizes = _fake_multicall(monkeypatch, 10**9)
    users = ["0x" + ("%040x" % i) for i in range(1, 31)]
    got = u.read_accounts(users)
    assert u.MC_CHUNK <= 15 and max(sizes) <= u.MC_CHUNK and sum(sizes) == 30
    assert set(got) == set(users) and got[users[0]] == (5, 0, 7, 9, EX)


def test_read_accounts_splits_on_out_of_gas(monkeypatch):
    sizes = _fake_multicall(monkeypatch, 4)
    users = ["0x" + ("%040x" % i) for i in range(1, 31)]
    got = u.read_accounts(users)
    assert set(got) == set(users)                              # 半分に割って全員を読み切る
    assert any(n > 4 for n in sizes) and all(n <= 4 for n in sizes if n in (1, 2, 3, 4))


def test_read_accounts_one_user_out_of_gas_is_raised(monkeypatch):
    _fake_multicall(monkeypatch, 0)
    with pytest.raises(u.RpcError):
        u.read_accounts(["0x" + "33" * 20])
