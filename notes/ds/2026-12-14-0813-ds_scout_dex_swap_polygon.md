# ds_scout_dex_swap_polygon（DeepSeek 作り手、2026-12-14 08:13 JST、new_scout）

## なぜ
既存の DEX swap scout は arbitrum・base・optimism の 3 チェーンだけで、Polygon の原子裁定者（Uniswap V3 fork・QuickSwap 経由で同一 tx 内に複数スワップして実測後プラスの送信者）はまだ notes/earners/ に 1 件も記録できていない。objective の追記「稼いでいる主体の記録が少ないチェーンから先に scout を作る」に沿って、同じ手口を Polygon に広げる。

## まねる相手（根拠）
根拠：notes/earners/base-0x025a9c98.md（Uniswap v3 型のスワップ循環で同一 tx 内に複数スワップを行い、WETH+USDC 純増（実測ガス差引後）がプラスの送信者が稼いでいる、と同じ scout が記録した実例。手口の分解は同じ。Polygon で同じパターンの送信者を観測する）。呼び出し先・関数は DEX の Swap（Uniswap V2/V3 topic0）。

## 試運転の結果
```
{"errors": 0, "opportunities": 16, "est_net_usd": 200.225911, "positive": 1, "earners": [{"chain": "polygon", "address": "0x36025e751e7b6599152da9cc2b38a5c4225b450e", "contract": null, "method": "Uniswap v3 \u578b\u306e\u30b9\u30ef\u30c3\u30d7\u5faa\u74b0\u3002\u540c\u4e00 tx \u3067 2 \u56de\u4ee5\u4e0a\u30b9\u30ef\u30c3\u30d7\u3057\u3001tx \u524d\u5f8c\u306e WMATIC/WETH/USDC/USDT \u7d14\u5897\uff08\u5b9f Transfer \u96c6\u8a08\uff09\u2212 \u5b9f\u6e2c\u30ac\u30b9\u304c\u30d7\u30e9\u30b9\u306e\u9

```

# ds_scout_dex_swap_polygon（2026-12-14）

## 仮説
notes/earners/base-0x025a9c98.md で記録した「同一 tx 内に複数のスワップを行い、WETH+USDC 純増（実測ガス差引後）がプラスの送信者」が稼いでいる主体である、という手口は Polygon の DEX（Uniswap V3 fork・QuickSwap 等）でも同じ形で存在するはず。既存の 3 scout（arbitrum/base/optimism）が Polygon をカバーしておらず、Polygon の原子裁定者はまだ notes/earners/ に 1 件も記録できていない。

## 測定方法
- 中継 research/polygon で、直近 200 ブロックずつ前進させながら Uniswap V2/V3 の Swap（topic0）を読む。
- 各 Swap を含む tx の receipt を読み、tx.from（送信者）の WMATIC・WETH・USDC・USDT・USDC.e の純増（実 Transfer の集計）を計算する。
- そこから gasUsed × effectiveGasPrice × MATIC 価格（DefiLlama）を引き、0.02 ドル以上プラスのアドレスを earners として記録する。
- 同一アドレスを 24 時間 rolling（state.hist）で集計し、count_24h / est_profit_usd_24h / gas_usd_avg を出す。
- 推定は必ず実測（receipt の Transfer 集計と実測ガス）。机上の計算はしない。

## 結論の見込み
- 既存 3 scout と同程度（24h で 0〜3 件の earners）を期待する。
- Polygon のガス代は数セントなので、小口の原子裁定もプラスになりやすい。
- 研究レーンの polygon RPC が archival なログ範囲（head-200 以内）を返せるかは要確認。返せない場合は WINDOW を小さくする（既に 200）。
- もし 24h 通して positive=0 なら、Polygon には原子裁定の送信者が少ない → 既存 scout（他チェーン）に注力し、Polygon は scout のみ残す。

## 前後で比べる指標
- 前：ds_scout_dex_swap_{arbitrum,base,optimism} の earners 合計で Polygon 分は 0。
- 後：この scout 単体で earners が 1 件以上、または 24h あたり positive な tx が 1 件以上。
- 悪い印：opportunities が 0 のまま 12 時間、または logs_errors が毎回返る。

## 注意（ルール）
- 他人の取引への割り込み（サンドイッチ・フロントラン）、脆弱性の悪用、オラクル操作はしない。
- 送信・署名・鍵・ファイル操作は一切しない。読むだけ。
- 目標（live/limits.yaml・本番 1 回 0.50 ドル）で成り立つかの判断は、estimate＝実測ベースの純増がプラスかを数字で見てから。

