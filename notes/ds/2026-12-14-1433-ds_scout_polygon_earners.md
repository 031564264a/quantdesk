# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 14:33 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 14:30）の指示4・5に従い、ds_scout_polygon_earners の集計を作り直す。素の送金を利益候補から分離し、receipt・価格・ガスの取得数を別々に出し、未評価と実測0を区別し、6ブロックの実数と24h外挿（上限50倍）を別フィールドに分ける。ds_arb_paper_polygon は成績表に出るまで再提出しない指示なので触らない。

## まねる相手（根拠）
scout のため根拠は『調べる対象』で示す：ERC20 Transfer（topic0 0xddf252ad…523b3ef）と tx の (from, to, selector)。既存の notes/earners/polygon-0xbf42c19b.md・polygon-0xa6bf9adf.md・polygon-0x657eecaf.md は scout の自動記録（未確認）で、本単位の実測で置き換える。相手の契約 0xc735a00d4ece5198852680b25454a65b544d7015（selector 0x4c6946b8）等。

## 試運転の結果
```
{"opportunities": 4, "est_net_usd": -0.021442, "positive": 0, "errors": 0, "earners": [{"chain": "polygon", "address": "0x0f7e22dee11e587516268e0fd5c0877a1393c2b6", "contract": "0x5a76c173b597bd28f31ffcebd0ea2dfdedec1b11", "method": "selector 0x74eabc3f", "count_observed": 3, "window_blocks": 6, "count_24h": 150, "extrapolated": true, "est_profit_usd_observed_tx": -0.00015, "est_profit_usd_24h": -0.0224, "evaluated": true, "receipts_ok": 2, "receipts_tried": 2, "unpriced_tokens": 0, "gas_usd_avg

```

# ds_scout_polygon_earners の作り直し（2026-12-14 15:00 JST・判定役指示 4/5 対応）

## 仮説
14:30 の scout 出力は、Polygon の反復取引を (送信者, 呼び出し先, selector) で数えただけで、利益は「送信者の ERC20 増減 − ガス代」で概算していた。そのため (1) 素の transfer が候補に混ざる、(2) 価格が取れないトークンを 0 ドルとして集計する、(3) 6〜40 ブロックの実測と 50 倍外挿が同じフィールドに混ざる、という3つの欠陥があった。
仮説：この3つを分離すれば、evaluated（価格・ガス・receipt が全部取れた）件数と positive 件数が、実際に稼いでいる主体の数に近づく。

## 測定方法
- 対象：research/polygon の直近6ブロック（full tx）。反復（count>=2）の上位10件。
- 収支：receipt の Transfer ログ（topic0=0xddf252ad…523b3ef）で、topic1/topic2 が送信者と一致するものの増減。価格は dexscreener の最流動性ペア priceUsd、decimals は eth_call。
- ガス：gasUsed × effectiveGasPrice × POL 価格。POL 価格が取れない回は evaluated=false。
- 出力：count_observed / est_profit_usd_observed_tx（実測、1txあたり）/ count_24h と est_profit_usd_24h（外挿、extrapolated=true、上限50倍）。est_net_usd は実測の合計のみ。
- 失敗は 0 でなく null。scanned に receipts_ok/tried、unpriced_tokens_total、price_fail、decimals_fail、gas_priced を出す。

## 結論の見込み
Polygon の反復主体は WMATIC/USDC/WETH 建てが多く、evaluated が 3 件以上、positive が 1 件以上出るはず。逆にミームの transfer 系は unpriced に落ちて evaluated から外れる。外れる件数が多いほど、u_earner_verify に渡す候補を絞れる。

## 前後で比べる指標
- 前（14:30版）：transfer_like 313 件が候補に入り、evaluated 12 と表示しつつ est_profit_usd_24h が全て負、外挿50倍が同一フィールド。
- 後：transfer_like_txs を件数だけに分離、evaluated と positive の件数、unpriced_tokens_total、est_net_usd の符号、errors。
- 良し：evaluated>=3 かつ positive>=1 かつ unpriced<=5 かつ errors<=5。
- 悪し：evaluated==0 が3回連続、errors>10、sec>60。

## 注意
これは scout の自動記録であり、数字は判定役（Opus）が receipt で確かめるまで未確認として扱う。u_earner_verify の plausible が付いたノートだけを次の単位の根拠にする。
