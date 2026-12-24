# plasma 0x2331c08bae9d52586f7e2d71da6c7fed13382c62（scout: ds_scout_thin_backrun_plasma、2026-12-24 11:06 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0092 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xf080c85f8027a458e5769f26afbdc71cf35e2e585fa9c70a1ee74d03bb130f32, 0x80f759f26b16c2afb0373a610e59b9b194af10bab5adce382319eaa8bbca8b0f
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
