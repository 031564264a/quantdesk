#!/usr/bin/env bash
# Codex 作り手を1回動かす（ubuntu で実行。Codex は qdbot で動き、鍵・AWS には届かない）
umask 0002
cd "$(dirname "$0")/.."
# 21:57：毎分起動。前の回が動いていれば待たずに抜ける（連続で回す）
exec flock -n /tmp/qd-cx-builder.lock /home/ubuntu/qd/bin/python agents_cx/builder.py
