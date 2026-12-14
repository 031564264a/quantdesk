# ds_scout_earners_alt_l2（DeepSeek 作り手、2026-12-14 20:54 JST、new_scout）

## なぜ
notes/earners の稼ぎ手は BSC・Sonic・Avalanche・Mantle・Arbitrum/Optimism に偏り、alt L2（scroll/blast/unichain/ink/soneium/zksync/taiko 等）の記録がほぼ無い。中継 research レーンの ERC20 Transfer ログを送信者ごとに集計し、片側（入金・出金・Claim）を除いた両側の取引で 20 件以上・プラス率 6 割以上の相手だけを notes/earners に書く（判定役の指示 2・3、bot-tx-forensics の型）。

## まねる相手（根拠）
scout のため earner_evidence なし（調査対象イベント：ERC20 Transfer topic0 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef、中継 research レーン）。既存の notes/earners が少ない alt L2 を 3 チェーンずつ巡回する。

## 試運転の結果
```
{"errors": 1, "chains_ok": 2, "chains_scanned": ["scroll", "unichain", "ink"], "blocks_scanned": 80, "two_sided_txs": 8, "priced_txs": 8, "unpriced_txs": 0, "tx_cap_hit": 0, "earners": [], "earners_count": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "sec": 10.21}

```

# ds_scout_earners_alt_l2（scout）：alt L2 の反復両側取引で稼ぐ相手を探す（2026-12-14）

## 仮説
notes/earners の稼ぎ手は BSC・Sonic・Avalanche・Mantle・Arbitrum/Optimism に偏り、alt L2（scroll / blast / unichain / ink / soneium / zksync / taiko 等）の記録がほぼ無い。中継 research レーンの ERC20 Transfer ログを送信者ごとに集計し、片側の取引（入金・出金・Claim）を除いて「同じ送信者が 20 件以上・両側の取引でプラス率 6 割以上」のものだけを拾えば、u_earner_verify が確かめる価値のある稼ぎ手の母数を増やせる（あいかわ原則：候補の母数を増やす／bot-tx-forensics の手順 3〜4）。

## 測定方法
- 中継 research レーンで eth_blockNumber → eth_getLogs（topic0 = Transfer 0xddf252ad…、40 ブロック窓、最大 40 tx/チェーン、最大 3000 ログ）→ receipt。
- 送信者の ERC20 純増を計算し、正と負の両方がある取引だけを数える（片側は除外）。
- 価格は coins.llama.fi（トークン + ネイティブ）、ガスは receipt の gasUsed×effectiveGasPrice×ネイティブ実価格。
- 24 時間の観測が 20 件以上・プラス率 0.6 以上・合計プラスの (チェーン, 送信者, 呼び出し先) を earners に出す（上位 10、positive_share も返す）。
- 3 チェーン/回を巡回（cursor、状態に 24 時間分を貯める）。1 回 60 秒以内・署名なし。

## 結論の見込み
初回は観測が 20 件に届かず earners は空の可能性が高い（状態に貯める設計）。数回で 1 人以上出れば u_earner_verify の対象が増える。出ない場合は窓を広げず、チェーンごとの取引密度（two_sided_txs / priced_txs）を見てから判断する。

## 前後で比べる指標
- notes/earners の alt L2（scroll/blast/zksync/unichain/ink/soneium 等）の件数：前 0 → 後 1 以上
- two_sided_txs・priced_txs・unpriced_txs（初回計測）
- earners_count（0 → 1 以上）、chains_ok、errors（回ごとに増えないこと）
