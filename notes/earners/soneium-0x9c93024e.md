# soneium 0x9c93024e1dc88d7557075cba3f408c3a8a83e675（scout: ds_scout_dex_swap_newchains、2026-12-21 15:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 1 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：6 回、推定利益 0.007374 ドル、平均ガス代 0.005559 ドル
- 速さ勝負：unknown
- 証拠の取引：0xb135bb6b5ddda638187f55bc6a08e6c2036066cdbd2e821aeccce018ce83c4ea, 0xcf9c23392750acc48ac15f1b7772dfb89e5ec9acd1bab1f8494f613ebd7d1807
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
