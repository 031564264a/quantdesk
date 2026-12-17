# cx_base_cbeth_reversal_window（Codex 作り手、2026-12-17 12:39 JST）

## なぜ
BaseのcbETH/WETHプールは市場表に実際の換金取引があり、既存の清算単位とは別に、確定済みSwap後の逆方向取引を測定できる。薄いプールのバックラン型に沿って、価格の歪みが残る時間と実際に往復を完結した競合の純益を調べる。

## まねる相手（根拠）
notes/sources/nomipoyo.md（thin-pool-backrun）。市場表 comp2_base_0x5f5c47 の換金者 0x6039b010413ee82c3a7d012e93f57604247e7403、selector 0xf35facc3、証拠取引 0xf8b9dd5b7f4842ef7f6af59bd78579b2594656888c2486e57ef371136b4c8596、Base V3プール 0xa9dafa443a02fbc907cb0093276b3e6f4ef02a46 の swap(address,bool,int256,uint160,bytes)。この取引は換金経路の根拠であり、バックラン利益の証明には使わない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"chain": "base", "pool": "0xa9dafa443a02fbc907cb0093276b3e6f4ef02a46", "sim_ok": false, "sim_net_usd": null, "calldata": null, "mode": "historical_scout", "rpc_calls": 17, "swaps": 0, "shocks": 0, "reversals": 0, "closed_cycles": 0, "observations": [], "errors_by_reason": {}, "head": 71441921, "from_block": 71441622, "to_block": 71441921, "blocks_scanned": 300, "lag_blocks": 0, "profitable_competitors_43200_blocks": 

```

# Base cbETH/WETH の逆方向取引の観測

## 仮説
市場表で確認できた換金先で、単一Swapによる2%以上の価格変化の後に、別の取引が5ブロック以内に歪みの半分以上を戻す場合がある。実際に利益を残す往復取引が繰り返されるかを調べる。

## 測定方法
確定済みブロックを25件ずつ読み、V3のsqrtPriceX96の二乗比から価格変化を測る。逆方向の別取引について、ブロック差と取引順、利用プール、送信者と呼び出し先の合算ERC20差額、実測ガス代とL1料金を記録する。清算を含む取引、別資産の出入り、cbETHの残高差、ネイティブ送付がある取引は往復利益から除外する。競合数は直近43,200ブロックの観測値とする。

## 前後で比べる指標
導入前は対象プールの歪み頻度、回復ブロック数、黒字の往復件数、競合数が未測定。導入後24時間で1,000ブロック当たりの歪み件数、回復までのブロック数の中央値、ガス後の競合WETH純増、RPC回数、未走査ブロック数を比較する。

## 判定上の制約
提示された証拠は清算の換金取引であり、バックランの実績は未確認。今回の単位は指定された型の探索専用で、競合の利益を当方の利益に計上しない。当方の売買経路と借入条件が未確定のため、本番契約、intents、sim_positive_stepは生成しない。capitalは将来検証する資金方式の仮分類。コードは提供材料だけで作成し、実行検証は行っていない。
