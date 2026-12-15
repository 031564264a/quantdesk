# ethereum 0x0000fdf3af21c329851de8e981178928e472edd9（scout: ds_scout_forensics_ethereum、2026-12-15 09:03 JST 更新）

- 手口：swap/arb 系 tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス。selector 0x9396677b → 呼び出し先 0xd862cdcfeb856c32b3c4f7563f4811d8ddfd42e2。実測 1 件・窓 5 ブロック（約 60 秒）の標本（呼び出し先 0xd862cdcfeb856c32b3c4f7563f4811d8ddfd42e2）
- 直近24時間：1440 回、推定利益 92184.0515 ドル、平均ガス代 0.03955 ドル
- 速さ勝負：unknown
- 証拠の取引：0x483d5bdbfee3dcea06ef649a3e04959e1e6501701b09ced94beb7e4f29b86f36
- 出典：scout 単位 ds_scout_forensics_ethereum の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証する）
