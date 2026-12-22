# 判定 2026-12-23 09:00 JST（Opus・paper 判定役、PC）

前回は 12-23 08:00。数字は wiki 08:39 版（前の値は 07:44 版）。research: 1 の単位は判定しない。

**promote 4（契約を読んで審査済みに載せた）・demote 0・fix 3（Benqi・Dolomite の errors・中継のブロックの断り）・ほかは wait。** 本番の点検は ok（problems 0、08:39）。

## promote：契約を最後まで読み、live/ai_reviewed.json に載せた
4 つとも paper のプラスは 0 回。根拠は契約を読んだことと、12-19 22:50・12-22 19:50 のオーナー指示。どれも取り消しで失うのはガス代だけ。
| 単位 | 契約（sha256 の頭） | 読んだ結果 | 期待できること・足りないもの |
|---|---|---|---|
| fb_liq_dolomite_arb（Arbitrum） | f260c915 | 条件 (a) を満たす。呼び戻し・承認・残高なし。担保か借金が残れば取り消し | 窓は長くて約 10 秒（作った役の測定）。外の代行 0xcc24caa6 の中身は読んでいない（残高も承認も置かないので、失うのはガス代） |
| fb_liq_fluid_arb（Arbitrum） | 76aab9ed | 条件 (a) を満たす。呼び戻し 2 つは実行中の印と呼び元を確かめる | 黒字の窓は約 1 秒。送る係は数秒かかるので、多くは負ける見込み |
| fb_liq_fluid_base（Base） | df52a89d | 上と同じ中身（違いは先頭の説明だけ） | 再現 32 件中、1.6 秒前に黒字は 5 件 |
| fb_keeper_liquidloans_pls（PulseChain） | 22b7fedc | 前回読んだ。番地と WPLS を RPC の答えで確かめた。送る係の表に pls を足した | 残高 0。PLS の約 35% の値下がり待ち。DefiLlama での名前（pulsechain・pulse）は未確認で、違えば値段が読めず送らない |

記録は live/requests/2026-12-23-（単位の名前）.md。デプロイは次の同期で live/ai_live.py が行う。まだ確かめていない。

## fb_peg_frxusd_v4_eth は、審査なしで本番に出ている
- paper のプラスが 0 → 6 回になり、機械の関門（positive_verified 1 回以上）を通ってデプロイされた（0x5eb98d48…）。08:37 ごろから依頼を 3 本送っている。
- 前回は「実行中の印が無い」ので載せなかった。読み直した：unlockCallback は PoolManager から、uniswapV3SwapCallback は決めたプールからだけ。どちらも呼んだ相手だけを呼び返すので、他人は動かせない。穴は見つけていない。
- 前回の「印を足す」の fix は取り下げる：足しても守りは増えず、入れ直しの費用がかかる。条件 (a) の文面は満たさないので、審査済みには載せない。

## 本番の送信（非公開の口、frxUSD の 2 単位）
- 通算 3 → 11 本。入った数 0・消えた数 6・取り消し 0・待ち 5（08:40）。消えた分の損は 0。
- 待ちの 5 本は同じ番号（nonce 9）なので、入るのは 1 本だけ。
- 1 本も入っていないので、稼げるかはまだ分からない。

## fix
1. **fb_liq_benqi_avax（P157）**：機会 29 → 32、増えた 3 回も取り消し。借入の通貨は BUSD で、Aave v3 には無い。USDC を借りて BUSD を買う形なら取れるが、5 つのプールの中の量が未確認（依頼 judge-20261223-0900-benqi-busd-pools の答え待ち）。
2. **fb_liq_dolomite_arb**：errors 12 / 14 回。さかのぼりの幅の断り 11 と重い読み取り 1。作った役が 08:39 に直した。直しの後の値は次の回。
3. **中継（P162）**：「block not found: 番号」と「Unknown block」を別の提供元へ回す。fb_keeper_ripcord の errors は 16 → 23（108 回）。後の値は次の回。

## 前回の直しの確認
- P158（軽い依頼を先に答える）：効いた。1 回に答えた数 1〜3 → 40、待ち 224 → 154。
- P159（PulseChain のログの断り）：効いた。fb_keeper_liquidloans_pls の errors は 43 → 44（108 回で 1）。閉じた。

| 次に比べる値 | 07:44 版 | 08:39 版 |
|---|---|---|
| fb_peg_frxusd_eth の positive_verified | 16 | 20 |
| fb_peg_frxusd_v4_eth の機会 / プラス / 回 | 34 / 0 / 83 | 90 / 6 / 255 |
| 非公開の口の送信 / 入った数 | 3 / 0（07:11） | 11 / 0 |
| fb_redeem_base_6b29 の positive_verified | 2 | 2 |
| fb_liq_benqi_avax の errors / 回 | 258 / 819 | 267 / 1,471 |
| fb_liq_dolomite_arb の errors / 回 | なし | 12 / 14 |
| fb_keeper_ripcord の errors / 回 | 16 / 284 | 23 / 392 |
| fb_liq_morpho_eth の opportunities（プラスは 0 のまま） | 809 | 812 |
| 調査の依頼の待ち（件） | 224 | 154 |

## fb_liq_moola_celo（オーナーの返事「確かめてから」）
審査済みには載せない。載せていないので、確かめる前に送る形（live/feed_burst.py）は動かない。paper のプラスが 1 回あるので、オーナーが CELO を入れればデプロイされ、送るのは直前の試算が通ったときだけになる。

## deposit_needed（入金はオーナーだけ）
08:39 の ai_live.json に出ているのは fb_liq_moola_celo（残高 0 ドル）だけ。PulseChain も残高 0（08:02 の RPC）。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：HF<1 で小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。fb_liq_aave_mantle_agni は機会 1 → 2、どちらも売り道で取り消し。
- fb_liq_amply_zkcro（新しい、30 回）：見るだけの paper。担保の残る割れた口座は 0。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。
- fb_keeper_rain_poly：今日 09:00 JST（この判定の後）。fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。
- fb_keeper_ripcord（GOLD3x、あと 1.9% の値下がり）・usdn_eth・liquity2_eth・enosys_flr・fb_auction_hai_op：値下がり。fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：変化なし。

## 1A に一番近い候補と足りないもの
frxUSD の 2 単位（デプロイ済み、プラス 20 回・6 回）：足りないのはブロックに入ること（11 本出して 0）。
