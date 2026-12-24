# unichain 0x389ea62455975d38ee210be146a9262b768ddebf（scout: ds_scout_forensics_unichain、2026-12-24 23:07 JST 更新）

- 手口：Swap tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0xd98335f9 → 呼び出し先 0x389ea62455975d38ee210be146a9262b768ddebf。実測 3 件・窓 40 ブロック（約 0.7 分）の標本（呼び出し先 0x389ea62455975d38ee210be146a9262b768ddebf）
- 直近24時間：38880 回、推定利益 98377.3611 ドル、平均ガス代 0.000102 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8579b166dbf8089df3714bfd20ed90dde0bbe2e7fafe583f7821b8878b0afc01, 0xcaedf184bb53f9ef96876364e820dff98cf1c45d0e1793d7bbaa04a4ec696491
- 出典：scout 単位 ds_scout_forensics_unichain の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
