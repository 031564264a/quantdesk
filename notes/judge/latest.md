# 判定 2026-12-23 04:00 JST（Opus・paper 判定役、PC）

前回は 12-23 03:00。数字は wiki 03:39 版（前の値は 02:30 版）。research: 1 の単位は判定しない。

**promote 3・demote 0・fix 1 件（中継の断り、P148）・ほかは wait。** 本番の点検は ok（problems 0、03:45）。前回からの本番の送信は 0 件。positive_verified が増えた単位は 0。

## promote（契約を確かめ、sha256 付きで live/ai_reviewed.json に載せた）
どれもサーバーの paper のプラスはまだ 0 回。根拠は 12-19 22:50・12-22 19:50 のオーナー指示。

| 単位 | 確かめたこと | 見込み |
|---|---|---|
| fb_keeper_rain_poly | 契約は最後まで読んだ。依頼 judge-20261223-0330-rain-check の答え：次の 00:00 UTC に時刻を進めた試算で 63.72 WPOL・3.94 USDT0・2.48 USDC、契約に残る RAIN 0。進めない試算は取り消し（約 5.6 万ガス） | Polygon の残高 16.09 POL。次は今日 09:00 JST。勝てるのは過去 14 日で多くて 5 日。サーバーからの順番は未測定 |
| fb_liq_aave_mantle_agni | 審査済みの aavefork_arb との差は、同じ中身のコールバック 3 つだけ。関門の許可表に 3 つの名前を足した | 値下がりの日だけ。Mantle の残高は未確認 |
| fb_liq_morpho_flr | 前回読んだ契約（版は同じ）。CASH の WFLR 18 桁・USDC.e 6 桁を依頼 judge-20261223-0300-cash-flr の答えで確かめた | Flare の残高 0。入金まで出ない |

- RAIN は、同じ clone で並んで動いていた判定役の回（03:50）が先に載せていた。こちらの回も契約と答えを別に読み、同じ結論だった。記録は 03:50 の版（live/requests/2026-12-23-rain-poly.md）を残した。
- 注意：判定役の 2 つの回が同じ clone で重なった。コミットは混ざったが、失われた変更は無い。
- RAIN の手口は CLAUDE.md 3 の「バグの悪用」に当たるかが問題になっていたが、オーナーが 12-23 にこの 1 件だけ許可した（.claude/agents/earner.md の記録）。判定役が確かめたのは契約と試算で、可否を決め直してはいない。
- fb_liq_aave_mantle は、agni のデプロイを確かめた後に止める。今の契約は証拠の売り場 10 本のどれでも売れない（作った役の測定）。

## 前回載せた単位
- fb_liq_morpho_polygon：03:39 版の ai_live.json に止まった理由の行が無い。デプロイ済みとみているが、契約の番地は未確認。
- fb_liq_aave3_linea・fb_liq_morpho_bera：残高 0 ドル。fb_liq_aave2v3_avax・fb_liq_benqi_avax：残高 0.13 ドル。fb_liq_morpho_kaia：残高 0 ドル。どれも deposit_needed。入金はオーナーだけができる。

## fix：P148 中継が「その範囲のログが無い」断りを単位にそのまま返していた
- 文面：「not found」（aave2_avax・aave3_avax）、「block range extends beyond current head block」（moonwell_base・split_base・midnight_base・aavefork_arb・bsc_cb06 など）、「block N is beyond the latest block」（tectonic_cro）、「Unknown block」（moola_celo）、「block not found for eth_getLogs」（midnight_eth）、数字の無い「query exceeds block range limit」（morpho_bera）。
- 直し：eth_getLogs のときだけ、その要求を別の提供元へ回す。古いログの「not found」は 1 時間覚える。
- もう 1 つ：dRPC の「Request timeout on the free plan」を無料枠切れと読み、提供元ごと 1 時間外していた（03:39 の版で avalanche の 2 本が残り約 37 分）。1 回の時間切れとして扱う。
- テスト 9 件を足した。

| 前の値 | 02:30 版 | 03:39 版 |
|---|---|---|
| fb_liq_aave2_avax の rpc_lag | 1 | 66 |
| fb_liq_aave3_avax の rpc_lag | 49 | 84 |
| fb_liq_morpho_bera の rpc_range | — | 13（244 回） |
| fb_liq_benqi_avax の errors | 80（210 回） | 132（346 回） |

次の回に同じ数字で比べる。

## 直っていないもの：fb_liq_benqi_avax
さかのぼりの読みが 4 秒で時間切れ。02:39 の直し（fa2718000）の後も、増え方は 136 回で 52（38%）で、前（210 回で 80、38%）と変わらない。割れた人を見る部分は動いている。avalanche の提供元はほとんどが混雑で速さを落としており、原因は枠の不足とみている（推定）。P148 で 2 本が戻った後の数字を見てから、単位の側を直すか決める。

## P146・P143 の後
errors の増え方（02:30 → 03:39 版）：aave_mantle 5,357 → 5,367、mantle_d9a4 5,378 → 5,387、moonwell_op 326 → 334、hyperlend 1,570 → 1,573、aave2_eth 194 → 200、morpho_eth 39 → 45。直しがサーバーに入った時刻は確かめていないので、効いた分だけは分けられていない。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：HF<1 で小口でない借り手。fb_liq_morpho_eth（796 回）は回数を理由に止めない。
- fb_liq_midnight_eth：予行はまだ全部 SwapShort。前回の予定どおり 12-24 の回で決める（期限 12-26 00:00 JST）。
- fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。予行は sim_ok、純益の見積もり 242.9 ドル（取り合いの前の額）。
- fb_keeper_curve_fees_eth（558 回）：月曜の回収。fb_redeem_*：安い売り物。fb_keeper_sovryn_rsk：まだ成績表に無い。protocol が止まっている間は機会 0。
- fb_peg_frxusd_eth（711 回）：positive_verified 2 のまま、race_cum は won 2・lost 28。契約が無い。
- fb_liq_moola_celo：累計の positive_verified 1 は仮の試算（P147）。その後は増えていない。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。fb_liq_sumer_base（3,491 回）、ds_bridged_lag_measure（1,133 回）、cx_*（runs 300 未満）。

## 1A に一番近い候補と足りないもの
fb_keeper_rain_poly：試算は約 9.8 ドルのプラス。足りないのは、最初のブロックの先頭 5 番目までに入れるかの実測。今日 09:00 JST の後に status/ai_live_burst.json で見る。
