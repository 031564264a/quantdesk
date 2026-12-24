# plasma 0xaf528367aab0f84f9dee5d47b698185e2cef5db2（scout: ds_scout_thin_backrun_plasma、2026-12-25 04:37 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0xeeae83fc01b9097b6d2df83af8855337add41b23）
- 直近24時間：288.0 回、推定利益 0.0 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x87df97b41d09370abb9e82897511d494c032c71f8f2c067ca1230315adc22e7b
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
