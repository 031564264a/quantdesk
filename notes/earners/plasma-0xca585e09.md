# plasma 0xca585e09df67e83106c9bcd839c989ace537bf95（scout: ds_scout_thin_backrun_plasma、2026-12-21 20:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：288.0 回、推定利益 -0.0006 ドル、平均ガス代 1e-06 ドル
- 速さ勝負：yes
- 証拠の取引：0x57536142c8ccf6535b234d91ca0f6917a99b2e6ca4bc04024ee21d1bef6e6b7f
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
