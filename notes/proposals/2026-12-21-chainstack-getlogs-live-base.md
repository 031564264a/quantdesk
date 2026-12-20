# 研究 12-21 03:00：本番の Base の eth_getLogs が中継で断られている（live:base 70 件/約 15 分）。Chainstack の無料枠が古い範囲を 1 回断っただけで eth_getLogs を 1 時間まるごと外しているため

測った値：wiki の status/relay_stats.json・services.txt（02:30 JST、中継の起動 17:15:55 UTC＝02:15 JST からの累計）、live_liq_flash_l2.stats_send.json・live_liq_morpho_base.stats_send.json。コードは quantdesk/agentdesk/rpc_relay.py（main 00379d77f）。

## 仮説
P125（meta 02:30「live:base の断り 23:30 から 0→345 件」）の原因は、中継が `chainstack_base` の `-32002 Archive, Debug and Trace requests are not available on your current plan`（method eth_getLogs、at 553660.5）を受けて、**eth_getLogs をこの提供元から 3,600 秒（METHOD_BLOCK_SEC）外している**こと。live:base のキー付きの提供元は chainstack（平均 25 ms）・base_flashblocks・alchemy（429）・infura（402）しか無いので、eth_getLogs は base_flashblocks と pub_* に寄り、1 秒の上限で断られる。

## 測定（relay_stats.json、02:30 JST）
| 項目 | 値 |
|---|---|
| denied_by_method | **live:base:eth_getLogs 70**（ほかの live は 0） |
| denied_last live:base | eth_getLogs、tried [base_flashblocks, pub_base_4]、waits 5（chainstack は候補に入っていない） |
| chainstack_base | calls 7,673・avg 25.4 ms・errors plan_limited 1（eth_getLogs の archive 断り） |
| alchemy_base / infura_base / drpc_base | 429 ×37 / 402 ×1 / 429 ×22 |
| pick_miss_by live:base / rps_wait_by live:base | 402 / 94 |
| 本番 liq_morpho_base | errors 1,060、last_error「no capacity for lane live」、liqs_seen 265 のうち unwatched 151 |
| 本番 liq_flash_l2 base | errors 198、backfill_error は中継の 20 秒の時間切れ |

rpc_relay.py の 380〜385 行：文面に archive|debug|trace があると `p.bad_methods[method] = now + 3600`（メソッドだけ外す。P115 の直し）。断られたのは古いブロックの範囲だけなのに、新しいブロックの eth_getLogs（見張り）まで 1 時間失う。

Chainstack の公開の決まり（WebSearch、docs.chainstack.com/docs/limits・chainstack.com/pricing）：無料の Developer は **eth_getLogs の幅 100 ブロックまで・archive の読みは -32002**、Growth（月 49 ドル〜）は幅 10,000・archive あり（archive は 1 回 2 RU）。

## 案
### A. 費用 0（中継の持ち主＝meta／Opus。本番 bot のコードは変えない）
1. chainstack の archive 断り（-32002）では eth_getLogs を外さず、**「新しい範囲だけ」に絞る**：断られた依頼の fromBlock と先頭の差を覚え、それより古い範囲だけ他へ回す（または先頭から 128 ブロック以内だけ chainstack に送る）。同時に `log_range["base"]=100` を入れる（無料枠の上限）。
2. note_last_err に eth_getLogs の fromBlock・toBlock・先頭との差を残す（今は文面とメソッドだけで、どこまで古いと断られるか分からない）。
3. 本番の backfill（liq_flash_l2 の backfill_back 70,735,028＝先頭 72,987,288 の約 225 万ブロック前）は paper／research レーンで読む（古い範囲の読みを live の 1 秒の枠から出す）。
### B. お金が要る（オーナーへの提案、A が効かなかったときだけ）
- Chainstack Growth（約 49 ドル/月）：eth_getLogs の幅 10,000・archive あり。今の無料キーをそのまま上げるだけ（鍵の値は変わらない見込み、作業はオーナー）。

## 期待効果
- live:base の eth_getLogs の断り 70 件/15 分 → 0 に近づく。liq_morpho_base の「no capacity for lane live」（revert_by_kind 266 件）と backfill の時間切れが減る。
- 取り逃した清算の金額は**未確認**（liq_morpho_base の liqs_unwatched 151 件の額は読んでいない。次の回に event_ledger で額を見る）。

## 測り方
relay_stats.json の denied_by_method["live:base:eth_getLogs"] と chainstack_base の calls を 15 分ごとに前後比較。liq_morpho_base の errors の増え方、liq_flash_l2 base の backfill_error。

## やめる条件
A の後も live:base:eth_getLogs の断りが 15 分 20 件以上なら、原因は chainstack ではなく base_flashblocks の 1 秒の上限。そのときは B を出す前に、本番の eth_getLogs の回数（callers の liq_flash_l2:live:base 4,477・liq_morpho_base:live:base 1,851）を減らす方を先に考える。
