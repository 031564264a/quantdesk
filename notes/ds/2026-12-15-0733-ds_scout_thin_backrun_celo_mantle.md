# ds_scout_thin_backrun_celo_mantle（DeepSeek 作り手、2026-12-15 07:33 JST、new_scout）

## なぜ
Celo と Mantle は thin-pool backrun の稼ぎ手記録が無く、薄いプールの歪みを拾う scout が未整備。既存の thin-pool-backrun 型（notes/sources/nomipoyo.md）と bsc の実測（notes/earners/bsc-0x19454da6.md 等）を同じ手順で Celo/Mantle に広げ、逆方向 Swap の後続送信者を稼ぎ手候補として記録する。

## まねる相手（根拠）
scout のため why に記載。参考: notes/sources/nomipoyo.md（thin-pool-backrun 型）、notes/earners/bsc-0x19454da6.md・bsc-0x29969301.md・bsc-0x306cd1b6.md（同一ブロックの逆方向 Swap 後続送信者）

## 試運転の結果
```
{"opportunities": 4, "est_net_usd": 0.7263, "positive": 1, "errors": 0, "chains_scanned": ["celo", "mantle"], "earners": [{"chain": "celo", "address": "0xe5036100b4a32b83d5e1997d403ce64a4c7f7324", "contract": "0x78b388f3f56bc39b4d524f72cadf0cd3eb72a102", "method": "thin-pool-backrun: pool 0xf55791afbb35ad42984f18d6fe3e1ff73d81900c \u3067\u9006\u65b9\u5411 Swap \u306e\u5f8c\u7d9a tx\uff08selector 0x948fa2ed \u2192 0x78b388f3f56bc39b4d524f72cadf0cd3eb72a102\uff09", "count_24h": 288, "est_profit_us

```

# ds_scout_thin_backrun_celo_mantle（2026-12-15）

## 仮説
- Celo と Mantle は thin-pool backrun の稼ぎ手記録が無い。薄いプールに大口 Swap が入った直後、同一ブロック〜2ブロック以内に別アドレスが逆方向 Swap で戻している取引を拾えば、notes/earners に新しい稼ぎ手候補を追加できる。
- 型は notes/sources/nomipoyo.md の thin-pool-backrun（実在の稼ぎ手の記事）。bsc の実測（notes/earners/bsc-0x19454da6.md 等）と同じ、逆方向 Swap の後続送信者を見る。

## 測定方法
- research レーンで Celo/Mantle の直近60ブロックを最大30ブロックずつ eth_getLogs。topic0 は Uniswap V2/V3 の Swap。
- 同じプールで、前の Swap と逆方向・別 tx・2ブロック以内の後続 Swap を候補にする。
- 後続 tx の from を稼ぎ手候補とし、receipt の Transfer から候補アドレスのトークン純増減を出し、coins.llama.fi の実価格と token decimals、実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）で純益を推定する。
- 60ブロックの窓を24時間に拡大（上限288倍）して count_24h と est_profit_usd_24h を出す。

## 結論の見込み
- ヒットすれば、Celo/Mantle の thin-pool backrun 稼ぎ手が notes/earners に入り、次回の new_unit の根拠になる。
- ヒットしなければ「Celo/Mantle ではこの窓で薄いプールの逆方向バックランが観測されない」という取れなかった記録になる。

## 前後で比べる指標
- notes/earners の Celo/Mantle の thin-pool backrun 記録: 前 0 件 → 後 1 件以上。
- opportunities、positive、errors、earners の est_profit_usd_24h。

