# 位置・借金を番号や一覧で並べられる契約と、止まっている貸し借り（2026-12-25 05:41〜06:06 JST、scout-pc）

判定：**すぐ作れる候補 0。** 保留 1（flr の Lodestar Protocol、protocols/flr-0x9b479f47）、許可制 1（Beracana）。

## 仮説
Rari Fuse・Alpha Homora・bZx は名前の思いつきで見つけた。契約に「位置の数・借り手の一覧」を聞けば、同じ性質の契約が名前を知らなくても全部出る。

## 測定 1：調査の表の貸し借り・CDP ほか 13 分類（2,989 番地）に、数の関数 43・一覧の関数 16 を聞く
道具 tools/scout_batch_enumerable.py。答えた番地 74、うち番地がノートに無いもの 37、読めない番地 39。読んだ結果：
| 相手 | 数 | 読めたこと | 判定 |
|---|---|---|---|
| **arbitrum Sentiment v1**（台帳 0x17b07cfbab33c0024040e7c299f8048f4a49679b、清算の入口 0x62c5aa8277e49b3ead43dc67453ec91dc6826403） | 口座 30,461、借りの欄がある口座 11,203 | 借金の合計 60.67 ETH 建て。割れた 10,467 個のうち 9,033 個は担保 0、担保が借金より多いのは 22 個で、差の合計 0.000085 ETH（最大 0.00005）。止まっている（paused＝1）が、清算は無関係の番地からでも返済の受け渡しまで進む（1 口座で確かめた）。27 口座は値段が読めない | 作らない（差が全部でガス代ほど） |
| **QiDao の番地がノートに無かった金庫 11 個**（arbitrum・fantom 5・metis・optimism 3・ethereum） | 約 1.0 万番号 | 道具 tools/scout_batch_qidaovaults.py。arbitrum の WETH は借金 270 MAI・18 個で割れなし。fantom の WFTM 0x1066b8fc999c1ee94241344818486d5f944331a0 は借金 62.9 MAI・79 個で、値段の元 0xf4766552d15ae4d256ad41b6cf2933482b0680dc が答えない。fantom の yvDAI・ETH・BTC は借金が大きく見えるが清算の答えは 0 か取り消し（この 2 つは見分けていない）。metis・optimism 3・ethereum は借金 0 | 取れない |
| **berachain Beracana**（BERA の金庫 0x768670bead85b4383940f60afd8492ac76b2ba28、NECT の金庫 0x439c84851bb1edd8db3dd94809ebbea6670682f3） | 733・136 | 道具 tools/scout_batch_killvaults.py。割れた 16 個（畳む額 約 184 BERA）と 12 個（約 1,826 NECT）が残る。kill は無関係の番地から 12 件とも "not liquidator" | 許可制＝取れない。開いたら gatecheck が changed と出す（表に 2 行足した） |
| bsc scientix 0xf1be8ecc990cbcb90e166b71e368299f0116d421 | 16,029 | 借りの残る位置 0 | 取れない（空） |
| flr Lodestar Protocol 0x9b479f47ef25e0ed2134f38d3c4e1022a8695ed8 | 11 | 開いている 1 件、期限 2027-01-19 | 保留 |
| polygon altr-lend 0xdc93413cbe690a1643d285c9f075b271372c9b36 | 35 | TVL 0 | 中身は読んでいない |
| robinhood priors（loanCount 61,237・3,681）・hedgehood（15） | — | 依頼 scout-pc-20261225-0556-robinhood-loans の答え（06:07 に読んだ）：priors は 1 件 数ドルの担保なしの貸付で、読めた分に担保の番地は見えない。markDefault(uint256) はあるが報酬は未確認。hedgehood は読めた 8 件（1・3〜7・10・12 番）が全部 空、2・8・9・11・13・14 番は未確認 | 取れない（小さい） |
| avalanche stabilize・berachain roots・fantom topshelf・sei apollon・mantle airpuff | 1〜18 | 数だけ | 小さい（中身は読んでいない） |

## 測定 2：止まっている貸し借り（前の回の「次の一手」）
道具 tools/scout_batch_pausedlend.py。Aave 型 80・Compound 型 37 を読み、停止のあるもの 25（読めないチェーン 4：citrea・somnia・vc・xdc）。額は市場の係の値段。
| 市場 | 止まった借金 | 見方 |
|---|---|---|
| core 0x7454e4acc4b7294f740e33b81224f50c28c29301 | 約 737 万ドル（uBTC 148.5） | 担保も借金も同じ値段の BTC の写しで、最後の動きは 2024-10。値段では割れない | 
| plume 0xb8fcefbb1c92ae7b41eee40ebc91c810836fac46 | 約 5.6 万ドル | 12-24 に見た（割れた 852 人） |
| btr（Bitlayer）0xea5c99a3cca5f95ef6870a1b989755f67b6b1939 | 約 2.7 万ドル（WBTC 0.366・stBTC 0.049・安定 546 枚） | 係の値段が 64,636 のまま（ほかのチェーンの係は 48,000 台）。再開しても値段が直るまで割れて見えない |
| tko・iotex・ethereum の Avalon 型・sonic | 11〜131 ドル | 小さい |
| gnosis 0x207e9def17b4bd1045f5af2c651c081f9fdb0842・fantom polter 0x867faa51b3a437b4e2e699945590ef4f2be2a6d5・avalanche vee 0x43aad7d8bc661dfa70120865239529ed92faa054・zksync eralend 0x0171ca5b372eb510245f5fa214f5582911934b3d | 額の単位を確かめていない | 終わった市場に見える（eralend の TVL は 0.002 ドル）。借り手は読んでいない |
**rsk の Sovryn（約 7,000 ドル）より大きく、再開したら黒字になると言える市場は見つからなかった。**

## Sovryn の「止まる前の清算者」
依頼 0531 の答えは 12 区間とも断り（eth_getLogs が使えない・レーンの空きなし）。06:15 に、昔のブロックの借金の一覧の差から 2 者を見つけた（earners/rsk-0f419603）。

## 前後
| 指標 | 前 | 後 |
|---|---|---|
| 番号・一覧で借り手を全部読んだ型 | 4（Fuse・Homora v1・v2・bZx） | 7（＋Sentiment v1・QiDao の残り・Alpaca 型） |
| 名前なしで同じ性質の契約を拾う道具 | 0 | 1（2 分で流せる） |
