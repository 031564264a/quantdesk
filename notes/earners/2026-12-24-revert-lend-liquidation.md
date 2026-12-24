# Revert Lend の清算（Uniswap v3・Aerodrome の LP を担保にした USDC の貸し借り。Base・Arbitrum・Ethereum）

## 要点（12-24 整理役。数字は下の本文の写し）
- 判定：**深掘りする → 作った（契約つき）**：fb_liq_revert_base・fb_liq_revert_arb・fb_liq_revert_eth・fb_liq_revert_base_aero（fb/2026-12-24-0651-fb_liq_revert・fb/2026-12-24-0710-fb_liq_revert_base_aero）。
- 金庫は全部で 4 つ（Base 2・Arbitrum・Ethereum）。下の最初の表は 2 つだけで、残りは 06:47 の追記にある。
- 取れる見込みがあるのは、急落で値段の係が止まり、開き直した後の数秒〜20 秒。静かな日の大きい件は速さ勝負。
- 未確認：Base・Ethereum の 12-05 以外の件数、Arbitrum の残っていた長さの残り（依頼の答え待ち）。

（ここから下は書かれた順のまま）

2026-12-24 06:42 JST、scout-pc。12-17 から「誰でも清算できるが稼ぎ手は未特定」のまま残っていた候補。貸し手の金庫の番地が分かり、稼ぎ手・額・残っていた長さを公開 RPC で読んだ。

**判定：深掘りする → 単位を作ってよい（quantdesk に無い）。** だれでも呼べて、元手なし（フラッシュローン）で 1 取引で終わり、赤字なら取り消せる。受け取りは WETH・USDC・cbBTC などの本体。

## 契約（eth_call で確かめた）
| | Base | Arbitrum |
|---|---|---|
| 金庫 V3Vault（name() が "Revert Lend …USDC"） | 0x36aeae0e411a1e28372e0d66f02e57744ebe7599 | 0x74e6afef5705beb126c6d3bf46f8fad8f3e07825 |
| 借りる通貨 asset() | 0x833589fcd6edb6e08f4c7c32d4f71b54bda02913（USDC） | 0xaf88d065e77c8cc2239327c5edb3a432268e5831（USDC） |
| LP の NFT の係 | 0x03a520b32c04bf3beef7beb72e919cf822ed34f1 | 0xc36442b4a4522e871399cd717abdd847ab11fe88 |
| 値段の係 oracle() | 0x31c8ae1e4d7a1788536ac19c92ce3ebae3f4731f | 0x9f703bfccd04389725fbad7bc50f2e345583d506 |
| 今の借金（vaultInfo の先頭） | 842,055 USDC・借金のある NFT 335 個（全部読んだ。合計が一致） | 743,811 USDC（直近 約 140 日に借りた分だけで 83 個・336,480 USDC。古い分は未確認） |
| 清算の取り分 | 最低 2%・最高 10%（MIN／MAX_LIQUIDATION_PENALTY_X32） | 同じ |

- 状態の読み取り：loanInfo(uint256) 0x8349d6be → (借金, 評価額, 担保の額, 清算者が払う額, 清算者が受け取る額)。払う額が 0 より大きければ割れている。
- 清算：liquidate((tokenId, amount0Min, amount1Min, recipient, permitData, deadline)) 0x9642370c。USDC を渡すと、LP をほどいた token0・token1 が recipient に来る。
- 印：Liquidate(uint256,address,address,uint256,uint256,uint256,uint256,uint256,uint256) 0xed06e9846d4eeeab7ba0ef79c085287948a840eb50234fd66642450a000447ca。topic は tokenId だけ。中身は 清算者・持ち主・評価額・払った額・amount0・amount1・reserve・missing。
- **値段の係は、プールの値段と Chainlink が 2%（maxPoolPriceDifference = 200）より離れると PriceDifferenceExceeded（0x501973da）で止まる。** 急落の間は loanInfo も liquidate も取り消しになり、Chainlink が追いついた瞬間に、割れた人がまとめて開く。

