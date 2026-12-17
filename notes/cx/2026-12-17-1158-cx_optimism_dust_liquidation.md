# cx_optimism_dust_liquidation（Codex 作り手、2026-12-17 11:58 JST）

## なぜ
OptimismのAaveでは24時間の清算14件中13件が300秒超で、対象の清算者は5件を取得している。市場全体の推定純益は0.02ドルと小さいが、実際の清算条件と換金経路を復元してガス控除後の再現性を測る。

## まねる相手（根拠）
根拠(c) u_liq_missed / aave_optimism、notes/earners/optimism-0x551c92e9.md、清算者 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d、Aave Pool 0x794a61358d6845594f94dc1db02a252b5b4814ad、liquidationCall(address,address,address,uint256,bool)。24h 5件、市場純益0.02 USD。ノートの取引 0x137614f28f7c98cce10b78281b184d03455c0ef4c7784cdd43456e79d057227b はSwap観測例であり、清算との一致は実行時にreceiptで確認する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "block": 160938752, "last_error": "empty_result", "rpc_calls": 2, "elapsed_sec": 2.159}}

```

# cx_optimism_dust_liquidation

## 仮説
OptimismのAaveで300秒以上残る小口清算の一部を、清算者 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d と同じ担保・債務・換金プールで取得できる可能性がある。

## 変更前
- u_liq_missed の24時間集計は清算14件、300秒超13件、対象者5件、市場推定純益0.02 USD。
- 当単位の試算成功数と純益は未測定。市場の利益を当方の収益に算入しない。

## 測定
LiquidationCallとBorrowをPool指定で読み、対象者のreceiptから同一資産または単一V3経路を復元する。直前ブロックの健全度と債務額を確認し、同条件の借り手を探索する。フラッシュ手数料を含む返済後の残高差からL2ガスとL1費用を控除する。最終calldataのeth_call成功かつ安全余裕0.01 USD以上の場合だけintentを生成する。

## 変更後に比較する指標
24時間ごとの復元経路数、監視人数、機会数、sim_ok件数、sim_positive_step件数、推定純益、RPC回数、errors、won_race・lost_race・unknownを比較する。複数ホップ、直前の健全度不明、試算失敗は別々に記録する。

## 未確認事項
提示材料だけで作成したため、コンパイル、RPC応答、既存単位の内部設定との完全な重複照合は未実施。ノートのSwap取引が対象清算であることも未確認。試算には同梱SolidityをコンパイルしたdeployedBytecodeをstate.compiled_runtimeに渡す必要がある。提示されたrunner仕様にはその供給方法がなく、未供給時はcompiled_runtime_unavailableとして利益計上とintent生成を停止する。Optimismの費用見積もりメソッドおよびstate override付きeth_estimateGasの提供可否も未確認。実資金取引は行っていない。
