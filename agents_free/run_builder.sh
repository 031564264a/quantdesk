#!/usr/bin/env bash
# 無料の LLM（Gemini・Groq・OpenRouter）で作り手（agents_ds/builder.py と同じ手順・同じ関門）を1回動かす。
# 12-15 06:25 オーナー指示「無料で LLM を増やしたい」。鍵は Secrets Manager の quantdesk/rpc から読み、表示しない。
# 入っている鍵の提供元を、起動ごとに順番に使う。鍵が1つも無ければ何もしない。単位の名前は ds_*（同じ関門・同じ判定を通す）。
umask 0002
cd "$(dirname "$0")/.."
# 12-16 06:40 Opus（オーナー「OpenRouter は動かない」）：どこで止まったかを毎回残す（鍵の値は書かない）。qd-sync が wiki status/free_builder.tail.jsonl に出す
note() { printf '{"ts":%s,"at":"%s","stage":"%s","detail":%s}\n' "$(date +%s)" "$(TZ=Asia/Tokyo date '+%F %H:%M')" "$1" "$(printf '%s' "$2" | jq -Rs . 2>/dev/null || echo '""')" >> agents_free/run_log.jsonl; }
# 12-16 06:40：Fable 5.2 の作り手が 24 時間以内に答えていれば、無料 AI は作らない（オーナー指示「bot 作成は Fable 5.2」）
[ -f agents_fable/.active ] && [ $(( $(date +%s) - $(cut -d. -f1 agents_fable/.active) )) -lt 86400 ] && exit 0
command -v jq >/dev/null || { echo "jq が無い" >> agents_free/run_log.jsonl; exit 0; }
command -v aws >/dev/null || { note no_aws "aws コマンドが無い"; exit 0; }
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
get() { echo "$SECRET" | jq -r ".$1 // empty"; }
NAMES=(); URLS=(); MODELS=(); KEYS=(); MAXT=()
k=$(get GEMINI_API_KEY);     [ -n "$k" ] && { NAMES+=(gemini);     URLS+=("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"); MODELS+=("$(get GEMINI_MODEL)");     KEYS+=("$k"); MAXT+=(32000); }
k=$(get GROQ_API_KEY);       [ -n "$k" ] && { NAMES+=(groq);       URLS+=("https://api.groq.com/openai/v1/chat/completions");                          MODELS+=("$(get GROQ_MODEL)");       KEYS+=("$k"); MAXT+=(16000); }
k=$(get OPENROUTER_API_KEY); [ -n "$k" ] && { NAMES+=(openrouter); URLS+=("https://openrouter.ai/api/v1/chat/completions");                             MODELS+=("$(get OPENROUTER_MODEL)"); KEYS+=("$k"); MAXT+=(16000); }
[ -z "$SECRET" ] && { note no_secret "Secrets Manager の quantdesk/rpc を読めない（EC2 のロール・リージョン）"; exit 0; }
unset SECRET k
N=${#NAMES[@]}
[ "$N" -eq 0 ] && { note no_key "無料 LLM の鍵が無い（GEMINI_API_KEY・GROQ_API_KEY・OPENROUTER_API_KEY）"; exit 0; }
i=$(( ($(date +%s) / 600) % N ))
case "${NAMES[$i]}" in
  gemini)     DM=gemini-2.5-flash ;;
  groq)       DM=openai/gpt-oss-120b ;;
  openrouter)
    # 12-15 21:51 オーナー指示「OpenRouter も bot 作成に参加」、21:52「複数の無料 AI が作るように。有名な無料 AI だけ」。
    # 有名どころ（DeepSeek・Meta Llama・Qwen・Google Gemma・OpenAI gpt-oss・Mistral）の無料（:free）モデルから、提供元ごとに1つ選び、回ごとに順番に使う。
    # 小さいモデル（〜8B・蒸留版）は使わない。無料枠は OpenRouter のアカウント全体で 1 日 50 回なので、30 分に 1 回・1 周だけ。
    # 21:57 オーナー「待っていないなら連続ですぐに」：間隔を空けずに続けて動かす。無料枠（1 日 50 回）を使い切ったら（HTTP 429）、
    # builder.py が /tmp/qd-openrouter-limit に UTC の日付を書くので、その日（日本時間 9:00 まで）は OpenRouter を休む。
    [ "$(cat /tmp/qd-openrouter-limit 2>/dev/null)" = "$(date -u +%F)" ] && { note quota_today "OpenRouter の無料枠は今日（UTC）使い切った"; exit 0; }
    LIST=$(curl -s -m 15 https://openrouter.ai/api/v1/models | jq -r '
      [.data[] | select(.id|endswith(":free")) | .id
       | select(test("^(deepseek|meta-llama|qwen|google|openai|mistralai)/"))
       | select(test("distill|(^|[-:])(0\\.5|1|1\\.5|2|3|4|7|8|9)b([-:]|$)|nano|tiny|mini|-e[0-9]b")|not)]
      | group_by(split("/")[0]) | map(.[0]) | .[]')
    mapfile -t ORM <<< "$LIST"
    if [ -n "${ORM[0]}" ]; then
      DM=${ORM[$(( $(date +%s) / 60 % ${#ORM[@]} ))]}   # 毎分の起動ごとに順番に交代
    else
      DM=deepseek/deepseek-chat:free
    fi
    MODELS[$i]=""   # 自動選択を優先（固定するときは OPENROUTER_MODEL を Secrets Manager に入れ、この行を消す）
    NAMES[$i]="openrouter:${DM%%/*}"
    # 1 時間に 1 回だけ、小さな問い合わせで OpenRouter が答えるかを確かめて理由を残す
    # （よくある原因：無料モデルの利用に OpenRouter の Privacy 設定の許可が要る「No endpoints found matching your data policy」、
    #   1 日の無料枠、モデルの廃止）。応答の本文はエラー文だけを残し、鍵は書かない。
    if [ -z "$(find /tmp/qd-openrouter-probe -mmin -60 2>/dev/null)" ]; then
      touch /tmp/qd-openrouter-probe
      CODE=$(curl -s -m 60 -o /tmp/qd-or-probe.json -w '%{http_code}' https://openrouter.ai/api/v1/chat/completions \
        -H "Authorization: Bearer ${KEYS[$i]}" -H "Content-Type: application/json" \
        -d "{\"model\":\"$DM\",\"max_tokens\":5,\"messages\":[{\"role\":\"user\",\"content\":\"say ok\"}]}")
      note "probe_http_$CODE" "model=$DM models_listed=${#ORM[@]} $(jq -r '.error.message // .choices[0].message.content // empty' /tmp/qd-or-probe.json 2>/dev/null | head -c 300)"
    fi
    export DS_ROUNDS=1 ;;
esac
export DS_LLM_NAME="${NAMES[$i]}" DS_API_URL="${URLS[$i]}" DS_MODEL="${MODELS[$i]:-$DM}" DS_API_KEY="${KEYS[$i]}" DS_MAX_TOKENS="${MAXT[$i]}"
export DS_ROUNDS=${DS_ROUNDS:-2}
unset KEYS
# 同じ作業ディレクトリで git を使うので同じロックを取る。21:57：毎分起動し、前の回が動いていれば待たずに抜ける（連続で回す）
note start "${NAMES[$i]} model=${MODELS[$i]:-$DM}"
exec flock -n /tmp/qd-ds-builder.lock /home/ubuntu/qd/bin/python agents_ds/builder.py
