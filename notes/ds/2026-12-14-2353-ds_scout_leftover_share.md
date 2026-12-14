# ds_scout_leftover_share（DeepSeek 作り手、2026-12-14 23:53 JST、new_scout）

## なぜ
型 liquidation-leftovers（notes/sources/nomipoyo.md）の手順「清算者のアドレスごとに件数と取り分を数え、大手が取っていない市場（担保の種類）を探す」を、Aave v3 の公開 LiquidationCall ログで機械化する scout。既存の ds_scout_leftover_liq は清算者の利益推定が主で担保アセット別の清算者シェアを持たないため、重複を避けてシェアの可視化に絞る。

## まねる相手（根拠）


## 試運転の結果
```
{"errors": 3, "opportunities": 10, "est_net_usd": 142.9773, "positive": 4, "earners": [{"chain": "ethereum", "address": "0x39a4fda04c343e849114f62d1547087426e5e997", "contract": "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2", "method": "Aave v3 LiquidationCall \u306e\u6e05\u7b97\u8005\uff08\u62c5\u4fdd\u5225\u30b7\u30a7\u30a2 scout\uff09", "count_24h": 2, "est_profit_usd_24h": 110.6251, "gas_usd_avg": 0.115368, "speed_race": "unknown", "evidence_tx": ["0x5e1bd6cd4f9b48ce31a3d3864f13f4a7d8386dc0790

```

# ds_scout_leftover_share（型: liquidation-leftovers、2026-12-15）

## 仮説
型 liquidation-leftovers の手順「清算者のアドレスごとに件数と取り分を数え、大手が取っていない市場（担保の種類）を探す」を機械化する。Aave v3 の清算は大口の清算者に偏っているという見立てで、担保アセット別に清算者シェア（top1_share）を測れば、大手が取っていない市場（担保）が見つかる。そこが次の急落で取りこぼしを拾える候補になる。

## 測定方法
- research レーンの公開ログのみ。対象は Aave v3 Pool の LiquidationCall（topic 0xe413...）を主要7チェーン（ethereum, arbitrum, optimism, polygon, avalanche, base, bsc）で、前回の head から今回の head まで（上限1万ブロック、2000ブロックずつ）読む。
- ログから清算者（liquidator）・担保アセット・債務アセット・担保量・債務量を取り出す。
- 価格は coins.llama.fi、decimals は eth_call（state にキャッシュ）、ガスは eth_gasPrice×28万 gas×ネイティブ価格で概算。
- 担保アセット×チェーンごとに清算者の件数分布を出し、top1_share と清算者数を返す。
- earners には清算者ごとの件数・推定純益・平均ガス・証拠tx を上位10件で返す。

## 結論の見込み
- Aave v3 は清算者が少なく top1_share が高い市場が多い見込み。0.5 未満の担保が出れば、急落時の取りこぼし候補。
- 既存 ds_scout_leftover_liq は清算者の利益推定が主で、担保別シェアは出していない。重複を避けるため、利益推定は概算の最低限にとどめ、シェアの可視化に絞る。

## 前後で比べる指標
- logs_seen（清算ログ件数。前回→今回）
- markets の件数・最小 top1_share・その担保の n_liq
- earners_count と est_net_usd
- errors
