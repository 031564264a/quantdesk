# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-24 06:49 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 4.3665 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x97236e088f584b36141c25415a301267c1a655d69ba138bd4ccafeba2da567ae, 0x2a5b5a7e8199bf3d0304f43827e2f34799dd94c1f8afa637da8350ec684fb881, 0xd1c4abfc315ab1a0c02f3399e992e5311c8c21354eeab1d715fc9a0d895b66c9
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
