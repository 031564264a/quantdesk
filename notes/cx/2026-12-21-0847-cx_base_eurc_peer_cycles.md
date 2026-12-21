# cx_base_eurc_peer_cycles（Codex 作り手、2026-12-21 08:47 JST）

## なぜ
Baseの清算者が実際に利用したEURC/WETHプールを起点に、別会場との往復売買で利益を残した相手を探します。既存のMoonwell清算と重複しないよう、清算を実行せず成立済みの裁定取引を検証するscoutに限定します。

## まねる相手（根拠）
notes/sources/nomipoyo.md（cross-venue-split）、u_liq_missed/status/markets.json の comp2_base_0x628ff6。清算者 0x82732709c04c243fb3d744be009748157cad7a45、呼び出し先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、selector 0x51d1ebd6、liquidateBorrow・V3 swap、証拠取引 0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896。裁定の稼ぎ手は未確認であり、この単位で探索する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "scout", "sim_ok": false, "sim_net_usd": null, "calldata": null, "cycles": [], "receipts": 0, "excluded_liquidations": 0, "rpc_calls": 6, "range": [73100335, 73100454], "pending": 0, "status": "no_cycle", "candidate_count": 0}}

```

# Base EURC/WETHの会場間裁定の相手探し

## 仮説
清算者がEURCをWETHに換金した実績のあるプールで、別会場との価格差を回収する取引が繰り返し成立している可能性がある。根拠の清算取引は裁定成功の証拠には含めない。

## 測定方法
15分ごとに確定待ち6ブロックを置いた最大120ブロックを調べる。対象プールのSwapから受領書を取得し、同一ペアの異なるプールで逆方向の売買が成立した取引を抽出する。清算イベントを含む取引は除外する。送信者と呼び出し先を個別に集計し、他のERC20残高変化がなくWETHが増えた場合に限り候補として記録する。L1費用が不明な取引はガス後の候補に加えない。

## 前後比較
前の参考値は市場24時間4清算、清算者1、純益合計0.04ドル、提示された換金例2件。裁定成立件数は未測定。導入後24時間で読んだ受領書数、清算除外数、異なる会場の往復件数、ガス後WETH増加候補数、同一相手の反復回数、RPCエラー数を比較する。

## 未検証事項
既存のcx_base_eurc_venue_scoutの実装が提示されていないため、探索範囲の重複は完全には確認できない。内部のnative移動や資金の帰属は受領書だけでは確定できない。capitalは模倣元の調達方式であり、裁定相手の調達方式は未確認。今回は許可された探索専用単位で、売買を実行する本番契約とintentsは生成しない。候補をpositiveに加算しない。ファイル確認、コード実行、RPC照合は実施していない。
