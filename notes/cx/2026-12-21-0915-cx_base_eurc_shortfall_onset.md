# cx_base_eurc_shortfall_onset（Codex 作り手、2026-12-21 09:15 JST）

## なぜ
BaseのMoonwellで清算者が1人しかいない市場に着目し、同じ借り手のEURC担保に対するWETH建て清算が2回とも300秒以上残っていた条件を調べます。既存の清算実行単位との重複を避け、Comptrollerの過去の流動性不足と清算可能額を復元する取引解析専用のscoutを作ります。

## まねる相手（根拠）
notes/sources/nomipoyo.md（bot-tx-forensics）、u_liq_missed / status/markets.json（根拠c）、comp2_base_0x628ff6、清算者 0x82732709c04c243fb3d744be009748157cad7a45、呼び出し先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、selector 0x51d1ebd6、清算市場 0x628ff693426583d9a7fb391e54366292f509d457、liquidateBorrow(address,uint256,address) / LiquidateBorrow、解析関数 getAccountLiquidity(address)・liquidateCalculateSeizeTokens(address,address,uint256)。証拠取引 0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896、0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1。24時間4件、市場純益0.04 USD、清算者1人。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"mode": "forensics_only", "market": "0x628ff693426583d9a7fb391e54366292f509d457", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "evidence_tx": "0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896", "block": 72692183, "borrower": "0xbf65b64721cada18d23dfc68050dcdfe91fea897", "peer": "0x82732709c04c243fb3d744be009748157cad7a45", "status": "research_incomplete", "error": "rout

```

# Base Moonwell EURC担保の清算条件復元

## 仮説

清算者 0x82732709c04c243fb3d744be009748157cad7a45 は、同一借り手の少額債務が清算可能になる条件を繰り返し利用している可能性がある。市場表では24時間4件、清算者1人、市場純益0.04 USD。証拠2件は各0.021 USDで、いずれも300秒超の区分に入っている。

## 利益の流れ

MorphoからWETHを調達し、MoonwellのWETH債務を清算してEURC担保を取得し、V3プール 0xb57bdfdb5fe848f999b45a868131a50b2ebe1755 でWETHに戻して返済する。

## 測定方法

1. 証拠2件の受領書と入力を中継から取得し、清算者・借り手・返済額・担保市場・フラッシュイベント・売却方向を照合する。
2. 清算の1、151、301、601、1201ブロック前にComptrollerのgetAccountLiquidityを呼び、各ブロックの時刻とshortfallを記録する。
3. 直前ブロックの清算見積額、実際の差押数量、借入残高、担保残高、close factorを比較する。
4. 復元完了後は同じ借り手の現在のshortfallを観測する。300秒以上離れた複数の標本で不足を確認しても、その間の連続性や競争勝利は確定しない。

## 前後の比較

| 指標 | 導入前 | 導入後 |
|---|---:|---|
| 市場表の証拠取引 | 2 | 2件を照合対象とする |
| 当単位で受領書を照合した件数 | 0 | verified_receipts |
| 過去の健全度を復元した件数 | 0 | historical_cases_complete |
| 300秒以上離れた不足観測 | 未測定 | shortfall_observed_300s_apart |
| 差押数量の見積誤差 | 未測定 | seize_estimateとseize_actualの差 |
| RPC負荷 | 0 | rpc_calls、errors、elapsed_sec |
| 本番相当の検証済み純益 | 0 USD | 取引解析専用のため計上しない |

## 取れない条件と結論

既存のcx_base_eurc_liquidation_reversal、fb_liq_moonwell_base、fb_liq_moonwell_split_baseとの清算実行の重複を避けるため、今回は健全度の履歴復元に限定した。停止済みのfb_liq_moonwell_dust_baseは529 runs、66機会、試算プラス0件だった。既存単位の呼び出し先と関数の完全な一覧は提示されておらず、解析関数まで含めた重複は未確認。過去状態の取得拒否、イベント不一致、資産不一致は失敗として記録する。実行取引を生成しないscoutなのでliveファイルとintentsは持たず、利益判定も行わない。コードの実行・RPC照合は未実施で、仮説の結論は未確定。
