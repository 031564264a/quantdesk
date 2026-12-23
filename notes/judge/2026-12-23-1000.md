# 判定 2026-12-23 10:00 JST（Opus・paper 判定役、PC）

前回は 12-23 09:00。数字は wiki 09:41 版（前の値は 08:40 版）。research: 1 の単位は判定しない。

**promote 1（fb_liq_dolomite_bera）・demote 0・fix 2（Benqi・PulseChain の値段）・契約は読んだが出すのを待つもの 1（fb_keeper_cooler_eth）・ほかは wait。** 本番の点検は ok（problems 0、09:40）。

## promote：fb_liq_dolomite_bera（Berachain の Dolomite の清算）
- 契約を最後まで読み、条件 (a) を満たした（中身は live/ai_reviewed.json と live/requests/2026-12-23-liq-dolomite-bera.md）。取り消しで失うのはガス代だけ。
- 送る係の静的検査が `exchange` で止めていた。DolomiteMargin から、清算の途中だけ動く形なので、検査の「呼び戻しの名前」に足した。呼び出し元の確かめを消した契約は止まることをテストにした。
- サーバーの paper のプラスは 0 回（23 回、清算できる口座 0）。根拠は契約を読んだことと、12-19 22:50・12-22 19:50 のオーナー指示。
- 期待：作った役の再現では、取られる 40 秒〜16 分前に +149〜+303 ドル（動かし直していない）。値下がりの日だけ。
- 残高：07:58 のブリッジの見積もりで 4.47 BERA。いまの残高は未確認（依頼 judge-20261223-1000-bera-balance）。
- すでに 1 件、相手（0x8defac3f）に取られた（ブロック 30485438）。その口座は単位の一覧に無かった。一覧のさかのぼりは途中。

## 契約は読んだが、まだ出さない：fb_keeper_cooler_eth
- 契約（CoolerKeeper）は、owner だけ・貸し手 3 つだけ・呼び戻しなし・gOHM が残るか WETH が minOut 未満なら取り消し・同じ取引で WETH を owner へ。問題は見つけていない。
- 待つ理由：最初の期限は 01-14 04:47 JST。今デプロイしても 3 週間使わず、Ethereum の残高（要る額に足りず見送った回がある。07:11 に 0.000636 ETH）を減らすだけ。
- 先に、constructor の番地を RPC で確かめる（依頼 judge-20261223-1000-cooler-args）。**01-10 ごろの回で載せる。**

## fix
1. **fb_liq_benqi_avax（P157、閉じた）**：機会 32 → 36、全部取り消し。答えが来た：5 つのプールの BUSD は合計 約 387（33・3・53・148・150）で、返す額 最大 約 8,500 に届かない。買う形に作り直しても取れないので、BUSD の借金を選ばないようにした。同じ人にほかの借金があれば、そちらを試す。
2. **PulseChain の値段（P165）**：審査済みに載せた fb_keeper_liquidloans_pls が price_unknown で止まった。「coingecko:pulsechain」では値段が返らない。だめなときだけ、ラップした native の番地（pulse:0xa107…）で聞き直す。これで返るかはサーバーで未確認。返らなければ今までどおり送らない。

## 前回載せた 4 つのデプロイ
- Dolomite（Arbitrum）・Fluid 2 つ：出た。09:19 にデプロイ 3 件・0.199 ドルの記録があり、3 つとも本番の runner に入り、止まった理由の一覧に無い。
- fb_keeper_liquidloans_pls：上の fix 2。残高も 0。

## 本番の送信
- **RAIN（fb_keeper_rain_poly）の最初の回：負け。損 0.053 ドル**（8 本とも取り消し。勝者 132,750 gwei、こちら 1,575 gwei）。「損益がマイナスなら止める」の決まりに当たるが、**止めない**：オーナーがこの 1 件を名指しで許可し、負ける日がある前提（1 日 数セント）で始めたもの。過去 15 日のうち 5 日は、こちらの値段で届く勝者だった。
- **frxUSD の 2 単位（非公開の口）：通算 11 → 33 本、入った数 0・消えた数 33・損 0。** 作った役が 09:10 にチップの割合を 0.5 → 0.9 にした。その後は 13 本で 0 本。決めてある線（変えてから 40 本で 0 なら止める）まで、あと 27 本。

## 前回の直しの確認
- fb_liq_dolomite_arb：errors 12 / 14 回 → 32 / 163 回（増えた分は 149 回で 20）。機会 2,924 はほとんどが塵の口座。作った役が 09:21 に 1 ドル未満を試さない形にした。後の値は次の回。
- 中継（P162）：fb_keeper_ripcord の errors は 23 → 27（122 回で 4、前は 108 回で 7）。いま残っている理由は中継の再起動（09:20）の接続切れだけ。もう 1 回見る。
- 09:20 の再起動の接続切れが、ほとんどの単位の errors を 1〜4 増やした。単位の不具合ではない。

| 次に比べる値 | 08:40 版 | 09:41 版 |
|---|---|---|
| fb_peg_frxusd_eth の positive_verified | 20 | 30 |
| fb_peg_frxusd_v4_eth の positive_verified / 回 | 6 / 255 | 19 / 559 |
| 非公開の口の送信 / 入った数 | 11 / 0 | 33 / 0 |
| fb_liq_benqi_avax の機会 / 回 | 32 / 1,471 | 36 / 2,538 |
| fb_liq_dolomite_arb の errors / 回 | 12 / 14 | 32 / 163 |
| fb_liq_dolomite_bera の errors / 回 | なし | 10 / 23（うち 7 はログの幅。09:23 に作った役が直した） |
| fb_keeper_ripcord の errors / 回 | 23 / 392 | 27 / 514 |
| fb_liq_morpho_eth の opportunities（プラスは 0 のまま） | 812 | 972 |
| fb_liq_aave_mantle_agni の機会（全部売り道で取り消し） | 2 | 4 |

## 次の回で読む契約
fb_liq_qidao_base（Base の QiDao の清算。この回の終わりに届いた。まだ読んでいない）。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo（CELO 残高 0）。PulseChain も残高 0（08:02 の RPC）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。
- fb_keeper_ripcord（GOLD3x、あと 1.9% の値下がり）・usdn_eth（あと 6.2%）・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：変化なし。

## 1A に一番近い候補と足りないもの
frxUSD の 2 単位（デプロイ済み、プラス 30 回・19 回）：足りないのはブロックに入ること（33 本出して 0）。
