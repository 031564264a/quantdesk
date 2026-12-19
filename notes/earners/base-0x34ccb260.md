# base 0x34ccb2604b553a33ac17f6d2eadd3e1f010b03e4（scout: ds_scout_l2_keeper、2026-12-20 04:30 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.023503 ドル、平均ガス代 0.005828 ドル
- 速さ勝負：no
- 証拠の取引：0x36d0bf51aec860688ca36c4a0ab1cfd53dac57b27d42c906d051d12d4eb192c9
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
