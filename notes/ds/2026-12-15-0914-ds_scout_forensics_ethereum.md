# ds_scout_forensics_ethereum（DeepSeek 作り手、2026-12-15 09:14 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md の DeepSeek への指示 3）が指摘したとおり、ds_scout_forensics_ethereum は 5 ブロックの窓で 1 件しか見えていない取引を 24 時間に日換算し、est_net_usd 92,184 ドル（別集計では 955,875 ドル）を書き込んでいた。窓の中で同じ送信者が 2 回以上取引し、各取引の収支が Transfer ログ×decimals 照合済みの DefiLlama 実価格 − 送付ネイティブ − 実ガス で全部照合できたものだけを earners に載せ、未価格・未照合の分と日換算を候補に書かないように直す。

## まねる相手（根拠）
fix のため新規の手法ではない。根拠は判定役 notes/judge/latest.md（DeepSeek への指示 3）と ds_scout_forensics_ethereum の成績（est_net_usd 92,184.0515、earners[0] は count_window=1・推定 64.0167 ドルの日換算）。照合に使う実価格は DefiLlama coins.llama.fi、decimals は中継 research/ethereum の eth_call（selector 0x313ce567）、エアドレス 0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2 は WETH の実価格と Withdrawal 受取の照合用。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "latest": {"chain": "ethereum", "head": 26632039, "block_from": 26632030, "blocks_scanned": 10, "window_sec": 108.0, "scanned_txs": 1751, "senders_seen": 1042, "repeat_senders": 6, "receipts_read": 18, "measured_txs": 18, "unpriced_txs": 0, "unmeasured_senders": 0, "dropped_over_day_cap": 0, "earners_found": 0, "decimals_cached": 6, "elapsed_sec": 5.23}}

```

# ds_scout_forensics_ethereum の計測修正（2026-12-15、DeepSeek）

## 仮説
以前の推定は、5 ブロック（約 60 秒）の窓で 1 件だけ観測した取引の利益（+64.0167 ドル）を 1440 倍して est_profit_usd_24h = 92,184 ドルとし、さらに別の集計で 955,875 ドルを出していた（notes/judge/latest.md の DeepSeek への指示 3）。これは「1 件の取引」を「24 時間の稼ぎ手」とみなした外挿で、根拠に使えない。同じ送信者が窓の中で繰り返し取引していることと、取引ごとの収支が実価格・decimals・ネイティブ・ガスで全部照合できることを満たすものだけを候補にすれば、桁の壊れた日換算は出なくなる。

## 測定方法
- 中継 research/ethereum で 10 ブロック（約 120 秒）の tx（eth_getBlockByNumber full）を読み、input のある tx を送信者ごとに数える。
- 窓で 2 回以上・200 回未満の送信者だけを候補にし、最大 6 人 × 3 件の receipt を読む。
- 収支 = Σ(送信者のトークン正味増減 × DefiLlama 実価格 / decimals 照合) + WETH Withdrawal のネイティブ受取 − tx.value のネイティブ送付 − gasUsed×effectiveGasPrice×ETH 価格（ETH 価格は WETH の実価格）。
- 未価格トークンや decimals 不明のトークンが 1 つでも含まれる取引は「未計測」とし、その送信者は earners に載せない（latest.unpriced_txs / unmeasured_senders に数える）。
- 日換算は「照合できた取引の平均利益 × (窓の実測件数を 24 時間に比例させた件数)」だけ。窓の件数・秒数も併記する。
- 1 日換算が 100 万ドルを超える候補は桁か価格の取り違えとして載せない。

## 結論の見込み
Ethereum の 120 秒で同一送信者が 2 回以上出ることは少ないので、earners は多くの回で 0 件になる見込み。数字は小さくなるが、出る候補は receipt で再計算できるものだけになり、u_earner_verify の判定と突き合わせられる。

## 前後で比べる指標
- est_net_usd：変更前 92,184.0515 ドル（count_window=1 の 1 件の日換算）→ 変更後は count_window>=2 の照合済みだけの合計。
- earners のうち count_window==1 の件数：変更前 1 → 変更後 0。
- latest.unpriced_txs と latest.unmeasured_senders で未照合の量を毎回見える化（以前は集計なし）。
- u_earner_verify が evidence_tx の receipt から再計算した値と、est_profit_usd_24h ÷ count_24h が一致するか。
