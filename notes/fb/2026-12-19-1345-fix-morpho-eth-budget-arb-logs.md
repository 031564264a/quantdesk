# 12-19 13:45 JST（builder-pc）：Morpho の 3 単位の直し（Ethereum は 1 件も試算できていなかった／Arbitrum は他人の清算を読めていなかった）＋新しい単位を作らなかった理由

読んだもの：wiki 13:32 JST 版の status/runner_ds.scoreboard.json・status/markets.json・status/event_ledger.json、RPC の答え status/rpc_answers/fb-20261219-1310-morpho-eth-config.json（サーバーが中継の research レーンで 13:15 JST に読んだ）。この作業場から RPC は呼んでいない。

## 1. fb_morpho_hold_eth：試算の時間の数え方（直した）
- 仮説：12 回動いて opportunities 0・candidates 空・budget_cut 1 なのは、試算に入る前に時間切れになっているから。
- 測定（成績表）：runs 12、watching 2000、liquidatable 1605、sec 58.9、STEP_BUDGET_SEC 40、fail_by_kind は rpc_denied 1 だけ（dust_skipped も sim_* も 0 ＝ ループに 1 回も入っていない）。
  Ethereum の中継は 1 呼び出し約 5.3〜5.6 秒（RPC の答えの ms：5584・5248・5443・5423・5391・5341）。見張り 2000 件の multicall（150 件ずつ）だけで 14 呼び出し ＝ 約 75 秒。
- 直し：(a) 試算の時間は「読み終わってから」数える（必ず 1 件は試算する）。(b) 借入が 1 ドル未満（清算報酬は最大 15% ＝ 0.15 ドル）の借り手は見張りに入れない（WATCH_MIN_USD。落とした数は watch_dropped_small に出る）。read_sec を成績に出す。
- 比べる指標（次の回に読む）：opportunities 0 → 1 以上、candidates が空でなくなる、read_sec（前は約 59 秒）、watching 2000 → 減る。
- テスト：tests/test_fb_morpho_hold_eth.py に 2 件（1 呼び出し 30 秒でも 1 件目を試算する／1 ドル未満はオンチェーンを読まない）。

## 2. fb_liq_morpho_arb・fb_morpho_hold_arb：eth_getLogs の幅（直した）
- 仮説：rpc_range は、幅が 100 ブロックまでの提供元（logs_range_too_large。答え fb-20261219-1255-silo1-arb-dryrun で確認済み）に幅 10000 で頼み続けているから。
- 測定（成績表）：fb_liq_morpho_arb は rpc_range 7 ÷ runs 7、fb_morpho_hold_arb は rpc_range 892 ÷ runs 2777。third_party_liqs 0・race_cum 0/0/0（他人の清算を読めず、勝ち負けを測れていない）。
- 直し：断られたら幅を 1/4 にして覚える（下限 100）。その幅で追いつけない古い分は読み飛ばす（log_skipped に出す）。Arbitrum は 60 秒で約 240 ブロック、1 回に 100 × 5 ＝ 500 ブロック読めるので追いつく。
- 比べる指標：rpc_range ÷ runs（1.00・0.32 → 0 に近づく）、third_party_liqs・race_cum が 0 でなくなる、log_chunk が 100 で落ち着く。
- テスト：両方のテストに 1 件ずつ（10000 → 2500 → 625 → 156 → 100 で 5 回目から通り、先頭まで追いつく）。

## 3. Ethereum の Morpho の設定と証拠の取引（RPC の答えで確かめた）
- WETH 0xC02aaA39 の symbol() = "WETH"、USDC 0xA0b86991 = "USDC"、Uniswap v3 の工場 getPool(WETH,USDC,500) = 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640、QuoterV2 0x61fFE014 の WETH9() = WETH、Multicall3 にコードあり。
  相手 1 の担保 0x657d9aba の symbol() = "ynETHx"・decimals 18。＝ fb_morpho_hold_eth の設定は合っている。
- 相手 0x6b66d9a4（tx 0xe7ab246d…351f、block 26659561、送り主 0xb3983cdd、関数 0x6a761202 ＝ Safe の execTransaction、ガス 1,605,541）：
  Morpho から ynETHx 112.60 個を受け取り、0x64351fc9 を 121.01 個払った。担保は契約に残したまま（同じ取引で売っていない）。
