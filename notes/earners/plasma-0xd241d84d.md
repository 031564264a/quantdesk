# plasma 0xd241d84d5e51be78af4160b2b99383165008b98e（scout: ds_scout_thin_backrun_plasma、2026-12-23 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x8a07ca51227b3d2588341d8927b4bacf37dbf28f）
- 直近24時間：288.0 回、推定利益 0.0002 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xa5dc1509f77eb5c64f667ca5322fe2197cdc9e3b5b85660ad2d7d37c1d375d88
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
