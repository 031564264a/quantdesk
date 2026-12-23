# gnosis 0x8cf7ffaa54718bdba047a8613c2a7799655d5491（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-24 07:49 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・1570s、×55 で24時間換算）（呼び出し先 0x1afe4be144f8195357ac67dc45382efebe8e7952）
- 直近24時間：55.03 回、推定利益 0.9419 ドル、平均ガス代 2.3e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf8583925f0ecf2aa5e9d4d97f4e37eb48629506d9eeeaf293001244cb5640d3f
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
