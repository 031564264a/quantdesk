# ds_scout_forensics_ink_soneium（DeepSeek 作り手、2026-12-15 13:42 JST、new_scout）

## なぜ
notes/earners の稼ぎ手は sonic・bsc・arbitrum・optimism・ethereum に偏り、ink・soneium には DEX の反復取引を調べる scout が無い（forensics_* は 11 チェーン、thin_backrun_* も ink/soneium は未設定）。research レーンで V2/V3 の Swap ログ（topic0 0xd78ad95f…／0xc42079f9…）とその receipt の ERC20 Transfer（0xddf252ad…）を読み、1 tx ずつ分解して同じ送信者が繰り返しプラスを出している相手を探す。

## まねる相手（根拠）
scout のため根拠ノートは不要。調べるイベントは DEX の Swap（V2 系 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822、V3 系 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67）と、その receipt の ERC20 Transfer（0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef）。手順は notes/sources/nomipoyo.md の bot-tx-forensics（1 tx ずつ分解・実価格・実測ガス）。

## 試運転の結果
```
{"opportunities": 3, "est_net_usd": 1234.181, "positive": 3, "errors": 6, "earners": [{"chain": "ink", "address": "0x2f5eb3f35df41a6bfbd17faaf0130b3d4228759e", "contract": "0x9689992f5b5c09447f15906d8d11214944488341", "method": "DEX Swap \u9001\u4fe1\u8005\uff08V2/V3 Swap \u30ed\u30b0\u2192receipt \u306e Transfer \u3092 1 tx \u305a\u3064\u5206\u89e3\u3002\u9001\u4fe1\u8005\u306e ERC20 \u6b63\u5473\u00d7DefiLlama \u5b9f\u4fa1\u683c \u2212 \u5b9f\u6e2c\u30ac\u30b9\u3002\u9001\u4ed8\u30cd\u30a4\u30

```

# ds_scout_forensics_ink_soneium（2026-12-15）

## 仮説
- notes/earners の稼ぎ手は sonic・bsc・arbitrum・optimism・ethereum に偏り、ink・soneium には DEX の反復取引を調べる scout が無い（forensics_* は 11 チェーン、thin_backrun_* も ink/soneium は未設定）。
- 新興 L2 でも「同じ送信者が同じ呼び出し先へ繰り返し Swap を出し、実価格×正味増減がガスを上回る」相手がいれば、bot-tx-forensics の手順（1 tx ずつ分解）で見つかるはず。

## 測定方法（bot-tx-forensics 手順 3〜5）
- research レーンで ink・soneium の直近 300 ブロックの V2 Swap（topic0 0xd78ad95f…）・V3 Swap（topic0 0xc42079f9…）ログを取得（100 ブロックずつ、失敗時は範囲を縮小）。
- 各 tx の receipt を読み、ERC20 Transfer（0xddf252ad…）から送信者のトークン正味増減を出す（wrap/unwrap は ERC20 側で拾える。送付ネイティブは未計上と method に明記）。
- DefiLlama（coins.llama.fi）の実価格、無ければ Dexscreener の最流動プール価格で USD 化。ガスは gasUsed×effectiveGasPrice×ETH の実価格。
- 送信者×呼び出し先ごとに集計し、プラスのものだけ est_profit_usd_24h の大きい順に 10 件まで返す（notes/earners に自動で書かれる）。ウィンドウは小さいので 24h 換算は目安（exploration_only）。

## 結論の見込み
- Swap ログが取れれば、u_earner_verify が receipt で確かめられる。プラスが出る相手は「同じルーターへ同じ selector で繰り返す」形になり、L2 なのでガスは 0.001 ドル未満の見込み。
- Swap ログが 0 件なら（チェーンの DEX がまだ薄い）、その事実を「取れなかった記録」として残し、別チェーンへ移す。

## 前後で比べる指標
- 作る前：ink・soneium の notes/earners 行数 0、forensics scout の対象チェーン 11（ink/soneium を含まず）。
- 作った後：earners 件数、priced_txs、unpriced_txs、swap_logs、errors、notes/earners の新規行数。
- 良い印：earners ≥ 1 かつ priced_txs ≥ 3 かつ errors 0。悪い印：3 run 連続で swap_logs 0、または errors ≥ 10。
