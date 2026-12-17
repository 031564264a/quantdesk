# cx_base_weth_self_dust（Codex 作り手、2026-12-17 12:09 JST）

## なぜ
Baseのcomp2_base_0x5f5c47では清算者が1人で、観測された2件とも清算まで300秒以上ありました。WETHを借りてWETH担保を回収する実例に限定し、換金不要の小口清算でガス後の利益が残るか測ります。

## まねる相手（根拠）
根拠(c) status/markets.json・u_liq_missed、comp2_base_0x5f5c47、清算者 0x6039b010413ee82c3a7d012e93f57604247e7403、selector 0xf35facc3、呼び出し先 0x5f5c479fe590cd4442a05ae4a941dd991a633b8e、liquidateBorrow(address,uint256,address)・redeem(uint256)、証拠 0x54498581c3315245bbe961b23884f51e6618221658e10acd58510c4f8c61befc、返済75792603213084 wei、Morpho flashLoan、swapなし、推定純益0.0041ドル。個別のnotes/earnersノート名は提示なし。

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "shots": [{"borrower": "0x7eba92c0cc29af55d48b3f2d94dc93fe5ab86784", "block": 71433023, "shortfall": 8670236667414156, "debt": 80486203094241, "collateral_units": 855418, "repay": 40243101547120, "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "error": "compiled_runtime_unavailable"}], "races": [], "rpc_calls": 16, "block": 71433023, "

```

# Base WETH同一担保の小口清算

## 仮説
市場表の清算者は1人、24時間の清算は2件、slow_shareは1.0。うち同一担保の実例は返済75792603213084 wei、回収差額3771538517687 wei、推定純益0.0041ドル。換金を省ける条件を再現する。ただし実例の純益は0.01ドルの安全余裕を下回る。

## 測定
証拠receiptのLiquidateBorrowを確認し、直前ブロックの借入とshortfallを取得する。新しいBorrowとLiquidateBorrowを25ブロック単位で読み、同一市場の担保残高と返済上限を確認する。Morphoから借りて清算し、取得した市場トークンだけをredeemしてWETHで返す。仮アドレスへのstate overrideでrunを試算し、実行中のガス消費に固定余裕と15%を加え、L1費用上限も控除する。安全余裕込みのminProfitで再試算した場合のみintentを出す。

## 前後比較
前は相手の同一担保実例1件、純益0.0041ドル。当方の実測値は未取得。導入後24時間でchecked、opportunities、sim_ok、検証済み純益、RPC回数、ログ遅延、競争結果を比較する。won_raceは検出翌ブロックより後に清算された場合の仮判定で、実際の約定を表さない。

## 未検証事項
ファイル閲覧・コマンド実行なし。コンパイル、RPC試験、既存fb_liq_moonwell_baseの対象市場との重複確認は未実施。既存単位の対象アドレスと関数が一致する場合は登録対象外。試算にはSolidityのコンパイル済みdeployedBytecodeをstate.compiled_runtime_hexに供給する必要がある。提示されたrunner仕様には供給経路がなく、このままでは候補検出時にcompiled_runtime_unavailableを記録してintentを出さない。現在のログ走査上限は600秒ごとに125ブロックで、Baseの生成速度に追いつかない可能性がある。実測利益および本番適格性は未確認。
