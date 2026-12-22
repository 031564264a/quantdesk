# ink 0x1af3c165c39cbdb3de489d9ab1dc5469685f4291（scout: ds_scout_thin_backrun_ink_soneium、2026-12-22 16:30 JST 更新）

- 手口：thin-pool backrun: 同一ブロック内で同じプールに逆方向の Swap（2本目以降）を送る。送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 300 blocks・300.0 秒、×288.0 で 24 時間換算）（呼び出し先 0x50c4e75a512f2a14a7b304787adf79c4531a5909）
- 直近24時間：288.0 回、推定利益 0.0764 ドル、平均ガス代 0.000955 ドル
- 速さ勝負：yes
- 証拠の取引：0x4ed7e290ab5490605f7a1f55ab296f05bc4614e18f1bf26f53e11eb862b2e90c
- 出典：scout 単位 ds_scout_thin_backrun_ink_soneium の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
