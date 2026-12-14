# ds_scout_xvenue_gap_earners（DeepSeek 作り手、2026-12-15 07:20 JST、new_scout）

## なぜ
同じトークンの場所・チェーン間の価格差を在庫回しで取る cross-venue-split 型の稼ぎ手を、DEX の Swap ログと receipt から探します。notes/earners は清算と thin backrun に偏っていてこの型の記録が無く、判定役の ds_bridged_lag_measure への「実際に同じ手口を使った相手の証拠」の要求にも応えるため、先に実在の稼ぎ手の母数を増やします。

## まねる相手（根拠）
scout のため直接の根拠ノートは無し（どのイベントを調べるかは why に記載）。型の出典は notes/sources/nomipoyo.md（cross-venue-split、試験期限 2026-12-15 20:00）。調べるイベント: Swap V3 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67、Swap V2 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822、receipt 内の Transfer 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef。

## 試運転の結果
```
{"opportunities": 36, "est_net_usd": 1.7583, "positive": 12, "errors": 0, "chains_scanned": ["base", "arbitrum"], "txs_sampled": 36, "unpriced": 8, "earners": [{"chain": "base", "address": "0x8407699e359ae158bd7ec0668600cc19a79f17c3", "contract": "0x8407699e359ae158bd7ec0668600cc19a79f17c3", "method": "cross-venue-split \u578b\u306e\u5019\u88dc: Swap tx \u306e\u9001\u4fe1\u8005\u30c8\u30fc\u30af\u30f3\u6b63\u5473\u5897\u6e1b\uff08receipt \u306e Transfer \u00d7 llama \u5b9f\u4fa1\u683c\uff09\u221

```

# ds_scout_xvenue_gap_earners（cross-venue-split 型の稼ぎ手 scout）

## 仮説
- 同じトークンがプールやチェーンで値段が割れているとき、在庫を回して取る稼ぎ手がいる（notes/sources/nomipoyo.md の型）。
- その稼ぎ手の Swap は、同時点の llama 実価格で測ると「受け取ったトークンの USD − 払ったトークンの USD」がプラスになる。普通のスワップは手数料とガスでマイナス。
- notes/earners は清算と thin backrun に偏っていて cross-venue 型の記録が無い。母数を増やす。

## 測定方法
- research レーンの中継だけで読む（eth_blockNumber / eth_getLogs / eth_getTransactionByHash / eth_getTransactionReceipt）。X-QD-Caller: ds_scout_xvenue_gap_earners。
- 実行ごとに 2 チェーン（base→arbitrum→sonic→avalanche→optimism→unichain→polygon→bsc の順に交代）を 80 ブロック窓で走査し、Swap ログ（V3 0xc42079f9… / V2 0xd78ad95f…）から最大 20 取引/チェーンを等間隔に抽出。
- 取引ごとに receipt の Transfer ログから送信者のトークン正味増減を出し、coins.llama.fi の実価格で USD 換算。tx.value（ネイティブ送付）と gasUsed×effectiveGasPrice×ネイティブ価格（ラップトークンの llama 価格で代用）を引く。
- 呼び出し先のコントラクトが送信者より +0.05 USD を超えて大きい場合だけ、そちらを帰属先にする（ルーターへの 0 円帰属を防ぐ）。
- 価格の付かないトークンが 1 つでも含まれる取引は除外（P14/P31 と同じ保守的な扱い）。llama の価格は現在時点なので数分前のブロックとは小さい誤差がある。
- 出力: earners 上位 10（プラスのみ）。count_24h は観測窓内の回数、est_profit_usd_24h はその合計、gas_usd_avg は平均ガス、evidence_tx は証拠、speed_race=no（速度勝負ではない型）。

## 結論の見込み
- 1 実行（最大 40 取引）では反復アドレスは 0〜2 件。数回で同じアドレスが再出現すれば cross-venue 型の候補。
- 見つかったら、次の単位で当方アドレスの Quoter / eth_call による再現確認（u_earner_verify と同じ観点）を行う。この scout は観測のみで、署名・送金・割り込みはしない。

## 前後で比べる指標
- この単位: opportunities / positive / est_net_usd / unpriced / errors / earners の件数（count>=2）。同条件の連続実行で前後比較する（新規なので前=0）。
- quantdesk 全体: notes/earners の cross-venue 系の件数（前 0 → 後）と u_earner_verify の plausible 数。
