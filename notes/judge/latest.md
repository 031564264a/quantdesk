# 判定 2026-12-23 23:00 JST（Opus・paper 判定役、PC）

前回は 12-23 22:00。成績は wiki 22:43 版、前の値は 21:36 版（約 67 分の差）。research: 1 の単位は判定しない。

**promote 0・fix 1（fb_liq_morpho_katana。同じ作りの 4 単位も一緒に直した）・demote 0・ほかは wait。** 新しい送信は無い（最後は 12-23 12:28）。positive_verified が増えた単位も無い。

## fix：fb_liq_morpho_katana（P183）
- **仮説**：機会 136 件は本物ではなく、担保がほぼ無い貸し倒れの 4 人を毎回試算しているだけ。
- **測定**：21:36 → 22:43 の版で機会 0 → 136（34 回 × 同じ 4 人）、全部 sim_revert_protocol。4 人の健全度は 0〜0.000001、借金は 1 人 10,762〜18,009 ドル。割れた人は 19 人いて、借金の大きい順に 4 人だけを試すので、本物の機会が後ろに居ても見えない。割れた人が居ると、割れる寸前の人の 1 秒ごとの読み直しも止まっていた。
- **直し**：清算で動かせる額（借金と担保の小さい方）が下限未満の人を外し、その額の大きい順に試す。arc・xlayer・unichain・plume も同じ作りなので同じ直しを入れた。kaia・flr は選び方は同じだが機会 0 で困っておらず、変えていない。
- **確かめ**：新しいテスト 10 件は、直す前の版で全部失敗・直した後で全部通過。サーバーでの効き目は未確認（次の回）。4 人の担保の残高は依頼 judge-20261223-2300-katana-bad-debt の答え待ち。

## 前回の依頼の答え（22:03 に届いた）
| チェーン | 確かめたこと | 残高 |
|---|---|---|
| Unichain | WETH 18 桁・USDC 6 桁・USD₮0 6 桁。eth_simulateV1・debug_traceCall とも動く | 0 |
| Sei | WSEI 18 桁・USDC 6 桁・USD₮0 6 桁。debug_traceCall は動く、eth_simulateV1 は無い | 0（作った役の記録 0.00064 SEI・meta の 5 SEI とは違う） |
| Plume | WPLUME 18 桁。eth_simulateV1 は動く、debug_traceCall は鍵が要ると断られた | 0 |

Unichain の WETH・USDC を live/ai_live.py の CASH に足した（前：unichain なし＝必ず送れない）。USD₮0 は決まりの一覧に無いので入れない。USD₮0 で利益が残る依頼は送られない。

## 採算（12-23 22:45 のオーナー決定、P182）
「取れる見込み」は 1 本も勝っていないので測れていない。代わりに、**30 日で戻すのに要る割合**（デプロイ代 ÷ 相手の残り 30 日分）を出した。小さいほど戻しやすい。1 日の額は、作った役が見つけた相手の残りを 12-05 からの 18 日で割った粗い値で、値下がりの日に固まっている。

| 単位 | デプロイ代 | 相手の残り | 要る割合 | 判断 |
|---|---|---|---|---|
| fb_liq_aave3_sei（載っている） | 約 0.008 ドル（500 万ガス・55 gwei と置いた概算） | 1 日 0.39 ドル（markets.json の 24 時間） | 約 0.07% | そのまま |
| fb_liq_aave3_zksync（同） | 約 0.80 ドル（作った役の見積もり） | 12-05 に 9 件 1,669 ドル | 約 0.03% | そのまま |
| fb_liq_venus_zksync（同） | 同じくらいと置いた | 2 件 290 ドル | 約 0.2% | そのまま |
| fb_liq_rmm_gnosis・fb_liq_morpho_plume・fb_keeper_mento_cdp_celo（同） | 測っていない | 71 ドル 1 件／4.8 ドル 3 件／36 ドル 3 件 | 出せない | そのまま。mento は最近の相手の形をこの契約では取れない |
| fb_liq_aave3_xlayer・fb_keeper_liquidloans_pls（同） | 測っていない | 実例の額が無い | 出せない | 決まりどおりなら載せない側。下に書いた理由で、外さずに残した |
| fb_liq_morpho_unichain（載っていない） | 測っていない（ガス価格は 0.0084 gwei と低い） | 12-05 に 2 件 41 ドル | 出せない | **載せない**。契約に問題は無い |
| fb_liq_morpho_xlayer（載っていない） | 測っていない | 見つけた 3 件のうち額が分かる 2 件で 1.12 ドル。約 1 秒で取られる | 出せない | **載せない**。契約は Base の本番と同じ sha256（39e61047…） |

載っている単位を外さなかった理由：今の決まりでは、プラスか依頼が 1 回出るまで置かれないので、載せたままでも費用は 0。載っていない単位も、positive_verified が 1 回出れば機械の関門を通って自動で置かれる。

