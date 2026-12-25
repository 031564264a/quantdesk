# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-25 12:42 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.4861 ドル、平均ガス代 1e-06 ドル
- 速さ勝負：yes
- 証拠の取引：0x0e960555e69c8c95a415ae41efda0fc81ffcc3149096d4c316e45b3336ecb4f8, 0x8f62c7af313c5dc430805a45d3584d36a728f88b7ebeaea123ee805e7f39631c
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
