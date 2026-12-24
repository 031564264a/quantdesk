# soneium 0xc13ccf23e4e4709e41fc468a8c7e353c69bf94ef（scout: ds_scout_dex_swap_newchains、2026-12-24 22:52 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 1 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：6 回、推定利益 4204.069475 ドル、平均ガス代 0.003157 ドル
- 速さ勝負：unknown
- 証拠の取引：0x5718c14ed2008e5983310f39f03e7037b08c38a81d943253d970da243f26f956, 0xb5dbfad6f4d61b113d453782341d116bf2c2a821ea439ce1f5726e95e6a7fac2
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
