# 判定 2026-12-18 17:20 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 15:34 JST 版（wiki 19430124、runner と runner_ds）。比較は前回 14:50 の判定が使った 14:45 版。
**promote 0・demote 1・fix 2・wait 残り全部。** 道具の単位（u_*・*_scout・*_forensics・*_map・liq_window_gold）は対象外。
**RPC の確かめ：未確認。** 数字はすべて scoreboard の値。今回 RPC の依頼 `judge-20261218-1720-arb-ef4a21-version` を出した（答え待ち）。

## 前回（14:45 版）との差（約 50 分）
| 単位 | プラス | 推定純益（累計ドル） |
|---|---|---|
| ds_thin_backrun_gnosis | 9,240→9,301 | 12,050→12,163 |
| ds_bridged_lag_dexscan | 191→195 | 10,514→10,755 |
| ds_bridged_lag_measure | 398→404 | 6,451→6,476 |
| ds_thin_backrun_bsc_memepools | 481→483 | 1,760→1,761 |
| ds_xvenue_split_multichain | 253→257 | 700→713 |
| fb_liq_aavefork_arb | 機会 96→100・プラス 0 | 0 |
fb_* の positive_verified は変化なし（fb_morpho_hold_arb 8・fb_morpho_hold_base 9・fb_liq_moonwell_base 1）。

## 前回の fix の結果
| 単位 | 前の値 | 後の値 | 結論 |
|---|---|---|---|
| fb_liq_aavefork_arb（revert_cum を足した） | 理由の累計なし | latest.revert_cum = {"Error:45": 31} | 原因は 1 種類に絞れた：liquidationCall の require の文 "45"。Aave v2 型なら LPCM_NOT_ENOUGH_LIQUIDITY_TO_LIQUIDATE（担保の資産がプールに足りない）、v3 型なら HEALTH_FACTOR_NOT_BELOW_THRESHOLD。unhealthy() は getUserAccountData の HF<1 で選んでいるので v3 の意味とは食い違う → v2 型の流動性不足の見込みが高い（未確認） |

## fix（2 単位）
| 単位 | 原因 | 直したこと | 前の値 | 次に見る値 |
|---|---|---|---|---|
| fb_liq_aavefork_arb（ai_reviewed） | Error:45 の借り手・組が残らず、RPC で流動性を確かめられない | state に revert_last（借り手・HF・担保・借入・ブロック・理由、最大 5 件）を持ち latest に出す。ふるまいは変えない | 機会 100・プラス 0・Error:45 が 31 | latest.revert_last の借り手で、担保の aToken が持つ担保の残高と差し押さえ額を RPC で比べる。v2 の流動性不足なら担保の選び方（残高が足りる担保を選ぶ・額を残高で切る）を直す |
| cx_ink_liquidator_mirror | 中継が error を文字列で返すと `.get` で落ち（"'str' object has no attribute 'get'"）、本当の理由が消える | 文字列の error もそのまま理由にする | runs 779・errors 306（39%）・機会 0 | latest.error に本当の RPC の理由が出るか。理由が出ても機会 0 のままなら次回 demote |

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9・推定 3.88 ドル、本番 qd-live-morpho-hold-base は承認済みの別経路）。fb_liq_aavefork_arb は機会 100 件すべてリバートで、プラスが 0。ds_* は測定の単位で送る経路が無い。

## demote（1 単位）
| 単位 | 理由 |
|---|---|
| cx_base_cbeth_weth_dust | runs 163・errors 88（54%）・機会 0。latest にも errors の中身が出ない（前回の約束どおり）。兄弟の weth_self_dust で dust はガス後マイナス |

## wait（待つ出来事）
| 単位 | 待つ出来事 |
|---|---|
| fb_liq_moonwell_base / fb_morpho_hold_arb / fb_morpho_hold_base | 別の日の追加プラス（verified） |
| fb_liq_trove_eth・fb_liq_hyperlend_hyperevm・fb_liq_aavefork_bsc_cb06・fb_liq_aavefork_avax_b702・fb_liq_aave_mantle・fb_liq_aavefork_mantle_d9a4・fb_liq_euler_arb_0a1e・fb_liq_aave2_avax | 担保価格の急落で unhealthy 口座（機会 0） |
| cx_base_weth_self_dust | runs 165・errors 161（中継の読み取りが 3 秒で切れる）。dust はガス後マイナス（前回 −0.004 ドル）。300 runs で 0 なら demote |
| cx_base_cbeth_reversal_window | errors 82/163（50%）、eth_getLogs が提供元の state_window で断られる。規定の runs |
| cx_morpho_eth_dust_mirror | errors 91/166（55%）、stage evidence_pending。規定の runs |
| cx_scroll/arbitrum_liquidator_mirror | 清算（機会 0）。scroll は中継の読み取り切れ |
| redeem_paper_liquity2 / auction_paper_comet / keeper_paper_beefy | BOLD のペッグ割れ / Comet の absorb / beefy の追加プラス（5 件・175.7 ドルのまま） |
| ds_cross_venue_split_eth_v2_v3・ds_bridged_lag_thin_l2・ds_bridged_usdc_gap | プラスが動かない（3.1・0.86・1.61 ドル） |
| 300 runs 未満（cx_base_*・cx_morpho_base_single_pool・cx_mantle_pool_dust・cx_optimism_*・cx_plasma_thin_reversal・keeper_paper_convex・fb_morpho_hold_robinhood など） | 規定の runs |
