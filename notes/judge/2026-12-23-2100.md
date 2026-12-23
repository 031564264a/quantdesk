# 判定 2026-12-23 21:00 JST（Opus・paper 判定役、PC）

前回は 12-23 19:00（20:00 の回は途中で止まり、push されていない。残っていた変更は、契約を読み直して確かめてから使った）。成績は wiki 20:52 版、前の値は 18:40 版。research: 1 の単位は判定しない。

**promote 1（契約を確かめて審査済みに載せた）・fix 0・demote 0・ほかは wait（うち 3 単位は下の理由で保留）。** 新しい送信は無い（最後は 12:28）。paper の新しいプラスも 0。

## オーナーに決めてほしいこと
- **利益の 7 割をブロックの作り手（block.coinbase）に払う契約を、本番に出してよいか。** 対象は fb_liq_midnight_bid_eth と fb_keeper_fxusd_bid_eth。Midnight の期限は 12-26 00:00 JST なので、12-25 の昼までに決まらなければ間に合わない。下の「保留」を参照。
- **入金待ち（残高 0）：** CELO・PLS・xDAI・zkSync の ETH。前回と同じ。

## promote：fb_liq_venus_zksync（zkSync Era の Venus Core の清算）
- live/Contract.sol を最後まで読んだ。確かめた内容と弱いところは live/ai_reviewed.json と live/requests/fb_liq_venus_zksync.md にある。
- live/ai_live.py の CALLBACKS に pancakeV3FlashCallback を足した。プールが必ず呼び返す名前で、変えられない。足す前は関門が「owner 以外が呼べる」で止めていた。呼び出し元の確かめは静的検査が今までどおり求める。足した後の静的検査は問題 0。
- 根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない（199 回・機会 0・errors 19）。
- 見通し：ふだんの機会は 0。12-03 からは割れた次のブロックで取られている。残高が 0 なので、入金があるまでデプロイされない。

## 保留（wait）にした 3 単位。契約は読んだ
| 単位 | 契約の sha256 | 読んだ結果 | 載せない理由 |
|---|---|---|---|
| fb_liq_midnight_bid_eth | e9334f94… | 審査済みの fb_liq_midnight_eth との差分を全部読んだ。払うのは minProfit を通った後の利益からだけ、取り消しなら 0、残りは全部 owner へ | 利益の 7 割を第三者に送る。判定役の条件は「任意の宛先への呼び出しが無い」「利益は owner へ送る」で、この形はそのままでは満たさない。うちで初めてなので、判定役だけでは決めない |
| fb_keeper_fxusd_bid_eth | 0c4b665d… | 審査済みの fb_keeper_fxusd_eth との差分を全部読んだ。minProfit は払った後に残る額で確かめる | 同じ |
| fb_liq_aave3_xlayer | fabc37b8… | 最後まで読んだ。守りに問題は見つからなかった。利益は同じ取引で USDC にして owner へ、売り残しは取り消し | X Layer（okb）が CASH・NATIVE_CG に無く、今は送れない。symbol・decimals と閉じ込めの確認が動くかを依頼 judge-20261223-2000-okb-cash で聞いた（答え待ち・未確認）。先に載せると、残高があるときデプロイ代だけ払う |

作り手に払う 2 単位について：
- 作った役の計算では、7 割の払いで勝てるのは過去 21 例中 5 例。相手が居ないときは、払う分だけ手取りが減る。
- **審査済みに載せていなくても、paper で positive_verified が 1 回出ると、機械の関門だけでデプロイされうる**（今の決まりどおりの動き）。今はどちらも 0。
- 審査済みの元の 2 単位（fb_liq_midnight_eth・fb_keeper_fxusd_eth）はそのまま動く。
- 許可が出たら：同じ借り手に新旧の両方が依頼を出す。送信の番号が同じなので入るのは 1 本だけだが、どちらが入るかは選べない。載せる回に、古い方をどうするかも決める。

