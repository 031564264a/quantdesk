#!/usr/bin/env bash
# Codex 作り手を1回動かす（ubuntu で実行。Codex は qdbot で動き、鍵・AWS には届かない）
umask 0002
cd "$(dirname "$0")/.."
exec /home/ubuntu/qd/bin/python agents_cx/builder.py
