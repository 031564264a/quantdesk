# 型 × チェーンの表で「作らない」と決めた行・突き合わせの誤り（1 行ずつ。日付・行・理由・数字）

| 日付 | 型 | プロトコル@チェーン | 理由 |
|---|---|---|---|
| 12-24 | Aave v3 型の清算 | Aave V3 ＠ Ethereum（突き合わせの誤り） | 表は fb_liq_aave2_eth（Aave v2）・fb_liq_aave4_*（Aave V4）が当たって「単位あり」だったが、v3 の Pool 0x87870bca を見る単位は 0 本だった。12-24 19:04 に fb_liq_aave3_main_eth を作った（12-05 に 16.7 時間で清算 3,793 件。fb/2026-12-24-1905-aave3-main-eth-facts） |
| 12-24 | Aave v3 型の清算 | Seamless V2 ＠ Ethereum（未確認のまま） | 番地を確かめていない（Seamless は Base の名前で、Ethereum の 4,108 万ドルが何の契約かをまだ読んでいない）。次の回に DefiLlama の調査（status/llama_survey）の番地から読む。作らないと決めたわけではない |
| 12-24 | Euler v2 の清算 | Euler V2 ＠ Sonic | 作らない（凍った市場）。12-24 19:50 に工場 0xf075cc86…4cfb（getProxyListLength 174）から全金庫を公開 RPC で読んだ。借金のある金庫 14。scUSD 1,540 万・wS 430 万枚・USDC.e 368 万・USDC 75 万＋72 万・stS 15.7 万枚は、どれも現金 0・年利が上限（69.31%／138.63%）に張り付き＝返されない借金に利息が積もっているだけ。現金のある動いている金庫は wS 3.15 万枚（年利 4.99%）・USDC.e 1,025・RZR 1,880 枚の 3 つで、合計 数千ドル。読むのに使ったのは totalBorrows・cash・interestRate だけで、担保の値段と借り手は読んでいない |
| 12-24 | Euler v2 の清算 | Euler V2 ＠ Avalanche・Binance・Plasma・Linea・Berachain | 作らない。調査役が 12-24 17:23〜17:30 に工場から読んだ（notes/ledger/batch-20261224-1723-euler-chains-state.md）：Avalanche は約 4,200 万ドルが担保割れか年利 0〜0.2% の凍った市場、Binance は 1,315 万ドルが年利の止まった凍った市場で動いているのは約 18 万ドル、Plasma は 97% が値段固定・年利 0、Linea は mUSD 11,779 ほか、Berachain は合計 約 27 万ドル |
| 12-24 | Euler v2 の清算 | Euler V2 ＠ Unichain | 保留。借金は WETH 270.5・ドル 約 2.7 万。40 日ぶんで読めた清算 7 件・実のあるもの 1 件（残り 約 6.5 ドル。notes/earners/2026-12-24-unichain-euler-liquidation.md） |
| 12-24 | Dolomite の清算 | Dolomite ＠ Ethereum | 作らない。Opus の稼ぎ手が 12-24 に読んだ（notes/ledger/ethereum-dolomite-0x003ca23f.md）：12-05 の清算 18 件のうち大口 9 件は許可制（別の番地で流すと 7 件が「Invalid partial liquidator」）、誰でも取れた 9 件はガスとほぼ同じ（+0.0001〜0.006 ETH） |
| 12-24 | Morpho の清算 | Morpho Blue ＠ Flare（突き合わせの誤り） | 単位はある（fb_liq_morpho_flr。名前が flr で、表の「Flare」と合わない） |
| 12-24 | Morpho の清算 | Morpho Blue ＠ World Chain（確かめ中） | 公開ノードが道具に無く、番地・売り場・直近の清算の印を依頼した（earner-fable-pc-20261224-1945-morpho-worldchain）。Morpho の API では 14 日に 443 件・差 887 ドル・清算者 17（notes/2026-12-24-1500-dune-liquidators.md）。答えが来たら fb_liq_morpho_op を写す |
