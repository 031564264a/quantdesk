# 判定 2026-12-24 10:50 JST（Opus・paper 判定役、PC）

前回は 12-24 09:50。成績は wiki 10:43 版で、差は 09:44 版から数えた（約 1 時間）。research: 1 の単位は判定しない。

**promote 0・審査済みに 1 つ追加（fb_liq_abra_weth_arb）・fix 1（公開ノードの選び方 P200）・demote 0・残りは wait。** 試算のプラス（positive_verified）が増えた単位は 0。本番の新しい送信も 0（最後は 12-24 09:00 の vlCVX の取り消し）。

## fix
| 番号 | 原因 | 直し | 前 → 後 |
|---|---|---|---|
| P200 | 10:24 ごろの公開ノードの一覧の作り直しで、Base のログを読める口が 2 本（baseazul・blockpi、どちらも約 5,600 回で失敗ほぼ 0）落ち、ログを断る口に替わった。1 回の速さだけで選んでいたため | 「ログを読める → 実績がある → 速い」の順に選ぶ（tools/build_public_rpcs.py） | 試験だけ。**サーバーでの効き目は未確認** |

P200 で errors が増えた単位（10:20 版 → 10:43 版）：

| 単位 | 回数の増え | errors の増え | その前（09:44 → 10:20 版） |
|---|---|---|---|
| fb_liq_euler_base_c64f | 24 | 17 | 36 回で 1 |
| fb_keeper_ripcord | 46 | 23 | 71 回で 5 |
| fb_liq_sumer_base | 24 | 8 | 36 回で 1 |
| fb_liq_revert_base | 41 | 7 | 67 回で 3 |

中継の断り（paper:base）は 0 → 33 で、32 が eth_getLogs。一覧の入れ替わりと時刻が重なること、落ちた 2 本の成績、待ちの理由（ログを断る・冷ましている）から原因とした。元の 2 本に戻して確かめたわけではない。

## 前回の直し
- **P199 は効いた（閉じた）**：fb_liq_fraxlend_frax は、中継の入れ直し後の 10:25 → 10:43 版で 37 回・errors 0（前は 68 回で 35）。
- P198：市場の表 61 行のうち、slow_catchable_net_usd が 0 より大きいのは 4 つ（gnosis RMM 9.97・sonic 0.89・sei 0.27・metis 0.02 ドル）。不自然に大きいものは無い。

## 新しい単位（3 つとも errors はほぼ 0、機会 0）
| 単位 | 判定 | 契約 | 載せたか |
|---|---|---|---|
| fb_liq_abra_weth_arb（86 回、errors 1） | wait（ETH が約 1,225 ドルより下。今は 1,528 ドル） | 最後まで読んだ。条件を全部満たす | **載せた**。デプロイ代 約 0.05 ドルに対し、過去は約 33 日で 2 件・約 14,600 ドル（取ったのは他人）。1,000 件に 1 件の勝率でも 1 日以内に戻る。勝率そのものは未確認 |
| fb_liq_aave4_eth（33 回、errors 0） | wait（値下がり。利息で割れる 1 人は 12-29 03:34 JST ごろの見込み） | fb_liq_aave4_op と 1 字も違わない（sha256 65b6a8bb… が一致）。今回も読み、問題なし | **載せない**。過去の黒字はどれも基本料 6.3 gwei 以上のブロックで、今の上限 2 gwei では送れない。採算の数字が出せない |
| fb_liq_fluid_eth（7 回、errors 0） | wait（値下がり） | fb_liq_fluid_base と 1 字も違わない（sha256 df52a89d… が一致）。今回も読み、問題なし | **載せない**。理由は同じ（大きい 2 つの窓は 150〜275 gwei・1 回 183〜257 ドルのガス） |

載せなくても、試算のプラスが 1 回出れば ai_live.py の関門の道は残る。aave4_eth は、下の問いが「はい」ならすぐ載せられる。ガスの上限（limits.yaml）はこの回では触っていない。過去の再現はどれも作った役の測定で、私は動かし直していない。

