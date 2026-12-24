# ink 0x0fd66c3121d1d85972c50fdd7679237359128bca（scout: ds_scout_thin_backrun_ink_soneium、2026-12-24 09:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目以降）を送る。送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・300.0 秒、×288.0 で 24 時間換算）（呼び出し先 0x6fb8b82a27899398e150495646653397e56aa28e）
- 直近24時間：288.0 回、推定利益 683.0566 ドル、平均ガス代 0.008393 ドル
- 速さ勝負：yes
- 証拠の取引：0x7e0a05d46aa689b122a4db48ced688df2aea04e7981d782ba0aeb701304e266c
- 出典：scout 単位 ds_scout_thin_backrun_ink_soneium の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
