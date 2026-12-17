# arbitrum 0x9eedf4c69c31695acf895703ada46ff34b1cdede（scout: ds_scout_l2_keeper、2026-12-17 17:15 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 9.594309 ドル、平均ガス代 0.007741 ドル
- 速さ勝負：no
- 証拠の取引：0xa7e4f9386118b0563c298579a2bd8061bdd1ae080ca70358d604ad739057288c
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
