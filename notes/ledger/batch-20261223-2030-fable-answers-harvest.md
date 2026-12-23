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


## 追記 20:55：Morpho の早期清算（PreLiquidate）を Ethereum・Base のほかのチェーンで探す
- 仮説：早期清算（earners/2026-12-23-base-morpho-preliquidation）は Ethereum と Base でしか数えていない。ほかの Morpho のチェーンにもあるかもしれない。
- 測定：tools/scout_batch_crashwin.py で 12-05 の 10 時間（unix 1796414000〜1796450000）を、番地を絞らず印 0xd5b01f148b35d6069b626af105bf8881bc2e30ee1ce3de4630903abab0ba8580 で読んだ。120 チェーンのうち全部の区間が読めたのは 36（arbitrum,ink,optimism,flr,gnosis,morph,pls,katana,mezo,hedera-mainnet,hdx,megaeth,kava,zksync,xdc,xp,manta,data,fantom,iotex-mainnet,fuse,obnb,wan,chiliz,cyeth,kcs,peaq,esc,oas,tko-mainnet,etn-mainnet,dymension,qiev3,etc,goat,nrg）。**36 チェーンとも 0 件。** arbitrum（40 区間）・optimism（18）・katana（全部）・ink（36）も 0。
- 読めなかった主なチェーン：bsc・avalanche・polygon・monad（40 区間中 34）・plasma・okb・stable・unichain など 84。0 件とは書かない。
- 結論：読めた範囲では、早期清算は Ethereum と Base だけ。作る候補は増えない。

