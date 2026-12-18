# ethereum：DefiLlama 調査の earner_candidates のうち notes/protocols に無かった 11 プロトコル（2026-12-18 17:25 JST 偵察役）

出典：wiki status/llama_survey/ethereum.json（head 26,655,825、tools/llama_survey.py がアダプタのアドレスを eth_getCode で確かめ、ログと受領書から作ったもの）。
受領書の要約は wiki status/rpc_answers の既存の答え（scout-*-gather-ethereum）。残りは RPC 依頼 `scout-20261218-1725-eth-llama-senders-and-arb-traces`（送り主宛の Transfer を直近 2 万ブロック）の答え待ち。

| プロトコル（TVL・Ethereum） | 部分 | 送り主 | 呼び出し先・関数 | 受領書で読んだこと | 判定 |
|---|---|---|---|---|---|
| fluid（599M） | fluid-lending | 0xb1056bf4 | 0xa4a8eb24・0x016b24bc | 0xa57ae878…：送り主側 WETH −2.0985、ガス 5.4e-5 ETH | 取り手なし（利用者の預け入れ。稼ぎではない） |
| fynd-amm（0.1M） | fynd-amm | 0x49406f6d | 0x9008d19f（CoW の GPv2Settlement）・settle 0x13d79a0b | 0xa475ac2a…：USDT +0.026、ガス 8.6e-5 ETH／0xeea8c16a…：USDT +0.001 | 取れない（CoW の solver は許可制。差益はガス以下） |
| derive（153M） | derive-v3-options | 0xf5a7a0ec | 0x278d858f・0x0dac3134 | 未確認（依頼の答え待ち） | 保留 |
| chamber（8M） | mstable-v2 | 0x3ee92cd0・0x654fae4a・0x5b3a59d9 | 0x410144de／0x00000000 0035b5e5／0x87870bca（Aave v3 Pool・borrow 0xa415bcad） | 未確認。0x5b3a59d9 は Aave からの借入＝one_sided の見込み | 保留 |
| chamber（8M） | mstable-cdp | 0x1d042c72 | 0xb4ef300b・0x0637e473 | 未確認 | 保留 |
| itrust-finance（0.4M） | — | 0xbe866376（5 回） | 0x559cedf0・0x010075e7 | 未確認 | 保留 |
| ufarm-digital（0.3M） | v1・v2 | 0x4dbeb0b5・0x85f742f5 | 0xc36442b4（Uniswap v3 の NFT 管理・collect 0xfc6f7865）／0x3c52fb87 | collect＝自分の LP の手数料の回収の見込み | まねない見込み（自分の元手の LP） |
| piedao（0.2M） | — | 0xd5dda1b1 | 0x39abc23b・0x6f579ca1 | 未確認 | 保留 |
| bundles（0.2M） | — | 0x2f98a9f3 | 0xb347f899・0xe177a379 | 未確認 | 保留 |
| reservoir-protocol（0.1M） | — | 0x580cb2bd（7 回）・0x73fe186a（5 回） | 0x4c5a6116・0xbaae8abf／0x67567fce・0x58e8cf03 | 未確認（USDC を受ける） | 保留（回数が多いので答えを優先して読む） |
| elara-finance（0.1M） | — | 0xa87f6e10 | 0xbd216513・0xdd46508f | 未確認 | 保留 |
| muffin（0.1M） | — | 0xd6f648f6・0x0f96021d | 0x6376a0b3・0x05000069／0xb08ba2a3・0x00000001 | 未確認（関数番号が 0x0500…・0x0000…＝MEV bot の形） | 保留 |

結論：受領書で読めた 2 件（fluid・fynd）はどちらも取れない。残り 9 件は答え待ち。Ethereum の本番は limits.yaml の max_gas_gwei=0 なので、ここから作るとしても先に Base・Arbitrum・Polygon の同じプロトコルがあるかを見る。

## 答え（scout-20261218-1725、サーバー 17:22 JST）— 12-18 17:50 追記（scout-pc）
- eth_getLogs 16 件のうち 13 件が `invalid_params`（ブロック 26,635,825〜26,655,825 の 2 万ブロック。Ethereum の RPC の上限）。中身があったのは 3 件：0x5b3a59d9 が 564 件の受け取り（424 取引。cbBTC 104・0x4c9edd58 82・WBTC 76・USDT 48 など多種）＝多くの送り手から多種を受け取る集約役の形、0x2f98a9f3・0x580cb2bd は 0 件。
- debug_traceTransaction 3 件（builder への支払い）は Ethereum の RPC が 406 で読めない＝未確認。Ethereum は本番の max_gas_gwei=0 なので優先は低い。
- 読み直し：13 送り主を直近 5,000 ブロック・1,000 ブロックずつ（65 呼び出し）で依頼 `scout-20261218-1750-eth-llama-senders-1k`。
