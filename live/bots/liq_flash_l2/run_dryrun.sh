#!/usr/bin/env bash
# dryrun（送らない・鍵なし）用。GRAPH_API_KEY だけを Secrets Manager から環境変数に入れる（bots/liq_paper_aave/run.sh と同じ）。
# 値はファイルに書かない。取れなければ空のまま起動し、借り手は Borrow ログだけで集める。
cd "$(dirname "$0")"
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
RC=$?
export GRAPH_API_KEY=$(echo "$SECRET" | jq -r '.GRAPH_API_KEY // empty' 2>/dev/null)
# 23:20 Opus（P24）：鍵が空になった理由だけを stats に出す（値は出さない）
if [ -n "$GRAPH_API_KEY" ]; then export GRAPH_KEY_SRC=ok
elif [ -z "$SECRET" ]; then export GRAPH_KEY_SRC="aws_failed_rc${RC}_$(command -v aws >/dev/null && echo has_aws || echo no_aws)"
elif ! command -v jq >/dev/null; then export GRAPH_KEY_SRC=no_jq
else export GRAPH_KEY_SRC=no_field; fi
unset SECRET
exec /home/ubuntu/qd/bin/python bot.py
