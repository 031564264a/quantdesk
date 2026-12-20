# gnosis 0xc0aa8d234db068fee7454fb5dc8f696611cbe6d9（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-20 21:00 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・1540s、×56 で24時間換算）（呼び出し先 0x6a000f20005980200259b80c5102003040001068）
- 直近24時間：56.1 回、推定利益 136.0569 ドル、平均ガス代 0.000344 ドル
- 速さ勝負：unknown
- 証拠の取引：0x62fdab01f4c1f7e065dc45ab705a6ff09e74a637742756f785afdbd42c97b3bf
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
