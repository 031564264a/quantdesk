# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-21 08:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：8 回、推定利益 1050.0442 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x9b1605455a567413f1d353582ff46025dbfceffe0ef2b22ba5a731f4552cdbc3, 0xd0014298800690800940aab40e7f7e5221d04c8190a75fcc1497361f3f0d4b4b, 0xd15f8d5ca160b86d8e3aa64d4c2cfe93382320b88c2455358e07970e45198be3
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
