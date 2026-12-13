#!/usr/bin/env bash
# RPC中継の起動。鍵は Secrets Manager から読み、ファイルには書かない。
set -euo pipefail
cd "$(dirname "$0")"
source ~/qd/bin/activate
export ALCHEMY_ARB_URL=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 \
  --query SecretString --output text | jq -r .ALCHEMY_ARB_URL)
export ALCHEMY_ETH_URL="${ALCHEMY_ARB_URL/arb-mainnet/eth-mainnet}"
export ALCHEMY_BASE_URL="${ALCHEMY_ARB_URL/arb-mainnet/base-mainnet}"
exec python -m quantdesk.agentdesk.cli rpc serve
