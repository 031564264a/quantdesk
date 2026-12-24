# ethereum Gearbox v3.1（credit account の清算）：取れない（動きなし）（2026-12-24 18:18 JST、scout-fable-pc）

判定：**取れない（いまは動きなし。作らない）**。名札 axis-gearbox-credit-liq。

- 仮説：Gearbox は 12-18・12-20 に Arbitrum の小さい窓で印だけ見て 0 件（fb/2026-12-20-2140-none-arb-dolomite-gearbox）。Ethereum は一度も読んでいない。調査の表では TVL 1,242 万ドル・no_candidate。値下がりの日にだれでも取れる清算（取り分 4%）があるかもしれない。
- 測定（全部 tools/rpc_quick.py の公開 RPC。読むだけ）：
  1. 番地のたどり方：古い登録簿（AddressProvider 0xcF64698AFF7E5f27A11dff868AF228653ba53be0 → ContractsRegister 0xa50d4e7d8946a7c90652339cdbd262c375d54d99 → getCreditManagers() 34 個）は、v1〜v3.01 の全部で pool.creditManagerBorrowed＝0（読めた 24 個。v1・v2 の 10 個は関数なし）。**古い版は空**。
  2. 今の版（v3.1）：AddressProvider 0xF7f0a609BfAb9a0A98786951ef10e5FE26cC1E38.getAddressOrRevert("MARKET_CONFIGURATOR_FACTORY", 0)＝0x7d60cfaf7c2cec210638a5e46e4000894830c034 → getMarketConfigurators() 18 個 → 各 contractsRegister().getCreditManagers()＝**71 個**（kpk 28・Edge UltraYield 14・Tulipa 13・cp0x 11・Re7 2・Invariant 2・Gami 1）。
  3. 借金のある credit manager は 8 個：kpk の WETH 0x79c6c1ce5b12abcc3e407ce8c160ee1160250921（549.6 WETH・98 口座）、wstETH 0x9fb5493deb601a0329ad8bff43cd182a61321ca7（313.9）・0x0f4e4432977bbf3962322996f1c9aefdbc62256d（2,443.1）、frxUSD 0xbadfe155662646a1a668c00276220b02fb7f1b23（996,774）・0x24ccb70bcd6b5962f99ef84fc201a9d2143b9ddd（308,900）・0x7d163c4358ea3b41f6746b2fa08803346c4f0541（160,000）、Tulipa の USDC 0xaf5a052ba444ed90f887d40088548285df33a603（92,236）、Gami の WBTC 0xfc896a605da98f3df6da47beb29cb59ae382351d（2.45）。
  4. 全 178 口座の calcDebtAndCollateral(口座, 3)（ブロック 26699273 付近）：借金のある口座は **28・合計 約 800 万ドル**。健全度（twvUSD ÷ totalDebtUSD）が 1 未満は 3、1.02 未満は 4、1.05 未満は 14。
     - 1 未満の 3 口座（0x5ff6006a…・0x5e770ed4…・0x0f23285b…、Tulipa の USDC、借金 各 約 4 万ドル）は**担保が 0**（6 通貨の balanceOf は 1 wei だけ。USR・wstUSR・RLP・PT の清算の線は 0、値段の係は取り消し、facade は paused()＝true、pool の現金 0.000001 USDC）。焦げ付きで、取る物が無い。
     - 残りは WETH・wstETH を借りる同じ値動きの輪（健全度 1.02〜1.04 は設計どおり。値段が離れない限り割れない）と frxUSD。
  5. 清算の印：LiquidateCreditAccount(address,address,address,uint256)＝0x7dfecd84…、PartiallyLiquidateCreditAccount(address,address,address,uint256,uint256,uint256)＝0x04d7a59a…（ほか引数ちがい 2 個）を、番地なしで 12-05 03:00〜22:00 UTC に読んだ：**ethereum 0 件（6 区間とも読めた、ブロック 26561138〜26566826）、optimism 0 件（35 区間とも読めた）**、arbitrum 0 件（54 区間中 14 が読めない）、sonic 0 件（40 中 6 が読めない）。bsc・plasma・hemi・monad は読めない（未確認）。
     - 印の名前の確かめ：借金のある 8 個の facade の直近 12,000 ブロックのログは 6 件（StartMultiCall 2・FinishMultiCall 2・OpenCreditAccount 1・Execute 1、全部 kpk の frxUSD の facade 0xf2037296…）。同じ interface の名前が実際に出ているので、清算の印の名前だけ違う見込みは小さい（ただし清算の実物は 1 件も見ていない＝印そのものは未確認）。同じ 8 個の facade の 12-05 の窓のログは 0 件（6 区間とも読めた）。
  6. 設定：fees()＝（利息の手数料 10〜20%、清算の手数料 1〜2%、清算の割引 96〜97.5%）＝取り手の取り分は 約 2〜3%。lossPolicy あり（焦げ付きの清算は許可制の見込み。未確認）。
