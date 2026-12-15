# ds_scout_bridged_lag_celo_gnosis（DeepSeek 作り手、2026-12-15 13:56 JST、new_scout）

## なぜ
u_earner_follow で取引10件以上・プラス7割以上を満たす稼ぎ手は sonic-0x63b7028a の1人だけで、その手口は既存の ds_sonic_* 系で既に覆われている。この回は試験中の bridged-asset-lag 型の scout を、同型の scout がまだ無い celo と gnosis に置き、薄いブリッジ資産プールの Swap で繰り返しプラスを出しているアドレスを查出して notes/earners を増やす。

## まねる相手（根拠）
scout のため根拠はテンプレート notes/sources/nomipoyo.md（bridged-asset-lag）。調べるイベントは Swap V2 topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 / Swap V3 topic0 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67 と、receipt の Transfer topic0 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef（celo・gnosis、research レーン）。既存の copyable は sonic-0x63b7028a（notes/earners/sonic-0x63b7028a.md、呼び出し先 0x5543c617… 、selector 0xa026383e）で、ds_sonic_63b7_* 系で既にまね済み。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "chains": ["celo", "gnosis"], "explored": {"celo": {"chain": "celo", "window_blocks": 600, "swap_logs": 702, "swap_txs": 431, "processed_txs": 8, "priced_txs": 2, "unpriced_txs": 6, "failed_txs": 0, "head_block": 85409816, "window_sec": 599, "scale_to_24h": 144.24}, "gnosis": {"chain": "gnosis", "window_blocks": 300, "swap_logs": 138, "swap_txs": 74, "processed_txs": 8, "priced_txs": 0, "unpriced_txs": 8, "failed_t

```

# ds_scout_bridged_lag_celo_gnosis（2026-12-15）

## 仮説
bridged-asset-lag（notes/sources/nomipoyo.md）: ブリッジで 1:1 に mint される資産は本拠地と同じ価値だが、celo・gnosis のような低ガスチェーンの薄いプールでは本拠地の価格に遅れる・ずれる。そのずれを Swap で取っているアドレスは、receipt の ERC20 正味増減を DefiLlama の実価格で評価するとガス控除後もプラスが繰り返し出るはず。

## 測定
- research レーンで celo（直近 600 ブロック）・gnosis（直近 300 ブロック）の Swap V2/V3 ログを読み、取引ごとに receipt の Transfer から送信者の ERC20 正味増減を出す。
- 評価は DefiLlama coins の実価格（ブリッジ資産は本拠地と同じ実価格）× 数量 − 送付ネイティブ − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ実価格）。価格の付かないトークンを含む tx は unpriced に数え、利益に入れない。
- 24 時間換算は窓の実時間（ブロックのタイムスタンプ差）から。count_window>=1・positive_share>=0.5・window 利益>0 のアドレスを est_profit_usd_24h の降順で 10 件まで earners に返す（u_earner_verify が receipt で検証する）。

## 期待と判定
- 良い印：earners 1 件以上、positive_share>=0.6 かつ count_window>=2 のアドレスが notes/earners に増え、u_earner_verify で price 付き 10 件以上・プラス 7 割以上（plausible/copyable）になる。
- 悪い印：2 回連続で priced_txs 0 または earners 0、全 earners が positive_share<0.5、errors が毎回増える。
- 待っている出来事：u_earner_verify の receipt 検証と notes/earners への追記。

## 前後で比べる指標
- earners 件数（初回 0 → 次回 n）、priced_txs / unpriced_txs / failed_txs、errors の内訳（RPC 失敗・価格欠落）
- notes/earners の celo・gnosis の記録数（前 → 後）、u_earner_verify の plausible 数（前 → 後）
- 既存の copyable sonic-0x63b7028a のまねは ds_sonic_* で既に覆われているため、この回は新規の copy 単位は作らない。

