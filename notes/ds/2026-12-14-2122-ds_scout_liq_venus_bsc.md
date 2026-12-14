# ds_scout_liq_venus_bsc（DeepSeek 作り手、2026-12-14 21:22 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 21:00）の指示8に従い、Venus 清算の scout を作り直す。代表取引の値を全件に当てはめず、取引ごとに返済額・担保受取量（seizeTokens×exchangeRateStored/1e18）・小数桁・実測ガスを出し、txhash＋logIndex で重複を除き、観測件数と24時間集計を分ける。2件だけの相手は確定（earners）に載せず provisional に回す。

## まねる相手（根拠）
notes/earners/bsc-0x08707932.md（BSC 0x0870793286aada55d39ce7f82fb2766e8004cf43、呼び出し先 0x972207a639cc1b374b893cc33fa251b55ceb7c07、Venus/Compound v2 の LiquidationCall 相当＝liquidateBorrow と LiquidateBorrow イベント）。scout のため何を調べるかは why に記載（LiquidateBorrow(address,address,uint256,address,uint256) を8つの Venus マーケットで research レーンから取得し、receipt で1件ずつ検算）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 1, "earners": [], "earners_count": 0, "provisional": [], "provisional_count": 0, "chains_ok": 1, "window": {"from_block": 139296705, "to_block": 139296954, "blocks": 250}, "logs_seen": 0, "logs_new": 0, "empty_markets": 7, "getlog_errors": 1, "decode_errors": 0, "unpriced": 0, "txs": [], "observed_24h": 0, "coverage_blocks_24h": 250, "gap_blocks": 0, "sec": 0.94}

```

# ds_scout_liq_venus_bsc の作り直し（判定役の指示 8）

## 仮説
- notes/earners/bsc-0x08707932.md の「2 回・推定利益 0.0 ドル・平均ガス 0.043157 ドル」は、代表取引の値を全件に当てはめ、
  2 件だけで確定として掲載していたため、模倣の根拠にならない（判定役の指示 8）。
- Venus（Compound v2）の LiquidateBorrow は 1 件ごとに 返済額(repayAmount)・担保受取(seizeTokens×exchangeRateStored/1e18)・
  小数桁・実測ガス が取れるので、取引ごとに net_usd を出せば数字の真偽が決まる。
- 平常時は清算がまれなので、1 回の走査（250 ブロック ≒ 12.5 分）で見えた清算を state に 24 時間ためて集計する。

## 測定方法
1. research/bsc で最新ブロックを取り、直近 250 ブロックを 8 つの Venus マーケット（vBNB/vUSDT/vUSDC/vBUSD/vETH/vBTC/vXVS/vDAI）について
   topic0 = keccak("LiquidateBorrow(address,address,uint256,address,uint256)") で eth_getLogs する（正常な空結果と取得失敗を別に数える）。
2. txhash＋logIndex で重複を除き、data を ABI 復号して liquidator / borrower / repayAmount / cTokenCollateral / seizeTokens を得る。
3. 債務マーケットの underlying() と decimals() を state にキャッシュ、担保マーケットの exchangeRateStored() を清算ブロックで読む。
   担保 underlying = seizeTokens × exchangeRateStored / 1e18。
4. coins.llama.fi の実価格（bsc:0x...）で 担保受取額 − 返済額 を出し、receipt の gasUsed × effectiveGasPrice × BNB 実価格（WBNB）を引く。
5. 1 取引内に複数ログがあるときはガスを 1 回だけ引く。価格欠損・換算失敗は unpriced に分ける。
6. 24 時間は state に貯めた観測だけで集計（count_observed / est_profit_usd_24h）。外挿は count_24h_scaled / est_profit_usd_24h_scaled
   として別に持ち、coverage_blocks_24h を併記する。確定（earners）は観測 5 件以上だけ。それ未満は provisional。

## 前後で比べる指標
- 変更前：2 回・推定利益 0.0 ドル・平均ガス 0.043157 ドル（代表取引の当てはめ、2 件で確定扱い）。
- 変更後：logs_seen / empty_markets / getlog_errors、decode_errors、unpriced、1 件ごとの net_usd（txs）、
  count_observed、count_24h（観測集計）、count_24h_scaled（外挿）、coverage_blocks_24h、gap_blocks、earners と provisional の人数。
- 良い印：unpriced 0・decode_errors 0、空結果と取得失敗が分離、1 件ごとの net_usd が検算できる、観測 5 件以上の清算者だけが earners に載る。
- 悪い印：重複計上、全件同額の当てはめ、2 件の相手が earners に入る、gap_blocks が 1 日 2,000 ブロック超。

## 結論の見込み
- 大半の回は空結果（清算 0 件）になる見込み。それは 0 件として残し、取得失敗とは混ぜない。
- 急落時に清算がまとめて出た場合に、清算者ごとの実測 net_usd とガス代が取引ごとに残り、確定耳（earners）に上げられる。

