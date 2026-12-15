#!/usr/bin/env bash
# 無料の LLM（Gemini・Groq・OpenRouter）で作り手（agents_ds/builder.py と同じ手順・同じ関門）を1回動かす。
# 12-15 06:25 オーナー指示「無料で LLM を増やしたい」。鍵は Secrets Manager の quantdesk/rpc から読み、表示しない。
# 入っている鍵の提供元を、起動ごとに順番に使う。鍵が1つも無ければ何もしない。単位の名前は ds_*（同じ関門・同じ判定を通す）。
umask 0002
cd "$(dirname "$0")/.."
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
get() { echo "$SECRET" | jq -r ".$1 // empty"; }
NAMES=(); URLS=(); MODELS=(); KEYS=(); MAXT=()
k=$(get GEMINI_API_KEY);     [ -n "$k" ] && { NAMES+=(gemini);     URLS+=("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"); MODELS+=("$(get GEMINI_MODEL)");     KEYS+=("$k"); MAXT+=(32000); }
k=$(get GROQ_API_KEY);       [ -n "$k" ] && { NAMES+=(groq);       URLS+=("https://api.groq.com/openai/v1/chat/completions");                          MODELS+=("$(get GROQ_MODEL)");       KEYS+=("$k"); MAXT+=(16000); }
k=$(get OPENROUTER_API_KEY); [ -n "$k" ] && { NAMES+=(openrouter); URLS+=("https://openrouter.ai/api/v1/chat/completions");                             MODELS+=("$(get OPENROUTER_MODEL)"); KEYS+=("$k"); MAXT+=(16000); }
unset SECRET k
N=${#NAMES[@]}
[ "$N" -eq 0 ] && { echo "無料 LLM の鍵が無い（GEMINI_API_KEY・GROQ_API_KEY・OPENROUTER_API_KEY）"; exit 0; }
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
    [ "$(cat /tmp/qd-openrouter-limit 2>/dev/null)" = "$(date -u +%F)" ] && { echo "OpenRouter の無料枠は今日（UTC）使い切った"; exit 0; }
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
    export DS_ROUNDS=1 ;;
esac
export DS_LLM_NAME="${NAMES[$i]}" DS_API_URL="${URLS[$i]}" DS_MODEL="${MODELS[$i]:-$DM}" DS_API_KEY="${KEYS[$i]}" DS_MAX_TOKENS="${MAXT[$i]}"
export DS_ROUNDS=${DS_ROUNDS:-2}
unset KEYS
# 同じ作業ディレクトリで git を使うので同じロックを取る。21:57：毎分起動し、前の回が動いていれば待たずに抜ける（連続で回す）
exec flock -n /tmp/qd-ds-builder.lock /home/ubuntu/qd/bin/python agents_ds/builder.py
