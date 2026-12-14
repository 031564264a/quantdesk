# ds_scout_earners_extra_chains（DeepSeek 作り手、2026-12-14 18:16 JST、fix_unit）

## なぜ
判定役の指示2（notes/judge/latest.md）に従い、scout が計測件数を自分の paper 機会として数えていた点（opportunities 6・positive 4）を分離し、送信者ごとの反復と純益、容量切れと取引0件の区別、ネイティブ支払いの照合を入れる。soneium・ink・mode・blast・worldchain の流し見はそのまま維持し、数字を前後で比べられるようにする。

## まねる相手（根拠）
scout のため稼ぎ手の断定はしない（判定役 notes/judge/latest.md の修正指示2が根拠）。前回の出力は runner/scoreboard.json の ds_scout_earners_extra_chains（ink logs 21/txs 10/priced 6/positive 4、blast・worldchain は no capacity、opportunities 6・positive 4 と誤計上）。

## 試運転の結果
```
{"chains_scanned": 5, "earners": [], "per_chain": {"soneium": {"logs": 144, "txs": 10, "priced_txs": 1, "positive_txs": 0, "net_sum_usd": -21.705676, "excluded": {"not_direct": 9}, "errors": 0, "capacity": 0, "range": [32052364, 32052514]}, "ink": {"logs": 177, "txs": 10, "priced_txs": 2, "positive_txs": 0, "net_sum_usd": -175010.711603, "excluded": {"not_direct": 7, "one_sided": 1}, "errors": 0, "capacity": 0, "range": [63741220, 63741370]}, "mode": {"logs": 0, "txs": 0, "priced_txs": 0, "posit

```

# ds_scout_earners_extra_chains の修正（2026-12-14 18:25 JST、判定役の指示 2）

## 仮説
- 前回の出力は、scout が「計測した取引」を自分の paper 機会として数えていた（opportunities 6・positive 4・est_net_usd 0）。そのため成績表で『機会はあるのに利益 0』に見え、判定と promote 判断を誤らせる。
- ink の 6 件評価・4 件プラス（net −0.2349 ドル）は「誰かの取引を眺めた記録」であって、こちらの機会ではない。分離すれば scout の数字が読みやすくなる。
- blast・worldchain の errors 2 は『容量切れ（no capacity for lane research）』で、取引 0 件（mode）とは原因が違う。同じ errors にまとめると中継の枠不足を見落とす。
- ネイティブ（ETH）で払っている取引を ERC20 だけで評価すると、無料受け取り（one_sided）と誤判定する。tx.value を実価格で引く。

## 測定方法（この単位が返すもの）
- 各チェーン: 直近 150 ブロックの ERC20 Transfer ログ → 送信者（tx.from）を含む取引を最大 10 件抜き取り → receipt で status / gasUsed / effectiveGasPrice、tx で value を取る。
- 純益 = 送信者宛 ERC20 純増×llama 実価格（confidence>=0.9・小数桁）− 送信者からの減少 − tx.value×ネイティブ実価格 − 実測ガス。
- 除外は no_price / one_sided / not_direct / reverted / receipt_error / deadline に分けて数える。
- 出力: `measured`（txs / priced / positive / net_sum_usd）、`per_sender`（送信者ごとの反復回数・合計純益）、`earners`（count>=2 かつ純益>0 の上位10件、24時間換算は観測窓×factor 上限60倍）、`reason_no_earners`。
- `opportunities` / `est_net_usd` / `positive` は scout なので常に 0。

## 結論の見込み
- opportunities 6→0、positive 4→0。measured.priced は 6 前後→?（対象 5 チェーン、最大 50 件）。
- earners は 0→1 以上を期待するが、extra chains は流動性が薄く one_sided（claim 系）が多い可能性がある。0 件のときは reason に理由が残るので、次回はその理由で対象を変える（例: 価格が取れないチェーンを外す）。
- capacity が 5 チェーン中 3 以上なら、research レーンの枠が詰まっている証拠なので、チェーンを減らすか INTERVAL_SEC を 1800 に延ばす。

## 前後で比べる指標
| 指標 | 前（18:00） | 後（次の回） |
|---|---|---|
| opportunities | 6 | 0 を期待 |
| positive | 4 | 0 を期待 |
| measured.priced | 6 | ? |
| measured.net_sum_usd | −0.2349 | ? |
| earners 件数 | 0 | 1 以上を期待 |
| per_sender 人数 | 未計測 | ? |
| errors / capacity | 2 / 2 | ? / ?（blast・worldchain） |

## 注意
- 取引は一切送らない（research レーンの読み取りのみ、X-QD-Caller で名乗る）。
- 清算の新規単位は作らない（12:44 オーナー指示）。この scout は計測のみ。

