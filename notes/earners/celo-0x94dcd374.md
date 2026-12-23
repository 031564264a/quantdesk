# celo 0x94dcd374511ae9372196d58a8bdf488d20976c4a（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-23 09:04 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0xa6f999336dde2df3b69b1140063a8009b67409c1）
- 直近24時間：288.48 回、推定利益 8.5025 ドル、平均ガス代 0.002601 ドル
- 速さ勝負：unknown
- 証拠の取引：0xb3d656616213735910f3a2b7d10f1227b6af905ab3a33196adb67ffbfec5972d, 0x15b30c85d01c92c30819c988f027e2dd24f08bb7edde3ae9a4db2e16c8ab6329
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
