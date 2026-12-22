# plasma 0x6be1fcde1887fb296896f5a1ae0aac1e00a6a69d（scout: ds_scout_thin_backrun_plasma、2026-12-22 22:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：288.0 回、推定利益 -50.3769 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x768850da05a4903964b13108644e4e59a7433d2930187a99a2b3fa4444684c84
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
