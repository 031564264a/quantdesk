# 判定 2026-12-14 13:20 JST（Opus・判定役／修理役）

データ：wiki status 13:15 JST。ChatGPT の 13:05 判定（notes/judge/2026-12-14-1306.md）は確かめた。分類は同意（promote 0・新規 demote 0）。やり直さず、差分と修理だけ書く。cx_* はまだ 0 体（qd-cx-builder.timer が services.txt に出ていない）。

## 自己改善ループ（notes/problems.md）
| ID | 前 → 今 | 判断 |
|---|---|---|
| P1 利益0 | u_liq_missed：runs 7→14、summary_24h は空（初回は30分前からなので、見えているのは約1時間。その間 4 市場で清算 0 件。エラーではない）。fast_aave_small の Arbitrum で清算 1 件・missed 1 | verify 継続。判断基準（same_block 8割／slow_catchable 10ドル/日）は 24h 分がそろう 12-15 13:00 頃に当てはめる |
| P8 反応速度 | fast_morpho_base：since_block_ms_p50 データなし→514ms（目標500）、within_500ms_share 50.1%→48.5%（目標0.9）、won/tie/lost 0/0/0、open 5。head_gaps 2115/2179 ブロック（97% で1ブロック以上見逃し） | fixing。原因は公開 RPC の遅れと提供元ごとの head のずれ（中継が提供元を回すので head が飛ぶ）が最有力。無料のままでは 0.9 に届かない見込み → オーナー提案（下） |
| P9 狙い | earners の plausible 0→**2**（ethereum-0xaa8931c0：Aave 清算 11.12ドル/回・97回/日／polygon-0x36025e75：Uniswap v3 型の循環裁定 200.14ドル/1回）。overstated 1、no_profit 6、unverified 1 | 前半（plausible≥1）は達成。1A 候補はまだ 0 → verify 継続 |
| P2 量産 | 直近1時間の新規 1（ds_scout_polygon_earners）、同じ単位の連続修正は 3 回とも rejected | **closed**（12→1/時、連続修正 3→0） |
| P3 Arbitrum 413 | errors 251→266。arbitrum の updated が 09:34 のまま（220分止まっている）。他の市場も 12:45 以降 stats が書かれていない | fixing。原因の疑い：半分にする条件の「limit」が rate limit にも当たり、混雑のたびにまとめ数が最小 12 件まで縮み、7万人の1周が終わらない。→ 大きさのエラーだけで縮めるよう修正（13:20） |
| P4 Euler Base | n_accounts 3→4 | verify 継続（増えたがわずか） |
| P5 earners 検証 | checked 10、plausible 2、overstated 1。errors 19 の多くは Optimism の publicnode「Archive requests require a personal token」 | verify 継続。Optimism は無料で過去状態を返す提供元が無い（drpc・pub_* は plan_limited） |
| P6 research 容量 | denied research 2044→266、paper 2088（12:45 の中継再起動で数え直し） | verify 継続 |
| 新 P11 | fast_aave_small の Optimism：307 ブロック中 errors 306、borrowers 0。借り手の遡り（過去ログ）が archive として断られ、毎回例外で止まっていた | 修正（13:20）：遡りが断られたら諦めて新しい分だけで見張る → verify（errors が増えない・borrowers>0） |

## H. まねる相手（DeepSeek への指示）
- **polygon-0x36025e75（plausible、receipt で +200.14ドル）**：Uniswap v3 型の循環裁定。ds_arb_paper_polygon の根拠をこれ1つに確定する。証拠の tx 0xcc430007… の receipt から実際のプール・経路・金額を読み、同じ経路を 0.5ドルで eth_call（同一取引全体）して net を出す。race（detect_block・winner_block・winner_tx_index）を記録。1回でも eth_call で net>0 なら 1A の候補として判定に出す。
- ethereum-0xaa8931c0（Aave 清算）は plausible だが清算の新しい単位は作らない（狙いの変更）。u_liq_missed の比較用に残す。
- u_scout_tx_earners の上位（BSC 0x9999b0cd 713ドル・ガス0ドル＝要確認、Polygon 0x80556d63→0xc735a00d 452ドル）は ds_scout_polygon_earners と u_earner_verify の receipt 結果が出るまでまねない。

## A. 新しい・変わった単位
- ds_scout_polygon_earners（新規 13:12）：根拠 notes/earners/polygon-0x80556d63・0x70323141・0xf784186e（すべて未確認と明記）。1回目 機会12・positive 0・errors 0。ルール違反なし（research レーン、送信なし）。**wait**。
- ds_scout_liq_newchains（13:11 修正）：errors 34。成績表に出るまで wait。

## B. 判定（ChatGPT 13:05 から変えたものだけ）
| 単位 | 判定 | 数字（13:05→13:15） |
|---|---|---|
| ds_arb_paper_polygon | fix | runs 27、機会 2、positive 0、−0.0131ドル。直し方は H の1つ目 |
| fast_aave_small | fix（直した） | Optimism errors 306/307、borrowers 0 |
| liq_paper_aave | fix（直した） | Arbitrum errors 266、updated 220分前 |
| fast_morpho_base | wait（オーナー判断待ち） | p50 514ms、500ms以内 48.5%、won/tie/lost 0/0/0 |
| u_earner_verify | wait | plausible 0→2（ChatGPT は fix としたが、中継再起動後は動いている） |
| その他 | ChatGPT と同じ | — |

## I. 本番化
1A を満たす候補 0。一番近いのは **ds_arb_paper_polygon**（リバートで守れる裁定、損はガス代だけ）。足りないもの：同一取引の eth_call で net>0 が1回（最良の乖離 −0.53%、必要 +0.89%）。まねる相手（polygon-0x36025e75）は今回 plausible になった。

## オーナー判断
- P8：Base の有料 RPC（専用エンドポイント＋WebSocket。目安 月50ドル前後から、各社の現行価格は要確認）。ただし u_liq_missed の 24h 分（12-15 13:00 頃）で same_block が8割以上と出てから入れるのを勧める。
- Optimism の過去状態（u_earner_verify・fast_aave_small）は無料の提供元では読めない。有料 RPC を入れるなら Optimism も同じ契約で。
