# plasma 0x429e8ab38b4203ec8dabb5fa798ff24c3bd560c8（scout: ds_scout_thin_backrun_plasma、2026-12-23 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.3913 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x1273f3e0a5cb77fb8037377caaf74bd25465a1326c1323c27cee565f0df09d8b, 0x8c1e7667f1f23be4ad685b2d9ce0a0393b68547942c8646a6090aecde5d4aaad, 0x3d405c27ba2c6a24b960b8561e2ced5b8a1558b8e76829b82e24499617babbaa
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
