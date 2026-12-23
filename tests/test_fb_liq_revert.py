"""bots/fb_liq_revert_base・fb_liq_revert_arb・fb_liq_revert_eth のテスト（ネットワークなし）。契約そのものは contracts/test/RevertLiquidator.t.sol を forge で動かす。"""
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITS = {"fb_liq_revert_base": "base", "fb_liq_revert_arb": "arbitrum", "fb_liq_revert_eth": "ethereum"}
FORGE, SOLC = shutil.which("forge"), shutil.which("solc")
E6 = 10 ** 6
BTC, P1, P2, P3, P4 = ("0x" + x * 20 for x in ("b7", "d1", "d2", "d3", "d4"))


@pytest.fixture(params=UNITS)
def u(request):
    spec = importlib.util.spec_from_file_location(request.param + "_unit", ROOT / "bots" / request.param / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.IDS_SEC = 0                                                   # 一覧は毎回読む（間隔を見るテストだけ戻す）
    return m


class Chain:
    """にせのチェーン。nfts：金庫が持つ番号の並び。loan：番号 → (借金, 担保, 払う額)。halt：値段の係が止まっている番号。"""

    def __init__(self, u):
        self.u, self.head, self.px, self.logs, self.down, self.sims, self.read = u, 1000, 1500.0, [], None, [], []
        self.nfts, self.loan, self.halt = [5, 6, 7], {6: (1000.0, 1100.0, 0), 7: (500.0, 900.0, 0)}, set()
        self.pos = {}
        self.profit = lambda i, r0, r1: 20 * E6
        self.pools = {(u.WETH, u.USDC): [P1, P2], (BTC, u.WETH): [P3], (BTC, u.USDC): [P4]}

    def one(self, to, d):
        u, s = self.u, "0x" + d[:4].hex()
        n = [int.from_bytes(d[4 + 32 * i:36 + 32 * i], "big") for i in range((len(d) - 4) // 32)]
        if to == u.ETH_USD_FEED:
            return True, encode(["uint256"] * 5, [1, int(self.px * 1e8), 1, 1, 1])
        if to == u.VAULT and s == u.S_VINFO:
            return True, encode(["uint256"] * 6, [int(sum(x[0] for x in self.loan.values()) * E6), 0, 0, 0, 0, 0])
        if to == u.NFT and s == u.S_BAL:
            return True, encode(["uint256"], [len(self.nfts)])
        if to == u.NFT and s == u.S_IDX:
            return (True, encode(["uint256"], [self.nfts[n[1]]])) if n[1] < len(self.nfts) else (False, b"")
        if to == u.NFT and s == u.S_POS:
            t0, t1 = self.pos.get(n[0], (u.WETH, u.USDC))
            return True, encode(["uint256", "address", "address", "address", "uint256"], [0, t0, t0, t1, 3000])
        if to == u.VAULT and s == u.S_LOANS:
            return True, encode(["uint256"], [1 if n[0] in self.loan else 0])
        if to == u.VAULT and s == u.S_INFO:
            self.read.append(n[0])
            if n[0] in self.halt:
                return False, bytes.fromhex(u.sel("PriceDifferenceExceeded()")[2:])
            debt, coll, cost = self.loan.get(n[0], (0, 0, 0))
            return True, encode(["uint256"] * 5, [int(debt * E6), int(coll * 2 * E6), int(coll * E6), int(cost * E6), int(cost * 1.02 * E6)])
        if to in u.FACTORIES:
            a, b = ("0x" + format(x, "040x") for x in n[:2])
            ps = self.pools.get((a, b), []) if to == u.FACTORIES[0] else []
            k = u.FEES.index(n[2])
            return True, encode(["address"], [ps[k] if k < len(ps) else u.ZERO])
        if s == u.S_BAL:                                            # プールの深さ：P2 がいちばん深い
            return True, encode(["uint256"], [{P2: 9, P1: 5}.get("0x" + format(n[0], "040x"), 3)])
        raise AssertionError((to, s))

    def rpc(self, method, params, timeout=20):
        u = self.u
        if self.down:
            raise u.RpcError(self.down)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)
        if method == "eth_estimateGas":
            return hex(700_000)
        if method == "eth_getLogs":
            f = params[0]
            return [x for x in self.logs if int(f["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(f["toBlock"], 16)]
        assert method == "eth_call"
        tx = params[0]
        data = bytes.fromhex(tx["data"][2:])
        if tx["to"] == u.MULTICALL3:
            arg = decode(["(address,bool,bytes)[]"], data[4:])[0]
            return "0x" + encode(["(bool,bytes)[]"], [[self.one(a.lower(), d) for a, _, d in arg]]).hex()
        assert tx["to"] == u.DRY_ADDR and tx["from"] == u.DRY_OWNER and params[2] == u.override() and tx["data"].startswith(u.SEL_LIQ)
        a = args(u, tx["data"])
        self.sims.append(a)
        p = self.profit(a[0], a[4], a[5])
        if isinstance(p, str):
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": p})
        return hex(p)


def args(u, data):
    return decode(["uint256", "address", "address", "uint256", u.HOPS, u.HOPS, "uint256"], bytes.fromhex(data[10:]))


@pytest.fixture
def ch(u, monkeypatch):
    c = Chain(u)
    monkeypatch.setattr(u, "rpc", c.rpc)
    return c


def run(u, st, ch, n=1):
    for _ in range(n):
        r = u.step(st)
        ch.head += 10
    return r


def test_finds_borrowers_from_the_vault_without_logs(u, ch):
    st = {}
    r = run(u, st, ch, 2)
    assert set(st["loans"]) == {"6", "7"} and r["errors"] == 0 and r["debt_usd_seen"] == r["debt_usd_market"] == 1500
    assert r["nearest"][0] == {"id": "6", "hf": 1.1, "debt_usd": 1000.0} and r["fail_kind"] == {"no_opportunity": 1}
    ch.nfts.append(9)
    ch.loan[9] = (300.0, 330.0, 0)
    ch.loan.pop(6)                                                  # 返した人は消え、新しく借りた人が入る
    run(u, st, ch, 2)
    assert set(st["loans"]) == {"7", "9"}


def test_walks_all_nfts_in_slices(u, ch):
    u.IDS_CHUNK, u.IDS_CHUNKS = 10, 2
    ch.nfts = list(range(100, 145))
    ch.loan = {101: (100.0, 200.0, 0), 118: (100.0, 200.0, 0), 144: (100.0, 200.0, 0)}
    st = {}
    run(u, st, ch)
    assert set(st["loans"]) == {"101", "144"}                      # 先頭の 1 区切りと、いちばん後ろ（新しい人）
    run(u, st, ch)
    assert set(st["loans"]) == {"101", "118", "144"}
    assert run(u, st, ch, 4)["laps"] == 1


def test_only_near_borrowers_are_read_every_run(u, ch):
    st = {}
    run(u, st, ch, 2)
    ch.read.clear()
    run(u, st, ch)
    assert ch.read == [6]                                           # 割合 1.8 の人は毎回は読まない
    ch.px *= 0.985
    ch.read.clear()
    run(u, st, ch)
    assert sorted(ch.read) == [6, 7]                                # 値段が 1% 動いたら全員


def test_open_loan_counts_once_and_resends(u, ch, monkeypatch):
    st = {}
    run(u, st, ch, 2)
    ch.loan[6] = (1000.0, 990.0, 970.0)
    r = run(u, st, ch)
    assert r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1 and r["intents"][0]["chain"] == u.CHAIN
    a = args(u, r["intents"][0]["data"])
    assert a[0] == 6 and a[1:3] == (u.WETH, u.USDC) and a[3] == 970 * E6 + 970_000 + 1 and a[5] == () and a[6] == 10 * E6
    assert a[4] == ((P2, u.USDC),)                                  # いちばん深いプール
    r = run(u, st, ch)
    assert r["positive"] == 0 and "intents" not in r and r["sim_positive_now"] == 1
    st["open"]["6"]["t"] -= u.RESEND_SEC
    r = run(u, st, ch)
    assert r["positive"] == 0 and len(r["intents"]) == 1            # まだ開いている：依頼は出し直すが、数えない
    ch.loan[6] = (1000.0, 1100.0, 0)
    run(u, st, ch)
    assert st["open"] == {}


def test_intent_is_handed_over_before_slow_reads(u, ch, monkeypatch):
    """依頼が出来た回は、ログと一覧を読まずに返す。次の回で読む（見比べは取りこぼさない）。"""
    st, asked = {}, []
    run(u, st, ch, 2)
    monkeypatch.setattr(u, "refresh_ids", lambda *a: asked.append("ids"))
    real = u.takes_since
    monkeypatch.setattr(u, "takes_since", lambda *a: asked.append("logs") or real(*a))
    ch.loan[6] = (1000.0, 990.0, 970.0)
    r = run(u, st, ch)
    assert len(r["intents"]) == 1 and asked == []
    run(u, st, ch)
    assert asked == ["logs", "ids"]


def test_list_is_reread_only_every_interval(u, ch, monkeypatch):
    u.IDS_SEC, n = 20, []
    real = u.refresh_ids
    monkeypatch.setattr(u, "refresh_ids", lambda *a: n.append(1) or real(*a))
    st = {}
    run(u, st, ch, 3)
    assert len(n) == 1
    st["ids_t"] -= 20
    run(u, st, ch)
    assert len(n) == 2


def test_picks_the_better_route_and_two_sided_lp(u, ch):
    st = {}
    run(u, st, ch, 2)
    ch.pos[6] = (u.WETH, BTC)
    ch.loan[6] = (1000.0, 990.0, 970.0)
    val = {P2: 0, P1: 5 * E6, P4: 0, P3: 7 * E6}
    ch.profit = lambda i, r0, r1: 10 * E6 + val[r0[0][0]] + val[r1[0][0]]
    r = run(u, st, ch)
    a = args(u, r["intents"][0]["data"])
    assert a[4] == ((P1, u.USDC),) and a[5] == ((P3, u.WETH), (P2, u.USDC)) and r["candidates"][0]["profit_usdc"] == 22
    assert len(ch.sims) == 3                                        # 全部の組（2 × 2）は試さない


def test_halted_price_is_not_healthy(u, ch):
    st = {}
    run(u, st, ch, 2)
    ch.halt = {7}
    ch.px *= 0.9
    r = run(u, st, ch)
    assert r["halted_now"] == 1 and "7" in st["loans"] and r["debt_usd_seen"] == 1500 and r["errors"] == 0
    ch.read.clear()
    run(u, st, ch)
    assert 7 in ch.read                                             # 割合 1.8 でも、止まっている間は毎回聞く
    ch.halt, ch.loan[7] = set(), (500.0, 480.0, 470.0)
    r = run(u, st, ch)
    assert r["positive"] == 1 and r["candidates"][0]["id"] == "7" and "halted" not in st["loans"]["7"]


def test_losses_and_reverts_are_not_counted(u, ch):
    st = {}
    run(u, st, ch, 2)
    ch.loan[6] = (1000.0, 990.0, 970.0)
    ch.profit = lambda *a: 1000                                     # 0.001 ドル：ガス代（0.0105 ドル）に届かない
    r = run(u, st, ch)
    assert r["fail_kind"] == {"sim_negative": 1} and r["positive"] == 0 and "intents" not in r
    ch.profit = lambda *a: u.sel("SwapShort(uint256,uint256)") + "00" * 64
    r = run(u, st, ch)
    assert r["fail_kind"] == {"sim_revert_swap": 1} and r["candidates"][0]["why"] == "SwapShort" and r["errors"] == 0
    ch.pos[6] = ("0x" + "77" * 20, u.USDC)                          # 売り場の無い通貨
    assert run(u, st, ch)["fail_kind"] == {"no_route": 1}
    ch.loan[6] = (10.0, 9.9, 9.7)                                   # 20 USDC より小さい借金
    assert run(u, st, ch)["opportunities"] == 0


def test_races(u, ch):
    st = {}
    run(u, st, ch, 2)
    ch.loan[6] = (1000.0, 990.0, 970.0)
    run(u, st, ch)
    log = lambda i, b: {"topics": [u.T_LIQ, "0x" + u.num(i)], "blockNumber": hex(b), "transactionHash": "0xaa",  # noqa: E731
                        "data": "0x" + encode(["address", "address"] + ["uint256"] * 6, [BTC, BTC, 1, 970 * E6, 1, 1, 0, 0]).hex()}
    ch.logs = [log(6, ch.head - 5), log(7, ch.head - 4), log(99, ch.head - 3)]
    r = run(u, st, ch)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1}
    assert r["last_takes"][0]["by"] == BTC and r["last_takes"][0]["paid_usd"] == 970 and r["top_liquidators"] == [(BTC, 3)]


def test_dead_rpc_is_an_error_and_keeps_the_list(u, ch):
    st = {}
    run(u, st, ch, 2)
    ch.down = {"code": -32005, "message": "no capacity for lane paper"}
    r = run(u, st, ch)
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "last_error" in r and set(st["loans"]) == {"6", "7"}


def test_min_profit(u):
    assert u.min_profit_for(10 * E6, .05) == 5 * E6 and u.min_profit_for(100_000, .05) == 75_001 and u.min_profit_for(50_000, .05) == 50_000


def test_units_differ_only_in_chain_values():
    srcs = [(ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8") for n in UNITS]
    cut = [re.sub(r"# ---- チェーンごとの値.*?# ---- ここまで ----", "", s, flags=re.S).replace(n, "X", 1) for s, n in zip(srcs, UNITS)]
    # 先頭の 1 行（単位の名前）だけは違ってよい
    assert len({c.split("\n", 1)[1] for c in cut}) == 1
    assert len({(ROOT / "bots" / n / "live" / "Contract.sol").read_bytes().replace(b"\r\n", b"\n") for n in UNITS}) == 1


def test_source_gate_and_live_files(u):
    from agents_ds.builder import check_code
    from live import ai_live
    d = ROOT / "bots" / u.NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and "8545/live" not in src and not re.search("private_key|secret|mnemonic", src)
    assert u.CHAIN == UNITS[u.NAME] and u.RELAY.endswith("/paper/" + u.CHAIN)
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    tx = {"base": "0xd3a9ef9bfb12c9a56447bd6e31fca693dd65429aa77b4b33e417c5b03a7235e5", "arbitrum": "0xde2554ec16adc57379a11bb0ead61c110d22f2c36c7584b744f4f97765ca0580",
          "ethereum": "0xae72fd3ebe714d523268b6c5fc21ad77bfe51496fc1ee59b48be39ca10f3558d"}[u.CHAIN]
    for must in ("0x862a6d56013c803d3a07b180882898bbf60aceaa", tx):
        assert must in src and must in man
    sol = (d / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert ai_live.static_check(sol, cfg["entry"]) == [] and cfg["guarantor"] == "flashloan_revert" and cfg["chains"] == [u.CHAIN]
    assert ai_live.selector_of(sol, cfg["entry"]) == u.SEL_LIQ
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MORPHO, u.VAULT, u.USDC]
    assert u.USDC in {k.lower() for k in ai_live.CASH[u.CHAIN]}              # 利益が換金できるお金で残る


@pytest.mark.skipif(not SOLC, reason="solc が無い")
def test_embedded_bytecode_matches_source(u):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin-runtime", str(ROOT / "bots" / u.NAME / "live" / "Contract.sol")],
                         capture_output=True, text=True, check=True).stdout
    now = next(v["bin-runtime"] for k, v in json.loads(out)["contracts"].items() if k.endswith(":RevertLiquidator"))
    assert u.RUNTIME[2:-106] == now[:-106] and len(now) > 5000               # 末尾はメタデータ


@pytest.mark.skipif(not FORGE, reason="forge が無い")
def test_contract_with_forge(tmp_path):
    shutil.copytree(ROOT / "bots" / "fb_liq_revert_base", tmp_path / "x", ignore=shutil.ignore_patterns("out", "cache"))
    p = subprocess.run([FORGE, "test"], cwd=tmp_path / "x", capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 0 and "10 passed; 0 failed" in p.stdout, (p.stdout + p.stderr)[-1500:]
