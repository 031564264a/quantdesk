# plasma 0x306f91b79b3dd62a0428909d88a6fe94a2688510（scout: ds_scout_thin_backrun_plasma、2026-12-25 12:42 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.004 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x084182ac7030580a3a4ee5f3db8aeb4e893ad715fd8ea788ba24601b9725c5d3, 0xf566580dd53c3352b3f12c347dfff2e42e1516d80ae8aa6c55cb3096b076ba7b, 0xd30060375599ea67a34e0e784a258bfe63a61dd7d9880fc8b5e60ef430517626
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
