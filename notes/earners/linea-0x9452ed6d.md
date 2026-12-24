# linea 0x9452ed6da616783786c6d8aaf73047ecad126c57（scout: ds_scout_forensics_linea、2026-12-24 19:07 JST 更新）

- 手口：swap/arb 系 tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xa026383e → 呼び出し先 0x8be024b5c546b5d45cbb23163e1a4dca8fa5052a。実測 2 件・窓 60 ブロック（約 8.4 分）の標本（呼び出し先 0x8be024b5c546b5d45cbb23163e1a4dca8fa5052a）
- 直近24時間：341 回、推定利益 1.6824 ドル、平均ガス代 0.011706 ドル
- 速さ勝負：unknown
- 証拠の取引：0xc4637f1d0370b4b9227342e5dc60aff1845b1e7898f1bbf1c4acfe948aa972b9, 0x73f972ff044fb9d5292a4814ab9e527e3163a479cd9aa1d4f30edfbb3f8f54b7
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