## 前回の分の確認
- fb_liq_aave3_zksync・fb_liq_rmm_gnosis は deposit_needed のまま。
- fb_keeper_fxusd_eth は 8 → 582 回、機会 0・errors 0。作った役の記録では 12-23 19:04 にデプロイ済み（この回では受領書を見ていない）。
- fb_liq_morphopre_eth は初めて機会が出た（0 → 19、全部 sim_negative）。例は利益 0.0439 ドルに対しガス代 0.1197 ドル。0x33d26bf5 が 3 件取った。待ちのまま。
- **errors の合計（research と止めた単位を除く、今の印で両方を数えた値）：** 116,229 → 117,384（約 2 時間 10 分で +1,155）。前回のノートの増え方とは数え方が同じか確かめていないので、比べない。
- 単位で一番増えたのは fb_liq_aavefork_bsc_cb06 の +372。古いログを読む所だけの断り（P176）で、新しい側は最新まで進んでいる（scan.fwd 141,019,698、先頭 141,019,699）。単位の fix にはしない。

| 次に比べる値 | 18:40 版 | 20:52 版 |
|---|---|---|
| fb_liq_aave2_avax の機会 / errors | 78 / 1,047 | 78 / 1,047 |
| fb_liq_aave2_poly_3f4a の errors | 1,354 | 1,360 |
| fb_liq_aavefork_bsc_cb06 の errors | 2,323 | 2,695 |
| fb_liq_fraxlend_hyperevm の回 / errors | 571 / 162 | 1,140 / 163 |
| fb_liq_hyperlend_alg_hyperevm の errors | 148 | 148 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,481 / 2,566 / 75 | 1,608 / 2,829 / 76 |
| fb_liq_moola_celo の機会 / プラス / errors | 40 / 1 / 75 | 52 / 1 / 79 |
| fb_liq_moonwell_split_base の機会 / プラス / errors | 122 / 18 / 1,411 | 126 / 18 / 1,411 |
| fb_redeem_base_6b29 の機会 / errors | 8 / 622 | 8 / 628 |
| fb_morpho_hold_base の機会 / errors | 18,749 / 317 | 18,988 / 321 |
| fb_liq_venus_zksync の回 / errors | （無し） | 199 / 19 |
| fb_liq_aave3_xlayer の回 / errors | （無し） | 154 / 0 |

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo・fb_keeper_mento_cdp_celo（CELO）、fb_keeper_liquidloans_pls（PLS）、fb_liq_rmm_gnosis（xDAI）、fb_liq_aave3_zksync（zkSync の ETH）。fb_liq_venus_zksync も次の同期からここに入る見込み。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：期限 12-26 00:00 JST。fb_liq_morphopre_eth：静かな日の小口が paper でプラスになったら出す。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。
- fb_keeper_curve_fees_eth：12-28 09:00 JST。fb_keeper_cooler_eth：01-14 の期限（01-10 ごろの回で載せる）。
- fb_redeem_yamato_eth：ガスの上限が変わるか、償還できる枠が低いガスの日に開くこと。
- fb_auction_comet_multi・fb_keeper_arcadia_base・ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op・fxusd_eth：値下がり。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 次の回の最初に見るもの
1. 依頼 judge-20261223-2000-okb-cash の答え。合っていれば okb を CASH・NATIVE_CG に足し、fb_liq_aave3_xlayer を載せる。
2. この回の間に push された新しい単位（fb_liq_monolith_eth・fb_liq_morpho_katana・fb_liq_aave3_sei）。成績がまだ無く、この回では契約を読んでいない。
3. 12-24 09:00 JST の RAIN と vlCVX の結果。

## 1A に一番近い候補と足りないもの
前回と同じ fb_liq_moola_celo（eth_call のプラス 1 回。仮の試算と分かったもの、P147）。足りないのは CELO の残高と、本物のブロックでのプラス。
