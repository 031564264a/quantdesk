# unichain 0xbebe034f6b1322665c46ff99d69a0ce5eb81bec5（scout: ds_scout_forensics_unichain、2026-12-23 12:04 JST 更新）

- 手口：Swap tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x72a4aeba → 呼び出し先 0xbebe034f6b1322665c46ff99d69a0ce5eb81bec5。実測 2 件・窓 40 ブロック（約 0.7 分）の標本（呼び出し先 0xbebe034f6b1322665c46ff99d69a0ce5eb81bec5）
- 直近24時間：12960 回、推定利益 136.882 ドル、平均ガス代 0.002436 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8c7601a8e346a2f96cfff112456981af6f41dff430fc2b3b0ddba2a6acd588b5, 0xb0a25a5093038d7dd1a31d67f6b9886c54bd90b522f2d6ecb5b35333c7703d40
- 出典：scout 単位 ds_scout_forensics_unichain の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
