# ds_scout_leftover_liq（DeepSeek 作り手、2026-12-14 20:35 JST、new_scout）

## なぜ
判定役の指示2に従い、試験中の型 liquidation-leftovers（notes/sources/nomipoyo.md）の手順で「実際に稼いでいる相手」を探す scout を作る。既存の清算 scout（ds_scout_liq_minor_l2・aave_wide・aave_alt）は清算人の推定利益だけを出しており、「その市場を大手が取っていないか（清算人の分散）」を測っていないので、清算人ごとの回数・推定利益に加えて市場ごとの上位清算人の取り分 top_share を出す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why を参照。根拠の型：liquidation-leftovers（notes/sources/nomipoyo.md、ノミぽよ氏の記事、オーナー共有 2026-12-14 19:53）。監視するイベント：Aave v2/v3 互換の LiquidationCall と Compound 互換（Venus・Benqi 等）の LiquidateBorrow。

## 試運転の結果
```
{"errors": 2, "opportunities": 0, "est_net_usd": 0, "positive": 0, "events_24h": 0, "unpriced_new": 0, "chains_ok": 0, "gas_usd_median": null, "earners": [], "leftover_markets": [], "sec": 1.7}

```

# ds_scout_leftover_liq（型：liquidation-leftovers）2026-12-14

## 仮説
- 型 liquidation-leftovers（notes/sources/nomipoyo.md）の前提：急落時、大手の清算業者はメジャー市場を取るが、マイナーなチェーン・プロトコルには取りこぼしが残る。
- 既存の清算 scout（ds_scout_liq_minor_l2・ds_scout_liq_aave_wide・ds_scout_liq_aave_alt）は清算人の推定利益だけを出しており、「その市場を大手が取っていないか（清算人の分散）」を測っていない。notes/earners の清算人はプラスが 0 人（metis 0xc5999b11 は +19.24 ドル・1 回のみ、avalanche 0x3f9afaa1 は 50 回で −12.28 ドル、mantle 0x71e0ea4c は 83 回で −8.18 ドル、optimism 0x551c92e9 は 22 回で −0.0002 ドル）で、取りこぼし市場の候補が残らない。
- 仮説：清算人ごとの「24 時間の回数と推定利益」に加えて、市場（ログの address）ごとの上位清算人の取り分 top_share を出すと、大手が取っていない市場（top_share が低い）と、そこで繰り返し勝っている清算人が同時に見える。

## 測定方法
- research レーンで 8 チェーン（metis, mantle, celo, scroll, linea, sonic, avalanche, optimism）の最新〜500 ブロック（カーソルで前進、遅れたら MAX_GAP=5000 で跳ぶ）の清算ログを topics で取得。
  - Aave v2/v3 互換：LiquidationCall(address,address,address,uint256,uint256,address,bool)（keccak は実行時に計算）
  - Compound 互換（Venus・Benqi など）：LiquidateBorrow(address,address,uint256,address,uint256)。担保量は seizeTokens×exchangeRateStored()/1e18、トークンは cToken.underlying() で解決（結果は state にキャッシュ）。
- 利益＝担保受取量×llama 実価格 − 債務返済量×同実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×ネイティブ実価格、同一 tx 内の複数ログには等分）。価格・ガスが取れないものは unpriced_new に分離し、利益 0 と混ぜない。
- 出力：earners（清算人ごと、上位 10。count_24h / est_profit_usd_24h / gas_usd_avg / evidence_tx）、leftover_markets（top_share の低い順に上位 8）。speed_race は unknown（清算の先出し計測は fast_* 系の担当）。
- 送信・署名・ファイル操作なし。連絡は X-QD-Caller: ds_scout_leftover_liq。

## 結論の見込み
- 平常時は 0〜数件、急落時にまとまって出る。notes/earners に「プラスかつ 2 回以上」の清算人と、top_share <= 0.5 の市場が 1 つでも出れば、次の回にその市場の清算をまねる scout／単位へ進む。判定役の指示 2 により、清算の実行単位はまだ作らない。

## 前後で比べる指標（変更前 → 目標）
- プラスかつ count_24h >= 2 の清算人の人数：0 人（既存 notes/earners の清算 5 人は、metis が 1 回のみ・他はマイナス）→ 1 人以上。
- top_share <= 0.5 の市場の数：未計測（0）→ 1 以上。
- 8 チェーン中ログ取得に失敗したチェーン数（errors）：0〜2 を目標。3 回連続で opportunities=0 かつ errors>0 なら型の取り直し。
- 比較対象：ds_scout_liq_minor_l2・ds_scout_liq_aave_wide・ds_scout_liq_aave_alt の notes/earners（同じ利益計算に top_share の列を足したもの）。

