#!/usr/bin/env bash
# チェーン候補を確かめて config/chains.json を作る（鍵は Secrets Manager から読み、表示しない）
cd "$(dirname "$0")/.."
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text)
D=$(echo "$SECRET" | jq -r '.DRPC_ARB_URL // empty'); unset SECRET
export DRPC_TEMPLATE="${D/arbitrum/{net}}"
exec /home/ubuntu/qd/bin/python tools/verify_chains.py "$@"
