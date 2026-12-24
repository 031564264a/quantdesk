# plasma 0xa2c7dcb9e59adb08d7f0827471fd8b829bd7915e（scout: ds_scout_thin_backrun_plasma、2026-12-24 17:07 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.6177 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x3ce80bd4e885ef3a7aee3e9c57313719173ba49b8104eaa0f4f4afb084329118, 0xafff71733d6e2cd086ff2cd86a1bff0aa32cd06ce3b87ba080fd33c4b1b96cfd, 0xeb29b7c160288693173d92c0e85c8cdc245c7f9e42012fe6ba770f62bd324060
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
