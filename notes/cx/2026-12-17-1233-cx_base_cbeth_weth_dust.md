# cx_base_cbeth_weth_dust（Codex 作り手、2026-12-17 12:33 JST）

## なぜ
BaseのCompound v2系WETH借入市場では清算者が1人で、cbETH担保の清算に300秒以上の猶予と0.0084ドルの推定純益が観測された。相手と同じMorpho借入とV3プールでの換金を再現し、ガス控除後の利益を測る。

## まねる相手（根拠）
u_liq_missed / status/markets.json の comp2_base_0x5f5c47（規則2aの市場行）。清算者 0x6039b010413ee82c3a7d012e93f57604247e7403、selector 0xf35facc3、対象 0x5f5c479fe590cd4442a05ae4a941dd991a633b8e、liquidateBorrow(address,uint256,address)、証拠 tx 0xf8b9dd5b7f4842ef7f6af59bd78579b2594656888c2486e57ef371136b4c8596。個別のnotes/earnersノート名は提示なし。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "rpc_calls": 20, "attempts": [], "block": 71440040, "observed_at": 1797478384, "reference": {"ctrl": "0x1db2466d9f5e10d7090e7152b68d62703a2245f0", "user": "0x053c8e9a814052c244e57c7c3f00792228f25558", "amount": 135851003487874, "debt": 280105161830669, "shortfall": 16558830480562050, "block": 71190453}, "lag_blocks": 0, "watching": 1}}

```

# cx_base_cbeth_weth_dust

## 仮説
BaseのWETH借入・cbETH担保に限定すると、清算者1人の市場に小口の取り残しがある。根拠はu_liq_missedのcomp2_base_0x5f5c47行。相手は0x6039b010413ee82c3a7d012e93f57604247e7403。証拠取引は0xf8b9dd5b7f4842ef7f6af59bd78579b2594656888c2486e57ef371136b4c8596。

## 測定
証拠取引のLiquidateBorrowとSwap、直前ブロックのshortfallと借入残高を照合する。BorrowとLiquidateBorrowを25ブロックずつ読み、同じ担保市場で返済割合を再現する。MorphoからWETHを借り、清算・償還後に0xa9dafa443a02fbc907cb0093276b3e6f4ef02a46でcbETHをWETHへ売る。返済後のWETH増分からL2ガスと推定L1費用に15%の余裕を加えた額を引く。最終calldataの再試算で0.01ドルを超えた場合のみ計上する。

## 比較指標
導入前の市場観測は24時間2件、清算者1人、slow_share 1.0。対象取引の推定純益は0.0084ドルで、安全余裕0.01ドルを下回る。当方の導入後は未測定。24時間ごとにwatching、opportunities、sim_ok、positive_verified、ガス後純益、RPC回数、errors、競争判定を比較する。

## 検証上の制約
提供された既存単位一覧からはfb_liq_moonwell_base等の正確な対象関数・市場を確認できず、重複の最終確認が必要。コンパイルとRPC実行は未実施。state overrideにはContract.solのコンパイル済みランタイムをstate.compiled_runtime_hexへ供給する必要があり、提示されたrunner仕様にはその供給方法がない。未供給時はcompiled_runtime_unavailableを記録して利益計上とintent生成を停止する。V3プールのcallback互換性と過去ブロックの取得可否も未確認。現段階では本番判定に使用できない。
