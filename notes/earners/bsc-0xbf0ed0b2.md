# bsc 0xbf0ed0b210e94bc4a96484c56b56bec49343401d（scout: ds_scout_dex_swap_bnb、2026-12-20 19:00 JST 更新）

- 手口：同一 tx で複数プールを跨ぐ Uniswap v3 型スワップ。tx 前後の WBNB/USDT/USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの送信者（アトミック裁定/MEV の疑い）（呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc）
- 直近24時間：1 回、推定利益 0.6582 ドル、平均ガス代 0.009133 ドル
- 速さ勝負：unknown
- 証拠の取引：0x7de54b32cb0936e70bbc71c0f79fc9276361078ed1cbfac9c0bb99b6c1575f69
- 出典：scout 単位 ds_scout_dex_swap_bnb の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
