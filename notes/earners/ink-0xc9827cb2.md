# ink 0xc9827cb26eebef32e920c8db29c7f35bea682d15（scout: ds_scout_thin_backrun_ink_soneium、2026-12-23 22:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目以降）を送る。送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・300.0 秒、×288.0 で 24 時間換算）（呼び出し先 0x9ee35bf1bd69a03c6f0393582030fce8bb93d418）
- 直近24時間：288.0 回、推定利益 1.2561 ドル、平均ガス代 0.001051 ドル
- 速さ勝負：yes
- 証拠の取引：0x62843b497a3fe7108dabdc4f7456892d1b4048e84efe1c5e444aac59b210a5cb
- 出典：scout 単位 ds_scout_thin_backrun_ink_soneium の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
