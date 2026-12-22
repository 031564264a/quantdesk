# plasma 0x0dc2c93d013b0f08c783864baa80d3bd7824bbcc（scout: ds_scout_thin_backrun_plasma、2026-12-22 20:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：288.0 回、推定利益 0.0014 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xba5f0a048f05c2109588e09127598a7278792a0930628e6b6ecfba428d48c81d
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
