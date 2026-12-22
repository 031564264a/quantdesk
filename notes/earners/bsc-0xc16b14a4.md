# bsc 0xc16b14a4df90c04c7d28a96fd01efd6df3fc9b95（scout: ds_scout_dex_swap_bnb、2026-12-23 00:09 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x5994814f2c4040b863a0125a45de152a8c2a4dec）
- 直近24時間：2 回、推定利益 358.4663 ドル、平均ガス代 0.035652 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf92b5dcf76b64addd62cbf2041d132e99f66b2236486ee4696294a86488091a9, 0x636a11376216449b85556b331373d165b87daab8ed3791f409c2ac174e9f69ad
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
