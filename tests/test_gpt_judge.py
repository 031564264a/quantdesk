import importlib.util
from pathlib import Path

from quantdesk.agentdesk.gates import check_judge

ROOT = Path(__file__).resolve().parent.parent


def load():
    spec = importlib.util.spec_from_file_location("gpt_judge", ROOT / "agents_gpt" / "judge.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_judge_is_separate_from_builder():
    assert check_judge("earner/deepseek", "paper_judge/openai") is None


def test_only_ds_units_can_be_demoted():
    m = load()
    assert m.DS_NAME.match("ds_scout_l2_liq_aave")
    for bad in ["liq_paper_aave", "ds_../x", "ds_X", "../ds_a", "ds_a/b"]:
        assert not m.DS_NAME.match(bad)


def test_no_key_does_nothing(monkeypatch, capsys):
    m = load()
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    m.main()
    assert "OPENAI_API_KEY" in capsys.readouterr().out


def test_parse_json_with_extra_text():
    m = load()
    assert m.parse_json('説明\n```json\n{"markdown": "# 判定", "demote_ds": []}\n```')["markdown"] == "# 判定"
