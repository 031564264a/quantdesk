# DefiLlama：永久先物の清算を「だれでも呼べるか」で見る（12-24 02:28〜02:55、scout-pc）

## 仮説
GMX V1 と同じ作り・Pika 型・Perp v2 の永久先物は、清算を呼んだ人に固定の報酬（5〜100 ドル）を払う。ノートに「GMX V1」「Level」「Perp」「Boros」は一度も出ていなかった。だれでも呼べる所があれば、速さを競わずに取れるかもしれない。

## 測定
- 印：LiquidatePosition(…) 0x2e1f85a64a2f22cf2f0c42584e7c919ed4abe8d53675cff0f62bf1e95a1c676f、PositionLiquidated の 4 種、IncreasePosition 0x2fe68525…。12-05 00:00〜10:00 JST（値下がりの日）を tools/scout_batch_crashwin.py で 136 チェーン。**全部読めたのは 41、一部 11、読めない 84**（base・arbitrum・bsc・polygon・avalanche・ethereum は公開ノードで読まず、8 チェーンをサーバーに依頼＝scout-20261224-0241-perpliq-*）。当たりは pls・zksync・obnb の 3 チェーンだけ。
- 金庫の inPrivateLiquidationMode()（1＝許可した人だけが清算できる）と isLeverageEnabled()（0＝新しい建玉は止まるか、入口を通す）を latest で読んだ。

| 行（TVL） | 契約 | 読んだ値 | 判定 |
|---|---|---|---|
| GMX V1（arbitrum・avalanche、1.49 億ドルは V2 を含む） | 0x489ee077994b6658eafa855c308275ead8097c4a・0x9ab2de34a33fb459b538c43f251eb825645e8595 | private＝1、報酬 5 ドル | 取れない（許可制） |
| Mycelium（arbitrum） | 0xdfba8ad57d2c62f61f0a60b2c508bcdeb182f855 | private＝1 | 同じ |
| BMX Classic（base、130 万ドル） | 0xec8d8d4b215727f3476ff0ab41c406fa99b4272c | private＝1、5 ドル | 同じ |
| Metavault（polygon） | 0x32848e2d3aecfa7364595609fb050a301050a6b4 | private＝1、100 ドル | 同じ |
| Fulcrom（cro・zksync） | 0x8c7ef34aa54210c76d6d5e475f43e0c11f876098・0x7d5b0215ef203d0660bc37d5d09d964fd6b55a1e | private＝1 | 同じ |
| PHAME（pls、36 万ドル） | 0x3dc4033ff5c04fde3369937434961ca47ac7ca26 | 12-05 に清算 1 件（0x3690039f2b00d4d8802be76f919be21c9e0940e731d5586180e5ab0eb2973609）。値段を書く係の取引の中で清算し、報酬 0.00010975 WBTC は 0x64e7ff73 へ。無関係の番地から liquidatePosition を流すと、相手の 1 つ前のブロックでも今でも同じ番号「34」で断られる | 取れない（許可制と見る） |
| KiloEx（opBNB、80 万ドル） | 0x1a7b3f8890da3cc6968c182fa528ce9c9c62f981 | 10 時間で清算 72 件（62 取引）。読めた 11 件の送り主は 0x2b51211150b0cb781daa11677796080fa8b78852・0x505d33aaf5f71a6c7634e7608b91c1e27ec2f27c の 2 人だけで、トークンの受け取り 0。liquidators(番地) の許可の表がある | 取れない（許可制） |
| Boros（arbitrum、3,720 万ドル） | MarketHub 0x1080808080f145b14228443212e62447c112adad | liquidate(uint24,bytes26,bytes26,int256) は無関係の番地で Unauthorized()（0x82b42900） | 取れない（許可制） |
| Perp v2（optimism、40 万ドル） | 0x82ac2ce43e33683c58be4cdc40975e73aa50f459 | 12-05 の 10 時間に清算 0 件（区間は全部読めた） | 取れない（起きていない） |
| Lazy Summer（ethereum・base・arbitrum、549 万ドル） | Raft 0xeccd16aa1ae0b32b231a3b5ffe8567abf68616e2 | earners/2026-12-24-ethereum-summer-raft-reward-auction.md | 取り手あり（いま売り物なし） |

## 結論
GMX V1 型の永久先物は、見た 7 つの金庫すべてで清算が許可制だった。報酬の額（5〜100 ドル）は大きいが、外の人は取れない。残る不明は、サーバーの答え待ちの 8 チェーンだけ。
