# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-23 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 1.9376 ドル、平均ガス代 5e-06 ドル
- 速さ勝負：yes
- 証拠の取引：0x256f4ab86d1cf88035c86f342f206cbbae4db19c4fa6d250c6a85ffa4cdf08a1, 0xdf7e56ef58e395b225ad8725116d9c2ce35c3f66854b6796decbdd8eee540fca
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
