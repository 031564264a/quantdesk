# plasma 0xe41d20cc961379ea02fb649b5b9922de0ce7df1d（scout: ds_scout_thin_backrun_plasma、2026-12-23 07:16 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0xce4ac514ca6a9db357cccc105b7848d7fd37445d）
- 直近24時間：288.0 回、推定利益 0.0059 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0xdd18c819723880b1e3941c5e33fb05f2e029a2bae2b1d43c90df1b8bdabe9de6
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
