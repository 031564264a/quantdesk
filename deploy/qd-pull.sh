#!/bin/bash
# 15 秒ごと（root、qd-pull.timer）：main が進んでいたら、すぐ取り込み、コードが変わったサービスだけをその場で入れ直す。
# 12-31 オーナー指示「サーバーの15分の同期を待つんじゃなくてすぐ再起動して同期して確かめるようにしてすべてのことをね」
# - 前：qd-sync（3 分ごと）が、長い処理（記録・デプロイ・健康診断）の一番最後に取り込んでいた。push から入れ直しまで約 2〜4 分、重い回は 15 分。
# - デプロイ・記録・新しいサービスの有効化と停止は、取り込みのすぐ後に qd-sync を起こして行わせる（中身と守りは今までどおり）。
# - 守りは qd-sync と同じ：AUTO_RELEASE が無い・停止スイッチがあるときは本番 bot と送る係を入れ直さない。vlCVX を動かしている週の木曜 00:00 UTC の前だけ休む。
#   新しく起動はしない（動いているものの入れ直しだけ。本番 bot は起動前に live/gate.py の関門を通る）。
# - この係が壊れても qd-sync が 3 分ごとに取り込む。qd-sync が壊れてもこの係が取り込む（どちらかが動いていれば、直しを届けられる）。
# - 結果は $S/pull.json。tools/live_now.py が今の状態を足して 1 分ごとのデータ（sync）に出し、手元では tools/after_push.py が確かめる。
set -u
R=/home/ubuntu/quantdesk
S=/var/lib/quantdesk
E=/etc/quantdesk
U="sudo -u ubuntu"
URL=https://github.com/031564264a/quantdesk.git      # 公開の読み取り（鍵は使わない）

busy() { case "$(systemctl show -p ActiveState --value "$1")" in active|activating|reloading) return 0 ;; *) return 1 ;; esac; }
changed() { grep -qE "^($1)\$" <<< "$CHANGED"; }
# vlCVX（木曜 00:00 UTC ちょうど）を動かしている週だけ、その直前に入れ直さないよう休む（qd-sync の rest と同じ）。前は RAIN のために毎日 21 分休んでいた
quiet() {
  [[ "$(date -u +%u%H%M)" =~ ^(3234.|3235.|40000)$ ]] || return 1
  local on; on=$(sed 's/#.*//' $R/live/only_units.txt 2>/dev/null | tr -d ' \t\r' | grep .)
  [ -z "$on" ] || grep -qx fb_keeper_vlcvx_kick_eth <<< "$on"
}
workdir() { systemctl show -p WorkingDirectory --value "$1" | sed "s#^$R/##"; }

# 動いているサービス $1 が読んでいるファイル（変わったら入れ直す）。空なら入れ直さない
files_of() {
  case "$1" in
    qd-relay.service) echo 'quantdesk/agentdesk/(rpc_relay|pending_feed)\.py|config/agentdesk\.yaml|start_relay\.sh' ;;
    qd-ai-exec.service) [ "$LIVE" = 1 ] && echo 'live/(ai_live|feed_burst|early|moon_timed|comet_wait)\.py' ;;
    qd-live-*.service) [ "$LIVE" = 1 ] && echo "$(workdir "$1")/.*|live/limits\.yaml" ;;
    qd-bot-*.service) echo "$(workdir "$1")/.*|deploy/$1" ;;
    qd-runner*.service) echo "runner/.*|deploy/$1" ;;
    qd-notify.service) echo 'tools/notify_live\.py' ;;
    qd-tx-skim.service) echo 'tools/tx_skim\.py' ;;
  esac
}

