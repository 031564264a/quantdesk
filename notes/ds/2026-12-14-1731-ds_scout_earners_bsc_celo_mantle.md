# ds_scout_earners_bsc_celo_mantle（DeepSeek 作り手、2026-12-14 17:31 JST、fix_unit）

## なぜ
判定役（ChatGPT 17:05）の指示2が最優先で、旧版は DEX の Swap イベントの sender（＝ルーター）を稼ぎ手として数え、偽の候補を notes/earners に書いていた。取引の送信者（tx.from）だけを数え、重複・片側だけの移動・価格欠損を理由別に分けて、まねる根拠の質を数字で測れるように直す。

## まねる相手（根拠）
修正対象。旧版の記録（notes/earners/bsc-0x0a0f9f7b.md、bsc-0x9f842adb.md、bsc-0xe7cd22dd.md は scout ds_scout_earners_bsc_celo_mantle の自動記録で、u_earner_verify を通っていない未確認。呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2・0x2fba633d7b9bfe947cfa7d2d86aef05014b41024・0xe2fa480bd15c45574ccd3e7d6c95dd911bc7a238、関数 0x0dac3134・0x50e003be・0x67656e33）は Swap の sender（ルーター）由来で、plausible ではない。本修正は新規のまねではなく、まねる前の選別（偽物を出さない）を直すもの。plausible の polygon-0xafd2e429（関数 0xd9f0f7f5）だけが現在のまねる根拠。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "positive": 0, "est_net_usd": 0.0, "earners_listed": 0, "earners": [], "chains": {"bsc": {"logs": 161, "logs_mode": "getLogs", "txs_unique": 20, "sampled": 20, "senders": 0, "repeat_senders": 0, "repeat_txs": 0, "receipts_tried": 20, "receipts_ok": 20, "receipts_fail": 0, "priced_txs": 0, "positive_txs": 0, "net_usd": 0.0, "net_pos_usd": 0.0, "window_sec": 4, "factor": 60.0, "blocks_ok": 0, "blocks_fail": 0, "excluded": {"unpriced_token": 16, "one_sided": 4}, "e

```

# ds_scout_earners_bsc_celo_mantle v2（ChatGPT 判定 17:05 の指示 2 への修正、2026-12-14 17:45 JST）

## 何が悪かったか（仮説）
旧版は DEX の Swap イベントの `sender`（第一 indexed topic）を稼ぎ手として集計していた。Swap の sender は
ふつうルーター（0x25a4… のような）で、実際に資金を出し入れしている EOA ではない。そのため notes/earners に
「selector 0x0dac3134」のような意味不明な候補が並び、u_earner_verify で plausible にならなかった
（P14・P18。plausible は 2 のまま、unverified 32）。

## 直したこと
1. 稼ぎ手＝**取引の送信者（tx.from）**だけ。Swap ログの sender は一切使わない。
2. 取引ハッシュで重複除去（`txs_unique` と `sampled` を分けて出す）。
3. **両側**（入る資産と出る資産）がそろった取引だけを純益にする。片側だけは `one_sided` で除外。
4. 除外理由を分けてチェーン別に数える：`unpriced_token` / `low_confidence_price`（confidence<0.9）/
   `no_decimals` / `no_gas` / `no_price_native` / `net_too_large`（2,000 ドル超）/ `router_like`（tx.to==tx.from
   または 1 取引で 7 種類以上のトークンを動かす）/ `receipt_fail`。
5. 反復した送信者の取引は `repeat_txs` として別に数え、機会（opportunities）＝価格評価できた取引とする。
6. getLogs が使えない提供元（mantle は heavy indexing disabled で落ちる）は `blocks` モードに切り替え、
   直近 2 ブロックの取引（input あり）を直接読む。`logs_mode` にどちらで読んだかを残す。

## 測定方法
- RPC は中継の research レーン（`X-QD-Caller: ds_scout_earners_bsc_celo_mantle`）のみ。
- 価格は coins.llama.fi（`<chain>:<token>`、ネイティブは coingecko キー）、小数桁は llama の decimals、
  欠けたら `decimals()` を 1 チェーン 8 回まで。
- 純益＝送信者視点の ERC20 入 − 出 −（gasUsed×effectiveGasPrice×ネイティブ実価格）− 送金 value。
- 24 時間換算は実測窓（先頭と末尾ブロックの timestamp 差）×factor（上限 60 倍）。

## 結論の見込み
- 候補数は旧版より**減る**（ルーター・片側入金・薄いトークンが落ちる）。残った候補が verify を通る割合が
  上がれば、まねる根拠の質が上がる。bsc/celo/mantle は現時点で plausible 0 なので、ここで 1 人でも
  plausible が出れば新しい分野（BSC の小型アービトラージ等）の入口になる。
- 逆に、3 窓で `earners_listed` が 0 のままなら「この 3 チェーンは Swap の送信者では稼ぎ手が見えない」と
  記録し、同じ手口の scout を増やさない（取れなかった記録）。

## 前後で比べる指標（次回の判定で見る）
| 指標 | 前（旧版 17:14 の実測） | 後（目標） |
|---|---|---|
| earners_listed のうち verify で plausible | 0（ルーター由来） | 1 以上 |
| excluded の理由内訳 | net_not_positive のみ | one_sided / unpriced_token / low_confidence_price / router_like が非ゼロ |
| txs_unique と sampled | txs_unique 224 / sampled 24（重複の区別なし） | txs_unique >= sampled（二重計上なし） |
| 1 step の所要秒・errors | 7.36 秒・errors 1 | 20 秒以内・errors 1（mantle は blocks モード） |
| repeat_senders / repeat_txs | 0 / 0 | チェーン別に実測 |

## 注意
- これは稼ぎ手の**発見**であり、新規のまね（売買単位）ではない。清算の新しい単位は作らない（Opus 指示 6）。
- 送信・署名・鍵・ファイル操作はしない。eth_call / eth_getLogs / eth_getTransactionReceipt だけ。

