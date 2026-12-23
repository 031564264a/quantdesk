# まとめ仕分け 2026-12-23 20:30 JST（scout-fable-pc）

この回に仕分けた数（サーバーの値と、届いた受領書の答え。道具は RPC を呼ばない）：
- 流し見の当たり：**668,022 件**・50,784 組・46 チェーン（前の回 660,067 から +7,955。tools/scout_batch_hits.py）。深掘り候補 8 組、うち番地がノートに無いのは 5 組。
- 受領書の答え（scout-20261223-1935-f* の 23 本）：**124 取引・94 組**（tools/scout_batch_classify.py --id-prefix scout-20261223-1935-f）。深掘り候補 0。値段待ち 46、公開の入口の利用者 30、増えない 18。research の分（6 チェーン）にプラスの輪は無い＝稼ぎ手 0。
- 台帳（event_ledger の top 600）で番地がノートに無い行：88（全部 beefy_harvest。清算・競売は 0 行になった）。借り手の名簿 400 では 2 者。harvest の 88 行のうち 31 行を公開ノードの受領書で読んだ（下の表）。Ethereum 43 行・robinhood 14 行は公開ノードで読めず依頼に回した。
- 出した依頼：scout-20261223-2025-fgather-*（17 チェーン・696 取引）、2025-fresearch-*（13 チェーン・29 取引）、2025-fhits-ethereum（3）、2025-fharvest-{ethereum 43, robinhood 14}。計 787 取引（重なりあり）。

## 流し見の深掘り候補のうちノートに無かった 5 組（公開ノードの受領書）
| チェーン | 送り主 → 呼び出し先 | 取引 | 測った出入り | 判定 |
|---|---|---|---|---|
| polygon | 0xed2d5f94b53cbaca9e563e6ff7336235a37162e9 → 0x6f552deb6ec7446caa9bfbafa78f6de73f3ae521（0x5fe3f88b） | 0x2914383593730eb03604666a293dd0c5d89650586a1ec02e9c9edff581c3febd（ブロック 99209852） | 送り主が USDC.e 47,592.50 を出して USDC 47,593.31 を受け取る（+0.81）。相手は 1 つの口座 0x7bcd99ae。ガス 0.0661 POL | まねない（自分のお金 4.7 万ドルの両替。元手なしではない） |
| bsc | 0x783d7044cbfd2bca1b900551e298840c60794b01（自分あて・0x99e1d016） | 0xe632e700c22cdfa4bd631ba20d954cecefcd8cb774ad37018c675cd639b07eb6（ブロック 139974207） | USDT 100 を出して BTCB 0.002208 を受け取る。ガス 0.0000172 BNB | まねない（利用者の買い物。流し見の値段の付け方で利益に見えた） |
| ethereum | 0x8f39c770…→0x03978618…（0x807acd3b・13 回）、0x19ed284c…→0xd06f88e9…、0xceee0779…（自分あて） | 0xd2608c19…・0x88b53354…・0xdf127859… | 公開ノードで not_found | 未確認（依頼 scout-20261223-2025-fhits-ethereum の答え待ち） |
| bsc | 0x2ded6f76…（自分あて・0x34fcd5be） | - | 上の 0x783d7044 と同じ「口座そのものが契約」の形（読んでいない） | 保留（同じ形は 2 件とも利用者の両替だった） |

## 台帳の harvest の行（番地がノートに無い 88 行）のうち読めた 31 行
全部 Beefy の strategy の harvest(address)（0x0e5c011e）。送り主はほぼ 1 者 0x03d9964f…（Beefy の係。Base の 2 行だけ 0x558079b5…）。
| チェーン | 行 | 呼んだ人の受け取り（ラップした native） | ガス | 判定 |
|---|---|---|---|---|
| base | 14（うち 1 行は別の関数 0x4641257d で出入りなし） | 3.8e-09〜8.6e-07 WETH（中央値 約 2e-08） | 3.1e-06〜2.1e-05 ETH | 赤字（受け取りはガスの 1/10〜1/1000） |
| optimism | 10 | 2.4e-12〜2.0e-06 WETH | 1.4e-06〜3.3e-06 ETH | 赤字 9、とんとん 1（0xbf089a02…：+2.034e-06 対 ガス 2.000e-06） |
| avalanche | 2 | 1.3e-06・9.2e-05 WAVAX | 0.0071・0.0133 AVAX | 赤字 |
| bsc | 4 | 1.3e-08〜7.0e-07 WBNB | 0.00016〜0.00022 BNB | 赤字 |
結論：L2 の Beefy の harvest は係が赤字で回している、という 12-22 の結論（coverage_axes の harvest の行）と同じ。新しい相手は 0。Ethereum の 43 行は取り手が 3〜7 者いるので、答えが来たら呼んだ人ごとの差し引きを見る。

