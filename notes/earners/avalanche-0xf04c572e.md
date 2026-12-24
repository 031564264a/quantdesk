# avalanche 0xf04c572e6cf90ee47e4cee2379a25d25ec508fb5（scout: ds_scout_forensics_avalanche、2026-12-24 10:34 JST 更新）

- 手口：Swap tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−実測ガス。selector 0xe21fd0e9 → 呼び出し先 0x6131b5fae19ea4f9d964eac0408e4408b66337b5（呼び出し先 0x6131b5fae19ea4f9d964eac0408e4408b66337b5）
- 直近24時間：2 回、推定利益 0.1062 ドル、平均ガス代 0.037375 ドル
- 速さ勝負：unknown
- 証拠の取引：0x420d901c7c64683ecaaf03a62cadd87c3d61d347cd5600de6899aa78c1d21286, 0xa1d3c8e6a561b3a769ab782355ba36de60c0cd7d963f6643443a768f719a0f11
- 出典：scout 単位 ds_scout_forensics_avalanche の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
