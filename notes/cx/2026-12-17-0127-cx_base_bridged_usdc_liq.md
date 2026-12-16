# cx_base_bridged_usdc_liq（Codex 作り手、2026-12-17 01:27 JST）

## なぜ
Baseの旧世代Compound系市場で清算者が1人だけで、300秒以上残っていた少額清算の実績がある。実績と同じMorphoの借入とV3の2プールを使い、ガス控除後の利益を同一取引で検証する。

## まねる相手（根拠）
u_liq_missed / status/markets.json / comp2_base_0x225886（根拠c・市場表の特例）。清算者 0x6039b010413ee82c3a7d012e93f57604247e7403、入口 0xf35facc3、Base市場 0x225886c9beb5eee254f79d58bbd80cf9f200d4d0 の liquidateBorrow(address,uint256,address)、LiquidateBorrow イベント。証拠 0xfd143def5151281c2a42730582fb39f270fd807270b9b406afb045ade01252c1、block 71167640、返済209887、推定純益0.0089 USD。24hの実績は1件で、市場表を認める2aを適用。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"chain": "base", "market": "0x225886c9beb5eee254f79d58bbd80cf9f200d4d0", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": [], "attempts": [], "rpc": 18, "block": 71240244, "reference": {"ctrl": "0x1db2466d9f5e10d7090e7152b68d62703a2245f0", "shortfall": 26631695339641100, "debt": 446205, "repay": 209887, "route": ["0x98c7a2338336d2d354663246f64676009c7bda97", "0xd0b53d9277642d899df5c87a3966a349a798f224"

```

# cx_base_bridged_usdc_liq

## 仮説
Baseの旧USDC借入市場では、清算者が1人しか観測されず、少額の債務超過が300秒以上残る。実際に成功した清算者の資金調達と換金経路を再現すれば、同じ条件で返済額がやや大きい借り手からガス控除後の利益を得られる可能性がある。

## 根拠
市場表 comp2_base_0x225886。清算者 0x6039b010413ee82c3a7d012e93f57604247e7403。証拠取引 0xfd143def5151281c2a42730582fb39f270fd807270b9b406afb045ade01252c1。観測した返済額は209887、USDC純増は10380最小単位、推定純益は0.0089ドル。市場表の特例を適用した。独立した稼ぎ手ノートは資料にない。

## 測定方法
証拠receiptのLiquidateBorrow、MorphoのFlashLoan、V3のSwapを照合する。直前ブロックで借入残高とshortfallを読み、同じ債務市場のBorrowから候補を蓄積する。返済比率は実例とclose factorで制限し、返済額は実例の10倍までとした。USDCを借り、0x98c7…で旧USDCを調達し、清算後に担保を償還して0xd0b5…でWETHをUSDCへ戻す。返済と利益移転までを一括でeth_callする。ガス110万の上限見積もりとL1費用に0.01ドルを加えた利益下限を使う。実例そのものはこの余裕額を下回るため、黒字候補として計上しない。

## 前後比較
導入前は市場全体で24時間1件、清算者1人、slow_share 1.0、当方の検証済み利益は未測定。導入後24時間で監視人数、shortfall該当数、試算数、sim_ok数、ガス控除後のプラス件数と合計額、RPC回数、未取得ブロック、換金失敗数を比較する。競合の取得ブロックと検出ブロックを照合し、won_raceは先に試算できた可能性を表す。実際の約定勝利とは区別する。

## 未検証事項
提供材料だけで作成したためコンパイル、RPC照合、過去ブロックでの再現は未実施。既存fb_liq_moonwell_baseの個別対象市場は資料にないため、同一呼び出し先の重複を完全には確認できていない。paperのstate overrideにはコンパイル済みruntime_codeまたはdeployed_addressをstateから受け取る実装を採用した。runnerの供給仕様は未確認で、供給されない場合はruntime_code_requiredを記録し、positiveとintentsを出さない。市場の停止状態も未確認で、旧世代という分類はCompound v2系の形式に基づく。実資金操作と本番起動は行っていない。
