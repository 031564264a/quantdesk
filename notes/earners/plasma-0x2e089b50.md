# plasma 0x2e089b5043b6b1c94ee6b99ea1ae9272cce4c8e4（scout: ds_scout_thin_backrun_plasma、2026-12-24 12:07 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0062 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x4dd2864d3e5e6013eef48f94d668b8cf02956b163fdf66166ba37811b9960232, 0xb1427b82905e7d39d9451fb4cb732e0d72274d9811888004dba6724a1561e042
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
