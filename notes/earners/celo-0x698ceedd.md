# celo 0x698ceedd8c8be4eff69a1a2caacc3cffa6b81814（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-23 05:01 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xce16f69375520ab01377ce7b88f5ba8c48f8d666）
- 直近24時間：144.24 回、推定利益 0.1489 ドル、平均ガス代 8.7e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x04259df9a7d2d26ca317b204c543cd2b2a72365fd7348bc2d8514c901c6a6931
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
