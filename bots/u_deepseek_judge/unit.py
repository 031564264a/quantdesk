"""u_deepseek_judge（runner の単位）：DeepSeek を paper 判定役（paper_judge）として使う。

作り手（Claude）と判定役を別のモデルにする（agents/roles.md「作った本人に採点させない」）。
1時間ごとに、各 bot の manifest.yaml（期待・良い印・悪い印）と stats.json を DeepSeek に渡し、
bot ごとに promote / fix / wait / demote と理由を JSON で受け取る。
- 結果は wiki/status/deepseek_judge.json（qd-sync が GitHub の wiki ブランチへ送る）。
- promote は「本番の検討に進めてよい」という意見にすぎない。本番化は live-release の手順と
  オーナーの承認ファイルが無いと起きない（CLAUDE.md、.claude/skills/live-release）。
- 鍵は環境変数 DEEPSEEK_API_KEY（runner/run.sh が Secrets Manager の quantdesk/rpc から読む）。無ければ何もしない。
- 1回の費用の目安：入力 2〜4万トークン。上限 MAX_INPUT_CHARS で切る。
"""
import json
import os
import time
from pathlib import Path

import requests

INTERVAL_SEC = 3600
ENABLED = True
API = "https://api.deepseek.com/chat/completions"
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
ROOT = Path(__file__).resolve().parent.parent.parent
MAX_INPUT_CHARS = 60000

SYSTEM = (
    "あなたは DeFi の paper bot（実資金なし）の判定役です。各 bot の manifest（期待値・良い印・悪い印・待っている出来事）"
    "と成績（stats）を読み、bot ごとに次の4択で判定します：promote（本番の検討に進めてよい）、fix（問題があり直す）、"
    "wait（機会待ち）、demote（見込みがない）。判定は『paper で勝った回数』ではなく『機会が来たときに正しく拾えたか』"
    "『推定純益がガス代と手数料を引いてプラスか』『競争に負けていないか』で行い、推定が過大な可能性（担保が使えない、"
    "流動性がない、清算ボーナスの仮定）を必ず疑ってください。promote は、推定純益がプラスの機会が複数回あり、"
    "かつ他者に先を越されていない場合だけにしてください。出力は JSON のみ："
    '{"judgements":[{"bot":"名前","verdict":"promote|fix|wait|demote","reason":"日本語で2文以内",'
    '"next_check":"次に確かめること"}],"summary":"日本語で3文以内"}'
)


def collect():
    parts = []
    for d in sorted((ROOT / "bots").iterdir()):
        if not d.is_dir() or d.name == "u_deepseek_judge":
            continue
        man = (d / "manifest.yaml").read_text()[:2500] if (d / "manifest.yaml").exists() else ""
        st = (d / "stats.json").read_text()[:6000] if (d / "stats.json").exists() else ""
        if not st:
            continue
        parts.append(f"## bot: {d.name}\n### manifest\n{man}\n### stats\n{st}\n")
    sb = ROOT / "runner" / "scoreboard.json"
    if sb.exists():
        parts.append("## runner の単位の成績表\n" + sb.read_text()[:8000])
    return "\n".join(parts)[:MAX_INPUT_CHARS]


def step(state):
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        return {"status": "no_key"}
    body = {"model": MODEL, "temperature": 0.2, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": collect()}]}
    r = requests.post(API, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"deepseek HTTP {r.status_code}: {r.text[:200]}")
    j = r.json()
    out = json.loads(j["choices"][0]["message"]["content"])
    usage = j.get("usage", {})
    out.update({"at": int(time.time()), "model": MODEL, "usage": usage})
    dest = ROOT / "wiki" / "status"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "deepseek_judge.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    hist = state.setdefault("history", [])
    hist.append({k: out.get(k) for k in ("at", "summary")})
    state["history"] = hist[-48:]
    verdicts = {}
    for x in out.get("judgements", []):
        verdicts[x.get("verdict", "?")] = verdicts.get(x.get("verdict", "?"), 0) + 1
    return {"verdicts": verdicts, "tokens_in": usage.get("prompt_tokens"), "tokens_out": usage.get("completion_tokens"),
            "errors": 0}
