# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-23 00:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0073 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x99cd32fc4e5165d068ddd684491d95dbbe3b9002a98faf3e58f8203cc3cda501, 0x74472fdb9ce57cc358c4fb86f2645373875bed0c58680c081f4548a3f73b86a8
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
