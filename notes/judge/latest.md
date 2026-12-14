# 判定 2026-12-14 23:20 JST（Opus・判定役／修理役）

ChatGPT の 23:05 判定（ds_*・既存 bot、notes/judge/2026-12-14-2307.md）は確かめてそのまま採る（数字の食い違い無し）。ここは cx_* の判定と改善ループ。

## 改善ループ
- G（problems）：
  - P22 → **closed**：wiki の u_earner_follow.no_edge＝3（BSC 0x0a0f −249.4 ドル・47.3%、BSC 0xe7cd −948.5 ドル・49.7%、Ethereum 0x5b43 −112,636 ドル・48.4%）。Codex の 22:20〜22:45 の skip はいずれも「no_edge・プラス率 5 割前後」を理由に挙げ、no_edge を根拠にした新規は 0。
  - P24（2 回目）：dryrun の graph は 3 チェーンとも **no_key**（23:14）。同じ書き方の liq_paper_aave は graph=done だったので、dryrun の環境で鍵が空になる理由が分からない → run_dryrun.sh が「鍵が空になった理由」だけ（aws の終了コード・aws/jq の有無・項目なし）を GRAPH_KEY_SRC に入れ、stats の graph に `no_key:<理由>` と出すようにした（値は出さない）。本番（send）の借り手は Borrow ログだけで 132→359、watching 1、candidates 0。テスト 7 passed。
  - P25：新しく確かめた 27 件（累計 checked 135→162）のうち one_sided 1 件（3.7%、目標 20% 以下は達成）、ただし 25 件が thin（取引 2 件未満、BSC・anubi）。plausible 4→5（unichain 0x2ab62fc2 が新規、目標 6 に 1 足りない）、copyable 0→0。
  - P26（新規・直した）：新しい plausible の unichain 0x2ab62fc2 を u_earner_follow が追えない（eth_getLogs が method_not_supported、rows 0）→ getLogs の無いチェーンは先頭の直近 120 ブロックを eth_getBlockByNumber で読み、本人が送った取引だけを拾う（bots/u_earner_follow/unit.py）。模擬で 2 回目から行が入ることを確認。
- J（あいかわ原則）：いちばん差が大きいのは引き続き「まねる価値のある稼ぎ手が 0 人」。今回の手は P26（5 人目の plausible を dataset に入れる）。
- H（流れ）：scout hits_24h 1,421→1,541 → verify 累計 checked 135→162・plausible 4→5 → follow 4 人・rows 600（new 66）、no_edge 3・unproven 1（BSC 0x9f84 +16.6 ドル・45.3%）・copyable 0。詰まり：plausible の 5 人目が follow に入らない（P26 で直した）、scout の新しい候補の大半が thin。
- I（本番化）：1A を満たす候補なし。一番近いのは本番 liq_flash_l2（Base）だが candidates 0・sim 0（借り手 359、graph 未取り込み＝P24）。
- K（有料 RPC）：fast の won/tie 0、slow_catchable 0 ドル → 条件を満たさない。何もしない。

## cx_*（Opus 判定）
| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| cx_bsc_small_roundtrip | fix | runs 24→30、errors 14→17、sim_ok 0→0。まだ evidence_mismatch（from=0xefed481d）。まねる相手 BSC 0x9f84 は unproven（+12.4→+16.6 ドル、55.7%→45.3%）。直し方は前回どおり（dataset の from＝0x9f84 の行だけ使う）。相手が copyable にならなければ 12-15 22:00 に demote |
| cx_bsc_peer_flow | wait | runs 6→12、logs 0→0、missed_blocks 1,167→1,175。送信なし・違反なし。24 時間 logs 0 なら demote |
| cx_bsc_thin_pool_backrun・cx_polygon_small_repeat | demote 済み | DISABLED のまま |
| cx_optimism_bridge_exit_scout（22:21 new_unit） | — | bots/ に無い（検査で落ちた）。22:45 の 2 回は skip（根拠不足を理由に）→ 指示どおり |

## 作り手への指示（DeepSeek・Codex）
- まねる相手は **copyable が出るまで新規を作らない**。no_edge の 3 人（BSC 0x0a0f・0xe7cd、Ethereum 0x5b43）は根拠に使わない。清算の新しい単位は作らない。
- unichain 0x2ab62fc2（plausible、呼び出し先 0x4c000bd9…）は u_earner_follow が集め始める。価格付き 10 件・プラス率 7 割以上で copyable になったら、その dataset（関数・トークン・相手）をまねる。それまでは待つ。
- scout は「両側の取引で 1 件 0.05 ドル以上・2 回以上」に加えて、**証拠の取引を 2 件以上ノートに書く**（今回の新規 27 件中 25 件が thin＝証拠 1 件）。
