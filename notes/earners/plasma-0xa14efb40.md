# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-24 04:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.071 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xe13cde72bae05dd4405ab93dabf745afb49c26d5c7f7c11f8835eefe9d0d421c, 0xe4e0f5d94ef2293debd951884f23d2f7764c2d62e8275a60c8e3dcdccedaa0a4, 0x6b7349e6623c6bb2b94bc08eae4cbe87086ee5f3fd93dc481e8c058fa65b4066
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
