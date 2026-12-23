# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-24 06:19 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 1.9122 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xfe5b543206b61e09dc89e9f2f6ab3271c2dd42ff40fa34b34c8730fa220c8f57, 0x92dc2571afed4b4962761fd831b2c0f006720ee22c4ca8e2bf28e608c6562aa3
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
