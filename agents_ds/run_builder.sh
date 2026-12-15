#!/usr/bin/env bash
# 作り手を1回動かす（ubuntu で実行）。
# 12-15 21:05 オーナー指示「DeepSeek（API）にもうクレジットを払いたくない。無料で bot を作るように」：
# 有料の DeepSeek API は使わない。手元 PC の Ollama（config/local_llm.yaml、Tailscale 経由、無料）で同じ作り手・同じ関門を動かす。
# PC が落ちていれば何もしない（有料の提供元に切り替えない）。DeepSeek API に戻すのはオーナーの指示があったときだけ。
umask 0002
# 12-15 21:43 オーナー指示「LLM に bot は作らせないで」：手元 PC の LLM での作り手は止める（ラベル付けなどの worker は続ける）。
# 有料の DeepSeek API にも戻さない。作り手は Codex（agents_cx）だけ。再開はオーナーの指示があったときだけ。
echo "作り手（agents_ds）は停止中（12-15 21:43 オーナー指示）"; exit 0
cd "$(dirname "$0")/.."
URL=$(grep -E '^url:' config/local_llm.yaml | sed -E 's/^url:[[:space:]]*"?([^"#[:space:]]*)"?.*/\1/')
MODEL=$(grep -E '^model:' config/local_llm.yaml | sed -E 's/^model:[[:space:]]*"?([^"#[:space:]]*)"?.*/\1/')
[ -z "$URL" ] && { echo "手元の LLM の url が空（config/local_llm.yaml）"; exit 0; }
curl -s -m 5 "$URL/api/tags" >/dev/null || { echo "手元の LLM（$URL）に届かない。今回は作らない"; exit 0; }
export DS_LLM_NAME=local DS_API_URL="$URL/api/chat" DS_MODEL="${MODEL:-deepseek-r1:8b}" DS_MAX_TOKENS=8000 DS_NUM_CTX=24576
export DS_ROUNDS=${DS_ROUNDS:-2}   # 8B は 1 周 1〜3 分。10 分ごとの起動に収める
unset DEEPSEEK_API_KEY DS_API_KEY
exec flock -w 240 /tmp/qd-ds-builder.lock /home/ubuntu/qd/bin/python agents_ds/builder.py
