# celo 0x4b6ac134b4d1fc26c33c3200184a2882b1b129be（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-23 09:04 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0x41d07e923241b33e3680640097f3ca5b12851c25）
- 直近24時間：144.24 回、推定利益 5.6964 ドル、平均ガス代 0.004993 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4912d68250677ad7248ff9abf2d35d7d91d8bf98077a205dc5caec0ff490976a
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
