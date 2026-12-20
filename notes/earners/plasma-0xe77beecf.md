# plasma 0xe77beecf57dc7eedbd5d7000060a2f223c25d1a3（scout: ds_scout_thin_backrun_plasma、2026-12-20 16:00 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：2592.0 回、推定利益 0.0799 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x869e0602a9ded7af0f0a41ea07522d52b50ad969eb2516632395f55ff4bcaaeb, 0xdd36b0ebc2b48e19c4ac36a8a1c2b0c0ca08607a402aec23a9eff801953d83d8, 0x6f32af434b87164fdadf28f9b53366837146497689c7f8b348ea73915fb54047
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
