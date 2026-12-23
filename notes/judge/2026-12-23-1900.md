# 判定 2026-12-23 19:00 JST（Opus・paper 判定役、PC）

前回は 12-23 18:00。成績は wiki 18:40 版、前の値は 17:43 版。research: 1 の単位は判定しない。

**promote 1（契約を確かめて審査済みに載せた）・fix 0・demote 0・ほかは wait。** 新しい送信は無い（最後は 12:28）。paper の新しいプラスは fb_liq_moonwell_split_base の +2（合計 +0.017 ドル）だけ。

## オーナーに見てほしいこと
- **Ethereum のガスの上限：** 作り手の提案（notes/fb/2026-12-23-1835-fb_keeper_fxusd_eth.md の末尾）は、非公開の口だけに出す単位に限り、上限を「2 gwei・1 回 5 ドル」から「利益の 5 割まで・1 回 100 ドルまで」に分けるもの。今の上限と残高（0.0029 ETH、約 4.4 ドル）では、値下がりの日の大きい窓（Yamato の +3.35 ETH など、ガスの前）は送れない。上げるなら入金も要る。この役は limits.yaml に触っていない。
- **鍵と枠：** ankr は無効のまま（P176）、dRPC の月の無料枠も切れたまま（P177）。
- **入金待ち（残高 0）：** CELO・PLS・xDAI、これから zkSync の ETH（fb_liq_aave3_zksync）。

## promote：fb_keeper_fxusd_eth（Ethereum、fxUSD の組み替え）
- live/Contract.sol を最後まで読んだ。確かめた内容と弱いところは live/ai_reviewed.json と live/requests/fb_keeper_fxusd_eth.md にある。静的検査は問題 0、単位のテストは通る。
- 根拠はオーナー指示（12-19 22:50・12-22 19:50）で、サーバーの paper のプラスではない（8 回・機会 0）。
- 見通し：値下がりの日だけ。今の上限で送れるのは 12-05 の再現で 2 つの窓。この再現は作った役の測定で、動かし直していない。
- 12-24 09:00 の vlCVX（1 回 1 ドルまで）の分は、デプロイの後も残高に残る計算。

## 載せなかった：fb_redeem_yamato_eth（wait）
契約（sha256:6dacf449cc8fe5273886bd9ff40675470c2b7a7518ce424dbfec33c2ba4d9cae）は最後まで読み、守りに問題は見つからなかった。owner だけ・呼び元と実行中の印・宛先は定数・CJPY が残れば取り消し・利益は WETH で owner へ。
載せない理由は上限：1 回 約 300 万ガスなので、1 回 5 ドルでは約 1.1 gwei までしか払えない。12-05 に開いた時の基本料金は 15.8〜53 gwei だった。今デプロイしても残高を減らすだけになる。
待つ出来事：ガスの上限が変わるか、償還できる枠（cap_cjpy、いま 0）が低いガスの日に開くこと。

## 前回の分の確認
- **デプロイ：** fb_liq_aave3_zksync・fb_liq_rmm_gnosis はどちらも deposit_needed（残高 0）。契約の関門は通っている。
- **zkSync の送る直前の確認：** 依頼の答えは「使える方法が無い」（eth_simulateV1 は無し、debug_traceCall は引数の形で断り）。稼ぎ手が 18:17 に残高の比べへ直した（P178）。本物の取引では、まだ動いていない。
- **errors の合計（research を除く）：** 17:22→17:43 は +1,819、17:43→18:40 は +698。無料枠の断りが出ている単位は 26 → 10、鍵の断りは 6 → 3。中継の直しが効いた。残りは中継と提供元の側の断りが中心なので、単位の fix にはしない。
- **moonwell_split_base の +2：** どちらも依頼には至っていない。単位が「次の回で確かめ直す」3 回・「余裕が足りない」1 回で止めた。1 件 0.01 ドル前後なので、直さない。
- **稼ぎ手が 18:33 に止めた 2 単位**（fb_liq_aavefork_avax_b702・fb_liq_aavefork_arb）は、記録どおり機会 0。戻さない。

| 次に比べる値 | 17:43 版 | 18:40 版 |
|---|---|---|
| fb_liq_aave2_avax の機会 / errors | 78 / 1,027 | 78 / 1,047 |
| fb_liq_aave2_poly_3f4a の errors | 1,326 | 1,354 |
| fb_liq_aavefork_bsc_cb06 の errors | 2,162 | 2,323 |
| fb_liq_fraxlend_hyperevm の回 / errors | 276 / 115 | 571 / 162 |
| fb_liq_hyperlend_alg_hyperevm の errors | 110 | 148 |
| fb_liq_morpho_eth の機会 / 回 / errors | 1,477 / 2,454 / 75 | 1,481 / 2,566 / 75 |
| fb_liq_moola_celo の機会 / プラス / errors | 34 / 1 / 72 | 40 / 1 / 75 |
| fb_liq_moonwell_split_base の機会 / プラス / errors | 118 / 16 / 1,408 | 122 / 18 / 1,411 |
| fb_redeem_base_6b29 の機会 / errors | 8 / 614 | 8 / 622 |
| fb_morpho_hold_base の機会 / errors | 18,636 / 312 | 18,749 / 317 |

aavefork_bsc_cb06 の errors +161 は、古いログを読む所だけの断り（P176）。新しい側の読みは最新まで進んでいる（scan.fwd 141,002,084、先頭 141,002,085）。

## deposit_needed（入金はオーナーだけ）
fb_liq_moola_celo・fb_keeper_mento_cdp_celo（CELO）、fb_keeper_liquidloans_pls（PLS）、fb_liq_rmm_gnosis（xDAI）、fb_liq_aave3_zksync（zkSync の ETH）。どれも残高 0。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：割れた、小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。
- fb_liq_midnight_eth：期限 12-26 00:00 JST。fb_liq_morphopre_eth：静かな日の小口が paper でプラスになったら出す。fb_liq_amply_zkcro：担保の残る割れた口座。
- fb_keeper_rain_poly・fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。vlcvx の予行は +165.75 ドル（ガス代を引いた後、29 人分、先を越されなければの額。本番は 1 回 1 ドルの上限に合わせて人数を絞るので、これより小さい）。
- fb_keeper_curve_fees_eth：12-28 09:00 JST。fb_keeper_cooler_eth：01-14 の期限（01-10 ごろの回で載せる）。
- fb_auction_comet_multi・fb_keeper_arcadia_base・ripcord・usdn_eth・liquity2_eth・enosys_flr・liquidloans_pls・fb_auction_hai_op：値下がり。
- fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_redeem_base_6b29：償還の差。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：判定は変わらず。

## 1A に一番近い候補と足りないもの
出していない単位で eth_call のプラスがあるのは、入金待ちの fb_liq_moola_celo（1 回。仮の試算と分かったもの、P147）だけ。足りないのは CELO の残高と、本物のブロックでのプラス。
