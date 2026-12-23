# 判定 2026-12-23 17:00 JST（Opus・paper 判定役、PC）

前回は 12-23 16:00。成績は wiki 16:37 版、前の値は 15:37 版。research: 1 の単位は判定しない。

**promote 3（契約を確かめて審査済みに載せた）・fix 1・demote 0・ほかは wait。** 新しい送信は無い（最後は 12:28）。

## オーナーに見てほしいこと：ankr の鍵が無効になっている（P176）
- **測定：** 16:19〜16:34 の間から、ankr が「API key disabled」と断っている。39 単位の成績にこの文面が残る（15:37 版は 0）。読めなかった回数（全単位の rpc_denied の合計）は 21 分で +87 → 18 分で +1,336。
- **直し：** 稼ぎ手が先に中継を直していた（372f50730。ankr を 1 時間ずつ外して別へ回す）。同じ直しを作っていたので、自分の分は捨てた。サーバーで効いたかは未確認。
- **残ること：** 鍵がなぜ無効になったかは未確認。確かめて戻せるのはオーナーだけ。

## promote：契約を確かめて載せた 3 単位
| 単位 | チェーン | サーバーの回数 | paper のプラス | 見通し |
|---|---|---|---|---|
| fb_liq_morphopre_base | Base | 10（16:52 版） | 0 | 黒字の窓は最後の 1 ブロックほど。静かな日はほぼ 0 |
| fb_liq_fraxlend_hyperevm | HyperEVM | 19（16:52 版） | 0 | 13 日で 2 件。大きい方の勝者は 423 gwei、うちの上限は 50 |
| fb_keeper_mento_cdp_celo | Celo | 70 | 0 | CELO の残高 0 でデプロイ待ち |

- どれも live/Contract.sol を最後まで読んだ。確かめた内容と弱いところは live/ai_reviewed.json と live/requests/<単位>.md にある。
- 根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない。過去の再現は作った役の測定で、動かし直していない。
- morphopre のために、関門の CALLBACKS に onPreLiquidate を 1 つ足した。Morpho が必ず呼び返す名前で変えられない。呼び出し元を確かめているかは、静的検査が今までどおり見る。
- デプロイは未確認（live/ai_live.py が自動で行う）。
- 16:52 版では、まだ見張りが効いていない：morphopre_base の見張り 0 人、fraxlend の借り手 0 人。作り手が 16:58 までに両方の集め方を直した（8058dd287・cd668d235）。効いたかは次の回に見る。

**載せなかった：fb_liq_morphopre_eth。** 契約は Base と同じ中身で問題は無い。ただし証拠の 244 件は 12-05 で、その日の Ethereum の基本料金は中央値 149 gwei（P169）。うちの上限は 2 gwei なので送れない。静かな日の小口（pufETH / WETH）が paper でプラスになったら出す。

## fix：fb_liq_aave2_avax の取り消し（P175）
- **測定：** 機会 39 → 65。前の回に残した理由 12 件を読むと、12 件とも担保が 0.001 ドル未満だった（借金は 0.5〜19 ドル）。清算しても受け取る物が無い。
- **直し：** 担保が 0.01 ドル未満の借り手は試算しない。目標は機会の増え方 26 / 時 → 0。
- 前の回の見込み（借入の通貨を借りに行けない）も一部では起きていた：Balancer の残高は USDC.e 0.10・USDT.e 0.06・DAI.e 0。担保のある借り手が割れたときに効くかもしれないので、次に割れた人の理由を見る。

## 前回の分の確認
- **fb_liq_qidao_avax：** 28 → 1,138 回で、速い runner に入り、止まっている一覧にも無い。デプロイ済みとみられるが、契約の番地は読めていない。
- **fb_liq_morpho_eth：** 機会の増え方が +135 → +3。その 3 件は売りの取り消し。プラスは 0。
- **Base の paper の枠（P173）：** 今回の errors には鍵の断りが混ざり、比べられない。次の回に見る。

| 次に比べる値 | 15:37 版 | 16:37 版 |
|---|---|---|
| 「API key disabled」の残る単位 | 0 | 39 |
| fb_liq_aave2_avax の機会 | 39 | 65 |
| fb_liq_qidao_avax の機会 / 回 | 624 / 28 | 693 / 1,138 |
| fb_liq_aave_mantle_agni の機会 | 16 | 18 |
| fb_liq_moola_celo の機会 / プラス / errors | 22 / 1 / 59 | 28 / 1 / 65 |
| fb_liq_moonwell_split_base の機会 / プラス | 118 / 16 | 118 / 16 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,355 / 2,202 / 73 | 1,358 / 2,322 / 73 |
| fb_morpho_hold_base の機会 / errors | 18,362 / 282 | 18,512 / 297 |
| fb_liq_aave2_poly_3f4a の errors | 837 | 977 |

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo・fb_keeper_mento_cdp_celo（CELO 残高 0）・fb_keeper_liquidloans_pls（PLS 残高 0）。fb_auction_comet_multi の Linea（前回 0.43 ドル）は、今回の一覧に出ていない。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。fb_keeper_cooler_eth：01-10 ごろの回で載せる。
- fb_auction_comet_multi・fb_keeper_arcadia_base・ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり。ripcord で一番近いのは Ethereum の GOLD3x（あと 1.59%）。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回。仮の試算と分かったもの、P147）だけ。足りないのは CELO の残高と、本物のブロックでのプラス。
