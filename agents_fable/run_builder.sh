#!/usr/bin/env bash
# 12-16 06:40 オーナー指示「bot 作成は Fable 5.2 がやって」：Anthropic の API（claude-fable-5-2）で作り手を動かす。
# 鍵は Secrets Manager の quantdesk/rpc の ANTHROPIC_API_KEY（オーナーが入れる）。値は表示しない・ファイルに書かない。
# 仕事：機会カード（wiki status/cards.json）を型に当てはめる（agents/cardfill.py）。当てはめるカードが無ければ、
#       型の無いカード（本物と確かめた稼ぎ手）の手口で paper の単位を書く（agents_ds/builder.py と同じ関門）。
# Fable が答え始めると、Codex と OpenRouter の作り手は自分で止まる（agents_fable/.active）。毎時の判定（Codex）は続ける。
umask 0002
cd "$(dirname "$0")/.."
note() { printf '{"ts":%s,"at":"%s","stage":"%s","detail":%s}\n' "$(date +%s)" "$(TZ=Asia/Tokyo date '+%F %H:%M')" "$1" "$(printf '%s' "$2" | jq -Rs . 2>/dev/null || echo '""')" >> agents_fable/run_log.jsonl; }
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
[ -z "$SECRET" ] && { note no_secret "Secrets Manager の quantdesk/rpc を読めない"; exit 0; }
K=$(echo "$SECRET" | jq -r '.ANTHROPIC_API_KEY // empty'); M=$(echo "$SECRET" | jq -r '.FABLE_MODEL // empty')
CAP=$(echo "$SECRET" | jq -r '.FABLE_MAX_CALLS_PER_DAY // empty')
unset SECRET
[ -z "$K" ] && { note no_key "ANTHROPIC_API_KEY が quantdesk/rpc に無い（オーナーが入れる）"; exit 0; }
# 1 日（UTC）の呼び出しの上限（費用を抑える。Fable はトークンを多く使う：notes/sources/aikawa-hibiki.md 10/20）。既定 40 回
CAP=${CAP:-40}
D=$(TZ=Asia/Tokyo date +%F)
N1=$(grep -c "\"llm\": \"fable\".*\"at\": \"$D" agents_ds/builder_log.jsonl 2>/dev/null); N2=$(grep -c "\"at\": \"$D.*\"llm\": \"fable\", \"result\": \"claimed\"" agents/cardfill_log.jsonl 2>/dev/null)
N=$(( ${N1:-0} + ${N2:-0} ))
[ "$N" -ge "$CAP" ] && { note daily_cap "今日の呼び出し $N 回が上限 $CAP 回に届いた"; exit 0; }
export DS_LLM_NAME=fable DS_API_URL=https://api.anthropic.com/v1/messages DS_MODEL="${M:-claude-fable-5-2}" DS_API_KEY="$K" DS_MAX_TOKENS=32000 DS_ROUNDS=1
unset K
note start "model=$DS_MODEL calls_today=$N cap=$CAP"
exec flock -n /tmp/qd-ds-builder.lock /home/ubuntu/qd/bin/python agents_ds/builder.py
