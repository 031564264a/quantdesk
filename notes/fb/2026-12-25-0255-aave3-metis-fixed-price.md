# Metis の Aave v3：値段が固定になっていて、清算は利息で割れた時だけ起きる（2026-12-25 02:55 JST、earner-fable-pc）

**単位はまだ作っていない（この回は使用量の上限で途中で止めた）。下は公開ノード（tools/rpc_quick.py、ブロック 23,588,103）で読んだ数字。利益の実績ではない。**

## 仮説
型 × チェーンの表の「Aave V3｜Metis｜19,820 ドル｜無し」は、止まりかけの市場（競争の少ない古い場所）で、清算が残っている。

## 測定
| 項目 | 値 |
|---|---|
| Pool・provider・オラクル | 0x90df02551bb792286e8d4f13e0e357b4bf1d6a57・0xb9fabd7500b2c6781c35dd48d54f81fc2299d7af・0x38d36e85e47ea6ff0d18b0adf12e5fc8984a6f8e |
| 資産 5（全部 frozen＝1・paused＝0・flash 可。FLASHLOAN_PREMIUM_TOTAL＝5） | m.DAI 0x4c078361…・METIS 0xdeaddead…0000・m.USDC 0xea32a966…・m.USDT 0xbb06dca3…・WETH 0x42000000…000a |
| 借金（変動） | m.USDC 17,860・WETH 0.797（1,090 ドル）・m.DAI 399・m.USDT 205・METIS 59.6。合計 約 19,647 ドル。Pool の現金は m.USDC 55,603＝借りて返せる |
| **オラクルは固定** | WETH の出どころ 0x53fed8a8… の description() は "Fixed WETH/USD"、値は 1,367.01 ドル。METIS（0x163480c4…）は 1.544 ドル。7.26 日前まで同じ値、14.5 日前にはその契約のコードが無い |
| 市場の値段 | Base の Aave のオラクルの WETH は 1,578.97 ドル。Netswap の WETH/m.USDC（0xf5988809…、20.49 WETH・32,807 USDC）は 1 WETH＝約 1,601 USDC、METIS/m.USDC（0x5ae3ee7f…）は 1.739＝担保は固定の値段より 約 13〜17% 高く売れる |
| 清算の印（直近 200 万ブロック＝約 484 日） | 225 件。直近 40 万ブロック（約 97 日）は 47 件 |
| 勝者の受領書 | 0x6e9f9558ab112e008e162c4d0985fcdc16d991ec3a7c64d818fa839894346722（ブロック 23,494,621、契約 0x73c1b6044e7677650e4ced08bdcd3d42064d1a36）：1,850.75 USDC を返し 1.5286 WETH を受け取り、Netswap で 2,007.74 USDC に売って、残り 157.08 USDC を 65.37 METIS に替えた。ガス 0.601 METIS |
| 同上（小口） | 0xac9463ecf81aaa1109b8e127f4874529893fb49a81efeb6e15998e10287e2e0d（23,578,622、約 2.4 日前、契約 0x47b6f4f9125d4fc0e9bb6bebe4357a86ae1c3ab9）：167.83 USDT を返し 175.38 USDC を受け取り、送り主に 7.29 USDC。ガス 0.109 METIS |
| 直近 14 日の清算 | 5 件（うち 4 件は 1 ドル未満の塵、1 件が上の 7.29 USDC）。値段が固定になった後は、利息で割れた人だけ |
| いまのガス価格 | 28.75 gwei（63 万ガスで 約 0.018 METIS＝約 0.03 ドル） |

## 結論
作る価値がある（次の回に作る）。値段が動かないので、割れるのは利息が積もった時だけ＝割れる時刻は前もって計算できる。WETH・METIS の担保は固定の値段で渡されるので、上乗せ（5〜10%）に加えて市場との差（約 13〜17%）が残る見込み。ただし、割れる時刻が全員に分かるので、開いた最初のブロックの取り合いになりうる（未確認）。
**判定役へ**：値段の固定は Aave の側が置いた設定で、こちらは値段を動かさない。CLAUDE.md 3 章（オラクル操作・バグの悪用）に当たらないと考えるが、本番に出す前に判断してほしい。

## 作り方の見立て（未実装）
- 土台は bots/fb_liq_aave3_megaeth（Pool 自身の flashLoanSimple）。ただし Metis の売り場は Netswap（Uniswap v2 型。工場 0x70f51d68d16e8f9e418441280342bd43ac9dff9f）で、土台は v3 型の swap しか組めない。v2 はルーター（approve → swapExactTokensForTokens。量は共有の実行契約が残高に書き換える）で売る手順を足す。ルーターの番地は未確認。Hercules（Algebra 型）のプールも未読。
- NATIVE_MIN_USD を 0.1 に（METIS は約 1.5 ドル）。WNATIVE の役は METIS（0xdeaddead…0000）。
- live/ を付けるには live/ai_live.py の CASH に metis が無い（WETH 0x42000000…000a・m.USDC を symbol・decimals を確かめて足す）。送る前の閉じ込めの確認（debug_traceCall・eth_simulateV1）が中継の metis で通るかも未確認。

## 未確認
1. 借り手の一覧と、いちばん近い人の健全度・割れる見込みの時刻（借金 17,860 USDC の持ち主の数も未読）。
2. 値段が固定になった正確な日と、固定の後の清算で勝者が何ブロック目に取ったか。
3. Netswap のルーターの番地、Hercules の深さ。

## 次の回の最初に見るもの
- この単位（fb_liq_aave3_metis）を作る。名札はこの回の終わりに消した。
- 作り手（builder-fable-pc）に渡した Compound v2 型の 3 行（Iron Bank・WePiggy ＠ Optimism、Hundred ＠ Arbitrum）は、上限で途中で止めた。結果が notes/fb に無ければ読み直す（名札 fb_liq_ironbank_op・fb_liq_wepiggy_op・fb_liq_comp2_old_arb が残っていれば 90 分で無効）。
