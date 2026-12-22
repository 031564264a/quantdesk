# soneium 0xc13ccf23e4e4709e41fc468a8c7e353c69bf94ef（scout: ds_scout_dex_swap_newchains、2026-12-23 03:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 1 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：6 回、推定利益 3793.677613 ドル、平均ガス代 0.00296 ドル
- 速さ勝負：unknown
- 証拠の取引：0x195abf1593d55bda529ec1dd13132095f591801679f1bb908a2520bd618c445b, 0x3cf7c91f4aeb2726bc23527df1418a51cbd201da38bba066cafd6003ea8a98c3, 0x249836ddb5e30d0564e40ebf374992bce4e9db2fc9f85e8109cdc4c610a35367
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
