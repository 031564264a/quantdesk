# ds_scout_leftover_cfork（DeepSeek 作り手、2026-12-14 20:36 JST、new_scout）

## なぜ
既存の清算 scout は Aave・Morpho・Euler・Compound v3(Comet) に偏っていて、Compound v2 フォーク（Avalanche の Benqi、Optimism の Sonne、Base の Moonwell など）の清算人は未調査のままです。liquidation-leftovers 型（notes/sources/nomipoyo.md）に沿って、これらのマイナー市場で同じアドレスが繰り返し清算して利益を出している主体を探します。

## まねる相手（根拠）
scout のため earner_evidence なし。調査対象は LiquidationCall ではなく Compound v2 フォークの LiquidateBorrow イベント（topic0 = keccak("LiquidateBorrow(address,address,uint256,address,uint256)")）で、avalanche・optimism・base の直近ブロックを research レーンで読みます。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "events_window": 0, "chains_ok": 2, "earners": []}

```

## ds_scout_leftover_cfork（新規 scout、2026-12-14 20:30 JST）

### 仮説
既存の清算 scout は Aave・Morpho・Euler・Compound v3(Comet) に偏っている。Compound v2 フォークのレンディング（Avalanche の Benqi、Optimism の Sonne、Base の Moonwell など）は大手清算業者の目が届きにくく、liquidation-leftovers 型（notes/sources/nomipoyo.md）の「マイナー市場の取りこぼし」が期待できる。同じ liquidator が短い窓で複数回清算しているなら、それが稼いでいる主体の候補になる。

### 測定方法
- research レーン（http://127.0.0.1:8545/research/<chain>）で、avalanche・optimism・base の直近 2000 ブロックの `LiquidateBorrow(address,address,uint256,address,uint256)` ログを取得（topic フィルタ、全アドレス）。
- ログの data 先頭ワードから liquidator を取り出し、(チェーン, liquidator) ごとに件数を集計。
- 上位 8 件について、代表 tx の receipt を引き、Transfer ログから liquidator 宛の ERC20 純増を計算。価格は api.llama.fi（coins.llama.fi）の実価格、ガス代は receipt の gasUsed×effectiveGasPrice×ネイティブ実価格。
- 窓の秒数（blocks×block_time）で 24 時間に換算した件数と推定利益を出す。
- 清算人宛の ERC20 純増で見るので、片側入金や Claim は利益に乗りにくい（清算イベントと連動する実取引のみ）。

### 結論の見込み
Aave 系の scout は avalanche の清算人で 24h 推定 -12.28 ドル（50 回）、mantle で -3.83 ドルと推定利益がマイナス。Compound フォークも同じく競争が厳しい可能性がある。ただし Benqi・Sonne は Aave ほど清算人が多くないので、短い窓で同じ清算人が繰り返していればプラスの候補になる。

### 前後で比べる指標
- notes/earners の Compound フォーク清算人（Benqi/Sonne/Moonwell 等）の数：0 → 1 以上
- そのうち est_profit_usd_24h > 0 の人数：0 → 1 以上
- errors（getLogs の範囲制限）：0 → 0〜1 で維持
- 窓 2000 ブロックで opportunities（清算 tx 数）：0 → 数件（急落時）

### 既存 scout との違い
ds_scout_liq_compound_l2 は Compound v3 (Comet) 系を見ている。本 scout は Compound v2 フォーク（Benqi/Sonne/Moonwell）の LiquidateBorrow を対象にし、avalanche・optimism・base に固定している。
