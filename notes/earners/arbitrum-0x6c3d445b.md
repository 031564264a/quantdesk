# arbitrum 0x6c3d445b40a01ce4af942bd0a0a05ca33ee7e7b2（scout: ds_scout_l2_keeper、2026-12-20 22:00 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 7.87796 ドル、平均ガス代 0.070241 ドル
- 速さ勝負：yes
- 証拠の取引：0xaf9c184fb17d65c541bbd1cb1279524f961011c96229100ec40870a850c872da
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
