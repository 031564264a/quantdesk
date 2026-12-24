# plasma 0xa5318bd991c4a19efc6d716f78697cfb8209342e（scout: ds_scout_thin_backrun_plasma、2026-12-24 12:07 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0112 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x536640320bc05b1079193e5ba2d6dd09a98accbfc337d3fa18d28129155be1d9, 0x973881f25b19bb39cadcb54ce75c1528a987ab01c8c097a8812d0e1a8b9e8acd
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
