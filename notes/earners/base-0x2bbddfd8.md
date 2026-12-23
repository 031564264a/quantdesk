# base 0x2bbddfd849bcd113747ce2d78404506b7761fc0c（scout: ds_scout_l2_keeper、2026-12-24 06:19 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 479.548762 ドル、平均ガス代 0.001043 ドル
- 速さ勝負：no
- 証拠の取引：0xa364d56713c42227eec9ced44dc326dd4470fded1e7750612de78d17a328ba93
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
