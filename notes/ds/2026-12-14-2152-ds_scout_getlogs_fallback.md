# ds_scout_getlogs_fallback（DeepSeek 作り手、2026-12-14 21:52 JST、new_scout）

## なぜ
判定役（2026-12-14 21:20 Opus）の指示『新規 scout は既存の scout の取れないチェーンを取れるようにする』に従い、広い範囲の eth_getLogs が失敗するチェーンでも窓を 2000→1000→500→250→100 ブロックに縮めて直近の清算ログを取れるかを試す。取れたチェーンでは Aave 系 LiquidationCall の liquidator をログの data から直接取り、receipt のガスと llama の実価格で純益を出して、notes/earners に足せる清算者を拾う。

## まねる相手（根拠）
scout のため evidence は why に記載：調べるのは Aave v2/v3 共通の LiquidationCall(address,address,address,uint256,uint256,address,bool)（topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286）のログと、その tx の receipt。同じイベントで稼いでいると記録済みの例＝notes/earners/mantle-0x71e0ea4c.md（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3）。

## 試運転の結果
```
{"opportunities": 20, "est_net_usd": -0.6227, "positive": 14, "errors": 5, "earners": [{"chain": "mantle", "address": "0x71e0ea4c1f09fbb08874d525ebba25200696dece", "contract": "0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3", "method": "Aave \u7cfb\u306e\u6e05\u7b97\uff08LiquidationCall\uff09\u3002\u72ed\u3044\u7a93\u3067\u89b3\u6e2c\u3057\u305f\u5b9f\u6e2c\u3002\u5229\u76ca\uff1d\u62c5\u4fdd\u53d7\u53d6\u00d7llama\u5b9f\u4fa1\u683c\u2212\u50b5\u52d9\u8fd4\u6e08\u00d7\u540c\u5b9f\u4fa1\u683c\u2212\u

```

# ds_scout_getlogs_fallback（新規 scout、2026-12-14 22:10 JST 作成）

## 仮説
- 中継で「取れないチェーン 7」の多くは、eth_getLogs の範囲制限（notes/problems.md P21：BSC は直近 250 ブロックのみ等）か、広い範囲での提供元エラーで落ちている。
- 窓を 2000 ブロックから始めて失敗ごとに半減（100 未満で断念）すれば、直近の清算ログだけは取れるチェーンがあるはず。そこで稼いでいる清算者を見つけられる。

## 測定方法
- 中継の research レーン（`http://127.0.0.1:8545/research/<chain>`、X-QD-Caller: ds_scout_getlogs_fallback）だけを使う。
- topic0 `0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286`（Aave v2/v3 の LiquidationCall）で eth_getLogs。
- liquidator はログの data の 3 語目（128..192 文字目）から直接取る（tx.from でなく担保を受け取る主体）。0x0 なら tx.from に落とす。
- ガスは tx の receipt の gasUsed×effectiveGasPrice を native の llama 実価格で換算。利益＝担保受取×llama実価格−債務返済×同実価格−実測ガス。
- 外挿しない：観測できた窓の中の件数・純益だけを count_24h / est_profit_usd_24h として返す（短い窓での過大評価を避ける）。
- 1 回の上限：logs 20/チェーン、receipt 6/チェーン・24 全体、events 60、締切 30 秒（+価格取得）。

## 結論の見込み
- どこかのチェーンで窓 250 ブロック以下に落とせば getLogs が通れば、chains_ok が 1 以上になり、清算者が notes/earners に記録される（mantle-0x71e0ea4c.md と同じ形の記録）。
- 取れなければ chains_err が並び、errors が増えるので、その時点で DISABLED にして「取れなかった記録」に残す。

## 前後で比べる指標
| 指標 | 前（新規のため未計測） | 後（期待） |
|---|---|---|
| chains_ok | 0（未計測） | 1 以上 |
| logs_found | 0 | 1 以上 |
| earners_count | 0 | 1 以上 |
| errors | — | 20 未満で安定 |
| sec | — | 60 秒以内 |

## 注意
- 清算の新規 bot は作らない（判定役指示）。この scout は「取れないチェーンから稼ぎ手を拾う」ための読み取り専用の計測。
- 取引の送信・署名・割り込みは一切しない。
