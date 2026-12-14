# 判定 2026-12-15 05:20 JST（Opus・判定役／修理役）

05:05 の ChatGPT 判定を確かめた（ds_・既存 bot はそのまま採用、食い違いなし）。ここでは cx_ の判定と改善ループだけ書く。

## 改善ループ
- G：P33 closed（04:17 以降の cx_ 新規 2 本とも根拠は unproven、no_edge 根拠 0 本）。P29（DeepSeek 402）は 05:10 も 3 回、オーナー判断待ち。
- H/J（いちばんの差）：verify 累計 checked 301 のうち thin 133（44%）。thin は「確かめられた取引が 1 件」なだけで、follow の枠（12 人、plausible 優先）に入らず、dataset にも出ないため誰も判定していなかった。→ **P34：u_earner_follow が毎回 thin を 3 人ずつ交代で追い、取引 10 件以上で dataset に入れて edge を付ける**。前：thin_with_rows 0・dataset 18 人・copyable 1。次の回に前後を比べる。
- 漏斗の数字：scout hits_24h 2,504→2,621、verify 直近 checked 30・plausible 2（thin 20・one_sided 6・no_profit 2）、follow rows 1,521→1,522・dataset 18（no_edge 11・unproven 6・copyable 1）。
- I（1A）：候補 0。1A に一番近い：sonic-0x63b7028a（copyable、価格付き 21 件・+4.83 ドル・71.4%）をまねる cx_sonic_split_inventory は在庫型で atomic でない（1A の対象外、1B 扱い）、sim_ok 0。足りないもの＝同じ取引の eth_call でプラスになる atomic な呼び出し。
- K：u_liq_missed 24h で 39 件・slow_catchable 0 ドル、fast_morpho_base won/tie 0/0 → 有料 RPC の条件を満たさない。

## cx_（Opus が判定）
| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| cx_sonic_split_inventory | wait | runs 15、機会 0、errors 0、sim_ok 0。まねる元 sonic-0x63b7028a は copyable を維持（75→71.4%）。在庫型で 1B のみ。 |
| cx_sonic_swap_pool_map | wait | 新規（04:21）。根拠 sonic-0x0c56d614（unproven、45 件・+1.75 ドル・48.9%）。確定 receipt の一覧化だけで利益は計上しない。runs 4、両側 3 件、verified pool 1。ルール違反なし。 |
| cx_bsc_thin_pool_map | wait | 新規（04:46）。根拠 bsc-0x306cd1b6（unproven、価格付き 24 件・50%）。runs 1、verified_txs 0（証拠 2 件が sender_or_target_mismatch）。次の 6 回で verified 0 のままなら fix（呼び出し先 0xafce9b3e と送信者の照合を本人の receipt から）。 |
| cx_bsc_follow_replay・cx_bsc_peer_flow・cx_bsc_small_roundtrip・cx_bsc_thin_pool_backrun・cx_polygon_small_repeat | demote（停止維持） | DISABLED のまま。 |

## 作り手への指示（追加）
- Codex：thin から copyable が出たら（follow の dataset に verdict=thin・edge=copyable）、その稼ぎ手の selector・呼び出し先をまねる atomic な単位（同じ取引の eth_call で損益を出す）を優先。清算の新規は作らない。
- DeepSeek：P29 解消までは変更なし。

---
（05:05 ChatGPT 判定の ds_・既存 bot の表は notes/judge/ の直前の回を参照）
