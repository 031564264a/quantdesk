"""12-30：12-23 に作った Moonwell の借り手の名簿は、番地が 0〜3 で始まる人が丸ごと抜けていて、大口の清算を 3 日で 5 件ほど見ていなかった。
番地の頭文字はほぼ均等に出るので、偏りがあれば名簿が途中で切れている。"""
import collections
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _seed(unit):
    s = (ROOT / "bots" / unit / "unit.py").read_text(encoding="utf-8")
    return re.search(r'SEED_DEBTS = """\n(.*?)"""', s, re.S).group(1).split()


@pytest.mark.parametrize("unit", ["fb_liq_moonwell_base", "fb_liq_moonwell_early_base"])
def test_seed_covers_every_first_letter(unit):
    rows = _seed(unit)
    assert all(re.fullmatch("[0-9a-f]{46}", x) for x in rows) and len({x[:40] for x in rows}) == len(rows)
    n = collections.Counter(x[0] for x in rows)
    assert set(n) == set("0123456789abcdef")


def test_both_units_share_one_list():
    assert _seed("fb_liq_moonwell_base") == _seed("fb_liq_moonwell_early_base")
    have = {x[:10] for x in _seed("fb_liq_moonwell_early_base")}
    assert {"2caa88490d", "27afd152c5", "0ec09d0600", "0dc1ecc100", "343bca8881"} <= have      # 12-28〜12-29 に清算された大口（返済 18〜271 ドル）


def _split():
    s = (ROOT / "bots" / "fb_liq_moonwell_split_base" / "unit.py").read_text(encoding="utf-8")
    return re.search(r'SEED_HEX = """\n(.*?)"""', s, re.S).group(1).split()


def test_split_covers_every_first_letter():
    rows = _split()
    assert all(re.fullmatch("[0-9a-f]{40}", x) for x in rows) and len(set(rows)) == len(rows)
    assert {x[0] for x in rows} == set("0123456789abcdef")


def test_first_letters_are_even():
    """12-31：62,954 人の借金を全部読み直して、抜けていた人を足した。前は、いちばん少ない頭文字の人数が平均の半分だった（0 と 3 で始まる人が 34 人、平均 67 人）。"""
    n = collections.Counter(x[0] for x in _seed("fb_liq_moonwell_base"))
    assert min(n.values()) > 0.75 * sum(n.values()) / 16


def test_big_borrowers_found_on_1231_are_in_all_three():
    big = {"26e14bc544", "1332a68384", "07acd7239c", "06294184e0", "24273d174c", "000006eee6"}      # 担保があり、借金が 1.5 万〜10.3 万ドルの人
    assert big <= {x[:10] for x in _seed("fb_liq_moonwell_base")} and big <= {x[:10] for x in _split()}
