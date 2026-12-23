# linea 0xd5db77949a993e4c1864c843f5fccf2bdd8f4e0b（scout: ds_scout_dex_swap_newchains、2026-12-23 18:34 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 3 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.932251 ドル、平均ガス代 0.030454 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4b4da55e8c1b12744193224cf14d6b71b3d8ae2fdbb5def178400f5cf0393858, 0x1bed1c566369a3a018328c1724af2bebb041987c2a728957ed145fb340965769
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
