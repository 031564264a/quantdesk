# fb_liq_hypurrfi_hyperevm：HyperEVM の HypurrFi Pooled（Aave v3 型）の清算（12-25 01:50、builder-fable-pc）

型 × チェーンの表（notes/coverage/type_by_chain.md）の「HypurrFi Pooled｜Hyperliquid L1｜1,800,741｜無し」を埋めた。paper の単位＋共有の実行契約の live.yaml（審査前・未デプロイ）。

## 仮説
HyperLend（同じチェーン・同じ Aave v3 型）の清算の型は、Pool と売り道を替えれば HypurrFi にも当たる。本番は共有の実行契約（デプロイ代なし）で組める。

## 測定（12-25 01:38〜01:50、tools/rpc_quick.py hyperevm。先頭のブロック 54,771,008）
| 何を | 呼び出し | 結果 |
|---|---|---|
| Pool の正体 | Pool 0xceCcE0EB9DD2Ef7996e01e25DD70e461F918A14b の ADDRESSES_PROVIDER() → 0xa73ff12d…5594 の getMarketId()・getPool() | "HypurrFi Mainnet"・Pool 自身。aToken の name() は「WHYPE Hypurr」など＝HypurrFi と確認 |
| 資産 | getReservesList()・getReserveData・オラクル 0x9be2ac1f…（BASE_CURRENCY_UNIT ＝ 1e8） | 19 資産。凍結していないのは WHYPE・USD₮0・USDC だけ（残り 16 は凍結。清算はできる） |
| 借金 | 各 variableDebt の totalSupply() × 値段 | 合計 約 161.9 万ドル（WHYPE 141.5 万・USDXL 4.8 万・wstHYPE 4.2 万・UBTC 3.1 万・USD₮0 1.7 万・USDe 1.6 万・USDC 1.5 万） |
| 担保 | 各 aToken の totalSupply() | WHYPE 205 万・kHYPE 173 万・wstHYPE 69 万・USD₮0 19 万（ドル）＝借金の 87% が「HYPE 系の担保で WHYPE を借りる」形 |
| フラッシュ | FLASHLOAN_PREMIUM_TOTAL()＝5、設定の 63 ビット目 | USDXL だけ止まっている。ほかは使える（Kaskad のような全部止めではない） |
| 清算のログ | LiquidationCall、53,000,000〜53,500,000（12-04 12:43〜12-10 UTC） | 136 件・清算者 12 者・返済の合計 約 3,368 ドル（いまの値段で換算）。100 ドル超は 7 件、最大 695 ドル。最初 53,022,690、最後 53,390,042 |
| 直近 | 同じ、54,711,008〜54,771,008 | 0 件（13 区間とも答えあり）。53,500,000〜54,711,008 は未確認（依頼 builder-fable-pc-20261225-0150-hypurrfi-liqs の答え待ち） |
| 清算された人のいま | 89 人の getUserAccountData | 借金が残るのは 79 人・合計 約 2,301 ドル。健全度 1 未満は塵だけ（0x243bcac7…：借金 0.199 ドル・担保 0.011 ドル・健全度 0.045） |

清算者（返済の多い順）：0x680f9ff9…（8 件・1,531 ドル）、0xbc7ac8e4…（31 件・699 ドル）、0xd61d4e62…（1 件・553 ドル）、0x429b6057…（6 件・172 ドル）、0x86885a82…（32 件・156 ドル）、ほか 7 者。

受領書（rpc_quick --tx）：
- 0x4aff41055f261ed28760c0a571f90c1869d773ece11b650c58474256ec2ea2c1（53036409、契約 0x680f9ff9…、送り主 0x1fe28f35…、関数 0x56d04439）：695.45 USD₮0 を返済 → UBTC 1,560,480 → UBTC/WHYPE 0.3%（0x0d6ecb91）で 11.917 WHYPE → Algebra 型（0xaad2e0b0）で 735.02 USD₮0 → **残り 39.57 USD₮0**。ガス 790,032・**0.3454 HYPE**（約 437 gwei）。
- 0xd46dea528a3ff4b0b754042ce3445c0c1b63049f80d0927f4c2e0f1d61ce4438（53079678、契約 0xbc7ac8e4…、関数 0xf056eaaa）：348.74 USD₮0 を返済 → kHYPE 6.2202 → 0x705d5dda で 6.3981 WHYPE → Algebra 型 0x20e6e73c で 361.68 USD₮0 → **残り 12.94 USD₮0**。ガス 0.0535 HYPE。
- 0x9fcb2ff6f165cc7d81622a249c007a71412781e04ec0cb174dd1616366e7da4e（53166715、契約 0x680f9ff9…）：UETH 0.19784 → 0x2091fd01 で WHYPE → **残り 0.7153 WHYPE**。ガス 0.3594 HYPE。
  ガス代は HYPE の当時の値段を読んでいないのでドルは未確認（いまの 61.4 ドルなら 21 ドル・3.3 ドル・22 ドル）。1 件の残りは 0.05 ドルより大きいので live/ を付けた。

