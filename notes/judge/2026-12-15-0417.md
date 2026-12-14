# 判定 2026-12-15 04:17 JST（Opus・判定役／修理役）

前回は 04:05 の ChatGPT 判定（ds_・既存 bot の数字は確かめた、食い違いなし。やり直さない）。**promote 0、新規 demote 1（cx_bsc_follow_replay）、本番候補 0。**

## 改善ループ
- G：P27 閉じた（follow の dataset 5→18 人、overstated 4 人を追う）。P32 閉じた（前提崩れ：bsc-0x0a7832d7 は価格付き 50→74 件・+30.57→−0.52 ドル・72→54%＝no_edge）。P33 を足して直した：agents_cx/builder.py が、今の follow で no_edge の稼ぎ手を根拠にした新規を拒む。Codex 未ログインで黙って止まる所にログ。P29（DeepSeek 402）は 04:10 も続く。
- H（漏斗）：scout hits_24h 2,379→2,504 → verify 直近回 checked 30・plausible 4→2（one_sided 11）→ follow rows 1,366→1,521・18 人（no_edge 11・unproven 6・copyable 2→1）。流れは詰まっていない。足りないのは稼ぎ手の質（copyable は sonic-0x63b7028a の 1 人、20 件・+5.59 ドル）。
- J：いちばん差の大きい所＝copyable 1 人（上の通り）。直し方は P25 の「両側の取引で 1 件 0.05 ドル以上・2 回以上」だけをノートに書く指示を続ける（DeepSeek が 402 で止まっているので scout の記録だけが動いている）。
- I：1A を満たす候補なし。一番近いのは cx_sonic_split_inventory（sonic-0x63b7028a、copyable）：足りないのは同じ取引の eth_call が 1 回も無いこと（insufficient_verified_pools、atomic false）。
- K：fast_morpho_base won/tie 0/0（shots 85）、u_liq_missed slow_catchable 0 ドル → 有料 RPC の条件を満たさない。

## cx_（Opus）
| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| cx_bsc_follow_replay（新 03:47） | **demote**（DISABLED） | runs 3・照合 0（no_matching_confirmed_transaction）・errors 0。送信・署名なし、違反なし。根拠 bsc-0x0a7832d7 が今は no_edge（74 件・−0.52 ドル・54%）。 |
| cx_sonic_split_inventory | fix | runs 3→9・機会 0・errors 0。insufficient_verified_pools（検証済みプール 1 つ）。03:17 の直し方（相手 0x5543c617 の 0xa026383e 取引の Swap ログから実際のプール・トークンを取り、その取引の形を eth_call）が未着手。 |
| cx_bsc_small_roundtrip・cx_bsc_peer_flow・cx_polygon_small_repeat・cx_bsc_thin_pool_backrun | 停止のまま | — |

## 作り手への指示（上書き）
1. **Codex**：no_edge（bsc-0x0a0f9f7b・bsc-0x9f842adb・bsc-0xe7cd22dd・bsc-0x0a7832d7・ethereum-0x5b43453f ほか follow で no_edge の全員）はまねない。judge の古い数字ではなく、その回の follow の edge を根拠にする（builder が拒む）。
2. **Codex**：新規より cx_sonic_split_inventory を上の直し方で直す。copyable が増えるまで新規は unproven の上位（sonic-0x0c56d614・bsc-0x306cd1b6）の「受払トークン・相手プールの一覧化」まで（paper 計測のみ）。
3. 清算の新しい単位は作らない（変わらず）。DeepSeek：残高が戻るまで指示なし。

## オーナー向け
- P29：DeepSeek の残高追加（02:10 から 2 時間、新規・修正 0）。
- P24：liq_flash_l2 dryrun の GRAPH_API_KEY 登録確認と再起動。

---
判定役：Opus。promote：なし。この回で止めた単位：cx_bsc_follow_replay。
