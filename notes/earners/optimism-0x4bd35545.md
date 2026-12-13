# optimism 0x4bd355458b34ff51a80f3b21e40cf006f162b355（scout: ds_scout_dex_swap_optimism、2026-12-14 08:31 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：7 回、推定利益 0.0001 ドル、平均ガス代 4e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x45298137e40a1e58cd134da6dfb326cacf3de6a1ec5a619ed6bc3c3b5a033c54, 0xec883994b0cf1c5b41e39fc0c248f6b312831d50de81f1052f41ef9685fcce44, 0x02823201fbeedb3fc55ce031dfd6141156cb0b5525486d80d4657335d4177e8d
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
