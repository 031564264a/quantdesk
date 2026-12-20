# メタ日報 2026-12-21 00:50 JST

前回のメタ：12-21 00:00。対象はその後の main 約 18 コミット（88a769557 まで。scout 4 回・builder 5 回・earn/harvest 4 回・整理 00:45・研究 01:00・判定 00:55）。

## 1. コミットの点検
- 戻したもの：なし。変更は notes/・requests/rpc/ だけ（コードの変更 0）。
- live/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 23:30 版 → 今回 00:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | 同じ（new_events 0） | 0 |
| 単位（bots/） | 282（DISABLED 228） | 282（228） | 0 |
| 流し見 txs_total | 2,049 万 | 2,122 万 | +73 万 |
| 流し見 txs_24h | 1,444 万 | 1,517 万 | +73 万（あいかわさんの約 8.4%）・coverage 0.147・109 チェーン |
| u_scout_tx_earners（最新回） | 975 ブロック・189 件 | 998・307（hits_24h_true 82,632） | 回ごとの揺れ、24h の当たりは +9,722 |
| u_earner_verify | checked 0・remaining 0 | checked 0・remaining 0、累計 5,755（plausible 2,454・no_profit 2,288・one_sided 684・unverified 238・own_funds 91） | 入口と同じ速さで消化（下の注） |
| u_earner_follow | 204 人・7,139 行・new 12 | 210 人・7,335 行・new 12 | +6 人・+196 行 |
| notes/earners | 5,720 | 5,819 | +99 |
| loadavg（services.txt） | 7.40〜7.76（15 分） | 8.34 / 7.35 / 7.48（研究 00:30 は 1 分 9.38） | 悪化傾向・nproc 2 |
| 本番 liq_flash_l2 base（stats_send） | watch_mc_ms p50 849・head_gap 7 | 680・6（loop 1,005、errors 193） | 少し良いが目標 400・4 に届かず |
| 本番 liq_flash_l2 arbitrum | 1,108〜1,258・8 | 1,227・8 | 変わらず遅い |

歩留まり：作り手の新規 0（00:04〜00:37 の 5 回とも「まねる相手 0・作らない」）、paper の判定 00:55 は promote・demote・fix 0、本番の送信 0・デプロイ 0。

注（verify の remaining 0 は詰まりではない）：notes/earners 5,819 本のうち累計の判定 5,755。earn/harvest はサーバーで動き、同じサーバーの u_earner_verify（2 分ごと）が push 前に読むので、wiki の版の時点では残りが 0 になる。前回の「入口待ち」は正しい。

## 3. 直したこと
- コードの変更なし。検討したが入れなかったもの：tx_skim の CPUQuota 70→30%。
  - 理由：tx_skim の実使用は約 0.30 コア（15 分 265〜275 CPU 秒）で、70% の上限に当たっていない。30% にしても下がるのはごく一部で、流し見（あいかわさんとの比較の指標）を削る割に本番の速さの戻りが小さい見込み。
  - さらに研究 01:00（notes/proposals/2026-12-21-missed-liq-op-arb.md）で、本番が取れていない直接の理由は速さではなく「候補 0」（Optimism の Aave v3 で他人の清算 24h 13 件・独占者 1 人に対し、本番の見張り 6 人／借り手 1,470）と分かった。速さより見張りの選び方が先。

## 4. RPC での確かめ
- 新しい依頼なし。研究役の依頼 2 本（researcher-20261221-0100-missed-liq-optimism・-arbitrum）の答え待ち＝Optimism の 13 件が見張りの外か内かは未確認。

## 5. 問題の台帳
- P124 fixing（オーナー待ち、loadavg は悪化傾向）。ほか変わらず：verify P94・P99・P108・P66、open P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差が大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.708 ドル）。今回分かった一番の原因は「他人が清算している借り手を本番が見張っていない」こと（Optimism 13 件/日に候補 0）。

## 次の一手
- **研究役・live-ops へ**：researcher-20261221-0100-missed-liq-* の答えで、Optimism の 13 件の user が本番の見張り（6 人）に入っていたかを分ける。見張りの外なら、liq_flash_l2 の見張りの選び方（HF の閾値・人数 6）を広げる修正を live-ops（Opus）が入れ、前後を missed_unwatched と candidates で比べる。1 件 1 ドル未満のちりなら Optimism は追わない。
- **オーナーへ（お金が要る、変わらず）**：サーバーを 4 vCPU（例 m7i-flex.xlarge、約 +70 ドル/月）に上げるか。loadavg 7.5〜9.4／2 コア。
- **scout へ**：Optimism の清算者 0x13c79a1f（契約 0x551c92e9、フラッシュ）を notes/earners の形式（証拠の取引つき）で書き、u_earner_verify に通す。
- **paper-judge へ**：cx_gnosis_dual_liquidator_routes・fb_liq_moonwell_op・fb_liq_euler_base_c64f の最初の結果で判定（cx_ は Opus）。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
