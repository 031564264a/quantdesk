#!/usr/bin/env bash
# 12-24 オーナー指示「ANTHROPIC_API_KEY を登録した。上限になるまで稼ぎ手（モデルは fable）と全く同じ作業をさせて。その間 api じゃないほうの稼ぎ手（fable）は止めて」
# PC の稼ぎ手（Fable 5.2、.claude/agents/earner.md）と同じ仕事を、サーバーの Claude Code（Anthropic API）で続けて回す。
# - 稼ぎ手は権限の無い利用者 qdbot で動く（AWS・署名の鍵・本番の設定に届かない）。作業場所は /var/lib/qd-earner/quantdesk（qdbot の clone）。
# - API の鍵は稼ぎ手に渡さない：agents_fable/key_proxy.py（ubuntu）が 127.0.0.1 で受け、鍵を付けて渡す。稼ぎ手が持つのはこの回だけの合言葉。
# - 稼ぎ手は push できない：agents_fable/publish.py（ubuntu）が 2 分ごとにコミットを確かめ、bots/fb_*・notes/・requests/rpc/・tests/ だけを main に出す。
# - API が切れたら（残高・上限）記録に api_exhausted を残し、30 分休んでから試し直す。PC の見張り（qd-fable-api-watch）がこの記録を見て PC の稼ぎ手を戻す。
# 鍵の値は表示しない・ファイルに書かない。
umask 0002
cd "$(dirname "$0")/.."
R=$(pwd); W=/var/lib/qd-earner; P=/home/ubuntu/qd-earner-push; LOG=agents_fable/earner_log.jsonl; PY=/home/ubuntu/qd/bin/python
note() { printf '{"ts":%s,"at":"%s","stage":"%s","detail":%s}\n' "$(date +%s)" "$(TZ=Asia/Tokyo date '+%F %H:%M')" "$1" "$(printf '%s' "$2" | jq -Rs . 2>/dev/null || echo '""')" >> $LOG; }
exec 9>/tmp/qd-fable-earner.lock
flock -n 9 || exit 0
[ -f /etc/quantdesk/FABLE_EARNER_OFF ] && exit 0      # オーナーが止めたいときに置く
# 切れた・動かせなかった後は休む（毎分の起動で同じ失敗を重ねない）
LAST=$(tail -n 1 $LOG 2>/dev/null); LS=$(printf '%s' "$LAST" | jq -r '.stage // empty' 2>/dev/null); LT=$(printf '%s' "$LAST" | jq -r '.ts // 0' 2>/dev/null)
case "$LS" in api_exhausted|no_cli|no_workdir|no_key|no_secret|failed) [ $(( $(date +%s) - ${LT:-0} )) -lt 1800 ] && exit 0 ;; esac
SECRET=$(aws secretsmanager get-secret-value --secret-id quantdesk/rpc --region us-east-1 --query SecretString --output text 2>/dev/null)
[ -z "$SECRET" ] && { note no_secret "Secrets Manager の quantdesk/rpc を読めない"; exit 0; }
K=$(echo "$SECRET" | jq -r '.ANTHROPIC_API_KEY // empty'); M=$(echo "$SECRET" | jq -r '.FABLE_MODEL // empty')
unset SECRET
[ -z "$K" ] && { note no_key "ANTHROPIC_API_KEY が quantdesk/rpc に無い"; exit 0; }
# Claude Code（公式の CLI）。無ければ 1 回だけ入れる（qdbot から読める /opt/qd-claude）
CL=$(command -v claude 2>/dev/null); [ -z "$CL" ] && [ -x /opt/qd-claude/node_modules/.bin/claude ] && CL=/opt/qd-claude/node_modules/.bin/claude
if [ -z "$CL" ]; then
  sudo -n install -d -o ubuntu -g ubuntu -m 755 /opt/qd-claude 2>/dev/null
  OUT=$(cd /opt/qd-claude 2>&1 && npm install --no-audit --no-fund @anthropic-ai/claude-code 2>&1 | tail -n 3)
  [ -x /opt/qd-claude/node_modules/.bin/claude ] && CL=/opt/qd-claude/node_modules/.bin/claude
  [ -z "$CL" ] && { unset K; note no_cli "Claude Code を入れられない：node=$(command -v node) npm=$(command -v npm) $OUT"; exit 0; }
  note cli_installed "$($CL --version 2>&1 | head -n 1)"
fi
# 稼ぎ手の作業場所（qdbot）と、main に出す係の clone（ubuntu。認証は本体の clone と同じ設定を使う）
sudo -n install -d -o qdbot -g qdbot -m 755 $W 2>/dev/null
Q() { sudo -n -u qdbot env HOME=$W "$@"; }
[ -d $W/quantdesk/.git ] || Q git clone -q https://github.com/031564264a/quantdesk.git $W/quantdesk 2>/dev/null
if [ ! -d $P/.git ]; then
  git clone -q "$(git -C $R remote get-url origin)" $P 2>/dev/null
  H=$(git -C $R config credential.helper); [ -n "$H" ] && git -C $P config credential.helper "$H"
