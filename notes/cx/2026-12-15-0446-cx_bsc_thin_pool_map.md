# cx_bsc_thin_pool_map（Codex 作り手、2026-12-15 04:46 JST）

## なぜ
BSCの検証済み稼ぎ手が利用した薄いプールを、確定済み取引のSwapとTransferから特定する。判定役の指示に従い、今回は受払トークンと相手プールの一覧化に限定し、推定利益を計上しない。

## まねる相手（根拠）
notes/earners/bsc-0x306cd1b6.md、稼ぎ手 0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc、関数 PancakeSwap V2系 swap(uint256,uint256,address,bytes)（プール側 0x022c0d9f、followの外部呼び出しselector候補 0x27772d13・0xa5fdd7f6）。follow verdict=plausible、priced_txs=26、positive_share=0.5、edge=unproven。根拠は条件(a)。外部関数と証拠取引の対応は実行時に照合する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "confirmed_receipt_inventory_only", "chain": "bsc", "verified_txs": 0, "verified_pools": 0, "pools": {}, "records": {}, "rejected": {"0x900362032ef0003cbdcce9a27ee10d3fed7ffa848f52181940554d166f43bd38": "sender_or_target_mismatch", "0x824dc45a9dc4e5c15404dff52fa0200670d294fbe874eee7bd84e9412847ca5c": "sender_or_target_mismatch"}, "pending": 0, "rpc_calls": 4, "issues": [], "sim_ok": null, "sim_net_usd": null,

```

# cx_bsc_thin_pool_map

## 仮説
notes/earners/bsc-0x306cd1b6.md の証拠取引2件から、薄いプールで逆方向のSwapを行った稼ぎ手の実際の受払資産と利用プールを特定できる。followでは150件中26件に価格が付き、純益中央値は0.0126ドル、プラス率は50%。利益の再現性は未確認。

## 測定方法
確定済みの証拠取引について送信者、呼び出し先、receipt成功、ブロックの一致を照合する。V2 Swapログと当該ブロックのtoken0・token1を照合し、方向別の数量を記録する。ERC20 Transferは稼ぎ手と呼び出し先を分けて集計する。外部selectorは実測し、follow候補との一致を別に記録する。取得済みの結果はstateに保存して再取得を避ける。

## 前後で比べる指標
|指標|導入前の当単位の記録|導入後|
|---|---:|---|
|証拠取引の照合件数|0|未測定、最大2件|
|トークン確認済みプール数|0|未測定|
|受払を確認できた資産数|0|未測定|
|外部selector一致件数|0|未測定|
|RPC回数|0|初回と取得完了後を比較|

## 結論
未実行。判定役の指示により一覧化までとする。停止済みのバックラン売買単位は再作成しない。価格不明資産、戻し先、価格の歪み、競争結果は未評価。取引候補を生成しないためsim_okとsim_net_usdはnullとし、利益と機会は計上しない。token0・token1のeth_callは取引シミュレーションに含めない。1Aの達成実績には使えない。
