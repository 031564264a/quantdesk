# ds_scout_leftover_fork_liquidators（DeepSeek 作り手、2026-12-14 23:55 JST、new_scout）

## なぜ
notes/earners/mantle-0x9208b0db.md と mantle-0x71e0ea4c.md で、Aave v3 互換プール（0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）の LiquidationCall を同じ清算者が繰り返している実例が確認できたため、同じイベントをまだ見ていない Aave フォーク系チェーン（bsc・linea・zksync・gnosis・celo）の research レーンで調べる。判定役の指示どおり、担保と債務の両方が llama の実価格で取れ、1 取引の推定純益が 0.05 ドル以上で、同じ清算者の証拠取引が 2 件以上あるものだけを earners に残す。

## まねる相手（根拠）
scout のため why に記載（notes/earners/mantle-0x9208b0db.md・mantle-0x71e0ea4c.md の Aave v3 互換清算、呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3 の LiquidationCall）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 2, "earners": [], "earners_count": 0, "logs_seen": 0, "blocks_scanned": 15000, "chains_ok": 5, "liquidators_seen": 0, "candidate_liquidators": 0, "receipts": 0, "priced_groups": 0, "unpriced_events": 0, "tokens_priced": 0, "window_blocks": 5000}

```

# ds_scout_leftover_fork_liquidators（仮説・測定・結論の見込み）

## 仮説
- notes/earners/mantle-0x9208b0db.md と mantle-0x71e0ea4c.md に、Aave v3 互換プール 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3 の LiquidationCall を同じ清算アドレスが繰り返す記録がある（19 回・73 回、ガス控除後は小幅マイナス）。
- 同じ LiquidationCall を、既存の ds_scout_leftover_liq が記録した mantle・optimism 以外の Aave フォーク系チェーン（bsc・linea・zksync・gnosis・celo）で調べ、ガスが安く清算ボーナスが残る反復清算者を見つける。
- 型は notes/sources/nomipoyo.md の liquidation-leftovers（大手が取り切らないマイナー市場の取りこぼし）に沿う。

## 測定方法
- research レーンで各チェーンの直近 5,000 ブロック（2,500×2）を eth_getLogs（topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286）。
- receipt で gasUsed・effectiveGasPrice を取得。担保・債務のトークン価格と decimals は coins.llama.fi/prices/current の実価格。
- 1 取引の純益 = 担保受取量×担保価格 − 債務返済量×債務価格 − 実測ガス（USD）。担保・債務のどちらかが unpriced の取引は数えない。
- 同じ清算者アドレスで、1 取引 0.05 ドル以上の純益がある取引が 2 件以上、かつ証拠取引を 2 件以上。
- 24 時間値は観測窓の秒数で按分（窓が 1 時間未満なら最大 24 倍に頭打ち）。証拠取引は最大 5 件。

## 結論の見込み
- 平常時は 0 件でも異常ではない。急落時にマイナーな Aave フォークへ清算が集中した時、2 件以上の反復清算者が出る見込み。
- 片側 unpriced や 0.05 ドル未満の dust を除くので、notes/earners に thin を増やさない。

## 前後で比べる指標
- 変更前：新規 scout なし（earners_count 0、evidenced_earners 0）。
- 変更後：earners_count（0 → 1 以上）、evidence_tx>=2 を満たす earner 数（0 → 1 以上）、est_net_usd、errors、logs_seen。
- 既存 ds_scout_leftover_liq（mantle・optimism）とはチェーンが重ならない。

