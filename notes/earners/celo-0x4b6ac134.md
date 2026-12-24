# celo 0x4b6ac134b4d1fc26c33c3200184a2882b1b129be（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-25 04:22 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0x60291825ade9d3658553928d7a8c93ff7c0f5a5f）
- 直近24時間：144.24 回、推定利益 1884.1394 ドル、平均ガス代 0.006099 ドル
- 速さ勝負：unknown
- 証拠の取引：0x74f2fbd62a46683b3f0229d3366082d59775ec6887478d1ce02ffd500d5db5e7
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
