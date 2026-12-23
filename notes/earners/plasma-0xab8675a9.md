# plasma 0xab8675a918f1c0e9ba7038cbb842c0b8f74554f4（scout: ds_scout_thin_backrun_plasma、2026-12-24 00:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x8c0d0f3b753be6eefbb9a6b4545955fe465e6e1a）
- 直近24時間：576.0 回、推定利益 0.0 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x06d8f1549fd63161133107a6c6393c0ca291de0879b0f72ca85b8f6bc7573687, 0x6a779f7d7842e46eee749cecc7e790b21fdf93d3db01844ac191e631056b16c5
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
