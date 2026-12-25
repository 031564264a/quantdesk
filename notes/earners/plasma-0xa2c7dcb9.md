# plasma 0xa2c7dcb9e59adb08d7f0827471fd8b829bd7915e（scout: ds_scout_thin_backrun_plasma、2026-12-25 12:42 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0019 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xec0c7f42fc623f190678efe0f51b12546d9a2824cb746ba6baeb5b112d65fe83, 0x27a29a4a5707a85fd1e11c5c638db5e19cbf996917297f31c9c08b57def5986b
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
