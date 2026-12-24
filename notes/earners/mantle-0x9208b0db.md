# mantle 0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d（scout: ds_scout_getlogs_fallback、2026-12-25 04:52 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：20 回、推定利益 -0.6026 ドル、平均ガス代 0.124781 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8e2d1b9e7d66e21620761797548903449628d6a3a9bd73a27e5bdf3b10b5b8d8, 0xab45277055ef510af24c2fc405ff888982670a6988c10b174bbb5ecf91b08589
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
