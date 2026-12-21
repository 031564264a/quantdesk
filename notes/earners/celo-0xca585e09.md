# celo 0xca585e09df67e83106c9bcd839c989ace537bf95（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-21 16:15 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0x66fae4127a537326a093aa3fac1dcf00f09c17c5）
- 直近24時間：288.48 回、推定利益 9.5985 ドル、平均ガス代 0.008669 ドル
- 速さ勝負：unknown
- 証拠の取引：0x898146b5b923e926440deea4150cb02c94242dd4cfd19085ab2c546cc8a02dc8, 0x8556ff2c56b35cd20bc5bb57457febcade2c5cb6f097ea8126a31fcda9984abf
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
