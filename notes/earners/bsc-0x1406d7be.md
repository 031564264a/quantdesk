# bsc 0x1406d7beaf73849dbe998cd865cee7bb2f3b6a1e（scout: ds_scout_dex_swap_bnb、2026-12-20 17:00 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xb44446b0c8e56988c34f7ff73ae904982b5fdda5）
- 直近24時間：1 回、推定利益 63.2168 ドル、平均ガス代 0.01872 ドル
- 速さ勝負：unknown
- 証拠の取引：0x3f8a256510e3657ae79ba5b34c093ca34f66a3184cbbda19098c65a1dd403bf5
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
