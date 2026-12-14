# ds_thin_backrun_bsc_measure（DeepSeek 作り手、2026-12-15 05:55 JST、new_unit）

## なぜ
BSC の薄い PancakeSwap V2 プール（0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc）で、同一ブロック内の逆方向スワップによるバックランが実際に利益を出している（notes/earners/bsc-0x306cd1b6.md）。この型（thin-pool-backrun）の機会と、バックランされたか（race）を実測する単位が無いため、同じプールを監視して推定純益と競合の有無を測る。

## まねる相手（根拠）
notes/earners/bsc-0x306cd1b6.md: address 0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c, call target 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc, method thin-pool backrun (same block opposite direction swap on PancakeSwap V2 pool)

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"pool": "0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc", "token0": "0x0e3522f9ad1b92c9eca26935ccf141dfdef57777", "token1": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c", "base": "0x0e3522f9ad1b92c9eca26935ccf141dfdef57777", "quote": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c", "quote_price_usd": 440.3194366297494, "gas_usd": 0.003963, "last_block": 139365343, "scanned_from": 139365144, "races": [], "race_counts": {"lost

```

# ds_thin_backrun_bsc_measure（thin-pool-backrun の実測、2026-12-15）

## 根拠
- notes/earners/bsc-0x306cd1b6.md: 0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c が PancakeSwap V2 系プール 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc で同一ブロック内の逆方向スワップ（thin-pool backrun）を繰り返している。
- 型の出典: notes/sources/nomipoyo.md（thin-pool-backrun、試験中）。

## 仮説
薄い PancakeSwap V2 プールに大口スワップが入ると価格が 2% 以上歪み、直後に逆方向スワップ（バックラン）が入る。競合が先に取る場合もあれば、次ブロック以降に残る機会もある。機会ごとに推定純益と race（lost/unknown）を測れば、この型が paper で取れるかを数字で判断できる。

## 測定方法
- 中継 paper/bsc で pool 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc の Swap ログを取得。
- V2 Swap の amount0In/1In/0Out/1Out から、ブロック内のリザーブを順に復元し、スワップ前後の価格変化（impact）を計算。
- impact >= 2% かつ取引額 >= 50 ドルを機会として数える。
- バックランの推定純益は、スワップ後のリザーブとスワップ前の価格（fair price）から一定積プールの最適逆張り量を計算し、往復手数料 0.3% と実測ガス（eth_gasPrice × 180,000 gas × BNB 実価格）を引く。
- 同じブロックの後続、または次ブロックに逆方向スワップがあれば race=lost（winner_block を記録）、無ければ race=unknown として推定純益を計上。

## 結論の見込み
- 1 日数回の機会があり、その一部は競合に取られず残るなら、positive > 0 となる。
- ほぼ全て同一ブロックで取られていれば race=lost が多く、est_net_usd は 0 に近づく。
- 機会が 0 なら、このプールは既に競合が常時張り付いているか、大口スワップが頻発しない。

## 前後で比べる指標
- 前: 新規のため比較なし。
- 後: opportunities、est_net_usd、positive、race_counts.lost、race_counts.unknown を次回判定で確認。

## 注意
- 署名・送金・割り込みはしない。paper の中継読み取りのみ。
- 推定純益は実際のリザーブ・ガス価格・BNB 実価格（DefiLlama）を使う。

