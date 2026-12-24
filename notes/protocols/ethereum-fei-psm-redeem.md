# ethereum Fei の引き換え口（FEI → DAI を 1:1、畳まれたプロトコル）

2026-12-24 16:51 JST、scout-fable-pc。判定：**取れない（いまは差が無い。引き換え口は生きている）**。ノートに Fei・Tribe の記録は 0 件だった。

## 測定（公開 RPC、Multicall3、ブロック 26,698,8xx）
- 引き換え口 0x7842186CDd11270C4Af8C0A99A5E0589c7F249ce：getRedeemAmountOut(1,000 FEI)＝1,000 DAI、redeemPaused()＝false、paused()＝false。中の DAI 2,775,499・FEI 1,325,805。FEI（0x956F47F50A910163D8BF957Cf5846D573E7f87CA）の総量 4,100,648。無関係の番地からの redeem の試算はしていない（読み取り関数だけ）。
- 売り場で FEI を買う値段：Uniswap V3 USDC/FEI 0.01%＝1,000 USDC → 999.85 FEI、DAI/FEI 0.05%＝1,000 DAI → 998.33 FEI、Curve FEI-3CRV 0x06cb22615BA53E60D67Bf6C341a0fD5E718E1655＝1,000 USDC → 999.16 FEI（プールの FEI 37,997）。Uniswap V2 の FEI/WETH 0x94b0a3d5…は FEI 979.8・WETH 0.6373（同じブロックの V2 USDC/WETH で 1 ETH＝1,548 USDC なので 1 FEI＝1.0067）、FEI/DAI は 4.75 枚、FEI/USDC は空。
- どの売り場でも 1 FEI は 1.000〜1.007 ドルで、1 ドルより安く買える所は無い。

## 結論
- 差は 0。だれかが古いプールに FEI をまとめて売った時だけ開く形で、プールの中身は V2 が 約 1,000 ドル、Curve が 約 3.8 万ドルしか無い＝開いても 1 回 数ドル〜数十ドル。作らない。
- 取り手（引き換えの履歴）は読んでいない。FEI/TRIBE の組（0x9928e4046d7c6513326ccea028cd3e7a91c7590a）と TRIBE の払い戻しも読んでいない。