- 相手 0x00acd500（tx 0xe2f815ee…5cf1、block 26657091、送り主 0x00cf7439、関数 0x0102c02a、ガス 200,639）：
  Morpho に WETH 0.041388 を返し、担保 0x97ad7506 0.042240 個を 0x6dcba365 に渡して WETH 0.042224 を受け取り、契約に WETH 0.000835380 が残った。
  ガス代は 0.000834153 ETH。＝ 利益の 99.85% をガス代（優先手数料）に払っている。手取りは 0.0000012 ETH（約 0.002 ドル）。
- 結論：Ethereum の Morpho で「同じ取引で売れる担保」は、利益のほぼ全部を手数料に入札する相手がいる（速さと入札の勝負。まねても手取りは 0 に近い）。
  市場の表の slow_catchable 296 ドルは相手 0x6b66d9a4 の ynETHx（Safe から手で・持ったまま）の分で、同じ取引で売る形ではない（持ち続ける型は paper のみ。本番の 1A には出せない）。

## 4. 新しい単位：この回は作らない（理由）
- fb_liq_morpho_eth（契約つき・元手なしの形の Ethereum 版）：上の 3 のとおり、売れる担保は入札で利益が消え、残りは売れない担保。fb_morpho_hold_eth が full_atomic_usd_now で同じ額を観測するので重なる。Ethereum は limits の max_gas_gwei が 0 で本番にも出せない。
- 台帳（event_ledger の top、Base・Arbitrum・Polygon・Optimism で 7 日 3 件以上）で既存のコードにアドレスが無いもの：
  Base 0x8f44fd75（Aave 型 147 件）は live/bots/liq_flash_l2/targets.json にある。Base の compound_v2 0xdc7810b4・0x703843c3・0x73b06d8d は市場（mToken）の側のアドレスで、Comptroller 単位の既存の単位が見ている見込み（未確認）。
  Base 0x61edacb5・Optimism 0x6926b434（Exactly）は許可制（notes/fb/2026-12-18-1530-none-exactly-base.md）。残りは beefy_harvest（keeper_paper_beefy がある）。Polygon は台帳に事象が無い。
- 偵察の 13:45 の候補（polygon 0xb21e8ec8 の 0x192b4f9e など）は受領書の答え待ちで、まねる根拠がまだ無い。
- 既知のまま：fb_morpho_hold_robinhood は price_unreliable 4086 件（API に借入の資産のドル価格が無い。native_usd は 1554 で取れている）。資金の無いチェーンなので後回し。

## 5. 追記 13:50：同じ数え方を fb_morpho_hold_arb・fb_morpho_hold_base・fb_liq_morpho_arb にも（直した）
- 仮説：この 3 つも、読み（API・ログ・multicall）で上限 40 秒の大半を使い、試算が 1 回に 1 件しか進んでいない。
- 測定（成績表 13:32 JST 版の latest）：fb_morpho_hold_arb は sec 50.49・candidates 1 件（試算の対象は 8 件）、fb_morpho_hold_base は sec 54.82・candidates 1 件（対象 8 件）、
  fb_liq_morpho_arb は sec 18.45・candidates 0 件（対象 6 件）。読みだけの秒数はこれまで成績に出していなかったので、どこで時間を使っているかは未確認。
- 直し：試算の時間を読み終わってから数える。read_sec を成績に出す（次の回に、読みが何秒かを数字で見る）。
- 比べる指標：candidates の件数（1 → 上限の 5 まで）、read_sec、1 回の sec（40 秒＋読みの秒数まで延びる。runner はスレッドで動かすのでほかの単位は待たない）。
- 注意：成績表の latest は前の回の値が残ることがある（fb_morpho_hold_robinhood は sec 10.8 なのに budget_cut 1）。budget_cut だけでは判断しない。

