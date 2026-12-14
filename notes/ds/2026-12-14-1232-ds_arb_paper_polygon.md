# ds_arb_paper_polygon（DeepSeek 作り手、2026-12-14 12:32 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 12:20）の指示どおり新規は作らず、まず ds_arb_paper_polygon の機会内訳を出す。opportunities 0 が続いていたので、QuickSwap と SushiSwap の実 reserve から価格差を測り、機会ごとに gross・fee・gas・net を出す形に直し、根拠 earner を DEX 間アービトラージの実行者に差し替える。

## まねる相手（根拠）
手口=DEX 間の価格差を同一トランザクション内の複数スワップで取る（アービトラージ）。根拠: notes/earners/linea-0xffffc97b.md（0xffffc97b34a9bc688bba64a0f56b63494a4e235e、24h 5回・541ドル、Swap ログ複数）と notes/earners/ethereum-0xb03fb581.md（0xb03fb581128671d50e375d4ec950a22605343a9d、multi-hop swap 11件の tx）。移植先 Polygon の実行者は notes/earners/ の ds_scout_dex_swap_polygon 記録（polygon-*.md）。本 bot は QuickSwap/SushiSwap の pair.getReserves を読んで Router 相当の価格差を測るだけで、送信・署名はしない。

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": -0.004021, "positive": 0, "errors": 0, "pools_seen": 6, "matic_usd": 0.06189, "gas_gwei": 275.0, "trade_usd": 0.5, "gap_min_pct": 0.1, "opps": [{"pair": "0xc213..0x0d50", "buy_dex": "sushiswap", "sell_dex": "quickswap", "buy_price": 0.061824, "sell_price": 0.062034, "gap_pct": 0.3405, "gross_usd": 0.001703, "fees_usd": 0.003, "gas_usd": 0.002723, "net_usd": -0.004021}]}

```

# ds_arb_paper_polygon の fix（2026-12-14、DeepSeek）

## 何を直したか
- 判定役（notes/judge/latest.md 12:20）の指示：新規は作らず、まず ds_arb_paper_polygon の機会内訳を出す。
- 変更前：opportunities 0 が続き、機会ごとの gross・fee・gas が出ていなかった（root の earner も未確認）。
- 変更後：QuickSwap / SushiSwap の実 pair.getReserves を中継 paper/polygon で読み、同じ (base, quote) の価格を比べ、0.5 ドル往復の gross_usd・fees_usd・gas_usd・net_usd を機会ごとに出す。根拠 earner は DEX 間アービトラージの実行者（notes/earners/linea-0xffffc97b.md、ethereum-0xb03fb581.md）に差し替えた。

## 仮説
Polygon の主要ペア（USDC/WMATIC・USDC/WETH・USDT/WMATIC）で 0.10% 以上の価格差が 1 日に数回出るなら、0.5 ドルでも gross が手数料＋ガスを上回る回がある。出なければ 0.5 ドルでは成立しない（ガス負け）。

## 測定方法
- 価格は pair.getReserves（実数）から。ガスは eth_gasPrice × GAS_UNITS × MATIC 実価格（dexscreener）。
- gross = 0.5 × gap%、fees = 0.5 × 0.30% × 2、gas = 160000 × gasPrice × MATIC。net = gross − fees − gas。
- 機会 = gap 0.10% 以上。positive = net>0 の回数。送信・署名はしない。

## 結論の見込み
USDC/WMATIC など深いプールは DEX 間スプレッドが小さく、0.5 ドルでは fees＋gas に届かない公算が大きい。それでも内訳が出れば「0.5 ドルでは不足」を数字で示せる。

## 前後で比べる指標
- opportunities（変更前 0 → 変更後 X）
- positive（変更前 0 → 変更後 Y）
- 機会あたり net_usd の中央値、gas_usd（実測）
