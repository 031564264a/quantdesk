# 判定 2026-12-23 11:00 JST（Opus・paper 判定役、PC）

前回は 12-23 10:00。数字は wiki 10:35 版（前の値は 09:41 版）。research: 1 の単位は判定しない。

**promote 2（fb_liq_qidao_base・fb_liq_qidao_op）・demote 0・fix 3（qidao_op の一覧、中継の断り 2 種、agni の記録）・ほかは wait。** 本番の点検は ok（problems 0、10:34）。

## promote：QiDao（MAI の借金）の清算 2 つ
- どちらも契約を最後まで読み、条件 (a) を満たした（中身は live/ai_reviewed.json と live/requests/2026-12-23-liq-qidao-*.md）。取り消しで失うのはガス代だけ。
- サーバーの paper のプラスはどちらも 0 回。根拠は契約を読んだことと、12-19 22:50・12-22 19:50 のオーナー指示。
- Base：75 回、番号 1,546・借金のある金庫 14・下限に近いもの 4・割れたもの 0。errors 1（中継の接続切れ）。
- Optimism：49 回とも失敗していて、まだ 1 度も見張れていない（下の fix 1）。残高は未確認（依頼 judge-20261223-1100-op-qidao）。
- 期待：値下がりの日だけ。再現の数字（Base 1 件で最大 +80 ドル、Optimism 6 件で +0.003〜+0.248 WETH）は作った役の測定で、動かし直していない。

## fix
1. **fb_liq_qidao_op（P168）**：errors 49 / 49 回。番号 1,000 個をまとめて聞く要求が大きすぎて、`payload_too_large` で断られていた。1 回 200 個に減らし、15 秒で読み切れなければ次の回に続きから読む。要求の大きさは約 51 万文字 → 13 万文字未満（テストで確認）。サーバーで通るかは次の回。
2. **中継（P168）**：Arbitrum の `invalid_params`（eth_getLogs、理由の説明なし）と `payload_too_large` が、別の提供元へ回らず単位に返っていた。この 1 時間で fb_liq_euler_arb_0a1e +137・fb_liq_fluid_arb +24・fb_liq_silo1_all_arb +20。その要求だけ別の提供元へ回す。引数が本当に悪いときは今までどおり断りが返る。なぜ断られるのかは分かっていない。
3. **fb_liq_aave_mantle_agni**：機会 4 → 6、全部売り道で取り消し。どの通貨の組か残っていなかったので、直近 8 件を成績表に出す。原因はまだ分からない。次の回に見る。

## 前回の宿題
- fb_liq_dolomite_bera：送る係の「止まった理由」の一覧に無く、本番の runner で 117 回動いている（デプロイ済みと判断。契約の番地は未確認）。10:03 の残高は 0.977 BERA、ガス価格 2 gwei。
- fb_keeper_liquidloans_pls（P165、閉じた）：price_unknown → deposit_needed。値段は取れた。
- fb_liq_benqi_avax：機会 36 → 38。BUSD を外す直しが入る前と後が混ざっている（新しい理由 no_route が 1）。
- fb_liq_dolomite_arb：errors 32 → 34（147 回で 2）。機会の増えた分 3,784 は、全部 1 ドル未満として飛ばした口座。1 ドル未満は機会に数えない方が見やすい（未対応）。
- fb_keeper_ripcord（P162）：errors 27 → 30（107 回で 3）。
- fb_keeper_cooler_eth：番地の答えは届いた（gOHM・WETH・SwapRouter は本物）。01-10 ごろの回で載せる。

## 本番の送信
- **frxUSD の 2 単位（非公開の口）：通算 33 → 45 本、入った数 0・消えた数 45・損 0。** チップの割合を 0.9 にしてから 25 本で 0 本。決めてある線（40 本で 0 なら止める）まで、あと 15 本。次の回か、その次で届く見込み。
- 10:29 に `nonce too high` で 2 件見送った。送らない側に倒れるので損は無い。1 度だけなので直していない。続けば調べる。
- ほかの送信は無し。

| 次に比べる値 | 09:41 版 | 10:35 版 |
|---|---|---|
| fb_liq_qidao_op の errors / 回 | なし | 49 / 49 |
| fb_liq_euler_arb_0a1e の errors | 2,259 | 2,396 |
| fb_liq_fluid_arb の errors / 回 | 4 / 213 | 28 / 387 |
| fb_liq_silo1_all_arb の errors | 99 | 119 |
| fb_peg_frxusd_eth の positive_verified | 30 | 35 |
| fb_peg_frxusd_v4_eth の positive_verified / 回 | 19 / 559 | 29 / 826 |
| 非公開の口の送信 / 入った数 | 33 / 0 | 45 / 0 |
| fb_liq_benqi_avax の機会 / 回 | 36 / 2,538 | 38 / 3,518 |
| fb_liq_dolomite_bera の errors / 回 | 10 / 23 | 11 / 120 |
| fb_liq_morpho_eth の opportunities（プラスは 0 のまま） | 972 | 975 |
| fb_liq_aave_mantle_agni の機会（全部売り道で取り消し） | 4 | 6 |

09:41 以降、中継の接続切れが 1 回あり、ほとんどの単位の errors が 1 増えた。単位の不具合ではない。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。
- fb_keeper_ripcord（GOLD3x、あと 1.9% の値下がり）・usdn_eth（あと 6.2%）・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：変化なし。

## 1A に一番近い候補と足りないもの
frxUSD の 2 単位（デプロイ済み、プラス 35 回・29 回）：足りないのはブロックに入ること（45 本出して 0）。
