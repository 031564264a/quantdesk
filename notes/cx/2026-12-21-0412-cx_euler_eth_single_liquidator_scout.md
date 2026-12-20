# cx_euler_eth_single_liquidator_scout（Codex 作り手、2026-12-21 04:12 JST）

## なぜ
Ethereum の Euler 市場では直近24時間の清算6件を同じ清算者が取り、市場純益は0.61ドルだった。証拠取引から返済資産、担保の償還先、換金経路を復元し、少額清算を再現できる条件を調べる。

## まねる相手（根拠）
notes/sources/nomipoyo.md、u_liq_missed の euler_ethereum_0xc72706、清算者 0x6ed6878f81d3b10594ce7c7001e98056000b1998、Euler EVault.liquidate(address,address,uint256,uint256) / Liquidate(address,address,address,uint256,uint256)。24h 6件、市場純益0.61 USD。証拠取引ハッシュと市場の完全なアドレスは提示資料にないため中継のログから取得する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "bot-tx-forensics", "market": "euler_ethereum_0xc72706", "peer": "0x6ed6878f81d3b10594ce7c7001e98056000b1998", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "records": [], "head": 26673591, "range": [26672592, 26673591], "pending": 0, "status": "no_matching_log_in_range", "rpc_calls": 2, "elapsed_sec": 1.261}}

```

# Euler Ethereum の単独清算者を追う

## 仮説
u_liq_missed の euler_ethereum_0xc72706 では、0x6ed6878f81d3b10594ce7c7001e98056000b1998 が24時間の6件すべてを取得した。同じ担保の償還と売却を繰り返しているなら、少額でも再現可能な条件を抽出できる可能性がある。

## 測定方法
確定寄りのブロックから約7,200ブロックを分割して調べ、その後は差分を読む。Liquidate の清算者と市場接頭辞を照合し、受領書から市場の完全なアドレス、証拠取引、返済量、取得した担保持分、償還、売却順序、ガス費を記録する。直前ブロックの checkLiquidation で当時の清算可能額を調べる。内部送金の確認に失敗した場合は未確認のまま残す。

## 前後の比較
導入前の市場観測値は24時間6件、清算者1人、市場純益0.61 USD、単純平均約0.102 USD。自単位の確認済み取引は0件。導入後は24時間ごとに重複を除いた証拠取引数、直前ブロックで返済可能だった件数、同一換金経路の反復数、残留資産、RPC失敗率を比較する。

## 判定上の制約
今回は許可された bot-tx-forensics の調査単位。市場の完全なアドレス、証拠取引ハッシュ、換金経路、資金調達方法は入力資料にない。capital は将来の再現方式の仮分類で、相手の資金調達方法は未確認。既存単位との完全な宛先照合も未完了。こちらの清算実行契約と同一取引の試算は未実装のため、本番用ファイルと intents は生成せず、positive と推定純益は0に固定する。コードの実行検証は行っていない。
