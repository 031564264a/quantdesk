# optimism 0x782df99676f014b6fd6000626073c78dba205d2e（scout: ds_scout_dex_swap_optimism、2026-12-24 06:34 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：1 回、推定利益 2822.7919 ドル、平均ガス代 0.005321 ドル
- 速さ勝負：unknown
- 証拠の取引：0xf227ebb1b15dd737c086886f0c4b4d450801b5bc21755ea89d1abb84cc0bfb9b
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
