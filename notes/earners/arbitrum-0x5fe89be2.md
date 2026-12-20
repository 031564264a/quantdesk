# arbitrum 0x5fe89be279f68ef3103c6f5d700b4b7ae7513e44（scout: ds_scout_l2_keeper、2026-12-20 20:45 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 62.311394 ドル、平均ガス代 0.002946 ドル
- 速さ勝負：no
- 証拠の取引：0x1d00f8851670b61cdbdead5fc9797bc9cd0a3bf969bccca5493fc06d57d5aa80
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
