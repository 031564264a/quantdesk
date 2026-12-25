import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import scout_batch_v2gaps as g  # noqa: E402

A, B, C = "0xa", "0xb", "0xc"


def test_two_pool_gap_is_found_and_best_size_is_a_maximum():
    pools = [("p1", A, B, 1000.0, 1000.0), ("p2", A, B, 2000.0, 1000.0)]
    gain, x, path = g.cycles(pools, A, 0.003)[0]
    assert [p for p, _ in path] == ["p1", "p2"]

    def out(v):
        y = v * .997 * 1000 / (1000 + v * .997)
        return y * .997 * 2000 / (1000 + y * .997) - v
    assert abs(out(x) - gain) < 1e-6 and out(x) > out(x * 1.05) and out(x) > out(x * 0.95)


def test_no_gap_inside_fee():
    assert g.cycles([("p1", A, B, 1000.0, 1000.0), ("p2", A, B, 1003.0, 1000.0)], A, 0.003) == []


def test_triangle_and_greedy_do_not_double_count():
    pools = [("p1", A, B, 1000.0, 1000.0), ("p2", B, C, 1000.0, 1000.0), ("p3", C, A, 1000.0, 2000.0)]
    c = g.cycles(pools, A, 0.003)
    assert c and len(g.greedy(c + c)) == 1