売り場（プールのコードと工場を読んだ）：
- Uniswap v3 型（uniswapV3SwapCallback）：工場 0xff7b3e8c…（手数料 100・500・3000）、0x07e60782…（手数料 10・1200・1500）、0x32b9da73…（プールは小さい写しで、実体 0xa421f7aa… に uniswapV3SwapCallback。getPool(a,b,int24)）。
- Algebra 型（algebraSwapCallback、poolByPair）：工場 0xf77bd082…・0x5f95e92c…。
- kHYPE/WHYPE：Algebra 0xa83d60b1（残高 約 104 万ドル）・0xbe352daf（0.01%、約 45 万ドル）。USDC/WHYPE：0x6c9a33e3（約 1,293 万ドル）。USD₮0/WHYPE：0xbd19e19e（約 49 万ドル）。USDXL の売り場は見つからなかった。
- Morpho（0x68e37de8…）の残高：WHYPE 41.8 万枚・USDC 466 万・USD₮0 138 万・USDe 6.3 万・USDXL 0。

## 本物のチェーンでの試し（単位の関数をそのまま使い、rpc だけ rpc_quick に差し替えた。state override で共有の実行契約を置く）
| 試し | 結果 |
|---|---|
| load_market | reserves 19・unit 1e8 |
| routes_for | kHYPE→WHYPE 6 本・UBTC→USD₮0 7 本・UETH→WHYPE 6 本・wstHYPE→WHYPE 5 本・UETH→USDe 4 本。USD₮0→WHYPE の利益の道 3 本 |
| 割れていない担保で清算（Morpho・Pool のフラッシュの両方） | 手順 [0,1]（liquidationCall）で Aave のエラー "46" ＝ 借りる・呼び返し・承認までは通った |
| WHYPE を借りて kHYPE に替えて戻す（Algebra → v3、v3 → Algebra） | 売り場 2 つは通り、返済の所で「transferFrom reverted」＝往復の手数料の分だけ足りない（当然） |
| **割れている塵の借り手 0x243bcac7… を best_of で試算** | Morpho で USDe を借りる → liquidationCall（担保 UETH）→ 0xaf80230e → 0xce73e251 → 返す → USDe を WHYPE に替える、まで全部通り、NoProfit から **0.0000143 WHYPE（0.00088 ドル）** を読めた。ガスの見積もり 985,993（HyperEVM の小さいブロックの 300 万の内） |

## 結論
- 作った：bots/fb_liq_hypurrfi_hyperevm（unit.py・manifest.yaml・live/live.yaml＝`shared: executor`、Contract.sol なし）、tests/test_fb_liq_hypurrfi_hyperevm.py（20 本。anvil の 7 本も動いた）。
- 土台は fb_liq_aave3_megaeth。変えたのは設定と、Algebra 型の工場を poolByPair で引く 2 行、プールの fee() を工場の引数に足さない 1 行。
- 前後：この Pool を見る単位 0 → 1。試算のプラス 0 → 0（いま割れているのは 0.2 ドルの塵だけ）。
- 期待値は小さい（月 0〜数ドル）。値下がりの 5 日でも返済の合計は 約 3,368 ドルで、借金の 87% は HYPE 系どうしなので値下がりで割れない。大きい件は相手が 437 gwei を払って取る。
- 取れなかった記録：12-04〜12-08 の 136 件はどれも見ていない（単位が無かった）。

## 残っている前提（オーナー・判定役へ）
- 共有の実行契約は HyperEVM にまだ置かれていない（live/ai_shared.json に無い）。置かれるまで依頼は出ない（paper の試算は state override で続く）。
- 借り手の一覧：いま入っているのは清算された 91 人だけ。Borrow のログを始まりから読む依頼を出した（builder-fable-pc-20261225-0150-hypurrfi-borrows、1,096 区間）。答えが来たら SEED_HEX に入れる。それまでは単位が自分でさかのぼる（1 回 16 万ブロックまで）。
- 中継（paper/hyperevm）でのログの幅 20,000 は未確認（断られたら単位が半分にする）。
- notes/coverage/type_by_chain.md の作り直し（python tools/type_by_chain.py）は、この回は触ってよい範囲の外なのでしていない。
