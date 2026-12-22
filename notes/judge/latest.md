# 判定 2026-12-22 23:00 JST（Opus・paper 判定役、PC）

前回は 12-22 21:20。数字は wiki 22:30 版（runner_ds updated 1797946210・runner 1797946218・ai_live 22:30）、前の値は wiki 20:45 版。research: 1 の単位は判定しない。

**promote 0・demote 2・fix 2・ほかは wait。** 前回から positive_verified が増えた単位は無い。本番の点検は ok（problems 0）。

## fix（直した 2 単位）

### 1. fb_liq_aave2_eth：担保がほぼ 0 の不良債権を試算し続けていた
- 測定：opportunities 96 → 116、sim_revert_protocol 96 → 116、positive 0。前回足した revert_last の 5 件は、借入 23〜158,654 ドルに対して担保 0〜0.60 ドル。借入の資産は 5 件とも 0xd46ba6d9…（AMPL）で、理由は 5 件とも BAL#528 と transfer reverted。
- 原因：清算で受け取れるのは担保までなのに、試算するかどうかを借入の大きさだけで決めていた。失敗すると 30 分後にまた試す。
- 直し：借入と、いちばん大きい担保の小さい方が 5 ドル未満なら dust_skipped にして 6 時間飛ばす。テストを 1 本足した。
- この直しで利益が増えるわけではない。無駄な試算が消え、opportunities が本物の機会だけになる。
- 次に比べる数字：opportunities 116 と revert_totals（transfer reverted 15・BAL#528 14）の増え方が止まるか。sec 4.17。
- 未確認：116 回の全部がこの型か（理由の記録は前回の直しの後の分だけ）。race_cum は lost 3・unknown 16 で、知らない借り手の清算が多い（さかのぼりは下限 25000033 まで読み終えている）。

### 2. fb_liq_tectonic_cro：本番の関門が VVS のコールバックの名前を知らなかった
- 測定：status/ai_live.json の理由が 3 つ（vvsV3FlashCallback・vvsV3SwapCallback を owner 以外が呼べる、paper のプラスが無い）。
- 契約を最後まで読んだ：2 つとも呼び出し元（いま借りている・売っているプール）と実行中の印を確かめている。関門が名前を知らないだけだった。
- 直し：live/ai_live.py の CALLBACKS に 2 つを足した。呼び出し元の確かめが無ければ今までどおり止まる（テストで確認）。ガス代の値段の表に cro も足した。
- 残り：CASH（換金できるお金の表）に cro が無いので、プラスが出ても送らない。依頼 judge-20261222-2300-cro-cash で symbol・decimals を確かめてから、LLAMA_CHAIN の cro → cronos と一緒に足す。
- 見込みは小さい（作り手の記録では、取れるのは 1 ブロックだけ）。ai_reviewed.json には載せていない。

## demote（DISABLED を作った）

| 単位 | 数字（前 → 今） | 理由 |
|---|---|---|
| ds_bridged_usdc_gap | runs 363 → 367、errors 186 → 197、確かめた positive 0 | 往復の実測は手数料負け（avalanche 500 ドルで −3.00 ドル）。残りは 1:1 で戻せる前提の見積りだけ。1 回 42 秒 |
| ds_scout_l2_keeper | runs 211 → 213、errors 132 → 139 | errors 65%。1 時間に 3 チェーンの最新 1 ブロックずつしか見ない。同じ仕事は u_scout_tx_earners がしている |

## 前回の直しの結果
- fb_liq_aavefork_bsc_cb06：借り手 1,182 → 1,240 人、さかのぼりは 135,923,948 まで（下限 124,828,935）。race_cum.unknown は 6 のまま。1 回 1.8 → 2.94 秒と遅くなった。読み終えた後に戻るかを見る。
- 依頼 judge-20261222-2120-bsc-cb06-unknown-borrower：1,000 本のうち 991 本が失敗（見た範囲では中継の空き不足と時間切れ）、読めた 9 本は 0 件。借り手の最後の借入の時期は**未確認のまま**。1,000 本の依頼は research レーンの負担が大きいので聞き直さない。単位のさかのぼりが終わったときに借り手 0x718b23b7… が一覧に入ったかで確かめる。
- ds_bridged_lag_measure：923 → 927 件、7,721.48 → 7,727.54 ドル（11 回で +4 件・+6.06 ドル）。毎回足す動きは止まった。
- fb_liq_moonwell_split_base の 6 件目（0x92c18bb6…、ブロック 73732155）：受け取り 0.034010 USDC、ガス代 7,608,766,925,657 wei（約 0.011 ドル）、差し引き約 +0.023 ドル。6 件の合計は約 +0.13 ドル（5 件目までの +0.11 は notes/2026-12-22-2000-live-loss-fix.md の値）。デプロイ代は含まない。

## promote の候補

| 単位 | positive_verified（前 → 今） | 判定 |
|---|---|---|
| fb_liq_moonwell_split_base | 10 → 10、won 8・lost 28 | 本番で継続 |
| fb_liq_moonwell_base | 1 → 1、lost 95 | 本番で継続 |
| fb_morpho_hold_arb | 8 → 8、won 0・lost 8 | wait：先を越される。担保を持ち続ける手口なので出さない |
| fb_morpho_hold_base | 9 → 9、won 5・lost 57 | wait：同上 |

## wait（待っている出来事）
- 新しい単位
  - fb_arb_tcrow_polygon（3 回）：試算は通るが、利益 0.18945 POL がガス代 0.23666 POL に届かない（−0.0026 ドル）。差が今の 65 bps より広がるのを待つ。
  - fb_redeem_lai_bsc（19 回）：差は −192.5 bps。LAI が償還の値段より安くなるのを待つ。
  - fb_liq_moola_celo（10 回）：借り手 2 人。過去の借り手を読み終えるのと、清算の出来事を待つ。
  - fb_peg_frxusd_eth（100 回）：sim_negative 34。過去の再現でプラスは 1 つ前のブロックと 50 前に 1 件ずつだけ。
  - fb_liq_morpho_eth（187 回）：errors 10 で動いている。取り消しの多くは売れない担保。他人の清算 1 件は、1 つ前のブロックではまだ清算できなかった（同じブロックで取られた）。
- 審査済み・本番の fb_liq_*：HF<1 で小口でない借り手。fb_redeem_base_6b29 は sim_revert_swap 27,287 で、値段の割れ待ち。
- fb_liq_sumer_base・fb_liq_euler_base_c64f・fb_liq_moonwell_op：runs≥300・プラス 0 だが、清算の出来事待ちとして前回どおり残した。
- ds_bridged_lag_dexscan・ds_bridged_lag_thin_l2・ds_thin_backrun_avalanche・ds_thin_backrun_bsc_memepools・ds_thin_backrun_bsc_measure・ds_xvenue_split_multichain・ds_cross_venue_split_eth_v2_v3：確かめた positive が 0。累計は信じない（P127）。
- 残りの cx_*：runs 300 未満。

## 1A に一番近い候補と足りないもの
fb_arb_tcrow_polygon：試算は通っている。足りないのは、ガス代を超える差（今の約 1.25 倍の利益）。
