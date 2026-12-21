# mantle 0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88（scout: ds_scout_getlogs_fallback、2026-12-21 11:00 JST 更新）

- 手口：Aave 系の清算（LiquidationCall）。狭い窓で観測した実測。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）
- 直近24時間：15 回、推定利益 -0.4601 ドル、平均ガス代 0.099158 ドル
- 速さ勝負：unknown
- 証拠の取引：0x55595681359c932167cdeae11ed5a8035dd873c57ca45c0c03d73d25f32a272f
- 出典：scout 単位 ds_scout_getlogs_fallback の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
