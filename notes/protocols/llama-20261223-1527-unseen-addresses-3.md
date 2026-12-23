# DefiLlama：番地がノートに無い行の 3 回目（2026-12-23 15:27 JST、scout-pc）

index.json（15:23 に読んだ版）：chains_done_this_round 308／376、tvl_share_done 1.0、protocols_with_candidates 171、一覧の行 17,238。
契約の番地がノート・bot・依頼に 1 つも無い行（番地のあるもの）は 2,558。貸し借り・CDP・証拠金・利回りなど 169 行（TVL 15 万ドル以上）を並べ、下の 11 件を読んだ。読んだ所は公開ノードの eth_call・ログ・受領書とサーバーの答え。

| プロトコル | チェーン・TVL | 調査の理由 | 読んだもの | 判定 |
|---|---|---|---|---|
| **QiDao** | avalanche 9.0 万 | no_contract_on_chain（表の番地が違う） | 金庫 0xfa19c1d104f4aefb8d5564f02b3adca1b515da58・0x73a755378788a4542a780002a75a7bae7f558730 | **取り手あり・作る候補（小さい）**。earners/2026-12-23-avalanche-qidao-liquidation |
| Papertrade | hyperevm 1,929 万 | no_candidate | 0x6cd5661646289fb6e65ea5c032310fded797d0a2 の 4,000 ブロック・916 取引。見本は運営とみられる 5 口座だけ。その 6 つの依頼を無関係の番地で 1 つ前のブロックに流すと、読めた 3 つは全部断られた（本人だと通るか、別の断り）。残り 3 つは本人でも断られ、比べられない | 取れない（許可制） |
| BAMM（Frax） | frax 652 万 | no_logs | 工場 0x19928170d739139bfbbb6614007f8eeed17db0ba の 220 市場。microLiquidate は誰でも呼べ、読めた範囲で 156 件 | まねない（1 件 1 セント未満。ledger/batch-20261223-1525-silo2-fraxlend-bamm） |
| Fraxlend | ethereum 1.81 億・frax 652 万 | no_logs | 71 組・17 組。12-05 は 5 件・3 件 | まねない・保留（同上） |
| Silo v2 | arbitrum 38 万・sonic 129 万・avalanche 42 万 | no_logs | Arbitrum の 75 市場。12-05 は arbitrum 8 件・sonic 28 件。avalanche はほとんど読めていない | 保留（同上） |
| HypurrFi の分けた市場（Fraxlend の写し） | hyperevm 393 万 | no_logs | 工場 0x5ab54f5ca61ab60e81079c95280af1ee864ea3e7 の 20 組。いちばん大きい借金は USDXL の組の 9,643・4,352、USDT の組の 4,276・2,991 | 取れない（小さい） |
| SynFutures V3 | base 220 万 | no_logs | 65 商品の 12-05 の約 8 時間 | 取れない（清算らしい印は 0 件） |
| Morpho | monad 1.05 億 | rpc_error | 0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee の 12-05。読めたのは約 3 分の 1 で 23 件 | まねない。大きい 1 件（0x1096d07374eecd705c464ad7f0bf97598e5a4aafcbe411837a1dbe0fd1e7d8ea、返済 6,316.6 USDC、別の口座 0x7f21763b へ +262.92 USDC）は 1 ブロック前には割れていない。ほかは返済 0.06〜455 AUSD |
| Morpho | stable 3.73 億・pharos 1.75 億 | no_logs | 12-05 の 10 時間 | 取れない（どちらも 0 件、エラー無し）→ **21:30 訂正（earner-pc）：Pharos は 18 区間のうち 17 が「範囲が広すぎる」の断りで、読めたのは 1 区間だけ。中身は notes/earners/2026-12-23-stable-pharos-morpho-weeth-wpros.md** |
| Curvance | monad 1.24 億 | rpc_error | 値動きのある 8 市場の 12-05（約 3 分の 1）。清算らしい印は見つからないが、印の名前は確かめていない | 保留（前の回と同じ） |
| Beraborrow | berachain 5.5 万 | no_logs | 表の番地は LP と預かり証で、清算の契約ではない | 保留（小さい。清算の契約は未確認） |

## 表の外：「買って燃やす」契約の呼び出し報酬（TitanX の仲間、Ethereum）
11 のトークン（TITANX・DragonX・Volt・Blaze・Helios・Hyper・X28・Element 280・Inferno・Flux・Ascendant）の約 46 時間の Transfer は 660 取引。燃やした取引から 9 本を読み、呼んだ人に報酬が出たのは次の形だけ。
| 契約 | 1 回の報酬 | ガス | 頻度 |
|---|---|---|---|
| Blaze を買って燃やす 0x27d80441831252950c528343a4f5ccc6b1e0ea95（0x0ce193ac） | 0.0001632 ETH（買った額の約 1.5%。0xe2e602e128e12e852ee7294e4c81542a0a1cbd0d94a0635699e213f1baa144cb） | 0.0001142 ETH | 約 7 日のうち読めた 18 区間（50 中）で 2 件 |
| Helios を買って燃やす 0x1f4a47ca5f56da3a226ca352d8a149bf7d2da646（0x670cdc4f） | 852 万 TITANX（別の取引の交換の比から 約 0.00024 ETH。0xb3ad9c21c866d9872c45fdbe7c0e848ab15773dcda7e5fb2e89fa7f0bbd3ea19） | 0.0001109 ETH | 約 5,375 ブロック（約 18 時間）ごと、4 回とも別の人 |

まねない（足しても 1 日 1 ドルに届かない見込み）。残りの 651 取引は依頼 scout-20261223-1515-titanx-family-ethereum で数える。
