# 判定 2026-12-16 08:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。07:45 のオーナー指示により、新規の対象は Arbitrum・Ethereum・HyperEVM に限定。既存8単位の成績は今回も欠落しており、追加停止の数値根拠は不足。cx_ は判定対象外。

## 前回からの変化（07:05→08:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow 追跡数 | データなし→データなし |
| follow rows | データなし→データなし |
| follow copyable | 4→4 |
| follow thin_probed | 346→355（+9） |
| follow thin_with_rows | 257→262（+5） |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| fast_aave_small Base errors | 183→186（+3） |
| fast_aave_small Arbitrum errors | 304→308（+4） |
| fast_morpho_base shots | 225→230（+5） |
| fast_morpho_base errors | 586→595（+9） |
| fast_morpho_base eval_errors | 664→667（+3） |
| keeper_paper_beefy Base sim_ok | 373→379（+6） |
| keeper_paper_convex errors | 10→10 |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同じ取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の累計、他人の利益、単なる sim_ok は成績から除外。勝敗不明は勝ちに含めない。

## DeepSeek（稼働中8単位）

直近の作成記録は06:22 の ready カードなし、06:30 の HTTP 429 による cardfill 失敗まで。07:05 以降の DeepSeek による新規作成・変更成功はデータなし。Fable の単位は成績表に現れたが、07:45 に Opus が停止済み。

DeepSeek の成績表は先頭が欠けている。名前を確認できる行に ds_ はなく、冒頭の匿名の清算記録も帰属不明のため採用しない。以下8単位は manifest で enabled を確認した。個別の runs・機会・positive_verified・推定純益・errors・競争結果は全てデータなし→データなし。runner の active 表示だけでは個別の連続稼働時間を確定できない。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格からの推定は当方の実行可能な純益を証明しない。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。別単位の旧推定9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。30bps の手数料と5bps の借入費用の実値、換金見積もり、当方の試算が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が不適切。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt を組み合わせても当方への利益帰属は未確認。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金・gasPrice が実値でも固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみで稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用から実行可能な純益は確認できない。対象9チェーンの内訳もデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もりと、当方の取引に対するガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示資料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て今回の新規対象外。新規対象の制限だけを理由に、既存単位の成績をゼロと扱ったり、停止済みと判断したりしない。

## DeepSeek への直し方（次回）

既存単位の修正要件として記録し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が対象3チェーンの ready カードと登録済みの型を使う。対象外チェーンでの新規作成・横展開・独自実装は行わない。

1. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合のガス代を別欄にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を出す。
2. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復の見積もりを取得し、memepools と同一の取引は重複計上しない。旧単位の合計を比較の基準から外す。
3. **ds_thin_backrun_gnosis** — 対象プールの手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定は model_only に分ける。検出時刻・ブロック・取得取引の順番を記録する。
4. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けない。根拠のない収益計上を停止したまま、旧根拠2件の混入を検査する。
5. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
6. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
7. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。各会場の同一ブロック・同一投入量の見積もりと往復 eth_call が揃うまで検証済み機会を計上しない。探索専用を維持する。
8. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。
9. **全8単位共通・最優先** — 判定用の成績表では大きな profiles や取引明細より先に ds_ の単位別集計を収録する。開始時刻、最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の日付を出す。試算導入時点で区切り、変更前後の同じ時間幅を比較する。未計測はデータなしとする。

## 漏斗・直近の scout

u_earner_follow は wait。thin_probed 346→355、thin_with_rows 257→262 と調査は進んだが、copyable は4→4。内訳は bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a。新規対象3チェーンに属する copyable は今回の一覧で0件。errors_detail は前回に続き空。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| sonic-0x6abc9355 | 150件・−10.90ドル→150件・−10.90ドル | no_edge を維持。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→31件・+26.26ドル | copyable だが overstated。新規対象外。 |
| optimism-0x98374401 | 72件・−0.93ドル→72件・−0.93ドル | no_edge を維持。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→60件・−2.28ドル | no_edge を維持。 |
| unichain-0xb6b0b55a | 62件・−842.21ドル→62件・−842.21ドル | 正の割合85.5%でも合計赤字。unproven。 |
| ethereum-0xc3aa3a56 | データなし→37件中価格付き35件・−10,539,727.06ドル | overstated・unproven。資産の移動と評価漏れを精査するまで根拠に採用しない。 |

