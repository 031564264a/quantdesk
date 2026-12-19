# celo 0x4cc0a4b92dcb4d4b30dca8c0e78e14b973adaae0（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-20 05:00 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xcb695bc5d3aa22cad1e6df07801b061a05a0233a）
- 直近24時間：144.24 回、推定利益 58.6578 ドル、平均ガス代 0.002296 ドル
- 速さ勝負：unknown
- 証拠の取引：0xa95ca23bb07cf5a08747b59ca218ee45883a37aefd323446575eebac5f841d2b
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
