# plasma 0xab8675a918f1c0e9ba7038cbb842c0b8f74554f4（scout: ds_scout_thin_backrun_plasma、2026-12-24 22:22 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 -0.01 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xf0ab4ad5ed90d89086cec03b126b8db69066a374874ce44827c90e5860214ae3, 0x922245840dd74641edda8ad89ce4d7677757565f5454f2312699fb5b5511a4d3
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
