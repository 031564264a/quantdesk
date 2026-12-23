# 判定 2026-12-23 22:00 JST（Opus・paper 判定役、PC）

前回は 12-23 21:00。成績は wiki 21:36 版、前の値は 20:55 版（約 41 分の差）。research: 1 の単位は判定しない。

**promote 3（契約を確かめて審査済みに載せた）・fix 0・demote 0・ほかは wait（うち 6 単位は契約を読んだうえで保留）。** 新しい送信は無い（最後は 12-23 12:28）。

## オーナーに決めてほしいこと
- **利益の一部をブロックの作り手（block.coinbase）に払う契約を、本番に出してよいか。** 前回の 2 単位（fb_liq_midnight_bid_eth・fb_keeper_fxusd_bid_eth、7 割）に fb_liq_monolith_eth（依頼では 3 割）が加わった。Midnight の期限は 12-26 00:00 JST なので、12-25 の昼までに決まらなければ間に合わない。
- **入金待ち（残高 0）：** CELO・PLS・xDAI・zkSync の ETH（前回と同じ）。今回から X Layer の OKB（残高 0 をサーバーで確認）と Sei の SEI（作った役の記録で 0.00064）も加わる。Plume は残高を依頼中。

## promote
内容と弱いところは live/ai_reviewed.json と live/requests/<単位>.md。根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない（3 つとも 0 回）。
| 単位 | 成績 | 一緒に変えたもの |
|---|---|---|
| fb_liq_aave3_xlayer | 244 回・機会 0・errors 0。見ている借金 約 2,916 万ドル。いちばん近い人は健全度 1.011・116 万ドル | live/ai_live.py の CASH・NATIVE_CG に okb |
| fb_liq_aave3_sei | 92 回・機会 184（同じ小口 2 人の繰り返し。売り場の額が返済に届かないか、道が無い）・errors 21 | CALLBACKS に dragonswapV2SwapCallback・xeiV3SwapCallback。足す前は静的検査の指摘 2 → 後 0 |
| fb_liq_morpho_plume | 32 回・機会 0・errors 0 | WPLUME・WOKB の値段を native の値段で数える（WRAPPED_NATIVE）。前は DefiLlama のチェーン名の行が無く、読めない見込みだった |

## 保留（wait）。契約は読んだ
| 単位 | 契約の sha256 | 読んだ結果 | 載せない理由 |
|---|---|---|---|
| fb_liq_morpho_unichain | 446047b9… | 守りに問題は見つからなかった。hooks なしの v4 のプールだけ、売り切れなければ取り消し | CASH に unichain が無い。symbol・decimals を依頼 judge-20261223-2200-cash-unichain で聞いた。閉じ込めの確認の読み取りは中継で動いた（earner-20261223-2135-morpho-7d-unichain） |
| fb_liq_morpho_katana | 39e61047…（Base の本番の契約と同じ） | 問題なし | 利益が vbUSDC・vbUSDT で、決まりの「換金できるお金」に無い。同じ取引で決まりの通貨に替える道が要る |
| fb_liq_morpho_arc | 39e61047…（同じ） | 問題なし | Arc の USDC は印が 2 つ出て、送る直前の確かめが全部断る（作った役の記録）。数え方が決まるまで載せない。成績もまだ無い |
| fb_liq_monolith_eth | 9dcc5d81… | 清算の失敗・売り残し・換金不足は取り消し。払うのは minProfit の後の利益からだけで、契約の上限は 9 割 | 利益の一部を第三者に払う（上の「決めてほしいこと」） |
| fb_liq_midnight_bid_eth・fb_keeper_fxusd_bid_eth | 前回のまま | 前回のまま | 同じ |

作り手に払う 3 単位は、審査済みに載せていなくても、paper で positive_verified が 1 回出ると機械の関門だけでデプロイされうる（今の決まりどおり）。今はどれも 0。

## 前回の分の確認
- fb_liq_venus_zksync は見込みどおり deposit_needed になった。
- fb_liq_moonwell_split_base の positive_verified が 18 → 19（純益 約 0.0055 ドル）。送っていない：利益がガス代に対して小さい（margin）か確かめ直しが遅れた（slow_run）として、単位が依頼を止めている。決めた守りどおりなので直さない。
- **errors の合計（research と止めた単位を除く）：41 分で +391。** 多いのは u_*（調査・見張り）と fb_liq_aavefork_bsc_cb06 の +115（古いログの断り、P176）。同じ値を続けて比べるときは時間でそろえる。

| 次に比べる値 | 20:55 版 | 21:36 版 |
|---|---|---|
| fb_liq_aave2_avax の機会 / errors | 78 / 1,047 | 78 / 1,047 |
| fb_liq_aave2_poly_3f4a の errors | 1,361 | 1,365 |
| fb_liq_aavefork_bsc_cb06 の errors | 2,706 | 2,821 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,608 / 2,837 / 76 | 1,759 / 2,918 / 76 |
| fb_liq_moola_celo の機会 / プラス / errors | 52 / 1 / 79 | 58 / 1 / 82 |
| fb_liq_moonwell_split_base の機会 / プラス / errors | 126 / 18 / 1,411 | 128 / 19 / 1,411 |
| fb_redeem_base_6b29 の機会 / errors | 8 / 629 | 8 / 630 |
| fb_morpho_hold_base の機会 / errors | 18,993 / 321 | 19,058 / 323 |
| fb_liq_venus_zksync の回 / errors | 207 / 20 | 289 / 32 |
| fb_liq_aave3_xlayer の回 / errors | 162 / 0 | 244 / 0 |
| fb_liq_aave3_sei の回 / 機会 / errors | 10 / 20 / 7 | 92 / 184 / 21 |
| fb_liq_morpho_katana の回 / errors | 10 / 0 | 92 / 1 |
| fb_liq_morpho_unichain の回 / errors | （無し） | 36 / 4 |
| fb_liq_morpho_plume の回 / errors | （無し） | 32 / 0 |
| fb_liq_monolith_eth の回 / errors | （無し） | 80 / 0 |

fb_liq_morpho_unichain・katana の errors は、さかのぼりの幅が中継の上限を超えた断り。作った役が 21:25 に直した（この成績に効いているかは次の回に見る）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：期限 12-26 00:00 JST。fb_liq_morphopre_eth：静かな日の小口がプラスになること。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。
- fb_keeper_curve_fees_eth：12-28 09:00 JST。fb_keeper_cooler_eth：01-14 の期限（01-10 ごろの回で載せる）。
- fb_redeem_yamato_eth：ガスの上限が変わるか、償還できる枠が低いガスの日に開くこと。
- fb_auction_comet_multi・fb_keeper_arcadia_base・ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op・fxusd_eth：値下がり。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 次の回の最初に見るもの
1. 依頼 judge-20261223-2200-cash-unichain・-sei・-plume の答え。unichain が合っていれば CASH に足して fb_liq_morpho_unichain を載せる。USD₮0 を入れるかも決める（Mantle などでは入れていないが、Sei・Arbitrum には入っている）。
2. status/ai_live.json で、載せた 3 単位が deposit_needed かデプロイ済みか。
3. 12-24 09:00 JST の RAIN と vlCVX の結果。

## 1A に一番近い候補と足りないもの
前回と同じ fb_liq_moola_celo（eth_call のプラス 1 回。仮の試算と分かったもの、P147）。足りないのは CELO の残高と、本物のブロックでのプラス。
