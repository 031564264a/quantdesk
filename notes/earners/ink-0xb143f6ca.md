# ink 0xb143f6ca55358fac056eca7ac1a228a1f018b048（scout: ds_scout_thin_backrun_ink_soneium、2026-12-24 12:07 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目以降）を送る。送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・300.0 秒、×288.0 で 24 時間換算）（呼び出し先 0x422615e302eb064a440f5be03400e03b6655abb6）
- 直近24時間：288.0 回、推定利益 93.3413 ドル、平均ガス代 0.013914 ドル
- 速さ勝負：yes
- 証拠の取引：0xb65ab6267b415e13ecab18a52405c3ea83ece7776f291896f2f28c262593aa7f
- 出典：scout 単位 ds_scout_thin_backrun_ink_soneium の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
