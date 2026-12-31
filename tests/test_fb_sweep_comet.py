"""bots/fb_sweep_comet のテスト。3 つに分かれる：
1. ネットワークなし：機械の関門・表・費用の数え方・道の選び方。
2. anvil に偽の Comet・値段が動くプール・工場を置き、契約（CometSweeper）の利益・取り消し・ガスの枠・補充と、単位（step）の「見つける → 試す → 依頼 → 本物の取引」を確かめる。
3. 本番の回し方（runner が RUNNER_CTX を置いた時）：在庫と利益だけを決めた、にせのチェーンで確かめる。"""
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import time
import zlib
from functools import lru_cache
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_sweep_comet"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18, G, M = 10 ** 18, 10 ** 9, 1_000_000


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
A, B, X, Y = ("0x" + c * 40 for c in "1234")            # 番地の小さい順


class Everywhere:
    """動きは、どのチェーン（にせのチェーンも）でも確かめる。本物の範囲は test_gate_and_manifest と test_only_placed_chains_give_orders。"""

    def __contains__(self, chain):
        return True


REAL_PLACED, u.PLACED, REAL_CHAINS = u.PLACED, Everywhere(), frozenset(u.CHAINS)
u.CHAINS.update(u.MOVED)      # Arbitrum の分は 2027-01-01 に、同じ中身の bots/fb_sweep_comet_arb に分けた。動きは同じなので、ここで一緒に確かめる


@pytest.fixture(autouse=True)
def clean():
    for d in (u.NET, u.WALKS, u.FEES, u.BOOK, u.JOBS, u.NEXT, u.ROWS, u.SEEN, u.FEED, u.WAKE, u.HOT, u.GAPS, u.HELD, u.SHOT, u.FEE_JOB, u.WAIT, u.WAIT_SEEN, u.WAIT_SCORE, u.SLOTS, u.PRICE_AT):
        d.clear()
    u.WAIT_AFTER["at"] = 0.0


