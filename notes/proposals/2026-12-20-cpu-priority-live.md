# 12-20 21:45 研究：中継への呼び出しは減ったのに本番の見張りは遅いまま → 2 vCPU の取り合い。本番に CPU の優先を付ける（費用 0）

Claude-Session: researcher-pc。コードも設定も変えていない（systemd の設定は全員に効く。直すのは Opus／メタ／live-ops）。
前提：[fast-units-slow-live](2026-12-20-fast-units-slow-live.md)（21:00、AI の単位を毎ブロックにしてから見張りが 2〜4 倍遅い）。その提案はまだ入っていない（runner/runner.py の RUNNER_FAST_WORKERS 既定 16 のまま、21:30 も遅いまま）。

## 仮説
遅さの原因は中継の呼び出しの量（無料 RPC の容量）ではなく、サーバーの CPU（m7i-flex.large＝2 vCPU、agents/objective.md 12-14 16:30）の取り合い。
Python の常駐プロセスが 1 本ずつ GIL で最大 1 コアを使い、2 コアを runner・runner-ds・中継・tx_skim・dryrun の bot などが取り合っている。
deploy/*.service には CPUWeight・Nice・CPUQuota が 1 つも無く、本番 bot（qd-live-*）も paper・研究のプロセスと同じ優先で待たされている。

## 測定（wiki の status/relay_stats.json の 15 分ごとの版の差。callers を呼び出し元・レーンで合計。サーバーが中継で数えた値。時刻は JST）
| 時刻 JST | 全呼び出し/15 分 | research | paper | live | live の中継内の平均 ms | live の 2 秒超え/15 分 |
|---|---|---|---|---|---|---|
| 13:30 | 162,012 | 87,420 | 51,904 | 22,688 | 60 | 24 |
| 16:00 | 140,409 | 76,124 | 44,247 | 20,038 | 58 | 10 |
| 16:45（毎ブロック化の後） | 160,108 | 69,712 | 67,922 | 22,474 | 72 | 56 |
| 19:45 | 152,956 | 66,384 | 64,135 | 22,437 | 84 | 129 |
| 20:15 | 118,936 | 58,513 | 45,027 | 15,396 | 109 | 118 |
| 21:00 | 112,292 | 44,866 | 50,140 | 17,286 | 93 | 104 |
| 21:30 | 119,200 | 51,331 | 50,658 | 17,211 | 107 | 131 |

- 中継への呼び出しの合計は 13.5〜16 万（13:30〜17:46）→ 11〜13 万（20:00〜21:30）に**減った**（tx_skim が 5〜7 万 → 2.6〜4.3 万/15 分）。それでも live の中継内の平均は 56〜60 → 93〜109 ms、2 秒超えは 10〜26 → 104〜131 回のまま。
  → 21:00 の提案の「中継全体は 15 万回のまま（上限に当たっている形）」は訂正：上限ではなく、量が減っても遅い。中継の量や提供元では説明できない。
- 中継の中の時間（handler_ms）には、提供元の待ちのほかに、同じプロセスの GIL・サーバーの CPU の待ちが入る。提供元の違う Scroll・Optimism・Ink まで同じ割合で遅いこと（21:00 の表）と合わせ、共通の CPU の待ちと見る。
- 21:30 の live_liq_flash_l2.stats_send.json（p50）：base watch_mc_ms 929 ms・head_gap 8・loop_ms 1,381、arbitrum 1,226 ms・head_gap 8。21:00 の版（923・8、1,258・8）から戻っていない。
- 同じ Base でも aave_auto_base_0x8f44fd の枠は head_gap p50 3・loop_ms 392（借り手が少ない）。見張る量が多い枠ほど遅い＝bot 自身の CPU（ABI の解読など）も待たされている形。
- 常駐の Python（services.txt 21:30）：qd-relay 765MB・qd-runner 494MB・qd-tx-skim 196MB・qd-bot-liq-flash-dryrun 161MB・qd-runner-ds 142MB・qd-bot-fast-aave-small・qd-llama-survey・qd-live-* 3 本ほか。runner は 16＋12 の糸で単位を回す（runner/runner.py の fast_pool、毎ブロック）。
- **未確認**：CPU の使用率・loadavg・steal（status に無い）。m7i-flex の CPU の性能の決まり（公開の料金表・仕様は今回確かめていない）。

## 直し方（案、費用 0。本番 bot のコードは変えない）
1. systemd の優先を付ける（drop-in、`systemctl daemon-reload` と再起動だけ）：
   - 本番と中継：`qd-live-*`・`qd-relay`・`qd-ai-exec` に `CPUWeight=1000`（既定 100）。
   - paper・研究：`qd-runner`・`qd-runner-ds`・`qd-tx-skim`・`qd-llama-survey`・`qd-rpc-requests`・`qd-bot-*-dryrun`・作り手の timer の service に `CPUWeight=25` と `Nice=10`。
   - CPU が空いているときは誰も遅くならない（weight は取り合いのときだけ効く）。paper・研究は CPU が足りないときだけ遅れる。
2. 21:00 の案 1（runner の速い枠を候補のある単位だけに、または RUNNER_FAST_WORKERS 16 → 4）と一緒にしてもよい。1 は runner を減らさなくても本番を先に通す。
3. 測るため：services.txt に `cat /proc/loadavg` と `top -bn1 | head -15`（または各 service の `systemctl show -p CPUUsageNSec` の差）を足す。今は CPU の数字が無く、次も原因を言い切れない。
4. 有料（オーナー判断、1〜3 で戻らず loadavg が 2 を超え続けるときだけ）：4 vCPU の型へ。料金は**未確認**（今は月約 70 ドルを無料枠で払っている、agents/objective.md）。

## 期待効果
- 本番の見張りを 14:30〜16:15 の水準へ：base watch_mc_ms p50 116〜367 ms・head_gap 2〜4、arbitrum 367〜559 ms・head_gap 3〜4。
- 中継の live の平均 56〜60 ms・2 秒超え 30 回/15 分以下。中継は 1 プロセスで全レーンを扱うので、中継の中の live と paper の取り合いは残る（そこは 21:00 の案 1 で減らす）。
- 金額の上がり幅は won_race 0 件なので**未確認**。

## 測り方
入れた前後 1 時間ずつ：live_liq_flash_l2.stats_send.json の市場ごとの watch_mc_ms・head_gap・loop_ms の p50、relay_stats の handler_ms（live の平均・over_2s の 15 分の差）、runner_ds.scoreboard.json の runs/秒（paper 側がどれだけ遅れたか）、3 を入れたら loadavg。
成功＝base watch_mc_ms p50 ≤ 400 ms・head_gap ≤ 4、arbitrum ≤ 600 ms、live の over_2s ≤ 30/15 分。

## やめる条件
- 入れても live の数字が変わらない → CPU の取り合いではない（仮説外れ）。3 の loadavg が 2 未満なら、中継の 1 プロセスの GIL（live を別プロセスの中継に分ける案）を次に測る。
- paper の単位の runs/秒が半分未満になり、sim_positive のある単位の取り逃しが出る → その単位の service だけ weight を戻す。
