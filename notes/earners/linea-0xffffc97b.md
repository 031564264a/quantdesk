# linea 0xffffc97b34a9bc688bba64a0f56b63494a4e235e（scout: ds_scout_forensics_linea、2026-12-24 06:25 JST 更新）

- 手口：swap/arb 系 tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xa026383e → 呼び出し先 0x8be024b5c546b5d45cbb23163e1a4dca8fa5052a。実測 2 件・窓 60 ブロック（約 8.2 分）の標本（呼び出し先 0x8be024b5c546b5d45cbb23163e1a4dca8fa5052a）
- 直近24時間：350 回、推定利益 126.7651 ドル、平均ガス代 0.009496 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8fb2eb93879fc4085f5bbad29da94d7779af23ae83b120ebcccccbceffe07524, 0x5e7502604153bc1e50e32b4c8816e58e7bb1ce8cf3b0bde0b0317a7ade311aaa
- 出典：scout 単位 ds_scout_forensics_linea の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証する）