@lru_cache(None)
def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    import yaml
    from agents_ds.builder import check_code
    from live.ai_live import CASH, selector_of, static_check
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    # 3 チェーンを同時に見るための 1 つだけ例外（fb_auction_comet_multi と同じ使い方）
    assert check_code(src) == ["使えない import: concurrent.futures"] and "8545/live" not in src and u.RELAY == "http://127.0.0.1:8545/paper/" and "#@" not in src
    m = yaml.safe_load((UNITDIR / "manifest.yaml").read_text(encoding="utf-8"))
    y = yaml.safe_load((UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8"))
    assert m["name"] == UNIT == u.NAME and m["interval_sec"] == u.INTERVAL_SEC and m["guarantor"] == y["guarantor"] == "atomic_revert"
    assert y["entry"] == "sweep" and y["contract"] == "CometSweeper" and frozenset(y["chains"]) == REAL_PLACED <= set(u.CHAINS)
    for e in re.findall(r"0x[0-9a-f]{40}(?![0-9a-f])", m["earner_evidence"]):
        assert e in u.EARNERS
    for ch, cfg in u.CHAINS.items():
        assert ["0x%040x" % a if isinstance(a, int) else a.lower() for a in y[f"args_{ch}"]] == [cfg["weth"]], ch
        assert cfg["weth"] in CASH[ch] and cfg["native_src"][0] in cfg["comets"] and cfg["native_src"][1] == cfg["weth"] == cfg["mids"][0]
        at = [*cfg["comets"], *cfg["v3"], *cfg["cl"], *cfg["alg"], *cfg["mids"]]
        assert all(re.fullmatch("0x[0-9a-f]{40}", a) for a in at) and len(set(at)) == len(at), ch
        assert ch in u.L1_ASK and ch in u.GAS_FULL and ch in u.GAS_CAP_GWEI and ch in u.TX_GAS and ch in u.LOOK
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert static_check(sol, "sweep") == [] and selector_of(sol, "sweep") == "0x" + u.S_SWEEP.hex() == "0xcebf408f"
    for name, val in (("PAY", u.KEEP_PAY), ("ONE", u.KEEP_ONE)):              # しめくくりに残すガスの写し
        assert int(re.search(rf"constant {name} = ([\d_]+);", sol)[1].replace("_", "")) == val


def test_no_syntax_that_needs_a_new_python():
    """サーバーの Python の版は決め打ちしない：3.11 からの「かっこなしの x[a, *b]」と、3.12 からの「f 文字列の中の同じ引用符」を使わない。"""
    import ast
    import io
    import tokenize
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Tuple) and any(isinstance(x, ast.Starred) for x in n.slice.elts):
            seg = ast.get_source_segment(src, n)
            assert seg.endswith(")]"), seg
    if sys.version_info >= (3, 12):
        outer = []
        for t in tokenize.generate_tokens(io.StringIO(src).readline):
            name = tokenize.tok_name[t.type]
            if name == "FSTRING_START":
                outer.append(t.string.lstrip("rRfFbB"))
            elif name == "FSTRING_END":
                outer.pop()
            elif name == "STRING" and outer:
                assert "\\" not in t.string and t.string.lstrip("rRbBuU")[0] not in [q for q in outer if len(q) == 1], t.string


def test_event_matches_the_chain():
    assert u.T_BUY == "0xf891b2a411b0e66a5f0a6ff1368670fefa287a13f541eb633a386a1a9cc7046b"      # 12-05 の本物のログの印
    assert u.S_NEP.hex() == "e2267081" and u.REVERT_KIND["0x4a48966d"][1] == "LowGas"


def _pool(s=1.0, liq=1e6, low=1e9, high=1e9, ppm=0):
    return s, liq, low, high, ppm


def test_best_paths_one_hop_by_hand():
    """担保 A（番地が小さい側）を 1 個 1 ドルの売り場で売り、0.9 ドルで買う。売る量が流動性 100 万の x 倍だと √値段が x だけ下がる。"""
    ways = [[("0xp1", 0, B)]]
    now = {"0xp1": _pool(ppm=500)}
    keep, gain = 0.9995, 0.9995 / 0.9 - 1
    ((hops, pivot, cut, part, share),), = u.best_paths(now, ways, A, 0.9, 1e12, 8)      # 損得なしの値段まで 1 回で売るので、同じ売り場は 2 度選ばない
    assert (hops, pivot, cut, part, share) == ([("0xp1", 0, B)], 0, 500, M, ALMOST)
    x = gain / (2 * keep * 1e-6)                                                       # 利益が最大になる量（手計算：約 55,500 個）
    assert 55_000 < x < 56_000
    two = {"0xp1": _pool(ppm=500), "0xp2": _pool(1.0005, ppm=500)}
    pick = lambda stock: [[p[0][0][0] for p in ps] for ps in u.best_paths(two, ways + [[("0xp2", 0, B)]], A, 0.9, stock, 8)]  # noqa: E731
    assert pick(1e12) == [["0xp2"], ["0xp2", "0xp1"]]
    assert pick(x * 0.9) == [["0xp2"], ["0xp1"], ["0xp2", "0xp1"]]                    # 1 本で売り切れる在庫では、次に良い道だけの組と、分けて配る組も試す
    a, b = u.best_paths(two, ways + [[("0xp2", 0, B)]], A, 0.9, x * 0.9, 8)[-1]
    assert (a[4], b[4]) == (500_000, ALMOST)                                          # 深さが同じ 2 つの売り場には半分ずつ（値段の差 0.05% では片寄らない）
    assert u.best_paths(now, ways, A, 1.0, 1e12, 8) == []                              # 手数料の後に残らない
    down = {"0xp1": _pool(1.0, ppm=500)}                                              # 逆の向き（担保の番地が大きい側）でも同じ
    assert u.best_paths(down, [[("0xp1", 1, A)]], B, 0.9, 1e12, 8) == [[([("0xp1", 1, A)], 0, 500, M, ALMOST)]]


def test_best_paths_two_hops_by_hand():
    """A → B → X。1 段目の流動性は 2 段目の 3 分の 1：値動きの 4 分の 3 は 1 段目で起きるので、値段の上限は 1 段目に掛け、進めるのは 75%。"""
    path = [("0xp1", 0, B), ("0xp2", 1, X)]
    now = {"0xp1": _pool(liq=1e6, ppm=100), "0xp2": _pool(liq=3e6, ppm=0)}
    ((hops, pivot, cut, part, share),), = u.best_paths(now, [path], A, 0.9, 1e12, 8)
    assert hops == path and (pivot, cut, share) == (0, 100, ALMOST) and part == pytest.approx(750_000, abs=60)
    now["0xp2"] = _pool(liq=0.25e6)                                                   # 2 段目の方が浅い → 2 段目に掛ける
    ((_, pivot, _, part, share),), = u.best_paths(now, [path], A, 0.9, 1e12, 8)
    assert (pivot, share) == (1, 985_000) and part == pytest.approx(800_000, abs=60)


def test_a_pool_is_not_counted_twice_and_a_hollow_one_is_not_trusted():
    # 1 段目 p1 が共通の 2 本：1 本目で p1 を損得なしの所まで動かすので、2 本目は残らない
    one = [("0xp1", 0, B), ("0xp2", 0, X)]
    two = [("0xp1", 0, B), ("0xp3", 0, X)]
    now = {"0xp1": _pool(liq=1e6), "0xp2": _pool(liq=1e12), "0xp3": _pool(liq=1e12)}
    assert [len(ps) for ps in u.best_paths(now, [one, two], A, 0.9, 1e12, 8)] == [1]
    now["0xp1"] = _pool(liq=1e12)                                                     # 1 段目が深く 2 段目が浅ければ、2 本とも使う
    now["0xp2"], now["0xp3"] = _pool(liq=1e6), _pool(liq=1e6)
    assert [len(ps) for ps in u.best_paths(now, [one, two], A, 0.9, 1e12, 8)] == [1, 2]
    # 見かけの値段は良いが、実際には 100 しか持っていない売り場は、先に選ばない
    ways = [[("0xh", 0, B)], [("0xd", 0, B)]]
    now = {"0xh": _pool(1.02, liq=1e8, high=100), "0xd": _pool()}
    assert u.best_paths(now, ways, A, 0.9, 50_000, 1)[0][0][0] == ways[1]
    now["0xh"] = _pool(1.02, liq=1e8)
    assert u.best_paths(now, ways, A, 0.9, 50_000, 1)[0][0][0] == ways[0]


def test_walks_reach_the_base_within_three_hops(monkeypatch):
    monkeypatch.setitem(u.CHAINS, "optimism", {**u.CHAINS["optimism"], "mids": (B, X)})
    pools = {"0xab": (A, B, 0, 100), "0xbx": (B, X, 0, 100), "0xby": (B, Y, 1, 100), "0xxy": (X, Y, 0, 100), "0xay": (A, Y, 0, 100), "0xother": (A, "0x" + "9" * 40, 0, 1)}
    got = {tuple(h[0] for h in p) for p in u.walks("optimism", pools, A, Y)}
    assert got == {("0xay",), ("0xab", "0xby"), ("0xab", "0xbx", "0xxy")}
    assert u.walks("optimism", pools, A, Y) is u.walks("optimism", dict(pools), A, Y)              # 組が同じ間は作り直さない
    assert len(u.walks("optimism", {k: v for k, v in pools.items() if k != "0xay"}, A, Y)) == 2


def _weigh(ch="arbitrum", used=1_000_000, value=1000.0, lots=1, size=900, base=1_137_000_000, tip=0, bal=10 ** 18, byte=0, px=1335.8, pay=None):
    x = {"usd": 50_000.0, "base": pay or u.CHAINS[ch]["mids"][1], "base_usd": 1.0, "scale": 10 ** 6}
    g = {"lots": [(x, [])] * lots, "value": value, "used": used, "size": size}
    return u.weigh(ch, g, (base, tip, int(u.GAS_CAP_GWEI[ch] * 1e9), bal, byte), px)


def _sender(monkeypatch, ch, base, tip, gas, bal):
    """送る係（live/ai_live.py）が決める 1 ガスの値段：fees → 上限で切られていなければ fit_fee で 1 回の上限と残高まで下げる。→ (値段, ガスの枠)"""
    from live import ai_live
    monkeypatch.setattr(ai_live, "_TIP", {})
    monkeypatch.setattr(ai_live, "rpc", lambda c, m, p: {"baseFeePerGas": hex(base)} if m == "eth_getBlockByNumber" else hex(tip))
    mf, t, cap = ai_live.fees(ch, {"max_gas_gwei": u.GAS_CAP_GWEI})
    gas = int(gas * 1.2)
    if mf < cap:
        mf = ai_live.fit_fee(mf, (mf - t) * 9 // 16 + t, gas, PX, u.TX_LIMIT_USD * u.TX_ROOM, bal)
    return mf, gas


PX = 1335.8
BALS = (10 ** 18, 165 * 10 ** 13, 7 * 10 ** 13, None)


def _frames(ch, tip, gwei):
    for used in (400_000, 1_200_000, 4_000_000, 9_000_000):
        for bal in BALS:
            for byte in (20_000_000, 700_000_000_000):                         # 後ろは、12-04 でいちばん高かった時のデータの値段
                yield used, bal, _weigh(ch, used, base=int(gwei * G), tip=tip, bal=bal, byte=byte)


@pytest.mark.parametrize("ch,tip,gweis", [("arbitrum", 0, (0.001, 0.02, 0.3, 1.137, 2.1)), ("optimism", 10 ** 6, (0.0001, 0.004, 0.3, 0.8)),
                                          ("base", 10 ** 6, (0.001, 0.02, 0.156, 0.8))])
def test_costs_and_the_gas_frame_are_the_senders(monkeypatch, ch, tip, gweis):
    """見込みが送る係と同じ数で、「収まる」と言ったものは、送る係でも 1 回の上限（5 ドル）と残高を超えない。
    2.1・0.004・0.156 gwei は、急落の日の記録で見た基本料金の最大（Arbitrum・Optimism・Base）。"""
    import yaml
    from live import ai_live
    lim = yaml.safe_load((ROOT / "live" / "limits.yaml").read_text(encoding="utf-8"))
    assert u.TX_LIMIT_USD <= lim["x_per_tx_usd"] and u.GAS_CAP_GWEI[ch] <= ai_live.chain_cap(lim, ch)
    seen = set()
    for gwei in gweis:
        base = int(gwei * G)
        for used, bal, g in _frames(ch, tip, gwei):
            mf, gas = _sender(monkeypatch, ch, base, tip, g["limit"], None)      # 残高を見ない時の費用は、send_cost と同じ数
            assert u.send_cost(g["limit"], (base, tip, int(u.GAS_CAP_GWEI[ch] * G)), PX) == pytest.approx(gas * mf / 1e18 * PX, rel=1e-9)
            mf, gas = _sender(monkeypatch, ch, base, tip, g["limit"], bal)
            assert g["limit"] >= g["min_gas"] + 21_000 and g["min_gas"] >= used + u.KEEP_PAY * 2
            if g["fit"]:
                assert gas * mf / 1e18 * PX <= u.TX_LIMIT_USD and (bal is None or gas * mf <= bal), (gwei, used, bal)
            if g["fit"] == 2:
                assert g["min_gas"] >= used * u.GAS_LEAST
                mf, gas = _sender(monkeypatch, ch, int(base * u.FEE_HEADROOM), tip, g["limit"], bal)      # 送るまでに基本料金が 1.15 倍に上がっても
                assert gas * mf / 1e18 * PX <= u.TX_LIMIT_USD and (bal is None or gas * mf <= bal), (gwei, used, bal)
            seen.add((g["fit"], g["min_gas"] >= used * u.GAS_GROW))
    assert (2, True) in seen and {f for f, _ in seen} >= {0, 2}


@pytest.mark.parametrize("ch,tip,gwei", [("arbitrum", 0, 2.6), ("optimism", 10 ** 6, 1.137), ("base", 10 ** 6, 1.2)])
def test_the_frame_when_the_sender_is_cut_by_the_gwei_cap(monkeypatch, ch, tip, gwei):
    for used, bal, g in _frames(ch, tip, gwei):
        mf, gas = _sender(monkeypatch, ch, int(gwei * G), tip, g["limit"], bal)
        assert not g["fit"] or (gas * mf / 1e18 * PX <= u.TX_LIMIT_USD and (bal is None or gas * mf <= bal)), (used, bal)


def test_the_frame_grows_as_far_as_the_limit_allows():
    cheap = _weigh(base=10 ** 7)
    assert cheap["min_gas"] == 3 * 1_000_000 + 2 * u.KEEP_PAY + u.KEEP_MORE and cheap["fit"] == 2 and cheap["fill"] == u.NO_FILL
    tight = _weigh(base=int(1.4 * G))                                          # 5 ドルの上限に、3 倍の枠は入らない
    assert 1_300_000 < tight["min_gas"] < 2_500_000 and tight["fit"] == 2
    assert _weigh(base=int(4.5 * G))["fit"] == 0
    a, b = _weigh(base=10 ** 7), _weigh(base=10 ** 7, byte=10 ** 10)           # Arbitrum のデータ代は、ガスの量として足す
    assert b["gas"] - a["gas"] == 900 * 10 ** 10 // 10 ** 7 < b["limit"] - a["limit"] and b["cost"] - a["cost"] == pytest.approx(900 * 10 ** 10 / 1e18 * 1335.8)
    a, b = _weigh("optimism", base=10 ** 7), _weigh("optimism", base=10 ** 7, byte=10 ** 10)      # Optimism・Base では別に引かれる
    assert b["gas"] == a["gas"] and b["cost"] - a["cost"] == pytest.approx(900 * 10 ** 10 / 1e18 * 1335.8)


@pytest.mark.parametrize("ch,tip", [("arbitrum", 0), ("optimism", 10 ** 6), ("base", 10 ** 6)])
def test_the_frame_stays_under_the_limit_of_one_transaction(ch, tip):
    """使うガスが多い組でも、送る係の枠（見積もり × 1.2。見積もりは 1.5% まで多めに出る）が、取引 1 件の上限（TX_GAS）を超えない。入らない組は「収まらない」にする。
    539 万〜765 万は、12-04 の Optimism の本物の大口が使うガス（値打ち 211〜914 ドル）。3 倍の枠のままだと、見積もりが LowGas で取り消しになるか、枠が上限を超えて送れなかった。"""
    cap, seen = {"arbitrum": 32_000_000}.get(ch, 16_777_216), set()
    for used in (4_000_000, 5_000_000, 5_387_159, 6_781_311, 7_653_652, 9_000_000, 10_400_000, 12_000_000, 13_500_000, 14_000_000, 21_000_000, 25_900_000, 27_000_000):
        for lots in (1, 3):
            g = _weigh(ch, used, lots=lots, base=10 ** 6, tip=tip)
            assert not g["fit"] or (g["min_gas"] + u.GAS_BASE) * 1.015 * 1.2 <= cap, (used, lots)
            assert g["fit"] < 2 or g["min_gas"] >= used * u.GAS_LEAST
            assert not g["fit"] or (g["min_gas"] + u.GAS_BASE + 100_000) * 1.015 * 1.2 <= cap + 2, (used, lots)      # データが大きいと見積もりがもう少し多めに出る（いちばん悪い時で 2,656 ガス超えた）分の余り
            assert bool(g["fit"]) == ((used + u.KEEP_PAY * (lots + 1) + u.KEEP_MORE + u.GAS_BASE + 100_000) * 1.015 * 1.2 <= cap), (used, lots)      # 使う分だけでも入らなければ、選ばない
            seen.add((g["fit"], g["min_gas"] >= used * u.GAS_GROW))
    assert seen == {(2, True), (2, False), (1, False), (0, False)}
    if ch != "arbitrum":
        assert 1.75 < _weigh(ch, 7_653_652, base=10 ** 6, tip=tip)["min_gas"] / 7_653_652 < 1.8                                                       # いちばん重かった本物でも、使う分の 1.7 倍は残る


def test_the_frame_covers_the_data_gas_the_estimate_adds():
    """Arbitrum の見積もりには、データ代が払う分より多めに入る。本物の calldata 12 件のうち 6 件：(大きさの見込み, 1 バイトの値段, 基本料金, 見積もりに入るデータ代〔NodeInterface の答え × 8/7〕)。
    費用（gas・cost）には、多めの分を入れない。"""
    for size, byte, base, real in ((724, 706001715136, 76410000, 8657948), (443, 706001715136, 78512000, 5970936), (741, 58052336400, 473252000, 116341), (721, 58052336400, 643334000, 85009),
                                   (340, 58052336400, 1137620000, 26887), (393, 371316752, 154230000, 1454)):
        a, b = (_weigh(used=1_170_953, size=size, base=base, byte=x) for x in (0, byte))
        assert real <= b["limit"] - b["min_gas"] - u.GAS_BASE <= real * 1.18 and b["gas"] - a["gas"] == byte * size // base < real, size


def test_top_up_only_when_the_purse_is_low():
    ch, px = "arbitrum", 1335.8
    usdc, weth = u.CHAINS[ch]["mids"][1], u.CHAINS[ch]["weth"]
    u.NET[(ch, *u.pair(usdc, weth))] = (time.time(), [("0x" + "7" * 40, 0, 500), ("0x" + "8" * 40, 0, 500)])
    fill = lambda **k: _weigh(base=10 ** 7, **k)["fill"]  # noqa: E731
    assert fill(bal=7 * 10 ** 15) == u.NO_FILL and fill(bal=None) == u.NO_FILL                       # 半分より多く残っている・残高が読めない
    tok, pool, amount, most, pay = fill(bal=2 * 10 ** 15)
    assert (tok, pool) == (usdc, "0x" + "7" * 40) and amount == pytest.approx(10 ** 16, rel=1e-6)    # 0.002 → 0.012 ETH まで
    assert most == pytest.approx(0.01 * px * 1.03 * 1e6, rel=1e-6) and most <= pay <= most + 2      # 払う分の上限（100 万分の 1 ドル）
    assert fill(bal=2 * 10 ** 15, value=6.0)[2] == pytest.approx(2 / px * 1e18, rel=1e-6)              # 利益の 3 分の 1 まで
    assert fill(bal=2 * 10 ** 15, value=2.0) == u.NO_FILL                                               # 1 ドルに満たない
    assert fill(bal=2 * 10 ** 15, pay=weth) == (weth, u.ZERO, pytest.approx(10 ** 16, rel=1e-6), 0, pytest.approx(0.01 * px * 1.03e6, rel=1e-6))      # base が WETH なら、ほどくだけ
    u.NET.clear()
    assert fill(bal=2 * 10 ** 15) == u.NO_FILL                                                          # 売り場を知らない


def test_a_small_refill_is_asked_while_the_purse_is_nearly_empty():
    """2027-01-01：残高がガス代の 20 本分より少ない間は、着くまでに値打ちが大きく減っても通る額だけを頼む（ガス代の 3 倍・利益の 50 分の 1・0.5 ドルの、いちばん大きいもの）。
    前は「見込みの 3 分の 1」で、12-04 の再現では、約 8 ドル受け取った当たりでも 1 ドルも足されず、残高が尽きた。Base（LOW_GAS に無い）は変えない。"""
    ch, px = "arbitrum", 1335.8
    usdc, weth = u.CHAINS[ch]["mids"][1], u.CHAINS[ch]["weth"]
    u.NET[(ch, *u.pair(usdc, weth))] = (time.time(), [("0x" + "7" * 40, 0, 500)])

    def ask(value, base, bal=2 * 10 ** 15, **k):
        g = _weigh(base=base, bal=bal, value=value, **k)
        return g["fill"][2] / 1e18 * px, g["cost"], g["fill"][4]
    for value in (6.0, 13.0):
        usd, cost, pay = ask(value, 3 * 10 ** 8)
        assert usd == pytest.approx(3 * cost, rel=1e-6) and pay == pytest.approx(usd * 1.03e6, abs=2) and u.FLOOR * cost + pay / 1e6 < value      # 値打ちが半分以下に減って着いても足される
    assert ask(1.6, 10 ** 8)[0] == pytest.approx(0.5, rel=1e-6) and ask(0.9, 10 ** 8)[0] == 0      # 0.5 ドルから。最低の値打ちに届かなくなるなら頼まない
    assert ask(237.0, 10 ** 8)[0] == pytest.approx(4.74, rel=1e-6)                                  # 大きい見込みは 50 分の 1
    assert ask(5911.0, 3 * 10 ** 8)[0] == pytest.approx(0.01 * px, rel=1e-6)                        # とても大きければ、前と同じく 0.012 ETH まで
    assert ask(13.0, 10 ** 7)[0] == pytest.approx(13 / 3, rel=1e-6)                                 # 残高が足りている（20 本分より多い）間は、前と同じ
    x = {"usd": 50_000.0, "base": u.CHAINS["base"]["mids"][1], "base_usd": 1.0, "scale": 10 ** 6}
    u.NET[("base", *u.pair(x["base"], u.CHAINS["base"]["weth"]))] = (time.time(), [("0x" + "7" * 40, 0, 500)])
    fill = u.top_up("base", {"lots": [(x, [])], "value": 13.0, "cost": 0.5}, (10 ** 9, 0, 0, 10 ** 15), px)
    assert fill[2] / 1e18 * px == pytest.approx(0.003 * px, rel=1e-6) and "base" not in u.LOW_GAS    # Base は前と同じ（min(0.004 ETH まで, 3 分の 1)）
    u.NET.clear()


def test_packed_is_close_to_the_compressed_size():
    import random
    r = random.Random(3)
    adr = lambda: "0x%040x" % r.getrandbits(160)  # noqa: E731
    c = u.CHAINS["arbitrum"]
    for n in (1, 2, 4, 8):
        for lots in (1, 2, 3):
            rows = []
            for _ in range(lots):
                x = {"comet": r.choice(c["comets"]), "asset": adr(), "scale": 10 ** 6, "base_usd": 1.0}
                ps = [([(adr(), 0, r.choice(c["mids"]))] * (k % 3) + [(adr(), 0, c["mids"][1])], 0, 100 * (k + 1), r.randrange(M), M) for k in range(n)]
                rows.append((x, ps))
            d = u.sweep_data(rows, 1_234_567, 2_345_678)
            assert 1.0 < u.packed(d) / len(zlib.compress(d, 9)) < 1.7, (n, lots)


def test_sweep_data_values_every_base_in_millionths_of_a_dollar():
    row = lambda scale, usd: {"comet": A, "asset": B, "scale": scale, "base_usd": usd}  # noqa: E731
    p = [([(X, 0, Y)], 0, 500, M, M)]
    lots, need, gas, fill = decode(u.SWEEP_T, u.sweep_data([(row(10 ** 6, 1.0), p), (row(E18, 1335.8), p)], 7, 8)[4:])
    assert [x[2:4] for x in lots] == [(10 ** 12, E18), (10 ** 24, 1335800000)] and (need, gas) == (7, 8) and fill == u.NO_FILL
    assert lots[0][4] == ((((X, 0, Y),), 0, 500, M, M),)


def test_multicall_keeps_the_order_and_splits(monkeypatch):
    sizes = []

    def call(chain, to, data, block="latest", **k):
        q = decode(["bool", "(address,bytes)[]"], data[4:])[1]
        sizes.append(len(q))
        time.sleep(0.02 if len(sizes) == 1 else 0)                             # 先に頼んだまとまりが、後から返る
        return encode(["(bool,bytes)[]"], [[(True, x[1]) for x in q]])
    monkeypatch.setattr(u, "call", call)
    got = u.multicall("base", [(A, u.words(i)) for i in range(370)])
    assert [u.word_int(x[1]) for x in got] == list(range(370)) and sorted(sizes) == [70, 150, 150]
    assert u.multicall("base", []) == []


def test_probe_splits_what_is_too_heavy(monkeypatch):
    asked = []

    def call(chain, to, data, override=None, block="latest", gas=None):
        n = len(decode(["bool", "(address,bytes)[]"], data[4:])[1])
        asked.append(n)
        assert gas == u.PLAN_GAS and override[u.DRY_ADDR]["stateDiff"]["0x" + "0" * 64].endswith(u.MULTICALL3[2:].lower())
        if n > 2:
            raise u.RpcError({"message": "out of gas"})
        return encode(["(bool,bytes)[]"], [[(False, u.S_NEP + u.words(5 * 10 ** 6, u.NO_PROFIT, 700_000))] * n])
    monkeypatch.setattr(u, "call", call)
    row = {"comet": A, "asset": B, "scale": 10 ** 6, "base_usd": 1.0}
    rev = []
    got = u.probe("base", [[[(row, [([(X, 0, Y)], 0, i, M, M)])] for i in range(5)]], rev)
    assert [g["lots"][0][1][0][2] for g in got] == list(range(5)) and asked == [5, 2, 3, 1, 2] and rev == []
    assert all(g["value"] == 5.0 and g["used"] == 700_000 for g in got)
    monkeypatch.setattr(u, "call", lambda *a, **k: (_ for _ in ()).throw(u.RpcError({"message": "rate limit"})))
    assert u.probe("base", [[[(row, [])]]], rev) == [] and rev == [("rpc_denied", "rpc")]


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
        if chain == "base":                   # 枠が無いという返事が遅い
            time.sleep(0.15)
            raise u.RpcError({"message": "no capacity for lane paper"})
        if chain == "optimism":               # 遅いが読めた
            time.sleep(0.15)
            res["chains"][chain] = {"lots": 0}
    monkeypatch.setattr(u, "one_chain", one)
    monkeypatch.setattr(u, "SLOW_SEC", 0.1)
    st = {}
    assert u.step(st)["errors"] == 1 and sorted(seen) == sorted(u.CHAINS)
    seen.clear()
    r = u.step(st)
    assert sorted(seen) == ["arbitrum", "optimism"] and r["chains"]["base"] == {"rest": True}       # 遅くても読めた所は休ませない


def test_warm_reads_the_pools_before_the_stock_appears(monkeypatch):
    monkeypatch.setitem(u.CHAINS, "optimism", {**u.CHAINS["optimism"], "mids": (X, Y)})
    m = {"comets": {"0xc1": {"base": B, "assets": {A: {}}}, "0xc2": {"base": X, "assets": {A: {}}}}}
    asked = []

    def load(ch, pairs, block="latest"):
        asked.append(list(pairs))
        u.NET.update({(ch, *p): (now[0], [(f"0xpool{len(asked)}", 0, 100)]) for p in pairs})
    now = [10 ** 9]
    monkeypatch.setattr(u, "load_pairs", load)
    allp = len({u.pair(a, b) for a in (A, X, Y, B) for b in (A, X, Y, B) if a != b})                  # 2 つ目の Comet の組は、1 つ目に含まれる
    assert u.warm("optimism", m, now[0]) == (min(u.WARM_PAIRS, allp), allp)
    assert u.warm("optimism", m, now[0] + 1)[0] == min(u.WARM_PAIRS, allp) and len(asked) == 1        # 続けては聞かない
    for k in range(2, 6):
        now[0] += u.WARM_SEC + 1
        got = u.warm("optimism", m, now[0])
    assert got == (allp, allp) and sum(map(len, asked)) == allp                                        # 全部そろえば、古くなるまで聞かない
    now[0] += u.NET_TTL
    u.warm("optimism", m, now[0])
    assert sum(map(len, asked)) == allp + min(u.WARM_PAIRS, allp)
    # 在庫が出た時に、まだ調べていない組があれば、その場で全部調べる
    u.NET.clear()
    asked.clear()
    assert len(u.pools_of("optimism", [{"asset": A, "base": B}])) == 1 and sorted(asked[0]) == sorted(u.pairs_of("optimism", A, B))


# ---------- 契約と単位（anvil。偽の Comet・値段が動くプール・工場） ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(200):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.02)
    raise TimeoutError


@pytest.fixture(scope="module")
def node():
    """anvil を 1 つだけ起動して、テストごとに snapshot で元に戻す。"""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--gas-limit", "200000000"])
    url = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(200):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.05)
        yield url
    finally:
        p.terminate()
        p.wait(10)


class Env:
    """偽の市場。番地の順（契約の中で売る向きが変わる）を選べるように、トークンは先に 8 個置いて、番地の順に役を決める。"""

    def __init__(self, url):
        self.url = url
        self.arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(UNITDIR / "live" / "Contract.sol")}
        self.admin, self.other = (a.lower() for a in _rpc(url, "eth_accounts", [])[:2])
        t = sorted(self.d("Token") for _ in range(8))
        self.lo, self.mid, self.usd, self.weth, self.hi, self.junk = t[0], t[1], t[3], t[4], t[6], t[7]
        self.comet = self.d("MockComet", ["address", "uint256", "uint256"], [self.usd, 10 ** 6, 10 ** 8])
        self.comet_w = self.d("MockComet", ["address", "uint256", "uint256"], [self.weth, E18, 2000 * 10 ** 8])
        for c, a, px in ((self.comet, self.weth, 2000), (self.comet, self.lo, 1600), (self.comet, self.hi, 0.4), (self.comet_w, self.lo, 1600), (self.comet_w, self.hi, 0.4)):
            self.t(c, "add(address,uint256)", [a, int(px * 10 ** 8)])
        self.v3, self.cl, self.alg, self.mc = self.d("MockFactory"), self.d("MockFactory"), self.d("MockFactory"), self.d("MockMulticall")
        self.usd_of = {self.usd: (6, 1.0), self.mid: (18, 1.0), self.weth: (18, 2000.0), self.lo: (18, 1600.0), self.hi: (18, 0.4)}
        self.t(self.weth, "deposit()", value=10 ** 21)                    # ほどく（withdraw）ための ETH
        self.c = self.d("CometSweeper", ["address", "address"], [self.admin, self.weth])

    def send(self, to, data, frm=None, value=0, gas=25_000_000):
        tx = {"from": frm or self.admin, "data": data, "gas": hex(gas), "value": hex(value), **({"to": to} if to else {})}
        return _receipt(self.url, _rpc(self.url, "eth_sendTransaction", [tx]))

    def d(self, name, types=(), args=()):
        r = self.send(None, "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex())
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def t(self, to, sig, args=(), frm=None, value=0):
        types = sig[sig.index("(") + 1:-1]
        return self.send(to, "0x" + (u.sel(sig) + encode(types.split(",") if types else [], list(args))).hex(), frm, value)

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.S_BALANCE + u.words(who)).hex()}, "latest"]), 16)

    def eth(self, who):
        return int(_rpc(self.url, "eth_getBalance", [who, "latest"]), 16)

    def raw(self, a, b, qa, qb):
        """qa 個の a と qb 個の b が釣り合う値段 → (√値段 × 2^96, 流動性)"""
        x, y = (qa, qb) if a < b else (qb, qa)
        return int((y / x) ** 0.5 * 2 ** 96), int((x * y) ** 0.5)

    def pool(self, a, b, usd, fee=500, kind=0, off=0.0, width=0.3, book=None):
        """a と b のプール。usd：片側の見かけの深さ（ドル）、off：a の値段のずれ。book：(工場, 鍵) に載せる。"""
        (da, pa), (db, pb) = self.usd_of[a], self.usd_of[b]
        qa, qb = int(usd / pa * 10 ** da), int(usd / pb * (1 + off) * 10 ** db)
        s, liq = self.raw(a, b, qa, qb)
        at = self.d("MockCLPool", ["address", "address", "uint160", "uint128", "uint256", "uint8", "uint160", "uint160"],
                    [a, b, s, liq, fee, kind, int(s / (1 + width)), int(s * (1 + width))])
        for tok, q in ((a, qa), (b, qb)):
            self.t(tok, "mint(address,uint256)", [at, q])
        if book:
            self.t(book[0], "put(address,address,uint256,address)", [a, b, book[1], at])
        return at

    def move(self, pool, a, b, by):
        """他人の売買で、a の値段が by 倍になる。"""
        s = int(_rpc(self.url, "eth_call", [{"to": pool, "data": "0x3850c7bd"}, "latest"])[2:66], 16)
        self.t(pool, "set(uint160)", [int(s * (by if a < b else 1 / by) ** 0.5)])

    def stock(self, a, usd, comet=None):
        """引き取りで、割引前の値段で usd ドル分の在庫が増える。"""
        d, p = self.usd_of[a]
        self.t(a, "mint(address,uint256)", [comet or self.comet, int(usd / p * 10 ** d)])

    def lot(self, a, comet=None):
        w = comet == self.comet_w
        return {"key": f"{comet or self.comet}|{a}", "comet": comet or self.comet, "asset": a, "base": self.weth if w else self.usd, "scale": E18 if w else 10 ** 6, "base_usd": 2000.0 if w else 1.0}

    def got(self, lots, fill=u.NO_FILL, gas=30_000_000):
        """届かない最低の値打ちを渡して、値打ち（100 万分の 1 ドル）と使うガスを読む。"""
        e = self.err(u.sweep_data(lots, fill=fill), gas=gas)
        assert e[:4] == u.S_NEP and u.word_int(e[4:], 1) == u.NO_PROFIT, e.hex()
        return u.word_int(e[4:]), u.word_int(e[4:], 2)

    def err(self, data, frm=None, gas=30_000_000):
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": self.c, "data": "0x" + data.hex(), "gas": hex(gas)}, "latest"]}, timeout=20).json()
        return bytes.fromhex(j["error"].get("data", "0x")[2:]) if "error" in j else b""

    def go(self, lots, need=0, min_gas=0, fill=u.NO_FILL, frm=None, gas=25_000_000):
        return self.send(self.c, "0x" + u.sweep_data(lots, need, min_gas, fill).hex(), frm, gas=gas)

    def empty(self):
        """契約には、トークンも native も残らない。"""
        return [self.bal(t, self.c) for t in self.usd_of] == [0] * 5 and self.eth(self.c) == 0