06:30 に停止した残高増減型 scout 80本は停止維持。検証777件中、本物25件（約3%）という過去の測定結果を今回の新規成果に加えない。

| 単位 | 判定 | 前→今 |
|---|---|---|
| ds_scout_legacy_stable_lag | wait | 現行成績はデータなし→データなし。12月15日の試運転の機会3・positive 1・errors 2・0.0657ドルは探索結果として除外。 |
| ds_scout_fantom_dex_earners | wait | 現行成績はデータなし→データなし。過去の試運転は1取引・earners 0。0.000198ドルは除外。 |
| ds_scout_scroll_dex_earners | demote（停止済み） | 06:30 停止済み→停止維持。再作成しない。 |

前2単位は現稼働と個別の停止記録が不明。旧ノートを新規変更として扱わない。停止済み一覧の他の ds_scout_* と u_deepseek_judge も停止維持。

## 既存 bot

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls 4→4・機会0→0・errors 1→1。他人の13取引は除外。 |
| arb_paper_ink | wait | polls 5→5・機会0→0・log_errors 2→2。 |
| arb_paper_robinhood | wait | polls 4→4・機会0→0・errors 1→1。 |
| arb_paper_soneium | fix | polls 14→15・model_only 14→15・verified 0→0・log_errors 1→0。機会56→60、約0.1456→0.1553ドルは全件除外。集計開始が異なるため累積差として扱わない。 |
| atomic_arb_arb1 | wait | polls 5→5・機会0→0・errors 0→0。 |
| auction_paper_comet | wait | Ethereum 6市場の各 polls 658→668〜670・shots 0→0。Arbitrum の表示された2市場は polls データなし→627・656、shots データなし→各0。 |
| fast_aave_small | fix | Base 清算13→13・見逃し13→13・errors 183→186。Arbitrum 清算14→14・見逃し14→14・errors 304→308。両方 shots 0→0。Optimism は清算・見逃しともデータなし→30、errors データなし→882。 |
| fast_morpho_base | fix | shots 225→230・won/tie/lost 0/0/0→0/0/0・監視外113/113→113/113・errors 586→595・eval_errors 664→667・未決5→5。勝ち純益0→0ドル。 |
| keeper_paper_aura | wait | 表示された5チェーンで各 cycles 6→6・pools 0→0。停止履歴あり。現稼働は未確認。 |
| keeper_paper_beefy | fix | Base shots 2→2・taken 2→2・sim_ok 373→379・suspect 12→12。最大127.7915→127.7915ドルの当方への利益帰属は未確認。Arbitrum は最大純益データなし→−0.0409ドル。 |
| keeper_paper_convex | fix | cycles 106→108・shots 0→0・errors 10→10・最大47.6617→48.2428ドル。今回の表示に disabled はないが、正の見積もりから試算対象にならない理由が未確認。 |
| keeper_paper_pegkeeper | wait | polls 657→668・shots 0→0・最大純益−0.02→−0.02ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日のオーナー判断による停止を維持。Ethereum の残存記録は txs データなし→0。 |
| fb_liq_moonwell_base | demote（停止済み） | runs データなし→8・機会データなし→0・positive_verified データなし→0・errors データなし→2。07:45 に対象チェーン変更で Opus が停止。追加停止には含めない。 |
| liq_flash_l2 | wait | 試し打ちの検証済み純益はデータなし→データなし。08:00 に本番・試し打ちサービスとも active。 |
| liq_morpho_base | fix | sim_ok・liqs_seen はともにデータなし→データなし。08:00 に本番・試し打ちサービスとも active。P54・P56 の最新改善幅は未確認。 |
| arb-cycle-dryrun | wait | 機会・検証済み純益はデータなし→データなし。08:00 にサービス active。 |
| liq_paper_aave | wait | 機会・資産別ボーナス・検証済み純益はデータなし→データなし。 |
| liq_paper_morpho_hilif | wait | 機会・検証済み純益はデータなし→データなし。 |
| liq_paper_euler | wait | 機会・検証済み純益はデータなし→データなし。 |
| redeem_paper_liquity2 | wait | 機会・検証済み純益はデータなし→データなし。 |
| u_liq_missed | wait | 最新24時間の slow_catchable_net_usd はデータなし→データなし。過去の1.99ドルを今回の実績に転用しない。 |
| u_candidate_check | wait | 最新の検証件数・検証済み純益はデータなし→データなし。 |

