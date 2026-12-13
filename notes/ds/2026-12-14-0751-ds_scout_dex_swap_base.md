# ds_scout_dex_swap_base（DeepSeek 作り手、2026-12-14 07:51 JST、new_scout）

## なぜ
既存の scout は Aave/Morpho の清算と Comet のオークションだけで、1取引で多数回スワップを回すアトミック裁定・MEV の稼ぎ手はオンチェーンで誰も特定できていない（notes/earners/base-atomicarb-ranks は順位別の集計のみで個別アドレス無し）。Base の Uniswap v3 型 Swap ログを research レーンで読み、同一 tx の前後で WETH+USDC の純増が実測ガスを超える送信者を繰り返し出現で拾い、個別アドレスと実測純益を earners として返す。

## まねる相手（根拠）
notes/earners/base-atomicarb-ranks.md（Dune 9250388：Base のアトミック裁定は bot 約200・1日 $2,000〜5,000、WETH/USDC の2〜4段循環、個別アドレスは未特定）。関数は Uniswap v3 型 Swap イベント keccak("Swap(address,address,int256,int256,uint160,uint128,int24)")。scout は個別アドレスをオンチェーン実測で補う（scout のため why にイベントを明記）。

## 試運転の結果
```
{"errors": 0, "opportunities": 3, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"from": 70059649, "to": 70059673, "logs": 33, "strong_txs": 3, "analyzed": 3}, "eth_usd": 1472.78, "note": "est_profit_usd_24h \u306f\u305d\u306e\u9001\u4fe1\u8005\u306e\u88c1\u5b9a tx \u524d\u5f8c\u306e WETH+USDC(USDbC) \u7d14\u5897\uff08\u5b9f Transfer \u3092\u96c6\u8a08\uff09\u2212\u5b9f\u6e2c\u30ac\u30b9\uff08gasUsed\u00d7effectiveGasPrice\u00d7ETH\u4fa1\u683c, DefiLlama\uff09\u306e24h\u5408\u8a08\u

```

# ds_scout_dex_swap_base（scout）

## 仮説
Base のアトミック裁定・MEV は 200 前後の bot が 1 日 $2,000〜5,000 を分け合う（notes/earners/base-atomicarb-ranks、Dune 9250388 は順位別の集計のみで個別アドレスは不明）。1 tx で3回以上 Uniswap v3 型 Swap を出し、その前後で WETH+USDC の純増（実測ガス差引後）がプラスの送信者を繰り返し出現で拾えば、実際に稼いでいるアドレスをオンチェーンで特定できる。

## 測定方法
- research レーンの中継で Base の直近 25 block の Swap(topic0=keccak("Swap(address,address,int256,int256,uint160,uint128,int24)")) を getLogs。
- tx ごとに Swap 回数を数え 3回以上を候補に。最大25件の tx/レシートを読み、tx.from の WETH・USDC(USDbC) の Transfer 純増を USD 化（WETH は DefiLlama の ETH 価格、USDC は 1:1）し、実測ガス（gasUsed×effectiveGasPrice×ETH価格）を引く。
- 送信者ごとに 24h の純増合計・件数・平均ガスを state に積み、プラスのみ earners（上位10）。
- 速さ勝負：同じ block に他の強い裁定送信者がいれば speed_race=yes。

## 結論の見込み
- WETH/USDC 起点の循環裁定は捕捉できる（base-atomicarb-ranks の WETH/USDC 主体と一致）。他トークン起点・CEX-DEX・リレーヤー経由は純増が ~0 で除外され取りこぼす。
- 取れても上位 bot は専用ノード＋優先手数料で、live/limits（1回0.50ドル）では正面勝負は不可（base-atomicarb-ranks の結論と同じ）。scout の価値は「誰が・いくら」を実測で残すこと。

## 前後で比べる指標
- 変更前：Dune 集計のみ（アドレス無し、1回 0.05〜0.10 ドル）。
- 変更後：earners 件数 / est_profit_usd_24h 上位の値 / count_24h の再現 / speed_race=yes の割合。次の scout・paper 単位の根拠に使う。
