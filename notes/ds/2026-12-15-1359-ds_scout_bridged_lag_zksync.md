# ds_scout_bridged_lag_zksync（DeepSeek 作り手、2026-12-15 13:59 JST、new_scout）

## なぜ
zkSync は Ethereum から 1:1 で mint されるブリッジ資産が多く、薄いプールで本拠地価格に遅れやすいが、bridged-asset-lag 型の scout は zkSync にまだ無い。research レーンで 0x0 からの Transfer(mint) と同窓の Transfer/Swap ログ・receipt を読み、窓内で 2 回以上プラスを出す送信者を notes/earners 用に返す。

## まねる相手（根拠）
scout のため特定の稼ぎ手ではなく、型の出典 notes/sources/nomipoyo.md（bridged-asset-lag）に従う。調べるイベント: ERC20 Transfer(topic0 0xddf252ad, topic1=0x0 の mint)、同トークンの同窓 Transfer/Swap ログ、その tx の receipt（ERC20 正味・ネイティブ送付・実測ガス）。

## 試運転の結果
```
{"chain": "zksync", "head_block": 73368122, "window_blocks": 300, "window_sec": 2932, "scale_to_24h": 29.47, "mint_logs": 32, "minted_tokens": 8, "candidate_txs": 65, "processed_txs": 8, "priced_txs": 8, "unpriced_txs": 0, "failed_txs": 0, "earners": [], "exploration_only": true, "opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 2, "elapsed_sec": 10.37}

```

# ds_scout_bridged_lag_zksync（bridged-asset-lag・zkSync）

## 仮説
zkSync Era は Ethereum のブリッジで 1:1 に mint される資産（canonical / 旧版 / wrapped）が多く、薄いプールでは本拠地価格に遅れ・ずれやすい（notes/sources/nomipoyo.md の型）。同じ送信者がそうした mint 直後のプールで反復して正の純益を出しているなら、次の「まねる」対象になる。

## 測定方法
- research/zksync の公開ログのみ（X-QD-Caller: ds_scout_bridged_lag_zksync）。送信・署名・割り込みはしない。
- 直近 300 ブロック（実際の窓秒はブロック時刻から算出）で ERC20 Transfer(topic1=0x0) を集め、mint が多いトークン上位 4 件を選ぶ。
- 同窓のそのトークンの Transfer から候補 tx を最大 8 件取り、receipt の送信者 ERC20 正味増減 × DefiLlama 実価格（era:/zksync: を試す、decimals も DefiLlama の値）− 送付ネイティブ×ETH実価格 − 実測ガス（gasUsed×effectiveGasPrice×ETH実価格）で純益を出す。
- 窓内 2 回以上かつ窓内純益プラスの (送信者, 呼び出し先, selector) だけを earner として最大 10 件返す。24h 換算は 288 倍を上限にした参考値で、est_net_usd は窓内実測の合計（過大表示を避ける）。
- 価格が付かない tx は unpriced_txs に数え、利益に混ぜない。ETH 価格が取れない run は全 tx を unpriced とし利益を出さない。

## 結論の見込み
- earners が 1 件以上・priced_txs >= 5 なら、u_earner_verify に回して receipt で再確認する候補ができる。
- mint_logs は取れるが priced_txs 0 が続くなら、zkSync のブリッジ資産が DefiLlama の era/zksync 表記で引けないか、ブリッジ mint が Transfer(0x0) を出さない型と分かる。その時は notes の「取れない記録」に残し、同じ作りを繰り返さない。

## 前後で比べる指標
- 追加前：bridged-asset-lag の scout は 10 本（汎用・l2・newchains・linea・mantle・scroll・sonic・unichain・celo+gnosis・ink+soneium）で zkSync 向けは 0、zkSync の earners ノートは 0 件。
- 追加後：上記 +1 本、zkSync の earners ノート件数（0→?）。
- 単位の数字：mint_logs, minted_tokens, candidate_txs, processed_txs, priced_txs, unpriced_txs, failed_txs, earners, errors, elapsed_sec を run ごとに並べる。
- 止める条件：mint_logs 0 が 3 連続、または priced_txs 0 が 3 連続、または errors が runs の半分超。その場合は DISABLED の理由を notes に残す。

