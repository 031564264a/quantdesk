# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-22 04:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：3 回、推定利益 913.6445 ドル、平均ガス代 0.0 ドル
- 速さ勝負：unknown
- 証拠の取引：0xd15f8d5ca160b86d8e3aa64d4c2cfe93382320b88c2455358e07970e45198be3, 0x6ef4c63b467c84ab48ab3bad93104ae2bc958757645762827033f25a30435272, 0xa5a8eec50e4dab1f62cdbaf456581f187492b6e6411785d1c62d41b9ce5236ed
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
