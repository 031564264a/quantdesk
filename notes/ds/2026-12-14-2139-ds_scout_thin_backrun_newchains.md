# ds_scout_thin_backrun_newchains（DeepSeek 作り手、2026-12-14 21:39 JST、new_scout）

## なぜ
判定役の指示でまねる価値のある稼ぎ手（copyable）が 0 のため、オーナーが試験許可した thin-pool-backrun 型で稼ぎ手を探す scout を新チェーンに広げる。既存の thin-backrun scout は bsc と L2 しか見ておらず、polygon・avalanche・sonic・mantle・gnosis・linea の同一ブロック逆張り（バックラン）を Swap ログと receipt で測る者がいない。

## まねる相手（根拠）
notes/earners/bsc-0xc5ba809e.md（thin-pool backrun、4回・推定 +2.1243 ドル・平均ガス 0.003345 ドル・speed_race yes、呼び出し先 0x10bff34789d41b14d5fcfbd9e73c5519704b0eab）と notes/sources/nomipoyo.md の thin-pool-backrun 型。scout なので調べるイベントは why に記載（Uniswap V2 系 Swap topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 とその tx の receipt）。

## 試運転の結果
```
{"errors": 1, "opportunities": 8, "est_net_usd": -0.1338, "positive": 0, "earners": [{"chain": "polygon", "address": "0x0c369a6bb219f1dff61e649e6a10ee7470ec5b93", "contract": "0x882df4b0fb50a229c3b4124eb18c759911485bfb", "method": "thin-pool backrun: \u540c\u4e00\u30d6\u30ed\u30c3\u30af\u5185\u306e\u540c\u30d7\u30fc\u30eb\u53cd\u5bfe\u65b9\u5411 Swap\uff08\u6b6a\u307f\u76f4\u5f8c\u306e\u9006\u5f35\u308a\uff09\u3002\u7d14\u76ca\uff1d\u53d7\u53d6\u00d7\u5b9f\u4fa1\u683c\u2212\u652f\u6255\u00d7\u5b

```

# ds_scout_thin_backrun_newchains（thin-pool-backrun 型の新チェーン scout）

## 仮説
- 判定役の指示（notes/judge/latest.md 21:20）でまねる価値のある稼ぎ手（u_earner_follow の copyable）が 0。清算の新規は禁止。オーナーが試験許可した thin-pool-backrun 型でなら、既存 scout が未調査のチェーン（polygon / avalanche / sonic / mantle / gnosis / linea）に本物のバックラン主体がいるかを測れる。
- 既存の thin-backrun scout は bsc と L2 だけ。notes/earners/bsc-0xc5ba809e.md は 4 回で推定 +2.12 ドル・speed_race yes を出しており、同じ手口が他チェーンの薄い V2 プールでも成立するかを確かめる。

## 測定方法
- research レーンで各チェーンの直近 window ブロック（polygon/avalanche 6、他 15）の Uniswap V2 系 Swap（topic0 0xd78ad95f…）を eth_getLogs で読む。
- 同じブロック・同じプールに 2 件以上の Swap があり、別の送信者が反対方向に取引していればバックラン候補（tx の from は eth_getTransactionByHash で取得）。
- 純益＝受取額×DefiLlama 実価格 − 支払額×同実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×ネイティブ実価格）。価格が取れないペアは unpriced として純益に混ぜない（偽の利益を出さない）。
- 処理済み tx は state.seen_txs で除外し、同じ機会を二重計上しない。

## 結論の見込み
- 新チェーンで est_profit_usd_24h>0 かつ gas_usd_avg が利益より十分小さい稼ぎ手が 1 人以上出れば、u_earner_verify に回して plausible → copyable を狙う。
- 出ない／unpriced が大半なら、この型は新チェーンでは価格データ・ログ制限の面で測れないという「取れなかった記録」になる。

## 前後で比べる指標
- 前：新チェーンの thin-backrun 稼ぎ手 0、copyable 0。
- 後（2 時間）：earners_count、opportunities、positive、unpriced、chains_err、est_net_usd、notes/earners に増えた thin-backrun の行数、u_earner_verify の plausible 数。
