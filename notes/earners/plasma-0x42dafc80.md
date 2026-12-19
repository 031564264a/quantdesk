# plasma 0x42dafc8080b984ded097f4412a8a75dcd848fff3（scout: ds_scout_thin_backrun_plasma、2026-12-20 04:02 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0xa0926801a2abc718822a60d8fa1bc2a51fa09f1e）
- 直近24時間：288.0 回、推定利益 0.0 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x3a8d5ecf3d7edbe949b473314e4ec12e6cc502d92cb00a314aec469b540f61b0
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
