# まとめ仕分け 2026-12-23 19:35 JST（scout-fable-pc）

この回に仕分けた数（サーバーの値と、届いた受領書の答えだけ。RPC を呼ばない道具）：
- 流し見の当たり：660,067 件・50,158 組・46 チェーン（前の回 655,703 から +4,364。tools/scout_batch_hits.py）。深掘り候補 4 組。
- 受領書の答え（scout-20261223-1855-fgather-* 19 本・1855-fresearch-* 4 本）：228 取引・142 組（tools/scout_batch_classify.py --id-prefix scout-20261223-1855-f）。深掘り候補は 1 組だけで、ノートにある相手（optimism 0xabceebcc、1 回 WETH+1.7e-07）。research の分（filecoin・frax・ink・optimism の 11 件）にプラスの輪は無い＝稼ぎ手 0。
- 台帳（event_ledger の top 600）で番地が notes・bots・requests に無い行：114（harvest 89・清算 22・競売 3）。清算の行のうち取引のある 9 件を公開ノードの受領書で読んだ（下の表）。
- フラッシュローンの借り手 400 のうち番地がノートに無いもの 81。上から 5 者と、続く 65 者（base 28・bsc 26・gnosis 6・frax 4・arbitrum 1）を 1 者 1 取引ずつ受領書で読んだ（下の 2 つの表）。tx_skim の earners 300 者は送り主・契約とも全部ノートにあった。
- 出した依頼：scout-20261223-1935-fgather-*（17 チェーン・588 取引）、1935-fresearch-*（6 チェーン・36 取引）、1935-fhits-*（ethereum 8・unichain 3）。答えは次の回。

## 手で読んだ受領書（tools/rpc_quick.py、公開ノード）
| チェーン | 送り主 → 呼び出し先 | 取引 | 測った出入り | 判定 |
|---|---|---|---|---|
| unichain | 0x4743cf8d1e770304a9a37d1e1c65c0b133b33d3c → 0x1c30e55dc1dba59a6d8b4cb60a3d785415debeb6 | 0x0746185889704b847ec4aac809d56018a6ec5520ab6a57df41fd5bd8ec7500d7、0xa2be46e5bee15a6283db7792b09c0b42c8e083b6dca1e1f30545d175c5af74e4、0x3440b404813ee02a7d838afffd77807dc3337ad538fac16c0814cc57e9df8c83 | 3 回とも USDC −300、0x15d0e0c5… +4.51〜4.54 | まねない（自分のお金での買い。流し見は買ったトークンの値段を利益に数えていた） |
| ethereum | 0xe4dde2c585d09ccd2276d4d94c7d49a2a6fb8e9c → 0xcad288e7c75c6cd28c46b396c768f3a6497d1a51、0xec67c2588d22ab9c1babdaae6545af1a2c9c4de5（自分あて） | 0x24a01de3a58ac98c864018cae3a3cb3fe5f5d7dd1efb125b92e9ae5481e28a7b ほか 7 件 | 公開ノードは 2 回とも not_found | **未確認**（依頼 scout-20261223-1935-fhits-ethereum の答え待ち） |
| bsc | 0x6dd356c7d90a17f26798d4b3219286c76156cd93 → 0x1d6f76b36199936f2e45ea18d62fcca5df7c18ed（Compound v2 型 0x6604c314・0x5e307230・0xf9269626） | 0x31a67cacd8e9d97f3b9b3ebc88d860df9780425158e4bb258e0aadbad2488b08、0xb7bd6d48969183b23cc8316dc4f0d37282254c05347d2a6dc7977d5ac4045d29、0xad78c33ad74be11a630daa2c2ef7b186ddda081734b6d223d6044bc9867e7596 | 送り主に +0.0240 DAI、+0.0236 USDT、+0.0265 DAI。ガス 0.000041〜0.000052 BNB | まねない（1 回 2〜3 セントで、ガスとほぼ同じ。相手はノートにある） |
| bsc | 0xe92f911a74c78285cfa14db79498afceac41443e → 0x86bc873e78afac854d00bbeb9b439b56c8c0de08（市場 0x0c1da220） | 0x7ff83f9eb2270d6d722406ef0d8a5b11269f9b299503b8fbeb1320d776aec9c2 | 契約に +0.0299（0x8d0d000e…、18 桁）。ガス 0.000319 BNB | まねない（端数） |
| bsc | 0x9fe5f3eef4f8497b584602259d0588d07be86510 → 0x006bb185a248fea23305561e17d412cfa12fae68（市場 0x8bb0d002） | 0x060454717778094ac61f75c41eea7ccdfb0258ee16ad36fc5e0eaa2232df024d | 0.302 BUSD を返して WBNB 0.00068 を Pancake のルーターへ。相手の側に残りなし（native は受領書に出ない） | まねない（1 ドル未満の清算） |
| base | 0xe98daeb477745360ef87bfeae367201289ac57c0 → 0xfb7107757306755aba61fddd8bdb9d19c5514db9（Euler v2 の金庫 0x5fe2de3e、調査の表では alphagrowth） | 0x8e188edbb4ef23726d2f3593d34cbfdae9818f249c1df01dc6efa14519ef49b3 | 送り主に +0.0800 AERO・+0.000001 USDC。ガス 0.0000052 ETH | まねない（端数。取り手 1 者・3 日で 4 件） |
| kaia-mainnet | 0x164ae7985e40369f600b7aa6ce65afec2409e489 → 0x87c0833a0b3c55ce0a5c945b25221defb2037233（Aave 型の Pool 0x4659f938） | 0xa471668e8359dcec9cfbaece649198d6d476388819b364deebf92c6da6b3c794 | 契約に WKAIA +0.238（同じ取引でほどいた）。ガス 0.0242 KAIA | まねない（1 件だけ・約 0.21 KAIA） |
| arbitrum | 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1 → 0xf68bf16aa0d86b3cd2f2da17f027e32d5d320de3（silo_or_firm の印、契約 0x4cde3ae7） | 0x73630c46cc997cd076f6478bb7e015e57bfce95c616991552cb2a73e56acd028 | 契約に 0x3082cc23… +160.77（WETH 0.0000292 を払って買った分を含む）。ガス 0.0000108 ETH | 保留（受け取ったトークンの値段を読んでいない。1 件だけ） |
| ethereum | 0xa35854d1… → 0x89bdaa29…（Compound v2 型 0xef86384c、8 件・2 者） | 0x9d03c766e427aaa06c877ebd386bf9954183c0202c3d692a89e739dad458b672 | 公開ノードは not_found | **未確認**（1935-fgather-ethereum の答え待ち） |
| arbitrum | 0xf62b10b2a9c717f4a1e8a327d4494cf972aaa156 → 0x541e800c73f5be970eb2b66707761abbc6aa98c7（借り手 3 日 377 回・24 時間 41 回） | 0xe705b1ce02afdbfe20e53fd8a52d37841168f3f43f85fda3af3ae93ae69c85ff | ledger/arbitrum-0x541e800c に書いた。送り主に +0.0408 USDC、ガス 0.0000192 ETH | まねない（署名つきの見積もりが要る・証券の形のトークン・1 回の残りがガスと同じ） |
| bsc | 0x5abc7e3bd5cfb53e2d7b78d3477dd1b64eac5526 → 0xab04c1e2d0aaeb722ea79a26961a1ffc7603d98c（借り手 4 日 824 回） | 0xc2dc460b2b6aa936566e5147644b15f89b6952889b95a75fff726d990161dd3a | ledger/bsc-0xab04c1e2 に書いた。契約に +0.0000251 BNB、別の口座へ 0.0000718 WBNB、ガス 0.0000596 BNB | まねない（1 回 3 セント以下） |
| base | 0x587a0cfd6bdc537de4b87c2bcb09b5531efc207f → 0x0e6162ec24c337b3ed8e4d4ffe7c88373de39798（2 日 1,642 回） | 0xfb9be13d4ae670a780f8f6dfb6c8467b46f3ced9a2cef24957b350a8eeace805 | WETH・USDC・USDT のプール 5 つの輪。残りは 0xd3b81be1… に +0.0451 USDC。ガス 0.0000279 ETH | まねない（同じブロックの取り合いの裁定。残りがガス以下） |
| base | 0xca6137e2f85d0d751cf1d7422c0d4aa56544c65b → 0x995fe49d53d9186a5281b14cff341a39003a3d91（2 日 979 回） | 0x9b29b1d30ccf03cb09a67f70f2e2910a1298131a954ea18e0b01bbe1518798e3 | 契約に WETH +0.00000308。ガス 0.00000328 ETH | まねない（残りがガス以下） |
| base | 0x04fce642cc5b5b21cef9ce6984e2d5a8706f768e → 0x17368b0ad700fb6a01d2f077da8dda139336f640（2 日 285 回） | 0xbf368a742bbf0b749c3ffd74ca2ebbf94955cb1eb84b7b1899d6c372c1d25afa | 契約に +0.0427 USDC。ガス 0.0000459 ETH | まねない（同上） |

## フラッシュローンの借り手（番地がノートに無い 81 者のうち 65 者、1 者 1 取引を公開ノードの受領書で読んだ）

借り手の一覧と回数はサーバーの event_ledger の flash_borrowers。差し引きは「送り主＋借り手の契約」の ERC20 の増減（native は出ない）。残りの 11 者（polygon 7・cro 1・hemi 1・ethereum 2）は読んでいない。

