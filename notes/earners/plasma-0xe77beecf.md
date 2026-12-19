# plasma 0xe77beecf57dc7eedbd5d7000060a2f223c25d1a3（scout: ds_scout_thin_backrun_plasma、2026-12-20 06:00 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.0287 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xc18a39a6fa61c2a007a09b2d2a93a61e8d6d4de472da572f029ba5872c5254fd, 0xe84f2b68b5a3258bfc39e90e205d850afcff51b678b99420af846e11c0af1d74, 0x6e19b262e6c99095ee1265951ec81560d4c5c3823168276c08d9342e450ab82e
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
