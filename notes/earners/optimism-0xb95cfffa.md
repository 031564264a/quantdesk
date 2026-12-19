# optimism 0xb95cfffa0a2bb9c57d7e0a7e4d77a15cb5cb7226（scout: ds_scout_l2_keeper、2026-12-19 15:46 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.172304 ドル、平均ガス代 0.001831 ドル
- 速さ勝負：no
- 証拠の取引：0x2fdcd1e9f12c7c9e7263a6c1b00a12f0da3eb4b08f6662a99fdf0c47aa2d13e3
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
