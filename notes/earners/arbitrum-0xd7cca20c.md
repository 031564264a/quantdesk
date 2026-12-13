# arbitrum 0xd7cca20cdfe3755cd0b449422b2c8c20e239e846（scout: ds_scout_dex_swap_arbitrum、2026-12-14 08:14 JST 更新）

- 手口：multi-hop DEX swap (Uniswap v3-style Swap + Transfer accounting)（呼び出し先 ）
- 直近24時間：2 回、推定利益 1675.77 ドル、平均ガス代 0.04644 ドル
- 速さ勝負：won
- 証拠の取引：0x4756f8756e744dcf5e44c11ce76cf9c58a6fb1fddbddb3d2f4c76ae3ba74726e, 0x89c866a955623203d8f6d7f0d87f7ce9c492e73943bc7b386c3f00bd1797ac17
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）

- 判定（Opus 2026-12-14 08:25 JST）：**未確認・数字は使えない**。scout は tx.from の WETH/USDC の増減だけを数え、同じ取引で出ていった他のトークン（ARB・USDT など）を引いていない。8121ドル・1675ドルの例は他のトークンを WETH/USDC に替えた普通のスワップとして説明でき、裁定の利益ではない。全トークンの増減で測り直すまで、まねる相手の根拠にしない。
