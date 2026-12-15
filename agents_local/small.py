"""手元の 8B に渡す仕事を小さく切る（12-15 22:22 オーナー指示「短い資料を1つだけ見せて、選択肢から1つ選ばせる」）。

22:20 の時点の成績：失敗理由 8 件すべて other、稼ぎ手 200 件の 74% が unknown、手口ラベルの直近の回は 10 件すべて壊れた出力。
原因の見立て：長い資料（1,500〜3,000 字）と、複数の項目をまとめて JSON で答えさせていたこと。
直し方：1 回の問いで聞くのは 1 項目だけ。資料は要点の行だけ 600 字まで。選択肢は番号付き・一言の説明付き。答えは番号 1 つ。

22:35 に PC の Ollama で確かめた本当の原因：deepseek-r1 は think:false を無視して必ず考える。出力上限（num_predict 40〜）を
考える部分で使い切り、答え（content）が空になっていた（6 問すべて空）。上限 1500 では 6 問中 4 問が答えを返し、
うち 3 問が正解（1 問あたり 6〜23 秒）。上限を 3000 にし、答えの最後の番号を取る。
"""
import json
import re

import requests

KEYS = re.compile(r"(name|description|strategy|chain|earner|why|reason|method|function|profit|kind|type|手口|理由|利益|関数|稼|まね|清算|裁定|止め|DISABLED)", re.I)


def excerpt(text, limit=600):
    """要点の行（名前・説明・手口・理由・利益など）を優先して、短く切り出す。"""
    lines = [x.strip() for x in text.splitlines() if x.strip() and not x.strip().startswith(("```", "|---"))]
    key = [x for x in lines if KEYS.search(x)]
    rest = [x for x in lines if x not in key]
    out = ""
    for x in key + rest:
        x = x[:200]
        if len(out) + len(x) + 1 > limit:
            break
        out += x + "\n"
    return out.strip()


def pick(c, question, options, text, timeout=240):
    """options: [(code, 一言の説明)]。番号で答えさせ、code を返す。答えが壊れていれば None。"""
    menu = "\n".join(f"{i + 1}. {d}" for i, (_, d) in enumerate(options))
    prompt = (f"TEXT:\n{excerpt(text)}\n\nQUESTION: {question}\nOPTIONS:\n{menu}\n\n"
              f"Think briefly, then answer with only the number (1-{len(options)}) of the best option.")
    r = requests.post(c["url"].rstrip("/") + "/api/chat", timeout=timeout, json={
        "model": c.get("model") or "deepseek-r1:8b", "stream": False, "keep_alive": "60m",
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 3000},
        "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    s = re.sub(r"<think>.*?</think>", "", r.json()["message"]["content"], flags=re.S)
    m = re.findall(r"\d+", s)
    if not m:
        return None
    n = int(m[-1])
    return options[n - 1][0] if 1 <= n <= len(options) else None
