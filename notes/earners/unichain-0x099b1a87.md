# unichain 0x099b1a87ded758e99d5a33a7df5ba9cf3a0907c9（scout: ds_scout_forensics_unichain、2026-12-25 14:29 JST 更新）

- 手口：Swap tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x6bfd6286 → 呼び出し先 0x099b1a87ded758e99d5a33a7df5ba9cf3a0907c9。実測 3 件・窓 40 ブロック（約 0.7 分）の標本（呼び出し先 0x099b1a87ded758e99d5a33a7df5ba9cf3a0907c9）
- 直近24時間：25819 回、推定利益 3664387.2118 ドル、平均ガス代 0.001284 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0b42d533c970f1806b513ff3ce34eb7162c6a244602a01ceb6759398397af244, 0x086de24bdca855de191d9a29e1016212bb737f128bdb9238245d1ad36f73d63d, 0x42db95f1b17e72b9e806d153c852faf78f47a4abd4ddb3f4becd9fa3782aac6e
- 出典：scout 単位 ds_scout_forensics_unichain の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
