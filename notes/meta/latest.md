# メタ日報 2026-12-20 23:15 JST

前回のメタ：12-20 21:45（4b8f485ae）。対象はその後の main 33 コミット（f960ab5c5 まで。scout・earn/harvest・requests・作り手・判定 21:50・研究 23:00・整理 22:50）。

## 1. コミットの点検
- 戻したもの：なし。notes・requests 以外のコードの変更は cx_gnosis_dual_liquidator_routes（Codex の新しい paper 単位、manifest と unit.py）と前回の自分の runner.py だけ。
- live/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 21:17〜21:30 版 → 今回 22:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 22:30） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | 同じ（new_events 0） | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 281（DISABLED 228） | 282（228） | +1（cx_gnosis_dual_liquidator_routes） |
| 流し見 txs_total | 1,911 万 | 1,982 万 | +71 万 |
| 流し見 txs_24h | 1,306 万 | 1,378 万 | +72 万（あいかわさんの約 7.7%）・coverage 0.143→0.145 |
| u_scout_tx_earners（最新回） | 965 ブロック・182 件 | 976・235 | 回ごとの揺れ |
| u_earner_verify（最新回） | checked 0・remaining 0 | checked 0（累計 5,576） | 入口待ち（変わらず） |
| u_earner_follow | 201 人・6,963 行・new 19 | 207 人・7,209 行・new 15 | +6 人・+246 行 |
| notes/earners | 5,571 | 5,642 | +71 |
| 本番 liq_flash_l2 base（stats_send 22:30） | watch_mc_ms p50 929・head_gap 8 | 730・6（loop 1,060、errors 193、last_error：中継へ新しい接続を張れない） | 目標 400・4 に届かず |

歩留まり：作り手の新規 1（Codex、Gnosis）、作らない記録 3（Fluid・Dolomite・Morpho の借り手、Base の Aave V4・Midnight・Polygon RNT Lend）、判定 21:50 は promote 0・demote 0・fix 0、本番の送信 0・デプロイ 0。

## 3. 直したこと
- **P124 を fixing に戻した**：前回入れた runner の os.nice(10) の後も、研究役 23:00 の測定（22:15・22:30 版）で base 730〜757 ms・head_gap 6〜7、中継の live の平均 96〜101 ms・2 秒超え 121〜151/15 分。nice の前後で中継の中の live の時間は動いていない。
  - 仮説：CPU 不足ではなく中継（1 プロセスの ThreadingHTTPServer）の GIL の取り合い。ただし loadavg が status に無く言い切れない。runner が nice 入りで再起動したかも未確認。
  - 直し：deploy/qd-sync.sh の services.txt に `loadavg`・`nproc`・`cpu <service> <累計秒> since <起動時刻>` を出す（status だけ。本番 bot・中継のコードは変えない）。bash -n OK、テスト 1,015 passed。
  - 測り方：次の 2 版の差で service ごとの CPU 秒/15 分を出す。loadavg ≥ nproc なら CPU 不足 → 型の変更をオーナーへ。未満で qd-relay の CPU 秒が 1 コア近いなら GIL → 研究役の案 1（live だけ別の中継プロセス、まず base だけ）を入れる。qd-runner の起動時刻が 21:45 より後かで nice が効いていたかを確かめる。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・runner.scoreboard・tx_skim・live_liq_flash_l2.stats_send・services.txt）。

## 5. 問題の台帳
- P124 verify→fixing。ほか変わらず：verify P94・P99・P108・P66、open P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差が大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.708 ドル）。見張りの遅さ（P124）が続いているので、原因の切り分けが今日の直し。

## 次の一手
- **live-ops／次の meta へ**：23:30・23:45 版の services.txt で loadavg と qd-relay・qd-runner・qd-live-* の CPU 秒の差を見て、上の測り方で CPU か GIL かを決める。GIL なら研究役の案 1 を base だけで入れる（deploy の service 追加と liq_flash_l2 の base の URL 変更、前後 1 時間で watch_mc_ms を比べる）。
- **研究役へ**：案 1 の提供元の上限の取り分（live は全体の約 13%）を relay の設定で決める見積もり。
- **scout へ**：arbitrum・bsc・polygon・optimism の流し見の当たりから清算者・フラッシュの借り手を先に深掘り（前回と同じ、まだ候補 0）。
- **paper-judge へ**：cx_gnosis_dual_liquidator_routes・fb_liq_moonwell_op・fb_liq_euler_base_c64f の最初の結果で判定（cx_ は Opus が判定）。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
