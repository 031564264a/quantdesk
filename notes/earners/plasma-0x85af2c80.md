# plasma 0x85af2c80a6a17c027121ddabb8e41d8283740fcc（scout: ds_scout_thin_backrun_plasma、2026-12-23 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2b1a10e81351c5360a0cdfe6f11a55a636bcce76）
- 直近24時間：288.0 回、推定利益 -0.0 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xc56619cecd4d41e34e9488106df414095a5870e8f0342ca65e84b1d58afcedc4
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
