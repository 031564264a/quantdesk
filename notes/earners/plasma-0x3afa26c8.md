# plasma 0x3afa26c8161d9ad378b6551b6aae50d86ab18339（scout: ds_scout_thin_backrun_plasma、2026-12-24 19:07 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0035 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xb17b39ac417ad40892d25d0efca3c669c8ae98c660cacb5ea4253b07d5c4e2c2, 0xc7b3b809ed9370a7206ae2d4da4187cd678d8e72ad7817deefcdb587eba7c2d3
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
