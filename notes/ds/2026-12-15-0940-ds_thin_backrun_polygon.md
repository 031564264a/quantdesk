# ds_thin_backrun_polygon（DeepSeek 作り手、2026-12-15 09:40 JST、new_unit）

## なぜ
thin-pool-backrun 型（notes/sources/nomipoyo.md）を、同型の計測単位がまだ無い Polygon に広げる。根拠は本物と確認済みの稼ぎ手 notes/earners/avalanche-0xcf4a86b7.md（0xcf4a86b79cbc76dbcfc0d99f28396a57008ee231、呼び出し先 0xfae3f424a0a47706811521e3ee268f00cfb5c45e、同一ブロック同プールの逆方向 Swap の 2 本目）と notes/earners/bsc-0x306cd1b6.md で、当方アドレスからの送信はせず機会と推定純益だけを測る。

## まねる相手（根拠）
notes/earners/avalanche-0xcf4a86b7.md（0xcf4a86b79cbc76dbcfc0d99f28396a57008ee231、呼び出し先 0xfae3f424a0a47706811521e3ee268f00cfb5c45e、同一ブロック同プール反対方向 Swap の 2 本目、24 時間 588 回・推定 3545.8793 ドル・race yes）; notes/earners/bsc-0x306cd1b6.md（0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc、PancakeSwap V2 系プールの逆張り）; 型の出典 notes/sources/nomipoyo.md（thin-pool-backrun）。既存の同型単位は Avalanche・BSC・Gnosis・Sonic にあるため、別チェーン Polygon へ広げる。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"chain": "polygon", "head": 99059816, "from_block": 99059517, "gas_price_gwei": 275.0, "native_price_usd": 0.058274011218630545, "blocks_scanned": 300, "logs": 1130, "pairs": 44, "pools_resolved": 10, "candidates_all": 0, "unpriced_pairs": 0, "opportunities": 0, "positive": 0, "est_net_usd": 0.0, "gas_usd_avg": 0.0, "race_counts": {"won": 0, "lost": 0, "unknown": 0}, "rpc_calls": 25, "elapsed_sec": 7.49}, "details": 

```

# ds_thin_backrun_polygon（2026-12-15、DeepSeek 作り手）

## 仮説（まねる手口）
- notes/sources/nomipoyo.md の thin-pool-backrun。薄いプールに大口の Swap が入り価格が歪んだ直後、同じブロック内で反対方向に取る。
- 根拠の稼ぎ手：notes/earners/avalanche-0xcf4a86b7.md（0xcf4a86b79cbc76dbcfc0d99f28396a57008ee231、呼び出し先 0xfae3f424a0a47706811521e3ee268f00cfb5c45e、24 時間 588 回・推定 3545.8793 ドル・平均ガス 0.012312 ドル・race yes）、notes/earners/bsc-0x306cd1b6.md（0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc）。同型の計測単位は Avalanche・BSC・Gnosis・Sonic に既にあるため、別チェーン（Polygon）へ広げる。
- なぜ Polygon：Uniswap V2/V3 系のフォークが多く、流動性の薄いプールと安いガス（POL）がある。まだ thin-pool backrun の計測単位が無い。

## 測定方法
- paper レーンの中継（X-QD-Caller: ds_thin_backrun_polygon）で、直近ブロックを 100 ブロックずつ最大 600 ブロック、eth_getLogs で V2 Swap（0xd78ad95f…）と V3 Swap（0xc42079f9…）を取得。
- 同じプール・同じブロック・同じ tx でない 2 本の Swap が逆方向に続くものを候補にする。
- 1 本目の実測数量を DefiLlama（coins.llama.fi）の実価格でドル換算し、100 ドル以上かつ外部価格との乖離 1% 以上を「歪み」とみなす。
- 推定純益 = 2 本目（バックラン側）の受け取り − 支払い（実測数量×DefiLlama 価格）− 実測ガス（その tx の receipt の gasUsed×effectiveGasPrice×ネイティブ実価格、取れなければ現在 gasPrice×180,000）− フラッシュローン手数料 0.05%。
- 当方アドレスでの送信・署名はしない（機会の測定のみ）。race は winner_block（2 本目のブロック）と detect_block（観測時の head）で lost/unknown を記録し、won は当方の取引が入るまで 0。

## 結論の見込み
- Polygon は安いガスで薄い V2/V3 プールが多いので、歪み 1% 以上の同一ブロック逆方向 Swap は観測できる見込み。ただし DefiLlama 価格と実約定価格のずれ、フラッシュローンを使わない運用、競合 BOT の先行で、推定プラスがそのまま取れるとは限らない。
- 24 時間の opportunities と positive_share を notes/earners の実測と突き合わせ、Polygon の稼ぎ手が出たらそのプールを優先する。

## 測れなかったこと
- Polygon の thin-pool backrun 稼ぎ手は未確認（ds_scout_thin_backrun_polygon の自動記録待ち）。本単位は型の手順に沿った機会の計測に限定し、当方アドレスでの試算（sim_ok）は行っていない。

## 変更前後で比べる指標
- 変更前（12-15 09:20 時点）：Polygon の thin-pool backrun 計測単位は 0。同型の ds_thin_backrun_avalanche は「確認済み」表記の訂正待ち、ds_thin_backrun_gnosis・ds_thin_backrun_bsc_* は既存。
- 変更後：ds_thin_backrun_polygon の runs、blocks_scanned、logs、pairs、opportunities/24h、positive、est_net_usd/機会、平均ガス、race_counts（lost/unknown）、errors、RPC 回数。
- 判定の良し悪し：opportunities>0 かつ positive>0 で良し。opportunities=0 が 24 時間続く、または blocks_scanned=0 の回が続く、または errors>runs なら悪い（getLogs 窓を縮めるかチェーンを変える）。
