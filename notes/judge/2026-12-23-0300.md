# 判定 2026-12-23 03:00 JST（Opus・paper 判定役、PC）

前回は 12-23 02:00。数字は wiki 02:30 版（一部は 02:45 版と明記）、前の値は 01:45 版。research: 1 の単位は判定しない。

**promote 4・demote 0・fix 2 件（Moola の数え方、中継の断り）・ほかは wait。** 本番の点検は ok（problems 0）、02:30 の回の本番の送信は 0 件。

## 確かめたプラス（positive_verified）が増えた 2 単位は、どちらも本番に出せるプラスではない
- fb_liq_moola_celo（0 → 1、0.0391 ドル）：値段の更新の 1 ブロック前に新しい値段を置いた**仮の試算**だった。本物のブロックでの試算は 0 回。並んで外れる分のガス代の見積もりは同じ期間に 0.384 ドルで、差し引き約 −0.35 ドル。live/ は付けない。
- fb_peg_frxusd_eth（1 → 2、0.1128 → 0.3289 ドル）：送る係の見積もり（ガス約 2.4 倍）では黒字 0 回、いちばん良くて −0.42 ドル。契約も無い。race_cum は won 2・lost 26。live/ は付けない。

12-22 の「利益が出た時点で本番デプロイ」に対し、この 2 つは付けても送られないか、損になると判断した。

## promote（契約を確かめ、sha256 付きで live/ai_reviewed.json に載せた）
どれもサーバーの paper のプラスはまだ 0 回。根拠は 12-19 22:50・12-22 19:50 のオーナー指示。作り手の再現の数字は動かし直していない。

| 単位 | 確かめたこと | デプロイの見込み |
|---|---|---|
| fb_liq_morpho_polygon | 最後まで読んだ。売り残しも取り消す | 残高は依頼 judge-20261223-0300-bal-polygon の答え待ち |
| fb_liq_aave3_linea | 審査済みの aave2_avax との違いは SyncSwap の売りだけ。CASH に linea を足した | Linea の残高 0 |
| fb_liq_aave2v3_avax | 違いは借りる所だけ。CASH に USDC.e・USDT.e を足した | Avalanche の残高 0.13 ドルで足りない |
| fb_liq_morpho_bera | morpho_polygon との違いは利益を替える段と、売り残しの取り消しが無いこと（送る直前の確かめで止まる）。CASH の 3 通貨を確かめ直した | Berachain の残高 0 |

ガス代の入金が無いと出ないのは Linea・Avalanche・Berachain・Kaia（Kaia は前回から。02:45 版で残高 0 ドル）。入金はオーナーだけができる。

## まだ載せていない
- fb_liq_morpho_flr：契約は読み、問題は見つからなかった。関門の許可表に Enosys のコールバックを足した。作り手が CASH に足した WFLR・USDC.e を判定役の側で確かめてから載せる（依頼 judge-20261223-0300-cash-flr）。利益を WFLR に替えるようになり、前回の「USDT0 を認めるか」の判断は要らなくなった。
- fb_liq_midnight_eth：Ethereum の残高 0.00116 ETH（約 1.7 ドル）。予行は 1 人・SwapShort（換金不足）で、まだ成功していない。12-24 の回で決める。

## fix
### P147：Moola が仮の試算を確かめたプラスに数えていた
- 直し：更新に並ぶ試算は timing（free_usd・contested_usd・spray_usd）だけに出し、positive・est_net_usd・episodes に入れない。ダッシュボードの合計から古い 1 回・0.0391 ドルを引く（tools/live_now.py）。
- 残り：サーバーの累計の positive_verified 1 はそのまま。**この単位に live/ を付けると、それだけで関門を通る**ので、付ける前に必ず見る。
- 次に比べる数字：positive_verified が、本物のブロックの試算でだけ増えるか。

### P146：中継が 5 つの断りを単位にそのまま返していた
- 文面：「API key is not allowed to access blockchain」（moonwell_op・aave_mantle・mantle_d9a4・aave3_linea）、「Historical queries outside the latest 128 blocks」（morpho_polygon）、「node_syncing」（aave2_poly）、「endpoint will not serve」（benqi）、「exceeded the rate limit」（moonwell_split_base・redeem_base）。
- 直し：前の 4 つはその要求だけ別の提供元へ、最後の 1 つは混雑として扱う。テスト 5 件を足した。
- 前の値（02:30 版の errors）：moonwell_op 326（6,578 回）、aave_mantle 5,357、mantle_d9a4 5,378。errors の全部がこの文面かは未確認。

### 前回の直し（P143）の結果
| 単位 | 前（02:00 版まで） | 後（02:30 版） |
|---|---|---|
| fb_liq_hyperlend_hyperevm の幅 | 125 | 1,000 |
| 同 さかのぼり | 12 分で 5,375 ブロック（01:48→02:00） | 15 分で 238,000（02:15→02:30） |
| 同 errors | 1,532 → 1,564（12 分） | 1,570 のまま（02:06 から） |
| fb_liq_aave2_eth の errors | 188 → 190 | 194 のまま（02:09 から） |
| fb_liq_morpho_eth の errors | 38 → 39 | 39 のまま |
| fb_peg_frxusd_eth の errors | 80 → 86 | 90 のまま（02:09 から） |

## 直っていないもの
fb_liq_benqi_avax：errors 24（136 回、01:48）→ 80（210 回、02:30）→ 99（238 回、02:45 版）。さかのぼりの読みが時間切れ。02:39 に別の役が読み方を軽くした（fa2718000）ばかりで、効いたかはまだ分からない。二重に直さず、次の回に同じ数字で見る。

## 本番で動いている単位
fb_liq_moonwell_split_base（positive_verified 10 → 10、lost 29）・fb_liq_moonwell_base（1 → 1、lost 96）は継続。fb_morpho_hold_arb・base（8・9 のまま）は担保を持ち続ける手口なので出さない。前回載せた fb_liq_midnight_base は ai_live.json に理由の行が無く、デプロイ済みとみている（契約の番地は未確認）。使うのは 12-25 15:00 UTC の後。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：HF<1 で小口でない借り手。fb_liq_morpho_eth（658 回）は回数を理由に止めない。
- fb_keeper_vlcvx_kick_eth：12-24 09:00 JST の回。会話の Opus が 02:07 に審査済みに載せ、開くブロックの直前に送る形になった。
- fb_keeper_curve_fees_eth（420 回）：月曜の回収。fb_redeem_zkusd_linea（392 回）・fb_redeem_lai_bsc・fb_redeem_base_6b29：安い売り物。
- ds_bridged_lag_measure（1,121 → 1,126 回）：12-22 に直した数え方の後の増え方。cx_*：runs 300 未満。

## 1A に一番近い候補と足りないもの
fb_peg_frxusd_eth：送る係の見積もりであと 0.42 ドル以上の差と、先を越されない速さ。

## 追記 03:50：fb_keeper_rain_poly を promote（依頼による審査）
契約・引数・送る係の変更を確かめ、時刻を進めた試算も自分でやり直して、審査済みに載せた。勝てるかは未確認。記録は live/requests/2026-12-23-rain-poly.md。
