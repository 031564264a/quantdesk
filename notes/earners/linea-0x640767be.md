# linea 0x640767be588e62969401065f77cb018de1c79b05（scout: ds_scout_dex_swap_newchains、2026-12-22 07:15 JST 更新）

- 手口：multi-hop DEX swap（Swap ログ 2 件の tx）。利益＝tx.from のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.034053 ドル、平均ガス代 0.064239 ドル
- 速さ勝負：unknown
- 証拠の取引：0xb75a2176b003adc15b8e6fa3612e1b2a59903c756744bf93dd127340a8998add, 0xcec9ee9bf2cf28df9670223d7a2b7a6a088abd3700838f710f700572df5be5d3
- 出典：scout 単位 ds_scout_dex_swap_newchains の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
