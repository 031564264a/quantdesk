#!/bin/bash
# 15分ごと（root で実行）：
#  1) 各 bot の stats.json と paper.jsonl の末尾を wiki リポジトリの status/ に書き、GitHub の wiki ブランチへ送る
#     → クラウド側の改善セッションは GitHub だけを見て結果を判断できる
#  2) GitHub の main が進んでいれば取り込み、コードが変わった bot のサービスだけ再起動する
#     （paper のみ。本番用の鍵はこのサーバーの bot には渡していない）
set -u
R=/home/ubuntu/quantdesk
U="sudo -u ubuntu"
mkdir -p $R/wiki/status $R/wiki/notes
# 改善セッションが main の notes/ に書いた知見を wiki に取り込む
[ -d $R/notes ] && cp -r $R/notes/. $R/wiki/notes/
for d in $R/bots/*/; do
  b=$(basename $d)
  [ -f $d/stats.json ] && cp $d/stats.json $R/wiki/status/$b.stats.json
  [ -f $d/paper.jsonl ] && tail -n 200 $d/paper.jsonl > $R/wiki/status/$b.tail.jsonl
done
[ -f $R/runner/scoreboard.json ] && cp $R/runner/scoreboard.json $R/wiki/status/runner.scoreboard.json
{
  date -u +%FT%TZ
  for s in $(systemctl list-units 'qd-*' --no-legend --plain | awk '{print $1}'); do echo "$s $(systemctl is-active $s)"; done
  free -m | head -2
  echo "bots_running $(systemctl list-units 'qd-bot-*' --state=active --no-legend --plain | wc -l)"
  journalctl -u 'qd-bot-*' --since -15min -p warning --no-pager | tail -n 30
} > $R/wiki/status/services.txt
chown -R ubuntu:ubuntu $R/wiki/status $R/wiki/notes
cd $R/wiki && $U git add status notes >/dev/null && $U git commit -qm "status: $(date -u +%FT%TZ)" >/dev/null 2>&1; $U git push -q origin HEAD:wiki 2>/dev/null

cd $R
OLD=$($U git rev-parse HEAD)
$U git fetch -q origin main || exit 0
NEW=$($U git rev-parse origin/main)
[ "$OLD" = "$NEW" ] && exit 0
$U git reset -q --hard origin/main
CHANGED=$($U git diff --name-only $OLD $NEW)
echo "$CHANGED" | grep -q '^deploy/' && { cp deploy/*.service deploy/*.timer /etc/systemd/system/ 2>/dev/null; systemctl daemon-reload; }
for s in $(systemctl list-units 'qd-bot-*' --all --no-legend --plain | awk '{print $1}'); do
  dir=$(systemctl show -p WorkingDirectory --value $s | sed "s#^$R/##")
  if echo "$CHANGED" | grep -q "^$dir/\|^deploy/$s"; then systemctl restart $s; echo "restarted $s"; fi
done
# 新しい paper bot のサービスは自動で有効化する（メモリが足りない時は見送り、status に記録）
echo "$CHANGED" | grep -q '^runner/runner.py\|^deploy/qd-runner.service' && systemctl restart qd-runner
for f in deploy/qd-bot-*.service deploy/qd-runner.service; do
  n=$(basename $f)
  # 上の cp で /etc/systemd/system にはもう置かれているので、ファイルの有無ではなく有効化済みかで判定する
  systemctl is-enabled -q $n 2>/dev/null && continue
  avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  if [ "$avail" -lt 150 ]; then echo "skip $n: MemAvailable ${avail}MB" >> $R/wiki/status/services.txt; continue; fi
  cp $f /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now $n && echo "enabled $n"
  sleep 20   # 起動した bot のメモリが MemAvailable に反映されてから次を判定する（一度に全部起動して足りなくなるのを防ぐ）
done
echo "$CHANGED" | grep -q '^quantdesk/agentdesk/rpc_relay.py\|^config/agentdesk.yaml' && systemctl restart qd-relay
exit 0
