# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-23 11:19 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：1152.0 回、推定利益 -0.0048 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xb7c4fdcac308570a38b5a258c6b88f285c0b20ed69b71336ca41d1988f5f49c0, 0x051a1c48abf46a744e4c29a49fe9d2e1685bebe658ee90f6427665fdef61b7aa, 0x12d9b48201a74252232a3bf55d2c601a8f86c13013c3f1245a57164bdbe6370c
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
