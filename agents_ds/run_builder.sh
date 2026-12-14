#!/usr/bin/env bash
# DeepSeek 作り手を1回動かす（ubuntu で実行。鍵は Secrets Manager から読み、表示しない）
umask 0002
cd "$(dirname "$0")/.."
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
export DEEPSEEK_API_KEY=$(echo "$SECRET" | jq -r '.DEEPSEEK_API_KEY // empty'); unset SECRET
export DEEPSEEK_MODEL=deepseek-flash
# 06:25：無料 LLM の作り手（agents_free）と git がぶつからないように同じロックを取る
exec flock -w 240 /tmp/qd-ds-builder.lock /home/ubuntu/qd/bin/python agents_ds/builder.py
