# cx_plasma_thin_reversal（Codex 作り手、2026-12-15 14:46 JST）

## なぜ
Plasmaで薄いプールの価格が大きく動いた後、数ブロック以内に逆方向の取引で利益を得ている主体を探す。既存のブリッジ資産監視とは観測条件を分け、往復取引の実績と価格が戻るまでのブロック数を測る。

## まねる相手（根拠）
notes/earners/bsc-0x306cd1b6.md、稼ぎ手 0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc、PancakeSwap V2系の逆方向Swap、追跡selector 0x27772d13・0xa5fdd7f6・0xc3c16ee4。u_earner_follow の verdict は plausible。ただし価格付き29件の純益合計は−1676.53ドルで、収益性の根拠には使わない。notes/sources/nomipoyo.md の thin-pool-backrun 型に従って別チェーンの稼ぎ手を探索する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_ok": 0, "sim_net_usd": null, "calldata": null, "chain": "plasma", "mode": "historical_scout", "rpc_calls": 2, "blocks_scanned": 180, "pools": 7, "shocks": 0, "reversals": 0, "closed_cycles": 0, "competitors": 0, "samples": [], "simulations": [], "race": "unknown", "skipped_blocks": 0, "head": 40337926, "sampled_txs": 0, "elapsed_sec": 0.373}

```

# Plasma 薄いプールの逆方向取引の探索

## 仮説
BSC の `bsc-0x306cd1b6.md` に記録された逆方向 Swap と同様の動きが、Plasma の V2 型プールでも発生し、価格変化後の数ブロックに小口で取れる余地が残る可能性がある。元の稼ぎ手は plausible だが、追跡した価格付き29件の合計は−1,676.53ドル、プラス率27.6%。手口の観測例としてのみ使う。

## 測定方法
- 900秒ごとに最新から3ブロック離した位置まで最大180ブロックを標本調査する。未観測区間は `skipped_blocks` に残す。
- V2 の Sync と Swap から取引前後の準備金比率を復元し、3%以上75%以下の変動を抽出する。
- 別取引による3ブロック以内の逆方向 Swap と、価格変動の90%以上の回復を区別する。競合数は調査した取引の送信者数とする。
- receipt の送信者に関する ERC20 増減を全て集計する。ネイティブ送付がなく、別プールの Swap があり、正味で1銘柄だけ増えた例を往復候補にする。現在価格を使った過去取引の概算は当方の成績から除外する。
- 標準形式の `swapExactTokensForTokens` で始点と終点が同じ経路のみ、自分の送信元・受取先、ガス上限、最低受取額、期限で eth_call する。他人の送信元での再生は行わない。
- 未知のルーターの返り値には受取残高の裏付けがない。成功時も `quoted_net_usd` は参考値に限定し、`sim_net_usd` は null、`positive` と `est_net_usd` は0に保つ。1Aの採用実績には含めない。

## 前後で比較する指標
| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| この単位の観測ブロック数 | 0 | 未測定 |
| 3%以上の価格変動件数 | 未測定 | 未測定 |
| 3ブロック以内の逆方向取引率 | 未測定 | 未測定 |
| 90%回復までの観測ブロック数中央値 | 未測定 | 未測定 |
| 往復候補数・競合送信者数 | 未測定 | 未測定 |
| 自分の送信元によるeth_call成功数 | 0 | 未測定 |
| 受取額を確認したガス後プラス件数 | 0 | 未測定 |
| RPC回数・errors | 0 | 未測定 |

## 制約と結論
提示資料だけで作成し、実行試験はしていない。Plasma の対象プール数、既存単位が動的に探索する全呼び出し先との重複、価格取得率は未確認。観測は標本調査であり、競争結果は unknown とする。送信・署名・承認操作は行わない。収益性の結論は実測後に残す。
