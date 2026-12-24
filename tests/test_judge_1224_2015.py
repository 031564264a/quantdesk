"""12-24 20:15 判定役：共有の実行契約を使う最初の 2 単位（fb_liq_impermax_*）の審査。"""
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ("fb_liq_impermax_base", "fb_liq_impermax_op")


def _rev():
    return json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("u", UNITS)
def test_review_names_the_unit_version(u):
    """共有の単位は unit.py が審査の相手。変えた人は、判定役の読み直しを待つ（審査の文の sha256 を自分で書き換えない）。"""
    src = (ROOT / "bots" / u / "unit.py").read_bytes().replace(b"\r\n", b"\n")
    assert "sha256:" + hashlib.sha256(src).hexdigest() in _rev()[u]


@pytest.mark.parametrize("u,chain", zip(UNITS, ("base", "optimism")))
def test_profit_token_is_cash(u, chain):
    """どの池も、受け取る通貨が送る係の「換金できるお金」の表にある。"""
    import importlib.util
    from live import ai_live
    spec = importlib.util.spec_from_file_location(u, ROOT / "bots" / u / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.MARKETS and all(x[5 + x[10]] in ai_live.CASH[chain] for x in m.MARKETS)


def test_not_listed():
    """12-24 20:15 に載せないと決めたもの（理由は notes/judge/review_queue.md）。載せるときはこの行を消す。"""
    assert not {"fb_liq_aave3_main_eth", "fb_liq_aave3_spark_eth", "fb_liq_silo1_op"} & set(_rev())
