"""bots/fb_arb_cycle_base_8a7c のテスト。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は手元の EVM（py-evm。無ければ飛ばす）に、
貸し手・プール・まねる相手のまね（contracts/test/Mocks.sol を solc 0.8.24 で作った Mocks.json）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で動かす。ソースとの一致は solc があるときだけ確かめる。
"""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_arb_cycle_base_8a7c"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
SOLC = tool("solc")
need_solc = pytest.mark.skipif(not SOLC, reason="solc が無い")
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18
SENDER = "0x%040x" % 0x5E4D       # 送信者は名簿に無いので、にせの送信者で試す
USDC = next(a for a, (k, _) in u.BASE_TOKENS.items() if k == "usd")
WETH = next(a for a, (k, _) in u.BASE_TOKENS.items() if k == "eth")
ARB_TYPES = ["address", "uint256", "(address,uint8,address)[]", "uint256"]


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false"):
        assert key in man
    assert u.BORROWER in man and u.EVIDENCE_TX in man
    # まねた相手は単位の先頭のコメントにも書いてある
    assert u.BORROWER in src[:1500] and u.EVIDENCE_TX in src[:1500]
    # 相手と証拠の取引は wiki の名簿（status/event_ledger.json の flash_borrowers）にあるものだけ。ノートに写しがある
    note = "".join(p.read_text() for p in (ROOT / "notes" / "fb").glob("*" + UNIT + ".md"))
    assert u.BORROWER in note and u.EVIDENCE_TX in note
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "flashloan_revert" and cfg["entry"] == "arb" and cfg["chains"] == [u.CHAIN]
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_ARB.hex()
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MORPHO.lower()]
    assert "payable" not in ai_live.strip_comments(sol)
    # Opus が確かめるまで、関門は paper のプラスを待つ（確かめ済みの表には載せない）
    assert UNIT not in json.loads((ROOT / "live" / "ai_reviewed.json").read_text())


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


def test_rpc_retries_once_on_connection_reset(monkeypatch):
    class Resp:
        def json(self):
            return {"result": "0x10"}
    calls = []

    def first(*a, **k):
        calls.append("session")
        raise requests.exceptions.ConnectionError("Connection reset by peer")

    def second(url, **k):
        calls.append("fresh")
        assert url == u.RELAY and k["headers"] == {"X-QD-Caller": UNIT}
        return Resp()
    monkeypatch.setattr(u.SESSION, "post", first)
    monkeypatch.setattr(u.requests, "post", second)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_blockNumber", []) == "0x10" and calls == ["session", "fresh"]


