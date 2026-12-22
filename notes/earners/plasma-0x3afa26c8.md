# plasma 0x3afa26c8161d9ad378b6551b6aae50d86ab18339（scout: ds_scout_thin_backrun_plasma、2026-12-23 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0234 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xeea428017ae41945e7f38ceb0ba9dd42651a995d0439026a6891270cb54506ff, 0xb91abbdb067f78ed139c62d03f7ae85ba5ffa301b49ca357b45c668b30c254dd
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
