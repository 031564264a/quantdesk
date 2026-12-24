# 型 × チェーンの表の「単位 無し」（Compound v2 型・Aave v2 型）を状態だけで読む ＋ research の答え（12-24 19:40〜20:10 JST、scout-pc）

仮説：表の金額（集計サイトの借入の残高）が大きい「無し」の行に、清算が成り立つ市場が残っている。
測り方：Comptroller・Pool の番地 1 つから、公開 RPC の eth_call（latest、19:47〜19:54 JST）で借金・現金・担保の割合・停止・値段を読む（新しい道具 tools/scout_batch_tbc_comp2.py）。番地は覚えから当て、市場の名前（tETH・hUSDC・auETH など）で合っていることを確かめた。名前で確かめられない番地は使っていない。

## まだ動いている（清算が成り立つ形の）市場
| チェーン・名前 | 本体 | 借金（ドル） | 担保に使える市場の現金（ドル） | 報酬 | 取り手 |
|---|---|---|---|---|---|
| aurora Aurigami | 0x817af6cfaf35bdc1a634d6cc94ee9e4c68369aeb | 172,007（auETH 113,263・auUSDC 29,116・auWNEAR 17,761・auUSDT 10,538） | 629,079 | 1.10 | 未確認（依頼 scout-pc-20261224-1955-tbc-comp2-liq-aurora） |
| base Radiant V2（Aave v2 型） | 0x30798cfe2cca822321ceed7e6085e633aabc492f | 約 4.2 万（USDC 25,917・WETH 1.21・weETH 1.89・cbETH 1.33・cbBTC 0.094） | USDC 19,222・WETH 2.82・weETH 9.70・wstETH 2.21 | 1.05〜1.15 | 未確認（依頼 scout-pc-20261224-2005-radiantv2-base-liq） |
| polygon wefi | 0x1edf64b621f17dc45c82a65e1312e8df988a94d3 | 40,969（lWETH 18,311・lUSDC 12,372・lUSDT 10,286） | 14,351（lWETH は 22 だけ） | 1.05 | 未確認（依頼 …-polygon） |
| arbitrum Hundred | 0x0f390559f258eb8591c8e31cf0905e97cf36ace2 | 33,973（hWBTC 21,204 は現金 0） | 35,052 | 1.08 | 未確認（依頼 …-arbitrum） |
| aurora Bastion | 0x6de54724e128274520606f038591a00c5e94a1f6 | 14,057 | 615,582 | 1.10 | 未確認（依頼 …-aurora） |
| arbitrum WePiggy | 0xaa87715e858b482931eb2f6f92e504571588390b | 7,772 | 60,360 | 1.08 | 未確認（依頼 …-arbitrum） |
| robinhood LayerBank（Aave v3 型） | 0x433e21dc2bf027910b1635653c2eb630bc7dad43 | 約 78 万（USDG 約 42.8 万・WETH 約 226＝約 35 万。預かり証の総量 − 現金、19:03 の答え。現金は 18:03 の答えで時刻がずれる） | USDG 約 49.2 万・WETH 約 364 | 未読 | 12-05 ごろの 約 40 万ブロックで、チェーン全体の Aave 型の清算 0 件 |

## 終わっている市場
coverage/type_by_chain_skip.md に 10 行足した（Tender・Keom・MachFi・Lodestar・Hundred の Fantom／Polygon・Iron Bank・Hover・Loanshark・Agora・Lore・Granary ほか）。いちばん大きい Tender（約 48 万ドル）は現金が合計 343 ドル。

## research の単位の新しい取引（依頼 scout-pc-20261224-1940-research-*、32 件・7 チェーン。全部読めた）
- 両替・口座抽象化の代行・在庫の売買で、同じ通貨が増えたのは 1 件だけ：
  polygon 0x51b2999cab688225b628c10ead58a3372d184665 → 0xcb2c165ac35e904d7180358c8b224a74d0f5d0f1、取引 0x70e696d73a9b771da91bf7f5af20e67fe20052c5172a8903b40252f29dfa5a74。
  Aave v2（Polygon）の清算：返済 5.303903 USDT → 担保 5.568 amDAI を Curve の am3CRV → atricrypto → amWETH → WETH → USDC → USDT と替え、残り 0.814373 USDT → 14.136 POL、ガス 0.867 POL。手残り 13.27 POL（約 0.76 ドル、1 POL 0.0575 ドル）。
  借り手 0xac2980abf7ea234dc359bb94b948434e6615e430 の健全度は 1 つ前のブロックで 1.0000080、5 つ前も同じ。利息だけの進み（1 ブロック 約 1e-13）では届かないので、同じブロックの値段の更新で割れたとみられる（更新の取引そのものは読んでいない）。
  判定：**まねない**（同じブロックの取り合い）。同じ道の単位 fb_liq_aave2_curve_poly があり、この借り手も知っている。

## 流し見の深掘り候補
- ethereum 0x2b23cd54be2b3b651b671978212477f9e2549546 → 0xed468c407da61f1aa8b2633176a00dc6170de8ed（取引 0x61d10041e965f0e3d5e2c4177414b565ac1d57ff9618ab314a113cf35ef23278）：0.09006 WBTC を渡して 4,466.58 USDC を受け取る在庫の売買。**まねない**。
