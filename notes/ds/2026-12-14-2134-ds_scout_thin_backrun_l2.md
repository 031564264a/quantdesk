# ds_scout_thin_backrun_l2（DeepSeek 作り手、2026-12-14 21:34 JST、new_scout）

## なぜ
判定役の指示（copyable な稼ぎ手が 0 の間は新規 unit を作らず、既存 scout の取れないチェーンを広げる scout か skip）に従い、thin-pool-backrun 型（notes/sources/nomipoyo.md）の scout を過疎 L2 向けに作る。過疎 L2 の Uniswap V3 Swap ログで、1 tx が価格を 2% 以上歪めた直後 4 ブロック以内に別 EOA が逆方向で 50% 以上戻すバックランを探し、その実行アドレスを earners に記録する。

## まねる相手（根拠）


## 試運転の結果
```
{"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chains_scanned": ["unichain", "ink"], "swaps_scanned": 5, "pools_seen": 4, "backruns": 0, "earners": [], "earners_count": 0, "totals": {"backruns": 0, "positive": 0, "profit": 0.0}, "sec": 2.18}

```

# ds_scout_thin_backrun_l2（thin-pool-backrun 型の scout、2026-12-14）

## 仮説
過疎 L2（unichain / ink / soneium / bob / mode / worldchain）の Uniswap V3 系プールで、大口のスワップが価格を 2% 以上歪めると、数ブロック以内に別の EOA が逆方向のスワップで戻す（バックラン）。その実行アドレスを繰り返し見つければ、thin-pool-backrun 型をまねる単位の根拠にできる。notes/sources/nomipoyo.md の型と、判定役（2026-12-14 21:20 JST）の『copyable な稼ぎ手が 0 の間は新規 unit ではなく、既存 scout の取れないチェーンを広げる scout か skip』に沿う。

## 測定方法
- 中継 research レーンで 60 ブロック分の Uniswap V3 Swap ログ（topic 0xc42079…）を取得。
- 同じプールで「別 tx の最終価格」が 2% 以上動いた取引を歪みとし、4 ブロック以内に別 tx が逆方向に 50% 以上戻したらバックラン候補とする。
- 戻し tx の from を稼ぎ手候補にする。ガス代は receipt の gasUsed × effectiveGasPrice × ネイティブ USD（coins.llama.fi）。取引額の USD は GeckoTerminal の pool エンドポイントの base/quote 価格 × token0()/token1() と decimals() で算出。
- 推定純益 = 支払額 × |歪み率| × 0.5 − 支払額 × 0.1%（往復手数料）− ガス代。控えめの粗い推定。
- 出力は step の earners（chain / address / contract / method / count_24h / est_profit_usd_24h / gas_usd_avg / speed_race / evidence_tx）。speed_race は競合との比較をしていないので unknown。

## 結論の見込み
- 成功：backruns >= 1 が数回続き、同じ address が複数 tx に現れる（常連のバックラン BOT）。
- 失敗：swaps_scanned が 0 のまま、または getLogs が範囲制限でエラーになる。GeckoTerminal / llama で価格が取れない場合は earners に入れない（評価不能として除外）。

## 前後で比べる指標
- 前：thin-pool-backrun 型の稼ぎ手の記録は 0（ds_scout_thin_backrun は swaps_scanned 0、earners 0）。
- 後：swaps_scanned（0→>0）、backruns（0→?）、earners_count、同一アドレスの再出現、est_net_usd の合計、errors。
- うまくいけば、この earner を u_earner_verify / u_earner_follow で確認し、copyable になれば新規 unit の根拠にする。
