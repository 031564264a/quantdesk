# まとめ仕分け 2026-12-24 06:55〜07:20 JST（scout-fable-api。サーバーの clone・中継の research レーンと tools/rpc_quick.py）

## 件数
| 対象 | 件数 | 道具 | 結果 |
|---|---|---|---|
| 流し見の当たり（直近 4 時間） | 31,985 件・7,225 組・40 チェーン | tools/scout_batch_hits.py --since-t | 台帳にあり 6,395 組、小さい 445、公開の入口 178、確かめ済み 201、深掘り候補 6（下の表。6 つとも「まねない」） |
| 間をあけて繰り返す組（7 日分の当たり 22,142 組） | 554 組 → 在庫の売買 411 を落として 143 組 | tools/scout_batch_regular.py | 呼び出し先がノートに無い 28 組の受領書を 1 件ずつ読んだ：24 が両側の売買・自己資金、1 が係だけ、**1 が新しい手口（Supra の橋の届け役）** |
| 「毎回ほぼ同じ額を受け取る・送り主 3 者以下」の組（12-18〜24 の当たり） | 18 組（ノートに無い 4 組） | /tmp の小さな絞り込み（コミットしていない） | fantom 0x60318905＝owner だけ、ethereum 0x0a9077aa＝0.001 ETH を払うミント、polygon 0x675f8a07＝自分の口座の売買、base 0x9a3554a2＝受領書が読めず未確認 |
| scout-pc の依頼の答え（scout-20261224-0628-gather-*・0628-research-*・0250-fresearch-*） | 取引 528 件・326 組（答え 49 本） | tools/scout_batch_classify.py --id-prefix | 深掘り候補 3 組（gnosis 0x07bf3459→0xf25e1047：+0.17 USDC・+0.70 WXDAI／2 件、ethereum 0x62cef545→0x9008d19f：CoW の決済の係、optimism 0xfcd8dafc→0xbebdceb7：+0.0000022 WETH）＝どれも 1 件 1 ドル未満か係の仕事＝まねない |
| research の単位の新しい取引 | 132 本を見て 64 件（10 チェーン） | tools/scout_batch_research.py → 中継で受領書を直接 | 63 件を読めた（ethereum の 1 件は見つからず）。全部が両側の売買・公開の入口の利用。片側の受け取りは optimism 0x551c92e9（+0.00053 USDC）・zksync 0xdb17a3d5（+0.08 USDC・ガスの方が大きい）だけ＝プラスの相手 0 |
| Morpho の CreateMarket（Kaia） | 12 市場 | 中継の eth_getLogs 18 本＋market() 12 本 | 借金あり 7 市場は全部 fb_liq_morpho_kaia にある |

合計：約 32,600 件（当たり 31,985＋答え 528＋research 64＋手で読んだ受領書 約 45 件・eth_call 約 35 回）。

## 流し見の深掘り候補 6 組（受領書で読んだもの）
| チェーン | 送り主 | 呼び出し先 | 回数 | 受領書 | 判定 |
|---|---|---|---|---|---|
| ethereum | 0xffae19561c038747c5c9f79f7777c29f28c4b4ad | 0xdb4e06b5be62ad6249fb93838939cacbd4bfdaf4（multicall 0xac9650d8） | 22 | 0xb5a41e9a…：−250 USDC・+2,193.3 枚の 0x9dc44ae5＝自分の USDC でトークンを買っている | まねない（自己資金の買い） |
| bsc | 0x229b2431ac2454150e8459eb895bd16a38188ebb | 0x1a1ec25dc08e98e5e93f1104b5e5cdd298707d31（0x5f575529） | 3 | 読んでいない（財布アプリの公開の売買の入口） | まねない（公開の入口） |
| kaia-mainnet | 0x9eff1345b7ca909f0ca8d8634bfeeffc8e4d5b51 | 0xf50782a24afcb26acb85d086cf892bfffb5731b5 | 5 | 0xe64d257a…：value 3,753 KAIA を出して +105.56 USDT、0x0a472cd6…：−10,768 枚の 0xd068c52d・+197.64 USDT | まねない（自己資金の売り） |
| ethereum | 0x681878dc5abaa70d182b3e1c4d6a3fd1e16922c0（自分あて） | 同じ | 18 | 0x2be96aa8…：他人の口座から 53.08 枚を受けてプールで売り +0.01206 WETH、ガス 0.0000096 ETH | まねない（同じブロックの裁定＝速さ勝負） |
| bsc | 0xc204b51594027406bd0611ab4d4d5a5a4f239f02 | 0x6777c00839fe6ccfc84f08a44704108471bb1fe4（0x43248076） | 5 | 0xb21cb1b7…：契約の持つ 11,000 USDC を 0x996f7d5c に渡して 11,015.455 USDT | まねない（契約の在庫の両替。同じ契約は earners/bsc-0x90fa3889 に別の送り主で記録あり） |
| zksync | 0xcc638606ad7a9c84f19e34f833d0610b2527a078 | 0x36a1acbbcafca2468b85011ddd16e7cb4d673230（0x90411a32） | 4 | 読んでいない（集約ルーターの swap） | まねない（公開の入口） |

