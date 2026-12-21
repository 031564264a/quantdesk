# bsc 0xc54be0b2bed4f50b3529bb02c9de8d2af82ee0db（scout: ds_scout_dex_swap_bnb、2026-12-21 12:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xb300000b72deaeb607a12d5f54773d1c19c7028d）
- 直近24時間：1 回、推定利益 0.8317 ドル、平均ガス代 0.032771 ドル
- 速さ勝負：unknown
- 証拠の取引：0xe0d6663bab452ec1ea325c714f24d07db370386b11a4d8920d1c5a03409d429f
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
