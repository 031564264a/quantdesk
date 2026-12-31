#!/bin/bash
# 3 分ごとに起動し、main に更新があるか、前の全部の回から 15 分たったときだけ全部を行う（12-22 オーナー指示「短くできるなら短くして」。root で実行）：
#  1) 各 bot の stats.json と paper.jsonl の末尾を wiki リポジトリの status/ に書き、GitHub の wiki ブランチへ送る
#     → クラウド側の改善セッションは GitHub だけを見て結果を判断できる
#  2) GitHub の main が進んでいれば取り込み、コードが変わった bot のサービスだけ再起動する
#     （paper のみ。本番用の鍵はこのサーバーの bot には渡していない）
set -u
# 実行中に git reset でこのファイル自身が書き換わると、bash が途中から別の行を読んでしまう。
# 先に複製してから複製を実行する（以後の改善ループでこのファイルを直しても安全）。
if [ -z "${QD_SYNC_COPY:-}" ]; then
  mkdir -p /var/lib/quantdesk && cp "$0" /var/lib/quantdesk/qd-sync.run.sh && QD_SYNC_COPY=1 exec /bin/bash /var/lib/quantdesk/qd-sync.run.sh
fi
# 00:00 UTC ちょうどに 1 回だけ取れる機会の直前に、送る係や中継を入れ直さないための休み。
# 12-31：vlCVX（木曜だけ）を動かしている週の、水曜 23:40〜木曜 00:01 UTC だけにした。前は RAIN（毎日。12-24 オーナー指示「rainやめる」で停止）のために
# 毎日 21 分（日本 8:40〜9:01）休み、その間はオーナーのスイッチも直しも届かなかった。1 回が 10〜15 分かかることがあるので、動いている回も入れ直しの前で 00:01 まで待つ（hold）
rest() {      # $1：曜日（月曜＝1）と時刻の形。動かす一覧（live/only_units.txt）が無い・空なら、全部を動かしているので休む
  [[ "$(date -u +%u%H%M)" =~ ^($1)$ ]] || return 1
  local on; on=$(sed 's/#.*//' /home/ubuntu/quantdesk/live/only_units.txt 2>/dev/null | tr -d ' \t\r' | grep .)
  [ -z "$on" ] || grep -qx fb_keeper_vlcvx_kick_eth <<< "$on"
}
rest '3234.|3235.|40000' && exit 0
hold() { while rest '3235.|40000'; do sleep 5; done; }
# 12-31：取り込みと入れ直しは、push から 15 秒以内に deploy/qd-pull.sh がする（オーナー指示「15分の同期を待つんじゃなくてすぐ」）。この回は、その後のデプロイ・記録と、念のための取り込み。
# デプロイ・ノートのコミットの途中でコードが入れ替わらないよう、同じ鍵（code.lock）を取り合う。5 分待っても取れなければ、鍵が無かった頃と同じに進む
lock() { exec 8> $S/code.lock; flock -w 300 8 || echo "code.lock: 300 秒待っても取れない（そのまま進む）"; }
unlock() { flock -u 8 2>/dev/null; exec 8>&-; }
mark() { echo "$(TZ=Asia/Tokyo date +%H:%M:%S) ${SECONDS}s $1" >> $S/sync_marks; }      # どこで時間がかかっているか（前の回の分を wiki status/sync_marks.txt に出す）
R=/home/ubuntu/quantdesk
U="sudo -u ubuntu"
# 12-26：deploy/stopped.txt に書いた名前か（下の「入れ直す」道が、止めたものを起こさないように）
# 12-30：「owner_start」と書いた行は、オーナーが GitHub の画面で live/owner_start.json を作っている間だけ外れる（live/owner_start.py）。
# 1 回読めなかっただけで本番を止めない：読めたときに外した名前を残し（$S/owner_lifted）、読めない回はそれを使う。スイッチのファイルが無ければ、読めなくても全部止める
OWN="$U /home/ubuntu/qd/bin/python $R/live/owner_start.py"
stop_list() { awk '!/^#/ && NF {print $1}' $R/deploy/stopped.txt 2>/dev/null; }
read_stopped() {
  local got
  if got=$($OWN stopped 2>/dev/null) && [ -n "$got" ]; then
    STOPPED=$got; stop_list | grep -vxF "$got" > $S/owner_lifted
  elif [ -f $R/live/owner_start.json ] && [ -s $S/owner_lifted ]; then
    STOPPED=$(awk 'NR==FNR {up[$1]; next} !/^#/ && NF && !(/owner_start/ && $1 in up) {print $1}' $S/owner_lifted $R/deploy/stopped.txt)
  else
    STOPPED=$(stop_list)
  fi
}
stopped() { echo "$STOPPED" | grep -qx "$1"; }
JST() { TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M JST'; }
# サーバーを途中で止めると git の作業中ロックが残り、以後の commit/pull が全部失敗する。10分以上古いロックは消す
find $R/.git $R/wiki/.git -maxdepth 1 -name '*.lock' -mmin +10 -delete 2>/dev/null
# 12-22：更新が無い 3 分の回は、main を確かめるだけで終わる（約 1 秒）。更新を取り込んだ次の回は、結果を wiki に出すため全部を行う（again）。
# SLOT=1 は 15 分の回。DefiLlama の調査と中継の点検は、回数を増やさないようこの回だけ行う。
S=/var/lib/quantdesk; mkdir -p $S; SLOT=1
# タイマーの中身が変わったら置き直して入れ直す（daemon-reload だけでは、動いているタイマーの次の時刻が変わらないことがある）
TM=$(md5sum < $R/deploy/qd-sync.timer)
if [ "$TM" != "$(cat $S/sync_timer_md5 2>/dev/null)" ]; then
  cp $R/deploy/qd-sync.timer /etc/systemd/system/ && systemctl daemon-reload && systemctl restart qd-sync.timer && echo "$TM" > $S/sync_timer_md5 && echo "restarted qd-sync.timer"
fi
if [ -n "$(find $S/sync_slot -mmin -14 2>/dev/null)" ]; then
  SLOT=0
  if [ ! -f $S/sync_again ]; then
    timeout 60 $U git -C $R fetch -q origin main || exit 0
    [ "$($U git -C $R rev-parse HEAD)" = "$($U git -C $R rev-parse origin/main)" ] && exit 0
  fi
fi
# 2＝いま取り込んだばかり（この回と、3 分後の落ち着いた後の回の 2 回、全部を行う）
if [ "$(cat $S/sync_again 2>/dev/null)" = 2 ]; then echo 1 > $S/sync_again; else rm -f $S/sync_again; fi
[ $SLOT = 1 ] && touch $S/sync_slot
mv -f $S/sync_marks $S/sync_marks.last 2>/dev/null; mark "始め（SLOT=$SLOT）"
mkdir -p $R/wiki/status $R/wiki/notes
read_stopped
# 12-31：15 秒ごとに main を確かめて、すぐ取り込む係（deploy/qd-pull.sh）
if ! stopped qd-pull.timer; then
  PT=0; for u in qd-pull.service qd-pull.timer; do cmp -s $R/deploy/$u /etc/systemd/system/$u || { cp $R/deploy/$u /etc/systemd/system/; PT=1; }; done
  [ $PT = 0 ] && systemctl is-active -q qd-pull.timer || { systemctl daemon-reload; systemctl enable -q qd-pull.timer; systemctl restart qd-pull.timer; echo "enabled qd-pull.timer"; }
fi
# 12-31：清算の市場の観測（読むだけ・鍵なし・qdbot。tools/observe_liq.py）。runner とは別に約 6 分おき
if ! stopped qd-observe.timer; then
  [ -d $R/data/observe ] || install -d -o qdbot -g ubuntu -m 2775 $R/data/observe
  PT=0; for u in qd-observe.service qd-observe.timer; do cmp -s $R/deploy/$u /etc/systemd/system/$u || { cp $R/deploy/$u /etc/systemd/system/; PT=1; }; done
  [ $PT = 0 ] && systemctl is-active -q qd-observe.timer || { systemctl daemon-reload; systemctl enable -q qd-observe.timer; systemctl restart qd-observe.timer; echo "enabled qd-observe.timer"; }
fi
[ -f $R/data/observe/days.json ] && cp -u $R/data/observe/days.json $R/wiki/status/liq_days.json
journalctl -u qd-observe -n 12 --no-pager -o short-iso > $R/wiki/status/liq_observe.txt 2>&1
{ cat $S/sync_marks.last; echo "--- qd-pull"; cat $S/pull.json; journalctl -u qd-pull -n 12 --no-pager -o short-iso; } > $R/wiki/status/sync_marks.txt 2>/dev/null
# 12-17 00:52：同期そのものに時間の上限（oneshot の既定は無限で、1 回止まると以後の同期が全部飛ぶ）。
mkdir -p /etc/systemd/system/qd-sync.service.d
if ! grep -qs 'TimeoutStartSec=1500' /etc/systemd/system/qd-sync.service.d/timeout.conf; then
  printf '[Service]\nTimeoutStartSec=1500\n' > /etc/systemd/system/qd-sync.service.d/timeout.conf; systemctl daemon-reload
fi
# 改善セッションが main の notes/ に書いた知見を wiki に取り込む
[ -d $R/notes ] && cp -r $R/notes/. $R/wiki/notes/
for d in $R/bots/*/; do
  b=$(basename $d)
  [ -f $d/stats.json ] && cp $d/stats.json $R/wiki/status/$b.stats.json
  [ -f $d/paper.jsonl ] && tail -n 200 $d/paper.jsonl > $R/wiki/status/$b.tail.jsonl
done
# 本番用 bot（live/bots）：試し打ち（dryrun）と本番（send）の成績・帳簿を wiki に出す（鍵や秘密は含まない）
for d in $R/live/bots/*/; do
  [ -d "$d" ] || continue
  b=$(basename $d)
  for f in stats_dryrun.json stats_send.json ledger.json; do [ -f $d/$f ] && cp $d/$f $R/wiki/status/live_$b.$f; done
  for f in dryrun send; do [ -f $d/$f.jsonl ] && tail -n 200 $d/$f.jsonl > $R/wiki/status/live_$b.$f.tail.jsonl; done
done
# 12-17 01:32 オーナー指示「ダッシュボードもリアルタイムで」：1 分ごとに今の状態を livestatus ブランチへ送るタイマー（読むだけ）
for u in qd-livestatus.service qd-livestatus.timer; do
  cmp -s $R/live/$u /etc/systemd/system/$u || { cp $R/live/$u /etc/systemd/system/; systemctl daemon-reload; }
done
systemctl is-active -q qd-livestatus.timer || systemctl enable --now qd-livestatus.timer >/dev/null 2>&1
# 12-18：livestatus が 10:09 JST から止まっていた。毎回の記録（所要時間・終了コード・push）を wiki に出して外から見えるように
{ tail -n 60 $R/livestatus/run.log 2>/dev/null; echo "--- systemctl"; systemctl status qd-livestatus.service --no-pager 2>&1 | head -8; } > $R/wiki/status/livestatus_run.txt 2>&1 || true
# 12-18 08:10 オーナー指示「まずは 90 チェーンの全取引を取得して」：流し見の係（読むだけ）を入れて動かし続け、コードが変われば入れ直す
stopped qd-tx-skim.service || cmp -s $R/live/qd-tx-skim.service /etc/systemd/system/qd-tx-skim.service || { cp $R/live/qd-tx-skim.service /etc/systemd/system/; systemctl daemon-reload; systemctl enable qd-tx-skim >/dev/null 2>&1; systemctl restart qd-tx-skim; }
stopped qd-tx-skim.service || systemctl is-active -q qd-tx-skim || systemctl enable --now qd-tx-skim >/dev/null 2>&1
TS=$(date -d "$(systemctl show -p ActiveEnterTimestamp --value qd-tx-skim)" +%s 2>/dev/null || echo 0)
stopped qd-tx-skim.service || { [ "$(stat -c %Y $R/tools/tx_skim.py)" -gt "$TS" ] && systemctl restart qd-tx-skim; }
[ -f $R/data/tx_skim_export.json ] && cp $R/data/tx_skim_export.json $R/wiki/status/tx_skim.json
journalctl -u qd-tx-skim -n 3 --no-pager > $R/wiki/status/tx_skim.txt 2>&1 || true
# 12-18 オーナー指示「DefiLlama の EVM のプロトコルを 1 チェーンずつ全部見る。すべて RPC で確かめる」：tools/llama_survey.py（読むだけ・research レーン）。
# 1 回 25 件・最大約 9 分なので、同期を止めないよう別のユニットで動かす（qd-sync は oneshot で、& の子は終わるときに止められるため systemd-run）。
# 同じ名前のユニットが動いていれば systemd-run が断る＝二重に動かない。結果は次の同期で wiki status/llama_survey/ に写す。
mkdir -p $R/data/llama_survey && chown ubuntu:ubuntu $R/data/llama_survey
[ $SLOT = 0 ] || stopped qd-llama-survey.service || systemctl is-active -q qd-llama-survey || systemd-run --quiet --collect --unit=qd-llama-survey --uid=ubuntu \
  -p RuntimeMaxSec=900 -p WorkingDirectory=$R /home/ubuntu/qd/bin/python $R/tools/llama_survey.py $R >/dev/null 2>&1 || true
if [ -f $R/data/llama_survey/index.json ]; then
  mkdir -p $R/wiki/status/llama_survey
  for f in $R/data/llama_survey/*.json; do [ "$(basename $f)" = state.json ] || cp $f $R/wiki/status/llama_survey/; done
  journalctl -u qd-llama-survey -n 5 --no-pager > $R/wiki/status/llama_survey/last_run.txt 2>&1 || true
  chown -R ubuntu:ubuntu $R/wiki/status/llama_survey
fi
# 12-18 オーナー指示「AWS のサーバーが RPC で取ってください」：クラウドの役が requests/rpc/<id>.json に書いた依頼に、
# 中継の research レーンで答える（読むだけの method だけ・id ごとに 1 回）。答えは同じ同期で wiki status/rpc_answers/ へ。
mkdir -p $R/data/rpc_answers && chown ubuntu:ubuntu $R/data/rpc_answers
# 12-18 16:10 オーナー指示「1 回あたり数千件処理できるように」：1 回 40,000 呼び出し・13 分まで・16 本並べて読むので、
# 同期を止めないよう llama_survey と同じく別のユニットで動かす（動いていれば二重に起動しない）。答えは次の同期で写す。
systemctl is-active -q qd-rpc-requests || systemd-run --quiet --collect --unit=qd-rpc-requests --uid=ubuntu \
  -p RuntimeMaxSec=840 -p WorkingDirectory=$R /home/ubuntu/qd/bin/python $R/tools/rpc_requests.py $R >/dev/null 2>&1 || true
# 12-22 オーナー指示「常に自分の確認している範囲が狭い可能性を探すように」：1 時間に 1 回、見ている範囲を測る（読むだけ・別のユニット・低い優先度）
# 12-24 11:20 meta（P201）：名前を qd-coverage → qd-coverage-view に。同じ名前の deploy/qd-coverage.service（網羅調査、09:08 に追加）が下の cp で置かれ、
# systemd-run が起動できず、09:06 から測定が止まっていた。失敗も見えるように、起動の結果を coverage_run.txt に出す
if [ -z "$(find $R/data/coverage.json -mmin -50 2>/dev/null)" ]; then
  stopped qd-coverage-view.service || systemctl is-active -q qd-coverage-view || systemd-run --quiet --collect --unit=qd-coverage-view --uid=ubuntu -p RuntimeMaxSec=420 -p MemoryMax=400M -p CPUWeight=30 \
    -p WorkingDirectory=$R /home/ubuntu/qd/bin/python $R/tools/coverage.py $R >$R/data/coverage_start.txt 2>&1 || true
fi
for f in coverage.json coverage.md; do [ -f $R/data/$f ] && cp -u $R/data/$f $R/wiki/status/$f && chown ubuntu:ubuntu $R/wiki/status/$f; done
{ cat $R/data/coverage_start.txt 2>/dev/null; journalctl -u qd-coverage-view -n 5 --no-pager; } > $R/wiki/status/coverage_run.txt 2>&1 || true
journalctl -u qd-rpc-requests -n 3 --no-pager > $R/data/rpc_answers/last_run.txt 2>&1 || true
mkdir -p $R/wiki/status/rpc_answers
for f in $R/data/rpc_answers/*.json $R/data/rpc_answers/last_run.txt; do
  [ -f "$f" ] && [ "$(basename $f)" != state.json ] && cp -u "$f" $R/wiki/status/rpc_answers/
done
chown -R ubuntu:ubuntu $R/wiki/status/rpc_answers
# 12-17 01:30 オーナー指示「リアルタイムで通知して」：通知の係（読むだけ）を入れて動かし続ける。コードか通知先が変われば入れ直す
cmp -s $R/live/qd-notify.service /etc/systemd/system/qd-notify.service || { cp $R/live/qd-notify.service /etc/systemd/system/; systemctl daemon-reload; systemctl enable qd-notify >/dev/null 2>&1; systemctl restart qd-notify; }
systemctl is-active -q qd-notify || systemctl enable --now qd-notify >/dev/null 2>&1
NT=$(date -d "$(systemctl show -p ActiveEnterTimestamp --value qd-notify)" +%s 2>/dev/null || echo 0)
for f in $R/tools/notify_live.py /etc/quantdesk/notify.env; do [ -f $f ] && [ "$(stat -c %Y $f)" -gt "$NT" ] && { systemctl restart qd-notify; break; }; done
timeout 60 $U /home/ubuntu/qd/bin/python $R/tools/pnl_watch.py $R > $R/wiki/status/pnl_watch.txt 2>&1 || true   # 12-17 01:30 本番の損益の見張り（読むだけ）
timeout 60 $U /home/ubuntu/qd/bin/python $R/tools/live_health.py $R > $R/wiki/status/live_health.txt 2>&1 || true   # 12-17 01:25 本番の健康診断（読むだけ）
[ -f $R/runner/scoreboard.json ] && cp $R/runner/scoreboard.json $R/wiki/status/runner.scoreboard.json
[ -f $R/bots/u_event_ledger/export.json ] && cp $R/bots/u_event_ledger/export.json $R/wiki/status/event_ledger.json   # 12-18 04:20 イベントの台帳（契約ごとの集計）
# 12-18 15:45 オーナー指示「すべて記録してくださいね wiki に」：全取引の流し見で見つけた当たりを 1 件残らず（日付ごと）、読んだブロックの範囲（scan-）も
if [ -d $R/bots/u_scout_tx_earners/hits ]; then
  mkdir -p $R/wiki/status/scout_tx_hits
  cp -u $R/bots/u_scout_tx_earners/hits/*.jsonl $R/wiki/status/scout_tx_hits/ 2>/dev/null || true
  chown -R ubuntu:ubuntu $R/wiki/status/scout_tx_hits
fi
[ -f $R/runner/scoreboard_ds.json ] && cp $R/runner/scoreboard_ds.json $R/wiki/status/runner_ds.scoreboard.json
# 12-24 07:00 meta（P186）：本番の単位を動かす qd-runner-fast の警報・段・動かし始めるまでの時間（上の表の同じ欄は qd-runner-ds の分で、いつも 0）
[ -f $R/runner/scoreboard_fast.json ] && jq -c '{updated, units, active, alert, tiers, start_ms, heads, cpu_sample, no_env, group, locks, held, waiting, serving, own_error}' $R/runner/scoreboard_fast.json > $R/wiki/status/runner_fast.json 2>/dev/null || true
[ -f $R/runner/scoreboard_fast2.json ] && jq -c '{updated, units, active, alert, tiers, start_ms, heads, cpu_sample, no_env, group, locks, held, waiting, serving, own_error}' $R/runner/scoreboard_fast2.json > $R/wiki/status/runner_fast2.json 2>/dev/null || true   # 12-25：組 2
[ -f $R/agents_ds/builder_log.jsonl ] && tail -n 50 $R/agents_ds/builder_log.jsonl > $R/wiki/status/deepseek_builder.tail.jsonl
[ -f $R/agents_cx/builder_log.jsonl ] && tail -n 50 $R/agents_cx/builder_log.jsonl > $R/wiki/status/codex_builder.tail.jsonl
[ -f $R/agents_local/labels.json ] && cp $R/agents_local/labels.json $R/wiki/status/unit_labels.json || { [ -f $R/agents_local/labels_seed.json ] && cp $R/agents_local/labels_seed.json $R/wiki/status/unit_labels.json; }
[ -f $R/agents_gpt/judge_log.jsonl ] && tail -n 30 $R/agents_gpt/judge_log.jsonl > $R/wiki/status/codex_judge.tail.jsonl
# 12-16 06:30 Opus：機会カードの作り手の記録と、wiki の要約（STATUS.md・市場の表・機会カード・歩留まり）。agents/context.md
[ -f $R/agents/cardfill_log.jsonl ] && tail -n 50 $R/agents/cardfill_log.jsonl > $R/wiki/status/cardfill.tail.jsonl
# 12-16 06:40：無料 AI（OpenRouter）の作り手の診断。timer・service の状態、直近のログ、run_builder.sh が残した止まった理由（鍵の値は含まない）
[ -f $R/agents_free/run_log.jsonl ] && tail -n 40 $R/agents_free/run_log.jsonl > $R/wiki/status/free_builder.tail.jsonl
[ -f $R/agents_fable/run_log.jsonl ] && tail -n 40 $R/agents_fable/run_log.jsonl > $R/wiki/status/fable_builder.tail.jsonl
# 12-24：稼ぎ手（API。agents_fable/run_earner.sh）の記録。PC の見張り（qd-fable-api-watch）が読む
[ -f $R/agents_fable/earner_log.jsonl ] && tail -n 40 $R/agents_fable/earner_log.jsonl > $R/wiki/status/fable_earner.tail.jsonl
# 12-24 オーナー指示「情報を全てこっちに連携」：稼ぎ手（API）の引き継ぎ（最後の報告・出せなかったコミット・コミット前の作業）。PC の稼ぎ手が読む
if [ -f $R/agents_fable/handover/summary.md ]; then
  rm -rf $R/wiki/status/fable_earner_handover; mkdir -p $R/wiki/status/fable_earner_handover
  for f in summary.md work.patch held.mbox; do [ -f $R/agents_fable/handover/$f ] && cp $R/agents_fable/handover/$f $R/wiki/status/fable_earner_handover/; done
  chown -R ubuntu:ubuntu $R/wiki/status/fable_earner_handover
fi
{ date '+%F %T'; systemctl status qd-fable-builder.timer qd-free-builder.timer qd-free-builder.service --no-pager 2>&1 | head -40
  echo "--- journal"; journalctl -u qd-free-builder.service --since -2h --no-pager 2>&1 | tail -n 40; } > $R/wiki/status/free_builder_diag.txt
# 12-16 23:10：Codex（Astra）の作り手の診断（22:31 から記録が止まった切り分け）。timer・service・ロック・休みのファイル・journal
{ date '+%F %T'; systemctl status qd-cx-builder.timer qd-cx-builder.service --no-pager 2>&1 | head -30
  echo "--- cooldown"; cat $R/agents_cx/.usage_cooldown 2>/dev/null; echo; ls -la /tmp/qd-cx-builder.lock /tmp/qd-cardfill.lock 2>&1
  echo "--- procs"; pgrep -af "agents_cx/builder.py|codex exec" | head
  echo "--- journal"; journalctl -u qd-cx-builder.service --since -2h --no-pager 2>&1 | tail -n 40; } > $R/wiki/status/cx_builder_diag.txt
# 12-16 22:40 オーナー決定 A：AI（Astra など）が作った本番用 bot（bots/*/live/）を関門で調べてデプロイし、依頼を送る係を動かす（live/ai_live.py）。
# /etc/quantdesk/AUTO_RELEASE（オーナー）がある間だけ。無ければ送る係を止める。
mark "記録を写した"
lock      # 鍵を待っている間に 23:50 を過ぎることがあるので、休み（hold）は鍵を取った後に確かめる
hold
if [ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ]; then
  $U /home/ubuntu/qd/bin/python -c "import solcx" 2>/dev/null || timeout 300 $U /home/ubuntu/qd/bin/pip install -q py-solc-x rlp eth-keys >/dev/null 2>&1
  timeout 600 $U env $(grep '^KMS_KEY_ID=' /etc/quantdesk/liq_flash_l2.env) AWS_REGION=us-east-1 /home/ubuntu/qd/bin/python $R/live/ai_live.py deploy > $R/wiki/status/ai_live_deploy.txt 2>&1 || true
  cmp -s $R/live/qd-ai-exec.service /etc/systemd/system/qd-ai-exec.service || { cp $R/live/qd-ai-exec.service /etc/systemd/system/; systemctl daemon-reload; }
  systemctl is-active -q qd-ai-exec || systemctl enable --now qd-ai-exec
else
  systemctl is-active -q qd-ai-exec && systemctl disable --now qd-ai-exec
fi
# 12-16 19:22 オーナー指示：本番への自動展開（liq_flash_l2 の市場に契約をデプロイして再起動）。
# オーナーが /etc/quantdesk/AUTO_RELEASE を作るまで何もしない。limits.yaml・入金・停止スイッチはオーナーのまま（live/auto_release.py）
mark "契約のデプロイ（ai_live）"
hold
stopped qd-live-liq-flash-l2.service || timeout 900 /home/ubuntu/qd/bin/python $R/live/auto_release.py $R > $R/wiki/status/auto_release.txt 2>&1 || true
# 12-17 15:06 オーナー指示：承認ファイル /etc/quantdesk/live-approved/morpho_hold_base.json を置いて qd-live-morpho-hold-base を 1 回だけ起動する
# （live/start_request.json。値は live/requests/morpho_hold_base.md と同じ。起動前に live/gate.py の関門を通る）。
# AUTO_RELEASE があり停止スイッチが無いときだけ。止める一覧（deploy/stopped.txt）にある間は起動しない（12-31）。同じ id は二度と行わない（/var/lib/quantdesk/start_done_<id>）。結果は wiki status/live_start.txt。
if [ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ] && [ -f $R/live/start_request.json ] && ! stopped qd-live-morpho-hold-base.service; then
  ST_ID=$(/home/ubuntu/qd/bin/python -c "import json;print(json.load(open('$R/live/start_request.json'))['id'])" 2>/dev/null)
  mkdir -p /var/lib/quantdesk /etc/quantdesk/live-approved
  if [ -n "$ST_ID" ] && [ ! -f /var/lib/quantdesk/start_done_$ST_ID ] && [ -f $R/live/bots/morpho_hold_base/qd-live-morpho-hold-base.service ]; then
    touch /var/lib/quantdesk/start_done_$ST_ID
    { echo "id=$ST_ID at=$(date -u +%FT%TZ)"
      /home/ubuntu/qd/bin/python -c "import json;print(json.dumps(json.load(open('$R/live/start_request.json'))['approval']))" > /etc/quantdesk/live-approved/morpho_hold_base.json
      chown root:root /etc/quantdesk/live-approved/morpho_hold_base.json; chmod 644 /etc/quantdesk/live-approved/morpho_hold_base.json
      cp $R/live/bots/morpho_hold_base/qd-live-morpho-hold-base.service /etc/systemd/system/ && systemctl daemon-reload
      systemctl enable --now qd-live-morpho-hold-base; sleep 5; systemctl is-active qd-live-morpho-hold-base
      journalctl -u qd-live-morpho-hold-base -n 5 --no-pager; } > $R/wiki/status/live_start.txt 2>&1
  fi
fi
# 2026-12-30：止めてある本番 bot を、オーナーが自分で動かすスイッチ（live/owner_start.json。GitHub の画面から作ったものだけ効く。AI は作らない）。
# AUTO_RELEASE があり停止スイッチが無いときだけ。承認ファイル（オーナーが作ったもの）と上限は変えない。起動前に live/gate.py の関門を通る。
# 名前ごと・id ごとに、動き出すまで毎回試し、動いたら印を残してもう起動しない（後で止まっても、ここでは起こさない）。
# スイッチが切れて下で止めたとき、印も消す（同じ id で作り直せば、また動く）。
# いまの状態・効いていない理由・起動の結果は wiki status/owner_start.txt。
if [ -f $R/live/owner_start.json ]; then
  OS_ID=""; [ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ] && OS_ID=$($OWN id 2>/dev/null)
  for n in $([ -n "$OS_ID" ] && $OWN start 2>/dev/null | grep '^qd-live-'); do
    M=$S/owner_start_$OS_ID.$n; [ -f $M.ok ] && continue
    f=$(ls $R/live/bots/*/$n 2>/dev/null | head -1)
    { echo "--- $n（id=$OS_ID $(JST)）"
      if [ -n "$f" ]; then
        cp $f /etc/systemd/system/ && systemctl daemon-reload; systemctl enable --now $n; sleep 5
        systemctl is-active -q $n && touch $M.ok; echo "$n $(systemctl is-active $n)"; journalctl -u $n -n 8 --no-pager
      else echo "$n：ファイルが無い"; fi; } > $M.log 2>&1
  done
fi
{ $OWN show 2>&1; [ -f /etc/quantdesk/AUTO_RELEASE ] || echo "AUTO_RELEASE が無いので起動しない"; [ -f /etc/quantdesk/KILL ] && echo "停止スイッチがあるので起動しない"
  cat $S/owner_start_*.log; } > $R/wiki/status/owner_start.txt 2>/dev/null
# 12-17 00:26 オーナー指示：live/bridge_request.json の依頼を 1 回だけ実行する
# （KMS のアドレスの Base の ETH → 同じアドレスの Arbitrum・Polygon。relay_bridge.py の守り付き）。AUTO_RELEASE があり停止スイッチが無いときだけ。
# 12-23 オーナー許可「はい、分配機能を直してください」：moves の "from" に arbitrum と書けば、Arbitrum の ETH から送る（書かなければ今までどおり Base）。
# 同じ id は二度と実行しない（/var/lib/quantdesk/bridge_done_<id>）。結果は wiki status/relay_bridge.txt。
if [ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ] && [ -f $R/live/bridge_request.json ]; then
  BR_ID=$(/home/ubuntu/qd/bin/python -c "import json;print(json.load(open('$R/live/bridge_request.json'))['id'])" 2>/dev/null)
  mkdir -p /var/lib/quantdesk
  # 12-20 meta（P104）：読めない依頼を黙って捨てない。読めないときは理由を wiki に残す（実行はしない）
  if [ -z "$BR_ID" ]; then
    { echo "at=$(date -u +%FT%TZ) live/bridge_request.json が読めない（実行していない）"
      /home/ubuntu/qd/bin/python -c "import json;json.load(open('$R/live/bridge_request.json'))['id']" 2>&1 | tail -1; } > $R/wiki/status/relay_bridge_error.txt 2>&1
  else
    rm -f $R/wiki/status/relay_bridge_error.txt
  fi
  if [ -n "$BR_ID" ] && [ ! -f /var/lib/quantdesk/bridge_done_$BR_ID ]; then
    touch /var/lib/quantdesk/bridge_done_$BR_ID
    { echo "id=$BR_ID at=$(date -u +%FT%TZ)"
      /home/ubuntu/qd/bin/python -c "import json;[print(m['chain'],m['amount_eth'],m.get('from') or 'base') for m in json.load(open('$R/live/bridge_request.json'))['moves']]" |
      while read CH AM FR; do
        echo "--- $FR -> $CH $AM"
        ( cd $R/live/bots/liq_flash_l2 && $U env $(grep '^KMS_KEY_ID=' /etc/quantdesk/liq_flash_l2.env) AWS_REGION=us-east-1 \
            timeout 300 /home/ubuntu/qd/bin/python relay_bridge.py "$CH" --from "$FR" --amount-eth "$AM" --send </dev/null ) 2>&1 || true
        sleep 10
      done; } > $R/wiki/status/relay_bridge.txt 2>&1
  fi
fi
# 12-16 14:10 Opus：稼ぎ手のノート書きを作り手（LLM）から切り離す（作り手が止まると 13 時間止まっていた）
# 12-23 meta（P140）：同期が 3 分になり、同じ約 500 人の移動合計を書き直すコミットが 1 時間 4 → 8 回に増えた。15 分の回だけにする
mark "清算の契約（auto_release）・起動と移動の依頼"
[ $SLOT = 0 ] || timeout 300 $U /home/ubuntu/qd/bin/python $R/tools/harvest_earners.py $R > $R/wiki/status/harvest_earners.txt 2>&1 || true
unlock
timeout 300 $U /home/ubuntu/qd/bin/python $R/tools/wiki_digest.py $R > $R/wiki/status/wiki_digest.txt 2>&1 || true
# DeepSeek の単位を動かす権限の無い利用者 qdbot（AWS の認証情報＝インスタンスメタデータに届かない）
id qdbot >/dev/null 2>&1 || { useradd -r -M -s /usr/sbin/nologin qdbot && usermod -aG ubuntu qdbot; }
iptables -C OUTPUT -m owner --uid-owner qdbot -d 169.254.169.254 -j REJECT 2>/dev/null || iptables -I OUTPUT -m owner --uid-owner qdbot -d 169.254.169.254 -j REJECT
ip6tables -C OUTPUT -m owner --uid-owner qdbot -d fd00:ec2::254 -j REJECT 2>/dev/null || ip6tables -I OUTPUT -m owner --uid-owner qdbot -d fd00:ec2::254 -j REJECT 2>/dev/null
# ChatGPT 判定役（Codex CLI）のログイン情報の置き場。qdbot だけが読み書きできる（agents_gpt/judge.py）
mkdir -p /var/lib/qd-codex/work && chown -R qdbot:qdbot /var/lib/qd-codex && chmod 700 /var/lib/qd-codex
chmod -R g+rwX $R/bots $R/runner 2>/dev/null; chmod g+rx /home/ubuntu
# 中継の統計（提供元ごとの回数・失敗・平均の遅さ、呼び出し元ごとの回数）
curl -s -m 10 http://127.0.0.1:8545/ > $R/wiki/status/relay_stats.json 2>/dev/null || true
# 12-22 オーナー「RPC が頻繁に詰まってるので定期的に対策するように」：15 分ごとの点検。結果は wiki status/relay_health.json
chown ubuntu:ubuntu $R/wiki/status/relay_stats.json 2>/dev/null
[ $SLOT = 0 ] || timeout 60 $U /home/ubuntu/qd/bin/python $R/tools/relay_doctor.py $R > $R/wiki/status/relay_doctor.txt 2>&1 || true
{
  echo "更新: $(JST)"
  for s in $(systemctl list-units 'qd-*' --no-legend --plain | awk '{print $1}'); do echo "$s $(systemctl is-active $s)"; done
  free -m | head -2
  # サービスごとのメモリ（MB）：どれが重いかを改善ループが判断できるように
  for s in $(systemctl list-units 'qd-*' --state=active --no-legend --plain | awk '{print $1}'); do
    m=$(systemctl show -p MemoryCurrent --value $s 2>/dev/null)
    [[ "$m" =~ ^[0-9]+$ ]] && echo "mem $s $((m/1048576))MB"
  done
  # 12-20 23:15 meta（P124）：CPU が足りないのか中継の GIL なのかを分けるため、loadavg と service ごとの CPU 秒（累計）・起動時刻
  echo "loadavg $(cat /proc/loadavg 2>/dev/null) nproc $(nproc 2>/dev/null)"
  # 12-22 オーナー指示「抜本的に速度を」：2 vCPU で loadavg 8 超。本番 bot・中継・送る係を CPU の取り合いで先に通す（空いているときは誰も遅くならない）。
  # set-property は動いたまま効き、再起動しない。起動も停止もしない。研究 notes/proposals/2026-12-20-cpu-priority-live.md の 1
  for s in $(systemctl list-units --type=service --state=active --plain --no-legend 'qd-*' | awk '{print $1}'); do
    case "$s" in
      qd-live-*|qd-relay.service|qd-ai-exec.service) w=1000 ;;
      qd-runner-fast2.service|qd-runner-fast.service) w=500 ;;      # 12-23：本番に契約がある単位だけの runner。本番 bot・中継の次に優先
      qd-runner.service|qd-tx-skim.service) w=10 ;;   # 12-23：調査用。混む時間と重なっていた 2 つを一番後ろに
      qd-runner*|qd-llama-survey.service|qd-bot-*|qd-*-builder.service|qd-gpt-judge.service|qd-ledger.service|qd-local-label.service|qd-rpc-requests.service) w=30 ;;
      *) continue ;;
    esac
    [ "$(systemctl show -p CPUWeight --value $s 2>/dev/null)" = "$w" ] || systemctl set-property $s CPUWeight=$w 2>&1 | head -1
    echo "weight $s $(systemctl show -p CPUWeight --value $s 2>/dev/null)"
  done
  for s in $(systemctl list-units 'qd-*' --state=active --no-legend --plain | awk '{print $1}'); do
    c=$(systemctl show -p CPUUsageNSec --value $s 2>/dev/null)
    [[ "$c" =~ ^[0-9]+$ ]] && echo "cpu $s $((c/1000000000))s since $(systemctl show -p ActiveEnterTimestamp --value $s 2>/dev/null)"
  done
  # 12-23：CPU の待ち（pressure）と、機械の側に取られた時間（steal。/proc/stat の 8 番目）
  echo "cpu_pressure $(head -1 /proc/pressure/cpu 2>/dev/null)"
  echo "proc_stat $(head -1 /proc/stat 2>/dev/null)"
  # 12-24（notes/2026-12-24-0300-load-cause.md）：loadavg 20〜30 の内訳を分けるための計測だけ（読むだけ。止める・変える操作は無い）。
  #   I/O とメモリの待ち、サービスごとの「CPU を待った時間」とスレッドの数、ディスクの読み書き、スワップ・ページの出し入れ、走れる状態のスレッドの持ち主
  echo "io_pressure $(head -1 /proc/pressure/io 2>/dev/null)"
  echo "mem_pressure $(head -1 /proc/pressure/memory 2>/dev/null)"
  echo "vmstat $(grep -E '^(pgmajfault|pswpin|pswpout|pgscan_direct|oom_kill) ' /proc/vmstat 2>/dev/null | tr '\n' ' ')"
  echo "swap $(awk '/SwapTotal|SwapFree/ {printf "%s%s ", $1, $2}' /proc/meminfo 2>/dev/null)"
  echo "ctxt $(awk '/^ctxt|^processes|^procs_running|^procs_blocked/ {printf "%s=%s ", $1, $2}' /proc/stat 2>/dev/null)"
  awk '$3 ~ /^(nvme[0-9]+n[0-9]+|xvd[a-z]+|sd[a-z]+)$/ {print "disk " $3 " reads=" $4 " read_sectors=" $6 " writes=" $8 " write_sectors=" $10 " io_ms=" $13}' /proc/diskstats 2>/dev/null
  for s in $(systemctl list-units 'qd-*' --type=service --state=active --no-legend --plain | awk '{print $1}'); do
    g=/sys/fs/cgroup/system.slice/$s
    [ -d $g ] || continue
    echo "cg $s threads=$(cat $g/pids.current 2>/dev/null) cpu_wait_usec=$(awk '/^some/ {sub("total=","",$5); print $5}' $g/cpu.pressure 2>/dev/null) io_wait_usec=$(awk '/^some/ {sub("total=","",$5); print $5}' $g/io.pressure 2>/dev/null) $(awk '{for(i=2;i<=NF;i++) if ($i ~ /^(rbytes|wbytes)=/) {split($i,a,"="); t[a[1]]+=a[2]}} END {printf "rbytes=%d wbytes=%d", t["rbytes"], t["wbytes"]}' $g/io.stat 2>/dev/null)"
  done
  # 走れる状態（R）のスレッドを、その瞬間に持っているプログラム（上位 8）。loadavg の中身
  ps -eLo stat=,comm= 2>/dev/null | awk '$1 ~ /^R/ {n[$2]++} END {for (k in n) print n[k], k}' | sort -rn | head -8 | sed 's/^/runnable /'
  echo "bots_running $(systemctl list-units 'qd-bot-*' --state=active --no-legend --plain | wc -l)"
  journalctl -u 'qd-bot-*' --since -15min -p warning --no-pager | tail -n 30
  # 中継と同期自身の様子（中継が activating のままなら再起動を繰り返している）
  echo "relay: $(systemctl show qd-relay -p ActiveState -p SubState -p NRestarts -p ExecMainStatus --value | tr '\n' ' ')"
  journalctl -u qd-relay --since -15min --no-pager | tail -n 15
  # 05:55：本番・試し打ちの起動コマンド（ラッパーを通っているか）。鍵の値は出ない
  for s in qd-bot-liq-flash-dryrun qd-live-liq-flash-l2; do echo "exec $s: $(systemctl show -p ExecStart --value $s 2>/dev/null | grep -o 'path=[^ ;]*' | head -1)"; done
  echo "enabled_bots: $(systemctl list-unit-files 'qd-bot-*' 'qd-runner*' --state=enabled --no-legend | awk '{print $1}' | tr '\n' ' ')"
  journalctl -u qd-sync --since -15min --no-pager | grep -E 'enabled|skip|restarted|stopped|rror' | tail -n 15
} > $R/wiki/status/services.txt
chown -R ubuntu:ubuntu $R/wiki/status $R/wiki/notes
mark "まとめと計測"
cd $R/wiki && $U git add status notes >/dev/null && $U git commit -qm "status: $(JST)" >/dev/null 2>&1; $U git push -q origin HEAD:wiki 2>/dev/null
mark "wiki へ送った"

cd $R
lock      # ふだんは deploy/qd-pull.sh が先に取り込んでいて、ここでは何も変わらない（あの係が止まっているときの道）
hold
OLD=$($U git rev-parse HEAD)
$U git fetch -q origin main || exit 0
NEW=$($U git rev-parse origin/main)
CHANGED=""
if [ "$OLD" != "$NEW" ]; then
  touch $S/sync_again
  $U git reset -q --hard origin/main
  read_stopped
  CHANGED=$($U git diff --name-only $OLD $NEW)
  # 取り込みで増えた bots/ds_* に qdbot（グループ）が state.json を書けるように、取り込み直後にも権限を付ける
  chmod -R g+rwX $R/bots $R/runner 2>/dev/null
  echo "$CHANGED" | grep -q '^deploy/' && { cp deploy/*.service deploy/*.timer /etc/systemd/system/ 2>/dev/null; systemctl daemon-reload; }
  echo "$CHANGED" | grep -q '^deploy/qd-sync.timer' && systemctl restart qd-sync.timer
  echo "$CHANGED" | grep -qE '^live/(ai_live|feed_burst|early|moon_timed|comet_wait)\.py' && systemctl is-active -q qd-ai-exec && systemctl restart qd-ai-exec   # 12-16 22:40
fi
# 12-15 22:00：作り手（Codex・無料 AI）の timer を確実に入れる。21:45 の services.txt に qd-free-builder.timer が無かった（一度も有効化されていない）。
# 中身が /etc と違うか、有効でなければ、service と timer を置き直して有効化・再起動する。結果は wiki status/builder_install.txt に残す。
for t in qd-fable-builder qd-free-builder qd-cx-builder qd-fable-earner; do
  stopped $t.timer && continue
  # 12-16 06:30：06:06 のオーナーの確認で qd-free-builder.timer は「enabled だが inactive (dead)・Trigger n/a」＝一度も start されていなかった。
  # enabled だけ見ていたので直さなかった。動いていない（is-active でない）ときも入れ直す。
  if ! systemctl is-enabled -q $t.timer 2>/dev/null || ! systemctl is-active -q $t.timer 2>/dev/null \
     || ! cmp -s $R/deploy/$t.timer /etc/systemd/system/$t.timer \
     || ! cmp -s $R/deploy/$t.service /etc/systemd/system/$t.service; then
    { date '+%F %T'; cp $R/deploy/$t.service $R/deploy/$t.timer /etc/systemd/system/ && systemctl daemon-reload \
        && systemctl enable $t.timer && systemctl restart $t.timer && echo "installed $t.timer"; systemctl status $t.timer --no-pager 2>&1 | head -5; } \
      >> $R/wiki/status/builder_install.txt 2>&1
  fi
done
# 12-15 19:20 Opus：手元 PC の LLM（Tailscale）の url をオーナーが config/local_llm.yaml に書いたら、ラベル付けの timer を有効にする
# 12-15 20:25：中身が変わったら置き直す（仕事を途切れなく振る worker に替えた）
if ! stopped qd-local-label.timer && grep -q '^url: *"\?http' $R/config/local_llm.yaml 2>/dev/null; then
  if ! systemctl is-enabled -q qd-local-label.timer 2>/dev/null || ! cmp -s $R/deploy/qd-local-label.service /etc/systemd/system/qd-local-label.service \
     || ! cmp -s $R/deploy/qd-local-label.timer /etc/systemd/system/qd-local-label.timer; then
    cp $R/deploy/qd-local-label.* /etc/systemd/system/ && systemctl daemon-reload && systemctl enable qd-local-label.timer \
      && systemctl restart qd-local-label.timer && echo "installed qd-local-label (worker)"
  fi
fi
for f in failure_tags earner_kinds worker_last; do [ -f $R/agents_local/$f.json ] && cp $R/agents_local/$f.json $R/wiki/status/local_llm_$f.json; done
# 12-15 05:55 Opus（P24 の 3 回目）：repo の deploy/qd-bot-*.service と /etc/systemd/system の中身が違えば、置き直して再起動する。
# liq_flash_l2 の dryrun が run_dryrun.sh（鍵の取り込み）に変わったはずなのに、stats が no_key:unset（＝ラッパーを通っていない）のままだった
for f in deploy/qd-bot-*.service; do
  n=$(basename $f)
  if ! cmp -s $f /etc/systemd/system/$n; then
    cp $f /etc/systemd/system/ && systemctl daemon-reload
    systemctl is-active -q $n && { systemctl restart $n; echo "restarted $n (unit changed)"; }
  fi
done
# コードが変わった bot を再起動する。取り込みの差分に加えて「bot のディレクトリの最終コミットが、サービスの起動より新しい」
# 場合も再起動する（途中で失敗した周回があっても、次の周回で必ず追いつく）
started_at() {  # サービスの起動時刻（epoch 秒）。動いていなければ空
  local t; t=$(systemctl show -p ActiveEnterTimestamp --value "$1")
  [ -n "$t" ] && [ "$t" != "n/a" ] && date -d "$t" +%s 2>/dev/null
}
hold
# 12-17 01:24 オーナー指示「再起動もあなたがやるようにして」：本番 bot（qd-live-*）と送る係（qd-ai-exec）も、
# AUTO_RELEASE があり停止スイッチが無いときだけ、コードが起動より新しければ入れ直す（本番 bot は起動前に live/gate.py の関門を通る）。
if [ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ]; then
  for s in $(systemctl list-units 'qd-live-*' --state=active --no-legend --plain | awk '{print $1}'); do
    dir=$(systemctl show -p WorkingDirectory --value $s | sed "s#^$R/##")
    [ -n "$dir" ] || continue
    # 12-17 02:15：コミットの時刻ではなく、サーバーにファイルが届いた時刻（更新日時）で比べる（コミットの直後に起動していると見逃していた）
    # 12-23 12:40：上限の表（live/limits.yaml）も見る。bot は起動の時にだけ読むので、12:18 に変えた上限が 12:37 になっても効いていなかった（下げた時も効かない）
    ct=$(cd $R && $U git ls-files -z -- "$dir" live/limits.yaml | xargs -0 -r stat -c %Y 2>/dev/null | sort -n | tail -1); ct=${ct:-0}   # git が管理するファイルだけ（bot が書く stats などは数えない）
    st=$(started_at $s); st=${st:-$ct}
    [ "$ct" -gt "$st" ] && { systemctl restart $s; echo "restarted $s (code newer)"; }
  done
  ct=$(stat -c %Y $R/live/ai_live.py $R/live/feed_burst.py $R/live/early.py $R/live/moon_timed.py $R/live/comet_wait.py 2>/dev/null | sort -n | tail -1); ct=${ct:-0}      # 12-23：時刻合わせの部品も見る
  st=$(started_at qd-ai-exec); st=${st:-$ct}
  systemctl is-active -q qd-ai-exec && [ "$ct" -gt "$st" ] && { systemctl restart qd-ai-exec; echo "restarted qd-ai-exec (code newer)"; }
fi
for s in $(systemctl list-units 'qd-bot-*' --state=active --no-legend --plain | awk '{print $1}'); do
  dir=$(systemctl show -p WorkingDirectory --value $s | sed "s#^$R/##")
  [ -n "$dir" ] || continue
  ct=$($U git log -1 --format=%ct -- "$dir" 2>/dev/null); ct=${ct:-0}
  st=$(started_at $s); st=${st:-$ct}
  if echo "$CHANGED" | grep -q "^$dir/\|^deploy/$s" || [ "$ct" -gt "$st" ]; then systemctl restart $s; echo "restarted $s"; fi
done
ct=$($U git log -1 --format=%ct -- runner 2>/dev/null); ct=${ct:-0}
# 12-26：コミットの時刻だけだと、コミットの後・取り込みの前に起動した runner が古いコードのまま残る（02:03:38 のコミット・02:03:48 の起動で、
# 止めたはずの試算 197 単位が 80 分動き続けた）。runner.py がここに置かれた時刻の新しい方で比べる
mt=$(stat -c %Y runner/runner.py 2>/dev/null); [ "${mt:-0}" -gt "$ct" ] && ct=$mt
st=$(started_at qd-runner); st=${st:-$ct}
if echo "$CHANGED" | grep -q '^runner/\|^deploy/qd-runner.service' || [ "$ct" -gt "$st" ]; then
  systemctl is-active -q qd-runner && { systemctl restart qd-runner; echo "restarted qd-runner"; }
fi
# 16:35：AI が作った単位の runner（qd-runner-ds）も、runner/ か自分の設定が変わったら再起動する（並列数・メモリ上限の変更を反映）
# 12-19 Opus（P79 の続き）：qd-runner と同じく「コードが起動より新しければ再起動」の保険を足す。前は CHANGED に runner/ が入った回だけで、
# その回を逃すと古い runner が動き続けた（12-18 の runner の直しが 18 時間効かず、古い依頼が送る係に残り続けた）
st=$(started_at qd-runner-ds); st=${st:-$ct}
if echo "$CHANGED" | grep -q '^runner/\|^deploy/qd-runner-ds.service' || [ "$ct" -gt "$st" ]; then
  systemctl is-active -q qd-runner-ds && { systemctl restart qd-runner-ds; echo "restarted qd-runner-ds"; }
fi
# 12-23：本番の単位だけの runner も同じ
st=$(started_at qd-runner-fast); st=${st:-$ct}
if echo "$CHANGED" | grep -q '^runner/\|^deploy/qd-runner-fast.service' || [ "$ct" -gt "$st" ]; then
  systemctl is-active -q qd-runner-fast && { systemctl restart qd-runner-fast; echo "restarted qd-runner-fast"; }
fi
# 12-25：本番の単位の 2 つ目の組（runner/fast_split.json）。二重に動かないことは runner.py の単位ごとのロックが守る
st=$(started_at qd-runner-fast2); st=${st:-$ct}
if echo "$CHANGED" | grep -q '^runner/\|^deploy/qd-runner-fast2.service' || [ "$ct" -gt "$st" ]; then
  systemctl is-active -q qd-runner-fast2 && { systemctl restart qd-runner-fast2; echo "restarted qd-runner-fast2"; }
fi
unlock
mark "取り込みと入れ直し"
# 止める bot：deploy/stopped.txt に書かれたサービスを停止・無効化する（成績の悪い bot、runner の単位に移した bot）。
# 有効化より先に行い、空いたメモリで次の有効化ができるようにする。
if [ -f deploy/stopped.txt ]; then
  for n in $STOPPED; do
    rm -f $S/owner_start_*.$n.*
    if systemctl is-enabled -q $n 2>/dev/null || systemctl is-active -q $n 2>/dev/null; then
      systemctl disable --now $n && echo "stopped $n"
    fi
  done
  sleep 5
fi
# 新しい paper bot のサービスは自動で有効化する（メモリが足りない時は見送り、status に記録）。
# runner を先に判定する（1プロセスで多数の単位を動かすので、メモリが少ない時ほど先に通したい）
for f in deploy/qd-runner.service deploy/qd-runner-ds.service deploy/qd-runner-fast.service deploy/qd-runner-fast2.service deploy/qd-ds-builder.timer deploy/qd-free-builder.timer deploy/qd-gpt-judge.timer deploy/qd-cx-builder.timer deploy/qd-bot-*.service; do
  [ -f "$f" ] || continue
  n=$(basename $f)
  # 上の cp で /etc/systemd/system にはもう置かれているので、ファイルの有無ではなく有効化済みかで判定する
  # 12-16 06:30：enabled でも動いていなければ起動する（qd-free-builder.timer が enabled・inactive のまま放置されていた）
  systemctl is-enabled -q $n 2>/dev/null && systemctl is-active -q $n 2>/dev/null && continue
  # 17:20：止めたサービス（deploy/stopped.txt）は有効化しない（16:45・17:00 に止めた直後また有効化していた）
  stopped $n && continue
  avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  if [ "${avail:-0}" -lt 150 ]; then echo "skip $n: MemAvailable ${avail}MB"; continue; fi
  cp $f /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now $n && echo "enabled $n"
  sleep 20   # 起動した bot のメモリが MemAvailable に反映されてから次を判定する（一度に全部起動して足りなくなるのを防ぐ）
done
# 公開ノードの一覧（chainlist）を1日1回、またはツールが変わったときに作り直す
PUB=$R/config/public_rpcs.json
if [ ! -f $PUB ] || [ -f $R/config/rpc_rebuild ] || [ $R/tools/build_public_rpcs.py -nt $PUB ] || [ -n "$(find $PUB -mmin +1440 2>/dev/null)" ]; then
  $U /home/ubuntu/qd/bin/python $R/tools/build_public_rpcs.py 150 > $R/wiki/status/public_rpcs_build.txt 2>&1 && cp $PUB $R/wiki/status/public_rpcs.json
  rm -f $R/config/rpc_rebuild
  chown ubuntu:ubuntu $R/wiki/status/public_rpcs_build.txt $R/wiki/status/public_rpcs.json 2>/dev/null
  CHANGED="$CHANGED
config/agentdesk.yaml"
fi
# 100チェーン化：候補一覧か確認ツールが変わった（または未生成）なら、確認して config/chains.json を作り直す
if [ ! -f $R/config/chains.json ] || [ $R/tools/verify_chains.py -nt $R/config/chains.json ] || [ $R/config/chains_candidates.txt -nt $R/config/chains.json ]; then
  $U bash $R/tools/verify_chains.sh > $R/wiki/status/chains_verify.txt 2>&1 && cp $R/config/chains.json $R/wiki/status/chains.json
  chown ubuntu:ubuntu $R/wiki/status/chains_verify.txt $R/wiki/status/chains.json 2>/dev/null
  CHANGED="$CHANGED
config/agentdesk.yaml"
fi
# 12-22：中継の「まだ入っていない取引」の受け取り（pending_feed.py）に使う。無ければ入れる（無くても中継は動く）
$U /home/ubuntu/qd/bin/python -c "import websockets.sync.client" 2>/dev/null || timeout 120 $U /home/ubuntu/qd/bin/pip install -q "websockets>=12" >/dev/null 2>&1
ct=$($U git log -1 --format=%ct -- quantdesk/agentdesk/rpc_relay.py quantdesk/agentdesk/pending_feed.py config/agentdesk.yaml start_relay.sh 2>/dev/null); ct=${ct:-0}   # 12-18：起動スクリプトの変更でも再起動
lock
hold
st=$(started_at qd-relay); st=${st:-$ct}
if echo "$CHANGED" | grep -q '^quantdesk/agentdesk/rpc_relay.py\|^quantdesk/agentdesk/pending_feed.py\|^config/agentdesk.yaml' || [ "$ct" -gt "$st" ]; then
  systemctl restart qd-relay; echo "restarted qd-relay"
fi
unlock
chmod -R g+rwX $R/bots $R/runner 2>/dev/null   # 取り込んだ新しい単位のフォルダも qdbot が書けるように
mark "終わり"
exit 0
