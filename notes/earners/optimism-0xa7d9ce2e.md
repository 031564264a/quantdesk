# optimism 0xa7d9ce2e2df979520f5d756fb648307d9569933e（scout: ds_scout_l2_keeper、2026-12-18 01:15 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 20.63662 ドル、平均ガス代 0.000621 ドル
- 速さ勝負：no
- 証拠の取引：0xdbe8141875dd253d295591d3d8e7d91589fa482982f3e02bf4cd7c5a9486d01d
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
