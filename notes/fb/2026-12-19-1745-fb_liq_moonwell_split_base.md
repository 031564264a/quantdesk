# fb_liq_moonwell_split_base（Base・Moonwell：分配口 split() で現金を入れてから清算。paper のみ）

2026-12-19 17:45 JST、作り手（builder-pc）。

## 仮説
Moonwell（Base）には「清算できるが、担保の市場に現金が無くて換金できない」借り手が多い（fb_liq_moonwell_base の成績表 12-19：shortfall 448 人が全員飛ばし、RedeemFailed:14 が mcbBTC 0xf877acaf で 320 回ほか 3 市場）。相手 0x1294d0ee（契約 0xf1a0bce2、関数 0x6e4ffa65）は、同じ取引の先頭で手数料の分配口の split() を呼び、準備金として足された現金の分だけ清算して換金している。同じ形なら元手なしで取れる。

## 測定（RPC。サーバーの中継 research レーン）
- 相手の受領書 2 件（答え scout-20261219-1340-base-0x1294-receipts、偵察役のノート notes/ledger/base-0x1294d0ee.md）：0x73cc1c47…（ブロック 71,761,496）WETH +0.0000488570（ガス後 +0.0000367774 ETH）、0xce5a0a41…（ブロック 71,761,540）USDC +0.049898。
- 答え fb-20261219-1430-moonwell-split-shape（answered_at 12-19 14:30:31 JST）：
  - 分配口 0x5e868c8c：mToken()＝mUSDC 0xedc817a2、metaMorphoVault()＝0xc1256ae5、splitB()＝5000。分配口 0x5994f9a4：mToken()＝mcbBTC 0xf877acaf、金庫 0x543257ef、splitB()＝5000。
  - 仮の送り主 0x…fb0e1 からの split() の eth_call は 2 つとも成功（戻り値 0x）＝誰でも呼べる。
  - 市場の現金：mUSDC getCash＝1（0.000001 USDC）、mcbBTC＝12 sats。
  - 証拠の 1 つ前のブロック 0x446fe57 で、Multicall3.tryAggregate(false,[split(), 仮の契約.liquidate(0, mWETH, mUSDC, 0x21df358f, 0.000734817 WETH, [プール 0xd0b53d92], 0)])（仮の契約は CForkLiquidator、owner は Multicall3）→ 2 つとも成功、利益 0x2c6f65f6e07c＝0.0000488570 WETH（相手の残りと同じ）。
- 答え scout-20261219-1450-moonwell-splitter-state（12-19 14:30:27 JST）：金庫の maxWithdraw(分配口) は USDC 6.525857、cbBTC 1,438 sats。splitA・splitB とも 5000 ＝ いま足せる現金は約 3.26 USDC と約 719 sats。

## 結論
- 形は証拠のブロックで再現できた（利益まで一致）。単位はこの eth_call と 1 バイトも違わない取引を試算する（tests/test_fb_liq_moonwell_split_base.py の test_same_call_as_verified_dry_run）。
- 額は小さい：1 回に取れるのは分配口にたまった手数料の半分まで（いま約 3.3 ドルと約 0.7 ドル分の担保、清算の上乗せ 7% なら 1 回 0.1〜0.2 ドル）。448 人を全部取れる道ではない。
- 本番用の契約は置いていない（paper のみ・intents なし）。本番にするには split() と清算を 1 取引で行う入口（owner だけ・最低利益に届かなければ取り消し）を CForkLiquidator に足す必要がある。この PC には solc が無く、確かめられない契約は出さない。残るのは WETH・USDC（CASH）。
- 未確認：1 日に分配口へたまる手数料の速さ（成績表の split_cash の「あと − 今」で測る）。

## 次に見る数字（成績表 runner_ds.scoreboard の fb_liq_moonwell_split_base）
split_cash（市場ごとの [今の現金, split() のあとの現金]）、split_failed、left_to_base、sim_positive_step、revert_detail（RedeemFailed:14 が多ければ現金の読み違い）、earner_seen。

