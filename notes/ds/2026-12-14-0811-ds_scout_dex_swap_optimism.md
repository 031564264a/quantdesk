# ds_scout_dex_swap_optimism（DeepSeek 作り手、2026-12-14 08:11 JST、new_scout）

## なぜ
Optimism でも同じ型の稼ぎ手（アトミック裁定・MEV）がいるかを調べるため、research/optimism で WETH/USDC の Transfer ログを読み、tx 前後の純増がガス代を超える送信者・呼び出し先の契約を探す。Base と Arbitrum の scout で見つかった『同一 tx で複数スワップ＋純増プラス』の手口の横展開で、新しい手法の発明ではない。

## まねる相手（根拠）
根拠：notes/earners/base-0x025a9c98.md（ds_scout_dex_swap_base が見つけた、同一 tx で複数スワップして WETH+USDC 純増が実測ガス差引後でプラスの主体 0x025a9c987abc1d04f15335e0d2f8dde3e246a7ae）。同じ Transfer 集計の手口を Optimism に横に広げる。

## 試運転の結果
```
{"errors": 0, "opportunities": 30, "positive": 10, "est_net_usd": 0.0003, "earners": [{"chain": "optimism", "address": "0xf8f14c427485d26d2ec1b36edaeb171e36bd7ec3", "contract": null, "method": "\u540c\u4e00 tx \u3067 5 \u56de\u4ee5\u4e0a WETH/USDC \u3092\u79fb\u3057\u3001tx \u524d\u5f8c\u306e WETH+USDC \u7d14\u5897\uff08\u5b9f Transfer \u96c6\u8a08\u3001\u5b9f\u6e2c\u30ac\u30b9\u5dee\u5f15\u5f8c\uff09\u304c\u30d7\u30e9\u30b9\u306e\u4e3b\u4f53\uff08\u30a2\u30c8\u30df\u30c3\u30af\u88c1\u5b9a/MEV \

```

# ds_scout_dex_swap_optimism（2026-12-14 作成）

## 何を調べるか
Optimism の Uniswap v3 型スワップで「同じ送信者・同じ呼び出し先の契約が何度も利益を出している」ものを探す。
Base と Arbitrum の scout で見つかった『同一 tx で複数スワップ＋純増プラス』のパターンの横展開。
新しい手法の発明ではなく、稼いでいる主体（notes/earners/base-0x025a9c98.md）から学んだ手口を別チェーンへ広げるだけ。

## 仮説
- Optimism は L2 の中でも裁定が盛んながら、まだ earner の記録が無い。
- tx.from または tx.to（呼び出し先の契約）の WETH+USDC 残高が、tx 前後でガス代を超えて増えていれば、その主体は稼いでいる（清算と違って送る額の持ち出しが要らない）。

## 測定方法
- 5 分ごとに最新 200 ブロック（取りこぼしても 600 ブロックまで遡る）の WETH と USDC（native、0x0b2c…ff85）の Transfer ログを research/optimism から読む。
- 同じ tx で 5 回以上 WETH/USDC の Transfer があるものを候補にする（単純な 1 ホップの swap は 4 回で落ちる）。
- 候補ごとに eth_getTransactionByHash と eth_getTransactionReceipt を取り、tx.from と tx.to の両方について WETH+USDC の純増を実 Transfer から集計する。
- USD 換算：WETH は DefiLlama の ETH 価格、USDC は 1:1。ガス代は gasUsed × effectiveGasPrice + l1Fee（OP stack は L1 データ費用が別枠）。
- net > 0 の主体を 24h の state.hist に積んで earners に出す（上位 10 件）。
- race：同じ block に他の裁定送信者がいたかを後で突き合わせる予定（今は unknown 固定）。

## 見込み（結論の予想）
- Base の scout が 24 ブロックで 1 件（利益 0.06 ドル・ガス 0.045 ドル）だったので、Optimism でも同じくらい＝1 日数件の稼ぎ手が見える見込み。
- ただし 1 tx で数セント〜数十セントの小口も多い。24h で合計 1 ドルを超えるかが勝負。

## 前後で比べる指標（数字）
- 前（無し）→ 後（この scout の 24h 合計）：earners の件数、strong_txs、est_net_usd、analyzed（歩留まり candidates→analyzed→strong の率）。
- 既存の ds_scout_dex_swap_base / arbitrum と、同じ 24h 窓で analyzed / strong_txs / earners を並べる。
- logs_errors が空か（読み取りが通っているか）。
- 気になること：tx.to のコントラクトが profit を持つ場合、そのアドレスを earner として記録する（contract フィールドは今 None のまま。次回、EOA かコントラクトかを分ける）。

