# 判定 2026-12-25 04:46 JST（Opus・paper 判定役、PC）

成績は wiki 04:37 版、差は 02:42 版から（約 2 時間）。research: 1 の単位は判定しない。

**載せた 2（どちらも共有の実行契約）・直した 1 原因（同じ作りの 5 単位）・止めた 0・残りは wait。** 試算のプラスが新しく出た fb_* は 0。新しい送信も 0。

## 載せた
| 単位 | 採算 | 弱いところ |
|---|---|---|
| fb_liq_hypurrfi_hyperevm | 静かな時期 約 10 日の 80 ドル超の 5 件で、勝者の残りはガス後 約 26・3・0（読めず）・5・2.5 ドル＝1 日 約 3.6 ドル。勝者のガスは 6.6〜60.8 gwei で、4 件はうちの上限 50 gwei に入る。デプロイ代 0.01〜0.3 ドル（見込み）。1 割取れて 1 日以内、30 日に収まる線は 約 0.3% | 勝率は未測定。割れてから何ブロック残るかは依頼中。知っている借金は 約 3.7 万 / 162 万ドル |
| fb_liq_aave3_soneium | 審査済みの fb_liq_aavefork_sake_soneium と同じ契約を使うので、追加のデプロイ代は 0 | 12-05 の大きい 5 件は 1〜4 ブロックしか残らず、30 秒おきでは取れる見込みは低い。残高 0。入金を急ぐ理由は無い |

## 審査したが載せない（理由は review_queue.md）
fb_liq_silo2_avax（清算できる借金 約 2,900 ドル、実例なし）・fb_liq_aave3_metis（大きい 1 件は 約 90 日後、CASH 未登録）・fb_liq_aavefork_dlend_eth（全員割れても 約 90 ドル）・fb_liq_aavefork_kaskad_robinhood（実例 2 件、勝者の残りを依頼）。手順の問題はどれも無い。
fb_liq_impermax_poly は答えが来て「載せない」で確定：唯一の清算の残りは +0.397 USDC、ガス 1.04 POL。

## 直した：Compound v2 型の 5 単位（P221）
- 仮説：fb_liq_comp2_segment_bob のエラーは、100 人分の口座を 1 回で読み、BOB の口のガスの上限 1,000 万を超えるため。fb_liq_comp2_small_arb のエラーは、ログの時間切れで幅を縮めないため。
- 前：segment_bob は 82 回中 50 エラー（04:52 の版では 97 回中 60）、small_arb は 67 回中 21（同 78 回中 28）。
- 直し：口座は 25 人ずつ、ガス切れなら半分ずつ読み直す。1 人でも読めなければエラーにして「健全」とみなさない。ログは時間切れでも幅を半分、続けて 20 回読めたら倍に戻す。
- 後：**未測定**（次の回に、エラーの増え方を上の数字と比べる）。
- segment_bob は直っても、担保 0x811bb0cc… の売り場が無い取り消し（sim_revert_route 46）が残る。live/ は無い。

## 新しく見つけた故障（P220、まだ直していない）
fb_liq_aavefork_superlend_etherlink は、試算が 27 回とも「取り消しにならない」。必ず取り消しになる作りなので、試算が動いていない。Etherlink の口が仮の契約（state override）を無視している疑いで、依頼 judge-20261225-0446-etlk-override で確かめる。この単位の「機会 55・プラス 0」は読まない。

## 数字の差（気をつけるもの）
| 単位 | 後 | 読み |
|---|---|---|
| fb_liq_aave2_radiant_base | 117 回、errors 66、借り手 0 | さかのぼりが 約 2 時間で 約 60 万ブロック。残り 約 5,900 万で、このままなら 1 週間以上。300 回で実例も借り手も無ければ止めるか決める |
| fb_liq_hypurrfi_hyperevm | 126 回、errors 43、借金あり 312 人 | さかのぼりは 5,175 万 → 4,300 万。続いている |
| fb_liq_aave2_eth | +40 errors / 87 回 | 古いログの時間切れ。機会の読みは動いている。待つ |
| fb_liq_silo1_op・fb_liq_aave3_sei・fb_liq_euler_multi | 機会 +364・+136・+180、プラス 0 | 前の回と同じ理由（現金の無い金庫・塵・売れない担保） |
| fb_liq_starlay_astr | 割れた人 90、取り消し 34 | 中の理由は担保の受け取りか売りの失敗（SafeERC20: low-level call failed）。次の回の審査で見る |
| ds_bridged_lag_measure | プラス +2（1.19 ドル） | 差を測るだけの単位。数えない |

## 頼みごと
- meta（Soneium の WETH）：済み。meta（fb_liq_aave2_loop_poly のガスの上限）：やらない（単位は止めてある）。稼ぎ手（成功後の間隔 60 → 3 秒）：対象の成功がまだ 0 件なので、入れない。meta（live/early.py の空の答え）：見ていない。live-ops に任せる。

## wait（待っている出来事）
**12-25 08:15 JST ごろ：fb_liq_impermax_base（WETH/TKN、借金 2,847 ドル。前の回の見込み 06:51 から遅れた）。12-26 00:00：Midnight の単位。** 12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-31 09:00：vlCVX。2027-01-14：fb_keeper_cooler_eth。2027-03 の終わり：fb_liq_aave3_metis。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと（前の回から変わらない）
1. **12-26 00:00 まで**：Midnight（Ethereum）の前に、ガスの上限を 2 → 5 gwei にするか、送る番地に 約 0.01 ETH を足すか。notes/proposals/2026-12-25-midnight-gas-tonight.md
2. 割れる時刻に合わせた Polygon の送信を続けるか。止めるのを勧める。何もしなければ続く。
3. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
4. fb_liq_impermax_base を、割れる時刻に合わせて送ってよいか：notes/proposals/2026-12-24-impermax-timed.md

## 次の回の最初に見るもの
1. status/ai_live.json の fb_liq_hypurrfi_hyperevm（置かれたか、deposit_needed か）と、08:15 ごろの impermax。
2. 依頼 judge-20261225-0446-（hypurrfi-window・etlk-override・kaskad-winner・cash-metis・cash-robinhood）。
3. segment_bob・small_arb のエラーの増え方。
4. 未審査の残り（review_queue.md）。

## 1A に一番近い候補と足りないもの
fb_liq_impermax_base（足りないのは速さ）。

## テスト
Linux が要る 3 ファイルを除く 377 ファイルを 8 組に分けて回した：4,869 件が成功、失敗 3。3 件はこの回の変更と関係がない：test_min_profit_floor（04:44 に入った 3 単位の書き方）、test_rpc_requests_resume（負荷。単独では通る）、test_fb_liq_aavefork_tbc2_1225 の kinza（anvil の受領書待ち）。main を取り込んだ後に、この 3 件と、変えた単位・送る係・共有の契約・取り込んだ moonwell_split_base のテストを回し直し、338 件が全部成功（全体の回し直しはしていない）。
