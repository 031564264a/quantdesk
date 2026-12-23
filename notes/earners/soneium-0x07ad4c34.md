# soneium 0x07ad4c34e39cf37af0a82fb2eb40f3a7b3713b9a（scout: ds_scout_dex_swap_newchains、2026-12-23 10:05 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.096326 ドル、平均ガス代 0.004128 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1924a99a76076d27584828d8ca07e66586c6aff023eaf7a8c1dfd91ac92ec2ef
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
