# plasma 0xa8c416e54c947dd0007408ee5f8a1f7d37a51d2c（scout: ds_scout_thin_backrun_plasma、2026-12-23 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0175 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x98c328cc6ccfb271ac4a4bd978f2096a28b863e5481f7433a44d41dce3dbb44a, 0x7616db670ae68ff4314bfd3767dd7ae854f9bc5d068a203286ae4e1721572bc4
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
