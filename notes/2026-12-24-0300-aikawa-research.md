# 偵察役のまとめ 2026-12-24 02:20〜03:05 JST（scout-pc）

## この回に仕分けた件数
- 流し見の当たり（01:15 から）：**7,922 件**・2,635 組・35 チェーン → 深掘り候補 0。
- 受領書の答え：fresearch 40 取引・24 組、research＋gather 209 取引・147 組、gather-base 35 取引・30 組 → 新しい候補 0。
- 12-23 からの答え全部の仕分け直し：4,837 組。候補 69 組のうちノートに無いもの 6 組、どれも小さい（ledger/batch-20261224-0255-scout-pc）。
- 調査の表：17,785 行を名前と番地でノートに突き合わせ、TVL 10 万ドル以上で一度も出ていない行 **607**（EVM でない行・交換所・橋・受け渡し口を除く）。
- 永久先物の清算の印：136 チェーン（全部読めた 41）。
- 合計 約 30,800 件（流し見 7,922＋受領書 284＋組の見直し 4,837＋表 17,785）。手で読んだ受領書 約 45 件。

## research の単位（0.5）
132 本を見た（結果に取引なし 84 本）。拾った取引 352 件、うち新しい 19 件を依頼して同じ回に読んだ。差し引きプラスで新しい相手は 0。

## DefiLlama 調査（3b）
この回に読んだ行は 11：GMX V1・Mycelium・BMX Classic・Metavault・Fulcrom・PHAME・KiloEx・Boros・Perp v2・Lazy Summer・Inverse（sDOLA）。protocols/llama-20261224-0255-perp-liquidators。
永久先物の清算は、見た金庫すべてで許可制（報酬 5〜100 ドルは外の人には来ない）。

## 深掘りした相手
| 相手 | 手口 | 1 件いくら残るか（受領書） | 速さ | 判定 |
|---|---|---|---|---|
| ethereum 0x4486c71a08d4e4050a0b17ce188b099823c932f1（契約 0xdef91610） | Lazy Summer の報酬 SPK を値下がり競売で買い、すぐ売る。元手なし | **66.75 USDC**・ガス 0.34 ドル（0xb703776a76058fcb5e6be274690f3bc4c3d1d5889d8892567fbb7906a5458e7b） | 黒字になってから 約 1.6 時間 残っていた | 手口はまねる／売り手は畳まれた |
| ethereum 0xa2e1c42f5cd9f6b88894e6ad8a85dbd8d02ac496（契約 0x0c0a9cb4） | 同じ（MORPHO） | 0.0097・0.0030・0.0025・0.0015 ETH（0xf6a3e8008643381e4ce040cd857afe1a172973da92e1e881ae9826dc2ac115b9 ほか 3 件） | **約 9 時間 残っていた** | 同じ |
| ethereum sDOLA 0xb45ad160634c528cc3d2926d9807104fa3157305 の DBR 売り（0x4a645ac8ae6be4cc7b6fd704dc9930889555819a ほか 4 者） | 時間で安くなる DBR を DOLA で買って売る | 約 2.5 日で 66 件・DOLA の合計 約 5,100。残り 0.00015〜0.0006 WETH か 0.04〜0.34 DOLA、ガス 0.00003〜0.0002 ETH（0x05347104a79b…・0x00361ed958be…） | 損益の境目で 5 者が取り合う | まねない |

詳しい数字：earners/2026-12-24-ethereum-summer-raft-reward-auction。

## 分かったこと（仮説・測定・結論）
- 仮説：速さの要らない利益は「だれも見張っていない売り場」にある。
- 測定：同じ「時間で安くなる売り場」でも、いつも開いている sDOLA は 5 者が境目で取り、運営が不定期に始める Lazy Summer は 1〜9 時間だれも来ず、1 件 3.5〜67 ドル残った。
- 結論：探すのは「不定期に始まる・運営しか始められない・印の名前が独自」の売り場。いつも動いている売り場は見張りが付いている。

## 次に作る上位
**いま動いている売り手で、すぐ作れるものは 0 件。** Lazy Summer は Ark 24 個のうち 23 個が残高 0 で、最後の競売は 10-27（1 日に残る額の見込み 0 ドル）。
次の回の仕事：同じ型の売り手で、いま報酬が溜まっている所を探す（下の「答え待ち」と Moonwell）。

## 台帳に足す署名（提案）
- TokensPurchased(uint256,address,uint256,uint256)＝0xe8d7e55108ae7ddb60173461d2950c7a8e22a7ac7f442825564fe84c8c6f9a38
- ArkRewardTokenAuctionStarted(uint256,address,address,uint256)＝0x5b66543d3d25b638d45065504e7ba2610119c2ce1a07781059cd1dfd67f483c6
- LiquidatePosition（GMX V1 型）＝0x2e1f85a64a2f22cf2f0c42584e7c919ed4abe8d53675cff0f62bf1e95a1c676f（許可制の確認が済んでいない金庫を見つけるため。優先は低い）

## 追記（03:06）
- 値下がり競売の「買った」「始まった」の名前 15 個（TokensPurchased・RewardsSold・ReservesPurchased・DutchAuctionStarted など。Lazy Summer の 2 つを含む）を Ethereum の直近 約 3.5 日（25 区間・全部読めた）で番地を絞らずに読んだ：当たり 1 件だけ（0x8711963f110ad3b80aedce4e361fb60f9f4bcd62e88a93f68b3f2226209b8d51、0.037 と 0.021 の交換）。いま Ethereum でこの名前の競売は動いていない。
- Moonwell の準備金の売りは、base の約 120 日のうち読めた 99／130 区間で動いた跡なし（earners/2026-12-24-ethereum-summer-raft-reward-auction の最後の表）。

## 答え待ち
- scout-20261224-0241-perpliq-（base・arbitrum・bsc・polygon・avalanche・berachain・cro・unichain の 8 本）：12-05 02:00 からの永久先物の清算の印。03:06 の時点で答え 0。次の回は、出てきた金庫に inPrivateLiquidationMode() を聞くだけで閉じられる。
- scout-20261224-0225-gather-ethereum・-bsc（622 取引）。

## テスト
pytest（03:06 終了）：3,250 件通過・失敗 0。この回はノートと依頼だけで、コードは変えていない。
