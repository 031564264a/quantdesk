# 偵察役のまとめ 2026-12-24 12:04〜12:42 JST（scout-fable-pc。12:42 に追記）

## 仕分けた件数
- 流し見の続き 3,653 件（1,692 組・31 チェーン、深掘り候補 0。ledger/batch-20261224-1207-scout-fable-pc）。
- research の答え 34 件（19 組・8 チェーン。安定通貨・WETH でプラスの輪は 0。ledger/batch-20261224-1228-scout-fable-pc-research）。
- 取引でなく契約の読み取り：調査の表の Lending・CDP の番地 1,898 個（63 チェーン）を 2 通り（Aave 型 → Pool 82、Compound 型 → Comptroller 37）、Morpho の市場 181 個（3 チェーン）。
- 追記 12:36：番地がノートに無い Aave 型の Pool 27 個を借金の額で並べ、1 位（Plume）の Borrow・清算のログ 65,550 件と借り手 5,335 人の健全度を読んだ。
- 取引の合計 3,687 件。受領書を自分で読んだものは 0 件（サーバーの答えだけ）。

## research の単位（0.5）
132 本を見た（結果に取引なし 76 本）。拾った取引 390 件、新しい 34 件を 8 チェーンに依頼（12:10 push → 12:2x に答え）。まねる相手 0。plasma 0xd82743cc… の輪は 1 回 0.00005 XPL 未満の端数（前からノートにある相手）。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 450／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,144、protocols_with_candidates 171。
この回に RPC で判定した行は 21（Aave 型 12 行・Compound 型 9 行）と Morpho の 3 チェーン：
- protocols/llama-20261224-1216-stale-oracle-unlisted（Aave 型：取り消しあり 15 Pool・取れる 0）
- protocols/ethereum-fungify（Compound 型：取り消しあり 15 Comptroller・取れる 0）
- protocols/llama-20261224-1230-morpho-oracle-revert（Morpho：取り消し 22 市場・借金あり 9・取れる 0）

## 深掘りした相手（どれも稼ぎ手ではなく、止まっている市場）
| 相手 | 見立て | 測ったこと（eth_call、12:10〜12:28 JST の latest） | 結論 |
|---|---|---|---|
| hyperevm の Aave 型 Pool 0xc0fd3f8e8b0334077c9f342671be6f1a53001f12 | Pyth の StalePrice（UETH・PURR） | 止まった 2 通貨は LTV 0・借金 0。全体は WHYPE 預け 619・借金 438 で約 4 万ドル | 取れない（担保にならない通貨だけが止まっている） |
| ethereum の Fungify（Comptroller 0xf9c70750bf615de83fe7ff62d30c7faacd8f8ba0） | 34 市場のうち 28 が StalePrice | 値段の元 0xc74f1485… は許可制（rely・deny）で、最後の更新は約 303 日前。USDT は借金 266,206・現金 9,995 | 取れない（外の人は値段を押せない） |
| plume の Morpho の 16 市場（pUSD/USD の元 0x59a7895030f0965f9141d66d63564c5bb589d592） | FeedNotSupported(143) | WPLUME／pUSD は借金 45,481＝預け 45,481。PLUME/USD の最後の更新は約 318 日前 | 取れない（提供元が番号を外した） |
| katana の Morpho の LBTC／dUSD（係 0xd00c9841fbe69b1d31bf57446f88529729db8260） | 中身なしの取り消し | BASE_FEED_1 0x6830bfe6… が中身の無い代理。借金 43,628＝預け 43,628 | 取れない |
| plume-mainnet の Aave 型 Pool 0xb8fcefbb1c92ae7b41eee40ebc91c810836fac46（12:36 追記） | 台帳に無い Pool の借金 1 位。割れた借り手が残っている | 借金 約 56,800 ドル、健全度 1 未満 852 人（担保 5 ドル超は 45 人、WETH 担保の 3 人で 約 2.14 WETH）。7 通貨が停止（paused）で liquidationCall は通らない。過去の清算 592 件（最後はブロック 106,976,095） | まねない（止められている。解かれても一度きりで多くて約 300 ドル。ledger/plume-main-0xb8fcefbb） |
| ethereum の Venus の Core（Comptroller 0x687a01ecf6d3907658f7a7c714749fac32336d1b。12:41 追記） | 番地がノート・bots に無い Compound 型で、借金のある動いている市場 | vWETH・vUSDT・vUSDC の借金 計 約 55 万ドル、現金あり。直近 約 3.6 日（読めた 26 区間）で Borrow 8・清算 0 | 保留（清算の取引が手元に無い。依頼 scout-fable-pc-20261224-1240-venus-core-eth-0・-1 の答え待ち。ledger/ethereum-0x687a01ec） |
| mantle の Aave 型 Pool 0x7c9c6f5bed9cfe5b9070c7d3322cf39ead2f9492 | USDY が Error("dAPI name not set") | USDY 預け 1,091・借金 132、全体も小さい | 取れない |

