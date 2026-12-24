# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-24 11:06 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：576.0 回、推定利益 0.0966 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x954c367f8251a97d3911d990a06997a874a33384c13563863f8feac3f0b74d65, 0x46d33e38a1750b9805edacb4464932bb5e5c69b3046749bff15a6f3471175ac6
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