## 測った数字：件数
| | 期間 | 件数 | 返済の合計 | 取り手（呼び出し元の契約） | 1,000 USDC 以上 |
|---|---|---|---|---|---|
| Arbitrum | 07-29〜12-24（4,800 万ブロック、欠けなし） | 142 | 187,413 USDC | 13 | 42 件 |
| Base | 12-05 04:50〜12-06 04:40（39,000 ブロック × 11 区間、欠けなし） | 62 | 160,784 USDC | 12 | 24 件 |

- 取り分は最低 2% なので、評価額では Arbitrum 約 3,750 ドル／140 日、Base は 12-05 の 1 日で 約 3,200 ドル。
- Arbitrum の多い日（件数・返済）：12-05 61・49,950／11-21 20・38,929／11-13 4・23,252／10-30 4・13,085／12-03 7・11,735。31 日に分かれていて、急落の日だけではない。

## 測った数字：受領書（残り＝受け取り − 返済 − 売った時の差。ガスは別）
| チェーン | 取引 | 返済 | 手元に残った | ガス |
|---|---|---|---|---|
| base | 0x0f704250e68e95e0001f4d4f3904a1e22c1ec10fa5f5c3f4934ea143316727d6 | 34,314 | +503.84 USDC | 0.00832 ETH |
| arbitrum | 0x242a4d38b263a2719d9994b52e86b015453fafd63fce38438b44d1eb7efda0a9 | 21,624 | +442.72 USDC | 0.0000157 ETH |
| arbitrum | 0xde2554ec16adc57379a11bb0ead61c110d22f2c36c7584b744f4f97765ca0580 | 12,060 | +294.35 USDC | 0.000367 ETH |
| base | 0x6cb5fc30cdc7985d997170a126842c9af84c0124ea6ac4dfe509cbbed6c1b809 | 21,770 | +207.05 USDC | 0.01229 ETH |
| base | 0x2a052d1574e683ce07efa380de20772cd71bc7659012e4aef713e1621369079f | 15,754 | +189.58 USDC | 0.00514 ETH |
| base | 0x591c9f91ab1213a13878e7a3ccdc24800023439d08564b7c06993c1edbdb257b（2 件まとめて） | 10,906 | +155.82 USDC | 0.00662 ETH |
| base | 0xd3a9ef9bfb12c9a56447bd6e31fca693dd65429aa77b4b33e417c5b03a7235e5 | 7,642 | **+150.39 USDC** | **0.000384 ETH** |
| base | 0x0a68cc98e437b25ffde97d57fbc8b42d50c185e63c357f8f6020e207bfe0debe | 5,956 | +115.33 USDC | 0.00673 ETH |
| base | 0x375f0bcd3e3fe397b291437148d1217595164ec5608e60df0bcb707e9f94fce7 | 6,151 | +55.60 USDC | 0.00489 ETH |
| base | 0xeb3f43cffa5dc2ce1d73136d706ebddba9348048effaa40ee113bb3fd388c1c6 | 2,323 | +35.25 USDC | 0.01074 ETH（ほぼ帳消し） |
| arbitrum | 0x5a3827b7848004688ca3dd614db15c45c01d9383c395b5ee3eb2f13389326d8f | 4,372 | +39.60 USDC | 0.00102 ETH |
| arbitrum | 0xc581714ef4c0262dcac4ae664defb97370d67889bf681abb1ae11e0232b55f47 | 3,674 | +30.89 USDC | 0.000836 ETH |
| base | 0x5145b5dec27a653d6a2bdc5a419c29eaff3c2101d39c2102da6e44e302b15e18（cbBTC） | 9,026 | +10.97 USDC | 0.01098 ETH（赤字） |

