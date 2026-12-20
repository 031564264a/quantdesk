# plasma 0x429e8ab38b4203ec8dabb5fa798ff24c3bd560c8（scout: ds_scout_thin_backrun_plasma、2026-12-20 16:00 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0xa0926801a2abc718822a60d8fa1bc2a51fa09f1e）
- 直近24時間：288.0 回、推定利益 -0.0 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x252013384da95fcd2bb66eacccb69979deb2240fa026d6cb59e746f198cd07f6
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
