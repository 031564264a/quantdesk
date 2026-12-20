# base 0xfe29135a34921c73026839bbed5982033ad4bc2c（scout: ds_scout_l2_keeper、2026-12-20 14:30 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.918102 ドル、平均ガス代 0.005834 ドル
- 速さ勝負：no
- 証拠の取引：0x35f7be8d33843d097f10e321885d22ee3bd375e7dd9014d3d993676746e9ecea, 0x917809e0deefda60be2ddbed9bc407406090a07e1525299d400d79600e79e9fa
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
