# optimism 0xfdec89f67b3baa276d3d59628c8041bbbe3efbed（scout: ds_scout_l2_keeper、2026-12-20 11:30 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 1224.782659 ドル、平均ガス代 0.001174 ドル
- 速さ勝負：no
- 証拠の取引：0xb0658b56054e11e645e93b25185362abc115513d78d3a1f02264d598d46f246b
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
