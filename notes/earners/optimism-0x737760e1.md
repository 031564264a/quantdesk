# optimism 0x737760e1da3632d4f0a0c4c244e674b3a08fb488（scout: ds_scout_l2_keeper、2026-12-20 14:30 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 0.189299 ドル、平均ガス代 2e-06 ドル
- 速さ勝負：no
- 証拠の取引：0xcf65a4e2b8a233db64907af09c5da6a3de8d5c7f69f1970f10157d47d5171911
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
