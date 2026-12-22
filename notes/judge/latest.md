# 判定 2026-12-23 01:00 JST（Opus・paper 判定役、PC）

前回は 12-22 23:55。数字は wiki 00:45 版（runner_ds updated 1797954316・runner 1797954325）、前の値は wiki 23:30 版。research: 1 の単位は判定しない。

**promote 4・demote 3・fix 3・ほかは wait。** 確かめたプラス（positive_verified）が増えた単位は 0。本番の点検は ok（problems 0）、この間の本番の送信は 0 件。

## promote（契約を確かめ、live/ai_reviewed.json に載せた）

4 つともサーバーの paper のプラスはまだ 0 回。12-19 22:50 と 12-22 19:50 のオーナー指示（確かめた契約は paper のプラスを待たずに載せてよい）による。デプロイと送信は live/ai_live.py が行う。記録は live/requests/2026-12-23-liq-avax-morpho.md。

| 単位 | 確かめ方 | 作り手の記録（1 つ前のブロックの再現、ガス代の前） | 今の状態 |
|---|---|---|---|
| fb_liq_benqi_avax（Avalanche の Benqi） | 新しい契約なので最後まで読んだ | 10 件中 9 件、42〜908 ドル | 24 回、見張り 22 人、1 回 49.6 秒 |
| fb_liq_aave3_avax（Avalanche の Aave v3） | 審査済みの fb_liq_aave2_avax と sha256 が一致 | 10 件中 8 件、164〜3,445 ドル | 2 回、借り手 9 人（読み始め） |
| fb_liq_morpho_major_arb（Arbitrum の Morpho） | 審査済みの fb_liq_morpho_kaia との差はコメント 1 行 | 4 件、533〜1,534 USDC | 72 回、見張り 2 人 |
| fb_liq_morpho_op（Optimism の Morpho） | 同上 | 9 件、2.74〜59.39 USDC | 成績はまだ無い |

- 再現の数字は作り手のノートの値で、この回では動かし直していない。どれも「先を越されなければ」の額で、勝てるかは未確認。
- 4 つとも minProfit は利益の半分とガス代の 1.5 倍の大きい方（コードで確認）。静的検査は 4 つとも問題なし。

## 出さなかった：fb_liq_morpho_flr（Flare の Morpho）
足りないのは 2 つ。
1. 利益が USDT0 で残る。決まりの一覧（ラップした native・WETH・USDC・USDT・DAI）に USDT0 は無く、Mantle・HyperEVM でも同じ理由で外してきた。判定役だけでは広げず、オーナーに聞く。
2. 関門の許可表（CALLBACKS）に enosysdexV3SwapCallback が無い。呼び元の確かめは uniswapV3SwapCallback と同じ。1 が決まれば足す。
- 作り手の記録：1 つ前で割れていた 6 件で 15〜4,966 USDT0。いちばん近い借り手は 314,275 ドル・健全度 1.061。

## demote（DISABLED を作った）
3 つとも P127 の残り。コードを読んで、成績が自分の利益でないことを確かめた。eth_call で確かめたプラスはどれも 0。

| 単位 | 累計の見かけ | 理由 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | 15,847 ドル | 他人がもう取った取引の分だけを数える。その時のブロックではなく今の残高で計算。1 回 48 秒 |
| ds_thin_backrun_avalanche | 16,357 ドル | 勝者のいる取引（lost）の利益も足す。2,223 回で errors 700 |
| ds_bridged_lag_dexscan | 14,337 ドル | 開いたままの同じ差を毎回足す。同じ差は ds_bridged_lag_measure が見ている |

## fix（直した 3 単位）

### 1. fb_liq_moola_celo・2. fb_liq_euler_base_c64f：ログの幅が最小に縮んだまま戻らない（P139）
- 測定：75 分のさかのぼりは moola 37,500 ブロック（幅 125、残り 約 785 万）、euler_base 22,300 ブロック（幅 100、残り 約 182 万）。このままだと読み終わるまで約 11 日と約 4 日。
- 直し：さかのぼりが続けて 40 回読めたら幅を倍に戻す（bsc_cb06 の P136 と同じ形）。
- 次に比べる数字：scan.chunk と、75 分で進むブロック数。

### 3. fb_liq_tectonic_cro：まだ無いブロックを聞いた断りを失敗に数えていた
- 測定：150 回で errors 12 → 21。増えた 9 件は全部 rpc_range に数えられていた。今の error_detail は「block range extends beyond current head block」（9 件全部がこれかは未確認）。
- 直し：この文面だけ rpc_lag に数え、errors に入れない。読む位置は進めないので、次の回に同じ所から読む。
- 次に比べる数字：150 回あたりの errors 9。

### 前回の直しの結果
- fb_liq_aave2_eth の out of gas：errors は 120 回で 46 → 149 回で 9。opportunities は 121 → 121 で止まった。1 回は 9.41 → 23.76 秒に延びた（原因は未確認）。
- fb_liq_aavefork_bsc_cb06：借り手 1,312 → 1,473、さかのぼりは 134,342,948 まで（下限 124,828,935）。75 分で約 80 万ブロック（15 分で約 16 万、P136 の目標は 40 万）。1 回 19.71 → 33.28 秒。

## 本番で動いている単位

| 単位 | positive_verified（前 → 今） | 判定 |
|---|---|---|
| fb_liq_moonwell_split_base | 10 → 10 | 継続 |
| fb_liq_moonwell_base | 1 → 1、lost 95 → 96 | 継続 |
| fb_morpho_hold_arb・fb_morpho_hold_base | 8 → 8、9 → 9 | wait：担保を持ち続ける手口なので出さない |
| fb_liq_silo1_all_arb（前回載せた） | 0 → 0、runs 28 → 2,011 | 機会待ち。送る係の表示は今回の版に無い |
| fb_liq_morpho_kaia（前回載せた） | 0、runs 126 | 残高 0 ドルで deposit_needed。KAIA の入金はオーナー |

## wait（待っている出来事）
- fb_peg_frxusd_eth：送る係の見積もりでも黒字（sendable）は 0 回、best_send_net_usd は −0.70。race_cum は won 2・lost 6 → 15。errors 30 → 46（149 回で 16）。
- fb_liq_morpho_eth（456 回）：errors 18 → 21。回数を理由に止めない。
- fb_liq_moonwell_op：errors 290 → 314。増えた 24 件は全部 rpc_denied で、記録に残る文面は optimism の提供元の「API key is not allowed」（P110）。単位の側では直せない。
- fb_keeper_curve_fees_eth（月曜の回収）、fb_redeem_zkusd_linea・fb_redeem_lai_bsc（安い売り物）、審査済みと新しい fb_liq_*（HF<1 で小口でない借り手）。runs 300 以上でプラス 0 の清算の単位も、値下がりの日を待つものとして残した。
- 残りの ds_*・cx_*：確かめた positive は 0。

## 1A に一番近い候補と足りないもの
fb_peg_frxusd_eth：足りないのは、送る係の見積もり（ガス約 2.4 倍）を超える差と、先を越されない速さ。
