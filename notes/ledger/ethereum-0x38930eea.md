# ethereum-0x38930eea：beefy_harvest（harvest）

（2026-12-18 08:30 JST、Opus 定期調査。台帳 status/event_ledger.json 07:58 JST 版。数字は台帳の写し＝サーバー測定。受領書はこの砂場から読めていない）

- 台帳：全 117 件・7 日 27・24h 3・動いた日 29・送り主 1（11-18 19:44 JST〜12-18 06:20 JST）。
- 送り主の見本：0x7e79a817→0x1fd3a401 証拠 0xcbfb72d5c776ccc6e7da3c7a3ead336ffe13c253f0d2bfc81697c57486bec4a5
- 読み：Beefy の Ethereum の strategy（harvest イベント）。送り主は同じ顔ぶれ：0x7e79a817→契約 0x1fd3a401、0x4ed78170→契約 0x1b8b73c4、0xa88e98bb（自分宛て）、MEV 型 0x00ae3b7e→0x00acd500。数日おきに 1 回で速さ勝負ではない（放置型）。元手不要、報酬は WETH で換金不要。同じ系統の受領書は [[ethereum-0xdef1be4d]] で差し引きほぼ 0（+0.00000014 ETH）と測定済み。Ethereum は limits.yaml の max_gas_gwei 0。
- 判定：**まねない**（1 回の純益がガスとほぼ同じ・Ethereum は本番不可）