| チェーン | 借り手 | 回数 | 24 時間 | 日数 | 送り主 | 関数 | 差し引き | ガス(native) | 取引 | 判定 |
|---|---|---|---|---|---|---|---|---|---|---|
| base | 0x9eb70ca58f37883a2a33a43a7c29a4133f52e9e1 | 977 | 0 | 1 | 0x0a0a63da… | 0xe46188e6 | WETH+9.963e-05 0xbaa5cc21…+0.02012 | 8.12e-05 | 0x9666cff90371aaf48960df1709c3d5173ab16dc35b2f5110c95c6788d7559f14 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x6d62b4b72eeb63ccf89c7ea5b98a95e850bf86d9 | 754 | 0 | 3 | 0x3d5db6fb… | 0x465e4b33 | USDC+0.1255 WETH+1e-18 | 2.11e-05 | 0xd9b4c07593ac7e7d83333ea3b7954d83267029fffba1d90d97b60957d2f750c0 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x50e046e2687c9c9062e7af1cca2761356f6a5882 | 596 | 0 | 1 | 0xe97ba425… | 0xbbc3a318 | WETH+9.419e-06 | 3.45e-06 | 0x5b3c5bb8ed816e3de6d6a98c352c877cc69499ce997e4102e67bcefdeade711b | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x7a69b8dbba4de1b86466224cb1f9e34892895bbc | 502 | 18 | 4 | 0x4c17905f… | 0x0f59f83a | USDC+0.05345 | 2.6e-05 | 0x858e12b0e5a0d2ee2942ba9b54a16096e2ff473dbc4859126595751ae4149134 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0xeca05ba637387677cba4f97d74af5e5b291e6f0d | 489 | 31 | 3 | 0x36c277ea… | 0x071d046a | 相手の側に出入りなし | 2.93e-05 | 0xd2aee49374e0cbc5bf24ab18492cca1f515de47f0d13ccb52cef6267d1ff1150 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| base | 0xcca3a58baa8a4eedc0973423546ea00de48920cf | 339 | 0 | 1 | 0xe468c666… | 0x0f59f83a | WETH+5.321e-06 USDT+1e-06 | 3.52e-06 | 0xca0dfebd29fc602341a33f76b15a04c3b68d20cbb9bd12c8b87c6014048f81b9 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0xb1414a229c93d6f893783c17da1607e4bfc8393c | 303 | 0 | 1 | 0xe97ba425… | 0x4aa44742 | WETH+3.834e-05 | 5.69e-06 | 0x478a50321347c9ab22f6caa6120b214d7f7edacb3564db77e26ed22be0476a90 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x52674b8a2d7f121e2b4cdaa165ff60f8c7c92b81 | 256 | 0 | 1 | 0x2a96be4d… | 0xfe463611 | WETH+3.595e-05 | 2.22e-05 | 0x8d8c44b23d847ad19d618bca8dffd3222395a41bdfb055728fb9b9dfa41d7031 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0xa0887e1129206db139872a8917857d3eaf948963 | 256 | 19 | 4 | 0x63a9850e… | 0x22e63003 | USDC+0.01452 0xc729777d…+8.28e-05 0x36912b5c…+0.01529 0xd0b57b78…+2e-18 WETH+4.535e-08 | 9.17e-06 | 0xd3cf85c0f13636c8195e3e45984786da3d9ecfe5d755e5c8392d169c77c50fb7 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0xab59f83d83486d53ffde34d2a2cbd55fcf0ca124 | 225 | 0 | 2 | 0xdafd208e… | 0xbf9da3c6 | WETH+8.07e-06 | 4.11e-06 | 0xa9f4129295ca5b3af5a5ba7732bf0084fbeb3eaedbbd3f69f0cad0afa473c816 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x519f13ff76fcebe031a25053bf8083213cae26dc | 216 | 0 | 1 | 0x6d122ea7… | 0xdc9be4b3 | USDC+0.2238 | 6.56e-05 | 0xe7fe831113ccd4f6892854116dc39f19c2cbd2a5dcd0759019ec7f4308e452e6 | まねない（送り主・受け取り口が 0x6d122ea7…＝earners/2026-12-22-ethereum-ajna-attack-0x6d122ea7 の相手。771〜1,920 ログの取引で、仕組みは書かない） |
| base | 0xc590df55aebbfd9f2421f99b36aea9b6de53e794 | 216 | 12 | 6 | 0xe6dd0660… | 0x56a83edd | WETH+6.941e-06 | 2.04e-06 | 0xf10a6fd06d6dcb120553e5f681a3c4de90038c7e217c8073ac4def65ec33ab01 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x4155adc2b7989d1df361ffc1fb642677e5dec685 | 174 | 0 | 2 | 0x2c0715fc… | 0xe43877cb | WETH-0.6275 USDC-73.06 | 1.36e-05 | 0xc22ed6cab4371d3753fa4ccd6fa3e9576d5bf2f828f39e846ce678f48711ff17 | まねない（WETH 0.63 と USDC 73 を払うだけ＝預け入れ） |
| base | 0x5fa6dafcd923b1fe1ccf8ddd627b232c9ffafb48 | 169 | 7 | 4 | 0xeee5c42a… | 0x8dae3cb6 | WETH+1.763e-05 | 7.17e-06 | 0xf8daee08c367ca15ee14a744470573cb1f84cc54ba86f6df1f3d73cd130b3b25 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x655b25d2d9130bfd3d6f24a47d252ceaf695b848 | 157 | 40 | 2 | 0x29b3f332… | 0xcc44f54a | WETH+4.988e-08 USDC+0.1923 | 9.35e-05 | 0xbd7d75303d7dea3befd565988a2dd1911451d90f15a28d51b03c326e06ab1ceb | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x3ace39919a8b5c37db18b106cf0db72fae5c1e1d | 151 | 33 | 2 | 0x76a0560a… | 0x7e24d881 | WETH+0.005529 | 0.000179 | 0xd32fd364a96ad7a39436da16abfa3edd9d456a5b25b1eca8bd69c9fc0444ae52 | **深掘り**（ledger/base-0x3ace3991）。値動きの直後 0.6 秒の取り合い＝後回し |
| base | 0x58dae5faa363ddf4f4115312dc253cfd08593ccf | 149 | 0 | 1 | 0x3f1b9ea7… | 0x000fffff | 相手の側に出入りなし | 3.54e-05 | 0x5f1df3a993026844da23a93bb778347653272fe79e101c87662c3ed9d19ad229 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| base | 0x4ef2ca18365ec0b55866b009e671e579c2981685 | 131 | 11 | 4 | 0xc5e283e5… | 0x0d798a35 | USDC+9e-06 WETH+0.0001709 | 1.49e-05 | 0xe4fd977cc6d9396f4fbf44c68f65fb999d23e1e567e0cf6fd953552802b0edf7 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0xd2362c691090d209487c8204794a4dfcb3fd95be | 129 | 0 | 2 | 0x233cfa49… | 0x11a3b609 | WETH+2.946e-06 | 2.19e-06 | 0xfac7cd27644c3c7e50a4ed92685b71042c25e1175227cbfcf2f6c4d25af43f24 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x6de747799c752bf9387b3b788f7216e34e7161c4 | 120 | 120 | 1 | 0xb74e2d81… | 0x0c0f046a | 相手の側に出入りなし | 6.11e-06 | 0xd447022715c0ddabe2edef72274b07e3e6c28336e07e67ec4a9f6ee7b2b89fd8 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| base | 0xdff8094953e7fc7cf18b9b100b04b8ec7be04fb7 | 117 | 31 | 2 | 0x1d610700… | 0x7e24d881 | WETH+0.006239 | 0.000171 | 0x95976c6560ff1de4f874cbc54fa8a2eef63f94d59877c880a38597bee454e9ce | 同上（同じ関数 0x7e24d881・同じ相手の別の契約） |
| base | 0x742d30f8df37ee96ebb0986999e484d8849586d9 | 115 | 0 | 4 | 0x8ed8e110… | 0xb60e41fd | 相手の側に出入りなし | 3.59e-06 | 0xdb8fa7d22772bbe603130618681cccde9f21e88e02ce87a563727e214ac227e1 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| base | 0x2432d4880cff0efb37f6d0d9ade50b2df7e142c8 | 108 | 2 | 4 | 0xad252320… | 0x621f9550 | WETH+9.446e-06 | 1.04e-05 | 0xb83239c510f9b6e434186b80cf03ad77648c4a83a328aa2a1b496136e0cd9121 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0x16d548f7a3736d4967d2ea5105ff27dd1f11cab2 | 106 | 24 | 2 | 0x1045c463… | 0x7e24d881 | WETH+3.194e-05 | 2.85e-05 | 0x9a600730f9b0fcc1bfea62a11e01e7a71ef81fab9fa956970ea0d2e80e875f73 | 同上（同じ関数 0x7e24d881） |
| base | 0x1bb5ed2abac2b756d724b8c8a3078d8997b0e292 | 104 | 15 | 2 | 0x368576f3… | 0x0000000b | 相手の側に出入りなし | 3.42e-06 | 0x769b21219dfb1a00bfb0b2f138af109b5ff76660d85fab3081987494798ba5c3 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| base | 0xed6175676d3984dfcf72987207c7dc4a7f7f5f2e | 102 | 0 | 1 | 0x8181f701… | 0x000fffff | 相手の側に出入りなし | 2.27e-05 | 0x0c99f881856c2e11e96d4494abbb06f3a153dcb68b5ca336ddae25b8876101ca | 保留（利益は別の口座か native。1 件だけでは分からない） |
| base | 0xa1682f02e9ea6f45577c28f21e6124a669c60e6a | 101 | 0 | 1 | 0x5b84c255… | 0x983f37de | USDC+0.454 | 1.14e-05 | 0x14f55f973498e79b7885dabf77669a17adda2bb995b4e72b31ac826aeb04bbea | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| base | 0xa856e655a88f73dfee292d7e07662730879aa8bf | 97 | 0 | 4 | 0xbfc589e2… | 0x4cf3eb64 | 相手の側に出入りなし | 4.06e-06 | 0x9ec47f7ee1fb178a5427dc3b1af46fbf1f9bb9109abcae111cfcdf6d3d071b9e | 保留（利益は別の口座か native。1 件だけでは分からない） |
| bsc | 0xa42d50d07dead00026d33b4dea91276a8f72c05c | 570 | 17 | 5 | 0x1463153d… | 0x7e1de806 | USDT+0.1668 0x5fd86da9…-2.888e-05 | 6.36e-05 | 0xde6515d49a4803c2099cb0b372fd45521e4d6a18b19488c46cce2b99fee906ff | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0xffa26223e5facdc822fcc7f82cc6297e83042b8a | 392 | 0 | 5 | 0x9fe5f3ee… | 0x8de6fc36 | 相手の側に出入りなし | 3.48e-05 | 0xeb09d6db83eecb78a32ac9dc7d8add19b1a52365a89e6467a8be931e0524cf11 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| bsc | 0x5ab7a83097d25b10ef5f52ecd1778b5d06200148 | 391 | 0 | 1 | 0x5bc0aa09… | 0x7249ee7b | WBNB+0.03155 | 3.68e-05 | 0xe8497d255f285674cc87d64f8eeb814da85aec1be228f060dbda0aef9a571e3a | まねない（送るたびに焼く・配る作りのトークンのプールで、0.00047 WBNB が 0.032 WBNB になる。1 日だけ 391 回で止まった＝仕組みの穴を使う形の疑い。詳しく書かない） |
| bsc | 0xe9d727e23a4c9394d899876e402fdd5faca443d4 | 365 | 0 | 2 | 0x59d7359e… | 0x00000000 | USDT+0.008948 | 2e-05 | 0xf1c96ec81c4600fe57be98fa762a2eafab5f9bfb573337af9a4852eb52d0445b | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x5ba8e7151605de06cd96b9eca8c2fb790ed32363 | 287 | 0 | 5 | 0x76b1edc4… | 0x0048171a | WBNB+2.908e-05 | 2.53e-05 | 0xfd5069f24c8c5dbb3ed3ba4c84ce345262f94b5d635eb3231a519add2c04919c | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0xcdfc778d75c5ee556a9976afec7751cac7b5426a | 255 | 40 | 5 | 0x61694835… | 0x7e1de806 | USDT+0.04886 | 3.99e-05 | 0xa6cca02e7869c4af9910a4a42bb0111031b13cf0b17dbd7ba525e683743392f7 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0xfcf9c0a9d14030ee85aa573d23cee4b89dbff8e6 | 228 | 57 | 2 | 0xfc713311… | 0x1ffcbb38 | 相手の側に出入りなし | 6.67e-05 | 0xe85774d12ac0c02a2e7cfeaa66b3cc7eadc7c43deb243473baa591de2e2885ba | 保留（利益は別の口座か native。1 件だけでは分からない） |
| bsc | 0x7274f8fc7f30a1414507dba3dcc3d9224c6bfbe2 | 202 | 0 | 5 | 0x4f1bf65b… | 0x5b642d57 | WBNB-0.5178 | 6.1e-05 | 0xae5ce61862f4fe712e84894401d8253400286149af2906d1bec0767a50f12724 | まねない（WBNB 0.52 を払うだけ） |
| bsc | 0x9d6ae6ed61f8f10801232457029c19f169648c32 | 192 | 0 | 4 | 0x7c9fba58… | 0xda7be225 | USDC+0.1338 | 8.21e-05 | 0xf608543f462a9f6bf180ba6dd19b6a640aa1b08faa8ae7fe13d061d1f0f78936 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x1f7b24b9078e294230e40a48091a8d8586505188 | 178 | 0 | 4 | 0xf1fadd97… | 0xd1eab232 | USDT+0.03153 | 4e-05 | 0xb8c1f3f25a1abd34433f11dbfc31f9895532ca5afe6f72ad11d0fc3db7e30833 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0xea962423f83c2633b00b11114d7e895f94d09591 | 164 | 1 | 5 | 0x030c8b09… | 0xfd04f1da | WBNB+0.0002519 | 7.15e-05 | 0xea9ddec6201eab1524ccff7879b22a9670e55f711243fbe9992294a557e96bdc | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x69db7c2bded74c1d884dbb4516bdb9216af23040 | 153 | 12 | 3 | 0x8ca9ba13… | 0x61461954 | 相手の側に出入りなし | 1.96e-05 | 0xa1d76757ee9514672661337b3698048cd2663f9c7ba3383d6802d091ebf1fc02 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| bsc | 0xefd4bc768d58db0330ebb5334f2709b387fa74be | 147 | 0 | 5 | 0x8ca9ba13… | 0x61461954 | 相手の側に出入りなし | 2.29e-05 | 0xf7643c0fb94ad032e013c24609abce28577ceacecddb9def10987288c758f943 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| bsc | 0x6efc9554d98f2889fcf984aca8f69f99aacaf704 | 135 | 13 | 3 | 0xc8c0896d… | 0x9325bdf8 | WBNB+0.0002836 | 8.45e-05 | 0xe39d5cfb59a6e9ff353bddcf4a965849ea1d6ee928c3eaa25c483e90ad209278 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x82371eb96a43ee566ee9930b4607335bc2d5b711 | 134 | 0 | 6 | 0x1111e09c… | 0x00000000 | WBNB-0.0009007 | 2.31e-05 | 0xf43c6e986deaebfa578fce838da5af2f9b972b867f979fb00b828efb85f29b92 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x007a8a1587ea7794abf1c15af872bb78f5783f40 | 132 | 2 | 6 | 0x0ef13a54… | 0x51a5c422 | WBNB+4.404e-05 | 5.05e-05 | 0xe761c70b92740b242d359a5cd1283948e7d64d49b98b8d3609484d301f07f062 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x1884fb649552d9d86d789642699d70c45fa8103b | 130 | 8 | 5 | 0x4e5a3b1d… | 0xca5a06ff | USDT+0.09261 | 3.54e-05 | 0xc954186582abd21a893189d8cd7032a985961a807c83edd5ab568e100178c643 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x89995ca31ec86cc92011480039b2f6a1a5bf61cb | 124 | 6 | 7 | 0x2f772cbb… | 0xd759cc9c | WBNB+0.0002417 | 6.62e-05 | 0xd5830f7d1fdd52472209db2affe52028735b49b57687c6ddfd4c5528c7a72e46 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x9a305aed7db16f422f57ba2b4b7b5d729392373a | 120 | 25 | 2 | 0x7282decf… | 0x0000c007 | 0x982caf76…+1.947e-10 WBNB+0.0001261 | 0 | 0x63cc7b9d5e4eb1bc1d71eff65218c45f561f104907ff510128ed8fae96df1fb3 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0xeac0fba2c8d497886f29afedf482f0f3f20918d7 | 117 | 56 | 2 | 0xa9b47b62… | 0x248e70a6 | WBNB+0.0001652 | 2.68e-05 | 0xdd2bd53d11ee119429d2be533462f3fdec733d7303a315192f6731d73a0037b3 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x5387d9cc7f88f7c3ec4ccd0166616af973ca189d | 112 | 0 | 4 | 0xd466cde5… | 0x0833c1f6 | WBNB+2.259 | 2.71e-05 | 0xeca17d8e6150742f966dfeac6683d36713d5a2e23709069f6768116365f43f3d | まねない（別の口座 0x00007904… の 990 USDT を払って BNB を受け取る＝自分のお金の両替） |
| bsc | 0x64d9c90ffd6ffc4dbbe2e94568ced400f0e0a150 | 107 | 0 | 4 | 0xfc713311… | 0xc9b2ba5d | 相手の側に出入りなし | 3.74e-05 | 0xa789b2ac1bc7e2278d44e9889822a685b512f2741f614dfa09995a75e32205c6 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| bsc | 0x9fc59cb52cad62d36a37e18a53b025c715794b19 | 106 | 2 | 6 | 0xd7bfc628… | 0x0500046a | WBNB+0.201 | 2.63e-05 | 0xf6832c32ad480deff43f91b56cd11910974701d701bcf6678fec1c1d34b71254 | まねない（別の口座 0x238a3588… のトークン 3,973 枚を売って BNB を受け取る＝自分の在庫の売り、または他人の承認を使う形。どちらでもまねない） |
| bsc | 0x7e97d16576b6ce30c4b8193141c93b4eec6cd547 | 103 | 10 | 6 | 0x120370ac… | 0x0c89e77a | 相手の側に出入りなし | 1.56e-05 | 0xcd252bfdccd529916bb9cd9c4b90e1a6cebad5cfcf34217e1249bd565f5debff | 保留（利益は別の口座か native。1 件だけでは分からない） |
| bsc | 0x9098c358e4e2a679aa377ca30ec2e5caae5c17c7 | 98 | 0 | 4 | 0x7c9fba58… | 0xdb6c6c67 | WBNB+0.0004621 | 7.92e-05 | 0xf41f9ba1e83e662c2bd34262851995a15453900b476c9ff93aaf526ebe969224 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| bsc | 0x2eb1fd58ad5c7738bb4e30c522cbf31adb4b0fdf | 97 | 0 | 3 | 0x9c712268… | 0x0000000b | 相手の側に出入りなし | 1.88e-05 | 0xe323bc54dada9dd489df2ba6f31a9a910ad2f14adf50da01690a5770c28373f2 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| gnosis | 0x96e4ff1ba333377e8de91bb1ecbeaa50415b2d7b | 2041 | 2041 | 1 | 0x19a625fc… | 0x1bb51292 | 相手の側に出入りなし | 0.000923 | 0x641e6a7d47e8f54b8065edbb7458a8775f3fa81cd07cfa2ea091d52dbd8207c6 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| gnosis | 0x58a406bfc755be5e3d52742d451e1a5670b39742 | 1324 | 1324 | 1 | 0xcc2c2f68… | 0xbcb15ec9 | WXDAI+0.002477 | 0.00154 | 0xfcf3e489cef503c143e5fc1545a308281b812ab0cf46933544c7cdde1395684e | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| gnosis | 0x948f56659ae883bcd6361560557f541bba3a1f48 | 686 | 17 | 4 | 0xcb8e878b… | 0x8a679143 | 相手の側に出入りなし | 3.77e-05 | 0xe55e822c46f961a6502d7bbaf0a6cdd6bcd3075c88d31493ba0abcd7d23b2a3f | 保留（利益は別の口座か native。1 件だけでは分からない） |
| gnosis | 0x7932e673ef4f77122596a12e19acb3eb1fee1d4d | 566 | 79 | 4 | 0x3033c4d3… | 0x00000007 | 0xddafbb50…+6.2e-17 | 4.19e-06 | 0xf7fbb643c2791e2e3ab0f2b2cd565f279de072bc050eaa6e2b3e4adf3bdcd023 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| gnosis | 0x79cacccea75473af9abf6c8c7ccb7df4a35b393d | 115 | 0 | 1 | 0x3033c4d3… | 0xfc3d1e8c | WETH+1.996e-08 | 2.03e-05 | 0x36e57881979ce18e1ba4795e59087b1aeb6c86dabec06cb9698042faf4bb8c4c | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| gnosis | 0x765edeb365f45e724cf3c775d65621fffd53561d | 104 | 0 | 1 | 0xc5855fe4… | 0xbcb15ec9 | WXDAI+0.002464 | 0.00147 | 0x0aeff6dbe98ae344c0dd948142d3f71345acbd9e629f51419f3b5ce54148f0b0 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| frax | 0xa4f0d43745a8656f0a52571bc56315d9be003862 | 1431 | 0 | 4 | 0xb9296b06… | 0x400de88f | frxETH系+0.001478 | 1.35e-05 | 0xfb635971741e4df2ec7ca34875b19a2e75c7ab24fc07dd9b98af58ae77e6d855 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| frax | 0x9c070bbf97b935171d706f62503bac018e20c656 | 672 | 0 | 1 | 0xd8245bd6… | 0x400de88f | frxETH系+0.0002758 | 6.64e-05 | 0xb316a3b06c0082ff9c34ebaa7e1d6f43fe41e092123a417829b6790b881274d3 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| frax | 0x815fa128925c6d73b7543861d9ad25aceb36847b | 614 | 0 | 2 | 0xd8245bd6… | 0x5e09d67e | frxETH系+0.0001291 | 2.44e-05 | 0x8b402bca2c34ae5b5f499188a2584bb1c754533ba300b75fc6fba8e4e87cde3f | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| frax | 0x37221f4aecf1113364967aacfe6f2294e6cacbf7 | 285 | 17 | 2 | 0x992ac28f… | 0x5e09d67e | frxETH系+0.0006276 | 7.97e-05 | 0x9da5901395d23e739ddac46650557951f6c97f94c3106037b0c30d83e64664a7 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| arbitrum | 0x1916522f7d56460a670496171cb9955b9fd7d9ec | 270 | 49 | 6 | 0xf910df99… | 0x9111a8da | USDC+0.02226 | 6.46e-06 | 0xfd1f59579f42b690c6be30d8b8de0152d6b09e96936d755f18ad76baabdcabc4 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |

