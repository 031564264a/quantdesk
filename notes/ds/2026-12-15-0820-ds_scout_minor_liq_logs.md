# ds_scout_minor_liq_logs（DeepSeek 作り手、2026-12-15 08:20 JST、new_scout）

## なぜ
notes/sources/nomipoyo.md の liquidation-leftovers 型（急落時に大手が取りこぼすマイナーなレンディング／チェーンの清算を拾う）を、既存 scout が薄いマイナー L2 で回すための scout。調べるイベントは Aave v2/v3 系の LiquidationCall（topic0 0xe413a321…）で、scroll・linea・celo・soneium・ink・unichain・metis・fantom の公開ログと tx receipt（実測ガス）を読み、清算者ごとに回数・推定純益・平均ガス代を集計する。

## まねる相手（根拠）
scout のため earner_evidence なし。調べるイベントは Aave v2/v3 系 LiquidationCall（topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286）。型の出典は notes/sources/nomipoyo.md。

## 試運転の結果
```
{"errors": 11, "opportunities": 2, "est_net_usd": 7.4985, "positive": 2, "chain": "scroll", "latest_block": 36732072, "block_from": 36721273, "block_to": 36732072, "scanned_blocks": 10800, "avg_block_sec": 2.0, "logs_found": 2, "logs_new": 2, "bad_logs": 0, "priced_logs": 2, "unpriced_logs": 0, "skipped_logs": 0, "dropped_nonpositive": 0, "gas_unpriced_txs": 2, "native_price_usd": null, "earners": [{"chain": "scroll", "address": "0x174afdecdaf263db32a542d60a86374e8c52db13", "contract": "0x174afd

```

# ds_scout_minor_liq_logs（liquidation-leftovers 型・マイナー L2 の清算者 scout）

## 仮説
- notes/sources/nomipoyo.md の liquidation-leftovers 型：急落時に大手の清算業者が取りこぼした
  マイナーなレンディング／チェーンの清算が残る。
- 既存の清算 scout は主要 Aave 市場（個別 Pool アドレス指定）や主要チェーンが中心で、
  scroll・linea・celo・soneium・ink・unichain・metis・fantom のようなマイナー L2 で
  「Aave v2/v3 系 LiquidationCall を topic0 横断で拾い、清算者ごとに実測利益とガスを出す」
  単位が無い（notes/earners の清算系も主要市場に偏っている）。
- したがって、この 8 チェーンを巡回して topic0 固定でログを読み、清算者を集計すれば、
  次からの「まねる」根拠になる新しい清算者候補が notes/earners に増えるはず。

## 測定方法
- 中継 research レーン（http://127.0.0.1:8545/research/<chain>、X-QD-Caller: ds_scout_minor_liq_logs）。
- 各チェーンを 1200 秒ごとに 1 つずつ巡回。前回の続き（last_block+1）から、
  最大 6 時間ぶん・最大 10 チャンク（1 チャンク最大 2000 ブロック）だけ eth_getLogs（topic0 固定）。
- ログ：Aave v2/v3 系 LiquidationCall
  （topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286）。
  topics[1]=担保資産、topics[2]=債務資産、data=debtToCover / liquidatedCollateralAmount /
  liquidator / receiveAToken。
- 価格：coins.llama.fi（DefiLlama）の実価格。担保・債務・ネイティブ（ガス用）を同じバッチで取る。
- 利益：担保受取量×実価格 − 債務返済量×実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×
  ネイティブ実価格）。スワップの価格影響・フラッシュローン手数料は引かない（上振れ側の推定）。
- 24 時間換算はしない（短い窓の倍率で数字が膨らむのを避けるため、実測の回数と利益をそのまま返す。
  count_24h / est_profit_usd_24h の欄名は runner の約束に合わせているが、中身は実測窓の値で、
  count_window / profit_window_usd / window_blocks を併記する）。
- 出力：liquidator ごとに回数・推定純益・平均ガス代・証拠 tx（上位 10 件、プラスのみ）。

## 結論の見込み
- 平常時は logs_found 0 が続く（型のとおり利益は急落日に集中する）。
- 急落日に、主要 Aave 市場でも既知の清算者でもないアドレスが出れば、それが
  「取りこぼしを拾っている主体」の候補。u_earner_verify が receipt で確かめ、
  plausible なら DeepSeek がまねる（テンプレートの清算系 unit へ）。
- 出なければ「この 8 チェーン・この窓では清算が観測できない」という『取れなかった記録』になる。

## 前後で比べる指標
- 前：notes/earners の清算系稼ぎ手のうち、主要 Aave 市場以外のチェーン・アドレス数（0 が基準）。
- 後：本 scout が書いた earners の件数、および上記の「主要市場以外」の清算者アドレス数。
- 併せて：earners 件数、est_profit_usd_24h 合計（実測）、logs_found、logs_new、priced_logs、
  unpriced_logs、errors、8 チェーンごとの logs_found。

## 制限・注意
- receiveAToken=true の清算は aToken を担保と同額とみなす（実際の償還額とはずれる）。
- 価格は観測時点の DefiLlama 実価格で、清算当時の価格ではない（過去の窓を後から読むため）。
- 担保の売却先が薄い場合の価格影響は見ていない（利益は上振れしうる）。
- ネイティブ価格が取れないチェーンではガス代を引けない（gas_unpriced_txs に数える）。
- ログ形式が Aave v2/v3 互換でないプロトコル（Compound v3 の Absorb 等）は拾わない。
