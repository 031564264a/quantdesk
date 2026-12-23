# celo 0x94dcd374511ae9372196d58a8bdf488d20976c4a（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-24 01:34 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xa6f999336dde2df3b69b1140063a8009b67409c1）
- 直近24時間：432.72 回、推定利益 1.2247 ドル、平均ガス代 0.002364 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1ba26470db2864296319a604b3c35252cb28a44cc539ac15bb2b917dc2f580c1, 0xd64f07b6d595fd509112de20ef3e222189a502614d8852c7d85c0cfab29f16a9, 0x0eb54719aa5b6dcceff5121ed26bacd7e875753b9a337f736ee85843b4ca6660
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
