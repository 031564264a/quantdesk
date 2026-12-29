"""P180（12-23）：審査済みの契約を作り手が書き換えたまま push すると、デプロイ済みの古い契約に新しい形の依頼が出て、機会が来ても全部取り消しになる。
審査の文に sha256 がある単位は、今のソースと同じ版であることを push の前のテストで確かめる。

落ちたとき：
  - デプロイ済みの単位なら、元の単位を審査の版に戻し、直した版は別の単位にする（例：fb_keeper_fxusd_bid_eth）。
  - まだデプロイしていない単位なら、live/ai_reviewed.json のその単位の行を消して push し、判定役にもう一度審査を頼む。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "live"))
import ai_live as al  # noqa: E402


def stale(reviewed, read):
    """審査の文に版があり、今のソースと違う単位の一覧。"""
    return [u for u, why in reviewed.items() if "sha256:" in str(why) and al.changed_after_review(u, read(u))]


def source(u):
    if u == al.SHARED_KEY:      # 共有の実行契約は単位ではなく、正本は live/shared/Executor.sol
        return al.SHARED_SRC.read_text(encoding="utf-8")
    if u == "_moon_timed":       # 12-29：送る係の部品（更新の直前から送る）。審査の相手はその部品のファイル
        return (ROOT / "live" / "moon_timed.py").read_text(encoding="utf-8")
    own = ROOT / "bots" / u / "live" / "Contract.sol"
    if not own.exists():        # 12-24：shared: executor の単位は自分の契約を持たない。審査の相手は手順を作る unit.py
        assert al.load_yaml_flat(own.with_name("live.yaml"))["shared"] == "executor"
        own = ROOT / "bots" / u / "unit.py"
    return own.read_text(encoding="utf-8")


def test_reviewed_contracts_are_the_reviewed_version():
    reviewed = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    assert sum("sha256:" in str(w) for w in reviewed.values()) >= 38      # 版を書いた審査が読めている
    assert stale(reviewed, source) == []


def test_a_changed_contract_is_found():
    reviewed = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    u = "fb_keeper_fxusd_eth"
    assert stale({u: reviewed[u]}, lambda x: source(x) + "\n// x") == [u]
