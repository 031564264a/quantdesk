# ds_scout_forensics_unichain（DeepSeek 作り手、2026-12-15 08:32 JST、new_scout）

## なぜ
判定役（08:20）の指示どおり、u_earner_follow で plausible の unichain-0x2ab62fc2（150 件・+16.65 ドル・selectors 0x44852024 / 0x3df04d71・トークン 0x078d78… と 0x15d0e0…）の完全なアドレスと関数の内訳を確かめる scout が無い（unichain の forensics 記録は 0 件）ため作る。Unichain の直近ブロックの swap tx の receipt で ERC-20 Transfer（topic0 0xddf252ad…）を実価格で精算し、繰り返しプラスを出している送信者・呼び出し先を notes/earners に載せる。

## まねる相手（根拠）
u_earner_follow の unichain-0x2ab62fc2（plausible・150 tx・net_sum +16.65 ドル・positive_share 0.473・selectors 0x44852024 / 0x3df04d71・top_tokens 0x078d782b760474a361dda0af3839290b0ef57ad6・0x15d0e0c55a3e7ee67152ad7e89acf164253ff68d・top_peers 0x1f98400000000000000000000000000000000004・0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3）。scout なので調べるイベント：research/unichain の eth_getBlockByNumber(full) で拾った tx の eth_getTransactionReceipt 内 ERC-20 Transfer ログ（topic0 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef）を coins.llama.fi の unichain 価格（ネイティブは coingecko:ethereum、無ければ api.geckoterminal.com の WETH）で換算。

## 試運転の結果
```
{"chain": "unichain", "errors": 0, "earners": [], "opportunities": 0, "est_net_usd": 0, "positive": 0, "blocks_scanned": 22, "scanned_txs": 364, "sampled_txs": 182, "priced_txs": 2, "tokens_seen": 2, "tokens_priced": 2, "window_blocks": 22, "latest_block": 66542744, "avg_block_sec": 1.0, "sampling_ratio": 2.0, "scale_to_24h": 7854.5, "native_price_usd": 1382.59, "elapsed_sec": 45.4}

```

# ds_scout_forensics_unichain（新規 scout、2026-12-15）

## 仮説
Unichain の DEX スワップ tx で、送信者または呼び出し先のトークン正味増減（receipt の Transfer × DefiLlama 実価格）から送付ネイティブと実測ガスを引いた額が繰り返しプラスになるアドレスがいるはず。u_earner_follow の unichain-0x2ab62fc2 は plausible（150 tx・+16.65 ドル・プラス率 0.473・selectors 0x44852024 / 0x3df04d71・top_tokens 0x078d78…（USDC）と 0x15d0e0…）だが、ノートは短縮アドレスで完全なアドレスと関数の内訳が無い。判定役（notes/judge/latest.md、08:20）の指示に従い、この手口を unichain で測る。

## 測り方
- 中継 research/unichain で直近 40 ブロックの tx（input あり・to あり）を読み、最大 200 件の receipt を取る（時間予算 25s/45s で打ち切り）。
- receipt の ERC-20 Transfer（topic0 0xddf252ad…）から tx.from と tx.to のトークン別正味増減を出し、coins.llama.fi の unichain:<token>（ネイティブは coingecko:ethereum、無ければ geckoterminal の unichain WETH）で USD 換算。
- 送信者は「−送付ネイティブ−実測ガス（gasUsed×effectiveGasPrice＋l1Fee）」、呼び出し先は「＋受け取ったネイティブ」。トークン契約自身と Uniswap v4 PoolManager（0x1f9840…0004）・ゼロアドレスは除外。
- 窓内で 2 件以上・利益プラスのアドレスを、窓のブロック時間で 24 時間に換算して上位 10 件を earners に返す（count_window・window_blocks・scale_to_24h を残す）。

## 数字（前→後で比べる）
- unichain の notes/earners 件数：0（unichain の forensics 記録なし）→ 1 以上
- unichain-0x2ab62fc2 の完全アドレス・selector の確認：無し → 有り（u_earner_verify の unichain 判定 0→1 以上）
- priced_txs（価格と decimals が両方取れた tx）：0 → 20 以上
- errors：0 から。3 回続けて 5 以上なら RPC・価格の取得先を見直す

## 結論の見込み
同型の ds_scout_forensics_optimism は 2 人の反復稼ぎ手を出した。unichain でも router 経由の送信者か bot 契約のどちらかで反復プラスが見つかる見込み。positive_share が 5 割未満なら copyable にはならない（u_earner_verify → u_earner_follow の判定に任せる）。

## 落とし穴
- プール契約を「呼び出し先」として拾うと LP 手数料を利益と誤認する（偽の稼ぎ手。demote された ds_scout_dex_swap_* の失敗）。今回はトークン契約・v4 PoolManager・ゼロを除外したが、v2/v3 プールが残れば verify で thin になる。
- 窓が約 40 秒と短いので 24 時間換算は大きめに出る。count_window・profit_window_usd・window_blocks・scale_to_24h を残し、verify が実額で確かめる前提。
- DefiLlama が unichain の価格を持たないトークンは unpriced として tx ごと除外する（過大評価を避ける）。割り込み・署名・送金はしない。