## 追記 20:55：この回の依頼の答え（scout-20261223-2025-f* の 31 本・197 取引・146 組）
- 深掘り候補 1 組：ethereum 0x7e79a817 → 0x1fd3a401（0x08ec3e8a）。Beefy の harvest をまとめて呼ぶ相手で、6 取引の受け取り 0.002799 WETH に対しガス 0.002752 ETH＝差し引き +0.000047 ETH。まねない（とんとん）。
- Ethereum の harvest の行 43 のうち読めた 30：呼んだ人は 0x5e95dfb4（11 取引・受け取り 0・ガス 0.0047 ETH。係）、0x46565eed（5 取引・受け取り 0）、0x7e79a817（上）、0x00ae3b7e → 0x00acd500（1 取引・+0.000383 WETH・ガス 0.000127 ETH）。13 件は not_found。12-22 の結論（Ethereum は 3 者で 1 日 約 1.2 ドル）と同じ大きさ。
- robinhood の 14 行：係 0x8fbbf24a の earn()（0x4641257d）11 取引と Beefy の係 0x03d9964f の 3 取引。呼んだ人への受け取りは無い。まねない。
- 流し見の Ethereum の候補 3 件：0x8f39c770 → 0x03978618 は USDC 40 を払って 0.0281 WETH を受け取る買い物、0xceee0779 は USDC 11.3 でトークンを買う利用者。1 件は not_found。まねない（自分のお金）。
- research の分（13 チェーン・29 取引）にプラスの輪は無い＝稼ぎ手 0。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ethereum | 0x7e79a817 | 0x1fd3a401 | 6 | loop_pos6 | WETH+0.002799 | 0.00275 | 0x08ec3e8a | 0xd007010f6f902e71… |
| 値段待ち（swap） | arbitrum | 0xc3731ab6 | 0x00000000 | 2 | swap2 | USDT-1660 WETH+1.315 | 1.25e-05 | 0x00000000 | 0x791326a7cda8d31a… |
| 値段待ち（swap） | arbitrum | 0xebd773f4 | 0x00000000 | 1 | swap1 | USDC-1898 WETH+1.334 | 5.27e-06 | 0x00000000 | 0x24a6be0fbe314dae… |
| 値段待ち（swap） | arbitrum | 0x4c580945 | 0x00000000 | 1 | swap1 | WETH+0.1618 | 6.39e-06 | 0x00000000 | 0x6e20ee4c54ea27cb… |
| 値段待ち（swap） | arbitrum | 0xad96d169 | 0x00000000 | 1 | swap1 | WETH+0.09598 | 4.84e-06 | 0x00000000 | 0xf7c8b487a0c98cb6… |
| 値段待ち（swap） | arbitrum | 0xfee6a4df | 0x2d014117 | 1 | swap1 | USDC+3908 | 6.92e-06 | 0x3593564c | 0x0223db0b2c40f656… |
| 値段待ち（swap） | arbitrum | 0x9568a788 | 0x346ec0fa | 1 | swap1 | USDC+33.74 WETH-0.02226 | 4.33e-06 | 0x627dd56a | 0x45d313f0f9b0d9d2… |
| 値段待ち（swap） | arbitrum | 0xdb1da62c | 0x2d014117 | 1 | swap1 | USDC+31.98 | 3.16e-06 | 0x3593564c | 0x6bfb98b57e695f3e… |
| 値段待ち（swap） | avalanche | 0x0749cfff | 0x45a62b09 | 1 | swap1 | - | 0.0108 | 0xf1910f70 | 0x29e351abc554e6e3… |
| 値段待ち（swap） | avalanche | 0xfe04bdf5 | 0x20bb82bb | 1 | swap1 | - | 0.00135 | 0x6c68385c | 0xf62995cb1dca7f45… |
| 値段待ち（swap） | base | 0x91796667 | 0x517f3765 | 2 | swap2 | USDC-9764 | 5.35e-06 | 0x6237c012 | 0xa5eee8eac4456142… |
| 値段待ち（swap） | base | 0x282d0f95 | 0x61040e14 | 1 | swap1 | USDC-1639 | 6.99e-06 | 0x00002082 | 0xdbfd72a1901cbb8d… |
| 値段待ち（swap） | base | 0x682718ef | 0xf59b378e | 1 | swap1 | WETH+0.4545 | 8.53e-06 | 0xe00d469f | 0xe93a2686e60a51b9… |
| 値段待ち（未知トークンが増える） | cro | 0xe56a2b2d | 0xf968589f | 1 | loop_pos1 | - | 1.46 | 0xab4b3177 | 0x786b2fa211cb1a4b… |
| 値段待ち（未知トークンが増える） | ethereum | 0x03d9964f | 0x178877b1 | 1 | loop_pos1 | WETH+3.996e-05 | 0.000262 | 0x0e5c011e | 0xfc2d8e6a0b39204d… |
| 値段待ち（swap） | ethereum | 0x8f39c770 | 0x03978618 | 1 | swap1 | USDC-40 WETH+0.0281 | 0.00018 | 0x807acd3b | 0xd2608c19090435f1… |
| 値段待ち（swap） | ethereum | 0xceee0779 | 0xceee0779 | 1 | swap1 | USDC-5.661 | 0.000349 | 0x99e1d016 | 0xdf127859f1366818… |
| 値段待ち（swap） | ethereum | 0xae2fc483 | 0x1f2f10d1 | 1 | swap1 | USDT-2.979 | 0.000105 | 0x131bc283 | 0x0e7e678b1bdaf377… |
| 値段待ち（swap） | ethereum | 0x5b43453f | 0xe4169852 | 1 | swap1 | USDC-1.616e+04 USDT-1.272e+04 WETH-0.3103 | 9.08e-05 | 0x00000000 | 0x62e874583e75e58b… |
| 値段待ち（swap） | gnosis | 0x5f886cb3 | 0x6a000f20 | 2 | swap2 | WXDAI+3000 | 0.000142 | 0xe3ead59e | 0x80de67aaa525d8d6… |
| 値段待ち（未知トークンが増える） | gnosis | 0x171b25bc | 0x30809644 | 1 | loop_pos1 | - | 9.94e-12 | 0x522bb704 | 0xd76912ba29434417… |
| 値段待ち（swap） | gnosis | 0x3d045f52 | 0x6a000f20 | 1 | swap1 | - | 1.81e-05 | 0xe3ead59e | 0x3edc2141d500ddca… |
| 値段待ち（swap） | gnosis | 0x49719d25 | 0x6a000f20 | 1 | swap1 | - | 3.42e-05 | 0xe3ead59e | 0x42a85a07405d1728… |
| 値段待ち（swap） | ink | 0x1eaa95e8 | 0x112908da | 2 | swap2 | - | 3.44e-06 | 0x3593564c | 0x9c06e38f83f1d624… |
| 値段待ち（swap） | ink | 0x5d704522 | 0x112908da | 1 | swap1 | - | 1.49e-07 | 0x3593564c | 0x2b803e8ec291f964… |
| 値段待ち（swap） | ink | 0xb0da7679 | 0x112908da | 1 | swap1 | - | 1.28e-07 | 0x3593564c | 0x280fed4643ecbb54… |
| 値段待ち（swap） | ink | 0xbdc97050 | 0x112908da | 1 | swap1 | - | 3.71e-07 | 0x3593564c | 0xc092f004abbe0a1b… |
| 値段待ち（swap） | katana | 0x84792c2a | 0x22ea738c | 1 | swap1 | - | 1.06e-05 | 0x2f139e4f | 0x652b9c1784513466… |
| 値段待ち（swap） | mantle | 0x05b4d5e7 | 0x0c5dab72 | 5 | swap5 | - | 0.649 | 0x3f64adfd | 0x8694bca2b35c1510… |
| 値段待ち（swap） | mantle | 0x0e3fd56b | 0x5628a59d | 3 | swap3 | - | 0.0898 | 0x414bf389 | 0xd96068fdef74e3d5… |
| 値段待ち（swap） | mantle | 0x813aaee4 | 0xb52b1f5e | 3 | swap3 | - | 0.104 | 0x04e45aaf | 0x75c6cd9adc33aa5a… |
| 値段待ち（swap） | mantle | 0x8c37501e | 0xb52b1f5e | 2 | swap2 | - | 0.0198 | 0x04e45aaf | 0xb5e97d642fb8cfcc… |
| 値段待ち（swap） | mantle | 0x813aaee4 | 0x75587161 | 1 | swap1 | - | 0.3 | 0xa4fc442e | 0x317774b44811fa61… |
| 値段待ち（swap） | mantle | 0x8a0b8392 | 0x5628a59d | 1 | swap1 | - | 0.00959 | 0x414bf389 | 0xca59ce54bb3e8ad2… |
| 値段待ち（swap） | mantle | 0xe7cac669 | 0x5628a59d | 1 | swap1 | - | 0.00831 | 0x414bf389 | 0x08b34f8820a051ee… |
| 値段待ち（swap） | morph | 0xc683fea8 | 0xa7304d32 | 5 | swap5 | - | 9.94e-06 | 0x5ae401dc | 0xfe9aefd5487468b9… |
| 値段待ち（swap） | optimism | 0x18a3dcf7 | 0x98374401 | 3 | swap3 | USDC-114 WETH+0.08 | 2.18e-06 | 0x49c36c07 | 0xe06d14e2bcc51666… |
| 値段待ち（swap） | optimism | 0x1b824b73 | 0x98374401 | 1 | swap1 | USDC-975.7 WETH+0.7 | 9.87e-06 | 0x49c36c07 | 0x891fcc2addb80d2a… |
| 値段待ち（未知トークンが増える） | plasma | 0xa14efb40 | 0xd82743cc | 1 | loop_pos1 | - | 1.93e-09 | 0x00000000 | 0x57aaf2e29497066e… |
| 値段待ち（swap） | polygon | 0xe99bfc1e | 0x11111112 | 1 | swap1 | USDC+15.85 | 0.197 | 0x07ed2379 | 0x3fc3a67f54e5e26e… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0x154ad60c | 1 | loop_pos1 | - | 4.57e-06 | 0x4641257d | 0xee93c21de469f2d4… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0x299baf90 | 1 | loop_pos1 | - | 4.57e-06 | 0x4641257d | 0xe04668a6066b501d… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0x3fe6c0c3 | 1 | loop_pos1 | - | 4.56e-06 | 0x4641257d | 0x1ec3055290fc67ea… |
| 値段待ち（未知トークンが増える） | robinhood | 0x03d9964f | 0x51744155 | 1 | loop_pos1 | - | 9.79e-05 | 0x0e5c011e | 0xe69daa9e5c97224a… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0x5c818326 | 1 | loop_pos1 | - | 4.59e-06 | 0x4641257d | 0x0371470ee53ef1d2… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0x7e0bec40 | 1 | loop_pos1 | - | 3.02e-06 | 0x4641257d | 0xc1ffda9cb4dec3c4… |
| 値段待ち（未知トークンが増える） | robinhood | 0x03d9964f | 0x94eb2dde | 1 | loop_pos1 | - | 9.14e-05 | 0x0e5c011e | 0xb75a12bea27f7749… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0xac00d7bd | 1 | loop_pos1 | - | 4.57e-06 | 0x4641257d | 0x1392a4b36733016e… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0xcb3ce8b2 | 1 | loop_pos1 | - | 5.09e-06 | 0x4641257d | 0x96475b5194b8a03a… |
| 値段待ち（未知トークンが増える） | robinhood | 0x03d9964f | 0xd14df0d8 | 1 | loop_pos1 | - | 4.18e-05 | 0x0e5c011e | 0x8ad778fb483c0f0d… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0xe6b2d844 | 1 | loop_pos1 | - | 2.57e-06 | 0x4641257d | 0x38462e84fefee0b0… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0xf58dd191 | 1 | loop_pos1 | - | 2.73e-06 | 0x4641257d | 0xf3e098f6c318f652… |
| 値段待ち（未知トークンが増える） | robinhood | 0x8fbbf24a | 0xff737c78 | 1 | loop_pos1 | - | 5.05e-06 | 0x4641257d | 0x95c720eba346cea9… |
| 値段待ち（未知トークンが増える） | scroll | 0xaccb588d | 0x6c03890d | 3 | loop_pos3 | - | 2.48e-06 | 0x01000000 | 0x17710dcc46e4d80c… |
| 値段待ち（swap） | soneium | 0xcdf04ccd | 0x7e40db01 | 1 | swap1 | - | 1.79e-06 | 0x04e45aaf | 0xd1d933ad94db1d12… |
| 値段待ち（swap） | sonic | 0x0bf708b9 | 0xaa52bb81 | 1 | swap1 | - | 0.00994 | 0x5023b4df | 0x4d0396de33a7f6fb… |
| 値段待ち（未知トークンが増える） | sonic | 0x8312110f | 0x99774dfd | 1 | loop_pos1 | - | 0.0364 | 0xfdb5a03e | 0x899e8cea8fbc8140… |
| 値段待ち（swap） | sonic | 0xa2a05b91 | 0x5543c617 | 1 | swap1 | - | 0.00696 | 0xa026383e | 0xa0087f3f6a033338… |
| 値段待ち（swap） | sonic | 0xc6d5ad3c | 0x6b4d3056 | 1 | swap1 | - | 0.0252 | 0x3bf30f85 | 0xb9a0343ebcfb9736… |
| 値段待ち（swap） | unichain | 0xb747a8d8 | 0xbc728c14 | 5 | swap5 | - | 9.41e-06 | 0x2f139e4f | 0x3cb40eb283077f57… |
| 値段待ち（swap） | unichain | 0xe75e6a3c | 0x5ba5d507 | 2 | swap2 | - | 1.95e-07 | 0x0000003f | 0xccc247e1fda64e41… |
| 値段待ち（swap） | unichain | 0xaef9f672 | 0x5ba5d507 | 1 | swap1 | - | 1.13e-07 | 0x0000003f | 0xabc4c93cd12a502a… |
| 値段待ち（swap） | unichain | 0x129c7f15 | 0x5ba5d507 | 1 | swap1 | - | 9.1e-08 | 0x0000003f | 0xecd2b16a20867c62… |
| 値段待ち（swap） | unichain | 0xc2107b85 | 0x5ba5d507 | 1 | swap1 | - | 8.85e-08 | 0x0000003f | 0xe6b209a04b0f7236… |
| 値段待ち（swap） | unichain | 0x0f0067cd | 0x9c1a4960 | 1 | swap1 | - | 1.39e-06 | 0xfd66ae06 | 0x992055701eda6515… |
| 値段待ち（swap） | zksync | 0xab34aa7f | 0x1af23bd5 | 1 | swap1 | - | 2.01e-05 | 0xa0712d68 | 0xfb0cca7e9aec1441… |
| まねない（増えない） | arbitrum | 0xf62b10b2 | 0x541e800c | 1 | loop_pos1 | USDC+0.03616 | 1.75e-05 | 0xae3c988d | 0xfcc933ad8ffeb8ed… |
| まねない（公開の入口の利用者） | arbitrum | 0x7e4bf3bd | 0x278d858f | 1 | swap1 | USDC-12.54 WETH+0.008813 | 6.82e-06 | 0xa00597a0 | 0x81912e18ad29dd91… |
| まねない（公開の入口の利用者） | arbitrum | 0x66e31dae | 0x278d858f | 1 | swap1 | USDT-7.85 WETH+0.005511 | 3.29e-06 | 0xa00597a0 | 0x80365d119651b04b… |
| まねない（公開の入口の利用者） | arbitrum | 0x27fc1c62 | 0x278d858f | 1 | swap1 | USDC-91.38 WETH+0.06421 | 3.66e-06 | 0xa00597a0 | 0xe8cc08d2a2ae38d8… |
| まねない（公開の入口の利用者） | arbitrum | 0xd9e67df1 | 0x278d858f | 1 | swap1 | USDC-14.18 WETH+0.009967 | 3.07e-06 | 0xa00597a0 | 0xd4b41afc8857cfd7… |
| まねない（公開の入口の利用者） | arbitrum | 0x0b5c27fe | 0x278d858f | 1 | swap1 | USDC-110 WETH+0.07731 | 3e-06 | 0xa00597a0 | 0xac5a335e12f30d1c… |
| まねない（公開の入口の利用者） | arbitrum | 0x1d1fa210 | 0x96daa0b8 | 1 | swap1 | USDC-888.6 WETH+0.6242 | 2.43e-06 | 0x000000e7 | 0xbeaa7cda182df69c… |
| まねない（公開の入口の利用者） | arbitrum | 0xca372e59 | 0x96daa0b8 | 1 | swap1 | USDC-216.7 WETH+0.1522 | 2.38e-06 | 0x000000e7 | 0x6de152748de96262… |
| まねない（公開の入口の利用者） | arbitrum | 0x814de89e | 0x96daa0b8 | 1 | swap1 | USDC-172.9 WETH+0.1214 | 2.38e-06 | 0x000000e7 | 0x35fdb3342c5be491… |
| まねない（公開の入口の利用者） | arbitrum | 0xc933333c | 0x96daa0b8 | 1 | swap1 | USDT-71.56 WETH+0.0502 | 2.42e-06 | 0x000000e7 | 0x78fa2e60f5ab1222… |
| まねない（公開の入口の利用者） | arbitrum | 0xaef9f672 | 0x96daa0b8 | 1 | swap1 | USDC-301.8 WETH+0.2122 | 2.44e-06 | 0x000000e7 | 0x09c3e28b0d22f8cf… |
| まねない（公開の入口の利用者） | arbitrum | 0x570056a2 | 0x96daa0b8 | 1 | swap1 | USDC-279 WETH+0.1962 | 2.4e-06 | 0x000000e7 | 0x71074f74de457a72… |
| まねない（公開の入口の利用者） | arbitrum | 0x225ebe02 | 0x96daa0b8 | 1 | swap1 | USDC-387.5 WETH+0.2726 | 2.38e-06 | 0x000000e7 | 0xb11440d22765b330… |
| まねない（公開の入口の利用者） | arbitrum | 0x9e6441c6 | 0x96daa0b8 | 1 | swap1 | USDC-879.6 WETH+0.6187 | 2.44e-06 | 0x000000e7 | 0xb7ce85b2ffcffa04… |
| まねない（公開の入口の利用者） | arbitrum | 0x2559f2c1 | 0x96daa0b8 | 1 | swap1 | USDC-301.3 WETH+0.212 | 2.38e-06 | 0x000000e7 | 0xd11098d45977b861… |
| まねない（公開の入口の利用者） | arbitrum | 0x8309fe2e | 0x96daa0b8 | 1 | swap1 | USDC-664.1 WETH+0.4672 | 3.03e-06 | 0x000000e7 | 0xe1f6ce5b0d41778d… |
| まねない（増えない） | avalanche | 0xaee4b193 | 0xd1f6ca07 | 1 | flat1 | - | 0.0157 | 0x9324b8c2 | 0xc1d41c05c58d925a… |
| まねない（公開の入口の利用者） | base | 0x5f127216 | 0x278d858f | 2 | swap2 | USDC+11.46 | 1.41e-06 | 0xa00597a0 | 0x2ff8fcc06eaff29c… |
| まねない（増えない） | base | 0xe468c666 | 0x030f16c4 | 1 | loop_pos1 | USDT+1e-06 WETH+3.36e-06 | 3.23e-06 | 0x0f59f83a | 0xa33e666fd899cd51… |
| まねない（公開の入口の利用者） | base | 0x01b3245c | 0xe4a42541 | 1 | swap1 | USDC-265.1 | 4.95e-06 | 0x42377c20 | 0xb459fce12f75dd97… |
| まねない（公開の入口の利用者） | base | 0x01adc615 | 0xe4a42541 | 1 | swap1 | - | 7.77e-06 | 0x42377c20 | 0xa8f1ed87456e6ca9… |
| まねない（公開の入口の利用者） | base | 0x01929434 | 0xe4a42541 | 1 | swap1 | USDC-136 | 6.69e-06 | 0x42377c20 | 0x2df5f48cf098e3f0… |
| まねない（公開の入口の利用者） | base | 0x410541f6 | 0xe4a42541 | 1 | swap1 | USDC+110.5 | 3.75e-06 | 0x42377c20 | 0x7fdc48d1f981355a… |
| まねない（公開の入口の利用者） | base | 0x005387ca | 0xe4a42541 | 1 | swap1 | USDC+169.9 | 1.13e-05 | 0x42377c20 | 0x6834527d82069ca0… |
| まねない（公開の入口の利用者） | base | 0x00379b75 | 0xe4a42541 | 1 | swap1 | USDC+272.2 | 4.34e-06 | 0x42377c20 | 0x8b7f29d5c5bf8ed9… |
| まねない（公開の入口の利用者） | base | 0x26dc8e93 | 0x9ee35bf1 | 1 | swap1 | USDC+1102 | 2.17e-06 | 0xa026383e | 0x9b5adbb38f38556d… |
| まねない（公開の入口の利用者） | base | 0x195be063 | 0x278d858f | 1 | swap1 | WETH+0.003005 | 6.28e-07 | 0xa00597a0 | 0x7a8a975f1682de85… |
| まねない（公開の入口の利用者） | base | 0x638cfddb | 0x278d858f | 1 | swap1 | USDC-81.23 | 7.83e-07 | 0xa00597a0 | 0x9b09d84847e40c6a… |
| まねない（公開の入口の利用者） | base | 0x0504467c | 0x278d858f | 1 | swap1 | USDC+3035 | 6.66e-05 | 0xa00597a0 | 0x5c6bdf028867bd2c… |
| まねない（公開の入口の利用者） | base | 0x2524206e | 0x278d858f | 1 | swap1 | WETH+0.009737 | 1.51e-06 | 0xa00597a0 | 0x572124d62208c824… |
| まねない（公開の入口の利用者） | base | 0xbf360faf | 0x9ee35bf1 | 1 | swap1 | USDC-363 | 1.97e-06 | 0xc714e838 | 0x7872e2ccc60c5499… |
| まねない（公開の入口の利用者） | base | 0xa0280c52 | 0x9ee35bf1 | 1 | swap1 | USDC-3.187 | 2.12e-06 | 0xa026383e | 0xafee11fa6a0c3abb… |
| まねない（公開の入口の利用者） | base | 0x0880073c | 0x9ee35bf1 | 1 | swap1 | USDC-10.67 | 1.85e-06 | 0xa026383e | 0xd3ccb1073e4dc304… |
| まねない（公開の入口の利用者） | base | 0xb92a1b8a | 0xa24cef07 | 1 | swap1 | USDT-200.8 WETH+0.1405 | 6.26e-06 | 0x00003ab3 | 0xcd0c9dd78de54cc0… |
| まねない（公開の入口の利用者） | base | 0xbc312a3c | 0xa24cef07 | 1 | swap1 | USDC-139 WETH+0.09739 | 4.28e-06 | 0x00003ab3 | 0xdb7b4216b17ebf42… |
| まねない（公開の入口の利用者） | base | 0xa0f35412 | 0x9ee35bf1 | 1 | swap1 | USDC-226.3 | 2.73e-06 | 0xc714e838 | 0xcf56f705f1247586… |
| まねない（増えない） | base | 0x2a65e8f8 | 0x5ff137d4 | 1 | flat1 | - | 1.67e-06 | 0x1fad948c | 0x64057e91e36ef135… |
| まねない（増えない） | base | 0x26015ee0 | 0xec2c96e7 | 1 | flat1 | - | 8.51e-06 | 0xdb5c7e88 | 0xa9f93aba90fe789f… |
| まねない（増えない） | bsc | 0x01135eb9 | 0x01a21c85 | 1 | pay1 | - | 4.05e-05 | 0x67a4d73c | 0x5e905015a4865f2c… |
| まねない（公開の入口の利用者） | bsc | 0xb7d7bc61 | 0xd9c500df | 1 | swap1 | USDT-0.265 | 5.91e-06 | 0x3593564c | 0xb7808810ebb285de… |
| まねない（増えない） | bsc | 0xd88255f1 | 0x01a21c85 | 1 | pay1 | - | 4.02e-05 | 0x67a4d73c | 0xbbfa5963cd7e79ef… |
| まねない（差し引きマイナス） | bsc | 0x329ca263 | 0x836b336f | 1 | pay1 | USDC-7.307 | 3.55e-05 | 0x814920c0 | 0xcee5eb9258e89230… |
| まねない（増えない） | cro | 0x59c76ef8 |  | 2 | pay2 | - | 2.82 | 0x60806040 | 0x9211672010db0e7c… |
| まねない（増えない） | ethereum | 0x5e95dfb4 | 0xf4f748d4 | 7 | flat7 | - | 0.00416 | 0x36df7ea5 | 0xfa348b0f152759f8… |
| まねない（増えない） | ethereum | 0x46565eed | 0x78138875 | 5 | flat5 | - | 0.00772 | 0x710a9f68 | 0xe0974809a47a167d… |
| まねない（増えない） | ethereum | 0x5e95dfb4 | 0xe74379ed | 4 | flat4 | - | 0.000516 | 0x36df7ea5 | 0xae110968857e9376… |
| まねない（増えない） | ethereum | 0xab0efc80 | 0xf4f748d4 | 2 | flat2 | - | 0.000765 | 0x36df7ea5 | 0xb1fafcf74d70d7e9… |
| まねない（増えない） | ethereum | 0x9fbdcd96 | 0xf4f748d4 | 1 | flat1 | - | 0.000984 | 0x36df7ea5 | 0xf32b60048a6d7b05… |
| まねない（増えない） | ethereum | 0x00ae3b7e | 0x00acd500 | 1 | loop_pos1 | WETH+0.000383 | 0.000127 | 0x0101c02a | 0x56f85ec41371b22e… |
| まねない（増えない） | ethereum | 0x433722d2 | 0x4337084d | 1 | flat1 | - | 0.000261 | 0x765e827f | 0x991cb121461a9f0a… |
| まねない（増えない） | ethereum | 0x53479dff | 0x53479dff | 1 | flat1 | - | 2.22e-05 | 0x09c5eabe | 0xfaea52ea1581aea5… |
| まねない（増えない） | ethereum | 0x82f44167 | 0xf1b56438 | 1 | flat1 | - | 7.65e-05 | 0x12f87b31 | 0xf5379cc4a575f202… |
| まねない（増えない） | ethereum | 0x99b7a4af | 0xe45d1370 | 1 | flat1 | - | 0.000133 | 0x55f86501 | 0x2866be40a2ed9a6c… |
| まねない（増えない） | gnosis | 0xdcc2d8b1 | 0x25b6d9fa | 1 | pay1 | - | 3.73e-05 | 0x3c166727 | 0x892cd95efec5b0b1… |
| まねない（増えない） | gnosis | 0xcdbd0097 | 0xe88fb3f3 | 1 | flat1 | - | 1.4e-11 | 0x097cf566 | 0x13b5335e76659955… |
| まねない（増えない） | gnosis | 0xbadf0c93 | 0x1c232f01 | 1 | pay1 | - | 2.72e-12 | 0x18cbafe5 | 0x48f66448373ffa58… |
| まねない（増えない） | gnosis | 0x551fb67a | 0x46e03db2 | 1 | loop_pos1 | WXDAI+0.002842 | 5.7e-12 | 0xfd2548fb | 0xae37ad585a2541da… |
| まねない（増えない） | gnosis | 0xa0f1adcd | 0x3f44f0fc | 1 | flat1 | - | 6.99e-11 | 0x0102f9f3 | 0xb4b6b5eacc5f74af… |
| まねない（増えない） | gnosis | 0x72771977 | 0x46e03db2 | 1 | loop_pos1 | WXDAI+0.07271 | 0.0252 | 0xfd2548fb | 0xc10e7ff78a47923d… |
| まねない（増えない） | monad | 0x24fcaa72 | 0xd32edf66 | 1 | flat1 | - | 0.713 | 0x0c7abd22 | 0x6724aa31521c4218… |
| まねない（増えない） | monad | 0x1cda95b3 | 0xc30bfff3 | 1 | flat1 | - | 0.473 | 0x01729a47 | 0x043f71f983c7d3e1… |
| まねない（増えない） | optimism | 0x65c340eb | 0x81d40f21 | 1 | loop_pos1 | USDC+7.219e+04 | 1.55e-05 | 0x57ecfd28 | 0xd64e7c0c34b95f95… |
| まねない（増えない） | optimism | 0x26015ee0 | 0xec2c96e7 | 1 | flat1 | - | 4.16e-07 | 0xdb5c7e88 | 0xf288402729dc7706… |
| まねない（公開の入口の利用者） | polygon | 0x77277124 | 0x278d858f | 2 | swap2 | USDC.e-53.34 | 0.293 | 0xa00597a0 | 0xd462c13c0b034d33… |
| まねない（公開の入口の利用者） | polygon | 0xc75ff00b | 0x278d858f | 2 | swap2 | USDT+827.4 | 0.278 | 0xa00597a0 | 0xe5607bfe1349b0cc… |
| まねない（公開の入口の利用者） | polygon | 0x9e94c0fb | 0x278d858f | 2 | swap2 | USDC.e-157 | 0.108 | 0xa00597a0 | 0xb52024814f5f5d9b… |
| まねない（公開の入口の利用者） | polygon | 0x4b7da534 | 0x278d858f | 1 | swap1 | USDC+12.49 | 0.0676 | 0xa00597a0 | 0xe24d814fa45c6f18… |
| まねない（公開の入口の利用者） | polygon | 0x706018c3 | 0x278d858f | 1 | swap1 | WETH+0.2628 | 0.0622 | 0xa00597a0 | 0x7ab2ce414b6f3733… |
| まねない（公開の入口の利用者） | polygon | 0x55496fc2 | 0x278d858f | 1 | swap1 | USDC-139.9 | 0.057 | 0xa00597a0 | 0x2a4df3f21f5ce82f… |
| まねない（公開の入口の利用者） | polygon | 0xf55e41aa | 0x278d858f | 1 | swap1 | USDT-33.76 WETH+0.02289 | 0.0663 | 0xa00597a0 | 0x02978aa3ac7bb2fe… |
| まねない（公開の入口の利用者） | robinhood | 0x34e4ed64 | 0x278d858f | 2 | swap2 | - | 1.48e-05 | 0xa00597a0 | 0x5d52c8bad9e0d703… |
| まねない（公開の入口の利用者） | robinhood | 0x7f3ae27b | 0x278d858f | 1 | swap1 | - | 2.73e-06 | 0xa00597a0 | 0x924cbcd66ab51d49… |
| まねない（公開の入口の利用者） | robinhood | 0xb8281986 | 0x278d858f | 1 | swap1 | - | 5.41e-06 | 0xa00597a0 | 0x2146aa4c84b868b9… |
| まねない（公開の入口の利用者） | robinhood | 0xb1310cab | 0x278d858f | 1 | swap1 | - | 4.81e-06 | 0xa00597a0 | 0xedabfd17b661ed2b… |
| まねない（公開の入口の利用者） | robinhood | 0x814de89e | 0xc33acc93 | 1 | swap1 | - | 2.85e-06 | 0xa4000000 | 0xecf2dcc36a3b7d50… |
| まねない（公開の入口の利用者） | robinhood | 0xca372e59 | 0xc33acc93 | 1 | swap1 | - | 2.86e-06 | 0xa4000000 | 0xaa5cbece00bc5d89… |
| まねない（公開の入口の利用者） | robinhood | 0xeda04c95 | 0xc33acc93 | 1 | swap1 | - | 2.74e-06 | 0xa4000000 | 0xb6e7980adff628e8… |
| まねない（公開の入口の利用者） | robinhood | 0x1d1fa210 | 0xc33acc93 | 1 | swap1 | - | 2.68e-06 | 0xa4000000 | 0x6f5c3aa4051f1659… |
| まねない（公開の入口の利用者） | robinhood | 0xe6fec637 | 0xc33acc93 | 1 | swap1 | - | 2.74e-06 | 0xa4000000 | 0xec348de9ecab4e7c… |
| まねない（増えない） | robinhood | 0x8fbbf24a | 0x77f2e5da | 1 | flat1 | - | 4.15e-06 | 0x4641257d | 0xa45d552558b2ea94… |
