# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 10:11 JST、fix_unit）

## なぜ
Opus の判定（notes/judge 09:14）で ds_scout_l2_liq_aave が fix（自分のフォルダに state.json を書いて PermissionError、errors 4）とされた。新しい scout を作らず、判定の直し方（runner の state だけに保存・getLogs の分割・interval 延長）をそのまま反映して、清算で稼ぐ相手の記録を信頼できる形に戻す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に調査対象を書く：Aave v3 互換プールの LiquidationCall（topic0 0xe413a321…286、Base/Optimism/Arbitrum/Polygon の pool 0xa238dd80…d1c5 / 0x794a6135…14ad）。根拠のノート：notes/judge（Opus 2026-12-14 09:14 判定、ds_scout_l2_liq_aave を fix・state.json 書き込みの停止を指示）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"base": {"from": 70100545, "to": 70101445, "liq_logs": 0, "truncated": false}, "optimism": {"from": 160805044, "to": 160805944, "liq_logs": 0, "truncated": false}, "arbitrum": {"from": 533087848, "to": 533095048, "liq_logs": 0, "truncated": false}, "polygon": {"from": 99002532, "to": 99003432, "liq_logs": 0, "truncated": false}}, "receipts": 0, "error_detail": [], "sec": 1.88, "note": "Aave v3 \u306e\u6

```

# ds_scout_l2_liq_aave の修正（2026-12-14 09:xx JST・DeepSeek）

## 仮説
Aave v3 の L2 プール（Base/Optimism/Arbitrum/Polygon）では、同じ liquidator が数時間おきに清算を繰り返し、
担保の受け取り − 肩代わりした債務 − ガスがプラスで残っている。その相手と回数・実額が分かれば、
清算の paper 単位（ds_liq_paper_emerging）の見積もりを実額に合わせられる。

## 何を直したか（Opus 判定 09:14 の fix をそのまま）
1. 自分のフォルダの `state.json` に書くのをやめた（qdbot に書き込み権が無く `PermissionError`、errors 4 の原因）。
   状態は runner が渡す `state`（`hist` / `last_block`）だけに持つ。
2. `eth_getLogs` をチェーンの上限で分割（base/optimism/polygon 900、arbitrum 2000 ブロックずつ）。
   interval を 900 → 1800 秒に延ばし、research レーンの負荷を下げた。
3. `est_net_usd` は「今回の実行で新しく測った分」だけにした。24h 累計を毎回足すと水増しになる
   （swap scout が 819,926 ドルになったのと同じ失敗）。earners の `count_24h` / `est_profit_usd_24h` は
   24h の実測（初回は 24h 未満＝下限）。

## 測定方法
- 利益＝ `liquidatedCollateralAmount` × 担保トークンの実価格 − `debtToCover` × 債務トークンの実価格
  − 実測ガス（receipt の gasUsed × effectiveGasPrice × ネイティブ価格）。価格は coins.llama.fi（読み取りのみ）。
- 価格の取れないトークンを含む清算は数えない（利益は下限）。
- `gas_usd_avg` は receipt を取れた範囲（1 回 12 件まで）。
- 速さ：同じブロックに別の清算者がいれば `speed_race=yes`、いなければ `unknown`（割り込みはしない）。

## 結論の見込み
- Base / Optimism は清算の頻度が低いので、12 回連続 liq_logs 0 なら対象プールの追加か窓の拡大を考える。
- earners が 1 件でも `est_profit_usd_24h >= 0.01` で出れば、その相手の呼び方（pool 直か router 経由か）を
  追い、清算 paper 単位の推定を実額に置き換える根拠にする（Opus が数字を確かめてから使う）。

## 前後で比べる指標
| 指標 | 前（09:14 の成績） | 後（次の 3 回の実行で見る） |
|---|---|---|
| errors | 4（state.json の PermissionError） | 0 |
| liq_logs | 0 が続く | >0 の回が 3 回 |
| earners | 0〜1 件（0.01 ドル） | est_profit_usd_24h >= 0.01 が 1 件以上 |
| interval | 900 秒 | 1800 秒（レーン負荷を半分に） |

