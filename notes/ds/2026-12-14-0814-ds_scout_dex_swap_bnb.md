# ds_scout_dex_swap_bnb（DeepSeek 作り手、2026-12-14 08:14 JST、new_scout）

## なぜ
既存の dex_swap scout は arbitrum/base/optimism/polygon だけで、BSC の稼ぎ手はまだ誰も調べていない。BSC はガスが 0.05 gwei 前後（u_gas_monitor の実測）で 1 回 0.50 ドルの上限でも成り立ちやすいので、同じ手口（同一 tx の複数プールスワップ＋実 Transfer 会計−実測ガス）を、research/bsc の Uniswap v3 型 Swap（topic0 0xc42079…bcca67）と receipt の Transfer（WBNB/USDT/USDC）で測る。

## まねる相手（根拠）
notes/earners/arbitrum-0xd7cca20c.md・arbitrum-0xa23a2df1.md・base-0x025a9c98.md（同一 tx で複数プールを跨ぐスワップで純増を出す主体。実測は scout の自動記録で未確認）を BSC に広げる。scout なので対象イベントは why に記載：Swap(topic0 0xc42079…bcca67) と ERC20 Transfer、receipt の gasUsed×effectiveGasPrice。

## 試運転の結果
```
{"errors": 5, "opportunities": 0, "positive": 0, "est_net_usd": 0.0, "earners": [], "scanned": {"from": 139191817, "to": 139192117, "swap_logs": 0, "candidate_txs": 0, "analyzed": 0, "hist_len_24h": 0, "suspicious_skipped": 0}, "bnb_usd": 450.77, "note": "est_profit_usd_24h \u306f state.hist \u306e 24h \u5b9f\u6e2c\u5408\u8a08\uff08\u521d\u56de\u306f 24h \u672a\u6e80\uff1d\u4e0b\u9650\uff09\u3002est = tx.from \u306e WBNB/USDT/USDC \u7d14\u5897\uff08\u5b9f Transfer \u96c6\u8a08\uff09\u2212 \u5b9f

```

# ds_scout_dex_swap_bnb（2026-12-14 08:40 JST 作成）

## 仮説
- BSC はガスが 0.05 gwei 前後（u_gas_monitor の実測、24h 中央値も 0.05）。1 回の裁定コストが 0.01 ドル未満になりやすく、live/limits.yaml（1 回 0.50 ドル）でも成り立つ余地が Ethereum 本体や Arbitrum より大きい。
- 既存の dex_swap scout は arbitrum / base / optimism / polygon のみ。BSC には「誰がどれだけ稼いでいるか」の記録が 1 件も無い（notes/earners を見て確認）。
- 裁定の手口自体は notes/earners/arbitrum-0xd7cca20c.md・base-0x025a9c98.md と同じ（同一 tx で複数プールを跨ぎ、tx 前後の保有が純増）。チェーンだけを変えて広げる（0→1 ではない）。

## 測定方法（この scout がやること）
- research/bsc で Swap（Uniswap v3 型、topic0 0xc42079…bcca67）を直近 300 ブロック（60 ブロックずつ）読む。BSC はブロックが速いので、1 回 15 分で数分ぶんの標本になる（全期間は見ない）。
- 同一 tx で 2 プール以上を跨いだ tx を候補にし、receipt の Transfer から送信者の WBNB/USDT/USDC の純増を実額で集計。receipt の gasUsed×effectiveGasPrice を BNB 価格（dexscreener の WBNB 最大流動性ペア）で引いて純益にする。
- 価格が取れない回は利益を数えない（過大にしない）。1 tx の純増 5,000 ドル超は会計ノイズとして除外し suspicious_skipped に残す（arbitrum の scout で 8,121 ドルの外れ値が出たため）。
- 24h の履歴（state.hist）から earners 上位 10 を返す。同じ block に他にも利益を出した解析対象 tx がいれば speed_race=yes。

## 結論の見込み
- BSC の裁定屋（PancakeSwap v3・Uniswap v3 を跨ぐ）が 1 日数回、1 回 0.1〜数ドルで出る見込み。
- 出なければ「BSC は裁定の競争が激しく、この標本窓では取れない」を notes に残し、窓を広げるか対象（清算・keeper）へ移す。earners は scout の自動記録（未確認）なので、Opus が receipt で確かめる前提。

## 前後で比べる指標
- 前：dex_swap scout 4 本（arbitrum/base/optimism/polygon）の earners 合計。BSC は 0 件。
- 後：ds_scout_dex_swap_bnb の earners 件数・est_profit_usd_24h 合計・positive/analyzed・errors・suspicious_skipped。
- 判定：BSC で 2 回連続 earners 1 件以上かつ est_profit_usd_24h ≥ 0.05 のアドレスが出たら「BSC の裁定はまねる候補」。positive=0 が 3 回続けば bad（窓か対象を変える）。
