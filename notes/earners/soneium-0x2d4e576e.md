# soneium 0x2d4e576e367b301447f9c03626ebb54b7d08978a（scout: ds_scout_dex_swap_newchains、2026-12-21 19:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 4 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.664879 ドル、平均ガス代 0.009011 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4e1f01fadff8e2c22e0d5d33de78c6ccb211f271f6cd1336931a56708b4a6951, 0x64922ae4d93f836ddab245e13be9fa7d7801cf7fc948040b438d8075fdaf231c, 0x7b270f70256c67cd477fe4b83a353c8a475bfde527202f9fe56e47a0153a908f
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
