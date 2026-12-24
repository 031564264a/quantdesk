"""bots/fb_liq_aave2_radiant_base のテスト（Base の Radiant V2＝Aave v2 型。設定だけが bots/fb_liq_aave3_megaeth と違う）。

契約の動き（anvil に共有の実行契約と Aave 型のまねを置き、試算の儲け＝owner に本当に入る額・最低利益に 1 目盛り足りなければ取り消し）は
tests/test_fb_liq_aave3_shared_1224.py が、この単位も入れた UNITS で流す。ここは、この単位だけの決まりを見る。ネットワークなし。
"""
import importlib.util
import sys
from pathlib import Path

from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = "fb_liq_aave2_radiant_base"


def load(name=NAME):
    spec = importlib.util.spec_from_file_location(name + "_unit", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def test_shared_test_covers_this_unit():
    src = (ROOT / "tests" / "test_fb_liq_aave3_shared_1224.py").read_text(encoding="utf-8")
    assert '"' + NAME + '"' in src.split("UNITS = ", 1)[1].split("\n", 1)[0]


def test_only_config_differs_from_the_base_unit():
    """MAX_BORROWERS より下は土台の単位と 1 字も違わない（片方だけ直すと、もう片方が古いまま残る）。"""
    a, b = [(ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8") for n in (NAME, "fb_liq_aave3_megaeth")]
    cut = lambda s: s[s.index("MAX_BORROWERS = "):]  # noqa: E731
    assert cut(a) == cut(b) and len(cut(a)) > 20000


def test_config_is_base_and_lowercase():
    u = load()
    from live import ai_live
    assert u.CHAIN == "base" and u.NAME == NAME and u.RELAY.endswith("/paper/base") and "/live/" not in u.RELAY
    for a in (u.POOL, u.WETH, u.USDC, u.MORPHO, u.CL_FACTORY, *u.V3_FACTORIES, *u.EVIDENCE_POOLS):
        assert a == a.lower() and len(a) == 42 and a != u.ZERO
    cash = {k.lower() for k in ai_live.CASH["base"]}
    assert u.CASH_OUT == u.WETH and set(u.NO_EXIT) == {u.WETH, u.USDC} and set(u.NO_EXIT) <= cash
    assert u.STABLES == (u.USDC,) and u.USDT not in u.MIDS and u.SEED_HEX == "" and len(set(u.SEED_USERS)) == len(u.SEED_USERS) == 36 and all(a == a.lower() and len(a) == 42 for a in u.SEED_USERS)
    assert u.DRY_OWNER[2:].rjust(64, "0") in u.RUNTIME            # 埋め込みの owner は仮の owner


def test_borrows_from_morpho_not_from_the_v2_pool():
    """Aave v2 型の Pool には flashLoanSimple が無い。Morpho に足りる間は必ず Morpho の flashLoan を呼ぶ。"""
    u = load()
    assert u.lender_for(A(9), 10 ** 6, 10 ** 6) == u.MORPHO
    data = u.run_data(A(0xEE), u.MORPHO, A(5), u.USDC, A(0xB0), 1000, [[A(0x51), 0, u.USDC]], 7)
    steps, profit, minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], data[4:])
    assert profit == u.USDC and minp == 7 and sweep == (A(5),)
    assert steps[0][0] == steps[0][1] == u.MORPHO and steps[0][4][:4] == u.S_MFLASH and u.S_FLASH not in bytes(steps[0][4])
    tok, amt, inner = decode(["address", "uint256", "bytes"], steps[0][4][4:])
    back, st = decode(["address", u.STEP], inner)
    assert (tok, amt, back) == (u.USDC, 1000, u.USDC) and [s[4][:4] for s in st] == [u.S_APPROVE, u.S_LIQCALL, u.S_SWAP]
    assert st[0][0] == u.USDC and decode(["address", "uint256"], st[0][4][4:]) == (u.POOL, 1000)
    assert decode(["address", "address", "address", "uint256", "bool"], st[1][4][4:]) == (A(5), u.USDC, A(0xB0), 1000, False)


def test_non_cash_debt_is_swapped_to_weth():
    """cbBTC などの借金で残った利益は、同じ取引で WETH に替える。USDC・WETH の借金は替えない。"""
    u = load()
    cbbtc = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
    assert u.exits_for({}, u.USDC, 0) == [[]] and u.exits_for({}, u.WETH, 0) == [[]]
    st = {"routes": {cbbtc + "|" + u.WETH: {"t": 10 ** 12, "r": [[[A(0x77), 0, u.WETH]]]}}}
    ex = u.exits_for(st, cbbtc, 0)
    assert ex == [[[A(0x77), 0, u.WETH]]]
    data = u.run_data(A(0xEE), u.MORPHO, u.WETH, cbbtc, A(0xB0), 5, [[A(0x51), 0, cbbtc]], 1, ex[0])
    steps, profit, _minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], data[4:])
    assert profit == u.WETH and len(steps) == 2 and steps[1][0] == A(0x77) and steps[1][2] == cbbtc and sweep == (cbbtc,)


def test_reads_aave_v2_reserve_layout():
    """v2 の getReserveData：0 番目が設定、7〜9 番目が aToken・固定の借入・変動の借入、11 番目が資産の番号。清算の線が 0 の資産は担保に選ばない。"""
    u = load()
    a, s, v = A(0xA1 << 100), A(0x51 << 100), A(0x71 << 100)          # 本物の番地は大きい数（7 番目の語が小さい数なら v3 の並びと見分ける）
    words = [(8500 << 16) | 8000, 1, 2, 3, 4, 5, 6, int(a, 16), int(s, 16), int(v, 16), int(A(0x99), 16), 4]
    ret = encode(["uint256"] * 12, words)
    assert u.reserve_tokens(ret) == (a, s, v) and u.reserve_use(ret) == {"id": 4, "off": False}
    words[0] = 8000                                           # 清算の線が 0
    assert u.reserve_use(encode(["uint256"] * 12, words)) == {"id": 4, "off": True}


def test_header_names_what_is_unverified():
    src = (ROOT / "bots" / NAME / "unit.py").read_text(encoding="utf-8")
    head = src[:src.index('"""\nimport json')]
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：いいえ", "まねた相手", "未確認", "0x70e696d73a9b771da91bf7f5af20e67fe20052c5172a8903b40252f29dfa5a74"):
        assert w in head
    for bad in ("private_key", "secret", "mnemonic", "127.0.0.1:8545/live"):
        assert bad not in src