@pytest.fixture()
def env(node, monkeypatch):
    snap = _rpc(node, "evm_snapshot", [])
    try:
        e = Env(node)
        monkeypatch.setattr(u, "RELAY", node + "?chain=")          # 手元のチェーンは道の名前を受けないので、後ろに付くだけの形にする
        monkeypatch.setattr(u, "MULTICALL3", e.mc)
        monkeypatch.setattr(u, "CHAINS", {"x": {"comets": (e.comet, e.comet_w), "weth": e.weth, "native_src": (e.comet, e.weth), "v3": (e.v3,), "cl": (e.cl,), "alg": (e.alg,),
                                                "mids": (e.weth, e.usd, e.mid), "min_usd": 1.0}})
        monkeypatch.setitem(u.L1_ASK, "x", (e.other, "getPricesInWei()", (), 1, 1))      # コードの無い番地：データの値段は 0
        monkeypatch.setitem(u.GAS_CAP_GWEI, "x", 5.0)
        monkeypatch.setitem(u.TX_GAS, "x", 1 << 24)
        monkeypatch.setitem(u.GAS_FULL, "x", 0.004)
        _rpc(node, "anvil_setBalance", [u.SENDER, hex(E18)])
        yield e
    finally:
        _rpc(node, "evm_revert", [snap])