台帳の競売の行 3 つ（ethereum の ajna_bucket_take：0x74da6fc4e456583b88d622b19ef6addfb726c0d7・0xad24fc773e125edb223c38a39657cb64bc7c178e・0xe92cd0acf334d1133551bc4c87ea73bbc49ce711、各 1 件）は、送り主が 3 つとも 0x6d122ea7…＝上と同じ相手。**まねない**（受領書は読んでいない）。

### 「保留」と書いた借り手 20 者の受け取り口（19:48、同じ受領書で「増えただけ」の口座を数えた）
- 20 者のうち 17 者は、受け取り口の増え方が 1 回 0.1 ドル以下（base 0xeca05ba6…→0xa2162c84… に WETH +0.0000408、0x1bb5ed2a…→0x9bcb54b0… に USDC +0.104、bsc 0xfcf9c0a9…→0x0fad2435… に USDT +0.0706、gnosis 0x96e4ff1b…→0xaf204776… に WXDAI +0.221、polygon 0xf50f29ef…→0xcc9db5ce… に WPOL +0.924 など）。＝**まねない（輪の裁定・端数）に直す**。
- bsc 0x2eb1fd58ad5c7738bb4e30c522cbf31adb4b0fdf（送り主 0x9c71226863d3db3a7de3402e3743fea8026dc9e0、取引 0xe323bc54dada9dd489df2ba6f31a9a910ad2f14adf50da01690a5770c28373f2）：同じトークン 0x5d3a12c4… の 2 つのプールの間で 618.6 USDT を回し、口座 0xeae1a6234c3d6ae2ef387de93f2dc0b0defbe34e に +4.04 USDT（ガス 0.0000188 BNB）。3 日で 97 回、24 時間は 0 回。＝まねない（2 つのプールの値段の差を同じブロックで取る形。残っていた長さは測っていない）。
- bsc 0x64d9c90ffd6ffc4dbbe2e94568ced400f0e0a150・0xfcf9c0a9d14030ee85aa573d23cee4b89dbff8e6（送り主 0xfc713311a79e81fdf0e66b03f682712e2f026e2e、取引 0xa789b2ac1bc7e2278d44e9889822a685b512f2741f614dfa09995a75e32205c6・0xe85774d12ac0c02a2e7cfeaa66b3cc7eadc7c43deb243473baa591de2e2885ba）：WBNB +0.267 に見えた口座 0x7f0172b7… は包み直しの契約で、利益ではない。本当の残りは口座 0x0fad2435… に USDT +0.0187・+0.0706。1 枚 340 ドル・138 ドルのトークン（株を写した形）を買い取る口 0xa027fc63… との間の裁定。＝まねない（1 回 数セント）。

