# 稼ぎ手（API）から PC の稼ぎ手への引き継ぎ（12-24 10:50）

オーナー指示：「もうすぐ api 切れるから情報を全てこっちに連携するようにして」「pc の方の稼ぎ手に引き継いで作業をするようにしてください」「キリのいいところで切り替えお願いします」。

## 前（何が PC に届いていなかったか）
- main に出るのはコミットだけ。API が切れた時点の **コミット前の作業** は、30 分後の試し直しの始め（`reset --hard`・`clean`）で消えていた。
- main とぶつかって出せなかったコミットは、サーバーの `/var/lib/qd-earner/held/` にだけ残り、PC から見えなかった。
- 最後の報告は、記録に末尾 200 字しか残らなかった。
- API の役の名札（`notes/claims/*--earner-fable-api.txt`）は、PC の側を 90 分止めていた。

## 後
- `agents_fable/run_earner.sh`：回の終わりに `handover`。`agents_fable/handover/` に summary.md（終わり方・最後の報告 6,000 字まで・held の題名・git status・API の名札）、work.patch（コミット前の作業。出してよい場所だけ・40 万バイトまで）、held.mbox（出せなかったコミット）を書く。切れた後の空の回では書き換えない。
- `deploy/qd-sync.sh`：それを wiki の `status/fable_earner_handover/` に写す。
- `.claude/agents/earner.md`「API の稼ぎ手から引き継ぐ」：PC の Fable の稼ぎ手が、API が切れていれば残りを取り込み（読んでから・出してよい場所だけ）、相手の名札を引き取り、「次にやること」から続ける。同じ引き継ぎは 2 回しない（`qd-roles\handover-done.txt`）。
- `agents_fable/earner_prompt.md`：API の役は作りかけをこまめにコミットし、`notes/fb/handover-earner-fable-api.md` に今と次を書く。
- 切り替え：`agents_fable/EARNER_PAUSE` を置いた（10:50）。走っている回（10:03 開始）は最後まで行い、次の起動で残りを出して引き継ぎを書き、記録に paused を残す。PC の見張り（qd-fable-api-watch、20 分ごと）は paused を「動いていない」と読むので qd-builder-fable を戻す。API を再開するときはこのファイルを消す。

## 測定
- 仮のリポジトリで `handover` を動かした：summary.md・work.patch（bots/fb_x・notes の 3 ファイル。live/ のファイルは入らない）・held.mbox ができ、切れた後の 2 回目では work.patch が書き換わらないことを見た。
- テスト：tests/test_fable_earner_1224.py・test_sync_load_measure_1224.py 17 件が通る（前 15 件）。
- サーバーでの実際の 1 回目（wiki に `status/fable_earner_handover/summary.md` が出ること）は、この push の後でないと確かめられない。未確認。
