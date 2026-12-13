#!/usr/bin/env bash
# ChatGPT 判定役を1回動かす（ubuntu で実行。鍵は Secrets Manager から読み、表示しない）
umask 0002
cd "$(dirname "$0")/.."
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
export OPENAI_API_KEY=$(echo "$SECRET" | jq -r '.OPENAI_API_KEY // empty'); unset SECRET
export OPENAI_MODEL=${OPENAI_MODEL:-gpt-5.4-mini}
exec /home/ubuntu/qd/bin/python agents_gpt/judge.py
