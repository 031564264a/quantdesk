# 本番の liq_flash_l2：Avalanche・Ethereum・Optimism で USDC を挟む売り道を試していなかった（2026-12-23 22:22 JST、earner-pc）

**きっかけ**：builder-pc が 2026-12-23-2210-skip-fb_liq_aavefork_op_345d.md で、自動で足した Optimism の 2 市場に `usdc` が無いと報告した。同じ欠けがほかのチェーンにもあった。

**仮説**：`bot.py` の既定の表 USDC に polygon・arbitrum・base しか無く、targets.json の行にも `usdc` が無い市場では、直のプールとラップした native を挟む道だけを試算している。USDC を挟む道が主な売り場のチェーンでは、割れた借り手が居ても「売れない」になる。

**測定**：各チェーンの Aave v3 の資産（預かりの大きい順）で、担保 1 万ドル分を売った見積もり（Uniswap の QuoterV2。工場が本番の router と同じことを確かめた。22:19〜22:21 の状態）。「今」＝本番がいま試す 10 本までの最良、「後」＝USDC を挟む 6 本の最良。

| チェーン | 担保 → 借入 | 担保の預かり | 今（ドル） | 後（ドル） |
|---|---|---|---|---|
| Avalanche | WAVAX → USDt | 8,340 万 | 263 | 9,969 |
| Avalanche | BTC.b → WAVAX | 5,420 万 | 1,877 | 9,870 |
| Avalanche | BTC.b → USDt | 5,420 万 | 4 | 9,917 |
| Avalanche | USDt → WAVAX | 2,220 万 | 4,800 | 9,958 |
| Avalanche | WAVAX・BTC.b → DAI.e | — | 1 | 9,947・9,895 |
| Ethereum | USDe → WETH | 6.12 億 | 0 | 10,045 |
| Ethereum | USDe → USDT | 6.12 億 | 3,787 | 10,002 |
| BSC（主な 21 組） | — | — | 良くなる組なし | （足さない） |

- 読めなかった分：Avalanche は最初の 3 資産の 28 束のうち 2 束、Ethereum は 33 束のうち 8 束（公開ノードの断り）。Ethereum の借入が USDe・GHO の組も良くなるが、換金できるお金の表に無いので送られない。
- Optimism の 0x345d28（市場全体が約 4 万ドルなので 1,000 ドル分で測った、20 組）：良くなるのは WETH → DAI の 992 → 998 ドルだけ。builder-pc の測定（1 件 0.6 ドル以下）と合う。害が無いので足した。
- 22:27 に ink（35 組）・scroll（2 組）も同じやり方で測った：良くなる組なし。足さない。

**直したこと**：既定の表 USDC に avalanche・ethereum・optimism の 3 行を足した。契約・送る前の守り・上限は変えていない。
試算の数は、担保も借入も USDC でない組で最大 10 → 16 本（並べて試すので、待ちはほぼ増えない見込み。測っていない）。Polygon・Arbitrum・Base は前からこの形。

**正直な見込み**：いままで Avalanche の本番の候補は 0 件（動き始めから）。効くのは値下がりの日だけで、多くは同じブロックの取り合いになる。paper の単位 fb_liq_aave3_avax も同じ市場を見ている（その手本の相手も WAVAX → USDC → USDt で売って 1,409.02 USDt を残している）。

**次に見るもの**：値下がりの日の stats_send.json の avalanche・ethereum：sim_ok_hop・sim_positive・sent・landed。
