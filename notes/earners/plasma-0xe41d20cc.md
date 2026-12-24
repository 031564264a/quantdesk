# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-25 04:37 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x2a4a9a6c89f2de942c8e2938c1d8495495720a17）
- 直近24時間：1152.0 回、推定利益 1.9257 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xbec17f9fd0c2d709c659581369fde71bf6463601b6666115d711918a3fc83dca, 0x22271c74ca18696f5b06fccd3ec6fcde8cc56b4816d29223f896c5e5cdbe0f8f, 0x7a441de108d79aacbda6fa62d79dc94b96cf8359032902ee88df6fcfc5267cb8
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
