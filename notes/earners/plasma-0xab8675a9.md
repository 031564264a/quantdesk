# plasma 0xab8675a918f1c0e9ba7038cbb842c0b8f74554f4（scout: ds_scout_thin_backrun_plasma、2026-12-22 06:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x8a07ca51227b3d2588341d8927b4bacf37dbf28f）
- 直近24時間：288.0 回、推定利益 0.004 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x6af21bb372971f8b8d74b9b4ab422ea4244cd0215839afb674a77e7250976ba1
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