- この日の ETH は、受領書の売値で 約 1,265 USDC（34,817.68 ÷ 27.527）。
- **評価額と手元の額は違う**：最後の cbBTC の件は、loanInfo では +201 だったが手元は +10.97。売り場（0xfbb6eed8）の値段が値段の係より低かった。売って足りるかを必ず試算してから送る。

## 測った数字：割れてから残っていた長さ（loanInfo を前のブロックで読んだ）
- Base の大きい順 18 件（1 ブロック 0.2 秒）：
  - 1 ブロック前はまだ健全 7 件（値段の更新と同じブロックで取られた。最大の 34,314・21,770 もこれ）
  - 1 ブロック前は値段の係が止まっていた 3 件
  - 1 ブロック前に割れていた 8 件。そのうち細かく測った 5 件：6728079 は 22〜26 秒、6305797 は 18〜26 秒、**6638602 は 12〜15 秒（+150 が 0.5 ドルのガスで取れた）**、5169229 は 3〜4 秒、6609554 は 2〜3 秒
- Arbitrum（1 ブロック 約 0.25 秒）の 27 件：1 ブロック前に割れていたのは 8 件、4 ブロック前（1 秒）は 4 件、40 ブロック前（10 秒）は 1 件（5024893、返済 1,332）。残り 142 件ぶんは依頼 scout-20261224-0640-revertlend-arb-window の答え待ち。
- 読み方：静かな日の大きい件は速さ勝負（Arbitrum の +442.72 の相手は、Chainlink の回の番号を引数に入れ、その回になった瞬間だけ通る形で送っている）。**取れる見込みがあるのは、急落で値段の係が止まり、開き直した後の数秒〜20 秒**。

## 誰でも呼べるか（本物の関数で確かめた）
無関係の番地 0x…dEaD から、相手の 1〜4 ブロック前の状態で liquidate を eth_call：
- USDC を持たせない → `ERC20: transfer amount exceeds allowance`（許可で断られていない）
- state override で USDC と承認を持たせる → 6 件とも成功し、LP の中身が返った（6638602 は 5.5976 WETH＝相手と同じ量）
- 値段の係が止まっている時（6638602 の 300 ブロック前）→ 0x501973da

## 作る時の注意
- 見張り：借金のある NFT は、NFT の係の tokenOfOwnerByIndex(金庫, i) 0x2f745c59 → 金庫の loans(tokenId) 0xe1ec3c68 が 0 より大きいもの、で全部出る（Base は Multicall3 で 94 回の読みで終わり、合計が vaultInfo と一致した）。毎ブロック読むのは loanInfo だけ。
- loanInfo の取り消し（0x501973da）を「健全」と数えない。止まっている間は、次のブロックで開くかもしれない人として見張り続ける。
- 1 取引の形：USDC を借りる（Morpho の無料の借り入れ。Arbitrum の相手は 0x6c247b1f6182318877311737bac0844baa518f5e を使っている）→ liquidate → token0・token1 を USDC に売る → 返す。残りが下限未満なら取り消し。
- LP の相手の通貨が WETH・cbBTC・USDC でない物は、売り場を先に確かめる（Arbitrum の amount1 の大きい件は 18 桁の別の通貨）。残った端数が契約に閉じ込められない形にする。
- 線に近い人（06:40 の値、Base）：7002680 が 1.082（借金 104）、7005447 が 1.134（10,691）、7022188 が 1.156（2,750）。大口は 6817905 が 1.502（183,391）、6909946 が 1.307（19,352）、6909949 が 1.304（13,216）。Arbitrum：5777676 が 1.150（21,165）、5798726 が 1.22（80,890）、5797142 が 1.348（8,325）。値下がり 1〜2 割で数万ドルの返済が開く。

## 追記（06:47）：金庫はあと 2 つ（全部で 4 つ）。相手の取引を前のブロックで流し直した
- 12-05 05:00〜11:00 を番地なしで印だけで読むと、Ethereum と、Base の Aerodrome の LP 用の金庫が出た（bsc・monad・polygon・arc・plasma ほかはログが読めず未確認）。

