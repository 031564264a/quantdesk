# mantle 0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d（scout: ds_scout_getlogs_fallback、2026-12-24 22:37 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：1 回、推定利益 -0.0356 ドル、平均ガス代 0.035629 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0b67add0aa0337b1d9834448504946a7790dc8d558718b2b20569f69855edde5
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
