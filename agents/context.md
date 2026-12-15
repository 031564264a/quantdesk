# 文脈の設計（何を、いつ読むか）— 12-16 06:30 Opus（オーナー指示「毎ターン全量を読まない」）

前の問題：notes/ は 3,194 ファイル（うち稼ぎ手のノート 2,797）、問題の台帳は 60KB、作り手の材料は約 37,000 字を「先頭から何文字」で切っていた。
手元 LLM は文脈の上限（24,576 トークン）を超えて止まり、Codex は根拠が見つからずに見送りを続けた。

## 3 つの層
| 層 | いつ | 読むもの | 大きさ |
|---|---|---|---|
| 固定 | 毎回（作り手・判定役・改善ループ・チャット） | wiki `status/STATUS.md`（tools/wiki_digest.py が 15 分ごとに作る：決まりの要約・本番 bot・歩留まり・狙う市場・カードの数・作り手・未解決の問題 5 件） | 3,000 字以内 |
| 探索 | 市場・稼ぎ手を調べるとき | `status/markets.md`（市場の表）、対象の市場・プロトコルのページ 1 枚、その市場の「取れなかった記録」 | 1 対象ぶん |
| 実装 | カードを型に当てはめるとき | カード 1 枚（`status/cards.json`）、型の説明（`agents/templates/code/registry.json`）、target_file の今のキー | 約 5,000 字 |

- 選ぶのは「キー」（市場の id・チェーン・型の名前）で、文字数で切らない。
- 改善ループ（Opus）は STATUS.md → `status/calibration.json` → 必要な単位の stats の順に読む。全部の stats は読まない。
- チャットで続きを始めるときは、最新の `notes/handoff/` と STATUS.md だけを読む。

## wiki（notes/）の役割
- 日付ごとのメモではなく、対象ごとのページにする（市場×チェーン、型、本物と確かめた稼ぎ手）。各ページの 1 行目は結論。
- 稼ぎ手：`status/markets.json` の清算者と、u_earner_verify が plausible にしたものだけを見る。scout が自動で書いた notes/earners の大半（片側の入金・薄い取引）は根拠に使わない。
- 問題の台帳：`notes/problems.md` は open・fixing・verify だけ。閉じたものは `notes/problems_closed.md`。
- 「取れなかった記録」：カードの見送り・却下は `agents/cardfill_log.jsonl`（wiki `status/cardfill.tail.jsonl`）に理由つきで残り、同じカードは 2 回で blocked。
