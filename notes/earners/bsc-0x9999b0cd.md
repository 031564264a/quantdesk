# bsc 0x9999b0cdd35d7f3b281ba02efc0d228486940515（scout: ds_scout_dex_swap_bnb、2026-12-25 20:29 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x9999b0cdd35d7f3b281ba02efc0d228486940515）
- 直近24時間：10 回、推定利益 427.1289 ドル、平均ガス代 0.0 ドル
- 速さ勝負：yes
- 証拠の取引：0x5279eb3aec63cd75d9ce85c484948dc25691292ec081db5d426f3340f849b169, 0x75dbdfdc2d0ea1f8154ea6333e26e1bec129b22bbebe52346fa993c306b8c088, 0x7e3ad276c8b7ae60e228ab4baeaf50b4ded7d819cfa4f5607ecf29bd5e1cdfd8
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
