# gnosis 0x3033c4d3b011c0f06f7a5dfed4ab308ed5d15408（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-23 09:04 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・1510s、×57 で24時間換算）（呼び出し先 0x7932e673ef4f77122596a12e19acb3eb1fee1d4d）
- 直近24時間：57.22 回、推定利益 0.0023 ドル、平均ガス代 5e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x1fd1d0534556d51ecab6efc8cef71677507ad61bb1d29eab38e7a804552ef074
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
