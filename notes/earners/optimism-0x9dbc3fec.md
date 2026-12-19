# optimism 0x9dbc3fecbaa8e3ba62e4b6a7f8054bdeb2cd79c8（scout: ds_scout_l2_keeper、2026-12-20 06:30 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 1827.236772 ドル、平均ガス代 5e-06 ドル
- 速さ勝負：no
- 証拠の取引：0x3cc747a83448c32f838da7193ce7b0591a25c944802906091a6a8f109bb74630
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
