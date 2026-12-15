# linea 0x9452ed6da616783786c6d8aaf73047ecad126c57（scout: ds_scout_forensics_linea、2026-12-15 15:33 JST 更新）

- 手口：swap/arb 系 tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xa026383e → 呼び出し先 0x8be024b5c546b5d45cbb23163e1a4dca8fa5052a。実測 3 件・窓 60 ブロック（約 10.2 分）の標本（呼び出し先 0x8be024b5c546b5d45cbb23163e1a4dca8fa5052a）
- 直近24時間：424 回、推定利益 29.1543 ドル、平均ガス代 0.010826 ドル
- 速さ勝負：unknown
- 証拠の取引：0x974097dd9b014715d5d161bb11d66934bbf19285dea0649c14e97ab561f027e1, 0x8bdd87da998b7831337e62908a4534a64f1e5dad571e3a7c006078597e4ccdc6, 0xbf1ab2c5f84217a7c94fac4bb7f525a1d0b8913a836c04a661b44ae6084216fa
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証する）