# 取り込んで入れ直す。0：取り込んだ・もう同じ、1：今回はできなかった（次の回にまた試す）
take() {
  local old new t0 s p units names=()
  exec 9> $S/code.lock
  flock -w 600 9 || return 1      # qd-sync がデプロイ・契約の入れ替え・ノートのコミットをしている間は待つ
  quiet && return 1
  old=$($U git rev-parse HEAD) || return 1
  [ "$old" = "$1" ] && return 0
  timeout 60 $U git fetch -q origin main || return 1
  new=$($U git rev-parse origin/main) || return 1
  [ "$old" = "$new" ] && return 0
  $U git merge-base --is-ancestor "$old" "$new" || return 1      # まだ送っていないコミットがある：消さずに qd-sync に任せる
  t0=$(date +%s)
  $U git reset -q --hard "$new" || return 1
  echo 2 > $S/sync_again
  touch $S/pulled                 # runner はこれを見て、変わった単位をすぐ読み直す（前は最長 60 秒）
  chmod -R g+rwX $R/bots $R/runner 2>/dev/null
  CHANGED=$($U git diff --name-only "$old" "$new")
  if changed 'deploy/[^/]+\.(service|timer)'; then cp deploy/*.service deploy/*.timer /etc/systemd/system/; systemctl daemon-reload; fi
  for s in qd-pull.timer qd-sync.timer; do changed "deploy/$s" && systemctl restart $s; done
  LIVE=0; [ -f $E/AUTO_RELEASE ] && [ ! -f $E/KILL ] && LIVE=1
  for s in $(systemctl list-units 'qd-*' --type=service --state=active --no-legend --plain | awk '{print $1}'); do
    p=$(files_of "$s"); [ -n "$p" ] && changed "$p" || continue
    awk -v n="$s" '$1 == n && !/owner_start/ {f = 1} END {exit !f}' deploy/stopped.txt && continue      # 止める一覧に入った：入れ直さない（すぐ後の qd-sync が止める）
    names+=("$s")
  done
  [ ${#names[@]} -gt 0 ] && timeout 300 systemctl restart "${names[@]}"
  p=""; for s in ${names[@]+"${names[@]}"}; do p="$p${p:+, }\"$s\""; done
  units=$(sed -nE 's#^bots/([A-Za-z0-9_]+)/unit\.py$#"\1"#p' <<< "$CHANGED" | sort -u | head -40 | paste -sd, -)
  printf '{"head": "%s", "from": "%s", "pulled": %s, "restarted_at": %s, "restarted": [%s], "units": [%s]}\n' "$new" "$old" "$t0" "$(date +%s)" "$p" "$units" > $S/pull.json.tmp \
    && chmod 644 $S/pull.json.tmp && mv $S/pull.json.tmp $S/pull.json
  echo "took in ${new:0:10} restarted: ${names[*]:-none}"
}

main() {
  local new
  quiet && return 0
  mkdir -p $S; cd $R || return 1
  new=$(timeout 10 git ls-remote $URL refs/heads/main 2>/dev/null | cut -f1)
  [ ${#new} = 40 ] || { echo "ls-remote: 公開の口で読めない"; new=$(timeout 10 $U git ls-remote origin refs/heads/main 2>/dev/null | cut -f1); }      # 回数で断られたとき
  if [ ${#new} = 40 ] && [ "$new" != "$(cat $S/pull_seen 2>/dev/null)" ]; then
    take "$new" && echo "$new" > $S/pull_seen
    flock -u 9 2>/dev/null; exec 9>&-      # 鍵を離す
  fi
  # デプロイ・記録：取り込みのすぐ後に全部の回を 1 回（もう 1 回は 3 分ごとの qd-sync が、落ち着いた後の成績を書く）
  [ "$(cat $S/sync_again 2>/dev/null)" = 2 ] && ! busy qd-sync.service && systemctl start --no-block qd-sync.service
  # 取り込んだ版を外から見えるように：1 分ごとのデータが取り込みより古ければ、いま書かせる
  [ $S/pull.json -nt $R/livestatus/live_now.json ] && ! busy qd-livestatus.service && systemctl start --no-block qd-livestatus.service
  return 0
}

main; exit $?      # 全部を読み終えてから動く（途中でこのファイルが新しくなっても、いまの回は変わらない）
