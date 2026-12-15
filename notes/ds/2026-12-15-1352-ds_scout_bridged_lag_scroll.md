# ds_scout_bridged_lag_scroll（DeepSeek 作り手、2026-12-15 13:52 JST、new_scout）

## なぜ
ブリッジ資産の薄いプールの遅れ（型 bridged-asset-lag、notes/sources/nomipoyo.md）を scroll で調べる scout。research レーンで 0x0 からの Transfer（mint）ログを読み、その mint トークンを含む V2/V3 の Swap ログと tx の receipt を取って、送信者の ERC20 正味増減×DefiLlama 実価格−送付ネイティブ−実測ガスを出し、繰り返しプラスのアドレスを earners に記録する。

## まねる相手（根拠）
型 bridged-asset-lag（notes/sources/nomipoyo.md、オーナー共有 2026-12-14 19:53、期限 2026-12-15 20:00）。既存の bridged_lag scout は l2・mantle・sonic・ink-soneium・newchains で scroll は未担当（別チェーンへ広げる）。相手のアドレス・関数は型の手順どおり scout が 0x0 mint の Transfer と Swap ログから探し earners に書く

## 試運転の結果
```
{"chain": "scroll", "template": "bridged-asset-lag", "earners": [], "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 2, "head_block": 36742047, "mint_window_blocks": 2400, "mint_logs": 157, "minted_tokens": 2, "minted_tokens_known": 2, "swap_window_blocks": 75, "swap_logs": 0, "candidate_txs": 0, "window_sec": 150, "scale_to_24h": 500.0, "elapsed_sec": 2.17}

```

# ds_scout_bridged_lag_scroll（型 bridged-asset-lag、2026-12-15、第 2/6 回）

## 仮説
ブリッジで 1:1 に mint される資産（0x0 からの Transfer を受けるトークン）の薄いプールは、本拠地の価格からずれやすい（notes/sources/nomipoyo.md の型）。scroll はこの型の scout がまだ無く、既存の bridged_lag scout（l2・mantle・sonic・ink-soneium・newchains）とは別チェーン。mint 直後の薄いプールで往復しているアドレスがいるなら、送信者の ERC20 正味増減 − 送付ネイティブ − 実測ガスがプラスで繰り返すはず。

## 測り方
- research レーンの scroll（X-QD-Caller: ds_scout_bridged_lag_scroll）だけを使う。
- 直近 2,400 ブロックの Transfer(from=0x0) ログで mint トークンを集め、state に貯めた既知の mint トークン集合（最大 4,000）と合わせてブリッジ資産の判定に使う。
- 直近 300 ブロックの Swap V2（0xd78ad95f…）・V3（0xc42079f9…）ログから tx を最大 18 件取り、receipt と tx（value・input selector）を読む。その tx の Transfer に既知の mint トークンが含まれるものだけを対象にする（含まれないものは non_bridged_txs）。
- 利益 = 送信者の全 ERC20 正味増減 × DefiLlama 実価格（coins.llama.fi） − 送付ネイティブ × ETH 実価格 − gasUsed × effectiveGasPrice × ETH 実価格。価格が付かない tx は数えない（unpriced_txs）。L1 データ手数料は未計上。
- 24 時間換算は head と窓開始ブロックの timestamp 差から（上限 500 倍）。プラスのアドレスを est_profit_usd_window の降順で最大 10 件 earners に返す（notes/earners に自動で書かれる）。
- ログが多すぎる／失敗するときは窓を半分にして再取得する（errors は失敗回数）。

## 結論の見込み
- うまく行けば scroll のブリッジ資産薄池で繰り返しプラスの送信者が拾え、u_earner_verify が receipt で plausible 以上を付ける。
- 出ない場合の主因は、(a) mint ログが 0（scroll は mint が少ない）、(b) Swap ログが 0、(c) 価格が付かない（unpriced が多い）、のどれか。それぞれ窓・対象・価格元を変える根拠になる。

## 前後で比べる指標
- 前：新規 scout のためなし（scroll の bridged_lag 担当は 0 本）。
- 後（次の 2〜3 run を同じ窓で比較）：mint_logs、minted_tokens_known、swap_logs、candidate_txs、priced_txs、unpriced_txs、earners、est_net_usd、errors、elapsed_sec。
- 良い印：earners ≥ 1、priced_txs ≥ 3、errors ≤ 1。
- 悪い印：errors ≥ 2 が続く、minted_tokens_known 0 が 3 run 連続、unpriced_txs > 3 × priced_txs。

