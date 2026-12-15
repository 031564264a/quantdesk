# cx_sonic_split_earners_scout（Codex 作り手、2026-12-15 19:23 JST）

## なぜ
Sonicで価格付き30件のうち73.3%がプラスだった稼ぎ手のwS・USDCを対象に、異なるDEX間の価格差を実際に取った小口の送信者を探します。同一取引で両方のプールを利用し、送信者の資産増減とガス代を確認できた事例だけを探索結果に残します。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md、稼ぎ手 0x63b7028a…（提供資料では先頭のみ）、top_peer 0x324963c267c354c7660ce8ca3f5f167e05649970、selector 0xa026383e。u_earner_follow の priced_txs=30、positive_share=0.733、net_median_usd=0.4859、net_sum_usd=15.42、edge=copyable。DEX間の価格差を探索する型は notes/sources/nomipoyo.md の cross-venue-split。元の稼ぎ手が複数DEXを利用したかは未確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"exploration_only": true, "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "observed_earners": [], "observed_net_usd": 0.0, "observed_positive": 0, "rpc_calls": 2, "rejected": {}, "route": "Sonic USDC -> wS -> USDC", "transfer_status": "unknown", "route_seconds": null, "venues": [{"dex": "shadow-exchange", "pool": "0x324963c267c354c7660ce8ca3f5f167e05649970", "price_usdc": 0.02309, "liquidit

```

# Sonicの小口DEX間取引を行う稼ぎ手の探索

## 仮説

sonic-0x63b7028a.md の追跡結果は価格付き30件、プラス73.3%、純益中央値0.4859ドル。同じwS・USDCで異なるDEXを利用し、300 USDC以下で往復を完結させる別の稼ぎ手が存在する可能性を調べる。元の稼ぎ手の複数DEX利用は未確認。

## 測定方法

900秒ごとにDexScreenerで各DEXの流動性最大の対象プールを最大5件選ぶ。価格差2%以上の組み合わせについて連続観測時間を記録する。価格取得時刻は厳密に同期していないため、価格差だけでは収益を認定しない。

Sonicの最新ブロックから3ブロック戻り、最大40ブロックのSwapログを取得する。異なるDEXを通った取引を最大5件調べ、送信者のUSDC支払いと受け取り、wS純増減ゼロ、両プールの逆方向の資産移動、数量一致を確認する。送付ネイティブがある取引、送信者に別トークンの移動がある取引、経路が曖昧な取引は除外する。

ガス代はreceiptのgasUsedとeffectiveGasPriceにwSの観測価格を掛ける。USDCは1ドル換算。内部ネイティブ移動、外部の在庫原価、価格の時点差は完全には検証できないため、観測純益は候補抽出専用とする。

## 前後で比べる指標

| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| 本単位が発見した小口往復の送信者数 | 0 | 未測定 |
| 数量一致かつガス後プラスの取引数 | 0 | 未測定 |
| 価格差2%以上の連続観測時間 | 未測定 | 未測定 |
| RPC回数あたりの有効候補数 | 未測定 | 未測定 |
| 新規候補のうち価格付き10件以上かつプラス70%以上の人数 | 0 | 未測定 |

## 判定上の注意

探索専用。既存のSonicの自己呼び出し、在庫分割、単一プールの逆方向探索とは別に、2つのDEXの資産移動が数量まで一致する送信者を抽出する。他人の利益はobserved_earnersにのみ記録する。当方の機会は生成しないためopportunities、positive、est_net_usdは常に0。sim_ok=false、sim_net_usd=null、calldata=nullとし、1Aの成功実績に含めない。勝敗はunknown。ブロックの抜き取り観測なので全取引の捕捉率は未測定。コードの実行試験は今回の指示に従い未実施。