## 6. 追記 13:55：売り先の無い担保を長く飛ばす（fb_morpho_hold_base・fb_morpho_hold_arb・fb_morpho_hold_eth。直した）
- 仮説：清算できる借り手を借入の大きい順に 1 回 8 件まで試算し、だめだった借り手を一律 15 分だけ飛ばす形だと、上位（15 分 × 8 件 ＝ 最大 120 件。実際は 1 回 1 件なので 15 件）だけを回り続け、小さい借り手に届かない。
- 測定（成績表 13:32 JST 版）：fb_morpho_hold_base は liquidatable 234・not_sellable 5,609 回・sell_short 736 回・プラス 9 件（3.88 ドル）。candidates の先頭は API の借金が 7.96 億ドルの市場（担保 0x8976b35b、sell_usd 0 ＝ 売り先なし。にせの巨額の市場の見込み・未確認）。
  fb_morpho_hold_arb は liquidatable 337・not_sellable 2,703 回・dust_skipped 11,655 回・プラス 8 件（6.52 ドル）。先頭は担保 0x66cfbd79（借金 13,778 ドル、売り先なし）。
  「上位だけを回っている」は回数からの計算で、借り手ごとの試算回数は測っていない（未確認）。
- 直し：dust_skipped・model_only・not_sellable は 6 時間、sell_short は 2 時間飛ばす（前の回に fb_liq_morpho_arb に入れたのと同じ）。sim_negative・sim_revert_protocol は 15 分のまま。清算できる状態でなくなれば飛ばしは消える。
- 比べる指標：not_sellable・dust_skipped の回数の増え方（1 時間あたり）、プラスの件数（fb_morpho_hold_base 9・fb_morpho_hold_arb 8 から増えるか）、skipped_positions（liquidatable に近づく）。
- RPC の依頼（答え待ち）：fb-20261219-1355-morpho-arb-coll-66cf（Arbitrum の担保 0x66cfbd79 が何か）、fb-20261219-1355-morpho-base-coll-8976（Base の 0x8976b35b がにせの市場か）。

## 7. 追記 13:55：fb_morpho_hold_eth の名簿を 6 ページまで（直した）／5 の書き方の訂正
- 仮説：Ethereum は名簿が上限（2 ページ ＝ 2000 件）に当たっていて、借入の小さく見える借り手が切られている。
- 測定（成績表）：watching 2000（ちょうど上限）。API の並びは BorrowShares の大きい順。持分の桁は借入の通貨の桁で決まる（18 桁の通貨は 6 桁の通貨より 12 桁大きい）ので、
  USDC・USDT を借りた借り手は 18 桁の通貨の塵より後ろに並ぶ。切られた件数そのものは未確認（次の回に watch_truncated と watching で見る）。
- 直し：6 ページまで読む（1 ドル未満は 1 で落とすのでオンチェーンの読みは増えにくい）。API の名簿は 180 秒ごとに読み直す（清算できるかは毎回オンチェーンで読む）。
  最後のページまで満杯なら watch_truncated 1（まだ続きがある）。
- 比べる指標：watching（2000 → 1 ドル以上だけの数）、watch_dropped_small、watch_truncated（0 なら読み切れた）、opportunities。
- 5 の訂正：「1 回に 1 件しか試算できていない」は candidates の件数から言ったが、塵は candidates に入らない。13:32 版 → 13:46 版（13 回分）の増え方で数え直すと、
  fb_morpho_hold_arb は 13 回で 試算 12 件＋塵 29 件（1 回 約 3 件、上限 8 件）、fb_morpho_hold_base は 13 回で 試算 12 件（1 回 約 1 件、上限 8 件）。
  どちらも上限の 8 件には届いていない、が正しい。

## 8. 追記 13:58：fb_liq_morpho_arb が売れなかった担保を成績に残す（足した）
- なぜ：no_route 15 回・sim_revert_swap 9 回（13:46 版、22 回分）だが、6 時間飛ばすので candidates から消え、どの担保に売り場が要るのかが成績表から読めない。
- 足したもの：unsold_colls（担保・理由・回数・借金の最大・清算報酬の見込みの最大、見込みの大きい順に 8 件）。次の回にこの担保の symbol・asset() を RPC で依頼し、
  売り場（Camelot・Curve・払い戻し）が本番の契約の形（集中流動性・v2 型）で通るかを決める。
