# scroll 0x8f314cf54cb3f402ead2d271bd5f703272267deb（scout: ds_scout_dex_swap_newchains、2026-12-24 13:07 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：4 回、推定利益 0.007762 ドル、平均ガス代 6.1e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xfb465369c50aea02aa1913d43fd66c621b05374c28f53f6d4fee922530ab6744
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
