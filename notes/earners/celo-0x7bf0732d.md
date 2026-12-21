# celo 0x7bf0732d9caf48250173ec2c859ee70c098f3eb6（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-21 18:15 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xce16f69375520ab01377ce7b88f5ba8c48f8d666）
- 直近24時間：144.24 回、推定利益 0.3742 ドル、平均ガス代 0.000116 ドル
- 速さ勝負：unknown
- 証拠の取引：0x828ca5b5096df1f91833c949af2462825f6faeb6ea663217b7f6e7ed579cf887
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
