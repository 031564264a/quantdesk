# zksync 0xffffffffffff33d0427b161a5ff3428a0ed8ca7d（scout: ds_scout_thin_backrun_zksync、2026-12-23 11:34 JST 更新）

- 手口：thin-pool backrun 候補（同一ブロック内で同一プールに反対方向の Swap。送信者/呼び出し先の ERC20 正味×DefiLlama 実価格 − 送付ネイティブ − 実測ガス）（呼び出し先 0x8cc4947ac60260f61d3a3742fe8ed724554c22f9）
- 直近24時間：110 回、推定利益 9.39819037720715e+18 ドル、平均ガス代 0.015595 ドル
- 速さ勝負：yes
- 証拠の取引：0xd7d8b26f0a4621372638d4d3169ba058c991935eaf628a4572d2a771095fc222, 0x49558977839607564f9519572ca7643692052c1671db6e4a94ad8742abf6b9fa
- 出典：scout 単位 ds_scout_thin_backrun_zksync の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