## 仮説・測定・結論
- 仮説：値段の係が取り消すせいで清算が 0 件に見える市場に、値段をだれでも押せる形（Pyth）のものがあり、「押す＋清算」を 1 取引に入れれば、速さを競わずに取れる。
- 測定：Aave 型 82 Pool・Compound 型 37 Comptroller・Morpho 181 市場。取り消しのある所は 15＋15＋22。
- 結論：押せる形は 0。取り消しの中身は (a) 提供元が番号を外した（FeedNotSupported＝Plume・BOB）、(b) 許可制の押し込みが止まった（Fungify、約 303 日）、(c) 値段の番地が外された（Lendle 系の USDY・Wing）、(d) 畳まれた・悪用された市場の残り、のどれか。Pyth の本物の StalePrice は HyperEVM の 1 Pool だけで、担保にならない通貨だった。この軸は閉じる（Core の Colend だけが例外で、11:50 に「小さい・売り先が無い」で保留済み）。
- 分かったこと：0x19abf40e は Pyth だけの印ではない。印を見たら、値段の元の updatedAt と、押す関数が許可制かを先に読む。

## 次に作る上位 5 件
この回に、まねできる形で新しく見つかった相手は 0 件（埋めない）。市場としての候補は 1 つ（Ethereum の Venus の Core、借金 約 55 万ドル・どの単位も見ていない・清算の実例は未確認）。前の回までの上位は変えていない（11:48 のまとめの表：ether.fi の窓口・Revert Lend・Abracadabra の WETH の釜・Aave V4 の見ていない入口。どれも単位か候補がすでにある）。

## 台帳に足すべき署名
- FeedNotSupported(uint256) の取り消し 0xbc97cdd2（イベントではなく、値段の読み取りの取り消し。「提供元が番号を外した＝だれも清算できない」の印。単位の errors にこれが出ても不具合ではない）。

## 答え待ち・未確認
- **次の回の最初に読む**：scout-fable-pc-20261224-1240-venus-core-eth-0・-1（Ethereum の Venus の Core の 3 市場の Borrow・LiquidateBorrow、直近 約 33 日）。清算があれば受領書で取り手と残りを確かめる。
- Morpho の同じ読み取りは 12 チェーン（ethereum・base・arbitrum・arc・berachain・hyperevm・kaia・monad・optimism・polygon・okb・unichain）で未確認（公開ノードが CreateMarket のログを断った）。
- Fantom の Aave V3（0x794a6135…）は値段も getReserveData も答えず、借金の額は未確認。
- Fungify の通貨だけの借り手（USDT 26.6 万）の一覧と健全度は読んでいない。
- scout-20261224-0300-fstakerbump-*（scout-pc の依頼）の答えは届いていた：5 チェーン・各 30 区間でログは ethereum の 1 件だけ（0x7bee381d8ea5ae16459bccd06ee5600bd0f1e86f、印 0x48f41144…）、arbitrum は 30 区間のうち 21 が読めず。仕分けは scout-pc に任せる。
- pytest（12:04〜12:18 に 1 回）：3,703 通り・9 失敗・3 エラー。失敗は契約の照合のテスト（aave4 の 4 本・comp2 の 2 本・fluid_eth・moola_celo・moonwell_dust_base）と auction_hai_op で、この回の変更（notes と tools の 2 本）は関係しない。
