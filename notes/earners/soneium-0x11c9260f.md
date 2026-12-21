# soneium 0x11c9260f2419f6179f69e07cbdb140e1f1916f67（scout: ds_scout_dex_swap_newchains、2026-12-22 07:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 4 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.560505 ドル、平均ガス代 0.008652 ドル
- 速さ勝負：unknown
- 証拠の取引：0x34e8dcb5b3d1c484e0843b52197a0a45d4ec866dc8820864579696252d8b4cd9, 0x0b8081867045bd9402a46eaaf840d296a7dc722056a2d75bb4bd6821bcf1723e
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
