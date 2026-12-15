# ds_scout_thin_backrun_ethereum（DeepSeek 作り手、2026-12-15 09:37 JST、new_scout）

## なぜ
Ethereum 本体の Uniswap V2 系プールで、同一ブロック内に大口と逆方向の 2 本目の Swap が入る thin-pool backrun を、Swap(topic0 0xd78ad95f…) ログとその tx の receipt（Transfer・実測ガス）から探す。既存の thin-pool-backrun scout は avalanche・bsc・polygon・sonic などに限られ、Ethereum 本体は未調査なので、同じ手口で繰り返しプラスになる送信者・呼び出し先を拾う。

## まねる相手（根拠）
scout のため why に記載。型の出典: notes/sources/nomipoyo.md（thin-pool-backrun）。同型の確認済み稼ぎ手: notes/earners/avalanche-0xcf4a86b7.md（呼び出し先 0xfae3f424a0a47706811521e3ee268f00cfb5c45e、同一ブロック逆方向 Swap の 2 本目）／notes/earners/bsc-0x29969301.md。

## 試運転の結果
```
{"errors": 0, "opportunities": 12, "est_net_usd": 0.0, "positive": 0, "earners": [{"chain": "ethereum", "address": "0x0c8c5891a41078cef36970932d5c05dc1de7288b", "contract": "0x0c8c5891a41078cef36970932d5c05dc1de7288b", "method": "Uniswap V2 \u7cfb\u30d7\u30fc\u30eb\u3067\u540c\u4e00\u30d6\u30ed\u30c3\u30af\u5185\u306e\u9006\u65b9\u5411 Swap\uff082 \u672c\u76ee\uff09\u306b\u3088\u308b thin-pool backrun\u3002\u672c\u4eba\u306e\u30c8\u30fc\u30af\u30f3\u6b63\u5473 \u00d7 DefiLlama \u5b9f\u4fa1\u683c

```

# ds_scout_thin_backrun_ethereum（新規 scout、2026-12-15 09:45 JST）

## 仮説
- 型：thin-pool-backrun（notes/sources/nomipoyo.md）。流動性の薄い Uniswap V2 系プールに大口の売買が入り、同一ブロック内で逆方向の 2 本目の Swap が入る。
- 確認済みの稼ぎ手（notes/earners/avalanche-0xcf4a86b7.md、bsc-0x29969301.md）はこの手口で 24 時間に複数回プラス。Ethereum 本体では未計測なので、同じ Swap ログから探す。

## 測り方
- 中継 research/ethereum で topic0=Swap(V2) のログを 25 ブロックずつ（1 run 最大 100 ブロック）取得。同一 (block, pool) で逆方向の 2 本目（別 tx）を候補にする。
- 候補 tx の receipt から pool の token0/token1 の Transfer を集め、送信者（from）と宛先（to）の正味を DefiLlama 実価格でドル換算。送付ネイティブと実測ガス（gasUsed×effectiveGasPrice）を引く。
- 本人（earner）の推定利益は earners にだけ入れ、当方成績 est_net_usd は 0、positive は 0 のまま（本人の観測を当方の成績に混ぜない）。
- 機会の速さ：同一ブロックの 2 本目なので speed_race=yes。検出ブロックと獲得ブロックは state の観測に block として残す（当方の送信はしない）。

## 期待と見込み
- Ethereum 本体の V2 系は BSC/Avalanche より競合が多いが、1 run 30〜100 ブロックで 200〜400 Swap ログが見込め、24 時間で数百〜数千ブロックを走査できる。
- 見つかった相手は未検証。u_earner_verify が receipt で確認するまで「本物と確認済み」とは書かない。

## 前後で比べる指標（変更前→後）
- Ethereum 本体の thin-pool-backrun scout：0 本 → 1 本（ds_scout_thin_backrun_ethereum）
- 1 run の swaps_seen / candidates / earners_count / observed_profit_usd_24h_total / errors
- 固定観測：blocks_scanned と errors、getLogs の拒否（中継 denied）増加なし

## 制限
- 価格は coins.llama.fi の現在価格（履歴価格ではない）。未上場トークンは unpriced として利益を主張しない。
- receipt の Transfer だけを見るため、ネイティブ ETH の受け取りは拾えない。コントラクト宛の利益は過大に出る可能性があるので verify 待ち。