## 本番への道（提案。作り手は契約を出していない）
サーバー（solc・forge がある側）で、bots/fb_liq_moonwell_base/contracts/src/CForkLiquidator.sol に入口を 1 つ足せば、この単位の試算と同じ流れを 1 取引で送れる：
`liquidateAfterSplit(address splitter, uint8 src, address mDebt, address mColl, address borrower, uint256 repay, Hop[] calldata route, uint256 minProfit)`
＝ owner だけ → `splitter.split()`（引数なし・値なしの呼び出し）→ いまの liquidate と同じ中身（利益が minProfit 未満なら取り消し、利益は借入の資産で owner へ）。
守り：契約は取引の間に資産を持たない（split() の呼び先が何であっても持ち出せるものが無い）、失敗は全部取り消し（失うのはガス代だけ）、残るのは借入の資産（WETH・USDC＝CASH のときだけ送る）。
テスト（Foundry）は「split() のにせ物が市場に現金を足す → 清算が通る」「足さない → RedeemFailed(14) で取り消し」の 2 本が要る。

## 対象を広げる（依頼 fb-20261219-1800-moonwell-splitters-more の答え待ち・未確認）
現金不足で取り消されている市場は mcbBTC のほかに 0x3bf93770・0xb682c840・0xde8df9d9（fb_liq_moonwell_base の revert_totals、各 256〜320 回）。金庫の feeRecipient() が分配口なら、ETH・EURC の金庫の分配口も同じ読み方で見つかる。答えで分配口の mToken() が分かれば SPLITTERS に足す。

## 12-19 18:10 追記：最初の 16 回の成績と、ログの幅の直し（作り手 builder-pc）
- 測定（成績表 runner_ds.scoreboard、wiki 18:02 JST 版）：runs 16・機会 0・errors 32（rpc_denied 28・rpc_range 4）＝毎回、新しい側と古い側のログが 1 回ずつ断られている
  （error_detail：logs_fwd「logs_range_too_large」、logs_back「invalid_params」）。借り手は証拠の 1 人のまま、scan.fwd は 16 回で 2,000 ブロックしか進まず、back は 10,000 ブロック。
  同じ読み方の fb_liq_moonwell_base は先頭に追いついていて 1 回の幅が数百ブロックなので読めている（5,633 回で rpc_denied 500・rpc_range 76）＝断られるのは 2,000 ブロックの幅のとき、と読む（提供元の上限は未確認）。
- split_cash（単位が毎回測る [今の現金, split() のあとの現金]）：mUSDC [79,681, 777,057]＝split() で +0.697 USDC、mcbBTC [2, 1,006]＝+1,004 sats。
  14:30 の見積もり（3.26 USDC・719 sats）より USDC が小さい＝誰かが間に split() を呼んでいる。1 回に清算で換金できる担保は約 0.7 ドルと約 1 ドル分まで。**額は小さいまま**。
- 直し：ログが幅で断られたら（rpc_range か invalid_params）幅を半分に（2,000 → … → 下限 100）。断られた幅は 1 時間試し直さない。続けて 20 回読めたら倍に戻す。新しい側は先頭の 5 ブロック手前まで。
  前：幅 2,000 固定で毎回 2 回失敗・借り手 1 人。後に見る数字：scan.log_chunk、errors ÷ runs（前 2.0）、borrowers、shortfall_accounts、left_to_base。
- BACK_MAX 1,300,000 は Base（1 ブロック 0.2 秒）では約 3 日ぶん（コメントの「約 30 日」は 2 秒の勘定だった）。fb_liq_moonwell_base も同じ値で、race_cum は lost 55・unknown 249
  ＝清算された借り手の 8 割を知らなかった。古い借り手まで読むには、幅 100〜2,000 のログでは足りない（1,300 万ブロックで数千回）。サーバーの台帳（u_event_ledger）から借り手を渡す形が要る（提案。未着手）。
