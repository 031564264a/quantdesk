# optimism 0x7c04e0b3616a8c9de44e93994424c75db9bbe81c（scout: ds_scout_forensics_optimism、2026-12-24 13:37 JST 更新）

- 手口：Swap tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x04e45aaf → 呼び出し先 0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45（pool 0x85149247691df622eaf1a8bd0cafd40bc45154a9）（呼び出し先 0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45）
- 直近24時間：580 回、推定利益 10.8515 ドル、平均ガス代 6e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0391d8c98b197c75ef49f23c9266a995904ba991e1f33f8b7de6ac09f96ed732, 0x8fe28b55c03c53e4de09c72f9cb7c0c2c04c7493cfedfe78ada304da96314ccb
- 出典：scout 単位 ds_scout_forensics_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
