# mantle 0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d（scout: ds_scout_getlogs_fallback、2026-12-26 03:09 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：17 回、推定利益 -0.1862 ドル、平均ガス代 0.074096 ドル
- 速さ勝負：unknown
- 証拠の取引：0x6feba0eae88fa45885a768d6802bde2306dede0b9095f7d200f95868b483b891, 0x303ac2495f4337590e2f043e6efe18fbfb0200d54f5743f7569253f45f83465e
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
