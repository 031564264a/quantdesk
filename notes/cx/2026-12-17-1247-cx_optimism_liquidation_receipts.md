# cx_optimism_liquidation_receipts（Codex 作り手、2026-12-17 12:47 JST）

## なぜ
Optimismで24時間に5件の清算を取った相手について、清算と通常のSwapを取引単位で分離する。既存の清算実行単位とは別に、相手の専用関数から発生した清算の換金経路と実測収益を調べる。

## まねる相手（根拠）
notes/earners/optimism-0x551c92e9.md、u_liq_missed aave_optimism、清算者兼呼び出し先 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d、関数 selector 0x00000000、LiquidationCall、証拠取引 0x137614f28f7c98cce10b78281b184d03455c0ef4c7784cdd43456e79d057227b。24時間の清算5件、市場純益0.02 USD。証拠取引自体の清算該当性は実行時に検証する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 2, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": "0x00000000", "observations": [{"tx": "0xcecbc895b42318fcd43d263309be31abb62a1b1672afc364517f1cc41d156256", "block": 160884844, "position": 2, "sender": "0x5736cf35aa4cb07157965fb741ff6c6fde1cf08e", "value_wei": "0", "liquidations": [], "swaps": [{"index": 28, "pool": "0x146eda2f1d35efb5eef5703acec701c68e1503d8", "kind": "v3", "amount0": "168976", "amount1": "-1205426

```

# Optimism 清算者の取引分解

## 仮説
相手の通常のSwapと清算を分離すれば、清算後に使ったプールと換金順を特定できる。市場では14件中13件が300秒超で、当該清算者は5件を取得した。

## 測定方法
提示された4取引と指定プールのSwapを起点に、中継から取引とreceiptを取得する。宛先・selector・清算者を照合し、LiquidationCall、Swap、Transferを取引内の順序で記録する。L2ガスとL1料金を分けて保存する。トークン数量は最小単位で記録し、相手の残高増加を当方の利益には算入しない。

## 前後比較
導入前の当方の照合件数は0件、確認済み清算経路は0件。導入後24時間のchecked_total、matched_total、経路別件数、RPCエラー数、未処理ブロック数を比較する。

## 制約
今回は取引解析専用のscout。実行契約、state overrideによる当方の清算試算、intentsは未実装。フラッシュ利用は仮分類で、提示された証拠取引が清算に該当するかも未確認。既存単位の内部設定との重複、コンパイル、実行結果は確認していない。指定プールを経由しない取引とログ走査範囲外の取引は捕捉できない。