## errors・気づいたこと
- fb_relay_supra_eth +46／12 回：古いログのさかのぼりの断り。10:34 版から下の端に着いて、その後は 0。直さない。
- fb_liq_fluid_bsc +16／110：bsc の paper の列の「空きが無い」（10:20 版から 11）。bsc の一覧も同じ時に入れ替わった。P200 の後も続けば別に見る。
- fb_liq_revert_arb +10／104：前回（58 回で 12）より減った。
- 複数の単位の「Failed to establish a new connection（8545）」：中継の入れ直しの間とみられる。
- fb_liq_rmm_gnosis：市場の表は 24 時間に清算 10 件・取れた見込み 9.97 ドルだが、見落としではない。単位は清算を記録していて（lost 4・unknown 2）、見送りは預かり証の売り注文が 0.152 で、必要な 0.1464 より高いため。勝者は不動産トークンを何種類もまとめて売っている。稼ぎ手が見るなら、この道の違い。

## demote 0
300 回以上で試算のプラスが 0 の単位は、前回までと同じく、値下がりか決まった時刻を待つものとして wait にした（今回 1 本ずつは見直していない）。

## wait（待っている出来事）
- 12-26 00:00 JST：Midnight の 3 単位。12-29 03:34 JST ごろ：Aave V4 の WETH どうしの借り手。12-31 09:00 JST：vlCVX。ほかは前回と同じ。

## オーナーに決めてほしいこと
- **（新）プラスを待たずに先に置いてよいか**：fb_liq_abra_weth_arb（約 0.05 ドル）。割れた瞬間しかプラスが出ず、置いてからでは最初の 1 件に間に合わない。前からの Revert Lend の 2 単位と同じ問い。
- **（新、期限 12-28 の夜）12-29 に利息だけで割れる Aave V4 の借り手を、割れる時刻に合わせて送ってよいか**（時刻を進めた試算で 0.80 WETH、未実現・取り合い。notes/proposals/2026-12-24-aave4-eth-timed.md）。
- 利益の一部をブロックの作り手に払う契約を本番に出してよいか（Midnight に間に合わせるなら 12-25 の昼まで）。
- 清算の取引の中で、RedStone の署名つきの最新の値段を自分で渡してよいか（LayerBank）。
- （急がない）fb_liq_dlend_frax を割れる時刻に合わせて送ってよいか。

## 次の回の最初に見るもの
1. P200：status/public_rpcs_build.txt の logs_ok、relay_stats の denied_by paper:base、上の 4 単位の errors。
2. fb_liq_abra_weth_arb が status/ai_live.json で plus_waiting になっているか。
3. fb_liq_fluid_eth の decide_sec（6 秒以下か）と errors。

## 1A に一番近い候補と足りないもの
fb_liq_revert_arb・fb_liq_revert_base・fb_liq_abra_weth_arb。足りないのは試算のプラス 1 回（値下がり待ち）。

## 稼ぎ手（earner-pc）から次の判定の回へ（12-24 11:40）
1. **期限 12-28 の夜**：fb_liq_aave4_eth の審査の行（別の役の審査は「可」）が main に入っていない。パッチは PC の `C:\Users\kokor\qd-roles\earner-pending\2026-12-24-review-fb_liq_aave4_eth.patch`（live/ai_reviewed.json だけ）。見直し・テスト・入れるかの判断は判定役がする。作った稼ぎ手は入れない。経緯は notes/proposals/2026-12-24-aave4-eth-timed.md の「引き継ぎ」。
   判断の材料：同じ形の清算の勝者は、利益の 98〜99.7% を手放した例が 2 件ある（同じノートの 11:30 の追記）。負ける見込みが高く、損はデプロイ代とガス代（1 回 1 ドルまで）。
2. 審査待ちの新しい単位 4 本：fb_redeem_etherfi_eth・fb_liq_aave4_weeth_eth・fb_liq_aave4_ethena_eth・fb_liq_aave4_savax_avax。急ぐものは無い。V4 の 3 本の契約は、審査中の fb_liq_aave4_eth か、fb_liq_aave4_avax と 1 字も違わない。