ALMOST = 999_990                                                     # 在庫のほぼ全部（100 万分の 10 だけ残す）


def path(*hops, pivot=0, cut=500, part=M, share=M):
    return [tuple(h) for h in hops], pivot, cut, part, share


@need_evm
@pytest.mark.parametrize("side", ["lo", "hi"])
def test_the_whole_stock_can_be_sold(env, side):
    """契約は、払う額を切り上げてから Comet に買わせる。前の版は、在庫をちょうど全部（割合 100 万分の 100 万）売ると、買える量が在庫を少し超え、Comet が断って、その道は 0 だった（いまは切り上げの分だけ少なく買う）。
    本物の Comet でも同じ（Arbitrum のブロック 429055201、Comet 0xd98be00b… の WETH 47,159 ドル分：見込み 1,728 ドル → 試算 0）。100 万分の 10 残せば、全部の時の見込みどおり取れる。"""
    a = getattr(env, side)
    at = env.pool(a, env.usd, 1_000_000)
    env.stock(a, 10_000)
    got = {n: env.got([(env.lot(a), [path((at, 0, env.usd), share=n)])])[0] / 1e6 for n in (M, ALMOST, 985_000)}
    assert got[M] == pytest.approx(got[ALMOST], rel=1e-4) and got[ALMOST] == pytest.approx(10_000 * 0.9995 / 1.01 - 9_500, rel=1e-3) and got[985_000] == pytest.approx(got[ALMOST] * 0.985, rel=0.01)


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["CometSweeper"]["bin-runtime"]
    assert len(now) > 5000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("side,kind", [("lo", 0), ("hi", 1), ("lo", 2), ("hi", 0)])
def test_one_pool_is_sold_down_to_the_discount_price(env, side, kind):
    """深い在庫：手数料の後の値段が、割引の値段と釣り合う所まで売って止まる。利益は手計算と合い、最低の値打ちに 1 足りなければ全部取り消し。"""
    a = getattr(env, side)
    at = env.pool(a, env.usd, 1_000_000, 500, kind)
    env.stock(a, 5_000_000)
    lots = [(env.lot(a), [path((at, int(kind == 1), env.usd))])]
    # √値段は 1 → sqrt(0.95 / 0.9995) まで下がる。流動性 100 万ドル分：売る量（ドル）＝ 100 万 ×（1 / s − 1）÷ 0.9995、受け取り ＝ 100 万 ×（1 − s）
    s = (0.95 / 0.9995) ** 0.5
    want = 1e6 * (1 - s) - 1e6 * (1 / s - 1) / 0.9995 * 0.95
    got, used = env.got(lots)
    assert got / 1e6 == pytest.approx(want, rel=1e-3) and 300 < want < 700 and 150_000 < used < 600_000
    before, left = env.bal(env.usd, env.admin), env.bal(a, env.comet)
    assert env.go(lots, got + 1)["status"] == "0x0" and env.bal(env.usd, env.admin) == before and env.bal(a, env.comet) == left
    r = env.go(lots, got)
    assert r["status"] == "0x1" and env.bal(env.usd, env.admin) - before == got and env.empty()
    sold = (left - env.bal(a, env.comet)) / 1e18 * env.usd_of[a][1]
    assert sold == pytest.approx(1e6 * (1 / s - 1) / 0.9995, rel=1e-3)
    assert env.got(lots)[0] < got / 1000                                                 # 取り切った後には、ほとんど残っていない


