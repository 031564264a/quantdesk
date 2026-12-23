# 判定 2026-12-23 13:00 JST（Opus・paper 判定役、PC）

前回は 12-23 12:00。数字は wiki 12:43 版（前の値は 11:34 版）。research: 1 の単位は判定しない。

**promote 3（新しい単位の契約を確かめて審査済みに載せた）・fix 1（同じ形の 15 単位）・demote 0・ほかは wait。** 本番の点検は ok（problems 0、12:43）。

## promote：契約を確かめて載せた 3 単位
| 単位 | チェーン | 回数 | paper のプラス | 待っている出来事 |
|---|---|---|---|---|
| fb_liq_qidao_poly | Polygon | 106 | 0 | 金庫 169d4704 の 55〜57 番（余裕の比 1.154） |
| fb_liq_aave2_curve_poly | Polygon | 50 | 0 | WETH・WBTC の急な値下がり |
| fb_liq_aave2_curve_avax | Avalanche | 8 | 0 | 同じ |

- 3 つとも live/Contract.sol を最後まで読み、静的検査も通った。確かめた内容は live/ai_reviewed.json と live/requests/ にある。
- paper のプラスは 0 回。12-05 の再現（作った役の測定）は動かし直していない。
- デプロイは未確認（live/ai_live.py が自動で行う。次の回に ai_live.json で見る）。
- Curve の 2 単位は、預かり証の丸めで黒字の依頼が止まることがある（P170）。守りを緩める話なので、オーナーに聞く。

## fix：担保に使えない預け入れを選んでいた（P171）
前回残すようにした取り消しの文字が読めた。**fb_liq_aave2_poly_3f4a の取り消しは全部 Error 43（この担保は清算できない）**で、4 人とも担保に USDT を選んでいた。
単位は残高の大きさだけで担保を選び、清算の線が 0 の資産か、担保の印が無い預け入れかを見ていなかった。
- 直し：線と借り手の設定を読み、使えない預け入れを外す。同じコードを持つ、動いている 15 単位に入れた。
- 今の 4 人は借入 0.55〜1.69 ドルで、損は小さい。大口でも同じ形なら逃していたはずだが、実際に逃した件は確かめていない。
- 直す前：11:34 → 12:43 で機会 +8・取り消し +8。次の回は Error 43 が 0 のはず。
- USDT の線が本当に 0 かは未確認（RPC の依頼 judge-20261223-1300-poly-usdt-collateral の答え待ち）。

## 前回の直しの結果
- **fb_liq_dolomite_arb：効いた。** 機会 +602 に対し dust_skipped +2,143（前は 2,368 と 2,368 で同じ数）。機会 +602 は直しが入る前の回の分を含む可能性があり、分けて測っていない。
- **fb_liq_aave_mantle_agni：** 借入 0xfc421ad3（GHO）を買えるプールは、知っている 3 つの工場の 75 通りの組で 0 件。機会 8 → 11 は同じ 1 人（0.52 ドル）。GHO の借り手は今の売り場では取れない。別の工場を探すのは作り手の仕事として残す。

## 本番の送信
fb_liq_moonwell_split_base が 12:28 に 1 件：受け取り 0.0352 − ガス 0.0113 = **+0.0239 ドル**（受領書、0xd2615f68…547c）。受領書のある 2 件の合計は +0.0459 ドル。frxUSD の 2 単位は関門で止まっている（「単位が止まっている」）。

| 次に比べる値 | 11:34 版 | 12:43 版 |
|---|---|---|
| fb_liq_aave2_poly_3f4a の機会 / sim_revert_protocol | 29 / 13 | 37 / 21 |
| fb_liq_dolomite_arb の機会 / dust_skipped | 9,076 / 7,630 | 9,678 / 9,773 |
| fb_liq_aave_mantle_agni の機会 | 8 | 11 |
| fb_liq_moola_celo の機会（プラス） | 1（1） | 4（1） |
| fb_liq_moonwell_split_base の機会 / プラス | 114 / 15 | 118 / 16 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,094 / 1,727 / 69 | 1,098 / 1,862 / 71 |
| fb_liq_qidao_op の errors / 回 | 54 / 716 | 54 / 2,044 |
| fb_liq_dolomite_bera の errors / 回 | 13 / 300 | 15 / 501 |
| fb_liq_euler_arb_0a1e の errors | 2,483 | 2,483 |
| fb_liq_benqi_avax の機会 / 回 | 38 / 4,571 | 38 / 5,764 |

errors の増えは、どの単位も 1 時間で 0〜3。moola_celo の新しい 3 件は、借入 0.67〜2.14 ドルの小口で換金不足か赤字。

## 引き継ぎ
- **ガス価格の上限（P169）：** 稼ぎ手の提案（avalanche 25 → 230 など）は、この役では変えていない（この役の指示は limits.yaml に触らない）。上限のままだと、今回載せた curve_avax は 12-05 のような日に送れない。運用役かオーナーに。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。fb_keeper_cooler_eth：01-10 ごろの回で載せる。
- fb_keeper_ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり（余裕は今回は読み直していない）。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：変化なし。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回）だけ。足りないのは CELO の残高。