## オーナーに決めてほしいこと
- **利益の一部をブロックの作り手に払う契約を、本番に出してよいか**（前回から継続。fb_liq_midnight_bid_eth・fb_keeper_fxusd_bid_eth・fb_liq_monolith_eth）。Midnight の期限は 12-26 00:00 JST なので、12-25 の昼までに。
- 入金は、プラスが出るまで急がなくてよい（12-23 22:45 の決定）。

## meta の「paper-judge へ」への返事
① 審査待ち：unichain・xlayer は上のとおり。katana（利益が vbUSDC・vbUSDT）、arc（USDC の印が 2 つ）、monolith（オーナーの判断待ち）は前回の保留のまま。lendle_mantle は小さすぎるので止めたまま。② 上の表。③ CASH に足した。④ fb_liq_dolomite_arb の errors は 392（+2）で、直す必要なし。⑤ P175：fb_liq_aave2_avax の機会は 78 のまま。17:42 から 24 時間はたっていないので、まだ閉じない。P162：fb_keeper_ripcord の errors は 67 分で 142 → 147。「block not found」かどうかは分けて見ていないので、まだ閉じない。

## errors
合計（research と止めた単位を除く）は 67 分で +354。大きいのは fb_liq_aavefork_bsc_cb06 +138（古いログの断り。続いているが、新しい側は読めている）、fb_liq_morpho_arc +34（さかのぼりの幅の断り。22:43 より前の版の分があり、作った役が直した bc81cbaf9 の効き目は次の回に見る）、fb_liq_silo1_all_arb +20、fb_liq_venus_zksync +17。

| 次に比べる値 | 21:36 版 | 22:43 版 |
|---|---|---|
| fb_liq_morpho_katana の回 / 機会 / errors | 92 / 0 / 1 | 226 / 136 / 2 |
| fb_liq_morpho_arc の回 / errors | （無し） | 118 / 34 |
| fb_liq_morpho_xlayer の回 / errors | （無し） | 66 / 0 |
| fb_liq_morpho_unichain の回 / errors | 36 / 4 | 167 / 10 |
| fb_liq_morpho_plume の回 / errors | 32 / 0 | 166 / 0 |
| fb_liq_aave2_avax の機会 / errors | 78 / 1,047 | 78 / 1,048 |
| fb_liq_aave2_poly_3f4a の errors | 1,365 | 1,372 |
| fb_liq_aavefork_bsc_cb06 の errors | 2,821 | 2,959 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,759 / 2,918 / 76 | 1,764 / 3,053 / 78 |
| fb_liq_morphopre_eth の機会 / errors | 19 / 0 | 104 / 4 |
| fb_liq_moola_celo の機会 / プラス / errors | 58 / 1 / 82 | 64 / 1 / 86 |
| fb_liq_moonwell_split_base の機会 / プラス / errors | 128 / 19 / 1,411 | 128 / 19 / 1,411 |
| fb_redeem_base_6b29 の機会 / errors | 8 / 630 | 8 / 638 |
| fb_morpho_hold_base の機会 / errors | 19,058 / 323 | 19,237 / 324 |
| fb_liq_venus_zksync の回 / errors | 289 / 32 | 423 / 49 |
| fb_liq_aave3_xlayer の回 / errors | 244 / 0 | 378 / 0 |
| fb_liq_aave3_sei の回 / 機会 / errors | 92 / 184 / 21 | 226 / 452 / 21 |
| fb_liq_monolith_eth の回 / errors | 80 / 0 | 214 / 0 |

## wait（待っている出来事。前回から変わらない）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_morphopre_eth：同じ 1 人の小口を相手が取っている。最新の試算は利益 0.058 ドル − ガス 0.145 ドルで赤字。静かな日にガスが下がるか、額が増えること。
- fb_liq_aave3_sei：同じ小口 2 人（借金 9.13・3.79 ドル）。売っても返済に届かないか、道が無い。
- fb_liq_midnight_eth・midnight_bid_eth：期限 12-26 00:00 JST。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly（予行の試算は約 9.99 ドル）・fb_keeper_vlcvx_kick_eth（同 約 164 ドル）：12-24 09:00 JST。どちらも先を越されなければの額。
- fb_keeper_curve_fees_eth：12-28 09:00 JST。fb_keeper_cooler_eth：01-14 の期限。
- 値下がり待ち：fb_auction_comet_multi・fb_keeper_arcadia_base・ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op・fxusd_eth。
- fb_auction_folio_base：次の競売。fb_redeem_*：償還の差か安い売り物。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 次の回の最初に見るもの
1. fb_liq_morpho_katana の機会が 1 回 4 件ずつ増えるのが止まったか。依頼 judge-20261223-2300-katana-bad-debt の答え。
2. status/ai_live.json の deposit_needed が plus_waiting に変わったか。
3. 12-24 09:00 JST の RAIN と vlCVX の結果。

## 1A に一番近い候補と足りないもの
前回と同じ fb_liq_moola_celo（プラス 1 回は仮の試算、P147）。足りないのは本物のブロックでのプラスと CELO の残高。直近 24 時間にこの市場で相手が大口を 1 件取っている（markets.json で 367 ドル、受け取った残りは 131 ドル。同じブロックの速さの勝負）。