前回本文と今回の成績表は一部が途中で切れている。名前を確認できない単位には判定を付けない。更新のない古い stats.json は24時間の連続稼働を証明しない。

## 既存 bot の直し方（Opus 向け）

1. **arb_paper_soneium** — 60件のモデル機会を収益集計から外す。同一投入量の往復見積もり、同一取引の eth_call、実際のガス費を照合し、verified_polls 0→1以上になるかを確認する。
2. **fast_aave_small** — Arbitrum の過去ログを提供元の10ブロック上限以内に分割し、失敗区間を記録する。Base の method_not_supported と接続リセットを分離する。対象市場ごとの監視漏れ、試算失敗、資産別ボーナス、ガス控除後純益を出す。Base・Arbitrum 合計で清算27件中27件を見逃し、shots 0の原因を優先して切り分ける。
3. **fast_morpho_base** — 追加5 shots の識別子を検出時刻・ブロック・実際の取得取引に紐付ける。未決の期限と終了理由を記録し、勝敗集計に入らない試算を説明できるようにする。監視外113件を借り手未登録・監視条件外・ログ遅延に分類する。
4. **keeper_paper_beefy** — 追加6件の sim_ok を戦略・受取人・資産増減・換金額・ガス費と照合する。suspect 12件と最大127.7915ドルを検証済み純益から分離し、既存2 shots の取得時刻と競争結果を記録する。
5. **keeper_paper_convex** — 最大48.2428ドルを出したプールについて、報酬の受取人、実際の支払率、換金価格、ガス代、eth_call 結果と見送り理由を揃える。前回の接続切断後に監視が復旧したかを最終成功時刻で確認する。
6. **liq_morpho_base** — 試し打ちの直近1時間の blocks・logs_calls・logs_nonempty・liqs_seen・copied・sim_cut・sim_deferred を判定表に収録する。P54 のログ遅延調整後と P56 の試算時間制限後を同じ時間幅で比較する。本番操作は行わない。

fast_aave_small は Base errors 178→183→186、Arbitrum errors 302→304→308 と増加し、両市場で shots 0 が続く。既存 bot の停止判断はオーナーに分離する。市場別の障害が確認できるため、今回は fix を優先する。

## オーナー向け

- **本番候補なし。** 検証済み純益の日数と競争結果を満たす単位は確認できない。本番2サービスは active だが、今回の送信数・損益はデータなし。
- **対象チェーン変更。** 新規は Arbitrum・Ethereum・HyperEVM のみ。既存の対象外 paper を一括停止するかはオーナー判断。Base の既存本番と試し打ちは指示どおり維持する。
- **既存 bot の停止判断。** fast_aave_small は Base・Arbitrum で27件中27件を見逃し、errors はこの1時間で計7件増加。修正後も同じ状態が続く場合は該当市場の監視継続を再検討する。今回は停止を実行しない。
- **有料 RPC・サーバー増強は保留。** fast_morpho_base の勝ち純益は0ドル。最新の slow_catchable_net_usd と relay denied はデータなし。08:00 の利用可能メモリは6,259MBで、確保目標800MBを上回る。
- **資金・鍵・上限変更の申請なし。** Ethereum の max_gas_gwei は0のまま。本番候補が出た段階でオーナー判断が必要。旧作成経路の残高不足・文脈超過を理由とする追加支出は、Fable 移行後の実績確認まで保留する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