## 届いた受領書の仕分け（1935-f*）
| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（swap） | abstract | 0xb143f6ca | 0x508381b4 | 2 | swap2 | - | 1.57e-05 | 0x67bf9bac | 0x941494749f3f4563… |
| 値段待ち（swap） | arbitrum | 0xe6fec637 | 0x96daa0b8 | 1 | swap1 | USDC-765 WETH+0.5371 | 2.41e-06 | 0x000000e7 | 0x8e73aae43f5c3d7e… |
| 値段待ち（swap） | arbitrum | 0x154da24c | 0x00000000 | 1 | swap1 | USDT-71.2 WETH+0.04995 | 7.17e-06 | 0x00000000 | 0x0e97c8145aa096c1… |
| 値段待ち（swap） | arbitrum | 0xd6795530 | 0x00000000 | 1 | swap1 | USDC.e-25.52 | 3.64e-06 | 0x00000000 | 0x5e8b2726d438cc69… |
| 値段待ち（swap） | arbitrum | 0x38d9835b | 0x00000000 | 1 | swap1 | USDC-116.7 | 9.6e-06 | 0x00000000 | 0x8e650ad2c771180c… |
| 値段待ち（swap） | arbitrum | 0xad96d169 | 0x00000000 | 1 | swap1 | USDC-195.7 | 4.57e-06 | 0x00000000 | 0xd3120e9cdfa70d28… |
| 値段待ち（swap） | avalanche | 0x26384954 | 0x679ca43b | 2 | swap2 | - | 0.00601 | 0x74eabc3f | 0x49957652a4a8967c… |
| 値段待ち（swap） | avalanche | 0x0749cfff | 0x45a62b09 | 1 | swap1 | - | 0.0124 | 0xf1910f70 | 0xe99edc27438c8272… |
| 値段待ち（swap） | avalanche | 0x184418e0 | 0x45a62b09 | 1 | swap1 | - | 0.012 | 0xf1910f70 | 0xaca3ac089ede90ff… |
| 値段待ち（swap） | avalanche | 0xf04c572e | 0xfdacc52f | 1 | swap1 | - | 0.00295 | 0x2bf07dff | 0xd00d49eb546e0aea… |
| 値段待ち（swap） | avalanche | 0xfe04bdf5 | 0x20bb82bb | 1 | swap1 | - | 0.00458 | 0x6c68385c | 0x8bc0fa73a623286c… |
| 値段待ち（swap） | base | 0x01eccae4 | 0xe4a42541 | 1 | swap1 | USDC-105.5 | 6.4e-06 | 0x42377c20 | 0x68fda36240f472cd… |
| 値段待ち（swap） | base | 0x0151937d | 0xe4a42541 | 1 | swap1 | USDC-2503 | 6.08e-06 | 0x42377c20 | 0x4fc9d35a20b78c94… |
| 値段待ち（swap） | base | 0x013066b8 | 0xe4a42541 | 1 | swap1 | USDC-638.8 | 9.13e-06 | 0x42377c20 | 0xff52794c8e66f10f… |
| 値段待ち（swap） | base | 0x89de12b4 | 0x4d28d900 | 1 | swap1 | USDC-560.3 | 9.24e-07 | 0x827d6bd8 | 0x2ff5fe36e1c63501… |
| 値段待ち（swap） | base | 0x91796667 | 0x517f3765 | 1 | swap1 | USDC-4087 WETH+2.694 | 2.13e-06 | 0x6237c012 | 0xf30ad7aaf7f58515… |
| 値段待ち（swap） | base | 0xd4197c1a | 0x61040e14 | 1 | swap1 | USDC+7.324 | 5.54e-06 | 0x00002082 | 0x000f17803383ae82… |
| 値段待ち（swap） | base | 0x274517e4 | 0x61040e14 | 1 | swap1 | USDC+999.7 | 1.23e-05 | 0x00002082 | 0x9d8f464a47f63e73… |
| 値段待ち（swap） | base | 0x4596810c | 0x01ba2c82 | 1 | swap1 | USDC+121.6 | 3.26e-06 | 0x046b69c7 | 0x83ea5051dd239781… |
| 値段待ち（未知トークンが増える） | base | 0xb6038ef5 | 0x0fef9e88 | 1 | loop_pos1 | USDC+1500 | 5.54e-06 | 0x3593564c | 0xeedf917ecbca8a51… |
| 値段待ち（swap） | ethereum | 0xec67c258 | 0xec67c258 | 2 | swap2 | USDC+196.6 | 0.00014 | 0x34fcd5be | 0x322a39e715b6b74a… |
| 値段待ち（swap） | ethereum | 0xe4dde2c5 | 0xcad288e7 | 2 | pay1 swap1 | USDC+495.6 | 0.00045 | 0xec162e28 | 0x24a01de3a58ac98c… |
| 値段待ち（swap） | ethereum | 0x38e59dcc | 0x9008d19f | 2 | swap2 | USDT-106.4 WETH+0.0706 | 9.56e-05 | 0x13d79a0b | 0x824aac45f0de8316… |
| 値段待ち（swap） | ethereum | 0xa62dc925 | 0xa62dc925 | 1 | swap1 | - | 0.000533 | 0x99e1d016 | 0x09ca82702e2d81d2… |
| 値段待ち（未知トークンが増える） | ethereum | 0xa7842153 | 0x9008d19f | 1 | loop_pos1 | - | 4.34e-05 | 0x13d79a0b | 0xbc73728b83a93f0b… |
| 値段待ち（swap） | gnosis | 0x6687a25e | 0x841956fb | 2 | swap2 | WETH+1.327 | 0.000623 | 0x791fefbd | 0x109043f74086dad3… |
| 値段待ち（未知トークンが増える） | gnosis | 0x171b25bc | 0x30809644 | 1 | loop_pos1 | - | 2.08e-11 | 0x522bb704 | 0xac5dc6a176c1737d… |
| 値段待ち（swap） | ink | 0x5996a5e6 | 0x95acbf0a | 1 | swap1 | - | 3.38e-06 | 0x39ecce49 | 0x6f5a2e477076494a… |
| 値段待ち（swap） | katana | 0x84792c2a | 0x22ea738c | 5 | swap5 | - | 6.52e-05 | 0x2f139e4f | 0xee23dc32d92f0958… |
| 値段待ち（swap） | monad | 0x302aac7c | 0x88888888 | 1 | swap1 | - | 0.104 | 0x60fc8466 | 0x77ec4370ab782284… |
| 値段待ち（swap） | optimism | 0xc4c62b05 | 0x9ee35bf1 | 2 | swap2 | USDC-42.38 | 2.81e-06 | 0xa026383e | 0x0b350811b26a876a… |
| 値段待ち（swap） | optimism | 0x1b824b73 | 0x98374401 | 1 | swap1 | USDC-21.8 WETH+0.01561 | 1.13e-06 | 0x49c36c07 | 0x690f78da713ce78b… |
| 値段待ち（swap） | plasma | 0xeeadfa14 | 0x807f4e28 | 5 | swap5 | - | 0.44 | 0x04e45aaf | 0x8c908da173021309… |
| 値段待ち（swap） | robinhood | 0x04038ca8 | 0x02201e6f | 2 | swap2 | - | 1.17e-05 | 0x865f5093 | 0xb5c86c0d3e100570… |
| 値段待ち（swap） | robinhood | 0x00553c76 | 0x22d3c5ff | 1 | swap1 | - | 6.94e-06 | 0xac9650d8 | 0x53c01732e1e1a322… |
| 値段待ち（swap） | robinhood | 0xcf16e46f | 0x02201e6f | 1 | swap1 | - | 8.12e-06 | 0x865f5093 | 0xfbc769114c48bbf3… |
| 値段待ち（swap） | robinhood | 0x23daad87 | 0x02201e6f | 1 | swap1 | - | 8e-06 | 0x865f5093 | 0x00a009857cdcfb2f… |
| 値段待ち（swap） | robinhood | 0xcb04242b | 0x02201e6f | 1 | swap1 | - | 8.03e-06 | 0x865f5093 | 0x3a560817a380e86b… |
| 値段待ち（swap） | sonic | 0x0bf708b9 | 0xaa52bb81 | 2 | swap2 | - | 0.0199 | 0x5023b4df | 0x2d2a6e5284aa7d12… |
| 値段待ち（swap） | sonic | 0x789c8a8c | 0x6131b5fa | 1 | swap1 | - | 0.0114 | 0xe21fd0e9 | 0x1703092e979dae10… |
| 値段待ち（未知トークンが増える） | sonic | 0x789c8a8c | 0x29200853 | 1 | loop_pos1 | - | 0.067 | 0x9b5c1ee5 | 0xc6f3441dd1a45a7d… |
| 値段待ち（swap） | unichain | 0x4743cf8d | 0x1c30e55d | 3 | swap3 | - | 1.12e-06 | 0x2492c2ea | 0x0746185889704b84… |
| 値段待ち（swap） | unichain | 0xe75e6a3c | 0x5ba5d507 | 2 | swap2 | - | 1.91e-07 | 0x0000003f | 0x59a5e1b3fc7ceae9… |
| 値段待ち（swap） | unichain | 0xe6fec637 | 0x5ba5d507 | 1 | swap1 | - | 9.23e-08 | 0x0000003f | 0x997c813a2d954d22… |
| 値段待ち（swap） | unichain | 0xaef9f672 | 0x5ba5d507 | 1 | swap1 | - | 1.19e-07 | 0x0000003f | 0xebfd4f85bc7a7603… |
| 値段待ち（swap） | unichain | 0xc2107b85 | 0x5ba5d507 | 1 | swap1 | - | 9.61e-08 | 0x0000003f | 0x5cbeb94fae07baca… |
| まねない（増えない） | arbitrum | 0xf62b10b2 | 0x541e800c | 1 | loop_pos1 | USDC+0.04084 | 1.92e-05 | 0xae3c988d | 0xe705b1ce02afdbfe… |
| まねない（公開の入口の利用者） | arbitrum | 0x27fc1c62 | 0x278d858f | 1 | swap1 | USDC-91.08 WETH+0.06401 | 3.66e-06 | 0xa00597a0 | 0xfbab7df474fc6a83… |
| まねない（公開の入口の利用者） | arbitrum | 0x6a7f9c77 | 0x278d858f | 1 | swap1 | USDC-32.12 WETH+0.02257 | 7.54e-06 | 0xa00597a0 | 0xa12a046d9075c6e7… |
| まねない（公開の入口の利用者） | arbitrum | 0x0b5c27fe | 0x278d858f | 1 | swap1 | USDC-83.83 WETH+0.05891 | 2.94e-06 | 0xa00597a0 | 0xb349f6cf46dec99a… |
| まねない（公開の入口の利用者） | arbitrum | 0x819b75dd | 0x278d858f | 1 | swap1 | USDT-42.75 | 6.24e-06 | 0xa00597a0 | 0xea864e5648b4db39… |
| まねない（公開の入口の利用者） | arbitrum | 0x04cdfd4f | 0x278d858f | 1 | swap1 | USDC.e-42.65 | 3.72e-06 | 0xa00597a0 | 0x5119692160041da8… |
| まねない（公開の入口の利用者） | arbitrum | 0x20f170f5 | 0x278d858f | 1 | swap1 | WETH-0.1433 | 6.13e-06 | 0xa00597a0 | 0x893acd1ae2fedcf4… |
| まねない（公開の入口の利用者） | base | 0x5f127216 | 0x278d858f | 2 | swap2 | USDC+13.92 | 1.5e-06 | 0xa00597a0 | 0x96bee27c297d7e83… |
| まねない（増えない） | base | 0xdda74ef5 | 0x4337084d | 2 | flat2 | - | 2.01e-06 | 0x765e827f | 0x2d5d8840a8e121b7… |
| まねない（公開の入口の利用者） | base | 0x640e49d2 | 0x9ee35bf1 | 1 | swap1 | USDC-141.2 | 3.47e-05 | 0xa026383e | 0x8c25257a3d178dfa… |
| まねない（公開の入口の利用者） | base | 0x6a2e5938 | 0x9ee35bf1 | 1 | swap1 | USDC-505.7 | 4.17e-06 | 0xa026383e | 0xfb02eb3824a914f4… |
| まねない（公開の入口の利用者） | base | 0x059a8d5c | 0x9ee35bf1 | 1 | swap1 | USDC+81.36 | 2.08e-06 | 0xa026383e | 0x23147cd9641899e2… |
| まねない（公開の入口の利用者） | base | 0xa0280c52 | 0x9ee35bf1 | 1 | swap1 | USDC-13.92 | 2.19e-06 | 0xa026383e | 0x2bc56c4501b4aebc… |
| まねない（公開の入口の利用者） | base | 0x2b4062de | 0x278d858f | 1 | swap1 | USDC-28.25 | 8.54e-07 | 0xa00597a0 | 0x815fd56f3b55136d… |
| まねない（公開の入口の利用者） | base | 0xcf0eb1c4 | 0x278d858f | 1 | swap1 | USDC-1160 | 4.85e-06 | 0xa00597a0 | 0x2ea8580a0310d0e2… |
| まねない（公開の入口の利用者） | base | 0x0e85923b | 0x9ee35bf1 | 1 | swap1 | USDC-204.4 | 1.97e-06 | 0xc714e838 | 0xde471fa902cd5bdc… |
| まねない（公開の入口の利用者） | base | 0xea3d87e4 | 0x9ee35bf1 | 1 | swap1 | USDC-264.8 | 3.19e-06 | 0xc714e838 | 0x6ebf34443da35d58… |
| まねない（公開の入口の利用者） | base | 0x848a7b2f | 0x9ee35bf1 | 1 | swap1 | USDC-187.2 | 1.97e-06 | 0xc714e838 | 0x5ee19430ae13f860… |
| まねない（公開の入口の利用者） | base | 0xbc312a3c | 0xa24cef07 | 1 | swap1 | USDC-139 WETH+0.09738 | 4.28e-06 | 0x00003ab3 | 0x46e7816ae52efcbd… |
| まねない（公開の入口の利用者） | base | 0xd4311cea | 0xa24cef07 | 1 | swap1 | USDT-571.8 WETH+0.4 | 1.65e-05 | 0x00003ab3 | 0x060b500c41791433… |
| まねない（公開の入口の利用者） | base | 0x2c7f8401 | 0xa24cef07 | 1 | swap1 | USDC-547 WETH+0.3833 | 9.59e-06 | 0x00003ab3 | 0x15c26e1e28cc6d56… |
| まねない（公開の入口の利用者） | base | 0x7c448adc | 0x9ee35bf1 | 1 | swap1 | USDC-247.3 | 1.97e-06 | 0xc714e838 | 0x2aff307f541b6077… |
| まねない（公開の入口の利用者） | base | 0x3cb8f282 | 0x9ee35bf1 | 1 | swap1 | USDC-64.73 | 3.26e-06 | 0xc714e838 | 0xb5ea1571f90e4472… |
| まねない（公開の入口の利用者） | base | 0xd0e2f1c6 | 0x9ee35bf1 | 1 | swap1 | USDC-213.5 | 4.15e-06 | 0xc714e838 | 0xec86e7933e29d8b3… |
| まねない（増えない） | base | 0x08f9d9ed | 0x4337084d | 1 | flat1 | - | 1.63e-06 | 0x765e827f | 0x047d88abcca70027… |
| まねない（増えない） | base | 0x817a7b98 | 0x5ff137d4 | 1 | flat1 | - | 1.91e-06 | 0x1fad948c | 0x1a6d62540f6c4c73… |
| まねない（増えない） | base | 0xebe98db1 | 0x21f38788 | 1 | loop_pos1 | WETH+6.546e-05 | 5.44e-05 | 0x00000000 | 0x22f45121b534a143… |
| まねない（増えない） | base | 0x8d47ba07 | 0x5ff137d4 | 1 | flat1 | - | 4.12e-06 | 0x1fad948c | 0x5a5e89a9f7bff741… |
| まねない（増えない） | base | 0x048ef106 | 0x00000000 | 1 | flat1 | - | 3.4e-06 | 0x765e827f | 0x6ac9b8876fc9f643… |
| まねない（増えない） | base | 0x4337466b | 0x4337084d | 1 | flat1 | - | 9.74e-07 | 0x765e827f | 0xcdd2cf2421ef49af… |
| まねない（公開の入口の利用者） | base | 0x38bd8c69 | 0x9ee35bf1 | 1 | swap1 | USDC+526.2 | 2.69e-06 | 0xa026383e | 0xfb0ad61627124116… |
| まねない（増えない） | ethereum | 0x1b2e668d | 0x9008d19f | 2 | loop_pos1 pay1 | USDT+0.2134 WETH-0.0001872 | 0.000194 | 0x13d79a0b | 0x14f6cd7122d8f68b… |
| まねない（増えない） | ethereum | 0x49406f6d | 0x9008d19f | 2 | loop_pos2 | USDT+0.01784 | 0.000121 | 0x13d79a0b | 0x266ff85d4a378531… |
| まねない（増えない） | ethereum | 0x7b5cb95e | 0x5ff137d4 | 2 | flat2 | - | 2.79e-05 | 0x1fad948c | 0x5a44bbd3d7a4f3da… |
| まねない（増えない） | ethereum | 0x48f07c16 | 0x00000000 | 2 | flat2 | - | 3.76e-05 | 0x765e827f | 0x796963f90a91fa49… |
| まねない（増えない） | ethereum | 0x433722d2 | 0x4337084d | 1 | flat1 | - | 4.57e-05 | 0x765e827f | 0xb3cb4b98def49291… |
| まねない（増えない） | ethereum | 0x43372efa | 0x00000000 | 1 | flat1 | - | 4.34e-05 | 0x765e827f | 0xb54e53f6f4c13f2e… |
| まねない（増えない） | ethereum | 0x0f3f4504 | 0xa7842153 | 1 | flat1 | - | 7.84e-05 | 0x9008d19f | 0xbedff2eef10f0d94… |
| まねない（増えない） | gnosis | 0x19a625fc | 0x5ee4265b | 1 | flat1 | - | 0.000923 | 0x1bb51292 | 0x641e6a7d47e8f54b… |
| まねない（増えない） | kaia-mainnet | 0x164ae798 | 0x87c0833a | 2 | flat2 | - | 0.0582 | 0xc597a61b | 0xc655cc1523d7aa9b… |
| まねない（増えない） | optimism | 0x29e0af9f | 0x4776b1aa | 1 | loop_pos1 | WETH+1.244e-05 | 6.54e-07 | 0x17451752 | 0xe71e0cc31eca01d4… |
| まねない（公開の入口の利用者） | polygon | 0x85861198 | 0x278d858f | 2 | swap2 | - | 0.128 | 0xa00597a0 | 0x02541405e796e59a… |
| まねない（公開の入口の利用者） | polygon | 0x706018c3 | 0x278d858f | 2 | swap2 | WETH+0.1737 | 0.121 | 0xa00597a0 | 0x92e147929e613b4b… |
| まねない（公開の入口の利用者） | polygon | 0x49fb0572 | 0x278d858f | 1 | swap1 | WETH-0.1217 | 0.0604 | 0xa00597a0 | 0x9a371b589a7454ab… |
| まねない（公開の入口の利用者） | robinhood | 0x7f3ae27b | 0x278d858f | 2 | swap2 | - | 5.57e-06 | 0xa00597a0 | 0x16079394e25ed432… |
| まねない（公開の入口の利用者） | robinhood | 0x88f14568 | 0x278d858f | 1 | swap1 | - | 3.03e-06 | 0xa00597a0 | 0xde47004f707f1200… |
| まねない（公開の入口の利用者） | robinhood | 0xd67f494a | 0x278d858f | 1 | swap1 | - | 5.22e-06 | 0xa00597a0 | 0x80c8c1dd74def487… |
| まねない（公開の入口の利用者） | robinhood | 0xc56b296d | 0x278d858f | 1 | swap1 | - | 7.43e-06 | 0xa00597a0 | 0x8b032c213eb7e8c2… |
