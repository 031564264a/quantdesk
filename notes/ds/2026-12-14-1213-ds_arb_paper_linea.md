# ds_arb_paper_linea（DeepSeek 作り手、2026-12-14 12:13 JST、new_unit）

## なぜ
Linea で同一 tx 内に複数 DEX の swap をまとめ、USDC/USDT の実 Transfer を増やしている主体（0xffffc97b…、5 回で推定 541 ドル）をまね、WETH/stable の DEX 間価格差からアトミック裁定の機会を推定する。既存の ds_arb_paper_* の手口を、まだ paper 単位の無い Linea に広げる。

## まねる相手（根拠）
notes/earners/linea-0xffffc97b.md／address 0xffffc97b34a9bc688bba64a0f56b63494a4e235e／同一 tx 内で複数 DEX の swap（WETH/USDC・USDT の価格差を取る手口、scout ds_scout_dex_swap_linea の記録。数字は未検証）

## 試運転の結果
```
{"errors": 0, "pools_seen": 14, "eth_usd": 1476.32, "gas_usd_per_arb": 0.031169, "trade_usd": 0.5, "opportunities": 1, "est_net_usd": -0.029536, "positive": 0, "opps": [{"pair": "WETH/stable", "buy_dex": "nile", "buy_price": 1467.31, "sell_dex": "echodex", "sell_price": 1479.44, "gap_pct": 0.8267, "gross_usd": 0.004133, "fees_usd": 0.0025, "gas_usd": 0.031169, "net_usd": -0.029536}]}

```

# ds_arb_paper_linea（2026-12-14 12:xx JST）

## 仮説
notes/earners/linea-0xffffc97b.md の 0xffffc97b34a9bc688bba64a0f56b63494a4e235e は Linea で同一 tx 内に複数 DEX の swap をまとめ、USDC/USDT の実 Transfer 純増で 5 回・推定 541.56 ドルを出している（scout ds_scout_dex_swap_linea の記録、未検証）。Linea はアトミック裁定の競争が比較的少ない（objective の候補チェーン）。同じ「価格差を取る」手口を Linea の WETH/stable ペアに広げれば、往復手数料とガスを超える機会が残る可能性がある。

## 測定方法
api.dexscreener.com で WETH を含む Linea の WETH/stable プールの実 priceUsd（プールのリザーブ由来）を取得し、dexId ごとに流動性最大の 1 プールへ絞る。最小 dex と最大 dex の WETH 価格差 gap_pct を出し、trade 0.5 ドルでの gross から往復手数料 0.5% と、中継の eth_gasPrice x 概算ガス 220k x ETH 価格を引いて net を推定する。opportunities は gap_pct > 0.5% の回数、positive は net > 0 の回数、est_net_usd はその net 合計。quote が WETH のプールは priceNative で WETH 建てに直して比較する。

## 結論の見込み
Linea の WETH/stable は流動性が薄く dex 間スプレッドが残る可能性。ただし Dexscreener の priceUsd は数秒〜分遅れるので観測は下限。gas は Linea で数セント。

## 前後で比べる指標
- 変更前：Linea にアトミック裁定の paper 単位なし（0）。
- 変更後：opportunities / positive / est_net_usd / gas_usd_per_arb / gap_pct。
- 悪い印：10 回連続 opportunities = 0、または pool が 1 dex のみ。

## 留意
根拠の 541.56 ドルは scout の推定（未検証）。Opus の確認が要る。送信・署名・鍵・ファイル操作はしない。中継 research レーンは使わず paper レーンの軽い読み（eth_gasPrice のみ）に留める。