## 追加（19:45）：残りの借り手 9 者と、台帳の清算の行の残り
借り手（polygon 7・cro 1・hemi 1）。ethereum の 2 者は公開ノードで受領書が読めず、依頼 1935-fgather-ethereum に入っている。

| チェーン | 借り手 | 回数 | 24 時間 | 日数 | 送り主 | 関数 | 差し引き | ガス(native) | 取引 | 判定 |
|---|---|---|---|---|---|---|---|---|---|---|
| polygon | 0xf50f29ef4a9ddf61af32cdd9c734b872080bebc7 | 272 | 26 | 7 | 0x1aecf9f8… | 0xb0ceefd1 | 相手の側に出入りなし | 0.263 | 0xeae4310be01f82813c2c918bfbcfd1c23ab706522d9911dd74d94ebe8d02759f | 保留（利益は別の口座か native。1 件だけでは分からない） |
| polygon | 0x416d7d2819277f8f744bcbe5dfb8d518da252a39 | 179 | 0 | 5 | 0x561be55f… | 0xdf286b43 | 0x5c2ed810…+1e-18 | 0.671 | 0xe0f3dc76557175f1a16a34cbc83caf258efa5ff7d310f6154154082600001439 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| polygon | 0xa0e95867d149c205f0b7a411075e78b86c74ea2f | 144 | 0 | 1 | 0xc17eab52… | 0x6d6ffcbf | 相手の側に出入りなし | 7.01 | 0x4d9a61f26f49c8323a1b1165ea925eb658668e4cef92ba69033d25ecdc4f55cd | まねない（送り主・受け取り口が 0x6d122ea7…＝earners/2026-12-22-ethereum-ajna-attack-0x6d122ea7 の相手。771〜1,920 ログの取引で、仕組みは書かない） |
| polygon | 0xab1d95c3a3ce6fe36ced9856af0a11289290810f | 133 | 0 | 6 | 0x3e7d8eb0… | 0x00000000 | 相手の側に出入りなし | 0.172 | 0xffffcdcc4825f597c35c7ded5c2d167c606c9eaa022a7c911e955f170ac0f185 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| polygon | 0xc1c25f568717f6a1f5fb550f2fa3c964f040984c | 127 | 6 | 7 | 0xaaa33332… | 0x00000008 | 相手の側に出入りなし | 0.187 | 0xd8f6ae5c3850bf454792d8af26bd16138ea977413865181ee421ad06d99b17f7 | 保留（利益は別の口座か native。1 件だけでは分からない） |
| polygon | 0x81ee3283e8532c49e42bc9c1a2f234087fff29b2 | 110 | 7 | 7 | 0x2a730efd… | 0xf605ccf8 | WPOL+0.2013 | 0.138 | 0xfaa25cf64eeba5f1318cc9c6224e2b03751032135f4d06edbcd0e0e00ff8bf62 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| polygon | 0x543665b6c61e592b25e81838a4883ebd882a4203 | 103 | 10 | 6 | 0x9bb868af… | 0xac922715 | WPOL+0.7617 | 0.598 | 0xd7c96f00d1eca636f25bd6fd65816991634545cd574968d5a2fe0b9f059ca494 | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| cro | 0x6eae2ecffb53253e993712c2c9938b62085337b8 | 184 | 0 | 5 | 0x03e2f167… | 0x0575eb38 | WCRO+0.2835 | 0.122 | 0xeec2c9cd77095abed6bf2af023fc8d219669aabc4416e7cab1e8f7af932012be | まねない（輪の裁定。1 回の残りがガスと同じ桁） |
| hemi | 0xb60f458e4583da39f9c84a4ec6172f54644de4c6 | 156 | 1 | 3 | 0x5d818315… | 0x00000000 | WETH+6.775e-07 | 2.06e-07 | 0xcac34bde618b7191391e0616eaea786cdb53d9f025a90d41df4a2727bddbadad | まねない（輪の裁定。1 回の残りがガスと同じ桁） |

