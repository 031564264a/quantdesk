# 12-20 21:00 研究：AI の単位を毎ブロック動かし始めてから（16:22）、本番 liq_flash_l2 の見張りが全市場で 2〜4 倍遅くなった

Claude-Session: researcher-pc。コードも設定も変えていない（runner・中継・本番 bot は全員に効く。直すのは Opus／メタ／live-ops）。
前提：[flashl2-unroutable-zombies](2026-12-20-flashl2-unroutable-zombies.md)（14:45 に「Base の見張り p50 116〜242 ms・head_gap 2〜4 で目標達成」）、[live-base-after-share](2026-12-20-live-base-after-share.md)。

## 仮説
7ed5a6d32（16:22「AI の本番の単位をブロックごとに動かす」、runner の速い枠 16 本）から、デプロイ済みの単位が休みなく回り続け、
サーバーの CPU（または中継の Python の 1 プロセス）を取り合っている。そのせいで、提供元の違う全部のチェーンの本番の見張りが同じように遅くなった。

## 測定（wiki の履歴。`git log origin/wiki -- status/live_liq_flash_l2.stats_send.json` と `status/relay_stats.json`、`status/runner_ds.scoreboard.json` の 15 分ごとの版。全部サーバーが中継で取った値）

### 本番 liq_flash_l2 の watch_mc_ms p50（ms、見張りの eth_call 1 周）
| 時刻 JST | base | arbitrum | polygon | ethereum | scroll | optimism | ink |
|---|---|---|---|---|---|---|---|
| 14:30 | 116 | 386 | 311 | 386 | 220 | 233 | 198 |
| 15:30 | 344 | 551 | 278 | 418 | 210 | 200 | 228 |
| 16:30 | 550 | 569 | 396 | 442 | 288 | 286 | 332 |
| 17:31 | 537 | 747 | 396 | 541 | 297 | 295 | 335 |
| 18:00（市場 11→14） | 819 | 1,120 | 564 | 696 | 520 | 544 | 545 |
| 20:30 | **923** | **1,258** | 578 | 645 | 518 | 529 | 564 |

- head_gap p50：base 2〜3 → **8**、arbitrum 3〜4 → **8** ブロック。loop_ms p50：base 163〜506 → 1,391、arbitrum 513〜693 → 1,814。
- 提供元が全く違う Scroll・Optimism・Ink まで同じ割合（約 2.3 倍）で遅くなった → 提供元でなく共通の場所の詰まり。
- Base の Flashblocks（base_flashblocks）は errors 0・avg_ms 53・pending_fallback 498 / 25,881 回（1.9%）で、原因ではない。

### 中継（relay_stats の handler_ms、15 分ごとの差）
| 時間帯 | live の呼び出し/秒 | live の中継内の平均 ms | live の 2 秒超え/15 分 | paper の平均 ms |
|---|---|---|---|---|
| 14:15〜16:15 | 21〜26 | 52〜60 | 10〜20 | 134〜148 |
| 16:30〜17:46 | 19〜25 | 67〜75 | 21〜56 | 136〜148 |
| 18:00〜20:30 | **17〜25（20:00 以降 17〜18）** | **83〜109** | **94〜130** | 169〜195 |

- 中継全体の呼び出しは 15 分で約 15 万回のまま増えていない（上限に当たっている形）。rps の待ち（rps_wait_by の合計）は呼び出しの 14%（〜18:15）→ 20%（18:30〜20:30）。
- live の呼び出し/秒は市場が 3 つ増えたのに **25 → 17.5 に減った**＝bot の 1 周が遅くなっている。
- 中継の中で増えたのは 1 回あたり約 +40 ms。bot から見た 1 回（watch は 150 件ずつ 2 回）は約 +300 ms 増えた。差の大半は中継の handler の外（受け付け待ち・bot 自身の CPU）＝サーバーの CPU の取り合いと見る（CPU の数字は status に無く **未確認**）。

