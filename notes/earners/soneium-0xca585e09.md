# soneium 0xca585e09df67e83106c9bcd839c989ace537bf95（scout: ds_scout_thin_backrun_ink_soneium、2026-12-23 07:16 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目以降）を送る。送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・600.0 秒、×144.0 で 24 時間換算）（呼び出し先 0xad2d625aeb40f92d6239e85984aedd3545360a11）
- 直近24時間：144.0 回、推定利益 0.6806 ドル、平均ガス代 0.009152 ドル
- 速さ勝負：yes
- 証拠の取引：0xc3c8fa5b151f36117a4279a033e478d2c79c68234358aa6bbc2c11e8bddbbe50
- 出典：scout 単位 ds_scout_thin_backrun_ink_soneium の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
