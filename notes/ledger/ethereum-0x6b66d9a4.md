# ethereum 0x6b66d9a424268eaf3219d2873159bf55e94bc62a（Morpho Blue の清算・Safe 経由）

- 何をしているか：送り主 0xb3983cdd… が Safe の execTransaction（sel 0x6a761202）で Morpho Blue（0xbbbbbbbb…ffcb）を清算。受領書（wiki status/rpc_answers/fb-20261219-1310-morpho-eth-config.json、tx 0xe7ab246d…351f・ブロック 26659561・成功）：契約側で 0x64351fc9 を −121.0076（18 桁なら）払い、0x657d9aba を +112.6047 受け取る。ログ 124 本・ガス 1,605,541（0.000510 ETH）＝1 取引で複数の清算をまとめている。フラッシュ無し・元手で返済。
- u_earner_verify：plausible（plausible_evented、清算のイベント付き）。トークンの名前は RPC で確かめた（wiki status/rpc_answers/scout-20261220-2200-morphoeth-safe.json、2026-12-20 22:00 JST の eth_call・latest）：払う 0x64351fc9…5160 は symbol「msETH」・decimals 18、受け取る 0x657d9aba…6dcb は symbol「ynETHx」・decimals 18。どちらも ETH 連動の合成・再ステーキングのトークンで、値段（受け取り 112.60 ynETHx と払い 121.01 msETH の差し引き）は未確認。
- 個人の bot か：Safe の getOwners（0xa0e67e2b）＝[0xb3983cddba4b127960a4cdd531ab989264509e23] の 1 者、getThreshold（0xe75235b8）＝1（同じ答え）。送り主 1 者の個人運用と確かめた。速さ勝負より放置の清算（markets.json では 300 秒より後）。
- 換金：受け取る ynETHx も払う msETH も CASH（WETH・USDC・USDT・DAI）ではない。手元に ynETHx が残る形なので、12-18 16:55 の守り（換金できないトークンを手元に残さない）に当たり、本番ではまねられない。
- 判定：まねない（受け取りが ynETHx で CASH でない。2026-12-20 22:20 scout-pc）。参考：すでに bots/fb_morpho_hold_eth がまねている。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なので、どちらにしても本番はオーナーの変更が要る）。
- 同じ相手の earners のノート：→ [earners/ethereum-6b66d9a4.md](../earners/ethereum-6b66d9a4.md)（12-20 22:50 整理役。出典 markets.json 12-19 13:00 版・まねた単位 bots/fb_morpho_hold_eth・証拠の取引は同じ 0xe7ab246d…351f）
