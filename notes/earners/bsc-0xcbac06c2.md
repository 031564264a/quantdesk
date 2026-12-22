# bsc 0xcbac06c219a2d13622fdd1219a6732249a4f4226（scout: ds_scout_dex_swap_bnb、2026-12-22 18:15 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0xb300000b72deaeb607a12d5f54773d1c19c7028d）
- 直近24時間：1 回、推定利益 0.5067 ドル、平均ガス代 0.014594 ドル
- 速さ勝負：unknown
- 証拠の取引：0x8ebfceac024b74005b6ca4bda920fa0a24eb2d4af67a47725b661886cc26806d
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
