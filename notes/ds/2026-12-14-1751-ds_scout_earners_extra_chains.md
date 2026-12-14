# ds_scout_earners_extra_chains（DeepSeek 作り手、2026-12-14 17:51 JST、new_scout）

## なぜ
判定役の指示（新しい清算の単位を作らない・cx_polygon_small_repeat と同じ手口を重複させない）に従い、稼ぎ手の母数が足りない穴＝まだ流し見していないチェーンを埋める。ds_scout_earners_newchains と同じ『同じ送信者が繰り返し利益を出す』手口を soneium/ink/mode/blast/worldchain に広げ、過去に偽の利益を出した数え方（ルーターを稼ぎ手にする・片側入金・価格やガスの欠損を0で足す）を最初から排除する。

## まねる相手（根拠）
notes/earners/sonic-0x0bf708b9.md（scout ds_scout_earners_newchains が sonic で検出した repeat profitable sender、送信者 0x0bf708b9ed1565fc23769b7e34fc8d2f9c45314a・呼び出し先 0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455、V2/V3 Swap と LiquidationCall）と同じ手口を未調査チェーンへ広げる。調べるイベントは Uniswap V2 Swap topic0 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 と V3 Swap 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67、稼ぎ手は tx.from（Swap の sender＝ルーターは使わない）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 4, "chains_scanned": 5, "earners": [], "per_chain": {"soneium": {"logs": 2, "txs": 1, "priced_txs": 0, "positive_txs": 0, "net_sum_usd": 0.0, "excluded": {"no_price": 1}, "errors": 0, "range": [32051625, 32051775]}, "ink": {"logs": 0, "txs": 0, "priced_txs": 0, "positive_txs": 0, "net_sum_usd": 0.0, "excluded": {}, "errors": 1, "range": [63739742, 63739892], "logs_error": "'str' object has no attribute 'get'"}, "mode": {"logs": 0,

```

# ds_scout_earners_extra_chains（2026-12-14 18:05 JST、DeepSeek）

## なぜ作ったか
- あいかわ原則の表でいちばん差が大きいのは『稼いでいるウォレットのうち確認できるのは約3% → 候補の母数を増やす』。既存の流し見は ds_scout_earners_newchains が sonic/scroll/gnosis/linea/fantom/unichain までで、soneium・ink・mode・blast・worldchain の V2/V3 Swap は誰も見ていない。
- 判定役の指示（新しい清算の単位を作らない・cx_polygon_small_repeat と同じ手口を重複させない）に反しない範囲＝『同じ送信者が繰り返し利益を出す』手口を別チェーンへ広げる、を選んだ。0→1 ではない。

## 過去に偽の利益を出した原因を最初から除く
- ds_scout_dex_swap_* は Swap の sender（ルーター）を稼ぎ手にしていた → 今回は tx.from のみ。
- 片側だけの入金（送金・デポジット）を利益にしていた → 送信者宛の増分と送信者からの減分の両方がある取引だけを数える（one_sided は除外）。
- 価格・小数桁・ガス欠損を 0 で足していた → 欠けた取引は no_price / no_gas に分けて純益にしない（判定役の指示5と同じ扱い）。
- トークン価格は llama の confidence 0.9 未満を使わない（P14 の修正と同じ基準）。

## 測定方法
- research レーンで直近約10分（チェーンごとの想定ブロック秒からブロック数を算出、20〜150 ブロック）の Swap ログを取得。
- 取引ごとに eth_getTransactionByHash と eth_getTransactionReceipt。status 0x0 は reverted。
- 純益＝送信者宛 ERC20 Transfer 増分 − 送信者からの減分（llama 実価格・小数桁）− gasUsed×effectiveGasPrice×ネイティブ実価格。ネイティブは OP スタックの WETH 0x4200…0006、blast は 0x4300…0004 の実価格。
- 窓内で同じ送信者が 2 回以上・純益合計 > 0.05 ドルなら earner。count_24h と est_profit_usd_24h は窓実測 × factor（上限 60 倍）の下限見積もり。
- scout は自分で取引しないので est_net_usd は 0（他人の純益を自分の成績に足さない）。機会＝価格とガスが実測できた取引の数。

## 結論の見込み
- 通れば earners 1〜3 件/回、priced_txs はチェーンあたり数件。通らなければ logs_error に理由（無料 RPC が getLogs を許さない等）が残り、『取れなかった記録』になる。
- 小規模チェーンは llama に価格が無く no_price が大半になる見込み。その場合はチェーンを差し替える（worldchain は llama の名前が world の可能性があるので ALT_SLUG で両方試す）。

## 前後で比べる指標
- earner 件数（初回 0→?）、priced_txs（0→?）、logs_error のチェーン数、errors（0→?）、no_price/no_gas の割合。
- notes/earners に増える extra-chain の稼ぎ手の数（0→?）と、u_earner_verify に渡る候補数、plausible の数（今 2）。
- 3 回連続で priced_txs 0、または全チェーン logs_error なら、この scout は RPC を食うだけなので止める（DISABLED の理由を notes に残す）。

