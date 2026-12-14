#!/usr/bin/env bash
# dryrun（送らない・鍵なし）用。GRAPH_API_KEY だけを Secrets Manager から環境変数に入れる（bots/liq_paper_aave/run.sh と同じ）。
# 値はファイルに書かない。取れなければ空のまま起動し、借り手は Borrow ログだけで集める。
cd "$(dirname "$0")"
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
export GRAPH_API_KEY=$(echo "$SECRET" | jq -r '.GRAPH_API_KEY // empty')
unset SECRET
exec /home/ubuntu/qd/bin/python bot.py
