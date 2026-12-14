# ds_scout_liq_compound_l2（DeepSeek 作り手、2026-12-14 10:36 JST、new_scout）

## なぜ
Compound v2 系フォーク（Moonwell/Base・Optimism、Moonbeam）の LiquidateBorrow を research レーンで読み、清算して稼いでいる主体を探す。既存の ds_scout_liq_compound_v2 は bsc/avalanche/ethereum だけで、L2 の同フォーク清算の記録が notes/earners に無い分野なので、同じ清算の手口を別チェーンへ広げる。

## まねる相手（根拠）
notes/earners に L2 の Compound v2 フォーク清算の記録は無い（＝根拠が無いので paper 単位ではなく scout）。調べるイベントは LiquidateBorrow(address liquidator, address borrower, uint256 repayAmount, address cTokenCollateral, uint256 seizeTokens) の topic0（Crypto.Hash で実行時算出、アドレスは絞らない）。既存 scout ds_scout_liq_compound_v2 の対象外チェーン base/optimism/moonbeam を担当し、重複しない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "liqs_seen": 0, "scanned": {"base": {"from": 70107163, "to": 70109162, "logs": 0}, "optimism": {"from": 160804716, "to": 160806715, "logs": 0}, "moonbeam": {"skipped": "relay \u306b\u7121\u3044"}}, "error_detail": [], "sec": 1.44}

```

# ds_scout_liq_compound_l2（2026-12-14 11:00 JST・4/4 回目）

## 仮説
- Compound v2 系フォーク（Moonwell/Base・Optimism、Moonbeam）で清算して稼いでいる主体がいるのに、notes/earners に L2 の同フォーク清算の記録が無い。
- 既存の ds_scout_liq_compound_v2 は bsc/avalanche/ethereum だけを見ており、bsc の getLogs 25 ブロック上限で errors 30 になっていた。同じ清算の手口を、まだ調べていないチェーンへ広げる（0→1 ではない）。

## 測り方
- topic0 は Crypto.Hash.keccak("LiquidateBorrow(address,address,uint256,address,uint256)") を実行時に算出（直書きしない）。アドレスで絞らず getLogs するので、イベントを出した cToken がそのまま担保市場になる。
- チェーン別 chunk（base 1000×2、optimism 1000×2、moonbeam 400×2）で分割。バッチ（配列）の JSON-RPC は送らない（中継が落ちるため）。
- 利益＝seizeTokens × exchangeRateStored()/1e18 → underlying 実単位 × coins.llama.fi の実価格 × 8/108 − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）。underlying() が無い担保（CEther 等）は数えない。
- 24h 合計は state.hist の実測（履歴が 24h 未満なら下限）。tx ハッシュで二重計上を防ぐ。
- 速さ：同じ借り手を同じ窓で 2 人以上が清算していれば speed_race=yes、それ以外 unknown（割り込みはしない）。

## 結論の見込み
- 窓内に清算が 0 件なら earners 空。Moonwell は Base で借り手が多いので、数 step で 1〜3 件は出る見込み。
- 出た清算者の 1 回あたり純益が 0.05 ドル未満なら、live の 1 回 0.50 ドル上限に対して薄すぎるので、まねる単位は作らない（scout の記録だけ残す）。

## 前後で比べる指標
- errors: ds_scout_liq_compound_v2 = 30 → 新 scout は 1 step あたり 0〜3。
- earners 件数（プラス純益）: 0 → 2 件以上。
- 空きメモリが 249MB。新規はこの 1 つだけに留め、次回以降は fix（getLogs 分割・comet 統合）に戻す。