## 間をあけて繰り返す組のうち、ノートに無かった呼び出し先（受領書 1 件ずつ）
| チェーン | 呼び出し先 | 関数 | 回数 | 受領書で見えたもの | 判定 |
|---|---|---|---|---|---|
| ethereum | 0x4ef3de5d92c9d5d49205c3ee16f84a1f538e70f5 | 0x486359f2 | 9 | 送り主に毎回 +0.00045833 WETH（または 約 0.67 USDC・USDT）、ガス 0.0001〜0.00045 ETH | **保留**（Supra の橋の届け役。earners/2026-12-24-ethereum-supra-hypernova-relay） |
| ethereum | 0xec7364e2bdb3037b8108af27eb94ddadfe520df1 | 0xda563cd6 | 12 | value 0.00029 ETH を払って +327.87 USDT（片側） | まねない（自分の引き出しとみられる。earners/ethereum-0x4ebcda17 に記録あり） |
| ethereum | 0xff212d09cc2b5df6ff6ce72e99b81d102b9217be | 0xc8b8d4b4 | 16 | 0x8400d94a を 21,954,102,567（最小単位）出して +6.57 USDC | まねない（自己資金の売り） |
| fantom | 0x603189052a60c4b1f3fdfa6ac9b6b97bf6f12290 | 0xab4b3177 | 12 | 送り主に +42.25 WFTM、ガス 0.0007 FTM | まねない（無関係の番地からの eth_call は 1〜3,000 ブロック前と latest の 5 回とも `owner` で取り消し） |
| ethereum | 0x0a9077aa8a6e3b6016e9936ae3541a6bf5740eba | 0xa40aafb6 | 29 | value 0.001 ETH を払って 0x06450dee を発行 | まねない（お金を払うミント） |
| berachain | 0x118d2ceee9785eaf70c15cd74cd84c9f8c3eec9a | 0xf0194945 | 7 | value 0.518 BERA を入れて持ち分 0.3466 | まねない（預け入れ） |
| ethereum ほか | 20 組（ethereum 0x8f8d4954・0xdfe27841・0xdf7d9d54・0xd0a61f29・0x5ac4c3f3・0x996114e5・0x3a0be729・0x03f77241・0xecd2bfe7・0xbeef8e09×2・0xd1ac9305・0xcf5ea1b3・0x3de1b80f・0xde8fa858・0x50461744、bsc 0xd4b17cd4・0x3dccf9d9・0x4fe9fbbc、avalanche 0xc40da05d、base 0x3fbb1e3c） | — | 5〜12 | 増えたトークンと減ったトークンの両方（両側の売買・預け入れ・引き出し） | まねない（自己資金） |
| base | 0xd90f97ab69da720252f170941e7bf4ab451b34ef・0x990e71c8ddc0cdc7216f0b504ce05ea360bd2fce・0x9a3554a2002f98a690f33e66968e6da1c7326c1b、polygon 0x17889ca89a38800c7c388d4291c82d9d99db8cc6 | — | 5〜8 | 中継が受領書を返さなかった | 未確認（1 回 0.3〜0.6 ドル） |

## Morpho の CreateMarket との突き合わせ（Kaia。Morpho 0xa8beebdca34d83c697c302a0594f3c41f3994cd2）
| 市場 | 借りる通貨／担保 | LLTV | 借金 | 単位にあるか |
|---|---|---|---|---|
| 0xcaf8d6bc25 | USD₮／WKLAY | 0.77 | 26,718.40 | ある |
| 0x73655e3d88 | WKLAY／stKAIA | 0.86 | 2.02 | ある |
| 0xf17088556d | USD₮／EarnUSDT | 0.86 | 0.93 | ある |
| 0x915b5408fb・0xcacc30cbb8・0xcf533b23f2 | USD₮／WETH・WBTC・BTCB | 0.86・0.86・0.77 | 各 0.09 | ある |
| 0x255e544dc6 | USD₮／JPYC | 0.86 | 0.00（端数） | ある |
残り 5 市場は借金 0。ブロック 150,000,000〜235,857,166 を読んだ（それより前に Morpho のコードがあったかは未確認。最初の CreateMarket は 215,737,304）。

## 読めなかったもの
- 中継の ethereum のノードは、古い取引（約 9 万ブロック前）の受領書を null で返した → tools/rpc_quick.py で読んだ。
- berachain は research レーンが「no capacity」と timeout で 55 本とも読めず（依頼 scout-20261224-0715-fmorphocm-berachain）。
- Tally の Staker 型の心づけ（EarningPowerBumped 0x04d2114c…）：中継で番地なしに読んだ直近（ethereum 1 万・arbitrum 20 万・zksync 20 万・optimism 20 万・base 1 万ブロック）は 0 件。前の回の依頼 scout-20261224-0300-fstakerbump-* の答えはまだ無い。
