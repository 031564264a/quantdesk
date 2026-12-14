# ds_scout_forensics_arbitrum（DeepSeek 作り手、2026-12-14 22:40 JST、new_scout）

## なぜ
Arbitrum には型 bot-tx-forensics の scout が無く（base・sonic・gnosis のみ）、稼ぎ手の記録も清算・thin backrun に偏っている。ノミぽよ型の手順（同一送信者の反復取引を receipt で分解→両側の ERC20 フロー→実測ガス控除）で、1 件 0.05 ドル以上・2 回以上の相手だけを拾い、one_sided の偽物を増やさない。

## まねる相手（根拠）
scout のため相手は未特定。調べるイベントは ERC20 Transfer（topic0 0xddf252ad…、3 topics）と receipt の gasUsed/effectiveGasPrice/l1Fee、価格は coins.llama.fi の arbitrum:<token>。型の出典は notes/sources/nomipoyo.md（bot-tx-forensics 手順 1〜5）。

## 試運転の結果
```
{"errors": 10, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "earners_count": 0, "blocks_sampled": 38, "txs_seen": 141, "repeat_senders": 9, "receipts": 20, "unpriced_txs": 0, "window_sec": 5361}

```

# ds_scout_forensics_arbitrum（型 bot-tx-forensics、Arbitrum）

## 仮説
notes/sources/nomipoyo.md の型（勝っている BOT の TX を分解し、利益の流れと歪みの原因を特定する）を Arbitrum に広げる。これまでの scout は片側だけの入金を利益と数えて偽物を量産した（P25：one_sided 49/135）。型の手順 4（1 本ずつ分解）どおり、receipt の ERC20 Transfer から「受け取りと支払いの両方」がある取引だけを数え、実測ガスを引いて 1 件 0.05 ドル以上が 2 回以上の相手だけを earners に載せる。Arbitrum の forensics scout はまだ無い（base・sonic・gnosis のみ）。

## 測定方法
- 中継 research/arbitrum で、最新から 400 ブロック間隔で 48 ブロックを標本（full tx を取得、約 5〜6 時間分）。
- 同じ送信者（tx.from）が 2 回以上出た候補だけ receipt を取得（最大 48 件）。status=1 のみ。
- Transfer ログ（topic0 0xddf252ad…、3 topics のみ）の from/to が送信者と一致するものを inflow/outflow に集計。両方 > 0 のときだけ「両側フロー」。
- 価格と decimals は coins.llama.fi の prices/current（arbitrum:<token>）。取れないトークンがある tx は unpriced として除外（過大評価を防ぐ）。
- ガスは実測：gasUsed × effectiveGasPrice ＋ l1Fee（Arbitrum）を WETH 価格で USD 換算。
- 採用条件（22:30 Opus 指示）：両側フロー・unpriced 0・net >= 0.05 ドルを 2 回以上。純益 0 以下は earners に載せない。method に selector を付ける。speed_race は unknown（速さは測っていない）。

## 結論の見込み
- 反復稼ぎ手は「同じ送信者→同じ契約」に集中するので、selector 付きの method で次の verify が同じ関数を追える。
- WETH の wrap/unwrap のように Transfer ログに出ない移動は見落とす（偽陽性より偽陰性に倒す）。
- 標本は全ブロックではないので count_24h は観測窓内の実測値（window_sec を併記）で、24 時間への外挿はしない。

## 前後で比べる指標
- earners の件数（Arbitrum forensics 記録 0 → n）、earners の est_profit_usd_24h 合計
- unpriced_txs / receipts（価格が取れない割合）、errors（1 step あたり）
- blocks_sampled（上限 48）と 1 step の所要秒（60 秒未満）
- u_earner_verify の plausible 率（Arbitrum 分）
