# plasma 0xdecae63e26ae99e297fa1d307ea91a578d9fd8e6（scout: ds_scout_thin_backrun_plasma、2026-12-20 06:00 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0246 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x1f3a3ecf9c8ec290cd3da84d32e60d06c9528f7738ad19ddb4d5a837b8c4a871, 0x688b9268454694bbbbfd8078209db59db0dce3cfe54e139eb1b94eeace77403b
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
