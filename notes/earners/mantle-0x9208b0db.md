# mantle 0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d（scout: ds_scout_getlogs_fallback、2026-12-24 17:23 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：16 回、推定利益 0.1021 ドル、平均ガス代 0.162561 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8305ac4c6e7c6e9b52600e4c3cab7d4eed427a04e13a8e45120ee0d8f27098ed, 0x19bd6624846fae31f502e7eb217ed5b637f9a33f75149d3f0b203602e815bd4b
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
