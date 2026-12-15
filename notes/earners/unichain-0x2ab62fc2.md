# unichain 0x2ab62fc25063e3b14d5d1097e62c5298aa1056ee（scout: ds_scout_forensics_unichain、2026-12-15 16:10 JST 更新）

- 手口：Swap tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x3df04d71 → 呼び出し先 0x4c000bd9ce7d3102bae0dec0b408aeb5b3453fd6。実測 3 件・窓 40 ブロック（約 0.7 分）の標本（呼び出し先 0x4c000bd9ce7d3102bae0dec0b408aeb5b3453fd6）
- 直近24時間：19400 回、推定利益 3020.375 ドル、平均ガス代 0.003209 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd74030a31c18e6d4d5170fdf54c0017faaa5870539194dba0a8418e0db8370e3, 0x3e2c5409fdf67cf29c340bd22ce1f2826b07a602b1f1ec8d3b9b9b93be0c386a, 0xff1a61ea5f3b443169a7251fe00d3b761e123ee4dc6f602dc256a73d4f041e45
- 出典：scout 単位 ds_scout_forensics_unichain の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証する）
