# 判定 2026-12-23 12:00 JST（Opus・paper 判定役、PC）

前回は 12-23 11:00。数字は wiki 11:34 版（前の値は 10:35 版）。research: 1 の単位は判定しない。

**promote 0・demote 2（frxUSD の 2 単位）・fix 2（数え方と理由の記録）・ほかは wait。** 本番の点検は ok（problems 0、11:34）。

## demote：frxUSD の 2 単位（fb_peg_frxusd_eth・fb_peg_frxusd_v4_eth）
- 非公開の口で通算 66 本出して、入った数 0・消えた数 64・待ち 2・取り消し 0・損 0。
- チップの割合を 0.9 にしてから（09:11 版で 22 本）44 本、結果の出た 42 本で 0 本。決めてあった線（40 本で 0 なら止める）を超えた。
- paper の試算は黒字のまま（positive_verified 41 と 39）。足りないのは機会ではなく、ブロックに入る力。相手は利益の約 98.6% を払っている（作った役の 1 件の測定）。
- 再開の条件：取引の中で作り手に払う形に変え、同じブロックの相手に勝てると示せたとき。
- live/ai_reviewed.json の fb_peg_frxusd_eth は残した（契約の確認は有効で、損も出ていない。DISABLED の間は関門で止まる）。

## 前回の直しの結果（P168、閉じた）
中継と qidao_op の直しが入った後（11:00 の版 → 11:34 版）、errors の増えは 4 単位とも 0。

| 単位 | 直す前の 1 時間の増え | 直した後（34 分） |
|---|---|---|
| fb_liq_qidao_op | 49 / 49 回 | 0 / 617 回 |
| fb_liq_euler_arb_0a1e | 137 | 0 / 752 回 |
| fb_liq_fluid_arb | 24 | 0 / 108 回 |
| fb_liq_silo1_all_arb | 20 | 0 / 748 回 |

qidao_op は一覧を読み終えた：借金のある金庫 189、借金の合計 33,019 MAI、割れたもの 0。Optimism の残高は 0.5587 ETH（依頼 judge-20261223-1100-op-qidao の答え、11:00）。
QiDao の 2 単位は「止まった理由」の一覧に無く、本番の runner で動いている（デプロイ済みと判断。契約の番地は未確認）。

## fix
1. **fb_liq_dolomite_arb**：1 ドル未満の担保の口座を毎ブロック「機会」に数えていた。機会 6,708 → 9,076 の増えた 2,368 は全部これ。数えないようにした（dust_skipped には残る）。次の回は、機会の増えが dust_skipped の増えより小さくなるはず。
2. **fb_liq_aave2_poly_3f4a**：取り消し 8 回（借り手 4 人、借入 0.55〜1.69 ドル）の理由が番号 0x08c379a0 だけで、中身が読めなかった。文字を残すようにした。原因はまだ分からない。

## 調べている途中
- fb_liq_aave_mantle_agni：機会 6 → 8。残した記録 1 件の理由は no_pool（担保 WETH・借入 0xfc421ad3、0.52 ドル）。借入を買えるプールが知っている 3 つの工場にあるかを依頼した（judge-20261223-1200-mantle-agni-debt-pools）。今の額は小さいが、大きい借り手が割れたときに同じ理由で逃す。
- fb_liq_morpho_eth：機会 +119、全部売り道で取り消し。大半は同じ担保 2 つ（0x4956b52a が +60、0x66a1e37c が +49）を 2 時間おきに試し直した分。回数は理由に止めない。
- paper の optimism の詰まり（P167）：8 回続き。3,969 回の呼び出しに待ち 6,053（前は 3,143 回に 3,661）。断りは 0。qidao_op が加わって呼び出しが増えた分を含む。未対応。

## 本番の送信
frxUSD のほかは新しい送信なし（記録の最後は 04:26 の moonwell_split_base、受け取り 0.0339 − ガス 0.0119 ドル）。

| 次に比べる値 | 10:35 版 | 11:34 版 |
|---|---|---|
| 非公開の口の送信 / 入った数 | 45 / 0 | 66 / 0 |
| fb_liq_qidao_op の errors / 回 | 49 / 49 | 54 / 716 |
| fb_liq_qidao_base の errors / 回 | 1 / 75 | 2 / 231 |
| fb_liq_euler_arb_0a1e の errors | 2,396 | 2,483 |
| fb_liq_dolomite_arb の機会 / dust_skipped | 6,708 / 5,262 | 9,076 / 7,630 |
| fb_liq_dolomite_bera の errors / 回 | 11 / 120 | 13 / 300 |
| fb_liq_aave2_poly_3f4a の機会 | 21 | 29 |
| fb_liq_aave_mantle_agni の機会 | 6 | 8 |
| fb_liq_morpho_eth の機会（プラスは 0 のまま） | 975 | 1,094 |
| fb_liq_benqi_avax の機会 / 回 | 38 / 3,518 | 38 / 4,571 |
| fb_keeper_ripcord の errors / 回 | 30 / 621 | 33 / 741 |

11:00 ごろの中継の入れ替えで、多くの単位の errors が 1〜3 増えた。単位の不具合ではない。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。fb_keeper_cooler_eth：01-10 ごろの回で載せる。
- fb_keeper_ripcord（GOLD3x、あと 1.9% の値下がり）・usdn_eth（あと 5.1%、前は 6.2%）・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：変化なし。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回）だけ。足りないのは CELO の残高。
