# cx_eth_sibling_pool_flows（Codex 作り手、2026-12-15 05:48 JST）

## なぜ
検証済みの Ethereum の稼ぎ手が反復利用するプールから、同じトークンペアの別手数料プールへ調査を広げます。確定済み取引の資産移動を分解し、小口で同一取引内に収支が閉じる手口を探します。

## まねる相手（根拠）
notes/earners/ethereum-0x4313c378.md、稼ぎ手 0x4313c378cc91ea583c91387b9216e2c03096b27f、Ethereum、観測元 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640、Uniswap V3 swap(address,bool,int256,uint160,bytes) 0x128acb08、u_earner_verify plausible。別手数料プールは factory.getPool(address,address,uint24) で取得し、観測元を除外する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_ok": false, "sim_net_usd": null, "calldata": null, "mode": "scout", "race": "unknown", "rpc_calls": 18, "receipts": 6, "closed_flows": 0, "rejected": 6, "samples": [], "block": 26630996, "pool": "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8", "fee": 3000, "tokens": ["0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"], "blocks_scanned": 96, "swaps": 26, "repeat_recipients": 6, "distinct

```

# cx_eth_sibling_pool_flows

## 仮説
ethereum-0x4313c378.md の反復 Swap は verify で plausible。観測元と同一ペアの手数料 0.3% の別プールにも、同一取引内で資産を回収する小口の反復取引者がいる可能性がある。既存の cx_eth_recipient_forensics との重複を避けるため、元プールを探索対象から除く。別プールの実在と既存単位の実際の対象は未確認。

## 測定方法
15分ごとに12ブロック前までの最大96ブロックを読む。factory と両トークン、手数料を照合し、反復 recipient の取引を最大6件分解する。送信者と受取人が一致し、複数の Swap があり、同一資産の入出金と両トークンの非負の純増が確認できるものを残す。未知の資産移動、発行・焼却、既知の wrap・unwrap、清算イベントは除外する。ガスは receipt の実測値を記録する。

## 前後で比べる指標
導入前はこの新単位の観測0件、実行試算0件。導入後6回と24時間で blocks_scanned、repeat_recipients、receipts、closed_flows、rejected、rpc_calls、errors を比較する。異なる取引ハッシュで同じ送信者・呼び出し先・selector が反復するかを確認する。受取回数はログ単位なので、複数ログを含む同一取引だけで反復と判断しない。

## 取れなかった記録と判定上の限界
現時点では未実行。内部ネイティブ送金、実質的な資産所有者、ドル換算、歪みの原因、競合数、小口での再現性は未確認。検出した資産移動は利益に計上しない。過去の第三者の calldata をそのまま本番候補として扱わない。自分の送信者で実行できる原子的な取引と損失制限が特定できるまで opportunities、positive、est_net_usd は0、sim_ok は false、sim_net_usd は null とする。1A の証拠には含めない。
