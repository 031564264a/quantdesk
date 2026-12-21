# plasma 0x3f4e1602582954d2c7f7cc18424b48ed30cb5861（scout: ds_scout_thin_backrun_plasma、2026-12-22 00:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x4d30d2903f6d1980f5903148478cf0d9597d6873）
- 直近24時間：288.0 回、推定利益 -0.0008 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xe49feb3ba4febeb5b8b7c5f2f3e703da5ca74d15063f19d85c9173cf551c0810
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
