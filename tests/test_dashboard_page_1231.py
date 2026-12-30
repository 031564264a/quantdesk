"""12-31 オーナー指示「本番ダッシュボードをもっと見やすく…停止中のやつや他のルールなども普段非表示にして表示もできるようにして」「デプロイ代は損失に入れないで。別で表示して」：画面の形。"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


def test_page_opens_short_and_keeps_details_closed():
    body = HTML[HTML.index("<body"):HTML.index("<script>")]
    assert "<details" in body and not re.search(r"<details[^>]*\sopen", body)      # 停止中・条件・RPC・市場・paper は、押したときだけ
    for t in ("停止中", "本番に出す条件", "RPC の混み具合", "清算が起きている市場", "paper ダッシュボード", "ガス代の入金待ち"):
        assert re.search(r"<details[^>]*><summary[^>]*>" + t, body), t
    assert body.index("<h2>損益</h2>") < body.index("<h2>デプロイ代</h2>") < body.index("<h2>最近の取引</h2>") < body.index("くわしい情報")


def test_page_uses_only_ids_that_exist():
    ids = set(re.findall(r'\sid="([\w-]+)"', HTML))
    used = set(re.findall(r'\$\("([\w-]+)"\)', HTML)) | set(re.findall(r'list\("([\w-]+)"', HTML)) | set(re.findall(r'draw\("([\w-]+)"', HTML))
    assert used and used <= ids
    assert len(ids) == len(re.findall(r'\sid="([\w-]+)"', HTML))


def test_page_never_puts_deploys_into_the_loss():
    assert "net = t.profit_usd - t.loss_usd" in HTML and "デプロイ代は別" in HTML
    assert not re.search(r"loss_usd[^;\n]{0,40}\+[^;\n]{0,20}deploy_usd|deploy_usd[^;\n]{0,20}\+[^;\n]{0,40}loss_usd", HTML)


def test_page_has_a_screen_for_today_only():
    """12-31 オーナー指示「当日分のみの画面も作って」。"""
    body = HTML[HTML.index("<body"):HTML.index("<script>")]
    day = body[body.index('id="v-day"'):]
    assert re.search(r'id="tabs".*data-v="day">今日<.*data-v="all">全体<', body) and re.search(r'id="v-day" hidden', body)      # はじめは全体
    assert re.findall(r"<h2>([^<]+?) ?<", day) == ["今日の損益", "今日の取引", "bot ごと", "デプロイ代"] and "デプロイ代は別" in day
    assert '"#today"' in HTML


@pytest.mark.skipif(not shutil.which("node"), reason="node が無い")
def test_script_has_no_syntax_error(tmp_path):
    (tmp_path / "a.js").write_text(HTML[HTML.index("<script>") + 8:HTML.index("</script>")], encoding="utf-8")
    r = subprocess.run(["node", "--check", "a.js"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_script_names_nothing_twice():
    """同じ名前を 2 回置くと、画面がまるごと動かなくなる（文法の誤り）。"""
    js = HTML[HTML.index("<script>"):HTML.index("</script>")]
    names = re.findall(r"^(?:async )?function (\w+)|^(?:const|let) (\w+) =", js, re.M) + re.findall(r"^(?:const|let) .*?, (\w+) = ()(?=\()", js, re.M)
    names = [a or b for a, b in names]
    assert len(names) > 30 and sorted(set(names)) == sorted(names), [n for n in set(names) if names.count(n) > 1]


def test_page_reads_the_copy_whose_name_changes_every_minute():
    # GitHub の配信側は同じ名前のファイルを最長 5 分使い回す：分ごとの写しを先に読み、無ければ live_now.json。使い回しの分だけで「止まっています」と出さない
    assert HTML.index("`now/${k}.json`") < HTML.index('"live_now.json"]')
    assert int(re.search(r"s > (\d+) \?", HTML[HTML.index("function age()"):]).group(1)) >= 300 + 60 + 50


@pytest.mark.skipif(not shutil.which("bash"), reason="bash が無い")
def test_server_keeps_ten_copies_named_by_minute(tmp_path):
    line = next(x for x in (ROOT / "deploy" / "qd-livestatus.sh").read_text(encoding="utf-8").splitlines() if x.startswith("mkdir -p now"))
    (tmp_path / "live_now.json").write_text("{}", encoding="utf-8")
    for m in range(29980000, 29980014):
        subprocess.run(["bash", "-c", f"T0={m * 60 + 31}; {line}"], cwd=tmp_path, check=True)
    assert sorted(p.name for p in (tmp_path / "now").iterdir()) == [f"{m}.json" for m in range(29980004, 29980014)]
