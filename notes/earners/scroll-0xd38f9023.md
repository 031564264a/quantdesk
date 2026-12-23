# scroll 0xd38f902382b1734c5c4efe78cd6cf9889d6f4e1e（scout: ds_scout_dex_swap_newchains、2026-12-23 18:34 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.056937 ドル、平均ガス代 4.2e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x15053a6ba5afa5c3282b849cad5b3de7ffc31aeed9450f052d146900869ab122, 0xe0802fe44ef1faf054eb05009dd31a1e6caadf496655688eff7e1f4b3ee587a2, 0xee18369af8af54d1f88dd1c56af0befb0c1fa7a6a08d34f8c2dffb56ad675c1b
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
