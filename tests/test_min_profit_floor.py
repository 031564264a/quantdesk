"""12-18 P69（オーナー指示「P69 を直す」）：契約に渡す minProfit は、試算の利益の半分とガス代の 1.5 倍の大きい方（利益は超えない）。"""
import glob
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = sorted(p for p in glob.glob(str(ROOT / "bots" / "fb_liq_*" / "unit.py")) if "min_profit_floor(best" in Path(p).read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", UNITS, ids=lambda p: Path(p).parent.name)
def test_min_profit_has_gas_floor(path):
    s = importlib.util.spec_from_file_location("u_" + Path(path).parent.name, path)
    m = importlib.util.module_from_spec(s)
    try:
        s.loader.exec_module(m)
    except ImportError as e:
        pytest.skip(str(e))
    f = m.min_profit_floor
    assert f(1000, 10.0, 1.0) == 500                 # ガス代が小さい：半分
    assert 750 <= f(1000, 10.0, 5.0) <= 751          # ガス代 5 ドル × 1.5 = 7.5 ドル分 ＝ 利益の 75%
    assert f(1000, 10.0, 8.0) == 1000                # 1.5 倍が利益を超える：利益まで（それ以下なら取り消し）
    assert f(1, 0.0, 1.0) == 1


def test_all_units_with_half_rule_were_fixed():
    left = [p for p in glob.glob(str(ROOT / "bots" / "fb_liq_*" / "unit.py")) if 'max(1, best["profit"] // 2)' in Path(p).read_text(encoding="utf-8")]
    assert left == [] and len(UNITS) >= 18
