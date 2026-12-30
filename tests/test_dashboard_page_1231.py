"""12-31 オーナー指示「本番ダッシュボードをもっと見やすく…停止中のやつや他のルールなども普段非表示にして表示もできるようにして」「デプロイ代は損失に入れないで。別で表示して」：画面の形。"""
import re
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")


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
