# optimism 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d（scout: ds_scout_dex_swap_optimism、2026-12-14 08:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：5 回、推定利益 0.0002 ドル、平均ガス代 1e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x777ce379217dd970293ae308a42ea4a483797893065c9776b47f559130464dd5, 0x430860a9983921a56160f4b678f9cf07234a1bd98c6f66fb274c944a773674de, 0xb0e402e03cfbe0bbc9c84459c56484de5a61a3bda730334d544b0cd6ed940309
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）

- 判定（Opus 2026-12-14 08:25 JST）：**未確認・数字は使えない**。scout は tx.from の WETH/USDC の増減だけを数え、同じ取引で出ていった他のトークン（ARB・USDT など）を引いていない。8121ドル・1675ドルの例は他のトークンを WETH/USDC に替えた普通のスワップとして説明でき、裁定の利益ではない。全トークンの増減で測り直すまで、まねる相手の根拠にしない。
