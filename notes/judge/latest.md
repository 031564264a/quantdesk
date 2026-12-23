# 判定 2026-12-23 18:00 JST（Opus・paper 判定役、PC）

前回は 12-23 17:00。成績は wiki 17:42 版、前の値は 16:37 版（一部は 17:51 版まで見た）。research: 1 の単位は判定しない。

**promote 2（契約を確かめて審査済みに載せた）・fix 0・demote 0・ほかは wait。** 新しい送信は無い（最後は 12:28）。paper の新しいプラスも 0。

## オーナーに見てほしいこと
- **ankr の鍵：** 無効のまま（P176）。17:34 の中継の点検で、止まっている提供元は 14。確かめて戻せるのはオーナーだけ。
- **残高：** fb_liq_rmm_gnosis は Gnosis の残高が 0（作り手が 17:36 に確認）で、入金があるまでデプロイされない。作り手の見積もりは 0.5 xDAI で足りる。いまは機会が無い（上限 0.03 ドル）ので急がない。

## promote：契約を確かめて載せた 2 単位
| 単位 | チェーン | サーバーの回数 | paper のプラス | 見通し |
|---|---|---|---|---|
| fb_liq_aave3_zksync | zkSync Era | 18 | 0 | 割れてから 1〜3 ブロックで取られる。値下がりの日だけ。残りの借金は約 57,000 ドル |
| fb_liq_rmm_gnosis | Gnosis | 5 | 0 | 預かり証が安く売られると日単位で開く。12-20 の試算は 1 取引 +71.21 ドル |

- どちらも live/Contract.sol を最後まで読んだ。確かめた内容と弱いところは live/ai_reviewed.json と live/requests/<単位>.md にある。
- zksync は、審査済みの fb_liq_aave3_linea と契約の本体を比べ、違いはコールバック 1 つの追加だけだった。
- rmm は、読んだ後の 17:46 に作り手が契約を変えたので、差分を読んで新しい版で載せた。
- 根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない。過去の再現は作った役の測定で、動かし直していない。
- 未確認：デプロイ、zkSync の残高、送る直前の閉じ込めの確認が zkSync で動くか（依頼 opus-20261223-1830-sendcheck-zksync の答え待ち）。

## 前回の分の確認
- **P175（fb_liq_aave2_avax）は効いた：** 直しが入った 17:03 の版から 17:51 の版まで、機会は 78 のまま +0（前は 26 / 時）。17:44 に会話の Opus が借り手の一覧を広げたので、機会は増えうる。
- **デプロイ：** fb_liq_morphopre_base・fb_liq_fraxlend_hyperevm・fb_liq_midnight_eth（会話の Opus が 17:19 に載せた）は、止まっている一覧に無い。デプロイ済みとみられるが、契約の番地は読めていない。fb_keeper_mento_cdp_celo は入金待ち。
- **見張りの人数：** morphopre_base 0 → 6 人、fraxlend 0 → 3 人（借金 39,560 USDT0）。どちらも集め方の直しが効いた。
- **RPC の断り：** 鍵の断りが残る単位の記録は 72 → 21。代わりに 17:33 の版から「月の無料枠を使い切った」が 54 → 67 件（17:42）。会話の Opus が 17:41 に外し方を足し（1f6f2d248）、17:48 の版で 34 件。errors の増えはほぼこの 2 つなので、単位の fix にはしない。
- **本番 liq_flash_l2（Polygon）：** 見張りの一覧が 87 分更新されていない（17:51）。無料枠の断りが原因とみられ、直しは反映待ち。

| 次に比べる値 | 16:37 版 | 17:42 版 |
|---|---|---|
| fb_liq_aave2_avax の機会 / errors | 65 / 815 | 78 / 1,027 |
| fb_liq_aave2_poly_3f4a の errors | 977 | 1,326 |
| fb_liq_fraxlend_hyperevm の回 / errors | 0 / 0 | 276 / 115 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,358 / 2,322 / 73 | 1,477 / 2,454 / 75 |
| fb_liq_moola_celo の機会 / プラス / errors | 28 / 1 / 65 | 34 / 1 / 72 |
| fb_liq_moonwell_split_base の機会 / プラス / errors | 118 / 16 / 1,221 | 118 / 16 / 1,408 |
| fb_redeem_base_6b29 の機会 / errors | 8 / 400 | 8 / 614 |
| fb_morpho_hold_base の機会 / errors | 18,512 / 297 | 18,636 / 312 |

fb_liq_morpho_eth の +119 は全部が売りの取り消し（売り先の無い担保の試し直し）。プラスは 0。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo・fb_keeper_mento_cdp_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）。これから fb_liq_rmm_gnosis（xDAI 残高 0）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_morphopre_eth：静かな日の小口が paper でプラスになったら出す。この 1 時間に 1 件を他人に取られた（返済 0.003 枚の小口）。
- fb_liq_midnight_eth：期限 12-26 00:00 JST。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。vlcvx の予行は +168.73 ドル（ガス代を引いた後、先を越されなければの額）。fb_keeper_curve_fees_eth：月曜の回収。fb_keeper_cooler_eth：01-10 ごろの回で載せる。
- fb_auction_comet_multi・fb_keeper_arcadia_base・ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり。ripcord で一番近いのは Ethereum の GOLD3x（あと 1.89%）。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回。仮の試算と分かったもの、P147）だけ。足りないのは CELO の残高と、本物のブロックでのプラス。
