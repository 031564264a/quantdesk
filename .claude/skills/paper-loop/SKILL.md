---
name: paper-loop
description: quantdesk の paper 改善ループ（成績の判定 → 原因の特定 → 修正 → 新しい単位の追加 → 記録）を1回行うときに使う。
---

# paper 改善ループ（1回分）

0. （12-16 06:30 から）読む順番は `agents/context.md`：まず wiki `status/STATUS.md`（3,000 字）→ `status/calibration.json` → `status/markets.md`・`status/cards.json` → 必要な単位の stats だけ。notes/ を全部読まない。
1. 読む：`CLAUDE.md`、`agents/process.md`（いまの進め方）、`agents/objective.md`（日付つきの節は当時の記録）、`agents/failure_codes.md`、`notes/problems.md`（open・fixing だけ）。
2. 状態を見る：`git fetch --depth 1 origin +refs/heads/wiki:refs/remotes/origin/wiki`（wiki は強制更新されるので + を付ける）→ `status/services.txt`、上の要約、必要な stats。
3. 判定：bot ごとではなく、まず型×チェーン（calibration.json の groups）で見る。`stop_candidate`（調べた回数 200 以上で機会 0）は型ごと止める（DISABLED に数字）。
   昇格は `positive_verified`（同じ取引の eth_call がプラス）だけで判断する。`positive`（推定）は昇格に使わない。
   歩留まり（funnel）の判断が「paper が緩すぎる」なら、推定だけ出す単位を直すか止める。「本番の着地が少ない」なら、送る直前の試算と実際の差（ガス・競争）を調べる。
4. 直す（最大2件）：原因を数字で特定してから直す。同じ問題の直しが 2 回続けて数字を動かさなければ、3 回目は手を変える（型ごと止める・探索側を直す・オーナーに上げる）。
5. 増やす（12-16 から）：見込みの票が通ったものだけ。無ければ増やさずに終えてよい（12-31）。新しい単位を 0 から書かない。`status/cards.json` の needs_template・blocked のカードを見て、
   (a) 型（agents/templates/code/registry.json）に足りない欄・チェックを足す、(b) 新しい型を作る（既存の本番用 bot を設定で選べるようにする）、
   (c) 市場の表の対象を広げる（u_liq_missed の SOURCES に add-market の手順で市場を足す）。カードを型に当てはめるのは作り手（agents/cardfill.py）。
5b. 清算市場を足す（最大5つ、2026-12-14 07:41 オーナー指示、`agents/objective.md` 末尾。12-31 オーナー決定から、見込みの票が通った市場だけ。常駐の清算 bot の市場の票は `live/prospects/<市場>.json`。確かめ方は `python tools/prospect.py live/prospects/<市場>.json`）。番地の確かめ方は `.claude/skills/add-market`。無ければ足さない。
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
