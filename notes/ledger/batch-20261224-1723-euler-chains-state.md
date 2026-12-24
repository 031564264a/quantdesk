# Euler v2 のあるチェーンを工場から状態だけで読む（単位の無いチェーンの借金と、凍った市場の見分け）

2026-12-24 17:23 JST、scout-fable-pc。台帳（event_ledger の top 600）で番地がノートに無い行は 6（清算 3・harvest 3）、借り手の名簿 400 で 1（tools/scout_batch_unseen.py）。清算 3 行が全部 Euler 型だったので、金庫 → EVC() → 金庫のコードに埋まった beacon（＝工場）→ getProxyListLength・getProxyListSlice → Multicall3 で全金庫の totalBorrows・cash・interestRate・LTVList・oracle.getQuote を読んだ（公開 RPC。ログは使っていない）。

| チェーン | EVC／工場 | 金庫 | 借金のある金庫 | 借金（大きい順） | 読み | 単位 | 判定 |
|---|---|---|---|---|---|---|---|
| arbitrum（2 つ目の置き場） | 0xe45ee404…／0x4e464edf… | 186 | 13 | WBTC 0.0104、ドル 約 85、WETH 0.0065 | 合計 約 700 ドル | なし（fb_liq_euler_arb_0a1e は EVC 0x6302ef0f… の側） | 作らない（protocols/arbitrum-euler-second-evc） |
| unichain | 0x2a117696…／0xbad8b5bd… | 50 | 19 | WETH 270.5、sUSDC 15,140、USDC 9,495、USD₮0 2,376 | WETH は LST 担保と見られる（借り手は未確認） | なし | 保留（earners/2026-12-24-unichain-euler-liquidation） |
| plasma | 0x7bdbd0a7…／0x42388213… | 156 | 22 | USDT0 9,091 万・1,431 万・871 万・410 万、plUSD 291 万、msUSD 92 万 | 97% が値段固定・年利 0〜0.2% の凍った市場。動いているのは 約 42 万ドル | なし | 作らない（protocols/plasma-euler-v2） |
| avalanche | 0xddcbe30a…／0xaf4b4c18… | 251 | 18 | USDt 1,773 万（年利 30.0%・現金 1.4）、AUSD 797 万（0.2%）、USDC 782 万（0.2%）・615 万（0.0%）、deUSD 262 万 | 担保は sdeUSD・deUSD・savUSD と、互いの金庫の持ち分。eUSDt-3 は担保 sdeUSD 1,434 万 × 1.0414 ＝ 約 1,494 万ドルに対し借金 1,773 万ドルで、係の値段でも担保割れ（＝だれも取らない不良の借金に利息が積もっている）。eUSDt-2（年利 137.9%）・eUSDC-5（72.3%）は稼ぎ手が 12-24 03:00 に読み「担保が引き出せないか塵」（fb/2026-12-24-0300-none-euler-rate-avax） | なし | 作らない（凍った市場。売れない担保を受け取る形） |
| linea | 0xd8cecee9…／0x84711986… | 88 | 9 | mUSD 11,779、USDC 2,072、USDT 215、WETH 計 58.8 | 小さい。台帳の「7 日に 41 件・取り手 1 者」は mUSD の金庫 0xa7ada0d4…（前のノートあり） | なし | 作らない（小さい） |
| bsc | 工場 0x7f53e2755eb3c43824e162f7f6f087832b9c9df6（調査の表の番地がそのまま工場だった。17:30 に読み直し） | 196 | 32 | USD1 651 万（年利 0.2%・現金 0）、USDT 551 万（0.2%・現金 0）、USDX 80 万（0.08%）、YUSD 32 万（0.2%・現金 0）、THE 5.7 万（15.2%）、USDT 5.7 万・4.9 万 | 上の 4 つ（約 1,315 万ドル）は年利が止められた凍った市場。動いているのは 約 18 万ドル | なし（liq_paper_euler は停止） | 作らない |
| berachain | 工場 0x5c13fb43ae9bae8470f646ea647784534e9543af | 69 | 22 | HONEY 14.1 万（4.0%・現金 0）・7.5 万（8.0%）・1.8 万（9.5%）、WBERA 3.4 万 | 合計 約 27 万ドル | なし | 作らない（小さい） |
| bob | 工場 0x046a9837a61d6b6263f54f4e27ee072ba4bdc7e4 | 27 | 4 | satUSD 1,840（現金 49.8 万） | ほぼ借り手なし | なし | 作らない |

- 例の取引：arbitrum 0x6e7006bd3f8749a0cd01ccb93b3e2a6a530ae0b356f57c967387cc50cf02bc03（ブロック 536211443）、unichain 0x4fcdc31c95911eedfb8712fcd140ef5f347800637796284ef280c80381c97476（65676083）・0xb7cf9b27018200864603b303b06a26845b07e2259205874231be8efac7bf0d5b（67339545）。ethereum の行 0x45c3b59d…（0x8865293a6902fe8d3390227c267c437ab1ac779752f07b55eba99e9f1503f987、ブロック 26403664）は送り主 0x00cf7439… → 0x00acd500…（0x0102c02a）＝先頭を取り合う形で、読んだだけ。
- harvest の 3 行（arc 0x2454d893…、robinhood 0x043fa913…・0xff5347a7…）は Beefy。arc の取引 0x525a9194090eb60562faba39943a94c2d25acfa733e19174a1b5a994b0a4e2a7 は呼んだ人 0x03d9964f… の受け取り 0.000824 USDC に対しガス 0.0913 USDC＝赤字（運営の係）。robinhood の 2 件は公開 RPC で受領書が読めず未確認。
- 借り手の名簿の 1 行（xdc 0x90ef939f…、flash_morpho 116 回・6 日・直近 24 時間 0）：取引 0xfc6a8085dafb0224459c40e45a73aa0142c2f89a2ca8adcaf02f0e9645551472 は契約から 0xdc74c0da… が 999.84 枚出るだけ（受け取りなし）＝自分の持ち高の出し入れ。まねない。
- 覚え：借金の額だけで並べると、凍った市場（plasma 1.22 億ドル・avalanche 約 4,200 万ドル）が先頭に来る。年利が 0〜0.2% か、現金 0 で年利が上限に張り付いたまま、担保の getQuote が固定、の 3 つで見分ける。
