#!/usr/bin/env bash
cd "$(dirname "$0")"
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
export ETHERSCAN_KEY=$(echo "$SECRET" | jq -r '.ETHERSCAN_KEY // empty')
export GRAPH_API_KEY=$(echo "$SECRET" | jq -r '.GRAPH_API_KEY // empty')
export DEEPSEEK_API_KEY=$(echo "$SECRET" | jq -r '.DEEPSEEK_API_KEY // empty')
unset SECRET
exec /home/ubuntu/qd/bin/python runner.py
