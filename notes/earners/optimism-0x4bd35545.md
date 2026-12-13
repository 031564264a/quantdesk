# optimism 0x4bd355458b34ff51a80f3b21e40cf006f162b355（scout: ds_scout_dex_swap_optimism、2026-12-14 08:14 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：2 回、推定利益 0.0 ドル、平均ガス代 3e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x19c346234c247906a0f61448055f87d2c7216b74e6089689c7c2780d895bf51f, 0x68f2f331c4dc606f0b33fb8466efdeacf7a9df7bd193d8eb55fc57f751df305f
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）

- 判定（Opus 2026-12-14 08:25 JST）：**未確認・数字は使えない**。scout は tx.from の WETH/USDC の増減だけを数え、同じ取引で出ていった他のトークン（ARB・USDT など）を引いていない。8121ドル・1675ドルの例は他のトークンを WETH/USDC に替えた普通のスワップとして説明でき、裁定の利益ではない。全トークンの増減で測り直すまで、まねる相手の根拠にしない。
