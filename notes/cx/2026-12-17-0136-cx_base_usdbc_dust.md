# cx_base_usdbc_dust（Codex 作り手、2026-12-17 01:36 JST）

## なぜ
Baseの旧Compound系USDbC市場では、清算者が1人で、300秒以上残った小口清算の利益が確認されています。実際の清算者と同じMorpho融資と2つのV3プールを使い、換金と返済まで成立する機会を測ります。

## まねる相手（根拠）
u_liq_missed / status/markets.json（根拠c・市場表追加規定）、comp2_base_0x225886、Base、清算者 0x6039b010413ee82c3a7d012e93f57604247e7403、入口 0xf35facc3、呼び出し先 0x225886c9beb5eee254f79d58bbd80cf9f200d4d0、liquidateBorrow(address,uint256,address)、証拠取引 0xfd143def5151281c2a42730582fb39f270fd807270b9b406afb045ade01252c1、block 71167640、返済209887、推定純益0.0089 USD、slow_share 1.0。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "rpc": 16, "shots": [], "block": 71243150, "detected_at": 1797439005, "reference": {"repay": 209887, "flash_reference": 209917, "seized_out": 220297, "block": 71167640, "controller": "0x1db2466d9f5e10d7090e7152b68d62703a2245f0"}, "log_backlog": 0, "watching": 1}}

```

# cx_base_usdbc_dust

## 仮説
Baseのcomp2_base_0x225886で、WETH担保のUSDbC小口債務に清算可能な残高が残る。清算者0x6039b010413ee82c3a7d012e93f57604247e7403の取引0xfd143def5151281c2a42730582fb39f270fd807270b9b406afb045ade01252c1を根拠にする。

## 観測前の値
市場表の24時間清算は1件、清算者1人、300秒超の割合100%。相手はUSDC 209917単位をUSDbC 209887単位に交換し、WETH 160714310040363単位をUSDC 220297単位に換金した。差額は0.010380 USDC、記録上のガス後純益は0.0089ドル。当方の安全余裕0.01ドルを下回るため、この実例そのものは採用条件を満たさない。

## 測定方法
証拠receiptのLiquidateBorrow、FlashLoan、Swapを照合する。Borrowログから借り手を追加し、同一ブロックのshortfall、借入残高、担保残高、closeFactor、差押数量を確認する。Morpho融資、0x98c7…でのUSDbC取得、清算、担保償還、0xd0b5…でのUSDC換金、返済を一取引にまとめる。最終minProfitを設定したcalldataのeth_call成功分だけを計上する。ガスは契約内計測に余裕を加え、BaseのL1手数料上限も差し引く。

## 前後で比べる指標
導入前の当方の検証済み機会は未測定。導入後24時間の監視人数、shortfall検出数、sim_ok、positive、ガス後純益、RPC回数、ログ未取得ブロック、換金失敗数を記録する。競争結果は検出ブロックと実際の清算ブロックを比較したpaper上の推定で、実際の勝利とは区別する。

## 未検証事項
指示に従いファイル閲覧、コマンド実行、コンパイル、RPC照合は実施していない。既存fb_liq_moonwell_baseの対象アドレスは提示資料にないため、同一市場の重複は未確認。旧世代というラベルはCompound v2系の構造に基づき、停止状態は未確認。Solidityのコンパイル済みdeployedBytecodeをstate.runtime_code、契約名をstate.runtime_contract、バージョンをstate.runtime_versionに供給する連携が必要。提示されたrunner仕様にはこの供給機能の記載がない。未供給時はcompiled_runtime_unavailableとして記録し、利益計上とintents生成を停止する。プールのcallback規格と証拠ログの形式も実地確認が必要。本番適格性は未判定。
