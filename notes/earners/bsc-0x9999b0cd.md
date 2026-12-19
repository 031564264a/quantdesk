# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-20 06:45 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：3 回、推定利益 0.2522 ドル、平均ガス代 0.0 ドル
- 速さ勝負：unknown
- 証拠の取引：0x48c732105e4a1a0f9800751ad5ddb41481c05e8af9ffe7d278578856145ba6af, 0x0c51830228c3c534cd9d16f2ddaf79f8dca39a5be58f46daffc2f2675fffed4b, 0xe8a8ffece2e4d8c306aada0a7ee528de39835ce135d79db2c8b504df187bb206
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
