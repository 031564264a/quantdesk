# plasma 0x42dafc8080b984ded097f4412a8a75dcd848fff3（scout: ds_scout_thin_backrun_plasma、2026-12-20 06:00 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.057 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x89fd7844c31ac1ed26146732fbddbd5c176683ab2b0dc57069d21bc2f535bb99, 0xa5045b299b3ebb96ada29e279715eaf533840ea3ab55c5a749cb8a1f747d44bd
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
