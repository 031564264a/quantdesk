# arc 0x17288dfc86205301064577b98b02b81017e6f79c（Aave V4 の Hub。2026-12-24 13:09 JST、scout-fable-pc）

判定：**保留（借金のある入口 3 つの清算の件数は RPC の依頼 scout-fable-pc-20261224-1309-arc-aave4-liq の答え待ち。単位は無い）**。

- 見つけ方：調査の表（llama_survey）で番地がノート・bots に無い行を TVL の順に並べた中の、Arc の Aave V4（TVL 1.38 億ドル、理由 no_logs）。この番地は Hub で、イベントは入口（Spoke）が出すので調査の表では 0 件に見える。
- 測ったこと（eth_call、公開ノード rpc.beamrpc.com、13:07 JST の latest。tools/scout_batch_aave4_spokes.py に Hub の getAssetCount()＝5・getSpokeCount・getSpokeAddress で出した 8 つの入口を渡した。借金は getReserveTotalDebt × 値段の係の getReservePrice）：

| 入口（Spoke） | 借金 | 中身 |
|---|---|---|
| 0x18dde098d25722c14e09842a6fa7db6aafc395a2 | 64,692,522 ドル | USDC の借金だけ（もう片方の通貨は syrupUSDC＝担保）。値段が連動する組なので、割れるのは利息か syrupUSDC の値段の更新 |
| 0xb843bdc3a87a05e77e07df9fe48928b3a34b134d | 4,421,930 ドル | USDC 3,899,088・EURC 450,048・WETH 58,163・cirBTC 14,631。値動きで割れるのはここ（12-23 の earners/2026-12-23-avalanche-aave-v4-liquidation にある入口） |
| 0x4164ebcaf74670aa74c8d4f59de6157c0780f1bb | 57,893 ドル | USDC 57,724・EURC 169 |
| 0x42eab643…・0x5a10b153…・0x83d364db…・0xcbd466cb…・0xe8b890fe… | 0（道具の表に出ない） | 借金なし、または getReserveCount が答えない |

- 直近の清算（eth_getLogs、公開ノード）：直近 10 万ブロック（約 13.9 時間。1 ブロック 0.5 秒＝ブロック 37,884,041 と 37,984,041 の時刻の差 50,000 秒から）で LiquidationCall 0 件。それより前の 11 区間は道具の予算切れで読めていない（未確認）。
- 前の読み（12-23 21:46、notes/fb）：12-05 前後の 28/48 区間で清算 16 件、1 件 5,000 ドル未満、残りの読めた 3 件は 2.8〜40 ドル＝「いまは作らない」。この回で分かったのは、借金 6,469 万ドルの syrupUSDC の入口が別にあり、番地が bots・notes のどこにも無いこと。
- 何をしている市場か：Aave V4 の清算（健全度が 1 を割ると、1.24 に戻る額まで返せる。取り分は健全度が低いほど増える形）。取り手・速さ・元手は答えを読んでから。換金：担保は syrupUSDC・WETH・cirBTC・EURC。syrupUSDC を Arc の DEX で売れるかは未確認（売れなければ「まねない」）。
- 次：答えで件数と取り手を数え、syrupUSDC の入口に清算が 1 件でもあれば受領書で残りと売り先を読む。0 件なら、借り手の健全度の分布（利息だけで割れる時刻）を tools/scout_batch_comp2timed.py と同じ考えで読む。
- 13:11 追記：syrupUSDC の入口の Borrow は直近 10 万ブロック（約 13.9 時間、20 に分けて読めた）で 0 件。借り手の一覧が無いので健全度は読めていない。Borrow の直近 約 17 日を依頼した（scout-fable-pc-20261224-1311-arc-aave4-syrup-borrowers）。syrupUSDC が担保というのは「借金が USDC だけで、もう 1 つの通貨の借金が 0」からの見込み（担保の残高は読んでいない）。
