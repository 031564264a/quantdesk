# plasma 0x2e089b5043b6b1c94ee6b99ea1ae9272cce4c8e4（scout: ds_scout_thin_backrun_plasma、2026-12-23 11:19 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.0016 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x27dd78b3985a3ee4cbb93b05dfee311a9b943f58480a75c4448c9f306d95372f, 0xa66373bb2b5b3b2c5f1476c5a3d46473c16638c0994228f2f533264490300043, 0x484f638cf9ff5ebec7b8b1ce8dce82cecf189bf9115bfe0f8a5bf9f00c28cc71
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
