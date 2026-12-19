# 12-19 18:20 fb_liq_moonwell_base：1 回の時間の内訳を成績に出す（作り手 builder-pc。測るだけ・動きは変えていない）

- 仮説：30 秒おきの単位なのに 1 回 58〜93 秒かかっていて、清算できる借り手を見るのが 2〜3 回ぶん遅れている（race_cum は won 0・lost 55）。どこで掛かっているかが分かれば、そこだけ直せる。
- 測定（成績表 runner_ds.scoreboard、wiki 12-19 17:46・18:02 JST 版）：sec 93.35・58.67、budget_cut 1、借り手 819 人・清算できる 447〜450 人（440 人は飛ばし中）、cash_waiting 19、runs 5,633。内訳は成績に無い（未確認）。
- 変更：latest に sec_parts（markets・logs・accounts・cash_wait・candidates の秒）を足した。試算・依頼・飛ばし方は 1 行も変えていない。
- 次に見る数字：sec_parts のいちばん大きい項目。logs が大きければ市場 21 個を 10 個ずつ 3 回に分けて読む回数（新しい側 5＋古い側 4）を減らす、accounts なら健全な借り手を順番読みに、candidates なら同じ理由で取り消される借り手の飛ばし方を見直す。
- あわせて分かったこと：race_cum の unknown 249（知らなかった借り手の清算）は、上位の清算者が稼いでいない（0x04f504f3 は 1 件 −0.006 ドル＝notes/earners/2026-12-18-base-moonwell-constructor-liq.md、0x7094b06e は u_earner_verify で no_profit）。古い借り手をさかのぼって足しても純益は増えない見込みなので、さかのぼりは広げない。
