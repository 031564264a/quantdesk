#!/usr/bin/env bash
# RPC中継の起動。鍵は Secrets Manager から読み、ファイルには書かない。
set -euo pipefail
cd "$(dirname "$0")"
source ~/qd/bin/activate
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text)
export ALCHEMY_ARB_URL=$(echo "$SECRET" | jq -r .ALCHEMY_ARB_URL)
# dRPC は1つのキーで多数のチェーン。URL の中のネットワーク名（arbitrum）を差し替えて各チェーン用にする
DRPC_ARB_URL=$(echo "$SECRET" | jq -r '.DRPC_ARB_URL // empty')
unset SECRET
export DRPC_TEMPLATE="${DRPC_ARB_URL/arbitrum/{net}}"
for n in ethereum arbitrum base optimism polygon avalanche bsc gnosis scroll zksync sonic celo linea mantle metis soneium plasma ink fantom; do
  v="${DRPC_ARB_URL/arbitrum/$n}"
  export "DRPC_$(echo $n | tr a-z A-Z)_URL=$v"
done
export ALCHEMY_ETH_URL="${ALCHEMY_ARB_URL/arb-mainnet/eth-mainnet}"
export ALCHEMY_BASE_URL="${ALCHEMY_ARB_URL/arb-mainnet/base-mainnet}"
exec python -m quantdesk.agentdesk.cli rpc serve
