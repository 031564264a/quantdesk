# ds_scout_bridged_lag_fantom_avalanche（DeepSeek 作り手、2026-12-15 14:32 JST、new_scout）

## なぜ
ブリッジで 1:1 に作られる資産の薄いプールが本拠地価格からずれる型（bridged-asset-lag）を、まだ調べていない fantom と avalanche で探す scout。中継 research レーンで 0x0 からの mint（Transfer）と V2/V3 の Swap ログを読み、その tx の receipt から送信者の ERC20 正味増減 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス を出して、繰り返しプラスのアドレスを返す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載。型の出典は notes/sources/nomipoyo.md（bridged-asset-lag、試験中の型）。同じ測定法の ds_scout_bridged_lag_celo_gnosis は celo で 0x1bd2dc6c90cafb3fb8e77c19042401ea0406e076（contract 0xcd04cc0cdac9031cd85f4b54562b5c0bb5b6bf38）と 0x94dcd374511ae9372196d58a8bdf488d20976c4a（contract 0xa6f999336dde2df3b69b1140063a8009b67409c1）の Swap 送信者を notes/earners に記録済み。既存の ds_scout_bridged_lag_*（celo・gnosis・linea・scroll・sonic・mantle・unichain・zksync・ink・soneium）が見ていない fantom・avalanche へ同じ手口を広げる（0→1 ではない）。

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": 0.101, "positive": 1, "errors": 1, "earners": [{"chain": "fantom", "address": "0x734c6d8ad360dee39a72f63641da9574e1421396", "contract": "0xf491e7b69e4244ad4002bc14e878a34207e38c29", "method": "bridged-asset-lag \u578b\u306e Swap \u9001\u4fe1\u8005\uff080x0 \u304b\u3089\u306e mint \u3092\u53d7\u3051\u305f\u30d6\u30ea\u30c3\u30b8\u8cc7\u7523\u306e\u8584\u3044\u30d7\u30fc\u30eb\u3067\u306e Swap\u3002\u9001\u4fe1\u8005\u306e ERC20 \u6b63\u5473\u5897\u6e1b \u00d7 D

```

# ds_scout_bridged_lag_fantom_avalanche（bridged-asset-lag 型・fantom / avalanche）

## 仮説
ブリッジで 1:1 に mint される資産は本拠地と同じ価値のはずだが、過疎チェーンのプールは薄く、価格が遅れる・ずれたままになる（notes/sources/nomipoyo.md の型）。同じ測定法の ds_scout_bridged_lag_celo_gnosis は celo で 2 人の Swap 送信者（0x1bd2dc6c…／contract 0xcd04cc0c…、0x94dcd374…／contract 0xa6f99933…）を拾った。まだ調べていない fantom と avalanche にも同じ稼ぎ手がいるはず。

## 測定方法
1. 中継 research レーンで直近の 0x0 からの Transfer（mint）を読み、ブリッジ資産（wrapped native を除く）を列挙。窓は fantom 240 ブロック・avalanche 120 ブロック、mint が 0 なら 4 倍まで広げる（上限 1,500 ブロック）。
2. 同じ窓の Swap（V2 0xd78ad95f… / V3 0xc42079f9…）の tx を最大 8 件取り、tx と receipt を読む。
3. 送信者の ERC20 正味増減 × DefiLlama 実価格（coins.llama.fi）− 送付ネイティブ（wrapped native 価格）− 実測ガス（gasUsed × effectiveGasPrice × ネイティブ価格）。decimals は eth_call で読み、state にキャッシュ。
4. 正味プラスの送信者を earners に返す（count_24h は 288 倍を上限にした 24h 換算、順位は window 内の実額で付ける）。

## 結論の見込み
fantom は Sonic 移行で流動性が薄く、avalanche は BTC.b などブリッジ資産が多いので、celo と同型の Swap 送信者が見つかる可能性がある。ただしブリッジ mint は数分の窓では 0 のこともあり、その場合は早期に return して RPC を食わない。

## 前後で比べる指標
- notes/earners の fantom・avalanche の記録数（作成前 0 → 後 N）
- earners 数（特に count_window ≥ 2 の反復）、priced_txs、unpriced_txs、errors
- u_earner_verify が receipt で plausible と判定できるか
- 3 回連続で mint_logs 0 / priced_txs 0 / errors 増なら DISABLED を提案

