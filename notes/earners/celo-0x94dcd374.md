# celo 0x94dcd374511ae9372196d58a8bdf488d20976c4a（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-26 02:39 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・1200s、×72 で24時間換算）（呼び出し先 0xa6f999336dde2df3b69b1140063a8009b67409c1）
- 直近24時間：144.0 回、推定利益 0.6399 ドル、平均ガス代 0.001221 ドル
- 速さ勝負：unknown
- 証拠の取引：0xdb253a78ea521816a27c38d9e91b4330791e94330c35fa28a764ebc7e1f48428, 0x5d692a68fdfed8d18e3f9ef206c569cfde9c5e8037cf016bdfc958241aa46e2f
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