def test_money_math():
    assert u.token_usd(USDC, 3000.0) == (1.0, 6) and u.token_usd(WETH, 3000.0) == (3000.0, 18)
    assert u.token_usd(A(0x77), 3000.0) == (0.0, 18)          # 数える通貨でない → 0（数えない）
    cost, net = u.net_usd(2.5, 500_000, 10 ** 7, 3000.0)
    assert cost == pytest.approx(0.015 + u.L1_FEE_USD) and net == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD)
    # minProfit：利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない
    assert u.min_profit_for(2_500_000, 0.025, 1.0, 6) == 1_250_000
    assert u.min_profit_for(60_000, 0.025, 1.0, 6) == 37_500
    assert u.min_profit_for(30_000, 0.025, 1.0, 6) == 30_000
    assert u.min_profit_for(E18 // 1000, 0.03, 3000.0, 18) == E18 // 2000


def test_classify_revert_and_rpc_kind():
    def err(sig, args=b""):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(sig) + args).hex()})
    assert u.classify_revert(err("SwapShort(uint256,uint256)", encode(["uint256", "uint256"], [1, 2]))) == ("sim_revert_swap", "SwapShort")
    assert u.classify_revert(err("BadRoute()")) == ("sim_revert_route", "BadRoute")
    assert u.classify_revert(err("NotEnoughProfit(uint256,uint256)"))[0] == "sim_negative"
    assert u.classify_revert(u.RpcError({"code": 3, "message": "execution reverted: K"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(requests.ConnectionError("Connection aborted")) == ("rpc_denied", "rpc")
    assert u.rpc_kind(u.RpcError({"message": "query exceeds max block range 5000"})) == "rpc_range"


def T(a):
    return "0x" + a[2:].lower().rjust(64, "0")


def v3_log(pool, a0, a1, i, topic=None):
    return {"address": pool, "logIndex": hex(i), "topics": [topic or u.T_V3, T(A(1)), T(A(2))],
            "data": "0x" + encode(["int256", "int256", "uint160", "uint128", "int24"], [a0, a1, 1, 1, 0]).hex()}


def v2_log(pool, in0, in1, out0, out1, i):
    return {"address": pool, "logIndex": hex(i), "topics": [u.T_V2, T(A(1)), T(A(2))],
            "data": "0x" + encode(["uint256"] * 4, [in0, in1, out0, out1]).hex()}


def flash_log(token, amount, i=0, caller=None, morpho=None):
    return {"address": morpho or u.MORPHO, "logIndex": hex(i), "topics": [u.T_FLASH, T(caller or u.BORROWER), T(token)],
            "data": "0x" + encode(["uint256"], [amount]).hex()}


X, Y = A(0xE0), A(0xF0)
P1, P2, P3 = A(0x9001), A(0x9002), A(0x9003)
POOLS = {P1: [USDC, X] if USDC < X else [X, USDC], P2: [X, Y], P3: [Y, USDC] if Y < USDC else [USDC, Y]}


def _swap(pool, tin, ain, aout, i, v2=False, topic=None):
    """プールから見て tin が ain 入り、相手の通貨が aout 出たログ。"""
    zero = POOLS[pool][0] == tin
    if v2:
        return v2_log(pool, ain if zero else 0, 0 if zero else ain, 0 if zero else aout, aout if zero else 0, i)
    return v3_log(pool, ain if zero else -aout, -aout if zero else ain, i, topic)


def _receipt(logs, status=1, blk=1000, idx=3, frm=None):
    return {"status": hex(status), "blockNumber": hex(blk), "transactionIndex": hex(idx), "from": frm or SENDER,
            "gasUsed": hex(400_000), "effectiveGasPrice": hex(10 ** 7), "logs": logs}


def test_learn_cycle_from_receipt():
    logs = [flash_log(USDC, 5000 * 10 ** 6), _swap(P1, USDC, 1000 * 10 ** 6, 7 * E18, 1), _swap(P2, X, 7 * E18, 3 * E18, 2, v2=True),
            _swap(P3, Y, 3 * E18, 1004 * 10 ** 6, 3, topic=u.T_PCS3)]
    cyc, why = u.learn(_receipt(logs), POOLS)
    assert why is None and cyc["token"] == USDC and cyc["amount"] == 1000 * 10 ** 6 and cyc["their_profit"] == 4 * 10 ** 6
    assert cyc["route"] == [[P1, 0, X], [P2, 3, Y], [P3, 0, USDC]]       # 種類：集中流動性 0・v2 型 3・Pancake v3 も 0
    assert cyc["key"] == u.cycle_key(USDC, cyc["route"])
    # ログの順が逆（入れ子の呼び方）でも同じ輪になる
    rev = [logs[0]] + [dict(lg, logIndex=hex(9 - i)) for i, lg in enumerate(logs[1:])]
    assert u.learn(_receipt(rev), POOLS)[0]["route"] == cyc["route"]


def test_learn_rejects_what_is_not_a_profitable_cycle():
    f = flash_log(USDC, 10 ** 9)
    two = [_swap(P1, USDC, 10 ** 9, 7 * E18, 1), _swap(P1, X, 7 * E18, 10 ** 9 + 5, 2)]
    assert u.learn(_receipt([f] + two), POOLS)[1] is None
    assert u.learn(_receipt([f] + two, status=0), POOLS)[1] == "reverted"
    assert u.learn(_receipt(two), POOLS)[1] == "no_flash"
    assert u.learn(_receipt([flash_log(USDC, 1, caller=A(0x51))] + two), POOLS)[1] == "no_flash"       # 別の借り手
    assert u.learn(_receipt([flash_log(USDC, 1, morpho=A(0x52))] + two), POOLS)[1] == "no_flash"       # 別の契約の同じ形のログ
    # 清算や組み替え：スワップが片道だけ・輪にならない
    assert u.learn(_receipt([f, two[0]]), POOLS)[1] == "not_cycle"
    assert u.learn(_receipt([f, two[0], _swap(P2, X, 7 * E18, 3 * E18, 2)]), POOLS)[1] == "not_cycle"
    assert u.learn(_receipt([f] + two + two + [two[0]]), POOLS)[1] == "not_cycle"                      # 5 段は長すぎる
    # 相手の戻りが払い以下
    flat = [two[0], _swap(P1, X, 7 * E18, 10 ** 9, 2)]
    assert u.learn(_receipt([f] + flat), POOLS)[1] == "earner_no_profit"
    # 契約が回れないプール・token0 が読めないプール
    curve = {"address": A(0x33), "logIndex": "0x5", "topics": [next(iter(u.T_UNSUPPORTED))], "data": "0x"}
    assert u.learn(_receipt([f] + two + [curve]), POOLS)[1] == "unsupported_venue"
    assert u.learn(_receipt([f] + two), {})[1] == "unsupported_venue"
    assert u.swap_pools([f] + two + [curve]) == [P1]


class FakeChain:
    """rpc の差し替え：相手の FlashLoan のログ・受領書・Multicall・試算の契約を、手元の辞書で答える。"""

    def __init__(self, sim="profit", token=USDC):
        self.head = 5_000_000
        self.token = token
        self.amount = 1000 * 10 ** 6
        self.sim = sim
        self.profit_bps = 25            # 借りた額の 0.25%
        self.receipts, self.flash_logs = {}, []
        self.methods, self.screen_calls, self.confirm_calls, self.log_ranges = [], [], [], []
        self.max_range = None
        self.earn("0xaa01", self.head - 400)

    def earn(self, tx, blk, logs=None, idx=3):
        logs = logs or [flash_log(self.token, self.amount), _swap(P1, self.token, self.amount, 7 * E18, 1),
                        _swap(P1, X, 7 * E18, self.amount + 300_000, 2)]
        self.receipts[tx] = _receipt(logs, blk=blk, idx=idx)
        self.flash_logs.append({"address": u.MORPHO, "blockNumber": hex(blk), "transactionHash": tx,
                                "topics": [u.T_FLASH, T(u.BORROWER), T(self.token)], "data": "0x" + encode(["uint256"], [self.amount]).hex()})

    def arb(self, data, frm):
        token, amount, hops, minp = decode(ARB_TYPES, data[4:])
        assert data[:4] == u.S_ARB and minp == 1 and hops[-1][2] == token
        if self.sim == "swapshort":
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (
                u.sel("SwapShort(uint256,uint256)") + encode(["uint256", "uint256"], [amount - amount * 12 // 10000, amount])).hex()})
        return encode(["uint256"], [amount * self.profit_bps // 10000])

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)      # 0.01 gwei
        if method == "eth_getTransactionReceipt":
            return self.receipts.get(params[0])
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.MORPHO and f["topics"] == [u.T_FLASH, T(u.BORROWER)]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            if self.max_range and hi - lo >= self.max_range:
                raise u.RpcError({"code": -32602, "message": "query exceeds max block range"})
            self.log_ranges.append((lo, hi))
            return [lg for lg in self.flash_logs if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.dry_override() and params[0]["from"] == u.DRY_OWNER
            return hex(500_000)
        if method == "eth_call":
            tx = params[0]
            to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
            if to == u.MULTICALL3.lower():
                assert data[:4] == u.S_TRY
                _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
                out = []
                if calls and calls[0][0].lower() == u.DRY_ADDR:
                    # ふるい：契約のコードを置き、owner を Multicall3 にして、まとめて呼ぶ
                    ov = params[2][u.DRY_ADDR]
                    assert ov["code"] == u.RUNTIME and list(ov["stateDiff"].values()) == [T(u.MULTICALL3), T(u.MORPHO)]
                    self.screen_calls.append([decode(ARB_TYPES, d[4:]) for _, d in calls])
                for t, d in calls:
                    try:
                        if t.lower() == u.DRY_ADDR:
                            out.append((True, self.arb(d, u.MULTICALL3)))
                        elif d[:4] in (u.S_TOKEN0, u.S_TOKEN1) and t.lower() in POOLS:
                            out.append((True, encode(["address"], [POOLS[t.lower()][0 if d[:4] == u.S_TOKEN0 else 1]])))
                        else:
                            out.append((False, b""))
                    except u.RpcError as e:
                        out.append((False, bytes.fromhex(e.data[2:])))
                return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
            if to == u.DRY_ADDR:
                # 本番で送るのと同じ取引：仮の owner から、契約のコードを state override で置いて呼ぶ
                assert tx["from"] == u.DRY_OWNER and params[2] == u.dry_override()
                self.confirm_calls.append(decode(ARB_TYPES, data[4:]))
                return "0x" + self.arb(data, tx["from"]).hex()
        raise AssertionError(method)


@pytest.fixture
def px(monkeypatch):
    monkeypatch.setattr(u, "eth_price", lambda state, now: 3000.0)
    monkeypatch.setattr(u, "FWD_START", 20_000)        # 最初の回で先頭まで読み終える幅にする


def test_step_learns_cycle_counts_profit_once_and_emits_intent(monkeypatch, px):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    # 証拠の取引（このにせチェーンには無い）と、ログで見つけた相手の取引 1 件を読み、輪を 1 つ覚えた
    assert r["earner_stats"]["flash_tx"] == 1 and r["earner_stats"]["cycles"] == 1 and r["earner_stats"]["no_receipt"] == 1
    assert r["cycles_known"] == 1 and r["top_senders"] == [(SENDER, 1)] and r["earner_verdict"] == "まだ分からない"
    # 相手の手取り：0.3 USDC − ガス（400,000 × 0.01 gwei × 3000 ドル ＝ 0.012）
    assert r["earner_stats"]["earner_net_usd"] == pytest.approx(0.3 - 0.012)
    assert r["race"] == {"won_race": 0, "lost_race": 0, "unknown": 1}
    # ふるい：相手の額・1/4・1/16 をまとめて 1 回。通ったので本番と同じ形でもう一度（最大の利益＝相手の額）
    route = ((P1, 0, X), (P1, 0, USDC))
    assert ch.screen_calls == [[(USDC, 1000 * 10 ** 6 * n // d, route, 1) for n, d in u.SIZES]]
    assert ch.confirm_calls == [(USDC, 1000 * 10 ** 6, route, 1)]
    # 利益 2.5 USDC − ガス（500,000 × 0.01 gwei × 3000 ドル ＝ 0.015）− L1 の分
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    assert r["est_net_usd"] == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD, abs=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["gas_src"] == "estimate" and c["profit_raw"] == "2500000" and c["hops"] == 2
    # 本番の依頼：同じ関数・同じ中身で、minProfit は試算の利益の半分。宛先は書かない
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == u.CHAIN and it[0]["data"][:10] == "0x" + u.S_ARB.hex() and "to" not in it[0]
    assert decode(ARB_TYPES, bytes.fromhex(it[0]["data"][10:])) == (USDC, 1000 * 10 ** 6, route, 1_250_000)
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ輪の同じ機会は数え直さない（依頼は出し続ける）
    ch.head += 120
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    assert len(r2["intents"]) == 1 and r2["earner_events"] == 0
    # 相手が同じ輪をまた回した（こちらがプラスを見た後のブロック）→ won_race
    ch.head += 120
    ch.earn("0xaa02", ch.head - 10, idx=7)
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0}
    w = r3["won_examples"][0]
    assert w["their_tx"] == "0xaa02" and w["their_index"] == 7 and w["our_block"] < w["their_block"]
    assert r3["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 1}


def test_step_reports_gap_and_lost_race(monkeypatch, px):
    ch = FakeChain(sim="swapshort")
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0 and "intents" not in r
    assert r["opportunities"] == 0 and r["fail_kind"] == {"sim_revert_swap": 1} and ch.confirm_calls == []
    assert r["revert_detail"] == {"SwapShort": len(u.SIZES)}
    assert r["best_gap_bps"] == pytest.approx(12.0) and r["candidates"][0]["gap_bps"] == pytest.approx(12.0)   # あと 12 bps 足りない
    assert r["candidates"][0]["result"] == "SwapShort"
    # 輪を知っていて試算もしていたのに、プラスを見ないまま相手が回した → lost_race（理由コード race_lost）
    ch.head += 200
    ch.earn("0xaa03", ch.head - 20)
    r2 = u.step(st)
    assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r2["fail_kind"].get("race_lost") == 1
    assert st["cycles"][u.cycle_key(USDC, [[P1, 0, X], [P1, 0, USDC]])]["n"] == 2


def test_stale_positive_is_not_a_win(monkeypatch, px):
    """こちらがプラスを見たあと、消えたのも見た。そのあとで相手が回したものは「先に見つけていた」に数えない。"""
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    assert u.step(st)["sim_positive_step"] == 1
    ch.sim = "swapshort"
    ch.head += 100
    r2 = u.step(st)
    assert r2["sim_positive_now"] == 0 and r2["open_episodes"] == 1 and list(st["episodes"].values())[0]["gone_block"] == ch.head
    ch.head += 100
    ch.earn("0xaa09", ch.head - 30)
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0}
    # 消えたのを見る前のブロックで相手が回していた（受領書を読むのが遅れただけ）なら、先に見つけていた
    ch.head += 10
    ch.earn("0xaa0a", ch.head - 160)
    ch.flash_logs[-1]["blockNumber"] = hex(ch.head - 5)        # ログは新しい範囲で見つかる（にせチェーンの都合）
    r4 = u.step(st)
    assert r4["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0}


def test_gas_makes_it_negative(monkeypatch, px):
    ch = FakeChain()
    ch.profit_bps = 0
    ch.arb = lambda data, frm: encode(["uint256"], [20_000])      # 0.02 ドル：ガス後マイナス
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0 and "intents" not in r and r["opportunities"] == 1


def test_profit_in_other_token_is_not_counted(monkeypatch, px):
    """借りた通貨が USDC・USDT・WETH でない輪は、試算が通っても数えない・依頼も出さない（評価額で数えない）。"""
    other = A(0xD1)
    monkeypatch.setitem(POOLS, P1, sorted([other, X]))
    ch = FakeChain(token=other)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["cycles_known"] == 1 and r["opportunities"] == 1 and r["candidates"][0]["result"] == "price_unreliable"
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and "intents" not in r and r["fail_kind"] == {"price_unreliable": 1}
    assert "earner_net_usd" not in r["earner_stats"]


def test_no_eth_price_means_nothing_is_counted(monkeypatch, px):
    monkeypatch.setattr(u, "eth_price", lambda state, now: 0.0)
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["sim_positive_step"] == 0 and "intents" not in r and r["fail_kind"] == {"price_unreliable": 1}


def test_earner_that_is_not_an_arber_is_reported(monkeypatch, px):
    """相手が輪を回していない（清算・組み替え）なら、何も覚えず、そのことを数字で言う。"""
    ch = FakeChain()
    ch.receipts, ch.flash_logs = {}, []
    for i in range(12):
        ch.earn("0xbb%02x" % i, ch.head - 500 + i, logs=[flash_log(USDC, 10 ** 9), _swap(P1, USDC, 10 ** 9, 7 * E18, 1)])
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    for _ in range(3):
        r = u.step(st)
    assert r["cycles_known"] == 0 and r["earner_stats"]["flash_tx"] == 12 and r["earner_stats"]["not_cycle"] == 12
    assert r["earner_verdict"].startswith("輪が 1 つも無い") and r["fail_kind"] == {"no_opportunity": 1}
    assert r["sim_positive_step"] == 0 and r["queue"] == 0 and ch.screen_calls == []


def test_log_range_is_halved_when_refused(monkeypatch, px):
    ch = FakeChain()
    ch.max_range = u.LOG_CHUNK // 2 + 1
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["fail_kind"].get("rpc_range") == 1 and st["chunk"] == u.LOG_CHUNK // 2 and ch.log_ranges == []
    r2 = u.step(st)
    assert "rpc_range" not in r2["fail_kind"] and ch.log_ranges and r2["scan"]["chunk"] == u.LOG_CHUNK // 2
    assert all(hi - lo < u.LOG_CHUNK // 2 for lo, hi in ch.log_ranges)


def test_eth_price_is_cached_and_bounded(monkeypatch):
    class Resp:
        def __init__(self, v):
            self.v = v

        def json(self):
            return {"coins": {"coingecko:ethereum": {"price": self.v}}}
    got = []

    def get(url, timeout=10):
        got.append(url)
        return Resp(2500.5 if len(got) == 1 else 1.0)
    monkeypatch.setattr(u.SESSION, "get", get)
    st = {}
    assert u.eth_price(st, 1000) == 2500.5 and u.eth_price(st, 1100) == 2500.5 and got == [u.PRICE_URL]
    assert u.eth_price(st, 1000 + u.PRICE_TTL + 1) == 2500.5 and len(got) == 2      # おかしな値（1 ドル）は使わず前の値
    assert u.eth_price({}, 1000) == 0.0


# ---------- 手元の EVM：埋め込んだバイトコードそのものを動かす ----------

@need_solc
def test_embedded_bytecode_matches_source():
    """unit.py に埋め込んだ実行後バイトコードが、live/Contract.sol を今コンパイルしたものと同じ（末尾のメタデータは除く）。"""
    now = solc_json(UNITDIR / "live" / "Contract.sol")["FlashCycleArb"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]
    mocks = json.loads((UNITDIR / "contracts" / "test" / "Mocks.json").read_text())
    for name, v in solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol").items():
        if v["bin"]:
            assert mocks[name][:-106] == v["bin"][:-106], name


class Evm:
    """py-evm の状態 1 つの上で、取引・eth_call（state override つき）・ログ・受領書を答える小さなチェーン。"""

    def __init__(self):
        from eth import constants
        from eth.chains.base import MiningChain
        from eth.db.atomic import AtomicDB
        from eth.vm.forks.shanghai import ShanghaiVM
        from eth.vm.spoof import SpoofTransaction
        self.spoof = SpoofTransaction
        self.admin = bytes.fromhex(A(0xAD313)[2:])
        chain = type("C", (MiningChain,), {"vm_configuration": ((0, ShanghaiVM),), "chain_id": 1337})
        gen = {"difficulty": 0, "gas_limit": 30_000_000, "timestamp": 1, "coinbase": constants.ZERO_ADDRESS,
               "extra_data": b"", "nonce": b"\x00" * 8, "mix_hash": constants.ZERO_HASH32}
        self.vm = chain.from_genesis(AtomicDB(), gen, {self.admin: {"balance": 10 ** 30, "nonce": 0, "code": b"", "storage": {}}}).get_vm()
        self.state = self.vm.state
        self.head, self.logs, self.receipts = 100, [], {}
        self.arts = json.loads((UNITDIR / "contracts" / "test" / "Mocks.json").read_text())

    def _apply(self, frm, to, data, gas=8_000_000):
        t = self.vm.create_unsigned_transaction(nonce=self.state.get_nonce(frm), gas_price=10 ** 10, gas=gas, to=to, value=0, data=data)
        return self.state.apply_transaction(self.spoof(t, from_=frm))

    def deploy(self, name, types=(), args=()):
        c = self._apply(self.admin, b"", bytes.fromhex(self.arts[name]) + encode(list(types), list(args)))
        assert not c.is_error
        return "0x" + c.msg.storage_address.hex()

    def send(self, to, sig, types=(), args=(), frm=None):
        """取引を 1 つ実行して確定する（1 取引 = 1 ブロック）。→ 取引の番号"""
        frm_b = bytes.fromhex((frm or A(0xAD313))[2:])
        if frm:
            self.state.set_balance(frm_b, 10 ** 24)
        c = self._apply(frm_b, bytes.fromhex(to[2:]), u.sel(sig) + encode(list(types), list(args)))
        assert not c.is_error, c.output.hex()
        self.head += 1
        h = "0x" + u.kec(b"tx%d" % self.head).hex()
        logs = [{"address": "0x" + a.hex(), "blockNumber": hex(self.head), "transactionHash": h, "logIndex": hex(i),
                 "topics": ["0x%064x" % t for t in ts], "data": "0x" + d.hex()} for i, (a, ts, d) in enumerate(c.get_log_entries())]
        self.logs += logs
        self.receipts[h] = {"status": "0x1", "blockNumber": hex(self.head), "transactionIndex": "0x0", "from": frm or A(0xAD313),
                            "gasUsed": hex(c.get_gas_used()), "effectiveGasPrice": hex(10 ** 7), "logs": logs}
        return h

    def _call(self, tx, override):
        snap = self.state.snapshot()
        try:
            for a, o in (override or {}).items():
                ab = bytes.fromhex(a[2:])
                self.state.set_code(ab, bytes.fromhex(o["code"][2:]))
                for k, v in o.get("stateDiff", {}).items():
                    self.state.set_storage(ab, int(k, 16), int(v, 16))
            frm = bytes.fromhex(tx.get("from", A(0xCA11E4))[2:])
            self.state.set_balance(frm, 10 ** 24)
            c = self._apply(frm, bytes.fromhex(tx["to"][2:]), bytes.fromhex(tx["data"][2:]), gas=20_000_000)
            if c.is_error:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + c.output.hex()})
            return c
        finally:
            self.state.revert(snap)

    def rpc(self, method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(self.head + u.LOG_LAG)
        if method == "eth_gasPrice":
            return hex(10 ** 7)
        if method == "eth_getTransactionReceipt":
            return self.receipts.get(params[0])
        if method == "eth_getLogs":
            f = params[0]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            return [lg for lg in self.logs if lg["address"] == f["address"].lower() and lo <= int(lg["blockNumber"], 16) <= hi
                    and all(lg["topics"][i] == t for i, t in enumerate(f["topics"]))]
        if method == "eth_call":
            return "0x" + self._call(params[0], params[2] if len(params) > 2 else None).output.hex()
        if method == "eth_estimateGas":
            return hex(self._call(params[0], params[2] if len(params) > 2 else None).get_gas_used())
        raise AssertionError(method)

    def bal(self, token, who):
        return decode(["uint256"], self._call({"to": token, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, None).output)[0]


@pytest.fixture
def env(monkeypatch):
    pytest.importorskip("eth")
    ev = Evm()
    usdc, x, y = ev.deploy("Token", ["uint8"], [6]), ev.deploy("Token", ["uint8"], [18]), ev.deploy("Token", ["uint8"], [18])
    morpho, mc = ev.deploy("MockMorpho"), ev.deploy("MockMulticall")
    earner = ev.deploy("MockEarner", ["address"], [morpho])
    cl = lambda a, b, rate, cb=0: ev.deploy("MockCLPool", ["address", "address", "uint256", "uint8"], [a, b, rate, cb])  # noqa: E731
    mint = lambda tok, to, amt: ev.send(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
    # 1 USDC → 1 X、1 X → 1.01 USDC（輪を回ると +1%）。X → Y → USDC の 3 段も +1%
    p1 = cl(usdc, x, 10 ** 30)
    p2 = cl(x, usdc, 1_010_000, 1)            # Algebra の呼び戻し
    p3 = cl(x, y, E18, 2)                     # Pancake v3 の呼び戻し
    p4 = cl(y, usdc, 1_010_000)
    p5 = cl(x, usdc, 1_010_000)               # 相手のまねが使う（Uniswap v3 の呼び戻し）
    pair = ev.deploy("MockPair", ["address", "address"], [x, usdc])
    for p in (p1, p2, p3, p4, p5):
        for tok, amt in ((usdc, 10 ** 13), (x, 10 ** 25), (y, 10 ** 25)):
            mint(tok, p, amt)
    mint(usdc, morpho, 10 ** 13)
    mint(x, pair, 1_000_000 * E18)
    mint(usdc, pair, 1_010_000 * 10 ** 6)      # v2 型：1 X = 1.01 USDC、0.3% の手数料
    ev.send(pair, "sync()")
    monkeypatch.setattr(u, "rpc", ev.rpc)
    monkeypatch.setattr(u, "MORPHO", morpho)
    monkeypatch.setattr(u, "MULTICALL3", mc)
    monkeypatch.setattr(u, "BORROWER", earner)
    monkeypatch.setattr(u, "BASE_TOKENS", {usdc: ("usd", 6)})
    monkeypatch.setattr(u, "eth_price", lambda state, now: 3000.0)
    return {"ev": ev, "usdc": usdc, "x": x, "y": y, "morpho": morpho, "earner": earner, "p1": p1, "p2": p2, "p3": p3, "p4": p4, "p5": p5, "pair": pair}


def _sim(token, amount, route, minp=1, frm=None):
    data = u.arb_data(token, amount, route, minp)
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override()))[0]


def test_evm_exact_profit(env):
    e = env
    amt = 1000 * 10 ** 6
    # 2 段（Uniswap v3 の呼び戻し → Algebra の呼び戻し）：1000 → 1000 X → 1010。利益 10 USDC ちょうど
    assert _sim(e["usdc"], amt, [[e["p1"], 0, e["x"]], [e["p2"], 0, e["usdc"]]]) == 10 * 10 ** 6
    # 3 段（Pancake v3 の呼び戻しを含む）
    assert _sim(e["usdc"], amt, [[e["p1"], 0, e["x"]], [e["p3"], 0, e["y"]], [e["p4"], 0, e["usdc"]]]) == 10 * 10 ** 6
    # 最後が Uniswap v2 型のペア（0.3%・価格の動きあり）：+1% − 0.3% − 少し
    got = _sim(e["usdc"], amt, [[e["p1"], 0, e["x"]], [e["pair"], 3, e["usdc"]]])
    assert 5 * 10 ** 6 < got < 7 * 10 ** 6
    # 試算は何も残さない（state override の中だけ）
    assert e["ev"].bal(e["usdc"], u.DRY_ADDR) == 0 and e["ev"].bal(e["usdc"], e["morpho"]) == 10 ** 13


def test_evm_reverts_are_classified(env):
    e = env
    amt = 1000 * 10 ** 6
    good = [[e["p1"], 0, e["x"]], [e["p2"], 0, e["usdc"]]]
    with pytest.raises(u.RpcError) as ex:          # 逆回り（1000 → 990.09 X → 990.09）：戻りが足りない → SwapShort
        _sim(e["usdc"], amt, [[e["p2"], 0, e["x"]], [e["p1"], 0, e["usdc"]]])
    assert u.classify_revert(ex.value) == ("sim_revert_swap", "SwapShort")
    got, need = decode(["uint256", "uint256"], bytes.fromhex(ex.value.data[10:]))
    assert need == amt and 0 < need - got < amt // 50
    with pytest.raises(u.RpcError) as ex:          # minProfit に届かない → 取り消し
        _sim(e["usdc"], amt, good, minp=10 * 10 ** 6 + 1)
    assert u.classify_revert(ex.value) == ("sim_negative", "NotEnoughProfit")
    for bad in ([[e["p1"], 0, e["x"]]],                                   # 1 段（輪でない）
                [[e["p1"], 0, e["x"]], [e["p3"], 0, e["y"]]],             # 最後が借りた通貨でない
                good + good + [good[0]],                                   # 5 段
                [[e["p1"], 9, e["x"]], [e["p2"], 0, e["usdc"]]]):          # 知らない種類
        with pytest.raises(u.RpcError) as ex:
            _sim(e["usdc"], amt, bad)
        assert u.classify_revert(ex.value) == ("sim_revert_route", "BadRoute")
    with pytest.raises(u.RpcError) as ex:          # owner 以外は呼べない
        _sim(e["usdc"], amt, good, frm=A(0xBAD))
    assert ex.value.data[:10] == "0x" + u.sel("NotOwner()").hex()
    # 貸し手・プールの呼び戻しを外から直接呼んでも通らない
    for sig, types, args in (("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, b""]),
                             ("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""]),
                             ("algebraSwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""]),
                             ("pancakeV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""])):
        with pytest.raises(u.RpcError) as ex:
            u.call(u.DRY_ADDR, u.sel(sig) + encode(types, args), frm=u.DRY_OWNER, override=u.dry_override())
        assert ex.value.data[:10] == "0x" + u.sel("BadCallback()").hex()


def test_evm_step_learns_from_earner_and_simulates(env):
    e = env
    ev = e["ev"]
    amt = 1000 * 10 ** 6
    # まねる相手のまねが、Morpho で借りて p1 → p5 を回る（受領書に FlashLoan と Swap が 2 つ残る）
    ev.send(e["earner"], "go(address,uint256,address[],address[])", ["address", "uint256", "address[]", "address[]"],
            [e["usdc"], amt, [e["p1"], e["p5"]], [e["x"], e["usdc"]]], frm=SENDER)
    assert ev.bal(e["usdc"], e["earner"]) == 10 * 10 ** 6
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["cycles_known"] == 1 and r["earner_stats"]["cycles"] == 1 and r["top_senders"] == [(SENDER, 1)]
    assert list(st["cycles"].values())[0]["route"] == [[e["p1"], 0, e["x"]], [e["p5"], 0, e["usdc"]]]
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["profit_raw"] == str(10 * 10 ** 6) and c["amount"] == str(amt) and c["gas_src"] == "estimate"
    assert 100_000 < c["gas"] < 600_000
    assert r["sim_positive_step"] == 1 and r["est_net_usd"] == pytest.approx(10 - c["gas_usd"], abs=1e-6)
    # 依頼の calldata をそのまま（仮の owner から）呼ぶと通り、minProfit は試算の利益の半分
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert decode(ARB_TYPES, data[4:])[3] == 5 * 10 ** 6
    assert decode(["uint256"], u.call(u.DRY_ADDR, data, frm=u.DRY_OWNER, override=u.dry_override()))[0] == 10 * 10 ** 6
    # プールの比率が戻って輪がマイナス（−1%）になると、ふるいで落ち、あと何 bps 足りないかが出る
    ev.send(e["p5"], "setRate(uint256)", ["uint256"], [990_000 if e["x"] < e["usdc"] else 10 ** 36 // 990_000])
    r2 = u.step(st)
    assert r2["sim_positive_now"] == 0 and "intents" not in r2 and r2["fail_kind"] == {"sim_revert_swap": 1}
    assert r2["best_gap_bps"] == pytest.approx(100, abs=0.01)
