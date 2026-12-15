# cx_mantle_thin_reversal_scout（Codex 作り手、2026-12-15 19:46 JST）

## なぜ
Mantleの薄いプールで、価格が大きく動いた直後に逆方向の交換を行う稼ぎ手を探します。既存のMantle専用の同型単位は一覧になく、確定済み取引から競争相手と価格が戻るまでの時間を測れます。

## まねる相手（根拠）
notes/earners/bsc-0x19454da6.md、稼ぎ手 0x19454da65b0ccd577ba27bccdfbeff167cc427ea、呼び出し先 0x1de460f363af910f51726def188f9004276bf4bc、PancakeSwap V2系 Swap(address,uint256,uint256,uint256,uint256,address) の同一ブロック逆方向交換、証拠TX 0x25dbdcd5465c46df69ec16e5f278b9dcb1bdb5cfc29a6d0cf0e3ca156f5322e0。本文で本物と確認済みだが提示されたplausible一覧には未掲載。今回明示的に許可された notes/sources/nomipoyo.md の thin-pool-backrun 探索型を根拠に別チェーンへ展開する。Mantleの稼ぎ手は未確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "exploration_only": true, "chain": "mantle", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "observed_shocks": 0, "observed_reversals": 0, "observed_recoveries": 0, "observed_competitors": 0, "samples": [], "head": 104600640, "from_block": 104600541, "to_block": 104600640, "skipped_blocks": 0, "pools_seen": 1, "logs_seen": 2, "uninspected_reversals": 0, "error_types": {}, "rpc_calls": 2, "elapsed_sec

```

# Mantle 薄いプールの逆方向交換探索

## 仮説
BSCで観測されたV2系プールの急変直後の逆方向交換がMantleにも存在し、数ブロック残る歪みがあれば小口で回収できる可能性がある。今回は許可された thin-pool-backrun 型の探索に限定する。

## 根拠
notes/sources/nomipoyo.md と notes/earners/bsc-0x19454da6.md。BSCの観測値は2件、推定24.8949ドル。Mantleでの収益性は未確認。

## 測定方法
- 900秒ごとに最新から8ブロック離れた地点まで最大100ブロックを調べる。境界の取りこぼしを減らすため直前4ブロックも読み、重複集計を除く。
- 同一プール・同一取引の連続するSyncとSwapから交換前後の準備金比を復元する。
- 価格変化率3%以上を抽出し、別取引による4ブロック以内の逆方向交換と価格回復率を記録する。80%以上戻った件数を別集計する。
- 送信者、呼び出し先、selector、ブロック内順序を最大5取引まで確認する。競合数は確認できた送信者数の下限とする。
- 未観測区間はskipped_blocksに記録する。過去の検出で先着できたとは判断せずraceはunknownとする。

## 前後比較
| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| 当単位の稼働回数 | 0 | 未測定 |
| 観測プール数 | 未測定 | 未測定 |
| 3%以上の価格変化件数 | 未測定 | 未測定 |
| 逆方向交換件数 | 未測定 | 未測定 |
| 80%以上の回復件数 | 未測定 | 未測定 |
| 回復までのブロック数中央値 | 未測定 | 未測定 |
| 確認した送信者数 | 0 | 未測定 |
| RPC回数 | 0 | 未測定 |
| 自己取引の検証済み純益 | 0ドル | 未測定 |

## 判定上の注意
逆方向交換だけでは稼ぎ手と確定できない。戻し先、全資産の純増減、ガス、送付ネイティブを確認するまで観測結果として扱う。自分の取引経路が未確定なので実行機会は計上せず、sim_ok=false、sim_net_usd=nullとする。本人の取引再生による利益計上は行わない。コードの試運転は未実施。
