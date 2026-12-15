# cx_sonic_peer_router_scout（Codex 作り手、2026-12-15 12:21 JST）

## なぜ
Sonicで価格付き25件のうち76%がプラスだった稼ぎ手の取引相手を起点に、同じ小口交換を別のルーターで繰り返す主体を探します。既知の呼び出し先を除外し、第三者の利益を当方の成績に算入せず、次の模倣候補を増やします。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md、稼ぎ手 0x63b7028a28b04f5aedd1406718880177e695b220、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、swap 0xa026383e、取引相手 0x324963c267c354c7660ce8ca3f5f167e05649970。u_earner_follow は plausible、priced_txs=25、positive_share=0.76、net_median_usd=0.6173、edge=copyable。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "scout_only", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "candidates": [], "rpc_calls": 10, "blocks_scanned": 300, "receipts_checked": 4, "excluded_known": 0, "excluded_ambiguous": 4, "priced_observations": 0, "head": 84101212, "observed_at": 1797304894, "peer_transfers": 8, "queue_dropped": 0, "price_ok": false, "groups_24h": [], "distinct_senders_24h": 0, "queue_remaining": 1

```

# Sonicの取引相手から別ルーターの利用者を探す

## 仮説
sonic-0x63b7028a.md の稼ぎ手が利用する取引相手に、別のルーターから同方向の小口交換を繰り返す主体がいる。既知の2ルーターを除外して探索する。

## 測定方法
15分ごとに確定待ち3ブロックを設け、直近最大300ブロックのUSDC流入を調べる。1〜300 USDCの取引を抽出し、最大4件の呼び出し先・関数・Transfer・Swapを分解する。取引相手自身のSwapログを要求する。第三の資産の移動、Mint、Burn、wrap等が混じるものを除外する。ネイティブ残高のブロック差分が実測ガスと一致した場合だけ参考損益を計算する。

## 前後の比較
導入前の全体は追跡86人、copyable 1人。新単位の導入後24時間で走査成功数、RPC回数、errors、候補EOA数、価格付き10件以上かつプラス70%以上の組数、検証後のcopyable人数を比較する。導入後の値は未測定。

## 判定上の制約
取引相手がSwapログを発するプールかどうかは未確認。現在価格による参考損益には価格時差があり、内部送金の完全な復元もできない。歪みの原因と競合関係は未確定。既存単位の全呼び出し先は提示資料から照合できないため、新候補は採用前に重複確認する。

## 結論
探索専用。第三者の利益は成績に加えない。当方の取引機会は0件で、eth_callによる当方の再現は未実施。sim_ok=false、sim_net_usd=nullとして扱う。コードの試運転も未実施。