@need_evm
def test_only_the_owner_and_only_with_the_promised_gas(env):
    at = env.pool(env.lo, env.usd, 1_000_000)
    env.stock(env.lo, 100_000)
    lots = [(env.lot(env.lo), [path((at, 0, env.usd))])]
    assert env.go(lots, frm=env.other)["status"] == "0x0" and env.err(u.sweep_data(lots, 0), env.other)[:4] == u.sel("NotOwner()")
    assert env.err(u.sweep_data(lots, 0, 2_000_000), gas=1_900_000)[:4] == u.sel("LowGas()")
    assert env.go(lots, 0, 2_000_000, gas=1_900_000)["status"] == "0x0"
    for cb in ("uniswapV3SwapCallback", "algebraSwapCallback", "pancakeV3SwapCallback"):      # 外からの呼び戻し（owner からでも）。取引の前も後も
        data = u.sel(cb + "(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 0, encode(["address", "uint256"], [env.usd, 10 ** 30])])
        assert env.err(data)[:4] == env.err(data, env.other)[:4] == env.err(data, u.ZERO)[:4] == u.sel("BadCallback()")
    assert env.go(lots, 1, 2_000_000, gas=2_200_000)["status"] == "0x1"
    assert env.err(data)[:4] == env.err(data, u.ZERO)[:4] == u.sel("BadCallback()") and env.empty()


@need_evm
def test_bad_paths_do_not_stop_the_good_one(env):
    """だめな道・その道だけで損になる道は、無かったことになる。残りの道の利益は、良い道だけの時と同じ。"""
    a, usd = env.lo, env.usd
    good = env.pool(a, usd, 1_000_000)
    cheap = env.pool(a, usd, 1_000_000, off=-0.2)                      # 割引の値段より安い
    thin = env.pool(env.mid, usd, 200)                                 # 2 段目が浅すぎる
    to_mid = env.pool(a, env.mid, 1_000_000)
    alg = env.pool(a, usd, 1_000_000, kind=1)
    other = env.pool(env.hi, usd, 1_000_000)                           # 担保と関係ないプール（表の間違いのまね）
    env.stock(a, 5_000_000)
    lot = env.lot(a)
    want, _ = env.got([(lot, [path((good, 0, usd))])])
    bad = [path((env.junk, 0, usd)),                                    # プールでない番地
           path((alg, 0, usd)),                                         # 種類の間違い（slot0 が無い）
           path((cheap, 0, usd)), path((other, 0, usd)),
           path((to_mid, 0, env.mid), (thin, 0, usd)),                  # 2 段目で売り切れない → 取り消し
           path((to_mid, 0, env.mid)),                                  # 終わりが base でない
           path((good, 0, usd), part=0)]                                # 進めてよい割合が 0
    assert env.got([(lot, bad)])[0] == 0
    assert env.got([(lot, bad + [path((good, 0, usd))])])[0] == want == env.got([(lot, [path((good, 0, usd))] + bad)])[0] > 300 * M
    r = env.go([(lot, bad + [path((good, 0, usd))])], want)
    assert r["status"] == "0x1" and env.bal(usd, env.admin) == want and env.empty()


@need_evm
def test_what_is_left_after_the_price_or_the_stock_moved(env):
    """送った後に、値段が下がる・在庫が減る・売り止めになる：同じ calldata のまま、残っている分だけ取る。無ければ、何も取らずに終わるか、最低の値打ちで取り消し。"""
    a, usd = env.hi, env.usd
    at = env.pool(a, usd, 1_000_000)
    env.stock(a, 5_000_000)
    lots = [(env.lot(a), [path((at, 0, usd))])]
    full = env.got(lots)[0]
    env.move(at, a, usd, 0.98)
    less = env.got(lots)[0]
    assert full * 0.2 < less < full * 0.5                               # 値段の差は 5% → 3%：利益は だいたい 2 乗で減る
    env.move(at, a, usd, 0.95)
    assert env.got(lots)[0] == 0 and env.go(lots, 1)["status"] == "0x0"
    env.move(at, a, usd, 1 / 0.98 / 0.95)
    env.t(a, "mint(address,uint256)", [env.other, 1])
    env.t(usd, "mint(address,uint256)", [env.other, 10 ** 13])           # 他人が、在庫をほとんど買う（残り 1 万ドル分）
    env.t(usd, "approve(address,uint256)", [env.comet, 10 ** 13], env.other)
    assert env.t(env.comet, "buyCollateral(address,uint256,uint256,address)", [a, 0, int(4_990_000 * 0.95 * M), env.other], env.other)["status"] == "0x1"
    left = env.bal(a, env.comet)
    lots = [(env.lot(a), [path((at, 0, usd), share=ALMOST)])]
    part = env.got(lots)[0]
    assert part / 1e6 == pytest.approx(10_000 * 0.9995 / 1.01 - 9_500, rel=1e-3)      # 1 万ドル分を 9,500 ドルで買い、100 万ドルの深さの売り場に売る（手数料 0.05%）
    assert env.go(lots, part)["status"] == "0x1" and env.bal(a, env.comet) <= left * 1.1e-5      # 残りは塵だけ
    env.stock(a, 100_000)
    env.t(env.comet, "setClosed(bool)", [True])
    assert env.got(lots)[0] == 0
    env.t(env.comet, "setClosed(bool)", [False])
    assert env.got(lots)[0] > 0 and env.empty()


@need_evm
def test_nothing_to_sell(env):
    at = env.pool(env.lo, env.usd, 1_000_000)
    lots = [(env.lot(env.lo), [path((at, 0, env.usd))])]
    assert env.got(lots)[0] == 0 and env.go(lots, 1)["status"] == "0x0"
    r = env.go(lots, 0)
    assert r["status"] == "0x1" and int(r["gasUsed"], 16) < 150_000 and env.bal(env.usd, env.admin) == 0


@need_evm
@pytest.mark.parametrize("pivot", [0, 1, 2])
@pytest.mark.parametrize("side", ["lo", "hi"])
def test_three_hops_with_every_kind_of_pool(env, side, pivot):
    """担保 → WETH → 途中の通貨 → base。3 種類の呼び戻しが混ざり、どの段に値段の上限を掛けても、売れ残りも借りも残らない。"""
    a = getattr(env, side)
    p = [env.pool(a, env.weth, 2_000_000, 500, 1), env.pool(env.weth, env.mid, 1_000_000, 100, 2), env.pool(env.mid, env.usd, 4_000_000, 100, 0)]
    env.stock(a, 40_000)
    part = (285_714, 571_428, 142_857)[pivot]                          # 値動きの分け前：深さ 200 万・100 万・400 万ドル → 1/2 : 1 : 1/4
    lots = [(env.lot(a), [path((p[0], 1, env.weth), (p[1], 0, env.mid), (p[2], 0, env.usd), pivot=pivot, cut=700, part=part, share=985_000)])]
    got, _ = env.got(lots)
    sold = env.bal(a, env.comet)
    r = env.go(lots, got)
    sold = (sold - env.bal(a, env.comet)) / 1e18 * env.usd_of[a][1]
    assert r["status"] == "0x1" and env.bal(env.usd, env.admin) == got and env.empty()
    assert 13_000 < sold < 15_500 and 0.022 < got / 1e6 / sold < 0.027      # 差 4.9% の半分が利益。値段が動く分（1.75 ÷ 100 万）で割った量


@need_evm
def test_two_stocks_and_two_bases_in_one_transaction(env):
    """2 つの在庫（ドル建てと WETH 建て）を 1 回で。値打ちはドルでそろえて足し、base は両方とも owner へ。片方が売り切れても、もう片方を取る。"""
    p1, p2 = env.pool(env.lo, env.usd, 1_000_000), env.pool(env.hi, env.weth, 1_000_000)
    env.stock(env.lo, 50_000)
    env.stock(env.hi, 30_000, env.comet_w)
    one, two = (env.lot(env.lo), [path((p1, 0, env.usd))]), (env.lot(env.hi, env.comet_w), [path((p2, 0, env.weth))])
    a, b = env.got([one])[0], env.got([two])[0]
    both, _ = env.got([one, two])
    assert a > 500 * M and b > 500 * M and both == pytest.approx(a + b, abs=2)
    snap = _rpc(env.url, "evm_snapshot", [])
    assert env.go([one, two], both)["status"] == "0x1"
    assert env.bal(env.usd, env.admin) == a and env.bal(env.weth, env.admin) - 10 ** 21 == pytest.approx(b / 2000 * 10 ** 12, rel=1e-6) and env.empty()
    _rpc(env.url, "evm_revert", [snap])
    env.go([one], 0)
    assert env.got([one, two])[0] == pytest.approx(b, rel=1e-3)


@need_evm
def test_part_of_the_profit_becomes_gas(env):
    """ガスの補充：利益の一部を native に替えて owner へ。替えられない時は、何も替えずに全部 base で渡す（取引は通る）。"""
    a, usd, weth = env.lo, env.usd, env.weth
    at, wp = env.pool(a, usd, 1_000_000), env.pool(usd, weth, 1_000_000)
    env.stock(a, 50_000)
    lots, want = [(env.lot(a), [path((at, 0, usd))])], 5 * 10 ** 15       # 0.005 ETH ＝ 10 ドル
    got, _ = env.got(lots)

    def run(ls, fill, tok, need=1, **k):
        snap = _rpc(env.url, "evm_snapshot", [])
        e0, t0 = env.eth(env.admin), env.bal(tok, env.admin)
        r = env.go(ls, need, fill=fill, **k)
        assert r["status"] == "0x1" and env.empty()
        out = env.eth(env.admin) - e0 + int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16), env.bal(tok, env.admin) - t0
        _rpc(env.url, "evm_revert", [snap])
        return out
    assert run(lots, u.NO_FILL, usd) == (0, got)
    eth, left = run(lots, (usd, wp, want, 11 * M, 11 * M), usd)
    assert eth == want and (got - left) / 1e6 == pytest.approx(10 / 0.9995, rel=1e-4)
    assert run(lots, (usd, wp, want, 11 * M, 11 * M), usd, need=got - 5 * M) == (0, got)      # 補充すると最低の値打ちに届かない：補充だけをやめて、取引は通す
    for fill in ((usd, wp, want, 9 * M, 0), (usd, env.junk, want, 11 * M, 0), (usd, at, want, 11 * M, 0), (usd, wp, 10 ** 24, 2 ** 200, 0)):      # 払いすぎ・売り場でない・違うプール・利益より多い
        assert run(lots, fill, usd) == (0, got), fill
    env.stock(a, 50_000, env.comet_w)                                    # base が WETH：ほどくだけ
    ap = env.pool(a, weth, 1_000_000)
    wl = [(env.lot(a, env.comet_w), [path((ap, 0, weth))])]
    g = env.got(wl)[0] * 10 ** 12 / 2000
    assert run(wl, (weth, u.ZERO, want, 0, 10 * M), weth) == (want, pytest.approx(g - want, rel=1e-5))
    assert run(wl, (weth, u.ZERO, 10 ** 21, 0, 2 * 10 ** 12), weth) == (0, pytest.approx(g, rel=1e-5))      # 利益より多い額：補充をやめて、全部 WETH で渡す
    assert env.go(wl, 1, fill=(weth, u.ZERO, 10 ** 21, 0, 0))["status"] == "0x0"                         # 払う額を偽っても、owner に渡る額が最低に届かなければ全部取り消し


@need_evm
def test_running_out_of_gas_keeps_what_was_taken(env):
    """ガスが足りなくなったら、残りの道をやめて、そこまでの分を持ち帰る。"""
    a, usd = env.lo, env.usd
    ps = [path((env.pool(a, usd, 300_000 + 1000 * i), 0, usd)) for i in range(6)]
    env.stock(a, 5_000_000)
    lots = [(env.lot(a), ps)]
    full, used = env.got(lots)
    seen = []
    for gas in (350_000, 450_000, 550_000, 650_000, 750_000, used + 600_000):
        snap = _rpc(env.url, "evm_snapshot", [])
        r = env.go(lots, 0, gas=gas)
        assert r["status"] == "0x1" and env.empty(), gas
        seen.append(env.bal(usd, env.admin))
        _rpc(env.url, "evm_revert", [snap])
    assert seen == sorted(seen) and seen[0] < full * 0.4 and len({x for x in seen if 0 < x < full}) >= 2 and seen[-1] == full, (seen, full, used)


@need_evm
def test_rescue_is_only_for_the_owner(env):
    env.t(env.junk, "mint(address,uint256)", [env.c, 7])
    env.send(env.c, "0x", value=5)
    for tok, n in ((env.junk, 7), (u.ZERO, 5)):
        assert env.t(env.c, "rescue(address,uint256)", [tok, n], env.other)["status"] == "0x0"
        assert env.t(env.c, "rescue(address,uint256)", [tok, n + 1])["status"] == "0x0"
        assert env.t(env.c, "rescue(address,uint256)", [tok, n])["status"] == "0x1"
    assert env.bal(env.junk, env.admin) == 7 and env.eth(env.c) == 0


def _market(e):
    """a（lo）の売り場：直接 3 つ（3 種類の工場）と、途中の通貨を通る道。hi は WETH 経由だけ。"""
    a, usd, weth, mid = e.lo, e.usd, e.weth, e.mid
    return [e.pool(a, usd, 400_000, 500, 0, book=(e.v3, 500)), e.pool(a, usd, 150_000, 300, 0, off=0.002, book=(e.cl, 50)), e.pool(a, usd, 90_000, 900, 1, off=-0.003, book=(e.alg, 0)),
            e.pool(a, weth, 700_000, 500, 0, off=0.001, book=(e.v3, 500)), e.pool(weth, usd, 3_000_000, 500, 2, book=(e.v3, 500)), e.pool(a, mid, 250_000, 100, 0, book=(e.v3, 100)),
            e.pool(mid, usd, 2_000_000, 100, 0, book=(e.v3, 100)), e.pool(e.hi, weth, 500_000, 500, 0, book=(e.v3, 500))]


