#!/bin/bash
# 1 分ごと（ubuntu）：今の状態（tools/live_now.py）を livestatus ブランチへ送る。docs/index.html（GitHub Pages）が読む。
# 12-17 01:30 オーナー指示「ダッシュボードもリアルタイムで」。履歴を増やさないよう 1 コミットを上書きし、livestatus ブランチだけに強制で送る
# （main には触らない）。鍵・秘密は含まない。
set -u
R=/home/ubuntu/quantdesk
L=$R/livestatus
if [ ! -d $L/.git ]; then
  mkdir -p $L && cd $L && git init -q && git remote add origin "$(git -C $R remote get-url origin)"
  git config user.name "quantdesk livestatus"; git config user.email "livestatus@quantdesk.local"
  git checkout -q -b livestatus
fi
cd $L || exit 0
timeout 50 /home/ubuntu/qd/bin/python $R/tools/live_now.py $R $L/live_now.json >/dev/null 2>&1 || exit 0
git add live_now.json
if git rev-parse -q --verify HEAD >/dev/null; then git commit -q --amend -m "live $(date -u +%FT%TZ)"; else git commit -q -m "live $(date -u +%FT%TZ)"; fi
timeout 30 git push -q -f origin HEAD:livestatus 2>/dev/null || true
