# soneium 0x9c93024e1dc88d7557075cba3f408c3a8a83e675（scout: ds_scout_dex_swap_newchains、2026-12-24 17:52 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 3 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.002342 ドル、平均ガス代 0.010658 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8586471b94e1974f1f5c884c2931f8446204c65952fce7817219d12ca8af89bd
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