台帳の清算の行（番地がノートに無かったもの）の残り。これで取引のある行は全部読んだ（ethereum の 1 行だけ答え待ち）。
| チェーン | 市場（印） | 送り主 → 呼び出し先 | 取引 | 測った出入り | 判定 |
|---|---|---|---|---|---|
| plasma | 0x36313192157c38a16e197f48c80346849ae3957a（euler_v2） | 0xa14efb40851295284f2ce372c1748adbb2d5f306 → 0x8ef082b199c5036fab39106adbe78c55fc7afecc | 0x099b6604fb528d01edfc472185d09bfcfe9e82e8452adadfbce29dc1b5b676ca | 契約に 0x5d3a1ff2… +585,925,951,559（最小単位）。ガス 0.0000000288 XPL | まねない（端数。相手は何でも清算する 0x8ef082b1 で、ノートにある） |
| bsc | 0x74ca6930108f775cc667894eea33843e691680d7（compound_v2） | 0xe824e2015d39ffa9b42bf76fb692d1bd93218eaa → 0x21b7d28b882772a1cfe633daee6f42ebb95dec4e | 0x31e49367dafe8012c3e85640d6d586f0032fb6ce9c37a7e96d909a7afe89b173 | 252 ログの 1 取引に混ざった 2 件。相手の側に ERC20 の残りなし。ガス 0.00247 BNB | まねない（まとめて掃除する形。残りは読めていない） |
| bsc | 0x6c9fcbd7ad9dfb241f4fa2cc08faabb42d764606・0x29dbbe4713a32e09ac908de7e8680c1941c63299（morpho_blue の印）・0x36cb12ababb149df44a4b1a2741e20c6d1a5e2bd | 0xefd516e9653bc000aeee3ba1cce06ad388ff7340 → 0x0cc2694008f3a9034138d195a0588fe6b028e835 | 0x574f7fd623c290838d7a30cf49cc9d05c8076f7fff7cb5a63a2cb23a57fc7c7e、0x6ceb40c1caf347dc7f3d8d1146f9cd63be82ed2d4a55b733a429a01b2bcd7e80、0x202868d1daf31856a47e0dbd976867291fad57ea81838369b6cd5c2c44e906d4 | 契約に BTCB +0.0000038、USDT +0.0234、0x0d8ce2a9… +0.242。ガス 0.000026〜0.00015 BNB | まねない（端数） |
| bsc | 0x9a0af7fdb2065ce470d72664de73cae409da28ec（compound_v2） | 0x4a4283df89389c50f1629bb9037a99a7bc34be0c → 0x8a661b3d2077502dbee9aaf6895984bbcc1a90f4 | 0x0d575fd920041ff820cd9f76f6477a93dbc9efab064ea7fbea10b7fb3a74827e | 送り主に +0.0029 USDT。ガス 0.00029 BNB | まねない（端数） |
| bsc | 0x95b4706ca948d7f923a4b5c73f5fe1ef23097839（compound_v2） | 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1 → 0x10eba497d350c6ee8edfc55da1ecd019a37b4661 | 0xa65b9756207151c418d7284282c4ca05d3f4b81f448f6efd9ab9a0c7cdd40c49 | 契約に WBNB +0.000163。ガス 0.000044 BNB | まねない（端数） |
| arbitrum | 0x4cde3ae7a75f2d0b61ba0fce9ce19c1c3f574d06（上の表の保留） | 同じ取引 | 0x73630c46cc997cd076f6478bb7e015e57bfce95c616991552cb2a73e56acd028 | 同じ取引のプール 0x3bfb1ac0… で 161.77 枚＝WETH 0.0000292。受け取った 160.77 枚は約 0.0000290 WETH | **まねない（端数）に直す** |
| base | 0xeee75954eded526ef98a0cecc027beee4586315e（fraxlend の印。名前は「Peapods Interest Bearing USDC - 17」、担保は aspCLUSTR 0x3d39202b10707c5a30e98cb01b141345fda95651・18 桁） | 0x76b60dcf71da2294f8aa034432d925d1eed8cf68 が pair の liquidate(10, 期限, 0xfb13d965…) を直接 | 0x79ebb7723fc5bd44c1aff426ec3d2992977970dad843808f69d186f9a8727bed（ブロック 72924468） | 0.2126 USDC を払って担保 0.0000000204 枚。残りの借金は貸し手の負担に付け替え。pair の中身は 2,247 USDC | まねない（割れて回収できない借金の片づけ。払うだけ） |
| ethereum | 0xadd04b093a713dfe292db95333f9cdab1ff92c42（llamalend） | 取り手 0xb220f968e2f89c8f2372478cc28ff6384f3fc342 | 0xd8e7331353c7c2a71c56149526f434a473b9c8d931805992edd6a006cd3802e5（26643806）、0x0f11a6799ded4d1a0c61d64f7ea2175cbe17988fa8ce72fdf66900e074dd8266（26643862） | 公開ノードのログで清算のイベント 2 件（11 分あけて別の借り手）。受領書は not_found | **未確認**（依頼 scout-20261223-1945-fllamalend-ethereum。LlamaLend は earners/2026-12-22-ethereum-llamalend-liq-0x5aca530c で「ほぼ全額が作り手への支払い」と分かっている） |

## 流し見の当たり（チェーンごと）
判定ごとの組数：台帳にあり（呼び出し先） 34373、台帳にあり 6341、小さい 4232、公開の入口 3769、確かめ済み（one_sided） 511、確かめ済み（no_profit） 470、確かめ済み（native_unseen） 240、確かめ済み（unverified） 213、確かめ済み（own_funds） 5、深掘り候補 4

| チェーン | 当たり | 深掘り候補の組 | 候補の純益の合計(USD) |
|---|---|---|---|
| bsc | 213080 | 0 | 0.00 |
| ethereum | 134327 | 3 | 742.95 |
| base | 62349 | 0 | 0.00 |
| polygon | 37556 | 0 | 0.00 |
| gnosis | 32309 | 0 | 0.00 |
| optimism | 25386 | 0 | 0.00 |
| hyperevm | 17130 | 0 | 0.00 |
| robinhood | 12863 | 0 | 0.00 |
| fraxtal | 11665 | 0 | 0.00 |
| arbitrum | 10378 | 0 | 0.00 |
| hemi | 9541 | 0 | 0.00 |
| manta | 8711 | 0 | 0.00 |
| celo | 8679 | 0 | 0.00 |
| unichain | 8425 | 1 | 12.19 |
| sonic | 8079 | 0 | 0.00 |
| ink | 8013 | 0 | 0.00 |
| avalanche | 7711 | 0 | 0.00 |
| morph | 6824 | 0 | 0.00 |
| plasma | 5675 | 0 | 0.00 |
| berachain | 4410 | 0 | 0.00 |
| mantle | 4206 | 0 | 0.00 |
| flr | 3501 | 0 | 0.00 |
| xdc | 3374 | 0 | 0.00 |
| linea | 3373 | 0 | 0.00 |
| monad | 3045 | 0 | 0.00 |
| zksync | 2721 | 0 | 0.00 |
| abstract | 1653 | 0 | 0.00 |
| scroll | 1023 | 0 | 0.00 |
| kaia-mainnet | 1006 | 0 | 0.00 |
| katana | 792 | 0 | 0.00 |
| fantom | 735 | 0 | 0.00 |
| soneium | 440 | 0 | 0.00 |
| arbitrum-nova | 438 | 0 | 0.00 |
| imx | 230 | 0 | 0.00 |
| cro | 123 | 0 | 0.00 |
| megaeth | 89 | 0 | 0.00 |
| sei | 77 | 0 | 0.00 |
| apechain | 44 | 0 | 0.00 |
| fuse | 33 | 0 | 0.00 |
| mode | 25 | 0 | 0.00 |
| bob | 13 | 0 | 0.00 |
| taiko | 10 | 0 | 0.00 |
| ronin | 2 | 0 | 0.00 |
| boba | 1 | 0 | 0.00 |
| shape | 1 | 0 | 0.00 |
| opbnb | 1 | 0 | 0.00 |


## 受領書の答えの仕分け（1855-fgather・1855-fresearch、228 取引）

判定ごとの組数：深掘り候補 1、値段待ち（swap） 54、値段待ち（未知トークンが増える） 2、まねない（公開の入口の利用者） 59、まねない（増えない） 26

