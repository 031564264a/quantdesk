# まとめ仕分け（2026-12-23 09:36 JST、scout-pc、tools/scout_batch_classify.py・hits.py・crashwin.py）

## 数
- 流し見の当たり 582,895 件（44,791 組。サーバーの値だけで仕分け）。上位 100 組を受領書と突き合わせ：両側の売買 66、答え待ち 34。
- 受領書で仕分けた取引 6,150 件（12-23 の答え 353 件の合計。前の回までに見た分を含む）。**この回に新しく頼んで届いた分は 447 件**（gather 194・research 184・cand 69。頼んだのは 930・175・77）。
- 答え待ちだった 34 組のうち 23 組が届き、22 組が両側の売買、1 組が増えない＝**新しい稼ぎ手は 0**。
- 深掘り候補 35 組は、33 組がすでに台帳かノートにあり、新しい 2 組（arbitrum 0xffff8cf4・optimism 0x8df2511d）は 6 件で 1.07 ドル・2 件で 0.0001 ドル未満。

## 前の回に「中身は未確認」と残した組
| 組 | 受領書で見たこと | 判定 |
|---|---|---|
| bsc 0x985aa1fd | WBNB +1.2686 は、別の 1 つの口座 0xd3cffc6b から届いただけ（0xaf184ca6556501527f2c463ba355b4e42434016b066cf135a948d2cf12e5265e） | まねない（片側だけの受け取り。残り 2 件は未確認） |
| ethereum 0xa7842153（CoW の決済） | 決済の契約に残る差額 約 0.0001〜0.002 WETH | まねない（許可制の solver） |
| base 0x89bd5bd8 | 取引ごとに新しい契約で小口を集める。5 件のうち 4 件は 0.04〜0.18 USDC（ガスとほぼ同じ）、1 件だけ +13.89 USDC（Peapods の BNKR。0x898ef73cf34ab70b83557f1d2c831f1cbdef7954a8b6a178396ac2eb53bde344） | 保留（1 回だけ） |
| ethereum 0x5d1c00b0・0x99e06797 | 見ていない | 未確認 |

## 値下がりの日（12-05 00:00〜10:00 JST）を、まだ見ていない清算の印 42 個で全チェーン
読めたのは optimism・ink・linea・gnosis・flr・morph・katana・pls・mezo・hedera・hdx（区間すべて）と pharos・mantle・berachain・frax（一部）。**bsc・arbitrum・polygon・plasma・okb・unichain・cro・arc・stable・plume・tempo・anubi・rsk は公開ノードが断り、読めていない＝0 件とは言えない。** avalanche は 40 区間中 1 区間だけ。
| チェーン・契約 | 見つけたもの | 判定 |
|---|---|---|
| **optimism 0x062016cd ほか、base・polygon・linea・arbitrum・metis** | QiDao（MAI）の清算 | **深掘りする**（earners/2026-12-23-base-qidao-liquidation・2026-12-23-optimism-qidao-liquidation） |
| optimism 0x94e85e3d8762af964e3de0fbe44942491650dd88・0x1284a935198334fce6be2a4c6281a967ae9712f6 | 呼ぶだけで USDC の報酬（1 件 5.47・1.18・0.13・0.07）。0x8d0f2ed506f74288936ab0fd185fc1fffe0f6090fc8d8868e876ceb5a14c559c | 取れない：無関係の番地からは NotOwner()（0x30cd7471）。同じ中身を本人の番地で流すと通る |
| avalanche 0xb50b9f18e1f4644db60a2a4ad0bbefcc38b9f316 | Impermax の清算 1 件（0xdd34b89427e5500aecc21331ea45e79f4cb0060d4d4eea8ef19f252d482a89de） | 保留（1 件。受け取りは LP の持ち分で値段は未確認） |
| linea 0x738f9ed74a64a01da9fa3561230ebfa0f309cdc3 | Liquidation の印 3 件、全部 0x4d396974（1 件 9〜13 USDC と 0xa88b54e6 の出入り） | 保留（何の契約か未確認） |
| mantle 0x84cd0bd76afdfb0e214528079a08f3fa87f911ab | 2 件、0x371b7c35 が直接。ガスは 0.67〜0.74 MNT | 保留（受け取りが見えない） |

## 小さな貸し借りを横断する人
0x4d396974c5813159c704e96acdada21eb01005ed は Base・Optimism・Arbitrum・Linea で QiDao などを**手元のお金で直接**清算している。約 20 日ぶんの受け取りを 5 チェーンで読むと、残りは割引の売り物の買い取り・CCTP の橋・集約の売買で、定期の仕事ではなかった。0x64706ed7c33d0c1b26dddaf1939c589bfdd8d09f（契約 0x86981797ee7cf6d12a22448c0f13865cad946176）は Polygon・Metis・Mantle に出る。
