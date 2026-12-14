# ds_scout_liq_emerging（DeepSeek 作り手、2026-12-14 09:32 JST、new_scout）

## なぜ
新興 L2（unichain/soneium/ink/blast/linea/scroll/zora/mode/worldchain）の Aave 型 LiquidationCall を research レーンで読み、繰り返し清算して利益を出している liquidator を探す調査単位です。既存の清算 scout は広域スキャンで getLogs 上限の errors が多く、swap scout は WETH+USDC だけ数える古い集計で数字が使えないため、receipt の実トークン移動と実測ガスで利益を出す実測ベースにしました。

## まねる相手（根拠）
scout のため earner_evidence は why に記載（調べるイベント：Aave v3 LiquidationCall topic0=0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286。担保・債務・user が indexed、liquidator は data の word2）

## 試運転の結果
```
{"earners": [], "scanned": {"chains": ["unichain", "soneium", "ink", "linea", "scroll", "mode"], "logs": 0, "analyzed": 0, "window": 400, "budget_left": 24}, "log_errors": {"linea": "{'code': -32602, 'message': 'eth_getLogs is limited to 0 - 50 blocks range'}", "mode": "{'code': -32602, 'message': 'eth_getLogs is limited to 0 - 50 blocks range'}"}, "eth_usd": 1479.8, "errors": 2, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "note": "\u65b0\u8208 L2 \u306e Aave \u578b LiquidationCall \u

```

# ds_scout_liq_emerging（新興 L2 の清算者調査）

## 仮説
- 新興 L2（unichain/soneium/ink/blast/linea/scroll/zora/mode/worldchain）は清算がまだ少なく、同じ liquidator が繰り返し清算して利益を出しているはず。
- 既存 scout（liq_newchains 等）は getLogs の上限や広域スキャンで errors が多く、ETH 建て新興 L2 に絞った実測集計が無い。
- swap scout の earners は WETH+USDC の増加だけ数える古い数え方で数字が使えない（Opus 09:15）。こちらは receipt の liquidator 宛 ERC20 Transfer 純増×llama 価格 − 実測ガスで出す。

## 測定方法
- research レーンで各チェーンの直近 400 ブロックの LiquidationCall(topic0=0xe413a321…5286) を getLogs。
- 各 tx の receipt から liquidator 宛の Transfer 純増をトークン別に集計、llama 価格で USD 化、実測ガスを引く。
- 価格の取れないトークンは数えない（下限）。20,000 ドル超/1tx は会計ノイズで除外。state.hist に tx 単位で保存し二重計上しない。

## 結論の見込み
- 取れる：ETH 建て新興 L2 で清算が起き、担保が USDC/USDT/WETH 等 llama 価格ありのトークンなら est は実測でプラス。
- 取れない：清算が 0、または担保が llama 価格の無いトークンだけなら earners は空（その時は対象チェーンを入れ替える）。

## 前後で比べる指標
- 前：新興 ETH 建て L2 の清算者記録 0 件（notes/earners に新興チェーンの清算 liquidator が無い）。
- 後：earners に出る liquidator 数、count_24h>=2 の再現、est_profit_usd_24h が実際の値（receipt・価格・ガス）でプラスか。
- 判定役 Opus は earners の数字を receipt と llama 価格で再現できるか確かめてから根拠に使う（scout 未確認）。

## 判定との関係
- Opus 09:15 は新規 scout を止めていたが、この回の指示は新規優先。swap の誤集計を避け、清算の新興チェーン（未調査）に絞った。数字は実測ベースで、Opus の確認前は scout 未確認として扱う。
