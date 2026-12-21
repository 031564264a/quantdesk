# cx_base_flash_executor_forensics（Codex 作り手、2026-12-21 09:12 JST）

## なぜ
Baseで清算者が1人しかいない市場で、同じ実行契約が300秒以上残った清算を2回取得している。既存の清算単位との重複を避け、実行契約の資金移動と別市場での反復実績を調べる偵察単位を作る。

## まねる相手（根拠）
u_liq_missed／status/markets.json の comp2_base_0x628ff6、清算者 0x82732709c04c243fb3d744be009748157cad7a45、実行契約 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、関数 0x51d1ebd6 → liquidateBorrow(address,uint256,address)、証拠取引 0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896、0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1。手順は notes/sources/nomipoyo.md の bot-tx-forensics。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 2, "latest": {"mode": "forensics_only", "sim_ok": false, "sim_net_usd": null, "calldata": {"selector": "0x51d1ebd6", "bytes": 228}, "race": "unknown", "observations": [{"tx": "0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896", "block": 72692183, "index": 21, "sender": "0xfdcda644b074f656be68567ebf4100c6b3aac0de", "known_sender": true, "liquidations": [{"market": "0x628ff693426583d9a7fb391e54366292f509d457", "liqu

```

# Base のフラッシュ清算実行契約の追跡

## 仮説

清算者 0x82732709c04c243fb3d744be009748157cad7a45 は、Morpho から WETH を借り、Moonwell の借入を清算し、担保の EURC を V3 プール 0xb57bdfdb5fe848f999b45a868131a50b2ebe1755 で WETH に戻している。同じ実行契約が別の借入市場でも小口清算を反復していれば、未調査の市場を特定できる。

## 根拠と変更前の値

u_liq_missed の comp2_base_0x628ff6 は24時間4件、清算者1人、市場推定純益0.04ドル。提示された証拠2件は同じ借り手で、いずれも300秒超、各推定0.021ドル。別市場での反復件数と内部送金を含む純増額は未測定。

## 測定方法

証拠2件を先に読み、以後は清算者と実行契約からの WETH Transfer を起点に対象の selector を照合する。LiquidateBorrow、FlashLoan、Swap、Transfer を順に記録し、前ブロックの shortfall、内部送金、L1費用を含むガスを調べる。前ブロックの値は同一ブロック内の直前状態とは区別する。内部送金や費用が欠けた回は純益を確定しない。

## 前後比較

24時間ごとに確認済み取引数、別市場数、同一換金経路の件数、WETHとnativeのガス後純増、未解決件数、RPC呼び出し数、走査遅延を比較する。初回の変更後実測値は未取得。1800秒間隔で最大900ブロックずつ読むため、走査遅延も評価対象とする。

## 判定範囲

今回の単位は bot-tx-forensics の偵察専用。既存の Moonwell 清算単位と同じ取引を実行する契約は追加しない。相手の実績は当方の機会数や試算成功数に加算しない。新しい市場が確認できた場合も、当方の同一取引の試算と換金確認が済むまで本番候補に含めない。コードは提示資料のみで作成し、実行検証は未実施。
