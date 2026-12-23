# celo 0x4b6ac134b4d1fc26c33c3200184a2882b1b129be（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-23 19:34 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0x60291825ade9d3658553928d7a8c93ff7c0f5a5f）
- 直近24時間：432.72 回、推定利益 1773.5633 ドル、平均ガス代 0.098823 ドル
- 速さ勝負：unknown
- 証拠の取引：0x9cd21f368a003fed5384b28b42a3251c89c42a431871cd072d9eacde3e286490, 0xf55635485a16c2dc9cf9cab4832a8c3a24b2e1113939e1642db3f912a5cd9772, 0x0b72ba85f2d224b24617283bd3809df035d3dbc6562ad258704b265c8a8e6d0d
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
