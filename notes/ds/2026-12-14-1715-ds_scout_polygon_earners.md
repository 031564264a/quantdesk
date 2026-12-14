# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 17:15 JST、fix_unit）

## なぜ
判定役の最優先指示（DeepSeek への修正指示4）がこの単位の receipt 試行・成功・価格評価・除外理由の記録と、本物と確認済みの稼ぎ手 0xafd2e429…（呼び出し先 0x25a4b8…・selector 0xd9f0f7f5）の関数別集計を求めている。今の数え方では対照1件しか成功せず、成功と失敗、価格欠損、片側入金の区別がつかないため、段階別の計数と関数別の内訳に直す。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md（本物と確認済み）: address 0xafd2e429262bc62dbecd7f497a003944533383fc, contract 0x25a4b842cb200e9148ff5a11babf80488c8d8b07, 関数 selector 0xd9f0f7f5, 証拠 tx 0x4f95755d02548ae03cd5cb26e2116a3f6a848a3759ffe90beb79daf071ae1719 / 0x970750fa382e7c4a8090053f495b03880f9e9b2530b0dff7ed976b28b2c6e606

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": [], "cum": {"runs": 1, "candidate_txs": 25, "receipts_tried": 25, "receipts_ok": 25, "receipts_fail": 0, "priced_txs": 0, "positive_txs": 0, "net_usd": 0.0, "earners_listed": 0}, "latest": {"head": 99020406, "span": 300, "window_sec": 450.0, "factor_24h": 192.0, "extrapolated": true, "logs": 347, "candidate_txs": 315, "new_txs": 25, "receipts_tried": 25, "receipts_ok": 25, "receipts_fail": 0, "priced_txs": 0, "positi

```

# ds_scout_polygon_earners の修正（2026-12-14、判定役の指示4）

## 仮説
- 本物と確認済みの稼ぎ手 0xafd2e429262bc62dbecd7f497a003944533383fc は、呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 の selector 0xd9f0f7f5 を繰り返し呼び、24 時間で 450 回・推定 299.9975 ドル（平均ガス 0.003754 ドル）を出している（notes/earners/polygon-0xafd2e429.md）。
- 前の実装は「receipt を取れたか」だけを数え、成功した receipt の中身（両側の資産移動・価格の信頼度・ガス）で落ちた分を理由別に残していなかった。そのため 12/14 という成功数が何を意味するのか判定できなかった。

## 測定方法
1. 固定対照：既知の証拠取引 3 件を毎回 tx→receipt→Transfer→価格→ガスの各段階に通し、from==0xafd2e429…、to==0x25a4b8…、selector==0xd9f0f7f5、receipt_ok、transfers 件数、net_usd を出す。対照は自然発生の機会（opportunities / est_net_usd）に加算しない。
2. 自然発生分：ポリゴンの直近 300 ブロック（失敗時 120→60→30）で 0x25a4b8… のログを取り、tx ハッシュを重複除去（state.seen_txs で既処理は除外）。対象外（from が本人でも to がプールでもない）は receipt を取らず not_target。
3. 除外理由を理由別に計数：tx_fetch_fail / tx_missing / not_target / receipt_fetch_fail / receipt_missing / no_transfer / one_sided / only_out / unpriced（confidence<0.9 か decimals 欠損）/ too_large（受取 1 件 2000 ドル超）/ gas_unpriced。
4. 純益 = 送信者視点の ERC20 純増（両側そろった取引だけ）× 実価格 − 実測ガス（gasUsed×effectiveGasPrice×POL 実価格）。24h は観測窓の実測×外挿（上限 200 倍、extrapolated=true）。
5. 稼ぎ手は (from, to, selector) で関数別に集計し、count_24h・est_profit_usd_24h・gas_usd_avg・evidence_tx を出す。既処理 tx は state で除外するので、u_earner_follow の追跡表 36 件とは取引ハッシュで重複しない（同じ tx を二重計上しない）。

## 結論の見込み
- control の selector_is_known が true で receipt_ok が立てば、0x25a4b8… の 0xd9f0f7f5 が「まねる価値のある関数」であることが毎回の実行で裏づけられる。
- 自然発生分が 3 回の実行で receipts_ok 5 以上・priced 3 以上になれば、この関数をまねる新しい単位（同一プールへの同型呼び出しの紙運用）の根拠に使える。0 が続くなら窓（ブロック数）と対象（プールのイベント以外の呼び出し）を疑い、3 回連続成功 0 でイベント定義と突き合わせる。

## 前後で比べる指標
| 指標 | 前 | 目標 |
|---|---|---|
| receipts_tried / receipts_ok | 14 / 12（対象不明） | 試行と成功を対象限定で分離、ok 5/8 以上 |
| priced_txs | 不明 | 3 以上 |
| excluded の理由別件数 | 無し | 全件が理由別（one_sided・unpriced・too_large 等） |
| earners の関数別行 | 0（selector 集計なし） | 1 以上（0xd9f0f7f5 の行） |
| control の段階一致 | 未計測 | from/to/selector 一致 + receipt_ok=true |

## 未解決（次回も探索）
- selector 0x80556d63 と 0xef5a2992 は完全なアドレスと証拠取引が未確認のため、集計に混ぜず unresolved_selectors として毎回出す。確認できたら同じ形（関数別集計＋段階別除外理由）で追加する。

