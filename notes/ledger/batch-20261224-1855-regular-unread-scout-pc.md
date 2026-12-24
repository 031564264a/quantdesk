# 間をあけて繰り返す組の、受領書の無かった 111 組を 1 件ずつ読んだ（2026-12-24 18:50〜18:52 JST、scout-pc）

仮説：流し見の当たりのうち「5 回以上・2 日以上・間の中央値 20 分以上」の組（tools/scout_batch_regular.py。578 組、在庫の売買と分かって落ちたもの 422、残り 156）のうち、受領書を 1 件も読んでいない 111 組に、時間で始まる仕事が隠れているかもしれない。
測り方：例の取引を 1 件ずつ tools/rpc_quick.py で読み、tools/scout_batch_classify.py で分けた。**1 組 1 件なので、同じ組のほかの回は見ていない。**

結果：swap 84、loop_pos 12、読めず 9、flat 3、pay 3。**読めた 102 組のうち、時間で始まる仕事（keeper・分配・競売）の形は 0 組。** 読めなかった 9 組は未確認。

- 両側の売買は、1 つの通貨を払い別の通貨を受け取るだけで、流し見の「純益」は値段の付け方の差。元手が要る。
- 同じ関数が複数のチェーンにあるもの：0xf9dc9ce5（morph・optimism・berachain）、0x0193b9fc（base・bsc・avalanche の 0x8eed5e28…）、0x11ecdd04（0xef620a2b…、base・bsc）、0xc8b8d4b4。どれも読んだ 1 件は両側の売買。
- 輪（ethereum）：0x009a8dba… は 1 回 0.020〜0.041 WETH、0x00acd500… は 0.0084〜0.0137 WETH 増える。取引に付けた額が数 wei〜数百 wei の形で、ブロックの作り手への払いと同じブロックの取り合いは**見ていない（未確認）**。速さ勝負の裁定とみて深掘りしない。
- 0x0aa6f298・0x8a6df6c6・0xe56f811f（ethereum）の輪は 1 回 0.00036〜0.00082 WETH、ガス 0.00006〜0.00011 ETH。同じく作り手への払いは見ていない。
- base 0x49d7d4f1…（0x28b54326、5 者）：呼んだ人に 1.0595 枚（桁 6 とみた場合）の 0xb2000000… が届く。プールと換金の口の両方から出ているので、自分の LP の手数料の受け取りの形とみるが、確かめていない。
- gnosis 0xf75584ef…（0xb94c3609）：1 つの通貨を同じ枚数の 2 つのトークンに割る形。予測市場型のトークンの可能性があるので触らない（名前は確かめていない）。
- ethereum 0x5ac4c3f3…・0xd0a61f29…：USDC 781,752・50,000 を払い 0xa3931d71… を受け取る片道の買い（元手が大きい）。

