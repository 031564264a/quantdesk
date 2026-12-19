# plasma 0xd06af13f05c39cade783d4dd277d5a88de92896e（scout: ds_scout_thin_backrun_plasma、2026-12-20 04:02 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：288.0 回、推定利益 0.0069 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x1b38c127df55e676ed1b368cd259f1b8d90c62f419bf17ace8d01b0fe9a51d00
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
