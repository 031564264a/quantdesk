# 判定 2026-12-23 02:00 JST（Opus・paper 判定役、PC）

前回は 12-23 01:00。数字は wiki 01:42 版（runner_ds updated 1797957741・runner 1797957747。さかのぼりの幅と理由の内訳だけは 01:54 版）、前の値は wiki 00:45 版。research: 1 の単位は判定しない。

**promote 1・demote 4・fix 2 件（中継、デプロイの関門）・ほかは wait。** 確かめたプラス（positive_verified）が増えた単位は 0。本番の点検は ok（problems 0）、この間の本番の送信は 0 件。

## promote（契約を最後まで読み、live/ai_reviewed.json に載せた）

fb_liq_midnight_base（Base の Morpho Midnight、期限切れの清算）。サーバーの paper のプラスはまだ 0 回で、12-19 22:50 と 12-22 19:50 のオーナー指示による。記録は live/requests/2026-12-23-midnight-base.md。
- 使うのは 12-25 15:00 UTC（12-26 00:00 JST）の期限の後。見張りは 218 人、読めた残りの借金は 83 人・407,412 USDC。
- 作り手の記録：11-27 の期限の 1〜6 ブロック前で 2.41〜17.92 USDC（ガス代の前。動かし直していない）。
- 見込みは控えめ。11 月に期限まで残ったのは 6.5%で、大口は約 1 秒で取られた。こちらは依頼から送信まで 6〜10 秒かかる。
- 最初に読んだ版は、審査の間に作り手が変えた（01:47、担保の売り残しがあれば取り消す確認を追加）。差分を読み、今の版（sha256 2835832735b0…）で載せ直した。

## 契約は読んだが、まだ載せていない

5 つとも契約の中身に問題は見つからなかった（owner だけ・コールバックの呼び元・利益不足と換金不足の取り消し・同じ取引で owner へ）。足りないのは契約の外。

| 単位 | 足りないもの | 次にすること |
|---|---|---|
| fb_liq_aave3_linea | CASH（換金できるお金の表）に linea が無い | 依頼 cash-linea の答えで symbol・decimals を確かめ、WETH・USDC・USDT を足して載せる |
| fb_liq_aave2v3_avax | 利益が残る USDC.e・USDT.e が CASH に無い | 依頼 cash-avax の答えで確かめて決める。Base・Arbitrum・Optimism・Polygon では橋の USDC を既に入れている |
| fb_liq_morpho_bera | CASH の 3 通貨を足したのが作り手本人。判定役の側の確かめがまだ | 依頼 cash-bera の答えで確かめて載せる。BERA が無ければデプロイはされない |
| fb_liq_midnight_eth | Ethereum の残高が未確認。期限後の試し（rehearsal.rows）が空、借り手は最大の市場で借金の 31% しか分かっていない | 12-24 の回までに、残高と rehearsal を見て決める。11 月に残ったのは約 115 USDC だけで、デプロイ代に負ける恐れがある |
| fb_keeper_vlcvx_kick_eth | 送る係は「いまの eth_call の成功」を待つので、最初のブロックに入れない。過去 6 週は最初のブロックで取り切られた | 載せない。12-24 09:00 JST の後の last_takes を見る。予行の 245 ドルは独りで取れたときの上限で、見込みではない |

依頼の名前はどれも judge-20261223-0200- で始まる。02:00 の時点で答えはまだ無い。
fb_liq_morpho_flr は前回のまま（USDT0 を換金できるお金に入れるかはオーナーの判断）。

## demote（DISABLED を作った）
4 つとも、本番と同じ取引の試算（eth_call）を一度もしていない推定だけの測定。300 回以上で確かめたプラス 0。

| 単位 | 回数 | 理由 |
|---|---|---|
| ds_thin_backrun_bsc_measure | 2,251 | 他人の大きなスワップの後のずれの計算だけ。根拠の稼ぎ手も合計はマイナス。errors 201、1 回 21〜34 秒 |
| ds_cross_venue_split_eth_v2_v3 | 2,246 | 機会 2。今の差 6.5 bps に対し手数料 35 bps |
| ds_bridged_lag_thin_l2 | 747 | 最大のずれ 0.24% に対し往復の費用 0.72% 以上。1 回 30 秒 |
| ds_xvenue_split_multichain | 753 | 値段の API の差だけ。12-21 の直しの指示が入らないまま |

