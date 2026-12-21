# cx_base_eurc_flash_settlement（Codex 作り手、2026-12-21 09:17 JST）

## なぜ
BaseのMoonwellで清算者が1人しかいない市場を対象に、同じ借り手から300秒以上残った小口清算を2回取得した相手の資金精算を調べます。既存の清算実行単位との重複を避け、Morphoへの返済後に実際に残ったWETHとガス代を照合する受領書解析に限定します。

## まねる相手（根拠）
u_liq_missed / status/markets.json（根拠c）comp2_base_0x628ff6、清算者 0x82732709c04c243fb3d744be009748157cad7a45、24h 4件・市場純益0.04 USD。実行先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、selector 0x51d1ebd6、Moonwell 0x628ff693426583d9a7fb391e54366292f509d457 liquidateBorrow(address,uint256,address)、Morpho flashLoan(address,uint256,bytes)、V3 0xb57bdfdb5fe848f999b45a868131a50b2ebe1755 swap。証拠 0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896、0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1。解析手順 notes/sources/nomipoyo.md。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"mode": "receipt_forensics", "market": "0x628ff693426583d9a7fb391e54366292f509d457", "peer": "0x82732709c04c243fb3d744be009748157cad7a45", "observed_step": 0, "inspected": 0, "reconciled": 0, "unread_count": 0, "pending": 0, "head_gap": null, "rpc_calls": 3, "failures": ["ReadTimeout:HTTPConnectionPool(host='127.0.0.1', port=8545): Read timed out. (read timeout=4"], "recent": [], "sim_ok": false, "sim_net_usd": null,

```

# Base EURC 小口清算のフラッシュ返済後の精算

## 仮説
Moonwellの同じ借り手に対するEURC担保・WETH債務の小口清算で、Morphoから借りたWETHを全額返済しても換金差額が残る。300秒以上残った証拠が2件あり、速度以外の要因を調べる価値がある。

## 変更前
市場の24時間集計は清算4件、清算者1人、純益0.04ドル。証拠2件は各0.021ドル。記載された換金出力から返済額を引いた差額はそれぞれ14,275,028,350,263 wei、14,312,412,524,298 wei。いずれもガス控除前の計算値で、受領書の独立照合は未実施。

## 測定方法
提示された2取引を最初に解析し、その後は対象市場のLiquidateBorrowを900ブロックずつ読む。Morphoの貸出・返済、Moonwellへの支払い、EURCの売却、指定V3プールからのWETH受領をログ順に突き合わせる。実行者・清算者・送信者の間の移動を相殺し、L2実行ガスとL1料金を控除する。別の受取人への送金、他資産の増減、wrap、料金欠損は未解決として記録する。

## 変更後に比べる指標
24時間ごとに解析件数、受領書照合成功率、WETH純増、ガス控除後の観測差額、外部受取人への流出件数、未取得件数、RPC呼び出し数を比較する。既存のEURC清算単位と証拠取引が重なる場合は利益を重複計上しない。

## 判定上の制約
今回はbot-tx-forensicsの観測単位。内部ネイティブ送金の追跡、借り手の過去の健全度、本番取引のstate override試算は未実施。受領書照合のみで利益を確定せず、positiveとopportunitiesは0、競争結果はunknownとする。本番契約とintentsは生成しない。既存単位の内部実装は提示されていないため、解析内容の完全な重複確認は未実施。コードの実行検証も行っていない。
