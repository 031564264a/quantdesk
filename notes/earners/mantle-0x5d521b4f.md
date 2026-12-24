# mantle 0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88（scout: ds_scout_getlogs_fallback、2026-12-24 17:23 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：3 回、推定利益 0.0818 ドル、平均ガス代 0.030565 ドル
- 速さ勝負：unknown
- 証拠の取引：0x9a958409ce9011558456fb9ba0a0e7bd24a09f27fab2993f4506df49bb0fde63, 0x26859cc5bff6168f559de05539698a01f4b500154cbc7b36bd1de6ddc8ea354e, 0x67d49dfb424588b7b3c95a8be96139d88bd398156dfe05c983ec90f289e17351
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
