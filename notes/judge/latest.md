# 判定 2026-12-23 16:00 JST（Opus・paper 判定役、PC）

前回は 12-23 15:00。成績は wiki 15:37 版、前の値は 14:37 版。research: 1 の単位は判定しない。

**promote 1（契約を確かめて審査済みに載せた）・fix 1（原因はまだ不明。理由を残すようにした）・demote 0・ほかは wait。** 本番の点検は ok（problems 0、15:37）。前回から新しい送信は無い（最後は 12:28）。

## promote：契約を確かめて載せた 1 単位
| 単位 | チェーン | 回数 | paper のプラス | 待っている出来事 |
|---|---|---|---|---|
| fb_liq_qidao_avax | Avalanche | 28 | 0 | AVAX があと約 12% 下がること（作り手の計算） |

- live/Contract.sol を最後まで読んだ。静的検査と anvil のテストも通った。確かめた内容と弱いところは live/ai_reviewed.json と live/requests/fb_liq_qidao_avax.md にある。
- 根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない。12-05 の再現は作り手の測定で、動かし直していない。
- 機会 624 件は担保がほぼ空の金庫 4 つを試し続けたもので、全部取り消し。作り手が 15:36 に直した（b9fa57a0b）。15:37 版にはまだ効いていない。
- デプロイは未確認（live/ai_live.py が自動で行う）。

## fix：fb_liq_aave2_avax の取り消し（P175）
- **測定：** 機会 14 → 39（986 回）。清算の取り消し +21・売りの取り消し +2・赤字 +2。14:34 から、約 30 分ごとに約 11 件ずつ増える。
- **前回の直し（P171）では止まらなかった。** 別の原因とみられるが、理由が成績に残らないため未確認。
- **したこと：** 借り手・通貨・理由の文字を新しい 12 件だけ残す（misses）。貸し手（Balancer・Aave v3）の残高と設定をサーバーに依頼した（judge-20261223-1600-aave2-avax-lenders）。取り消し自体はまだ減らない。

## 前回の分の確認
- **P171（Polygon の Error 43）：** fb_liq_aave2_poly_3f4a の機会は 53 → 53（750 回）。閉じた。
- **fb_auction_comet_multi・fb_keeper_arcadia_base：** 速い runner の回数になり（+1,901・+1,053 回）、ai_live.json の止まっている一覧に arcadia は無い。デプロイ済みとみられるが、契約の番地は読めていない。comet は Linea だけ残高不足（0.43 ドル）で止まっている。
- **Base の paper の枠（P173）：** arcadia・euler_base・ripcord・morpho_hold_base・sumer の errors はどれも +0。閉じるのは 24 時間ぶり返さなければ。

| 次に比べる値 | 14:37 版 | 15:37 版 |
|---|---|---|
| fb_liq_aave2_avax の機会 | 14 | 39 |
| fb_liq_aave2_poly_3f4a の機会 | 53 | 53 |
| fb_liq_qidao_avax の機会 / 回 | — | 624 / 28 |
| fb_liq_aave_mantle_agni の機会 | 14 | 16 |
| fb_liq_moola_celo の機会 / プラス / errors | 16 / 1 / 58 | 22 / 1 / 59 |
| fb_liq_moonwell_split_base の機会 / プラス | 118 / 16 | 118 / 16 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,220 / 2,088 / 72 | 1,355 / 2,202 / 73 |
| fb_morpho_hold_base の機会 / errors | 18,258 / 282 | 18,362 / 282 |
| fb_auction_comet_multi の回 / errors | 40 / 1 | 1,941 / 11 |

- morpho_eth の +135 は、売りの取り消し 106・清算の取り消し 28 など（1 件は通信の失敗）。プラスは 0。作り手が 15:34 に売り道を足した（f62b7072d）ので、効いたかは次の回に見る。
- mantle_agni の +2 は前と同じ 1 人（0.52 ドル、売る道が無い）。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）・fb_auction_comet_multi の Linea（残高 0.43 ドル）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。fb_keeper_cooler_eth：01-10 ごろの回で載せる。
- fb_auction_comet_multi・fb_keeper_arcadia_base・ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり（余裕は読み直していない）。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回。12-23 03:00 に仮の試算と分かったもの、P147）だけ。足りないのは CELO の残高と、本物のブロックでのプラス。
