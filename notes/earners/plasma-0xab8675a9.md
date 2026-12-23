# plasma 0xab8675a918f1c0e9ba7038cbb842c0b8f74554f4（scout: ds_scout_thin_backrun_plasma、2026-12-24 06:19 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 -0.0271 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x55c31db6e566d03686d6ae62bd7d68c31db6dae2e8c72c5c13efededc68233b8, 0x4f1a3f0fec4598564e3a41f65d9d473d8365565397109373db45f93dadeb8e88
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
