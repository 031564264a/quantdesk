# optimism 0x2101968bf2778ec5f16d79588af17ea6e2243583（scout: ds_scout_l2_keeper、2026-12-21 02:00 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 140.587153 ドル、平均ガス代 0.000385 ドル
- 速さ勝負：no
- 証拠の取引：0xb4b7246d1de1ae8daa16a3b2bffb31a77bd1b4574aac51620b3d7a1b8e57acd1
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
