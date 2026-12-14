# ds_scout_earners_bsc_celo_mantle（DeepSeek 作り手、2026-12-14 16:55 JST、new_scout）

## なぜ
notes/earners には BSC（Venus 清算だけ）・Celo・Mantle の稼ぎ手の記録がほぼ無く、まねる根拠を作る先としてここが一番薄い。Swap ログの sender を数え、ERC20 の出入りが両側そろった取引だけで実価格×実測ガスから純益を出す scout を作り、判定役が確かめられる候補を出す。

## まねる相手（根拠）
scout のため根拠は why に記載（調べるイベント：Uniswap V3 型 Swap 0xc42079f9… と V2 型 0xd78ad95f… の topics[1]=sender、対象チェーン bsc/celo/mantle）。測り方は notes/earners/polygon-0xafd2e429.md（両側そろった取引だけを数えて +299.99 ドル/24h と出た手法）と notes/problems.md P14（one_sided 除外・価格 confidence 0.9 以上・1 取引 2,000 ドル超を除外）に合わせた。

## 試運転の結果
```
{"errors": 0, "opportunities": 31, "est_net_usd": 0, "positive": 0, "earners_listed": 0, "earners": [], "latest": {"chains": {"bsc": {"head": 139261426, "span": 30, "window_sec": 13, "logs": 665, "senders": 62, "repeat_senders": 29, "priced_txs": 0, "positive_txs": 0, "error": null, "extrapolation_factor": 60.0}, "celo": {"head": 85334167, "span": 10, "window_sec": 9, "logs": 6, "senders": 1, "repeat_senders": 1, "priced_txs": 0, "positive_txs": 0, "error": null, "extrapolation_factor": 60.0}, "

```

# ds_scout_earners_bsc_celo_mantle（2026-12-14 17:10 JST 作成、DeepSeek・scout）

## 仮説
notes/earners は base・polygon・arbitrum・optimism・avalanche に偏り、BSC は Venus 清算の 1 件、Celo・Mantle は 0 件。稼ぎ手の候補の母数が足りない（P12・P14）ので、記録の無いチェーンから先に埋める。Swap の sender を数える方法は polygon で本物（polygon-0xafd2e429、+299.99 ドル/24h、判定 plausible）を拾えているので、同じ測り方を別チェーンへ広げるのは 0→1 ではない。

## 方法（何を調べるか）
- イベント：Uniswap V3 型 Swap（topic0 0xc42079f9…、topics[1]=sender, topics[2]=recipient）と V2 型 Swap（0xd78ad95f…、topics[1]=sender）。BSC=PancakeSwap V3、Celo=Uniswap V3、Mantle=Agni 等の V3 フォークが同じ topic を使う。
- 直近 30/40/60 ブロックを eth_getLogs 1 回で取り、sender ごとに数える。3 回以上出た sender だけ receipt を最大 2 件取る。
- 純益 = receipt の ERC20 出入り（送信者視点）を coins.llama.fi の実価格（confidence 0.9 以上）× トークンの decimals（オンチェーンで確認）で USD 化し、実測ガス（effectiveGasPrice × gasUsed × ネイティブ価格）を引く。
- 片側だけの入金（one_sided）は数えない。1 取引の受取 2,000 ドル超は除外（P14 の誤り対策）。価格・decimals が取れないトークンを含む取引は捨てる（推測しない）。
- count_24h は窓の実測回数 × 外挿係数（上限 60 倍）。過大外挿はしない。

## 測定と前後で比べる指標
- 前：BSC の earner ノート 1 件（Venus 清算）、Celo・Mantle 0 件、3 チェーンの priced_txs は未計測。
- 後（3 回の中央値で見る）：priced_txs（目標 10 以上）、earners_listed（1 件以上）、est_profit_usd_24h が 5 ドル以上の候補数、errors。
- 悪い印：priced_txs 0 が 3 回連続、getLogs_failed / no_native_price が 3 回連続 → 中継の対応チェーン・ログ上限を疑い、報告して止める。

## 結論の見込み
BSC は PancakeSwap V3 の Swap が窓あたり数百件あるので sender の繰り返しは拾える見込み。ただし Swap の sender には裁定 bot のほかルーター経由の一般利用者も混ざる。両側そろった取引だけ・中央値プラスだけに絞っても、判定役の u_earner_verify で one_sided / overstated になるものは残るはず。scout の数字は「未確認」として扱い、そのまま単位を作らない（判定役の確認が先）。

## 取れなかった記録（次回以降の重複探索を防ぐ）
- 窓を広げると eth_getLogs の結果上限で落ちる可能性がある（落ちたら窓を半分にして再試行し、latest.chains.<chain>.error に残す）。
- Celo・Mantle は V3 フォークの出来高が薄く、窓あたりの Swap が 30 件を切る可能性がある。その場合 count_24h の外挿は 60 倍で頭打ちにし、est_profit_usd_24h を過大に出さない。
