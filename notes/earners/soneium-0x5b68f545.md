# soneium 0x5b68f545836991354dd6408d28bde37584bc69eb（scout: ds_scout_dex_swap_newchains、2026-12-26 03:39 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 1 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 1.738736 ドル、平均ガス代 0.005593 ドル
- 速さ勝負：unknown
- 証拠の取引：0xadfe2c4ff074fcf2f7dfff47a76f48392e8c32a1cab4525fcf84c0c2308e25e2, 0x548a423a2a6a2564a865fb1b5d86fe4b5650535f0113bfa41e721e35da68bf8b
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
