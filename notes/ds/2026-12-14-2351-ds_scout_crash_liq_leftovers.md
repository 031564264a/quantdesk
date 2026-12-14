# ds_scout_crash_liq_leftovers（DeepSeek 作り手、2026-12-14 23:51 JST、new_scout）

## なぜ
型 liquidation-leftovers（notes/sources/nomipoyo.md）に従い、急落時に大手が取りこぼすマイナー L2 の清算を後追いで見つける scout です。既存の清算 scout と重ならない 10 チェーンで Aave 系 LiquidationCall を全コントラクト対象に拾い、清算者ごとの件数・取り分・推定利益（llama 実価格−実測ガス）を集計します。

## まねる相手（根拠）
notes/sources/nomipoyo.md（型 liquidation-leftovers、実在の稼ぎ手の記事）。イベント：LiquidationCall（topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286、address 指定なし）。

## 試運転の結果
```
{"errors": 5, "chains_ok": 4, "logs": 0, "liquidators": 0, "earners": [], "earners_count": 0, "top_liquidator_share": 0.0, "window_blocks": 1500, "unpriced_keys": 0, "sec": 6.12}

```

# ds_scout_crash_liq_leftovers（2026-12-15）

## 仮説
型「liquidation-leftovers」（notes/sources/nomipoyo.md）によると、急落時に大手の清算業者が取りこぼすのはマイナーな L2・プロトコル・担保の市場である。既存の scout（ds_scout_liq_* / ds_scout_l2_liq_*）は直近の主要チェーン中心で、マイナー L2 の清算ログを「過去ウィンドウをさかのぼって全コントラクト対象に集計する」単位が無い。急落日は清算ログが増えるので、平常時の 0 件は正常で、窓をさかのぼり続けることで急落時の清算者・取り分・担保を後追いで拾えるはず。

## 測定方法
- チェーン：katana, unichain, worldchain, ink, soneium, linea, scroll, zksync, sonic, celo（既存 scout と重ならないマイナー L2、中継の chains 一覧で存在するものだけ）
- イベント：Aave 系 LiquidationCall（topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286、address 指定なし）
- チェーンごとに state.cursor を 1,500 ブロックずつさかのぼり、eth_getLogs（中継 research レーン）で取得
- 清算者（liquidator）ごとに件数・担保数量・債務数量を集計
- 価格：coins.llama.fi/prices/current（担保・債務トークンの出現上位 30）＋ decimals()（eth_call、state キャッシュ）
- ガス：代表 tx 最大 3 件の receipt から gasUsed × effectiveGasPrice × ネイティブ価格（coingecko: 指定を llama 経由）
- 推定利益 = 担保評価額 − 債務評価額 − 平均ガス × 件数。unpriced は別カウント
- 判定役の指示に従い count_24h >= 2 かつ evidence_tx 2 件以上ある清算者のみ earners に出す
- 出力：chain / address / contract（清算ログを出したプール）/ method / count_24h / est_profit_usd_24h / gas_usd_avg / speed_race=unknown / evidence_tx

## 結論の見込み
- 平常時（急落の無い日）：logs 0〜数件、earners 0 が続く見込み。その間は errors と chains_ok で取得可否を測る。
- 急落日：特定チェーン（sonic, linea, scroll など）に清算が集中し、count_24h >= 2 の清算者が 1〜5 人出る見込み。
- 「大手が取っていない市場」の目安として top_liquidator_share を latest に出す。
- 得られた清算者のうち、利益推定がプラスで 2 件以上の証拠があるものを notes/earners に自動記録 → 次回以降に copyable 判定へ。

## 前後で比べる指標
- 追加前：マイナー L2 10 チェーンを対象にした「急落窓をさかのぼる」清算 scout は 0（既存 scout は直近のみ・主要チェーン中心）
- 追加後（24 時間）：chains_ok（目標 8/10 以上）、logs、earners_count、新規 notes/earners の件数、errors 率
- 良い印：24 時間以内に count_24h>=2 の清算者が 1 人以上、evidence_tx 2 件以上
- 悪い印：logs=0 が 6 回連続（3 時間）、または全チェーンで errors が増え続ける → 停止候補

## リスク・落とし穴
- 中継が getLogs をサポートしないチェーン（unichain は method_not_supported の記録あり、P26）→ errors に数え、chains_ok で見える化
- 平常時はガス負け（型の落とし穴どおり）。この scout は機会を探すだけで送金しない
- decimals 不明トークン・llama に無いトークンは unpriced。false positive を避けるため unpriced_tokens を earners に併記し、検証側で確認する
- 新規の new_unit は判定役の指示どおり copyable が出るまで作らない。これは scout のみ。
