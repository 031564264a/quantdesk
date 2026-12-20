# celo 0xb143f6ca55358fac056eca7ac1a228a1f018b048（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-21 02:15 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0x422615e302eb064a440f5be03400e03b6655abb6）
- 直近24時間：144.24 回、推定利益 357.1726 ドル、平均ガス代 0.08717 ドル
- 速さ勝負：unknown
- 証拠の取引：0x057666d4f4ac2c4a53e3ffe5e7613ad941162452e890ca03ef398912ec410146
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
