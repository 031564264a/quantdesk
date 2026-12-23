# mantle 0x45f738ff1a525fac9933307ae7eb8648d5893433（scout: ds_scout_getlogs_fallback、2026-12-23 14:34 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：20 回、推定利益 -0.5613 ドル、平均ガス代 0.123373 ドル
- 速さ勝負：unknown
- 証拠の取引：0x75527244d26f9262eb00493c7f4ce40557c9d29c2256ab930707f8290e41d58c
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
