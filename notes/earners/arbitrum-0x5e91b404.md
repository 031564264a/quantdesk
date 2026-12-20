# arbitrum 0x5e91b40467fb8902c46a7b6cb90482363188d645（scout: ds_scout_l2_keeper、2026-12-20 22:00 JST 更新）

- 手口：DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）（呼び出し先 None）
- 直近24時間：1 回、推定利益 24.962757 ドル、平均ガス代 0.083964 ドル
- 速さ勝負：yes
- 証拠の取引：0xffa3b0881650713d8ba95bc581534ff9e39bb10db3d25a93706866b63af6dacb
- 出典：scout 単位 ds_scout_l2_keeper の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
