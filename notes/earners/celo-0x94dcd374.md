# celo 0x94dcd374511ae9372196d58a8bdf488d20976c4a（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-25 10:53 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xa6f999336dde2df3b69b1140063a8009b67409c1）
- 直近24時間：432.72 回、推定利益 35.7822 ドル、平均ガス代 0.005175 ドル
- 速さ勝負：unknown
- 証拠の取引：0x7964329b66d0b8fb71ee4d2fa9dcfae339ab00bf772c77ae945cd432a43d1f05, 0x36b8a145902431d8f822505a9e051698efe12e3b00183812548b5dc0807c2488, 0x3127a0a8a1f995ca1679d3032a7f81400a31296c8e8ff1afc85cf3acddc1384f
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
