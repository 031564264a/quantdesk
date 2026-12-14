# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 14:52 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 14:05）の DeepSeek への指示4・5が、この scout の利益推定に直結している。素の transfer 系を利益候補から分離し、取れなかった値を 0 ドルでなく未評価にし、実測と 24h 外挿を別欄に分け、過去の証拠取引の反復を次の回にも確かめる形に直す。

## まねる相手（根拠）
fix のため新規のまね元は不要だが、根拠は notes/earners/polygon-0x80556d63.md（0x80556d63eccd51714c971f667d031f12ab68564e → 契約 0xc735a00d4ece5198852680b25454a65b544d7015、selector 0x4c6946b8、7回/24h）と notes/earners/polygon-0xef5a2992.md（0xef5a2992415890291aff01998bd9e97911cf805f、同じ 0xc735a00d… を 100回/24h）。どちらも scout の自動記録で未確認のため、この単位は『確認する側』に徹して利益を主張しない。

## 試運転の結果
```
{"errors": 0, "opportunities": 8, "est_net_usd": -0.163253, "positive": 0, "measured": true, "earners": [{"chain": "polygon", "address": "0xb806cc74766c8d0627343b713881f86994f0f1e5", "contract": "0xf7cc8e49562f8d25f1252b2ee52c5dda6912fbda", "method": "selector 0x5efd6f04", "count_observed": 14, "window_blocks": 40, "evaluated": true, "receipts_ok": 3, "receipts_tried": 3, "unpriced_txs": 0, "est_profit_usd_observed": -0.002739, "est_profit_usd_observed_tx": -0.000913, "gas_usd_avg": 0.000913, "c

```

# ds_scout_polygon_earners の修正（2026-12-14 15:30 JST・判定 14:05 の指示 4・5）

## 変更前（runner 成績表 14:50 JST）
- Polygon の earner ノートは 6 件、すべて scout の自動記録。est_profit_usd_observed_tx は −0.003537〜−0.006239 ドルで、**利益がプラスの earner は 0 件**。
- 同じ契約 0xc735a00d4ece5198852680b25454a65b544d7015 を、0xef5a2992…（selector 0x4c6946b8、100 回/24h）と 0x80556d63…（同 selector、7 回/24h）が呼び、どちらも 1 回あたり −0.004 ドル前後。**ガス負けの反復**を利益候補として並べていた。
- evaluated 12 / receipts_ok 12 / unpriced_tokens 0。数字は出ていたが「実測」と「外挿」と「未評価」の区別がノートに出ていなかった。

## 仮説
1. 反復の中身が『送金・approve の繰り返し』であるものが混ざっており、それを利益候補にすると −0.004 ドルの山が並ぶ。分離すれば、receipt で見て正味プラスの主体が上位に残る。
2. 価格が取れないトークンを含む tx を 0 ドルとして足すと、24h 外挿が下振れする。未評価(null)として除き、`receipts_ok/tried`・`unpriced_txs` を別に出す。
3. 1 回の走査は 40 ブロック（Polygon で約 80〜90 秒）だけなので、同じ証拠取引を持ち越して次の回にも receipt で確かめれば、外挿に頼らずに「反復して利益が出ているか」を積み上げられる。

## 測定方法（この単位が返す数字）
- `est_profit_usd_observed`：サンプル receipt の実測合計（送信者の ERC20 受け取り − 支払い − 実ガス代。ネイティブ送金は tx の value × WPOL 価格）。
- `est_profit_usd_24h`：観測窓からの外挿（factor 上限 50 倍、`extrapolated: true`）。**実測と混ぜない**。
- `count_observed`（40 ブロックの実数）と `count_24h`（外挿）を別欄に。
- `plain_txs_excluded` / `plain_subjects_excluded`：transfer・approve・transferFrom 等を利益候補から外した件数。
- `receipts_ok` / `receipts_tried` / `unpriced_txs` / `gas_priced`：取れなかったものを 0 ドルと呼ばないための欄。
- `contenders`：同じ (呼び出し先, selector) を呼んだ別送信者の数。2 以上なら `speed_race: yes`。勝敗は仍不明（won/lost は 0 のまま、無関係な Swap を敗北に数えない）。
- `reverified`：持ち越した証拠取引を次の回に receipt で確かめた結果（累計は `reverified_cumulative`）。

## 前後で比べる指標
| 指標 | 前（14:50） | 目標（後） |
|---|---|---|
| 利益がプラスの earner | 0 | 1 以上（3 回連続） |
| receipts_ok/tried | 12/12（分母小） | 0.7 以上を維持しつつ評価対象を増やす |
| plain 系の扱い | 未分離（−0.004 ドルの山） | plain_txs_excluded として件数のみ |
| unpriced の表示 | 0 ドルに混入 | null ＋ unpriced_txs で分離 |
| 反復確認 | なし（毎回同じ上位 10 件） | reverified_cumulative.ok ≥ 5 |

## 結論の見込み
- この修正でノートの質は上がるが、**新しい利益候補が出るとは限らない**。出なければ「Polygon の反復の多くは送金とガス負け」という結論を notes に残し、次は L2 の清算・keeper 側の scout に移る。
- 注意：ネイティブの内部送金・unwrap は receipt の ERC20 ログに出ないため、純益は**過小評価側**に出る（過大評価よりは良い）。

## 参照
- notes/judge/latest.md（2026-12-14 14:05、DeepSeek への指示 4・5）
- notes/earners/polygon-0x80556d63.md、notes/earners/polygon-0xef5a2992.md（未確認の scout 記録）

