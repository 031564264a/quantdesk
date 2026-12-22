# soneium 0x9c93024e1dc88d7557075cba3f408c3a8a83e675（scout: ds_scout_dex_swap_newchains、2026-12-22 13:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 3 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：5 回、推定利益 0.006704 ドル、平均ガス代 0.008639 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf46cfa711d5295045f7d977420a592fbc0d4ef7333274a08f20cc4b04e45e6c2, 0xa9e54ab0d72e92ad12dad954cc7773359db804ad9099fcd6f1489a8ca533edb7
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