| 金庫 | 名前 | NFT の係 | 今の借金 | 線に近い人・大口 |
|---|---|---|---|---|
| ethereum 0xa2754543f69dc036764bbfad16d2a74f5cd15667 | Revert Lend USDC | 0xc36442b4a4522e871399cd717abdd847ab11fe88 | 510,764 USDC・28 個（**金庫の現金 0＝利息が高い側**） | 1424376 が 1.065（2,034）、1415952 が 1.073（813）、1417544 が 1.558（96,816）、1417542 が 1.584（95,898） |
| base 0x4a315e98d87c049b92e31a677a4dec63f4ef8f7f | Revert Lend Aero USDC | 0x4857db576ee0e45f10525ec59527bfd10beec60b | 55,761 USDC・32 個（うち読めた合計 50,552） | 小さい（いちばん近い 9612686 は借金 57） |

- Ethereum の 12-05 の 3 件（ETH 約 1,265 USDC）：
  - 0x366672609ea44c06ed985dc6229b554df0499da7ff048ff8d9b7d1ff10eb7c95：返済 22,704、+0.3013 WETH、ガス 0.1512 ETH（基本料金が 217 gwei）＝残り 約 +0.150 ETH
  - 0xae72fd3ebe714d523268b6c5fc21ad77bfe51496fc1ee59b48be39ca10f3558d：返済 2,054、+0.0314 WETH、ガス 0.0018 ETH＝残り 約 +0.030 ETH
  - 0xbad2974059025a3c55c317f7fb5e9c89b49da60ae2a1a5ce6af68982b207173c：返済 16,524、+0.0545 WETH（ほかに 223.97 USDC が 0x9a14c2e76c286c7b90db93508ba5ae6a503e5712 へ）、ガス 0.0035 ETH。1 ブロック前は健全
- 相手の from・to・中身をそのまま前のブロックで eth_call（値段の更新は取引の中に無い。loanInfo も同じブロックで割れていた）：
  - **base 0x375f0bcd…：120 ブロック前（24 秒前）から 1 ブロック前まで、読んだ 8 点全部で成功。戻り値は 106.3 → 114.8 USDC で、ずっと黒字**
  - **base 0xd3a9ef9b…：65 ブロック前（13 秒前）から成功。70 ブロック前は値段の係が止まっていた**
  - **ethereum 0x36667260…：割れていたのは 5 ブロック（約 60 秒）。相手の取引は 3・1 ブロック前で成功、5・4・2 ブロック前は取り消し（ガスの高騰で薄い）**
  - **ethereum 0xae72fd3e…：4 ブロック前（約 48 秒前）まで、読んだ 4 点全部で成功**

## まねる相手
- 0x862a6d56013c803d3a07b180882898bbf60aceaa → 0x1eaf2060ca863556f9c2773c750574c831fcc22c（Arbitrum 49 件）・0xe9e8489181c13d5b4c5471de0fc540ef5dad38fc（Base 34 件）。利益は 0x500368ecf9046e546219a13ec421354cc99c8fda に入る。
- 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（両チェーン。Arbitrum 19・Base 5）、0xdb86b6fe46beb6c3d1d72fe291ea80dec64a9a55（Base 10）、0x98313d1a6ddba7b197db5112f7e07108e65fd3a7（Arbitrum 17）。

## 未確認
- Base の 12-05 以外の件数（依頼 scout-20261224-0640-revertlend-base-logs-0〜7、約 20 日分）。Arbitrum の古い借り手の一覧。Ethereum の 12-05 以外の件数（依頼 scout-20261224-0650-revertlend-eth-logs、約 21 日分）。
- 開いてからずっと黒字だったかは、上の 4 件だけで確かめた。ほかの件は未確認。
