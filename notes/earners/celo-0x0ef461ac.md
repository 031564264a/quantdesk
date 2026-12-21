# celo 0x0ef461ac3b2d390895ade9be9565474f8aaea876（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-22 08:15 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xce16f69375520ab01377ce7b88f5ba8c48f8d666）
- 直近24時間：144.24 回、推定利益 0.1863 ドル、平均ガス代 0.000107 ドル
- 速さ勝負：unknown
- 証拠の取引：0x629c9d8f09e3f4a8e825546634c5e274551b1c79409a4e0f9eea049595dc029c
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
