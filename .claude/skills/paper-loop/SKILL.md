---
name: paper-loop
description: quantdesk の paper 改善ループ（成績の判定 → 原因の特定 → 修正 → 新しい単位の追加 → 記録）を1回行うときに使う。
---

# paper 改善ループ（1回分）

1. 読む：`CLAUDE.md`、`agents/objective.md`（末尾ほど新しい方針）、`runner/README.md`、`notes/` の直近。
2. 状態を見る：`git fetch origin wiki:refs/remotes/origin/wiki` → `status/services.txt`（メモリ・稼働 bot）、`status/<bot>.stats.json`、`status/runner.scoreboard.json`、`status/deepseek_judge.json`（DeepSeek の判定）。
3. 判定：bot ごとに「見込みあり／機会待ち／問題あり」。DeepSeek の判定と食い違うときは、理由を notes に書く（多数決にしない）。
4. 直す（最大2件）：原因を数字で特定してから直す。推定が過大な疑い（担保が使えない、流動性がない）は、オンチェーンで実際の値を取って確かめる。
5. 増やす：新しい単位を runner の形で追加する。うち1つ以上は清算以外の手法。実際に稼いでいる主体を確かめてから作る。別プロセスの bot は増やさない（サーバーのメモリ）。
5b. 清算市場を足す（最大5つ、2026-12-14 07:41 オーナー指示、`agents/objective.md` 末尾）：`.claude/skills/add-market` の手順で確かめてから。足した数と清算市場の数（前→後）を notes に。
6. 本番の候補が `.claude/skills/live-release` の「1. 候補の条件」をすべて満たしたら、その手順の 2〜5 に進む。
7. 検証：`python -m pytest -q`、新しいファイルは `python -m py_compile`。main に push（force push しない）。
8. 記録：`notes/YYYY-MM-DD-HHMM-<topic>.md` に「仮説・測定・結論」。
9. 報告：オーナーに日本語で5〜8行。

## 5c. 本番候補の試し打ちを確かめる（2026-12-14 19:55 追加）
- wiki `status/live_liq_flash_l2.stats_dryrun.json` と `.dryrun.tail.jsonl` を見る。`sim_positive` が 1 以上、または `net_usd_worst > 0` の行があれば、
  `live/requests/liq_flash_l2.md` の「証拠」にチェーン・ブロック・借り手・試算の純益を書き、「状態」を「1A を満たした」に直して push し、オーナーに知らせる（6〜9 はオーナー）。
- `sim_revert` が多く `last_revert` に同じ理由が続くとき（state override を断る提供元、MustNotLeaveDust など）は原因を直す。

## 5d. 型スキルの試験（ノミぽよの記事、2026-12-14 19:58 開始、期限 2026-12-15 20:00 JST）
- 毎時：manifest に `template:` がある単位を型ごとに数え、その単位の成績（推定純益プラスの機会）と、見つけた稼ぎ手の u_earner_verify の判定を見る。壊れている単位は直す。
- 期限の後の最初の回：型ごとに「plausible の稼ぎ手 0 かつ プラスの機会 0」なら、その型を agents/templates/stopped/ に移し、その型の単位すべてに DISABLED（理由と数字）を置く。
  残った型・止めた型と数字を notes/<日時>-template-trial.md に「仮説・測定・結論」で書き、オーナーに報告する。全部だめなら型の試験そのものをやめる。
