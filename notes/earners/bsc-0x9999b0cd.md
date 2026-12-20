# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-21 02:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：9 回、推定利益 1049.9128 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x6aa17810ada11b5f70ad0111803fa4888db1bc4106129ddcd62e4daae9d08fd7, 0x9b1605455a567413f1d353582ff46025dbfceffe0ef2b22ba5a731f4552cdbc3, 0xd0014298800690800940aab40e7f7e5221d04c8190a75fcc1497361f3f0d4b4b
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
