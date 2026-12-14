# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 13:51 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md）の『DeepSeek への指示』が最優先で、ds_arb_paper_polygon を『fix、直し方は H の1つ目（polygon-0x36025e75 に根拠を確定し QuoterV2 で同一経路の net を出す・race を記録）』と名指ししているため。汎用スキャン（機会2・positive 0・−0.0131ドル）をやめ、plausible になった Uniswap v3 循環裁定の手口1つに絞って net と min_size を測り直す。

## まねる相手（根拠）
notes/earners/polygon-0x36025e75.md（address 0x36025e75…、contract=Uniswap v3 の USDC/WETH 等プール、method=同一ペア複数手数料プール間の循環裁定。QuoterV2.quoteExactInput で周回見積→プールの Swap で実行。receipt で +200.14ドル、evidence tx 0xcc430007…。判定役 13:20 が plausible と確認）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "skipped_routes": 0, "block": 99012267, "gwei": 275.0, "top": []}

```

## ds_arb_paper_polygon 修正（2026-12-14・判定役 H の1つ目）

### 仮説
notes/earners/polygon-0x36025e75（plausible・receipt +200.14ドル）は Polygon の Uniswap v3 で、同一ペアの複数手数料プール間を周回する循環裁定（例 USDC→WETH→USDC を 0.05% と 0.3% プールで回す）を行っている。汎用スキャン（機会2・positive 0・−0.0131ドル）をやめ、この手口1つに絞れば機会の質が上がるか。

### 測定方法
- route: USDC.e/WETH と native USDC/WETH の (500,3000)(3000,500)(500,100)、三角 USDC→WETH→USDT→USDC。各 route を QuoterV2 `0x61ff…` に `quoteExactInput` で eth_call、0.5 USDC を回した amountOut を実額で取得。
- net = out_usd − 0.5 − gas_usd。gas_usd = gas_units(300k/450k) × 実測 gasPrice(gwei) × 1e-9 × MATIC 0.45。
- opportunities = 「乖離あり(gross>0)」の件数、positive = net>0 の件数、est_net_usd = gross>0 の net 合計（負けも合算）。前回の −0.0131 と同じ意味。
- プールが無い/流動性不足の revert は skipped（error と区別）。race は paper なので unknown（detect_block のみ）。won/lost は winner の観測が要るため次段階。

### 結論の見込み
0.5 USDC サイズでは、手数料 0.35% を超える乖離が出ても gross は ~0.0018ドル、gas ~0.005ドルに届かず net<0 になりやすい。この earner は大口で edge を取っており、live 上限 1回 0.50ドルでは成り立たない公算が高い。各 route の `min_size_usd_for_gas` を出し「黒字化に必要なサイズ」を数字で残す。これ自体が判定役の 1A 判断の材料になる（取れないなら取れないと書く）。

### 前後で比べる指標
- positive：前 0 → 後 >=1/日
- est_net_usd：前 −0.0131 → 後 >0 か 0 接近
- opportunities の定義を gross>0 に統一（ガス負けと乖離なしを分離）
