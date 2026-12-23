"""12-23 監査 c：benqi は、開いている同じ機会の依頼を RESEND_SEC ごとに出し直す（前は最初の 1 回だけ）。手元のチェーン（anvil）で単位を丸ごと動かす。"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_fb_liq_benqi_avax import BRINK, anvil, env, u  # noqa: E402,F401


def test_intent_is_reissued_while_open(env):  # noqa: F811
    st = {}
    assert len(u.step(st)["intents"]) == 1
    assert "intents" not in u.step(st)                       # すぐには出し直さない
    st["episodes"][BRINK]["sent_t"] -= u.RESEND_SEC + 1
    r = u.step(st)
    assert len(r["intents"]) == 1 and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0      # 依頼は出すが、数え直さない
