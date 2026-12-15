# cx_eth_withdraw_forensics（Codex 作り手、2026-12-15 17:23 JST）

## なぜ
検証済みの Ethereum の稼ぎ手が繰り返す withdraw を分解し、元本の回収を利益に含めずに小口の追加収益が残るか測定します。既存の受取先・同系列プール調査とは異なる呼び出し先と関数を対象に、当方のアドレスでも実行可能かを確認します。

## まねる相手（根拠）
notes/earners/ethereum-0x9db87d30.md、稼ぎ手 0x9db87d302d3442ef6108510aa08f276a82724633、呼び出し先 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2、withdraw(address,uint256,address) 0x69328dec、ethereum、u_earner_verify plausible、verified_24h_usd 1888.7。元本控除後の利益は未確認。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "status": "source_mismatch", "rpc_calls": 3, "detected_block": 26634481, "detected_at": 1797322998, "source_tx": "0xd74fe600c3dec9ea271e5433172b58e188d3cac420b49450b938ba1a8f3dd04d"}}

```

# cx_eth_withdraw_forensics

## 仮説
notes/earners/ethereum-0x9db87d30.md の稼ぎ手は Ethereum の withdraw を24時間に12回実行し、verify の推定純益は1,888.70ドルだった。預入持分の減少を控除すると、この金額の大半が元本回収で説明できる可能性がある。独立した追加収益が存在するかを調べる。

## 測定方法
証拠取引5件を順番に解析し、その後は確定済みの Withdraw ログを最大300ブロックずつ調べる。送信者、受取先、関数、基礎資産、aToken、Transfer の順序と償却量を照合する。追加トークンがあれば帰属未確認として分離する。利息計上により償却ログと引出額に差が出ても、その差を取引利益に加算しない。

当方の既存持分がある場合だけ、最大25ドル相当を当方自身が受け取る calldata を組み立て、同一ブロックで eth_call とガス見積もりを行う。元本相当額を全額控除し、通常の引出しの増分純益はガス代の負値とする。過去の稼ぎ手の収益は成績に加えない。追加収益の帰属が確認できるまでは機会・正の純益を計上しない。

## 前後比較
導入前の参考値は相手の24時間12件、verify 推定1,888.70ドル。当単位の導入前の解析件数は0件。導入後は examined、plain_withdrawals、追加資産を伴う件数、no_own_position、own_sim_ok、sim_net_usd、errors、RPC回数を24時間ごとに比較する。未実行のため導入後の実測値は未取得。

## 判定材料
通常の元本回収しか観測できない場合は、再現可能な利益の根拠が得られなかったと記録する。内部ネイティブ送金の帰属と過去の持分取得原価は未検証。競合数と速度勝負は unknown。追加収益の仕組みを特定するまで本番候補に含めない。