仕分けた取引 228 件（答え 23 件）、送り主×呼び出し先 142 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | optimism | 0x06375bb1 | 0xabceebcc | 4 | loop_pos4 | WETH+6.754e-07 | 3.89e-07 | 0x07108000 | 0x43a5c6988be3d8bd… |
| 値段待ち（swap） | abstract | 0xb143f6ca | 0x508381b4 | 4 | swap4 | - | 4.11e-05 | 0x67bf9bac | 0xb457755d2b800b28… |
| 値段待ち（swap） | abstract | 0xe79beae1 | 0xa4890b89 | 1 | swap1 | - | 7.89e-06 | 0xac9650d8 | 0x8c0764f1eea70dd6… |
| 値段待ち（swap） | arbitrum | 0x5e6edf74 | 0xe592427a | 1 | swap1 | USDC-3.149 | 3.36e-06 | 0xdb3e2198 | 0x582f5d99fcc21524… |
| 値段待ち（swap） | arbitrum | 0x9568a788 | 0x346ec0fa | 1 | swap1 | USDC+17.54 WETH-0.01153 | 4.35e-06 | 0x627dd56a | 0xc06a1006adf7949b… |
| 値段待ち（swap） | avalanche | 0x3afb440c | 0xa5b94d5c | 2 | swap2 | - | 0.0235 | 0x8b04f947 | 0x0d5f78797a06e25f… |
| 値段待ち（swap） | avalanche | 0xfe04bdf5 | 0x20bb82bb | 2 | swap2 | - | 0.00358 | 0x6c68385c | 0x601111d2eca2f979… |
| 値段待ち（swap） | avalanche | 0x351087a7 | 0x2512902a | 1 | swap1 | - | 0.00289 | 0x05f81855 | 0x53f75f57817d2ec6… |
| 値段待ち（swap） | base | 0x006f420b | 0xe4a42541 | 1 | swap1 | USDC+186.8 | 8.9e-06 | 0x42377c20 | 0x4c7359cf200ae490… |
| 値段待ち（swap） | base | 0x01b3245c | 0xe4a42541 | 1 | swap1 | USDC+532.5 | 5.74e-06 | 0x42377c20 | 0x6287547ebef36140… |
| 値段待ち（swap） | base | 0x515c7849 | 0xe4a42541 | 1 | swap1 | USDC+296.9 | 1.52e-05 | 0x42377c20 | 0x4ca534ff6427509a… |
| 値段待ち（swap） | base | 0x4ad213d3 | 0xe4a42541 | 1 | swap1 | USDC+176.7 | 8.33e-06 | 0x42377c20 | 0xdaef5922ae62669a… |
| 値段待ち（swap） | base | 0x91796667 | 0x517f3765 | 1 | swap1 | USDC-5761 | 2.29e-06 | 0x6237c012 | 0x415845769d77cab9… |
| 値段待ち（swap） | base | 0x99999960 | 0xfb606edc | 1 | swap1 | WETH+2.6e-17 | 9.97e-06 | 0x5d9c5db5 | 0xff11bcc247fe160a… |
| 値段待ち（swap） | base | 0xa393e65e | 0x1d451c07 | 1 | swap1 | USDC-46.1 | 2.69e-06 | 0x3a35cd77 | 0x7dce8a4f23709fcc… |
| 値段待ち（swap） | base | 0x444f2919 | 0x30a05155 | 1 | swap1 | USDC-247.6 | 7.49e-06 | 0xc0dbbb62 | 0x24f03e683a6b0b11… |
| 値段待ち（swap） | filecoin | 0x581a9a11 | 0x0ac011eb | 1 | swap1 | - | 0.00218 | 0x2f139e4f | 0x0b061cc8e8b68787… |
| 値段待ち（swap） | filecoin | 0xccf56202 | 0x0389879e | 1 | swap1 | - | 0.00236 | 0x414bf389 | 0x605101bf62582db8… |
| 値段待ち（swap） | frax | 0x14c0d4a6 | 0xe07342b3 | 3 | swap3 | - | 0.102 | 0x0100013c | 0x867ff66e8456ba18… |
| 値段待ち（swap） | fraxtal | 0x14c0d4a6 | 0xe07342b3 | 1 | swap1 | - | 0.0596 | 0x0000013c | 0x98aefca5a1d9b401… |
| 値段待ち（swap） | gnosis | 0x4cd934be | 0x08c985f2 | 4 | swap4 | - | 0.00596 | 0x2f139e4f | 0xf4ac654467da109e… |
| 値段待ち（swap） | ink | 0x1e3073a1 | 0xe401ff70 | 3 | swap3 | - | 1.65e-06 | 0x04112908 | 0x137e9e8b7a0de919… |
| 値段待ち（swap） | ink | 0x1eaa95e8 | 0x112908da | 2 | swap2 | - | 2.36e-06 | 0x3593564c | 0xb353a15c54270cfa… |
| 値段待ち（swap） | ink | 0x0682239e | 0xb38a3523 | 1 | swap1 | - | 1.91e-06 | 0x6495aad3 | 0x2d766276167bc2e2… |
| 値段待ち（swap） | ink | 0x042f093b | 0xe401ff70 | 1 | swap1 | - | 5.16e-07 | 0x04112908 | 0x2ada6fd3a880aac9… |
| 値段待ち（swap） | ink | 0xe82ba06a | 0x112908da | 1 | swap1 | - | 1.23e-06 | 0x3593564c | 0x39dbe68c56f2897c… |
| 値段待ち（swap） | ink | 0x19dadee1 | 0x112908da | 1 | swap1 | - | 1.01e-07 | 0x3593564c | 0x18b06bf833a15b6e… |
| 値段待ち（swap） | ink | 0xfa0b5cd3 | 0x661e93cc | 1 | swap1 | - | 6.68e-07 | 0x3593564c | 0xebd7e48395523106… |
| 値段待ち（swap） | ink | 0xee6059e4 | 0xa8c1c38f | 1 | swap1 | - | 5.87e-07 | 0x38ed1739 | 0x24eca5d82f403172… |
| 値段待ち（swap） | katana | 0x84792c2a | 0x22ea738c | 5 | swap5 | - | 7.84e-05 | 0x2f139e4f | 0xa92e69b7cfd4bcca… |
| 値段待ち（swap） | mantle | 0x05b4d5e7 | 0x0c5dab72 | 5 | swap5 | - | 0.648 | 0x3f64adfd | 0xf418cd64a4a9baf8… |
| 値段待ち（swap） | mantle | 0x655cdce9 | 0x5628a59d | 5 | swap5 | - | 0.0632 | 0x414bf389 | 0x2c13549872df8227… |
| 値段待ち（swap） | mantle | 0x78126dac | 0xd87a4c48 | 4 | swap4 | - | 0.728 | 0x2f139e4f | 0x95a470e1f277624d… |
| 値段待ち（swap） | mantle | 0x813aaee4 | 0xb52b1f5e | 3 | swap3 | - | 0.106 | 0x04e45aaf | 0xd4cc961d827b8c39… |
| 値段待ち（swap） | mantle | 0x8a0b8392 | 0x5628a59d | 3 | swap3 | - | 0.0285 | 0x414bf389 | 0xd56f054fe3d94f76… |
| 値段待ち（swap） | mantle | 0x8c37501e | 0xb52b1f5e | 2 | swap2 | - | 0.0194 | 0x04e45aaf | 0x37f63c713c94beb1… |
| 値段待ち（swap） | optimism | 0x581a9a11 | 0xb359dc03 | 7 | swap7 | USDC+234.7 WETH-0.3388 | 3.97e-07 | 0x2f139e4f | 0xcf21a9f2461e6b80… |
| 値段待ち（swap） | optimism | 0x97df0597 | 0x97df0597 | 3 | swap3 | USDC-0.9099 USDT+0 | 2.67e-07 | 0xe9ae5c53 | 0x73822e521c18a59f… |
| 値段待ち（swap） | optimism | 0x7c04e0b3 | 0x68b34658 | 3 | swap3 | WETH-0.02009 | 1.68e-07 | 0x04e45aaf | 0x589be5f57ec9e040… |
| 値段待ち（swap） | optimism | 0x026b64cb | 0x860481e3 | 2 | swap2 | USDC+42.65 WETH-0.02802 | 3.57e-07 | 0x00010000 | 0x34f33845bc0f025a… |
| 値段待ち（swap） | optimism | 0xb69645a1 | 0x68b34658 | 2 | swap2 | USDT+9.726 WETH-0.0041 | 1.23e-07 | 0x04e45aaf | 0xa806a4f35fe7ea85… |
| 値段待ち（swap） | optimism | 0x1b824b73 | 0x98374401 | 1 | swap1 | USDC-418.9 WETH+0.3 | 1.46e-06 | 0x49c36c07 | 0x0a479f1ffa591471… |
| 値段待ち（swap） | optimism | 0x18a3dcf7 | 0x98374401 | 1 | swap1 | USDC-27.94 WETH+0.02 | 7.2e-07 | 0x49c36c07 | 0xf4e9cdb119ef06ba… |
| 値段待ち（swap） | optimism | 0xba46bceb | 0x6c250e34 | 1 | swap1 | USDC+86.73 WETH-0.05704 | 2.29e-06 | 0xff693db0 | 0xf9f5befb7dbc6261… |
| 値段待ち（swap） | optimism | 0xcf57bfbc | 0xd7ca08ec | 1 | swap1 | - | 0.00143 | 0xd0712acd | 0xb43d5f1301041718… |
| 値段待ち（swap） | polygon | 0xb747a8d8 | 0xcea0bb7d | 5 | swap5 | USDC-250 WETH+0.4644 | 1.09 | 0x2f139e4f | 0xc427a4396a0d8a55… |
| 値段待ち（swap） | polygon | 0xa69daccd | 0x68b34658 | 2 | swap2 | USDT+1092 | 0.14 | 0x5ae401dc | 0x45626f4e2bfdcf82… |
| 値段待ち（未知トークンが増える） | polygon | 0x1daf9835 | 0xd1e9ff33 | 1 | loop_pos1 | - | 0.521 | 0x2554a14c | 0x6ac2f1d0d73d31dc… |
| 値段待ち（swap） | polygon | 0x8f7a0a96 | 0x68b34658 | 1 | swap1 | USDT+679.2 | 0.068 | 0x5ae401dc | 0xb2e7df6fcc7325a8… |
| 値段待ち（swap） | scroll | 0x9f034ddd | 0x80e38291 | 1 | swap1 | - | 8.95e-07 | 0x2cc4081e | 0xc5d3b631862fe4c7… |
| 値段待ち（swap） | sonic | 0x0c56d614 | 0xe4ba0871 | 5 | swap5 | - | 0.0563 | 0xc67fe489 | 0x9730db524a2193a5… |
| 値段待ち（swap） | sonic | 0x0bf708b9 | 0xaa52bb81 | 3 | swap3 | - | 0.0308 | 0x5023b4df | 0xf7d028d5e578cfcd… |
| 値段待ち（swap） | sonic | 0xb3c506d6 | 0x5543c617 | 3 | swap3 | - | 0.0293 | 0xa026383e | 0xd0d5f5bb08d9b3ab… |
| 値段待ち（swap） | sonic | 0x63b7028a | 0x5543c617 | 2 | swap2 | - | 0.019 | 0xa026383e | 0x2ea7989e1b871298… |
| 値段待ち（swap） | unichain | 0xe75e6a3c | 0x5ba5d507 | 5 | swap5 | - | 6e-07 | 0x0000003f | 0x39754dfba018697a… |
| 値段待ち（未知トークンが増える） | unichain | 0xc2e354c5 | 0x1ce3eb9d | 1 | loop_pos1 | - | 8.27e-08 | 0x18178358 | 0x3086189df2e53ddf… |
| 値段待ち（swap） | zksync | 0xa334ecca | 0x9b5def95 | 3 | swap3 | - | 2.49e-05 | 0xd7570e45 | 0x41ae442d3f3b731c… |
| まねない（公開の入口の利用者） | arbitrum | 0x0189b5f6 | 0x278d858f | 2 | swap2 | WETH+0.2092 | 1.68e-05 | 0xa00597a0 | 0x575d3a7f7b546e7b… |
| まねない（増えない） | arbitrum | 0x000fbd1e | 0x93c30e6e | 1 | flat1 | - | 5.68e-06 | 0x35c91133 | 0x02cda36509055315… |
| まねない（公開の入口の利用者） | arbitrum | 0x3c2294d2 | 0x278d858f | 1 | swap1 | USDT+19.4 | 3.1e-06 | 0xa00597a0 | 0xc928b868dc506235… |
| まねない（増えない） | arbitrum | 0x05854d0c | 0x27d5b5a9 | 1 | flat1 | - | 1.29e-05 | 0x9d83fd7f | 0x95587d7af0e10f08… |
| まねない（公開の入口の利用者） | arbitrum | 0x0b5c27fe | 0x278d858f | 1 | swap1 | USDC-94.26 WETH+0.06618 | 2.96e-06 | 0xa00597a0 | 0xba97b5fce396f5dc… |
| まねない（公開の入口の利用者） | arbitrum | 0x04cdfd4f | 0x278d858f | 1 | swap1 | USDC.e-12.56 | 3.08e-06 | 0xa00597a0 | 0x4a5dafa280ad1160… |
| まねない（公開の入口の利用者） | arbitrum | 0xbc18efc8 | 0x278d858f | 1 | swap1 | USDT-16.91 | 3.44e-06 | 0xa00597a0 | 0x4aa850725f7955d6… |
| まねない（公開の入口の利用者） | arbitrum | 0x5f143016 | 0x278d858f | 1 | swap1 | USDC-92.41 | 4.28e-06 | 0xa00597a0 | 0xe30e2964b9c812d8… |
| まねない（増えない） | arbitrum | 0x34c3b3d8 | 0x93c30e6e | 1 | flat1 | - | 2.84e-06 | 0xb2460c48 | 0x9e7b60be70bfcd36… |
| まねない（増えない） | arbitrum | 0x757210e7 | 0xfb7c44a3 | 1 | flat1 | - | 2.45e-05 | 0x67d8fe79 | 0xd32132c7a78a51c0… |
| まねない（増えない） | arbitrum | 0x92992d33 | 0x93c30e6e | 1 | flat1 | - | 2.82e-06 | 0xb2460c48 | 0xb486615d4b1c573a… |
| まねない（増えない） | arbitrum | 0x954cbe65 | 0x93c30e6e | 1 | flat1 | - | 3.04e-06 | 0xb2460c48 | 0x78c733298fb096c3… |
| まねない（公開の入口の利用者） | arbitrum | 0x4c580945 | 0x00000000 | 1 | swap1 | USDC-162.7 | 8.36e-06 | 0x00000000 | 0xcfbf529f81d0ac43… |
| まねない（公開の入口の利用者） | arbitrum | 0xad96d169 | 0x00000000 | 1 | swap1 | USDC-136 | 8.48e-06 | 0x00000000 | 0x9cf97c9938c4e9b4… |
| まねない（公開の入口の利用者） | arbitrum | 0xc3731ab6 | 0x00000000 | 1 | swap1 | USDC-100.6 | 5.23e-06 | 0x00000000 | 0xeafde252fe7ca31a… |
| まねない（公開の入口の利用者） | arbitrum | 0x21d4f1f9 | 0x00000000 | 1 | swap1 | USDC-108.9 | 5.26e-06 | 0x00000000 | 0xd7680968d2c73ef6… |
| まねない（公開の入口の利用者） | arbitrum | 0xd1d28c4d | 0x00000000 | 1 | swap1 | USDC.e-41.53 | 3.93e-06 | 0x00000000 | 0x6dc6e8890917033c… |
| まねない（増えない） | avalanche | 0x339d413c | 0x10ac9b7e | 3 | flat3 | - | 0.00796 | 0x3161b7f6 | 0x221c8ba9f0fa4fb0… |
| まねない（増えない） | avalanche | 0x5b17db96 | 0xf4d909e4 | 2 | flat2 | - | 0.0105 | 0x6fadcf72 | 0x8514d7e7bd8846cc… |
| まねない（公開の入口の利用者） | avalanche | 0x09d81931 | 0x278d858f | 1 | swap1 | - | 0.00371 | 0xa00597a0 | 0x3111cd1185c5e564… |
| まねない（公開の入口の利用者） | avalanche | 0xecd2cd8a | 0x278d858f | 1 | swap1 | - | 0.00115 | 0xa00597a0 | 0x886ed1879a0ecb03… |
| まねない（公開の入口の利用者） | avalanche | 0x4e860eb5 | 0x278d858f | 1 | swap1 | - | 0.000917 | 0xa00597a0 | 0x6dfcda0f2c192be2… |
| まねない（増えない） | base | 0xadadb5d8 | 0x6cdf7455 | 3 | flat3 | - | 7.78e-06 | 0x722e9699 | 0xe98e54da28aa5865… |
| まねない（公開の入口の利用者） | base | 0x3da47e29 | 0x278d858f | 2 | swap2 | WETH+0.01787 | 1.31e-06 | 0xa00597a0 | 0x3401cde3551aa891… |
| まねない（増えない） | base | 0xc4cdb177 | 0x53d4fd8c | 1 | loop_pos1 | USDC+0.00408 | 1.6e-06 | 0x02040851 | 0xfd4b31d38736a336… |
| まねない（公開の入口の利用者） | base | 0x03eb6ef9 | 0x9ee35bf1 | 1 | swap1 | USDC-52.55 | 2.81e-05 | 0xa026383e | 0xe30bcdfb64d79aa8… |
| まねない（公開の入口の利用者） | base | 0x059a8d5c | 0x9ee35bf1 | 1 | swap1 | USDC+366.9 | 8.79e-06 | 0xa026383e | 0xde218a0d5d8b473d… |
| まねない（公開の入口の利用者） | base | 0xc89ed152 | 0x9ee35bf1 | 1 | swap1 | USDC-515.4 | 2.66e-06 | 0xa026383e | 0xba89e851ba93cd0b… |
| まねない（公開の入口の利用者） | base | 0x0e85923b | 0x9ee35bf1 | 1 | swap1 | USDC-508.2 | 4.73e-06 | 0xa026383e | 0xe1a30aac2b443b29… |
| まねない（公開の入口の利用者） | base | 0x64fda118 | 0x29be31e7 | 1 | swap1 | WETH+0.2168 | 1.48e-05 | 0x00000002 | 0x5b825faf69335e92… |
| まねない（公開の入口の利用者） | base | 0x86964d7a | 0x29be31e7 | 1 | swap1 | USDC-20.67 WETH+0.01448 | 9.54e-07 | 0x00000002 | 0xf8c9f526e9a4aa49… |
| まねない（公開の入口の利用者） | base | 0xf7f8dd00 | 0x29be31e7 | 1 | swap1 | USDC+35.71 | 2.27e-06 | 0x00000002 | 0x0111bdc72e3d4987… |
| まねない（増えない） | base | 0x647678bc | 0x56320386 | 1 | loop_pos1 | USDC+0.01249 | 3.52e-06 | 0x00bbeac2 | 0x2821a26702a2c1d3… |
| まねない（公開の入口の利用者） | base | 0xcece5b6d | 0x9ee35bf1 | 1 | swap1 | USDC-209.9 | 2.37e-06 | 0xc714e838 | 0x1dbc9f6db0724ae4… |
| まねない（公開の入口の利用者） | base | 0x9ac6d21f | 0x9ee35bf1 | 1 | swap1 | USDC-250.8 | 1.97e-06 | 0xc714e838 | 0x68f0fb1a8e9be4dd… |
| まねない（公開の入口の利用者） | base | 0x0d9a181e | 0x9ee35bf1 | 1 | swap1 | USDC-271.7 | 3.28e-06 | 0xc714e838 | 0x42915804f66bfcf2… |
| まねない（公開の入口の利用者） | base | 0x88f728b4 | 0x9ee35bf1 | 1 | swap1 | USDC+427.2 | 2.92e-06 | 0xc714e838 | 0x18d1ce6515321a1b… |
| まねない（公開の入口の利用者） | base | 0xee7782ed | 0x9ee35bf1 | 1 | swap1 | USDC-527.7 | 2.68e-06 | 0xa026383e | 0x4e573400270e85ca… |
| まねない（増えない） | base | 0xa9bfd6cd | 0x5e4eeaaa | 1 | flat1 | - | 2.53e-06 | 0x722e9699 | 0x308d467372d7918b… |
| まねない（公開の入口の利用者） | base | 0xb80dc94b | 0x9ee35bf1 | 1 | swap1 | USDC-323.1 | 1.97e-06 | 0xc714e838 | 0x6c65aa62c32fa8e3… |
| まねない（公開の入口の利用者） | base | 0x923f81ca | 0x9ee35bf1 | 1 | swap1 | USDC-189.8 | 1.97e-06 | 0xc714e838 | 0x90b044bf774a95cd… |
| まねない（公開の入口の利用者） | base | 0x3ae66a51 | 0x9ee35bf1 | 1 | swap1 | USDC-405 | 1.97e-06 | 0xc714e838 | 0xe36aec29ffe1f124… |
| まねない（公開の入口の利用者） | base | 0x2c7f8401 | 0xa24cef07 | 1 | swap1 | USDC-571 WETH+0.4 | 1.18e-05 | 0x00003ab3 | 0x59b0a8b13fb6d139… |
| まねない（増えない） | frax | 0x1db72275 | 0xf2fb40ae | 2 | flat2 | - | 0.0265 | 0xf770fb6d | 0x16126c821588a14a… |
| まねない（増えない） | frax | 0x956177d9 | 0xce3c8c69 | 1 | flat1 | - | 0.000698 | 0xf770fb6d | 0x78f429107067d9ba… |
| まねない（増えない） | gnosis | 0x59a763bc | 0x372b12f8 | 1 | flat1 | - | 0.00133 | 0xc7234ac1 | 0x0db7f342ec545e6b… |
| まねない（増えない） | gnosis | 0xcb8e878b | 0xd2f05953 | 1 | flat1 | - | 3.77e-05 | 0x8a679143 | 0xe55e822c46f961a6… |
| まねない（公開の入口の利用者） | ink | 0x5b5f8586 | 0x95acbf0a | 1 | pay1 | - | 2.07e-06 | 0x39ecce49 | 0xae03bfdfaa60a899… |
| まねない（公開の入口の利用者） | ink | 0xfd32ae0f | 0x95acbf0a | 1 | pay1 | - | 2.03e-06 | 0x39ecce49 | 0xe830a169a2f0ea71… |
| まねない（公開の入口の利用者） | ink | 0x5996a5e6 | 0x95acbf0a | 1 | swap1 | - | 2.54e-06 | 0x39ecce49 | 0x432c5e35b03f513f… |
| まねない（公開の入口の利用者） | ink | 0xfb1336ae | 0x95acbf0a | 1 | swap1 | - | 3.38e-06 | 0x39ecce49 | 0xde7ac695a18a8f77… |
| まねない（公開の入口の利用者） | ink | 0xd35fea7d | 0x95acbf0a | 1 | swap1 | - | 3.38e-06 | 0x39ecce49 | 0xcbdfaa552054d1e5… |
| まねない（公開の入口の利用者） | ink | 0x520d2b99 | 0x95acbf0a | 1 | swap1 | - | 2.54e-06 | 0x39ecce49 | 0xe5621492aa277456… |
| まねない（増えない） | ink | 0x8f6986d1 | 0x8f98a825 | 1 | pay1 | - | 1.29e-06 | 0x0c307f76 | 0xbb233b00d84cda7a… |
| まねない（増えない） | linea | 0xd5db7794 | 0x610d2f07 | 1 | pay1 | - | 1.98e-05 | 0x18a13086 | 0x4b4da55e8c1b1274… |
| まねない（増えない） | linea | 0xd5db7794 | 0x6131b5fa | 1 | pay1 | - | 2.01e-05 | 0xe21fd0e9 | 0x1bed1c566369a3a0… |
| まねない（増えない） | optimism | 0xfcd8dafc | 0xbebdceb7 | 2 | loop_pos2 | USDC+0.004335 | 2.03e-06 | 0x0201099b | 0x3cec8fc0cda57c51… |
| まねない（増えない） | optimism | 0xa6338427 | 0x551c92e9 | 1 | loop_pos1 | USDC+0.000182 | 8.68e-08 | 0x00000000 | 0x7b33866fe8fb21fe… |
| まねない（増えない） | optimism | 0xf6155e19 | 0x551c92e9 | 1 | loop_pos1 | USDC+0.000133 | 6.85e-08 | 0x00000000 | 0xaf04a8490b4ff6dd… |
| まねない（増えない） | optimism | 0x3ffd19a5 | 0x551c92e9 | 1 | loop_pos1 | WETH+5.658e-08 | 4.9e-08 | 0x00000000 | 0xd5c41096f21742eb… |
| まねない（増えない） | optimism | 0xb39415a1 | 0x551c92e9 | 1 | loop_pos1 | WETH+3.594e-08 | 2.89e-08 | 0x00000000 | 0x60a3e65e6fe7956b… |
| まねない（公開の入口の利用者） | polygon | 0xd422f454 | 0x278d858f | 4 | swap4 | WETH+0.1182 | 0.24 | 0xa00597a0 | 0xfe413c702e8d1498… |
| まねない（公開の入口の利用者） | polygon | 0x4b7da534 | 0x278d858f | 3 | swap3 | USDC+45.49 | 0.203 | 0xa00597a0 | 0x9138077cc066b848… |
| まねない（公開の入口の利用者） | polygon | 0x02584c3f | 0x278d858f | 2 | swap2 | - | 0.12 | 0xa00597a0 | 0x52cd505ba331e0cc… |
| まねない（公開の入口の利用者） | polygon | 0x85557454 | 0xedf6066a | 1 | swap1 | USDT+5.691 | 0.0821 | 0x5c11d795 | 0x22f22c08fb645bad… |
| まねない（公開の入口の利用者） | polygon | 0x5c5dcc34 | 0xedf6066a | 1 | swap1 | USDT+8.739 | 0.0569 | 0x5c11d795 | 0x34aa1329f9199c59… |
| まねない（公開の入口の利用者） | polygon | 0xc529d87d | 0xedf6066a | 1 | swap1 | USDT+13.32 | 0.0554 | 0x5c11d795 | 0x6c457003f28ba62b… |
| まねない（公開の入口の利用者） | polygon | 0xdc081d29 | 0xedf6066a | 1 | swap1 | USDT+1.391 | 0.0894 | 0x5c11d795 | 0x566fa7e74b0c1c4c… |
| まねない（公開の入口の利用者） | polygon | 0xf771c623 | 0xedf6066a | 1 | swap1 | USDT+3.472 | 0.0554 | 0x5c11d795 | 0xa19e0600ba9d9972… |
| まねない（公開の入口の利用者） | polygon | 0xc75ff00b | 0x278d858f | 1 | swap1 | USDT+15.49 | 0.123 | 0xa00597a0 | 0x96739c90e4ee49a4… |
| まねない（公開の入口の利用者） | polygon | 0x2684d099 | 0x278d858f | 1 | swap1 | WETH+0.04078 | 0.189 | 0xa00597a0 | 0xf90546c8c23d367d… |
| まねない（公開の入口の利用者） | polygon | 0x41160d92 | 0x278d858f | 1 | swap1 | USDT+11.05 | 0.181 | 0xa00597a0 | 0xc3e6d440cf6583e6… |
| まねない（公開の入口の利用者） | polygon | 0xdb55c6e8 | 0xa5e0829c | 1 | swap1 | - | 0.207 | 0x5c11d795 | 0x694d978c910861d1… |
| まねない（公開の入口の利用者） | polygon | 0xac9b9614 | 0xa5e0829c | 1 | swap1 | - | 0.157 | 0x5c11d795 | 0xbd0b8f1d39ccef01… |
| まねない（公開の入口の利用者） | polygon | 0xa1e105c4 | 0xa5e0829c | 1 | swap1 | - | 0.168 | 0x5c11d795 | 0x20ce79bebcb17aec… |
| まねない（公開の入口の利用者） | polygon | 0xb40298b3 | 0xa5e0829c | 1 | swap1 | - | 0.247 | 0x5c11d795 | 0xcac7baf2a9bc9374… |
| まねない（公開の入口の利用者） | polygon | 0xed821962 | 0xa5e0829c | 1 | swap1 | - | 0.189 | 0x5c11d795 | 0xc67c1ffd84149c82… |
| まねない（公開の入口の利用者） | polygon | 0xee8e22b5 | 0x278d858f | 1 | swap1 | USDC.e-40.3 WETH+0.02745 | 0.0705 | 0xa00597a0 | 0x16faffcda0072599… |
| まねない（公開の入口の利用者） | polygon | 0xf40f7859 | 0x278d858f | 1 | swap1 | USDC-79.77 WETH+0.05431 | 0.0999 | 0xa00597a0 | 0xc5f6d8c8e9082534… |
| まねない（公開の入口の利用者） | robinhood | 0x34e4ed64 | 0x278d858f | 2 | swap2 | - | 1.39e-05 | 0xa00597a0 | 0xaaeed27b178e0c3f… |
| まねない（公開の入口の利用者） | robinhood | 0x13212915 | 0x278d858f | 1 | swap1 | - | 4.24e-06 | 0xa00597a0 | 0xe12ec493486302d1… |
| まねない（公開の入口の利用者） | robinhood | 0x1210fd7d | 0x278d858f | 1 | swap1 | - | 3.66e-06 | 0xa00597a0 | 0xef7e41ee22ec3a6c… |
| まねない（公開の入口の利用者） | robinhood | 0x02f30239 | 0x278d858f | 1 | swap1 | - | 3.12e-06 | 0xa00597a0 | 0xd505ec3363d58f59… |
| まねない（増えない） | scroll | 0xd38f9023 | 0xac4c6e21 | 3 | pay3 | - | 4.46e-06 | 0x5f3bd1c8 | 0x15053a6ba5afa5c3… |
| まねない（増えない） | soneium | 0x9c93024e | 0x00000000 | 1 | flat1 | - | 7.77e-06 | 0x765e827f | 0xf447c2169fe3f3dd… |
