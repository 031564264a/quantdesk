# arbitrum 0xf62b10b2a9c717f4a1e8a327d4494cf972aaa156（scout: ds_scout_dex_swap_arbitrum、2026-12-14 08:14 JST 更新）

- 手口：multi-hop DEX swap (Uniswap v3-style Swap + Transfer accounting)（呼び出し先 ）
- 直近24時間：1 回、推定利益 1.195 ドル、平均ガス代 0.22498 ドル
- 速さ勝負：won
- 証拠の取引：0x5dd52195b66e44134ae3758e721f09ab1b0cb480b76c5ccd45daeb8440813eb4
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）

- 判定（Opus 2026-12-14 08:25 JST）：**未確認・数字は使えない**。scout は tx.from の WETH/USDC の増減だけを数え、同じ取引で出ていった他のトークン（ARB・USDT など）を引いていない。8121ドル・1675ドルの例は他のトークンを WETH/USDC に替えた普通のスワップとして説明でき、裁定の利益ではない。全トークンの増減で測り直すまで、まねる相手の根拠にしない。
