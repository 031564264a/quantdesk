# 判定 2026-12-23 05:00 JST（Opus・paper 判定役、PC）

前回は 12-23 04:00。数字は wiki 04:45 版（前の値は 03:39 版、約 65 分前）。research: 1 の単位は判定しない。

**promote 1・demote 1（後の単位に交代）・fix 3（P151 の中継・Benqi・Polygon の記録）・ほかは wait。** 本番の点検は ok（problems 0、04:30）。

## promote：fb_auction_folio_base（Base、Reserve の指数トークンの競売）
- 契約を最後まで読み、sha256 付きで live/ai_reviewed.json に載せた（記録は live/requests/2026-12-23-auction-folio-base.md）。
- 関門の許可表 CALLBACKS に bidCallback と unlockCallback を足した。前は静的検査が 2 件で止まり、後は 0 件。
- サーバーの paper のプラスは 0 回（8 回動いて競売なし）。根拠は 12-19 22:50・12-22 19:50 のオーナー指示。過去の落札 47 件中 41 件が直前に黒字という再現は作った役の測定で、動かし直していない。
- 見込みは小さい：ABX は 90 日で 6 回、LCAP は 5 回。黒字の線から 3〜20 秒で取られ、間に合うかは未測定。

## demote：fb_liq_aave_mantle
同じ市場の fb_liq_aave_mantle_agni に交代。agni は成績表に fast: 1（901 回）と出ていて、この印は live/ai_deployed.json に契約がある単位だけに付くので、デプロイ済みと判断した（契約の番地は wiki に出ておらず未確認）。古い契約は証拠の売り場 10 本のどれでも売れない（作った役の測定）。
同じ印で、前回未確認だった fb_liq_morpho_polygon（2,886 回）と、fb_keeper_rain_poly・fb_liq_midnight_base もデプロイ済み。

## fix
### 1. 中継：「Unknown state. First available state is 1」（P151）
前回の P148 の直しは効いた：fb_liq_aave2_avax の rpc_lag は 04:07 から 105 のまま（その前の 27 分で 66 → 105）。残った失敗は別の断り（code 27）で、eth_getLogs のときだけ別の提供元へ回し、古いログなら 1 時間覚える。

### 2. fb_liq_benqi_avax：さかのぼりの幅が 2,000 のまま変わらなかった
- 仮説：avalanche の提供元の一部は 100 ブロックまでで、中継が 2,000 を 20 回 × 2 組に分けて読むので 4 秒に収まらない。
- 測定：errors は 117 回で 46（39%）。前回の 38% と変わらず、P148 では減らなかった。さかのぼりは 65 分で 13.2 万ブロック（残り 約 666 万）。
- 直し：断られたら幅を半分（下限 200）、読めたら 1.25 倍（上限 2,000）。今の幅を scan.back_chunk に出す。

### 3. fb_liq_aave2_poly_3f4a：失敗した試算の理由が残らなかった
- 測定：機会が 0 → 11（sim_negative 8・sim_revert_protocol 3）。プラスは 0。候補は次の回（約 2 秒後）に消え、wiki の 12 版のどれにも残っていない。だれの・いくらの借金かは分からない。
- 直し：直近 8 件を misses に残す。赤字の理由は次の回に読む。

| 次に比べる値 | 03:39 版 | 04:45 版 |
|---|---|---|
| fb_liq_aave2_avax の errors | 634 | 743（109 増） |
| fb_liq_aave3_avax の errors | 113 | 145（32 増） |
| fb_liq_benqi_avax の errors / 回 | 132 / 346 | 178 / 463 |
| fb_liq_benqi_avax の back | 102,596,796 | 102,464,796 |

## 本番の送信
前回から 1 件：fb_liq_moonwell_split_base（04:26 JST、tx は ai_live_sent.json）、受け取り 0.0339 ドル − ガス 0.0119 ドル ＝ +0.022 ドル。positive_verified は 10 → 15。

## deposit_needed（入金はオーナーだけ）
fb_liq_aave3_linea・morpho_bera・morpho_flr・morpho_kaia：残高 0 ドル。fb_liq_aave2v3_avax・benqi_avax：残高 0.13 ドル。

## wait（待っている出来事）
- fb_peg_frxusd_eth（828 回）：positive_verified 2 → 3。ただし送る係の見積もり（ガス約 2.4 倍）で黒字は 0 回、いちばん良くて −0.23 ドル。race_cum は won 2・lost 28 → 32。契約は付けない。
- 清算の単位（fb_liq_*）：HF<1 で小口でない借り手。fb_liq_morpho_eth（回数を理由に止めない）・fb_liq_aave2_eth・euler_base_c64f・moonwell_op・sumer_base を含む。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。
- fb_keeper_rain_poly：今日 09:00 JST。fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。fb_redeem_*：安い売り物。
- fb_keeper_sovryn_rsk（初めて成績表に出た。84 回）：protocol が止まっている間は機会 0。
- fb_liq_moola_celo：累計の positive_verified 1 は仮の試算（P147）。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*（runs 300 未満）：変化なし。

多くの単位に「Connection refused（127.0.0.1:8545）」が 1〜4 件ずつ増えた。中継の再起動の間とみている（未確認）。

## 1A に一番近い候補と足りないもの
fb_keeper_rain_poly：足りないのは、最初のブロックの先頭 5 番目までに入れるかの実測。今日 09:00 JST の後に見る。
