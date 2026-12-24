#!/usr/bin/env bash
# RPC中継の起動。鍵は Secrets Manager から読み、ファイルには書かない。
set -euo pipefail
cd "$(dirname "$0")"
source ~/qd/bin/activate
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text)
export ALCHEMY_ARB_URL=$(echo "$SECRET" | jq -r .ALCHEMY_ARB_URL)
# dRPC は1つのキーで多数のチェーン。URL の中のネットワーク名（arbitrum）を差し替えて各チェーン用にする
DRPC_ARB_URL=$(echo "$SECRET" | jq -r '.DRPC_ARB_URL // empty')
# 2026-12-14 19:15：Infura・Ankr・Chainstack（無料枠）。キーが無ければ何も足さない（中継は URL の空の提供元を使わない）
INFURA_KEY=$(echo "$SECRET" | jq -r '.INFURA_KEY // empty')
ANKR_KEY=$(echo "$SECRET" | jq -r '.ANKR_KEY // empty')
export CHAINSTACK_BASE_URL=$(echo "$SECRET" | jq -r '.CHAINSTACK_BASE_URL // empty')
unset SECRET
if [ -n "$INFURA_KEY" ]; then
  for pair in ethereum:mainnet arbitrum:arbitrum-mainnet base:base-mainnet optimism:optimism-mainnet polygon:polygon-mainnet \
              avalanche:avalanche-mainnet bsc:bsc-mainnet linea:linea-mainnet scroll:scroll-mainnet zksync:zksync-mainnet \
              mantle:mantle-mainnet celo:celo-mainnet unichain:unichain-mainnet; do
    export "INFURA_$(echo ${pair%%:*} | tr a-z A-Z)_URL=https://${pair#*:}.infura.io/v3/$INFURA_KEY"
  done
fi
if [ -n "$ANKR_KEY" ]; then
  for pair in ethereum:eth arbitrum:arbitrum base:base optimism:optimism polygon:polygon avalanche:avalanche bsc:bsc \
              gnosis:gnosis scroll:scroll zksync:zksync_era linea:linea mantle:mantle celo:celo fantom:fantom; do
    export "ANKR_$(echo ${pair%%:*} | tr a-z A-Z)_URL=https://rpc.ankr.com/${pair#*:}/$ANKR_KEY"
  done
fi
# 12-18 16:30 オーナー指示「鍵付きの無料枠を対応している全チェーンに広げる」：{net} を差し替えるテンプレートも渡す。
# 中継（rpc_relay.providers_from_keys）が KEYED_CHAINS の全チェーンに足し、起動時に eth_chainId で確かめて合うものだけ使う
if [ -n "$INFURA_KEY" ]; then export INFURA_TEMPLATE="https://{net}.infura.io/v3/$INFURA_KEY"; fi
if [ -n "$ANKR_KEY" ]; then export ANKR_TEMPLATE="https://rpc.ankr.com/{net}/$ANKR_KEY"; fi
unset INFURA_KEY ANKR_KEY
# 12-18 Opus：前は "${DRPC_ARB_URL/arbitrum/{net}}" と書いていて、bash が最初の } で展開を閉じ「{net…}」という壊れた URL になっていた
# （DRPC_TEMPLATE・ALCHEMY_TEMPLATE が一度も効かず、鍵付きの枠が広がらなかった）。置き換える文字を変数に入れる
NET_MARK='{net}'
export DRPC_TEMPLATE="${DRPC_ARB_URL/arbitrum/$NET_MARK}"
for n in ethereum arbitrum base optimism polygon avalanche bsc gnosis scroll zksync sonic celo linea mantle metis soneium plasma ink fantom; do
  v="${DRPC_ARB_URL/arbitrum/$n}"
  export "DRPC_$(echo $n | tr a-z A-Z)_URL=$v"
done
export ALCHEMY_ETH_URL="${ALCHEMY_ARB_URL/arb-mainnet/eth-mainnet}"
export ALCHEMY_BASE_URL="${ALCHEMY_ARB_URL/arb-mainnet/base-mainnet}"
export ALCHEMY_TEMPLATE="${ALCHEMY_ARB_URL/arb-mainnet/$NET_MARK}"
# 12-24：中継は 1 プロセスに 100〜240 本のスレッドがあり、glibc は既定で 4 CPU なら 32 個までの置き場をスレッドごとに作る。返ったメモリが
# 置き場ごとに残って増え続ける疑い（証明書の直しの後も約 11 MB/分）。置き場を 2 個にする。係（子のプロセス）にも引き継がれる
export MALLOC_ARENA_MAX="${MALLOC_ARENA_MAX:-2}"
exec python -m quantdesk.agentdesk.cli rpc serve
