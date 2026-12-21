# celo 0x94dcd374511ae9372196d58a8bdf488d20976c4a（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-22 06:15 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xa6f999336dde2df3b69b1140063a8009b67409c1）
- 直近24時間：288.48 回、推定利益 537.4414 ドル、平均ガス代 0.072822 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf6824fd3b33a2835eeeefdfd3724d614e0c80d3f1d07e122a6e1aca0d307c3d4, 0x5efbf387e6cdabdd9fca0cad25b1c4771da73dd0f36058d9e8f80afddf39589b
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
