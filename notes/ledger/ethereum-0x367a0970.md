# ethereum-0x367a0970：beefy_harvest（harvest）

（2026-12-18 08:30 JST、Opus 定期調査。台帳 status/event_ledger.json 07:58 JST 版。数字は台帳の写し＝サーバー測定。受領書はこの砂場から読めていない）

- 台帳：全 94 件・7 日 25・24h 2・動いた日 29・送り主 2（11-19 03:53 JST〜12-18 05:57 JST）。
- 送り主の見本：0xa88e98bb→0xa88e98bb 証拠 0x6569485aef037858a62948aeec3adf390dea83d40783c2635452d006e9540772; 0x7e79a817→0x1fd3a401 証拠 0x973cbfd5f51b6755a8aca9780e695c57ff57c6c680d0a95bee05bfeb2c2f42bd
- 読み：Beefy の Ethereum の strategy（harvest イベント）。送り主は同じ顔ぶれ：0x7e79a817→契約 0x1fd3a401、0x4ed78170→契約 0x1b8b73c4、0xa88e98bb（自分宛て）、MEV 型 0x00ae3b7e→0x00acd500。数日おきに 1 回で速さ勝負ではない（放置型）。元手不要、報酬は WETH で換金不要。同じ系統の受領書は [[ethereum-0xdef1be4d]] で差し引きほぼ 0（+0.00000014 ETH）と測定済み。Ethereum は limits.yaml の max_gas_gwei 0。
- 判定：**まねない**（1 回の純益がガスとほぼ同じ・Ethereum は本番不可）
