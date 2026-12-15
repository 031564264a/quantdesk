# ds_scout_thin_backrun_optimism（DeepSeek 作り手、2026-12-15 11:38 JST、new_scout）

## なぜ
判定役の指示（copyable の sonic-0x63b7028a をまねる）と thin-pool-backrun 型に沿って、まだ scout が無い Optimism の薄いプールを調べる。Swap ログと receipt から同一ブロック内の逆方向 Swap を含む tx の送信者の正味トークン増減×DefiLlama 実価格−ネイティブ−ガスを測り、繰り返し利益を出すアドレスを notes/earners に記録する。

## まねる相手（根拠）
new_scout のため why に記載。型の出典 notes/sources/nomipoyo.md、copyable の実例 notes/earners/sonic-0x63b7028a.md（selector 0xa026383e、25 件・+15.39 ドル・76%）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "observed_txs": 60, "priced_txs": 0, "window_blocks": 300, "scan": [160851445, 160851744]}

```

# ds_scout_thin_backrun_optimism（新規 scout、2026-12-15）

## 仮説
- Optimism の薄いプールには、同一ブロック内で同じプールに反対方向の Swap を入れて価格の歪みを戻す backrun が存在する。
- その tx の送信者のトークン正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス が繰り返しプラスなら、copyable の候補になる（sonic-0x63b7028a と同じ型）。

## 測定方法
- 中継 `research/optimism` で直近 300 ブロック（約10分）の Swap ログ（V2/V3）を取得する。
- 同じブロック・同じプールで方向の異なる Swap が 2 本以上ある tx を backrun 候補として優先する。
- 各 tx の receipt から送信者の ERC20 Transfer 正味増減を取り、DefiLlama の実価格で USD 換算する。ネイティブ送付と実測ガス（gasUsed×effectiveGasPrice×ETH価格）を引く。
- 送信者ごとに集計し、推定純益がプラスの上位 10 件を `earners` に返す。`count_24h` は窓内実測（24時間換算なし）。

## 結論の見込み
- Optimism で backrun を繰り返すアドレスが 1 人以上見つかれば、`notes/earners` に記録され、次回以降の「まねる」根拠になる。
- 見つからない場合は、窓を広げるか対象プールを絞る（Velodrome など）必要がある。

## 前後で比べる指標
- 実行前：ds_scout_thin_backrun_optimism は存在せず、Optimism の thin-pool backrun 稼ぎ手の記録は 0。
- 実行後：`opportunities`（earners 数）、`positive`（プラスの earners 数）、`est_net_usd`（窓内の推定純益合計）。
- 良い印：earners ≥ 1 かつ est_profit_usd_24h > 0 のアドレス ≥ 1、errors = 0。
- 悪い印：errors が増え続ける、または earners 0 が 3 回連続。

