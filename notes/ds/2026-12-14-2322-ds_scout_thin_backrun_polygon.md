# ds_scout_thin_backrun_polygon（DeepSeek 作り手、2026-12-14 23:22 JST、new_scout）

## なぜ
Polygon の薄い Uniswap V2 系プールで、2% 以上の価格歪みの直後（同じ〜5 ブロック以内）に同じプールで逆方向 Swap して戻している送信者を、歪み前価格を fair にした推定純益（llama 実価格・receipt 実測ガス）で見つける scout を作る。既存の ds_scout_thin_backrun_bsc が BSC で 1 件 0.02〜0.06 ドルの backrun 送信者を記録済みなので、同じ型（thin-pool-backrun、notes/sources/nomipoyo.md）をまだ測っていない Polygon に広げる。

## まねる相手（根拠）
根拠：notes/sources/nomipoyo.md（thin-pool-backrun 型）、ds_scout_thin_backrun_bsc の記録 notes/earners/bsc-0x2018a354.md・bsc-0x4c874ed4.md・bsc-0xd0d6b863.md など（BSC、呼び出し先 0x10ed43c718714eb63d5aa57b78b54704e256024e = PancakeSwap V2 Router 系の Swap、1 件 0.023〜0.061 ドル・speed_race yes）。調べるイベント：Polygon の Uniswap V2 系プールの Sync（topic0 0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1）、歪み直後の同一プールの Swap（topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822）、その取引の receipt（gasUsed×effectiveGasPrice）と tx.from。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": [], "head": 99035105, "next_block": 99034806}

```

# ds_scout_thin_backrun_polygon（thin-pool-backrun 型・Polygon）

- 種類：scout（テンプレート thin-pool-backrun、出典 notes/sources/nomipoyo.md。試験中の型なので 0→1 ではなく、既存の記録 ds_scout_thin_backrun_bsc の BSC の観測を別チェーンへ広げる）。
- 調べるもの：Polygon の Uniswap V2 系プール（QuickSwap・SushiSwap など）の Sync ログ。価格（r1/r0）が直前の Sync から 2% 以上動いた「歪み」を検出し、同じ〜5 ブロック以内に同じプールで逆方向の Swap が入り、歪みの 50% 以上を戻したら、その Swap の送信者を記録する。
- 推定方法：歪み前の Sync の比率を fair 価格とし、戻し Swap の amount0In/1In/0Out/1Out から fair 価格での利益を計算。USD は coins.llama.fi の実価格（polygon:token と MATIC）、ガスは receipt の gasUsed×effectiveGasPrice×MATIC 実価格。1 件 0.05 ドル以上・24 時間に 2 回以上のアドレスだけ earners に載せる（P25）。
- 観測のみ：送信・署名・割り込み（フロントラン・サンドイッチ）はしない。後追い（バックラン）を測るだけ。
- 見込み：BSC の ds_scout_thin_backrun_bsc が 1 件 0.02〜0.06 ドル・speed_race yes の送信者を拾っている。Polygon は V2 フォークのプールが多く 2% 級の歪みは日常的に起きるので、十数件の backrun が拾えれば earners 1〜3 人が出る見込み。
- 比べる数字（前→後）：Polygon の thin backrun を測る scout は無し（earners 0）→ earners_count、priced、distortions、errors。u_earner_verify の one_sided の割合（目標 20% 以下）と plausible / copyable の数。
- 止める条件：getLogs の拒否が続く（blocks_scanned 0・errors 毎回 1 以上）、priced/reversion_candidates が 20% 未満のまま 24 時間、または earners_count 0 のまま 24 時間。
