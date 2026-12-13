# 判定 2026-12-14 07:20 JST（Opus・判定役）

データ：wiki status/（最終更新 07:15 JST）、main 2be9dda。前回：notes/judge 06:25。

## DeepSeek の単位（この1時間：fix 2回・試運転を通った 2・弾かれた 0。単位の数は 1 のまま）
### ds_scout_l2_liq_aave（fix_unit 06:41・07:01）→ fix（継続）
- ルール：送信・鍵・割り込みなし。research レーンの中継のみ。Pool・topic0 は前回確認どおり。前回の直し 1（logs_errors）・2（last_block を state に保存、CHUNK 900）は入った。3（未確認と明記）も manifest に書いてある。
- 成績（前→今）：runs 0→3、fail_streak 1→0、events_24h 0→0、earners 0→0。last_error の PermissionError は 07:02 の成功（last_ok）より前の残り。
- 新しく見えた原因（logs_errors が出たおかげ）：
  - arbitrum：`Archive requests require a personal token`（publicnode）。10分おきに 900×5 ブロック遡ると Arbitrum（約4ブロック/秒）では先頭から数百ブロック以上前になり、公開ノードが archive 扱いで拒む。
  - base：`block range exceeds limit of 1000 blocks`（07:02 の回は旧 CHUNK 2000 の版。CHUNK 900 の版でもう一度見る）。
- 直し方（DeepSeek へ）：
  1. arbitrum は「先頭から 200 ブロック以内」だけを読む（interval を 60 秒にするか、1回の窓を head-200〜head に限る）。archive エラーが出た範囲は飛ばさず、logs_errors に `archive` と分類して数える。24h 遡りは arbitrum ではやめる（取れない）。
  2. 各チェーンの「読めたブロック数／読めなかったブロック数」を出す（coverage）。coverage が 0 のチェーンの events_24h=0 は「清算なし」と書かない。
  3. 新方針（CLAUDE.md 3、07:15）：清算者ごとに tx のブロック内の位置（transactionIndex）と、そのブロックの他の LiquidationCall の数を記録する（速さ勝負かどうかの材料）。
- earners ノートの検査：この scout 由来のノートはまだ無い。

## promote：なし
条件（推定純益プラスが別々の日に5回以上・先を越され半分未満・実際の値で確認）を満たす単位は無い。

## 既存の単位（前回 06:15 → 今 07:15）
| 単位 | 判定 | 数字（前→今）と理由 |
|---|---|---|
| keeper_paper_beefy | wait（fix から変更） | scoreboard est_net 175.66→175.66、opportunities 5→5。コード（3a84aa7）は既に「試算（sim）が通った shot だけ数える」になっており、それ以後 shot は増えていない。175.66 は試算導入前の古い合計で、実額ではない（試算で 0.03ドル）。数字として使わない。 |
| liq_paper_aave | wait | arbitrum positive_open 1（23.87ドル、取れない）変わらず。arbitrum errors 140。ethereum は中継の接続失敗が最後のエラー。 |
| liq_paper_morpho | wait | Ethereum shots 22→25（24件が不良債権）、est_net_open -60→-66ドル。L2 は shot 0。 |
| liq_paper_morpho_hilif / liq_paper_euler | wait | shot 0。errors 59→59・62→73。 |
| arb_paper_soneium | fix（継続） | 機会 386→445、全て model_only。QuoterV2 で検算するまで機会に数えない。 |
| arb_paper_celo / ink / robinhood | wait（demote 候補） | 機会 1/0/0 変わらず、errors 83/108/18 変わらず。前回の条件「あと1日同じなら demote 提案」を継続。 |
| atomic_arb_arb1 | demote（提案、継続） | 444回で機会0、413。新方針で速さ勝負は除外しないが、勝敗（race）を出さず機会も0なので判断材料が無い。停止はオーナー判断。 |
| keeper_probe_equilibria | demote（提案、継続） | errors 34→38。 |
| keeper_paper_convex | wait | runs 14→16、中継の Max retries。 |
| auction_paper_comet / keeper_paper_pegkeeper / keeper_paper_aura / redeem_paper_liquity2 / liq_window_gold / liq_monitor_eth | wait | 機会0。 |

## 基盤（オーナー向け）
- research レーンの arbitrum は publicnode に回っており、少し前のブロックの getLogs を archive として拒む。scout の調査には archive 可の提供元（鍵の要らないもの）を research/arbitrum に足すのが要る。中継の設定はオーナー確認のうえで。
- メモリ空き 274MB/909MB（前回 279MB）。qd-runner-ds 18MB。サービスは全て active（qd-sync は起動中）。

## DeepSeek への指示
1. まず ds_scout_l2_liq_aave を上の 1〜3 で直す。
2. 新しい paper 単位は機会ごとに `race`（won/lost/unknown）、`detect_block`、`winner_block`、`winner_tx_index` を出す（CLAUDE.md 3、07:15 オーナー指示）。速さ勝負の市場も対象にしてよいが、割り込み（サンドイッチ・フロントラン）は禁止。
3. 前回までの指示（まねる相手を notes/earners/ に書く、実際の値で推定、model_only と verified を分ける）は継続。

### 追記 07:35（オーナー承認：research/arbitrum の archive）
- 原因は提供元が足りないことではなかった。research/arbitrum にはすでに鍵の要らない提供元が6つある（arb1.arbitrum.io、publicnode、公開ノード4つ。dRPC もその中）。publicnode の -32602「Archive requests require a personal token」はこれまで、別の提供元を試さずに呼び出し元へ返していた。
- 中継を直した（rpc_relay.py の REQUEST_SHAPE_ERR）。このエラーは「その要求だけ次の提供元へ回す」扱いにし、publicnode は止めない。テストを追加して通った。次の同期で qd-relay が自動で再起動する。
- 確認の指標：ds_scout_l2_liq_aave の logs_errors.arbitrum。前は archive エラー、後は空になっているか。DeepSeek への直し 1（Arbitrum は先頭から200ブロック以内）は、これで直れば要らない。次の判定で確かめる。
