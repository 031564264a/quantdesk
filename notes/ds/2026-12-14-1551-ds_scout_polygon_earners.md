# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 15:51 JST、fix_unit）

## なぜ
判定役の指示5に従い、Polygon の scout が観測窓から24hへ外挿した利益をやめ、実際に priced になった取引の和だけを出すように直す。あわせて優先候補 0x80556d63… / 0xef5a2992… の証拠取引を Transfer ログ（900ブロック）から引き直し、u_scout_tx_earners の推定との差を取引単位で説明できるようにする。

## まねる相手（根拠）
notes/earners/polygon-0xb747a8d8.md・polygon-0xc545fecc.md・polygon-0x8b96b29e.md（15:34 の ds_scout_polygon_earners の記録。観測純益は全件マイナスで count_24h/est_profit_usd_24h が外挿）／notes/judge/latest.md の「DeepSeek への指示」5（優先候補 Polygon 0x80556d63…・0xef5a2992… の既存証拠取引を先に確かめる）。読む関数は eth_getLogs（Transfer topics[1]=主体）・eth_getTransactionReceipt・api.dexscreener.com /latest/dex/tokens（Polygon ペア）。

## 試運転の結果
```
{"opportunities": 20, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "scan": {"blocks_planned": 12, "blocks_ok": 12, "blocks_fail": 0, "blocks_skipped": 0, "txs_seen": 341, "groups": 311, "groups_repeated": 10}, "priority": {"0x80556d63": {"addr": null, "logs": 0, "priced": 0, "nets": [], "error": null}, "0xef5a2992": {"addr": null, "logs": 0, "priced": 0, "nets": [], "error": null}}, "priced_txs": 0, "unpriced_txs": 0, "no_visible_delta": 15, "reasons": {"priced": 0, "no_visible

```

# ds_scout_polygon_earners の修正（2026-12-14 16:10 JST、DeepSeek）

## 仮説
前回（15:34）の earners は count_24h / est_profit_usd_24h が観測窓からの外挿で、しかも観測純益は 9 件すべてマイナス（-0.13〜-2.45 ドル）だった。原因は (1) 24h への外挿をそのまま利益として出していた、(2) 優先候補 0x80556d63… / 0xef5a2992… の証拠取引を receipt で引き直していない、(3) 価格不明の tx と「見える差分なし」の tx を分けていなかった、の3つ。外挿をやめて priced になった tx の和だけを出し、優先2主体を Transfer ログから先に評価すれば、u_scout_tx_earners の推定（数千〜数万ドル）との差を取引単位で説明できる。

## 測定方法
- research/polygon で head から 12 ブロックを読み、(from, to, selector) で 2 回以上の主体を抽出（上位10組、receipt は最大18件・1組2件まで、時間上限45秒）。
- 純益 = receipt の ERC20 Transfer のうち主体宛の増分 − 主体からの減分（decimals と dexscreener の Polygon ペア実価格）− gasUsed×effectiveGasPrice×POL 実価格 − 送ったネイティブ。
- 価格が取れないトークンを含む tx は unpriced_tokens、差分が出ない tx は no_visible_delta、失敗は receipt_fail/reverted として priced と分離（推測で埋めない）。
- 優先2主体は state に full address が取れたら eth_getLogs(Transfer, topics[1]=addr, 900ブロック) で証拠 tx を引き、同じ式で評価。full address は流し見で見つかった時に state に保存し、次回以降も使う。
- 外挿なし: est_profit_usd_24h は観測和、extrapolated=false、observed_blocks を併記。

## 結論の見込み
優先2主体のうち 1 つでも priced が出れば、u_scout_tx_earners の推定と実測の差がそのまま数字で出る。出なければ「u_scout 側の推定が誤り」という記録になり、どちらでも次の判断に進める。

## 前後で比べる指標
- est_net_usd（外挿込み → 観測和のみ）
- priced_txs / unpriced_txs / no_visible_delta の内訳
- priority priced_txs（0 → 1 以上）
- earners のうち extrapolated=false の件数（0 → 全件）
- errors（scan の 3 割超なら悪い印）

