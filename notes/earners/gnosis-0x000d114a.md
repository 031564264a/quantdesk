# gnosis 0x000d114a578d9f0bcf3867a97df6d04bf90a242d（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-25 10:05 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・1535s、×56 で24時間換算）（呼び出し先 0x1afe4be144f8195357ac67dc45382efebe8e7952）
- 直近24時間：56.29 回、推定利益 0.3119 ドル、平均ガス代 2.3e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4e9889bb687fd2cba57c467997ad4192be470ef61235a91f9547c9848e8bb51e
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
