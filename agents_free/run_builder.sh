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
    # 12-15 21:51 オーナー指示「OpenRouter も bot 作成に参加」：その時点で無料（:free）の DeepSeek を選ぶ（無料のモデルは時期で入れ替わる）。
    # 無ければ無料の大きいモデル。無料枠はクレジット未購入で 1 日 50 回なので、OpenRouter の回は 30 分に 1 回・1 周だけ。
    [ $(( 10#$(date +%M) / 10 % 3 )) -ne 0 ] && { echo "OpenRouter は 30 分に 1 回（無料枠 1 日 50 回）"; exit 0; }
    DM=$(curl -s -m 15 https://openrouter.ai/api/v1/models | jq -r '[.data[] | select(.id|endswith(":free")) | .id] as $f
      | ([$f[] | select(test("deepseek")) | select(test("distill|qwen|llama|zero")|not)] + [$f[] | select(test("qwen3-coder|gpt-oss-120b|deepseek"))] + ["meta-llama/llama-3.3-70b-instruct:free"])[0]')
    export DS_ROUNDS=1 ;;
esac
export DS_LLM_NAME="${NAMES[$i]}" DS_API_URL="${URLS[$i]}" DS_MODEL="${MODELS[$i]:-$DM}" DS_API_KEY="${KEYS[$i]}" DS_MAX_TOKENS="${MAXT[$i]}"
export DS_ROUNDS=${DS_ROUNDS:-2}
unset KEYS
# DeepSeek の作り手と同じ作業ディレクトリで git を使うので、同時に動かないように同じロックを取る（最大 4 分待つ）
exec flock -w 240 /tmp/qd-ds-builder.lock /home/ubuntu/qd/bin/python agents_ds/builder.py
