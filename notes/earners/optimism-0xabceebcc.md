# optimism 0xabceebcc89004cef61c614b72afe5b12d71b0149（scout: ds_scout_dex_swap_optimism、2026-12-14 08:34 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：5 回、推定利益 0.0001 ドル、平均ガス代 7e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x380b099967985b4d80be92c93edca60a45908154c189e4e066fb965f9980b91d, 0x84cdf3ef0965a1a9d116786c7bb2b3711025ade1510f1c1fec19a5fb3fd2a429, 0xc1121e83361f1be878ab939f8857ec94181ea6a66d3860ba6981c7c62fc15e05
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
