# DefiLlama：仕組みの名前がノートに無いものを「溜まったお金を誰でも買い取れる・呼ぶと報酬」の目で見る（2026-12-23 08:24 JST、scout-pc）

- 選び方：手数料の買い取り・時間で開く買い戻し・準備金の売りの関数名を約 200 個並べ、notes・bots・requests に一度も出てこないものから 5 件を公開 RPC で読んだ。

| プロトコル | 読んだ契約 | 誰が・何を・いくら（測った数字） | 判定 |
|---|---|---|---|
| GMX V2 | FeeHandler 0x7eb417637a3e6d1c19e6d69158c47610b7a5d9b3（arbitrum） | 7 日 35 件・10 者、数えられた分で 約 0.093 WETH（ガス 約 0.02 ETH）。Avalanche は 6 件・5 者 | 取り手あり・まねない（速さ勝負。earners/2026-12-23-gmx-v2-fee-buyback） |
| Gains Network | 0xff162c694eaa571f685030649814282ea457f169（arbitrum）・0x6cd5ac19a07518a8092eeffda4f1174c72704eeb（base）・0x209a9a01980377916851af2ca075c2b170452018（polygon） | 前は 1 回 約 100〜160 USDC で 約 0.6 ドルずつ。いまの残高は 0.05〜0.19 USDC | 保留（入金が止まっている。earners/2026-12-23-gains-gns-otc） |
| TokenWorks（PunkStrategy） | PNKSTR 0xc50673edb3a7b94e8cad8a7d4e0cd68864e33edf（ethereum、残高 15.98 ETH） | 溜まった ETH で PNKSTR を買って焼く仕事を外の人が呼んでいる。7 日で焼却 31 件。中身を読んだ 5 件は送り主がどれも別で、1 回に焼くのは 1,831〜12,635 PNKSTR。0x21e98a3e の記録では受け取り 0.0000689 ETH、うち 0.0000032 をブロックの作り手へ、ガス 0.0000652 ETH＝**残り 約 0.0000005 ETH** | 取り手あり・まねない（報酬とガスが同じ）。Punk を買い取る口（buyPunkAndRelist）の報酬は未確認 |
| Moonwell の準備金の売り（05:50 の「未確認」の続き） | mUSDC 0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22・mWETH 0x628ff693426583d9a7fb391e54366292f509d457・mcbBTC 0xf877acafa28c19b96727966690b2f44d35ad5976（base） | totalReserves() を約 45 日・50 点で並べ、3 市場とも一度も減っていない（いま 128,765 USDC・21.75 WETH・0.3129 cbBTC） | 取れない（この 45 日、準備金の取り出しが無い）。再開の合図は totalReserves() の減り |
| Olympus の古い Cooler（Clearinghouse 3 つ） | 0xe6343ad0675c9b8d3f32679ae6adba0766a2ab4c ほか（ethereum） | 300 日で 22 件、報酬 約 0.174 gOHM。11 件は 15 時間以上残っていた | **取り手あり・作る候補**（earners/2026-12-23-ethereum-cooler-claimdefaulted） |

- 証拠の取引（TokenWorks）：0x21e98a3e28f6ffececc4f30f2da38919953017c7de98b645082d8a66c5bb44c1、0xfb3a3e6369f09e5735ba196cf81bd1454eaa1747e93ed7beeeebc70f56c63c8b
- 名前がまだ一度も出てこないもの（次の回の候補）：Radiant の BountyManager、BendDAO、MetaStreet、Tokemak、Origin ARM、Tally の GovLst、OP 系の FeeVault、Impermax、Tarot、Panoptic。
