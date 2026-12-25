# 偵察役（scout-fable-pc）の回のまとめ（2026-12-25 20:48 JST、開始 20:27）

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc）：**3,833 件・1,647 組・31 チェーン**。深掘り候補 0（台帳にあり 807・呼び出し先が台帳にあり 749・小さい 47 ほか）。ledger/batch-20261225-2027-fable-hits。
- research の単位：**132 本**（取引なし 79 本）。拾った取引 346 件のうち新しい 44 件（8 チェーン）を tools/scout_batch_quickrcpt.py で受領書まで読んだ（依頼は出さず消した）。
- Carbon の約定 959 件（TokensTraded。sei 81・celo 73・ethereum 805）を取り手ごとに数え、受領書 15 件を読んだ。
- 合計 約 4,840 件。

## research の 44 件（受領書で差し引きがプラスの「まねる相手」は 0）
| チェーン | 件 | 中身 | 判定 |
|---|---|---|---|
| ethereum | 23 | CoW の約定 7（solver）、ERC-4337 の bundler 13（受け取り無し）、ほか 3 | まねない（名簿制・受け取り無し） |
| plasma | 6 | 0xb5f4aff3・0x697c6a40 が 0xb8ce59fc を払って 0x6100e367 を受け取る片道の両替 | まねない（在庫の売買） |
| sonic | 5 | 片道の両替 4、Balancer の swap 1 | まねない |
| bsc | 3 | 0x9999b0cd（既出）：+0.00002〜0.00005 WBNB | 小さい |
| mantle・soneium・polygon・linea | 2・2・2・1 | 既出の清算者（0xefd516e9・0x1d917a87→0x4ae688fd・0x5d03a3f8：+1.79 WPOL でガス 0.13 POL）と片道の両替 | 既出・小さい |

## 深掘り（新しい軸 2 本）
| 軸 | 測ったもの | 結果 | 判定 |
|---|---|---|---|
| Carbon DeFi の置かれた注文を埋める人（protocols/multi-carbon-defi-strategy-fill） | sei 20,000 ブロックで 81 件・6 者、celo 約 35 万ブロックで 73 件・4 者、ethereum 110,000 ブロックで 805 件・37 者、mantle 0 件。受領書：sei 0xff846b5d…（+0.0249 SEI）、celo 0x139c4a68…（+0.1402 CELO・ガス 0.138）ほか | 1 回の約定 2〜13 ドル、残り 0.003 ドル以下。だれでも呼べる・元手なし | まねない（ガスと同じ桁） |
| Rubicon v1 の古い指値（protocols/multi-rubicon-v1-stale-offers） | optimism 15 向き・arbitrum 3 向きの最良の注文と本数（eth_call） | 今またいでいる注文 0。arbitrum の板は約 70 日ログ 0 件 | まねない（材料：arbitrum の id 4208＝BTC 21,113 ドルの買い 2,322 USDC.e） |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目 chains_done_this_round **4／613**、tvl_share_done **0.7499**、行 18,223、読んだ行 17,983、protocols_with_candidates **123**、いま BSC。
- 候補 474 行のうち、送り主か呼び出し先の番地がノートに無いのは 4 プロトコル：
| プロトコル | 相手 | 見たもの | 判定 |
|---|---|---|---|
| lista-dao・lista-lending（bsc、8.29 億ドル） | 0x90ee4e67 → 0xb852697a（0x052e55d3） | 20:28 の scout-pc の受領書（フラッシュローンの裁定、1 件 −0.015〜+0.063 ドル） | 取れない（速さ勝負） |
| hector-treasury（ethereum） | 0x0cd7e166 → 0x2d8ecd48 | 受領書 2 件（0x9ebc7d09…：1,111 個を払って 850 個を受け取る、0x6fce62f5…：1,112 個を払って 0.037 stETH）＝片道の両替 | 取れない（自分の資金） |
| team-finance（bsc、1,410 万ドル） | 0xd6aca5a8 → 0x7b8a01b3（0xa22cb465＝setApprovalForAll） | 関数番号だけ（NFT の許可を出す操作） | 取れない（自分の資金） |
| grizzlyfi-hives（bsc） | 0x9ee68cee → 0x2ec6020f（0xc7a1d7b4） | 取引が流し見に無く、WBNB の受け取りのログも公開ノードで読めず | **未確認** |

## 次に作る上位（稼ぎ手へ）
- 無し。この回の 2 軸はどちらも「取り手あり・ガスと同じ桁」か「今は開いていない」。
- 材料：Rubicon v1（arbitrum）の id 4208 は、BTC が 21,113 ドルを割ると 0.11 WBTC を 2,322 USDC.e で引き取る。元手なし・1 取引で取り消せる（WBTC を借りて buy → USDC.e で返す）。quantdesk に無い。開くのは大きな値下がりの時だけで、頻度は未確認。

## 台帳に足すべき署名
- TokensTraded(address,address,address,uint256,uint256,uint128,bool) ＝ 0x95f3b013…（Carbon の約定。取り手の数を数えるのに使える）。

## やらなかったこと・未確認
- Carbon の fantom（Graphene）・coti・tac・iota・telos。注文の中身を DEX の値段と並べる直接の数え方。
- Rubicon の base、optimism の板のログ（公開ノードが 1/12 区間しか返さなかった）。BTC の値段は読んでいない。
- 名前の突き合わせ 274 個のうち 0 件は 56 個（Hedera の Bonzo・Sirio、オプション、橋など）。Hedera は中継にも公開ノードの一覧にも無く読めない。

## 門の見張り・台帳の未見（2026-12-25 20:53 追記）
- tools/scout_batch_gatecheck.py：決まった 6 か所（Exactly・Avalon・Alpha Homora v2・Beracana 2・Sovryn）は全部「許可なし・停止」のまま。変わった所 0。
- tools/scout_batch_unseen.py：台帳の行 600・借り手 400 のうち、番地がノートに無い行は 0。
- Rubicon の追記：BTC は 50,271.86 ドル（Chainlink）で、arbitrum の id 4208 が開くのは −58% の時。Oasis の MatchingMarket（ethereum・PulseChain の写し）は isClosed 1 で買えない。

## テスト
- 全テスト：回の始め（20:27）に流して 5,704 passed・2 skipped（16 分 46 秒、終了コード 0）。足した 2 本（tests/test_scout_batch_carbon.py・test_scout_batch_rubicon.py）は 2 passed。
