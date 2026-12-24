# mantle 0xa06b75d95832993fbf962dfcbbe028b6712293a5（scout: ds_scout_getlogs_fallback、2026-12-24 22:37 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：1 回、推定利益 -0.0157 ドル、平均ガス代 0.015733 ドル
- 速さ勝負：unknown
- 証拠の取引：0x9de6c63477bc69f4c4f5554b52849b7e0bf6dbea3f39fec5d7ea65d450f0b85d
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
