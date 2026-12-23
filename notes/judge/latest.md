# 判定 2026-12-23 14:00 JST（Opus・paper 判定役、PC）

前回は 12-23 13:00。成績は wiki 13:38 版、前の値は 12:48 版（前回のノートの表は 11:34・12:43 版）。research: 1 の単位は判定しない。

**promote 3（新しい単位の契約を確かめて審査済みに載せた）・fix 2・demote 0・ほかは wait。** 本番の点検は ok（problems 0、13:39）。前回から新しい送信は無い。

## promote：契約を確かめて載せた 3 単位
| 単位 | チェーン | 回数 | paper のプラス | 待っている出来事 |
|---|---|---|---|---|
| fb_liq_aave4_avax | Avalanche | 10 | 0 | 一番近い人は余裕の比 1.047（借入 1,591 ドル） |
| fb_liq_aave4_op | Optimism | まだ成績に無い | 0 | 値下がり（12-05 は 1 日に約 700 件） |
| fb_liq_aave2_loop_poly | Polygon | 62 | 0 | 利息で割れる人（今は 0 人） |

- 3 つとも live/Contract.sol を最後まで読んだ。静的検査と、手元のチェーン（anvil）でのテストも通った。確かめた内容は live/ai_reviewed.json と live/requests/ にある。
- 根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない。過去の再現は作った役の測定で、動かし直していない。
- デプロイは未確認（live/ai_live.py が自動で行う。次の回に見る）。
- loop_poly は預かり証の丸めで黒字の依頼が止まることがある（P170、オーナーの判断待ち）。

## fix
1. **fb_keeper_arcadia_base：** cbBTC を売るときのコールバックが、呼び元は見るが「実行中の印」を見ていなかった。決めた売り場しか呼べないので、実害のある形は見つけていないが、決まりの条件なので印を足した（契約・埋め込みのコード・テスト）。**今回は載せていない。** 直した版を次の回に読み直して決める。
2. **fb_liq_aave2_loop_poly：** 前回の直し（使えない預け入れを担保に選ばない、P171）が入っていない写しだった。Polygon の USDT は清算の線が 0 と RPC の答えで確かめられた。この単位は USDT の預かり証も扱うので、そのままでは必ず取り消される候補を選びえた。同じ直しを入れた。

## 前回の分の確認
- **P171（Error 43）：効いたかはまだ言えない。** fb_liq_aave2_poly_3f4a の機会は 37 → 45。記録に残る 4 件は Error 43 で、ブロック 99528400・99528421。版の頭 99530095 より約 1,700 前で、直しの push（12:57）の前とみられる。次の回に 45 から増えないことを見る。
- **前回載せた qidao_poly・aave2_curve_poly・aave2_curve_avax：** 速い runner（本番に出た単位が回る側）に入り、ai_live.json の止まっている一覧に無い。デプロイ済みとみられるが、契約の番地は読めていない。

## 新しい問題：Base の paper の枠（P173）
約 50 分で、低頻度の Base の単位が 17〜37% の回で失敗した。arcadia 17/68、euler_base_c64f 18/49、ripcord 17/98、morpho_hold_base 9/49、sumer_base 8/49。速い runner の Base の単位は 0。中継の配分の話なのでメタ役に渡す。

| 次に比べる値 | 12:48 版 | 13:38 版 |
|---|---|---|
| fb_liq_aave2_poly_3f4a の機会 | 37 | 45 |
| fb_liq_dolomite_arb の機会 / 回 | 9,678 / 646 | 9,678 / 786 |
| fb_liq_aave_mantle_agni の機会 | 11 | 12 |
| fb_liq_aave2_avax の機会 | 0 | 1 |
| fb_liq_moola_celo の機会 / プラス / errors | 4 / 1 / 53 | 10 / 1 / 57 |
| fb_liq_moonwell_split_base の機会 / プラス | 118 / 16 | 118 / 16 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,098 / 1,874 / 71 | 1,217 / 1,972 / 72 |
| fb_liq_euler_arb_0a1e の errors | 2,483 | 2,483 |
| fb_morpho_hold_base の機会 / errors | 18,071 / 269 | 18,138 / 278 |

- dolomite_arb の機会は 140 回で +0。塵を数えない直しの後、増えていない。
- morpho_eth の +119 はプラス 0。売れない担保（道が無い・売りの試算が取り消し）が並んでいるが、+119 の内訳は分けて見ていない。
- mantle_agni の +1 は前と同じ 1 人（GHO、0.52 ドル）。aave2_avax の +1 は理由が成績に残っておらず未確認。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。fb_keeper_cooler_eth：01-10 ごろの回で載せる。
- fb_keeper_ripcord：一番近いのは GOLD3x で、あと 1.57% の値動き。usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり（余裕は読み直していない）。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回）だけ。足りないのは CELO の残高。
