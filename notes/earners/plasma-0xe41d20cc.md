# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-24 00:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：1152.0 回、推定利益 0.0295 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x61d252ad82437c4384af79ca99abb2c2e721149dfc7843f2619612311e74b2bf, 0xd187f2ee535e869405a636b9d1689ce447143c512e1edad1f492816fc055996a, 0x879ef7e3ac5601c9df3d31df15d3c6bc4252abceda1b354966aa15cca5637914
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