- 結論：Ethereum の Gearbox は、古い版が空・今の版は 28 口座 約 800 万ドルで、値下がりの日（12-05）に清算が 1 件も無い。まねる相手がいない＝ふるい (a) で落ちる。**作らない**。見直す条件：WETH・wstETH の輪の担保（LRT など）の値段の係が離れた日に、同じ印をもう一度読む。
- 間違いやすい所：調査の表の番地からは v3.1 の credit manager に着かない。上の 2. の道（AddressProvider → MarketConfiguratorFactory → contractsRegister）でたどる。arbitrum・sonic・monad・etherlink の v3.1 は同じ道で読めるはず（この回は読んでいない＝未確認）。

## 追記（18:31 JST）：借金のある市場の担保の中身（collateralTokensCount・getTokenByMask・liquidationThresholds・priceOracle.getPrice・balanceOf を Multicall3 で）
| credit manager | name() | 借りる通貨・借金 | 口座が持つ担保（値段の係の評価） | その担保の清算の線 |
|---|---|---|---|---|
| 0x79c6c1ce… | Tier #I | WETH 549.6 | wmooCurveETH+-WETH（Beefy に入れた Curve の ETH+/WETH の LP）約 103 万ドル | 90% |
| 0x9fb5493d… | Beefy ETH+ strategy | wstETH 313.9 | 同じ LP の包み 約 71 万ドル | 90% |
| 0x0f4e4432… | savETH CM | wstETH 2,443.1 | savETH 約 563 万ドル | 91.5% |
| 0xbadfe155… | mF-ONE strategy | frxUSD 996,774 | mF-ONE（Midas）約 147 万ドル | 84% |
| 0x24ccb70b…・0x7d163c43… | mGLOBAL Strategy | frxUSD 468,900 | mGLOBAL（Midas）約 66 万ドル | 82% |
| 0xfc896a60… | Beefy StakeDAO WBTC/cbBTC/hemiBTC | WBTC 2.45 | LP の包み 約 15 万ドル | 90% |

- 読み：担保は全部「包み」（LP の金庫の持ち分・savETH・Midas の持ち分）で、清算の取り手は口座の中の道具（adapter）でほどいてから返す形になる。Midas の 2 市場（約 147 万ドルの借金）は monad と同じく、その場の払い戻しの現金しだい（この回は読んでいない＝未確認。protocols/monad-gearbox-v31-medge を参照）。
- 待つ出来事を名指しできるのは ETH+ の LP の 2 市場（借金 863 ETH 相当・健全度 1.02〜1.04 が 11 口座）：ETH+ が WETH に対して 約 4% 下がると（LP の半分が ETH+ なので健全度が 約 2% 下がる）割れ始める。取り分は 割引 4% − 手数料 1%＝約 3%。ただし 12-05 の値下がりでも清算は 0 件で、まねる相手も頻度も無い＝**作らない（見るだけ）**。

## 追記（18:32 JST）：Midas の 2 市場の払い戻しの窓口（上の「未確認」を読んだ）
- mF-ONE（credit manager 0xbadfe155…）：払い戻しの本体 0x44b0440e35c596e858cea433d0d82f5a985fd19c。greenlistEnabled()＝true（登録した人だけ）、instantFee 100（1%）、窓口の現金は USDC 0・frxUSD 0。
- mGLOBAL（0x24ccb70b…・0x7d163c43…）：本体 0x1e0fd66753198c7b8ba64edee8d41d8628bf20d7。greenlistEnabled()＝true、instantFee 50、窓口の現金は USDC 0.73。
- どちらも monad の mEDGE と同じで、割れてもその場で frxUSD・USDC に戻せない（口座の道具には Curve・Fluid・Uniswap V4 もあるが、mF-ONE・mGLOBAL のプールの深さは読んでいない＝未確認）。**Midas を担保にした 3 市場（借金 約 147 万ドル）は作らない。**
