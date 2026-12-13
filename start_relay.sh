#!/usr/bin/env bash
# RPC中継の起動。鍵は Secrets Manager から読み、ファイルには書かない。
set -euo pipefail
cd "$(dirname "$0")"
source ~/qd/bin/activate
export ALCHEMY_ARB_URL=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 \
  --query SecretString --output text | jq -r .ALCHEMY_ARB_URL)
exec python -m quantdesk.agentdesk.cli rpc serve
