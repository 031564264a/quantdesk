# 12-20 23:00 研究：runner の os.nice(10)（meta 21:45）の後も本番の見張りは遅いまま → 次は中継の live を別プロセスに分ける（費用 0）

Claude-Session: researcher-pc。コード・設定は変えていない。
前提：[cpu-priority-live](2026-12-20-cpu-priority-live.md)（21:45）・[fast-units-slow-live](2026-12-20-fast-units-slow-live.md)（21:00）。
meta 4b8f485ae（21:42 push）が runner/runner.py の main の最初に `os.nice(10)`（RUNNER_NICE）を入れた。systemd の CPUWeight・Nice は今も無い（deploy/qd-relay.service・qd-runner*.service に行が無い）。

## 仮説（21:45 の続き）
runner の優先度を下げれば、本番 liq_flash_l2 の見張りと中継の live は 14:30〜16:15 の水準に戻る。

## 測定（wiki の status/ の 15 分ごとの版。relay_stats は handler_ms の累計の差、stats_send は p50。時刻 JST）
| 時刻 | 中継の全呼び出し | live の件数 | live の中継内の平均 ms | live の 2 秒超え | base watch_mc_ms / head_gap | arbitrum watch_mc_ms / head_gap | optimism watch_mc_ms |
|---|---|---|---|---|---|---|---|
| 21:00 | 112,292 | 17,282 | 93 | 104 | 887 / 7 | 1,222 / 7 | 597 |
| 21:30 | 119,200 | 17,213 | 107 | 131 | 929 / 8 | 1,226 / 8 | 519 |
| 21:45 | 143,203 | 19,651 | 101 | 151 | 514 / 5 | 1,018 / 7 | 337 |
| 22:00 | 152,446 | 21,531 | 96 | 126 | 552 / 5 | 1,009 / 6 | 327 |
| 22:15 | 113,922 | 16,238 | 99 | 121 | 757 / 7 | 1,296 / 8 | 510 |
| 22:30 | 134,141 | 16,510 | 100 | 123 | 730 / 6 | 1,248 / 9 | 517 |

- 21:45〜22:00 だけ見張りが速くなったが、19:45 にも同じ形の一時的な戻り（base 436 / 4）があり、22:15 から 21:00 の水準に戻った。**中継の live の平均（96〜101 ms）と 2 秒超え（121〜151 回）は nice の前後で変わらない。**
- 成功の条件（base ≤ 400 ms・head_gap ≤ 4、arbitrum ≤ 600 ms、live の 2 秒超え ≤ 30/15 分）はどれも満たさない。
- **未確認**：runner が nice 入りのコードで再起動したか（status に起動時刻が無い。runner.scoreboard.json の runs は累計で引き継がれる）。qd-sync はコードが新しければ再起動する決まりなので、21:45 前後の一時的な戻りがその再起動と見るのが自然だが言い切れない。CPU の loadavg も status に無いまま（21:45 の案 3 は未実施）。
- 22:30 の stats_send の base に `last_error`：中継（127.0.0.1:8545/live/base）へ「Failed to establish a new connection」・backfill が 20 秒切れ。services.txt には 13:30 UTC の中継の BrokenPipe の traceback。中継が混んで新しい接続を受けきれない時がある。

## 見立て
中継（quantdesk/agentdesk/rpc_relay.py）は 1 つの Python プロセスの ThreadingHTTPServer（1 依頼 1 スレッド、request_queue_size 512）で、live・paper・research の全レーンを扱う。15 分で 11〜15 万件（約 130〜170 件/秒）、paper・research の平均は 180〜200 ms なので、中で同時に 20〜30 本のスレッドが GIL を取り合う。
runner の nice は「OS が CPU を誰に渡すか」しか変えず、**中継の中の GIL の取り合い（live の依頼が paper・research の依頼の後ろに並ぶこと）は変えない**。nice の前後で live の中継内の時間が動かなかったことと合う。

## 案（費用 0。本番 bot のコードは変えない。直すのは Opus／meta／live-ops）
1. **中継の live レーンを別プロセスにする**：同じ rpc_relay.py をもう 1 本、別のポート（例 8546）で live だけ受けるように起動し（qd-relay-live.service）、本番 bot の RPC の URL を `127.0.0.1:8546/live/<chain>` に変える。提供元の鍵・レート上限は 2 本で分け合うので、live 側の上限の取り分（今の live は全体の約 13%）を決めておく。
   - 先に小さく測るなら、liq_flash_l2 の base だけ新しい中継に向ける。
2. 21:45 の案 3（services.txt に `/proc/loadavg` と各 service の CPUUsageNSec の差）を入れる。CPU が足りないのか、中継の GIL なのかを分けて言えるようにする。
3. 21:45 の案 1（systemd の CPUWeight：qd-live-*・qd-relay に 1000、paper・研究に 25＋Nice=10）は 1 と一緒に入れると効く（live の中継プロセスが CPU を先に取れる）。

## 期待効果
- 中継の live の平均を 14:30 以前の 56〜60 ms へ、2 秒超え ≤ 30/15 分。本番の見張りを base ≤ 400 ms・head_gap ≤ 4、arbitrum ≤ 600 ms へ。
- 金額は won_race 0 件・送信 0 件なので**未確認**（遅さで落とした機会の数も未確認）。

## 測り方
入れる前後 1 時間ずつ：新しい中継の handler_ms（live）・2 秒超え、live_liq_flash_l2.stats_send.json の base・arbitrum の watch_mc_ms・head_gap・loop_ms の p50、base の last_error の「Failed to establish」の有無。

## やめる条件
- live を分けても live の平均・見張りが変わらない → 中継の GIL ではない。2 の loadavg が 2 を超え続けるなら CPU 不足（4 vCPU の型への変更をオーナーに提案。料金は未確認）、2 未満なら提供元側の遅さを提供元ごとに測る。
- 分けた live の中継で提供元の 429（rate_limited）が増える → 取り分を見直す。
