# 調査の表（llama_survey）の 2 周目で新しく出た候補の送り主 11 人（ethereum、2026-12-25 15:30 JST、scout-pc）

候補の行 484 のうち、送り主の番地がノートに無いのは 32 行・11 人（親と子で重なる）。下の数字はサーバーが受領書から足した表の値（senders の txs・gas_wei・tokens_net）で、自分では受領書を読み直していない（表に取引の番号が無いため）。

| プロトコル | 送り主 | 関数 | 出入り（2〜3 取引の合計） | 判定 |
|---|---|---|---|---|
| Superfluid・Hashflow | 0x5d4c2f052f0fb7e5aaca89e74004cc6a445acc60 | 0xc7b8981c ほか | 0xf30cf4ed… 200.30 枚 | 取れない（自分の預け分の報酬の形） |
| Saffron・UFarm・Opium | 0x84a4c182…・0xadd54d0f…・0x9e53dc1c…・0x30e651a1… | 0xac9650d8（Uniswap v3 の持ち分の multicall） | 29.15 UNI／17.12 USDT ＋ 0.00268972 WBTC／11.70 USDC／9.30 USDC | 取れない（自分の持ち分の回収） |
| BendDAO・Parallel | 0xa88571efecbf8ac8470f4ff58026eb7e6a509229 | 0x26fb2249・0xc63389c3 | APE 3,661.28 枚 | 取れない（自分の預け分の形） |
| KEEP Network | 0x256b94a9a437980ff6a6bc8e1dabc97374836bc7 | 0xf2d12b12（Seaport） | 0.46134 WETH・ガス 0.00107 ETH | 取れない（売った代金の形。出した NFT は表に出ない） |
| Muffin | 0x2d2b26e5cb3fbe736809efdd8ff6f771d4307bb5 → 0x6376a0b3… | 0x0500006b | 0.0000647 WETH・ガス 0.0000374 ETH | まねない（1 件 約 0.02 ドルの輪の裁定） |
| Overlayer | 0x07632b9a0e8f4a90f8757188f9ccdc9d4aa62770 | 0x0ad58d2f | 50,041.97 USDT | 取れない（自分の預け分の引き出しの形） |
| Everything | 0x6ec987ae9307e7950fcf27e204bcea36e39c059a | 0xf953cec7・0x5ae401dc | 799.84 USDT | 取れない（自分の両替・引き出しの形） |
| CreateMyToken | 0x39e8a3317afae3ab1ae025b41b13ba23c6bf3437 → 0x3e21dac2… | 0xa754f487・0x741b3d5b | 0.1317 WETH ＋ 0.3247 枚・ガス 0.000327 ETH | 未確認（片側の受け取り 2 取引。持ち分の回収とみられる） |

Ethereum は 1,149／1,778 行まで：no_logs 450・adapter_unreadable 336・no_contract_on_chain 117・no_candidate 103・no_address 46・legal_no_touch 36・candidates 31・only_shared_tokens 30。
