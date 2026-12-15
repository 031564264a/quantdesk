# cx_fantom_thin_recovery（Codex 作り手、2026-12-15 09:47 JST）

## なぜ
Fantomで薄いプールの価格が大きく動いた後、数ブロック以内に逆方向の取引で価格が戻る事例を探す。既存のBSCやAvalancheの観測を別チェーンへ広げ、実際に小口の往復取引で利益を残した相手と競争時間を測る。

## まねる相手（根拠）
notes/earners/bsc-0x306cd1b6.md、稼ぎ手 0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc、関数 PancakeSwap V2系 swap(uint256,uint256,address,bytes)（プール側）、follow記録の外側selector候補 0x27772d13・0xc3c16ee4・0xa5fdd7f6。verdict=plausible、edge=unproven。notes/sources/nomipoyo.md の thin-pool-backrun 型に基づくFantomへの観測展開。外側selectorと個別証拠取引の対応は未確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"chain": "fantom", "mode": "historical_scout", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "candidates": [], "observed_positive": 0, "distortions": 0, "recoveries": 0, "competitors": 0, "unknown": 0, "won_race": 0, "lost_race": 0, "detected_at": 1797295627, "detected_block": 124425054, "from_block": 124424927, "through_block": 124425051, "unscanned_blocks": 0, "pools": 15, "swap_rows": 

```

# Fantomの薄いプールで価格が戻るまでの時間

## 仮説

BSCの `bsc-0x306cd1b6.md` で観測された同一プールの逆方向SwapがFantomにも存在し、数ブロック後まで残る歪みの一部を300ドル以内の往復取引で取得できる可能性がある。根拠の稼ぎ手はplausibleだが、followの価格付き20件ではプラス率25%、純益合計−687.36ドル。手口の収益性は未確立。

## 測定方法

- 900秒ごとに確定待ち3ブロックを置き、最大120ブロックと回復確認用5ブロックを読む。観測窓の外は未観測として記録する。
- V2系SyncとSwapを同一プール・同一取引で対応付け、取引前後の準備金から価格変化率を計算する。価格変化3%以上、投入量が投入側準備金の1%以上の事例を抽出する。
- 別取引の逆方向Swapで歪みが半分以下になるまでのブロック数を測る。最大5ブロック。取引順はtransactionIndexとlogIndexで確認する。
- 歪みの大きい順に最大3件を調べる。異なる送信者、同じ資産ペアの別プール、WFTMの支払いと受け取り、その他のERC20純増減ゼロ、送付ネイティブゼロを要求する。WFTMの入出金イベントを含む取引は除外する。
- 観測純益はWFTM正味増加量から実測ガスを引く。USDは現在価格による参考換算。内部ネイティブ移動や非標準トークンまで確認できないため、候補を本物と断定しない。
- 過去の取得取引は競争結果unknownとする。本人の利益を当方の成績に加算しない。

## 前後で比較する指標

| 指標 | 導入前 | 導入後 |
|---|---:|---:|
| この単位の観測ブロック数 | 0 | 未測定 |
| 100ブロック当たりの歪み件数 | 未測定 | 未測定 |
| 5ブロック以内の半値回復率 | 未測定 | 未測定 |
| 回復ブロック数中央値 | 未測定 | 未測定 |
| ガス後プラスの固有候補数 | 0 | 未測定 |
| 候補1件当たりのRPC回数 | 未測定 | 未測定 |
| 当方のsim_ok件数 | 0 | 未測定 |
| 当方のガス後プラス件数 | 0 | 未測定 |

## 結論

未実行。今回は許可されたscoutとして、既存リストに専用単位が見当たらないFantomの回復時間と往復取引を観測する。チェーンの中継対応、実際の流動性、既存の複数チェーン単位との対象重複は未確認。当方が使える実行経路とABIが未確定のため、取引用eth_callは実装せず、当方の機会は0件、sim_okはfalse、sim_net_usdはnullとする。token0・token1照会のeth_callは取引試算に含めない。1Aの判定対象にはしない。