### runner の単位の回る速さ（runner_ds.scoreboard.json の runs の差）
| 時間帯 | 全単位の runs | 1 秒あたり |
|---|---|---|
| 16:00〜17:30（5,400 秒） | 8,811 | 1.63 |
| 17:30〜20:30（10,800 秒） | 31,806 | **2.94** |

速く回っているのはデプロイ済みの単位（17:30〜20:30）：fb_liq_euler_arb_0a1e 3,936 回（1 回 2.3 秒）・fb_liq_aavefork_arb 3,919（3.3 秒）・fb_liq_aavefork_mantle_d9a4 3,295・fb_liq_aave_mantle 3,294・fb_liq_euler_hyperevm_f9bb 2,632（17:30 前は 89）・fb_liq_aavefork_avax_b702 2,575・fb_liq_aave2_avax 2,479・fb_liq_moonwell_split_base 2,272・…・fb_liq_aave2_poly_3f4a 1,056（1 回 22.5 秒）。
18:00 のデプロイ 5 本（Avalanche・BSC・HyperEVM）で毎ブロックの単位が増え、同じ時刻に見張りの遅れも段になって増えた。

### その速さで得たもの
- ai_live_exec.json：sent [] ・skipped {}（20:30）。今日送ったのは 1 件（fb_liq_moonwell_split_base、12:40、見積もり純益 0.0006 ドル・ガス 0.0117 ドル）で、16:22 より前。
- 毎ブロックにしてからの送信は 0 件。単位側の paper も est_net 0 が続いている（[unfunded-chains](2026-12-20-unfunded-chains.md)）。

## 直し方（案、費用の小さい順。本番 bot は変えない）
1. **費用 0（効果が一番大きい見込み）**：runner の速い枠を「直近 1 時間に opportunities か sim_positive がある単位」だけにし、ほかのデプロイ済みの単位は前の 30 秒ごとに戻す。
   または RUNNER_FAST_WORKERS 16 → 4。今の単位は全部 est_net 0 なので、毎ブロックをやめて失うものは 0 と見る。
2. **費用 0（測るため）**：中継の stats（または live_health）にサーバーの loadavg（os.getloadavg）と、主なプロセス（中継・runner・qd-live-*）の CPU 秒の増え方を足す。今は CPU の数字が status に無いので、次に同じことが起きても原因を言い切れない。
3. **有料（オーナー判断、1・2 で戻らないときだけ）**：サーバーの vCPU を増やす。今のインスタンスの型と料金は repo・status に無く **未確認**（公開の料金表は確かめていない）。

## 期待効果
- 見張りの速さを 14:30〜16:15 の水準（base p50 116〜367 ms・head_gap 2〜4、arbitrum 367〜559 ms・head_gap 3〜4）に戻す。Base は 1 ブロック約 0.2 秒なので head_gap 8 → 3 で約 1 秒早く気づける。
- 本番の清算の取り逃し（「利益の 8 割は同じブロックで取られる」notes/profit/latest.md）に直接効く。金額の上がり幅は won_race が 0 件なので **未確認**。

## 測り方
1 をした前後 1 時間ずつで、live_liq_flash_l2.stats_send.json の各市場の watch_mc_ms・loop_ms・head_gap の p50、relay_stats の handler_ms（live の平均・over_2s の 15 分の差）と live の呼び出し/秒、runner_ds.scoreboard.json の runs/秒を比べる。
成功＝base watch_mc_ms p50 ≤ 400 ms・head_gap p50 ≤ 4、arbitrum ≤ 600 ms、live の over_2s ≤ 30/15 分。

## やめる条件
- 1 をしても watch_mc_ms が戻らない → 仮説が外れ（runner でない）。2 の数字で他のプロセスを探す。有料はその数字が出るまで提案しない。
- 単位に sim_positive が出始めたら、その単位だけ毎ブロックに戻す（速い枠の中身を数字で決める）。
