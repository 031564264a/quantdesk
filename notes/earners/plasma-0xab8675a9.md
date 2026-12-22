# plasma 0xab8675a918f1c0e9ba7038cbb842c0b8f74554f4（scout: ds_scout_thin_backrun_plasma、2026-12-22 14:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 10.3063 ドル、平均ガス代 3e-06 ドル
- 速さ勝負：yes
- 証拠の取引：0xf643c2b29772a032298ea670f814067052166b46410029e2e7703f7ff59dedca, 0x25a96c2a7c17975a464239a92bfb1400a65150d97d00a7364246eea221282131, 0x0b9aec4bf5199b8c55eb815150e8f1204d7ad4287a4a522372a2a64bfce20f60
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
