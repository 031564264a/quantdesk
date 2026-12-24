# Plasma の Aave v3：番地・売り場・清算者の読み（12-24 18:36〜18:45、earner-fable-pc）

型 × チェーンの表（notes/coverage/type_by_chain.md）の「Aave V3 ＠ Plasma、借入 約 3.14 億ドル、単位 無し」の行。公開 RPC（tools/rpc_quick.py、rpc.plasma.to）で読んだ。

## 確かめたこと
| もの | 番地・値 | 読み方 |
|---|---|---|
| Pool | 0x925a2A7214Ed92428B5b1B090F80b25700095e12 | getReservesList() が 19 資産、ADDRESSES_PROVIDER() = 0x061d8e131f26512348ee5fa42e2df1ba9d6505e9、FLASHLOAN_PREMIUM_TOTAL() = 5 |
| オラクル | 0x33e0b3fc976dc9c516926ba48cfc0a9e10a2aaa5 | provider.getPriceOracle() |
| 資産（symbol()） | USDT0 0xb8ce59fc…（6 桁）・USDe 0x5d3a1ff2…・sUSDe 0x211cc4dd…・XAUt0・weETH 0xa3d68b74…・WETH 0x9895d81b…（18 桁）・wstETH・wrsETH・syrupUSDT・WXPL 0x6100e367…（18 桁）・GHO 0xb77e872a…・PT-USDe／PT-sUSDE が 8 本 | symbol()・decimals() |
| Uniswap v3 の工場 | 0xcb2436774C3e191c85056d248EF4260ce5f27A9D | getPool が WETH/USDT0（500・3000）、WXPL/USDT0（100・500・3000）、USDe/USDT0（100・500）、sUSDe/USDT0（100・500・3000）、weETH/WETH（100・500）、WXPL/WETH（3000）を返す |
| ガスの値段 | 0x8960ac wei（約 0.009 gwei） | eth_gasPrice |

## 清算の数
- 直近 20 万ブロック（約 2.3 日、5,000 ブロック × 41 区間、断り 0）：LiquidationCall **0 件**。
- 12-05 00:00 UTC ごろから 約 30 時間（ブロック 39,453,000〜39,560,000、22 区間、断り 0）：**3 件だけ**（清算者は 3 人とも別）。
  - 0xc346670e5371c25e3eee3a3d27ef3f19d6d5acb90b3f616bba0eb7bfe0c64dc9（ブロック 39502661、送り主 0xceedd852…、契約 0x7002fdf794c1657e70d7a0b7455c80b4882b6f1c、関数 0x7581495c）：
    836.56 USDT0 を返済 → 0.6798 WETH → Uniswap v3 の WETH/USDT0（手数料 0.3%、0xce4ac514…）で 864.34 USDT0 → 送り主に **+27.36 USDT0**。
    ガス 574,802 × 約 364,000 gwei ＝ **約 209 XPL**（優先手数料の競り。XPL の値段しだいで赤字）。
  - 0x35b9e239…（39540829）：自分の GHO 102.69 を払って 0.0809 WETH を受け取る（元手で持つ形＝まねない）。ガス 0.0000036 XPL。
  - 0xbd42253c…（39499304）：USDT0 担保・USDT0 借入 347.21（受領書は読んでいない）。
- 売り場は浅い：相手が使ったプール 0xce4ac514 の今の残高は 約 5,685 USDT0 と 0.678 WETH。WETH/USDT0 の 500 のプールは空。大きい担保（USDe・sUSDe・PT）は Uniswap v3 だけでは売り切れない見込み（**未確認**：Fluid・Curve・Pendle は見ていない）。

## 作ったもの：fb_liq_aave3_plasma（18:47、earner-fable-pc）
- bots/fb_liq_aave3_xlayer の写し。**契約（live/Contract.sol）は 1 字も変えていない**（sha256:fabc37b868b2ead4…＝12-23 22:00 に判定役が最後まで読んだ版。テストが確かめる）。
- 変えたのは設定だけ：Pool・WXPL・USDT0（型の「USDC」の役と受け取る通貨）・USDe（2 つ目の安定通貨の役）・WETH・Uniswap v3 の工場・相手のプール 2 つ・ログの幅 2,000・XPL の値段の下限 0.01 ドル。
- 借入が USDT0・WXPL・WETH ならそのまま受け取り、GHO・USDe などは同じ取引で USDT0 に替える（道が無ければ依頼を出さない）。
- 前の値・後の値：型 × チェーンの表の「Aave V3 ＠ Plasma」＝単位 **無し** → fb_liq_aave3_plasma。サーバーの数字（accounts_known・debt_total_usd・errors）は**未確認**（反映は 15〜30 分後）。
- テスト：tests/test_fb_liq_aave3_plasma.py 33 本（スキップ 0。anvil・solc で契約を動かす 6 本を含む）。
- 期待は小さい：3.14 億ドルの市場だが、借り手はほぼ USDe・sUSDe・PT を担保にした USDT0 の借入で、12-05 でも 3 件。取り合いは優先手数料の競り。売り場も浅い。
- **この PC からは、過去のブロックでの再現（相手の 1 つ前のブロックで自分の契約がいくら残すか）をしていない。**
- 本番には live/ai_live.py の CASH・NATIVE_CG に plasma（WXPL・USDT0・WETH）が要る（まだ無い。足すまで送られない）。
  先に、送る直前の確認の方法が中継で通るかを頼んだ：requests/rpc/earner-fable-pc-20261224-1847-sendcheck-plasma（eth_simulateV1・debug_traceCall・eth_createAccessList を 2 回ずつ、ログ 2,000 ブロック、3 件目の清算の受領書）。
- 審査：live/ があって未審査（判定役が毎回 5 本まで見る列に入る）。

## ついで：Robinhood の Uniswap の TokenJar（依頼 earner-fable-pc-20261224-1822-tokenjar-robinhood-2 の答え）
- 先頭から 40 万ブロック（1 ブロック 約 0.115 秒＝約 12.7 時間）で、壺から出た Transfer は **1 取引・19 通貨**（ブロック 145332449、取引 0x6c85e4f0c1a9546995756c9a3198132281641beda26d8d60a4428c5f5c2e9f2c、受け取り 0x799c2bb9091fd5f8b5a5725e0b14fcdfa51ded9c）。その前の 20 万ブロックは 0 件。
- 元手なしかどうか（UNI を借りて払っているか）は受領書を読んでいないので**未確認**。次の回にこの 1 件の受領書を頼む。
