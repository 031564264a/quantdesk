# 判定 2026-12-23 15:00 JST（Opus・paper 判定役、PC）

前回は 12-23 14:00。成績は wiki 14:37 版、前の値は 13:38 版。research: 1 の単位は判定しない。

**promote 2（契約を確かめて審査済みに載せた）・fix 1 件（16 単位に同じ直し）・demote 0・ほかは wait。** 本番の点検は ok（problems 0、14:37）。前回から新しい送信は無い。

## promote：契約を確かめて載せた 2 単位
| 単位 | チェーン | 回数 | paper のプラス | 待っている出来事 |
|---|---|---|---|---|
| fb_auction_comet_multi | Optimism・Arbitrum・Base・Polygon・Ethereum | 40 | 0 | 値下がりの日に Compound v3 が引き取る担保（今の在庫は塵だけ） |
| fb_keeper_arcadia_base | Base | 184 | 0 | 割れる口座（一番近い人は余裕の比 1.055、借金 1,406 ドル） |

- どちらも live/Contract.sol を最後まで読んだ。静的検査と、手元のチェーン（anvil）でのテストも通った。確かめた内容と弱いところは live/ai_reviewed.json と live/requests/ にある。
- 根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない。過去の再現は作った役の測定で、動かし直していない。
- デプロイは未確認（live/ai_live.py が自動で行う。次の回に見る）。
- **オーナーの判断待ち（P174）：** Arbitrum の一番大きい割引売りは、ガス代の見込みが 2.4〜2.7 ドルで、1 回の上限 2 ドルを超えるため送られない見込み。作り手の案は 2 → 5 ドル。この定期の作業は limits.yaml に触らない決まりなので、変えていない。

## fix：前回の直し（P171）は効いていなかった
- **測定：** fb_liq_aave2_poly_3f4a の機会は 45 → 53。記録に残る 8 件は全部、前と同じ 4 人の Error 43（ブロック 99530803〜99532027。直しの push より後）。
- **原因：** 単位は資産の一覧を 6 時間覚えている。直しの前に覚えた一覧には「担保に使えない」の印が無く、直した判定が働かなかった（コードから。サーバーの記憶そのものは見ていない）。
- **直し：** 印の無い一覧は、期限の内でも読み直す。同じ形の 16 単位に入れ、テストを足した。
- **次に見る値：** この単位の機会が 53 のまま増えないこと。
- fb_liq_aave2_avax も機会が 1 → 14（清算の取り消し +12、売りの取り消し +1）。同じ原因かは、理由の文字が成績に残っていないので未確認。直しの後に止まるかで見る。

## 前回の分の確認
- **aave4_avax・aave4_op・aave2_loop_poly：** 速い runner（本番に出た単位が回る側）に入り、ai_live.json の止まっている一覧に無い。デプロイ済みとみられるが、契約の番地は読めていない。
- **Base の paper の枠（P173）：** 失敗は 17〜37% → 0〜7% の回に減った（arcadia 0/116、euler_base 0/58、ripcord 1/116、morpho_hold_base 4/58、sumer 0/58）。何が効いたかは確かめていない。

| 次に比べる値 | 13:38 版 | 14:37 版 |
|---|---|---|
| fb_liq_aave2_poly_3f4a の機会 | 45 | 53 |
| fb_liq_aave2_avax の機会 | 1 | 14 |
| fb_liq_dolomite_arb の機会 / 回 | 9,678 / 786 | 9,678 / 957 |
| fb_liq_aave_mantle_agni の機会 | 12 | 14 |
| fb_liq_moola_celo の機会 / プラス / errors | 10 / 1 / 57 | 16 / 1 / 58 |
| fb_liq_moonwell_split_base の機会 / プラス | 118 / 16 | 118 / 16 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,217 / 1,972 / 72 | 1,220 / 2,088 / 72 |
| fb_liq_euler_arb_0a1e の errors | 2,483 | 2,484 |
| fb_morpho_hold_base の機会 / errors | 18,138 / 278 | 18,258 / 282 |

- mantle_agni の +2 は前と同じ 1 人（GHO、0.52 ドル、売る道が無い）。
- moola_celo の +6 は売りの取り消し 4・赤字 2。記録に残る例は 1〜2 ドルの小口。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。fb_keeper_cooler_eth：01-10 ごろの回で載せる。
- fb_keeper_ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり（余裕は読み直していない）。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回）だけ。足りないのは CELO の残高。
