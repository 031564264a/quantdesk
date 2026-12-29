# 中継：見分けられない断り 13 種類を、別の提供元へ回す（12-30）

## 仮説
12-29 の深夜に本番へ戻した bot の一部が、同じ失敗を毎回くり返している。断っているのは一部の提供元だけで、別の提供元なら答えられる。

## 測定
### 1. 失敗の文を集めて、中継の見分け方にかけた
wiki の成績表 14 版（12-29 夜〜12-30 01:00）に残った、本番 31 本の失敗の文を全部集めた。14 種類は中継が見分けられず、bot にそのまま返していた。下の 13 種類を直した。残る 1 つ（mendi_linea の「Invalid params：getLogs scan work too large」）は、bot が 1 回に渡す市場の数を減らして対応済みなので変えていない。

| 断りの文（要点） | どの bot | 直した後 |
|---|---|---|
| Free API key required for heavy anonymous eth_getLogs (>50 blocks) | Avalanche・Polygon・Arbitrum・Optimism の 14 本 | 「50 ブロックまで」と覚え、広い読みは別の提供元へ |
| Block range limit exceeded（数が無い。chainstack） | morphopre_base・qidao_base・auction_folio_base | 断られた幅の半分を上限と覚える |
| query spans N blocks, but only 100000 are allowed | dolomite_arb | 100,000 と覚える |
| requested fromBlock N is before earliest available block M | aave3_sei | 別の提供元へ（古いログを持たない提供元と覚える） |
| state at height N is unavailable: failed to load state | aave3_sei | 同上 |
| eth_call rejected due to rate limit: server busy | aave3_sei | 混雑とみなし、少し休ませて別へ |
| upstream does not have the requested block yet | moonwell_base・silo3_xdc | 別の提供元へ |
| header for number not found | silo3_xdc | 同上 |
| invalid block range params（遅れた提供元） | fluid_poly・qidao_poly | 同上（ログの読みだけ） |
| service temporarily unavailable | aave3_linea・mendi_linea | 同上 |
| no available upstreams to process a request | aave4_avax | 同上 |
| Internal error（説明なし） | rmm_gnosis | 同上 |
| add 'address' or 'topics' to the log filter, or narrow the block range | aavefork_bsc_cb06 | 同上 |

- 1 つ目の文は「10 req/s」も含む。一番小さい数を上限と読む前の決まりのままだと 10 ブロックずつに分かれて読めなくなるので、書いてある所の数だけを取る。
- 文の中の「登録のコマンドを打て」には従わない（口座を作るのはオーナーの判断）。

### 2. いちばん困っていたもの：Sei の名簿
fb_liq_aave3_sei は、止めていた 12-25〜12-29 の間のログを一部の提供元が捨てており、名簿の読み取りが 12-25 の所（ブロック 250,809,273）から一歩も進んでいなかった（遅れ 712,014 → 720,542 ブロック）。
`evm-rpc.sei-apis.com` は 243,999,999 ブロックから答える（確かめた）。中継が断りを別へ回せば進む。

## 直したもの
- `quantdesk/agentdesk/rpc_relay.py`：上の表の文を見分ける（REQUEST_SHAPE_ERR・LOGS_MISSING_ERR・RATE_ERR・OLD_LOGS_ERR・RANGE_EXACT・RANGE_NO_NUM）。提供元は止めない。契約の取り消し（execution reverted）と、説明のある引数の誤りは今までどおり返す。
- `tests/test_relay_refusals_1230.py`（文 13 種類・覚えた上限・契約の取り消しは回さないこと）。
- `bots/fb_liq_aave3_sei/unit.py`：前もって集めた借り手 0 → 257 人。ブロック 244,002,000〜251,529,738（約 35 日）の借入・返済・清算の記録を全部読み（読めない区間 0）、12-30 01:12 に借金のあった人を全員入れた。
  - 直す前に動いていた名簿は 70 人。
  - **覆えているのは 約 2.4 万ドル（市場の借入 約 119.7 万ドルの 2.0%）だけ。** 残りの大半は WSEI の借入 約 114 万ドルで、35 日より前に借りた人のもの。番地は **未確認**（それより前の記録を出す無料の口が見つかっていない）。

## 前の値（12-30 00:33〜01:03、30 分）
本番 31 本で 9,469 回のうち、読みの失敗 535。多い順（1 回あたり）：aave3_sei 1.00・mendi_linea 0.70・dolomite_arb 0.59・aavefork_bsc_cb06 0.52・aave4_avax 0.37・fluid_arb 0.25・qidao_avax 0.12・aave3_avax 0.09。

## 後の値（12-30 01:33〜02:03、30 分）
本番 31 本で 11,982 回のうち、読みの失敗 111（0.9%。前は 5.6%）。失敗は全部 aavefork_bsc_cb06（251 回のうち 111 回）。ほかの 30 本は 0。
- その前の 30 分（01:18〜01:48）は 1.4%。
- 残った bsc_cb06 は、断り文「only serves recent blocks」を bot が休みの対象にしていなかったため（中継ではなく bot の側。12-30 02:20 に直した）。
- 言えないこと：読みの失敗が減っても、利益が増えるとは限らない。この 30 分に依頼（intent）は 0 件。
