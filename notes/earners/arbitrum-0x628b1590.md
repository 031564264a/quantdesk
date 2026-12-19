# arbitrum 0x628b159026103e7915fb54712256d8a2c3262c47

（2026-12-19 12:55 JST、builder-pc。Silo v1 の PENDLE の silo 0xea9961280b48fe521ece83f6cd8a7e9b2c4ffc2e の清算者。RPC の答え fb-20261218-1735-silo1-arb-tx の txs の要約＝測った値）

証拠の取引：0x3fe31fa408500b9b4bed991e19f8a33f941ebec62a79002fb3a3a63f5d736513

- ブロック 533872251・成功・宛先 0x10d1b4a53ed2702632386adde9232b6b1bf39ae6（関数 0xe88e498b）・ガス 1,165,000（0.0000449 ETH）・ログ 23 本。
- silo 0xea996128：PENDLE（0x0c880f67）−286.209305・USDC.e +182.942857（借り手 0x7be48b7e69b51c8daafce350d17d02e38ab6cbe2 の借金の返済。
  借り手の担保の持分 0x4e873117 が 261.222066、借金の持分 0x94ed07ba が 119.993534 焼かれた）。
- 0xdbaeb7f0dfe3a0aafd798ccecb5b22e708f7852c：PENDLE +286.209305・WETH −0.174511。0x4d1576158518dd61924218446c1057cf03138d57：WETH +0.137168・USDC.e −182.942857（どちらも種類は未確認）。
- 0x7f21763bc20d29325fbe8431a53da0b9fe391c62 に **WETH +0.037343**（返済の約 31%。当時 約 58 ドル）。換金できないものは残していない。
- 種類：清算（Silo v1。担保を先に受け取り、同じ取引の中で売って返す。元手なし）。台帳（silo_or_firm）ではこの silo は 7 日で 1 回。
- paper の単位：bots/fb_liq_silo1_arb（notes/fb/2026-12-19-1255-fb_liq_silo1_arb.md）。
