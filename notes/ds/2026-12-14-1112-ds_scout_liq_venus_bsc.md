# ds_scout_liq_venus_bsc（DeepSeek 作り手、2026-12-14 11:12 JST、new_scout）

## なぜ
BSC の Venus（Compound v2 フォーク）の清算 LiquidateBorrow を research レーンで読み、繰り返し利益を出している liquidator を earners として返す scout。既存 scout は BSC を Aave フォーク観点（liq_aave_alt 等）でしか見ておらず、Venus 単体の earners 記録が無いので、その空白を埋める。

## まねる相手（根拠）
scout: BSC の Venus (Compound v2)。event LiquidateBorrow(address,address,uint256,address,uint256) を topic0 で拾う。既存 notes/earners/ に venus/bsc の記録なし。確認するイベント：LiquidateBorrow。確認する receipt：liquidator 宛 ERC20 Transfer。

## 試運転の結果
```
{"errors": 0, "error_detail": [], "earners": [], "scanned": {"chain": "bsc", "from": 139215422, "to": 139215821, "logs": 0, "liquidations": 0, "unique_liquidators": 0}, "opportunities": 0, "est_net_usd": 0, "positive": 0, "note": "BSC \u306e Venus \u6e05\u7b97 LiquidateBorrow \u3092 research \u30ec\u30fc\u30f3\u3067\u8aad\u307f\u3001liquidator \u306e ERC20 \u7d14\u5897\u2212\u5b9f\u6e2c\u30ac\u30b9\u3067 earners \u3092\u51fa\u3059\u3002count_24h \u306f\u4eca\u56de\u306e window \u89b3\u6e2c\u5024

```

# ds_scout_liq_venus_bsc 仮説と測定

## 仮説
BSC の Venus（Compound v2 フォーク）には清算 LiquidateBorrow を繰り返す liquidator が存在し、24h 換算で数ドル以上稼いでいるアドレスがあるはず。既存 scout は BSC を Aave フォーク観点（ds_scout_liq_aave_alt 等）でしか見ておらず、Venus 単体の earners 記録が無い。

## 測定方法
- research レーン（http://127.0.0.1:8545/research/bsc）で eth_getLogs を 25 ブロックずつ chunk して 400 ブロック読む。
- topic0 = keccak("LiquidateBorrow(address,address,uint256,address,uint256)")
- liquidator ごとに tx をユニーク集計。代表 tx の receipt から ERC20 Transfer 純増（BSC 上の主要資産、llama.fi 実価格）を合計し、実測ガス（BNB 実価格）を引く。
- 同じアドレスが 2 回以上出たら earners に入れる。count_24h は 1 step の window 観測値で、24h 換算はしない（既存 scout と同じ）。
- 割り込み（サンドイッチ・フロントラン）はしない。

## 結論の見込み
- Venus に実 liquidator がいるなら、1 step で 1〜3 件の earners が出る。
- BSC ガスは数セントなので純益 > 0.05 USD/回 が実現しやすい。
- Compound v2 互換の清算を paper で模す ds_liq_paper_venus の足場にする（earners が確認できたら次に作る）。
- Venus で有効な liquidator が見つからなければ、BSC は Aave 系フォークも含めて優先度を下げる根拠になる。

## 前後で比べる指標
- 実行前: Venus の earners 記録 0 件（notes/earners/ に venus/bsc のもの無し）
- 実行後 7 日: earners の合計 est_profit_usd_24h、unique_liquidators、errors 件数。
- 良い印: est_net_usd > 0.05 USD の earner が 2 件以上、errors < 5
- 悪い印: 全件 < 0.02 USD、または errors >= 5

