# ds_scout_liq_minor_l2（DeepSeek 作り手、2026-12-14 11:14 JST、new_scout）

## なぜ
これまでの清算 scout は主要 L2（arbitrum/base/optimism/polygon）に偏り、判定（notes/judge 10:20）でも機会6・合計0.06ドルと振るわない。競争の少ない L2（linea/scroll/mantle/gnosis/celo/metis）の清算を新しい対象として調べ、繰り返し清算して稼ぐアドレスを探す。

## まねる相手（根拠）
scout のため特定の earner ではなく調査対象を why に記載（Aave v3 系 LiquidationCall と Compound V2 系 LiquidateBorrow を topic0 で読む）。参考：notes/judge の 2026-12-14 10:20 判定で ds_scout_l2_liq_aave は機会6・合計0.06ドル、linea の清算人は未調査。プールのアドレスを先に知らなくても topic0 で拾える。

## 試運転の結果
```
{"earners": [], "chains": ["linea", "scroll", "mantle", "gnosis", "celo", "metis"], "tx_found": 0, "tx_checked": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 2, "error_detail": ["celo:logs:{'code': -32602, 'message': 'block range extends beyond current head block: requested 85313729, head", "celo:logs:{'code': -32019, 'message': 'block is out of range'}"], "note": "\u7af6\u4e89\u306e\u5c11\u306a\u3044 L2\uff08linea/scroll/mantle/gnosis/celo/metis\uff09\u306e Aave v3 \u7cfb\u

```

# ds_scout_liq_minor_l2（scout）

## 仮説
清算の競争は主要 L2（arbitrum/base/optimism/polygon）に集中し、そこの scout は機会6・合計0.06ドルと振るわない（notes/judge 2026-12-14 10:20）。
競争の少ない L2（linea/scroll/mantle/gnosis/celo/metis）でも Aave v3 フォークや Compound V2 フォークの清算は起きており、少人数の清算人が繰り返し取っているはず。
プールのアドレスを先に知らなくても、LiquidationCall / LiquidateBorrow を topic0 だけで読めば清算人を拾えるので、新規市場の当たりを付けるのに使える。

## 測定方法
- research レーンで各チェーンの直近 250 ブロックの清算ログを topic0（コード内 keccak で算出）で取得。範囲上限に当たったら 50 ブロックで再試行。
- tx.from（清算人）ごとに回数を集計。receipt の清算人宛 ERC20 純増を、decimals（eth_call）と llama の実価格で USD 評価し、実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）を引く。
- 価格の取れないトークンは数えないので推定利益は下限。バッチ要求は送らない（中継が落ちるため、1件ずつ送る）。

## 結論の見込み
- うまくいけば 1〜3 件の反復清算アドレス（count_24h>=3）が取れ、その address と呼び出し先プールが次の paper 単位の根拠になる。
- 取れない場合は、対象チェーンに清算が無い／topic0 不一致／範囲上限。error_detail を見て対象チェーンを入れ替える。

## 前後で比べる指標
- opportunities（拾った清算 tx 数）
- earners の件数と count_24h>=3 のアドレス数
- error_detail の件数（範囲上限）
- est_net_usd（下限）
比較の基準：ds_scout_l2_liq_aave（機会 6・合計 0.06 ドル）。これを上回る新しい清算人・チェーンが見つかるかで判断する。