def _ceiling(pools, sells, stock, cost, n=4000):
    """同じプールで、在庫をごく小さく分けて、いつもいちばん高い道に売ったときの利益（これより多くは取れない）。sells：[[(プール, 向き)…]…]"""
    px = {k: list(v) for k, v in pools.items()}

    def run(way, x, do):
        for at, up in way:
            s, liq, keep = px[at]
            d = x * keep
            new = 1 / (1 / s + d / liq) if up else s + d / liq
            x = liq * (s - new) if up else liq * (1 / s - 1 / new)
            if do:
                px[at][0] = new
        return x
    total, dx = 0.0, stock / n
    for _ in range(n):
        got, way = max((run(w, dx, False), i) for i, w in enumerate(sells))
        if got <= dx * cost:
            break
        total += run(sells[way], dx, True) - dx * cost
    return total


def _best_and_ceiling(env, usd):
    """→ (道の本数ごとの値打ち（契約で本当に売った時）, 理論の上限)（ドル）"""
    _market(env)
    env.stock(env.lo, usd)
    m = u.load_market({}, "x", time.time())
    _, native, weth_usd, stock, quotes, miss = u.read_stock("x", m)
    lot, = [x for x in u.lots_of("x", m, stock, weth_usd, quotes) if x["asset"] == env.lo]
    assert lot["usd"] == pytest.approx(usd * 0.95, rel=1e-6) and lot["cost"] == pytest.approx(1520e6 / 1e18) and not miss and native == 2000
    (_, sets), = u.plan("x", [lot])
    got = {}
    for ps in sets:
        got[len(ps)] = max(got.get(len(ps), 0), env.got([(lot, ps)])[0] / 1e6)
    pools = u.pools_of("x", [lot])
    now, ways = u.read_pools("x", pools), []
    for p in u.walks("x", pools, env.lo, env.usd):
        t, w = env.lo, []
        for at, _, b in p:
            w.append((at, t < b))
            t = b
        ways.append(w)
    assert len(pools) == 7 and len(ways) == 5
    rev = []
    best, pick = u.simulate("x", [lot], native, lambda: (10 ** 7, 0, 5 * G, E18, 0), rev)
    assert pick is best[lot["key"]] and pick["value"] == pytest.approx(max(got.values()), rel=0.01) and rev == [] and pick["net"] == pick["value"] - pick["cost"] > 0
    return got, _ceiling({at: (v[0], v[1], 1 - v[4] / 1e6) for at, v in now.items()}, ways, lot["stock"], lot["cost"]) / 1e6


@need_evm
@pytest.mark.parametrize("usd", [60_000, 400_000])
def test_the_choice_is_close_to_the_best_possible(env, usd):
    """在庫が売り場より大きい時：単位の選んだ道の組を、契約で本当に売ると、理論の上限の 97% 以上が取れる。"""
    got, top = _best_and_ceiling(env, usd)
    assert top * 0.97 <= max(got.values()) <= top * 1.001, (got, top)


@need_evm
def test_the_path_that_sells_the_rest_adds_to_the_profit(env):
    got, _ = _best_and_ceiling(env, 20_000)
    assert got[2] > got[1] * 1.2, got


@need_evm
@pytest.mark.parametrize("usd", [3_000, 20_000])
def test_a_stock_smaller_than_the_market_is_spread(env, usd):
    """在庫が売り場より小さい時も、道に分けて配るので、理論の上限の 97% 以上が取れる（前は 1 本目に全部を割り当て、3,000 ドルで 92%・2 万ドルで 77% だった）。"""
    got, top = _best_and_ceiling(env, usd)
    assert top * 0.97 <= max(got.values()), (got, top)


@need_evm
@pytest.mark.parametrize("l1_number", [False, True])
def test_step_from_the_look_to_the_real_transaction(env, monkeypatch, l1_number):
    """単位を通しで：在庫なし → 在庫が出る → 依頼 → その calldata を本物の取引として送る → 在庫が減る → 頼んだばかりの休み → 他人が買って won_race。"""
    if l1_number:                 # Arbitrum の形：契約から見える番号は、別のチェーンの番号。勝ち負けのログの範囲に使ってはいけない
        monkeypatch.setitem(u.CHAINS["x"], "l1_number", True)
        monkeypatch.setattr(u, "S_BLOCK", u.sel("tenTimesBlockNumber()"))
        _rpc(env.url, "anvil_setCode", [u.ARBSYS, "0x4360005260206000f3"])      # 本物の番号を返す窓口（ArbSys）
    ps = _market(env)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and r["chains"]["x"]["lots"] == 0, r
    assert r["chains"]["x"]["routes"].split("/")[0] == str(u.WARM_PAIRS)             # 在庫が無い間に、売り場を調べておく
    env.stock(env.lo, 20_000)
    env.stock(env.hi, 9_000)                                                          # 直接の売り場が無い → WETH を通る
    r = u.step(st)
    assert r["errors"] == 0 and r["sim_positive_step"] == r["opportunities"] == 2 and len(r["intents"]) == 1, r
    assert [c["result"] for c in r["candidates"]] == ["sim_ok"] * 2 and [c["stock_usd"] for c in r["candidates"]] == pytest.approx([19_000, 8_550], rel=1e-6)
    it = r["intents"][0]
    assert set(it) == {"chain", "why", "data"} and it["chain"] == "x" and it["why"].count("道 ") == 2       # 2 つの在庫を 1 回で
    lots, need, min_gas, fill = decode(u.SWEEP_T, bytes.fromhex(it["data"][10:]))
    c = r["candidates"]
    assert {x[1] for x in lots} == {env.lo, env.hi} and fill == u.NO_FILL and min_gas > 1_000_000 and it["data"].startswith("0xcebf408f")
    assert 0 < need < sum(x["profit_usd"] for x in c) * 1e6 and all(x["over_limit"] is False and 0 < x["send_usd"] <= u.TX_LIMIT_USD for x in c)
    json.dumps(st), json.dumps(r)
    # 同じ機会は数え直さず、すぐには依頼も出し直さない
    r = u.step(st)
    assert r["sim_positive_step"] == r["opportunities"] == 0 and "intents" not in r and r["sim_positive_now"] == 2
    st["asked"] = {k: t - u.INTENT_REPEAT_SEC for k, t in st["asked"].items()}
    it = u.step(st)["intents"][0]
    net = float(it["why"].split("純益 ")[1].split(" ドル")[0])                            # 2 つを 1 回で送った時の見込み（同じ売り場を使うので、別々の合計より少ない）
    assert 300 < net < sum(x["net_usd"] for x in c)
    # 送る係と同じように：ガスの見積もり × 1.2 を枠にして送る
    tx = {"from": env.admin, "to": env.c, "data": it["data"]}
    gas = int(int(_rpc(env.url, "eth_estimateGas", [tx]), 16) * 1.2)
    before = env.bal(env.usd, env.admin)
    done = env.send(env.c, it["data"], gas=gas)
    took = (env.bal(env.usd, env.admin) - before) / 1e6
    assert done["status"] == "0x1" and env.empty() and net < took < net * 1.01
    assert int(done["gasUsed"], 16) < sum(x["gas"] for x in c) < gas
    bought = sum(x["topics"][0] == u.T_BUY for x in done["logs"])
    r = u.step(st)                                                                    # 在庫が減った：先にプラスを見ていたので won_race
    assert r["race_cum"] == {"won_race": bought, "lost_race": 0, "unknown": 0} and "intents" not in r and not st["episodes"], r
    # 他人が、うちの依頼の後に買った
    env.stock(env.lo, 30_000)
    env.move(ps[0], env.lo, env.usd, 1.05)                                            # 売り場の値段が戻った
    n = r["race_cum"]["won_race"]
    r = u.step(st)
    assert r["sim_positive_step"] == r["opportunities"] + 1 == 1 and "intents" not in r      # 新しい機会と数えるが、試算だけの回し方では、頼んでから 45 秒は依頼を出さない
    st["asked"] = {k: t - u.INTENT_REPEAT_SEC for k, t in st["asked"].items()}
    assert len(u.step(st)["intents"]) == 1
    env.t(env.usd, "mint(address,uint256)", [env.other, 10 ** 11])
    env.t(env.usd, "approve(address,uint256)", [env.comet, 10 ** 11], env.other)
    assert env.t(env.comet, "buyCollateral(address,uint256,uint256,address)", [env.lo, 0, 20_000 * M, env.other], env.other)["status"] == "0x1"
    r = u.step(st)
    assert r["race_cum"]["won_race"] == n + 1 and r["races_last"][-1]["who"] == env.other
    assert int(r["races_last"][-1]["our_block"]) < r["races_last"][-1]["block"] <= int(_rpc(env.url, "eth_blockNumber", []), 16)


