# base 0xd00d4c5872b20a6abb9a3bc3b550b6dd94b1e126（scout: ds_scout_l2_keeper、2026-12-19 14:01 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 2.906804 ドル、平均ガス代 0.002038 ドル
- 速さ勝負：yes
- 証拠の取引：0x941ef216d73a92c51897654199c3784896e3822fbb9292e35084df13cbef9197
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
