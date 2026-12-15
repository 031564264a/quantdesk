# 判定 2026-12-16 04:20 JST（Opus・改善ループ）

**promote 0・demote 0・本番候補 0。** ChatGPT の 04:05 判定（ds_ 8 単位 fix・既存 bot）は数字を確かめ、そのまま採用（ds_ の成績表の欠けはそのとおり）。

## 直したこと（コード 2 件）
- **P50 liq_morpho_base（4 回目・手を変えた）**：候補 6,847・sim_ok 0。失敗の最多は自作契約の SwapShort（0xba0e3cc3、seize 23,394・shares 4,088）＝換金が返済に足りない。他人の清算を見るたびに receipt から換金に使ったプールと量を写し、自分のルート候補に入っているかを数える（copy_route：copied・copied_pools_ours／missing・copied_routes）。テスト 8 passed。試し打ちは次の同期で自動、本番はオーナーの再起動。
- **P57（新）cx_scroll_liquidator_mirror**：Codex の builder は新規しか作れず、judge の直し指示が届かない（errors 9→13、同じ「address 無し filter」）。Opus が直接 filter に Aave v3 Scroll Pool（0x11fcfe75…）を入れた。
- **P56**：blocks 約 111→225／時、liqs_seen 3→8、sim_cut 181。良くなったが Base の約 1,800／時に遠い → fixing のまま。

## 漏斗（03:20→04:20）
scout hits_24h 4,636→4,683 ／ verify 最新回 30 件：plausible 1・thin 10・unverified 13 ／ follow 追跡 190→203、rows 5,555→6,033、copyable 2→4（sonic-0x63b7028a 30 件 +15.42 ドル 73%、optimism-0x3326bd37 12 件 +42.32 ドル 75%、bsc-0xb5a0ff46 18 件 +0.16 ドル、hemi-0xe54d5ed3＝overstated）。u_liq_missed の遅くても取れた分 24h 15.3 ドル（Morpho Base 15.2）。

## cx_（Opus が判定）
| 単位 | 判定 | 前→今 |
|---|---|---|
| cx_scroll_liquidator_mirror | fix | runs 16→28、errors 9→13。Opus が修正済み、次の回で errors が増えないこと |
| cx_ink_liquidator_mirror | fix | runs 56→68、errors 9→11。エラーが「'str' object has no attribute 'get'」に変わった（次の回 Opus が直す） |
| cx_eth_liquidator_unwind | fix | runs 14→20、errors 7→11。最新は no_verified_direct_unwind_in_window |
| cx_arbitrum_liquidator_mirror | wait | runs 28→34、errors 3→3、機会 0 |
| cx_unichain_own_call | fix | runs 114→120、errors 60→60（新しいエラーなし）、機会 42・positive 0 |
| その他の cx_（16 本、12-15 10:22 作成） | wait | 機会 0・positive 0。**12-16 10:22 で 24 時間**：そのとき機会 0 なら demote |

## 作り手への指示（まねる相手）
- DeepSeek・Codex：新しく copyable の **optimism-0x3326bd37**（価格付き 12 件・+42.32 ドル・プラス 75%、関数 0xff693db0、相手 0x1fb3cf6e…）をまねる単位を 1 本。既存の optimism 単位と呼び出し先が重ならないこと。証拠の取引を manifest に書く。
- cx_ の既存単位の直しは Opus が行う（builder に直す型が無い、P57）。

## 本番（1A に一番近い候補）
liq_morpho_base：まねる相手と取り残し 15.2 ドル/日はあるが sim_ok 0（換金不足）。足りないもの：換金ルート。有料 RPC は条件（遅さが原因）を満たさないので提案しない。
