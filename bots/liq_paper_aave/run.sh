#!/usr/bin/env bash
# 鍵は Secrets Manager から読み、ファイルには書かない（ETHERSCAN_KEY が無くても bot は動く）
cd "$(dirname "$0")"
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
export ETHERSCAN_KEY=$(echo "$SECRET" | jq -r '.ETHERSCAN_KEY // empty')
export GRAPH_API_KEY=$(echo "$SECRET" | jq -r '.GRAPH_API_KEY // empty')
unset SECRET
exec /home/ubuntu/qd/bin/python bot.py
