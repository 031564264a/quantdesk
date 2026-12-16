#!/usr/bin/env bash
# Codex 作り手を1回動かす（ubuntu で実行。Codex は qdbot で動き、鍵・AWS には届かない）
umask 0002
cd "$(dirname "$0")/.."
# 22:20：連続で回すと、作るものが無いとき skip を数十秒ごとに繰り返して ChatGPT Plus の使用量を使い切る（22:12〜22:14 に同じ skip が 5 回）。
# 直近 4 回がすべて skip なら、最後の skip から 10 分は休む（判定・稼ぎ手の記録が変わるのを待つ）。
/home/ubuntu/qd/bin/python - <<'PY' || exit 0
import json, sys, time
try:
    rows = [json.loads(x) for x in open("agents_cx/builder_log.jsonl").read().splitlines()[-4:]]
except Exception:
    sys.exit(0)
if len(rows) == 4 and all(r.get("kind") == "skip" for r in rows) and time.time() - rows[-1].get("ts", 0) < 600:
    print("直近 4 回すべて skip。10 分休む"); sys.exit(1)
PY
# 12-16 19:30 オーナー指示「Astra に作らせて」（あいかわさんの本番の稼ぎの 8 割は Opus と Astra）：新しい順に試し、通らなければ Codex の既定
export CODEX_MODEL="${CODEX_MODEL:-gpt-6.3-astra,gpt-6.2-astra,gpt-6-astra}"
# 21:57：毎分起動。前の回が動いていれば待たずに抜ける（連続で回す）
exec flock -n /tmp/qd-cx-builder.lock /home/ubuntu/qd/bin/python agents_cx/builder.py
