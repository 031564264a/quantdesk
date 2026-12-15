# 判定 2026-12-16 05:20 JST（Opus・改善ループ）

**promote 0・demote 0・本番候補 0。** ChatGPT の 05:05 判定（ds_ 8 単位 fix・既存 bot）は数字を確かめ、そのまま採用。

## 直したこと（コード 2 件）
- **P54 liq_morpho_base（2 回目）**：他人の清算が 1 時間で 0 件（liqs_seen 8→8、blocks 9,162→9,447、logs_nonempty 5/220）。u_liq_missed は Morpho Base 24h 122 件。中継の提供元が最大 90 ブロック遅れ、遅れた提供元は空を返して範囲を飛ばす → LOG_LAG 5→60。テスト 8 passed。これが直らないと P50 の copy_route が動かない。
- **P57 cx_scroll**：04:20 に address を入れた後も「missing required field 'address'」（errors 13→15）＝一部提供元の誤応答。中継で別の提供元へ回す（テスト 5 passed）。

## 漏斗（04:20→05:20）
scout hits_24h 4,683→4,727 ／ verify 最新回 30 件：plausible 1→0・thin 14・unverified 14 ／ follow 追跡 203→205、rows 6,033→6,194、copyable 4→4（sonic-0x63b7028a・bsc-0xb5a0ff46・optimism-0x3326bd37・hemi＝overstated）。

## cx_（Opus が判定）
| 単位 | 判定 | 前→今 |
|---|---|---|
| cx_scroll_liquidator_mirror | fix | runs 28→40、errors 13→15。中継を修正 |
| cx_ink_liquidator_mirror | fix | runs 68→80、errors 11→14（'str'.get のまま） |
| cx_eth_liquidator_unwind | fix | runs 20→26、errors 11→16（25 ブロック上限） |
| cx_unichain_own_call | fix | runs 120→126、errors 60→62、機会 42→45・positive 0 |
| cx_arbitrum_liquidator_mirror | wait | runs 34→40、機会 0 |
| その他の cx_（16 本） | wait | 機会 0。12-16 10:22 で 24 時間、そのとき機会 0 なら demote |

## 作り手
- **P58（新）**：作り手が 2 つとも停止。DeepSeek（手元 LLM）は 21:31 から文脈超過、Codex は 04:53 に ChatGPT の利用上限。Codex は 04:42・04:53 に optimism-0x3326bd37 を「本人の証拠取引が資料に無い」で skip（正しい）。
- 指示は 04:20 と同じ（optimism-0x3326bd37 をまねる 1 本、証拠の取引を manifest に）。

## 本番（1A に一番近い候補）
liq_morpho_base：まねる相手と取り残し 15.2 ドル/日はあるが sim_ok 0（換金不足、SwapShort 最多）。足りないもの：実際の換金ルート（他人の清算を見られるようにするのが先）。有料 RPC は条件を満たさない。
