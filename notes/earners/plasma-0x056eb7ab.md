# plasma 0x056eb7aba55ae378781bb8350ea0fed5560e7517（scout: ds_scout_thin_backrun_plasma、2026-12-25 04:37 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.2906 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xc3cabb080fcce655e2d9cf81bd27ec1d9135d3506d5f2829f995197d368c19fc, 0xb85654b1f6da5dc054abc25a5396fac787a1ad09beb2ebc217b8a706c7132952, 0x497f4a4470bf6769ec88e5c78d13e192056310d76978e45312b0acbff47bf315
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