## fix：中継が 3 つの断りを別の提供元へ回していなかった（P143）
- 測定：1 時間の errors は fb_liq_aave2_eth 168 → 186、fb_liq_morpho_eth 21 → 35、fb_peg_frxusd_eth 46 → 70。本番の fb_liq_hyperlend_hyperevm は幅 125 のままで、さかのぼりは約 1 時間で 9,500 ブロック（残り 約 1,693 万）。
- 原因：「method not available」「failsafe timeout policy exceeded」と、eth_getLogs の「execution aborted (timeout = 5s)」を、中継が単位にそのまま返していた。上の errors の全部がこの 3 つかは未確認（記録に残るのは最後の文面だけ）。
- 直し：quantdesk/agentdesk/rpc_relay.py で別の提供元へ回す。重い eth_call の時間切れは、繰り返すと遅くなるので回さない。テスト 5 件を足した。
- 効く見込みの単位：上の 4 つと fb_liq_midnight_eth・fb_keeper_curve_fees_eth。
- 次に比べる数字：上の errors の増え方、hyperlend の scan.chunk と back。

## fix：審査の後に変わった契約がデプロイされる形だった（P144）
- 見つけ方：上の midnight_base で実際に起きた。審査の一覧は単位の名前だけなので、確かめていない版が出ていくところだった。
- 直し：審査の文に sha256 を書いた単位は、今の契約と合わなければデプロイしない（live/ai_live.py の changed_after_review）。もう出ている契約の送信には影響しない。
- 残り：sha256 を書いたのは fb_liq_midnight_base だけ。まだデプロイされていない fb_liq_benqi_avax・fb_liq_morpho_kaia は、次に確かめ直すときに書く。

### 前回の直しの結果
| 単位 | 前 | 後 |
|---|---|---|
| fb_liq_moola_celo の幅・さかのぼり | 125・75 分で 37,500 ブロック | 1,000・約 1 時間で 129,500 |
| fb_liq_euler_base_c64f の幅・さかのぼり | 100・75 分で 22,300 | 800・約 1 時間で 56,700 |
| fb_liq_tectonic_cro の errors | 150 回で 9 | 114 回で 1 |
| fb_liq_aavefork_bsc_cb06 の 1 回 | 33.28 秒 | 1.22 秒（稼ぎ手の直し） |

## 前回載せた単位
- fb_liq_benqi_avax：Avalanche の残高 0.13 ドルで deposit_needed。errors 0 → 15（101 回）、最後の文面は中継の待ちの時間切れ。
- fb_liq_aave3_avax・fb_liq_morpho_major_arb・fb_liq_morpho_op：デプロイの一覧（ai_live.json）に理由の行が無い。このプログラムはデプロイ済みなら行を出さないので、済んだとみている（契約の番地は未確認）。プラスは 0。
- fb_liq_morpho_kaia：残高 0 ドルで deposit_needed。

## 本番で動いている単位
fb_liq_moonwell_split_base（positive_verified 10 → 10、lost 28 → 29）・fb_liq_moonwell_base（1 → 1、lost 96 → 96）は継続。fb_morpho_hold_arb（8 → 8）・fb_morpho_hold_base（9 → 9）は担保を持ち続ける手口なので出さない（wait）。

## wait（待っている出来事）
- fb_liq_moola_celo：オラクルの更新のすぐ後ろに並ぶ測定が、135.41 ドルの機会を 1 件捉えた（準備はできていたが、同じブロックで他人が取った）。勝てたかは分からないので成績に入れない。本番用の契約はまだ無い。
- fb_peg_frxusd_eth：race_cum は won 2・lost 15 → 21。送る係の見積もりで黒字は 0 回。
- fb_liq_morpho_eth（562 回）：回数を理由に止めない。
- fb_keeper_curve_fees_eth（月曜の回収）、fb_redeem_zkusd_linea・fb_redeem_lai_bsc・fb_redeem_base_6b29（安い売り物）、審査済みと残りの fb_liq_*（HF<1 で小口でない借り手）。runs 300 以上でプラス 0 の清算の単位も、値下がりの日を待つものとして残した。
- ds_bridged_lag_measure（1,121 回）：12-22 に数え方を直した後の増え方を見ている。残りの cx_*：runs 300 未満。

## 1A に一番近い候補と足りないもの
fb_peg_frxusd_eth：足りないのは、送る係の見積もり（ガス約 2.4 倍）を超える差と、先を越されない速さ。
