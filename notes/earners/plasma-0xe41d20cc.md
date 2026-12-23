# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-24 04:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：864.0 回、推定利益 0.07 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xe37748130e2ff525fb8bac6a0b25066adb69992ec0675dd18e0db2bec124313c, 0x946ae372fc995096b25fd38f3e8725d269bffb4f10841704adde82a92e3552df, 0x176915c27b248bacbd0f314faae05839481d73aa83e8bea95dc658a0c3ef30e0
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
