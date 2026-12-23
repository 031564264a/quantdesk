# plasma 0xa14efb40851295284f2ce372c1748adbb2d5f306（scout: ds_scout_thin_backrun_plasma、2026-12-24 00:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目）を送る。Swap ログの in/out × DefiLlama 実価格 − 実測ガス（window 300 blocks・300 秒、×288.0 で 24 時間換算）（呼び出し先 0x8c0d0f3b753be6eefbb9a6b4545955fe465e6e1a）
- 直近24時間：864.0 回、推定利益 0.0077 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x787acdaf71e9f4e136cc60ec4a36afae3853bca4b21bf545f278b37ba7cc404d, 0xb5142ae34e12dcc10f9fa5cd255f75d6fbc47e4b1eafdb4124a360fa09542a14, 0x33e16d4c92743d2b5b167de9d4f57bbd96668ad67631a31e7a9278bcedce6c10
- 出典：scout 単位 ds_scout_thin_backrun_plasma の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
