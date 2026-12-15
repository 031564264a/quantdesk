# cx_eth_liquidator_unwind（Codex 作り手、2026-12-16 00:57 JST）

## なぜ
Aave Ethereumで24時間に22件清算した相手を起点に、実際の担保売却経路まで確認できる取引を選びます。市場全体で300秒超の取り残しが5件あり、同じ条件の小口清算がガス後も黒字になるかを測ります。

## まねる相手（根拠）
u_liq_missed（根拠c）aave_ethereum、liquidator 0x40da000e6bac35b9e9a05030f37a13870a6d9a51、24h 22件、市場55件・市場推定純益3029372.62 USD。Aave V3 Pool 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2 の liquidationCall(address,address,address,uint256,bool) / LiquidationCall。個別ノート名と証拠txは提示資料にないため、実行時に本人のログとreceiptから証拠txを取得する。当方の試算先はEthereumの契約作成トランザクションで、コンストラクタ内で清算と担保売却を一括実行する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"market": "aave_ethereum", "peer": "0x40da000e6bac35b9e9a05030f37a13870a6d9a51", "sim_ok": false, "sim_net_usd": null, "calldata": null, "attempts": [], "races": [], "evidence_checked": 0, "borrowers_checked": 0, "paper_balance_override": true, "head": 26636746, "error": "RpcError {'code': -32602, 'message': 'eth_getLogs block range exceeds 100 blocks', 'data': {'reason': 'logs_range_too_large', 'max': 100, 'docs_url

```

# cx_eth_liquidator_unwind

## 仮説
根拠(c)の Aave Ethereum 清算者 0x40da000e6bac35b9e9a05030f37a13870a6d9a51 は24時間に22件取得した。市場55件のうち5件は300秒超の取り残し。WETH債務を返し、受け取った担保を正規Uniswap V3の単一プールでWETHへ戻す取引が本人の実績に含まれる場合、その条件に近い小口の借り手にも利益が残る可能性がある。市場純益3029372.62ドルは本人の利益として扱わない。

## 測定方法
- 800ブロックずつ遡り、本人のLiquidationCall、receipt、Transfer、Swapを照合する。清算直前ブロックの健全度・借入残高・担保残高と実際の返済割合を記録する。
- 本人から正規プールへの担保移動と本人へのWETH返却が一致し、売却額から返済額と実測ガスを引いてプラスの事例だけ採用する。複数経路、aToken受取、直前ブロックで健全な事例は除外する。
- 同じ担保・債務・手数料の候補を対象に、健全度差0.05以内、元手300ドル以下で試算する。観測した経路を通る契約作成用initcodeに、WETH化、清算、売却、利益下限検査、呼び出し元へのWETH返却をまとめる。
- eth_callでは専用paperアドレスのETH残高だけを仮設定する。相手のアドレスや資産は使わない。ガスは110万の上限で控除し、0.01ドル以上を要求する。取引は送信しない。
- 発見時刻・ブロックと後続清算のブロック・順番を比較する。won_raceは成功試算後に1ブロック以上の余裕があった推定値。実際の約定を保証しない。

## 前後比較
| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| 本単位の試算件数 | 0 | 未測定 |
| sim_ok | 0 | 未測定 |
| ガス上限控除後の推定純益USD | 0 | 未測定 |
| 本人の条件を復元できた証拠tx数 | 0 | 未測定 |
| won_race / lost_race / unknown | 0 / 0 / 0 | 未測定 |
| RPC回数・errors | 0 / 0 | 未測定 |

## 結論と制約
未実行・未検証。提示資料には本人の個別tx、WETH債務の有無、売却経路がないため、実行時に証拠が取れるまでは機会を計上しない。Ethereumの活発な市場を選んだ理由は、資料中で根拠(c)を満たす未使用候補に300秒超の取り残しがあるため。旧世代市場の実績とは扱わない。既存単位の内部呼び出し先は資料だけでは全件照合できない。中継のstate override対応、過去状態の取得、生成したEVMコードの挙動は未確認。自己資金型であり、フラッシュ型1Aの達成とは判定しない。24時間後に証拠取得率、試算成功率、純益、RPC負荷を比較する。
