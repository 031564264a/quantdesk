# plasma 0xcd4bed497e2aa666b193c2fd3745eeb9f7f5dca4（scout: ds_scout_thin_backrun_plasma、2026-12-20 02:02 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：288.0 回、推定利益 0.0015 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x3c65f3a24fd42344b782a68d469ff66780ce2b4028ba65138372b410269fb2b7
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
