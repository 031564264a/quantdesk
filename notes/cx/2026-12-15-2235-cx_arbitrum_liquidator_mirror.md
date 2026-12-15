# cx_arbitrum_liquidator_mirror（Codex 作り手、2026-12-15 22:35 JST）

## なぜ
Aave Arbitrumで24時間に3件を清算した実在の相手を追跡し、市場14件中1件あった300秒超の取り残しを狙う。既存のInk追跡とはチェーンを分け、実際の清算条件と交換経路が復元できた場合だけ当方の試算に進む。

## まねる相手（根拠）
根拠(c) u_liq_missed / notes/earners/arbitrum-0x33de76a8.md / aave_arbitrum / liquidator 0x33de76a8172e84c8bc973b1eb1ad677b2e7bb4d1 / Pool 0x794a61358d6845594f94dc1db02a252b5b4814ad / liquidationCall(address,address,address,uint256,bool) / LiquidationCall / 24h 3件・市場14件・市場推定純益477.17 USD / 証拠 0x538824fb382fd1561acd0c8803d7a60fb4fb153b5f563deda88e08e99821b567, 0x743aff52415a5be4ae7390cff1f686ace6a13e37ea2f391fd54ee4383ae0dbe5

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"market": "aave_arbitrum", "peer": "0x33de76a8172e84c8bc973b1eb1ad677b2e7bb4d1", "sim_ok": false, "sim_net_usd": null, "calldata": null, "attempts": [], "won_race": 0, "lost_race": 0, "unknown": 0, "rpc": 20, "skips": {}, "block": 533551504, "observed_at": 1797341731, "scan": [533549705, 533551504], "profiles": [{"collateral": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "debt": "0xaf88d065e77c8cc2239327c5edb3a43226

```

# cx_arbitrum_liquidator_mirror

## 仮説
Aave Arbitrumで実際に繰り返し清算した相手の担保・債務・返済額と健全度を使えば、監視対象を絞れる。市場14件のうち300秒超は1件。市場純益477.17 USDは相手個人の利益ではない。相手の別窓の実測2件は合計−0.034 USDであり、採算は未確認。

## 測定方法
証拠取引2件と中継のLiquidationCallを照合する。直前ブロックの健全度を代理値として使い、同一ブロック内で健全度が変わった可能性のある事例は除外する。単一のV3 Swapで担保から債務への方向が一致した経路を記録する。健全度差0.02以内、総債務0.5〜2倍は今回の仮定とする。借り手の対象担保と債務残高を照合し、相手の返済額で当方のpaperアドレスから直接清算をeth_callする。

## 前後比較
導入前は本単位の監視・試算とも0件。導入後24時間の復元成功件数、経路不明件数、監視人数、直接清算成功件数、sim_ok、ガス後純益、RPC回数、errors、won_race・lost_race・unknownを記録する。後続の清算ブロックと取引順を照合する。

## 未解決事項
提示材料に当方の原子的な清算・交換契約のアドレスとABIがない。現版は直接清算の事前試算までで、フラッシュ調達と交換を含む本番同一取引の試算は未実装。paperアドレスの残高・承認も仮定しないため、直接清算は失敗し得る。sim_okはfalse、sim_net_usdはnull、推定純益は0に固定し、相手の利益を当方の成績に算入しない。既存の汎用Aave単位との呼び出し先の重複は名称一覧だけでは完全に確認できない。ファイル参照・コマンド実行・動作試験は行っていない。
