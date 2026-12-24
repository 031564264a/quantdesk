# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-25 04:37 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 1.7445 ドル、平均ガス代 1e-06 ドル
- 速さ勝負：yes
- 証拠の取引：0xdf5f00fc3faf72bdbf75d2eb39b5ab3651ee123412299b41fcf2f2b95350a1e0, 0x235bd38b692d202881ab6b7a59cae00895ef083e4c47a01032a9eef1a167a9a2, 0x3e2837f089f0ff82ff841713b29ae06a579cbf4dadf951733b3a3c2b61ff0d90
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
