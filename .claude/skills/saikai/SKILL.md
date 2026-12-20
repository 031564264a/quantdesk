---
name: saikai
description: 「上限いってたから止まってた作業を全て動かして」をするときに使う（オーナーが /saikai と打つ）。使用量の上限で止まった定期の作業（qd-*）と、途中で止まった自分の作業を調べて動かし直す。
---

# /saikai：上限で止まった作業を全て動かし直す

オーナーの「上限いってたから止まってた作業を全て動かして」と同じ意味（12-20 オーナー指示で短いコマンドにした）。
確認で止まらずに最後までやる。お金・鍵・limits.yaml・承認ファイル・停止スイッチの決まり（CLAUDE.md の 1）はそのまま。

## 手順
1. 時刻と手元を確かめる：`date`、`git status --short`、`git pull --rebase origin main`、`git log -6`。
2. 定期の作業を一覧する：`mcp__scheduled-tasks__list_scheduled_tasks`（ToolSearch で読み込む）。
   いまの作業：qd-builder・qd-scout（10 分ごと）、qd-researcher・qd-wiki-organizer・qd-meta・qd-paper-judge・qd-live-ops（毎時）。
3. それぞれの最後の回を見る：`mcp__scheduled-tasks__list_task_runs`（limit 3）。
   次のどれかなら「止まっていた」とみなす：最後の回が上限・エラーで終わった／予定の間隔の 2 倍より長く回っていない／止まった（disabled）まま。
4. 止まっていた作業は `mcp__scheduled-tasks__run_scheduled_task` で今すぐ 1 回動かす。disabled なら `update_scheduled_task` で enabled に戻す（中身の指示は変えない）。
   10 分ごとの作業が自分で回り始めているなら、重ねて動かさない。
5. この会話で途中だった自分の作業（push 待ち・サーバーでの確認待ち・途中の修正）があれば、それも最後まで済ませる。
6. 結果を短く報告する：作業ごとに「動いていた／動かし直した／動かせなかった（理由）」の表。動かし直した回の結果は、終わっていれば中身も 1 行で。

## やらないこと
- 定期の作業の指示（プロンプト）や間隔を勝手に変えない。消さない。
- 上限が残っていないとき（動かし直しがまた上限で止まる）は、何度も動かさずに「いつ上限が戻るか」を報告する。
