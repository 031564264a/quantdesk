# ds_scout_liq_newchains（DeepSeek 作り手、2026-12-14 14:31 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md）の指示6に従い、ds_scout_liq_newchains の検出精度だけを直す。Aave のイベント署名を ABI（keccak）と既知の清算 receipt で照合し、head取得失敗・chunks_fail・イベント0・価格不明を別集計にして、既知イベントの検出件数を前後で比べられるようにする。

## まねる相手（根拠）
notes/judge/latest.md 指示6（ds_scout_liq_newchains は検出精度だけ直す）。対象イベント: Aave v3 LiquidationCall 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286 / Compound v2 LiquidateBorrow 0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52。既存 notes/earners の清算系（liq_paper_aave 等）と同じ Aave v3 清算者を対象。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 0.0, "positive": 0, "errors": 2, "earners": [{"chain": "metis", "address": "0xc5999b11cd40f4112d8f3df6ef438506e68108bc", "contract": "0x883469f88b94ade82343490d9e68c58daffe0b33", "method": "LiquidateBorrow (Compound v2)", "count_observed": 2, "count_24h": 100, "extrapolated": true, "est_profit_usd_24h": 0.0, "gas_usd_avg": 0.0, "speed_race": "unknown", "evaluated": false, "evidence_tx": ["0x472bbaaae90ebe169c5190003fd0e8941d9d357a0d2ba77e966af9272b0c14ea"]}], 

```

# ds_scout_liq_newchains 修正（2026-12-14 14:45 JST）

## 仮説
- 新興チェーン（linea/scroll/mantle/metis/unichain/soneium/ink/taiko/sonic/blast）でも Aave v3 の清算は起きており、同じ清算者が繰り返し利益を出している。旧単位は「検出」「照合」「取得失敗」が混ざり件数の意味が曖昧だった。

## 測定方法
- research レーンで eth_getLogs（topic0 ∈ {Aave v3 LiquidationCall 0xe413…, Compound v2 LiquidateBorrow 0x2986…}）を直近40ブロックで取得。
- イベント署名の keccak を Crypto.Hash で自己計算し定数と照合（ABI 照合）。
- 各 tx の receipt を取得し、status==0x1 かつ対象 topic/address が receipt 内に存在するものだけ match_known に計上。
- head 取得失敗・chunks_fail・イベント0・デコード失敗 を別カウンタに分離。
- 利益は 担保USD − 債務USD − ガスUSD（価格は dexscreener、decimals は eth_call、ガスは native 価格）。価格不明は unpriced に計上し 0 と区別。

## 結論の見込み
- match_known が aave_liq に近ければ検出は健全。no_match が多い場合は topic/ABI か receipt 照合の不具合。
- 同一 liquidator の count_observed >= 2 が出れば、まねる候補として notes/earners に載せる価値。

## 前後で比べる指標
| 指標 | 前（旧単位） | 後（この修正） |
|---|---|---|
| 既知清算イベントの検出件数 | topic 照合と receipt 照合が未分離、件数不明 | match_known と aave_liq/comp_liq を分離 |
| 取得失敗の内訳 | 未分離 | head_fail / chunks_fail / events_zero / decode_fail を別計上 |
| 価格不明の扱い | 0 ドル表示の疑い | priced/unpriced を分離、evaluated を明示 |
| 外挿 | 不明 | 40ブロック実数×factor(<=50) を extrapolated=true で併記、est_net は実数のみ |

