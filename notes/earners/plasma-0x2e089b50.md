# plasma 0x2e089b5043b6b1c94ee6b99ea1ae9272cce4c8e4（scout: ds_scout_thin_backrun_plasma、2026-12-20 06:00 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.0363 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xa9e2e53dac8497063f580e499fc2f2d14c7e3ac3f25ca6498dce63ab69f90c28, 0x35d2275fed5a35d4af8426090e6cfc922b98be01e4cfc7f7a54f5779e4b4b696, 0x34b91130f52085cb1915226440f9303b020d931c9731b9d9a6dcc7708eba88d4
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
