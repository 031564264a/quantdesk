# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-23 11:19 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 -0.0008 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x8fd8e145906458eb87fc6153b3a7f82bac9b9182e7dc3fdf5ca77652d7146040, 0x4d27f2c45519166952c6b975ecc8663c395489b2a29b3c0b79e1816c8821b45e
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
