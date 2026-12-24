# celo 0x94dcd374511ae9372196d58a8bdf488d20976c4a（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-25 01:37 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xa6f999336dde2df3b69b1140063a8009b67409c1）
- 直近24時間：288.48 回、推定利益 15.529 ドル、平均ガス代 0.005025 ドル
- 速さ勝負：unknown
- 証拠の取引：0xcc2d7d2d0e5f733c279728f1ee75edb2ac3fc0c1121557d59ea30559d3810b18, 0x0a8fd6f5e9426810870400d2ed25d92b3d1c1c79b3995a41c0820855226909c2
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
