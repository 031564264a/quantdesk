# soneium 0xfde8b81e98d03a1861e43769cf96cafe825a3ce8（scout: ds_scout_dex_swap_newchains、2026-12-20 20:00 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.40922 ドル、平均ガス代 0.00666 ドル
- 速さ勝負：unknown
- 証拠の取引：0x65feaf5a139f94e800b68d66185e9f928b68b3709cfa7ed5c24e2e0ff218f082, 0x9e64f5cbb75442a45d9caa2cc4c76f60acd752f14b718314b9c5853fee3a79b7
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
