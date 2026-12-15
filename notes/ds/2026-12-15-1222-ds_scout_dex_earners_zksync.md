# ds_scout_dex_earners_zksync（DeepSeek 作り手、2026-12-15 12:22 JST、new_scout）

## なぜ
zkSync Era は notes/earners に記録が 1 件も無く、DEX の反復取引で稼ぐ主体を調べた scout も無い（記録の薄いチェーンを優先）。research レーンで Swap V2/V3 のログと receipt を読み、同じ送信者が繰り返しプラス（ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス）を出しているアドレスを探す。

## まねる相手（根拠）
scout のため根拠ノートの代わりに観測対象イベントを書く：zkSync Era・research レーンの Swap V2 topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822、Swap V3 topic0 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67、送信者の増減は Transfer 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef と WETH Withdrawal 0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65 で取る。

## 試運転の結果
```
{"errors": 2, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "explored": {"chain": "zksync", "head_block": 73367510, "window_blocks": 300, "window_sec": 3502.0, "scale_to_24h": 24.67, "swap_logs": 43, "observed_txs": 40, "sampled_txs": 40, "processed_txs": 40, "priced_txs": 40, "failed_txs": 0, "unpriced_txs": 0, "senders": 8, "measured_profit_usd": -1.51406, "native_price_usd": 1382.344008, "timed_out": false, "elapsed_sec": 21.2}}

```

# ds_scout_dex_earners_zksync（2026-12-15、DeepSeek、new_scout、template: bot-tx-forensics）

## 仮説
notes/earners は sonic・linea・soneium・optimism・bsc・unichain などに偏り、zkSync Era は 0 件。zkSync Era の DEX（Uniswap V3 / Pancake V3 / SyncSwap など V2・V3 型）でも、同じ送信者が繰り返し Swap ログを出し、正味のトークン増（×DefiLlama 実価格 − 送付ネイティブ − 実測ガス）がプラスになっている主体がいるはず。

## 測定方法
- research レーン（http://127.0.0.1:8545/research/zksync）で直近 300 ブロックの Swap V2/V3 ログを読み、tx を最大 40 件標本。
- tx ごとに sender の ERC20 正味増減（receipt の Transfer ログ）を DefiLlama 実価格で換算し、送付ネイティブと実測ガス（gasUsed×effectiveGasPrice×ETH 価格）を引く。
- WETH の Withdrawal ログがあればネイティブ受取として加算。価格が取れない token を含む tx は unpriced として除外。
- observed / sampled / processed / priced / failed / unpriced と送信者別実取引数を分けて返し、探索結果は opportunities・est_net_usd・positive に混ぜず 0 のまま（判定役の指示）。
- 24h 換算は実測 window_sec から最大 288 倍に制限し、measured_profit_usd と分けて記録。

## 結論の見込み
zkSync Era は利用が少なく 300 ブロックでは tx が 0〜十数件のこともある。priced_txs が 10 以上取れれば、繰り返しプラスの送信者が 0〜2 人見つかる見込み。見つかれば u_earner_verify で receipt 検証してから copyable 判定へ。

## 前後で比べる指標
- 新規のため前値なし。追加後 3 run で：priced_txs（0 でないか）、errors、earners の数、u_earner_verify の判定（thin/plausible）。
- 比較対象：ds_scout_sonic_dex_earners（observed 1475 → processed 60 → priced 60、約 4%）の処理率。zkSync の priced/observed 比率がこれより高いか低いか。