@need_evm
def test_one_reading_gives_the_same_offer_as_two(env, monkeypatch):
    """手元のチェーンの本物の契約で：知らせの道（在庫と売り場を 1 回で読む）と、今までの道が、同じ依頼を作る。その依頼は、本物の取引として通る。"""
    for d in u.OWN + ("NET",):
        monkeypatch.setattr(u, d, {})
    _market(env)
    monkeypatch.setattr(u, "practice_tick", lambda *a: None)
    monkeypatch.setattr(u, "LOOP_SEC", 3.0)
    m_ = u.load_market({}, "x", time.time())
    for _ in range(9):
        u.NET.pop(("x", "warm"), None)
        u.warm("x", m_, time.time())
    env.stock(env.lo, 20_000)
    env.stock(env.hi, 9_000)
    pools = u.known_pools("x", m_)
    got = u.read_stock("x", m_, pools=pools)
    assert got == u.read_stock("x", m_) and len(pools) == 8 and u.SHOT["x"] == (got[0], u.read_pools("x", pools))
    real, calls = u.rpc, []

    def rpc(chain, method, params, timeout=5):
        calls.append(method)
        if method == "qd_newHead":
            n = int(_rpc(env.url, "eth_blockNumber", []), 16)
            if params[0] == n:
                time.sleep(params[1] / 1000)
            return {"n": n, "t": time.time(), "now": time.time(), "fee": int(_rpc(env.url, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16), "ts": 1}
        return real(chain, method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    offers = {}
    for on in (False, True):
        for d in u.OWN:
            getattr(u, d).clear()
        monkeypatch.setattr(u, "HEAD_ON", frozenset({"x"}) if on else frozenset())
        monkeypatch.setattr(u, "RUNNER_CTX", {"alert": True, "crash": False, "heads": {"x": 1}}, raising=False)
        if on:
            u.read_fee("x")
            u.HOT["x"] = time.time() + 60      # 急いでいる時だけ、新しいブロックの知らせで動く
            u.head_tick(time.time())
            u.FEED["x"]["job"].result(5)
        del calls[:]
        r = u.step({})
        offers[on] = r["intents"][0], calls.count("eth_call"), r
    assert offers[True][0]["data"][:10] == offers[False][0]["data"][:10]
    a, b = (decode(u.SWEEP_T, bytes.fromhex(offers[on][0]["data"][10:])) for on in (False, True))
    assert a[0] == b[0] and a[3] == b[3] and b[1] == pytest.approx(a[1], rel=0.2)      # 売る物・道・割合は同じ。最低の値打ちは、ガスの値段の分だけ違ってよい
    assert offers[True][1] < offers[False][1]
    before = env.bal(env.usd, env.admin)
    assert env.send(env.c, offers[True][0]["data"], gas=12_000_000)["status"] == "0x1" and env.empty() and env.bal(env.usd, env.admin) > before
    for f in u.FEED.values():
        if f["job"]:
            f["job"].result(5)


@need_evm
def test_step_when_it_cannot_be_sent(env, monkeypatch):
    """1 回の上限・財布の残高に収まらない時は「上限を超える」と出す。残高が少なければ利益の一部をガスに替える。売り止めなら機会にしない。"""
    _market(env)
    env.stock(env.lo, 20_000)
    with monkeypatch.context() as mp:
        mp.setattr(u, "TX_LIMIT_USD", 1e-9)
        r = u.step({})
        assert r["over_limit_now"] == 1 and r["candidates"][0]["over_limit"] is True and r["candidates"][0]["result"] == "sim_ok"
    _rpc(env.url, "anvil_setBalance", [u.SENDER, hex(10 ** 9)])
    r = u.step({})
    assert r["over_limit_now"] == 1 and r["candidates"][0]["over_limit"] is True
    _rpc(env.url, "anvil_setBalance", [u.SENDER, hex(19 * 10 ** 14)])                # 0.0019 ETH（GAS_FULL の半分より少ない）
    r = u.step({})
    it = r["intents"][0]
    tok, pool, amount, most, _ = decode(u.SWEEP_T, bytes.fromhex(it["data"][10:]))[3]
    assert r["over_limit_now"] == 0 and tok == env.usd and pool != u.ZERO and amount == pytest.approx(21 * 10 ** 14, rel=1e-3)
    e0 = env.eth(env.admin)
    done = env.send(env.c, it["data"])
    assert done["status"] == "0x1" and env.eth(env.admin) - e0 + int(done["gasUsed"], 16) * int(done["effectiveGasPrice"], 16) == amount and env.empty()
    env.stock(env.lo, 20_000)
    env.t(env.comet, "setClosed(bool)", [True])
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_negative" and "intents" not in r and r["sim_positive_step"] == 0


@need_evm
def test_step_for_a_comet_paid_in_weth(env):
    """base が WETH の Comet：値打ちはドルで数え、利益は WETH で owner へ。ガスの見積もりは、本番と同じ取引（契約を仮に置いたもの）で聞けている。"""
    ap = env.pool(env.lo, env.weth, 1_000_000, book=(env.v3, 500))
    env.stock(env.lo, 200_000, env.comet_w)
    r = u.step({})
    c, = r["candidates"]
    assert c["result"] == "sim_ok" and c["comet"] == env.comet_w and c["stock_usd"] == pytest.approx(190_000, rel=1e-6) and 400 < c["profit_usd"] < 700
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    lots, need, min_gas, fill = decode(u.SWEEP_T, data[4:])
    assert lots[0][3] == 2000 * 10 ** 6 and lots[0][4][0][0] == ((ap, 0, env.weth),)                  # WETH の最小単位の値打ち ＝ 2,000 ドル ÷ 10^18
    assert min_gas < u.real_gas("x", data) < min_gas + 300_000
    e = u.real_gas("x", u.sweep_data([(env.lot(env.lo, env.comet_w), list(lots[0][4]))], 10 ** 12))      # 届かない最低の値打ち
    assert isinstance(e, u.RpcError) and u.classify_revert(e) == ("sim_negative", "NotEnoughProfit")
    w0 = env.bal(env.weth, env.admin)
    assert env.send(env.c, "0x" + data.hex())["status"] == "0x1" and env.empty()
    assert (env.bal(env.weth, env.admin) - w0) / 1e18 * 2000 == pytest.approx(c["profit_usd"], rel=1e-3)


# ---------- 本番の回し方（runner が RUNNER_CTX を置いた時）。にせのチェーン：在庫と「道の本数 → 利益」だけを決める ----------

AA, BB, CC, DD = ("0x" + c * 20 for c in ("a1", "b2", "c3", "d4"))


class World:
    def __init__(self, mp, chains):
        self.stock, self.slow, self.block = {}, {}, 1000
        self.price, self.fee = 1335.0, (2 * 10 ** 7, 0, 5 * G, E18, 0)
        self.looks, self.tries, self.races, self.asked_gas = [], [], [], []
        self.down = False                                             # 試算の口が断っている
        self.gas, self.used = lambda ch: 1_000_000, lambda n: 150_000 + 250_000 * n
        self.profit = lambda ch, asset, n, usd: usd * 0.04 * (1 - 0.5 ** n)
        mp.setattr(u, "CHAINS", {c: u.CHAINS[c] for c in chains})
        mp.setattr(u, "load_market", lambda st, ch, now: st.setdefault("market", {}).setdefault(ch, {"t": now, "comets": {self.comet(ch): {
            "base": u.CHAINS[ch]["mids"][1], "scale": M, "assets": {a: {"feed": u.ZERO, "scale": M} for a in (AA, BB, CC, DD)}}}}))
        mp.setattr(u, "read_stock", self.read)
        mp.setattr(u, "plan", lambda ch, lots, block="latest": [(x, [[([("0x%040x" % i, 0, x["base"])], 0, 500, M, M) for i in range(n)] for n in u.COUNTS]) for x in lots])
        mp.setattr(u, "probe", self.probe)
        mp.setattr(u, "read_fee", lambda ch: self.fee)
        mp.setattr(u, "real_gas", lambda ch, data, block="latest": self.asked_gas.append(ch) or self.gas(ch))
        mp.setattr(u, "warm", lambda ch, m, now: (1, 1))
        mp.setattr(u, "judge_races", lambda st, ch, gone, hi, res: self.races.append((ch, sorted(gone))))

    @staticmethod
    def comet(ch):
        return u.CHAINS[ch]["comets"][0]

    def read(self, ch, m, block="latest"):
        self.looks.append((ch, time.time()))
        time.sleep(self.slow.get(ch, 0))
        self.block += 1
        s = {f"{self.comet(ch)}|{a}": int(x * M) for (c, a), x in self.stock.items() if c == ch and x}
        return self.block, self.price, self.price, s, {k: 1000 * M for k in s}, set()      # 1 ドルで 1 個

    def probe(self, ch, jobs, reverts, block="latest"):
        out = []
        for js in jobs:
            for lots in js:
                self.tries.append((ch, tuple((x["asset"], len(ps)) for x, ps in lots)))
                if self.down:
                    reverts.append(("rpc_denied", "rpc"))
                    continue
                out.append({"lots": lots, "value": sum(self.profit(ch, x["asset"], len(ps), x["usd"]) for x, ps in lots),
                            "used": sum(self.used(len(ps)) for _, ps in lots), "size": 900})
        return out


@pytest.fixture()
def live(monkeypatch):
    def make(chains=("arbitrum",), alert=True):
        monkeypatch.setattr(u, "RUNNER_CTX", {"alert": alert, "crash": False, "heads": {}}, raising=False)
        monkeypatch.setattr(u, "LOOP_SEC", 0.6)
        return World(monkeypatch, chains)
    yield make
    for f in list(u.JOBS.values()):
        f.result()


def _in(it):
    """依頼の中身：[(資産, 道の本数)]"""
    return [(x[1], len(x[4])) for x in decode(u.SWEEP_T, bytes.fromhex(it["data"][10:]))[0]]


def test_reads_are_always_fresh():
    assert u.HDR == {"X-QD-Caller": u.NAME, "X-QD-Fresh": "1"} and u.NO_COOL is True and set(u.LOOK) == set(u.CHAINS)


def test_offer_comes_back_at_once_and_the_slow_chain_is_taken_next_time(live):
    w, st = live(("arbitrum", "base", "optimism")), {}
    w.stock[("arbitrum", AA)], w.stock[("base", AA)] = 700_000, 5_000
    w.slow["base"], w.slow["optimism"] = 0.8, 0.3
    t = time.time()
    r = u.step(st)
    assert time.time() - t < 0.3 and [i["chain"] for i in r["intents"]] == ["arbitrum"]      # Base と Optimism の答えは待たない
    assert "base" not in st["stock"] and set(u.JOBS) == {"base", "optimism"}
    w.stock[("arbitrum", AA)] = 0
    seen = []
    for _ in range(3):
        r = u.step(st)
        json.dumps(r), json.dumps(st)
        seen += [i["chain"] for i in r.get("intents", [])]
    assert "base" in seen and set(st["stock"]) == {"arbitrum", "base", "optimism"}
    assert all(k.split("|")[0] == "base" for k in st["episodes"])                            # 売り切れた Arbitrum の機会は消え、混ざらない


def test_in_a_hurry_small_additions_are_left_out(live):
    """警報の間は、ガス 1 ドルあたり GAS_WEIGHT ドルに届かない道は足さない。急がない時は、ガス代の後にいちばん残る本数。どちらも最低の値打ちは、ガス代の 1.5 倍。"""
    got = {}
    for alert in (True, False):
        w = live(alert=alert)
        u.NEXT.clear()
        w.stock[("arbitrum", AA)] = 2_000                             # 1 本 40・2 本 60・3 本 70・4 本 75 ドル…（1 本 約 0.007 ドルのガス）
        r = u.step({})
        got[alert] = _in(r["intents"][0])[0][1]
        need = decode(u.SWEEP_T, bytes.fromhex(r["intents"][0]["data"][10:]))[1] / 1e6
        assert need == pytest.approx(u.FLOOR * r["candidates"][0]["gas_usd"], rel=0.02) and need < 0.2
        assert (w.asked_gas == []) == alert                           # 急がない時だけ、本番と同じ取引でガスを見積もり直す
    assert got == {True: 6, False: 8}


def test_unprofitable_lot_is_tried_again_when_it_moves(live):
    w, st = live(), {}
    w.stock[("arbitrum", AA)] = 20_000
    w.profit = lambda ch, a, n, usd: 0.0
    r = u.step(st)
    k = f"arbitrum|{w.comet('arbitrum')}|{AA}"
    assert "intents" not in r and st["dull"][k]["n"] >= 0 and r["fail_kind"].get("sim_negative")
    st["dull"][k].update(next=time.time() + 60, n=3)
    n = len(w.tries)
    u.step(st)
    assert len(w.tries) == n                                          # 決めた時刻まで試さない
    w.stock[("arbitrum", AA)] = 20_100                                # 在庫が 0.2% 以上動いた：すぐ試す
    w.profit = lambda ch, a, n, usd: 100.0
    u.NEXT.clear()
    assert u.step(st)["intents"] and k not in st["dull"]


def test_wait_after_an_unprofitable_try_doubles():
    st, lot = {}, {"usd": 1000.0}
    gaps = []
    for _ in range(9):
        u.note_dull(st, "k", lot, 100.0, True)
        gaps.append(st["dull"]["k"]["next"] - 100)
    assert gaps == [0.5, 1, 2, 4, 8, 16, 30, 30, 30]
    big = {"usd": 50000.0}
    for _ in range(5):
        u.note_dull(st, "b", big, 100.0, True)
    assert st["dull"]["b"]["next"] == 101                             # 大きい在庫は、警報の間 1 秒より空けない
    u.note_dull(st, "b", big, 100.0, False)
    assert st["dull"]["b"]["next"] == 116


def test_two_lots_go_in_one_transaction_and_a_late_one_goes_with_the_first(live):
    """一緒に見つけた在庫は 1 本の依頼に。後から出た在庫は、頼んだばかりの前の依頼と一緒に渡す（送る係が、見込みの大きい順に 1 本ずつ出す）。"""
    w, st = live(), {}
    w.stock[("arbitrum", AA)], w.stock[("arbitrum", BB)] = 50_000, 20_000
    r = u.step(st)
    assert len(r["intents"]) == 1 and {a for a, _ in _in(r["intents"][0])} == {AA, BB}
    ka = f"arbitrum|{w.comet('arbitrum')}|{AA}"
    first = st["asked"][ka]
    w.stock[("arbitrum", CC)] = 9_000
    r = u.step(st)
    assert [sorted(a for a, _ in _in(i)) for i in r["intents"]] == [[AA, BB], [CC]] and r["sec"] < 0.5
    assert st["asked"][ka] == first                                   # 一緒に渡し直しただけの依頼は、頼んだ時刻を進めない
    t = time.time()
    while not (r := u.step(st)).get("intents"):                       # 在庫が動かなければ、1 秒たってから試し直して出す
        pass
    assert 0.4 < time.time() - t < 2.5 and AA in {a for i in r["intents"] for a, _ in _in(i)}


def test_a_stock_that_moved_is_asked_again_at_once(live):
    """だれか（自分も）が一部を買った：1 秒待たずに、残りをまた頼む。同じ機会なので、数え直さない。"""
    w, st = live(), {}
    w.stock[("arbitrum", AA)] = 50_000
    r = u.step(st)
    assert r["sim_positive_step"] == 1
    w.stock[("arbitrum", AA)] = 30_000
    t = time.time()
    r = u.step(st)
    assert r["intents"] and time.time() - t < 0.7 and r["sim_positive_step"] == 0 and len(st["episodes"]) == 1


def test_more_lots_than_fit_in_one_round_follow_at_once(live):
    w, st = live(), {}
    for a, x in ((AA, 50_000), (BB, 20_000), (CC, 9_000), (DD, 4_000)):
        w.stock[("arbitrum", a)] = x
    r = u.step(st)
    assert {a for a, _ in _in(r["intents"][0])} == {AA, BB, CC} and not any(a == DD for _, ls in w.tries for a, _ in ls)      # 大きい順に MAX_LOTS つ
    t = time.time()
    r = u.step(st)
    assert time.time() - t < 0.5 and DD in {a for i in r["intents"] for a, _ in _in(i)}


def test_offers_of_two_chains_are_passed_together(live):
    """依頼のファイルは毎回書き直されるので、少し前に出したほかのチェーンの依頼も一緒に渡す。在庫が消えたものは渡さない。"""
    w, st = live(("arbitrum", "base")), {}
    w.stock[("arbitrum", AA)], w.stock[("base", AA)], w.slow["base"] = 50_000, 20_000, 0.1
    assert [i["chain"] for i in u.step(st)["intents"]] == ["arbitrum"]
    assert [i["chain"] for i in u.step(st)["intents"]] == ["arbitrum", "base"]
    w.stock[("arbitrum", AA)] = 0
    t, late = time.time(), []
    while time.time() - t < 1.5:
        late.append([i["chain"] for i in u.step(st).get("intents", [])])
    assert ["base"] in late and not any("arbitrum" in x for x in late[1:])


def test_a_refusing_endpoint_is_not_asked_without_a_pause(live):
    """試算の口が断っている間は、続けて聞かない（在庫がいくつ残っていても、見る間隔のまま）。機会が無くなったとも言わない。"""
    w, st = live(), {}
    w.stock[("arbitrum", AA)], w.stock[("arbitrum", BB)], w.down = 50_000, 20_000, True
    r = u.step(st)
    assert 2 <= len(w.looks) <= 4 and st["dull"] == {} and r["errors"] >= 2 and set(r["fail_kind"]) == {"rpc_denied"}


def test_a_price_move_it_saw_itself_shortens_the_interval(live):
    """runner の警報を待たずに、自分が読んだ値段が 0.6% 動いたら、急ぎの間隔で見る。"""
    w, st = live(alert=False), {}
    for price, want in ((1335.0, 2.5), (1335.0 * 1.005, 2.5), (1335.0 * 1.007, 0.3), (0.0, 2.5)):
        w.price = price
        u.NEXT.clear()
        w.looks.clear()
        u.step(st)
        assert u.ROWS["arbitrum"]["again"] == want and (len(w.looks) >= 2) == (want < 1)


def test_too_expensive_for_the_limit_or_the_balance_is_not_offered(live):
    w, st = live(), {}
    w.stock[("arbitrum", AA)] = 50_000
    w.fee, w.used = (2 * G, 0, 5 * G, E18, 0), lambda n: 1_600_000 + 250_000 * n
    r = u.step(st)                                                    # 1 回 5 ドルに収まらない（黒字の機会としては数える）
    assert "intents" not in r and r["over_limit_now"] >= 1 and r["sim_positive_step"] == 1
    w.fee = (10 ** 8, 0, 5 * G, 10 ** 13, 0)                          # 財布の残高（0.00001 ETH）に収まらない
    assert "intents" not in u.step(st)
    w.fee = (10 ** 8, 0, 5 * G, E18, 0)
    assert u.step(st)["intents"]


def test_a_low_purse_is_kept_for_the_bigger_chance(live):
    """財布のガスが、いまのガス代で決めた本数分より少ない間は、値打ちがガス代の決めた倍に届かない機会を出さない。足りている時は、1 ドル未満の小さいものも出す。決めていないチェーンは今までどおり。"""
    w, (sends, times) = live(), u.LOW_GAS["arbitrum"]

    def offered(usd, have):
        """在庫 usd ドル（1 本の道で 2% の利益・ガス代 約 0.0128 ドル）を、ガス代 have 本分の残高で見た時、依頼が出るか"""
        u.NEXT.clear(), u.BOOK.clear()
        w.stock[("arbitrum", AA)] = usd
        w.fee = (2 * 10 ** 7, 0, 5 * G, int(have * one), 0)
        r = u.step({})
        assert r["sim_positive_step"] == 1 and r["candidates"][-1]["low_gas"] == ("intents" not in r)      # 黒字の機会としては、いつも数える
        return "intents" in r
    w.used = lambda n: 400_000 + 10_000_000 * (n > 1)                 # 道は 1 本だけが黒字
    one = (400_000 * u.GAS_ROOM + u.GAS_BASE) * 2 * 10 ** 7           # この 1 本のガス代（wei）
    gas = one / 1e18 * w.price
    small, big = gas * (times - 1) / 0.02, gas * (times + 1) / 0.02
    assert small * 0.02 < 1                                           # 1 ドル未満の機会
    assert offered(small, sends + 1) and offered(big, sends + 1)
    assert not offered(small, sends - 1) and offered(big, sends - 1)
    g = {"cost": gas, "value": gas * 2}
    assert u.saves("arbitrum", g, (0, 0, 0, one, 0), w.price)
    assert not u.saves("arbitrum", g, (0, 0, 0, None, 0), w.price)    # 残高が読めない時は見送らない
    assert not any(u.saves(c, g, (0, 0, 0, one, 0), w.price) for c in ("optimism", "base"))


def test_a_kept_stock_is_still_watched_and_sent_when_it_grows(live):
    """残すと決めた在庫も、警報の間は 0.3 秒ごとに見続け、値打ちが上がったらすぐ出す。"""
    w, st, (sends, times) = live(), {}, u.LOW_GAS["arbitrum"]
    w.used = lambda n: 400_000 + 10_000_000 * (n > 1)
    one = (400_000 * u.GAS_ROOM + u.GAS_BASE) * 2 * 10 ** 7           # この 1 本のガス代（wei）
    w.fee = (2 * 10 ** 7, 0, 5 * G, int((sends - 1) * one), 0)
    w.stock[("arbitrum", AA)] = 5
    rate = [one / 1e18 * w.price * times / 2 / 5]                     # はじめは、ガス代の決めた倍の半分
    w.profit = lambda ch, asset, n, usd: usd * rate[0]
    assert "intents" not in u.step(st) and u.ROWS["arbitrum"]["again"] <= u.LOOK["arbitrum"][0]
    rate[0] *= 3
    assert "intents" in u.step(st) or "intents" in u.step(st)


def test_a_failed_estimate_is_not_offered(live):
    """急がない時は、本番と同じ取引の見積もりが通らなければ出さない。見積もりの方が高ければ、そのガス代の後にも残る時だけ。"""
    w, st = live(alert=False), {}
    w.stock[("arbitrum", AA)] = 5_000
    w.gas = lambda ch: u.RpcError({"message": "execution reverted", "data": "0x" + u.sel("LowGas()").hex()})
    r = u.step(st)
    assert "intents" not in r and set(r["fail_kind"]) == {"sim_revert_protocol"} and r["sim_positive_step"] == 0 and w.asked_gas
    st["dull"].clear()
    u.NEXT.clear()
    w.gas = lambda ch: 30 * 10 ** 9
    assert "intents" not in u.step(st) and not st["episodes"]
    st["dull"].clear()
    u.NEXT.clear()
    w.gas = lambda ch: 2_000_000
    assert u.step(st)["intents"]


def test_what_was_taken_by_others_is_remembered_until_the_log_is_read(live):
    w, st = live(), {}
    k = f"{w.comet('arbitrum')}|{AA}"
    w.stock[("arbitrum", AA)] = 50_000
    u.step(st)
    w.stock[("arbitrum", AA)], w.price = 20_000, 0.0                  # ほかの人が買った。その回は値段が読めない
    u.step(st)
    assert w.races == [] and k in st["gone"]["arbitrum"] and st["gone"]["arbitrum"][k][1]["net_usd"] > 0
    w.stock[("arbitrum", AA)], w.price = 0, 1335.0
    u.step(st)
    assert ("arbitrum", [k]) in w.races and st["gone"]["arbitrum"] == {}


def test_quiet_time_uses_the_long_interval(live):
    w, st = live(("arbitrum", "base"), alert=False), {}
    t = time.time()
    u.step(st)
    assert len(w.looks) == 2 and 2.0 < u.NEXT["arbitrum"] - t < 2.9 and 2.9 < u.NEXT["base"] - t < 3.4
    u.RUNNER_CTX["alert"] = True
    u.NEXT.clear()
    w.looks.clear()
    u.step(st)
    assert 2 <= sum(c == "arbitrum" for c, _ in w.looks) <= 4


def test_without_the_runner_context_every_chain_is_read_once(live, monkeypatch):
    w, st = live(("arbitrum", "base")), {}
    monkeypatch.delattr(u, "RUNNER_CTX")
    w.stock[("arbitrum", AA)], w.stock[("arbitrum", BB)], w.slow["base"] = 50_000, 9_000, 0.2
    r = u.step(st)
    assert sorted(c for c, _ in w.looks) == ["arbitrum", "base"] and len(r["intents"]) == 1 and r["sec"] >= 0.2 and not u.JOBS and w.asked_gas == ["arbitrum"]
    assert "intents" not in u.step(st)                                # 45 秒は出し直さない


def test_only_placed_chains_give_orders(monkeypatch):
    """契約を置いていないチェーンの在庫は、見つけても依頼にしない（送る係の 3 件の枠を、置いてあるチェーンから奪わない）。"""
    rows = [(900.0 - i, [("k", c, i)], {"chain": c, "net": 900.0 - i}) for i, c in enumerate(["arbitrum", "optimism", "arbitrum", "arbitrum", "base"])]
    for placed, want in ((REAL_PLACED, ["base"]), (frozenset(u.CHAINS), ["arbitrum", "optimism", "arbitrum"])):
        monkeypatch.setattr(u, "PLACED", placed)
        monkeypatch.setattr(u, "look_all", lambda state, res, t0: res["offers"].extend(rows))
        r = u.step({})
        assert [x["chain"] for x in r["intents"]] == want
