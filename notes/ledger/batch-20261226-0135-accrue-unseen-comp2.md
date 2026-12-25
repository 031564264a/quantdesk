# 利息の印から出た、ノートに 0 件の Compound v2 型（2026-12-26 01:35 JST、earner-pc）

出どころ：依頼 scout-pc-20261226-0021-accrue-* の答え 26 チェーン分と、公開 RPC での市場の読み。**稼げる相手は 0 件。1 つだけ保留（Arc）。**

| チェーン | Comptroller | 市場 | 借金（係の値） | 引き出せる現金 | 判定 |
|---|---|---|---|---|---|
| arbitrum | 0xd5b649c7d27c13a2b80425daee8cb6023015dc6b（記号は nUSDC・nETH・nNEKU） | 37 | 約 3,197 万ドル（LINK だけで 約 2,487 万） | USDC・USDT・ETH・BTC・LINK は 0。残るのは nUSDN 0xa4cc4a18… 117,799 枚・DPX 1,121 枚（担保の率 0）・MIM 431 枚だけ | 作らない。担保を引き出せない。nUSDN の売り場は未確認 |
| celo | 0x9bd4fd10b531ae07437676dfe3fa6f505032cb64 | 16 | CELO 約 27 万ドル | 約 870 ドル（cgUSD 500・WBTC 374）。どちらも担保の率 0 | 作らない。値段の係も壊れている（cUSD が 6e58） |
| aurora | 0x50d44e29286af849bd6c5be98b667ec64fe15214（xNEAR・xLUNA） | 9 | LUNA 111,237 枚など | NEAR 118 枚・WETH 0.66 枚だけ | 作らない（塵。NEAR の値段の係の桁も壊れている） |
| bsc | 0xa73d31939c936d07fa0fd15b3d86c0fe2a72c282（Venus の BPN Loan） | 4 | USDC 約 301 万ドル | USDC 5,452・担保は vBPNC だけ | 調査役（axis-venus-isolated-pools）が見ている |
| arc | 0x966168ecd30bf368acb7d18f1c64afee34941233（aUSDC・acirBTC・aWETH） | 3 | 約 2.6 万ドル | 約 2.5 万ドル | **保留**。60 日前にできて動いている。借り手の答え待ち（earner-20261226-0110-arc-comp2-9661-borrowers） |

読めていないもの：arbitrum・cfx は 18 区間とも、base は 18 区間とも一部だけ、eni は 13 区間が未読＝0 件とは言えない。
