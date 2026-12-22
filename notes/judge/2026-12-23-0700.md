# 判定 2026-12-23 07:00 JST（Opus・paper 判定役、PC）

前回は 12-23 06:00。数字は wiki 06:41〜06:51 版（前の値は 05:33 版）。research: 1 の単位は判定しない。

**promote 2・交代 1・demote 0・fix 2（送らなかった理由の記録・Benqi）・ほかは wait。** 本番の点検は ok（problems 0、06:52）。

## promote（どちらも契約を最後まで読み、sha256 付きで審査済みに載せた。サーバーの paper のプラスは 0 回。根拠は 12-19 22:50・12-22 19:50 のオーナー指示）
### fb_auction_hai_op（Optimism、HAI の清算の担保の競売。元手なしの 1 取引）
- 26 回・errors 0・開いている競売 0。値下がりの日だけ開く。
- 見込みは分からない：作った役の測定で、黒字の窓は 2〜15 秒。送る係は 3〜10 秒かかる。失敗の損はガス代 約 0.001 ドル。
- 契約の弱いところは live/requests/2026-12-23-hai-auction-op.md。

### fb_keeper_enosys_flr（Flare、割れた Trove の清算の報酬）
- 6 回・errors 0・割れた Trove 0。いちばん近いのは FXRP の 121.7%（110% で割れる）。
- **Flare の残高が 0 なので、オーナーが FLR を入れるまでデプロイされない。** 記録は live/requests/2026-12-23-enosys-flr.md。

## 交代：fb_liq_hyperlend_hyperevm → fb_liq_hyperlend_alg_hyperevm
- 後の単位は本番の速い回で動いている（fast 1、933 回、errors 8）。この印は契約がある単位だけに付くので、デプロイ済みとみる（番地は未確認）。
- 前の単位を止め、同じコミットで ONLY_BETTER を False にした。片方だけ戻すとテストが落ちるようにした。

## fix
### 1. 送る係：送らなかった理由が消える（P156）
- 測定：fb_redeem_base_6b29 の positive_verified が初めて 0 → 2（0.083・0.043 ドル）。相手より 8・12 ブロック先に見ていた（won 2）。それでも送信は 0 件で、理由は残っていない。
- 推定（未確認）：Base のブロックは今 約 0.2 秒なので、先行は 約 1.6・2.4 秒しかない。直近の本番の送信は調べるだけで 3.35 秒かかっている。
- 直し：依頼が出た回の理由を新しい 40 件だけ ai_live_exec.json の last_skips に残す。送る条件は変えていない。

### 2. fb_liq_benqi_avax：取り消しの理由が分かった（P157）
- 前回足した記録（misses）で 2 件とも同じ借り手。返せる額は最大 8,500 ドル、不足は 約 7 ドル。
- 取り消しは Aave v3 の ReserveInactive。借入の通貨を Aave が貸していない。単位・契約の計算間違いではない。
- 通貨の名前と買えるプールは未確認（RPC の依頼 judge-20261223-0700-benqi-busd-debt の答え待ち）。
- errors は 203 / 559 → 238 / 715。増えた 156 回の 22%（前は 26%）。さかのぼりは 約 14 万ブロック進み、残り 約 643 万。

## 契約を読んで、載せなかった：fb_keeper_liquity2_eth（Ethereum）
- 呼び戻しが、呼び元は確かめるが実行中の印を持たない（判定の条件 (a) を満たさない）。プールは swap を呼んだ相手だけを呼び返すので、穴は見つけていない。
- Ethereum の残高は 0.000636 ETH（06:33）しか無く、いま送っている frxUSD の単位にも足りないことがある。印を足した版が出たら読み直す。

## 前回の直しの確認
- P153（中継の 4 つの断り）：効いた。moola_celo の errors は 58 回で 43 のまま。閉じる。
- aave2_poly_3f4a：機会 17 → 21。06:41 → 06:51 版は 21 のまま（185 回）。

| 次に比べる値 | 05:33 版 | 06:51 版 |
|---|---|---|
| fb_peg_frxusd_eth の positive_verified / sendable | 7 / 2 | 13 / 4 |
| fb_redeem_base_6b29 の positive_verified | 0 | 2 |
| fb_redeem_lai_bsc の errors | 31 | 36 |
| fb_liq_benqi_avax の errors / 回 | 203 / 559 | 238 / 715 |
| fb_liq_aave2_poly_3f4a の opportunities | 17 | 21 |

## 本番の送信
- 受領書のある送信は前回から 0 件（最後は 04:26 JST の fb_liq_moonwell_split_base）。
- fb_peg_frxusd_eth：非公開の口に 2 本出した。1 本はブロックに入らず消えた（損 0）、1 本は 06:52 時点で待ち。06:33 に残高不足で 1 回見送り（要る 0.000790、ある 0.000636 ETH）。

## deposit_needed（入金はオーナーだけ）
fb_liq_aave3_linea・morpho_bera・morpho_flr・morpho_kaia：残高 0 ドル（enosys_flr も Flare）。fb_liq_aave2v3_avax・benqi_avax：0.13 ドル。Ethereum：約 1 ドル。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：HF<1 で小口でない借り手。fb_liq_morpho_eth（回数を理由に止めない）・aave2_eth・euler_base_c64f・moonwell_op・tectonic_cro・sumer_base を含む。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。
- fb_keeper_rain_poly：今日 09:00 JST。予行は sim_ok（10.00 ドル相当、06:32）。fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。
- fb_keeper_ripcord・fb_keeper_usdn_eth（live/ は無い）・fb_keeper_liquity2_eth：値下がり。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_keeper_sovryn_rsk：protocol の再開。
- fb_liq_moola_celo：positive_verified 1 は仮の試算（P147）のまま。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*（runs 300 未満）：変化なし。fb_probe_flr_pending：測るだけ。

## 1A に一番近い候補と足りないもの
fb_redeem_base_6b29：契約もデプロイ済みで、先に見えてもいる。足りないのは送るまでの速さ（推定。次に依頼が出れば last_skips で分かる）。
