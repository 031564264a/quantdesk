# base 0x33b7efa53036b2810a8797f61166af0acb4df7a7（scout: ds_scout_l2_keeper、2026-12-19 14:01 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 218.485711 ドル、平均ガス代 0.001102 ドル
- 速さ勝負：yes
- 証拠の取引：0x64ad993d20f496f97b031fe5a345472a17c98e8048404086916a12d441e135e7
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
