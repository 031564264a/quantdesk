# ink 0x1eaa95e81c890110d6c37fbcf94caafa03782d28（scout: ds_scout_thin_backrun_ink_soneium、2026-12-23 18:04 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目以降）を送る。送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・300.0 秒、×288.0 で 24 時間換算）（呼び出し先 0xa8514e3bc7b6730170a00b3c0be438ca9e7308c7）
- 直近24時間：288.0 回、推定利益 7.7647 ドル、平均ガス代 0.065713 ドル
- 速さ勝負：yes
- 証拠の取引：0x3a2b8c81afbdf409880f336e71ff7c49884ebd6d7b8572d6a4573c6f329abe9a
- 出典：scout 単位 ds_scout_thin_backrun_ink_soneium の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