fi
[ -d $P/.git ] || { unset K; note no_workdir "main に出す係の clone を用意できない（$P）"; exit 0; }
HELD=$W/held      # main に出せなかったコミット。次の回の稼ぎ手が読んでやり直す（earner_prompt.md）
LASTOUT=
publish() {      # publish keep＝回の始めと終わり。出せなかった分を $HELD に残す（次の回の始めに作業場所を main に戻すので、残さないと消える）
  D=$(mktemp -d)
  Q git -C $W/quantdesk format-patch -q --stdout origin/main..HEAD 2>/dev/null > $D/all.mbox
  [ -s $D/all.mbox ] && git -C $P mailsplit -o$D $D/all.mbox >/dev/null 2>&1 && for f in $D/0*; do [ -f "$f" ] && mv "$f" "$f.patch"; done
  if ls $D/*.patch >/dev/null 2>&1; then
    OUT=$(flock $P.lock $PY agents_fable/publish.py $P $D 2>&1 | tail -n 1)      # 出す係を 2 つ同時に動かさない
    case "$OUT" in *'"result": "nothing"'*|"$LASTOUT") ;; *) note publish "$OUT" ;; esac      # 同じ失敗は 1 回だけ書く
    LASTOUT=$OUT
    if [ "$1" = keep ]; then
      Q mkdir -p $HELD
      # 結果が読めない（publish.py が落ちた）ときは全部残す
      if printf '%s' "$OUT" | jq -e .result >/dev/null 2>&1; then NAMES=$(printf '%s' "$OUT" | jq -r '.left[]?.file'); else NAMES=$(cd $D && ls *.patch); fi
      for f in $NAMES; do Q tee "$HELD/$(date +%s)-$f" < "$D/$f" >/dev/null; done
    fi
  fi
  rm -rf $D
}
[ -d $W/quantdesk/.git ] && publish keep      # 前の回が途中で切れて残った分
Q git -C $W/quantdesk fetch -q origin main 2>/dev/null && Q git -C $W/quantdesk checkout -q -B main origin/main && Q git -C $W/quantdesk reset -q --hard origin/main && Q git -C $W/quantdesk clean -qfd
[ "$(Q git -C $W/quantdesk rev-parse --abbrev-ref HEAD 2>/dev/null)" = main ] || { unset K; note no_workdir "qdbot の clone を用意できない（$W/quantdesk）"; exit 0; }
# 鍵の受け渡し係を起こす（この回だけの合言葉）
T=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n'); PF=$(mktemp)
QD_UP_KEY="$K" QD_TOKEN="$T" $PY agents_fable/key_proxy.py > "$PF" 2>/dev/null &
PX=$!
unset K
for i in $(seq 1 50); do [ -s "$PF" ] && break; sleep 0.1; done
PORT=$(head -n 1 "$PF"); rm -f "$PF"
[ -z "$PORT" ] && { kill $PX 2>/dev/null; note failed "鍵の受け渡し係が起きない"; exit 0; }
( while sleep 120; do publish; done ) &
LOOP=$!
trap 'kill $LOOP $PX 2>/dev/null' EXIT
note start "model=${M:-claude-fable-5-2} cli=$($CL --version 2>&1 | head -n 1)"
RES=$(mktemp)
( cd $W/quantdesk && Q env ANTHROPIC_BASE_URL=http://127.0.0.1:$PORT ANTHROPIC_API_KEY=$T DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 PYTHONUTF8=1 \
    timeout 3300 "$CL" -p --model "${M:-claude-fable-5-2}" --permission-mode acceptEdits \
    --allowedTools "Bash Read Edit Write Glob Grep Agent Task WebSearch TodoWrite" --output-format json < $R/agents_fable/earner_prompt.md ) > "$RES" 2>&1
RC=$?
kill $LOOP 2>/dev/null; wait $LOOP 2>/dev/null
publish keep
TXT=$(tail -c 1500 "$RES" | tr -d '\000')
# 12-24 meta（P193）：費用は出力の途中にあり、末尾 1,500 字だけを見ていたので記録に残らなかった（07:32 の回）。全体から取る
COST=$(tr -d '\000' < "$RES" | grep -oE '"(total_cost_usd|num_turns)": ?[0-9.eE+-]+' | sort -u | tr '\n' ' '); rm -f "$RES"
if printf '%s' "$TXT" | grep -qiE 'credit balance|usage limit|exceeded your|spend limit|rate_limit_error|authentication_error|invalid x-api-key'; then
  note api_exhausted "rc=$RC $(printf '%s' "$TXT" | tail -c 300)"
elif [ $RC -eq 0 ] || [ $RC -eq 124 ]; then
  note done "rc=$RC $COST $(printf '%s' "$TXT" | tail -c 200)"
else
  note failed "rc=$RC $(printf '%s' "$TXT" | tail -c 400)"
fi
