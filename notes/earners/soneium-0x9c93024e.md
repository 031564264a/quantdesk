# soneium 0x9c93024e1dc88d7557075cba3f408c3a8a83e675（scout: ds_scout_dex_swap_newchains、2026-12-21 07:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：4 回、推定利益 0.004885 ドル、平均ガス代 0.006424 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0cfaf6008bdd4d1335bcef33f546fbb206ffc526ec27ff9598bad64931dc12e6, 0xa2af28660e676297dbb3345d6ed0532ae01d92204e25b1faa6e087a56456f328
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
