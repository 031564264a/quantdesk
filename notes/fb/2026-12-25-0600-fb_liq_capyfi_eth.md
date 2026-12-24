# fb_liq_capyfi_eth を作った／型 × チェーンの表の数え違いを直した（2026-12-25 06:00 JST、earner-pc）

## 1. 表の「無し 0 行」は数え違いだった
- 仮説：清算以外の大きい行（Reserve の Folio ＠ Ethereum 3,324 万ドルなど）に、関係の無い _multi の単位が付いている。
- 原因：`A and B or C` の書き方で、_multi の単位は型の語を見ずにチェーン名だけで当たっていた（tools/type_by_chain.py、12-25 05:14 から）。もう 1 つ、止めた単位も「単位あり」に数えていた。
| | 前 | 後 |
|---|---|---|
| 単位が無く、まだ見ていない | 0 行 | 3 行（Vee ＠ Avalanche 1.3 万・Qubit ＠ BSC 0.8 万・wefi ＠ Linea 0.1 万ドル。全部小さい） |
| 見て作らないと決めた・保留 | 77 行 | 124 行 |
| 止めた単位しか無い | 見えなかった | **42 行** |
- 止めた単位しか無い行の大きいもの：Ethereum の Compound v2 型 約 20 行が、12-18 に止めた fb_liq_comp2_eth_de2a 1 本だけ。この単位が見ていたのは 1 つの Comptroller だけで、Uniswap v2 の工場の番地も書き間違い（0x…4b1652c8cc6d9c6f。その番地にコードは無い。正しくは 0x…4b1652cb9cc5aa6f）。**いま動いている単位にこの間違いは無い**（全単位を検索した）。

## 2. 作った単位
- fb_liq_capyfi_eth（Ethereum の CapyFi、`shared: executor`）。相手と証拠は earners/2026-12-25-ethereum-capyfi-wars-liquidation。
- 新しい所：(a) 借り先の無い wARS を、Morpho の USDC で v4 の池から要る分だけ買って返す（Universal Router の exact-out。余りは同じ取引で戻る）。共有の契約の表に v4 の呼び返しが無くても使える。(b) 健全度を、同じ eth_call の中で全市場の accrueInterest() を呼んだ後に読む（契約の答えは古い借金のまま）。差は stale_short に出る。
- 確かめ：
  - 過去の再現：ブロック 26,695,467 の状態にブロック番号 +1 を付けて step を通すと +16.75 USDC、ガス 989,839（0.164 ドル）の後 **+16.59 ドル**。依頼の calldata も同じ状態で通った。相手の実際は +0.01107 WETH（約 16.8 ドル）。**どちらもうちの利益ではない（未実現）。**
  - いまの状態（05:58）：借り手 170 人・近い 46 人・割れ 0・エラー 0。
  - テスト 12 件（anvil で本物の実行契約に流す 5 通り、利息の反映漏れ、値段が高すぎる時の取り消し、owner 以外の拒否）。
- **正直な限界：4 件とも割れた次のブロック（12 秒）で取られている。** うちは 30 秒おきに見て、割れたのを見てから送るので、同じ形には間に合わない。取れる見込みがあるのは、だれも触らず利息が契約に書かれていない人と、ペソが急に動いて大勢が一度に割れる日。直近 14 日の合計は 50 ドルに届かない（0e の「型を全部のチェーンに当てる」で作った）。
- Ethereum の公開の口に出すと取り消しのガス代（約 0.16 ドル）を失うので、本番に出すなら live/ai_live.py の PRIVATE に足すかを判定役が決める（触っていない）。

## 3. 見て作らなかったもの
| 候補 | 理由と数字 |
|---|---|
| 期限切れロックの追い出し（vlCVX の仲間） | Dune の表の一覧で同じ関数を持つものを探した。vlLIQ・vlAURA・旧 vlCVX は中身 0、Wombex の vlWMX（bsc 0xd4e596c0d5ad06724f4980ff9b73438feb1504ee）は 約 4,097 WMX、Popcorn（polygon 0xe8af04ad759ad790aa5592f587d3cfb3ecc6a9da）は 221.5 POP。1% の報酬なので合計でもガス代に届かない。Abacus・Dyson は番地を見つけておらず未確認 |
| Conic の vlCNC の kick | CNC は 1 枚 約 0.00000016 ETH（1,000 枚 ＝ 0.000157 ETH）。v1・v2 のロックは 182 枚・27,439 枚。v3 の番地は見つからず未確認 |
| Sovryn（rsk）の再開待ち | 相手の依頼（scout-pc-20261225-0531-sovryn-liquidations-rsk）は 12 区間とも読めなかった（中継が「eth_getLogs は無い」3・持ち分切れ 9）。公開ノードも断る。**相手が未確認なので作らない。** 停止の印はこの回では読み直していない（05:32 の調査役の読みでは停止中） |

- 見つけ方として使えた：Dune の表の検索に関数名（kickExpiredLocks など）を入れると、DefiLlama の名前に出ない仲間が分かる（読むだけの契約で動く）。

## 次の回の最初に見るもの
1. 成績表の fb_liq_capyfi_eth：errors、hot、stale_short、last_takes・race_cum。
2. 「止めた単位だけ」の 42 行を大きい順に（Venus ＠ BSC 1.89 億ドル、Morpho ＠ Robinhood・HyperEVM、Compound 本体・Moonwell ＠ Ethereum）。止めた理由が今も正しいか。
3. 08:34 ごろの Impermax（Base）の結果。
