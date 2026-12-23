# base 0xfe29135a34921c73026839bbed5982033ad4bc2c（scout: ds_scout_l2_keeper、2026-12-24 06:19 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.157597 ドル、平均ガス代 0.003117 ドル
- 速さ勝負：no
- 証拠の取引：0xc09a5b1bb5ce509e96d560533d1c02112dd3357787ed79a281a638cfb25cc452
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
