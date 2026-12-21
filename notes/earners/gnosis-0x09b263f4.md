# gnosis 0x09b263f43111a818dd11ac347eca697a4ceefa56（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-21 22:15 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・1685s、×51 で24時間換算）（呼び出し先 0x1afe4be144f8195357ac67dc45382efebe8e7952）
- 直近24時間：51.28 回、推定利益 39.8127 ドル、平均ガス代 3.8e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x00e1749a229fa54286a873fb5a00a460f287c446eef2b04503158fa9728b1927
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
