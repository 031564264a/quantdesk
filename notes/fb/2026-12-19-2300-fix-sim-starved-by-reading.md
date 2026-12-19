# 直し：読みが長い回に、試算の前で時間切れになっていた（fb_liq_aave2_poly_3f4a ほか 6 単位。12-19 23:00 JST、作り手 builder-pc）

## 仮説
fb_liq_aave2_poly_3f4a（Polygon の Aave v2。12-19 22:45 JST に本番の契約 0x9009cbd0… がデプロイされた）は、清算できる借り手がいても 1 回も試算していない。
持ち時間（STEP_BUDGET_SEC 22 秒）を回の始めから数えていて、読み（ログ＋借り手のまとめ読み）だけで 35〜57 秒かかるので、候補の輪の先頭で必ず budget_cut になる。

## 測定（サーバーが中継で取った値。wiki 12-19 22:31・22:48 JST 版 status/runner_ds.scoreboard.json）
- fb_liq_aave2_poly_3f4a：runs 307、機会 0、fail_by_kind は no_opportunity 114・dust_skipped 3・rpc_denied 34・rpc_range 25 ＝ 残りの約 190 回は、試算する相手がいたのに何も数えずに終わっている。
  最新の回：unhealthy_accounts 65・skipped_accounts 61（＝試算するはずの借り手 4 人）・candidates []・budget_cut 1・sec 57.04（22:31 版は 35.03）。read は near 191・rest 240（1 回に 431 人、30 人ずつ＝まとめ読み 15 回）。
- 同じ書き方（deadline を回の始めに決める）の単位で、1 回の時間が持ち時間を超えることがあるもの：fb_liq_hyperlend_hyperevm（sec 23.11〜50.39、持ち時間 40、budget_cut 1、3,105 回で機会 0）、fb_liq_aave2_avax（sec 10.48〜24.17、持ち時間 22）。

## 直し
- fb_liq_aave2_poly_3f4a：試算の持ち時間を読み終わってから数える（`deadline = max(deadline, time.time() + CAND_BUDGET_SEC)`、14 秒）。REST_PER_RUN 240 → 90（毎回読むのは健全度 1.1 以下の 191 人、残りは約 25 回で一巡）。
  成績に sec_parts（scan・accounts の秒）を足した。テスト test_slow_reading_does_not_starve_the_simulation（読みが持ち時間＋30 秒かかっても、試算・プラス・依頼が出る）。
- 同じ 1 行（読み終わってから 14 秒）を fb_liq_aave2_avax・fb_liq_aavefork_avax_b702・fb_liq_aavefork_arb・fb_liq_aave_mantle・fb_liq_aavefork_bsc_cb06・fb_liq_hyperlend_hyperevm に入れた。
  fb_liq_aavefork_mantle_d9a4 は輪の形が違うので触っていない。

## 次に見る数字（前 → 後）
- fb_liq_aave2_poly_3f4a：機会 0（307 回）→ 1 以上、candidates が空でない、fail_by_kind に sim_*・dust_skipped が増える、sec 35〜57 → 40 以下、sec_parts.accounts。
  借り手 4 人が塵（MIN_DEBT_USD 0.5 未満）なら dust_skipped が増えるだけで機会は 0 のまま（それも「試算に届いた」しるし）。
- fb_liq_hyperlend_hyperevm：budget_cut 1 の回でも candidates が出るか。
- 未確認：Polygon のガス 275 gwei・POL 0.06 ドルで、清算 1 回（約 120 万ガス）は約 0.02 ドル。小口でもプラスになりうるが、実際の利益は成績表で見る。

## 12-19 23:05 追記：直しの後の最初の成績（wiki 23:02 JST 版）と、次の直し
- fb_liq_aave2_poly_3f4a（runs 307 → 330）：dust_skipped 3 → 10（+7）＝ 試算の輪に届くようになった（残っていた借り手は塵だった）。機会は 0 のまま。
  sec_parts：scan 16.09 秒・accounts 39.79 秒（near 190 人＋残り 90 人＝まとめ読み 10 回で 1 回 約 4 秒）。sec 75.32（間隔 30 秒）。
- 次の直し：毎回読む組（near）を「健全度 1.1 以下で、借入が MIN_DEBT_USD の半分以上」に絞る（塵は順番読みに回す。値段は前の回の base_usd）。
  成績の read に near_dust（外した人数）を足した。次に見る数字：read.near（前 190）・sec_parts.accounts（前 39.79 秒）・sec（前 75.32）。
- fb_liq_moonwell_split_base（runs 213 → 229）：positive_verified 3 → 4（est_net 0.0096 → 0.016 ドル）、intent_held は margin 1（小口なので依頼は出していない）。
  read_sec 35.94 秒・sec 68.56 秒（前 152.66・156.56）。live_dry はまだ出ていない（プラスの回が live_dry を入れる前のコードだった）。status/ai_live_exec.json（23:02 JST）は sent []。
