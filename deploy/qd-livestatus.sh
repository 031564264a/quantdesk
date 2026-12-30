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
# 12-18：10:09 JST から live_now.json が止まっていたが、失敗を黙って捨てていたので原因が外から見えなかった。
# 毎回の所要時間・終了コード・push の結果を run.log に残す（qd-sync が wiki status/livestatus_run.txt に写す）。git には入れない。
T0=$(date +%s)
timeout 50 /home/ubuntu/qd/bin/python $R/tools/live_now.py $R $L/live_now.json > $L/last_err.txt 2>&1
RC=$?
SEC=$(( $(date +%s) - T0 ))
if [ $RC -ne 0 ]; then
  echo "$(date -u +%FT%TZ) live_now rc=$RC sec=$SEC（124=50 秒で打ち切り） $(tail -c 300 $L/last_err.txt | tr '\n' ' ')" >> $L/run.log
  tail -n 200 $L/run.log > $L/run.log.tmp && mv $L/run.log.tmp $L/run.log
  exit 0
fi
# 12-31：GitHub の配信側は、同じ名前のファイルを最長 5 分使い回す。1 分ごとに名前が変わる写し（now/<1970 年からの分>.json）を新しい 10 個だけ置き、画面はそれを先に読む
mkdir -p now && cp live_now.json now/$((T0 / 60)).json && ls now | sort -n | head -n -10 | sed 's|^|now/|' | xargs -r rm -f --
git add -A live_now.json now
if git rev-parse -q --verify HEAD >/dev/null; then git commit -q --amend -m "live $(date -u +%FT%TZ)"; else git commit -q -m "live $(date -u +%FT%TZ)"; fi
timeout 30 git push -q -f origin HEAD:livestatus > $L/push_err.txt 2>&1
PRC=$?
echo "$(date -u +%FT%TZ) live_now rc=0 sec=$SEC push rc=$PRC $( [ $PRC -ne 0 ] && tail -c 300 $L/push_err.txt | tr '\n' ' ')" >> $L/run.log
tail -n 200 $L/run.log > $L/run.log.tmp && mv $L/run.log.tmp $L/run.log
