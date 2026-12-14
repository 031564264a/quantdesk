# ds_scout_forensics_bsc（DeepSeek 作り手、2026-12-15 06:51 JST、new_scout）

## なぜ
BSC は thin-pool backrun の稼ぎ手が notes/earners に 4 人確認済みだが、送信者起点で取引を分解する bot-tx-forensics 型の scout は arbitrum・base・sonic・gnosis にしか無い。直近 30 ブロックの通常取引を (送信者, 呼び出し先) ごとに束ね、receipt の ERC20 Transfer から送信者の純増を実価格−実測ガスで評価して、まだ記録の無い稼ぎ手を拾う。

## まねる相手（根拠）
scout なので根拠は notes/sources/nomipoyo.md（bot-tx-forensics 型・手順 2〜4）と notes/earners/bsc-0x29969301.md（BSC の確認済み稼ぎ手・呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc・同種 4 人）。調べるのはブロック内の通常取引（from→to の繰り返し）とその receipt の ERC20 Transfer（topic0 0xddf252ad…）ログ。

## 試運転の結果
```
{"opportunities": 10, "est_net_usd": -18.939327, "positive": 0, "errors": 0, "blocks_scanned": 30, "txs_seen": 1827, "pairs": 1201, "pairs_tested": 12, "evaluated": 10, "skipped_unpriced": 45, "latest_block": 139372721, "scanned_from": 139372692, "scanned_to": 139372721, "elapsed_sec": 12.54, "earners": []}

```

# ds_scout_forensics_bsc（2026-12-15）

## 仮説
BSC の稼ぎ手（notes/earners/bsc-0x29969301.md ほか 4 人）は、同じ呼び出し先を繰り返し呼んで利益を出している。全取引の (from, to) を束ね、receipt の ERC20 Transfer から送信者の純増を実価格−実測ガスで評価すれば、まだ notes に無い稼ぎ手（＝まねる候補）を見つけられる。既存の ds_scout_thin_backrun_bsc は Swap ログ起点、こちらは送信者起点なので取りこぼしを拾う。

## 測定方法（bot-tx-forensics 手順 2〜4）
- 中継 research/bsc で直近 30 ブロックの取引を取得し、(送信者, 呼び出し先) ごとに束ねる（input が空の単純送金は除外）。
- 回数の多い 12 組について最大 5 本ずつ receipt を取り、Transfer ログ（topic0 0xddf252ad…）を時系列で見て送信者の ERC20 純増を計算。
- 純増を DefiLlama の実価格（bsc:0x…）でドル化し、receipt の gasUsed×effectiveGasPrice と tx の value を引く。
- 価格の付かないトークンを含む tx は除外（P31 の教訓：ミーム等の偽の利益を避ける）。
- 同じ (送信者, 呼び出し先) が 2 回以上かつ純益プラスのものを earners に出す（上位 10 件・証拠 tx 付き）。
- 注意：窓は 30 ブロックと狭いので count は観測回数の下限（最大 5）。過大評価しない。

## 結論の見込み
BSC は thin-pool backrun 以外にも繰り返し呼び出しの bot が多い。新しいアドレスが earners に入り、u_earner_verify → follow の dataset が増える見込み。

## 前後で比べる指標
- notes/earners の BSC の本物と確認済みの人数（前→後）
- u_earner_follow の dataset 人数・copyable の数（前→後）
- errors・evaluated・elapsed_sec（60 秒以内）

