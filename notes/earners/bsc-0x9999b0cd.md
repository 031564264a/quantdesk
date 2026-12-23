# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-23 21:34 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：12 回、推定利益 7.8482 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x4a7d8293fe20fcdcfdca5fd10d687ef0f6a1264365488075632d2ea0dc06f088, 0x60a3699460716f4ce104d9b96ca59c9a884e59c6df6cd1868560fa67152f7850, 0xc1f891edbb164c06c526e1f7d167dc6f23c549f89544f455441809918569cebc
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
