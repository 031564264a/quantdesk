# ethereum 0x6b66d9a424268eaf3219d2873159bf55e94bc62a（Morpho Blue の清算・Safe 経由）

- 何をしているか：送り主 0xb3983cdd… が Safe の execTransaction（sel 0x6a761202）で Morpho Blue（0xbbbbbbbb…ffcb）を清算。受領書（wiki status/rpc_answers/fb-20261219-1310-morpho-eth-config.json、tx 0xe7ab246d…351f・ブロック 26659561・成功）：契約側で 0x64351fc9 を −121.0076（18 桁なら）払い、0x657d9aba を +112.6047 受け取る。ログ 124 本・ガス 1,605,541（0.000510 ETH）＝1 取引で複数の清算をまとめている。フラッシュ無し・元手で返済。
- u_earner_verify：plausible（plausible_evented、清算のイベント付き）。ただし 2 つのトークンの名前・値段は未確認（RPC の依頼 scout-20261220-2200-morphoeth-safe の答え待ち：symbol・decimals・Safe の getOwners・getThreshold）。
- 個人の bot か：Safe の持ち主が送る形（送り主 1 者）。速さ勝負より放置の清算（markets.json では 300 秒より後）。
- 換金：受け取る 0x657d9aba が CASH（WETH・USDC・USDT・DAI）でなければ本番では送れない（12-18 16:55 の守り）。答えで確かめる。
- 判定：保留（すでに bots/fb_morpho_hold_eth がまねている。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なので、どちらにしても本番はオーナーの変更が要る）。