| チェーン | 呼び出し先 | 関数 | 回数 | 間(時間) | 送り主の数 | 形 | 判定 | 読んだ取引 |
|---|---|---|---|---|---|---|---|---|
| ethereum | 0x33636d49fbefbe798e15e7f356e8dbef543cc708 | 0x3ea34dc0 | 9 | 2.6 | 4 | swap | 両側の売買（在庫）＝まねない | 0x387a2ac7f11a23890b0a5816178dca781b18bbd849430da478c15fc38416b124 |
| bsc | 0x5a8aeecacf4c16caf13259ff2e8285b34cdea16a | 0x4bb8ce75 | 8 | 0.5 | 1 | swap | 両側の売買（在庫）＝まねない | 0x831bfcaaad95d0884e0f3fa1ebc0a2f04708de338f800f3951dd9165f4e882b1 |
| ethereum | 0x1103fc560de8b710983e7f3ec09d587f3f848566 | 0x01c3fe26 | 7 | 9.0 | 4 | flat | 増減なし | 0x8db3d4a02d0e700d4d9ff91574b2ac20ee3e283ecacaec8e07e542ff4fc00f79 |
| bsc | 0xd4b17cd41e777776a764905e36e89e6d1bc48944 | 0x761edb6a | 7 | 0.4 | 1 | swap | 両側の売買（在庫）＝まねない | 0xf582aa29ff4674c86fbd6cfe0f379e7790121328cf1998efbbb535a992d40c8d |
| ethereum | 0x140022b7000081000001094700609300d2187dab | 0x86dac17f | 11 | 3.9 | 4 | swap | 両側の売買（在庫）＝まねない | 0x9787d2d7f54cfd42fa7249f27b4af6f25a4c83e77c3c9ebd000ee2b8cc2e8ce7 |
| ethereum | 0x1103fc560de8b710983e7f3ec09d587f3f848566 | 0x018ffe26 | 6 | 11.1 | 4 | flat | 増減なし | 0x75c1ba6e6d67c0037cd733b0a819afcd4611891b83cd1e881934ecb15d1b51db |
| bsc | 0xba85435b435c487be4b49cbe63ab8ea12669ec75 | 0x52a2540c | 6 | 0.4 | 4 | swap | 両側の売買（在庫）＝まねない | 0x3f3314552e20d1230a8977b1de07e70584b92c8e2287b5f3736c81116df860c3 |
| bsc | 0xec14fc0ed11c8cca2ef499ed9f2932ff70930796 | 0x4444dd0f | 10 | 0.4 | 1 | swap | 両側の売買（在庫）＝まねない | 0xd1e435606f5e823b1a25c3e4ba4ad0e63b7b8e38def294363581528f1cc4f57b |
| base | 0x5ff7294ba7c324d518f27d8a131dce0f6290a813 | 0xb06b7b98 | 5 | 0.7 | 1 | swap | 両側の売買（在庫）＝まねない | 0x472959a31166f206e5f91561d2afae517904ba68451c05cfd068fc9d85ec6a25 |
| arbitrum-nova | 0xb7ad32b45109bbadcb69fc5ea1dadfc3b17a2228 | 0xb4941b64 | 12 | 4.4 | 1 | - | 読めず（未確認） | 0xb75b0090fb374eeaa4ce3ed1b6c7d23d215c1f293ce8a7af59fb0e400ea78884 |
| base | 0x5c8f222ff3232de173cda56779a688689edf10a1 | 0xbe833993 | 6 | 0.4 | 1 | swap | 両側の売買（在庫）＝まねない | 0xa4ec782427a836348ef9fabf038731efa5105299f062e06f814362450e5fcf91 |
| ethereum | 0xdf7d9d542aaa30ee8c23119b42cbad031a3ef998 | 0x791ac947 | 5 | 2.6 | 4 | pay | 払うだけ＝まねない | 0x5c67d1269d6230738a20d6a2738774e8ff1566855de7f9c4671e7ed740c3bff7 |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x5ef35949 | 11 | 3.4 | 1 | swap | 両側の売買（在庫）＝まねない | 0xf0082aca42cec9f8926653f829f3685cf5f527c9eacaffbeb7107cc9921a8779 |
| ethereum | 0x1edc3985894f91314ea872949a327182b8df788f | 0xc6223fc5 | 17 | 1.1 | 1 | swap | 両側の売買（在庫）＝まねない | 0x92f2586c3eda722dd1fda943764efb035b6a2b78c8d5e553465cecfdc1081330 |
| bsc | 0x3dccf9d9074624cdd7177da5fcb46564033e6960 | 0x09c5eabe | 12 | 1.2 | 4 | swap | 両側の売買（在庫）＝まねない | 0x2ba1a18dda124fef0b5e8068e5a1a3e4907b7e651903493a5ab34e0ba4278796 |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x2b601445 | 8 | 23.6 | 1 | swap | 両側の売買（在庫）＝まねない | 0x4c0de727c2afc30636ec357225a19c3b4e714d5986de22bd7f08792bd087bd2e |
| bsc | 0xba85435b435c487be4b49cbe63ab8ea12669ec75 | 0x99e80456 | 9 | 0.4 | 4 | swap | 両側の売買（在庫）＝まねない | 0x683b0461932a8a64327c40d925e1101cdbd0c9263f86214184b3ee333c0b5c2f |
| ethereum | 0x1103fc560de8b710983e7f3ec09d587f3f848566 | 0x010bfe26 | 5 | 67.6 | 4 | flat | 増減なし | 0x731c13a9efec1cdcbda20da347e24e9a58c2fd7a9cfc1ed4847d854ecd194c9b |
| berachain | 0x118d2ceee9785eaf70c15cd74cd84c9f8c3eec9a | 0xf0194945 | 7 | 4.6 | 6 | swap | 両側の売買（在庫）＝まねない | 0x7afc9667316628b08003e1e46bcccfc47ad0709d38e089d075a24e7b2992b61f |
| bsc | 0x218c18d02f0723291ce93aa5c0e5eb709903179a | 0x618057c8 | 9 | 1.5 | 6 | swap | 両側の売買（在庫）＝まねない | 0x7c74ce6b1dd3d6970f55c01c04b9fa1c018069817426e6fd5609ff83fb50d79c |
| ethereum | 0xd0a61f2963622e992e6534bde4d52fd0a89f39e0 | 0x8fba2cee | 5 | 40.7 | 4 | swap | 両側の売買（在庫）＝まねない | 0x6ee2b8cdff413c467bea910c2ab4240fdf0f7196d30b7b7f6014f3eb4f3ee5df |
| ethereum | 0x009a8dbad7000f0000009b002d050058ca881b57 | 0x0103b690 | 5 | 16.2 | 2 | loop_pos | 輪（下に説明） | 0xf051e3adab4be8b56a685a8a1fec6121d733417cd106063c98d38f132cd5c46b |
| base | 0x8eed5e28216c0bc6f817df40ae6ca11c2294cc1c | 0x0193b9fc | 6 | 0.9 | 6 | swap | 両側の売買（在庫）＝まねない | 0x76b154af992f2f0727ff846f189c42ac290ee0349d92270c55eebd569ee59034 |
| ethereum | 0x5ac4c3f3d60d9186baf971aa1bda7c3924adec4c | 0x958ff847 | 6 | 40.3 | 6 | swap | 両側の売買（在庫）＝まねない | 0xac273bb339615400d359a089a77b1c0961e7fb33c710a82d0be4b18e67ce9244 |
| ethereum | 0x00acd5005200e7009beb000000e35e1e002b5565 | 0x01003680 | 6 | 11.0 | 2 | swap | 両側の売買（在庫）＝まねない | 0xe75e84b78604acbea07af84dd6d3964c8e15812a4455b887a9790b8e13315ce3 |
| ethereum | 0xe56f811fb6c50180e512e4465fc1a6b18f4ee756 | 0x5e522994 | 5 | 9.1 | 1 | swap | 両側の売買（在庫）＝まねない | 0x57b0bf2bf48a3146de47c9210f755f86341b24e8d1d2e3d8fa381bca64efb582 |
| base | 0x9c29788f71f26599fb5ccad3baa351e31a81b207 | 0xb06b7b98 | 5 | 7.6 | 1 | swap | 両側の売買（在庫）＝まねない | 0x28011c8522f3be8f677eec9ab873ac955cf5bf2e75e7c7488925ab8f3c46e347 |
| ethereum | 0xe56f811fb6c50180e512e4465fc1a6b18f4ee756 | 0x5cacdb27 | 13 | 10.9 | 1 | swap | 両側の売買（在庫）＝まねない | 0x42d80458102199553a119994186fc2ed5301b3b820126f0eee4d1e4d206a4ddc |
| morph | 0xf613e798ae1cef938e9fecad006f8c13e5e0fe67 | 0xf9dc9ce5 | 69 | 0.5 | 1 | swap | 両側の売買（在庫）＝まねない | 0xafa6f9d0dc7b562747b7af3ac6e2ea5e6d09a291bef35bd59df47d45ae7b8d98 |
| manta | 0xe32c82c110752830faf27620933535eebecbf683 | 0x1eabf0fe | 82 | 0.3 | 1 | swap | 両側の売買（在庫）＝まねない | 0xad08bbb6b7b600315aeb410309a30121e236a6f0da63cd9e9dd0b0ebd6cfd2ce |
| ethereum | 0x00acd5005200e7009beb000000e35e1e002b5565 | 0x0101e6d3 | 5 | 12.6 | 2 | loop_pos | 輪（下に説明） | 0x80debd91fec625f193a8e4ada7e52b5c4c7bdbe4424862cb4e09a69ac3b9da32 |
| base | 0x5f51ebfd6ce82894d5c5b778b1528a9a883e0f29 | 0xbdca1ef0 | 12 | 17.8 | 2 | swap | 両側の売買（在庫）＝まねない | 0x5ebbe34740aacd93ff0a8a12a7ce512941cb90be14c5647480a95da3ef6d0938 |
| base | 0x00019db9af5b57974cb395823cd1fa5347777777 | 0x993d3591 | 7 | 1.1 | 1 | swap | 両側の売買（在庫）＝まねない | 0xe46cb81f6f78eaaddc308736b2e29a30c6932996fd0474e23c9bcc1d239c3ea2 |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x2b66acdb | 6 | 34.1 | 1 | swap | 両側の売買（在庫）＝まねない | 0xcc6f8cab0f6337484b21a286cf3a5793c62d16c66631818d79cc93f900449137 |
| ethereum | 0x009a8dbad7000f0000009b002d050058ca881b57 | 0x01035a0d | 5 | 18.2 | 2 | loop_pos | 輪（下に説明） | 0xe57cdc0073808173906d12f6661d84029862123ad005de7b0529d6d76783c1d9 |
| optimism | 0xf9aa02ed031947d19df2263364c29cee042e7b07 | 0xf9dc9ce5 | 52 | 0.4 | 1 | swap | 両側の売買（在庫）＝まねない | 0x1bf0be758c84445bbfd32fc9677d68575f18a5fc98d7f5b711b8e97e5cd7c719 |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x041affd4 | 6 | 25.5 | 1 | swap | 両側の売買（在庫）＝まねない | 0x0aa173f22bc0e1936b14665c4ce9f7539f489f1905fd50163bbc10ec7e26ef91 |
| bsc | 0xba85435b435c487be4b49cbe63ab8ea12669ec75 | 0x86df2ee8 | 5 | 2.5 | 4 | swap | 両側の売買（在庫）＝まねない | 0xf8691b958b9214d856ad01fa55b7ba7d0623c4477d97578c5c58e36dc1f6bdf4 |
| arbitrum | 0xfe807eb087439ec6e59ed5f93fad011223cb50f9 | 0xa00597a0 | 15 | 1.0 | 3 | swap | 両側の売買（在庫）＝まねない | 0x8bc1c48ba606391c04b296d73baf3dd87669400e8a51f1c8968e25c3254fafb2 |
| xdc | 0x0ee6f0900990b23a2a96a6f41eb56693c9076031 | 0x3f0bde25 | 11 | 2.6 | 2 | swap | 両側の売買（在庫）＝まねない | 0x377e752512c1b216c4e235b73913a172b050f5762c3c88907db82eead88a8d9e |
| ethereum | 0xce16f69375520ab01377ce7b88f5ba8c48f8d666 | 0x58181a80 | 7 | 13.2 | 5 | swap | 両側の売買（在庫）＝まねない | 0xebfd493c4e46f4a8dbc08a87f303c9da3d04840f138950e473c321fd88f3c2cd |
| ethereum | 0x009a8dbad7000f0000009b002d050058ca881b57 | 0x01004c40 | 5 | 35.5 | 2 | loop_pos | 輪（下に説明） | 0x18177e7823d73d14c93998ba851bb42f22f895bf73b7f6ea5d3d00a15b696d11 |
| base | 0xd90f97ab69da720252f170941e7bf4ab451b34ef | 0x40891188 | 7 | 0.7 | 6 | swap | 両側の売買（在庫）＝まねない | 0x5360ff5ada3b7e43363969eb1a2bc255a8f1d24d488bbd4ffa9f420f4bffa998 |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x131bc283 | 14 | 2.8 | 1 | swap | 両側の売買（在庫）＝まねない | 0xc005979e1e9f932563cc708a66b5b8f2de2f53202a476507b42616c115a5ba27 |
| polygon | 0xf1d13aa3922ee38c5ffd34a2793bdb83bd9e1fa5 | 0x0c2308ca | 5 | 12.0 | 1 | swap | 両側の売買（在庫）＝まねない | 0xf8a178ae70d16e2e740a9cdf2683b69de59c3e91aeaa891db43a159b9a59533e |
| base | 0x990e71c8ddc0cdc7216f0b504ce05ea360bd2fce | 0x00000000 | 8 | 0.5 | 2 | pay | 払うだけ＝まねない | 0x382fe84145fd8d93d7f9b1487dc7ba796590b15d0cc9662c26c8baad40704a37 |
| gnosis | 0xf75584ef6673ad213a685a1b58cc0330b8ea22cf | 0xb94c3609 | 5 | 16.0 | 3 | swap | 両側の売買（在庫）＝まねない | 0xeacd90496b421c738976be15d7f08b6ca7a440aa1157d317406d2281f41b6794 |
| base | 0x622b5dffa1eeff50b9830c8df8a582142491ffc8 | 0xdd115e7e | 13 | 0.3 | 4 | swap | 両側の売買（在庫）＝まねない | 0x567d36b641070b2d59604da67fa1a1a4ddddff2c0d0387d3e12e13389c438162 |
| ethereum | 0x2f848984984d6c3c036174ce627703edaf780479 | 0x0a17bdb3 | 8 | 14.2 | 4 | loop_pos | 輪（下に説明） | 0xcd42b79871f58aed0b88850e22616b5b7252fc3044701f23fff961b41d4c45fb |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x253ac283 | 5 | 8.1 | 1 | swap | 両側の売買（在庫）＝まねない | 0xe526b8a6cb3b215dda551dc1a6ede11bcfa078b7f4eee03355132d4347ba8aec |
| ethereum | 0xe56f811fb6c50180e512e4465fc1a6b18f4ee756 | 0x5e99950b | 5 | 10.5 | 1 | - | 読めず（未確認） | 0x4e21bf077de6d46d80cdcafdabf17c87d8189fca63f07efe0d5aa461e3e7ddef |
| ethereum | 0xdc385c31c322351dac9ff4d7ded24e29b5d94768 | 0xc92cf3c1 | 8 | 5.0 | 1 | - | 読めず（未確認） | 0xec9aa51b444f20a460f042ff743b4a8511091ab55e7f4265f77a7393b8269792 |
| plasma | 0xf87a03cdeb8e79e1925fad4d28e4e676d63089d6 | 0x23f5ce1c | 5 | 7.7 | 1 | swap | 両側の売買（在庫）＝まねない | 0xf3091173e1c79adfbca511c3ddc3c2534124338c409b8788ac00b21ca764987e |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x57acdb27 | 6 | 12.6 | 1 | - | 読めず（未確認） | 0xe14f5f6c0883715b981e9123211ddb9fd9d1e7807b49ffcc7cd8440042fe7eb0 |
| ink | 0x22ac05c1907e9451c9e3ebb32151943634f4cecf | 0x00010000 | 11 | 1.8 | 6 | swap | 両側の売買（在庫）＝まねない | 0x960f11220f114b5c36fa8e7ea70409484f4ce32159f1f797702d36c855775b59 |
| celo | 0x28e6f136a8337760c90fc7ca4e208f2b69d07522 | 0xf55791af | 6 | 6.7 | 3 | swap | 両側の売買（在庫）＝まねない | 0x63e720caafb34aad9b89bfb8706e224ed80694592eb461214b03e38ba7847b94 |
| base | 0x49d7d4f17ec56ef8fa04e464af5d1a4942cc31e6 | 0x28b54326 | 6 | 21.5 | 5 | loop_pos | 輪（下に説明） | 0xbc4f8d3752d88879b7ab155f67b72e9d7b7e637f648130ff4758a29058a45788 |
| ethereum | 0xff212d09cc2b5df6ff6ce72e99b81d102b9217be | 0xc8b8d4b4 | 21 | 2.2 | 1 | - | 読めず（未確認） | 0x3f36ecac8f2c7abdc81a1e5d671e651656900fb421323a56fa99da3a675b21b7 |
| ethereum | 0x0000000000771a79d0fc7f3b7fe270eb4498f20b | 0x6dab1dc5 | 8 | 6.8 | 6 | - | 読めず（未確認） | 0xfe098faffdb48ffc5e823baabd1b4413127a2837670022d744c9d43b10eb2fe5 |
| ethereum | 0xe1ac7ac76595a1d6298f6c2ddf00e1164a80d8fe | 0x34fcd5be | 5 | 20.6 | 1 | swap | 両側の売買（在庫）＝まねない | 0x90f92f51e65e99b8b6fba6051bfced51b7618ad83fa0d82fb083a65bf0feea23 |
| ethereum | 0x559cedf006cd7753bdc6fcc674611c458c92ce4a | 0x0306bbbb | 5 | 3.1 | 1 | pay | 払うだけ＝まねない | 0x72a39ddf9f47ad375f8bca17264c435f1afc06c8f1447e789e3e94c7f11fc221 |
| ethereum | 0x00acd5005200e7009beb000000e35e1e002b5565 | 0x010105de | 5 | 40.3 | 2 | loop_pos | 輪（下に説明） | 0x372624606321e67cb0f764b4957ddd988ffb4ff00416ebbb0b384e7e9836b1c1 |
| ethereum | 0xd26f20001a72a18c002b00e6710000d68700ce00 | 0xf196187f | 5 | 11.8 | 1 | swap | 両側の売買（在庫）＝まねない | 0x55ee4f4eaacfe139ffb3c9ec228f19036289593c5121e84a439f076c2214fb29 |
| robinhood | 0x61083b541a5851d373cf01c22dde3946d14a0525 | 0x00020100 | 8 | 6.3 | 5 | - | 読めず（未確認） | 0xe540eb2e9a5c78154f2e0e6719a65e593cef11196653f28e7843d3f3167d753d |
| ethereum | 0xef620a2b5cc8a1d0e573ff5209f79c8b14090908 | 0x77ab6938 | 10 | 19.1 | 1 | swap | 両側の売買（在庫）＝まねない | 0xe4974c3350bb1de9a4a5bb8858c5ad51cbf38114f8fbc7d94fc57bd3b79055b3 |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x131ac283 | 10 | 7.8 | 1 | swap | 両側の売買（在庫）＝まねない | 0x3b209668a5d74be892bd7988a8b0512ca01b76962eca211dac16d4f68b85db4e |
| ethereum | 0x3a0be729eaf6382e9daaa9e0938c83731525bc2b | 0x785e8275 | 7 | 25.1 | 1 | swap | 両側の売買（在庫）＝まねない | 0xe8bfaa5153f6e1213ef682dc558594a780b862ee70b670d4e12736caf6676ec0 |
| ethereum | 0x672061b75f770331b0c7c2a566a9ac0a9ba331d2 | 0x4da3c40b | 5 | 72.5 | 1 | swap | 両側の売買（在庫）＝まねない | 0x0cdb4da0287d97044ed5f44eda7d84a3bea6247f256da2713fc3bb39bd5c12ee |
| sonic | 0x6b4d3056d1855e98dee153cdf1466d275beac36e | 0x3bf30f85 | 6 | 5.8 | 1 | swap | 両側の売買（在庫）＝まねない | 0x2f5ec46d2789ed235a786989bec13c4db5982f70f47dcf7921fd7f76533ebcfa |
| plasma | 0x0000000000001ff3684f28c67538d4d072c22734 | 0x2213bc0b | 5 | 1.6 | 5 | swap | 両側の売買（在庫）＝まねない | 0xaac842d3a6ac763e5408c757a55ac8c267632a62a7c3f56376b09d9e6eb86e41 |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x151bc283 | 5 | 12.2 | 1 | swap | 両側の売買（在庫）＝まねない | 0xfc3813038893efed1fc282cc0e0cce073ebb1ab3297b8775d4331afe3707992c |
| flr | 0x25cc6e1d9cf20a05507e45389393247680121ff0 | 0x00010200 | 33 | 1.6 | 5 | swap | 両側の売買（在庫）＝まねない | 0x89a640a2bc1cd475af1d3013ab690a5ec2fdae249c11b6a7ea35a6d60d531252 |
| base | 0x4b7abb14511e07a78cae913f050cbe39808afdba | 0x55ce8728 | 5 | 15.3 | 3 | swap | 両側の売買（在庫）＝まねない | 0xcb3bd07e2b29a7498121450e2a11357f76db2c389b9c4226cfaab1c23a29302d |
| linea | 0x3d4e44eb1374240ce5f1b871ab261cd16335b76a | 0x5ae401dc | 8 | 20.3 | 2 | swap | 両側の売買（在庫）＝まねない | 0xb317b31dc0a4b18c76f490c3eb3836e8307918534638703552977300971d6f55 |
| avalanche | 0xc40da05d24e09a2906fbea2147e6a670aa659939 | 0xb44b2106 | 6 | 2.3 | 6 | swap | 両側の売買（在庫）＝まねない | 0x89a20e3ae3d5d4d50e079ebb00e28c3eba082ab125d27a1d9ee778187d6b5394 |
| avalanche | 0x8eed5e28216c0bc6f817df40ae6ca11c2294cc1c | 0x0193b9fc | 5 | 1.8 | 4 | swap | 両側の売買（在庫）＝まねない | 0x45a8f17bca5090c0711a1c29fa4c3843a1465f4e6d87e519135e842ff5172906 |
| berachain | 0xf613e798ae1cef938e9fecad006f8c13e5e0fe67 | 0xf9dc9ce5 | 18 | 2.3 | 1 | swap | 両側の売買（在庫）＝まねない | 0xd6b95b8afcb80a24a283bc2735c2cb30c03b55d2568a34b8f1078e233c0b0344 |
| ethereum | 0x03f7724180aa6b939894b5ca4314783b0b36b329 | 0x38ed1739 | 7 | 14.2 | 1 | swap | 両側の売買（在庫）＝まねない | 0x219e5869a2d11ab1e6ee7c455df155c1065860c0207485f182246e1706344c6b |
| ink | 0x22ac05c1907e9451c9e3ebb32151943634f4cecf | 0x00050100 | 6 | 3.8 | 6 | swap | 両側の売買（在庫）＝まねない | 0x3d1b0a178fa2aae9f251ef098ae2aeedfc416e71823b91a629259076cfe7ae12 |
| ethereum | 0x140022b7000081000001094700609300d2187dab | 0xacdb27b2 | 5 | 63.9 | 4 | swap | 両側の売買（在庫）＝まねない | 0xdfe1f71b48974e8080aa71ec5d335c755786f0cf04522a58bd29a0734a0c3017 |
| ethereum | 0xa243d7d2e2e7984511331dbbf2cf3acfe7dccc96 | 0xc1041818 | 7 | 17.7 | 3 | swap | 両側の売買（在庫）＝まねない | 0x63155bff8b0d0969a8f95ecb3a5a5d428f71d47e655d67a2fa484f4ca787403a |
| ink | 0x22ac05c1907e9451c9e3ebb32151943634f4cecf | 0x00020000 | 14 | 4.2 | 6 | swap | 両側の売買（在庫）＝まねない | 0xa17f80f92877329ad954d57f662aaa0e7fbeb7cd39eecb596cb3f74242e84d17 |
| bsc | 0xba85435b435c487be4b49cbe63ab8ea12669ec75 | 0xfef75f5c | 5 | 14.9 | 4 | swap | 両側の売買（在庫）＝まねない | 0xad3147cd094b219a6c611ea6218b454a8a0485eedf5d79d03aada4cbff4a0604 |
| bsc | 0xef620a2b5cc8a1d0e573ff5209f79c8b14090908 | 0x11ecdd04 | 10 | 6.9 | 1 | swap | 両側の売買（在庫）＝まねない | 0x384ed18c6166f32dd32cdef98832effb298a3b7aeb2c3c9620ea8465922d5cd2 |
| zksync | 0x35e98c2b3894d71d3d4d7edb8b30e4f36e2f9179 | 0x5f3bd1c8 | 5 | 14.9 | 4 | swap | 両側の売買（在庫）＝まねない | 0x13d571c363ff75a2fd392e459b8617bf18fd746437991ca0bb5474800186f43b |
| optimism | 0x7e3cd74c68455be51253d5904a71f7b294d2cbae | 0xa936b341 | 19 | 2.7 | 1 | swap | 両側の売買（在庫）＝まねない | 0x04c353cd5bef4b3f0cc0676d26c57a621c6c05c8fb7d3c8fb258942a02bec289 |
| ethereum | 0xbd5f7a826fd30396115a9119abebc958e4923064 | 0x00a0b869 | 23 | 2.3 | 1 | swap | 両側の売買（在庫）＝まねない | 0xa240df1c623a5996c78e1277ddf7066984674044d08264f4092f89c59b87704a |
| ethereum | 0xfe807eb087439ec6e59ed5f93fad011223cb50f9 | 0x42e3dcf3 | 14 | 4.9 | 1 | swap | 両側の売買（在庫）＝まねない | 0x48d03d3487a66eb8c53460cc4e98ffde99b8aeb8da4b681e84c8374e77505d6e |
| bsc | 0x8eed5e28216c0bc6f817df40ae6ca11c2294cc1c | 0x0193b9fc | 6 | 15.9 | 6 | swap | 両側の売買（在庫）＝まねない | 0xf25cab4c9cac35d9037c9c59f4fc81a164f0444926c6f633fe1e7834383d0edd |
| ethereum | 0xbeef8e0982874e0292e6c5751c5a4092b3e1beef | 0xb6b55f25 | 8 | 33.7 | 3 | swap | 両側の売買（在庫）＝まねない | 0xc7339546a50d01ffc66168e55cd120232304e6366d5eb5e37b43bd634bf3bcdc |
| bsc | 0x518d9643160cfd6fe469bfbd3ba66fc8035a68a3 | 0x6f943b94 | 34 | 12.0 | 1 | swap | 両側の売買（在庫）＝まねない | 0x16e0e659234f70138d97c62e306d03611552b6472956836f2084620219f42d97 |
| ethereum | 0xbd5f7a826fd30396115a9119abebc958e4923064 | 0x00dac17f | 6 | 10.2 | 1 | swap | 両側の売買（在庫）＝まねない | 0x0a17be909f1850ca2c1ba0e9d5a64ef3419badad40f6482fc9404e31a8e371e8 |
| ethereum | 0x1fd87ede3e82a42e9c750d4a807ec8e33e3dd4e9 | 0xfbda5557 | 5 | 37.7 | 1 | swap | 両側の売買（在庫）＝まねない | 0x05d0f8c4c8026f59cae2eadf6d4ee365d8a09a949e0e032cd67196521b288ce0 |
| base | 0xda83cbf90a93dc763f0d9100c58046e278f8ce30 | 0xab868eed | 6 | 14.8 | 3 | swap | 両側の売買（在庫）＝まねない | 0x959364a51bfa1edd558d81c0714f62085868e5922389c65d32a3394dfbf82e52 |
| ethereum | 0xecd2bfe725fa14f5ed86e9bdcc0ea4b34a4ed522 | 0x1dbd773b | 6 | 16.4 | 6 | swap | 両側の売買（在庫）＝まねない | 0x6e5c20c43c0f25fcebb3f3c66887df0e011bd23b933bae2b005a66f62140aaf9 |
| ethereum | 0x3de1b80f3ed92d96e679dbb92a6437e150882f84 | 0xa982a5d6 | 10 | 6.5 | 1 | swap | 両側の売買（在庫）＝まねない | 0x4ca4d0763b9c1f2fdec5d6421417a0e8f7ffca96dd4ac78b41490305df1ec494 |
| ethereum | 0xe56f811fb6c50180e512e4465fc1a6b18f4ee756 | 0x2b69ceb6 | 11 | 16.0 | 1 | loop_pos | 輪（下に説明） | 0x87020c7891631df5d6410237d82147614106c7414ed5689702bbbc4286888b7c |
| polygon | 0x62d853fadc45a2d5ba7366dcfdb9464f35fe5819 | 0x785e8275 | 6 | 6.8 | 1 | swap | 両側の売買（在庫）＝まねない | 0x6117be6598082084f6655a71b3341e5987e50f2cae61bdcd57b72e3ad70fc32b |
| ethereum | 0xcf5ea1b38380f6af39068375516daf40ed70d299 | 0xb7482509 | 6 | 32.4 | 6 | swap | 両側の売買（在庫）＝まねない | 0x4c4b4b19e0b0e1e1aea3cbf7224182e6d1700b013ea99868ec3174724a7957ad |
| base | 0xef620a2b5cc8a1d0e573ff5209f79c8b14090908 | 0x11ecdd04 | 5 | 23.5 | 1 | swap | 両側の売買（在庫）＝まねない | 0x62a608474212c9dd9a568ffbbd4e477f47f30dc5f2edce9431cfb2eb2b48584d |
| ethereum | 0xde8fa8585df818e8cd9346117f574a0cd9567175 | 0x6a761202 | 10 | 12.8 | 1 | swap | 両側の売買（在庫）＝まねない | 0x230287ea166296e6a370b53b1261a7b29244ef3195515a5b1f726dbfb9e4ce9c |
| polygon | 0x17889ca89a38800c7c388d4291c82d9d99db8cc6 | 0xc8b8d4b4 | 7 | 12.2 | 1 | swap | 両側の売買（在庫）＝まねない | 0x92b45e5d34c32a4721769ace912424bff3aa62b3a60f9d2763b2b7727b6de979 |
| ethereum | 0x0aa6f2988722c1f5ef8d1e2f2fbb75676093358c | 0x09c5eabe | 5 | 33.7 | 3 | loop_pos | 輪（下に説明） | 0xc66f2dee59aa98b2000efabe78c92d7f08a269331193cfdd80ee737b7412ef5c |
| ethereum | 0x1f2f10d1c40777ae1da742455c65828ff36df387 | 0x2b334000 | 5 | 42.5 | 1 | loop_pos | 輪（下に説明） | 0xd3658c240ecb5b8cc197d0cb45ef71322a04e5ca3b9770b9bd019c2701d486e8 |
| ethereum | 0x009a8dbad7000f0000009b002d050058ca881b57 | 0x01008cc0 | 5 | 20.7 | 2 | loop_pos | 輪（下に説明） | 0xb5b3a50d1b6bc525f712db9a63455fef4c8ddd57e460cc9e876dd01ed0de538f |
| ethereum | 0x672061b75f770331b0c7c2a566a9ac0a9ba331d2 | 0x6370a0b8 | 8 | 32.3 | 1 | swap | 両側の売買（在庫）＝まねない | 0x08b609f09a076513d37706f379ce1b14f1f94e00df4dc1378b9ca6f9819e1154 |
| bsc | 0x4fe9fbbc89d5462f3c32b17a6cb71a2e16ef6a05 | 0x4f693a90 | 12 | 11.9 | 6 | swap | 両側の売買（在庫）＝まねない | 0xf12a01b952cc3c5894dbdee94e4ddf7ec29dde6ff9b359bd3994ce3ee949a43f |
| polygon | 0x3e0954d9b32f823aff2f66173ffed5f453dedd93 | 0xc8e0c1d8 | 5 | 25.7 | 2 | swap | 両側の売買（在庫）＝まねない | 0xf1b640878094112097fa840a255fab20cd65c249ca7350fdbbab19c7f3a25027 |
| ethereum | 0x8a6df6c629cf940b0cc4a32101caa4a022e80234 | 0x0111b815 | 5 | 71.8 | 1 | loop_pos | 輪（下に説明） | 0x2feee7dbfae6c73c24cda4054176a58588e11e7b1a88a6b050e2b7ca039f8342 |
| ethereum | 0xbeef8e0982874e0292e6c5751c5a4092b3e1beef | 0x2e1a7d4d | 5 | 18.1 | 3 | - | 読めず（未確認） | 0xce60ba0ca10d1f7531fa2057de8d9a3dde97cad1ade8788d28ae5655a9b63be7 |
| ethereum | 0x50461744cb3dea4d678be82b8f1b9cead383065d | 0x6e553f65 | 5 | 39.5 | 5 | - | 読めず（未確認） | 0x814acda73528764868b7e77952ae56963178507012a437199100b66f0b735f91 |
