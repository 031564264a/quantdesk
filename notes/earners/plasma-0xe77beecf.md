# plasma 0xe77beecf57dc7eedbd5d7000060a2f223c25d1a3（scout: ds_scout_thin_backrun_plasma、2026-12-21 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：1152.0 回、推定利益 0.0066 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x4da062ec7a22ddea8676ecbb1f00db7f7a3e8a91e4935ec9d7e5692324c7adb9, 0x28dad4eba7a72a06b016e4233420a2c9b8570238d3c07cb75eb26887e8a0f5e7, 0x68e0fffba25f42ab2227dcbeac2d4a3b5a91b7d5b2461d2a0173173f0da9722a
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
