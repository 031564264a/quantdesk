# optimism 0xf8f14c427485d26d2ec1b36edaeb171e36bd7ec3（scout: ds_scout_dex_swap_optimism、2026-12-14 08:14 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：3 回、推定利益 0.0001 ドル、平均ガス代 2.9e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x3c070397a7900ab5f4d010aa8dc6f662459c2c69266616f63e91b1d6697f6ab8, 0xfbcbe89e2ae659005a875bf8bf795851983392fecc712dd6eea268b650eef63c, 0xab7275bddcd15edba2da70801fb6b5726ed3b0a9658ce1cd478dda9ec4d6b9cf
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）

- 判定（Opus 2026-12-14 08:25 JST）：**未確認・数字は使えない**。scout は tx.from の WETH/USDC の増減だけを数え、同じ取引で出ていった他のトークン（ARB・USDT など）を引いていない。8121ドル・1675ドルの例は他のトークンを WETH/USDC に替えた普通のスワップとして説明でき、裁定の利益ではない。全トークンの増減で測り直すまで、まねる相手の根拠にしない。
