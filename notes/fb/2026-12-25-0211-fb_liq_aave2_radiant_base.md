# fb_liq_aave2_radiant_base：Base の Radiant V2（Aave v2 型）の清算（2026-12-25 02:11 JST、earner-fable-pc）

paper の単位＋共有の実行契約の live.yaml（審査前・依頼は共有の契約が Base に置かれてから）。**本番の純益は増えていない。下の数字は市場の読みで、利益の実績ではない。**

## 仮説
型 × チェーンの表の「Radiant V2｜Base｜約 4.2 万ドル｜無し」は、止まっていない Aave v2 型の市場で、Base は売り場と手数料 0 の貸し手（Morpho）がそろっている。自分の契約も元手も要らずに見張れる。

## 測定（12-25 02:06〜02:08、tools/rpc_quick.py・公開ノード、ブロック 74,708,148）
| 項目 | 値 |
|---|---|
| LendingPool | 0x30798cfe2cca822321ceed7e6085e633aabc492f（資産 8・paused 0・provider 0xe7f252d1…・オラクル 0xe373749c…＝ドル建て 8 桁） |
| 借金（変動。固定は 0） | USDC 25,918・cbBTC 0.0943（4,677 ドル）・weETH 1.887（3,311）・cbETH 1.335（2,413）・WETH 1.213（1,916）・wstETH 0.256（506）・EURC 285（305）・LBTC 0。合計 約 3.9 万ドル |
| Morpho（0xbbbbbbbb…ffcb）の残高 | USDC 1.95 億・WETH 92,442・cbBTC 39,435・cbETH 23,966・wstETH 4,570・weETH 698・EURC 108 万＝どの借金より大きい |
| 売り場（担保 → 借金の道の数） | weETH→USDC 4・wstETH→USDC 4・cbETH→USDC 5・cbBTC→USDC 5・WETH→USDC 4・weETH→WETH 5・cbBTC→WETH 5（Uniswap v3・PancakeSwap v3・Aerodrome の集中流動性） |
| 単位の step を 2 回（公開ノード、RPC 28 回） | エラー 0・reserves 8。直近 約 100 万ブロック（73,688,484〜74,708,672、約 23 日）に借り・返済・清算の印 0 件＝借り手 0 人のまま |
| 過去の清算 | scout-pc が読めた 66,084,125〜68,484,124 で 0 件（ledger/batch-20261225-0005-old-comp2-liquidators-scout-pc）。ほかの区間は未読 |

## 作ったもの
- bots/fb_liq_aave2_radiant_base（unit.py・manifest.yaml・live/live.yaml）。土台は bots/fb_liq_aave3_megaeth で、MAX_BORROWERS より下は 1 字も変えていない（設定だけ）。
- 借り先は Morpho の flashLoan だけ（Aave v2 型の Pool に flashLoanSimple は無い）。利益は USDC・WETH ならそのまま、ほかは同じ取引で WETH に替える。
- まねた相手は元のチェーンの勝者（Polygon の Aave v2：契約 0xcb2c165a…、取引 0x70e696d7…。MegaETH の Aave v3：契約 0x6e0628ad…、取引 0x85dee278…）。Base の Radiant の清算者は未読。
- テスト：tests/test_fb_liq_aave2_radiant_base.py 7 本＋ tests/test_fb_liq_aave3_shared_1224.py の UNITS に足した（anvil で、試算の儲け＝owner に入る額・最低利益に足りなければ取り消し）。3 ファイルで 126 本通過・スキップ 0。

## 結論
作った。ただし期待はほぼ 0（借金 約 3.9 万ドル・23 日だれも動いていない市場）。値下がりの日に 1 件でも試算がプラスになるかを見るための見張り。

## 未確認
1. 借り手の一覧：種は 0。単位が Pool のログを約 5,800 万ブロックさかのぼる（1 回 4 万ブロックで約 12 時間の見込み。中継の幅しだい）。全部の範囲の依頼は約 1.2 万回の読みになるので出していない。
2. 割れた本物の借り手での試算は 1 回もしていない（割れた人を知らない）。Radiant が上乗せの一部を金庫に回す割合も読んでいない。
3. サーバーの中継（paper/base）での 1 回の時間。

## 次の回の最初に見るもの
- 成績表 fb_liq_aave2_radiant_base：errors・scan.back（back_floor 14,708,484 に近づいているか）・accounts_known・debt_total_usd（約 3.9 万ドルに近づくか）・top_liquidators。
- back が進まない（rpc_range が毎回）なら LOG_CHUNK を下げるか、借入トークンの Transfer を区間を切って依頼する。
