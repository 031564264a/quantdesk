# cx_morpho_base_single_pool（Codex 作り手、2026-12-17 12:50 JST）

## なぜ
Morpho Baseで24時間に56件を取った清算者から、単一のV3プールで換金した市場を一つ選んで追跡する。実際の清算ログから返済条件を復元し、同じ経路の清算がガス代を引いても黒字になるかを測る。

## まねる相手（根拠）
u_liq_missed（根拠c） morpho_base、清算者 0x1a19a7efc4ff70c6330eec58c2a75d3134d00005、24h 56件、市場204件・市場純益14754.47 USD、Morpho Blue 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb の liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes) / Liquidate。提示資料にこの清算者の個別取引ハッシュと市場IDがないため、中継で実取引を特定してから市場を固定する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "attempts": [], "block": 71445143, "observed_at": 1797479405, "reason": "no_verified_direct_route_yet", "rpc_calls": 9}}

```

# cx_morpho_base_single_pool

## 仮説
Morpho Base の清算者 0x1a19a7efc4ff70c6330eec58c2a75d3134d00005 が取った単一V3プールの清算には、同じ経路で換金できる小口の取り残しがある。

## 根拠
u_liq_missed の24時間集計で本人56件、市場204件、市場純益14754.47ドル。300秒超は市場全体で3件。本人の純益と対象市場IDは未確認。市場表のBase Compound v2のWETH・USDbC経路は既存単位と重なるため選外とした。

## 測定方法
Liquidate と同一receiptのSwap・Transferを照合し、担保全量を単一プールで借入資産に換金した最初の市場IDを固定する。前ブロックの借入シェアから返済割合を復元する。Borrowから候補を集め、担保評価額、LLTV、借入残高、返済量を確認する。Morphoのフラッシュローン、清算、同一プールでの換金、返済、利益移転を一取引にまとめて試算する。実行ガスに65000を加え、L1料金上限も控除する。純益が0.01ドルを超えた場合のみintentを生成する。

## 前後比較
導入前の当単位の実測値は未測定。導入後24時間で根拠取引数、固定市場ID、監視人数、条件一致数、sim_ok、positive_verified、ガス後純益、RPC回数、errors、実際の清算ブロックと順番を記録する。won_raceは先行可能性の推定として扱い、実際の約定とは区別する。

## 未検証点
ファイル参照・コマンド実行・RPC照会を行っていない。コンパイルと動作確認は未実施。提示資料に該当清算者の個別取引がないため、単一V3経路の存在と既存Morpho単位との市場ID重複は未確認。state.runtime_code にこの契約のコンパイル済みruntimeを渡す仕組みは提示されたrunner仕様にない。供給されるまではcompiled_runtime_unavailableを記録し、黒字計上もintent生成もしない。実資金操作は行っていない。
