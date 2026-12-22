# bsc 0x99cd1e5d734ef30eb03a19b5e2448dafa694ada8（scout: ds_scout_dex_swap_bnb、2026-12-23 06:46 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x1a3304cbef66de00fbe1548cc4c6585ad22fbcff）
- 直近24時間：1 回、推定利益 100.2838 ドル、平均ガス代 0.020063 ドル
- 速さ勝負：unknown
- 証拠の取引：0xb2f688336fe82ce6a65076229e2c91bb054a104f579032e5c615fb39ab2740b5
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
