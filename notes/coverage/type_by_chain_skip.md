# 型 × チェーンの表で「作らない」と決めた行・突き合わせの誤り（1 行ずつ。日付・行・理由・数字）

| 日付 | 型 | プロトコル@チェーン | 理由 |
|---|---|---|---|
| 12-24 | Aave v3 型の清算 | Aave V3 ＠ Ethereum（突き合わせの誤り） | 表は fb_liq_aave2_eth（Aave v2）・fb_liq_aave4_*（Aave V4）が当たって「単位あり」だったが、v3 の Pool 0x87870bca を見る単位は 0 本だった。12-24 19:04 に fb_liq_aave3_main_eth を作った（12-05 に 16.7 時間で清算 3,793 件。fb/2026-12-24-1905-aave3-main-eth-facts） |
| 12-24 | Aave v3 型の清算 | Seamless V2 ＠ Ethereum（未確認のまま） | 番地を確かめていない（Seamless は Base の名前で、Ethereum の 4,108 万ドルが何の契約かをまだ読んでいない）。次の回に DefiLlama の調査（status/llama_survey）の番地から読む。作らないと決めたわけではない |
