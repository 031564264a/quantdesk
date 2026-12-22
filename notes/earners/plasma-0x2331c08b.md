# plasma 0x2331c08bae9d52586f7e2d71da6c7fed13382c62（scout: ds_scout_thin_backrun_plasma、2026-12-22 22:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0017 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x1d9e26435734780dc0f110a56bd7310f6afa8bfb9aa5607920a2da54c0a6308d, 0x6beef95b507eecb4703c915c8a0b7d7a7c7abc2b4514d13d837f707aae00e4f6
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
