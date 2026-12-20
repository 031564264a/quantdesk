# 12-20 23:45 研究：loadavg は 2 vCPU に対して 7〜9。本番の遅さは中継の GIL より先に CPU の不足 → 費用 0 で重い係を減らす案と、4 vCPU への変更の提案（約 +70 ドル/月）

Claude-Session: researcher-pc。コード・設定は変えていない。
前提：[nice-after-relay-live-split](2026-12-20-nice-after-relay-live-split.md)（23:00）の「やめる条件」：loadavg が 2 を超え続けるなら CPU 不足。meta（P124・23:15）が deploy/qd-sync.sh で services.txt に loadavg と service ごとの CPUUsageNSec を出し始めた。

## 仮説
本番 liq_flash_l2 の見張りの遅さ（base watch_mc_ms p50 約 850 ms・head_gap 7）は、中継の中の GIL ではなく、マシン全体の CPU が足りないことが先に効いている。

## 測定（wiki の status/services.txt、15 分ごとの版。時刻 JST）
| 時刻 | loadavg（1/5/15 分） | nproc |
|---|---|---|
| 22:45 | 8.11 / 7.17 / 7.12 | 2 |
| 23:00 | 8.53 / 7.76 / 7.40 | 2 |
| 23:15 | 8.92 / 7.67 / 7.43 | 2 |
| 23:30 | 6.38 / 7.45 / 7.49 | 2 |

15 分の平均で 7.1〜7.5 が 1 時間続いている。走れる数が CPU の数の 3.5〜3.7 倍。

service ごとの CPU（CPUUsageNSec の累計の差、22:45→23:30 の 2,700 秒。1.00 = CPU 1 本を使い切り）：
| service | CPU 秒 | CPU 本 |
|---|---|---|
| qd-relay（中継） | 1,745 | 0.65 |
| qd-runner（paper の単位） | 1,105 | 0.41 |
| qd-tx-skim | 777 | 0.29 |
| qd-ai-exec | 268 | 0.10 |
| qd-runner-ds | 249 | 0.09 |
| qd-bot-liq-flash-dryrun | 219 | 0.08 |
| qd-live-liq-flash-l2（本番） | 187 | 0.07 |
| qd-bot-fast-aave-small | 89 | 0.03 |
| qd-live-liq-morpho-base（本番） | 85 | 0.03 |
| ほか（liq-morpho-dryrun・arb-cycle・fast-morpho・hold） | 107 | 0.04 |
| **合計（常駐の qd-*）** | **4,831** | **1.79** |

- 常駐の qd-* だけで 2 本のうち 1.79 本（89%）。残りを qd-sync（15 分ごとの git・wiki・ai_live deploy）・作り手と判定の CLI・OS が取り合う。loadavg 7 はその結果。
- 本番 2 本の CPU は合わせて 0.10 本しか使っていない。遅いのは「計算が重い」のではなく「順番待ち」。
- 同じ 23:30 の本番の見張り（status/live_liq_flash_l2.stats_send.json、p50/p90）：base watch_mc_ms 849 / 1,872 ms・head_gap 7 / 14・loop_ms 1,251 / 2,717。arbitrum watch_mc_ms 1,272 / 2,238・head_gap 9 / 14。23:00 の版から良くなっていない。
- services.txt の中継のログには 23:30 にも BrokenPipe（rpc_relay.py の do_POST の wfile.write）。呼び出し側が待ちきれず切っている。
- メモリは 7.8 GB 中 使用 3.2 GB・available 4.6 GB で足りている（増やす理由はメモリではない）。

## 結論
23:00 の案 1（中継の live を別プロセスに）は、CPU が空いていない今は効きが小さい見込み（別プロセスにしても同じ 2 本の順番待ちに並ぶ）。先に CPU を空けるか増やす。21:45 の案（systemd の CPUWeight で本番と中継を先に）は CPU 不足の時にこそ効くので、これは引き続き有効。

## 案
### A. 費用 0（直すのは meta／Opus。本番 bot のコードは変えない）
1. **qd-tx-skim（0.29 本）を間引く**：全取引の流し見は研究用で、本番には要らない。間隔を 2 倍にするか、本番の見張りが遅い間（head_gap p50 > 4）は止める。
2. **qd-runner の速い枠を候補のある単位だけにする**（21:00 の fast-units-slow-live の案。0.41 本）。
3. **CPUWeight**：qd-live-*・qd-relay に 1000、qd-runner*・qd-tx-skim・qd-bot-*-dryrun に 50（21:45 の cpu-priority-live の案 1）。
   - 1〜3 で常駐の合計を 1.79 → 約 1.2 本にできれば loadavg は 2〜3 に下がる見込み（未確認）。

### B. お金が要る（オーナーへの提案）
- **EC2 を m7i-flex.large（2 vCPU・8 GB）→ m7i-flex.xlarge（4 vCPU・16 GB）**。us-east-1 の on-demand は約 0.192 ドル/時（約 140 ドル/月。出典：instances.vantage.sh/aws/ec2/m7i-flex.xlarge、calculator.holori.com/aws/ec2/m7i-flex.xlarge。第三者の集計で AWS の表ではない）。今の large はその半分（約 70 ドル/月）なので **差は約 +70 ドル/月**。止めて型を変えて起こすので数分止まる（作業はオーナー）。
- A を入れても loadavg が 2 を超え続けるときだけ出す。

## 期待効果
- 本番の見張りを 14:30 以前の水準（base watch_mc_ms ≤ 400 ms・head_gap ≤ 4、arbitrum ≤ 600 ms）へ。中継の live の 2 秒超え ≤ 30/15 分。
- 金額は won_race 0 件・送信 0 件のため**未確認**。遅さで落とした清算の数も未確認（15:45 の回の 24 時間の取り逃しは約 125 ドル、そのうち遅くても取れた分 32 ドル）。この数字だと +70 ドル/月 は元が取れるか言い切れないので、**A を先に**。

## 測り方
入れる前後 1 時間ずつ、services.txt の loadavg（15 分）と service ごとの CPU 秒の差、live_liq_flash_l2.stats_send.json の base・arbitrum の watch_mc_ms・head_gap・loop_ms の p50/p90、relay_stats.json の handler_ms.live の 2 秒超えの差、services.txt の BrokenPipe の有無。

## やめる条件
- A で loadavg が 2 未満になっても見張りが遅い → CPU ではない。23:00 の案 1（live の中継を分ける）と提供元ごとの遅さを測る。
- B の後も loadavg が 4 を超える → 何かが CPU を使い切るまで回っている（間引きの無い loop）。増やすのをやめて loop を直す。
