# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-21 02:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.0163 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x27f01d6b032e1c20518b0645be864b3ab375052c82233e37ca2a3c6c939f3d7a, 0x16f85f876f215eb7d79ed5ba15cfaaf29f8dec31c333de3ba78d004144c45dc1, 0x9d716e694f03c53f85408c19a7e3d9f5151383eafebba4a3b60e55c740e6d00c
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
